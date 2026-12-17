"""Backward-compatible wrapper delegating Telco prediction to core.predictor and industries.telco."""

from core.predictor import predict_with_bundle
from industries.registry import get_industry_profile
from industries.telco import REQUIRED_CATEGORICAL_FIELDS, REQUIRED_NUMERIC_FIELDS
from model import load_or_train_model


def predict_customer_risk(raw_input_dict):
    """
    Validate Telco customer inputs and run churn prediction + SHAP explanation
    using the saved Telco model bundle.
    """
    profile = get_industry_profile('telco')
    validated_row = profile.validate_prediction_input(raw_input_dict)
    warnings = profile.check_input_warnings(validated_row)
    bundle = load_or_train_model()

    return predict_with_bundle(
        bundle=bundle,
        validated_row=validated_row,
        feature_engineer_fn=profile.engineer_features,
        monetary_column=profile.monetary_column,
        warnings=warnings,
    )
