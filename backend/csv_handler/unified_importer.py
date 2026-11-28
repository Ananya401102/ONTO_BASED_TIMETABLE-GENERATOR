import csv
import io
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Tuple

from flask import current_app
from werkzeug.security import generate_password_hash

from extensions import db
from models.db_models import (
    ClassSession,
    Department,
    Room,
    Section,
    Semester,
    Subject,
    Teacher,
    TimeSlot,
    Timetable,
    User,
)


class CSVImportError(ValueError):
    pass


@dataclass
class ImportedRow:
    row_number: int
    department: str
    semester_label: str
    semester_number: int
    section: str
    teacher: str
    subject: str
    room: str
    day: str
    start_time: datetime.time
    end_time: datetime.time
    subject_code: str = ''
    batch: str = ''
    room_type: str = ''
    subject_type: str = ''
    teacher_email: str = ''
    requires_lab: bool = False


@dataclass
class ResolvedRow:
    row_number: int
    department: str
    semester_label: str
    semester_number: int
    section: str
    teacher: str
    subject: str
    room: str
    day: str
    start_time: datetime.time
    end_time: datetime.time
    subject_code: str = ''
    batch: str = ''
    room_type: str = ''
    subject_type: str = ''
    teacher_email: str = ''
    requires_lab: bool = False


