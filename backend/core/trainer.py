import os
import time
import joblib
import numpy as np
from imblearn.over_sampling import SMOTE
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

try:
    from xgboost import XGBClassifier
except ImportError:
    XGBClassifier = None

from core.evaluator import (
    build_shap_explainer_and_importance,
    compute_dataset_risk_summary,
    evaluate_models,
    select_best_model,
)


def _should_apply_smote(y_train):
    """Apply SMOTE only when there are at least 6 minority samples and class imbalance exists."""
    unique, counts = np.unique(y_train, return_counts=True)
    if len(unique) < 2:
        return False
    min_count = int(np.min(counts))
    max_count = int(np.max(counts))
    return min_count >= 6 and min_count < max_count


XGBOOST_CANDIDATE_PARAMS = [
    {'n_estimators': 150, 'max_depth': 5, 'learning_rate': 0.08, 'subsample': 0.8, 'colsample_bytree': 0.8, 'min_child_weight': 1, 'reg_alpha': 0.0, 'reg_lambda': 1.0},
    {'n_estimators': 200, 'max_depth': 3, 'learning_rate': 0.05, 'subsample': 0.8, 'colsample_bytree': 0.8, 'min_child_weight': 3, 'reg_alpha': 0.1, 'reg_lambda': 2.0},
    {'n_estimators': 250, 'max_depth': 3, 'learning_rate': 0.04, 'subsample': 0.85, 'colsample_bytree': 0.75, 'min_child_weight': 5, 'reg_alpha': 0.5, 'reg_lambda': 5.0},
    {'n_estimators': 200, 'max_depth': 4, 'learning_rate': 0.05, 'subsample': 0.8, 'colsample_bytree': 0.8, 'min_child_weight': 3, 'reg_alpha': 0.2, 'reg_lambda': 2.0},
    {'n_estimators': 250, 'max_depth': 4, 'learning_rate': 0.03, 'subsample': 0.75, 'colsample_bytree': 0.75, 'min_child_weight': 5, 'reg_alpha': 1.0, 'reg_lambda': 5.0},
    {'n_estimators': 300, 'max_depth': 2, 'learning_rate': 0.05, 'subsample': 0.8, 'colsample_bytree': 0.8, 'min_child_weight': 3, 'reg_alpha': 0.5, 'reg_lambda': 2.0},
    {'n_estimators': 200, 'max_depth': 2, 'learning_rate': 0.08, 'subsample': 0.9, 'colsample_bytree': 0.85, 'min_child_weight': 2, 'reg_alpha': 0.1, 'reg_lambda': 1.0},
    {'n_estimators': 250, 'max_depth': 3, 'learning_rate': 0.05, 'subsample': 0.85, 'colsample_bytree': 0.65, 'min_child_weight': 4, 'reg_alpha': 0.5, 'reg_lambda': 3.0},
]


def _build_xgboost_model(params):
    """Instantiate XGBClassifier with the given hyperparameters."""
    if XGBClassifier is None:
        return None
    return XGBClassifier(
        **params,
        random_state=42,
        eval_metric='logloss',
    )


def _tune_xgboost_on_validation(X_train_res, y_train_res, X_val_scaled, y_val, selection_metric='roc_auc'):
    """
    Tune XGBoost strictly using the training and validation partitions (never test data).
    Returns (best_fitted_xgb, best_params, tuning_info).
    """
    if XGBClassifier is None:
        return None, None, {
            'enabled': False,
            'available': False,
            'reason': 'xgboost dependency is not installed in this environment.',
        }

    best_model = None
    best_params = None
    best_score = float('-inf')

    for params in XGBOOST_CANDIDATE_PARAMS:
        candidate = _build_xgboost_model(params)
        candidate.fit(X_train_res, y_train_res)
        val_metrics, _ = evaluate_models({'XGBoost Classifier': candidate}, X_val_scaled, y_val)
        score = val_metrics['XGBoost Classifier'].get(selection_metric)
        if isinstance(score, (int, float)) and np.isfinite(score) and score > best_score:
            best_score = score
            best_model = candidate
            best_params = dict(params)

    if best_params is None:
        best_params = dict(XGBOOST_CANDIDATE_PARAMS[0])
        best_model = _build_xgboost_model(best_params)
        best_model.fit(X_train_res, y_train_res)

    return best_model, best_params, {
        'enabled': True,
        'available': True,
        'strategy': 'validation_candidate_search',
        'candidates_evaluated': len(XGBOOST_CANDIDATE_PARAMS),
        'selection_metric': selection_metric,
        'best_validation_score': best_score if np.isfinite(best_score) else None,
        'best_params': best_params,
        'baseline_params': dict(XGBOOST_CANDIDATE_PARAMS[0]),
    }


