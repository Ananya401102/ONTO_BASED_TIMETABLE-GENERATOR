import uuid
import re
import csv
import io

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required
from werkzeug.security import generate_password_hash
from sqlalchemy.exc import IntegrityError

from api.utils import get_current_user, log_audit, require_admin, require_role
from extensions import db
from models.db_models import ClassSession, Department, Section, Semester, Timetable, User

admin_bp = Blueprint('admin', __name__)
EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
ROLE_ALIASES = {
    'admin': 'admin',
    'administrator': 'admin',
    'teacher': 'teacher',
    'faculty': 'teacher',
}


def _institution_id():
    return get_jwt().get('institution_id')


def _current_user_id():
    return get_jwt_identity()


def _can_access_user(target_user, current_user):
    if not target_user or not current_user:
        return False
    if current_user.role == 'admin':
        return True
    return target_user.id == current_user.id


def _format_time(value):
    return value.strftime('%H:%M') if value else None


def _parse_semester_numbers(value):
    if not value:
        return []
    numbers = []
    for item in str(value).split(','):
        item = item.strip()
        if not item:
            continue
        try:
            numbers.append(int(item))
        except ValueError:
            continue
    return sorted(set(numbers))


def _serialize_teacher_profile(teacher):
    if not teacher:
        return None

    scheduled_sessions = [
        session for session in teacher.class_sessions
        if session.is_scheduled
    ]
    assigned_sections = sorted({
        session.section.name
        for session in scheduled_sessions
        if session.section
    })
    semesters = sorted({
        subject_section.semester.semester_number
        for subject in teacher.subjects
        for subject_section in subject.sections
        if subject_section.semester
    })
    subjects = sorted(teacher.subjects, key=lambda subject: subject.name)
    preferred_subjects = [
        subject for subject in getattr(teacher, 'preferred_subjects', [])
        if subject in teacher.subjects
    ]
    configured_semesters = _parse_semester_numbers(getattr(teacher, 'allowed_semester_numbers', None))
    unavailable_slots = sorted(
        teacher.unavailable_slots,
        key=lambda slot: (slot.day_of_week, slot.start_time),
    )

    return {
        'id': teacher.id,
        'employee_id': teacher.employee_id,
        'department_id': teacher.department_id,
        'department': teacher.department.code if teacher.department else None,
        'department_name': teacher.department.name if teacher.department else None,
        'designation': getattr(teacher, 'designation', None),
        'subjects': [{
            'id': subject.id,
            'name': subject.name,
            'code': subject.code,
            'requires_lab': bool(subject.requires_lab),
            'semester_numbers': sorted({
                section.semester.semester_number
                for section in subject.sections
                if section.semester
            }),
        } for subject in subjects],
        'preferred_subjects': [{
            'id': subject.id,
            'name': subject.name,
            'code': subject.code,
            'requires_lab': bool(subject.requires_lab),
        } for subject in sorted(preferred_subjects, key=lambda subject: subject.name)],
        'available_days': ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'],
        'available_time': '09:00-16:00',
        'preferred_slots': [],
        'unavailable_slots': [{
            'id': slot.id,
            'day_of_week': slot.day_of_week,
            'start_time': _format_time(slot.start_time),
            'end_time': _format_time(slot.end_time),
            'reason': slot.reason,
        } for slot in unavailable_slots],
        'semesters': configured_semesters or semesters,
        'configured_semesters': configured_semesters,
        'lab_capability': bool(getattr(teacher, 'can_teach_lab', False)),
        'theory_capability': bool(getattr(teacher, 'can_teach_theory', True)),
        'max_classes_per_day': teacher.max_hours_per_day,
        'weekly_workload': teacher.max_hours_per_week,
        'prefers_morning': bool(teacher.prefers_morning),
        'prefers_evening': bool(teacher.prefers_evening),
        'lab_preference': any(subject.requires_lab for subject in subjects),
        'assigned_sections': assigned_sections,
        'status': 'inactive' if teacher.is_on_leave or getattr(teacher, 'status', 'ACTIVE') != 'ACTIVE' else 'active',
    }


def _serialize_user(user, include_sensitive=False):
    base_data = {
        'id': user.id,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'name': f"{user.first_name or ''} {user.last_name or ''}".strip(),
        'role': user.role,
        'status': 'active' if user.is_active else 'inactive',
    }
    
    if include_sensitive:
        base_data.update({
            'email': user.email,
            'is_active': user.is_active,
            'must_change_password': bool(user.must_change_password),
            'created_at': user.created_at.isoformat() if user.created_at else None,
            'last_login': (
                user.last_login.isoformat()
                if getattr(user, 'last_login', None)
                else None
            ),
            'department': user.teacher.department.code if user.teacher and user.teacher.department else None,
            'teacher_id': user.teacher.id if user.teacher else None,
            'teacher_profile': _serialize_teacher_profile(user.teacher),
        })
    
    return base_data


