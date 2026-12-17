import datetime
import json
import os
import re
import uuid
import joblib

from core.file_loader import (
    generate_safe_filename,
    validate_file_extension,
    validate_file_size,
)

ARTIFACTS_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(os.path.dirname(__file__)), 'artifacts')
)
UPLOADS_DIR = os.path.join(ARTIFACTS_ROOT, 'uploads')
MODELS_DIR = os.path.join(ARTIFACTS_ROOT, 'models')

SAFE_ID_PATTERN = re.compile(r'^[a-zA-Z0-9_-]{1,64}$')
_dataset_indexes_initialized = False


def _sync_dataset_registry(metadata):
    """Best-effort sync of dataset ownership metadata to MongoDB 'datasets' collection."""
    global _dataset_indexes_initialized
    if not os.environ.get('MONGO_URI') or not metadata.get('dataset_id'):
        return
    try:
        from core.db import get_database
        db = get_database()
        if not _dataset_indexes_initialized:
            db['datasets'].create_index('dataset_id', unique=True)
            db['datasets'].create_index([('organization_id', 1), ('dataset_id', 1)])
            db['datasets'].create_index([('organization_id', 1), ('training_status', 1)])
            _dataset_indexes_initialized = True
        doc = {
            'dataset_id': metadata.get('dataset_id'),
            'organization_id': metadata.get('organization_id'),
            'industry': metadata.get('industry'),
            'dataset_version': metadata.get('dataset_version', '1.0'),
            'training_status': metadata.get('training_status', 'uploaded'),
            'created_at': metadata.get('created_at'),
            'updated_at': metadata.get('updated_at') or metadata.get('created_at'),
        }
        db['datasets'].update_one(
            {'dataset_id': doc['dataset_id']},
            {'$set': doc},
            upsert=True,
        )
    except Exception:
        # Keep local artifact store functional even if DB sync is skipped in offline tests
        pass


class ArtifactSecurityError(ValueError):
    """Raised when an artifact ID or path fails path-traversal or isolation checks."""


def _validate_safe_id(value, label='identifier'):
    if not value or not isinstance(value, str) or not SAFE_ID_PATTERN.match(value):
        raise ArtifactSecurityError(f"Invalid {label}: '{value}'.")
    return value


def _resolve_safe_path(base_dir, *parts):
    """Resolve a path and guarantee it stays strictly inside base_dir."""
    base_abs = os.path.abspath(base_dir)
    target_abs = os.path.abspath(os.path.join(base_abs, *parts))
    if os.path.commonpath([base_abs, target_abs]) != base_abs:
        raise ArtifactSecurityError("Path traversal attempt detected.")
    return target_abs


def _utc_now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def create_dataset_upload(file_storage, industry_id, original_filename=None, organization_id=None):
    """
    Validate and store an uploaded dataset in an isolated per-dataset directory
    using a server-generated filename and unique dataset_id.
    """
    _validate_safe_id(industry_id, label='industry')
    if organization_id is not None:
        _validate_safe_id(organization_id, label='organization_id')

    raw_name = original_filename or getattr(file_storage, 'filename', '')
    ext = validate_file_extension(raw_name)

    file_bytes = file_storage.read()
    validate_file_size(len(file_bytes))

    dataset_id = f"ds_{uuid.uuid4().hex[:12]}"
    safe_filename = generate_safe_filename(ext)

    dataset_dir = _resolve_safe_path(UPLOADS_DIR, dataset_id)
    os.makedirs(dataset_dir, exist_ok=True)

    file_path = _resolve_safe_path(dataset_dir, safe_filename)
    with open(file_path, 'wb') as f:
        f.write(file_bytes)

    metadata = {
        'dataset_id': dataset_id,
        'organization_id': organization_id,
        'dataset_version': '1.0',
        'industry': industry_id,
        'stored_filename': safe_filename,
        'file_extension': ext,
        'file_size_bytes': len(file_bytes),
        'created_at': _utc_now_iso(),
        'validation': None,
        'column_mapping': None,
        'churn_config': None,
    }

    meta_path = _resolve_safe_path(dataset_dir, 'metadata.json')
    with open(meta_path, 'w', encoding='utf-8') as f:
        json.dump(metadata, f, indent=2)

    _sync_dataset_registry(metadata)
    return metadata, file_path