def _build_single_model(model_name, xgb_params=None):
    """Instantiate a fresh un-fitted instance of the requested model."""
    if model_name == 'Logistic Regression':
        return LogisticRegression(max_iter=1000, random_state=42, C=0.1)
    if model_name == 'Random Forest':
        return RandomForestClassifier(n_estimators=100, max_depth=8, random_state=42)
    if model_name == 'XGBoost Classifier':
        if XGBClassifier is None:
            raise ImportError("xgboost dependency is not installed in this environment.")
        return _build_xgboost_model(xgb_params or XGBOOST_CANDIDATE_PARAMS[0])
    raise ValueError(f"Unknown model name: '{model_name}'")


def train_churn_bundle(
    X_encoded,
    y,
    feature_names,
    raw_df,
    cat_cols,
    selection_metric='roc_auc',
    industry='telco',
    dataset_id='ibm_telco_default',
    dataset_version='1.0',
    model_version='1.0',
    monetary_column='Monthly Charges',
    model_file_path=None,
    source_df=None,
    clv_config=None,
    segmentation_config=None,
    currency_config=None,
):
    """
    Execute the industry-agnostic ML training pipeline with strict train/val/test separation:
    1. Stratified 60% train / 20% validation / 20% final test split
    2. Selection stage: fit scaler & conditional SMOTE on 60% train only; select best model on 20% validation
    3. Final stage: fit scaler & conditional SMOTE on 80% (train+val) only; evaluate once on untouched 20% test set
    4. Compute SHAP explainer, global importance, and dataset summary
    5. Optionally save bundle to disk
    """
    t_start = time.time()

    # Step 1: Carve out untouched 20% final test set
    X_train_full, X_test, y_train_full, y_test = train_test_split(
        X_encoded, y, test_size=0.2, random_state=42, stratify=y
    )

    # Step 2: Split remaining 80% into 60% train and 20% validation (0.25 * 0.80 = 0.20)
    X_train, X_val, y_train, y_val = train_test_split(
        X_train_full, y_train_full, test_size=0.25, random_state=42, stratify=y_train_full
    )

    # --- VALIDATION / MODEL SELECTION STAGE (X_test is NOT touched) ---
    val_scaler = StandardScaler()
    X_train_scaled = val_scaler.fit_transform(X_train)
    X_val_scaled = val_scaler.transform(X_val)

    val_smote_applied = False
    if _should_apply_smote(y_train):
        val_smote = SMOTE(random_state=42)
        X_train_res, y_train_res = val_smote.fit_resample(X_train_scaled, y_train)
        val_smote_applied = True
    else:
        X_train_res, y_train_res = X_train_scaled, y_train

    val_fitted_models = {}
    for name in ('Logistic Regression', 'Random Forest'):
        m = _build_single_model(name)
        m.fit(X_train_res, y_train_res)
        val_fitted_models[name] = m

    tuned_xgb, best_xgb_params, xgb_tuning_info = _tune_xgboost_on_validation(
        X_train_res, y_train_res, X_val_scaled, y_val, selection_metric=selection_metric
    )
    if tuned_xgb is not None:
        val_fitted_models['XGBoost Classifier'] = tuned_xgb

    validation_results, _ = evaluate_models(val_fitted_models, X_val_scaled, y_val)
    best_model_name = select_best_model(validation_results, metric=selection_metric)

    # --- FINAL MODEL FIT & UNTOUCHED TEST EVALUATION STAGE ---
    scaler = StandardScaler()
    X_train_full_scaled = scaler.fit_transform(X_train_full)
    X_test_scaled = scaler.transform(X_test)

    smote_applied = False
    if _should_apply_smote(y_train_full):
        smote = SMOTE(random_state=42)
        X_train_full_res, y_train_full_res = smote.fit_resample(X_train_full_scaled, y_train_full)
        smote_applied = True
    else:
        X_train_full_res, y_train_full_res = X_train_full_scaled, y_train_full

    best_model = _build_single_model(best_model_name, xgb_params=best_xgb_params)
    best_model.fit(X_train_full_res, y_train_full_res)

    # Evaluate ONLY the selected model on the untouched final test set
    results, roc_curves = evaluate_models({best_model_name: best_model}, X_test_scaled, y_test)
    training_time = round(time.time() - t_start, 2)

    evaluation_warning = None
    if len(X_encoded) < 100:
        evaluation_warning = (
            f"Dataset has only {len(X_encoded)} records (validation={len(X_val)}, test={len(X_test)}); "
            "evaluation metrics may be unstable and should not be treated as real-world performance."
        )

    t_inf_start = time.time()
    _ = best_model.predict_proba(X_test_scaled[:10])
    inference_time_ms = round((time.time() - t_inf_start) / 10 * 1000, 1)

    explainer, top_shap_features = build_shap_explainer_and_importance(
        best_model, X_train_full_res, X_test_scaled, feature_names
    )

    dataset_summary = compute_dataset_risk_summary(
        raw_df=raw_df,
        X_encoded=X_encoded,
        y=y,
        scaler=scaler,
        best_model=best_model,
        best_model_name=best_model_name,
        feature_names=feature_names,
        monetary_column=monetary_column,
        industry_id=industry,
        dataset_id=dataset_id,
        source_df=source_df,
        clv_config=clv_config,
        segmentation_config=segmentation_config,
        currency_config=currency_config,
    )

    training_config = {
        'train_size': 0.6,
        'validation_size': 0.2,
        'test_size': 0.2,
        'random_state': 42,
        'stratify': True,
        'smote_applied': smote_applied,
        'val_smote_applied': val_smote_applied,
        'selection_metric': selection_metric,
        'selection_stage': 'validation',
        'xgboost_tuning': xgb_tuning_info,
    }

    model_bundle = {
        'industry': industry,
        'dataset_id': dataset_id,
        'dataset_version': dataset_version,
        'model_version': model_version,
        'training_config': training_config,
        'selected_model': best_model_name,
        'selection_metric': selection_metric,
        'selection_stage': 'validation',
        'xgboost_tuning': xgb_tuning_info,
        'currency_config': currency_config,
        'best_model': best_model,
        'scaler': scaler,
        'feature_names': feature_names,
        'cat_cols': cat_cols,
        'X_dummy_columns': X_encoded.columns.tolist(),
        'validation_results': validation_results,
        'results': results,
        'roc_curves': roc_curves,
        'top_shap_features': top_shap_features,
        'explainer': explainer,
        'dataset_summary': dataset_summary,
        'training_summary': {
            'total_samples': int(len(X_encoded)),
            'training_samples': int(len(X_train)),
            'validation_samples': int(len(X_val)),
            'training_full_samples': int(len(X_train_full)),
            'testing_samples': int(len(X_test)),
            'number_of_features': int(len(feature_names)),
            'smote_applied': smote_applied,
            'selection_stage': 'validation',
            'selection_metric': selection_metric,
            'evaluation_warning': evaluation_warning,
            'training_time': training_time,
            'inference_time': inference_time_ms,
            'selected_model': best_model_name,
        },
    }

    if model_file_path:
        os.makedirs(os.path.dirname(model_file_path), exist_ok=True)
        joblib.dump(model_bundle, model_file_path)
        print(f"Model saved successfully to {model_file_path}")

    return model_bundle