def _serialize_user_name(user):
    full_name = f'{user.first_name or ""} {user.last_name or ""}'.strip()
    return {
        'name': full_name or 'Unnamed user',
    }


def _normalize_email(email):
    return (email or '').strip().lower()


def _normalize_role(role):
    return ROLE_ALIASES.get((role or '').strip().lower())


def _is_valid_email(email):
    return bool(EMAIL_PATTERN.fullmatch(email or ''))


def _get_dashboard_stats(institution_id):
    total_departments = Department.query.filter_by(institution_id=institution_id).count()
    total_teachers = User.query.filter_by(
        institution_id=institution_id,
        role='teacher',
        is_active=True,
    ).count()
    total_sections = Section.query.join(Section.semester).filter(
        Semester.institution_id == institution_id
    ).count()

    timetable_sections_query = db.session.query(
        Timetable.id,
        ClassSession.section_id,
    ).join(
        ClassSession,
        Timetable.id == ClassSession.timetable_id,
    ).filter(
        Timetable.institution_id == institution_id,
        ClassSession.is_scheduled == True,
        ClassSession.section_id.isnot(None),
    ).distinct()
    total_timetables = timetable_sections_query.count()

    active_timetables = db.session.query(
        Timetable.id,
        ClassSession.section_id,
    ).join(
        ClassSession,
        Timetable.id == ClassSession.timetable_id,
    ).filter(
        Timetable.institution_id == institution_id,
        Timetable.is_active == True,
        ClassSession.is_scheduled == True,
        ClassSession.section_id.isnot(None),
    ).distinct().count()

    return {
        'totalDepartments': total_departments,
        'totalTeachers': total_teachers,
        'totalSections': total_sections,
        'totalTimetables': total_timetables,
        'activeTimetables': active_timetables,
    }


@admin_bp.route('/stats', methods=['GET'])
@jwt_required()
def get_stats():
    institution_id = _institution_id()
    return jsonify(_get_dashboard_stats(institution_id)), 200


@admin_bp.route('/users', methods=['GET'])
@jwt_required()
@require_role('admin', 'teacher')
def get_users():
    institution_id = _institution_id()
    current_user = get_current_user()
    users = User.query.filter_by(institution_id=institution_id).order_by(User.created_at.desc()).all()

    if current_user and current_user.role == 'teacher':
        return jsonify([_serialize_user(user, include_sensitive=False) for user in users]), 200

    return jsonify([_serialize_user(user, include_sensitive=True) for user in users]), 200


@admin_bp.route('/users/<user_id>', methods=['GET'])
@jwt_required()
def get_user_details(user_id):
    institution_id = _institution_id()
    current_user = get_current_user()

    user = User.query.filter_by(id=user_id, institution_id=institution_id).first()
    if not user:
        return jsonify({'error': 'User not found'}), 404

    if not _can_access_user(user, current_user):
        return jsonify({'error': FORBIDDEN_MESSAGE}), 403

    return jsonify(_serialize_user(user, include_sensitive=True)), 200


@admin_bp.route('/add-user', methods=['POST'])
@admin_bp.route('/users', methods=['POST'])
@jwt_required()
@require_admin
def add_user():
    institution_id = _institution_id()
    data = request.get_json() or {}

    required_fields = ['email', 'password', 'first_name', 'last_name', 'role']
    missing_fields = [field for field in required_fields if not data.get(field)]
    if missing_fields:
        return jsonify({'error': f"Missing required fields: {', '.join(missing_fields)}"}), 400

    role = _normalize_role(data.get('role'))
    if not role:
        return jsonify({'error': 'Role must be admin or teacher'}), 400

    email = _normalize_email(data['email'])
    if not _is_valid_email(email):
        return jsonify({'error': 'Please enter a valid email address'}), 400

    existing_user = User.query.filter(
        User.institution_id == institution_id,
        db.func.lower(User.email) == email,
    ).first()
    if existing_user:
        return jsonify({'error': 'User already exists'}), 409

    user = User(
        id=str(uuid.uuid4()),
        institution_id=institution_id,
        email=email,
        password_hash=generate_password_hash(data['password']),
        first_name=data['first_name'].strip(),
        last_name=data['last_name'].strip(),
        role=role,
        is_active=True,
        must_change_password=True,
    )
    db.session.add(user)
    log_audit(
        'user.create',
        'user',
        user.id,
        f"Created {email} with role {role}",
        institution_id=institution_id,
    )
    db.session.commit()

    return jsonify({
        'message': 'User created successfully',
        'user': _serialize_user(user)
    }), 201


