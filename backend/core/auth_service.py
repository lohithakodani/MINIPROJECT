"""Company registration and session authentication service for RetainSense."""

import datetime
import re
import uuid
import bcrypt
from pymongo.errors import DuplicateKeyError

from core.db import get_database

_EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
_indexes_initialized = False


class AuthValidationError(ValueError):
    """Raised when registration or login inputs fail validation."""


class AuthConflictError(ValueError):
    """Raised when attempting to register with an already-used email."""


class AuthUnauthorizedError(ValueError):
    """Raised when credentials are invalid or user is unauthorized."""


class AuthNotFoundError(ValueError):
    """Raised when a requested user does not exist in the organization."""


EMPLOYEE_ROLES = ('analyst', 'manager')


def _utc_now():
    return datetime.datetime.now(datetime.timezone.utc)


def _ensure_indexes(db):
    global _indexes_initialized
    if _indexes_initialized:
        return
    db['organizations'].create_index('org_id', unique=True)
    db['users'].create_index('email', unique=True)
    db['users'].create_index('user_id', unique=True)
    _indexes_initialized = True


def _serialize_auth_user(user_doc, org_doc):
    return {
        'user_id': user_doc['user_id'],
        'full_name': user_doc['full_name'],
        'email': user_doc['email'],
        'role': user_doc.get('role', 'admin'),
        'organization': {
            'org_id': org_doc['org_id'] if org_doc else user_doc.get('organization_id'),
            'name': org_doc['name'] if org_doc else '',
        },
    }


def validate_registration_payload(payload):
    if not isinstance(payload, dict):
        raise AuthValidationError('Invalid request payload.')

    company_name = str(payload.get('company_name') or '').strip()
    full_name = str(payload.get('full_name') or '').strip()
    email = str(payload.get('email') or '').strip().lower()
    password = payload.get('password')
    confirm_password = payload.get('confirm_password')

    if len(company_name) < 2 or len(company_name) > 120:
        raise AuthValidationError('Company name must be between 2 and 120 characters.')
    if len(full_name) < 2 or len(full_name) > 100:
        raise AuthValidationError('Full name must be between 2 and 100 characters.')
    if not email or len(email) > 254 or not _EMAIL_RE.match(email):
        raise AuthValidationError('Please enter a valid work email address.')
    if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
        raise AuthValidationError('Password must be between 8 and 128 characters.')
    if not re.search(r'[A-Za-z]', password) or not re.search(r'\d', password):
        raise AuthValidationError('Password must include at least one letter and one number.')
    if password != confirm_password:
        raise AuthValidationError('Password and confirm password do not match.')

    return {
        'company_name': company_name,
        'full_name': full_name,
        'email': email,
        'password': password,
    }


def register_company(payload):
    """Create an organization and its initial admin user in MongoDB."""
    clean = validate_registration_payload(payload)
    db = get_database()
    _ensure_indexes(db)

    if db['users'].find_one({'email': clean['email']}, {'_id': 1}):
        raise AuthConflictError('An account with this email address already exists.')

    password_hash = bcrypt.hashpw(
        clean['password'].encode('utf-8'),
        bcrypt.gensalt(),
    ).decode('utf-8')

    now = _utc_now()
    org_id = f"org_{uuid.uuid4().hex[:12]}"
    user_id = f"usr_{uuid.uuid4().hex[:12]}"

    org_doc = {
        'org_id': org_id,
        'name': clean['company_name'],
        'created_at': now,
    }
    user_doc = {
        'user_id': user_id,
        'organization_id': org_id,
        'full_name': clean['full_name'],
        'email': clean['email'],
        'password_hash': password_hash,
        'role': 'admin',
        'is_active': True,
        'created_at': now,
    }

    try:
        db['organizations'].insert_one(org_doc)
        db['users'].insert_one(user_doc)
    except DuplicateKeyError:
        # Roll back orphan org if user insert raced on unique email index
        db['organizations'].delete_one({'org_id': org_id})
        raise AuthConflictError('An account with this email address already exists.')

    return _serialize_auth_user(user_doc, org_doc)


