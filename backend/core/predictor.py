import time
import pandas as pd

from core.clv_service import INDUSTRY_CLV_CONFIG
from core.currency_service import convert_amount, resolve_currency_context
from core.evaluator import extract_positive_shap_values
from core.recommendation_service import generate_customer_recommendations


def format_feature_name(feature_name):
    """Format one-hot encoded or engineered feature names for readable display."""
    if '_' in feature_name:
        prefix, val = feature_name.split('_', 1)
        return f"{prefix}: {val}"
    return feature_name


def compute_customer_shap(explainer, X_single_scaled, feature_names):
    """
    Compute actual per-customer SHAP values for the positive (Churn) class
    and return top positive/negative contributions with non-causal explanation text.
    """
    if explainer is None:
        return (
            [],
            {'positive': [], 'negative': []},
            "Individual SHAP feature contributions are unavailable for the current model.",
        )

    try:
        raw_shap = explainer.shap_values(X_single_scaled)
        shap_row = extract_positive_shap_values(raw_shap)[0]

        pairs = [
            (feature_names[i], float(shap_row[i]))
            for i in range(min(len(feature_names), len(shap_row)))
        ]

        pos_sorted = sorted(
            [p for p in pairs if p[1] > 0],
            key=lambda x: x[1],
            reverse=True,
        )
        neg_sorted = sorted(
            [p for p in pairs if p[1] < 0],
            key=lambda x: x[1],
        )
        abs_sorted = sorted(pairs, key=lambda x: abs(x[1]), reverse=True)

        positive_list = [
            {
                'feature': format_feature_name(name),
                'raw_feature': name,
                'shap_value': round(val, 4),
            }
            for name, val in pos_sorted[:3]
        ]
        negative_list = [
            {
                'feature': format_feature_name(name),
                'raw_feature': name,
                'shap_value': round(val, 4),
            }
            for name, val in neg_sorted[:3]
        ]

        shap_features = [
            f"{format_feature_name(name)} ({'+' if val >= 0 else ''}{val:.3f})"
            for name, val in abs_sorted[:4]
        ]

        pos_summary = ", ".join(
            f"{item['feature']} (+{item['shap_value']:.3f})" for item in positive_list[:2]
        )
        neg_summary = ", ".join(
            f"{item['feature']} ({item['shap_value']:.3f})" for item in negative_list[:2]
        )

        parts = []
        if pos_summary:
            parts.append(f"features associated with higher predicted churn risk were {pos_summary}")
        if neg_summary:
            parts.append(f"features associated with lower predicted churn risk were {neg_summary}")

        if parts:
            explanation = "In this model prediction, " + "; while ".join(parts) + "."
        else:
            explanation = "No significant positive or negative SHAP feature contributions were observed for this prediction."

        return shap_features, {'positive': positive_list, 'negative': negative_list}, explanation
    except Exception as e:
        return [], {'positive': [], 'negative': []}, f"Unable to compute SHAP contributions: {str(e)}"


def predict_with_bundle(
    bundle,
    validated_row,
    feature_engineer_fn,
    monetary_column='Monthly Charges',
    warnings=None,
):
    """
    Run single-customer inference using a trained model bundle and an
    industry-specific feature engineering function.
    """
    t_start = time.time()
    model = bundle['best_model']
    scaler = bundle['scaler']
    dummy_cols = bundle['X_dummy_columns']
    explainer = bundle.get('explainer')
    model_name = bundle.get('selected_model', 'Unknown Model')

    df_single = pd.DataFrame([validated_row])
    df_engineered = feature_engineer_fn(df_single)
    df_encoded = pd.get_dummies(df_engineered)
    df_final = df_encoded.reindex(columns=dummy_cols, fill_value=0).astype(float)

    X_single_scaled = scaler.transform(df_final)

    proba = float(model.predict_proba(X_single_scaled)[0, 1])
    churn_pred = "Churn" if proba >= 0.5 else "No Churn"
    display_result = "Likely to Churn" if proba >= 0.5 else "Low Churn Risk"

    risk_score = int(round(proba * 100))
    confidence = round(abs(proba - 0.5) * 200, 1)

    if risk_score <= 25:
        risk_level = "Safe Customers"
    elif risk_score <= 50:
        risk_level = "Low Risk"
    elif risk_score <= 75:
        risk_level = "Medium Risk"
    else:
        risk_level = "High Risk"

    shap_factors, shap_contributions, explanation_text = compute_customer_shap(
        explainer, X_single_scaled, dummy_cols
    )

    industry_id = bundle.get('industry', 'telco')
    default_ds_cur = INDUSTRY_CLV_CONFIG.get(industry_id, {}).get('default_currency')
    cur_ctx = resolve_currency_context(
        dataset_currency=default_ds_cur,
        currency_config=bundle.get('currency_config'),
    )

    if monetary_column and monetary_column in validated_row:
        source_monthly = float(validated_row[monetary_column])
        monthly_charges = convert_amount(source_monthly, cur_ctx)
        revenue_at_risk = convert_amount(source_monthly * proba, cur_ctx)
        annual_revenue_at_risk = convert_amount(source_monthly * proba * 12, cur_ctx)
    else:
        monthly_charges = None
        revenue_at_risk = None
        annual_revenue_at_risk = None

    inference_time_ms = round((time.time() - t_start) * 1000, 1)

    return {
        'prediction': churn_pred,
        'displayResult': display_result,
        'probability': round(proba * 100, 1),
        'risk_score': risk_score,
        'risk_level': risk_level,
        'confidence': confidence,
        'currency': cur_ctx['display_currency'],
        'currency_context': cur_ctx,
        'revenue_at_risk': revenue_at_risk,
        'annual_revenue_at_risk': annual_revenue_at_risk,
        'monthly_charges': monthly_charges,
        'prediction_time': inference_time_ms,
        'model_used': model_name,
        'shap_features': shap_factors,
        'shap_contributions': shap_contributions,
        'explanation': explanation_text,
        'warnings': warnings or [],
        'customer_data': validated_row,
    }


