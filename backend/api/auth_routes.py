from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import create_access_token, create_refresh_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from extensions import db
from models.db_models import User, Institution
from sqlalchemy.exc import SQLAlchemyError, OperationalError
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from email.mime.text import MIMEText
import logging
import os
import smtplib
import ssl
import uuid
import re
import secrets

auth_bp = Blueprint('auth', __name__)
EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
PASSWORD_RESET_SALT = 'password-reset'
GENERIC_RESET_MESSAGE = 'If an account with that email exists, a reset link has been sent.'
logger = logging.getLogger(__name__)


def _mask_email(value):
    if not value or '@' not in value:
        return '<missing>'
    local_part, domain = value.split('@', 1)
    visible = local_part[:3]
    return f'{visible}***@{domain}'


def _serialize_auth_user(user):
    return {
        'id': user.id,
        'email': user.email,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'role': user.role,
        'institution_id': user.institution_id,
        'institution_code': user.institution.code if user.institution else None,
        'must_change_password': bool(user.must_change_password),
    }


def _get_password_reset_serializer():
    return URLSafeTimedSerializer(current_app.config['SECRET_KEY'])


def _create_password_reset_token(user):
    serializer = _get_password_reset_serializer()
    return serializer.dumps(
        {
            'user_id': user.id,
            'email': user.email,
            # A random nonce makes each issued link unique. The password hash
            # fingerprint invalidates every outstanding link after a reset.
            'nonce': secrets.token_urlsafe(32),
            'password_fingerprint': user.password_hash,
        },
        salt=PASSWORD_RESET_SALT
    )


def _load_password_reset_token(token):
    serializer = _get_password_reset_serializer()
    max_age = int(current_app.config.get('PASSWORD_RESET_TOKEN_MAX_AGE_SECONDS', 3600))
    return serializer.loads(token, salt=PASSWORD_RESET_SALT, max_age=max_age)


def _validate_password_strength(password):
    if len(password) < 8:
        return 'Password must be at least 8 characters long'
    if not re.search(r'[A-Z]', password):
        return 'Password must include at least one uppercase letter'
    if not re.search(r'[a-z]', password):
        return 'Password must include at least one lowercase letter'
    if not re.search(r'\d', password):
        return 'Password must include at least one number'
    if not re.search(r'[^A-Za-z0-9]', password):
        return 'Password must include at least one special character'
    return None


def _build_reset_link(token):
    base_url = current_app.config.get(
        'PASSWORD_RESET_FRONTEND_URL',
        os.getenv('PASSWORD_RESET_FRONTEND_URL', 'http://localhost:3000/reset-password')
    ).rstrip('/')
    return f'{base_url}/{token}'


