import math
import numpy as np
import pandas as pd

from core.clv_service import INDUSTRY_CLV_CONFIG, _find_id_column
from core.currency_service import resolve_currency_context
from core.predictor import compute_customer_shap
from core.rar_service import compute_industry_rar
from core.recommendation_service import generate_customer_recommendations
from core.report_service import MONETARY_COLUMNS
from core.segmentation_service import _compute_value_and_exposure_arrays, validate_segmentation_config

INDUSTRY_HIGHLIGHT_FIELDS = {
    'telco': ['Contract', 'Tenure Months', 'Internet Service', 'Monthly Charges'],
    'ride_hailing': ['total_rides', 'rides_last_30_days', 'cancellation_rate', 'avg_ride_fare'],
    'ecommerce': ['total_orders', 'days_since_last_order', 'customer_tenure_days', 'total_spend'],
    'subscription': ['plan_tier', 'billing_cycle', 'subscription_tenure_months', 'monthly_fee'],
}


def _risk_category(prob_ratio):
    if prob_ratio is None or not np.isfinite(prob_ratio):
        return 'Unavailable'
    score = prob_ratio * 100.0
    if score <= 25:
        return 'Safe'
    if score <= 50:
        return 'Low'
    if score <= 75:
        return 'Medium'
    return 'High'


def _format_attr_value(col, val, inr_ready, factor):
    if val is None or (isinstance(val, float) and np.isnan(val)) or pd.isna(val):
        return 'N/A'
    if col in MONETARY_COLUMNS:
        num = pd.to_numeric(val, errors='coerce')
        if pd.isna(num):
            return 'N/A'
        if inr_ready and factor is not None:
            return round(float(num) * factor, 2)
        return 'INR Pending'
    if isinstance(val, (np.integer, int)):
        return int(val)
    if isinstance(val, (np.floating, float)):
        return round(float(val), 2)
    return str(val)


def _prepare_customer_arrays(df, industry_id, probs, y_series, clv_config, segmentation_config, currency_config):
    work_df = df.reset_index(drop=True).copy()
    probs_arr = np.clip(np.asarray(probs, dtype=float), 0.0, 1.0)
    y_arr = np.asarray(y_series) if y_series is not None and len(y_series) == len(work_df) else None

    id_col = _find_id_column(work_df)
    kept_indices = np.arange(len(work_df))
    if id_col is not None:
        non_null_ids = work_df[id_col].notna()
        dup_mask = non_null_ids & work_df.duplicated(subset=[id_col], keep='first')
        if int(dup_mask.sum()) > 0:
            keep_mask = (~dup_mask).to_numpy()
            work_df = work_df.loc[keep_mask].reset_index(drop=True)
            probs_arr = probs_arr[keep_mask]
            kept_indices = kept_indices[keep_mask]
            if y_arr is not None:
                y_arr = y_arr[keep_mask]

    seg_cfg = validate_segmentation_config(segmentation_config or {})
    risk_thresh = seg_cfg['risk_threshold']
    custom_val_thresh = seg_cfg['value_threshold']

    is_confirmed = isinstance(clv_config, dict) and clv_config.get('confirmed_by_manager') is True
    default_currency = INDUSTRY_CLV_CONFIG.get(industry_id, {}).get('default_currency')
    inferred_ds_cur = (
        clv_config.get('currency')
        if is_confirmed and clv_config.get('currency')
        else default_currency
    )
    cur_ctx = resolve_currency_context(dataset_currency=inferred_ds_cur, currency_config=currency_config)
    inr_ready = str(cur_ctx.get('display_currency') or '').upper() == 'INR'
    factor = float(cur_ctx.get('conversion_factor', 1.0)) if inr_ready else None

    raw_val_arr, raw_exp_arr, value_basis = _compute_value_and_exposure_arrays(
        work_df, industry_id, probs_arr, clv_config, []
    )
    conv_mult = factor if factor is not None else 1.0
    val_arr = raw_val_arr * conv_mult
    exp_arr = raw_exp_arr * conv_mult

    valid_mask = (~np.isnan(val_arr)) & (~np.isnan(probs_arr))
    if custom_val_thresh is not None:
        val_thresh = float(custom_val_thresh)
    elif np.any(valid_mask):
        val_thresh = float(np.median(val_arr[valid_mask]))
    else:
        val_thresh = None

    segments = []
    for i in range(len(work_df)):
        p = probs_arr[i]
        v = val_arr[i]
        if np.isnan(p) or np.isnan(v) or val_thresh is None:
            segments.append('Insufficient-Data / Unclassified')
        else:
            high_val = v >= val_thresh
            high_risk = p >= risk_thresh
            if high_val and high_risk:
                segments.append('High-Value, High-Risk')
            elif high_val and not high_risk:
                segments.append('High-Value, Low-Risk')
            elif not high_val and high_risk:
                segments.append('Low-Value, High-Risk')
            else:
                segments.append('Low-Value, Low-Risk')

    return {
        'work_df': work_df,
        'id_col': id_col,
        'probs': probs_arr,
        'y_arr': y_arr,
        'kept_indices': kept_indices,
        'val_arr': val_arr,
        'exp_arr': exp_arr,
        'segments': segments,
        'value_basis': value_basis,
        'cur_ctx': cur_ctx,
        'inr_ready': inr_ready,
        'factor': factor,
    }


