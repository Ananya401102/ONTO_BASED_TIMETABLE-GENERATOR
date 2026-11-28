import os
import uuid
from datetime import datetime
from datetime import date

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt, jwt_required
from werkzeug.utils import secure_filename

from api.utils import log_audit, require_admin
from csv_handler.excel_table_parser import ExcelParseError, ExcelTableParser
from csv_handler.image_table_parser import ImageParseError, ImageTableParser
from csv_handler.uploader import CSVUploader
from csv_handler.unified_importer import CSVImportError, UnifiedCSVImporter
from extensions import db
from models.db_models import CSVUploadLog, ClassSession, Room, TimeSlot

resource_bp = Blueprint('resource', __name__)

UPLOAD_HANDLERS = {
    'teachers': CSVUploader.upload_teachers,
    'subjects': CSVUploader.upload_subjects,
    'rooms': CSVUploader.upload_rooms,
    'time_slots': CSVUploader.upload_time_slots,
    'departments': CSVUploader.upload_departments,
    'semesters': CSVUploader.upload_semesters,
    'sections': CSVUploader.upload_sections,
}


def _institution_id():
    return get_jwt().get('institution_id')


def _serialize_room(room):
    return {
        'id': room.id,
        'name': room.name,
        'room_number': room.room_number,
        'capacity': room.capacity,
        'room_type': room.room_type,
        'building': room.building,
        'floor': room.floor,
        'has_projector': room.has_projector,
        'has_whiteboard': room.has_whiteboard,
        'has_computers': room.has_computers,
    }


def _serialize_time_slot(slot):
    return {
        'id': slot.id,
        'start_time': slot.start_time.strftime('%H:%M'),
        'end_time': slot.end_time.strftime('%H:%M'),
        'duration_minutes': slot.duration_minutes,
        'slot_order': slot.slot_order,
        'is_active': slot.is_active,
    }


@resource_bp.route('/rooms', methods=['GET'])
@jwt_required()
def get_rooms():
    institution_id = _institution_id()
    rooms = Room.query.filter_by(institution_id=institution_id).order_by(Room.room_number).all()
    return jsonify([_serialize_room(room) for room in rooms]), 200


