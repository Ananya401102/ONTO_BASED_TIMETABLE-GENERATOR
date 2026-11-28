from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required

from api.utils import require_admin
from extensions import db
from models.db_models import Substitution

substitute_bp = Blueprint('substitute', __name__)

@substitute_bp.route('/', methods=['GET'])
@jwt_required()
@require_admin
def get_substitutes():
    """Get all substitutes"""
    substitutions = Substitution.query.all()
    return jsonify([{
        'id': sub.id,
        'original_teacher_id': sub.original_teacher_id,
        'substitute_teacher_id': sub.substitute_teacher_id,
        'date': sub.date.isoformat() if sub.date else None,
        'status': sub.status
    } for sub in substitutions])

@substitute_bp.route('/request', methods=['POST'])
@jwt_required()
def request_substitute():
    """Request substitute teacher"""
    data = request.get_json()
    # TODO: Handle substitute request
    return jsonify({'message': 'Substitute request submitted'})
