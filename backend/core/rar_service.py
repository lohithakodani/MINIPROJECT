import numpy as np
import pandas as pd

from core.clv_service import INDUSTRY_CLV_CONFIG, _find_id_column, _safe_numeric_series
from core.currency_service import resolve_currency_context

RAR_METHODOLOGY = {
    'telco': {
        'revenue_basis_name': 'Recurring Monthly Charges',
        'formula': 'Monthly Revenue at Risk = Monthly Charges × Churn Probability',
        'horizon_formula': 'Horizon Revenue at Risk = Monthly Charges × Churn Probability × Confirmed Horizon (months)',
        'required_fields': ['Monthly Charges'],
    },
    'ride_hailing': {
        'revenue_basis_name': 'Monthly Ride Spending (30-day rides or tenure-normalized ride rate)',
        'formula': 'Monthly Revenue at Risk = Monthly Ride Spend × Churn Probability',
        'horizon_formula': 'Horizon Revenue at Risk = Monthly Ride Spend × Churn Probability × Confirmed Horizon (months)',
        'required_fields': ['avg_ride_fare'],
    },
    'ecommerce': {
        'revenue_basis_name': 'Observed Monthly Purchase Rate (total_spend / tenure_months)',
        'formula': 'Monthly Revenue at Risk = Monthly Purchase Rate × Churn Probability',
        'horizon_formula': 'Horizon Revenue at Risk = Monthly Purchase Rate × Churn Probability × Confirmed Horizon (months)',
        'required_fields': ['total_spend', 'customer_tenure_days'],
    },
    'subscription': {
        'revenue_basis_name': 'Recurring Monthly Subscription Fee',
        'formula': 'Monthly Revenue at Risk = monthly_fee × Churn Probability',
        'horizon_formula': 'Horizon Revenue at Risk = monthly_fee × Churn Probability × Confirmed Horizon (months)',
        'required_fields': ['monthly_fee'],
    },
}


