from abc import ABC, abstractmethod


class BaseIndustryProfile(ABC):
    """Abstract contract that every industry churn profile must implement."""

    industry_id = ""
    display_name = ""
    monetary_column = None

    @abstractmethod
    def get_schema(self):
        """Return canonical schema definition for this industry."""

    @abstractmethod
    def clean_data(self, df):
        """Perform industry-specific data cleaning."""

    @abstractmethod
    def engineer_features(self, df):
        """Perform industry-specific feature engineering."""

    @abstractmethod
    def validate_prediction_input(self, raw_input_dict):
        """Validate and normalize single-customer input for prediction."""

    def get_field_aliases(self):
        """Return optional mapping from canonical field names to common alias lists."""
        return {}

    def get_supported_churn_rules(self):
        """Return list of configurable churn rule definitions supported by this industry."""
        return []

    def get_leakage_columns(self):
        """Return post-churn leakage column names to exclude from predictive features."""
        return []

    def check_input_warnings(self, validated_row):
        """Return non-blocking data consistency warnings for a customer record."""
        return []

    def get_retention_recommendations(self, is_churn, validated_row=None):
        """Return industry-appropriate retention recommendations."""
        return []
