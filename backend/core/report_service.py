import csv
import datetime
import io
import numpy as np
import pandas as pd

from core.analytics_service import build_analytics_summary
from core.clv_service import _find_id_column

REPORT_TYPES = {
    'customer_data': 'Customer Data Report',
    'model_performance': 'Model Performance Report',
    'retention_analytics': 'Customer Retention Analytics Report',
    'financial_impact': 'Financial Impact Report',
}

MONETARY_COLUMNS = {
    'Monthly Charges',
    'Total Charges',
    'avg_ride_fare',
    'total_spend',
    'avg_order_value',
    'monthly_fee',
}

FORMULA_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def sanitize_csv_cell(value):
    """
    Escape cell values to prevent spreadsheet formula injection while
    preserving numeric types and clean missing-value representation.
    """
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ''
    if isinstance(value, (int, float, np.integer, np.floating)):
        return value.item() if hasattr(value, 'item') else value
    text = str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return "'" + text
    return text


def format_indian_number(amount, decimals=2):
    """Format a number using Indian lakh/crore grouping (e.g., 1,41,67,223.51)."""
    if amount is None or not np.isfinite(float(amount)):
        return 'N/A'
    val = float(amount)
    neg = val < 0
    val = abs(val)
    rounded = f"{val:.{decimals}f}"
    if '.' in rounded:
        int_part, dec_part = rounded.split('.')
    else:
        int_part, dec_part = rounded, ''

    if len(int_part) > 3:
        last3 = int_part[-3:]
        rest = int_part[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        grouped = ','.join(reversed(groups)) + ',' + last3
    else:
        grouped = int_part

    out = f"{grouped}.{dec_part}" if decimals > 0 else grouped
    return f"-{out}" if neg else out


def format_inr_text(amount, cur_ctx, decimals=2, use_symbol=True):
    """
    Format monetary values strictly in INR when INR conversion is active.
    Never returns '$' or USD-denominated amounts.
    """
    if amount is None:
        return 'N/A'
    display_cur = (cur_ctx or {}).get('display_currency')
    if str(display_cur or '').upper() != 'INR':
        return 'INR Conversion Unavailable'
    prefix = '₹' if use_symbol else 'INR '
    return f"{prefix}{format_indian_number(amount, decimals=decimals)}"


def _risk_category_from_prob(prob_ratio):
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


def build_report_payload(
    report_type,
    df,
    industry_id,
    dataset_id,
    bundle,
    y_series=None,
    churn_probabilities=None,
    campaign_scenarios=None,
    max_customer_rows=500,
):
    """
    Build a structured, dataset-isolated report payload for one of the four
    supported RetainSense report types, using INR-only monetary formatting.
    """
    if report_type not in REPORT_TYPES:
        raise ValueError(f"Unsupported report_type '{report_type}'. Allowed: {list(REPORT_TYPES.keys())}")
    if df is None or len(df) == 0:
        raise ValueError("Cannot generate report: selected dataset contains 0 customer records.")

    analytics = build_analytics_summary(
        df=df,
        industry_id=industry_id,
        dataset_id=dataset_id,
        bundle=bundle,
        y_series=y_series,
        campaign_scenarios=campaign_scenarios,
    )
    cur_ctx = analytics.get('currency_context') or {}
    inr_ready = str(cur_ctx.get('display_currency') or '').upper() == 'INR'
    factor = float(cur_ctx.get('conversion_factor', 1.0)) if inr_ready else None

    generated_at = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    base_meta = {
        'report_type': report_type,
        'report_title': REPORT_TYPES[report_type],
        'generated_at': generated_at,
        'industry': industry_id,
        'dataset_id': dataset_id,
        'currency': 'INR' if inr_ready else None,
        'inr_ready': inr_ready,
        'currency_context': cur_ctx,
        'total_records': int(len(df)),
    }

    if report_type == 'customer_data':
        id_col = _find_id_column(df)
        excluded = set(bundle.get('excluded_leakage_columns', []))
        attr_cols = [c for c in df.columns if c != id_col and c not in excluded][:10]

        headers = ['Customer ID', 'Industry']
        for col in attr_cols:
            if col in MONETARY_COLUMNS:
                headers.append(f"{col} (INR)")
            else:
                headers.append(col)
        headers.extend(['Actual Churn Status', 'Predicted Churn Probability (%)', 'Risk Category'])

        y_arr = None
        if y_series is not None and len(y_series) == len(df):
            y_arr = np.asarray(y_series)
        p_arr = None
        if churn_probabilities is not None and len(churn_probabilities) == len(df):
            p_arr = np.asarray(churn_probabilities, dtype=float)

        rows = []
        limit = min(len(df), int(max_customer_rows))
        for i in range(limit):
            row_sr = df.iloc[i]
            cust_id = str(row_sr[id_col]) if id_col is not None and pd.notna(row_sr[id_col]) else f"ROW-{i + 1}"
            rec = [cust_id, industry_id]
            for col in attr_cols:
                val = row_sr[col]
                if col in MONETARY_COLUMNS:
                    num = pd.to_numeric(val, errors='coerce')
                    if pd.isna(num):
                        rec.append('N/A')
                    elif inr_ready and factor is not None:
                        rec.append(round(float(num) * factor, 2))
                    else:
                        rec.append('INR Conversion Unavailable')
                else:
                    rec.append('N/A' if pd.isna(val) else str(val))
            actual_str = ('Churned' if int(y_arr[i]) == 1 else 'Retained') if y_arr is not None else 'Unavailable'
            prob_val = round(float(p_arr[i]) * 100.0, 1) if p_arr is not None and np.isfinite(p_arr[i]) else None
            risk_cat = _risk_category_from_prob(p_arr[i]) if p_arr is not None else 'Unavailable'
            rec.extend([actual_str, prob_val if prob_val is not None else 'Unavailable', risk_cat])
            rows.append(rec)

        return {
            **base_meta,
            'summary': f"Customer-level export for {industry_id} ({dataset_id}) covering {limit} of {len(df)} records.",
            'kpis': [
                {'label': 'Total Records', 'value': len(df), 'type': 'observed'},
                {'label': 'Rows in Preview/Export', 'value': limit, 'type': 'observed'},
                {'label': 'Observed Churn Rate', 'value': f"{analytics['churn_analytics'].get('churn_rate', 'N/A')}%", 'type': 'observed'},
            ],
            'tables': [{'title': 'Customer Records', 'headers': headers, 'rows': rows}],
            'assumptions_and_limitations': [
                "Post-churn leakage columns are excluded from exported attributes.",
                "Monetary attributes are converted to INR (₹) when a manager-confirmed exchange rate is active; source data is preserved untouched.",
            ],
        }

    if report_type == 'model_performance':
        mi = analytics['model_insights']
        ft = mi.get('final_test_metrics') or {}
        val_rows = [
            [
                row.get('model'),
                row.get('roc_auc', 'N/A'),
                row.get('pr_auc', 'N/A'),
                row.get('accuracy', 'N/A'),
                row.get('precision', 'N/A'),
                row.get('recall', 'N/A'),
                row.get('f1', 'N/A'),
            ]
            for row in mi.get('validation_comparison', [])
        ]
        return {
            **base_meta,
            'summary': f"Model performance report for {mi.get('selected_model') or 'N/A'} selected on {mi.get('selection_stage', 'validation')} ({mi.get('selection_metric', 'roc_auc')}).",
            'kpis': [
                {'label': 'Selected Model', 'value': mi.get('selected_model') or 'N/A', 'type': 'model'},
                {'label': 'Test ROC-AUC', 'value': f"{ft.get('roc_auc', 'N/A')}%", 'type': 'observed'},
                {'label': 'Test Accuracy', 'value': f"{ft.get('accuracy', 'N/A')}%", 'type': 'observed'},
                {'label': 'Test Precision / Recall / F1', 'value': f"{ft.get('precision', 'N/A')}% / {ft.get('recall', 'N/A')}% / {ft.get('f1', 'N/A')}%", 'type': 'observed'},
            ],
            'tables': [
                {
                    'title': 'Held-Out Final Test Metrics (Selected Model)',
                    'headers': ['Model', 'Accuracy (%)', 'Precision (%)', 'Recall (%)', 'F1-Score (%)', 'ROC-AUC (%)'],
                    'rows': [[mi.get('selected_model') or 'N/A', ft.get('accuracy', 'N/A'), ft.get('precision', 'N/A'), ft.get('recall', 'N/A'), ft.get('f1', 'N/A'), ft.get('roc_auc', 'N/A')]],
                },
                {
                    'title': 'Validation Model Comparison',
                    'headers': ['Model', 'Val ROC-AUC (%)', 'Val PR-AUC (%)', 'Val Accuracy (%)', 'Val Precision (%)', 'Val Recall (%)', 'Val F1 (%)'],
                    'rows': val_rows,
                },
            ],
            'assumptions_and_limitations': [
                f"Label source: {mi.get('label_source', 'explicit')}.",
                "Models were compared and selected using validation metrics only; final test metrics are reported once on the untouched held-out test split.",
            ],
        }

    if report_type == 'retention_analytics':
        ret = analytics['retention_analytics']
        seg = ret.get('segmentation') or {}
        recs = ret.get('recommendations') or {}
        fi = analytics['model_insights'].get('feature_importance', [])

        risk_rows = [[r['name'], r['count']] for r in analytics['churn_analytics'].get('risk_distribution', [])]
        seg_rows = [[s['segment'], s['count'], f"{s['percentage']}%"] for s in seg.get('segment_counts', [])]
        fi_rows = [[f.get('feature'), f.get('importance')] for f in fi[:12]]
        rec_rows = [[cat, cnt] for cat, cnt in (recs.get('category_counts') or {}).items()]

        return {
            **base_meta,
            'summary': f"Retention analytics report covering risk distribution, value×risk segments, SHAP drivers, and recommendation categories.",
            'kpis': [
                {'label': 'Total Customers', 'value': analytics['churn_analytics']['total_customers'], 'type': 'observed'},
                {'label': 'High-Risk Customers', 'value': analytics['churn_analytics'].get('high_risk_count', 'N/A'), 'type': 'estimate'},
                {'label': 'Customers with Recommendations', 'value': recs.get('recommended_customer_count', 0), 'type': 'estimate'},
            ],
            'tables': [
                {'title': 'Customer Risk Distribution', 'headers': ['Risk Category', 'Customer Count'], 'rows': risk_rows},
                {'title': 'Customer Segments', 'headers': ['Segment', 'Count', 'Share (%)'], 'rows': seg_rows},
                {'title': 'Top Global Feature / SHAP Drivers', 'headers': ['Feature', 'Importance'], 'rows': fi_rows},
                {'title': 'Retention Recommendation Categories', 'headers': ['Category', 'Count'], 'rows': rec_rows},
            ],
            'assumptions_and_limitations': [
                "SHAP feature importance reflects statistical model attribution, not causal proof.",
                "Retention recommendations are decision-support suggestions based on observed attributes and predicted risk.",
            ],
        }

    # financial_impact
    clv = analytics['financial_analytics']['clv_analysis']
    rar = analytics['financial_analytics']['rar_analysis']
    cmp = analytics['retention_analytics']['campaign_comparison']

    hist_rev = clv.get('historical_summary', {}).get('total_historical_revenue') if clv.get('clv_available') else None
    fwd_clv = clv.get('forward_looking_summary', {}).get('total_forward_looking_clv') if clv.get('projected_clv_available') else None
    monthly_rar = rar.get('summary', {}).get('total_monthly_revenue_at_risk') if rar.get('revenue_at_risk_available') else None
    horizon_rar = rar.get('summary', {}).get('total_horizon_revenue_at_risk') if rar.get('horizon_exposure_available') else None

    tier_rows = [
        [t['tier'], t['customer_count'], format_inr_text(t['monthly_revenue_at_risk'], cur_ctx)]
        for t in (rar.get('risk_tier_exposure') or [])
    ]
    camp_rows = [
        [
            c['campaign_name'],
            c['target_segment'],
            c['targeted_customers'],
            format_inr_text(c['total_campaign_cost'], cur_ctx) if str(c.get('currency') or '').upper() == 'INR' else 'INR Conversion Unavailable',
            format_inr_text(c['expected_retained_contribution'], cur_ctx) if str(c.get('currency') or '').upper() == 'INR' else 'INR Conversion Unavailable',
            format_inr_text(c['net_expected_benefit'], cur_ctx) if str(c.get('currency') or '').upper() == 'INR' else 'INR Conversion Unavailable',
            f"{c['roi_pct']}%" if c.get('roi_pct') is not None else 'N/A',
            f"{c['break_even_success_rate_pct']}%" if c.get('break_even_success_rate_pct') is not None else 'N/A',
        ]
        for c in cmp.get('scenarios', [])
    ]

    return {
        **base_meta,
        'summary': "Financial impact report separating observed historical revenue from manager-confirmed forward-looking CLV, Revenue at Risk, and campaign scenario estimates in INR.",
        'kpis': [
            {'label': 'Observed Historical Revenue (Actual)', 'value': format_inr_text(hist_rev, cur_ctx) if hist_rev is not None else 'Unavailable', 'type': 'observed'},
            {'label': 'Monthly Revenue at Risk (Estimate)', 'value': format_inr_text(monthly_rar, cur_ctx) if monthly_rar is not None else 'Unavailable', 'type': 'estimate'},
            {'label': 'Forward Scenario CLV (Estimate)', 'value': format_inr_text(fwd_clv, cur_ctx) if fwd_clv is not None else 'Pending Confirmation', 'type': 'estimate'},
            {'label': 'Horizon Revenue at Risk (Estimate)', 'value': format_inr_text(horizon_rar, cur_ctx) if horizon_rar is not None else 'Pending Confirmation', 'type': 'estimate'},
        ],
        'tables': [
            {'title': 'Financial Summary (INR)', 'headers': ['Metric', 'Classification', 'Amount (INR)'], 'rows': [
                ['Total Historical Revenue', 'Observed Actual', format_inr_text(hist_rev, cur_ctx) if hist_rev is not None else 'Unavailable'],
                ['Monthly Revenue at Risk', 'Scenario Risk Estimate', format_inr_text(monthly_rar, cur_ctx) if monthly_rar is not None else 'Unavailable'],
                ['Total Forward-Looking CLV', 'Manager-Confirmed Scenario Estimate', format_inr_text(fwd_clv, cur_ctx) if fwd_clv is not None else 'Pending Confirmation'],
                ['Horizon Revenue at Risk', 'Manager-Confirmed Scenario Estimate', format_inr_text(horizon_rar, cur_ctx) if horizon_rar is not None else 'Pending Confirmation'],
            ]},
            {'title': 'Risk-Tier Financial Exposure', 'headers': ['Risk Tier', 'Customers', 'Monthly RaR (INR)'], 'rows': tier_rows},
            {'title': 'Campaign Cost-Benefit Scenarios (Scenario Estimates)', 'headers': ['Scenario', 'Segment', 'Targeted', 'Total Cost', 'Retained Contrib.', 'Net Benefit', 'ROI', 'Break-Even'], 'rows': camp_rows},
        ],
        'assumptions_and_limitations': [
            "Observed historical revenue is strictly separated from forward-looking CLV and Revenue at Risk estimates.",
            "All monetary figures are reported in INR (₹) using the manager-confirmed exchange rate; if unavailable, figures are marked 'INR Conversion Unavailable'.",
            *(clv.get('assumptions') or []),
        ],
    }


def report_payload_to_csv(report_payload):
    """Serialize a structured report payload to UTF-8 CSV with formula-injection protection."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(['RetainSense Report', sanitize_csv_cell(report_payload.get('report_title'))])
    writer.writerow(['Industry', sanitize_csv_cell(report_payload.get('industry'))])
    writer.writerow(['Dataset ID', sanitize_csv_cell(report_payload.get('dataset_id'))])
    writer.writerow(['Generated At', sanitize_csv_cell(report_payload.get('generated_at'))])
    writer.writerow(['Reporting Currency', sanitize_csv_cell(report_payload.get('currency') or 'INR Conversion Unavailable')])
    writer.writerow([])

    for tbl in report_payload.get('tables', []):
        writer.writerow([sanitize_csv_cell(tbl.get('title'))])
        writer.writerow([sanitize_csv_cell(h) for h in tbl.get('headers', [])])
        for r in tbl.get('rows', []):
            writer.writerow([sanitize_csv_cell(c) for c in r])
        writer.writerow([])

    return buf.getvalue()
