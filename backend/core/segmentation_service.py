import numpy as np
import pandas as pd

from core.clv_service import INDUSTRY_CLV_CONFIG, _find_id_column
from core.currency_service import resolve_currency_context
from core.rar_service import compute_industry_rar

SEGMENT_NAMES = (
    'High-Value, High-Risk',
    'High-Value, Low-Risk',
    'Low-Value, High-Risk',
    'Low-Value, Low-Risk',
    'Insufficient-Data / Unclassified',
)


def validate_segmentation_config(config):
    """Validate configurable risk and value thresholds."""
    if not isinstance(config, dict):
        raise ValueError("segmentation_config must be a JSON object.")

    risk_threshold = config.get('risk_threshold', 0.50)
    try:
        risk_val = float(risk_threshold)
    except (TypeError, ValueError):
        raise ValueError("risk_threshold must be a number between 0 and 1.")
    if not np.isfinite(risk_val) or risk_val <= 0 or risk_val >= 1:
        raise ValueError("risk_threshold must be strictly between 0 and 1 (e.g., 0.50).")

    value_threshold = config.get('value_threshold')
    if value_threshold is not None and str(value_threshold).strip() != '':
        try:
            val_num = float(value_threshold)
        except (TypeError, ValueError):
            raise ValueError("value_threshold must be a non-negative number.")
        if not np.isfinite(val_num) or val_num < 0:
            raise ValueError("value_threshold must be >= 0.")
        value_threshold = round(val_num, 2)
    else:
        value_threshold = None

    return {
        'risk_threshold': round(risk_val, 4),
        'value_threshold': value_threshold,
    }


def _extract_industry_engagement(row, industry_id):
    """Build a short industry-specific engagement note from available fields."""
    if industry_id == 'telco':
        parts = []
        if 'Contract' in row and pd.notna(row['Contract']):
            parts.append(str(row['Contract']))
        if 'Tenure Months' in row and pd.notna(row['Tenure Months']):
            parts.append(f"{int(float(row['Tenure Months']))}m tenure")
        return ', '.join(parts) if parts else None

    if industry_id == 'ride_hailing':
        parts = []
        if 'rides_last_30_days' in row and pd.notna(row['rides_last_30_days']):
            parts.append(f"{int(float(row['rides_last_30_days']))} rides/30d")
        if 'cancellation_rate' in row and pd.notna(row['cancellation_rate']):
            parts.append(f"{round(float(row['cancellation_rate']) * 100, 1)}% cancel")
        return ', '.join(parts) if parts else None

    if industry_id == 'ecommerce':
        parts = []
        if 'total_orders' in row and pd.notna(row['total_orders']):
            parts.append(f"{int(float(row['total_orders']))} orders")
        if 'cart_abandonment_rate' in row and pd.notna(row['cart_abandonment_rate']):
            parts.append(f"{round(float(row['cart_abandonment_rate']) * 100, 1)}% cart abandon")
        return ', '.join(parts) if parts else None

    if industry_id == 'subscription':
        parts = []
        if 'usage_frequency' in row and pd.notna(row['usage_frequency']):
            parts.append(f"usage={round(float(row['usage_frequency']), 1)}")
        if 'failed_payments' in row and pd.notna(row['failed_payments']):
            parts.append(f"{int(float(row['failed_payments']))} failed pay")
        return ', '.join(parts) if parts else None

    return None


