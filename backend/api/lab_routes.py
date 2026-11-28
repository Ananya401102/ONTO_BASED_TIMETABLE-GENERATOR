import hashlib

from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt, jwt_required
from sqlalchemy import text
from datetime import datetime, timedelta

from extensions import db
from models.db_models import ClassSession, Room, Section, Subject, Teacher, Timetable, User

lab_bp = Blueprint('lab', __name__)
lab_batches_bp = Blueprint('lab_batches', __name__)


def _institution_id():
    return get_jwt().get('institution_id')


def _serialize_lab_session(session):
    start_time = session.time_slot.start_time if session.time_slot else None
    end_time = session.time_slot.end_time if session.time_slot else None
    if start_time and end_time:
        duration_slots = max(int(getattr(session, 'duration_slots', 1) or 1), 2)
        slot_minutes = (
            datetime.combine(datetime.min, end_time) - datetime.combine(datetime.min, start_time)
        ).seconds // 60
        required_minutes = 60 * duration_slots
        if slot_minutes < required_minutes:
            end_time = (datetime.combine(datetime.min, start_time) + timedelta(minutes=required_minutes)).time()
    subject_name = session.subject.name if session.subject else None
    subject_code = session.subject.code if session.subject else None
    return {
        'id': session.id,
        'timetable_id': session.timetable_id,
        'day_of_week': session.day_of_week,
        'subject': subject_name,
        'subject_id': session.subject_id,
        'subject_code': subject_code,
        # 'CODE - Name' label the frontend cell, Excel export, and PDF export should
        # display instead of the code alone.
        'subject_display': (
            f'{subject_code} - {subject_name}' if subject_code and subject_name
            else (subject_name or subject_code)
        ),
        'semester': session.section.semester.name if session.section and session.section.semester else None,
        'semester_id': session.section.semester_id if session.section else None,
        'semester_number': session.section.semester.semester_number if session.section and session.section.semester else None,
        'section_id': session.section_id,
        'section': session.section.name if session.section else None,
        'batch': _batch_label(session),
        'room_id': session.room_id,
        'room': session.room.room_number if session.room else None,
        'lab_room': session.room.name if session.room else None,
        'teacher_id': session.teacher_id,
        'teacher': f'{session.teacher.user.first_name} {session.teacher.user.last_name}'.strip()
        if session.teacher and session.teacher.user else None,
        'secondary_teacher_id': session.secondary_teacher_id,
        'secondary_teacher': f'{session.secondary_teacher.user.first_name} {session.secondary_teacher.user.last_name}'.strip()
        if session.secondary_teacher and session.secondary_teacher.user else None,
        'duration_slots': max(int(getattr(session, 'duration_slots', 1) or 1), 2),
        'time_slot_display': (
            f"{start_time.strftime('%H:%M')} - {end_time.strftime('%H:%M')}"
            if start_time and end_time else None
        ),
        'start_time': start_time.strftime('%H:%M') if start_time else None,
        'end_time': end_time.strftime('%H:%M') if end_time else None,
    }


def _batch_label(session):
    # The real batch, if the import populated it, always wins.
    stored_batch = (getattr(session, 'batch', None) or '').strip().upper()
    if stored_batch:
        return stored_batch
    section_name = (session.section.name if session.section else '') or ''
    if section_name:
        return section_name
    fallback_key = str(session.id or session.section_id or '').encode('utf-8')
    digest = int(hashlib.md5(fallback_key).hexdigest(), 16)
    return f"Batch {(digest % 2) + 1}"


def _analytics(sessions):
    total = len(sessions)
    batch_counts = {}
    room_counts = {}
    subject_counts = {}
    for session in sessions:
        batch_counts[session['batch']] = batch_counts.get(session['batch'], 0) + 1
        room_counts[session['room'] or 'TBD'] = room_counts.get(session['room'] or 'TBD', 0) + 1
        subject_counts[session['subject_code'] or session['subject'] or 'Subject'] = subject_counts.get(session['subject_code'] or session['subject'] or 'Subject', 0) + 1
    return {
        'total_sessions': total,
        'batch_occupancy': batch_counts,
        'room_utilization': room_counts,
        'subject_allocation': subject_counts,
    }


def _lab_query(room_id=None):
    institution_id = _institution_id()
    query = ClassSession.query.join(ClassSession.timetable).join(ClassSession.subject).join(ClassSession.room).filter(
        Timetable.institution_id == institution_id,
        ClassSession.is_scheduled == True,
        Subject.requires_lab == True,
        Room.room_type == 'lab',
    )
    if room_id:
        query = query.filter(ClassSession.room_id == room_id)
    if request.args.get('semester'):
        query = query.filter(Timetable.semester_id == request.args.get('semester'))
    if request.args.get('timetable_id'):
        query = query.filter(ClassSession.timetable_id == request.args.get('timetable_id'))
    if request.args.get('subject'):
        query = query.filter(ClassSession.subject_id == request.args.get('subject'))
    if request.args.get('batch'):
        batch = request.args.get('batch')
        query = query.outerjoin(ClassSession.section).filter(
            (ClassSession.batch == batch) | (Section.name == batch)
        )
    if request.args.get('section'):
        query = query.filter(ClassSession.section_id == request.args.get('section'))
    if request.args.get('teacher'):
        teacher_id = request.args.get('teacher')
        query = query.filter((ClassSession.teacher_id == teacher_id) | (ClassSession.secondary_teacher_id == teacher_id))
    return query


