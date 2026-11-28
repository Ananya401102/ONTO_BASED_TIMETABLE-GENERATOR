import os
from datetime import timedelta

def _get_bool_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {'1', 'true', 'yes', 'on'}

def _resolve_database_url(default_url: str) -> str:
    url = os.getenv('DATABASE_URL', default_url)
    if url.startswith('sqlite:///'):
        db_path = url.replace('sqlite:///', '', 1)
        if not os.path.isabs(db_path):
            base_dir = os.path.dirname(os.path.abspath(__file__))
            abs_path = os.path.join(base_dir, db_path).replace('\\', '/')
            return f"sqlite:///{abs_path}"
    return url

class Config:
    """Base configuration"""
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
    
    # Database
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # JWT
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', 'jwt-secret-key-change-in-production')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=24)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)
    
    # File upload
    MAX_CONTENT_LENGTH = 50 * 1024 * 1024  # 50MB
    UPLOAD_FOLDER = 'uploads'
    ALLOWED_EXTENSIONS = {'csv', 'xlsx', 'xlsm'}
    DEFAULT_BULK_USER_PASSWORD = os.getenv('DEFAULT_BULK_USER_PASSWORD', 'Default@123')
    PASSWORD_RESET_FRONTEND_URL = os.getenv(
        'PASSWORD_RESET_FRONTEND_URL',
        'http://localhost:3000/reset-password'
    )
    PASSWORD_RESET_TOKEN_MAX_AGE_SECONDS = max(60, min(
        int(os.getenv('PASSWORD_RESET_TOKEN_MAX_AGE_SECONDS', '1800')),
        1800
    ))
    
    # GA Parameters
    GA_POPULATION_SIZE = 100
    GA_GENERATIONS = 200
    GA_MUTATION_RATE = 0.15
    GA_CROSSOVER_RATE = 0.8
    
    # Pagination
    ITEMS_PER_PAGE = 20

class DevelopmentConfig(Config):
    """Development configuration"""
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = _resolve_database_url(
        'postgresql://postgres:password@localhost:5432/timetable_dev'
    )
    SQLALCHEMY_ECHO = _get_bool_env('SQLALCHEMY_ECHO', False)

class TestingConfig(Config):
    """Testing configuration"""
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=1)

class ProductionConfig(Config):
    """Production configuration"""
    DEBUG = False
    SQLALCHEMY_DATABASE_URI = _resolve_database_url(
        'postgresql://user:password@prod-db:5432/timetable_prod'
    )
    SQLALCHEMY_ECHO = False
    
    # Security
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
