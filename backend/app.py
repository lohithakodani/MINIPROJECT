from flask import Flask, request, jsonify, Response, session, g
from flask_cors import CORS
from werkzeug.exceptions import BadRequest
from dotenv import load_dotenv
from pymongo.errors import PyMongoError
import datetime
import hmac
import os
import secrets

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))

from core.auth_service import (
    AuthConflictError,
    AuthNotFoundError,
    AuthUnauthorizedError,
    AuthValidationError,
    authenticate_user,
    create_organization_employee,
    get_current_user,
    list_organization_users,
    register_company,
    update_employee_role,
    update_employee_status,
)
from core.db import check_db_connection
from core.rbac import (
    extract_dataset_id_from_path,
    is_default_telco_data_route,
    is_public_request,
    resolve_required_permission,
    role_has_permission,
)

from model import load_or_train_model, train_and_evaluate
from predict import predict_customer_risk
from core.analytics_service import build_analytics_summary
from core.artifact_store import (
    ArtifactSecurityError,
    create_dataset_upload,
    get_dataset_file_path,
    get_dataset_metadata,
    list_trained_datasets,
    load_model_artifact,
    update_dataset_metadata,
    verify_dataset_ownership,
)
from core.churn_labeler import ChurnLabelError, exclude_leakage_columns, generate_churn_labels
from core.feature_selector import (
    analyze_feature_candidates,
    detect_churn_target,
    validate_selected_features,
)
from core.clv_service import compute_industry_clv, validate_clv_config
from core.campaign_service import (
    CAMPAIGN_TARGET_SEGMENTS,
    CAMPAIGN_TYPES,
    compare_campaign_scenarios,
    evaluate_campaign_scenario,
)
from core.currency_service import validate_currency_config
from core.customer_service import get_customer_detail, list_customers_paginated
from core.rar_service import compute_industry_rar
from core.recommendation_service import build_dataset_recommendations
from core.report_service import REPORT_TYPES, build_report_payload, report_payload_to_csv
from core.segmentation_service import compute_customer_segmentation, validate_segmentation_config
from core.column_mapper import apply_column_mapping, suggest_column_mapping
from core.file_loader import FileLoadError, inspect_dataframe, load_dataframe_from_path
from core.predictor import predict_for_dataset
from core.trainer import train_uploaded_dataset
from core.validator import validate_dataset
from industries.registry import get_industry_profile, list_industries

class _StripApiPrefixMiddleware:
    """Allow requests arriving with or without '/api' prefix to resolve identically."""
    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        path = environ.get('PATH_INFO', '')
        if path == '/api':
            environ['PATH_INFO'] = '/'
        elif path.startswith('/api/'):
            environ['PATH_INFO'] = path[4:]
        return self.wsgi_app(environ, start_response)


app = Flask(__name__)
app.wsgi_app = _StripApiPrefixMiddleware(app.wsgi_app)
CORS(app, supports_credentials=True)
app.secret_key = os.environ.get('FLASK_SECRET_KEY') or secrets.token_hex(32)
app.config['MAX_CONTENT_LENGTH'] = 26 * 1024 * 1024  # 26 MB hard cap
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_SECURE'] = os.environ.get('FLASK_ENV') == 'production'
app.config['PERMANENT_SESSION_LIFETIME'] = datetime.timedelta(days=7)


@app.before_request
def enforce_rbac():
    if is_public_request(request.path, request.method):
        return None
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'status': 'error', 'message': 'Authentication required.'}), 401
    try:
        user = get_current_user(user_id)
    except (PyMongoError, RuntimeError) as exc:
        return jsonify({
            'status': 'error',
            'message': f'Database error verifying session ({type(exc).__name__}).',
        }), 503
    if not user:
        session.pop('user_id', None)
        session.pop('organization_id', None)
        return jsonify({'status': 'error', 'message': 'Session is invalid or expired.'}), 401

    g.current_user = user
    required_perm = resolve_required_permission(request.path, request.method)
    if required_perm and not role_has_permission(user.get('role'), required_perm):
        return jsonify({
            'status': 'error',
            'message': 'Access denied for your role.',
        }), 403

    # Organization-level data isolation (server-side session org_id only)
    user_org_id = (user.get('organization') or {}).get('org_id')
    if not user_org_id:
        return jsonify({'status': 'error', 'message': 'Organization context missing.'}), 403

    dataset_id = extract_dataset_id_from_path(request.path)
    if dataset_id is not None:
        if dataset_id == 'ibm_telco_default':
            if user_org_id != DEFAULT_TELCO_DEMO_ORG_ID:
                return jsonify({'status': 'error', 'message': "Dataset 'ibm_telco_default' not found."}), 404
        else:
            try:
                verify_dataset_ownership(dataset_id, user_org_id)
            except (FileNotFoundError, ArtifactSecurityError):
                return jsonify({'status': 'error', 'message': f"Dataset '{dataset_id}' not found."}), 404
    elif is_default_telco_data_route(request.path):
        if user_org_id != DEFAULT_TELCO_DEMO_ORG_ID:
            return jsonify({
                'status': 'error',
                'message': 'Default IBM Telco dataset is not available for this organization. Please upload a dataset.',
            }), 404

    return None


DEFAULT_TELCO_DEMO_ORG_ID = os.environ.get('DEFAULT_TELCO_DEMO_ORG_ID', 'org_8b06657f8425')
_RECENT_PREDICTIONS_BY_ORG = {}
_TELCO_CONTEXT_CACHE = {'key': None, 'data': None}


def _get_org_recent_predictions(organization_id=None):
    org_id = organization_id or (getattr(g, 'current_user', None) or {}).get('organization', {}).get('org_id') or '_default'
    return _RECENT_PREDICTIONS_BY_ORG.setdefault(org_id, [])


def _get_telco_cached_context():
    """
    Cache preprocessed Default IBM Telco dataframe, scaled matrix, and
    model probabilities keyed by dataset/model file mtimes to avoid
    re-reading the 7,043-row Excel file on every HTTP request.
    """
    from model import DATASET_PATH, MODEL_FILE_PATH

    bundle = load_or_train_model()
    ds_mtime = os.path.getmtime(DATASET_PATH) if os.path.exists(DATASET_PATH) else None
    mdl_mtime = os.path.getmtime(MODEL_FILE_PATH) if os.path.exists(MODEL_FILE_PATH) else None
    cache_key = (ds_mtime, mdl_mtime, bundle.get('selected_model'))

    if _TELCO_CONTEXT_CACHE['key'] == cache_key and _TELCO_CONTEXT_CACHE['data'] is not None:
        cached = _TELCO_CONTEXT_CACHE['data']
        return {**cached, 'bundle': bundle}

    profile = get_industry_profile('telco')
    X_encoded, y, feature_names, raw_df, _ = profile.preprocess_dataset(DATASET_PATH)
    full_scaled = bundle['scaler'].transform(X_encoded)
    full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]
    data = {
        'bundle': bundle,
        'df': raw_df,
        'X_scaled': full_scaled,
        'feature_names': list(X_encoded.columns),
        'probs': full_probas,
        'y_series': y,
    }
    _TELCO_CONTEXT_CACHE['key'] = cache_key
    _TELCO_CONTEXT_CACHE['data'] = data
    return data


@app.errorhandler(413)
def handle_file_too_large(_err):
    return jsonify({
        'status': 'error',
        'message': 'File exceeds maximum allowed size of 25.0 MB.',
    }), 413


@app.errorhandler(BadRequest)
def handle_bad_request(err):
    return jsonify({
        'status': 'error',
        'message': 'Malformed JSON or invalid request payload.',
    }), 400


def _get_json_payload(silent=False):
    """Parse JSON request body, raising BadRequest (400) on malformed JSON."""
    data = request.get_json(silent=silent)
    return data if data is not None else {}

@app.route("/", methods=["GET"])
def home():
    return jsonify({
        "status": "success",
        "message": "RetainSense API is running"
    }), 200


@app.route('/train', methods=['POST'])
def handle_train():
    try:
        import joblib
        from model import DATASET_PATH, MODEL_FILE_PATH

        prev_currency_cfg = None
        prev_seg_cfg = None
        prev_campaigns = None
        if os.path.exists(MODEL_FILE_PATH):
            try:
                prev_bundle = joblib.load(MODEL_FILE_PATH)
                prev_currency_cfg = prev_bundle.get('currency_config')
                prev_seg_cfg = prev_bundle.get('segmentation_config')
                prev_campaigns = prev_bundle.get('campaign_scenarios')
            except Exception:
                pass

        payload = request.get_json(silent=True) or {}
        selection_metric = payload.get('selection_metric', 'roc_auc')
        bundle = train_and_evaluate(selection_metric=selection_metric)

        if prev_currency_cfg:
            profile = get_industry_profile('telco')
            X_encoded, _, _, raw_df, _ = profile.preprocess_dataset(DATASET_PATH)
            full_scaled = bundle['scaler'].transform(X_encoded)
            full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]
            clv_config = bundle.get('dataset_summary', {}).get('clv_analysis', {}).get('clv_config')

            clv_analysis = compute_industry_clv(
                df=raw_df, industry_id='telco', churn_probabilities=full_probas,
                dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_config, currency_config=prev_currency_cfg,
            )
            rar_analysis = compute_industry_rar(
                df=raw_df, industry_id='telco', churn_probabilities=full_probas,
                dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_config, currency_config=prev_currency_cfg,
            )
            seg_analysis = compute_customer_segmentation(
                df=raw_df, industry_id='telco', churn_probabilities=full_probas,
                dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_config,
                segmentation_config=prev_seg_cfg, currency_config=prev_currency_cfg,
            )
            rec_analysis = build_dataset_recommendations(
                df=raw_df, industry_id='telco', churn_probabilities=full_probas,
                segmentation_analysis=seg_analysis, dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_config,
            )
            bundle['currency_config'] = prev_currency_cfg
            if prev_seg_cfg:
                bundle['segmentation_config'] = prev_seg_cfg
            if prev_campaigns:
                bundle['campaign_scenarios'] = prev_campaigns
            bundle['dataset_summary']['currency'] = clv_analysis.get('currency')
            bundle['dataset_summary']['currency_context'] = clv_analysis.get('currency_context')
            if rar_analysis.get('revenue_at_risk_available'):
                bundle['dataset_summary']['total_revenue_at_risk'] = rar_analysis['summary']['total_monthly_revenue_at_risk']
                bundle['dataset_summary']['average_revenue_at_risk'] = rar_analysis['summary']['average_monthly_revenue_at_risk']
                bundle['dataset_summary']['annual_revenue_at_risk'] = round(rar_analysis['summary']['total_monthly_revenue_at_risk'] * 12, 2)
            bundle['dataset_summary']['clv_analysis'] = clv_analysis
            bundle['dataset_summary']['rar_analysis'] = rar_analysis
            bundle['dataset_summary']['segmentation_analysis'] = seg_analysis
            bundle['dataset_summary']['recommendation_analysis'] = rec_analysis
            joblib.dump(bundle, MODEL_FILE_PATH)

        return jsonify({
            'status': 'success',
            'message': 'Model retrained successfully!',
            'selected_model': bundle['selected_model'],
            'selection_metric': bundle.get('selection_metric', selection_metric),
            'metrics': bundle['results'][bundle['selected_model']]
        }), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/predict', methods=['POST'])
