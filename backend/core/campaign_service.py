import datetime
import uuid
import numpy as np
import pandas as pd

from core.clv_service import (
    INDUSTRY_CLV_CONFIG,
    _find_id_column,
    compute_industry_clv,
)
from core.currency_service import resolve_currency_context
from core.segmentation_service import (
    _compute_value_and_exposure_arrays,
    validate_segmentation_config,
)

CAMPAIGN_TARGET_SEGMENTS = [
    'High-Value, High-Risk',
    'Low-Value, High-Risk',
    'High-Value, Low-Risk',
    'Low-Value, Low-Risk',
    'All High-Risk',
    'All Classified',
]

CAMPAIGN_TYPES = [
    'Discount / Pricing Offer',
    'Contract Upgrade',
    'Proactive Support Outreach',
    'Loyalty / Engagement Incentive',
    'Payment Recovery / Renewal Reminder',
    'Custom Retention Campaign',
]


def _utc_now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def validate_campaign_input(payload, expected_currency=None, default_horizon_months=None):
    """
    Validate manager-entered retention campaign cost-benefit inputs.
    Rejects negative costs, out-of-range success rates, invalid segments,
    and currency mismatches without inventing defaults.
    """
    if not isinstance(payload, dict):
        raise ValueError("Campaign payload must be a JSON object.")

    raw_name = payload.get('campaign_name')
    if not raw_name or not str(raw_name).strip():
        raise ValueError("campaign_name is required.")
    campaign_name = str(raw_name).strip()[:120]

    target_segment = str(payload.get('target_segment') or 'High-Value, High-Risk').strip()
    if target_segment not in CAMPAIGN_TARGET_SEGMENTS:
        raise ValueError(
            f"Unsupported target_segment '{target_segment}'. Allowed: {CAMPAIGN_TARGET_SEGMENTS}"
        )

    campaign_type = str(payload.get('campaign_type') or 'Proactive Support Outreach').strip()
    if not campaign_type:
        raise ValueError("campaign_type is required.")

    if payload.get('cost_per_customer') is None or str(payload.get('cost_per_customer')).strip() == '':
        raise ValueError("cost_per_customer is required.")
    try:
        cost_per_customer = float(payload['cost_per_customer'])
    except (TypeError, ValueError):
        raise ValueError("cost_per_customer must be a valid number.")
    if not np.isfinite(cost_per_customer) or cost_per_customer < 0:
        raise ValueError("cost_per_customer must be 0 or greater.")

    raw_fixed = payload.get('fixed_cost', 0.0)
    if raw_fixed is None or str(raw_fixed).strip() == '':
        fixed_cost = 0.0
    else:
        try:
            fixed_cost = float(raw_fixed)
        except (TypeError, ValueError):
            raise ValueError("fixed_cost must be a valid number.")
        if not np.isfinite(fixed_cost) or fixed_cost < 0:
            raise ValueError("fixed_cost must be 0 or greater.")

    if payload.get('expected_success_rate') is None or str(payload.get('expected_success_rate')).strip() == '':
        raise ValueError("expected_success_rate is required (enter a decimal between 0 and 1, e.g. 0.25 for 25%).")
    try:
        success_rate = float(payload['expected_success_rate'])
    except (TypeError, ValueError):
        raise ValueError("expected_success_rate must be a valid number.")
    if not np.isfinite(success_rate) or success_rate < 0.0 or success_rate > 1.0:
        raise ValueError("expected_success_rate must be between 0.0 and 1.0 (0% to 100%).")

    raw_horizon = payload.get('planning_horizon_months', default_horizon_months)
    if raw_horizon is not None and str(raw_horizon).strip() != '':
        try:
            horizon_months = int(raw_horizon)
        except (TypeError, ValueError):
            raise ValueError("planning_horizon_months must be a whole number.")
        if horizon_months < 1 or horizon_months > 120:
            raise ValueError("planning_horizon_months must be between 1 and 120 months.")
    else:
        horizon_months = None

    raw_currency = payload.get('currency')
    req_currency = str(raw_currency).strip().upper() if raw_currency else expected_currency
    if expected_currency and req_currency and req_currency != expected_currency:
        raise ValueError(
            f"Campaign currency '{req_currency}' does not match the active reporting currency '{expected_currency}'."
        )

    return {
        'campaign_name': campaign_name,
        'target_segment': target_segment,
        'campaign_type': campaign_type[:80],
        'cost_per_customer': round(cost_per_customer, 2),
        'fixed_cost': round(fixed_cost, 2),
        'expected_success_rate': round(success_rate, 4),
        'planning_horizon_months': horizon_months,
        'currency': req_currency,
    }


