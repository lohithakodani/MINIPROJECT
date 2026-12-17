import numpy as np
import pandas as pd

from core.campaign_service import compare_campaign_scenarios


def _bucket_distribution(df, col, bins, labels, y_series=None):
    """Compute real bucketed counts (and churn rate if y_series is available)."""
    if col not in df.columns:
        return None
    vals = pd.to_numeric(df[col], errors='coerce')
    valid_mask = vals.notna()
    if int(valid_mask.sum()) == 0:
        return None

    bucketed = pd.cut(vals[valid_mask], bins=bins, labels=labels, include_lowest=True)
    y_valid = y_series.loc[valid_mask] if y_series is not None else None

    rows = []
    for label in labels:
        mask = bucketed == label
        cnt = int(mask.sum())
        row = {'bucket': str(label), 'count': cnt}
        if y_valid is not None and cnt > 0:
            row['churn_rate'] = round(float(y_valid[mask].mean() * 100.0), 1)
        rows.append(row)
    return rows


def _categorical_distribution(df, col, y_series=None, top_n=8):
    """Compute real categorical counts (and churn rate if y_series is available)."""
    if col not in df.columns:
        return None
    s = df[col].dropna().astype(str).str.strip()
    s = s[s != '']
    if len(s) == 0:
        return None

    counts = s.value_counts().head(top_n)
    rows = []
    for cat, cnt in counts.items():
        row = {'category': str(cat), 'count': int(cnt)}
        if y_series is not None:
            mask = df[col].astype(str).str.strip() == str(cat)
            if int(mask.sum()) > 0:
                row['churn_rate'] = round(float(y_series.loc[mask].mean() * 100.0), 1)
        rows.append(row)
    return rows


def _safe_mean(df, col):
    if col not in df.columns:
        return None
    s = pd.to_numeric(df[col], errors='coerce').dropna()
    if len(s) == 0:
        return None
    return round(float(s.mean()), 2)


def _normalize_y(df, y_series):
    if y_series is None:
        return None
    if isinstance(y_series, pd.Series):
        return y_series.reset_index(drop=True)
    return pd.Series(np.asarray(y_series), index=df.index)