def list_customers_paginated(
    df,
    industry_id,
    dataset_id,
    probs,
    y_series=None,
    clv_config=None,
    segmentation_config=None,
    currency_config=None,
    search='',
    risk_filter='ALL',
    segment_filter='ALL',
    sort_by='churn_probability',
    sort_dir='desc',
    page=1,
    page_size=20,
):
    """
    Return paginated, filtered, and sorted customer records with churn probability,
    risk category, segment, INR-safe financial indicators, and top recommended action.
    """
    if df is None or len(df) == 0:
        return {
            'industry': industry_id,
            'dataset_id': dataset_id,
            'currency': None,
            'inr_ready': False,
            'currency_context': None,
            'total_customers': 0,
            'filtered_count': 0,
            'page': 1,
            'page_size': page_size,
            'total_pages': 1,
            'available_segments': [],
            'customers': [],
        }

    prep = _prepare_customer_arrays(
        df, industry_id, probs, y_series, clv_config, segmentation_config, currency_config
    )
    work_df = prep['work_df']
    id_col = prep['id_col']
    probs_arr = prep['probs']
    y_arr = prep['y_arr']
    val_arr = prep['val_arr']
    exp_arr = prep['exp_arr']
    segments = prep['segments']
    inr_ready = prep['inr_ready']
    factor = prep['factor']
    cur_ctx = prep['cur_ctx']

    search_q = str(search or '').strip().lower()
    risk_q = str(risk_filter or 'ALL').strip()
    seg_q = str(segment_filter or 'ALL').strip()

    matched = []
    for i in range(len(work_df)):
        cust_id = (
            str(work_df.iloc[i][id_col])
            if id_col is not None and pd.notna(work_df.iloc[i][id_col])
            else f"ROW-{i + 1}"
        )
        if search_q and search_q not in cust_id.lower():
            continue
        p = float(probs_arr[i])
        r_cat = _risk_category(p)
        if risk_q != 'ALL' and r_cat != risk_q:
            continue
        seg_name = segments[i]
        if seg_q != 'ALL' and seg_name != seg_q:
            continue
        matched.append((i, cust_id, p, r_cat, seg_name))

    reverse = str(sort_dir or 'desc').lower() != 'asc'
    if sort_by == 'customer_id':
        matched.sort(key=lambda item: item[1], reverse=reverse)
    elif sort_by == 'value_indicator':
        matched.sort(
            key=lambda item: float(val_arr[item[0]]) if not np.isnan(val_arr[item[0]]) else -1.0,
            reverse=reverse,
        )
    else:
        matched.sort(key=lambda item: item[2], reverse=reverse)

    total_filtered = len(matched)
    safe_size = max(1, min(int(page_size or 20), 50))
    total_pages = max(1, int(math.ceil(total_filtered / safe_size))) if total_filtered > 0 else 1
    safe_page = max(1, min(int(page or 1), total_pages))
    start = (safe_page - 1) * safe_size
    page_slice = matched[start : start + safe_size]

    highlight_cols = [c for c in INDUSTRY_HIGHLIGHT_FIELDS.get(industry_id, []) if c in work_df.columns]
    customers = []
    for i, cust_id, p, r_cat, seg_name in page_slice:
        row_sr = work_df.iloc[i]
        attrs = {
            col: _format_attr_value(col, row_sr[col], inr_ready, factor)
            for col in highlight_cols
        }
        recs = generate_customer_recommendations(
            customer_row=row_sr,
            industry_id=industry_id,
            churn_probability=p,
            segment=seg_name,
            customer_id=cust_id,
            shap_contributions=None,
        )
        top_action = recs[0]['suggested_action'] if recs else 'No immediate action flagged'

        v_raw = val_arr[i]
        e_raw = exp_arr[i]
        val_out = round(float(v_raw), 2) if (inr_ready and not np.isnan(v_raw)) else None
        exp_out = round(float(e_raw), 2) if (inr_ready and not np.isnan(e_raw)) else None

        customers.append({
            'customer_id': cust_id,
            'industry': industry_id,
            'churn_probability': round(p * 100.0, 1),
            'risk_category': r_cat,
            'actual_churn': ('Churned' if int(y_arr[i]) == 1 else 'Retained') if y_arr is not None else None,
            'segment': seg_name,
            'value_indicator': val_out,
            'revenue_exposure': exp_out,
            'recommended_action': top_action,
            'attributes': attrs,
        })

    return {
        'industry': industry_id,
        'dataset_id': dataset_id,
        'currency': 'INR' if inr_ready else None,
        'inr_ready': inr_ready,
        'currency_context': cur_ctx,
        'value_basis': prep['value_basis'],
        'total_customers': int(len(work_df)),
        'filtered_count': total_filtered,
        'page': safe_page,
        'page_size': safe_size,
        'total_pages': total_pages,
        'available_segments': sorted(set(segments)),
        'customers': customers,
    }


