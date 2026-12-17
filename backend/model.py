"""Backward-compatible wrapper delegating Telco training to core.trainer and core.evaluator."""

import os
import joblib

from core.evaluator import extract_positive_shap_values, select_best_model
from core.trainer import train_churn_bundle
from industries.registry import get_industry_profile

MODEL_FILE_PATH = os.path.join(os.path.dirname(__file__), 'saved_model.pkl')
DATASET_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'Telco_customer_churn.xlsx')


def train_and_evaluate(dataset_path=DATASET_PATH, selection_metric='roc_auc'):
    """Execute the full Telco ML training pipeline and save to saved_model.pkl."""
    print("Starting ML Pipeline...")
    profile = get_industry_profile('telco')
    X_encoded, y, feature_names, raw_df, cat_cols = profile.preprocess_dataset(dataset_path)

    return train_churn_bundle(
        X_encoded=X_encoded,
        y=y,
        feature_names=feature_names,
        raw_df=raw_df,
        cat_cols=cat_cols,
        selection_metric=selection_metric,
        industry=profile.industry_id,
        dataset_id='ibm_telco_default',
        dataset_version='1.0',
        model_version='1.0',
        monetary_column=profile.monetary_column,
        model_file_path=MODEL_FILE_PATH,
    )


def load_or_train_model():
    """Load saved_model.pkl if present, otherwise train and save the Telco bundle."""
    if os.path.exists(MODEL_FILE_PATH):
        try:
            return joblib.load(MODEL_FILE_PATH)
        except Exception:
            return train_and_evaluate()
    return train_and_evaluate()


if __name__ == '__main__':
    train_and_evaluate()
