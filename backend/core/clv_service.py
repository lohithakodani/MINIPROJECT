import numpy as np
import pandas as pd

from core.currency_service import convert_amount, resolve_currency_context

ALLOWED_CURRENCIES = {'USD', 'INR', 'EUR', 'GBP'}

INDUSTRY_CLV_CONFIG = {
    'telco': {
        'illustrative_margin': 0.60,
        'illustrative_horizon_months': 12.0,
        'default_currency': 'USD',  # IBM Telco dataset is denominated in USD
        'methodology_name': 'Telecom Observed Revenue & Risk-Weighted Scenario CLV',
        'historical_formula': 'Historical Revenue = Total Charges (or Monthly Charges × Tenure Months)',
        'forward_formula': (
            'Forward-Looking CLV = Monthly Charges × Horizon (months) × (1 - Churn Probability) × Contribution Margin'
        ),
        'required_fields': ['Monthly Charges', 'Tenure Months'],
    },
    'ride_hailing': {
        'illustrative_margin': 0.20,
        'illustrative_horizon_months': 12.0,
        'default_currency': None,
        'methodology_name': 'Ride-Hailing Observed Spend & Risk-Weighted Take-Rate Scenario CLV',
        'historical_formula': 'Historical Gross Spend = avg_ride_fare × total_rides',
        'forward_formula': (
            'Forward-Looking CLV = Monthly Ride Spend × Horizon (months) × (1 - Churn Probability) × Take-Rate Margin'
        ),
        'required_fields': ['avg_ride_fare', 'customer_tenure_days'],
    },
    'ecommerce': {
        'illustrative_margin': 0.35,
        'illustrative_horizon_months': 12.0,
        'default_currency': None,
        'methodology_name': 'E-Commerce Observed Spend & Risk-Weighted Gross-Margin Scenario CLV',
        'historical_formula': 'Historical Revenue = total_spend',
        'forward_formula': (
            'Forward-Looking CLV = (total_spend / max(tenure_days / 30, 1)) × Horizon (months) × (1 - Churn Probability) × Gross Margin'
        ),
        'required_fields': ['total_spend', 'customer_tenure_days'],
    },
    'subscription': {
        'illustrative_margin': 0.75,
        'illustrative_horizon_months': 12.0,
        'default_currency': None,
        'methodology_name': 'Subscription Observed Billing & Risk-Weighted Margin Scenario CLV',
        'historical_formula': 'Historical Revenue = monthly_fee × subscription_tenure_months',
        'forward_formula': (
            'Forward-Looking CLV = monthly_fee × Horizon (months) × (1 - Churn Probability) × Contribution Margin'
        ),
        'required_fields': ['monthly_fee', 'subscription_tenure_months'],
    },
}


def validate_clv_config(clv_config):
    """Validate manager-confirmed CLV financial assumptions."""
    if not isinstance(clv_config, dict):
        raise ValueError("clv_config must be a JSON object.")

    if clv_config.get('confirmed_by_manager') is not True:
        raise ValueError("Financial assumptions require explicit manager confirmation ('confirmed_by_manager': true).")

    try:
        margin = float(clv_config.get('margin'))
    except (TypeError, ValueError):
        raise ValueError("Contribution margin / take-rate must be a valid number between 0 and 1 (e.g., 0.60).")
    if not np.isfinite(margin) or margin <= 0 or margin > 1.0:
        raise ValueError("Contribution margin / take-rate must be > 0 and <= 1.0.")

    try:
        horizon = float(clv_config.get('horizon_months'))
    except (TypeError, ValueError):
        raise ValueError("Expected planning horizon (months) must be a valid positive number.")
    if not np.isfinite(horizon) or horizon <= 0 or horizon > 120:
        raise ValueError("Expected planning horizon (months) must be > 0 and <= 120.")

    currency = clv_config.get('currency')
    if currency is not None and str(currency).strip() != '':
        currency = str(currency).strip().upper()
        if currency not in ALLOWED_CURRENCIES:
            raise ValueError(f"Unsupported currency '{currency}'. Allowed: {sorted(ALLOWED_CURRENCIES)}")
    else:
        currency = None

    return {
        'confirmed_by_manager': True,
        'margin': round(margin, 4),
        'horizon_months': round(horizon, 2),
        'currency': currency,
    }


def _find_id_column(df):
    for candidate in ('CustomerID', 'Customer ID', 'customer_id', 'rider_id', 'shopper_id', 'subscriber_id'):
        if candidate in df.columns:
            return candidate
    return None