@resource_bp.route('/rooms', methods=['POST'])
@jwt_required()
@require_admin
def create_room():
    institution_id = _institution_id()
    data = request.get_json() or {}

    required_fields = ['room_number', 'capacity', 'room_type', 'building']
    missing_fields = [field for field in required_fields if data.get(field) in (None, '')]
    if missing_fields:
        return jsonify({'error': f"Missing required fields: {', '.join(missing_fields)}"}), 400

    room_number = str(data['room_number']).strip()
    room_type = str(data['room_type']).strip().lower()
    if room_type not in {'lecture', 'lab'}:
        return jsonify({'error': 'Room type must be Lecture or Lab'}), 400

    try:
        capacity = int(data['capacity'])
    except (TypeError, ValueError):
        return jsonify({'error': 'Capacity must be numeric'}), 400
    if capacity <= 0:
        return jsonify({'error': 'Capacity must be greater than 0'}), 400

    floor_value = data.get('floor', 0)
    try:
        floor = int(floor_value or 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Floor must be numeric'}), 400

    existing_room = Room.query.filter_by(
        institution_id=institution_id,
        room_number=room_number
    ).first()
    if existing_room:
        return jsonify({'error': 'Room number already exists'}), 409

    room = Room(
        id=str(uuid.uuid4()),
        institution_id=institution_id,
        name=(data.get('name') or room_number).strip(),
        room_number=room_number,
        capacity=capacity,
        room_type=room_type,
        building=(data.get('building') or '').strip(),
        floor=floor,
        has_projector=bool(data.get('has_projector', False)),
        has_whiteboard=bool(data.get('has_whiteboard', True)),
        has_computers=bool(data.get('has_computers', False)),
    )
    db.session.add(room)
    log_audit(
        'room.create',
        'room',
        room.id,
        f"Created room {room.room_number}",
        institution_id=institution_id,
    )
    db.session.commit()

    return jsonify({'message': 'Room created successfully'}), 201


@resource_bp.route('/rooms/<room_id>', methods=['PATCH'])
@jwt_required()
@require_admin
def update_room(room_id):
    institution_id = _institution_id()
    room = Room.query.filter_by(id=room_id, institution_id=institution_id).first()
    if not room:
        return jsonify({'error': 'Room not found'}), 404

    data = request.get_json() or {}
    room_number = str(data.get('room_number', room.room_number)).strip()
    room_type = str(data.get('room_type', room.room_type)).strip().lower()
    building = str(data.get('building', room.building or '')).strip()

    if not room_number:
        return jsonify({'error': 'Room Number is required'}), 400
    if room_type not in {'lecture', 'lab'}:
        return jsonify({'error': 'Room type must be Lecture or Lab'}), 400
    if not building:
        return jsonify({'error': 'Building is required'}), 400

    try:
        capacity = int(data.get('capacity', room.capacity))
    except (TypeError, ValueError):
        return jsonify({'error': 'Capacity must be numeric'}), 400
    if capacity <= 0:
        return jsonify({'error': 'Capacity must be greater than 0'}), 400

    try:
        floor = int(data.get('floor', room.floor or 0) or 0)
    except (TypeError, ValueError):
        return jsonify({'error': 'Floor must be numeric'}), 400

    existing_room = Room.query.filter(
        Room.institution_id == institution_id,
        Room.room_number == room_number,
        Room.id != room.id,
    ).first()
    if existing_room:
        return jsonify({'error': 'Room number already exists'}), 409

    room.room_number = room_number
    room.name = str(data.get('name') or room_number).strip()
    room.capacity = capacity
    room.room_type = room_type
    room.building = building
    room.floor = floor
    room.has_projector = bool(data.get('has_projector', room.has_projector))
    room.has_whiteboard = bool(data.get('has_whiteboard', room.has_whiteboard))
    room.has_computers = bool(data.get('has_computers', room.has_computers))
    log_audit(
        'room.update',
        'room',
        room.id,
        f"Updated room {room.room_number}",
        institution_id=institution_id,
    )
    db.session.commit()

    return jsonify({'message': 'Room updated successfully', 'room': _serialize_room(room)}), 200


@resource_bp.route('/rooms/<room_id>', methods=['DELETE'])
@jwt_required()
@require_admin
def delete_room(room_id):
    institution_id = _institution_id()
    room = Room.query.filter_by(id=room_id, institution_id=institution_id).first()
    if not room:
        return jsonify({'error': 'Room not found'}), 404

    affected_sessions = ClassSession.query.filter_by(room_id=room.id).all()
    for session in affected_sessions:
        session.room_id = None
        session.is_scheduled = False

    room_number = room.room_number
    log_audit(
        'room.delete',
        'room',
        room.id,
        f"Deleted room {room_number}; unscheduled {len(affected_sessions)} sessions",
        institution_id=institution_id,
    )
    db.session.delete(room)
    db.session.commit()

    return jsonify({
        'message': 'Room deleted successfully',
        'room_id': room_id,
        'unscheduled_sessions': len(affected_sessions),
    }), 200


@resource_bp.route('/timeslots', methods=['GET'])
@jwt_required()
def get_time_slots():
    institution_id = _institution_id()
    time_slots = TimeSlot.query.filter_by(institution_id=institution_id).order_by(TimeSlot.slot_order).all()
    return jsonify([_serialize_time_slot(slot) for slot in time_slots]), 200


@resource_bp.route('/timeslots', methods=['POST'])
@jwt_required()
@require_admin
def create_time_slot():
    institution_id = _institution_id()
    data = request.get_json() or {}

    required_fields = ['start_time', 'end_time', 'slot_order']
    missing_fields = [field for field in required_fields if not data.get(field) and data.get(field) != 0]
    if missing_fields:
        return jsonify({'error': f"Missing required fields: {', '.join(missing_fields)}"}), 400

    try:
        start_time = datetime.strptime(data['start_time'], '%H:%M').time()
        end_time = datetime.strptime(data['end_time'], '%H:%M').time()
    except ValueError:
        return jsonify({'error': 'Time format must be HH:MM'}), 400

    if end_time <= start_time:
        return jsonify({'error': 'End time must be greater than start time'}), 400

    duration_minutes = data.get('duration_minutes')
    if duration_minutes in (None, ''):
        duration_minutes = int(
            (datetime.combine(date.today(), end_time) - datetime.combine(date.today(), start_time)).total_seconds() / 60
        )
    else:
        try:
            duration_minutes = int(duration_minutes)
        except (TypeError, ValueError):
            return jsonify({'error': 'Duration must be numeric'}), 400

    try:
        slot_order = int(data['slot_order'])
    except (TypeError, ValueError):
        return jsonify({'error': 'Display order must be numeric'}), 400

    overlapping_slot = TimeSlot.query.filter_by(institution_id=institution_id).all()
    for existing_slot in overlapping_slot:
        if max(existing_slot.start_time, start_time) < min(existing_slot.end_time, end_time):
            return jsonify({
                'error': (
                    'Time slot overlaps with an existing slot '
                    f'({existing_slot.start_time.strftime("%H:%M")} - {existing_slot.end_time.strftime("%H:%M")})'
                )
            }), 400

    slot = TimeSlot(
        id=str(uuid.uuid4()),
        institution_id=institution_id,
        start_time=start_time,
        end_time=end_time,
        duration_minutes=duration_minutes,
        slot_order=slot_order,
        is_active=bool(data.get('is_active', True)),
    )
    db.session.add(slot)
    log_audit(
        'timetable.settings.create',
        'time_slot',
        slot.id,
        f"Created time slot {start_time.strftime('%H:%M')} - {end_time.strftime('%H:%M')}",
        institution_id=institution_id,
    )
    db.session.commit()

    return jsonify({'message': 'Time slot created successfully'}), 201


@resource_bp.route('/timeslots/<slot_id>', methods=['PATCH'])
@jwt_required()
@require_admin
def update_time_slot(slot_id):
    institution_id = _institution_id()
    slot = TimeSlot.query.filter_by(id=slot_id, institution_id=institution_id).first()
    if not slot:
        return jsonify({'error': 'Time slot not found'}), 404

    data = request.get_json() or {}
    try:
        start_time = datetime.strptime(data.get('start_time', slot.start_time.strftime('%H:%M')), '%H:%M').time()
        end_time = datetime.strptime(data.get('end_time', slot.end_time.strftime('%H:%M')), '%H:%M').time()
    except ValueError:
        return jsonify({'error': 'Time format must be HH:MM'}), 400

    if end_time <= start_time:
        return jsonify({'error': 'End time must be greater than start time'}), 400

    duration_minutes = data.get('duration_minutes')
    if duration_minutes in (None, ''):
        duration_minutes = int(
            (datetime.combine(date.today(), end_time) - datetime.combine(date.today(), start_time)).total_seconds() / 60
        )
    else:
        try:
            duration_minutes = int(duration_minutes)
        except (TypeError, ValueError):
            return jsonify({'error': 'Duration must be numeric'}), 400

    try:
        slot_order = int(data.get('slot_order', slot.slot_order))
    except (TypeError, ValueError):
        return jsonify({'error': 'Display order must be numeric'}), 400

    overlapping_slots = TimeSlot.query.filter(
        TimeSlot.institution_id == institution_id,
        TimeSlot.id != slot.id,
    ).all()
    for existing_slot in overlapping_slots:
        if max(existing_slot.start_time, start_time) < min(existing_slot.end_time, end_time):
            return jsonify({
                'error': (
                    'Time slot overlaps with an existing slot '
                    f'({existing_slot.start_time.strftime("%H:%M")} - {existing_slot.end_time.strftime("%H:%M")})'
                )
            }), 400

    slot.start_time = start_time
    slot.end_time = end_time
    slot.duration_minutes = duration_minutes
    slot.slot_order = slot_order
    slot.is_active = bool(data.get('is_active', slot.is_active))
    log_audit(
        'timetable.settings.update',
        'time_slot',
        slot.id,
        f"Updated time slot {start_time.strftime('%H:%M')} - {end_time.strftime('%H:%M')}",
        institution_id=institution_id,
    )
    db.session.commit()

    return jsonify({'message': 'Time slot updated successfully', 'time_slot': _serialize_time_slot(slot)}), 200


@resource_bp.route('/timeslots/<slot_id>', methods=['DELETE'])
@jwt_required()
@require_admin
def delete_time_slot(slot_id):
    institution_id = _institution_id()
    slot = TimeSlot.query.filter_by(id=slot_id, institution_id=institution_id).first()
    if not slot:
        return jsonify({'error': 'Time slot not found'}), 404

    affected_sessions = ClassSession.query.filter_by(time_slot_id=slot.id).all()
    for session in affected_sessions:
        session.time_slot_id = None
        session.is_scheduled = False

    log_audit(
        'timetable.settings.delete',
        'time_slot',
        slot.id,
        f"Deleted time slot; unscheduled {len(affected_sessions)} sessions",
        institution_id=institution_id,
    )
    db.session.delete(slot)
    db.session.commit()

    return jsonify({
        'message': 'Time slot deleted successfully',
        'time_slot_id': slot_id,
        'unscheduled_sessions': len(affected_sessions),
    }), 200


@resource_bp.route('/upload-csv', methods=['POST'])
@jwt_required()
@require_admin
def upload_csv():
    institution_id = _institution_id()
    uploaded_file = request.files.get('file')

    if uploaded_file is None or not uploaded_file.filename:
        return jsonify({'error': 'CSV file is required'}), 400

    filename_lower = uploaded_file.filename.lower()
    is_csv_upload = filename_lower.endswith('.csv')
    is_excel_upload = filename_lower.endswith('.xlsx') or filename_lower.endswith('.xlsm')
    is_image_upload = ImageTableParser.is_supported_image(uploaded_file.filename)
    if not is_csv_upload and not is_excel_upload and not is_image_upload:
        return jsonify({'error': 'Only .csv, .xlsx, .xlsm, .png, .jpg, .jpeg, .webp, .bmp, .tif, and .tiff files are supported'}), 400

    upload_folder = os.path.join(current_app.root_path, current_app.config.get('UPLOAD_FOLDER', 'uploads'))
    os.makedirs(upload_folder, exist_ok=True)

    selected_sheets = request.form.getlist('selected_sheets') or request.form.get('selected_sheets')
    if isinstance(selected_sheets, str):
        selected_sheets = [item.strip() for item in selected_sheets.split(',') if item.strip()]

    safe_name = secure_filename(uploaded_file.filename)
    saved_path = os.path.join(upload_folder, f"{uuid.uuid4()}_{safe_name}")
    uploaded_file.save(saved_path)

    upload_log = CSVUploadLog(
        id=str(uuid.uuid4()),
        institution_id=institution_id,
        file_name=safe_name,
        file_type='timetable_import',
        status='pending',
    )
    db.session.add(upload_log)

    try:
        detected_sheets = []
        if is_image_upload:
            csv_content = ImageTableParser.image_to_csv_text(saved_path)
        elif is_excel_upload:
            parsed_workbook = ExcelTableParser.parse_workbook(saved_path, selected_sheets=selected_sheets)
            if parsed_workbook.get('errors'):
                raise ExcelParseError(parsed_workbook['message'])
            detected_sheets = [sheet.get('name') for sheet in parsed_workbook.get('sheets', []) if sheet.get('name')]
            if parsed_workbook.get('schedule_rows'):
                csv_content = ExcelTableParser._to_csv(parsed_workbook['schedule_rows'])
            elif parsed_workbook.get('schedule_plan', {}).get('sessions'):
                csv_content = ExcelTableParser._to_csv(parsed_workbook['schedule_plan']['sessions'])
            else:
                raise ExcelParseError('No timetable sessions could be generated from the selected worksheet(s).')
        else:
            with open(saved_path, 'r', encoding='utf-8-sig') as csv_file:
                csv_content = csv_file.read()
    except UnicodeDecodeError:
        upload_log.status = 'failed'
        upload_log.error_message = 'File must be UTF-8 encoded CSV'
        db.session.commit()
        return jsonify({'error': upload_log.error_message}), 400
    except ImageParseError as exc:
        upload_log.status = 'failed'
        upload_log.error_message = str(exc)
        db.session.commit()
        return jsonify({'error': str(exc)}), 400
    except ExcelParseError as exc:
        upload_log.status = 'failed'
        upload_log.error_message = str(exc)
        db.session.commit()
        return jsonify({'error': str(exc)}), 400
    except Exception as exc:  # pragma: no cover - defensive safeguard
        upload_log.status = 'failed'
        upload_log.error_message = f'Unable to process the uploaded file: {exc}'
        db.session.commit()
        return jsonify({'error': 'The uploaded file could not be processed. Please verify the workbook structure and try again.'}), 400

    claims = get_jwt()
    try:
        result = UnifiedCSVImporter.import_timetable_csv(
            institution_id=institution_id,
            institution_code=claims.get('institution_code', 'institution'),
            csv_content=csv_content,
        )
        upload_log.status = 'success'
        upload_log.record_count = result['record_count']
        upload_log.error_message = None
        log_audit(
            'timetable.import',
            'csv_upload',
            upload_log.id,
            f"Imported {result['record_count']} timetable rows from {safe_name}",
            institution_id=institution_id,
        )
        db.session.commit()
        return jsonify({
            'message': result['message'],
            'record_count': result['record_count'],
            'file_name': safe_name,
            'file_type': 'timetable_import',
            'semester_ids': result['semester_ids'],
            'department_ids': result['department_ids'],
            'section_ids': result['section_ids'],
            'csv_output': result['csv_output'],
            'conflict_logs': result['conflict_logs'],
            'selected_sheets': selected_sheets or [],
            'detected_sheets': detected_sheets,
        }), 200
    except CSVImportError as exc:
        upload_log.status = 'failed'
        upload_log.record_count = 0
        upload_log.error_message = str(exc)
        db.session.commit()
        return jsonify({
            'error': str(exc),
            'record_count': 0,
            'file_name': safe_name,
            'file_type': 'timetable_import',
        }), 400
    except Exception as exc:  # pragma: no cover - defensive safeguard
        current_app.logger.exception('Unexpected timetable upload failure for %s', safe_name)
        db.session.rollback()
        try:
            upload_log.status = 'failed'
            upload_log.record_count = 0
            upload_log.error_message = 'Unexpected import error: ' + str(exc)
            db.session.add(upload_log)
            db.session.commit()
        except Exception:
            db.session.rollback()
            current_app.logger.exception('Could not record failed timetable upload for %s', safe_name)
        return jsonify({
            'error': 'The timetable data could not be imported. Check the reported workbook data and try again.',
            'record_count': 0,
            'file_name': safe_name,
            'file_type': 'timetable_import',
        }), 400