def compute_behaviour_analytics(df, industry_id, y_series=None):
    """
    Compute industry-adaptive customer behaviour analytics strictly from
    observed dataset columns. Never renders telecom-only charts for other
    industries and returns explicit unavailable reasons when fields are absent.
    """
    charts = []
    activity_metrics = []
    unavailable_notes = []
    df = df.reset_index(drop=True)
    y_series = _normalize_y(df, y_series)

    if industry_id == 'telco':
        tenure_dist = _bucket_distribution(
            df, 'Tenure Months', [-0.01, 12, 24, 48, 10000], ['0–12m', '13–24m', '25–48m', '49+m'], y_series
        )
        if tenure_dist:
            charts.append({'id': 'tenure_distribution', 'title': 'Tenure Distribution (Months)', 'type': 'bucket', 'data': tenure_dist})
        else:
            unavailable_notes.append("Tenure distribution unavailable: 'Tenure Months' column is missing.")

        contract_dist = _categorical_distribution(df, 'Contract', y_series)
        if contract_dist:
            charts.append({'id': 'contract_distribution', 'title': 'Contract Type Distribution', 'type': 'category', 'data': contract_dist})
        else:
            unavailable_notes.append("Contract distribution unavailable: 'Contract' column is missing.")

        internet_dist = _categorical_distribution(df, 'Internet Service', y_series)
        if internet_dist:
            charts.append({'id': 'internet_service_distribution', 'title': 'Internet Service Distribution', 'type': 'category', 'data': internet_dist})

        payment_dist = _categorical_distribution(df, 'Payment Method', y_series)
        if payment_dist:
            charts.append({'id': 'payment_method_distribution', 'title': 'Payment Method Distribution', 'type': 'category', 'data': payment_dist})

        avg_tenure = _safe_mean(df, 'Tenure Months')
        if avg_tenure is not None:
            activity_metrics.append({'label': 'Avg Tenure (Months)', 'value': avg_tenure})

    elif industry_id == 'ride_hailing':
        tenure_dist = _bucket_distribution(
            df, 'customer_tenure_days', [-0.01, 30, 90, 180, 100000], ['0–30d', '31–90d', '91–180d', '181+d'], y_series
        )
        if tenure_dist:
            charts.append({'id': 'tenure_distribution', 'title': 'Rider Tenure Distribution (Days)', 'type': 'bucket', 'data': tenure_dist})
        else:
            unavailable_notes.append("Rider tenure distribution unavailable: 'customer_tenure_days' is missing.")

        eng_dist = _bucket_distribution(
            df, 'rides_last_30_days', [-0.01, 0, 5, 15, 100000], ['0 (Inactive)', '1–5 Rides', '6–15 Rides', '16+ Rides'], y_series
        )
        if eng_dist:
            charts.append({'id': 'engagement_distribution', 'title': '30-Day Ride Activity Distribution', 'type': 'bucket', 'data': eng_dist})
        else:
            unavailable_notes.append("30-day ride engagement unavailable: 'rides_last_30_days' is missing.")

        for col, label in [
            ('total_rides', 'Avg Total Rides'),
            ('rides_last_30_days', 'Avg Rides (Last 30d)'),
            ('cancellation_rate', 'Avg Cancellation Rate'),
            ('customer_rating', 'Avg Rider Rating'),
        ]:
            val = _safe_mean(df, col)
            if val is not None:
                activity_metrics.append({'label': label, 'value': val})

    elif industry_id == 'ecommerce':
        tenure_dist = _bucket_distribution(
            df, 'customer_tenure_days', [-0.01, 90, 180, 365, 100000], ['0–90d', '91–180d', '181–365d', '366+d'], y_series
        )
        if tenure_dist:
            charts.append({'id': 'tenure_distribution', 'title': 'Shopper Tenure Distribution (Days)', 'type': 'bucket', 'data': tenure_dist})
        else:
            unavailable_notes.append("Shopper tenure distribution unavailable: 'customer_tenure_days' is missing.")

        recency_dist = _bucket_distribution(
            df, 'days_since_last_order', [-0.01, 15, 30, 60, 90, 100000], ['0–15d', '16–30d', '31–60d', '61–90d', '91+d'], y_series
        )
        if recency_dist:
            charts.append({'id': 'recency_distribution', 'title': 'Order Recency Distribution (Days Since Last Order)', 'type': 'bucket', 'data': recency_dist})
        else:
            unavailable_notes.append("Order recency unavailable: 'days_since_last_order' is missing.")

        for col, label in [
            ('total_orders', 'Avg Total Orders'),
            ('order_frequency', 'Avg Order Frequency'),
            ('cart_abandonment_rate', 'Avg Cart Abandonment'),
            ('returns_count', 'Avg Returns'),
        ]:
            val = _safe_mean(df, col)
            if val is not None:
                activity_metrics.append({'label': label, 'value': val})

    elif industry_id == 'subscription':
        tenure_dist = _bucket_distribution(
            df, 'subscription_tenure_months', [-0.01, 3, 12, 24, 10000], ['0–3m', '4–12m', '13–24m', '25+m'], y_series
        )
        if tenure_dist:
            charts.append({'id': 'tenure_distribution', 'title': 'Subscription Tenure Distribution (Months)', 'type': 'bucket', 'data': tenure_dist})
        else:
            unavailable_notes.append("Subscription tenure distribution unavailable: 'subscription_tenure_months' is missing.")

        plan_dist = _categorical_distribution(df, 'plan_tier', y_series) or _categorical_distribution(df, 'plan', y_series)
        if plan_dist:
            charts.append({'id': 'plan_distribution', 'title': 'Subscription Plan Distribution', 'type': 'category', 'data': plan_dist})
        else:
            unavailable_notes.append("Plan distribution unavailable: 'plan_tier' column is missing.")

        cycle_dist = _categorical_distribution(df, 'billing_cycle', y_series)
        if cycle_dist:
            charts.append({'id': 'billing_cycle_distribution', 'title': 'Billing Cycle Distribution', 'type': 'category', 'data': cycle_dist})

        for col, label in [
            ('usage_frequency', 'Avg Usage Frequency'),
            ('failed_payments', 'Avg Failed Payments'),
            ('product_adoption_score', 'Avg Product Adoption'),
        ]:
            val = _safe_mean(df, col)
            if val is not None:
                activity_metrics.append({'label': label, 'value': val})

    else:
        unavailable_notes.append(f"No industry-specific behaviour charts configured for '{industry_id}'.")

    return {
        'available': len(charts) > 0 or len(activity_metrics) > 0,
        'industry': industry_id,
        'charts': charts,
        'activity_metrics': activity_metrics,
        'unavailable_notes': unavailable_notes,
    }


