from functools import wraps

from flask import jsonify
from flask_jwt_extended import get_jwt, get_jwt_identity

from extensions import db
from models.db_models import AuditLog, User


FORBIDDEN_MESSAGE = 'Only administrators can perform this action.'


def get_current_user():
    """Return the active user represented by the JWT identity."""
    user_id = get_jwt_identity()
    if not user_id:
        return None
    claims = get_jwt()
    institution_id = claims.get('institution_id')
    query = User.query.filter_by(id=user_id, is_active=True)
    if institution_id:
        query = query.filter_by(institution_id=institution_id)
    return query.first()


def require_role(*allowed_roles):
    """Restrict an endpoint to the provided current database roles."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            claims = get_jwt()
            user = get_current_user()
            role = user.role if user else claims.get('role')
            if role not in allowed_roles:
                return jsonify({'error': FORBIDDEN_MESSAGE}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


def require_admin(fn):
    """Decorator for admin-only endpoints."""
    return require_role('admin')(fn)


def log_audit(action, target_type, target_id=None, summary=None, actor=None, institution_id=None):
    """Append an audit record to the current transaction."""
    claims = get_jwt()
    actor = actor or get_current_user()
    institution_id = institution_id or claims.get('institution_id') or getattr(actor, 'institution_id', None)
    if not institution_id:
        return None

    entry = AuditLog(
        institution_id=institution_id,
        actor_user_id=getattr(actor, 'id', None),
        actor_role=getattr(actor, 'role', None) or claims.get('role'),
        action=action,
        target_type=target_type,
        target_id=target_id,
        summary=summary,
    )
    db.session.add(entry)
    return entry