def _validate_selected_prediction_input(raw_input_dict, selected_features, schema):
    """Validate prediction inputs restricted to the model's selected_raw_features."""
    import numpy as np

    if not isinstance(raw_input_dict, dict):
        raise ValueError("Request payload must be a JSON object.")

    cat_fields = schema.get('categorical_fields') or {}
    num_fields = set(schema.get('numeric_fields') or [])
    validated = {}

    missing = []
    for field in selected_features:
        val = raw_input_dict.get(field)
        if val is None or str(val).strip() == '':
            missing.append(field)
            continue
        if field in cat_fields:
            allowed = cat_fields[field]
            if val not in allowed and str(val) not in [str(a) for a in allowed]:
                raise ValueError(f"Invalid value '{val}' for '{field}'. Allowed values: {allowed}")
            validated[field] = val
        elif field in num_fields:
            try:
                num = float(val)
            except (TypeError, ValueError):
                raise ValueError(f"Field '{field}' must be a valid number.")
            if not np.isfinite(num) or num < 0:
                raise ValueError(f"Field '{field}' must be a non-negative finite number.")
            validated[field] = num
        else:
            try:
                num = float(val)
                validated[field] = num if np.isfinite(num) else str(val)
            except (TypeError, ValueError):
                validated[field] = str(val)

    if missing:
        raise ValueError(f"Missing required selected feature(s): {', '.join(missing)}")
    return validated


def predict_for_dataset(dataset_id, raw_input_dict):
    """
    Load the isolated model artifact for dataset_id, validate inputs against
    its industry profile, and return prediction + SHAP + industry recommendations.
    """
    from core.artifact_store import get_dataset_metadata, load_model_artifact
    from industries.registry import get_industry_profile

    metadata = get_dataset_metadata(dataset_id)
    industry_id = metadata['industry']
    profile = get_industry_profile(industry_id)
    bundle = load_model_artifact(industry_id, dataset_id)

    selected_raw = bundle.get('selected_raw_features') or bundle.get('expected_raw_features')
    schema = profile.get_schema()
    schema_required = set(schema.get('required_fields', []))
    if selected_raw and not schema_required.issubset(set(selected_raw)):
        validated_row = _validate_selected_prediction_input(raw_input_dict, selected_raw, schema)
    else:
        validated_row = profile.validate_prediction_input(raw_input_dict)
    warnings = profile.check_input_warnings(validated_row)

    result = predict_with_bundle(
        bundle=bundle,
        validated_row=validated_row,
        feature_engineer_fn=profile.engineer_features,
        monetary_column=profile.monetary_column,
        warnings=warnings,
    )
    result['industry'] = industry_id
    result['dataset_id'] = dataset_id

    proba_dec = result['probability'] / 100.0
    seg_label = 'High-Value, High-Risk' if proba_dec >= 0.50 else 'High-Value, Low-Risk'
    cust_id = raw_input_dict.get('Customer ID') or raw_input_dict.get('customer_id') or 'CUSTOMER'
    structured_recs = generate_customer_recommendations(
        customer_row=validated_row,
        industry_id=industry_id,
        churn_probability=proba_dec,
        segment=seg_label,
        customer_id=cust_id,
        shap_contributions=result.get('shap_contributions'),
        financial_context={'revenue_exposure': result.get('revenue_at_risk')},
    )
    result['recommendations'] = [
        {'title': r['action_type'], 'desc': r['suggested_action'], **r}
        for r in structured_recs
    ]
    return result
