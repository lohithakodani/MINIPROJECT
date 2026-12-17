import numpy as np
import pandas as pd

from industries.base import BaseIndustryProfile

RIDE_REQUIRED_NUMERIC = [
    'total_rides',
    'rides_last_30_days',
    'cancellation_rate',
    'avg_ride_fare',
    'customer_tenure_days',
]

RIDE_OPTIONAL_FIELDS = [
    'customer_id',
    'days_since_last_ride',
    'cancelled_rides',
    'avg_ride_distance',
    'customer_rating',
    'support_tickets',
    'promo_usage_rate',
]

RIDE_LEAKAGE_COLS = [
    'churn_date',
    'account_deleted_at',
    'deactivation_reason',
    'deactivation_date',
    'churn_reason',
    'churn_score',
]


class RideHailingIndustryProfile(BaseIndustryProfile):
    """Ride-hailing (Rapido-style) customer churn profile."""

    industry_id = "ride_hailing"
    display_name = "Ride-Hailing (Rapido-style)"
    monetary_column = "avg_ride_fare"

    def get_schema(self):
        return {
            'industry_id': self.industry_id,
            'display_name': self.display_name,
            'categorical_fields': {},
            'numeric_fields': RIDE_REQUIRED_NUMERIC,
            'optional_fields': RIDE_OPTIONAL_FIELDS,
            'leakage_columns': RIDE_LEAKAGE_COLS,
            'monetary_column': self.monetary_column,
            'financial_notes': 'Monthly revenue at risk is estimated from avg_ride_fare × rides_last_30_days × churn_probability when both fields are present.',
        }

    def get_field_aliases(self):
        return {
            'customer_id': ['Customer ID', 'CustomerID', 'rider_id', 'user_id'],
            'days_since_last_ride': ['recency_days', 'days_inactive', 'last_ride_days'],
            'total_rides': ['rides_count', 'trip_count', 'completed_rides'],
            'rides_last_30_days': ['recent_rides_30d', 'monthly_rides'],
            'cancellation_rate': ['cancel_rate', 'rider_cancellation_rate'],
            'cancelled_rides': ['canceled_rides', 'num_cancellations'],
            'avg_ride_fare': ['average_fare', 'avg_fare', 'mean_ride_fare'],
            'avg_ride_distance': ['avg_distance_km', 'average_distance'],
            'customer_tenure_days': ['tenure_days', 'account_age_days'],
            'customer_rating': ['avg_rating', 'rider_rating'],
            'support_tickets': ['tickets', 'complaints_count'],
            'promo_usage_rate': ['promo_ratio', 'discount_ride_ratio'],
        }

    def get_supported_churn_rules(self):
        return [
            {
                'rule_id': 'ride_hailing_inactivity_days',
                'rule_type': 'inactivity_threshold',
                'label': 'Days since last ride >= manager-confirmed inactivity threshold (temporary dormancy indicator)',
                'required_columns': ['days_since_last_ride'],
                'requires_confirmation': True,
                'suggested_example_threshold': 30,
            }
        ]

    def get_leakage_columns(self):
        return list(RIDE_LEAKAGE_COLS)

    def clean_data(self, df):
        df = df.copy()
        for col in RIDE_REQUIRED_NUMERIC + [
            'days_since_last_ride', 'cancelled_rides', 'avg_ride_distance',
            'customer_rating', 'support_tickets', 'promo_usage_rate',
        ]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
        return df

    def engineer_features(self, df):
        df = df.copy()
        if 'rides_last_30_days' in df.columns and 'total_rides' in df.columns:
            denom = np.maximum(df['total_rides'], 1)
            df['recent_ride_share'] = df['rides_last_30_days'] / denom

        if 'cancellation_rate' in df.columns:
            df['high_cancellation_flag'] = (df['cancellation_rate'] >= 0.25).astype(int)

        if 'avg_ride_fare' in df.columns and 'rides_last_30_days' in df.columns:
            df['estimated_monthly_spend'] = df['avg_ride_fare'] * df['rides_last_30_days']

        if 'customer_rating' in df.columns:
            df['low_rating_flag'] = ((df['customer_rating'] > 0) & (df['customer_rating'] < 3.8)).astype(int)

        if 'avg_ride_fare' in df.columns and 'avg_ride_distance' in df.columns:
            df['fare_per_km'] = np.where(
                df['avg_ride_distance'] > 0,
                df['avg_ride_fare'] / df['avg_ride_distance'],
                df['avg_ride_fare'],
            )
        return df

    def validate_prediction_input(self, raw_input_dict):
        if not isinstance(raw_input_dict, dict):
            raise ValueError("Request payload must be a JSON object.")

        missing = [
            f for f in RIDE_REQUIRED_NUMERIC
            if f not in raw_input_dict or raw_input_dict[f] is None or str(raw_input_dict[f]).strip() == ''
        ]
        if missing:
            raise ValueError(f"Missing required ride-hailing fields: {', '.join(missing)}")

        validated = {}
        for field in RIDE_REQUIRED_NUMERIC:
            try:
                num = float(raw_input_dict[field])
            except (TypeError, ValueError):
                raise ValueError(f"Field '{field}' must be a valid number.")
            if not np.isfinite(num) or num < 0:
                raise ValueError(f"Field '{field}' must be a non-negative finite number.")
            validated[field] = num

        for field in RIDE_OPTIONAL_FIELDS:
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
                {'title': 'Targeted Ride Pass Offer', 'desc': 'Offer a time-limited commuter pass or ride credit bundle for upcoming trips.'},
                {'title': 'Pickup & Cancellation Review', 'desc': 'Review recent cancelled rides and pickup wait times in the rider’s primary zone.'},
                {'title': 'Re-engagement Notification', 'desc': 'Send a personalized off-peak fare discount notification.'},
            ]
        return [
            {'title': 'Loyalty Ride Streak Reward', 'desc': 'Encourage continued usage with milestone ride rewards.'},
            {'title': 'Subscription Pass Upsell', 'desc': 'Offer a monthly ride-saver pass based on recent trip frequency.'},
        ]
