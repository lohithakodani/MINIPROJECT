import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from core.clv_service import compute_industry_clv
from core.rar_service import compute_industry_rar
from core.recommendation_service import build_dataset_recommendations
from core.segmentation_service import compute_customer_segmentation
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

try:
    import shap
except ImportError:
    shap = None


def extract_positive_shap_values(shap_values):
    """
    Normalize SHAP outputs across library versions and binary classifiers
    into a 2D numpy array of shape (n_samples, n_features) for the positive class.
    """
    if hasattr(shap_values, 'values'):
        shap_values = shap_values.values

    if isinstance(shap_values, list):
        arr = np.asarray(shap_values[1] if len(shap_values) > 1 else shap_values[0])
    else:
        arr = np.asarray(shap_values)
        if arr.ndim == 3:
            arr = arr[:, :, 1 if arr.shape[2] > 1 else 0]

    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return arr


def evaluate_models(fitted_models, X_test_scaled, y_test):
    """Evaluate all fitted classifiers on the holdout test split."""
    results = {}
    roc_curves = {}

    for name, model in fitted_models.items():
        y_pred = model.predict(X_test_scaled)
        y_proba = model.predict_proba(X_test_scaled)[:, 1]

        acc = float(accuracy_score(y_test, y_pred))
        prec = float(precision_score(y_test, y_pred, zero_division=0))
        rec = float(recall_score(y_test, y_pred, zero_division=0))
        f1 = float(f1_score(y_test, y_pred, zero_division=0))
        auc = float(roc_auc_score(y_test, y_proba))
        pr_auc = float(average_precision_score(y_test, y_proba))
        cm = confusion_matrix(y_test, y_pred).tolist()

        fpr, tpr, _ = roc_curve(y_test, y_proba)
        indices = np.linspace(0, len(fpr) - 1, min(25, len(fpr)), dtype=int)
        roc_points = [
            {'fpr': round(float(fpr[i]), 3), 'tpr': round(float(tpr[i]), 3)}
            for i in indices
        ]

        cls_report = classification_report(y_test, y_pred, output_dict=True)

        results[name] = {
            'model': name,
            'accuracy': round(acc * 100, 1),
            'precision': round(prec * 100, 1),
            'recall': round(rec * 100, 1),
            'f1_score': round(f1 * 100, 1),
            'roc_auc': round(auc * 100, 1),
            'pr_auc': round(pr_auc * 100, 1),
            'confusion_matrix': cm,
            'classification_report': cls_report,
        }
        roc_curves[name] = roc_points

    return results, roc_curves


def select_best_model(results, metric='roc_auc'):
    """
    Dynamically select the best model from evaluation results using the given metric.
    Safely skips models with missing or non-numeric metric values.
    """
    if not results:
        raise ValueError("No trained models available for selection.")

    best_name = None
    best_score = float('-inf')

    for name, metrics in results.items():
        val = metrics.get(metric)
        if isinstance(val, (int, float)) and not isinstance(val, bool) and np.isfinite(val):
            if val > best_score:
                best_score = val
                best_name = name

    if best_name is None:
        best_name = next(iter(results))

    return best_name


def build_shap_explainer_and_importance(best_model, X_train_res, X_test_scaled, feature_names):
    """Create a model-appropriate SHAP explainer and compute global top features."""
    try:
        if shap is None:
            raise ImportError("shap library is not installed")
        if isinstance(best_model, LogisticRegression):
            explainer = shap.LinearExplainer(best_model, X_train_res)
        else:
            explainer = shap.TreeExplainer(best_model)

        shap_values = explainer.shap_values(X_test_scaled)
        pos_shap = extract_positive_shap_values(shap_values)
        vals = np.abs(pos_shap).mean(axis=0)

        importance_df = pd.DataFrame({
            'feature': feature_names,
            'importance': vals,
        }).sort_values(by='importance', ascending=False)

        max_imp = importance_df['importance'].max()
        if max_imp > 0:
            importance_df['score'] = (importance_df['importance'] / max_imp * 100).round(1)
        else:
            importance_df['score'] = 0.0

        top_shap_features = importance_df.head(10).to_dict(orient='records')
        return explainer, top_shap_features
    except Exception as e:
        print(f"SHAP computation warning: {e}")
        return None, []