def _safe_numeric_series(df, col, warnings):
    if col not in df.columns:
        return None
    raw = df[col]
    coerced = pd.to_numeric(raw, errors='coerce')
    invalid_cnt = int((coerced.isna() & raw.notna()).sum())
    missing_cnt = int(raw.isna().sum())
    neg_cnt = int((coerced < 0).sum())

    if invalid_cnt > 0:
        warnings.append(f"Column '{col}' had {invalid_cnt} non-numeric value(s) treated as 0.")
    if missing_cnt > 0:
        warnings.append(f"Column '{col}' had {missing_cnt} missing value(s) treated as 0.")
    if neg_cnt > 0:
        warnings.append(f"Column '{col}' had {neg_cnt} negative value(s) clamped to 0.")

    return coerced.fillna(0.0).clip(lower=0.0).to_numpy(dtype=float)


def compute_industry_clv(df, industry_id, churn_probabilities, dataset_id=None, clv_config=None, currency_config=None):
    """
    Compute observed historical revenue and (when manager-confirmed) forward-looking
    risk-weighted scenario CLV without mixing historical and future amounts or
    treating classifier probability as a monthly hazard rate.
    """
    cfg = INDUSTRY_CLV_CONFIG.get(industry_id)
    if cfg is None:
        return {
            'clv_available': False,
            'projected_clv_available': False,
            'clv_unavailable_reason': f"No CLV methodology defined for industry '{industry_id}'.",
            'industry': industry_id,
            'dataset_id': dataset_id,
        }

    work_df = df.copy()
    probs = np.clip(np.asarray(churn_probabilities, dtype=float), 0.0, 1.0)
    if len(work_df) != len(probs):
        return {
            'clv_available': False,
            'projected_clv_available': False,
            'clv_unavailable_reason': 'Row count mismatch between dataset and churn probabilities.',
            'industry': industry_id,
            'dataset_id': dataset_id,
        }

    warnings = []

    # Deduplicate by customer ID if present to avoid double counting
    id_col = _find_id_column(work_df)
    if id_col is not None:
        non_null_ids = work_df[id_col].notna()
        dup_mask = non_null_ids & work_df.duplicated(subset=[id_col], keep='first')
        dup_count = int(dup_mask.sum())
        if dup_count > 0:
            warnings.append(
                f"Removed {dup_count} duplicate customer record(s) based on '{id_col}' to prevent double-counting."
            )
            keep_mask = (~dup_mask).to_numpy()
            work_df = work_df.loc[keep_mask].reset_index(drop=True)
            probs = probs[keep_mask]

    if len(work_df) == 0:
        return {
            'clv_available': False,
            'projected_clv_available': False,
            'clv_unavailable_reason': 'Dataset contains 0 valid customer records.',
            'industry': industry_id,
            'dataset_id': dataset_id,
        }

    missing_req = [f for f in cfg['required_fields'] if f not in work_df.columns]
    if missing_req:
        return {
            'clv_available': False,
            'projected_clv_available': False,
            'clv_unavailable_reason': (
                f"Financial & CLV analysis unavailable for {industry_id}: missing required field(s): {', '.join(missing_req)}."
            ),
            'missing_fields': missing_req,
            'industry': industry_id,
            'dataset_id': dataset_id,
        }

    if industry_id == 'telco':
        monthly = _safe_numeric_series(work_df, 'Monthly Charges', warnings)
        tenure = _safe_numeric_series(work_df, 'Tenure Months', warnings)
        total = _safe_numeric_series(work_df, 'Total Charges', warnings)
        historical_rev = total if total is not None else (monthly * tenure)
        monthly_rate = monthly

    elif industry_id == 'ride_hailing':
        fare = _safe_numeric_series(work_df, 'avg_ride_fare', warnings)
        tenure_days = _safe_numeric_series(work_df, 'customer_tenure_days', warnings)
        total_rides = _safe_numeric_series(work_df, 'total_rides', warnings)
        recent_rides = _safe_numeric_series(work_df, 'rides_last_30_days', warnings)

        if total_rides is None and recent_rides is None:
            return {
                'clv_available': False,
                'projected_clv_available': False,
                'clv_unavailable_reason': "CLV unavailable for ride_hailing: requires 'total_rides' or 'rides_last_30_days'.",
                'missing_fields': ['total_rides / rides_last_30_days'],
                'industry': industry_id,
                'dataset_id': dataset_id,
            }

        historical_rev = (fare * total_rides) if total_rides is not None else np.zeros(len(work_df))
        if recent_rides is not None:
            monthly_rate = fare * recent_rides
        else:
            tenure_months = np.maximum(tenure_days / 30.0, 1.0)
            monthly_rate = fare * (total_rides / tenure_months)

    elif industry_id == 'ecommerce':
        spend = _safe_numeric_series(work_df, 'total_spend', warnings)
        tenure_days = _safe_numeric_series(work_df, 'customer_tenure_days', warnings)
        historical_rev = spend
        tenure_months = np.maximum(tenure_days / 30.0, 1.0)
        monthly_rate = spend / tenure_months

    elif industry_id == 'subscription':
        fee = _safe_numeric_series(work_df, 'monthly_fee', warnings)
        tenure_m = _safe_numeric_series(work_df, 'subscription_tenure_months', warnings)
        historical_rev = fee * tenure_m
        monthly_rate = fee

    # Observed historical revenue (always available when required columns exist)
    total_hist_rev = round(float(np.sum(historical_rev)), 2)
    avg_hist_rev = round(float(np.mean(historical_rev)), 2)
    med_hist_rev = round(float(np.median(historical_rev)), 2)

    illustrative_defaults = {
        'illustrative_margin': cfg['illustrative_margin'],
        'illustrative_horizon_months': cfg['illustrative_horizon_months'],
        'currency': cfg['default_currency'],
        'is_illustrative': True,
        'note': 'Default values are illustrative placeholders only, not verified industry averages.',
    }

    is_confirmed = isinstance(clv_config, dict) and clv_config.get('confirmed_by_manager') is True
    inferred_ds_cur = (clv_config.get('currency') if is_confirmed and clv_config.get('currency') else cfg['default_currency'])
    cur_ctx = resolve_currency_context(dataset_currency=inferred_ds_cur, currency_config=currency_config)
    currency = cur_ctx['display_currency']

    total_hist_rev = convert_amount(total_hist_rev, cur_ctx)
    avg_hist_rev = convert_amount(avg_hist_rev, cur_ctx)
    med_hist_rev = convert_amount(med_hist_rev, cur_ctx)

    if not is_confirmed:
        return {
            'clv_available': True,
            'projected_clv_available': False,
            'projected_clv_unavailable_reason': (
                'Forward-looking CLV is unavailable until a manager confirms the contribution margin and planning horizon.'
            ),
            'clv_type': 'historical_only_pending_assumptions',
            'industry': industry_id,
            'dataset_id': dataset_id,
            'currency': currency,
            'currency_context': cur_ctx,
            'illustrative_defaults': illustrative_defaults,
            'clv_config': None,
            'methodology': {
                'name': cfg['methodology_name'],
                'historical_formula': cfg['historical_formula'],
                'forward_formula': cfg['forward_formula'],
            },
            'assumptions': [
                'Historical revenue reflects observed past billing/spend in the dataset.',
                'Classifier churn probability is a point-in-time risk score, not a calibrated monthly hazard rate.',
            ],
            'data_quality_warnings': warnings,
            'historical_summary': {
                'customer_count': int(len(work_df)),
                'total_historical_revenue': total_hist_rev,
                'average_historical_revenue': avg_hist_rev,
                'median_historical_revenue': med_hist_rev,
                'total_historical_contribution_value': None,
            },
            'forward_looking_summary': None,
            'summary': {
                'customer_count': int(len(work_df)),
                'total_historical_revenue': total_hist_rev,
                'average_historical_revenue': avg_hist_rev,
                'average_clv': None,
                'median_clv': None,
                'total_estimated_future_value': None,
            },
            'value_distribution': [],
            'top_customers': [],
        }

    # Manager-confirmed forward-looking scenario CLV
    margin = float(clv_config['margin'])
    horizon_months = float(clv_config['horizon_months'])

    historical_contribution = historical_rev * margin
    retention_weight = 1.0 - probs
    estimated_future_rev = monthly_rate * horizon_months * retention_weight
    forward_looking_clv = estimated_future_rev * margin
    combined_value = historical_contribution + forward_looking_clv

    factor = float(cur_ctx.get('conversion_factor', 1.0))
    historical_contribution_conv = historical_contribution * factor
    estimated_future_rev_conv = estimated_future_rev * factor
    forward_looking_clv_conv = forward_looking_clv * factor
    combined_value_conv = combined_value * factor
    historical_rev_conv = historical_rev * factor

    total_hist_contrib = round(float(np.sum(historical_contribution_conv)), 2)
    total_future_rev = round(float(np.sum(estimated_future_rev_conv)), 2)
    total_forward_clv = round(float(np.sum(forward_looking_clv_conv)), 2)
    avg_forward_clv = round(float(np.mean(forward_looking_clv_conv)), 2)
    med_forward_clv = round(float(np.median(forward_looking_clv_conv)), 2)
    total_combined = round(float(np.sum(combined_value_conv)), 2)

    q25, q50, q75 = np.percentile(forward_looking_clv_conv, [25, 50, 75])
    if q75 > q25:
        tier_labels = np.where(
            forward_looking_clv_conv <= q25, 'Low Future Value',
            np.where(
                forward_looking_clv_conv <= q50, 'Moderate Future Value',
                np.where(forward_looking_clv_conv <= q75, 'High Future Value', 'VIP Future Value')
            )
        )
    else:
        tier_labels = np.full(len(forward_looking_clv_conv), 'Moderate Future Value', dtype=object)

    value_distribution = []
    for tier in ('VIP Future Value', 'High Future Value', 'Moderate Future Value', 'Low Future Value'):
        mask = tier_labels == tier
        cnt = int(np.sum(mask))
        value_distribution.append({
            'tier': tier,
            'count': cnt,
            'avg_clv': round(float(np.mean(forward_looking_clv_conv[mask])), 2) if cnt > 0 else 0.0,
        })

    top_idx = np.argsort(-forward_looking_clv_conv)[:10]
    top_customers = []
    for idx in top_idx:
        cust_id = str(work_df.iloc[idx][id_col]) if id_col is not None else f"ROW-{idx + 1}"
        top_customers.append({
            'customer_id': cust_id,
            'historical_revenue': round(float(historical_rev_conv[idx]), 2),
            'historical_contribution_value': round(float(historical_contribution_conv[idx]), 2),
            'estimated_future_revenue': round(float(estimated_future_rev_conv[idx]), 2),
            'forward_looking_clv': round(float(forward_looking_clv_conv[idx]), 2),
            'combined_historical_and_future_value': round(float(combined_value_conv[idx]), 2),
            'churn_probability': round(float(probs[idx] * 100), 1),
        })

    return {
        'clv_available': True,
        'projected_clv_available': True,
        'clv_type': 'manager_confirmed_scenario',
        'industry': industry_id,
        'dataset_id': dataset_id,
        'currency': currency,
        'currency_context': cur_ctx,
        'illustrative_defaults': illustrative_defaults,
        'clv_config': clv_config,
        'methodology': {
            'name': cfg['methodology_name'],
            'historical_formula': cfg['historical_formula'],
            'forward_formula': cfg['forward_formula'],
        },
        'assumptions': [
            f"Manager-confirmed contribution margin / take-rate: {round(margin * 100, 1)}%.",
            f"Manager-confirmed forward scenario horizon: {horizon_months} months.",
            "Retention weight (1 - churn_probability) is used as a scenario risk weight, not a calibrated monthly hazard rate.",
            "Historical revenue and forward-looking CLV are reported separately to prevent double-counting.",
        ],
        'data_quality_warnings': warnings,
        'historical_summary': {
            'customer_count': int(len(work_df)),
            'total_historical_revenue': total_hist_rev,
            'average_historical_revenue': avg_hist_rev,
            'median_historical_revenue': med_hist_rev,
            'total_historical_contribution_value': total_hist_contrib,
        },
        'forward_looking_summary': {
            'customer_count': int(len(work_df)),
            'estimated_future_revenue': total_future_rev,
            'total_forward_looking_clv': total_forward_clv,
            'average_forward_looking_clv': avg_forward_clv,
            'median_forward_looking_clv': med_forward_clv,
            'combined_historical_and_future_value': total_combined,
        },
        'summary': {
            'customer_count': int(len(work_df)),
            'total_historical_revenue': total_hist_rev,
            'average_historical_revenue': avg_hist_rev,
            'average_clv': avg_forward_clv,
            'median_clv': med_forward_clv,
            'total_estimated_future_value': total_forward_clv,
        },
        'value_distribution': value_distribution,
        'top_customers': top_customers,
    }