def authenticate_user(payload):
    """Verify email and bcrypt password hash and return safe user context."""
    if not isinstance(payload, dict):
        raise AuthValidationError('Invalid request payload.')

    email = str(payload.get('email') or '').strip().lower()
    password = payload.get('password')

    if not email or not _EMAIL_RE.match(email):
        raise AuthValidationError('Please enter a valid email address.')
    if not isinstance(password, str) or not password:
        raise AuthValidationError('Password is required.')

    db = get_database()
    _ensure_indexes(db)

    user_doc = db['users'].find_one({'email': email})
    if not user_doc or not user_doc.get('is_active', True):
        raise AuthUnauthorizedError('Invalid email or password.')

    stored_hash = user_doc.get('password_hash') or ''
    if not stored_hash or not bcrypt.checkpw(password.encode('utf-8'), stored_hash.encode('utf-8')):
        raise AuthUnauthorizedError('Invalid email or password.')

    org_doc = db['organizations'].find_one({'org_id': user_doc.get('organization_id')})
    return _serialize_auth_user(user_doc, org_doc)


def _serialize_org_user(user_doc):
    created_at = user_doc.get('created_at')
    if isinstance(created_at, datetime.datetime):
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=datetime.timezone.utc)
        created_iso = created_at.isoformat()
    else:
        created_iso = str(created_at) if created_at else None

    return {
        'user_id': user_doc['user_id'],
        'organization_id': user_doc.get('organization_id'),
        'full_name': user_doc.get('full_name', ''),
        'email': user_doc.get('email', ''),
        'role': user_doc.get('role', 'analyst'),
        'is_active': bool(user_doc.get('is_active', True)),
        'created_at': created_iso,
    }


def _validate_password_fields(password, confirm_password):
    if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
        raise AuthValidationError('Password must be between 8 and 128 characters.')
    if not re.search(r'[A-Za-z]', password) or not re.search(r'\d', password):
        raise AuthValidationError('Password must include at least one letter and one number.')
    if password != confirm_password:
        raise AuthValidationError('Password and confirm password do not match.')


def list_organization_users(organization_id):
    """Return all users belonging to the given organization without password hashes."""
    if not organization_id:
        return []
    db = get_database()
    _ensure_indexes(db)
    cursor = db['users'].find(
        {'organization_id': organization_id},
        {'_id': 0, 'password_hash': 0},
    ).sort('created_at', -1)
    return [_serialize_org_user(doc) for doc in cursor]


def create_organization_employee(organization_id, payload):
    """Create an Analyst or Manager user inside the admin's organization."""
    if not organization_id:
        raise AuthValidationError('Organization context is missing.')
    if not isinstance(payload, dict):
        raise AuthValidationError('Invalid request payload.')

    full_name = str(payload.get('full_name') or '').strip()
    email = str(payload.get('email') or '').strip().lower()
    password = payload.get('password')
    confirm_password = payload.get('confirm_password')
    role = str(payload.get('role') or '').strip().lower()

    if len(full_name) < 2 or len(full_name) > 100:
        raise AuthValidationError('Full name must be between 2 and 100 characters.')
    if not email or len(email) > 254 or not _EMAIL_RE.match(email):
        raise AuthValidationError('Please enter a valid work email address.')
    if role not in EMPLOYEE_ROLES:
        raise AuthValidationError('Employee role must be either Analyst or Manager.')
    _validate_password_fields(password, confirm_password)

    db = get_database()
    _ensure_indexes(db)

    if db['users'].find_one({'email': email}, {'_id': 1}):
        raise AuthConflictError('An account with this email address already exists.')

    password_hash = bcrypt.hashpw(
        password.encode('utf-8'),
        bcrypt.gensalt(),
    ).decode('utf-8')

    user_doc = {
        'user_id': f"usr_{uuid.uuid4().hex[:12]}",
        'organization_id': organization_id,
        'full_name': full_name,
        'email': email,
        'password_hash': password_hash,
        'role': role,
        'is_active': True,
        'created_at': _utc_now(),
    }

    try:
        db['users'].insert_one(user_doc)
    except DuplicateKeyError:
        raise AuthConflictError('An account with this email address already exists.')

    return _serialize_org_user(user_doc)


