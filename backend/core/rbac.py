"""Centralized Role-Based Access Control (RBAC) policy for RetainSense."""

import re

ROLE_PERMISSIONS = {
    'admin': {
        'admin_users',
        'dataset_manage',
        'dataset_read',
        'model_train',
        'model_read',
        'predict',
        'customers',
        'dashboard',
        'analytics',
        'reports',
        'financial_read',
        'financial_config',
        'recommendations',
        'campaigns',
    },
    'analyst': {
        'dataset_manage',
        'dataset_read',
        'model_train',
        'model_read',
        'predict',
        'dashboard',
        'analytics',
        'reports',
        'financial_read',
        'financial_config',
    },
    'manager': {
        'dataset_read',
        'model_read',
        'predict',
        'customers',
        'dashboard',
        'analytics',
        'reports',
        'financial_read',
        'financial_config',
        'recommendations',
        'campaigns',
    },
}

_PUBLIC_PATHS = {
    '/',
    '/auth/csrf-token',
    '/auth/register-company',
    '/auth/login',
    '/auth/logout',
    '/auth/me',
    '/auth/db-status',
}

_ROUTE_RULES = [
    # Admin user management
    (re.compile(r'^/admin/users(?:/[^/]+/(?:role|status))?$'), None, 'admin_users'),

    # Model training
    (re.compile(r'^/train$'), {'POST'}, 'model_train'),
    (re.compile(r'^/datasets/[^/]+/train$'), {'POST'}, 'model_train'),

    # Dataset upload & configuration (mutate)
    (re.compile(r'^/datasets/upload$'), {'POST'}, 'dataset_manage'),
    (re.compile(r'^/datasets/[^/]+/(?:mapping|validate|churn-config|features)$'), {'POST'}, 'dataset_manage'),

    # Campaigns (read & mutate)
    (re.compile(r'^/campaigns(?:/(?:preview|compare))?$'), None, 'campaigns'),
    (re.compile(r'^/datasets/[^/]+/campaigns(?:/(?:preview|compare))?$'), None, 'campaigns'),

    # Recommendations
    (re.compile(r'^/recommendations$'), {'GET'}, 'recommendations'),
    (re.compile(r'^/datasets/[^/]+/recommendations$'), {'GET'}, 'recommendations'),

    # Customer management
    (re.compile(r'^/customers(?:/[^/]+)?$'), {'GET'}, 'customers'),
    (re.compile(r'^/datasets/[^/]+/customers(?:/[^/]+)?$'), {'GET'}, 'customers'),

    # Prediction
    (re.compile(r'^/predict$'), {'POST'}, 'predict'),
    (re.compile(r'^/datasets/[^/]+/predict$'), {'POST'}, 'predict'),

    # Dashboard
    (re.compile(r'^/dashboard$'), {'GET'}, 'dashboard'),
    (re.compile(r'^/datasets/[^/]+/dashboard$'), {'GET'}, 'dashboard'),

    # Analytics & Reports
    (re.compile(r'^/analytics$'), {'GET'}, 'analytics'),
    (re.compile(r'^/datasets/[^/]+/analytics$'), {'GET'}, 'analytics'),
    (re.compile(r'^/reports(?:/[^/]+(?:/csv)?)?$'), {'GET'}, 'reports'),
    (re.compile(r'^/datasets/[^/]+/reports/[^/]+(?:/csv)?$'), {'GET'}, 'reports'),

    # Model analysis & feature importance
    (re.compile(r'^/(?:model-analysis|metrics|model-comparison|feature-importance)$'), {'GET'}, 'model_read'),
    (re.compile(r'^/datasets/[^/]+/model-analysis$'), {'GET'}, 'model_read'),

    # Financial read & config (CLV, RaR, Segmentation, Currency)
    (re.compile(r'^/(?:clv|revenue-at-risk|segmentation)$'), {'GET'}, 'financial_read'),
    (re.compile(r'^/datasets/[^/]+/(?:clv|revenue-at-risk|segmentation)$'), {'GET'}, 'financial_read'),
    (re.compile(r'^/(?:clv/config|segmentation/config|currency/config)$'), {'POST'}, 'financial_config'),
    (re.compile(r'^/datasets/[^/]+/(?:clv-config|segmentation-config|currency-config)$'), {'POST'}, 'financial_config'),

    # Dataset & industry read
    (re.compile(r'^/industries(?:/[^/]+/schema)?$'), {'GET'}, 'dataset_read'),
    (re.compile(r'^/datasets(?:/[^/]+(?:/(?:features|target-detection))?)?$'), {'GET'}, 'dataset_read'),
]


def is_public_request(path, method):
    if method == 'OPTIONS':
        return True
    return path in _PUBLIC_PATHS


def resolve_required_permission(path, method):
    """Return the RBAC permission key required for (path, method), or None if unmatched."""
    for pattern, methods, permission in _ROUTE_RULES:
        if pattern.match(path):
            if methods is None or method in methods:
                return permission
    return None


def role_has_permission(role, permission):
    if not role or not permission:
        return False
    return permission in ROLE_PERMISSIONS.get(str(role).lower(), set())


_DATASET_ID_RE = re.compile(r'^/datasets/([^/]+)(?:/.*)?$')
_DEFAULT_TELCO_DATA_PATHS = (
    re.compile(r'^/(?:dashboard|train|predict|model-analysis|metrics|model-comparison|feature-importance)$'),
    re.compile(r'^/(?:clv|revenue-at-risk|segmentation|recommendations|analytics)(?:/config)?$'),
    re.compile(r'^/currency/config$'),
    re.compile(r'^/campaigns(?:/(?:preview|compare))?$'),
    re.compile(r'^/reports(?:/[^/]+(?:/csv)?)?$'),
    re.compile(r'^/customers(?:/[^/]+)?$'),
)


def extract_dataset_id_from_path(path):
    """Return dataset_id from /datasets/<dataset_id>/... or None (excluding /datasets/upload)."""
    match = _DATASET_ID_RE.match(path)
    if not match:
        return None
    dataset_id = match.group(1)
    if dataset_id == 'upload':
        return None
    return dataset_id


def is_default_telco_data_route(path):
    """Return True when path targets the default IBM Telco dataset."""
    return any(pattern.match(path) for pattern in _DEFAULT_TELCO_DATA_PATHS)
