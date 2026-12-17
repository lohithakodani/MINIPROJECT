"""Secure MongoDB Atlas connection helper for RetainSense."""

import os
from pymongo import MongoClient
from pymongo.errors import PyMongoError

try:
    import certifi
    _TLS_CA_FILE = certifi.where()
except ImportError:
    _TLS_CA_FILE = None

DATABASE_NAME = 'retainsense'
_mongo_client = None


def get_mongo_client():
    """Return a cached PyMongo client configured from MONGO_URI."""
    global _mongo_client
    uri = (os.environ.get('MONGO_URI') or '').strip()
    if not uri:
        raise RuntimeError('MONGO_URI environment variable is not configured.')

    if _mongo_client is None:
        client_kwargs = {
            'serverSelectionTimeoutMS': 15000,
            'connectTimeoutMS': 15000,
            'socketTimeoutMS': 20000,
        }
        if _TLS_CA_FILE and uri.startswith('mongodb+srv://'):
            client_kwargs['tlsCAFile'] = _TLS_CA_FILE
        _mongo_client = MongoClient(uri, **client_kwargs)
    return _mongo_client


def get_database():
    """Return the 'retainsense' MongoDB database handle."""
    client = get_mongo_client()
    return client[DATABASE_NAME]


def check_db_connection():
    """Ping MongoDB Atlas and verify connectivity without exposing credentials."""
    try:
        client = get_mongo_client()
        db = client[DATABASE_NAME]
        ping_result = db.command('ping')
        if ping_result.get('ok') == 1:
            return {
                'connected': True,
                'database': DATABASE_NAME,
            }, None
        return {
            'connected': False,
            'database': DATABASE_NAME,
        }, 'MongoDB ping did not return ok=1.'
    except RuntimeError as exc:
        return {
            'connected': False,
            'database': DATABASE_NAME,
        }, str(exc)
    except PyMongoError as exc:
        # Return only the exception class name to avoid leaking URI/credentials.
        return {
            'connected': False,
            'database': DATABASE_NAME,
        }, f'Database connection failed ({type(exc).__name__}).'
    except Exception as exc:
        return {
            'connected': False,
            'database': DATABASE_NAME,
        }, f'Unexpected database error ({type(exc).__name__}).'