def update_employee_role(organization_id, acting_admin_user_id, target_user_id, new_role):
    """Change an employee's role (Analyst/Manager) within the admin's organization."""
    clean_role = str(new_role or '').strip().lower()
    if clean_role not in EMPLOYEE_ROLES:
        raise AuthValidationError('Role must be either Analyst or Manager.')

    db = get_database()
    _ensure_indexes(db)

    target = db['users'].find_one(
        {'user_id': target_user_id, 'organization_id': organization_id},
        {'_id': 0, 'password_hash': 0},
    )
    if not target:
        raise AuthNotFoundError('Employee not found in your organization.')
    if target_user_id == acting_admin_user_id or target.get('role') == 'admin':
        raise AuthValidationError('The primary Admin role cannot be changed.')

    db['users'].update_one(
        {'user_id': target_user_id, 'organization_id': organization_id},
        {'$set': {'role': clean_role}},
    )
    target['role'] = clean_role
    return _serialize_org_user(target)


def update_employee_status(organization_id, acting_admin_user_id, target_user_id, is_active):
    """Activate or deactivate an employee account within the admin's organization."""
    if not isinstance(is_active, bool):
        raise AuthValidationError('Account status must be a boolean value.')
    if target_user_id == acting_admin_user_id and not is_active:
        raise AuthValidationError('You cannot deactivate your own Admin account.')

    db = get_database()
    _ensure_indexes(db)

    target = db['users'].find_one(
        {'user_id': target_user_id, 'organization_id': organization_id},
        {'_id': 0, 'password_hash': 0},
    )
    if not target:
        raise AuthNotFoundError('Employee not found in your organization.')
    if target.get('role') == 'admin' and not is_active:
        raise AuthValidationError('Admin accounts cannot be deactivated.')

    db['users'].update_one(
        {'user_id': target_user_id, 'organization_id': organization_id},
        {'$set': {'is_active': is_active}},
    )
    target['is_active'] = is_active
    return _serialize_org_user(target)


def get_current_user(user_id):
    """Fetch active authenticated user and organization by user_id."""
    if not user_id:
        return None
    db = get_database()
    user_doc = db['users'].find_one({'user_id': user_id, 'is_active': True})
    if not user_doc:
        return None
    org_doc = db['organizations'].find_one({'org_id': user_doc.get('organization_id')})
    return _serialize_auth_user(user_doc, org_doc)


def _serialize_org_user(user_doc):
    created_at = user_doc.get('created_at')
    if isinstance(created_at, datetime.datetime):
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=datetime.timezone.utc)
        created_iso = created_at.isoformat()
    else:
        created_iso = str(created_at) if created_at else None

    return {
        'user_id': user_doc['user_id'],
        'organization_id': user_doc.get('organization_id'),
        'full_name': user_doc.get('full_name', ''),
        'email': user_doc.get('email', ''),
        'role': user_doc.get('role', 'analyst'),
        'is_active': bool(user_doc.get('is_active', True)),
        'created_at': created_iso,
    }


def _validate_password_fields(password, confirm_password):
    if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
        raise AuthValidationError('Password must be between 8 and 128 characters.')
    if not re.search(r'[A-Za-z]', password) or not re.search(r'\d', password):
        raise AuthValidationError('Password must include at least one letter and one number.')
    if password != confirm_password:
        raise AuthValidationError('Password and confirm password do not match.')


