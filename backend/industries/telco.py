import os
import numpy as np
import pandas as pd

from industries.base import BaseIndustryProfile

REQUIRED_CATEGORICAL_FIELDS = {
    'Gender': ['Female', 'Male'],
    'Senior Citizen': ['No', 'Yes', 0, 1, '0', '1'],
    'Partner': ['No', 'Yes'],
    'Dependents': ['No', 'Yes'],
    'Phone Service': ['No', 'Yes'],
    'Multiple Lines': ['No', 'No phone service', 'Yes'],
    'Internet Service': ['DSL', 'Fiber optic', 'No'],
    'Online Security': ['No', 'No internet service', 'Yes'],
    'Online Backup': ['No', 'No internet service', 'Yes'],
    'Device Protection': ['No', 'No internet service', 'Yes'],
    'Tech Support': ['No', 'No internet service', 'Yes'],
    'Streaming TV': ['No', 'No internet service', 'Yes'],
    'Streaming Movies': ['No', 'No internet service', 'Yes'],
    'Contract': ['Month-to-month', 'One year', 'Two year'],
    'Paperless Billing': ['No', 'Yes'],
    'Payment Method': [
        'Bank transfer (automatic)',
        'Credit card (automatic)',
        'Electronic check',
        'Mailed check',
    ],
}

REQUIRED_NUMERIC_FIELDS = ['Tenure Months', 'Monthly Charges', 'Total Charges']

TELCO_DROP_COLS = [
    'CustomerID', 'Count', 'Country', 'State', 'City', 'Zip Code',
    'Lat Long', 'Latitude', 'Longitude', 'Churn Score', 'CLTV',
    'Churn Reason', 'Churn Label',
]

TELCO_SERVICE_COLS = [
    'Phone Service', 'Multiple Lines', 'Internet Service',
    'Online Security', 'Online Backup', 'Device Protection',
    'Tech Support', 'Streaming TV', 'Streaming Movies',
]