def compute_dataset_risk_summary(
    raw_df,
    X_encoded,
    y,
    scaler,
    best_model,
    best_model_name,
    feature_names,
    monetary_column='Monthly Charges',
    industry_id='telco',
    dataset_id=None,
    source_df=None,
    clv_config=None,
    segmentation_config=None,
    currency_config=None,
):
    """Compute dataset-wide risk segments, quality stats, and optional financial KPIs."""
    total_cust = int(len(raw_df))
    total_features = int(len(feature_names))
    churn_count = int(np.sum(y))
    churn_rate = round((churn_count / total_cust * 100), 1) if total_cust > 0 else 0.0

    total_cells = total_cust * len(raw_df.columns) if total_cust > 0 else 0
    missing_vals = int(raw_df.isnull().sum().sum())
    data_quality = round((1 - missing_vals / total_cells) * 100, 1) if total_cells > 0 else 0.0

    full_scaled = scaler.transform(X_encoded)
    full_probas = best_model.predict_proba(full_scaled)[:, 1]
    average_risk = round(float(np.mean(full_probas) * 100), 1)

    if monetary_column and monetary_column in X_encoded.columns:
        monetary_arr = X_encoded[monetary_column].values
        rev_at_risk_arr = monetary_arr * full_probas
        total_revenue_at_risk = round(float(np.sum(rev_at_risk_arr)), 2)
        average_revenue_at_risk = round(float(np.mean(rev_at_risk_arr)), 2)
        annual_revenue_at_risk = round(total_revenue_at_risk * 12, 2)
        financial_available = True
        financial_unavailable_reason = None
    else:
        total_revenue_at_risk = None
        average_revenue_at_risk = None
        annual_revenue_at_risk = None
        financial_available = False
        financial_unavailable_reason = (
            f"Financial KPIs are unavailable because '{monetary_column}' is not present in the trained features."
        )

    customer_segments = {
        'Safe': int(np.sum(full_probas <= 0.25)),
        'Low': int(np.sum((full_probas > 0.25) & (full_probas <= 0.50))),
        'Medium': int(np.sum((full_probas > 0.50) & (full_probas <= 0.75))),
        'High': int(np.sum(full_probas > 0.75)),
    }

    clv_df = source_df if source_df is not None else raw_df
    clv_analysis = compute_industry_clv(
        df=clv_df,
        industry_id=industry_id,
        churn_probabilities=full_probas,
        dataset_id=dataset_id,
        clv_config=clv_config,
        currency_config=currency_config,
    )
    rar_analysis = compute_industry_rar(
        df=clv_df,
        industry_id=industry_id,
        churn_probabilities=full_probas,
        dataset_id=dataset_id,
        clv_config=clv_config,
        currency_config=currency_config,
    )
    segmentation_analysis = compute_customer_segmentation(
        df=clv_df,
        industry_id=industry_id,
        churn_probabilities=full_probas,
        dataset_id=dataset_id,
        clv_config=clv_config,
        segmentation_config=segmentation_config,
        currency_config=currency_config,
    )
    recommendation_analysis = build_dataset_recommendations(
        df=clv_df,
        industry_id=industry_id,
        churn_probabilities=full_probas,
        segmentation_analysis=segmentation_analysis,
        dataset_id=dataset_id,
        clv_config=clv_config,
    )

    if rar_analysis.get('revenue_at_risk_available'):
        rar_sum = rar_analysis['summary']
        total_revenue_at_risk = rar_sum['total_monthly_revenue_at_risk']
        average_revenue_at_risk = rar_sum['average_monthly_revenue_at_risk']
        annual_revenue_at_risk = round(total_revenue_at_risk * 12, 2)
        financial_available = True
        financial_unavailable_reason = None
    else:
        total_revenue_at_risk = None
        average_revenue_at_risk = None
        annual_revenue_at_risk = None
        financial_available = False
        financial_unavailable_reason = rar_analysis.get('revenue_at_risk_unavailable_reason')

    return {
        'total_customers': total_cust,
        'total_features': total_features,
        'missing_values': missing_vals,
        'data_quality': data_quality,
        'churn_rate': churn_rate,
        'average_risk': average_risk,
        'total_revenue_at_risk': total_revenue_at_risk,
        'average_revenue_at_risk': average_revenue_at_risk,
        'annual_revenue_at_risk': annual_revenue_at_risk,
        'financial_available': financial_available,
        'financial_unavailable_reason': financial_unavailable_reason,
        'currency': clv_analysis.get('currency'),
        'currency_context': clv_analysis.get('currency_context'),
        'clv_available': clv_analysis.get('clv_available', False),
        'projected_clv_available': clv_analysis.get('projected_clv_available', False),
        'clv_unavailable_reason': clv_analysis.get('clv_unavailable_reason'),
        'clv_analysis': clv_analysis,
        'rar_analysis': rar_analysis,
        'segmentation_analysis': segmentation_analysis,
        'recommendation_analysis': recommendation_analysis,
        'customer_segments': customer_segments,
        'risk_distribution': customer_segments,
        'selected_model': best_model_name,
    }
