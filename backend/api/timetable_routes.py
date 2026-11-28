import logging

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt, get_jwt_identity, jwt_required
from api.utils import log_audit, require_admin
from extensions import db
from models.db_models import ClassSession, Room, Section, Semester, Subject, Timetable
from timetable.generator import TimetableGenerator

logger = logging.getLogger(__name__)

timetable_bp = Blueprint('timetable', __name__)


def _institution_id():
    return get_jwt().get('institution_id')


def _serialize_timetable(timetable, session_filter=None):
    sessions = []
    for session in timetable.class_sessions:
        if session_filter and not session_filter(session):
            continue
        
        duration_slots = getattr(session, 'duration_slots', 1)
        is_lab = bool((duration_slots or 1) >= 2 or getattr(session, 'batch', None))
        
        # Calculate end time based on duration_slots
        start_time = session.time_slot.start_time if session.time_slot else None
        end_time = session.time_slot.end_time if session.time_slot else None
        original_end_time = end_time
        
        # For labs generated from 1-hour slots, display one merged 2-hour block.
        # If the upload already provided a 120-minute lab slot, keep its real end time.
        if is_lab and duration_slots >= 2 and start_time and end_time and session.time_slot:
            from datetime import datetime, timedelta
            slot_minutes = session.time_slot.duration_minutes or int(
                (datetime.combine(datetime.min, original_end_time) - datetime.combine(datetime.min, start_time)).seconds / 60
            )
            required_minutes = 60 * duration_slots
            if slot_minutes < required_minutes:
                end_time = (datetime.combine(datetime.min, start_time) + timedelta(minutes=required_minutes)).time()
        
        original_time_slot = None
        if start_time and original_end_time:
            original_time_slot = f"{start_time.strftime('%H:%M')} - {original_end_time.strftime('%H:%M')}"
        
        time_slot_display = None
        if start_time and end_time:
            time_slot_display = f"{start_time.strftime('%H:%M')} - {end_time.strftime('%H:%M')}"
        
        sessions.append({
            'id': session.id,
            'day_of_week': session.day_of_week,
            'subject': session.subject.name if session.subject else None,
            'subject_name': session.subject.name if session.subject else None,
            'subject_code': session.subject.code if session.subject else None,
            'subject_display': (f"{session.subject.code} - {session.subject.name}" if session.subject and session.subject.code and session.subject.name else (session.subject.name if session.subject else None)),
            'department': session.subject.department.name if session.subject and session.subject.department else None,
            'department_id': session.subject.department_id if session.subject else None,
            'teacher': f"{session.teacher.user.first_name} {session.teacher.user.last_name}".strip()
            if session.teacher and session.teacher.user else None,
            'teacher_id': session.teacher_id,
            'secondary_teacher': f"{session.secondary_teacher.user.first_name} {session.secondary_teacher.user.last_name}".strip()
            if getattr(session, 'secondary_teacher', None) and session.secondary_teacher.user else None,
            'secondary_teacher_id': getattr(session, 'secondary_teacher_id', None),
            'section': session.section.name if session.section else None,
            'section_id': session.section_id,
            'batch': getattr(session, 'batch', None) or '',
            'room': session.room.room_number if session.room else None,
            'room_type': session.room.room_type if session.room else None,
            'is_lab': is_lab,
            'duration_slots': duration_slots,
            'time_slot': original_time_slot,
            'time_slot_display': time_slot_display,
            'start_time': start_time.strftime('%H:%M') if start_time else None,
            'end_time': end_time.strftime('%H:%M') if end_time else None,
        })

    return {
        'id': timetable.id,
        'name': timetable.name,
        'solution_number': timetable.solution_number,
        'fitness_score': timetable.fitness_score,
        'constraint_violations': timetable.constraint_violations,
        'is_active': timetable.is_active,
        'semester': timetable.semester.name if timetable.semester else None,
        'semester_id': timetable.semester_id,
        'created_at': timetable.created_at.isoformat() if timetable.created_at else None,
        'sessions': sessions,
    }


@timetable_bp.route('', methods=['GET'])
@jwt_required()
def list_timetables():
    institution_id = _institution_id()
    department_id = request.args.get('dept')
    semester_id = request.args.get('sem')
    section_id = request.args.get('section')
    room_id = request.args.get('room')
    day = request.args.get('day')
    subject_id = request.args.get('subject')

    query = Timetable.query.filter_by(institution_id=institution_id)

    if semester_id:
        query = query.filter(Timetable.semester_id == semester_id)

    if section_id or department_id or room_id or day or subject_id:
        query = query.join(Timetable.class_sessions)

    if department_id:
        query = query.join(ClassSession.subject).filter(Subject.department_id == department_id)

    if section_id:
        query = query.filter(ClassSession.section_id == section_id)

    if room_id:
        query = query.filter(ClassSession.room_id == room_id)

    if day:
        query = query.filter(ClassSession.day_of_week == day)

    if subject_id:
        query = query.filter(ClassSession.subject_id == subject_id)

    def session_filter(session):
        if department_id and (not session.subject or session.subject.department_id != department_id):
            return False
        if section_id and session.section_id != section_id:
            return False
        if room_id and session.room_id != room_id:
            return False
        if day and session.day_of_week != day:
            return False
        if subject_id and session.subject_id != subject_id:
            return False
        return True

    timetables = query.distinct().order_by(Timetable.created_at.desc()).all()
    return jsonify([_serialize_timetable(timetable, session_filter) for timetable in timetables]), 200


@timetable_bp.route('/generate', methods=['POST'])
@jwt_required()
@require_admin
def generate_timetable():
    claims = get_jwt()
    institution_id = claims['institution_id']

    data = request.get_json() or {}
    semester_id = data.get('semester_id')
    num_solutions = int(data.get('num_solutions', 3))

    if not semester_id:
        return jsonify({'error': 'semester_id required'}), 400

    semester = Semester.query.filter_by(id=semester_id, institution_id=institution_id).first()
    if not semester:
        return jsonify({'error': 'Semester not found'}), 404

    try:
        generator = TimetableGenerator(institution_id, semester_id)
        timetables = generator.generate(num_solutions)
        log_audit(
            'timetable.generate',
            'timetable',
            semester_id,
            f"Generated {len(timetables)} timetable solution(s)",
            institution_id=institution_id,
        )
        db.session.commit()
        return jsonify({
            'status': 'success',
            'message': 'Timetables generated successfully',
            'solutions_generated': len(timetables),
            'timetables': timetables,
        }), 201
    except ValueError as exc:
        logger.error("Timetable generation validation failed: %s", exc)
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:
        logger.exception("Timetable generation failed")
        return jsonify({'error': str(exc)}), 500