@admin_bp.route('/users/upload-csv', methods=['POST'])
@jwt_required()
@require_admin
def upload_users_csv():
    institution_id = _institution_id()
    uploaded_file = request.files.get('file')

    if uploaded_file is None or not uploaded_file.filename:
        return jsonify({'error': 'CSV file is required'}), 400

    if not uploaded_file.filename.lower().endswith('.csv'):
        return jsonify({'error': 'Only .csv files are supported for user upload'}), 400

    try:
        csv_content = uploaded_file.read().decode('utf-8-sig')
    except UnicodeDecodeError:
        return jsonify({'error': 'File must be UTF-8 encoded CSV'}), 400

    default_password = current_app.config.get('DEFAULT_BULK_USER_PASSWORD', 'Default@123')
    reader = csv.DictReader(io.StringIO(csv_content))
    required_columns = {'first_name', 'last_name', 'email', 'role'}
    headers = {header.strip().lower() for header in (reader.fieldnames or []) if header}
    missing_columns = sorted(required_columns - headers)
    if missing_columns:
        return jsonify({'error': f"Missing required columns: {', '.join(missing_columns)}"}), 400

    existing_emails = {
        (email or '').lower()
        for (email,) in db.session.query(User.email).filter_by(institution_id=institution_id).all()
    }
    seen_emails = set()
    created_users = []
    errors = []

    for row_number, raw_row in enumerate(reader, start=2):
        row = {
            (key or '').strip().lower(): (value or '').strip()
            for key, value in raw_row.items()
        }
        first_name = row.get('first_name', '')
        last_name = row.get('last_name', '')
        email = _normalize_email(row.get('email'))
        role = _normalize_role(row.get('role'))

        if not last_name and first_name:
            name_parts = first_name.split()
            if len(name_parts) > 1:
                first_name = name_parts[0]
                last_name = ' '.join(name_parts[1:])
            elif email and '@' in email:
                local_part = email.split('@', 1)[0]
                if '.' in local_part:
                    email_parts = [part for part in local_part.split('.') if part]
                    if len(email_parts) > 1:
                        last_name = email_parts[-1].capitalize()
                    else:
                        last_name = first_name
                else:
                    last_name = first_name

        row_errors = []
        if not first_name:
            row_errors.append('first_name is required')
        if not last_name:
            row_errors.append('last_name is required')
        if not _is_valid_email(email):
            row_errors.append('email is invalid')
        if not role:
            row_errors.append('role must be admin or teacher')
        if email in existing_emails:
            row_errors.append('email already exists')
        if email in seen_emails:
            row_errors.append('duplicate email in CSV')

        if row_errors:
            errors.append({
                'row': row_number,
                'email': email,
                'errors': row_errors,
            })
            continue

        seen_emails.add(email)
        user = User(
            id=str(uuid.uuid4()),
            institution_id=institution_id,
            email=email,
            password_hash=generate_password_hash(default_password),
            first_name=first_name,
            last_name=last_name,
            role=role,
            is_active=True,
            must_change_password=True,
        )
        db.session.add(user)
        log_audit(
            'user.create',
            'user',
            user.id,
            f"Bulk-created {email} with role {role}",
            institution_id=institution_id,
        )
        created_users.append(user)

    if not created_users and errors:
        db.session.rollback()
        return jsonify({
            'error': 'No users were created. Fix the CSV errors and upload again.',
            'created_count': 0,
            'errors': errors,
        }), 400

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({'error': 'Upload contains duplicate users already in the institution'}), 409

    return jsonify({
        'message': f'{len(created_users)} users created successfully',
        'created_count': len(created_users),
        'errors': errors,
        'users': [_serialize_user(user) for user in created_users],
    }), 201


@admin_bp.route('/users/<user_id>', methods=['DELETE'])
@jwt_required()
@require_admin
def delete_user(user_id):
    institution_id = _institution_id()
    current_user_id = get_jwt_identity()
    user = User.query.filter_by(id=user_id, institution_id=institution_id).first()

    if not user:
        return jsonify({'error': 'User not found'}), 404

    if user.id == current_user_id:
        return jsonify({'error': 'You cannot delete your own account'}), 400

    deleted_email = user.email
    log_audit(
        'user.delete',
        'user',
        user.id,
        f"Deleted user {deleted_email}",
        institution_id=institution_id,
    )
    db.session.delete(user)
    db.session.commit()
    return jsonify({'message': 'User deleted successfully', 'user_id': user_id}), 200