def _compute_value_and_exposure_arrays(work_df, industry_id, probs, clv_config, warnings):
    """
    Derive per-row value_indicator and monthly revenue_exposure without fabricating
    missing values (rows missing required numeric inputs stay NaN -> Unclassified).
    """
    n = len(work_df)
    value_arr = np.full(n, np.nan, dtype=float)
    exposure_arr = np.full(n, np.nan, dtype=float)
    value_basis_label = None

    is_confirmed = isinstance(clv_config, dict) and clv_config.get('confirmed_by_manager') is True
    margin = float(clv_config['margin']) if is_confirmed else None
    horizon = float(clv_config['horizon_months']) if is_confirmed else None

    def _raw_num(col):
        if col not in work_df.columns:
            return None
        s = pd.to_numeric(work_df[col], errors='coerce').to_numpy(dtype=float)
        neg_cnt = int(np.sum((s < 0) & ~np.isnan(s)))
        if neg_cnt > 0:
            warnings.append(f"Column '{col}' had {neg_cnt} negative value(s) treated as missing/invalid for segmentation.")
            s = np.where(s < 0, np.nan, s)
        return s

    if industry_id == 'telco':
        monthly = _raw_num('Monthly Charges')
        total = _raw_num('Total Charges')
        if monthly is not None:
            exposure_arr = np.where(np.isnan(monthly) | np.isnan(probs), np.nan, monthly * probs)
            if is_confirmed:
                value_arr = np.where(
                    np.isnan(monthly) | np.isnan(probs),
                    np.nan,
                    monthly * horizon * (1.0 - probs) * margin,
                )
                value_basis_label = 'Forward-Looking Scenario CLV'
            elif total is not None:
                value_arr = total
                value_basis_label = 'Observed Historical Revenue (Total Charges)'
            else:
                value_arr = monthly
                value_basis_label = 'Monthly Charges'

    elif industry_id == 'ride_hailing':
        fare = _raw_num('avg_ride_fare')
        recent_rides = _raw_num('rides_last_30_days')
        total_rides = _raw_num('total_rides')
        tenure_days = _raw_num('customer_tenure_days')

        if fare is not None:
            if recent_rides is not None:
                monthly_basis = fare * recent_rides
            elif total_rides is not None and tenure_days is not None:
                monthly_basis = fare * (total_rides / np.maximum(tenure_days / 30.0, 1.0))
            else:
                monthly_basis = None

            if monthly_basis is not None:
                exposure_arr = np.where(np.isnan(monthly_basis) | np.isnan(probs), np.nan, monthly_basis * probs)
                if is_confirmed:
                    value_arr = np.where(
                        np.isnan(monthly_basis) | np.isnan(probs),
                        np.nan,
                        monthly_basis * horizon * (1.0 - probs) * margin,
                    )
                    value_basis_label = 'Forward-Looking Scenario CLV'
                elif total_rides is not None:
                    value_arr = fare * total_rides
                    value_basis_label = 'Observed Historical Ride Spend'
                else:
                    value_arr = monthly_basis
                    value_basis_label = 'Monthly Ride Spend'

    elif industry_id == 'ecommerce':
        spend = _raw_num('total_spend')
        tenure_days = _raw_num('customer_tenure_days')
        if spend is not None:
            if tenure_days is not None:
                monthly_basis = spend / np.maximum(tenure_days / 30.0, 1.0)
                exposure_arr = np.where(np.isnan(monthly_basis) | np.isnan(probs), np.nan, monthly_basis * probs)
                if is_confirmed:
                    value_arr = np.where(
                        np.isnan(monthly_basis) | np.isnan(probs),
                        np.nan,
                        monthly_basis * horizon * (1.0 - probs) * margin,
                    )
                    value_basis_label = 'Forward-Looking Scenario CLV'
                else:
                    value_arr = spend
                    value_basis_label = 'Observed Historical Spend'
            else:
                value_arr = spend
                value_basis_label = 'Observed Historical Spend'

    elif industry_id == 'subscription':
        fee = _raw_num('monthly_fee')
        tenure_m = _raw_num('subscription_tenure_months')
        if fee is not None:
            exposure_arr = np.where(np.isnan(fee) | np.isnan(probs), np.nan, fee * probs)
            if is_confirmed:
                value_arr = np.where(
                    np.isnan(fee) | np.isnan(probs),
                    np.nan,
                    fee * horizon * (1.0 - probs) * margin,
                )
                value_basis_label = 'Forward-Looking Scenario CLV'
            elif tenure_m is not None:
                value_arr = fee * tenure_m
                value_basis_label = 'Observed Historical Subscription Revenue'
            else:
                value_arr = fee
                value_basis_label = 'Monthly Subscription Fee'

    return value_arr, exposure_arr, value_basis_label