def _segment_labels_for_dataset(
    work_df,
    industry_id,
    probs,
    clv_config,
    segmentation_config=None,
    currency_config=None,
):
    """
    Compute per-customer segment labels and forward-looking contribution values
    in the active reporting currency, reusing segmentation_service and currency_service.
    """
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
    factor = float(cur_ctx.get('conversion_factor', 1.0))

    raw_val_arr, _, _ = _compute_value_and_exposure_arrays(work_df, industry_id, probs, clv_config, [])
    value_arr = raw_val_arr * factor

    valid_mask = (~np.isnan(value_arr)) & (~np.isnan(probs))
    if custom_val_thresh is not None:
        val_thresh = float(custom_val_thresh)
    elif np.any(valid_mask):
        val_thresh = float(np.median(value_arr[valid_mask]))
    else:
        val_thresh = None

    segments = np.full(len(work_df), 'Insufficient-Data / Unclassified', dtype=object)
    if val_thresh is not None:
        for i in range(len(work_df)):
            if np.isnan(probs[i]) or np.isnan(value_arr[i]):
                continue
            high_val = value_arr[i] >= val_thresh
            high_risk = probs[i] >= risk_thresh
            if high_val and high_risk:
                segments[i] = 'High-Value, High-Risk'
            elif high_val and not high_risk:
                segments[i] = 'High-Value, Low-Risk'
            elif not high_val and high_risk:
                segments[i] = 'Low-Value, High-Risk'
            else:
                segments[i] = 'Low-Value, Low-Risk'

    return segments, value_arr, cur_ctx