def build_analytics_summary(
    df,
    industry_id,
    dataset_id,
    bundle,
    y_series=None,
    campaign_scenarios=None,
):
    """
    Assemble the Phase 4A Advanced Analytics payload by reusing existing
    trained model metrics, SHAP/feature importance, CLV, RaR, segmentation,
    recommendations, and campaign comparisons without duplicating calculations.
    """
    summary = bundle.get('dataset_summary', {})
    y_series = _normalize_y(df.reset_index(drop=True), y_series)
    total_customers = int(summary.get('total_customers') or len(df))
    churn_rate = summary.get('churn_rate')
    if y_series is not None and len(y_series) > 0:
        churned_count = int((y_series == 1).sum())
        retained_count = int(len(y_series) - churned_count)
    elif churn_rate is not None:
        churned_count = int(round(total_customers * (float(churn_rate) / 100.0)))
        retained_count = max(0, total_customers - churned_count)
    else:
        churned_count = None
        retained_count = None

    segments = summary.get('customer_segments') or {}
    high_risk_count = segments.get('High')

    churn_analytics = {
        'total_customers': total_customers,
        'churn_rate': churn_rate,
        'average_risk': summary.get('average_risk'),
        'churned_count': churned_count,
        'retained_count': retained_count,
        'high_risk_count': high_risk_count,
        'churn_split': (
            [
                {'name': 'Retained / Non-Churn', 'value': retained_count},
                {'name': 'Churned', 'value': churned_count},
            ]
            if churned_count is not None and retained_count is not None
            else []
        ),
        'risk_distribution': [
            {'name': k, 'count': int(v)}
            for k, v in segments.items()
        ],
    }

    behaviour_analytics = compute_behaviour_analytics(df, industry_id, y_series=y_series)

    selected_model = bundle.get('selected_model')
    results = bundle.get('results', {})
    val_results = bundle.get('validation_results', {})
    model_insights = {
        'selected_model': selected_model,
        'selection_metric': bundle.get('selection_metric', 'roc_auc'),
        'selection_stage': bundle.get('selection_stage', 'validation'),
        'final_test_metrics': results.get(selected_model) if selected_model else None,
        'validation_comparison': [
            {'model': name, **vals} for name, vals in val_results.items()
        ],
        'feature_importance': bundle.get('top_shap_features') or bundle.get('feature_importance') or [],
        'label_source': (bundle.get('label_summary') or {}).get('label_source', 'explicit'),
        'excluded_leakage_columns': bundle.get('excluded_leakage_columns', []),
    }

    clv_analysis = summary.get('clv_analysis') or {'clv_available': False}
    rar_analysis = summary.get('rar_analysis') or {'revenue_at_risk_available': False}
    seg_analysis = summary.get('segmentation_analysis') or {'segmentation_available': False}
    rec_analysis = summary.get('recommendation_analysis') or {'recommendations_available': False}

    # Priority score distribution from segmentation's prioritized customers (top 50)
    priority_buckets = {'Critical (75–100)': 0, 'High (50–74)': 0, 'Moderate (25–49)': 0, 'Low (0–24)': 0}
    for c in seg_analysis.get('prioritized_customers', []):
        sc = c.get('prioritization_score')
        if sc is None:
            continue
        if sc >= 75:
            priority_buckets['Critical (75–100)'] += 1
        elif sc >= 50:
            priority_buckets['High (50–74)'] += 1
        elif sc >= 25:
            priority_buckets['Moderate (25–49)'] += 1
        else:
            priority_buckets['Low (0–24)'] += 1

    active_cur = summary.get('currency') or (summary.get('currency_context') or {}).get('display_currency')
    campaigns_cmp = compare_campaign_scenarios(campaign_scenarios or [], active_currency=active_cur)

    retention_analytics = {
        'segmentation': seg_analysis,
        'priority_distribution': [
            {'tier': k, 'count': v} for k, v in priority_buckets.items()
        ],
        'recommendations': rec_analysis,
        'campaign_comparison': campaigns_cmp,
    }

    return {
        'industry': industry_id,
        'dataset_id': dataset_id,
        'currency': active_cur,
        'currency_context': summary.get('currency_context') or clv_analysis.get('currency_context'),
        'churn_analytics': churn_analytics,
        'behaviour_analytics': behaviour_analytics,
        'model_insights': model_insights,
        'financial_analytics': {
            'clv_analysis': clv_analysis,
            'rar_analysis': rar_analysis,
        },
        'retention_analytics': retention_analytics,
    }