def get_dataset_metadata(dataset_id):
    """Load metadata.json for a dataset_id with path-traversal protection."""
    _validate_safe_id(dataset_id, label='dataset_id')
    meta_path = _resolve_safe_path(UPLOADS_DIR, dataset_id, 'metadata.json')
    if not os.path.exists(meta_path):
        raise FileNotFoundError(f"Dataset '{dataset_id}' not found.")
    with open(meta_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def verify_dataset_ownership(dataset_id, organization_id):
    """Verify dataset exists and belongs to the given organization_id."""
    if not organization_id:
        raise FileNotFoundError(f"Dataset '{dataset_id}' not found.")
    metadata = get_dataset_metadata(dataset_id)
    if metadata.get('organization_id') != organization_id:
        raise FileNotFoundError(f"Dataset '{dataset_id}' not found.")
    return metadata


def update_dataset_metadata(dataset_id, updates):
    """Update and persist metadata.json for an existing dataset_id."""
    metadata = get_dataset_metadata(dataset_id)
    metadata.update(updates)
    metadata['updated_at'] = _utc_now_iso()
    meta_path = _resolve_safe_path(UPLOADS_DIR, dataset_id, 'metadata.json')
    with open(meta_path, 'w', encoding='utf-8') as f:
        json.dump(metadata, f, indent=2)
    _sync_dataset_registry(metadata)
    return metadata


def get_dataset_file_path(dataset_id):
    """Return the verified server-side file path for a stored dataset."""
    metadata = get_dataset_metadata(dataset_id)
    stored_filename = metadata['stored_filename']
    file_path = _resolve_safe_path(UPLOADS_DIR, dataset_id, stored_filename)
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Stored file for dataset '{dataset_id}' is missing.")
    return file_path


def save_model_artifact(industry_id, dataset_id, model_bundle, training_config=None, model_version='1.0'):
    """
    Save an isolated model bundle and separate metadata.json for (industry_id, dataset_id).
    Prevents cross-dataset or cross-industry artifact collisions.
    """
    _validate_safe_id(industry_id, label='industry')
    _validate_safe_id(dataset_id, label='dataset_id')

    dataset_meta = get_dataset_metadata(dataset_id)
    if dataset_meta.get('industry') != industry_id:
        raise ArtifactSecurityError(
            f"Dataset '{dataset_id}' belongs to industry '{dataset_meta.get('industry')}', not '{industry_id}'."
        )

    model_dir = _resolve_safe_path(MODELS_DIR, industry_id, dataset_id)
    os.makedirs(model_dir, exist_ok=True)

    org_id = dataset_meta.get('organization_id')
    if org_id:
        model_bundle['organization_id'] = org_id

    bundle_path = _resolve_safe_path(model_dir, 'model_bundle.pkl')
    joblib.dump(model_bundle, bundle_path)

    artifact_meta = {
        'industry': industry_id,
        'dataset_id': dataset_id,
        'organization_id': org_id,
        'dataset_version': dataset_meta.get('dataset_version', '1.0'),
        'model_version': model_version,
        'selected_model': model_bundle.get('selected_model'),
        'training_config': training_config or model_bundle.get('training_config', {}),
        'saved_at': _utc_now_iso(),
    }

    meta_path = _resolve_safe_path(model_dir, 'metadata.json')
    with open(meta_path, 'w', encoding='utf-8') as f:
        json.dump(artifact_meta, f, indent=2)

    return artifact_meta, bundle_path


def load_model_artifact(industry_id, dataset_id, organization_id=None):
    """
    Load an isolated model bundle for (industry_id, dataset_id) and verify
    that the bundle metadata matches the requested industry, dataset_id, and organization.
    """
    _validate_safe_id(industry_id, label='industry')
    _validate_safe_id(dataset_id, label='dataset_id')

    if organization_id is not None:
        verify_dataset_ownership(dataset_id, organization_id)

    model_dir = _resolve_safe_path(MODELS_DIR, industry_id, dataset_id)
    bundle_path = _resolve_safe_path(model_dir, 'model_bundle.pkl')
    if not os.path.exists(bundle_path):
        raise FileNotFoundError(
            f"No trained model artifact found for industry '{industry_id}' and dataset '{dataset_id}'."
        )

    bundle = joblib.load(bundle_path)
    if bundle.get('industry') != industry_id or bundle.get('dataset_id') != dataset_id:
        raise ArtifactSecurityError(
            "Loaded model artifact metadata does not match requested industry and dataset_id."
        )
    if organization_id is not None and bundle.get('organization_id') != organization_id:
        raise FileNotFoundError(
            f"No trained model artifact found for dataset '{dataset_id}'."
        )
    return bundle


def list_trained_datasets(organization_id=None):
    """Return metadata summaries for trained uploaded datasets belonging to organization_id."""
    if not os.path.exists(UPLOADS_DIR):
        return []
    datasets = []
    for entry in sorted(os.listdir(UPLOADS_DIR)):
        if not SAFE_ID_PATTERN.match(entry):
            continue
        meta_path = _resolve_safe_path(UPLOADS_DIR, entry, 'metadata.json')
        if not os.path.exists(meta_path):
            continue
        try:
            with open(meta_path, 'r', encoding='utf-8') as f:
                meta = json.load(f)
            if organization_id is not None and meta.get('organization_id') != organization_id:
                continue
            if meta.get('training_status') == 'trained':
                datasets.append({
                    'dataset_id': meta.get('dataset_id', entry),
                    'organization_id': meta.get('organization_id'),
                    'industry': meta.get('industry'),
                    'dataset_version': meta.get('dataset_version', '1.0'),
                    'created_at': meta.get('created_at'),
                    'training_status': 'trained',
                })
        except Exception:
            continue
    return datasets