def handle_predict():
    try:
        data = request.get_json() or {}
        res = predict_customer_risk(data)
        
        # Format recent prediction entry with optional display Customer ID
        org_recent = _get_org_recent_predictions()
        raw_cust_id = str(data.get('Customer ID', '')).strip()
        cust_id = raw_cust_id if raw_cust_id else f"CUST-{len(org_recent) + 1001}"
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        
        new_entry = {
            "customer_id": cust_id,
            "prediction": res['prediction'],
            "prediction_result": res['displayResult'],
            "risk_score": res['risk_score'],
            "risk_level": res['risk_level'],
            "probability": f"{res['probability']:.1f}%",
            "timestamp": timestamp
        }
        
        org_recent.insert(0, new_entry)
        if len(org_recent) > 5:
            org_recent.pop()
            
        return jsonify({'status': 'success', 'result': res}), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500



@app.route('/dashboard', methods=['GET'])
def handle_dashboard():
    try:
        import joblib
        from model import DATASET_PATH, MODEL_FILE_PATH

        bundle = load_or_train_model()
        summary = bundle['dataset_summary']

        # Backfill currency_context / rar_analysis / clv_analysis if loading an older Telco bundle
        if summary.get('rar_analysis') is None or summary.get('currency_context') is None:
            profile = get_industry_profile('telco')
            X_encoded, _, _, raw_df, _ = profile.preprocess_dataset(DATASET_PATH)
            full_scaled = bundle['scaler'].transform(X_encoded)
            full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]
            cur_cfg = bundle.get('currency_config')
            clv_cfg = (summary.get('clv_analysis') or {}).get('clv_config')

            clv_analysis = compute_industry_clv(
                df=raw_df, industry_id='telco', churn_probabilities=full_probas,
                dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_cfg, currency_config=cur_cfg,
            )
            rar_analysis = compute_industry_rar(
                df=raw_df, industry_id='telco', churn_probabilities=full_probas,
                dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_cfg, currency_config=cur_cfg,
            )
            summary['currency'] = clv_analysis.get('currency')
            summary['currency_context'] = clv_analysis.get('currency_context')
            summary['clv_available'] = clv_analysis.get('clv_available', False)
            summary['projected_clv_available'] = clv_analysis.get('projected_clv_available', False)
            summary['clv_analysis'] = clv_analysis
            summary['rar_analysis'] = rar_analysis
            if rar_analysis.get('revenue_at_risk_available'):
                summary['total_revenue_at_risk'] = rar_analysis['summary']['total_monthly_revenue_at_risk']
                summary['average_revenue_at_risk'] = rar_analysis['summary']['average_monthly_revenue_at_risk']
                summary['annual_revenue_at_risk'] = round(rar_analysis['summary']['total_monthly_revenue_at_risk'] * 12, 2)
            joblib.dump(bundle, MODEL_FILE_PATH)

        return jsonify({
            'status': 'success',
            'industry': bundle.get('industry', 'telco'),
            'dataset_id': bundle.get('dataset_id', 'ibm_telco_default'),
            'total_customers': summary['total_customers'],
            'total_features': summary['total_features'],
            'churn_rate': summary['churn_rate'],
            'missing_values': summary['missing_values'],
            'data_quality': summary['data_quality'],
            'average_risk': summary['average_risk'],
            'total_revenue_at_risk': summary.get('total_revenue_at_risk'),
            'average_revenue_at_risk': summary.get('average_revenue_at_risk'),
            'annual_revenue_at_risk': summary.get('annual_revenue_at_risk'),
            'currency': summary.get('currency'),
            'currency_context': summary.get('currency_context'),
            'clv_available': summary.get('clv_available', False),
            'projected_clv_available': summary.get('projected_clv_available', False),
            'clv_unavailable_reason': summary.get('clv_unavailable_reason'),
            'clv_analysis': summary.get('clv_analysis'),
            'rar_analysis': summary.get('rar_analysis'),
            'segmentation_analysis': summary.get('segmentation_analysis'),
            'recommendation_analysis': summary.get('recommendation_analysis'),
            'customer_segments': summary['customer_segments'],
            'risk_distribution': summary['risk_distribution'],
            'recent_predictions': _get_org_recent_predictions(),
            'selected_model': summary['selected_model'],
            'summary': summary
        }), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/model-analysis', methods=['GET'])
@app.route('/metrics', methods=['GET'])
def handle_model_analysis():
    try:
        bundle = load_or_train_model()
        return jsonify(_format_model_analysis_payload(bundle)), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/model-comparison', methods=['GET'])
def handle_model_comparison():
    return handle_model_analysis()

@app.route('/feature-importance', methods=['GET'])
def handle_feature_importance():
    try:
        bundle = load_or_train_model()
        top_features = bundle.get('top_shap_features', [])
        return jsonify({
            'status': 'success',
            'features': top_features
        }), 200
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/industries', methods=['GET'])
def handle_list_industries():
    return jsonify({
        'status': 'success',
        'industries': list_industries(),
    }), 200


@app.route('/industries/<industry_id>/schema', methods=['GET'])
def handle_industry_schema(industry_id):
    try:
        profile = get_industry_profile(industry_id)
        return jsonify({
            'status': 'success',
            'schema': profile.get_schema(),
            'aliases': profile.get_field_aliases(),
            'supported_churn_rules': profile.get_supported_churn_rules(),
        }), 200
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404


def _format_model_analysis_payload(bundle):
    best_name = bundle['selected_model']
    best_results = bundle['results'][best_name]
    roc_data = bundle['roc_curves'][best_name]
    train_sum = bundle.get('training_summary', {})

    # Compare competing models strictly on validation metrics (never final test metrics)
    val_results = bundle.get('validation_results') or {}
    comparison = []
    for m_name, m_metrics in val_results.items():
        comparison.append({
            'model': m_metrics.get('model', m_name),
            'accuracy': m_metrics['accuracy'],
            'precision': m_metrics['precision'],
            'recall': m_metrics['recall'],
            'f1_score': m_metrics['f1_score'],
            'roc_auc': m_metrics['roc_auc'],
            'pr_auc': m_metrics.get('pr_auc'),
        })

    return {
        'status': 'success',
        'industry': bundle.get('industry', 'telco'),
        'dataset_id': bundle.get('dataset_id', 'ibm_telco_default'),
        'dataset_version': bundle.get('dataset_version', '1.0'),
        'model_version': bundle.get('model_version', '1.0'),
        'selected_model': best_name,
        'best_model_name': best_name,
        'selection_stage': bundle.get('selection_stage', 'validation'),
        'selection_metric': bundle.get('selection_metric', 'roc_auc'),
        'comparison_stage': 'validation',
        'accuracy': best_results['accuracy'],
        'precision': best_results['precision'],
        'recall': best_results['recall'],
        'f1_score': best_results['f1_score'],
        'roc_auc': best_results['roc_auc'],
        'pr_auc': best_results.get('pr_auc'),
        'confusion_matrix': best_results['confusion_matrix'],
        'total_samples': train_sum.get('total_samples'),
        'training_samples': train_sum.get('training_samples'),
        'validation_samples': train_sum.get('validation_samples'),
        'testing_samples': train_sum.get('testing_samples'),
        'number_of_features': train_sum.get('number_of_features'),
        'smote_applied': train_sum.get('smote_applied'),
        'evaluation_warning': train_sum.get('evaluation_warning'),
        'xgboost_tuning': bundle.get('xgboost_tuning', {}),
        'training_time': train_sum.get('training_time'),
        'inference_time': train_sum.get('inference_time'),
        'shap_features': bundle.get('top_shap_features', []),
        'roc_curve': roc_data,
        'comparison': comparison,
        'validation_results': val_results,
        'metrics': best_results,
        'label_source': bundle.get('label_source'),
        'excluded_leakage_columns': bundle.get('excluded_leakage_columns', []),
    }


@app.route('/datasets/<dataset_id>/train', methods=['POST'])
def handle_dataset_train(dataset_id):
    try:
        payload = request.get_json(silent=True) or {}
        selection_metric = payload.get('selection_metric', 'roc_auc')
        bundle = train_uploaded_dataset(dataset_id, selection_metric=selection_metric)
        return jsonify({
            'status': 'success',
            'message': 'Dataset model trained successfully!',
            'industry': bundle['industry'],
            'dataset_id': dataset_id,
            'dataset_version': bundle.get('dataset_version'),
            'model_version': bundle.get('model_version'),
            'selected_model': bundle['selected_model'],
            'label_source': bundle.get('label_source'),
            'excluded_leakage_columns': bundle.get('excluded_leakage_columns', []),
            'metrics': bundle['results'][bundle['selected_model']],
            'training_summary': bundle['training_summary'],
        }), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ChurnLabelError, ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/datasets/<dataset_id>/dashboard', methods=['GET'])