def compute_industry_rar(df, industry_id, churn_probabilities, dataset_id=None, clv_config=None, currency_config=None):
    """
    Compute industry-adaptive Revenue at Risk (RaR) from real mapped dataset fields.
    Separates single-period monthly exposure from manager-confirmed horizon exposure
    and contribution at risk. Never invents missing financial fields or assumptions.
    """
    meta = RAR_METHODOLOGY.get(industry_id)
    if meta is None:
        return {
            'revenue_at_risk_available': False,
            'revenue_at_risk_unavailable_reason': f"No Revenue at Risk methodology defined for industry '{industry_id}'.",
            'industry': industry_id,
            'dataset_id': dataset_id,
        }

    work_df = df.copy()
    probs = np.clip(np.asarray(churn_probabilities, dtype=float), 0.0, 1.0)
    if len(work_df) != len(probs):
        return {
            'revenue_at_risk_available': False,
            'revenue_at_risk_unavailable_reason': 'Row count mismatch between dataset and churn probabilities.',
            'industry': industry_id,
            'dataset_id': dataset_id,
        }

    warnings = []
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
            'revenue_at_risk_available': False,
            'revenue_at_risk_unavailable_reason': 'Dataset contains 0 valid customer records.',
            'industry': industry_id,
            'dataset_id': dataset_id,
        }

    missing_req = [f for f in meta['required_fields'] if f not in work_df.columns]
    if missing_req:
        return {
            'revenue_at_risk_available': False,
            'revenue_at_risk_unavailable_reason': (
                f"Revenue at Risk unavailable for {industry_id}: missing required field(s): {', '.join(missing_req)}."
            ),
            'missing_fields': missing_req,
            'industry': industry_id,
            'dataset_id': dataset_id,
        }

    if industry_id == 'telco':
        monthly_basis = _safe_numeric_series(work_df, 'Monthly Charges', warnings)

    elif industry_id == 'ride_hailing':
        fare = _safe_numeric_series(work_df, 'avg_ride_fare', warnings)
        recent_rides = _safe_numeric_series(work_df, 'rides_last_30_days', warnings)
        total_rides = _safe_numeric_series(work_df, 'total_rides', warnings)
        tenure_days = _safe_numeric_series(work_df, 'customer_tenure_days', warnings)

        if recent_rides is not None:
            monthly_basis = fare * recent_rides
        elif total_rides is not None and tenure_days is not None:
            tenure_months = np.maximum(tenure_days / 30.0, 1.0)
            monthly_basis = fare * (total_rides / tenure_months)
        else:
            return {
                'revenue_at_risk_available': False,
                'revenue_at_risk_unavailable_reason': (
                    "Revenue at Risk unavailable for ride_hailing: requires 'rides_last_30_days' "
                    "or both 'total_rides' and 'customer_tenure_days'."
                ),
                'missing_fields': ['rides_last_30_days'],
                'industry': industry_id,
                'dataset_id': dataset_id,
            }

    elif industry_id == 'ecommerce':
        spend = _safe_numeric_series(work_df, 'total_spend', warnings)
        tenure_days = _safe_numeric_series(work_df, 'customer_tenure_days', warnings)
        tenure_months = np.maximum(tenure_days / 30.0, 1.0)
        monthly_basis = spend / tenure_months

    elif industry_id == 'subscription':
        monthly_basis = _safe_numeric_series(work_df, 'monthly_fee', warnings)

    is_confirmed = isinstance(clv_config, dict) and clv_config.get('confirmed_by_manager') is True
    default_currency = INDUSTRY_CLV_CONFIG.get(industry_id, {}).get('default_currency')
    inferred_ds_cur = (clv_config.get('currency') if is_confirmed and clv_config.get('currency') else default_currency)
    cur_ctx = resolve_currency_context(dataset_currency=inferred_ds_cur, currency_config=currency_config)
    currency = cur_ctx['display_currency']
    factor = float(cur_ctx.get('conversion_factor', 1.0))

    monthly_exposure = monthly_basis * probs
    monthly_exposure_conv = monthly_exposure * factor
    total_monthly_rar = round(float(np.sum(monthly_exposure_conv)), 2)
    avg_monthly_rar = round(float(np.mean(monthly_exposure_conv)), 2)
    exposed_customers = int(np.sum((probs >= 0.5) & (monthly_basis > 0)))

    # Risk tier breakdown
    tier_defs = [
        ('Safe (<=25%)', probs <= 0.25),
        ('Low (25-50%)', (probs > 0.25) & (probs <= 0.50)),
        ('Medium (50-75%)', (probs > 0.50) & (probs <= 0.75)),
        ('High (>75%)', probs > 0.75),
    ]
    risk_distribution = []
    for label, mask in tier_defs:
        risk_distribution.append({
            'tier': label,
            'customer_count': int(np.sum(mask)),
            'monthly_revenue_at_risk': round(float(np.sum(monthly_exposure_conv[mask])), 2),
        })

    if is_confirmed:
        margin = float(clv_config['margin'])
        horizon_months = float(clv_config['horizon_months'])
        horizon_rar = round(float(np.sum(monthly_exposure_conv * horizon_months)), 2)
        contribution_at_risk = round(float(horizon_rar * margin), 2)
        monthly_contribution_at_risk = round(float(total_monthly_rar * margin), 2)
    else:
        horizon_months = None
        margin = None
        horizon_rar = None
        contribution_at_risk = None
        monthly_contribution_at_risk = None

    assumptions = [
        "Revenue at Risk is a probability-weighted planning exposure estimate, not guaranteed revenue loss.",
        "Classifier churn probability is a point-in-time risk score, not a calibrated monthly hazard rate.",
    ]
    if is_confirmed:
        assumptions.append(
            f"Horizon exposure and contribution at risk use manager-confirmed horizon ({horizon_months} months) and margin ({round(margin * 100, 1)}%)."
        )
    else:
        assumptions.append(
            "Horizon exposure and contribution at risk require manager-confirmed planning horizon and contribution margin."
        )

    return {
        'revenue_at_risk_available': True,
        'horizon_exposure_available': is_confirmed,
        'contribution_at_risk_available': is_confirmed,
        'industry': industry_id,
        'dataset_id': dataset_id,
        'currency': currency,
        'currency_context': cur_ctx,
        'methodology': {
            'revenue_basis': meta['revenue_basis_name'],
            'formula': meta['formula'],
            'horizon_formula': meta['horizon_formula'],
        },
        'assumptions': assumptions,
        'data_quality_warnings': warnings,
        'summary': {
            'customer_count': int(len(work_df)),
            'exposed_customer_count': exposed_customers,
            'total_monthly_revenue_at_risk': total_monthly_rar,
            'average_monthly_revenue_at_risk': avg_monthly_rar,
            'horizon_months': horizon_months,
            'horizon_revenue_at_risk': horizon_rar,
            'monthly_contribution_at_risk': monthly_contribution_at_risk,
            'horizon_contribution_at_risk': contribution_at_risk,
        },
        'risk_distribution': risk_distribution,
    }
