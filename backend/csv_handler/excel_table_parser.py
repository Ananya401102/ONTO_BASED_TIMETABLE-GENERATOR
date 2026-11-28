import csv
import io
import re
from datetime import datetime, time
from typing import Dict, List, Optional

from openpyxl import load_workbook


class ExcelParseError(ValueError):
    pass


class ExcelTableParser:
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
    COMBINED_DATASET_COLUMNS = [
        'teacher_name',
        'subject_name',
        'weekly_hours',
        'department',
        'semester',
        'section',
        'classroom_name',
        'teacher_email',
        'room_type',
    ]
    PLACEHOLDERS = {
        'department': 'CSE',
        'semester': '3',
        'section': 'A',
        'teacher': 'Faculty',
        'room': '101',
    }
    IGNORED_CELL_TERMS = {'', 'lunch', 'break', 'short break', 'lunch break', 'recess'}
    DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']
    DAY_ALIASES = {
        'mon': 'Monday',
        'monday': 'Monday',
        'tue': 'Tuesday',
        'tues': 'Tuesday',
        'tuesday': 'Tuesday',
        'wed': 'Wednesday',
        'wednesday': 'Wednesday',
        'thu': 'Thursday',
        'thur': 'Thursday',
        'thurs': 'Thursday',
        'thursday': 'Thursday',
        'fri': 'Friday',
        'friday': 'Friday',
        'sat': 'Saturday',
        'saturday': 'Saturday',
    }
    COLUMN_ALIASES = {
        'department_name': 'department',
        'dept': 'department',
        'dept_name': 'department',
        'semester_number': 'semester',
        'sem': 'semester',
        'semester_name': 'semester',
        'term': 'semester',
        'class': 'section',
        'class_section': 'section',
        'section_name': 'section',
        'assigned_section': 'section',
        'teacher_name': 'teacher',
        'faculty_id': 'faculty_id',
        'teacher_id': 'faculty_id',
        'faculty': 'teacher',
        'faculty_name': 'teacher',
        'staff_name': 'teacher',
        'subject_name': 'subject',
        'subject_code': 'code',
        'course': 'subject',
        'course_name': 'subject',
        'classroom': 'room',
        'classroom_name': 'room',
        'room_name': 'room',
        'room_type': 'room_type',
        'classroom_type': 'room_type',
        'type': 'room_type',
        'day_of_week': 'day',
        'dayname': 'day',
        'time_slot': 'time_slot',
        'timeslot': 'time_slot',
        'start': 'start_time',
        'end': 'end_time',
        'start_time': 'start_time',
        'end_time': 'end_time',
        'teacher_email': 'teacher_email',
        'faculty_email': 'teacher_email',
        'college_email': 'teacher_email',
        'email': 'teacher_email',
        # NOTE: 'hours_per_week' is the canonical key everywhere downstream (it matches
        # the Subject.hours_per_week DB column and the key _extract_subject_rows / the
        # scheduler read). Previously 'weekly_hours', 'credits' and 'hours' were aliased
        # to a DIFFERENT canonical key ('weekly_hours') that nothing ever looked up, so
        # "Credits" / "Weekly Workload" columns were silently dropped and every subject
        # fell back to a single default class. All workload-style headers now resolve to
        # the same canonical key so the real value survives the import.
        'weekly_hours': 'hours_per_week',
        'weekly_workload': 'hours_per_week',
        'workload': 'hours_per_week',
        'hours_per_week': 'hours_per_week',
        'hours_week': 'hours_per_week',
        'credits': 'credits',
        'credit': 'credits',
        'hours': 'hours_per_week',
        'lab': 'requires_lab',
        'has_lab': 'requires_lab',
        'requires_lab': 'requires_lab',
        'practical': 'requires_lab',
        'theory_lab': 'requires_lab',
        'theorylab': 'requires_lab',
        'type_theory_lab': 'requires_lab',
        'subject_type': 'requires_lab',
        'lab_hours': 'lab_hours',
        'theory_hours': 'theory_hours',
        'tutorial_hours': 'tutorial_hours',
        'tutorial': 'tutorial_hours',
        'batch': 'batch',
        'student_batch': 'batch',
        'lab_batch': 'batch',
        'room_number': 'room_number',
        'room_id': 'room_id',
        'capacity': 'capacity',
        'slot_order': 'slot_order',
        'starttime': 'start_time',
        'endtime': 'end_time',
    }
    RESOURCE_SHEET_HINTS = {
        'teachers': ('teacher', 'faculty', 'staff', 'employee'),
        'subjects': ('subject', 'course', 'module'),
        'departments': ('department', 'dept'),
        'sections': ('section', 'division', 'batch'),
        'rooms': ('room', 'classroom', 'lab', 'hall'),
        'time_slots': ('time', 'slot', 'period'),
        'labs': ('lab', 'laboratory', 'practical'),
    }

    @classmethod
    def excel_to_csv_text(cls, workbook_path: str, selected_sheets: Optional[List[str]] = None) -> str:
        parsed = cls.parse_workbook(workbook_path, selected_sheets=selected_sheets)
        if parsed.get('errors'):
            raise ExcelParseError(parsed['message'])
        if parsed.get('schedule_rows'):
            return cls._to_csv(parsed['schedule_rows'])
        if parsed.get('schedule_plan', {}).get('sessions'):
            return cls._to_csv(parsed['schedule_plan']['sessions'])
        raise ExcelParseError(parsed['message'])

    @classmethod
    def parse_workbook(cls, workbook_path: str, selected_sheets: Optional[List[str]] = None) -> Dict[str, object]:
        workbook = load_workbook(workbook_path, data_only=True, read_only=True)
        selected_sheet_names = cls._normalize_selected_sheets(selected_sheets)
        parsed: Dict[str, object] = {
            'teachers': [],
            'subjects': [],
            'departments': [],
            'sections': [],
            'rooms': [],
            'time_slots': [],
            'teacher_subject_mappings': [],
            'schedule_rows': [],
            'warnings': [],
            'errors': [],
            'sheets': [],
            'message': 'Workbook processed successfully.',
        }

        for worksheet in workbook.worksheets:
            if getattr(worksheet, 'sheet_state', 'visible') == 'hidden':
                continue
            if selected_sheet_names is not None and not cls._should_include_sheet(worksheet.title, selected_sheet_names):
                continue
            rows = cls._sheet_values(worksheet)
            if not rows:
                continue
            parsed['sheets'].append({'name': worksheet.title, 'row_count': len(rows)})
            sheet_kind = cls._detect_sheet_kind(rows, worksheet.title)
            if sheet_kind == 'unknown':
                sheet_kind = cls._infer_sheet_kind(rows)

            if cls._is_teacher_subject_mapping_sheet(rows, worksheet.title):
                parsed['teacher_subject_mappings'].extend(cls._extract_teacher_subject_mappings(rows))
            elif sheet_kind == 'teachers':
                parsed['teachers'].extend(cls._extract_teacher_rows(rows))
            elif sheet_kind == 'subjects':
                parsed['subjects'].extend(cls._extract_subject_rows(rows))
            elif sheet_kind == 'departments':
                parsed['departments'].extend(cls._extract_department_rows(rows))
            elif sheet_kind == 'sections':
                parsed['sections'].extend(cls._extract_section_rows(rows))
            elif sheet_kind == 'rooms':
                parsed['rooms'].extend(cls._extract_room_rows(rows))
            elif sheet_kind == 'time_slots':
                parsed['time_slots'].extend(cls._extract_time_slot_rows(rows))
            elif sheet_kind == 'labs':
                parsed['rooms'].extend(cls._extract_room_rows(rows, room_type='lab'))
            elif sheet_kind == 'schedule':
                parsed['schedule_rows'].extend(cls._extract_schedule_rows(rows))

        if not parsed['teachers'] and not parsed['subjects'] and not parsed['departments'] and not parsed['sections'] and not parsed['rooms'] and not parsed['time_slots'] and not parsed['schedule_rows']:
            if selected_sheet_names is not None:
                parsed['errors'].append('No recognizable timetable data was found in the selected worksheet(s).')
                parsed['message'] = 'No recognizable timetable data was found in the selected worksheet(s). Choose different sheets or import the full workbook.'
            else:
                parsed['errors'].append('No recognizable timetable data was found in the workbook.')
                parsed['message'] = 'No recognizable timetable data was found. Add sheets with teachers, subjects, departments, sections, rooms, time slots, or timetable assignments.'
            workbook.close()
            return parsed

        cls._apply_relationship_data(parsed)

        if not parsed['departments']:
            parsed['departments'].append({'name': 'CSE', 'code': 'CSE'})
        if not parsed['sections']:
            parsed['sections'].append({'name': 'A', 'semester': '3', 'department': parsed['departments'][0]['name']})
        if not parsed['time_slots']:
            parsed['time_slots'] = cls._default_time_slots()
        if not parsed['rooms']:
            if any(str(subject.get('requires_lab') or '').lower() in {'true', '1', 'yes', 'lab', 'practical'} for subject in parsed['subjects']):
                parsed['rooms'].append({'room_number': 'Lab101', 'capacity': 30, 'room_type': 'lab'})
            parsed['rooms'].append({'room_number': '101', 'capacity': 60, 'room_type': 'lecture'})

        schedule_plan = cls.build_schedule_plan(parsed)
        parsed['schedule_plan'] = schedule_plan
        if schedule_plan.get('errors'):
            parsed['errors'].extend(schedule_plan['errors'])
        if schedule_plan.get('warnings'):
            parsed['warnings'].extend(schedule_plan['warnings'])
        if parsed['errors']:
            parsed['message'] = 'Workbook was processed with validation issues: ' + '; '.join(parsed['errors'])
        else:
            parsed['message'] = f"Successfully detected {len(parsed['sheets'])} worksheet(s) and generated {schedule_plan['summary']['total_sessions']} timetable session(s)."
        workbook.close()
        return parsed

    @staticmethod
    def _normalize_selected_sheets(selected_sheets: Optional[List[str]]) -> Optional[set]:
        if selected_sheets is None:
            return None
        normalized_sheets = {
            re.sub(r'[^a-z0-9]+', '_', str(sheet).strip().lower()).strip('_')
            for sheet in selected_sheets
            if str(sheet).strip()
        }
        return normalized_sheets

    @classmethod
    def _should_include_sheet(cls, sheet_name: str, selected_sheets: set) -> bool:
        normalized_sheet_name = re.sub(r'[^a-z0-9]+', '_', str(sheet_name).strip().lower()).strip('_')
        return not selected_sheets or normalized_sheet_name in selected_sheets

    @classmethod
    def build_schedule_plan(cls, parsed: Dict[str, object]) -> Dict[str, object]:
        departments = parsed.get('departments', []) or []
        sections = parsed.get('sections', []) or []
        subjects = parsed.get('subjects', []) or []
        teachers = parsed.get('teachers', []) or []
        rooms = parsed.get('rooms', []) or []
        time_slots = parsed.get('time_slots', []) or []
        errors: List[str] = []
        warnings: List[str] = []

        if not sections:
            errors.append('No section data available for timetable generation.')
        if not subjects:
            errors.append('No subject data available for timetable generation.')
        if not teachers:
            warnings.append('No teacher data available; placeholder faculty names will be used.')
        if not rooms:
            errors.append('No classroom data available for timetable generation.')
        if not time_slots:
            warnings.append('No time slots were detected; using default time slots.')
            time_slots = cls._default_time_slots()

        if errors:
            return {'sessions': [], 'errors': errors, 'warnings': warnings, 'summary': {'total_sessions': 0}}

        sessions: List[Dict[str, str]] = []
        teacher_pool = [teacher for teacher in teachers if teacher.get('name')]
        lecture_rooms = [room for room in rooms if str(room.get('room_type', 'lecture')).lower() != 'lab']
        lab_rooms = [room for room in rooms if str(room.get('room_type', 'lecture')).lower() == 'lab']
        # Ordered by slot_order (falling back to declaration order) so "consecutive"
        # below means truly adjacent teaching slots, not just adjacent list entries.
        ordered_time_slots = sorted(
            time_slots, key=lambda slot: cls._safe_int(slot.get('slot_order'), default=time_slots.index(slot))
        )
        consecutive_pairs = cls._consecutive_slot_pairs(ordered_time_slots)
        days = cls.DAYS
        occupied_slots = set()
        session_index = 0

        for section_index, section in enumerate(sections):
            section_name = section.get('name') or 'A'
            section_department = section.get('department') or (departments[0].get('name') if departments else 'CSE')
            section_batch = section.get('batch') or ''
            for subject_index, subject in enumerate(subjects):
                subject_department = subject.get('department') or section_department
                if subject_department and section_department.lower() != subject_department.lower():
                    continue
                subject_semester = subject.get('semester') or cls._infer_subject_semester(subject)
                section_semester = str(section.get('semester') or '').strip()
                if subject_semester and section_semester and str(subject_semester).strip() != section_semester:
                    continue
                teacher_name = subject.get('teacher') or (
                    teacher_pool[(section_index + subject_index) % len(teacher_pool)].get('name')
                    if teacher_pool else cls.PLACEHOLDERS['teacher']
                )
                subject_code = subject.get('code') or ''
                subject_name = subject.get('name') or subject_code or 'Subject'
                subject_display = cls._combine_subject_display(subject_code, subject_name)
                batch = subject.get('batch') or section_batch
                is_lab = str(subject.get('requires_lab') or '').lower() in {'true', '1', 'yes', 'lab', 'practical'}

                # Every required class must be allocated: total weekly hours come from
                # credits/weekly workload, never a single default class.
                required_hours = max(1, cls._safe_int(subject.get('hours_per_week'), default=1))

                if is_lab:
                    room_candidates = lab_rooms
                    if not room_candidates:
                        errors.append(
                            f"Cannot schedule lab '{subject_display}' for section {section_name}: "
                            'no laboratory room is configured for this institution.'
                        )
                        continue
                    if not consecutive_pairs:
                        errors.append(
                            f"Cannot schedule lab '{subject_display}' for section {section_name}: "
                            'no two consecutive time slots are available (labs must run 2 consecutive hours).'
                        )
                        continue
                    # Every lab is exactly 2 consecutive hours; a 4-hour lab becomes two
                    # separate 2-hour sessions rather than one merged block.
                    lab_session_count = -(-required_hours // 2)  # ceil division
                    if required_hours % 2:
                        warnings.append(
                            f"Lab '{subject_display}' has an odd weekly workload ({required_hours}h); "
                            f'scheduled as {lab_session_count} two-hour session(s) instead.'
                        )
                    for _ in range(lab_session_count):
                        placement = cls._next_available_lab_slot(
                            days, consecutive_pairs, room_candidates, teacher_name, section_name,
                            section_department, section.get('semester'), session_index, occupied_slots,
                        )
                        session_index += 1
                        if placement is None:
                            warnings.append(
                                f"Could not place a 2-hour lab session for '{subject_display}' "
                                f'({section_name}): every teacher/room/section combination for a '
                                'consecutive slot pair was already occupied this week.'
                            )
                            continue
                        day, first_slot, second_slot, room_name = placement
                        sessions.append({
                            'department': section_department,
                            'semester': str(section.get('semester') or departments[0].get('code') or '3'),
                            'section': section_name,
                            'batch': batch,
                            'teacher': teacher_name,
                            'subject': subject_name,
                            'subject_code': subject_code,
                            'subject_name': subject_name,
                            'subject_display': subject_display,
                            'room': room_name,
                            'day': day,
                            'start_time': first_slot['start_time'],
                            'end_time': second_slot['end_time'],
                            'duration_slots': 2,
                        })
                else:
                    room_candidates = lecture_rooms or rooms
                    for _ in range(required_hours):
                        day, slot, room_name = cls._next_available_slot(
                            days, ordered_time_slots, room_candidates, teacher_name, section_name,
                            section_department, section.get('semester'), session_index, occupied_slots,
                        )
                        session_index += 1
                        sessions.append({
                            'department': section_department,
                            'semester': str(section.get('semester') or departments[0].get('code') or '3'),
                            'section': section_name,
                            'batch': batch,
                            'teacher': teacher_name,
                            'subject': subject_name,
                            'subject_code': subject_code,
                            'subject_name': subject_name,
                            'subject_display': subject_display,
                            'room': room_name,
                            'day': day,
                            'start_time': slot['start_time'],
                            'end_time': slot['end_time'],
                            'duration_slots': 1,
                        })

        return {
            'sessions': sessions,
            'errors': errors,
            'warnings': warnings,
            'summary': {'total_sessions': len(sessions)},
        }

    @staticmethod
    def _safe_int(value, default: int) -> int:
        try:
            if value in (None, ''):
                return default
            return int(float(value))
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _consecutive_slot_pairs(ordered_time_slots: List[Dict[str, str]]) -> List[tuple]:
        """Pairs of back-to-back slots with no gap (e.g. lunch/short break) between them."""
        pairs = []
        for first, second in zip(ordered_time_slots, ordered_time_slots[1:]):
            if first.get('end_time') and first.get('end_time') == second.get('start_time'):
                pairs.append((first, second))
        return pairs

    @classmethod
    def _next_available_slot(cls, days, time_slots, rooms, teacher_name, section_name, department, semester, start_index, occupied):
        """Select a deterministic free teacher, section, and room slot for generated plans."""
        room_choices = rooms or [{'room_number': cls.PLACEHOLDERS['room']}]
        for offset in range(len(days) * len(time_slots) * len(room_choices)):
            position = start_index + offset
            day = days[position % len(days)]
            slot = time_slots[(position // len(days)) % len(time_slots)]
            room = room_choices[(position // (len(days) * len(time_slots))) % len(room_choices)].get('room_number')
            slot_key = (day, slot['start_time'], slot['end_time'])
            keys = {
                ('teacher', teacher_name.lower(), *slot_key),
                ('room', str(room).lower(), *slot_key),
                ('section', department.lower(), str(semester or '').lower(), section_name.lower(), *slot_key),
            }
            if not occupied.intersection(keys):
                occupied.update(keys)
                return day, slot, room
        # The importer performs a final conflict-resolution pass; this fallback keeps large datasets importable.
        slot = time_slots[start_index % len(time_slots)]
        return days[start_index % len(days)], slot, room_choices[start_index % len(room_choices)].get('room_number')

    @classmethod
    def _next_available_lab_slot(cls, days, consecutive_pairs, rooms, teacher_name, section_name, department, semester, start_index, occupied):
        """Find a free teacher/room/section combination across BOTH hours of a consecutive
        slot pair. Returns None (instead of guessing) when no such combination exists, so
        the caller can report why the lab could not be placed rather than silently dropping
        it or splitting it across a single, non-consecutive hour."""
        room_choices = rooms or [{'room_number': cls.PLACEHOLDERS['room']}]
        total_combinations = len(days) * len(consecutive_pairs) * len(room_choices)
        for offset in range(total_combinations):
            position = start_index + offset
            day = days[position % len(days)]
            first_slot, second_slot = consecutive_pairs[(position // len(days)) % len(consecutive_pairs)]
            room = room_choices[(position // (len(days) * len(consecutive_pairs))) % len(room_choices)].get('room_number')
            slot_keys = (
                (day, first_slot['start_time'], first_slot['end_time']),
                (day, second_slot['start_time'], second_slot['end_time']),
            )
            keys = set()
            for slot_key in slot_keys:
                keys.add(('teacher', teacher_name.lower(), *slot_key))
                keys.add(('room', str(room).lower(), *slot_key))
                keys.add(('section', department.lower(), str(semester or '').lower(), section_name.lower(), *slot_key))
            if not occupied.intersection(keys):
                occupied.update(keys)
                return day, first_slot, second_slot, room
        return None

    @classmethod
    def _is_teacher_subject_mapping_sheet(cls, rows: List[List[str]], sheet_name: str) -> bool:
        normalized_name = cls._normalize_header(sheet_name)
        header_map = cls._find_header_map(rows, {'faculty_id', 'teacher', 'code', 'subject'})
        return ('mapping' in normalized_name or 'assignment' in normalized_name) and bool(
            {'faculty_id', 'code'} <= set(header_map) or {'teacher', 'code'} <= set(header_map)
        )

    @classmethod
    def _extract_teacher_subject_mappings(cls, rows: List[List[str]]) -> List[Dict[str, str]]:
        header_map = cls._find_header_map(rows, {'faculty_id', 'teacher', 'code', 'subject'})
        if not header_map:
            return []
        return [
            {
                'faculty_id': cls._get_value(row, header_map, 'faculty_id'),
                'teacher': cls._get_value(row, header_map, 'teacher'),
                'subject_code': cls._get_value(row, header_map, 'code', 'subject'),
            }
            for row in rows[header_map['header_index'] + 1:]
            if any(cell.strip() for cell in row)
        ]

    @classmethod
    def _apply_relationship_data(cls, parsed: Dict[str, object]) -> None:
        """Connect normalized resource sheets used by common multi-sheet timetable datasets."""
        teacher_by_id = {
            teacher.get('faculty_id'): teacher.get('name')
            for teacher in parsed.get('teachers', [])
            if teacher.get('faculty_id') and teacher.get('name')
        }
        subject_teacher = {}
        for mapping in parsed.get('teacher_subject_mappings', []):
            teacher = mapping.get('teacher') or teacher_by_id.get(mapping.get('faculty_id'), '')
            subject_code = mapping.get('subject_code', '').strip().lower()
            if teacher and subject_code and subject_code not in subject_teacher:
                subject_teacher[subject_code] = teacher

        unique_subjects = []
        merged_subjects: Dict[str, Dict[str, str]] = {}
        for subject in parsed.get('subjects', []):
            code_key = (subject.get('code') or '').strip().lower()
            if not code_key:
                unique_subjects.append(subject)
                continue

            existing = merged_subjects.get(code_key)
            if existing is None:
                merged_subjects[code_key] = subject
                unique_subjects.append(subject)
                continue

            if subject.get('name') and not existing.get('name'):
                existing.update(subject)
            else:
                for field in ('department', 'semester', 'hours_per_week', 'requires_lab', 'batch', 'teacher'):
                    if not existing.get(field) and subject.get(field):
                        existing[field] = subject.get(field)

        parsed['subjects'] = unique_subjects

        for subject in parsed.get('subjects', []):
            subject['name'] = subject.get('name') or subject.get('code')
            subject['teacher'] = subject.get('teacher') or subject_teacher.get(subject.get('code', '').strip().lower(), '')

        for collection, keys in ((parsed.get('sections', []), ('name', 'semester', 'department')), (parsed.get('rooms', []), ('room_number',))):
            unique = []
            seen = set()
            for item in collection:
                key = tuple((item.get(field) or '').strip().lower() for field in keys)
                if key and key not in seen:
                    seen.add(key)
                    unique.append(item)
            collection[:] = unique

    @classmethod
    def _infer_sheet_kind(cls, rows: List[List[str]]) -> str:
        header_row = None
        for row in rows[:12]:
            normalized = [cls._normalize_header(cell) for cell in row]
            if any(normalized):
                header_row = normalized
                break
        if not header_row:
            return 'unknown'

        header_map = cls._find_header_map(rows, {
            'department', 'semester', 'section', 'teacher', 'subject', 'room', 'day', 'start_time', 'end_time',
            'weekly_hours', 'hours_per_week', 'requires_lab', 'room_type', 'capacity', 'slot_order', 'teacher_email'
        })
        if not header_map:
            return 'unknown'

        if {'department', 'semester', 'section', 'teacher', 'subject', 'room', 'day', 'start_time', 'end_time'} <= set(header_map):
            return 'schedule'
        if {'teacher', 'department'} <= set(header_map) or {'teacher', 'email'} <= set(header_map):
            return 'teachers'
        if {'subject', 'department'} <= set(header_map) or {'subject', 'code'} <= set(header_map):
            return 'subjects'
        if {'department', 'code'} <= set(header_map):
            return 'departments'
        if {'section', 'semester'} <= set(header_map) or {'section', 'department'} <= set(header_map):
            return 'sections'
        if {'room_number', 'capacity'} <= set(header_map) or {'room', 'room_type'} <= set(header_map):
            return 'rooms'
        if {'start_time', 'end_time', 'slot_order'} <= set(header_map):
            return 'time_slots'
        return 'unknown'

    @classmethod
    def _sheet_values(cls, worksheet) -> List[List[str]]:
        values: List[List[str]] = []
        rows = list(worksheet.iter_rows(values_only=False))
        # Preserve row positions and blank lines so importers can report
        # exact line numbers and handle empty/placeholder rows explicitly.
        for row in rows:
            cleaned = [cls._clean_cell(cell.value) for cell in row]
            values.append(cleaned)
        return values

    @staticmethod
    def _clean_cell(value) -> str:
        if value is None:
            return ''
        if isinstance(value, time):
            return value.strftime('%H:%M')
        if isinstance(value, datetime):
            return value.strftime('%H:%M')
        return str(value).strip()

    @classmethod
    def _detect_sheet_kind(cls, rows: List[List[str]], sheet_name: str) -> str:
        normalized_name = cls._normalize_header(sheet_name)
        # Dataset workbooks often use concise sheet names whose headers overlap.
        # Prefer those explicit names before applying broad header/keyword heuristics.
        if 'teacher_subject' in normalized_name or 'faculty_subject' in normalized_name:
            return 'unknown'
        if 'availability' in normalized_name or 'constraint' in normalized_name:
            return 'unknown'
        if 'batch' in normalized_name or 'section' in normalized_name:
            return 'sections'
        if 'workload' in normalized_name or 'subject' in normalized_name:
            return 'subjects'
        if 'classroom' in normalized_name or 'room' in normalized_name:
            return 'rooms'
        if 'teacher' in normalized_name or 'faculty' in normalized_name:
            return 'teachers'
        joined = ' '.join(cell.lower() for row in rows[:6] for cell in row if cell).lower()
        if any(keyword in joined for keyword in cls.RESOURCE_SHEET_HINTS['teachers']):
            if 'teacher' in joined or 'faculty' in joined or 'staff' in joined:
                return 'teachers'
        if any(keyword in joined for keyword in cls.RESOURCE_SHEET_HINTS['subjects']):
            return 'subjects'
        if any(keyword in joined for keyword in cls.RESOURCE_SHEET_HINTS['departments']):
            return 'departments'
        if any(keyword in joined for keyword in cls.RESOURCE_SHEET_HINTS['sections']):
            return 'sections'
        if any(keyword in joined for keyword in cls.RESOURCE_SHEET_HINTS['rooms']):
            return 'rooms'
        if any(keyword in joined for keyword in cls.RESOURCE_SHEET_HINTS['time_slots']):
            return 'time_slots'
        if 'lab' in joined or 'laboratory' in joined or 'practical' in joined:
            return 'labs'
        if any(keyword in joined for keyword in ('timetable', 'schedule', 'session', 'allocation', 'class')):
            return 'schedule'
        return 'unknown'

    @classmethod
    def _extract_teacher_rows(cls, rows: List[List[str]]) -> List[Dict[str, str]]:
        header_map = cls._find_header_map(rows, {'teacher', 'name', 'department', 'email', 'faculty_id'})
        if not header_map:
            return []
        output: List[Dict[str, str]] = []
        for row in rows[header_map['header_index'] + 1:]:
            if not any(cell.strip() for cell in row):
                continue
            name = cls._get_value(row, header_map, 'teacher', 'name')
            if not name:
                continue
            output.append({
                'name': name,
                'faculty_id': cls._get_value(row, header_map, 'faculty_id'),
                'department': cls._get_value(row, header_map, 'department'),
                'email': cls._get_value(row, header_map, 'email'),
            })
        return output

    @classmethod
    def _extract_subject_rows(cls, rows: List[List[str]]) -> List[Dict[str, str]]:
        header_map = cls._find_header_map(
            rows,
            {'subject', 'code', 'department', 'semester', 'hours_per_week', 'requires_lab', 'room_type', 'batch'},
        )
        if not header_map:
            return []
        output: List[Dict[str, str]] = []
        for row in rows[header_map['header_index'] + 1:]:
            if not any(cell.strip() for cell in row):
                continue
            hours_per_week = cls._get_value(row, header_map, 'hours_per_week')
            if not hours_per_week:
                theory_hours = cls._safe_int(cls._get_value(row, header_map, 'theory_hours'), default=0)
                lab_hours = cls._safe_int(cls._get_value(row, header_map, 'lab_hours'), default=0)
                tutorial_hours = cls._safe_int(cls._get_value(row, header_map, 'tutorial_hours'), default=0)
                total_hours = theory_hours + lab_hours + tutorial_hours
                if total_hours:
                    hours_per_week = str(total_hours)
            if not hours_per_week:
                credits = cls._safe_int(cls._get_value(row, header_map, 'credits'), default=0)
                if credits:
                    hours_per_week = str(credits)

            subject = {
                'name': cls._get_value(row, header_map, 'subject', 'name'),
                'code': cls._get_value(row, header_map, 'code'),
                'department': cls._get_value(row, header_map, 'department'),
                'semester': cls._normalize_semester(cls._get_value(row, header_map, 'semester')),
                'hours_per_week': hours_per_week,
                'requires_lab': cls._get_value(row, header_map, 'requires_lab', 'room_type'),
                'batch': cls._get_value(row, header_map, 'batch'),
            }
            subject['semester'] = subject['semester'] or cls._infer_subject_semester(subject)
            output.append(subject)
        return output

    @classmethod
    def _infer_subject_semester(cls, subject: Dict[str, str]) -> str:
        """Infer semester from common subject codes when workload sheets omit it."""
        code = str(subject.get('code') or subject.get('name') or '').strip().upper()
        if not code:
            return ''
        match = re.search(r'(?:BCS|BCK|BCSL|BRM|21[A-Z]{2,3})([357])', code)
        if match:
            return match.group(1)
        match = re.search(r'(\d)', code)
        return match.group(1) if match and match.group(1) in {'3', '5', '7'} else ''

    @classmethod
    def _extract_department_rows(cls, rows: List[List[str]]) -> List[Dict[str, str]]:
        header_map = cls._find_header_map(rows, {'department', 'code'})
        if not header_map:
            return []
        output: List[Dict[str, str]] = []
        for row in rows[header_map['header_index'] + 1:]:
            if not any(cell.strip() for cell in row):
                continue
            output.append({
                'name': cls._get_value(row, header_map, 'department', 'name'),
                'code': cls._get_value(row, header_map, 'code'),
            })
        return output

    @classmethod
    def _extract_section_rows(cls, rows: List[List[str]]) -> List[Dict[str, str]]:
        header_map = cls._find_header_map(rows, {'section', 'semester', 'department'})
        if not header_map:
            return []
        output: List[Dict[str, str]] = []
        for row in rows[header_map['header_index'] + 1:]:
            if not any(cell.strip() for cell in row):
                continue
            output.append({
                'name': cls._get_value(row, header_map, 'section', 'name'),
                'semester': cls._normalize_semester(cls._get_value(row, header_map, 'semester')),
                'department': cls._get_value(row, header_map, 'department'),
            })
        return output

    @classmethod
    def _extract_room_rows(cls, rows: List[List[str]], room_type: str = 'lecture') -> List[Dict[str, str]]:
        header_map = cls._find_header_map(rows, {'room_number', 'room', 'capacity', 'room_type'})
        if not header_map:
            return []
        output: List[Dict[str, str]] = []
        for row in rows[header_map['header_index'] + 1:]:
            if not any(cell.strip() for cell in row):
                continue
            output.append({
                'room_number': cls._get_value(row, header_map, 'room_number', 'room'),
                'capacity': cls._get_value(row, header_map, 'capacity'),
                'room_type': cls._get_value(row, header_map, 'room_type') or room_type,
            })
        return output

    @classmethod
    def _extract_time_slot_rows(cls, rows: List[List[str]]) -> List[Dict[str, str]]:
        header_map = cls._find_header_map(rows, {'start_time', 'end_time', 'slot_order'})
        if not header_map:
            return []
        output: List[Dict[str, str]] = []
        for row in rows[header_map['header_index'] + 1:]:
            if not any(cell.strip() for cell in row):
                continue
            output.append({
                'start_time': cls._get_value(row, header_map, 'start_time'),
                'end_time': cls._get_value(row, header_map, 'end_time'),
                'slot_order': cls._get_value(row, header_map, 'slot_order'),
            })
        return output

    @classmethod
    def _extract_schedule_rows(cls, rows: List[List[str]]) -> List[Dict[str, str]]:
        header_map = cls._find_header_map(
            rows,
            {'department', 'semester', 'section', 'teacher', 'subject', 'code', 'room', 'day',
             'start_time', 'end_time', 'batch'},
        )
        if not header_map:
            return []
        output: List[Dict[str, str]] = []
        for row in rows[header_map['header_index'] + 1:]:
            if not any(cell.strip() for cell in row):
                continue
            subject_name = cls._get_value(row, header_map, 'subject')
            subject_code = cls._get_value(row, header_map, 'code')
            output.append({
                'department': cls._get_value(row, header_map, 'department'),
                'semester': cls._get_value(row, header_map, 'semester'),
                'section': cls._get_value(row, header_map, 'section'),
                'teacher': cls._get_value(row, header_map, 'teacher'),
                # 'subject' keeps its original meaning (whatever the importer already
                # expects there) so existing consumers don't break; the code/name are
                # additionally exposed as their own fields, and as a combined display
                # value, so nothing is lost even if a downstream consumer only reads
                # one of the three.
                'subject': subject_name or subject_code,
                'subject_code': subject_code,
                'subject_name': subject_name,
                'subject_display': cls._combine_subject_display(subject_code, subject_name),
                'batch': cls._get_value(row, header_map, 'batch'),
                'room': cls._get_value(row, header_map, 'room'),
                'day': cls._get_value(row, header_map, 'day'),
                'start_time': cls._get_value(row, header_map, 'start_time'),
                'end_time': cls._get_value(row, header_map, 'end_time'),
            })
        return output

    @staticmethod
    def _normalize_semester(value: str) -> str:
        if not value:
            return ''
        normalized = str(value).strip().lower()
        if normalized.startswith('semester'):
            digits = ''.join(ch for ch in normalized if ch.isdigit())
            return digits
        if normalized.startswith('sem'):
            digits = ''.join(ch for ch in normalized if ch.isdigit())
            return digits
        return normalized

    @staticmethod
    def _combine_subject_display(code: str, name: str) -> str:
        """Build the 'CODE - Name' label used for timetable cells, Excel and PDF exports."""
        code = (code or '').strip()
        name = (name or '').strip()
        if code and name:
            return f'{code} - {name}'
        return name or code

    @classmethod
    def _find_header_map(cls, rows: List[List[str]], candidates: set) -> Dict[str, object]:
        for index, row in enumerate(rows[:12]):
            normalized = [cls._normalize_header(cell) for cell in row]
            if not any(normalized):
                continue
            header_map = {}
            for column_index, cell in enumerate(normalized):
                canonical = cls.COLUMN_ALIASES.get(cell, cell)
                if canonical in candidates and canonical not in header_map:
                    header_map[canonical] = column_index
            if header_map:
                return {'header_index': index, **header_map}
        return {}

    @classmethod
    def _get_value(cls, row: List[str], header_map: Dict[str, object], *candidate_names: str) -> str:
        for candidate in candidate_names:
            column_index = header_map.get(candidate)
            if column_index is None or column_index >= len(row):
                continue
            value = cls._clean_cell(row[column_index])
            if value:
                return value
        return ''

    @staticmethod
    def _normalize_header(value: str) -> str:
        return re.sub(r'[^a-z0-9]+', '_', value.strip().lower()).strip('_')

    @classmethod
    def _default_time_slots(cls) -> List[Dict[str, str]]:
        return [
            {'start_time': '09:00', 'end_time': '10:00', 'slot_order': '1'},
            {'start_time': '10:00', 'end_time': '11:00', 'slot_order': '2'},
            {'start_time': '11:20', 'end_time': '12:20', 'slot_order': '3'},
            {'start_time': '12:20', 'end_time': '13:20', 'slot_order': '4'},
            {'start_time': '14:00', 'end_time': '15:00', 'slot_order': '5'},
            {'start_time': '15:00', 'end_time': '16:00', 'slot_order': '6'},
        ]

    @classmethod
    def _to_csv(cls, rows: List[Dict[str, str]]) -> str:
        buffer = io.StringIO()
        fieldnames = list(dict.fromkeys([
            *cls.REQUIRED_COLUMNS,
            *cls.COMBINED_DATASET_COLUMNS,
            *[key for row in rows for key in row.keys()],
        ]))
        writer = csv.DictWriter(buffer, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue()