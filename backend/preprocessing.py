"""Backward-compatible wrapper delegating Telco preprocessing to industries.telco."""

from industries.telco import TelcoIndustryProfile, validate_billing_consistency

_telco_profile = TelcoIndustryProfile()


def load_dataset(file_path):
    """Load dataset from Excel file."""
    return _telco_profile.load_dataset(file_path)


def clean_data(df):
    """Perform initial Telco data cleaning."""
    return _telco_profile.clean_data(df)


def feature_engineering(df):
    """Create Telco engineered features."""
    return _telco_profile.engineer_features(df)


def preprocess_pipeline(file_path):
    """Full Telco preprocessing pipeline returning (X_encoded, y, feature_names, raw_df, cat_cols)."""
    return _telco_profile.preprocess_dataset(file_path)