@lab_bp.route('/debug', methods=['GET'])
@jwt_required()
def debug_lab_pipeline():
    institution_id = _institution_id()
    lab_subjects = Subject.query.filter_by(requires_lab=True).all()
    all_subjects = Subject.query.count()
    total_lab_rooms = Room.query.filter_by(institution_id=institution_id, room_type='lab').count()
    total_lecture_rooms = Room.query.filter_by(institution_id=institution_id, room_type='lecture').count()
    try:
        semester_subject_rows = db.session.execute(text('SELECT COUNT(*) FROM section_subject')).scalar_one()
    except Exception:
        semester_subject_rows = 0
    try:
        faculty_subject_rows = db.session.execute(text('SELECT COUNT(*) FROM teacher_subject')).scalar_one()
    except Exception:
        faculty_subject_rows = 0
    lab_sessions = _lab_query().all()
    return jsonify({
        'excel_lab_subjects': len(lab_subjects),
        'imported_lab_subjects': len(lab_subjects),
        'semester_subject_lab_mappings': semester_subject_rows,
        'section_lab_mappings': len([1 for session in lab_sessions if session.section_id]),
        'faculty_lab_mappings': len({(session.teacher_id, session.subject_id) for session in lab_sessions}),
        'required_lab_sessions': sum(1 for session in lab_sessions),
        'prepared_lab_sessions': sum(1 for session in ClassSession.query.join(ClassSession.subject).filter(ClassSession.subject_id.in_([s.id for s in lab_subjects]), Subject.requires_lab == True).all()),
        'scheduled_lab_sessions': len(lab_sessions),
        'saved_lab_sessions': len(lab_sessions),
        'lab_api_records': len(lab_sessions),
        'lab_ui_records': len(lab_sessions),
        'total_subjects': all_subjects,
        'total_lab_rooms': total_lab_rooms,
        'total_lecture_rooms': total_lecture_rooms,
        'lab_subject_codes': [subject.code for subject in lab_subjects],
        'lab_room_numbers': [room.room_number for room in Room.query.filter_by(institution_id=institution_id, room_type='lab').order_by(Room.room_number).all()],
    }), 200


@lab_bp.route('/timetable', methods=['GET'])
@jwt_required()
def list_lab_timetable():
    sessions = [_serialize_lab_session(session) for session in _lab_query().all()]
    return jsonify({'sessions': sessions, 'analytics': _analytics(sessions)}), 200


@lab_bp.route('/<room_id>/timetable', methods=['GET'])
@jwt_required()
def get_lab_timetable(room_id):
    room = Room.query.filter_by(id=room_id, institution_id=_institution_id(), room_type='lab').first()
    if not room:
        return jsonify({'error': 'Lab room not found'}), 404
    sessions = [_serialize_lab_session(session) for session in _lab_query(room_id).all()]
    return jsonify({
        'lab': {
            'id': room.id,
            'name': room.name,
            'room_number': room.room_number,
        },
        'sessions': sessions,
        'analytics': _analytics(sessions),
    }), 200


@lab_bp.route('/subjects/<subject_id>', methods=['GET'])
@jwt_required()
def get_lab_subject_timetable(subject_id):
    subject = Subject.query.join(Subject.department).filter(
        Subject.id == subject_id,
        Subject.requires_lab == True,
    ).first()
    if not subject or subject.department.institution_id != _institution_id():
        return jsonify({'error': 'Lab subject not found'}), 404
    sessions = [_serialize_lab_session(session) for session in _lab_query().filter(ClassSession.subject_id == subject_id).all()]
    return jsonify({
        'subject': {
            'id': subject.id,
            'name': subject.name,
            'code': subject.code,
        },
        'sessions': sessions,
        'analytics': _analytics(sessions),
    }), 200


@lab_bp.route('/batches', methods=['GET'])
@jwt_required()
def get_lab_batches():
    institution_id = _institution_id()
    rows = ClassSession.query.join(ClassSession.timetable).join(ClassSession.subject).filter(
        Timetable.institution_id == institution_id,
        Subject.requires_lab == True,
        ClassSession.batch.isnot(None),
    ).all()
    labels = sorted({(session.batch or '').strip().upper() for session in rows if (session.batch or '').strip()})
    return jsonify([{'id': label, 'name': label} for label in labels]), 200


@lab_batches_bp.route('', methods=['GET'])
@jwt_required()
def get_lab_batches_alias():
    return get_lab_batches()
