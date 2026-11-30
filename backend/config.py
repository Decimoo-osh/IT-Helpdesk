import os
from datetime import timedelta
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / '.env')

_data_dir = Path(os.getenv('DATA_DIR', 'instance'))
_data_base = ROOT_DIR if not _data_dir.is_absolute() and _data_dir.parts and _data_dir.parts[0] == 'backend' else BACKEND_DIR


class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', '')
    LOCAL_DEV_MODE = os.getenv('LOCAL_DEV_MODE', 'false').lower() == 'true'
    GCP_PROJECT_ID = os.getenv('GCP_PROJECT_ID', '')
    GCS_BUCKET_NAME = os.getenv('GCS_BUCKET_NAME', '')
    DATA_DIR = str(_data_dir if _data_dir.is_absolute() else (_data_base / _data_dir).resolve())
    SESSION_COOKIE_SECURE = os.getenv('SESSION_COOKIE_SECURE', 'false').lower() == 'true'
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024
    TRUST_PROXY = os.getenv('TRUST_PROXY', 'false').lower() == 'true'
    RATELIMIT_STORAGE_URI = 'memory://'
    DEBUG = False
    REGISTRATION_EMAIL_DOMAINS = tuple(d.strip().lower() for d in os.getenv('REGISTRATION_EMAIL_DOMAINS', '').split(',') if d.strip())