@admin_bp.route('/users/<user_id>', methods=['PATCH'])
@admin_bp.route('/users/<user_id>', methods=['PUT'])
@jwt_required()
def update_user(user_id):
    institution_id = _institution_id()
    current_user = get_current_user()
    current_user_id = get_jwt_identity()
    user = User.query.filter_by(id=user_id, institution_id=institution_id).first()

    if not user:
        return jsonify({'error': 'User not found'}), 404

    if not _can_access_user(user, current_user):
        return jsonify({'error': FORBIDDEN_MESSAGE}), 403

    data = request.get_json() or {}

    if current_user.role != 'admin' and user.id == current_user_id:
        if 'role' in data:
            return jsonify({'error': 'You cannot change your own role'}), 403
        if 'is_active' in data:
            return jsonify({'error': 'You cannot change your own account status'}), 403

    if current_user.role == 'admin' and user.id == current_user_id and 'role' in data:
        return jsonify({'error': 'You cannot change your own role from this screen'}), 400

    old_role = user.role
    if 'role' in data and current_user.role == 'admin':
        role = _normalize_role(data.get('role'))
        if not role:
            return jsonify({'error': 'Role must be admin or teacher'}), 400
        user.role = role

    for field in ('first_name', 'last_name', 'email'):
        if field in data:
            value = (data.get(field) or '').strip()
            if field == 'email':
                value = _normalize_email(value)
                if not _is_valid_email(value):
                    return jsonify({'error': 'Please enter a valid email address'}), 400
            if value:
                setattr(user, field, value)

    if 'is_active' in data and current_user.role == 'admin':
        user.is_active = bool(data.get('is_active'))

    if old_role != user.role:
        log_audit(
            'role.change',
            'user',
            user.id,
            f"Changed role from {old_role} to {user.role}",
            institution_id=institution_id,
        )
    else:
        log_audit(
            'user.update',
            'user',
            user.id,
            f"Updated user {user.email}",
            institution_id=institution_id,
        )
    db.session.commit()

    return jsonify({
        'message': 'User updated successfully',
        'user': _serialize_user(user)
    }), 200


@admin_bp.route('/users/<user_id>/reset-password', methods=['POST'])
@jwt_required()
@require_admin
def reset_user_password(user_id):
    institution_id = _institution_id()
    user = User.query.filter_by(id=user_id, institution_id=institution_id).first()

    if not user:
        return jsonify({'error': 'User not found'}), 404

    default_password = current_app.config.get('DEFAULT_BULK_USER_PASSWORD', 'Default@123')
    user.password_hash = generate_password_hash(default_password)
    user.must_change_password = True
    log_audit(
        'password.reset',
        'user',
        user.id,
        f"Reset password for {user.email}",
        institution_id=institution_id,
    )
    db.session.commit()

    return jsonify({
        'message': 'Password reset to default password',
        'user': _serialize_user(user),
    }), 200


@admin_bp.route('/roles', methods=['PATCH'])
@jwt_required()
@require_admin
def update_role():
    data = request.get_json() or {}
    user_id = data.get('user_id')
    role = data.get('role')
    if not user_id:
        return jsonify({'error': 'user_id is required'}), 400
    return update_user(user_id) if role else (jsonify({'error': 'Role must be admin or teacher'}), 400)


@admin_bp.route('/lookup-options', methods=['GET'])
@jwt_required()
def get_lookup_options():
    institution_id = _institution_id()

    departments = Department.query.filter_by(institution_id=institution_id).order_by(Department.name).all()
    semesters = Semester.query.filter_by(institution_id=institution_id).order_by(Semester.semester_number).all()
    sections = Section.query.join(Section.semester).filter(
        Semester.institution_id == institution_id
    ).order_by(Section.name).all()

    return jsonify({
        'departments': [{
            'id': department.id,
            'name': department.name,
            'code': department.code,
        } for department in departments],
        'semesters': [{
            'id': semester.id,
            'name': semester.name,
            'semester_number': semester.semester_number,
        } for semester in semesters],
        'sections': [{
            'id': section.id,
            'name': section.name,
            'semester_id': section.semester_id,
            'department_ids': sorted({subject.department_id for subject in section.subjects}),
            'student_count': section.student_count,
        } for section in sections],
    }), 200
