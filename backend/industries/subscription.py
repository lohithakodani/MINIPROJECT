import numpy as np
import pandas as pd

from industries.base import BaseIndustryProfile

SUB_REQUIRED_CATEGORICAL = {
    'plan_tier': ['Basic', 'Standard', 'Premium', 'Enterprise'],
    'billing_cycle': ['Monthly', 'Quarterly', 'Annual'],
}

SUB_REQUIRED_NUMERIC = [
    'subscription_tenure_months',
    'monthly_fee',
    'usage_frequency',
    'failed_payments',
]

SUB_OPTIONAL_FIELDS = [
    'customer_id',
    'subscription_status',
    'days_to_expiry',
    'cancellation_requested',
    'auto_renew',
    'support_tickets',
    'product_adoption_score',
]

SUB_LEAKAGE_COLS = [
    'cancellation_date',
    'cancellation_reason',
    'churn_score',
    'churn_date',
    'account_closed_date',
]


class SubscriptionIndustryProfile(BaseIndustryProfile):
    """Subscription services (OTT and SaaS) customer churn profile."""

    industry_id = "subscription"
    display_name = "Subscription Services (OTT / SaaS)"
    monetary_column = "monthly_fee"

    def get_schema(self):
        return {
            'industry_id': self.industry_id,
            'display_name': self.display_name,
            'categorical_fields': SUB_REQUIRED_CATEGORICAL,
            'numeric_fields': SUB_REQUIRED_NUMERIC,
            'optional_fields': SUB_OPTIONAL_FIELDS,
            'leakage_columns': SUB_LEAKAGE_COLS,
            'monetary_column': self.monetary_column,
            'financial_notes': 'Monthly revenue at risk is estimated from monthly_fee × churn_probability when monthly_fee is available.',
        }

    def get_field_aliases(self):
        return {
            'customer_id': ['Customer ID', 'CustomerID', 'subscriber_id', 'account_id'],
            'plan_tier': ['plan', 'tier', 'subscription_plan'],
            'billing_cycle': ['billing_period', 'cycle', 'payment_interval'],
            'subscription_tenure_months': ['tenure_months', 'subscription_tenure', 'months_subscribed'],
            'monthly_fee': ['mrr', 'subscription_fee', 'monthly_price'],
            'usage_frequency': ['login_frequency', 'sessions_30d', 'watch_hours_30d'],
            'failed_payments': ['payment_failures', 'dunning_count'],
            'subscription_status': ['status', 'account_status'],
            'days_to_expiry': ['days_until_renewal', 'expiry_days'],
            'cancellation_requested': ['cancel_requested', 'non_renewal_flag'],
            'auto_renew': ['auto_renewal', 'is_auto_renew'],
            'support_tickets': ['tickets', 'helpdesk_tickets'],
            'product_adoption_score': ['adoption_score', 'feature_adoption'],
        }

    def get_supported_churn_rules(self):
        return [
            {
                'rule_id': 'subscription_status_or_expiry',
                'rule_type': 'status_or_expiry',
                'label': 'Confirmed cancellation/expiry status (Active accounts with auto_renew=False are NOT marked churned)',
                'required_columns': ['subscription_status'],
                'requires_confirmation': True,
            }
        ]

    def get_leakage_columns(self):
        return list(SUB_LEAKAGE_COLS)

    def clean_data(self, df):
        df = df.copy()
        for col in SUB_REQUIRED_NUMERIC + ['days_to_expiry', 'support_tickets', 'product_adoption_score']:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
        return df

    def engineer_features(self, df):
        df = df.copy()
        if 'billing_cycle' in df.columns:
            df['is_monthly_billing'] = (df['billing_cycle'].astype(str).str.lower() == 'monthly').astype(int)
        if 'failed_payments' in df.columns:
            df['payment_risk_flag'] = (df['failed_payments'] > 0).astype(int)
        if 'monthly_fee' in df.columns and 'subscription_tenure_months' in df.columns:
            df['estimated_total_paid'] = df['monthly_fee'] * df['subscription_tenure_months']
        if 'usage_frequency' in df.columns:
            df['low_usage_flag'] = (df['usage_frequency'] <= 2).astype(int)
        return df

    def validate_prediction_input(self, raw_input_dict):
        if not isinstance(raw_input_dict, dict):
            raise ValueError("Request payload must be a JSON object.")

        all_required = list(SUB_REQUIRED_CATEGORICAL.keys()) + SUB_REQUIRED_NUMERIC
        missing = [
            f for f in all_required
            if f not in raw_input_dict or raw_input_dict[f] is None or str(raw_input_dict[f]).strip() == ''
        ]
        if missing:
            raise ValueError(f"Missing required subscription fields: {', '.join(missing)}")

        validated = {}
        for field, allowed in SUB_REQUIRED_CATEGORICAL.items():
            val = raw_input_dict[field]
            if val not in allowed:
                raise ValueError(f"Invalid value '{val}' for '{field}'. Allowed values: {allowed}")
            validated[field] = val

        for field in SUB_REQUIRED_NUMERIC:
            try:
                num = float(raw_input_dict[field])
            except (TypeError, ValueError):
                raise ValueError(f"Field '{field}' must be a valid number.")
            if not np.isfinite(num) or num < 0:
                raise ValueError(f"Field '{field}' must be a non-negative finite number.")
            validated[field] = num

        for field in ['support_tickets', 'product_adoption_score']:
            if field in raw_input_dict and raw_input_dict[field] not in (None, ''):
                try:
                    num = float(raw_input_dict[field])
                except (TypeError, ValueError):
                    raise ValueError(f"Optional field '{field}' must be a valid number.")
                if not np.isfinite(num) or num < 0:
                    raise ValueError(f"Optional field '{field}' must be a non-negative finite number.")
                validated[field] = num

        return validated

    def get_retention_recommendations(self, is_churn, validated_row=None):
        if is_churn:
            return [
                {'title': 'Annual Plan Conversion Offer', 'desc': 'Offer a discounted annual upgrade or pause-plan option instead of cancellation.'},
                {'title': 'Payment Recovery Outreach', 'desc': 'If failed payments occurred, trigger automated card-update reminder.'},
                {'title': 'Onboarding & Adoption Check-In', 'desc': 'Share curated content or key feature walkthroughs to boost engagement.'},
            ]
        return [
            {'title': 'Tier Expansion Opportunity', 'desc': 'Account shows steady engagement; offer premium tier or add-on seats.'},
            {'title': 'Renewal Appreciation', 'desc': 'Maintain regular product updates and loyalty perks.'},
        ]