def evaluate_campaign_scenario(
    df,
    industry_id,
    churn_probabilities,
    campaign_input,
    dataset_id=None,
    clv_config=None,
    segmentation_config=None,
    currency_config=None,
    scenario_id=None,
):
    """
    Evaluate a retention campaign cost-benefit scenario using manager-confirmed
    forward-looking customer contribution values and active reporting currency.
    Never substitutes historical revenue for future contribution value.
    """
    is_confirmed = isinstance(clv_config, dict) and clv_config.get('confirmed_by_manager') is True
    default_currency = INDUSTRY_CLV_CONFIG.get(industry_id, {}).get('default_currency')
    inferred_ds_cur = (
        clv_config.get('currency')
        if is_confirmed and clv_config.get('currency')
        else default_currency
    )
    cur_ctx = resolve_currency_context(dataset_currency=inferred_ds_cur, currency_config=currency_config)
    display_currency = cur_ctx.get('display_currency')

    default_horizon = int(clv_config['horizon_months']) if is_confirmed and clv_config.get('horizon_months') else None
    validated = validate_campaign_input(
        campaign_input,
        expected_currency=display_currency,
        default_horizon_months=default_horizon,
    )

    if not is_confirmed:
        return {
            'campaign_analysis_available': False,
            'unavailable_reason': (
                "Forward-looking customer contribution value requires manager-confirmed CLV assumptions "
                "(contribution margin and planning horizon). Historical revenue is not substituted."
            ),
            'industry': industry_id,
            'dataset_id': dataset_id,
            'currency': display_currency,
            'currency_context': cur_ctx,
            'inputs': validated,
        }

    # Check if forward-looking contribution fields are actually available in the dataset
    clv_check = compute_industry_clv(
        df=df,
        industry_id=industry_id,
        churn_probabilities=churn_probabilities,
        dataset_id=dataset_id,
        clv_config=clv_config,
        currency_config=currency_config,
    )
    clv_warnings = clv_check.get('data_quality_warnings', [])
    if not clv_check.get('projected_clv_available'):
        return {
            'campaign_analysis_available': False,
            'unavailable_reason': (
                clv_check.get('projected_clv_unavailable_reason')
                or clv_check.get('unavailable_reason')
                or f"Required financial or recurring/observation-period fields are missing for '{industry_id}', "
                "so forward-looking contribution value cannot be computed."
            ),
            'industry': industry_id,
            'dataset_id': dataset_id,
            'currency': display_currency,
            'currency_context': cur_ctx,
            'data_quality_warnings': clv_warnings,
            'inputs': validated,
        }

    work_df = df.copy()
    probs = pd.to_numeric(pd.Series(churn_probabilities), errors='coerce').to_numpy(dtype=float)
    probs = np.where((probs < 0) | (probs > 1), np.nan, probs)
    if len(work_df) != len(probs):
        raise ValueError("Row count mismatch between dataset and churn probabilities.")

    warnings = list(clv_warnings)
    id_col = _find_id_column(work_df)
    if id_col is not None:
        non_null_ids = work_df[id_col].notna()
        dup_mask = non_null_ids & work_df.duplicated(subset=[id_col], keep='first')
        dup_count = int(dup_mask.sum())
        if dup_count > 0:
            warnings.append(
                f"Removed {dup_count} duplicate customer record(s) based on '{id_col}' before campaign evaluation."
            )
            keep_mask = (~dup_mask).to_numpy()
            work_df = work_df.loc[keep_mask].reset_index(drop=True)
            probs = probs[keep_mask]

    # Use campaign planning horizon if explicitly supplied, otherwise confirmed CLV horizon
    effective_clv_cfg = dict(clv_config)
    if validated['planning_horizon_months'] is not None:
        effective_clv_cfg['horizon_months'] = validated['planning_horizon_months']

    segments, forward_contrib_arr, _ = _segment_labels_for_dataset(
        work_df=work_df,
        industry_id=industry_id,
        probs=probs,
        clv_config=effective_clv_cfg,
        segmentation_config=segmentation_config,
        currency_config=currency_config,
    )

    target_seg = validated['target_segment']
    if target_seg == 'All High-Risk':
        target_mask = (segments == 'High-Value, High-Risk') | (segments == 'Low-Value, High-Risk')
    elif target_seg == 'All Classified':
        target_mask = segments != 'Insufficient-Data / Unclassified'
    else:
        target_mask = segments == target_seg

    valid_target_mask = target_mask & (~np.isnan(forward_contrib_arr))
    targeted_customers = int(np.sum(valid_target_mask))

    if targeted_customers == 0:
        return {
            'campaign_analysis_available': False,
            'unavailable_reason': (
                f"No customers with valid forward-looking contribution values found in segment '{target_seg}'."
            ),
            'industry': industry_id,
            'dataset_id': dataset_id,
            'currency': display_currency,
            'currency_context': cur_ctx,
            'data_quality_warnings': warnings,
            'inputs': validated,
        }

    avg_forward_contribution = float(np.mean(forward_contrib_arr[valid_target_mask]))
    total_segment_contribution = float(np.sum(forward_contrib_arr[valid_target_mask]))

    fixed_cost = validated['fixed_cost']
    cost_per_cust = validated['cost_per_customer']
    success_rate = validated['expected_success_rate']

    total_campaign_cost = fixed_cost + (targeted_customers * cost_per_cust)
    expected_retained_customers = targeted_customers * success_rate
    expected_retained_contribution = expected_retained_customers * avg_forward_contribution
    net_expected_benefit = expected_retained_contribution - total_campaign_cost

    if total_campaign_cost > 0:
        roi_pct = round((net_expected_benefit / total_campaign_cost) * 100.0, 2)
        roi_note = None
    else:
        roi_pct = None
        roi_note = "ROI is undefined when Total Campaign Cost is 0."

    # Break-even analysis
    total_potential = targeted_customers * avg_forward_contribution
    if total_campaign_cost == 0:
        break_even_rate = 0.0
        break_even_achievable = True
        break_even_unavailable_reason = None
    elif total_potential > 0:
        break_even_rate = round(total_campaign_cost / total_potential, 4)
        break_even_achievable = break_even_rate <= 1.0
        break_even_unavailable_reason = (
            None
            if break_even_achievable
            else "Break-even requires >100% retention success rate under current costs and contribution."
        )
    else:
        break_even_rate = None
        break_even_achievable = False
        break_even_unavailable_reason = (
            "Break-even retention rate is unavailable because targeted segment forward contribution is <= 0."
        )

    horizon_used = int(effective_clv_cfg['horizon_months'])
    margin_used = float(effective_clv_cfg['margin'])

    return {
        'campaign_analysis_available': True,
        'is_scenario_estimate': True,
        'scenario_id': scenario_id or f"camp_{uuid.uuid4().hex[:10]}",
        'created_at': _utc_now_iso(),
        'industry': industry_id,
        'dataset_id': dataset_id,
        'currency': display_currency,
        'currency_context': cur_ctx,
        'inputs': {
            **validated,
            'planning_horizon_months': horizon_used,
            'currency': display_currency,
        },
        'results': {
            'targeted_customers': targeted_customers,
            'avg_forward_contribution_per_customer': round(avg_forward_contribution, 2),
            'total_segment_forward_contribution': round(total_segment_contribution, 2),
            'total_campaign_cost': round(total_campaign_cost, 2),
            'expected_retained_customers': round(expected_retained_customers, 2),
            'expected_retained_contribution': round(expected_retained_contribution, 2),
            'net_expected_benefit': round(net_expected_benefit, 2),
            'roi_pct': roi_pct,
            'roi_note': roi_note,
            'break_even_success_rate': break_even_rate,
            'break_even_success_rate_pct': round(break_even_rate * 100.0, 2) if break_even_rate is not None else None,
            'break_even_achievable': break_even_achievable,
            'break_even_unavailable_reason': break_even_unavailable_reason,
        },
        'assumptions': [
            "Scenario estimate only: assumes the entered retention success rate applies uniformly to the targeted segment; does not guarantee churn prevention.",
            f"Uses manager-confirmed contribution margin ({round(margin_used * 100, 1)}%) and {horizon_used}-month planning horizon.",
            "Forward-looking contribution value is derived from CLV scenario estimates, not historical revenue.",
        ],
        'data_quality_warnings': warnings,
    }