def handle_dataset_dashboard(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        bundle = load_model_artifact(metadata['industry'], dataset_id)
        summary = bundle['dataset_summary']
        return jsonify({
            'status': 'success',
            'industry': bundle['industry'],
            'dataset_id': dataset_id,
            'total_customers': summary['total_customers'],
            'total_features': summary['total_features'],
            'churn_rate': summary['churn_rate'],
            'missing_values': summary['missing_values'],
            'data_quality': summary['data_quality'],
            'average_risk': summary['average_risk'],
            'total_revenue_at_risk': summary.get('total_revenue_at_risk'),
            'average_revenue_at_risk': summary.get('average_revenue_at_risk'),
            'annual_revenue_at_risk': summary.get('annual_revenue_at_risk'),
            'financial_available': summary.get('financial_available'),
            'financial_unavailable_reason': summary.get('financial_unavailable_reason'),
            'currency': summary.get('currency'),
            'currency_context': summary.get('currency_context'),
            'clv_available': summary.get('clv_available', False),
            'projected_clv_available': summary.get('projected_clv_available', False),
            'clv_unavailable_reason': summary.get('clv_unavailable_reason'),
            'clv_analysis': summary.get('clv_analysis'),
            'rar_analysis': summary.get('rar_analysis'),
            'segmentation_analysis': summary.get('segmentation_analysis'),
            'recommendation_analysis': summary.get('recommendation_analysis'),
            'customer_segments': summary['customer_segments'],
            'risk_distribution': summary['risk_distribution'],
            'selected_model': summary['selected_model'],
            'summary': summary,
        }), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/datasets/<dataset_id>/model-analysis', methods=['GET'])
def handle_dataset_model_analysis(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        bundle = load_model_artifact(metadata['industry'], dataset_id)
        return jsonify(_format_model_analysis_payload(bundle)), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/datasets/<dataset_id>/predict', methods=['POST'])
def handle_dataset_predict(dataset_id):
    try:
        data = request.get_json() or {}
        res = predict_for_dataset(dataset_id, data)
        return jsonify({'status': 'success', 'result': res}), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500



@app.route('/datasets/upload', methods=['POST'])
def handle_dataset_upload():
    try:
        industry_id = request.form.get('industry', 'telco').strip()
        profile = get_industry_profile(industry_id)

        if 'file' not in request.files:
            return jsonify({'status': 'error', 'message': 'No file part in request.'}), 400

        file_storage = request.files['file']
        org_id = (getattr(g, 'current_user', None) or {}).get('organization', {}).get('org_id')
        metadata, file_path = create_dataset_upload(file_storage, industry_id, organization_id=org_id)
        df, duplicate_headers = load_dataframe_from_path(file_path)
        inspection = inspect_dataframe(df, duplicate_headers=duplicate_headers)
        mapping_suggestion = suggest_column_mapping(inspection['columns'], profile)
        validation = validate_dataset(
            df,
            industry_profile=None,
            column_mapping=None,
            duplicate_headers=duplicate_headers,
        )

        target_detection = detect_churn_target(df, industry_profile=profile)

        metadata = update_dataset_metadata(metadata['dataset_id'], {
            'inspection': inspection,
            'suggested_mapping': mapping_suggestion,
            'validation': validation,
            'target_detection': target_detection,
        })

        return jsonify({
            'status': 'success',
            'dataset_id': metadata['dataset_id'],
            'industry': industry_id,
            'dataset_version': metadata['dataset_version'],
            'inspection': inspection,
            'mapping_suggestion': mapping_suggestion,
            'validation': validation,
            'target_detection': target_detection,
            'supported_churn_rules': profile.get_supported_churn_rules(),
        }), 201
    except (FileLoadError, ArtifactSecurityError, ValueError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/datasets/<dataset_id>', methods=['GET'])
def handle_get_dataset(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        return jsonify({
            'status': 'success',
            'metadata': metadata,
        }), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/datasets/<dataset_id>/mapping', methods=['POST'])
def handle_dataset_mapping(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        profile = get_industry_profile(metadata['industry'])
        payload = request.get_json() or {}
        confirmed_mapping = payload.get('column_mapping')

        file_path = get_dataset_file_path(dataset_id)
        df, duplicate_headers = load_dataframe_from_path(file_path)
        mapped_df = apply_column_mapping(df, confirmed_mapping)
        # Validate mapped columns against the industry schema
        validation = validate_dataset(
            df,
            industry_profile=profile,
            column_mapping=confirmed_mapping,
            duplicate_headers=duplicate_headers,
        )

        target_detection = detect_churn_target(mapped_df, industry_profile=profile)

        updated = update_dataset_metadata(dataset_id, {
            'column_mapping': confirmed_mapping,
            'validation': validation,
            'mapped_columns': [str(c) for c in mapped_df.columns],
            'target_detection': target_detection,
        })
        return jsonify({
            'status': 'success',
            'dataset_id': dataset_id,
            'column_mapping': updated['column_mapping'],
            'validation': validation,
            'target_detection': target_detection,
        }), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/datasets/<dataset_id>/validate', methods=['POST'])
def handle_dataset_validate(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        profile = get_industry_profile(metadata['industry'])
        payload = request.get_json() or {}
        column_mapping = payload.get('column_mapping', metadata.get('column_mapping'))

        file_path = get_dataset_file_path(dataset_id)
        df, duplicate_headers = load_dataframe_from_path(file_path)
        validation = validate_dataset(
            df,
            industry_profile=profile,
            column_mapping=column_mapping,
            duplicate_headers=duplicate_headers,
        )
        update_dataset_metadata(dataset_id, {'validation': validation})
        return jsonify({
            'status': 'success',
            'dataset_id': dataset_id,
            'validation': validation,
        }), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/datasets/<dataset_id>/churn-config', methods=['POST'])
def handle_dataset_churn_config(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        profile = get_industry_profile(metadata['industry'])
        churn_config = request.get_json() or {}

        file_path = get_dataset_file_path(dataset_id)
        df, _ = load_dataframe_from_path(file_path)
        if metadata.get('column_mapping'):
            df = apply_column_mapping(df, metadata['column_mapping'])

        y, label_summary = generate_churn_labels(df, churn_config, industry_profile=profile)
        safe_features, excluded_leakage = exclude_leakage_columns(
            list(df.columns),
            target_column=label_summary.get('target_column'),
            industry_profile=profile,
            extra_leakage_cols=label_summary.get('excluded_columns'),
        )

        class_dist = {
            '0': int((y == 0).sum()),
            '1': int((y == 1).sum()),
        }

        update_dataset_metadata(dataset_id, {
            'churn_config': churn_config,
            'label_summary': label_summary,
            'class_distribution': class_dist,
            'safe_features': safe_features,
            'excluded_leakage_columns': excluded_leakage,
        })

        feature_analysis = analyze_feature_candidates(
            df,
            target_column=label_summary.get('target_column'),
            industry_profile=profile,
            extra_leakage_cols=label_summary.get('excluded_columns'),
            saved_selected_features=metadata.get('selected_features'),
        )

        return jsonify({
            'status': 'success',
            'dataset_id': dataset_id,
            'label_summary': label_summary,
            'class_distribution': class_dist,
            'safe_features': safe_features,
            'excluded_leakage_columns': excluded_leakage,
            'feature_analysis': feature_analysis,
        }), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ChurnLabelError, ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@app.route('/datasets/<dataset_id>/features', methods=['GET', 'POST'])
def handle_dataset_features(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        profile = get_industry_profile(metadata['industry'])
        file_path = get_dataset_file_path(dataset_id)
        df, _ = load_dataframe_from_path(file_path)
        if metadata.get('column_mapping'):
            df = apply_column_mapping(df, metadata['column_mapping'])

        label_summary = metadata.get('label_summary') or {}
        target_col = label_summary.get('target_column')
        extra_leakage = label_summary.get('excluded_columns')

        if request.method == 'GET':
            analysis = analyze_feature_candidates(
                df,
                target_column=target_col,
                industry_profile=profile,
                extra_leakage_cols=extra_leakage,
                saved_selected_features=metadata.get('selected_features'),
            )
            return jsonify({
                'status': 'success',
                'dataset_id': dataset_id,
                'industry': metadata['industry'],
                **analysis,
            }), 200

        payload = request.get_json(silent=True) or {}
        selected_input = payload.get('selected_features')
        cleaned_selection, analysis = validate_selected_features(
            df,
            selected_input,
            target_column=target_col,
            industry_profile=profile,
            extra_leakage_cols=extra_leakage,
        )
        update_dataset_metadata(dataset_id, {
            'selected_features': cleaned_selection,
        })
        analysis['selected_features'] = cleaned_selection
        analysis['total_selected'] = len(cleaned_selection)

        return jsonify({
            'status': 'success',
            'dataset_id': dataset_id,
            'industry': metadata['industry'],
            'message': f'Confirmed {len(cleaned_selection)} predictive feature(s) for training.',
            **analysis,
        }), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500

@app.route('/clv', methods=['GET'])
def handle_default_clv():
    try:
        bundle = load_or_train_model()
        summary = bundle.get('dataset_summary', {})
        clv = summary.get('clv_analysis') or {
            'clv_available': summary.get('clv_available', False),
            'clv_unavailable_reason': summary.get('clv_unavailable_reason', 'CLV analysis not available.'),
            'industry': bundle.get('industry', 'telco'),
            'dataset_id': bundle.get('dataset_id', 'ibm_telco_default'),
        }
        return jsonify({'status': 'success', **clv}), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/clv/config', methods=['POST'])
def handle_default_clv_config():
    try:
        import joblib
        from model import DATASET_PATH, MODEL_FILE_PATH
        payload = request.get_json() or {}
        clv_config = validate_clv_config(payload)

        bundle = load_or_train_model()
        profile = get_industry_profile('telco')
        X_encoded, _, _, raw_df, _ = profile.preprocess_dataset(DATASET_PATH)
        full_scaled = bundle['scaler'].transform(X_encoded)
        full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]

        cur_cfg = bundle.get('currency_config')
        clv_analysis = compute_industry_clv(
            df=raw_df,
            industry_id='telco',
            churn_probabilities=full_probas,
            dataset_id=bundle.get('dataset_id', 'ibm_telco_default'),
            clv_config=clv_config,
            currency_config=cur_cfg,
        )
        rar_analysis = compute_industry_rar(
            df=raw_df,
            industry_id='telco',
            churn_probabilities=full_probas,
            dataset_id=bundle.get('dataset_id', 'ibm_telco_default'),
            clv_config=clv_config,
            currency_config=cur_cfg,
        )
        seg_analysis = compute_customer_segmentation(
            df=raw_df,
            industry_id='telco',
            churn_probabilities=full_probas,
            dataset_id=bundle.get('dataset_id', 'ibm_telco_default'),
            clv_config=clv_config,
            segmentation_config=bundle.get('segmentation_config'),
            currency_config=cur_cfg,
        )
        rec_analysis = build_dataset_recommendations(
            df=raw_df,
            industry_id='telco',
            churn_probabilities=full_probas,
            segmentation_analysis=seg_analysis,
            dataset_id=bundle.get('dataset_id', 'ibm_telco_default'),
            clv_config=clv_config,
        )
        bundle['dataset_summary']['currency'] = clv_analysis.get('currency')
        bundle['dataset_summary']['currency_context'] = clv_analysis.get('currency_context')
        bundle['dataset_summary']['clv_available'] = clv_analysis.get('clv_available', False)
        bundle['dataset_summary']['projected_clv_available'] = clv_analysis.get('projected_clv_available', False)
        bundle['dataset_summary']['clv_analysis'] = clv_analysis
        bundle['dataset_summary']['rar_analysis'] = rar_analysis
        bundle['dataset_summary']['segmentation_analysis'] = seg_analysis
        bundle['dataset_summary']['recommendation_analysis'] = rec_analysis
        joblib.dump(bundle, MODEL_FILE_PATH)

        return jsonify({'status': 'success', **clv_analysis}), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500



@app.route('/datasets/<dataset_id>/clv', methods=['GET'])
def handle_dataset_clv(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        bundle = load_model_artifact(metadata['industry'], dataset_id)
        summary = bundle.get('dataset_summary', {})
        clv = summary.get('clv_analysis') or {
            'clv_available': summary.get('clv_available', False),
            'projected_clv_available': summary.get('projected_clv_available', False),
            'clv_unavailable_reason': summary.get('clv_unavailable_reason', 'CLV analysis not available.'),
            'industry': bundle.get('industry'),
            'dataset_id': dataset_id,
        }
        return jsonify({'status': 'success', **clv}), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/clv-config', methods=['POST'])
def handle_dataset_clv_config(dataset_id):
    try:
        import pandas as pd
        from core.artifact_store import save_model_artifact
        from core.churn_labeler import exclude_leakage_columns

        payload = request.get_json() or {}
        clv_config = validate_clv_config(payload)

        metadata = get_dataset_metadata(dataset_id)
        industry_id = metadata['industry']
        update_dataset_metadata(dataset_id, {'clv_config': clv_config})

        # If already trained, recompute clv_analysis on the saved artifact
        try:
            bundle = load_model_artifact(industry_id, dataset_id)
        except FileNotFoundError:
            return jsonify({
                'status': 'success',
                'dataset_id': dataset_id,
                'clv_config': clv_config,
                'message': 'Financial assumptions saved; they will be applied when the model is trained.',
            }), 200

        profile = get_industry_profile(industry_id)
        file_path = get_dataset_file_path(dataset_id)
        raw_df, _ = load_dataframe_from_path(file_path)
        mapped_df = apply_column_mapping(raw_df, metadata['column_mapping'])

        safe_features = bundle.get('expected_raw_features') or exclude_leakage_columns(
            list(mapped_df.columns),
            target_column=bundle.get('label_summary', {}).get('target_column'),
            industry_profile=profile,
            extra_leakage_cols=bundle.get('excluded_leakage_columns', []),
        )[0]

        X_cleaned = profile.clean_data(mapped_df[safe_features].copy())
        X_engineered = profile.engineer_features(X_cleaned)
        cat_cols = X_engineered.select_dtypes(include=['object', 'category', 'bool']).columns.tolist()
        X_encoded = pd.get_dummies(X_engineered, columns=cat_cols, drop_first=True).astype(float)
        X_encoded = X_encoded.reindex(columns=bundle['X_dummy_columns'], fill_value=0.0)

        full_scaled = bundle['scaler'].transform(X_encoded)
        full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]

        cur_cfg = metadata.get('currency_config')
        clv_analysis = compute_industry_clv(
            df=mapped_df,
            industry_id=industry_id,
            churn_probabilities=full_probas,
            dataset_id=dataset_id,
            clv_config=clv_config,
            currency_config=cur_cfg,
        )
        rar_analysis = compute_industry_rar(
            df=mapped_df,
            industry_id=industry_id,
            churn_probabilities=full_probas,
            dataset_id=dataset_id,
            clv_config=clv_config,
            currency_config=cur_cfg,
        )
        seg_analysis = compute_customer_segmentation(
            df=mapped_df,
            industry_id=industry_id,
            churn_probabilities=full_probas,
            dataset_id=dataset_id,
            clv_config=clv_config,
            segmentation_config=metadata.get('segmentation_config'),
            currency_config=cur_cfg,
        )
        rec_analysis = build_dataset_recommendations(
            df=mapped_df,
            industry_id=industry_id,
            churn_probabilities=full_probas,
            segmentation_analysis=seg_analysis,
            dataset_id=dataset_id,
            clv_config=clv_config,
        )
        bundle['dataset_summary']['currency'] = clv_analysis.get('currency')
        bundle['dataset_summary']['currency_context'] = clv_analysis.get('currency_context')
        bundle['dataset_summary']['clv_available'] = clv_analysis.get('clv_available', False)
        bundle['dataset_summary']['projected_clv_available'] = clv_analysis.get('projected_clv_available', False)
        bundle['dataset_summary']['clv_analysis'] = clv_analysis
        bundle['dataset_summary']['rar_analysis'] = rar_analysis
        bundle['dataset_summary']['segmentation_analysis'] = seg_analysis
        bundle['dataset_summary']['recommendation_analysis'] = rec_analysis
        save_model_artifact(industry_id, dataset_id, bundle, model_version=bundle.get('model_version', '1.0'))

        return jsonify({'status': 'success', **clv_analysis}), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/revenue-at-risk', methods=['GET'])
def handle_default_rar():
    try:
        bundle = load_or_train_model()
        summary = bundle.get('dataset_summary', {})
        rar = summary.get('rar_analysis') or {
            'revenue_at_risk_available': summary.get('financial_available', False),
            'revenue_at_risk_unavailable_reason': summary.get('financial_unavailable_reason', 'Revenue at Risk not available.'),
            'industry': bundle.get('industry', 'telco'),
            'dataset_id': bundle.get('dataset_id', 'ibm_telco_default'),
        }
        return jsonify({'status': 'success', **rar}), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/revenue-at-risk', methods=['GET'])
def handle_dataset_rar(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        bundle = load_model_artifact(metadata['industry'], dataset_id)
        summary = bundle.get('dataset_summary', {})
        rar = summary.get('rar_analysis') or {
            'revenue_at_risk_available': summary.get('financial_available', False),
            'revenue_at_risk_unavailable_reason': summary.get('financial_unavailable_reason', 'Revenue at Risk not available.'),
            'industry': bundle.get('industry'),
            'dataset_id': dataset_id,
        }
        return jsonify({'status': 'success', **rar}), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/segmentation', methods=['GET'])
def handle_default_segmentation():
    try:
        bundle = load_or_train_model()
        summary = bundle.get('dataset_summary', {})
        seg = summary.get('segmentation_analysis') or {
            'segmentation_available': False,
            'industry': bundle.get('industry', 'telco'),
            'dataset_id': bundle.get('dataset_id', 'ibm_telco_default'),
        }
        return jsonify({'status': 'success', **seg}), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/segmentation/config', methods=['POST'])
def handle_default_segmentation_config():
    try:
        import joblib
        from model import DATASET_PATH, MODEL_FILE_PATH

        payload = request.get_json() or {}
        seg_config = validate_segmentation_config(payload)
        bundle = load_or_train_model()
        profile = get_industry_profile('telco')
        X_encoded, _, _, raw_df, _ = profile.preprocess_dataset(DATASET_PATH)
        full_scaled = bundle['scaler'].transform(X_encoded)
        full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]
        clv_config = bundle.get('dataset_summary', {}).get('clv_analysis', {}).get('clv_config')

        seg_analysis = compute_customer_segmentation(
            df=raw_df,
            industry_id='telco',
            churn_probabilities=full_probas,
            dataset_id=bundle.get('dataset_id', 'ibm_telco_default'),
            clv_config=clv_config,
            segmentation_config=seg_config,
            currency_config=bundle.get('currency_config'),
        )
        bundle['segmentation_config'] = seg_config
        bundle['dataset_summary']['segmentation_analysis'] = seg_analysis
        joblib.dump(bundle, MODEL_FILE_PATH)
        return jsonify({'status': 'success', **seg_analysis}), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500



@app.route('/datasets/<dataset_id>/segmentation', methods=['GET'])
def handle_dataset_segmentation(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        bundle = load_model_artifact(metadata['industry'], dataset_id)
        summary = bundle.get('dataset_summary', {})
        seg = summary.get('segmentation_analysis') or {
            'segmentation_available': False,
            'industry': bundle.get('industry'),
            'dataset_id': dataset_id,
        }
        return jsonify({'status': 'success', **seg}), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/segmentation-config', methods=['POST'])
def handle_dataset_segmentation_config(dataset_id):
    try:
        import pandas as pd
        from core.artifact_store import save_model_artifact
        from core.churn_labeler import exclude_leakage_columns

        payload = request.get_json() or {}
        seg_config = validate_segmentation_config(payload)
        metadata = get_dataset_metadata(dataset_id)
        industry_id = metadata['industry']
        update_dataset_metadata(dataset_id, {'segmentation_config': seg_config})

        try:
            bundle = load_model_artifact(industry_id, dataset_id)
        except FileNotFoundError:
            return jsonify({
                'status': 'success',
                'dataset_id': dataset_id,
                'segmentation_config': seg_config,
                'message': 'Segmentation thresholds saved; they will be applied when the model is trained.',
            }), 200

        profile = get_industry_profile(industry_id)
        file_path = get_dataset_file_path(dataset_id)
        raw_df, _ = load_dataframe_from_path(file_path)
        mapped_df = apply_column_mapping(raw_df, metadata['column_mapping'])

        safe_features = bundle.get('expected_raw_features') or exclude_leakage_columns(
            list(mapped_df.columns),
            target_column=bundle.get('label_summary', {}).get('target_column'),
            industry_profile=profile,
            extra_leakage_cols=bundle.get('excluded_leakage_columns', []),
        )[0]

        X_cleaned = profile.clean_data(mapped_df[safe_features].copy())
        X_engineered = profile.engineer_features(X_cleaned)
        cat_cols = X_engineered.select_dtypes(include=['object', 'category', 'bool']).columns.tolist()
        X_encoded = pd.get_dummies(X_engineered, columns=cat_cols, drop_first=True).astype(float)
        X_encoded = X_encoded.reindex(columns=bundle['X_dummy_columns'], fill_value=0.0)

        full_scaled = bundle['scaler'].transform(X_encoded)
        full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]
        clv_config = metadata.get('clv_config')

        seg_analysis = compute_customer_segmentation(
            df=mapped_df,
            industry_id=industry_id,
            churn_probabilities=full_probas,
            dataset_id=dataset_id,
            clv_config=clv_config,
            segmentation_config=seg_config,
        )
        bundle['segmentation_config'] = seg_config
        bundle['dataset_summary']['segmentation_analysis'] = seg_analysis
        save_model_artifact(industry_id, dataset_id, bundle, model_version=bundle.get('model_version', '1.0'))
        return jsonify({'status': 'success', **seg_analysis}), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/recommendations', methods=['GET'])
def handle_default_recommendations():
    try:
        bundle = load_or_train_model()
        summary = bundle.get('dataset_summary', {})
        rec_data = summary.get('recommendation_analysis') or {
            'recommendations_available': False,
            'industry': bundle.get('industry', 'telco'),
            'dataset_id': bundle.get('dataset_id', 'ibm_telco_default'),
            'recommendations': [],
        }
        customer_id = request.args.get('customer_id')
        if customer_id:
            filtered = [r for r in rec_data.get('recommendations', []) if r.get('customer_id') == customer_id]
            return jsonify({'status': 'success', **rec_data, 'recommendations': filtered, 'total_recommendations': len(filtered)}), 200
        return jsonify({'status': 'success', **rec_data}), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/recommendations', methods=['GET'])
def handle_dataset_recommendations(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        bundle = load_model_artifact(metadata['industry'], dataset_id)
        summary = bundle.get('dataset_summary', {})
        rec_data = summary.get('recommendation_analysis') or {
            'recommendations_available': False,
            'industry': bundle.get('industry'),
            'dataset_id': dataset_id,
            'recommendations': [],
        }
        customer_id = request.args.get('customer_id')
        if customer_id:
            filtered = [r for r in rec_data.get('recommendations', []) if r.get('customer_id') == customer_id]
            return jsonify({'status': 'success', **rec_data, 'recommendations': filtered, 'total_recommendations': len(filtered)}), 200
        return jsonify({'status': 'success', **rec_data}), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/currency/config', methods=['POST'])
@app.route('/api/currency/config', methods=['POST'])
@app.route('/datasets/ibm_telco_default/currency-config', methods=['POST'])
def handle_default_currency_config():
    try:
        import joblib
        from model import DATASET_PATH, MODEL_FILE_PATH

        payload = request.get_json() or {}
        cur_config = validate_currency_config(payload, default_dataset_currency='USD')

        bundle = load_or_train_model()
        profile = get_industry_profile('telco')
        X_encoded, _, _, raw_df, _ = profile.preprocess_dataset(DATASET_PATH)
        full_scaled = bundle['scaler'].transform(X_encoded)
        full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]
        clv_config = bundle.get('dataset_summary', {}).get('clv_analysis', {}).get('clv_config')

        clv_analysis = compute_industry_clv(
            df=raw_df, industry_id='telco', churn_probabilities=full_probas,
            dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_config, currency_config=cur_config,
        )
        rar_analysis = compute_industry_rar(
            df=raw_df, industry_id='telco', churn_probabilities=full_probas,
            dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_config, currency_config=cur_config,
        )
        seg_analysis = compute_customer_segmentation(
            df=raw_df, industry_id='telco', churn_probabilities=full_probas,
            dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_config,
            segmentation_config=bundle.get('segmentation_config'), currency_config=cur_config,
        )
        rec_analysis = build_dataset_recommendations(
            df=raw_df, industry_id='telco', churn_probabilities=full_probas,
            segmentation_analysis=seg_analysis, dataset_id=bundle.get('dataset_id', 'ibm_telco_default'), clv_config=clv_config,
        )

        bundle['currency_config'] = cur_config
        bundle['dataset_summary']['currency'] = clv_analysis.get('currency')
        bundle['dataset_summary']['currency_context'] = clv_analysis.get('currency_context')
        if rar_analysis.get('revenue_at_risk_available'):
            bundle['dataset_summary']['total_revenue_at_risk'] = rar_analysis['summary']['total_monthly_revenue_at_risk']
            bundle['dataset_summary']['average_revenue_at_risk'] = rar_analysis['summary']['average_monthly_revenue_at_risk']
            bundle['dataset_summary']['annual_revenue_at_risk'] = round(rar_analysis['summary']['total_monthly_revenue_at_risk'] * 12, 2)
        bundle['dataset_summary']['clv_analysis'] = clv_analysis
        bundle['dataset_summary']['rar_analysis'] = rar_analysis
        bundle['dataset_summary']['segmentation_analysis'] = seg_analysis
        bundle['dataset_summary']['recommendation_analysis'] = rec_analysis
        joblib.dump(bundle, MODEL_FILE_PATH)

        return jsonify({
            'status': 'success',
            'currency_config': cur_config,
            'currency_context': clv_analysis.get('currency_context'),
        }), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500



@app.route('/datasets/<dataset_id>/currency-config', methods=['POST'])
@app.route('/api/datasets/<dataset_id>/currency-config', methods=['POST'])
def handle_dataset_currency_config(dataset_id):
    if dataset_id == 'ibm_telco_default':
        return handle_default_currency_config()
    try:
        import pandas as pd
        from core.artifact_store import save_model_artifact
        from core.churn_labeler import exclude_leakage_columns

        payload = request.get_json() or {}
        cur_config = validate_currency_config(payload)
        metadata = get_dataset_metadata(dataset_id)
        industry_id = metadata['industry']
        update_dataset_metadata(dataset_id, {'currency_config': cur_config})

        try:
            bundle = load_model_artifact(industry_id, dataset_id)
        except FileNotFoundError:
            return jsonify({
                'status': 'success',
                'dataset_id': dataset_id,
                'currency_config': cur_config,
                'message': 'Currency configuration saved; it will be applied when the model is trained.',
            }), 200

        profile = get_industry_profile(industry_id)
        file_path = get_dataset_file_path(dataset_id)
        raw_df, _ = load_dataframe_from_path(file_path)
        mapped_df = apply_column_mapping(raw_df, metadata['column_mapping'])

        safe_features = bundle.get('expected_raw_features') or exclude_leakage_columns(
            list(mapped_df.columns),
            target_column=bundle.get('label_summary', {}).get('target_column'),
            industry_profile=profile,
            extra_leakage_cols=bundle.get('excluded_leakage_columns', []),
        )[0]
        X_cleaned = profile.clean_data(mapped_df[safe_features].copy())
        X_engineered = profile.engineer_features(X_cleaned)
        cat_cols = X_engineered.select_dtypes(include=['object', 'category', 'bool']).columns.tolist()
        X_encoded = pd.get_dummies(X_engineered, columns=cat_cols, drop_first=True).astype(float)
        X_encoded = X_encoded.reindex(columns=bundle['X_dummy_columns'], fill_value=0.0)

        full_scaled = bundle['scaler'].transform(X_encoded)
        full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]
        clv_config = metadata.get('clv_config')

        clv_analysis = compute_industry_clv(
            df=mapped_df, industry_id=industry_id, churn_probabilities=full_probas,
            dataset_id=dataset_id, clv_config=clv_config, currency_config=cur_config,
        )
        rar_analysis = compute_industry_rar(
            df=mapped_df, industry_id=industry_id, churn_probabilities=full_probas,
            dataset_id=dataset_id, clv_config=clv_config, currency_config=cur_config,
        )
        seg_analysis = compute_customer_segmentation(
            df=mapped_df, industry_id=industry_id, churn_probabilities=full_probas,
            dataset_id=dataset_id, clv_config=clv_config,
            segmentation_config=metadata.get('segmentation_config'), currency_config=cur_config,
        )
        rec_analysis = build_dataset_recommendations(
            df=mapped_df, industry_id=industry_id, churn_probabilities=full_probas,
            segmentation_analysis=seg_analysis, dataset_id=dataset_id, clv_config=clv_config,
        )

        bundle['currency_config'] = cur_config
        bundle['dataset_summary']['currency'] = clv_analysis.get('currency')
        bundle['dataset_summary']['currency_context'] = clv_analysis.get('currency_context')
        if rar_analysis.get('revenue_at_risk_available'):
            bundle['dataset_summary']['total_revenue_at_risk'] = rar_analysis['summary']['total_monthly_revenue_at_risk']
            bundle['dataset_summary']['average_revenue_at_risk'] = rar_analysis['summary']['average_monthly_revenue_at_risk']
            bundle['dataset_summary']['annual_revenue_at_risk'] = round(rar_analysis['summary']['total_monthly_revenue_at_risk'] * 12, 2)
        bundle['dataset_summary']['clv_analysis'] = clv_analysis
        bundle['dataset_summary']['rar_analysis'] = rar_analysis
        bundle['dataset_summary']['segmentation_analysis'] = seg_analysis
        bundle['dataset_summary']['recommendation_analysis'] = rec_analysis
        save_model_artifact(industry_id, dataset_id, bundle, model_version=bundle.get('model_version', '1.0'))

        return jsonify({
            'status': 'success',
            'dataset_id': dataset_id,
            'currency_config': cur_config,
            'currency_context': clv_analysis.get('currency_context'),
        }), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


# ── Phase 3E: Retention Campaign Cost-Benefit Analysis ────────────────────────

def _evaluate_default_telco_campaign(payload):
    ctx = _get_telco_cached_context()
    bundle = ctx['bundle']
    raw_df = ctx['df']
    full_probas = ctx['probs']
    clv_config = bundle.get('dataset_summary', {}).get('clv_analysis', {}).get('clv_config')

    scenario = evaluate_campaign_scenario(
        df=raw_df,
        industry_id='telco',
        churn_probabilities=full_probas,
        campaign_input=payload,
        dataset_id=bundle.get('dataset_id', 'ibm_telco_default'),
        clv_config=clv_config,
        segmentation_config=bundle.get('segmentation_config'),
        currency_config=bundle.get('currency_config'),
    )
    return bundle, scenario


def _evaluate_dataset_campaign(dataset_id, payload):
    import pandas as pd
    from core.churn_labeler import exclude_leakage_columns

    metadata = get_dataset_metadata(dataset_id)
    industry_id = metadata['industry']
    bundle = load_model_artifact(industry_id, dataset_id)
    profile = get_industry_profile(industry_id)
    file_path = get_dataset_file_path(dataset_id)
    raw_df, _ = load_dataframe_from_path(file_path)
    mapped_df = apply_column_mapping(raw_df, metadata['column_mapping'])

    safe_features = bundle.get('expected_raw_features') or exclude_leakage_columns(
        list(mapped_df.columns),
        target_column=bundle.get('label_summary', {}).get('target_column'),
        industry_profile=profile,
        extra_leakage_cols=bundle.get('excluded_leakage_columns', []),
    )[0]
    X_cleaned = profile.clean_data(mapped_df[safe_features].copy())
    X_engineered = profile.engineer_features(X_cleaned)
    cat_cols = X_engineered.select_dtypes(include=['object', 'category', 'bool']).columns.tolist()
    X_encoded = pd.get_dummies(X_engineered, columns=cat_cols, drop_first=True).astype(float)
    X_encoded = X_encoded.reindex(columns=bundle['X_dummy_columns'], fill_value=0.0)

    full_scaled = bundle['scaler'].transform(X_encoded)
    full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]

    scenario = evaluate_campaign_scenario(
        df=mapped_df,
        industry_id=industry_id,
        churn_probabilities=full_probas,
        campaign_input=payload,
        dataset_id=dataset_id,
        clv_config=metadata.get('clv_config'),
        segmentation_config=metadata.get('segmentation_config'),
        currency_config=metadata.get('currency_config') or bundle.get('currency_config'),
    )
    return metadata, bundle, scenario


@app.route('/campaigns', methods=['GET'])
def handle_default_campaigns_list():
    try:
        bundle = load_or_train_model()
        summary = bundle.get('dataset_summary', {})
        scenarios = bundle.get('campaign_scenarios', [])
        active_cur = summary.get('currency') or (summary.get('currency_context') or {}).get('display_currency')
        clv_analysis = summary.get('clv_analysis') or {}
        return jsonify({
            'status': 'success',
            'industry': bundle.get('industry', 'telco'),
            'dataset_id': bundle.get('dataset_id', 'ibm_telco_default'),
            'active_currency': active_cur,
            'projected_clv_available': bool(clv_analysis.get('projected_clv_available')),
            'clv_config': clv_analysis.get('clv_config'),
            'target_segments': CAMPAIGN_TARGET_SEGMENTS,
            'campaign_types': CAMPAIGN_TYPES,
            'scenarios': scenarios,
            'comparison': compare_campaign_scenarios(scenarios, active_currency=active_cur),
        }), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/campaigns/preview', methods=['POST'])
def handle_default_campaign_preview():
    try:
        payload = request.get_json() or {}
        _, scenario = _evaluate_default_telco_campaign(payload)
        return jsonify({'status': 'success', 'scenario': scenario}), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500



@app.route('/campaigns', methods=['POST'])
def handle_default_campaign_save():
    try:
        import joblib
        from model import MODEL_FILE_PATH

        payload = request.get_json() or {}
        bundle, scenario = _evaluate_default_telco_campaign(payload)
        if not scenario.get('campaign_analysis_available'):
            return jsonify({
                'status': 'error',
                'message': scenario.get('unavailable_reason') or 'Campaign scenario could not be evaluated.',
                'scenario': scenario,
            }), 400

        scenarios = list(bundle.get('campaign_scenarios', []))
        scenarios.append(scenario)
        bundle['campaign_scenarios'] = scenarios
        joblib.dump(bundle, MODEL_FILE_PATH)

        active_cur = scenario.get('currency')
        return jsonify({
            'status': 'success',
            'scenario': scenario,
            'scenarios': scenarios,
            'comparison': compare_campaign_scenarios(scenarios, active_currency=active_cur),
        }), 201
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500



@app.route('/campaigns/compare', methods=['GET'])
def handle_default_campaign_compare():
    try:
        bundle = load_or_train_model()
        summary = bundle.get('dataset_summary', {})
        scenarios = bundle.get('campaign_scenarios', [])
        active_cur = summary.get('currency') or (summary.get('currency_context') or {}).get('display_currency')
        return jsonify({
            'status': 'success',
            'industry': bundle.get('industry', 'telco'),
            'dataset_id': bundle.get('dataset_id', 'ibm_telco_default'),
            **compare_campaign_scenarios(scenarios, active_currency=active_cur),
        }), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/campaigns', methods=['GET'])
def handle_dataset_campaigns_list(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        bundle = load_model_artifact(metadata['industry'], dataset_id)
        summary = bundle.get('dataset_summary', {})
        scenarios = metadata.get('campaign_scenarios', [])
        active_cur = summary.get('currency') or (summary.get('currency_context') or {}).get('display_currency')
        clv_analysis = summary.get('clv_analysis') or {}
        return jsonify({
            'status': 'success',
            'industry': bundle.get('industry'),
            'dataset_id': dataset_id,
            'active_currency': active_cur,
            'projected_clv_available': bool(clv_analysis.get('projected_clv_available')),
            'clv_config': metadata.get('clv_config') or clv_analysis.get('clv_config'),
            'target_segments': CAMPAIGN_TARGET_SEGMENTS,
            'campaign_types': CAMPAIGN_TYPES,
            'scenarios': scenarios,
            'comparison': compare_campaign_scenarios(scenarios, active_currency=active_cur),
        }), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/campaigns/preview', methods=['POST'])
def handle_dataset_campaign_preview(dataset_id):
    try:
        payload = request.get_json() or {}
        _, _, scenario = _evaluate_dataset_campaign(dataset_id, payload)
        return jsonify({'status': 'success', 'scenario': scenario}), 200
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/campaigns', methods=['POST'])
def handle_dataset_campaign_save(dataset_id):
    try:
        payload = request.get_json() or {}
        metadata, _, scenario = _evaluate_dataset_campaign(dataset_id, payload)
        if not scenario.get('campaign_analysis_available'):
            return jsonify({
                'status': 'error',
                'message': scenario.get('unavailable_reason') or 'Campaign scenario could not be evaluated.',
                'scenario': scenario,
            }), 400

        scenarios = list(metadata.get('campaign_scenarios', []))
        scenarios.append(scenario)
        update_dataset_metadata(dataset_id, {'campaign_scenarios': scenarios})

        active_cur = scenario.get('currency')
        return jsonify({
            'status': 'success',
            'dataset_id': dataset_id,
            'scenario': scenario,
            'scenarios': scenarios,
            'comparison': compare_campaign_scenarios(scenarios, active_currency=active_cur),
        }), 201
    except BadRequest:
        return jsonify({'status': 'error', 'message': 'Malformed JSON payload.'}), 400
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/campaigns/compare', methods=['GET'])
def handle_dataset_campaign_compare(dataset_id):
    try:
        metadata = get_dataset_metadata(dataset_id)
        bundle = load_model_artifact(metadata['industry'], dataset_id)
        summary = bundle.get('dataset_summary', {})
        scenarios = metadata.get('campaign_scenarios', [])
        active_cur = summary.get('currency') or (summary.get('currency_context') or {}).get('display_currency')
        return jsonify({
            'status': 'success',
            'industry': bundle.get('industry'),
            'dataset_id': dataset_id,
            **compare_campaign_scenarios(scenarios, active_currency=active_cur),
        }), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


# ── Phase 4A: Advanced Analytics Dashboard ───────────────────────────────────

@app.route('/datasets', methods=['GET'])
def handle_list_datasets():
    try:
        user_org_id = (getattr(g, 'current_user', None) or {}).get('organization', {}).get('org_id')
        datasets = []
        if user_org_id == DEFAULT_TELCO_DEMO_ORG_ID:
            datasets.append({
                'dataset_id': 'ibm_telco_default',
                'industry': 'telco',
                'industry_name': 'Telecommunications',
                'mode': 'default_telco',
                'label': 'IBM Telco Customer Churn (Default)',
                'training_status': 'trained',
            })
        for item in list_trained_datasets(organization_id=user_org_id):
            ind = item.get('industry')
            try:
                prof = get_industry_profile(ind)
                ind_name = prof.display_name
            except Exception:
                ind_name = ind
            datasets.append({
                'dataset_id': item['dataset_id'],
                'industry': ind,
                'industry_name': ind_name,
                'mode': 'custom',
                'label': f"{ind_name} ({item['dataset_id']})",
                'created_at': item.get('created_at'),
                'training_status': 'trained',
            })
        return jsonify({'status': 'success', 'datasets': datasets}), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/analytics', methods=['GET'])
def handle_default_analytics():
    try:
        ctx = _get_telco_cached_context()
        bundle = ctx['bundle']
        raw_df = ctx['df']
        y = ctx['y_series']

        analytics = build_analytics_summary(
            df=raw_df,
            industry_id='telco',
            dataset_id=bundle.get('dataset_id', 'ibm_telco_default'),
            bundle=bundle,
            y_series=y,
            campaign_scenarios=bundle.get('campaign_scenarios', []),
        )
        return jsonify({'status': 'success', **analytics}), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/analytics', methods=['GET'])
def handle_dataset_analytics(dataset_id):
    if dataset_id == 'ibm_telco_default':
        return handle_default_analytics()
    try:
        metadata = get_dataset_metadata(dataset_id)
        industry_id = metadata['industry']
        bundle = load_model_artifact(industry_id, dataset_id)
        file_path = get_dataset_file_path(dataset_id)
        raw_df, _ = load_dataframe_from_path(file_path)
        mapped_df = apply_column_mapping(raw_df, metadata['column_mapping'])

        y_series = None
        churn_cfg = metadata.get('churn_config')
        if churn_cfg:
            try:
                profile = get_industry_profile(industry_id)
                y_series, _ = generate_churn_labels(mapped_df, profile, churn_cfg)
            except Exception:
                y_series = None

        analytics = build_analytics_summary(
            df=mapped_df,
            industry_id=industry_id,
            dataset_id=dataset_id,
            bundle=bundle,
            y_series=y_series,
            campaign_scenarios=metadata.get('campaign_scenarios', []),
        )
        return jsonify({'status': 'success', **analytics}), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


# ── Phase 4B: CSV & PDF Reporting Endpoints ──────────────────────────────────

def _build_default_telco_report(report_type, max_rows=500):
    ctx = _get_telco_cached_context()
    bundle = ctx['bundle']
    raw_df = ctx['df']
    y = ctx['y_series']
    full_probas = ctx['probs']
    return build_report_payload(
        report_type=report_type,
        df=raw_df,
        industry_id='telco',
        dataset_id=bundle.get('dataset_id', 'ibm_telco_default'),
        bundle=bundle,
        y_series=y,
        churn_probabilities=full_probas,
        campaign_scenarios=bundle.get('campaign_scenarios', []),
        max_customer_rows=max_rows,
    )


def _build_dataset_report(dataset_id, report_type, max_rows=500):
    import pandas as pd
    from core.churn_labeler import exclude_leakage_columns

    metadata = get_dataset_metadata(dataset_id)
    industry_id = metadata['industry']
    bundle = load_model_artifact(industry_id, dataset_id)
    profile = get_industry_profile(industry_id)
    file_path = get_dataset_file_path(dataset_id)
    raw_df, _ = load_dataframe_from_path(file_path)
    mapped_df = apply_column_mapping(raw_df, metadata['column_mapping'])

    y_series = None
    churn_cfg = metadata.get('churn_config')
    if churn_cfg:
        try:
            y_series, _ = generate_churn_labels(mapped_df, profile, churn_cfg)
        except Exception:
            y_series = None

    safe_features = bundle.get('expected_raw_features') or exclude_leakage_columns(
        list(mapped_df.columns),
        target_column=bundle.get('label_summary', {}).get('target_column'),
        industry_profile=profile,
        extra_leakage_cols=bundle.get('excluded_leakage_columns', []),
    )[0]
    X_cleaned = profile.clean_data(mapped_df[safe_features].copy())
    X_engineered = profile.engineer_features(X_cleaned)
    cat_cols = X_engineered.select_dtypes(include=['object', 'category', 'bool']).columns.tolist()
    X_encoded = pd.get_dummies(X_engineered, columns=cat_cols, drop_first=True).astype(float)
    X_encoded = X_encoded.reindex(columns=bundle['X_dummy_columns'], fill_value=0.0)
    full_scaled = bundle['scaler'].transform(X_encoded)
    full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]

    return build_report_payload(
        report_type=report_type,
        df=mapped_df,
        industry_id=industry_id,
        dataset_id=dataset_id,
        bundle=bundle,
        y_series=y_series,
        churn_probabilities=full_probas,
        campaign_scenarios=metadata.get('campaign_scenarios', []),
        max_customer_rows=max_rows,
    )


@app.route('/reports/types', methods=['GET'])
def handle_report_types():
    return jsonify({
        'status': 'success',
        'report_types': [{'id': k, 'label': v} for k, v in REPORT_TYPES.items()],
    }), 200


@app.route('/reports/<report_type>', methods=['GET'])
def handle_default_report(report_type):
    try:
        payload = _build_default_telco_report(report_type, max_rows=200)
        return jsonify({'status': 'success', 'report': payload}), 200
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500



@app.route('/reports/<report_type>/csv', methods=['GET'])
def handle_default_report_csv(report_type):
    try:
        payload = _build_default_telco_report(report_type, max_rows=10000)
        csv_text = report_payload_to_csv(payload)
        filename = f"RetainSense_{report_type}_ibm_telco_default.csv"
        return Response(
            '\ufeff' + csv_text,
            mimetype='text/csv; charset=utf-8',
            headers={'Content-Disposition': f'attachment; filename="{filename}"'},
        )
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


# ── UI Phase 2: Customer Management & Customer Detail Endpoints ──────────────

def _load_default_telco_customer_context():
    ctx = _get_telco_cached_context()
    bundle = ctx['bundle']
    clv_config = (bundle.get('dataset_summary', {}).get('clv_analysis') or {}).get('clv_config')
    return {
        **ctx,
        'clv_config': clv_config,
        'segmentation_config': bundle.get('segmentation_config'),
        'currency_config': bundle.get('currency_config'),
    }


def _load_dataset_customer_context(dataset_id):
    import pandas as pd
    from core.churn_labeler import exclude_leakage_columns

    metadata = get_dataset_metadata(dataset_id)
    industry_id = metadata['industry']
    bundle = load_model_artifact(industry_id, dataset_id)
    profile = get_industry_profile(industry_id)
    file_path = get_dataset_file_path(dataset_id)
    raw_df, _ = load_dataframe_from_path(file_path)
    mapped_df = apply_column_mapping(raw_df, metadata['column_mapping'])

    y_series = None
    churn_cfg = metadata.get('churn_config')
    if churn_cfg:
        try:
            y_series, _ = generate_churn_labels(mapped_df, profile, churn_cfg)
        except Exception:
            y_series = None

    safe_features = bundle.get('expected_raw_features') or exclude_leakage_columns(
        list(mapped_df.columns),
        target_column=bundle.get('label_summary', {}).get('target_column'),
        industry_profile=profile,
        extra_leakage_cols=bundle.get('excluded_leakage_columns', []),
    )[0]
    X_cleaned = profile.clean_data(mapped_df[safe_features].copy())
    X_engineered = profile.engineer_features(X_cleaned)
    cat_cols = X_engineered.select_dtypes(include=['object', 'category', 'bool']).columns.tolist()
    X_encoded = pd.get_dummies(X_engineered, columns=cat_cols, drop_first=True).astype(float)
    X_encoded = X_encoded.reindex(columns=bundle['X_dummy_columns'], fill_value=0.0)

    full_scaled = bundle['scaler'].transform(X_encoded)
    full_probas = bundle['best_model'].predict_proba(full_scaled)[:, 1]
    return {
        'industry_id': industry_id,
        'bundle': bundle,
        'df': mapped_df,
        'X_scaled': full_scaled,
        'feature_names': list(X_encoded.columns),
        'probs': full_probas,
        'y_series': y_series,
        'clv_config': metadata.get('clv_config'),
        'segmentation_config': metadata.get('segmentation_config'),
        'currency_config': metadata.get('currency_config') or bundle.get('currency_config'),
    }


@app.route('/customers', methods=['GET'])
def handle_default_customers_list():
    try:
        ctx = _load_default_telco_customer_context()
        result = list_customers_paginated(
            df=ctx['df'],
            industry_id='telco',
            dataset_id=ctx['bundle'].get('dataset_id', 'ibm_telco_default'),
            probs=ctx['probs'],
            y_series=ctx['y_series'],
            clv_config=ctx['clv_config'],
            segmentation_config=ctx['segmentation_config'],
            currency_config=ctx['currency_config'],
            search=request.args.get('search', ''),
            risk_filter=request.args.get('risk', 'ALL'),
            segment_filter=request.args.get('segment', 'ALL'),
            sort_by=request.args.get('sort_by', 'churn_probability'),
            sort_dir=request.args.get('sort_dir', 'desc'),
            page=request.args.get('page', 1, type=int),
            page_size=request.args.get('page_size', 20, type=int),
        )
        return jsonify({'status': 'success', **result}), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/customers/<customer_id>', methods=['GET'])
def handle_default_customer_detail(customer_id):
    try:
        ctx = _load_default_telco_customer_context()
        detail = get_customer_detail(
            customer_id=customer_id,
            df=ctx['df'],
            X_scaled=ctx['X_scaled'],
            feature_names=ctx['feature_names'],
            industry_id='telco',
            dataset_id=ctx['bundle'].get('dataset_id', 'ibm_telco_default'),
            bundle=ctx['bundle'],
            probs=ctx['probs'],
            y_series=ctx['y_series'],
            clv_config=ctx['clv_config'],
            segmentation_config=ctx['segmentation_config'],
            currency_config=ctx['currency_config'],
        )
        if detail is None:
            return jsonify({'status': 'error', 'message': f"Customer '{customer_id}' not found."}), 404
        return jsonify({'status': 'success', 'customer': detail}), 200
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/customers', methods=['GET'])
def handle_dataset_customers_list(dataset_id):
    if dataset_id == 'ibm_telco_default':
        return handle_default_customers_list()
    try:
        ctx = _load_dataset_customer_context(dataset_id)
        result = list_customers_paginated(
            df=ctx['df'],
            industry_id=ctx['industry_id'],
            dataset_id=dataset_id,
            probs=ctx['probs'],
            y_series=ctx['y_series'],
            clv_config=ctx['clv_config'],
            segmentation_config=ctx['segmentation_config'],
            currency_config=ctx['currency_config'],
            search=request.args.get('search', ''),
            risk_filter=request.args.get('risk', 'ALL'),
            segment_filter=request.args.get('segment', 'ALL'),
            sort_by=request.args.get('sort_by', 'churn_probability'),
            sort_dir=request.args.get('sort_dir', 'desc'),
            page=request.args.get('page', 1, type=int),
            page_size=request.args.get('page_size', 20, type=int),
        )
        return jsonify({'status': 'success', **result}), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/customers/<customer_id>', methods=['GET'])
def handle_dataset_customer_detail(dataset_id, customer_id):
    if dataset_id == 'ibm_telco_default':
        return handle_default_customer_detail(customer_id)
    try:
        ctx = _load_dataset_customer_context(dataset_id)
        detail = get_customer_detail(
            customer_id=customer_id,
            df=ctx['df'],
            X_scaled=ctx['X_scaled'],
            feature_names=ctx['feature_names'],
            industry_id=ctx['industry_id'],
            dataset_id=dataset_id,
            bundle=ctx['bundle'],
            probs=ctx['probs'],
            y_series=ctx['y_series'],
            clv_config=ctx['clv_config'],
            segmentation_config=ctx['segmentation_config'],
            currency_config=ctx['currency_config'],
        )
        if detail is None:
            return jsonify({'status': 'error', 'message': f"Customer '{customer_id}' not found."}), 404
        return jsonify({'status': 'success', 'customer': detail}), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/reports/<report_type>', methods=['GET'])
def handle_dataset_report(dataset_id, report_type):
    if dataset_id == 'ibm_telco_default':
        return handle_default_report(report_type)
    try:
        payload = _build_dataset_report(dataset_id, report_type, max_rows=200)
        return jsonify({'status': 'success', 'report': payload}), 200
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


@app.route('/datasets/<dataset_id>/reports/<report_type>/csv', methods=['GET'])
def handle_dataset_report_csv(dataset_id, report_type):
    if dataset_id == 'ibm_telco_default':
        return handle_default_report_csv(report_type)
    try:
        payload = _build_dataset_report(dataset_id, report_type, max_rows=10000)
        csv_text = report_payload_to_csv(payload)
        filename = f"RetainSense_{report_type}_{dataset_id}.csv"
        return Response(
            '\ufeff' + csv_text,
            mimetype='text/csv; charset=utf-8',
            headers={'Content-Disposition': f'attachment; filename="{filename}"'},
        )
    except ArtifactSecurityError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except FileNotFoundError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 404
    except (ValueError, FileLoadError) as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except Exception:
        return jsonify({'status': 'error', 'message': 'An internal server error occurred.'}), 500


def _get_or_create_csrf_token():
    token = session.get('csrf_token')
    if not token:
        token = secrets.token_urlsafe(32)
        session['csrf_token'] = token
    return token


def _attach_csrf_cookie(response, token):
    response.set_cookie(
        'rs_csrf_token',
        token,
        httponly=False,
        samesite='Lax',
        secure=os.environ.get('FLASK_ENV') == 'production',
        path='/',
    )
    return response


def _verify_csrf_token():
    session_token = session.get('csrf_token')
    header_token = request.headers.get('X-CSRF-Token', '')
    if not session_token or not header_token:
        return False
    return hmac.compare_digest(str(session_token), str(header_token))


@app.route('/auth/csrf-token', methods=['GET'])
def handle_auth_csrf_token():
    token = _get_or_create_csrf_token()
    resp = jsonify({'status': 'success', 'csrf_token': token})
    return _attach_csrf_cookie(resp, token), 200


@app.route('/auth/register-company', methods=['POST'])
def handle_register_company():
    if not _verify_csrf_token():
        return jsonify({'status': 'error', 'message': 'Invalid or missing CSRF token.'}), 403
    try:
        payload = request.get_json(silent=True) or {}
        user = register_company(payload)
        session.clear()
        session.permanent = True
        session['user_id'] = user['user_id']
        session['organization_id'] = user['organization']['org_id']
        new_csrf = secrets.token_urlsafe(32)
        session['csrf_token'] = new_csrf
        resp = jsonify({
            'status': 'success',
            'authenticated': True,
            'user': user,
            'csrf_token': new_csrf,
        })
        return _attach_csrf_cookie(resp, new_csrf), 201
    except AuthValidationError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 400
    except AuthConflictError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 409
    except (PyMongoError, RuntimeError) as exc:
        return jsonify({
            'status': 'error',
            'message': f'Database error during registration ({type(exc).__name__}).',
        }), 503


@app.route('/auth/login', methods=['POST'])
def handle_auth_login():
    if not _verify_csrf_token():
        return jsonify({'status': 'error', 'message': 'Invalid or missing CSRF token.'}), 403
    try:
        payload = request.get_json(silent=True) or {}
        user = authenticate_user(payload)
        session.clear()
        session.permanent = True
        session['user_id'] = user['user_id']
        session['organization_id'] = user['organization']['org_id']
        new_csrf = secrets.token_urlsafe(32)
        session['csrf_token'] = new_csrf
        resp = jsonify({
            'status': 'success',
            'authenticated': True,
            'user': user,
            'csrf_token': new_csrf,
        })
        return _attach_csrf_cookie(resp, new_csrf), 200
    except AuthValidationError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 400
    except AuthUnauthorizedError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 401
    except (PyMongoError, RuntimeError) as exc:
        return jsonify({
            'status': 'error',
            'message': f'Database error during login ({type(exc).__name__}).',
        }), 503


@app.route('/auth/logout', methods=['POST'])
def handle_auth_logout():
    if not _verify_csrf_token():
        return jsonify({'status': 'error', 'message': 'Invalid or missing CSRF token.'}), 403
    session.clear()
    new_csrf = secrets.token_urlsafe(32)
    session['csrf_token'] = new_csrf
    resp = jsonify({
        'status': 'success',
        'authenticated': False,
        'csrf_token': new_csrf,
    })
    return _attach_csrf_cookie(resp, new_csrf), 200


@app.route('/auth/me', methods=['GET'])
def handle_auth_me():
    csrf_token = _get_or_create_csrf_token()
    user_id = session.get('user_id')
    if not user_id:
        resp = jsonify({
            'status': 'error',
            'authenticated': False,
            'message': 'Authentication required.',
            'csrf_token': csrf_token,
        })
        return _attach_csrf_cookie(resp, csrf_token), 401
    try:
        user = get_current_user(user_id)
        if not user:
            session.pop('user_id', None)
            session.pop('organization_id', None)
            resp = jsonify({
                'status': 'error',
                'authenticated': False,
                'message': 'Session is invalid or expired.',
                'csrf_token': csrf_token,
            })
            return _attach_csrf_cookie(resp, csrf_token), 401
        resp = jsonify({
            'status': 'success',
            'authenticated': True,
            'user': user,
            'csrf_token': csrf_token,
        })
        return _attach_csrf_cookie(resp, csrf_token), 200
    except (PyMongoError, RuntimeError) as exc:
        resp = jsonify({
            'status': 'error',
            'authenticated': False,
            'message': f'Database error verifying session ({type(exc).__name__}).',
        })
        return _attach_csrf_cookie(resp, csrf_token), 503


def _require_admin_user():
    user_id = session.get('user_id')
    if not user_id:
        return None, (jsonify({'status': 'error', 'message': 'Authentication required.'}), 401)
    user = get_current_user(user_id)
    if not user:
        session.pop('user_id', None)
        session.pop('organization_id', None)
        return None, (jsonify({'status': 'error', 'message': 'Session is invalid or expired.'}), 401)
    if user.get('role') != 'admin':
        return None, (jsonify({'status': 'error', 'message': 'Admin access required.'}), 403)
    return user, None


@app.route('/admin/users', methods=['GET'])
def handle_admin_list_users():
    try:
        admin_user, err_resp = _require_admin_user()
        if err_resp:
            return err_resp
        org_id = admin_user['organization']['org_id']
        users = list_organization_users(org_id)
        return jsonify({
            'status': 'success',
            'organization': admin_user['organization'],
            'users': users,
        }), 200
    except (PyMongoError, RuntimeError) as exc:
        return jsonify({
            'status': 'error',
            'message': f'Database error loading users ({type(exc).__name__}).',
        }), 503


@app.route('/admin/users', methods=['POST'])
def handle_admin_create_user():
    if not _verify_csrf_token():
        return jsonify({'status': 'error', 'message': 'Invalid or missing CSRF token.'}), 403
    try:
        admin_user, err_resp = _require_admin_user()
        if err_resp:
            return err_resp
        payload = request.get_json(silent=True) or {}
        org_id = admin_user['organization']['org_id']
        employee = create_organization_employee(org_id, payload)
        return jsonify({
            'status': 'success',
            'user': employee,
            'message': f"Employee account created for {employee['full_name']}.",
        }), 201
    except AuthValidationError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 400
    except AuthConflictError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 409
    except (PyMongoError, RuntimeError) as exc:
        return jsonify({
            'status': 'error',
            'message': f'Database error creating user ({type(exc).__name__}).',
        }), 503


@app.route('/admin/users/<user_id>/role', methods=['PATCH'])
def handle_admin_update_user_role(user_id):
    if not _verify_csrf_token():
        return jsonify({'status': 'error', 'message': 'Invalid or missing CSRF token.'}), 403
    try:
        admin_user, err_resp = _require_admin_user()
        if err_resp:
            return err_resp
        payload = request.get_json(silent=True) or {}
        org_id = admin_user['organization']['org_id']
        updated = update_employee_role(
            org_id,
            admin_user['user_id'],
            user_id,
            payload.get('role'),
        )
        return jsonify({
            'status': 'success',
            'user': updated,
            'message': f"Updated role for {updated['full_name']} to {updated['role'].title()}.",
        }), 200
    except AuthNotFoundError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 404
    except AuthValidationError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 400
    except (PyMongoError, RuntimeError) as exc:
        return jsonify({
            'status': 'error',
            'message': f'Database error updating role ({type(exc).__name__}).',
        }), 503


@app.route('/admin/users/<user_id>/status', methods=['PATCH'])
def handle_admin_update_user_status(user_id):
    if not _verify_csrf_token():
        return jsonify({'status': 'error', 'message': 'Invalid or missing CSRF token.'}), 403
    try:
        admin_user, err_resp = _require_admin_user()
        if err_resp:
            return err_resp
        payload = request.get_json(silent=True) or {}
        org_id = admin_user['organization']['org_id']
        updated = update_employee_status(
            org_id,
            admin_user['user_id'],
            user_id,
            payload.get('is_active'),
        )
        state_label = 'activated' if updated['is_active'] else 'deactivated'
        return jsonify({
            'status': 'success',
            'user': updated,
            'message': f"Account for {updated['full_name']} {state_label}.",
        }), 200
    except AuthNotFoundError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 404
    except AuthValidationError as exc:
        return jsonify({'status': 'error', 'message': str(exc)}), 400
    except (PyMongoError, RuntimeError) as exc:
        return jsonify({
            'status': 'error',
            'message': f'Database error updating status ({type(exc).__name__}).',
        }), 503


@app.route('/auth/db-status', methods=['GET'])
def handle_auth_db_status():
    status_info, error_msg = check_db_connection()
    if status_info.get('connected'):
        return jsonify({
            'status': 'success',
            'connected': True,
            'database': status_info['database'],
            'message': 'MongoDB Atlas connection is healthy.',
        }), 200
    return jsonify({
        'status': 'error',
        'connected': False,
        'database': status_info['database'],
        'message': error_msg or 'Database connection failed.',
    }), 503


if __name__ == "__main__":
    import os

    db_status, db_error = check_db_connection()
    if db_status.get('connected'):
        print(f"[RetainSense] MongoDB connected successfully (database: {db_status['database']})")
    else:
        print(f"[RetainSense] MongoDB connection failed: {db_error}")

    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, threaded=True)
