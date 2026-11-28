import os
from sqlalchemy import inspect, text
from flask import Flask, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
import logging
from datetime import timedelta
from extensions import db, migrate, jwt

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, '.env')
# Load backend/.env regardless of current working directory. override=True prevents
# stale shell variables from keeping old placeholder values after .env is updated.
DOTENV_LOADED = load_dotenv(ENV_PATH, override=True)

def _get_bool_env(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {'1', 'true', 'yes', 'on'}

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _mask_email(value):
    if not value or '@' not in value:
        return '<missing>'
    local_part, domain = value.split('@', 1)
    return f'{local_part[:3]}***@{domain}'


def _get_cors_origins():
    defaults = ['http://localhost:3000', 'http://localhost:3003']
    configured = os.getenv('CORS_ORIGINS', ','.join(defaults))
    origins = [origin.strip() for origin in configured.split(',') if origin.strip()]
    merged = defaults + [origin for origin in origins if origin not in defaults]
    return list(dict.fromkeys(merged))


def _log_environment_summary(app):
    logger.info('Flask started successfully')
    logger.info('Port number: %s', os.getenv('FLASK_PORT', 5000))
    logger.info('Environment variables loaded:')
    for key in ['FLASK_ENV', 'FLASK_PORT', 'DATABASE_URL', 'CORS_ORIGINS', 'PASSWORD_RESET_FRONTEND_URL']:
        logger.info('  %s=%s', key, os.getenv(key))

    logger.info('Backend .env path: %s', os.path.abspath(ENV_PATH))
    logger.info('Backend .env exists: %s', os.path.exists(ENV_PATH))
    logger.info('Backend .env loaded successfully: %s', DOTENV_LOADED)
    logger.info('Flask environment: %s', os.getenv('FLASK_ENV', 'development'))
    logger.info('Forgot password endpoint registered: %s', any(
        rule.rule == '/api/auth/forgot-password'
        for rule in app.url_map.iter_rules()
    ))
    logger.info('Teacher endpoint registered: %s', any(
        rule.rule == '/api/teacher'
        for rule in app.url_map.iter_rules()
    ))
    logger.info('CORS origins: %s', ', '.join(_get_cors_origins()))
    logger.info('EMAIL_ADDRESS: %s', _mask_email(os.getenv('EMAIL_ADDRESS')))
    logger.info('EMAIL_PASSWORD loaded: %s', bool(os.getenv('EMAIL_PASSWORD', '').strip()))
    logger.info('EMAIL_PASSWORD is placeholder: %s', os.getenv('EMAIL_PASSWORD', '') == 'your-gmail-app-password')
    logger.info('PASSWORD_RESET_FRONTEND_URL: %s', app.config.get('PASSWORD_RESET_FRONTEND_URL'))


def _log_registered_routes(app):
    routes = []
    for rule in sorted(app.url_map.iter_rules(), key=lambda item: item.rule):
        if rule.endpoint == 'static':
            continue
        methods = ','.join(sorted(method for method in rule.methods if method not in {'HEAD', 'OPTIONS'}))
        routes.append(f'{rule.rule} [{methods}]')

    logger.info('Registered routes (%s):', len(routes))
    for route in routes:
        logger.info('  %s', route)


def _log_database_status(app):
    try:
        with app.app_context():
            with db.engine.connect() as connection:
                connection.execute(text('SELECT 1'))
        logger.info('Database connection status: OK')
    except Exception as exc:
        logger.warning('Database connection status: FAILED (%s)', exc)


def log_startup_configuration(app):
    _log_environment_summary(app)
    _log_registered_routes(app)
    _log_database_status(app)

def create_app(config_name='development'):
    """Application factory"""
    app = Flask(__name__)
    
    # Load configuration
    if config_name == 'production':
        from config import ProductionConfig
        app.config.from_object(ProductionConfig)
    elif config_name == 'testing':
        from config import TestingConfig
        app.config.from_object(TestingConfig)
    else:
        from config import DevelopmentConfig
        app.config.from_object(DevelopmentConfig)
    
    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    register_jwt_handlers(app)
    app.config['CORS_ORIGINS'] = _get_cors_origins()
    CORS(
        app,
        resources={r"/api/*": {"origins": app.config['CORS_ORIGINS']}},
        supports_credentials=True,
    )
    
    @app.route('/', methods=['GET'])
    def index():
        return jsonify({'status': 'ok', 'message': 'Academic Timetable backend is running'}), 200

    @app.route('/api', methods=['GET'])
    def api_index():
        return jsonify({'status': 'ok', 'message': 'Academic Timetable API is available'}), 200
    
    # Register error handlers
    register_error_handlers(app)
    
    # Register blueprints
    with app.app_context():
        from api.auth_routes import auth_bp
        from api.admin_routes import admin_bp
        from api.teacher_routes import teacher_bp, teacher_workload_bp
        from api.timetable_routes import timetable_bp
        from api.resource_routes import resource_bp
        from api.lab_routes import lab_bp, lab_batches_bp
        from api.substitute_routes import substitute_bp
        
        app.register_blueprint(auth_bp, url_prefix='/api/auth')
        app.register_blueprint(admin_bp, url_prefix='/api/admin')
        app.register_blueprint(teacher_bp, url_prefix='/api/teacher')
        app.register_blueprint(teacher_bp, url_prefix='/api/teachers', name='teachers')
        app.register_blueprint(teacher_workload_bp, url_prefix='/api/teacher-workload')
        app.register_blueprint(timetable_bp, url_prefix='/api/timetable')
        app.register_blueprint(lab_bp, url_prefix='/api/labs')
        app.register_blueprint(lab_batches_bp, url_prefix='/api/lab-batches')
        app.register_blueprint(resource_bp, url_prefix='/api/resource')
        app.register_blueprint(substitute_bp, url_prefix='/api/substitute')
        
        # Create database tables only if database is available
        try:
            db.create_all()
            ensure_lightweight_schema_updates()
        except Exception as e:
            logger.warning(f"Could not initialize database tables on startup: {e}")
    
    return app

def ensure_lightweight_schema_updates():
    inspector = inspect(db.engine)
    if 'users' not in inspector.get_table_names():
        return

    user_columns = {column['name'] for column in inspector.get_columns('users')}
    if 'must_change_password' not in user_columns:
        default_value = 'false' if db.engine.dialect.name == 'postgresql' else '0'
        db.session.execute(text(
            f'ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT {default_value}'
        ))
        db.session.commit()

    # Check for secondary_teacher_id column in class_sessions table
    if 'class_sessions' in inspector.get_table_names():
        class_session_columns = {column['name'] for column in inspector.get_columns('class_sessions')}
        if 'secondary_teacher_id' not in class_session_columns:
            logger.warning("Missing secondary_teacher_id column in class_sessions table. Please run database migrations.")
            # For SQLite, we can add the column here as a lightweight fix
            if db.engine.dialect.name == 'sqlite':
                try:
                    db.session.execute(text(
                        'ALTER TABLE class_sessions ADD COLUMN secondary_teacher_id VARCHAR(36)'
                    ))
                    db.session.commit()
                    logger.info("Added secondary_teacher_id column to class_sessions table")
                except Exception as e:
                    logger.error(f"Failed to add secondary_teacher_id column: {e}")

        if 'batch' not in class_session_columns:
            logger.warning("Missing batch column in class_sessions table. Please run database migrations.")
            if db.engine.dialect.name == 'sqlite':
                try:
                    db.session.execute(text(
                        'ALTER TABLE class_sessions ADD COLUMN batch VARCHAR(10)'
                    ))
                    db.session.commit()
                    logger.info("Added batch column to class_sessions table")
                except Exception as e:
                    db.session.rollback()
                    logger.error(f"Failed to add batch column: {e}")

    if 'teachers' in inspector.get_table_names():
        teacher_columns = {column['name'] for column in inspector.get_columns('teachers')}
        teacher_column_sql = {
            'designation': 'ALTER TABLE teachers ADD COLUMN designation VARCHAR(100)',
            'status': "ALTER TABLE teachers ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'ACTIVE'",
            'can_teach_theory': 'ALTER TABLE teachers ADD COLUMN can_teach_theory BOOLEAN NOT NULL DEFAULT 1',
            'can_teach_lab': 'ALTER TABLE teachers ADD COLUMN can_teach_lab BOOLEAN NOT NULL DEFAULT 0',
            'allowed_semester_numbers': 'ALTER TABLE teachers ADD COLUMN allowed_semester_numbers VARCHAR(100)',
        }
        for column_name, ddl in teacher_column_sql.items():
            if column_name not in teacher_columns and db.engine.dialect.name == 'sqlite':
                try:
                    db.session.execute(text(ddl))
                    db.session.commit()
                    logger.info("Added %s column to teachers table", column_name)
                except Exception as e:
                    db.session.rollback()
                    logger.error("Failed to add %s column to teachers table: %s", column_name, e)

    if 'teacher_preferred_subject' not in inspector.get_table_names() and 'teachers' in inspector.get_table_names():
        try:
            db.session.execute(text(
                'CREATE TABLE teacher_preferred_subject ('
                'teacher_id VARCHAR(36) NOT NULL, '
                'subject_id VARCHAR(36) NOT NULL, '
                'PRIMARY KEY (teacher_id, subject_id), '
                'FOREIGN KEY(teacher_id) REFERENCES teachers (id), '
                'FOREIGN KEY(subject_id) REFERENCES subjects (id)'
                ')'
            ))
            db.session.commit()
            logger.info("Created teacher_preferred_subject table")
        except Exception as e:
            db.session.rollback()
            logger.error("Failed to create teacher_preferred_subject table: %s", e)

def register_error_handlers(app):
    """Register global error handlers"""
    
    @app.errorhandler(404)
    def not_found(error):
        return jsonify({'error': 'Resource not found'}), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"Internal server error: {error}")
        return jsonify({'error': 'Internal server error'}), 500
    
    @app.errorhandler(401)
    def unauthorized(error):
        return jsonify({'error': 'Unauthorized access'}), 401
    
    @app.errorhandler(403)
    def forbidden(error):
        return jsonify({'error': 'Forbidden'}), 403

def register_jwt_handlers(app):
    @jwt.unauthorized_loader
    def unauthorized_callback(reason):
        return jsonify({'error': 'Missing or invalid authorization header', 'details': reason}), 401

    @jwt.invalid_token_loader
    def invalid_token_callback(reason):
        return jsonify({'error': 'Invalid token', 'details': reason}), 401

    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return jsonify({'error': 'Token has expired'}), 401

    @jwt.revoked_token_loader
    def revoked_token_callback(jwt_header, jwt_payload):
        return jsonify({'error': 'Token has been revoked'}), 401

if __name__ == '__main__':
    try:
        app = create_app(os.getenv('FLASK_ENV', 'development'))
        log_startup_configuration(app)
        app.run(
            host='0.0.0.0',
            port=int(os.getenv('FLASK_PORT', 5000)),
            debug=_get_bool_env('FLASK_DEBUG', False),
            use_reloader=False
        )
    except Exception:
        logger.exception('Backend failed during startup')
        raise