def list_organization_users(organization_id):
    """Return all users belonging to the given organization without password hashes."""
    if not organization_id:
        return []
    db = get_database()
    _ensure_indexes(db)
    cursor = db['users'].find(
        {'organization_id': organization_id},
        {'_id': 0, 'password_hash': 0},
    ).sort('created_at', -1)
    return [_serialize_org_user(doc) for doc in cursor]


def create_organization_employee(organization_id, payload):
    """Create an Analyst or Manager user inside the admin's organization."""
    if not organization_id:
        raise AuthValidationError('Organization context is missing.')
    if not isinstance(payload, dict):
        raise AuthValidationError('Invalid request payload.')

    full_name = str(payload.get('full_name') or '').strip()
    email = str(payload.get('email') or '').strip().lower()
    password = payload.get('password')
    confirm_password = payload.get('confirm_password')
    role = str(payload.get('role') or '').strip().lower()

    if len(full_name) < 2 or len(full_name) > 100:
        raise AuthValidationError('Full name must be between 2 and 100 characters.')
    if not email or len(email) > 254 or not _EMAIL_RE.match(email):
        raise AuthValidationError('Please enter a valid work email address.')
    if role not in EMPLOYEE_ROLES:
        raise AuthValidationError('Employee role must be either Analyst or Manager.')
    _validate_password_fields(password, confirm_password)

    db = get_database()
    _ensure_indexes(db)

    if db['users'].find_one({'email': email}, {'_id': 1}):
        raise AuthConflictError('An account with this email address already exists.')

    password_hash = bcrypt.hashpw(
        password.encode('utf-8'),
        bcrypt.gensalt(),
    ).decode('utf-8')

    user_doc = {
        'user_id': f"usr_{uuid.uuid4().hex[:12]}",
        'organization_id': organization_id,
        'full_name': full_name,
        'email': email,
        'password_hash': password_hash,
        'role': role,
        'is_active': True,
        'created_at': _utc_now(),
    }

    try:
        db['users'].insert_one(user_doc)
    except DuplicateKeyError:
        raise AuthConflictError('An account with this email address already exists.')

    return _serialize_org_user(user_doc)


def update_employee_role(organization_id, acting_admin_user_id, target_user_id, new_role):
    """Change an employee's role (Analyst/Manager) within the admin's organization."""
    clean_role = str(new_role or '').strip().lower()
    if clean_role not in EMPLOYEE_ROLES:
        raise AuthValidationError('Role must be either Analyst or Manager.')

    db = get_database()
    _ensure_indexes(db)

    target = db['users'].find_one(
        {'user_id': target_user_id, 'organization_id': organization_id},
        {'_id': 0, 'password_hash': 0},
    )
    if not target:
        raise AuthNotFoundError('Employee not found in your organization.')
    if target_user_id == acting_admin_user_id or target.get('role') == 'admin':
        raise AuthValidationError('The primary Admin role cannot be changed.')

    db['users'].update_one(
        {'user_id': target_user_id, 'organization_id': organization_id},
        {'$set': {'role': clean_role}},
    )
    target['role'] = clean_role
    return _serialize_org_user(target)


def update_employee_status(organization_id, acting_admin_user_id, target_user_id, is_active):
    """Activate or deactivate an employee account within the admin's organization."""
    if not isinstance(is_active, bool):
        raise AuthValidationError('Account status must be a boolean value.')
    if target_user_id == acting_admin_user_id and not is_active:
        raise AuthValidationError('You cannot deactivate your own Admin account.')

    db = get_database()
    _ensure_indexes(db)

    target = db['users'].find_one(
        {'user_id': target_user_id, 'organization_id': organization_id},
        {'_id': 0, 'password_hash': 0},
    )
    if not target:
        raise AuthNotFoundError('Employee not found in your organization.')
    if target.get('role') == 'admin' and not is_active:
        raise AuthValidationError('Admin accounts cannot be deactivated.')

    db['users'].update_one(
        {'user_id': target_user_id, 'organization_id': organization_id},
        {'$set': {'is_active': is_active}},
    )
    target['is_active'] = is_active
    return _serialize_org_user(target)
