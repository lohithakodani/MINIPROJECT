import numpy as np
import pandas as pd

from industries.base import BaseIndustryProfile

ECOM_REQUIRED_NUMERIC = [
    'total_orders',
    'total_spend',
    'avg_order_value',
    'customer_tenure_days',
]

ECOM_OPTIONAL_FIELDS = [
    'customer_id',
    'days_since_last_order',
    'order_frequency',
    'returns_count',
    'cart_abandonment_rate',
    'discount_usage_rate',
    'support_tickets',
]

ECOM_LEAKAGE_COLS = [
    'churn_reason',
    'account_closed_date',
    'refund_closure_flag',
    'churn_date',
    'churn_score',
]


class EcommerceIndustryProfile(BaseIndustryProfile):
    """E-commerce customer orders and purchase-activity churn profile."""

    industry_id = "ecommerce"
    display_name = "E-Commerce"
    monetary_column = "avg_order_value"

    def get_schema(self):
        return {
            'industry_id': self.industry_id,
            'display_name': self.display_name,
            'categorical_fields': {},
            'numeric_fields': ECOM_REQUIRED_NUMERIC,
            'optional_fields': ECOM_OPTIONAL_FIELDS,
            'leakage_columns': ECOM_LEAKAGE_COLS,
            'monetary_column': self.monetary_column,
            'financial_notes': 'Monthly revenue at risk is estimated from (total_spend / tenure_months) × churn_probability when total_spend and customer_tenure_days are available.',
        }

    def get_field_aliases(self):
        return {
            'customer_id': ['Customer ID', 'CustomerID', 'shopper_id', 'user_id'],
            'days_since_last_order': ['recency', 'recency_days', 'days_since_purchase'],
            'total_orders': ['order_count', 'frequency', 'num_orders'],
            'order_frequency': ['orders_per_month', 'purchase_frequency'],
            'total_spend': ['monetary', 'total_spending', 'lifetime_spend'],
            'avg_order_value': ['aov', 'average_order_value', 'mean_order_value'],
            'customer_tenure_days': ['tenure_days', 'account_age_days'],
            'returns_count': ['returns', 'returned_orders'],
            'cart_abandonment_rate': ['cart_abandonment', 'abandonment_rate'],
            'discount_usage_rate': ['discount_usage', 'promo_order_ratio'],
            'support_tickets': ['tickets', 'customer_care_tickets'],
        }

    def get_supported_churn_rules(self):
        return [
            {
                'rule_id': 'ecommerce_inactivity_days',
                'rule_type': 'inactivity_threshold',
                'label': 'Days since last order >= manager-confirmed inactivity threshold (e.g., 90 days)',
                'required_columns': ['days_since_last_order'],
                'requires_confirmation': True,
                'suggested_example_threshold': 90,
            }
        ]

    def get_leakage_columns(self):
        return list(ECOM_LEAKAGE_COLS)

    def clean_data(self, df):
        df = df.copy()
        for col in ECOM_REQUIRED_NUMERIC + [
            'days_since_last_order', 'order_frequency', 'returns_count',
            'cart_abandonment_rate', 'discount_usage_rate', 'support_tickets',
        ]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
        return df

    def engineer_features(self, df):
        df = df.copy()
        if 'total_spend' in df.columns and 'total_orders' in df.columns:
            df['spend_per_order'] = np.where(
                df['total_orders'] > 0,
                df['total_spend'] / df['total_orders'],
                df['avg_order_value'] if 'avg_order_value' in df.columns else 0,
            )

        if 'total_spend' in df.columns and 'customer_tenure_days' in df.columns:
            tenure_months = np.maximum(df['customer_tenure_days'] / 30.0, 1.0)
            df['estimated_monthly_spend'] = df['total_spend'] / tenure_months

        if 'returns_count' in df.columns and 'total_orders' in df.columns:
            df['return_rate'] = np.where(
                df['total_orders'] > 0,
                df['returns_count'] / df['total_orders'],
                0.0,
            )

        if 'cart_abandonment_rate' in df.columns:
            df['high_abandonment_flag'] = (df['cart_abandonment_rate'] >= 0.5).astype(int)

        return df

    def validate_prediction_input(self, raw_input_dict):
        if not isinstance(raw_input_dict, dict):
            raise ValueError("Request payload must be a JSON object.")

        missing = [
            f for f in ECOM_REQUIRED_NUMERIC
            if f not in raw_input_dict or raw_input_dict[f] is None or str(raw_input_dict[f]).strip() == ''
        ]
        if missing:
            raise ValueError(f"Missing required e-commerce fields: {', '.join(missing)}")

        validated = {}
        for field in ECOM_REQUIRED_NUMERIC:
            try:
                num = float(raw_input_dict[field])
            except (TypeError, ValueError):
                raise ValueError(f"Field '{field}' must be a valid number.")
            if not np.isfinite(num) or num < 0:
                raise ValueError(f"Field '{field}' must be a non-negative finite number.")
            validated[field] = num

        for field in ECOM_OPTIONAL_FIELDS:
            if field == 'customer_id':
                continue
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
                {'title': 'Win-Back Voucher', 'desc': 'Send a time-bound category discount or free-shipping offer.'},
                {'title': 'Cart Recovery Outreach', 'desc': 'Trigger personalized reminders for recently viewed or abandoned items.'},
                {'title': 'Post-Return Follow-Up', 'desc': 'Review recent return or support interactions to resolve friction.'},
            ]
        return [
            {'title': 'Cross-Sell Recommendations', 'desc': 'Surface complementary products based on past purchase categories.'},
            {'title': 'VIP Loyalty Tier Invite', 'desc': 'Offer early access or loyalty points multiplier on next order.'},
        ]