class TelcoIndustryProfile(BaseIndustryProfile):
    """IBM Telco customer churn profile."""

    industry_id = "telco"
    display_name = "Telecommunications (IBM Telco)"
    monetary_column = "Monthly Charges"

    def get_schema(self):
        return {
            'industry_id': self.industry_id,
            'display_name': self.display_name,
            'target_column': 'Churn Value',
            'categorical_fields': REQUIRED_CATEGORICAL_FIELDS,
            'numeric_fields': REQUIRED_NUMERIC_FIELDS,
            'optional_fields': ['Customer ID'],
            'leakage_columns': ['Churn Score', 'CLTV', 'Churn Reason', 'Churn Label'],
            'monetary_column': self.monetary_column,
        }

    def get_field_aliases(self):
        return {
            'Customer ID': ['customer_id', 'CustomerID', 'cust_id'],
            'Senior Citizen': ['SeniorCitizen', 'is_senior'],
            'Tenure Months': ['tenure', 'Tenure', 'tenure_months'],
            'Phone Service': ['PhoneService', 'phone_service'],
            'Multiple Lines': ['MultipleLines', 'multiple_lines'],
            'Internet Service': ['InternetService', 'internet_service'],
            'Online Security': ['OnlineSecurity', 'online_security'],
            'Online Backup': ['OnlineBackup', 'online_backup'],
            'Device Protection': ['DeviceProtection', 'device_protection'],
            'Tech Support': ['TechSupport', 'tech_support'],
            'Streaming TV': ['StreamingTV', 'streaming_tv'],
            'Streaming Movies': ['StreamingMovies', 'streaming_movies'],
            'Paperless Billing': ['PaperlessBilling', 'paperless_billing'],
            'Payment Method': ['PaymentMethod', 'payment_method'],
            'Monthly Charges': ['MonthlyCharges', 'monthly_charges'],
            'Total Charges': ['TotalCharges', 'total_charges'],
        }

    def get_supported_churn_rules(self):
        return [
            {
                'rule_id': 'telco_inactivity_days',
                'rule_type': 'inactivity_threshold',
                'label': 'Days since last account/usage activity >= threshold',
                'required_columns': ['days_since_last_activity'],
                'requires_confirmation': True,
            }
        ]

    def get_leakage_columns(self):
        return ['Churn Score', 'CLTV', 'Churn Reason', 'Churn Label']

    def load_dataset(self, file_path):
        """Load dataset from Excel file."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Dataset not found at path: {file_path}")
        return pd.read_excel(file_path)

    def clean_data(self, df):
        """
        Perform initial Telco data cleaning:
        - Remove duplicate records
        - Drop irrelevant ID and location/target-leakage columns
        - Handle missing values in Total Charges, Monthly Charges, Tenure Months
        """
        df = df.copy()
        df = df.drop_duplicates()

        df = df.drop(columns=[c for c in TELCO_DROP_COLS if c in df.columns])

        if 'Total Charges' in df.columns:
            df['Total Charges'] = pd.to_numeric(df['Total Charges'], errors='coerce').fillna(0)
        if 'Monthly Charges' in df.columns:
            df['Monthly Charges'] = pd.to_numeric(df['Monthly Charges'], errors='coerce').fillna(0)
        if 'Tenure Months' in df.columns:
            df['Tenure Months'] = pd.to_numeric(df['Tenure Months'], errors='coerce').fillna(0)

        if 'Senior Citizen' in df.columns:
            df['Senior Citizen'] = (
                df['Senior Citizen']
                .map({'Yes': 1, 'No': 0, 1: 1, 0: 0})
                .fillna(0)
                .astype(int)
            )

        return df

    def engineer_features(self, df):
        """
        Create Telco engineered features:
        1. Tenure Group
        2. Monthly Charges Bucket
        3. Total Charges Bucket
        4. Contract Risk Flag (Month-to-month = 1, else 0)
        5. Payment Method Risk (Electronic check = 1, else 0)
        6. Service Count (Sum of active services)
        7. Average Monthly Spend (Total Charges / Tenure Months)
        8. Long-Term Customer Flag (Tenure > 24 = 1, else 0)
        """
        df = df.copy()

        if 'Tenure Months' in df.columns:
            df['Tenure Group'] = pd.cut(
                df['Tenure Months'],
                bins=[-1, 12, 24, 48, 60, np.inf],
                labels=['0-12m', '13-24m', '25-48m', '49-60m', '>60m'],
            ).astype(str)

        if 'Monthly Charges' in df.columns:
            df['Monthly Charges Bucket'] = pd.cut(
                df['Monthly Charges'],
                bins=[-1, 35, 70, 100, np.inf],
                labels=['Low', 'Medium', 'High', 'Very High'],
            ).astype(str)

        if 'Total Charges' in df.columns:
            df['Total Charges Bucket'] = pd.cut(
                df['Total Charges'],
                bins=[-1, 1000, 2500, 5000, np.inf],
                labels=['Low', 'Medium', 'High', 'Very High'],
            ).astype(str)

        if 'Contract' in df.columns:
            df['Contract Risk Flag'] = (df['Contract'] == 'Month-to-month').astype(int)
        else:
            df['Contract Risk Flag'] = 0

        if 'Payment Method' in df.columns:
            df['Payment Method Risk'] = (df['Payment Method'] == 'Electronic check').astype(int)
        else:
            df['Payment Method Risk'] = 0

        def count_services(row):
            cnt = 0
            for col in TELCO_SERVICE_COLS:
                if col in row and row[col] in ['Yes', 'DSL', 'Fiber optic']:
                    cnt += 1
            return cnt

        df['Service Count'] = df.apply(count_services, axis=1)

        if 'Total Charges' in df.columns and 'Tenure Months' in df.columns:
            df['Average Monthly Spend'] = np.where(
                df['Tenure Months'] > 0,
                df['Total Charges'] / df['Tenure Months'],
                df['Monthly Charges'],
            )

        if 'Tenure Months' in df.columns:
            df['Long-Term Customer Flag'] = (df['Tenure Months'] > 24).astype(int)
        else:
            df['Long-Term Customer Flag'] = 0

        return df

    def preprocess_dataset(self, file_path):
        """Load, clean, feature-engineer, and one-hot encode the Telco dataset."""
        raw_df = self.load_dataset(file_path)
        cleaned_df = self.clean_data(raw_df)
        engineered_df = self.engineer_features(cleaned_df)

        target_col = 'Churn Value'
        if target_col not in engineered_df.columns:
            raise ValueError(f"Target column '{target_col}' missing from dataset")

        y = engineered_df[target_col].values
        X_df = engineered_df.drop(columns=[target_col])

        cat_cols = X_df.select_dtypes(include=['object', 'category']).columns.tolist()
        X_encoded = pd.get_dummies(X_df, columns=cat_cols, drop_first=True)
        feature_names = list(X_encoded.columns)

        return X_encoded, y, feature_names, raw_df, cat_cols

    def validate_prediction_input(self, raw_input_dict):
        """
        Validate that all 19 required Telco features are provided and valid.
        Raises ValueError if any required field is missing or invalid.
        """
        if not isinstance(raw_input_dict, dict):
            raise ValueError("Request payload must be a JSON object.")

        all_required = list(REQUIRED_CATEGORICAL_FIELDS.keys()) + REQUIRED_NUMERIC_FIELDS
        missing = [
            field for field in all_required
            if field not in raw_input_dict
            or raw_input_dict[field] is None
            or str(raw_input_dict[field]).strip() == ''
        ]
        if missing:
            raise ValueError(f"Missing required customer fields: {', '.join(missing)}")

        for field, allowed in REQUIRED_CATEGORICAL_FIELDS.items():
            val = raw_input_dict[field]
            if val not in allowed:
                raise ValueError(f"Invalid value '{val}' for '{field}'. Allowed values: {allowed}")

        numeric_values = {}
        for field in REQUIRED_NUMERIC_FIELDS:
            try:
                num = float(raw_input_dict[field])
            except (TypeError, ValueError):
                raise ValueError(f"Field '{field}' must be a valid number.")
            if not np.isfinite(num) or num < 0:
                raise ValueError(f"Field '{field}' must be a non-negative finite number.")
            numeric_values[field] = num

        return {
            'Gender': raw_input_dict['Gender'],
            'Senior Citizen': 1 if raw_input_dict['Senior Citizen'] in ['Yes', 1, '1'] else 0,
            'Partner': raw_input_dict['Partner'],
            'Dependents': raw_input_dict['Dependents'],
            'Tenure Months': numeric_values['Tenure Months'],
            'Phone Service': raw_input_dict['Phone Service'],
            'Multiple Lines': raw_input_dict['Multiple Lines'],
            'Internet Service': raw_input_dict['Internet Service'],
            'Online Security': raw_input_dict['Online Security'],
            'Online Backup': raw_input_dict['Online Backup'],
            'Device Protection': raw_input_dict['Device Protection'],
            'Tech Support': raw_input_dict['Tech Support'],
            'Streaming TV': raw_input_dict['Streaming TV'],
            'Streaming Movies': raw_input_dict['Streaming Movies'],
            'Contract': raw_input_dict['Contract'],
            'Paperless Billing': raw_input_dict['Paperless Billing'],
            'Payment Method': raw_input_dict['Payment Method'],
            'Monthly Charges': numeric_values['Monthly Charges'],
            'Total Charges': numeric_values['Total Charges'],
        }

    def check_input_warnings(self, validated_row):
        """Check Tenure Months, Monthly Charges, and Total Charges for suspicious combinations."""
        return validate_billing_consistency(
            validated_row['Tenure Months'],
            validated_row['Monthly Charges'],
            validated_row['Total Charges'],
        )

    def get_retention_recommendations(self, is_churn, validated_row=None):
        """Return Telco-specific retention recommendations."""
        if is_churn:
            return [
                {'title': 'Offer Annual Contract', 'desc': 'Provide 15% discount for upgrading from month-to-month to 1-year contract.'},
                {'title': 'Provide Loyalty Discount', 'desc': 'Apply a ₹500/month loyalty credit for the next 6 billing cycles.'},
                {'title': 'Bundle Internet Services', 'desc': 'Offer free streaming or device protection upgrade to increase stickiness.'},
                {'title': 'Priority Customer Support', 'desc': 'Flag account for VIP customer care outreach within 48 hours.'},
                {'title': 'Send Retention Email Campaign', 'desc': 'Trigger automated personalized retention offer email sequence.'},
            ]
        return [
            {'title': 'Upsell Premium Add-ons', 'desc': 'Customer is stable; offer tech support or security add-on package.'},
            {'title': 'Contract Renewal Incentive', 'desc': 'Offer early renewal rewards ahead of contract expiration.'},
            {'title': 'Standard Customer Care', 'desc': 'Maintain regular service satisfaction surveys.'},
        ]


def validate_billing_consistency(tenure_months, monthly_charges, total_charges):
    """
    Check Tenure Months, Monthly Charges, and Total Charges for clearly suspicious
    combinations and return human-readable warning messages without rejecting
    legitimate billing variations (e.g., discounts, plan changes, or promo credits).
    """
    warnings = []

    if tenure_months == 0 and total_charges > 0:
        warnings.append(
            "Tenure Months is 0, but Total Charges is greater than 0. Verify if initial setup or advance billing applies."
        )
    if tenure_months >= 1 and monthly_charges > 0 and total_charges == 0:
        warnings.append(
            "Customer has active tenure and positive Monthly Charges, but Total Charges is 0."
        )
    if tenure_months >= 2 and monthly_charges > 0 and 0 < total_charges < (monthly_charges * 0.5):
        warnings.append(
            "Total Charges is unusually low compared to Monthly Charges and Tenure Months."
        )
    if tenure_months >= 1 and monthly_charges == 0 and total_charges > 0:
        warnings.append(
            "Monthly Charges is 0 while Total Charges is positive. Verify if the plan was recently discounted or paused."
        )
    if tenure_months >= 1 and monthly_charges > 0 and total_charges > (monthly_charges * tenure_months * 2.5 + 100):
        warnings.append(
            "Total Charges is unusually high compared to Monthly Charges × Tenure Months (more than 2.5× expected)."
        )

    return warnings