class UnifiedCSVImporter:
    REQUIRED_COLUMNS = [
        'department',
        'semester',
        'section',
        'teacher',
        'subject',
        'room',
        'day',
        'start_time',
        'end_time',
    ]
    COMBINED_DATASET_COLUMNS = {
        'teacher_name',
        'subject_name',
        'weekly_hours',
        'department',
        'semester',
        'classroom_name',
    }
    COLUMN_ALIASES = {
        'department_name': 'department',
        'dept': 'department',
        'dept_name': 'department',
        'semester_number': 'semester',
        'sem': 'semester',
        'class': 'section',
        'class_section': 'section',
        'assigned_section': 'section',
        'teacher_name': 'teacher',
        'faculty': 'teacher',
        'faculty_name': 'teacher',
        'staff_name': 'teacher',
        'email': 'teacher_email',
        'teacher_email': 'teacher_email',
        'faculty_email': 'teacher_email',
        'college_email': 'teacher_email',
        'subject_name': 'subject',
        'subject_code': 'subject_code',
        'course_code': 'subject_code',
        'course': 'subject',
        'course_name': 'subject',
        'code': 'subject_code',
        'classroom': 'room',
        'classroom_name': 'room',
        'room_name': 'room',
        'classroom_type': 'room_type',
        'type': 'room_type',
        'subject_type': 'subject_type',
        'lab_type': 'subject_type',
        'has_lab': 'has_lab',
        'lab': 'has_lab',
        'requires_lab': 'has_lab',
        'batch': 'batch',
        'lab_batch': 'batch',
        'student_batch': 'batch',
        'day_of_week': 'day',
        'time': 'time_slot',
        'slot': 'time_slot',
        'time_slot': 'time_slot',
        'timeslot': 'time_slot',
    }
    VALID_DAYS = {'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday'}
    GENERIC_TEACHER_VALUES = {'faculty', 'staff', 'teacher', 'all faculty members', 'tbd', 'na', 'n/a'}
    DAY_SEQUENCE = ['monday', 'tuesday', 'wednesday', 'thursday', 'friday']
    DEFAULT_SLOT_DEFINITIONS = [
        ('09:00', '10:00'),
        ('10:00', '11:00'),
        ('11:20', '12:20'),
        ('12:20', '13:20'),
        ('14:00', '15:00'),
        ('15:00', '16:00'),
    ]
    THEORY_SLOT_DEFINITIONS = [
        ('09:00', '10:00'),
        ('10:00', '11:00'),
        ('11:20', '12:20'),
        ('12:20', '13:20'),
        ('14:00', '15:00'),
        ('15:00', '16:00'),
    ]
    LAB_SLOT_DEFINITION = ('14:00', '16:00')
    DEFAULT_LECTURE_ROOMS = [
        *(f'Room {floor}{number:02d}' for floor in range(1, 7) for number in range(1, 7)),
    ]
    DEFAULT_LAB_ROOMS = [
        *(f'Lab {floor}{number:02d}' for floor in range(1, 5) for number in range(1, 7)),
    ]
    MAX_RESOLUTION_ATTEMPTS = 10

    @classmethod
    def import_timetable_csv(cls, institution_id: str, institution_code: str, csv_content: str) -> Dict:
        reader = csv.DictReader(io.StringIO(csv_content))
        headers = [header.strip() for header in (reader.fieldnames or []) if header is not None]
        raw_rows = [
            {key.strip(): (value or '').strip() for key, value in row.items() if key is not None}
            for row in reader
        ]
        raw_rows = cls._canonicalize_rows(raw_rows)
        missing_columns = [column for column in cls.REQUIRED_COLUMNS if column not in (raw_rows[0].keys() if raw_rows else [])]
        missing_values = any(
            not row.get(column)
            for row in raw_rows
            for column in cls.REQUIRED_COLUMNS
        )
        if missing_columns or missing_values:
            csv_content = cls._flexible_dataset_to_timetable_csv(raw_rows)
            reader = csv.DictReader(io.StringIO(csv_content))
            raw_rows = [
                {key.strip(): (value or '').strip() for key, value in row.items() if key is not None}
                for row in reader
            ]

        parsed_rows: List[ImportedRow] = []
        for row_number, row in enumerate(raw_rows, start=2):
            cls._validate_required_values(row, row_number)
            parsed_rows.append(cls._parse_row(row, row_number))

        if not parsed_rows:
            raise CSVImportError('CSV file must include at least one data row')

        resolved_rows, conflict_logs = cls._resolve_conflicts(parsed_rows)
        subject_workloads = cls._workloads_by_subject(resolved_rows)
        csv_output = cls._resolved_rows_to_csv(resolved_rows)

        semester_ids: List[str] = []
        department_ids: List[str] = []
        section_ids: List[str] = []
        teacher_user_ids: List[str] = []
        affected_semesters: Dict[str, Semester] = {}

        try:
            cls._reset_csv_generated_data(institution_id)
            timeslot_cache = cls._load_timeslot_cache(institution_id)

            for resolved_row in resolved_rows:
                department = cls._get_or_create_department(institution_id, resolved_row.department)
                semester = cls._get_or_create_semester(institution_id, resolved_row.semester_label, resolved_row.semester_number)
                section = cls._get_or_create_section(semester.id, resolved_row.section)
                user, teacher = cls._get_or_create_teacher(
                    institution_id,
                    resolved_row.teacher,
                    department.id,
                    resolved_row.teacher_email,
                )
                workload_key = cls._subject_workload_key(resolved_row)
                subject = cls._get_or_create_subject(
                    department.id,
                    resolved_row.subject,
                    subject_workloads.get(workload_key),
                    subject_code=resolved_row.subject_code,
                    requires_lab=resolved_row.requires_lab or cls._subject_requires_lab(
                        resolved_row.subject,
                        resolved_row.room_type,
                        resolved_row.department,
                        '',
                        resolved_row.subject_type,
                        resolved_row.subject_code,
                    ),
                )
                room = cls._get_or_create_room(institution_id, resolved_row.room, resolved_row.room_type)
                time_slot = cls._get_or_create_time_slot(
                    institution_id,
                    resolved_row.start_time,
                    resolved_row.end_time,
                    timeslot_cache,
                    resolved_row.row_number,
                )

                if subject not in teacher.subjects:
                    teacher.subjects.append(subject)
                if subject.requires_lab:
                    teacher.can_teach_lab = True
                else:
                    teacher.can_teach_theory = True
                if subject not in section.subjects:
                    section.subjects.append(subject)

                affected_semesters[semester.id] = semester
                department_ids.append(department.id)
                section_ids.append(section.id)
                teacher_user_ids.append(user.id)
                if semester.id not in semester_ids:
                    semester_ids.append(semester.id)

                resolved_row.department = department.id
                resolved_row.section = section.id
                resolved_row.teacher = teacher.id
                resolved_row.subject = subject.id
                resolved_row.room = room.id
                resolved_row.semester_label = semester.id
                resolved_row.day = resolved_row.day.title()
                resolved_row.start_time = time_slot.start_time
                resolved_row.end_time = time_slot.end_time

            for semester_id in affected_semesters:
                existing_timetables = Timetable.query.filter_by(
                    institution_id=institution_id,
                    semester_id=semester_id,
                ).all()
                for existing_timetable in existing_timetables:
                    db.session.delete(existing_timetable)
                db.session.flush()

            timetable_by_semester: Dict[str, Timetable] = {}
            for semester_id, semester in affected_semesters.items():
                timetable = Timetable(
                    id=str(uuid.uuid4()),
                    institution_id=institution_id,
                    semester_id=semester_id,
                    name=f'{semester.name} Imported Timetable',
                    description='Generated automatically from CSV upload',
                    solution_number=1,
                    fitness_score=100.0,
                    constraint_violations=0,
                    is_active=True,
                )
                db.session.add(timetable)
                db.session.flush()
                timetable_by_semester[semester_id] = timetable

            slot_lookup = {
                (slot.start_time.strftime('%H:%M'), slot.end_time.strftime('%H:%M')): slot
                for slot in TimeSlot.query.filter_by(institution_id=institution_id).all()
            }

            for resolved_row in resolved_rows:
                slot = slot_lookup[(resolved_row.start_time.strftime('%H:%M'), resolved_row.end_time.strftime('%H:%M'))]
                
                # LAB RULE: Check if subject requires lab and adjust duration_slots
                subject = cls._get_subject_by_id(resolved_row.subject)
                is_lab = subject and getattr(subject, 'requires_lab', False)
                
                duration_slots = cls._duration_slots(resolved_row.start_time, resolved_row.end_time)
                if is_lab:
                    # LAB RULE: Labs must be exactly 2 continuous hours
                    duration_slots = 2
                
                # LAB RULE: Assign secondary teacher for labs
                secondary_teacher_id = None
                if is_lab:
                    department_teachers = [t for t in Teacher.query.join(Teacher.department).filter(
                        Department.id == subject.department_id
                    ).all() if t.id != resolved_row.teacher]
                    
                    if len(department_teachers) >= 1:
                        # Simple selection - can be improved with workload balancing
                        secondary_teacher_id = department_teachers[0].id
                
                db.session.add(ClassSession(
                    id=str(uuid.uuid4()),
                    subject_id=resolved_row.subject,
                    teacher_id=resolved_row.teacher,
                    secondary_teacher_id=secondary_teacher_id,
                    section_id=resolved_row.section,
                    room_id=resolved_row.room,
                    time_slot_id=slot.id,
                    day_of_week=resolved_row.day,
                    timetable_id=timetable_by_semester[resolved_row.semester_label].id,
                    is_scheduled=True,
                    duration_slots=duration_slots,
                    batch=(resolved_row.batch or '').strip().upper() or None,
                ))

            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

        return {
            'record_count': len(resolved_rows),
            'semester_ids': semester_ids,
            'department_ids': list(dict.fromkeys(department_ids)),
            'section_ids': list(dict.fromkeys(section_ids)),
            'teacher_user_ids': list(dict.fromkeys(teacher_user_ids)),
            'message': 'Timetable generated successfully',
            'conflict_logs': conflict_logs,
            'csv_output': csv_output,
        }

    @classmethod
    def _get_subject_by_id(cls, subject_id: str):
        """Get subject by ID"""
        from models.db_models import Subject
        return Subject.query.get(subject_id)

    @classmethod
    def _workloads_by_subject(cls, rows: List[ResolvedRow]) -> Dict[Tuple[str, int, str], int]:
        section_counts: Dict[Tuple[str, int, str, str], int] = {}
        for row in rows:
            key = (*cls._subject_workload_key(row), row.section.strip().lower())
            section_counts[key] = section_counts.get(key, 0) + cls._duration_slots(row.start_time, row.end_time)

        workloads: Dict[Tuple[str, int, str], int] = {}
        for key, count in section_counts.items():
            subject_key = key[:3]
            workloads[subject_key] = max(workloads.get(subject_key, 0), count)
        return workloads

    @classmethod
    def _subject_workload_key(cls, row: ImportedRow | ResolvedRow) -> Tuple[str, int, str]:
        return (
            row.department.strip().lower(),
            row.semester_number,
            row.subject.strip().lower(),
        )

    @classmethod
    def _canonicalize_rows(cls, rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
        canonical_rows = []
        for row in rows:
            canonical = {}
            for key, value in row.items():
                normalized_key = cls._normalize_column_name(key)
                canonical_key = cls.COLUMN_ALIASES.get(normalized_key, normalized_key)
                should_prefer_readable_room = (
                    canonical_key == 'room'
                    and normalized_key in {'classroom_name', 'room_name', 'classroom'}
                    and value
                )
                if canonical_key not in canonical or not canonical[canonical_key] or should_prefer_readable_room:
                    canonical[canonical_key] = value
            if 'subject_code' not in canonical and canonical.get('subject'):
                canonical['subject_code'] = canonical['subject']
            if 'batch' not in canonical and canonical.get('section') and re.search(r'\b(?:A1|A2|B1|B2|B3|B4)\b', canonical['section'], re.I):
                batch_match = re.search(r'\b(?:A1|A2|B1|B2|B3|B4)\b', canonical['section'], re.I)
                canonical['batch'] = batch_match.group(0).upper()
            canonical_rows.append(canonical)
        return canonical_rows

    @classmethod
    def _flexible_dataset_to_timetable_csv(cls, rows: List[Dict[str, str]]) -> str:
        if not rows:
            raise CSVImportError('CSV file must include at least one data row')

        assignments = cls._extract_flexible_assignments(rows)
        if not assignments:
            raise CSVImportError(
                'Could not convert this file automatically. Include at least teacher, subject, department, and semester columns.'
            )

        room_pools = cls._extract_room_pools(rows)
        lab_rooms = cls._extract_lab_rooms(rows)
        section_rooms: Dict[Tuple[str, str, str], str] = {}
        section_counters: Dict[Tuple[str, str, str], int] = {}
        occupied = set()
        generated_rows = []
        for assignment_index, assignment in enumerate(assignments):
            credits = cls._parse_weekly_hours(
                assignment.get('weekly_hours') or assignment.get('credits'),
                assignment['row_number'],
            )
            section = assignment.get('section') or 'A'
            room_pool = cls._room_pool_for_assignment(assignment, room_pools)
            has_fixed_schedule = bool(assignment.get('day') and assignment.get('start_time') and assignment.get('end_time'))
            needs_lab = cls._subject_requires_lab(
                assignment['subject'],
                assignment.get('room_type', ''),
                assignment.get('department', ''),
                assignment.get('has_lab', ''),
            )
            section_key = (
                assignment['department'].strip().lower(),
                assignment['semester'].strip().lower(),
                section.strip().lower(),
            )
            if section_key not in section_rooms:
                section_rooms[section_key] = room_pool[len(section_rooms) % len(room_pool)]
            home_room = section_rooms[section_key]
            theory_hours = credits
            used_subject_days = set()

            if needs_lab:
                lab_used_days = set()
                for batch_number in (1, 2):
                    day, start_time, end_time, room = cls._first_available_generated_slot(
                        assignment,
                        section,
                        cls._rotated_days(assignment_index + batch_number - 1),
                        [cls.LAB_SLOT_DEFINITION],
                        lab_rooms,
                        occupied,
                        lab_used_days,
                        prefer_index=assignment_index + batch_number - 1,
                        allow_section_overlap=True,
                    )
                    generated_rows.append({
                        'department': assignment['department'],
                        'semester': assignment['semester'],
                        'section': section,
                        'teacher': assignment['teacher'],
                        'subject': f"{assignment['subject']} Lab Batch {batch_number}",
                        'room': room,
                        'room_type': 'Lab',
                        'day': day.title(),
                        'start_time': start_time,
                        'end_time': end_time,
                    })

            for hour_index in range(theory_hours):
                schedule_index = section_counters.get(section_key, 0)
                section_counters[section_key] = schedule_index + 1
                day = assignment.get('day') or cls.DAY_SEQUENCE[schedule_index % len(cls.DAY_SEQUENCE)].title()
                start_time = assignment.get('start_time') if has_fixed_schedule else ''
                end_time = assignment.get('end_time') if has_fixed_schedule else ''
                room = home_room

                if not start_time or not end_time:
                    day, start_time, end_time, room = cls._first_available_generated_slot(
                        assignment,
                        section,
                        cls._rotated_days(schedule_index),
                        cls.THEORY_SLOT_DEFINITIONS,
                        room_pool,
                        occupied,
                        used_subject_days,
                        schedule_index,
                    )

                generated_rows.append({
                    'department': assignment['department'],
                    'semester': assignment['semester'],
                    'section': section,
                    'teacher': assignment['teacher'],
                    'subject': assignment['subject'],
                    'room': room,
                    'room_type': 'Lecture',
                    'day': cls._normalize_day_value(day).title(),
                    'start_time': start_time,
                    'end_time': end_time,
                })

        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=cls.REQUIRED_COLUMNS + ['room_type'])
        writer.writeheader()
        writer.writerows(generated_rows)
        return buffer.getvalue()

    @classmethod
    def _extract_room_pools(cls, rows: List[Dict[str, str]]) -> Dict[Tuple[str, str], List[str]]:
        room_pools: Dict[Tuple[str, str], List[str]] = {}
        all_rooms = []
        for row in rows:
            room = row.get('room') or row.get('classroom_name') or row.get('name') or row.get('classroom_id')
            if not room:
                continue
            department = (row.get('department') or '').strip().lower()
            semester = cls._room_semester_hint(row) or (row.get('semester') or '').strip().lower()
            key = (department, semester)
            room_pools.setdefault(key, []).append(room)
            all_rooms.append(room)

        normalized_pools = {
            key: list(dict.fromkeys(value))
            for key, value in room_pools.items()
            if value
        }
        normalized_pools[('', '')] = cls._with_default_rooms(list(dict.fromkeys(all_rooms)))
        return normalized_pools

    @classmethod
    def _extract_lab_rooms(cls, rows: List[Dict[str, str]]) -> List[str]:
        lab_rooms = []
        for row in rows:
            room = row.get('room') or row.get('classroom_name') or row.get('name') or row.get('classroom_id')
            if room and cls._is_lab_room(room, row.get('room_type', '')):
                lab_rooms.append(room)
        return list(dict.fromkeys(lab_rooms + cls.DEFAULT_LAB_ROOMS))

    @classmethod
    def _with_default_rooms(cls, rooms: List[str] | None) -> List[str]:
        lecture_rooms = [
            room for room in (rooms or [])
            if room and not cls._is_lab_room(room)
        ]
        return list(dict.fromkeys(lecture_rooms + cls.DEFAULT_LECTURE_ROOMS))

    @classmethod
    def _rotated_days(cls, start_index: int) -> List[str]:
        if not cls.DAY_SEQUENCE:
            return []
        offset = start_index % len(cls.DAY_SEQUENCE)
        return cls.DAY_SEQUENCE[offset:] + cls.DAY_SEQUENCE[:offset]

    @classmethod
    def _first_available_generated_slot(
        cls,
        assignment: Dict[str, str],
        section: str,
        day_candidates: List[str],
        slot_candidates: List[Tuple[str, str]],
        room_candidates: List[str],
        occupied: set,
        used_subject_days: set | None = None,
        prefer_index: int = 0,
        allow_section_overlap: bool = False,
    ) -> Tuple[str, str, str, str]:
        rooms = room_candidates or cls.DEFAULT_LECTURE_ROOMS
        day_pool = cls._rotated_days(prefer_index) if not day_candidates else day_candidates
        subject_key = assignment['subject'].strip().lower()
        teacher_key = assignment['teacher'].strip().lower()
        section_key = (
            assignment['department'].strip().lower(),
            assignment['semester'].strip().lower(),
            section.strip().lower(),
        )

        for day in day_pool:
            if used_subject_days and day in used_subject_days:
                continue
            for start_time, end_time in slot_candidates:
                for room in rooms:
                    slot_key = (day, start_time, end_time)
                    candidate_keys = {
                        ('teacher', teacher_key, *slot_key),
                        ('room', room.strip().lower(), *slot_key),
                    }
                    if not allow_section_overlap:
                        candidate_keys.add(('section', section_key, *slot_key))
                    if occupied.isdisjoint(candidate_keys):
                        occupied.update(candidate_keys)
                        if used_subject_days is not None:
                            used_subject_days.add(day)
                        return day, start_time, end_time, room

        day = day_pool[prefer_index % len(day_pool)]
        start_time, end_time = slot_candidates[prefer_index % len(slot_candidates)]
        room = rooms[prefer_index % len(rooms)]
        if used_subject_days is not None:
            used_subject_days.add(day)
        occupied.update({
            ('section', section_key, day, start_time, end_time),
            ('teacher', teacher_key, day, start_time, end_time),
            ('room', room.strip().lower(), day, start_time, end_time),
            ('subject', subject_key, day),
        })
        return day, start_time, end_time, room

    @classmethod
    def _select_generated_room(
        cls,
        assignment: Dict[str, str],
        room_pool: List[str],
        lab_rooms: List[str],
        home_room: str,
        schedule_index: int,
        has_fixed_schedule: bool,
        is_lab_session: bool,
    ) -> str:
        if is_lab_session:
            return lab_rooms[schedule_index % len(lab_rooms)]
        if has_fixed_schedule and assignment.get('room'):
            return assignment['room']
        return home_room

    @classmethod
    def _room_pool_for_assignment(
        cls,
        assignment: Dict[str, str],
        room_pools: Dict[Tuple[str, str], List[str]],
    ) -> List[str]:
        key = (assignment['department'].strip().lower(), assignment['semester'].strip().lower())
        return cls._with_default_rooms(room_pools.get(key) or room_pools.get(('', '')))

    @classmethod
    def _home_room_for_assignment(
        cls,
        assignment: Dict[str, str],
        room_pools: Dict[Tuple[str, str], List[str]],
    ) -> str:
        room_pool = cls._room_pool_for_assignment(assignment, room_pools)
        return room_pool[0] if room_pool else 'Room 101'

    @classmethod
    def _room_semester_hint(cls, row: Dict[str, str]) -> str:
        floor_text = row.get('floor_assigned') or row.get('floor') or ''
        match = re.search(r'(\d+)\s*(?:st|nd|rd|th)?\s*sem', floor_text, re.IGNORECASE)
        return match.group(1).lower() if match else ''

    @classmethod
    def _subject_requires_lab(
        cls,
        subject_name: str,
        room_type_hint: str = '',
        department: str = '',
        has_lab_hint: str = '',
        subject_type_hint: str = '',
        subject_code: str = '',
    ) -> bool:
        subject = (subject_name or '').lower()
        subject_code = (subject_code or '').upper()
        normalized_subject_type = (subject_type_hint or '').strip().lower()
        normalized_room_type = (room_type_hint or '').strip().lower()
        normalized_lab_hint = str(has_lab_hint or '').strip().lower()
        if normalized_subject_type in {'theory', 'lecture', 'class'}:
            return False
        if normalized_lab_hint in {'yes', 'true', '1', 'y', 'lab', 'laboratory', 'practical'}:
            return True
        if normalized_lab_hint in {'no', 'false', '0', 'n', 'theory'}:
            return False
        if normalized_subject_type in {'lab', 'laboratory', 'practical', 'workshop'}:
            return True
        if 'lab' in normalized_subject_type or 'practical' in normalized_subject_type:
            return True
        if 'lab' in subject or 'practical' in subject or 'workshop' in subject:
            return True
        if 'lab' in normalized_room_type:
            return True
        if subject_code and re.search(r'(?i)(?:^|[A-Z])L\d', subject_code):
            return True
        return False

    @classmethod
    def _extract_flexible_assignments(cls, rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
        grouped_assignments: Dict[Tuple[str, str, str, str], List[Dict[str, str]]] = {}
        for row_number, row in enumerate(rows, start=2):
            teacher = row.get('teacher', '').strip()
            subject = row.get('subject', '').strip()
            department = row.get('department', '').strip()
            semester = row.get('semester', '').strip()
            if not teacher or not subject or not department or not semester:
                continue

            key = (
                row.get('subject_id') or subject.lower(),
                department.lower(),
                semester.lower(),
                row.get('section', '').lower(),
            )

            assignment = dict(row)
            assignment['row_number'] = row_number
            assignment['teacher'] = teacher
            assignment['subject'] = subject
            assignment['department'] = department
            assignment['semester'] = semester
            grouped_assignments.setdefault(key, []).append(assignment)

        assignments = []
        teacher_load: Dict[str, int] = {}
        for candidates in grouped_assignments.values():
            selected = min(
                candidates,
                key=lambda candidate: (
                    teacher_load.get(candidate['teacher'].strip().lower(), 0),
                    candidate['row_number'],
                ),
            )
            teacher_key = selected['teacher'].strip().lower()
            teacher_load[teacher_key] = teacher_load.get(teacher_key, 0) + 1
            assignments.append(selected)
        return assignments

    @classmethod
    def _combined_dataset_to_timetable_csv(cls, rows: List[Dict[str, str]]) -> str:
        if not rows:
            raise CSVImportError('CSV file must include at least one data row')

        rooms = cls._extract_combined_rooms(rows)
        assignments = cls._extract_combined_assignments(rows)
        if not assignments:
            raise CSVImportError('Combined dataset must include at least one teacher-subject row')

        generated_rows = []
        slot_definitions = cls.DEFAULT_SLOT_DEFINITIONS
        for assignment_index, assignment in enumerate(assignments):
            weekly_hours = cls._parse_weekly_hours(assignment.get('weekly_hours'), assignment['row_number'])
            section = assignment.get('section') or assignment.get('assigned_section') or 'A'

            for hour_index in range(weekly_hours):
                schedule_index = assignment_index + hour_index
                day = cls.DAY_SEQUENCE[schedule_index % len(cls.DAY_SEQUENCE)].title()
                start_time, end_time = slot_definitions[(assignment_index + hour_index) % len(slot_definitions)]
                room = rooms[(assignment_index + hour_index) % len(rooms)]
                generated_rows.append({
                    'department': assignment['department'],
                    'semester': assignment['semester'],
                    'section': section,
                    'teacher': assignment['teacher_name'],
                    'teacher_email': assignment.get('teacher_email') or assignment.get('email') or '',
                    'subject': assignment['subject_name'],
                    'room': room,
                    'room_type': assignment.get('room_type') or '',
                    'day': day,
                    'start_time': start_time,
                    'end_time': end_time,
                })

        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=cls.REQUIRED_COLUMNS + ['room_type', 'teacher_email'])
        writer.writeheader()
        writer.writerows(generated_rows)
        return buffer.getvalue()

    @classmethod
    def _extract_combined_rooms(cls, rows: List[Dict[str, str]]) -> List[str]:
        room_names = []
        for row in rows:
            room = row.get('classroom_name') or row.get('room') or row.get('name') or row.get('classroom_id')
            if room:
                room_names.append(room)
        unique_rooms = list(dict.fromkeys(room_names))
        return unique_rooms or ['Room 101']

    @classmethod
    def _extract_combined_assignments(cls, rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
        assignments = []
        seen = set()
        for row_number, row in enumerate(rows, start=2):
            teacher_name = row.get('teacher_name', '').strip()
            subject_name = row.get('subject_name', '').strip()
            department = row.get('department', '').strip()
            semester = row.get('semester', '').strip()
            if not teacher_name or not subject_name or not department or not semester:
                continue

            key = (
                row.get('teacher_id') or teacher_name.lower(),
                row.get('subject_id') or subject_name.lower(),
                department.lower(),
                semester.lower(),
            )
            if key in seen:
                continue
            seen.add(key)

            assignment = dict(row)
            assignment['row_number'] = row_number
            assignment['teacher_name'] = teacher_name
            assignment['subject_name'] = subject_name
            assignment['department'] = department
            assignment['semester'] = semester
            assignments.append(assignment)
        return assignments

    @classmethod
    def _parse_weekly_hours(cls, value: str, row_number: int) -> int:
        try:
            weekly_hours = int(float(value or 1))
        except ValueError:
            raise CSVImportError(f'Invalid weekly_hours value in row {row_number}: {value}')
        if weekly_hours <= 0:
            raise CSVImportError(f'weekly_hours must be greater than 0 in row {row_number}')
        return weekly_hours

    @classmethod
    def _validate_required_values(cls, row: Dict[str, str], row_number: int) -> None:
        for column in cls.REQUIRED_COLUMNS:
            if not row.get(column):
                raise CSVImportError(f"Missing value for column: {column} in row {row_number}")

    @classmethod
    def _parse_row(cls, row: Dict[str, str], row_number: int) -> ImportedRow:
        try:
            start_time = cls._parse_time_value(row['start_time'])
            end_time = cls._parse_time_value(row['end_time'])
        except ValueError:
            raise CSVImportError(f'Invalid time format in row {row_number}. Use HH:MM')

        if end_time <= start_time:
            raise CSVImportError(f'End time must be greater than start time in row {row_number}')

        day = cls._normalize_day_value(row['day'])
        if day not in cls.VALID_DAYS:
            raise CSVImportError(f"Invalid day '{row['day']}' in row {row_number}")

        semester_number = cls._parse_semester_number(row['semester'], row_number)
        normalized_teacher = cls._normalize_teacher_value(
            row['teacher'],
            row['subject'],
            row['section'],
            row['semester'],
        )
        subject_name = (row.get('subject') or row.get('subject_name') or row.get('subject_code') or row.get('code') or '').strip()
        subject_code = (row.get('subject_code') or row.get('code') or '').strip()
        batch = (row.get('batch') or row.get('lab_batch') or row.get('student_batch') or '').strip().upper()
        requires_lab = cls._subject_requires_lab(
            subject_name,
            row.get('room_type', ''),
            row.get('department', ''),
            row.get('has_lab', ''),
            row.get('subject_type', ''),
            subject_code,
        )

        return ImportedRow(
            row_number=row_number,
            department=row['department'],
            semester_label=row['semester'],
            semester_number=semester_number,
            section=row['section'],
            teacher=normalized_teacher,
            subject=subject_name,
            subject_code=subject_code,
            batch=batch,
            room=row['room'],
            day=day,
            start_time=start_time,
            end_time=end_time,
            room_type=row.get('room_type', ''),
            subject_type=row.get('subject_type', ''),
            teacher_email=row.get('teacher_email', ''),
            requires_lab=requires_lab,
        )

    @classmethod
    def _normalize_teacher_value(
        cls,
        teacher_value: str,
        subject_value: str,
        section_value: str,
        semester_value: str,
    ) -> str:
        normalized = teacher_value.strip()
        lowered = normalized.lower()
        if lowered not in cls.GENERIC_TEACHER_VALUES:
            return normalized

        subject_slug = cls._slugify(subject_value).replace('_', ' ').upper()
        section_slug = cls._slugify(section_value).replace('_', ' ').upper()
        semester_match = re.search(r'(\d+)', semester_value)
        semester_number = semester_match.group(1) if semester_match else semester_value.strip()
        return f'Faculty {subject_slug} S{semester_number}{section_slug}'

    @classmethod
    def _parse_semester_number(cls, value: str, row_number: int) -> int:
        match = re.search(r'(\d+)', value)
        if not match:
            raise CSVImportError(f'Invalid semester value in row {row_number}: {value}')
        return int(match.group(1))

    @staticmethod
    def _normalize_column_name(value: str) -> str:
        return re.sub(r'[^a-z0-9]+', '_', value.strip().lower()).strip('_')

    @classmethod
    def _normalize_day_value(cls, value: str) -> str:
        normalized = value.strip().lower()
        aliases = {
            'mon': 'monday',
            'monday': 'monday',
            'tue': 'tuesday',
            'tues': 'tuesday',
            'tuesday': 'tuesday',
            'wed': 'wednesday',
            'wednesday': 'wednesday',
            'thu': 'thursday',
            'thur': 'thursday',
            'thurs': 'thursday',
            'thursday': 'thursday',
            'fri': 'friday',
            'friday': 'friday',
            'sat': 'saturday',
            'saturday': 'saturday',
            'sun': 'sunday',
            'sunday': 'sunday',
        }
        return aliases.get(normalized, normalized)

    @staticmethod
    def _parse_time_value(value: str) -> datetime.time:
        normalized = value.strip().lower().replace('.', ':')
        if not normalized:
            raise ValueError('Empty time value')

        # Accept 12-hour and 24-hour formats, with or without space before AM/PM
        match = re.match(r'^\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*$', normalized)
        if not match:
            raise ValueError(f'Invalid time format: {value}')

        hour = int(match.group(1))
        minute = int(match.group(2) or '0')
        meridiem = match.group(3)

        if meridiem:
            if meridiem == 'pm' and hour < 12:
                hour += 12
            elif meridiem == 'am' and hour == 12:
                hour = 0
        if hour >= 24:
            raise ValueError(f'Invalid hour in time value: {value}')

        return time(hour, minute)

    @classmethod
    def _time_range_from_assignment(
        cls,
        assignment: Dict[str, str],
        fallback: Tuple[str, str],
    ) -> Tuple[str, str]:
        time_slot = assignment.get('time_slot') or ''
        if time_slot:
            normalized = time_slot.replace('.', ':').replace('to', '-').replace('–', '-').replace('—', '-')
            match = re.search(r'(\d{1,2}(?::\d{2})?)\s*-\s*(\d{1,2}(?::\d{2})?)', normalized)
            if match:
                try:
                    start_time = cls._parse_time_value(match.group(1)).strftime('%H:%M')
                    end_time = cls._parse_time_value(match.group(2)).strftime('%H:%M')
                    return start_time, end_time
                except ValueError:
                    pass
        return fallback

    @classmethod
    def _resolve_conflicts(cls, rows: List[ImportedRow]) -> Tuple[List[ResolvedRow], List[str]]:
        slot_pool = cls._build_slot_pool(rows)
        room_pool = cls._build_room_pool(rows)
        lab_room_pool = cls._build_lab_room_pool(rows)
        resolved_rows: List[ResolvedRow] = []
        conflict_logs: List[str] = []

        for row in rows:
            candidate = cls._resolved_copy(row)
            candidate_room_pool = lab_room_pool if cls._is_lab_row(candidate) else room_pool
            original_slot = cls._slot_label(candidate.start_time, candidate.end_time)
            original_day = candidate.day
            original_room = candidate.room
            conflict_types = cls._find_conflict_types(candidate, resolved_rows)

            if not conflict_types:
                resolved_rows.append(candidate)
                continue

            attempts = 0
            resolved = False

            for day, start_time, end_time, room in cls._same_day_candidates(candidate, slot_pool):
                attempts += 1
                if attempts > cls.MAX_RESOLUTION_ATTEMPTS:
                    break
                updated = cls._resolved_copy(candidate, day=day, start_time=start_time, end_time=end_time, room=room)
                if not cls._find_conflict_types(updated, resolved_rows):
                    resolved_rows.append(updated)
                    conflict_logs.append(
                        f"Row {row.row_number}: {', '.join(conflict_types)} conflict -> moved from "
                        f"{original_day.title()} {original_slot} to {day.title()} {cls._slot_label(start_time, end_time)}"
                    )
                    resolved = True
                    break

            if resolved:
                continue

            for day, start_time, end_time, room in cls._next_day_candidates(candidate, slot_pool):
                attempts += 1
                if attempts > cls.MAX_RESOLUTION_ATTEMPTS:
                    break
                updated = cls._resolved_copy(candidate, day=day, start_time=start_time, end_time=end_time, room=room)
                if not cls._find_conflict_types(updated, resolved_rows):
                    resolved_rows.append(updated)
                    conflict_logs.append(
                        f"Row {row.row_number}: {', '.join(conflict_types)} conflict -> moved from "
                        f"{original_day.title()} {original_slot} to {day.title()} {cls._slot_label(start_time, end_time)}"
                    )
                    resolved = True
                    break

            if resolved:
                continue

            if conflict_types == ['room']:
                for alternate_room in candidate_room_pool:
                    attempts += 1
                    if attempts > cls.MAX_RESOLUTION_ATTEMPTS:
                        break
                    if alternate_room == candidate.room:
                        continue
                    updated = cls._resolved_copy(candidate, room=alternate_room)
                    if not cls._find_conflict_types(updated, resolved_rows):
                        resolved_rows.append(updated)
                        conflict_logs.append(
                            f"Row {row.row_number}: Room conflict -> changed room from {original_room} to {alternate_room}"
                        )
                        resolved = True
                        break

            if resolved:
                continue

            fallback = cls._global_fallback(candidate, resolved_rows, slot_pool, candidate_room_pool)
            if fallback is None:
                fallback = cls._overflow_fallback(candidate, candidate_room_pool, slot_pool)

            resolved_rows.append(fallback)
            fix_parts = []
            if fallback.day != original_day or cls._slot_label(fallback.start_time, fallback.end_time) != original_slot:
                fix_parts.append(
                    f"moved from {original_day.title()} {original_slot} to "
                    f"{fallback.day.title()} {cls._slot_label(fallback.start_time, fallback.end_time)}"
                )
            if fallback.room != original_room:
                fix_parts.append(f"changed room from {original_room} to {fallback.room}")
            if not fix_parts:
                fix_parts.append('placed in fallback slot')
            conflict_logs.append(
                f"Row {row.row_number}: {', '.join(conflict_types)} conflict -> {'; '.join(fix_parts)}"
            )

        return resolved_rows, conflict_logs

    @classmethod
    def _build_slot_pool(cls, rows: List[ImportedRow]) -> List[Tuple[datetime.time, datetime.time]]:
        slot_keys = {
            (
                datetime.strptime(start, '%H:%M').time(),
                datetime.strptime(end, '%H:%M').time(),
            )
            for start, end in cls.DEFAULT_SLOT_DEFINITIONS + [cls.LAB_SLOT_DEFINITION]
        }
        for row in rows:
            if cls._is_allowed_slot(row):
                slot_keys.add((row.start_time, row.end_time))
        return sorted(slot_keys, key=lambda item: (item[0], item[1]))

    @classmethod
    def _build_room_pool(cls, rows: List[ImportedRow]) -> List[str]:
        room_names = [
            row.room.strip()
            for row in rows
            if row.room.strip() and not cls._is_lab_row(row)
        ]
        unique = list(dict.fromkeys(room_names))
        return cls._with_default_rooms(unique)

    @classmethod
    def _build_lab_room_pool(cls, rows: List[ImportedRow]) -> List[str]:
        room_names = [
            row.room.strip()
            for row in rows
            if row.room.strip() and cls._is_lab_row(row)
        ]
        unique = list(dict.fromkeys(room_names))
        return list(dict.fromkeys(unique + cls.DEFAULT_LAB_ROOMS))

    @classmethod
    def _is_lab_row(cls, row: ImportedRow | ResolvedRow) -> bool:
        if getattr(row, 'requires_lab', False):
            return True
        return cls._subject_requires_lab(
            getattr(row, 'subject', ''),
            getattr(row, 'room_type', ''),
            getattr(row, 'department', ''),
            '',
            getattr(row, 'subject_type', ''),
            getattr(row, 'subject_code', ''),
        ) or cls._is_lab_room(row.room, row.room_type)

    @classmethod
    def _is_allowed_slot(cls, row: ImportedRow | ResolvedRow) -> bool:
        if row.day not in cls.DAY_SEQUENCE:
            return False
        slot = (row.start_time.strftime('%H:%M'), row.end_time.strftime('%H:%M'))
        if cls._is_lab_row(row):
            return slot == cls.LAB_SLOT_DEFINITION
        return slot in cls.DEFAULT_SLOT_DEFINITIONS

    @classmethod
    def _same_day_candidates(
        cls,
        row: ResolvedRow,
        slot_pool: List[Tuple[datetime.time, datetime.time]],
    ) -> List[Tuple[str, datetime.time, datetime.time, str]]:
        slots = []
        current_index = cls._find_slot_index(row.start_time, row.end_time, slot_pool)
        for index in range(current_index + 1, len(slot_pool)):
            slots.append((row.day, slot_pool[index][0], slot_pool[index][1], row.room))
        return slots

    @classmethod
    def _next_day_candidates(
        cls,
        row: ResolvedRow,
        slot_pool: List[Tuple[datetime.time, datetime.time]],
    ) -> List[Tuple[str, datetime.time, datetime.time, str]]:
        candidates = []
        current_index = cls.DAY_SEQUENCE.index(row.day) if row.day in cls.DAY_SEQUENCE else -1
        slot_index = cls._find_slot_index(row.start_time, row.end_time, slot_pool)
        next_days = cls.DAY_SEQUENCE[current_index + 1:] + cls.DAY_SEQUENCE[:current_index]
        for day in next_days:
            for index in range(slot_index, len(slot_pool)):
                candidates.append((day, slot_pool[index][0], slot_pool[index][1], row.room))
            for index in range(0, slot_index):
                candidates.append((day, slot_pool[index][0], slot_pool[index][1], row.room))
        return candidates

    @classmethod
    def _global_fallback(
        cls,
        row: ResolvedRow,
        resolved_rows: List[ResolvedRow],
        slot_pool: List[Tuple[datetime.time, datetime.time]],
        room_pool: List[str],
    ) -> ResolvedRow | None:
        for day in cls.DAY_SEQUENCE:
            for start_time, end_time in slot_pool:
                for room in room_pool:
                    candidate = cls._resolved_copy(row, day=day, start_time=start_time, end_time=end_time, room=room)
                    if not cls._find_conflict_types(candidate, resolved_rows):
                        return candidate
        return None

    @classmethod
    def _overflow_fallback(
        cls,
        row: ResolvedRow,
        room_pool: List[str],
        slot_pool: List[Tuple[datetime.time, datetime.time]],
    ) -> ResolvedRow:
        allowed_slots = [
            (
                datetime.strptime(start, '%H:%M').time(),
                datetime.strptime(end, '%H:%M').time(),
            )
            for start, end in ([cls.LAB_SLOT_DEFINITION] if cls._is_lab_row(row) else cls.DEFAULT_SLOT_DEFINITIONS)
        ]
        next_start, next_end = allowed_slots[0]
        overflow_room = room_pool[-1] if room_pool else row.room
        return cls._resolved_copy(row, day=cls.DAY_SEQUENCE[0], start_time=next_start, end_time=next_end, room=overflow_room)

    @classmethod
    def _find_conflict_types(cls, candidate: ResolvedRow, resolved_rows: List[ResolvedRow]) -> List[str]:
        conflict_types = set()
        if not cls._is_allowed_slot(candidate):
            conflict_types.add('policy')
        for existing in resolved_rows:
            same_day = existing.day == candidate.day
            overlapping = cls._times_overlap(existing.start_time, existing.end_time, candidate.start_time, candidate.end_time)
            if not same_day or not overlapping:
                continue
            lab_batch_involved = cls._is_lab_row(existing) or cls._is_lab_row(candidate)
            if cls._section_key(existing) == cls._section_key(candidate) and not lab_batch_involved:
                conflict_types.add('section')
                if existing.subject.lower() == candidate.subject.lower():
                    conflict_types.add('subject')
            if existing.teacher.lower() == candidate.teacher.lower():
                conflict_types.add('teacher')
            if existing.room.lower() == candidate.room.lower():
                conflict_types.add('room')
        return sorted(conflict_types)

    @staticmethod
    def _duration_slots(start_time, end_time) -> int:
        minutes = int(
            (
                datetime.combine(date.today(), end_time)
                - datetime.combine(date.today(), start_time)
            ).total_seconds() / 60
        )
        return max(1, minutes // 60)

    @classmethod
    def _section_key(cls, row: ResolvedRow) -> str:
        return f"{row.department.lower()}::{row.semester_number}::{row.section.lower()}"

    @classmethod
    def _find_slot_index(
        cls,
        start_time: datetime.time,
        end_time: datetime.time,
        slot_pool: List[Tuple[datetime.time, datetime.time]],
    ) -> int:
        for index, (slot_start, slot_end) in enumerate(slot_pool):
            if slot_start == start_time and slot_end == end_time:
                return index
        return 0

    @classmethod
    def _resolved_copy(
        cls,
        row: ImportedRow | ResolvedRow,
        *,
        day: str | None = None,
        start_time=None,
        end_time=None,
        room: str | None = None,
    ) -> ResolvedRow:
        return ResolvedRow(
            row_number=row.row_number,
            department=row.department,
            semester_label=row.semester_label,
            semester_number=row.semester_number,
            section=row.section,
            teacher=row.teacher,
            subject=row.subject,
            subject_code=getattr(row, 'subject_code', ''),
            batch=getattr(row, 'batch', ''),
            room=room if room is not None else row.room,
            day=day if day is not None else row.day,
            start_time=start_time if start_time is not None else row.start_time,
            end_time=end_time if end_time is not None else row.end_time,
            room_type=getattr(row, 'room_type', ''),
            subject_type=getattr(row, 'subject_type', ''),
            teacher_email=getattr(row, 'teacher_email', ''),
            requires_lab=getattr(row, 'requires_lab', False),
        )

    @classmethod
    def _slot_label(cls, start_time: datetime.time, end_time: datetime.time) -> str:
        return f"{start_time.strftime('%H:%M')}-{end_time.strftime('%H:%M')}"

    @classmethod
    def _resolved_rows_to_csv(cls, rows: List[ResolvedRow]) -> str:
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=cls.REQUIRED_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                'department': row.department,
                'semester': row.semester_label,
                'section': row.section,
                'teacher': row.teacher,
                'subject': row.subject,
                'room': row.room,
                'day': row.day.title(),
                'start_time': row.start_time.strftime('%H:%M'),
                'end_time': row.end_time.strftime('%H:%M'),
            })
        return buffer.getvalue()

    @staticmethod
    def _times_overlap(start_a, end_a, start_b, end_b) -> bool:
        return max(start_a, start_b) < min(end_a, end_b)

    @staticmethod
    def _slugify(value: str) -> str:
        cleaned = re.sub(r'[^a-zA-Z0-9]+', '_', value.strip().lower()).strip('_')
        return cleaned or 'item'

    @classmethod
    def _load_timeslot_cache(cls, institution_id: str) -> List[Tuple[datetime.time, datetime.time]]:
        slots = TimeSlot.query.filter_by(institution_id=institution_id).all()
        return [(slot.start_time, slot.end_time) for slot in slots]

    @classmethod
    def _reset_csv_generated_data(cls, institution_id: str) -> None:
        for timetable in Timetable.query.filter_by(institution_id=institution_id).all():
            db.session.delete(timetable)
        db.session.flush()

        for room in Room.query.filter_by(institution_id=institution_id).all():
            db.session.delete(room)
        db.session.flush()

        for time_slot in TimeSlot.query.filter_by(institution_id=institution_id).all():
            db.session.delete(time_slot)
        db.session.flush()

        for semester in Semester.query.filter_by(institution_id=institution_id).all():
            db.session.delete(semester)
        db.session.flush()

        for department in Department.query.filter_by(institution_id=institution_id).all():
            db.session.delete(department)
        db.session.flush()

    @classmethod
    def _get_or_create_department(cls, institution_id: str, name: str) -> Department:
        code = cls._slugify(name).upper()[:12]
        department = Department.query.filter_by(institution_id=institution_id, code=code).first()
        if department:
            return department

        department = Department(
            id=str(uuid.uuid4()),
            institution_id=institution_id,
            name=name.strip(),
            code=code,
        )
        db.session.add(department)
        db.session.flush()
        return department

    @classmethod
    def _get_or_create_semester(cls, institution_id: str, label: str, number: int) -> Semester:
        semester = Semester.query.filter_by(institution_id=institution_id, semester_number=number).first()
        if semester:
            return semester

        start_date = date(date.today().year, 1 if number <= 6 else 7, 1)
        semester = Semester(
            id=str(uuid.uuid4()),
            institution_id=institution_id,
            name=label.strip() or f'Semester {number}',
            semester_number=number,
            start_date=start_date,
            end_date=start_date + timedelta(days=120),
            is_active=True,
        )
        db.session.add(semester)
        db.session.flush()
        return semester

    @classmethod
    def _get_or_create_section(cls, semester_id: str, name: str) -> Section:
        section = Section.query.filter_by(semester_id=semester_id, name=name.strip()).first()
        if section:
            return section

        section = Section(
            id=str(uuid.uuid4()),
            semester_id=semester_id,
            name=name.strip(),
            student_count=60,
        )
        db.session.add(section)
        db.session.flush()
        return section

    @classmethod
    def _get_or_create_teacher(
        cls,
        institution_id: str,
        teacher_name: str,
        department_id: str,
        teacher_email: str = '',
    ) -> Tuple[User, Teacher]:
        email = cls._normalize_email(teacher_email)
        if email and not cls._is_valid_email(email):
            raise CSVImportError(f'Invalid email for teacher {teacher_name}: {teacher_email}')

        existing_user = None
        if email:
            existing_user = User.query.filter(
                User.institution_id == institution_id,
                db.func.lower(User.email) == email,
            ).first()
        if not existing_user:
            existing_user = cls._find_teacher_user(institution_id, teacher_name)
        if existing_user:
            teacher = Teacher.query.filter_by(user_id=existing_user.id).first()
            if teacher and teacher.department_id != department_id:
                teacher.department_id = department_id
            if teacher:
                return existing_user, teacher

        if not email:
            email = cls._generate_placeholder_email(teacher_name, institution_id)

        user = User.query.filter(
            User.institution_id == institution_id,
            db.func.lower(User.email) == email,
        ).first()
        if not user:
            parts = teacher_name.strip().split()
            user = User(
                id=str(uuid.uuid4()),
                institution_id=institution_id,
                email=email,
                password_hash=generate_password_hash(
                    current_app.config.get('DEFAULT_BULK_USER_PASSWORD', 'Default@123')
                ),
                first_name=parts[0] if parts else 'Teacher',
                last_name=' '.join(parts[1:]) if len(parts) > 1 else '',
                role='teacher',
                is_active=True,
                must_change_password=True,
            )
            db.session.add(user)
            db.session.flush()
        teacher = Teacher.query.filter_by(user_id=user.id).first()
        if teacher:
            if teacher.department_id != department_id:
                teacher.department_id = department_id
            return user, teacher

        teacher = Teacher(
            id=str(uuid.uuid4()),
            user_id=user.id,
            department_id=department_id,
            employee_id=f'EMP-{cls._slugify(teacher_name).upper()[:20]}',
            max_hours_per_day=8,
            max_hours_per_week=40,
        )
        db.session.add(teacher)
        db.session.flush()
        return user, teacher

    @classmethod
    def _find_teacher_user(cls, institution_id: str, teacher_name: str) -> User | None:
        parts = teacher_name.strip().split()
        first_name = parts[0] if parts else 'Teacher'
        last_name = ' '.join(parts[1:]) if len(parts) > 1 else ''
        return User.query.filter_by(
            institution_id=institution_id,
            first_name=first_name,
            last_name=last_name,
            role='teacher',
        ).first()

    @staticmethod
    def _normalize_email(email: str) -> str:
        return (email or '').strip().lower()

    @staticmethod
    def _is_valid_email(email: str) -> bool:
        return bool(re.fullmatch(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email or ''))

    @classmethod
    def _generate_placeholder_email(cls, teacher_name: str, institution_id: str) -> str:
        safe_name = cls._slugify(teacher_name).replace('-', '.')
        return f'{safe_name}.{institution_id[:8]}@noemail.local'

    @classmethod
    def _get_or_create_subject(
        cls,
        department_id: str,
        subject_name: str,
        hours_per_week: int | None = None,
        *,
        subject_code: str = '',
        requires_lab: bool = False,
    ) -> Subject:
        normalized_name = (subject_name or '').strip()
        normalized_code = (subject_code or '').strip()
        if normalized_name:
            subject = Subject.query.filter_by(department_id=department_id, name=normalized_name).first()
            if not subject and normalized_code:
                subject = Subject.query.filter_by(department_id=department_id, code=normalized_code.upper()).first()
        else:
            subject = None

        if subject:
            if normalized_code and subject.code != normalized_code.upper():
                subject.code = normalized_code.upper()
            if requires_lab and not subject.requires_lab:
                subject.requires_lab = True
            if normalized_name and subject.name != normalized_name:
                subject.name = normalized_name
            if hours_per_week and subject.hours_per_week != hours_per_week:
                subject.hours_per_week = hours_per_week
                subject.credits = max(subject.credits or 0, min(hours_per_week, 6))
            return subject

        base_code = (normalized_code or cls._slugify(normalized_name)).upper()[:10]
        code = base_code
        index = 1
        while Subject.query.filter_by(department_id=department_id, code=code).first():
            index += 1
            code = f'{base_code[:8]}{index}'

        subject = Subject(
            id=str(uuid.uuid4()),
            department_id=department_id,
            name=normalized_name,
            code=code,
            credits=min(hours_per_week or 3, 6),
            hours_per_week=hours_per_week or 3,
            requires_lab=requires_lab or cls._subject_requires_lab(normalized_name),
        )
        db.session.add(subject)
        db.session.flush()
        return subject

    @classmethod
    def _get_or_create_room(cls, institution_id: str, room_number: str, room_type_hint: str = '') -> Room:
        normalized_room = room_number.strip()
        is_lab = cls._is_lab_room(normalized_room, room_type_hint)
        room_type = 'lab' if is_lab else 'lecture'

        existing = Room.query.filter_by(
            institution_id=institution_id,
            room_number=normalized_room,
            room_type=room_type,
        ).first()
        if existing:
            if is_lab and existing.room_type != 'lab':
                existing.room_type = 'lab'
                existing.has_computers = True
            return existing

        # Same room number can legitimately exist in multiple room types (e.g. L1-10 lecture + L1-10 lab).
        # Never collapse these into one row; preserve the underlying room identity and type.
        room = Room(
            id=str(uuid.uuid4()),
            institution_id=institution_id,
            name=f"{normalized_room} ({room_type.title()})" if normalized_room and room_type != 'lecture' else normalized_room,
            room_number=normalized_room,
            capacity=60,
            room_type=room_type,
            building='Auto Imported',
            floor=0,
            has_projector=True,
            has_whiteboard=True,
            has_computers=is_lab,
        )
        db.session.add(room)
        db.session.flush()
        return room

    @staticmethod
    def _is_lab_room(room_name: str, room_type_hint: str = '') -> bool:
        return 'lab' in room_name.lower() or 'lab' in (room_type_hint or '').lower()

    @classmethod
    def _get_or_create_time_slot(
        cls,
        institution_id: str,
        start_time,
        end_time,
        timeslot_cache: List[Tuple[datetime.time, datetime.time]],
        row_number: int,
    ) -> TimeSlot:
        existing = TimeSlot.query.filter_by(
            institution_id=institution_id,
            start_time=start_time,
            end_time=end_time,
        ).first()
        if existing:
            return existing

        duration_minutes = int(
            (datetime.combine(date.today(), end_time) - datetime.combine(date.today(), start_time)).total_seconds() / 60
        )
        slot_order = TimeSlot.query.filter_by(institution_id=institution_id).count() + 1
        slot = TimeSlot(
            id=str(uuid.uuid4()),
            institution_id=institution_id,
            start_time=start_time,
            end_time=end_time,
            duration_minutes=duration_minutes,
            slot_order=slot_order,
            is_active=True,
        )
        db.session.add(slot)
        db.session.flush()
        timeslot_cache.append((start_time, end_time))
        return slot