def compute_customer_segmentation(
    df,
    industry_id,
    churn_probabilities,
    dataset_id=None,
    clv_config=None,
    segmentation_config=None,
    currency_config=None,
):
    """
    Classify customers into transparent value × risk segments and compute an
    explainable decision-support prioritization score (0–100).
    Customers missing probabilities or financial indicators are placed in
    'Insufficient-Data / Unclassified' rather than silently marked Low-Value.
    """
    cfg = validate_segmentation_config(segmentation_config or {})
    risk_thresh = cfg['risk_threshold']
    custom_val_thresh = cfg['value_threshold']

    work_df = df.copy()
    probs = pd.to_numeric(pd.Series(churn_probabilities), errors='coerce').to_numpy(dtype=float)
    probs = np.where((probs < 0) | (probs > 1), np.nan, probs)

    if len(work_df) != len(probs):
        raise ValueError("Row count mismatch between dataset and churn probabilities.")

    warnings = []
    id_col = _find_id_column(work_df)
    if id_col is not None:
        non_null_ids = work_df[id_col].notna()
        dup_mask = non_null_ids & work_df.duplicated(subset=[id_col], keep='first')
        dup_count = int(dup_mask.sum())
        if dup_count > 0:
            warnings.append(
                f"Removed {dup_count} duplicate customer record(s) based on '{id_col}' before segmentation."
            )
            keep_mask = (~dup_mask).to_numpy()
            work_df = work_df.loc[keep_mask].reset_index(drop=True)
            probs = probs[keep_mask]

    total_customers = int(len(work_df))
    if total_customers == 0:
        return {
            'segmentation_available': False,
            'industry': industry_id,
            'dataset_id': dataset_id,
            'data_quality_warnings': warnings,
            'total_customers': 0,
            'segment_counts': [],
            'unclassified_count': 0,
            'prioritized_customers': [],
        }

    value_arr, exposure_arr, value_basis_label = _compute_value_and_exposure_arrays(
        work_df, industry_id, probs, clv_config, warnings
    )

    is_confirmed = isinstance(clv_config, dict) and clv_config.get('confirmed_by_manager') is True
    default_currency = INDUSTRY_CLV_CONFIG.get(industry_id, {}).get('default_currency')
    inferred_ds_cur = (clv_config.get('currency') if is_confirmed and clv_config.get('currency') else default_currency)
    cur_ctx = resolve_currency_context(dataset_currency=inferred_ds_cur, currency_config=currency_config)
    currency = cur_ctx['display_currency']
    factor = float(cur_ctx.get('conversion_factor', 1.0))

    value_arr = value_arr * factor
    exposure_arr = exposure_arr * factor

    valid_mask = (~np.isnan(probs)) & (~np.isnan(value_arr))
    if np.any(valid_mask):
        if custom_val_thresh is not None:
            resolved_val_thresh = custom_val_thresh
            val_thresh_mode = 'manager_configured'
        else:
            resolved_val_thresh = round(float(np.median(value_arr[valid_mask])), 2)
            val_thresh_mode = 'median'
    else:
        resolved_val_thresh = None
        val_thresh_mode = 'unavailable'
        warnings.append(
            "Financial value indicator or churn probabilities are unavailable; customers cannot be segmented by value."
        )

    # Normalization references (95th percentile of valid values)
    p95_val = float(np.percentile(value_arr[valid_mask], 95)) if np.any(valid_mask) else 0.0
    valid_exp_mask = valid_mask & (~np.isnan(exposure_arr))
    has_exposure = bool(np.any(valid_exp_mask))
    p95_exp = float(np.percentile(exposure_arr[valid_exp_mask], 95)) if has_exposure else 0.0

    counts = {name: 0 for name in SEGMENT_NAMES}
    customer_records = []

    for i in range(total_customers):
        cust_id = str(work_df.iloc[i][id_col]) if id_col is not None else f"ROW-{i + 1}"
        p = probs[i]
        v = value_arr[i]
        exp = exposure_arr[i]
        engagement = _extract_industry_engagement(work_df.iloc[i], industry_id)

        if np.isnan(p) or np.isnan(v) or resolved_val_thresh is None:
            seg = 'Insufficient-Data / Unclassified'
            score = None
            reason = (
                "Missing valid churn probability."
                if np.isnan(p)
                else "Missing valid financial value indicator (not assumed low-value)."
            )
        else:
            high_val = v >= resolved_val_thresh
            high_risk = p >= risk_thresh
            if high_val and high_risk:
                seg = 'High-Value, High-Risk'
            elif high_val and not high_risk:
                seg = 'High-Value, Low-Risk'
            elif not high_val and high_risk:
                seg = 'Low-Value, High-Risk'
            else:
                seg = 'Low-Value, Low-Risk'

            risk_norm = float(p)
            val_norm = min(float(v) / p95_val, 1.0) if p95_val > 0 else 0.0
            if has_exposure and not np.isnan(exp) and p95_exp > 0:
                exp_norm = min(float(exp) / p95_exp, 1.0)
                score = round(100.0 * (0.45 * risk_norm + 0.35 * val_norm + 0.20 * exp_norm), 1)
            else:
                score = round(100.0 * (0.55 * risk_norm + 0.45 * val_norm), 1)

            reason = (
                f"{'High' if high_val else 'Low'} value ({round(float(v), 2)} vs threshold {resolved_val_thresh}) "
                f"and {'high' if high_risk else 'low'} churn risk ({round(float(p) * 100, 1)}% vs {round(risk_thresh * 100, 1)}%)."
            )

        counts[seg] += 1
        customer_records.append({
            'customer_id': cust_id,
            'segment': seg,
            'churn_probability': round(float(p) * 100, 1) if not np.isnan(p) else None,
            'value_indicator': round(float(v), 2) if not np.isnan(v) else None,
            'revenue_exposure': round(float(exp), 2) if not np.isnan(exp) else None,
            'prioritization_score': score,
            'engagement_note': engagement,
            'classification_reason': reason,
        })

    segment_counts = [
        {
            'segment': name,
            'count': counts[name],
            'percentage': round((counts[name] / total_customers) * 100, 1),
        }
        for name in SEGMENT_NAMES
    ]

    # Sort classified customers by prioritization_score descending, keeping top 50 for UI/API
    classified = [r for r in customer_records if r['prioritization_score'] is not None]
    classified.sort(key=lambda r: r['prioritization_score'], reverse=True)

    formula_desc = (
        "Prioritization Score = 100 × (0.45 × Churn Probability + 0.35 × Normalized Value + 0.20 × Normalized Revenue Exposure)"
        if has_exposure
        else "Prioritization Score = 100 × (0.55 × Churn Probability + 0.45 × Normalized Value)"
    )

    return {
        'segmentation_available': bool(np.any(valid_mask)),
        'industry': industry_id,
        'dataset_id': dataset_id,
        'currency': currency,
        'currency_context': cur_ctx,
        'value_basis_label': value_basis_label,
        'thresholds': {
            'risk_threshold': risk_thresh,
            'value_threshold': resolved_val_thresh,
            'value_threshold_mode': val_thresh_mode,
        },
        'prioritization_formula': formula_desc,
        'assumptions': [
            "Prioritization score is a decision-support ranking and does not predict retention campaign success.",
            "Customers missing financial or probability inputs are marked 'Insufficient-Data / Unclassified' rather than assumed low-value.",
        ],
        'data_quality_warnings': warnings,
        'total_customers': total_customers,
        'unclassified_count': counts['Insufficient-Data / Unclassified'],
        'segment_counts': segment_counts,
        'prioritized_customers': classified[:50],
    }
