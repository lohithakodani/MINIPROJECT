import numpy as np
import pandas as pd

from core.clv_service import INDUSTRY_CLV_CONFIG, _find_id_column


def _is_valid_num(row, col):
    if col not in row or row[col] is None:
        return None
    try:
        val = float(row[col])
        return val if np.isfinite(val) else None
    except (TypeError, ValueError):
        return None


def _is_valid_str(row, col):
    if col not in row or row[col] is None:
        return None
    s = str(row[col]).strip()
    return s if s != '' and s.lower() != 'nan' else None


def _priority_for_customer(churn_prob, segment):
    if churn_prob is None or segment == 'Insufficient-Data / Unclassified':
        return 'Low'
    if segment == 'High-Value, High-Risk' and churn_prob >= 0.70:
        return 'Critical'
    if churn_prob >= 0.50 or segment == 'High-Value, High-Risk':
        return 'High'
    if churn_prob >= 0.25:
        return 'Medium'
    return 'Low'


def _match_shap_drivers(supporting_fields, shap_contributions):
    """Find any positive SHAP drivers matching the supporting fields."""
    if not shap_contributions or not isinstance(shap_contributions, dict):
        return []
    pos_list = shap_contributions.get('positive') or []
    matched = []
    for item in pos_list:
        raw_feat = str(item.get('raw_feature', '')).lower()
        fmt_feat = str(item.get('feature', '')).lower()
        for field in supporting_fields:
            f_norm = field.lower()
            if f_norm in raw_feat or f_norm in fmt_feat:
                matched.append(f"{item.get('feature')} (+{item.get('shap_value')})")
                break
    return matched