def get_customer_detail(
    customer_id,
    df,
    X_scaled,
    feature_names,
    industry_id,
    dataset_id,
    bundle,
    probs,
    y_series=None,
    clv_config=None,
    segmentation_config=None,
    currency_config=None,
):
    """
    Build a complete, isolated customer detail view with observed attributes,
    actual churn outcome (if available), model prediction, per-customer SHAP
    contributions, financial context (INR-only), and retention recommendations.
    """
    if df is None or len(df) == 0:
        return None

    prep = _prepare_customer_arrays(
        df, industry_id, probs, y_series, clv_config, segmentation_config, currency_config
    )
    work_df = prep['work_df']
    id_col = prep['id_col']

    target_idx = None
    target_id_str = str(customer_id).strip()
    for i in range(len(work_df)):
        cid = (
            str(work_df.iloc[i][id_col])
            if id_col is not None and pd.notna(work_df.iloc[i][id_col])
            else f"ROW-{i + 1}"
        )
        if cid == target_id_str:
            target_idx = i
            break

    if target_idx is None:
        return None

    row_sr = work_df.iloc[target_idx]
    orig_idx = int(prep['kept_indices'][target_idx])
    p = float(prep['probs'][target_idx])
    r_cat = _risk_category(p)
    seg_name = prep['segments'][target_idx]
    inr_ready = prep['inr_ready']
    factor = prep['factor']
    cur_ctx = prep['cur_ctx']

    # Observed attributes (excluding leakage columns)
    excluded = set(bundle.get('excluded_leakage_columns', []))
    observed_attrs = {}
    for col in work_df.columns:
        if col in excluded or col == id_col:
            continue
        observed_attrs[col] = _format_attr_value(col, row_sr[col], inr_ready, factor)

    # Individual SHAP for this exact customer
    single_scaled = X_scaled[orig_idx : orig_idx + 1]
    shap_features, shap_contrib, shap_explanation = compute_customer_shap(
        bundle.get('explainer'), single_scaled, feature_names
    )

    # Financial context (reuse rar_service for single-row exposure & CLV-consistent basis)
    is_confirmed = isinstance(clv_config, dict) and clv_config.get('confirmed_by_manager') is True
    v_raw = prep['val_arr'][target_idx]
    e_raw = prep['exp_arr'][target_idx]

    # Historical revenue if available
    hist_rev_val = None
    if industry_id == 'telco' and 'Total Charges' in work_df.columns:
        tc = pd.to_numeric(row_sr['Total Charges'], errors='coerce')
        if pd.notna(tc) and inr_ready and factor is not None:
            hist_rev_val = round(float(tc) * factor, 2)
    elif industry_id == 'ecommerce' and 'total_spend' in work_df.columns:
        ts = pd.to_numeric(row_sr['total_spend'], errors='coerce')
        if pd.notna(ts) and inr_ready and factor is not None:
            hist_rev_val = round(float(ts) * factor, 2)
    elif industry_id == 'subscription' and 'monthly_fee' in work_df.columns and 'subscription_tenure_months' in work_df.columns:
        mf = pd.to_numeric(row_sr['monthly_fee'], errors='coerce')
        tm = pd.to_numeric(row_sr['subscription_tenure_months'], errors='coerce')
        if pd.notna(mf) and pd.notna(tm) and inr_ready and factor is not None:
            hist_rev_val = round(float(mf) * float(tm) * factor, 2)
    elif industry_id == 'ride_hailing' and 'avg_ride_fare' in work_df.columns and 'total_rides' in work_df.columns:
        af = pd.to_numeric(row_sr['avg_ride_fare'], errors='coerce')
        tr = pd.to_numeric(row_sr['total_rides'], errors='coerce')
        if pd.notna(af) and pd.notna(tr) and inr_ready and factor is not None:
            hist_rev_val = round(float(af) * float(tr) * factor, 2)

    rar_single = compute_industry_rar(
        df=work_df.iloc[target_idx : target_idx + 1],
        industry_id=industry_id,
        churn_probabilities=[p],
        dataset_id=dataset_id,
        clv_config=clv_config,
        currency_config=currency_config,
    )
    monthly_rar_val = (
        rar_single['summary']['total_monthly_revenue_at_risk']
        if rar_single.get('revenue_at_risk_available') and inr_ready
        else None
    )

    recs = generate_customer_recommendations(
        customer_row=row_sr,
        industry_id=industry_id,
        churn_probability=p,
        segment=seg_name,
        customer_id=target_id_str,
        shap_contributions=shap_contrib,
    )

    return {
        'customer_id': target_id_str,
        'industry': industry_id,
        'dataset_id': dataset_id,
        'observed_attributes': observed_attrs,
        'actual_churn': (
            'Churned' if int(prep['y_arr'][target_idx]) == 1 else 'Retained'
        ) if prep['y_arr'] is not None else None,
        'prediction': {
            'churn_probability': round(p * 100.0, 1),
            'risk_score': int(round(p * 100)),
            'risk_category': r_cat,
            'predicted_label': 'Churn' if p >= 0.5 else 'No Churn',
            'selected_model': bundle.get('selected_model'),
        },
        'shap': {
            'shap_features': shap_features,
            'shap_contributions': shap_contrib,
            'explanation': shap_explanation,
        },
        'segment': {
            'name': seg_name,
            'value_basis': prep['value_basis'],
        },
        'financial_context': {
            'currency': 'INR' if inr_ready else None,
            'inr_ready': inr_ready,
            'currency_context': cur_ctx,
            'historical_revenue': hist_rev_val,
            'forward_looking_clv': round(float(v_raw), 2) if (is_confirmed and inr_ready and not np.isnan(v_raw)) else None,
            'monthly_revenue_at_risk': monthly_rar_val,
            'revenue_exposure': round(float(e_raw), 2) if (inr_ready and not np.isnan(e_raw)) else None,
            'projected_clv_available': is_confirmed,
            'rar_available': bool(rar_single.get('revenue_at_risk_available')),
            'unavailable_reason': (
                None if (inr_ready and is_confirmed) else
                'Confirm INR exchange rate and CLV assumptions on the Dashboard to unlock forward-looking INR financial estimates.'
            ),
        },
        'recommendations': recs,
        'disclaimer': 'Model predictions, SHAP attributions, and retention recommendations are decision-support insights and do not guarantee churn prevention.',
    }