def _send_password_reset_email(user, reset_link):
    sender = os.getenv('EMAIL_ADDRESS')
    password = os.getenv('EMAIL_PASSWORD')

    logger.info('EMAIL_ADDRESS=%s', _mask_email(sender))
    logger.info('EMAIL_PASSWORD configured=%s', bool(password and password.strip()))

    if not sender or not password:
        raise RuntimeError('EMAIL_ADDRESS and EMAIL_PASSWORD must be configured')
    if password == 'your-gmail-app-password':
        raise RuntimeError('EMAIL_PASSWORD is still the placeholder. Use a Gmail App Password.')

    full_name = ' '.join(filter(None, [user.first_name, user.last_name])).strip() or 'there'
    max_age_seconds = int(current_app.config.get('PASSWORD_RESET_TOKEN_MAX_AGE_SECONDS', 3600))
    expiry_minutes = max(1, max_age_seconds // 60)
    body = (
        f'Hello {full_name},\n\n'
        'We received a request to reset your Academic Timetable System password.\n\n'
        f'Open this link to set a new password:\n{reset_link}\n\n'
        f'This link expires in {expiry_minutes} minutes. '
        'If you did not request this, you can ignore this email.\n'
    )

    message = MIMEText(body)
    message['Subject'] = 'Reset your Academic Timetable System password'
    message['From'] = sender
    message['To'] = user.email

    logger.info('SMTP connection started: smtp.gmail.com:587')
    context = ssl.create_default_context()
    with smtplib.SMTP('smtp.gmail.com', 587, timeout=30) as smtp:
        smtp.ehlo()
        smtp.starttls(context=context)
        smtp.ehlo()
        logger.info('SMTP STARTTLS enabled')
        smtp.login(sender, password)
        logger.info('SMTP login successful')
        smtp.sendmail(sender, [user.email], message.as_string())
        logger.info('Email sent successfully to %s', _mask_email(user.email))

@auth_bp.route('/register', methods=['POST'])
def register():
    """Public self-registration is disabled; admins must create users."""
    return jsonify({'error': 'Only administrators can create user accounts.'}), 403

@auth_bp.route('/login', methods=['POST'])
def login():
    """User login"""
    try:
        data = request.get_json() or {}
        dev_mode = bool(current_app.config.get('DEBUG'))
        
        if not data.get('email') or not data.get('password') or not data.get('institution_code'):
            return jsonify({'error': 'Missing credentials'}), 400
        email = data['email'].strip().lower()
        
        # Find institution
        institution = Institution.query.filter_by(code=data['institution_code']).first()
        if not institution:
            if not dev_mode:
                return jsonify({'error': 'Institution not found'}), 404
            institution = Institution(
                id=str(uuid.uuid4()),
                name=f"{data['institution_code']} Institute",
                code=data['institution_code'],
                email=f"admin@{data['institution_code'].lower()}.local",
                is_active=True
            )
            db.session.add(institution)
            db.session.commit()
        
        # Find user in that institution
        user = User.query.filter_by(
            institution_id=institution.id,
            is_active=True
        ).filter(db.func.lower(User.email) == email).first()

        # Development bootstrap: create first user on first login attempt.
        if not user and dev_mode:
            local_part = email.split('@')[0]
            user = User(
                id=str(uuid.uuid4()),
                institution_id=institution.id,
                email=email,
                password_hash=generate_password_hash(data['password']),
                first_name=local_part[:30] or 'Dev',
                last_name='User',
                role='admin',
                is_active=True,
                must_change_password=False
            )
            db.session.add(user)
            db.session.commit()
        
        if not user or not check_password_hash(user.password_hash, data['password']):
            return jsonify({'error': 'Invalid credentials'}), 401
        
        # Create tokens
        access_token = create_access_token(
            identity=str(user.id),
            additional_claims={'role': user.role, 'institution_id': institution.id, 'user_id': user.id}
        )
        refresh_token = create_refresh_token(
            identity=str(user.id),
            additional_claims={'role': user.role, 'institution_id': institution.id, 'user_id': user.id}
        )
        
        return jsonify({
            'access_token': access_token,
            'refresh_token': refresh_token,
            'user': _serialize_auth_user(user)
        }), 200
    except OperationalError:
        return jsonify({'error': 'Database unavailable. Check DATABASE_URL and restart backend.'}), 503
    except SQLAlchemyError:
        return jsonify({'error': 'Database error occurred during login.'}), 500


@auth_bp.route('/forgot-password', methods=['POST'])
def forgot_password():
    """Send a password reset link without revealing whether an email exists."""
    try:
        logger.info('Forgot password request received')
        logger.info('Backend .env loaded from %s', os.path.join(current_app.root_path, '.env'))
        data = request.get_json() or {}
        email = (data.get('email') or '').strip().lower()
        logger.info('Email received: %s', _mask_email(email))
        logger.info(
            'Password reset frontend URL: %s',
            current_app.config.get('PASSWORD_RESET_FRONTEND_URL')
        )

        if not email or not EMAIL_PATTERN.match(email):
            logger.warning('Forgot password rejected: invalid email format')
            return jsonify({'error': 'A valid email address is required'}), 400

        users = User.query.filter(
            db.func.lower(User.email) == email,
            User.is_active.is_(True)
        ).all()
        logger.info('Email exists in database: %s', bool(users))

        if not users:
            return jsonify({'message': GENERIC_RESET_MESSAGE}), 200

        for user in users:
            token = _create_password_reset_token(user)
            logger.info('Token generated for user_id=%s', user.id)
            reset_link = _build_reset_link(token)
            logger.info('Complete reset URL: %s', reset_link)
            _send_password_reset_email(user, reset_link)
            logger.info('Password reset email sent for user_id=%s', user.id)

        return jsonify({'message': GENERIC_RESET_MESSAGE}), 200
    except OperationalError:
        logger.exception('Database unavailable during forgot password request')
        return jsonify({'error': 'Database unavailable. Check DATABASE_URL and restart backend.'}), 503
    except smtplib.SMTPException as smtp_error:
        logger.exception('SMTP error during forgot password request: %s', smtp_error)
        return jsonify({'error': f'Email delivery failed: {smtp_error}'}), 500
    except RuntimeError as runtime_error:
        logger.exception('Password reset email configuration error: %s', runtime_error)
        return jsonify({'error': str(runtime_error)}), 500
    except SQLAlchemyError:
        logger.exception('Database error during forgot password request')
        return jsonify({'error': 'Database error occurred during password reset request.'}), 500
    except Exception as unexpected_error:
        logger.exception('Unexpected error during forgot password request: %s', unexpected_error)
        return jsonify({'error': f'Unexpected password reset error: {unexpected_error}'}), 500


@auth_bp.route('/reset-password', methods=['POST'])
def reset_password():
    """Reset a user's password using a valid time-limited reset token."""
    try:
        data = request.get_json() or {}
        token = (data.get('token') or '').strip()
        new_password = data.get('new_password') or ''
        confirm_password = data.get('confirm_password') or ''

        if not token:
            return jsonify({'error': 'Reset token is required'}), 400
        if not new_password or not confirm_password:
            return jsonify({'error': 'New password and confirmation are required'}), 400
        if new_password != confirm_password:
            return jsonify({'error': 'New password and confirmation do not match'}), 400

        password_error = _validate_password_strength(new_password)
        if password_error:
            return jsonify({'error': password_error}), 400

        try:
            token_data = _load_password_reset_token(token)
        except SignatureExpired:
            return jsonify({'error': 'Reset link has expired. Please request a new one.'}), 400
        except BadSignature:
            return jsonify({'error': 'Invalid reset link. Please request a new one.'}), 400

        user = User.query.get(token_data.get('user_id'))
        if (
            not user
            or not user.is_active
            or user.email.lower() != str(token_data.get('email', '')).lower()
            or not token_data.get('nonce')
            or token_data.get('password_fingerprint') != user.password_hash
        ):
            return jsonify({'error': 'Invalid reset link. Please request a new one.'}), 400

        user.password_hash = generate_password_hash(new_password)
        user.must_change_password = False
        db.session.commit()

        logger.info('Password reset completed for user_id=%s', user.id)
        return jsonify({
            'message': 'Password has been reset successfully. Please log in with your new password.'
        }), 200
    except OperationalError:
        logger.exception('Database unavailable during password reset')
        return jsonify({'error': 'Database unavailable. Check DATABASE_URL and restart backend.'}), 503
    except SQLAlchemyError:
        db.session.rollback()
        logger.exception('Database error during password reset')
        return jsonify({'error': 'Database error occurred during password reset.'}), 500

@auth_bp.route('/refresh', methods=['POST'])
@jwt_required(refresh=True)
def refresh():
    """Refresh access token"""
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user or not user.is_active:
        return jsonify({'error': 'User not found or inactive'}), 404
    
    access_token = create_access_token(
        identity=str(user.id),
        additional_claims={'role': user.role, 'institution_id': user.institution_id, 'user_id': user.id}
    )
    
    return jsonify({'access_token': access_token}), 200

@auth_bp.route('/profile', methods=['GET'])
@jwt_required()
def get_profile():
    """Get current user profile"""
    user_id = get_jwt_identity()
    user = User.query.get(user_id)
    
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    return jsonify({
        'id': user.id,
        'email': user.email,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'role': user.role,
        'institution_id': user.institution_id,
        'institution_code': user.institution.code if user.institution else None,
        'is_active': user.is_active,
        'must_change_password': bool(user.must_change_password),
        'created_at': user.created_at.isoformat()
    }), 200

@auth_bp.route('/change-password', methods=['POST'])
@jwt_required()
def change_password():
    """Change current user's password and clear the forced-change flag."""
    user_id = get_jwt_identity()
    user = User.query.get(user_id)

    if not user or not user.is_active:
        return jsonify({'error': 'User not found or inactive'}), 404

    data = request.get_json() or {}
    current_password = data.get('current_password') or ''
    new_password = data.get('new_password') or ''

    if not current_password or not new_password:
        return jsonify({'error': 'Current password and new password are required'}), 400

    if not check_password_hash(user.password_hash, current_password):
        return jsonify({'error': 'Current password is incorrect'}), 401

    if len(new_password) < 8:
        return jsonify({'error': 'New password must be at least 8 characters long'}), 400

    if current_password == new_password:
        return jsonify({'error': 'New password must be different from the current password'}), 400

    user.password_hash = generate_password_hash(new_password)
    user.must_change_password = False
    db.session.commit()

    return jsonify({
        'message': 'Password changed successfully',
        'user': _serialize_auth_user(user),
    }), 200

@auth_bp.route('/logout', methods=['POST'])
@jwt_required()
def logout():
    """Logout user (token invalidation handled by client)"""
    return jsonify({'message': 'Logout successful'}), 200