def generate_customer_recommendations(
    customer_row,
    industry_id,
    churn_probability,
    segment,
    customer_id='CUSTOMER',
    shap_contributions=None,
    financial_context=None,
):
    """
    Generate explainable, non-causal retention recommendations for a single customer.
    Only fires a rule when its supporting data fields exist and are valid.
    """
    prob_pct = round(float(churn_probability) * 100, 1) if churn_probability is not None and np.isfinite(churn_probability) else None
    fin_ctx = financial_context or {}

    if prob_pct is None or segment == 'Insufficient-Data / Unclassified':
        return [{
            'customer_id': str(customer_id),
            'industry': industry_id,
            'churn_probability': prob_pct,
            'segment': segment or 'Insufficient-Data / Unclassified',
            'main_risk_factors': ['Missing churn probability or financial value indicator'],
            'action_type': 'Data Completeness Review',
            'suggested_action': 'Verify missing billing/activity records before assigning retention incentives.',
            'reason': 'Observed record lacks sufficient financial or probability inputs for reliable prioritization.',
            'priority_level': 'Low',
            'financial_context': fin_ctx,
            'supporting_fields': [],
            'evidence_level': 'Insufficient Data',
        }]

    priority_level = _priority_for_customer(float(churn_probability), segment)
    candidates = []

    def _add_candidate(action_type, suggested_action, reason, supporting_fields, risk_factor):
        shap_hits = _match_shap_drivers(supporting_fields, shap_contributions)
        evidence_level = (
            'High (Model SHAP + Observed Feature)'
            if shap_hits
            else 'Moderate (Observed Feature)'
        )
        factors = [risk_factor] + [f"SHAP: {s}" for s in shap_hits]
        candidates.append({
            'customer_id': str(customer_id),
            'industry': industry_id,
            'churn_probability': prob_pct,
            'segment': segment,
            'main_risk_factors': factors,
            'action_type': action_type,
            'suggested_action': suggested_action,
            'reason': reason,
            'priority_level': priority_level,
            'financial_context': fin_ctx,
            'supporting_fields': supporting_fields,
            'evidence_level': evidence_level,
        })

    if industry_id == 'telco':
        contract = _is_valid_str(customer_row, 'Contract')
        if contract == 'Month-to-month':
            _add_candidate(
                'Contract Upgrade',
                'Offer a 1-year or 2-year contract upgrade with a modest loyalty discount.',
                "Observed Contract is 'Month-to-month', which has no long-term commitment.",
                ['Contract', 'Contract Risk Flag'],
                'Month-to-month contract',
            )

        monthly = _is_valid_num(customer_row, 'Monthly Charges')
        if monthly is not None and monthly >= 70.0:
            _add_candidate(
                'Pricing & Billing',
                'Review plan tier fit or offer a targeted multi-cycle billing credit.',
                f"Observed Monthly Charges ({monthly:.2f}) are in the higher pricing tier (>= 70).",
                ['Monthly Charges'],
                f"Higher Monthly Charges ({monthly:.2f})",
            )

        tenure = _is_valid_num(customer_row, 'Tenure Months')
        if tenure is not None and tenure <= 12:
            _add_candidate(
                'Onboarding & Loyalty',
                'Schedule an early-tenure onboarding check-in and service review.',
                f"Observed Tenure Months is {int(tenure)} month(s) (<= 12 months).",
                ['Tenure Months', 'Tenure Group'],
                f"Short tenure ({int(tenure)}m)",
            )

        internet = _is_valid_str(customer_row, 'Internet Service')
        tech = _is_valid_str(customer_row, 'Tech Support')
        sec = _is_valid_str(customer_row, 'Online Security')
        if internet == 'Fiber optic' and (tech == 'No' or sec == 'No'):
            missing_addons = [lbl for lbl, v in (('Tech Support', tech), ('Online Security', sec)) if v == 'No']
            _add_candidate(
                'Service Quality & Add-Ons',
                f"Offer a complimentary trial of {', '.join(missing_addons)} for Fiber optic service.",
                f"Observed Fiber optic internet without {'/'.join(missing_addons)}.",
                ['Internet Service'] + missing_addons,
                'Fiber optic without support/security add-ons',
            )

        pay = _is_valid_str(customer_row, 'Payment Method')
        if pay == 'Electronic check':
            _add_candidate(
                'Billing Experience',
                'Encourage switching to automatic bank or card payment for smoother renewals.',
                "Observed Payment Method is 'Electronic check'.",
                ['Payment Method', 'Payment Method Risk'],
                'Electronic check payment method',
            )

    elif industry_id == 'ride_hailing':
        recent_rides = _is_valid_num(customer_row, 'rides_last_30_days')
        if recent_rides is not None and recent_rides <= 2:
            _add_candidate(
                'Ride Frequency',
                'Offer a targeted commuter ride-pass or trip bundle for the next 30 days.',
                f"Observed rides_last_30_days is {int(recent_rides)} (low recent trip activity).",
                ['rides_last_30_days'],
                f"Low recent rides ({int(recent_rides)}/30d)",
            )

        cancel_rate = _is_valid_num(customer_row, 'cancellation_rate')
        if cancel_rate is not None and cancel_rate >= 0.25:
            _add_candidate(
                'Pickup & Service Quality',
                'Review pickup ETA/matching quality and provide a cancellation-free ride credit.',
                f"Observed cancellation_rate is {round(cancel_rate * 100, 1)}% (>= 25%).",
                ['cancellation_rate', 'high_cancellation_flag'],
                f"High cancellation rate ({round(cancel_rate * 100, 1)}%)",
            )

        inactivity = _is_valid_num(customer_row, 'days_since_last_ride')
        if inactivity is not None and inactivity >= 14:
            _add_candidate(
                'Re-Engagement',
                'Send a personalized off-peak fare discount notification.',
                f"Observed days_since_last_ride is {int(inactivity)} days.",
                ['days_since_last_ride'],
                f"Inactivity gap ({int(inactivity)} days)",
            )

        tickets = _is_valid_num(customer_row, 'support_tickets')
        rating = _is_valid_num(customer_row, 'customer_rating')
        if (tickets is not None and tickets >= 2) or (rating is not None and 0 < rating < 3.8):
            fields = []
            reasons = []
            if tickets is not None and tickets >= 2:
                fields.append('support_tickets')
                reasons.append(f"support_tickets={int(tickets)}")
            if rating is not None and 0 < rating < 3.8:
                fields.append('customer_rating')
                reasons.append(f"customer_rating={rating:.1f}")
            _add_candidate(
                'Support Outreach',
                'Prioritize rider support follow-up to resolve service friction.',
                f"Observed {', '.join(reasons)}.",
                fields,
                'Rider support/rating friction',
            )

    elif industry_id == 'ecommerce':
        abandon = _is_valid_num(customer_row, 'cart_abandonment_rate')
        if abandon is not None and abandon >= 0.50:
            _add_candidate(
                'Cart Recovery',
                'Trigger a personalized cart-recovery reminder with checkout support.',
                f"Observed cart_abandonment_rate is {round(abandon * 100, 1)}% (>= 50%).",
                ['cart_abandonment_rate', 'high_abandonment_flag'],
                f"High cart abandonment ({round(abandon * 100, 1)}%)",
            )

        gap = _is_valid_num(customer_row, 'days_since_last_order')
        if gap is not None and gap >= 60:
            _add_candidate(
                'Win-Back',
                'Send a time-bound win-back voucher for recently browsed categories.',
                f"Observed days_since_last_order is {int(gap)} days.",
                ['days_since_last_order'],
                f"Long purchase gap ({int(gap)} days)",
            )

        orders = _is_valid_num(customer_row, 'total_orders')
        if orders is not None and orders <= 2:
            _add_candidate(
                'Repeat Purchase',
                'Offer a second/third-order loyalty incentive to encourage repeat buying.',
                f"Observed total_orders is {int(orders)} (early repeat stage).",
                ['total_orders'],
                f"Low order count ({int(orders)})",
            )

        returns = _is_valid_num(customer_row, 'returns_count')
        if returns is not None and returns >= 2:
            _add_candidate(
                'Post-Return Care',
                'Follow up on recent returns with product-fit or quality assistance.',
                f"Observed returns_count is {int(returns)}.",
                ['returns_count'],
                f"Multiple returns ({int(returns)})",
            )

    elif industry_id == 'subscription':
        failed = _is_valid_num(customer_row, 'failed_payments')
        if failed is not None and failed >= 1:
            _add_candidate(
                'Payment Recovery',
                'Send automated dunning reminder and one-click payment method update link.',
                f"Observed failed_payments is {int(failed)}.",
                ['failed_payments', 'payment_risk_flag'],
                f"Payment failures ({int(failed)})",
            )

        usage = _is_valid_num(customer_row, 'usage_frequency')
        if usage is not None and usage <= 3:
            _add_candidate(
                'Product Adoption',
                'Deliver a guided onboarding walkthrough or curated content/feature highlights.',
                f"Observed usage_frequency is {usage:.1f} (low engagement).",
                ['usage_frequency', 'low_usage_flag'],
                f"Low usage frequency ({usage:.1f})",
            )

        expiry = _is_valid_num(customer_row, 'days_to_expiry')
        if expiry is not None and expiry <= 14:
            _add_candidate(
                'Renewal Outreach',
                'Send proactive renewal reminder with an annual-plan savings option.',
                f"Observed days_to_expiry is {int(expiry)} days.",
                ['days_to_expiry'],
                f"Upcoming expiry ({int(expiry)}d)",
            )

        status = _is_valid_str(customer_row, 'subscription_status')
        cancel_req = customer_row.get('cancellation_requested') if isinstance(customer_row, dict) else None
        if (status and status.lower() in ('cancelled', 'canceled', 'paused')) or cancel_req is True:
            _add_candidate(
                'Save / Pause Offer',
                'Offer a temporary subscription pause or lower-tier plan instead of full churn.',
                f"Observed cancellation/pause indicator (status={status}).",
                ['subscription_status', 'cancellation_requested'],
                'Cancellation or pause indicator',
            )

    # Deduplicate by action_type
    seen = set()
    unique_recs = []
    for rec in candidates:
        if rec['action_type'] not in seen:
            seen.add(rec['action_type'])
            unique_recs.append(rec)

    if not unique_recs:
        # Still provide a grounded fallback when risk is elevated/low but no specific rule triggered
        if float(churn_probability) >= 0.50:
            shap_pos = [
                f"{item.get('feature')} (+{item.get('shap_value')})"
                for item in ((shap_contributions or {}).get('positive') or [])[:2]
            ]
            unique_recs.append({
                'customer_id': str(customer_id),
                'industry': industry_id,
                'churn_probability': prob_pct,
                'segment': segment,
                'main_risk_factors': shap_pos or [f"Elevated churn probability ({prob_pct}%)"],
                'action_type': 'Proactive Account Check-In',
                'suggested_action': 'Conduct a proactive retention outreach to review account satisfaction.',
                'reason': f"Predicted churn probability is {prob_pct}% without a single dominant rule trigger.",
                'priority_level': priority_level,
                'financial_context': fin_ctx,
                'supporting_fields': [],
                'evidence_level': 'High (Model SHAP)' if shap_pos else 'Moderate (Model Probability)',
            })
        else:
            unique_recs.append({
                'customer_id': str(customer_id),
                'industry': industry_id,
                'churn_probability': prob_pct,
                'segment': segment,
                'main_risk_factors': ['Low predicted churn risk'],
                'action_type': 'Standard Loyalty Care',
                'suggested_action': 'Maintain regular engagement and consider non-intrusive loyalty perks.',
                'reason': f"Predicted churn probability is low ({prob_pct}%).",
                'priority_level': 'Low',
                'financial_context': fin_ctx,
                'supporting_fields': [],
                'evidence_level': 'Moderate (Model Probability)',
            })

    return unique_recs