def compare_campaign_scenarios(scenarios, active_currency=None):
    """
    Build a side-by-side comparison of saved campaign scenarios, preserving
    currency isolation and highlighting any scenarios saved under another currency.
    """
    if not scenarios:
        return {
            'scenario_count': 0,
            'active_currency': active_currency,
            'scenarios': [],
            'best_net_benefit_scenario_id': None,
            'best_roi_scenario_id': None,
        }

    comparable = []
    for s in scenarios:
        res = s.get('results', {})
        inp = s.get('inputs', {})
        cur = s.get('currency')
        currency_matches = (active_currency is None) or (cur == active_currency)
        comparable.append({
            'scenario_id': s.get('scenario_id'),
            'campaign_name': inp.get('campaign_name'),
            'target_segment': inp.get('target_segment'),
            'campaign_type': inp.get('campaign_type'),
            'currency': cur,
            'currency_matches_active': currency_matches,
            'targeted_customers': res.get('targeted_customers'),
            'expected_success_rate_pct': round(float(inp.get('expected_success_rate', 0)) * 100.0, 2),
            'total_campaign_cost': res.get('total_campaign_cost'),
            'expected_retained_customers': res.get('expected_retained_customers'),
            'expected_retained_contribution': res.get('expected_retained_contribution'),
            'net_expected_benefit': res.get('net_expected_benefit'),
            'roi_pct': res.get('roi_pct'),
            'break_even_success_rate_pct': res.get('break_even_success_rate_pct'),
            'created_at': s.get('created_at'),
        })

    matching = [c for c in comparable if c['currency_matches_active'] and c['net_expected_benefit'] is not None]
    matching.sort(key=lambda c: c['net_expected_benefit'], reverse=True)

    best_net = matching[0]['scenario_id'] if matching else None
    roi_valid = [c for c in matching if c['roi_pct'] is not None]
    roi_valid.sort(key=lambda c: c['roi_pct'], reverse=True)
    best_roi = roi_valid[0]['scenario_id'] if roi_valid else None

    return {
        'scenario_count': len(comparable),
        'active_currency': active_currency,
        'scenarios': comparable,
        'best_net_benefit_scenario_id': best_net,
        'best_roi_scenario_id': best_roi,
    }