def train_uploaded_dataset(dataset_id, selection_metric='roc_auc'):
    """
    Generic training workflow for any validated uploaded dataset:
    1. Load dataset metadata, industry profile, and raw file
    2. Apply manager-confirmed column mapping and validate dataset
    3. Generate churn labels (explicit or rule-based)
    4. Exclude target, rule-defining, ID, and post-churn leakage columns
    5. Run industry-specific cleaning and feature engineering
    6. One-hot encode categoricals and train/evaluate via train_churn_bundle
    7. Save isolated model artifact for (industry, dataset_id)
    """
    import pandas as pd
    from core.artifact_store import (
        get_dataset_file_path,
        get_dataset_metadata,
        save_model_artifact,
        update_dataset_metadata,
    )
    from core.churn_labeler import exclude_leakage_columns, generate_churn_labels
    from core.column_mapper import apply_column_mapping
    from core.file_loader import load_dataframe_from_path
    from core.validator import validate_dataset
    from industries.registry import get_industry_profile

    metadata = get_dataset_metadata(dataset_id)
    industry_id = metadata['industry']
    profile = get_industry_profile(industry_id)

    column_mapping = metadata.get('column_mapping')
    churn_config = metadata.get('churn_config')
    if not column_mapping:
        raise ValueError(f"Column mapping must be confirmed before training dataset '{dataset_id}'.")
    if not churn_config:
        raise ValueError(f"Churn label configuration must be saved before training dataset '{dataset_id}'.")

    file_path = get_dataset_file_path(dataset_id)
    raw_df, duplicate_headers = load_dataframe_from_path(file_path)

    validation = validate_dataset(
        raw_df,
        industry_profile=profile,
        column_mapping=column_mapping,
        duplicate_headers=duplicate_headers,
    )
    if not validation['valid']:
        raise ValueError(f"Dataset validation failed: {'; '.join(validation['errors'])}")

    mapped_df = apply_column_mapping(raw_df, column_mapping)
    y, label_summary = generate_churn_labels(mapped_df, churn_config, industry_profile=profile)

    if len(np.unique(y)) < 2:
        raise ValueError("Target contains only one class; cannot train binary classifier.")

    id_cols = ['customer_id', 'Customer ID', 'CustomerID']
    safe_features, excluded_leakage = exclude_leakage_columns(
        list(mapped_df.columns),
        target_column=label_summary.get('target_column'),
        industry_profile=profile,
        extra_leakage_cols=label_summary.get('excluded_columns', []) + id_cols,
    )

    selected_features = metadata.get('selected_features')
    if isinstance(selected_features, list) and len(selected_features) > 0:
        selected_set = set(selected_features)
        safe_features = [col for col in safe_features if col in selected_set]

    if not safe_features:
        raise ValueError("No predictive features remain after applying feature selection and leakage exclusions.")

    X_df = mapped_df[safe_features].copy()
    X_cleaned = profile.clean_data(X_df)
    X_engineered = profile.engineer_features(X_cleaned)

    cat_cols = X_engineered.select_dtypes(include=['object', 'category', 'bool']).columns.tolist()
    X_encoded = pd.get_dummies(X_engineered, columns=cat_cols, drop_first=True).astype(float)
    feature_names = list(X_encoded.columns)

    bundle = train_churn_bundle(
        X_encoded=X_encoded,
        y=y,
        feature_names=feature_names,
        raw_df=raw_df,
        cat_cols=cat_cols,
        selection_metric=selection_metric,
        industry=industry_id,
        dataset_id=dataset_id,
        dataset_version=metadata.get('dataset_version', '1.0'),
        model_version='1.0',
        monetary_column=profile.monetary_column,
        model_file_path=None,
        source_df=mapped_df,
        clv_config=metadata.get('clv_config'),
        segmentation_config=metadata.get('segmentation_config'),
        currency_config=metadata.get('currency_config'),
    )

    bundle['label_source'] = label_summary.get('label_source')
    bundle['churn_config'] = churn_config
    bundle['label_summary'] = label_summary
    bundle['excluded_leakage_columns'] = excluded_leakage
    bundle['expected_raw_features'] = safe_features
    bundle['selected_raw_features'] = safe_features
    bundle['column_mapping'] = column_mapping

    artifact_meta, bundle_path = save_model_artifact(
        industry_id=industry_id,
        dataset_id=dataset_id,
        model_bundle=bundle,
        training_config=bundle['training_config'],
        model_version='1.0',
    )

    update_dataset_metadata(dataset_id, {
        'training_status': 'trained',
        'artifact_meta': artifact_meta,
        'selected_model': bundle['selected_model'],
        'selected_features': safe_features,
    })

    return bundle