def build_dataset_recommendations(
    df,
    industry_id,
    churn_probabilities,
    segmentation_analysis,
    dataset_id=None,
    clv_config=None,
    max_customers=25,
):
    """
    Build structured retention recommendations for the highest-priority customers
    in a dataset, reusing segmentation and financial context.
    """
    work_df = df.copy()
    probs = np.asarray(churn_probabilities, dtype=float)
    id_col = _find_id_column(work_df)

    if id_col is not None:
        non_null_ids = work_df[id_col].notna()
        dup_mask = non_null_ids & work_df.duplicated(subset=[id_col], keep='first')
        if dup_mask.any():
            keep_mask = (~dup_mask).to_numpy()
            work_df = work_df.loc[keep_mask].reset_index(drop=True)
            probs = probs[keep_mask]

    # Map customer_id -> row index
    id_to_idx = {}
    for i in range(len(work_df)):
        cid = str(work_df.iloc[i][id_col]) if id_col is not None else f"ROW-{i + 1}"
        if cid not in id_to_idx:
            id_to_idx[cid] = i

    is_confirmed = isinstance(clv_config, dict) and clv_config.get('confirmed_by_manager') is True
    currency = (segmentation_analysis or {}).get('currency') or (
        clv_config.get('currency') if is_confirmed else INDUSTRY_CLV_CONFIG.get(industry_id, {}).get('default_currency')
    )

    prioritized = (segmentation_analysis or {}).get('prioritized_customers') or []
    selected_targets = prioritized[:max_customers]

    all_recs = []
    priority_counts = {'Critical': 0, 'High': 0, 'Medium': 0, 'Low': 0}
    action_categories = set()

    for cust in selected_targets:
        cid = cust['customer_id']
        idx = id_to_idx.get(cid)
        if idx is None:
            continue
        row_dict = work_df.iloc[idx].to_dict()
        prob_val = float(probs[idx]) if idx < len(probs) and np.isfinite(probs[idx]) else None
        fin_ctx = {
            'value_indicator': cust.get('value_indicator'),
            'revenue_exposure': cust.get('revenue_exposure'),
            'prioritization_score': cust.get('prioritization_score'),
            'currency': currency,
        }
        cust_recs = generate_customer_recommendations(
            customer_row=row_dict,
            industry_id=industry_id,
            churn_probability=prob_val,
            segment=cust.get('segment'),
            customer_id=cid,
            shap_contributions=None,
            financial_context=fin_ctx,
        )
        for rec in cust_recs:
            all_recs.append(rec)
            priority_counts[rec['priority_level']] = priority_counts.get(rec['priority_level'], 0) + 1
            action_categories.add(rec['action_type'])

    return {
        'recommendations_available': len(all_recs) > 0,
        'industry': industry_id,
        'dataset_id': dataset_id,
        'currency': currency,
        'total_recommendations': len(all_recs),
        'priority_counts': priority_counts,
        'action_categories': sorted(action_categories),
        'recommendations': all_recs,
        'assumptions': [
            "Recommendations are explainable decision-support suggestions grounded in observed customer fields and model risk scores.",
            "Suggested actions do not claim causal certainty or guarantee customer retention.",
        ],
    }
