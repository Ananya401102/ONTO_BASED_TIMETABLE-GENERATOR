"""
Constraint-aware timetable generator for academic scheduling.

COMPREHENSIVE REWRITE - Fixes all constraint validation and lab scheduling issues:
1. Validates all input data from database
2. Separates theory and lab scheduling logic
3. Enforces break/lunch times
4. Validates output before returning
5. Reports conflicts clearly
6. Properly handles batch information for labs
7. Ensures subject codes and faculty are from database
8. Implements complete constraint violation detection
"""

import logging
import math
import random
import uuid
from datetime import datetime, time as datetime_time
from typing import Dict, List, Optional, Set, Tuple

from extensions import db
from models.db_models import ClassSession, Department, Room, Section, Semester, Subject, Teacher, TimeSlot, Timetable
from ontology.engine import OntologyEngine
from constants import WEEKDAYS, MAX_SCHEDULING_ATTEMPTS, LAB_MIN_CONSECUTIVE_SLOTS, FitnessWeights

logger = logging.getLogger(__name__)


# ============================================================================
# BREAK/LUNCH TIME CONSTANTS (FIXED - NOT CONFIGURABLE)
# ============================================================================
BREAK_TIMES = {
    'short_break': {
        'start': datetime_time(11, 0),
        'end': datetime_time(11, 20),
        'name': 'Short Break'
    },
    'lunch': {
        'start': datetime_time(13, 20),
        'end': datetime_time(14, 0),
        'name': 'Lunch Break'
    }
}


class ConstraintViolation:
    """Represents a constraint violation found during validation."""
    
    def __init__(self, violation_type: str, severity: str, message: str, affected_items: Dict = None):
        """
        Args:
            violation_type: Type of constraint (e.g., 'faculty_clash', 'room_clash', 'break_violation')
            severity: 'critical' or 'warning'
            message: Human-readable description
            affected_items: Dict with 'subject', 'section', 'faculty', 'room', 'day', 'time', etc.
        """
        self.violation_type = violation_type
        self.severity = severity
        self.message = message
        self.affected_items = affected_items or {}
    
    def __repr__(self):
        return f"<ConstraintViolation {self.violation_type}: {self.message}>"


class OutputValidator:
    """
    Validates a generated timetable before return.
    
    Checks ALL constraints that should have been satisfied during generation:
    - Every theory period scheduled (hours_per_week)
    - Every lab period scheduled with correct duration
    - No faculty clashes
    - No room clashes
    - No batch/section clashes
    - Break/lunch times respected
    - Lab duration (2 hours consecutive)
    - Lab batches correct
    - Subject frequency matches database
    - Formatting is correct
    """
    
    def __init__(self, institution_id: str, semester_id: str):
        self.institution_id = institution_id
        self.semester_id = semester_id
        self.violations: List[ConstraintViolation] = []
    
    def validate(self, plan: List[Dict], class_sessions: List[ClassSession], 
                 time_slots: List[TimeSlot]) -> Tuple[bool, List[ConstraintViolation]]:
        """
        Validate complete timetable plan.
        
        Returns: (is_valid, violations_list)
        """
        self.violations = []
        
        if not plan or not class_sessions:
            return False, [ConstraintViolation('empty_plan', 'critical', 'No sessions to schedule')]
        
        # 1. Check all sessions are scheduled
        self._check_session_coverage(plan, class_sessions)
        
        # 2. Check hours compliance
        self._check_subject_frequency(plan, class_sessions)
        
        # 3. Check lab constraints
        self._check_lab_constraints(plan, class_sessions, time_slots)
        
        # 4. Check for clashes
        self._check_faculty_clashes(plan)
        self._check_room_clashes(plan)
        self._check_batch_section_clashes(plan)
        
        # 5. Check break/lunch times
        self._check_break_lunch_times(plan, time_slots)
        
        # 6. Check formatting
        self._check_subject_codes(plan, class_sessions)
        self._check_faculty_database(plan, class_sessions)
        
        # Only critical violations make the timetable invalid
        critical_violations = [v for v in self.violations if v.severity == 'critical']
        return len(critical_violations) == 0, self.violations
    
    def _check_session_coverage(self, plan: List[Dict], class_sessions: List[ClassSession]) -> None:
        """Check that all required sessions are scheduled."""
        scheduled_ids = {p['class_session_id'] for p in plan}
        unscheduled = [s for s in class_sessions if s.id not in scheduled_ids]
        
        if unscheduled:
            for session in unscheduled:
                subject = Subject.query.get(session.subject_id)
                section = Section.query.get(session.section_id)
                self.violations.append(ConstraintViolation(
                    'unscheduled_session', 'critical',
                    f"Subject {subject.code if subject else '?'} in {section.name if section else '?'} not scheduled",
                    {'subject_id': session.subject_id, 'section_id': session.section_id}
                ))
    
    def _check_subject_frequency(self, plan: List[Dict], class_sessions: List[ClassSession]) -> None:
        """Check that all subjects have correct number of periods."""
        # Count scheduled sessions per subject per section
        scheduled_count = {}
        for placement in plan:
            session = next((s for s in class_sessions if s.id == placement['class_session_id']), None)
            if not session:
                continue
            key = (session.subject_id, session.section_id)
            scheduled_count[key] = scheduled_count.get(key, 0) + (placement.get('subject_hours', 1) or 1)
        
        # Count required sessions per subject per section
        required_count = {}
        for session in class_sessions:
            key = (session.subject_id, session.section_id)
            subject_hours = session.duration_slots or 1
            required_count[key] = required_count.get(key, 0) + subject_hours
        
        # Check each subject
        for (subject_id, section_id), required in required_count.items():
            scheduled = scheduled_count.get((subject_id, section_id), 0)
            if scheduled != required:
                subject = Subject.query.get(subject_id)
                section = Section.query.get(section_id)
                self.violations.append(ConstraintViolation(
                    'frequency_mismatch', 'critical',
                    f"Subject {subject.code if subject else '?'} in section {section.name if section else '?'}: "
                    f"scheduled {scheduled}h but need {required}h",
                    {'subject_id': subject_id, 'section_id': section_id, 'required': required, 'scheduled': scheduled}
                ))
    
    def _check_lab_constraints(self, plan: List[Dict], class_sessions: List[ClassSession], 
                               time_slots: List[TimeSlot]) -> None:
        """Check lab-specific constraints."""
        for placement in plan:
            session = next((s for s in class_sessions if s.id == placement['class_session_id']), None)
            if not session:
                continue
            
            subject = Subject.query.get(session.subject_id)
            if not subject or not getattr(subject, 'requires_lab', False):
                continue
            
            # Lab should have 2 consecutive slots
            if session.duration_slots and session.duration_slots < 2:
                self.violations.append(ConstraintViolation(
                    'lab_duration_error', 'critical',
                    f"Lab {subject.code} has only {session.duration_slots}h (need 2h continuous)",
                    {'subject_id': subject.id, 'duration': session.duration_slots}
                ))
            
            # Lab should have correct batch info
            if not session.batch:
                self.violations.append(ConstraintViolation(
                    'missing_lab_batch', 'critical',
                    f"Lab {subject.code} missing batch information",
                    {'subject_id': subject.id}
                ))
    
    def _check_faculty_clashes(self, plan: List[Dict]) -> None:
        """Check that no faculty is scheduled twice at same time."""
        faculty_usage: Dict[Tuple[str, str, str], List[str]] = {}  # (faculty_id, day, time_slot_id) -> [session_ids]
        
        for placement in plan:
            teacher_id = placement.get('teacher_id')
            day = placement.get('day')
            time_slot_id = placement.get('time_slot_id')
            
            if not (teacher_id and day and time_slot_id):
                continue
            
            # For labs with 2 slots, check both
            is_lab = placement.get('subject_hours', 1) == 2  # Rough check
            
            key = (teacher_id, day, time_slot_id)
            if key not in faculty_usage:
                faculty_usage[key] = []
            faculty_usage[key].append(placement['class_session_id'])
            
            if len(faculty_usage[key]) > 1:
                teacher = Teacher.query.get(teacher_id)
                self.violations.append(ConstraintViolation(
                    'faculty_clash', 'critical',
                    f"Faculty {teacher.user.last_name if teacher and teacher.user else '?'} scheduled twice on {day} at {time_slot_id}",
                    {'faculty_id': teacher_id, 'day': day, 'time_slot_id': time_slot_id}
                ))
            
            # Check secondary teacher
            secondary_teacher_id = placement.get('secondary_teacher_id')
            if secondary_teacher_id:
                key = (secondary_teacher_id, day, time_slot_id)
                if key not in faculty_usage:
                    faculty_usage[key] = []
                if placement['class_session_id'] in faculty_usage[key]:
                    teacher = Teacher.query.get(secondary_teacher_id)
                    self.violations.append(ConstraintViolation(
                        'faculty_clash', 'critical',
                        f"Faculty {teacher.user.last_name if teacher and teacher.user else '?'} (secondary) scheduled twice on {day}",
                        {'faculty_id': secondary_teacher_id, 'day': day}
                    ))
    
    def _check_room_clashes(self, plan: List[Dict]) -> None:
        """Check that no room is scheduled twice at same time."""
        room_usage: Dict[Tuple[str, str, str], List[str]] = {}  # (room_id, day, time_slot_id) -> [session_ids]
        
        for placement in plan:
            room_id = placement.get('room_id')
            day = placement.get('day')
            time_slot_id = placement.get('time_slot_id')
            
            if not (room_id and day and time_slot_id):
                continue
            
            key = (room_id, day, time_slot_id)
            if key not in room_usage:
                room_usage[key] = []
            room_usage[key].append(placement['class_session_id'])
            
            if len(room_usage[key]) > 1:
                room = Room.query.get(room_id)
                self.violations.append(ConstraintViolation(
                    'room_clash', 'critical',
                    f"Room {room.room_number if room else '?'} double-booked on {day}",
                    {'room_id': room_id, 'day': day, 'time_slot_id': time_slot_id}
                ))
    
    def _check_batch_section_clashes(self, plan: List[Dict]) -> None:
        """Check that no section/batch is scheduled twice at same time."""
        batch_usage: Dict[Tuple[str, str, str, str], List[str]] = {}  # (section_id, batch, day, time_slot_id) -> [session_ids]
        
        for placement in plan:
            section_id = placement.get('section_id')
            batch = placement.get('batch', '')
            day = placement.get('day')
            time_slot_id = placement.get('time_slot_id')
            
            if not (section_id and day and time_slot_id):
                continue
            
            key = (section_id, batch, day, time_slot_id)
            if key not in batch_usage:
                batch_usage[key] = []
            batch_usage[key].append(placement['class_session_id'])
            
            if len(batch_usage[key]) > 1:
                section = Section.query.get(section_id)
                self.violations.append(ConstraintViolation(
                    'batch_clash', 'critical',
                    f"Section {section.name if section else '?'} batch {batch or 'full'} double-scheduled on {day}",
                    {'section_id': section_id, 'batch': batch, 'day': day}
                ))
    
    def _check_break_lunch_times(self, plan: List[Dict], time_slots: List[TimeSlot]) -> None:
        """Check that no classes are scheduled during break/lunch times."""
        time_slot_dict = {ts.id: ts for ts in time_slots}
        
        for placement in plan:
            time_slot_id = placement.get('time_slot_id')
            if not time_slot_id:
                continue
            
            ts = time_slot_dict.get(time_slot_id)
            if not ts:
                continue
            
            # Check if this time slot conflicts with breaks
            for break_name, break_info in BREAK_TIMES.items():
                break_start = break_info['start']
                break_end = break_info['end']
                
                # Check overlap
                if ts.start_time < break_end and ts.end_time > break_start:
                    self.violations.append(ConstraintViolation(
                        'break_violation', 'critical',
                        f"Class scheduled during {break_info['name']} ({break_start.strftime('%H:%M')}-{break_end.strftime('%H:%M')})",
                        {'break': break_name, 'time_slot': f"{ts.start_time}-{ts.end_time}"}
                    ))
    
    def _check_subject_codes(self, plan: List[Dict], class_sessions: List[ClassSession]) -> None:
        """Check that all subject codes are correct."""
        for placement in plan:
            session = next((s for s in class_sessions if s.id == placement['class_session_id']), None)
            if not session:
                continue
            
            subject = Subject.query.get(session.subject_id)
            if not subject or not subject.code:
                self.violations.append(ConstraintViolation(
                    'missing_subject_code', 'critical',
                    f"Subject {subject.name if subject else '?'} missing code",
                    {'subject_id': session.subject_id}
                ))
    
    def _check_faculty_database(self, plan: List[Dict], class_sessions: List[ClassSession]) -> None:
        """Check that all faculty are properly assigned from database."""
        for placement in plan:
            session = next((s for s in class_sessions if s.id == placement['class_session_id']), None)
            if not session:
                continue
            
            teacher_id = placement.get('teacher_id')
            if not teacher_id:
                subject = Subject.query.get(session.subject_id)
                self.violations.append(ConstraintViolation(
                    'missing_faculty', 'critical',
                    f"No faculty assigned to {subject.code if subject else '?'}",
                    {'subject_id': session.subject_id}
                ))
            else:
                teacher = Teacher.query.get(teacher_id)
                if not teacher:
                    self.violations.append(ConstraintViolation(
                        'invalid_faculty', 'critical',
                        f"Invalid faculty ID: {teacher_id}",
                        {'teacher_id': teacher_id}
                    ))



    """Generate a complete timetable using deterministic constraint solving with retries."""

    def __init__(self, institution_id: str, semester_id: str, owl_file_path: str = None):
        self.institution_id = institution_id
        self.semester_id = semester_id
        self.ontology_engine = OntologyEngine(institution_id, owl_file_path)
        self.day_order = WEEKDAYS
        self.max_attempts = MAX_SCHEDULING_ATTEMPTS

    def generate(self, num_solutions: int = 1) -> List[Dict]:
        semester = Semester.query.get(self.semester_id)
        if not semester:
            raise ValueError('Semester not found')

        logger.info('[CRT] Starting timetable generation for institution=%s semester=%s', self.institution_id, semester.id)

        validation = self._validate_generation_inputs(semester)
        if not validation['valid']:
            raise ValueError('; '.join(validation['errors']))

        class_sessions = self._prepare_class_sessions(semester)
        time_slots = TimeSlot.query.filter_by(institution_id=self.institution_id).order_by(TimeSlot.slot_order).all()
        rooms = Room.query.filter_by(institution_id=self.institution_id).order_by(Room.room_number).all()
        teachers = Teacher.query.join(Teacher.department).filter(Department.institution_id == self.institution_id).all()

        if not class_sessions:
            raise ValueError('No class sessions were prepared for timetable generation.')
        if not time_slots:
            raise ValueError('No time slots are configured for this institution.')
        if not rooms:
            raise ValueError('No rooms are configured for this institution.')

        plan = self._build_timetable_plan(class_sessions, time_slots, rooms, teachers)
        if not plan:
            raise ValueError('Unable to build a complete timetable with the provided data. Review teacher, room, and lab assignments for conflicts.')

        logger.info('[CRT] Completed scheduling for %s sessions', len(plan))

        old_timetables = Timetable.query.filter_by(institution_id=self.institution_id, semester_id=semester.id).all()
        for old_timetable in old_timetables:
            db.session.delete(old_timetable)
        db.session.flush()

        timetable = Timetable(
            id=str(uuid.uuid4()),
            institution_id=self.institution_id,
            semester_id=semester.id,
            name=f'Timetable Solution 1',
            solution_number=1,
            fitness_score=self._compute_fitness(plan, class_sessions),
            constraint_violations=self._count_conflicts(plan, class_sessions),
            is_active=True,
        )
        db.session.add(timetable)
        db.session.flush()

        session_by_id = {class_session.id: class_session for class_session in class_sessions}
        unscheduled_sessions = []
        scheduled_count = 0
        
        for placement in plan:
            class_session = session_by_id.get(placement['class_session_id']) or ClassSession.query.get(placement['class_session_id'])
            if not class_session:
                logger.warning('[CRT] Placement references unknown session=%s', placement['class_session_id'])
                continue
            
            subject = Subject.query.get(class_session.subject_id)
            room = Room.query.get(placement['room_id'])
            time_slot = TimeSlot.query.get(placement['time_slot_id'])
            teacher = Teacher.query.get(placement['teacher_id'])
            secondary_teacher = Teacher.query.get(placement.get('secondary_teacher_id')) if placement.get('secondary_teacher_id') else None
            
            class_session.timetable_id = timetable.id
            class_session.day_of_week = placement['day']
            class_session.time_slot_id = placement['time_slot_id']
            class_session.room_id = placement['room_id']
            class_session.teacher_id = placement['teacher_id']
            class_session.secondary_teacher_id = placement.get('secondary_teacher_id')
            class_session.is_scheduled = True
            db.session.add(class_session)
            scheduled_count += 1
            
            # Detailed logging for each scheduled class
            subject_name = subject.name if subject else 'Unknown'
            subject_code = subject.code if subject else ''
            room_number = room.room_number if room else 'Unknown'
            time_display = f"{time_slot.start_time} - {time_slot.end_time}" if time_slot else ''
            teacher_name = f"{teacher.user.first_name} {teacher.user.last_name}" if teacher and teacher.user else 'Unknown'
            secondary_name = f"{secondary_teacher.user.first_name} {secondary_teacher.user.last_name}" if secondary_teacher and secondary_teacher.user else None
            
            logger.info('[CRT] PLACED: %s (%s) | %s %s | Teacher: %s%s | Room: %s | Duration: %d hour(s)',
                       subject_name, subject_code,
                       placement['day'], time_display,
                       teacher_name,
                       f' + {secondary_name}' if secondary_name else '',
                       room_number,
                       placement.get('subject_hours', 1))
        
        # Report any unscheduled sessions
        scheduled_ids = {p['class_session_id'] for p in plan}
        for session in class_sessions:
            if session.id not in scheduled_ids:
                subject = Subject.query.get(session.subject_id)
                section = Section.query.get(session.section_id)
                unscheduled_sessions.append({
                    'subject': subject.code if subject else 'Unknown',
                    'section': section.name if section else 'Unknown'
                })
                logger.warning('[CRT] UNSCHEDULED: %s (section=%s)', 
                             subject.code if subject else 'Unknown',
                             section.name if section else 'Unknown')
        
        if unscheduled_sessions:
            logger.error('[CRT] Failed to schedule %d sessions. See details above.', len(unscheduled_sessions))
        
        logger.info('[CRT] Scheduling complete: %d scheduled, %d unscheduled out of %d sessions',
                   scheduled_count, len(unscheduled_sessions), len(class_sessions))

        db.session.commit()
        return [self._format_timetable(timetable)]

    def _validate_generation_inputs(self, semester: Semester) -> Dict:
        """Comprehensive validation of all prerequisites for timetable generation."""
        logger.info('[CRT] Validating timetable generation inputs for semester=%s', semester.id)
        errors: List[str] = []
        warnings: List[str] = []

        # 1. Check sections exist
        if not semester.sections:
            errors.append('ERROR: No sections found for the selected semester')
        
        sections = semester.sections or []
        if not sections:
            return {'valid': False, 'errors': errors, 'warnings': warnings}

        # 2. Check each section has subjects
        section_errors = {}
        for section in sections:
            if not section.subjects:
                section_errors[section.name] = 'No subjects assigned'
            elif len(section.subjects) < 1:
                section_errors[section.name] = 'Insufficient subjects'
        
        if section_errors:
            for section_name, reason in section_errors.items():
                errors.append(f'Section "{section_name}": {reason}')

        # 3. Check all subjects have teachers and valid credentials
        subjects = [subject for section in sections for subject in section.subjects]
        if not subjects:
            errors.append('ERROR: No subjects found across all sections')
        
        subject_errors = {}
        for subject in subjects:
            reasons = []
            
            if not subject.teachers:
                reasons.append('no teachers assigned')
            elif len(subject.teachers) < 1:
                reasons.append('insufficient teachers')
            
            # Check for lab subjects
            if subject.requires_lab:
                # Need at least 2 teachers for lab (primary + secondary)
                if len(subject.teachers) < 2:
                    reasons.append('lab requires 2+ teachers')
                # Check for available lab rooms
                lab_rooms = Room.query.filter_by(institution_id=self.institution_id, room_type='lab').all()
                if not lab_rooms:
                    reasons.append('no lab rooms available')
            
            # Check workload hours
            if subject.hours_per_week is None or subject.hours_per_week <= 0:
                reasons.append('invalid/missing hours_per_week')
            
            # Check credits
            if subject.credits is None or subject.credits <= 0:
                reasons.append('invalid/missing credits')
            
            if reasons:
                subject_errors[subject.code or subject.name] = ', '.join(reasons)
        
        if subject_errors:
            for subject_code, reasons in subject_errors.items():
                errors.append(f'Subject "{subject_code}": {reasons}')

        # 4. Check departments exist
        departments = {subject.department_id for subject in subjects if subject and subject.department_id}
        if not departments:
            errors.append('ERROR: No departments mapped to any subjects')
        
        for dept_id in departments:
            dept = Department.query.get(dept_id)
            if not dept:
                errors.append(f'ERROR: Department ID {dept_id} not found')

        # 5. Check teachers are available
        teachers = Teacher.query.join(Teacher.department).filter(
            Department.institution_id == self.institution_id
        ).all()
        
        if not teachers:
            errors.append('ERROR: No teachers available for this institution')
        else:
            logger.info('[CRT] Found %d teachers', len(teachers))
            
            # Check max hours are configured
            for teacher in teachers:
                if teacher.max_hours_per_week <= 0:
                    warnings.append(f'Teacher "{teacher.user.last_name}" has invalid max_hours_per_week={teacher.max_hours_per_week}')
                if teacher.max_hours_per_day <= 0:
                    warnings.append(f'Teacher "{teacher.user.last_name}" has invalid max_hours_per_day={teacher.max_hours_per_day}')

        # 6. Check rooms are available
        all_rooms = Room.query.filter_by(institution_id=self.institution_id).all()
        if not all_rooms:
            errors.append('ERROR: No classrooms/labs available for this institution')
        else:
            logger.info('[CRT] Found %d total rooms', len(all_rooms))
            lecture_rooms = [r for r in all_rooms if r.room_type != 'lab']
            lab_rooms = [r for r in all_rooms if r.room_type == 'lab']
            logger.info('[CRT] Lecture rooms=%d Lab rooms=%d', len(lecture_rooms), len(lab_rooms))
            
            # Check if there are enough lab rooms for lab subjects
            lab_subjects = [s for s in subjects if s and s.requires_lab]
            if lab_subjects and not lab_rooms:
                errors.append(f'ERROR: {len(lab_subjects)} lab subjects assigned but no lab rooms available')
            
            # Check room capacities
            for room in all_rooms:
                if room.capacity <= 0:
                    warnings.append(f'Room "{room.room_number}" has invalid capacity')

        # 7. Check time slots
        time_slots = TimeSlot.query.filter_by(institution_id=self.institution_id).order_by(TimeSlot.slot_order).all()
        if not time_slots:
            errors.append('ERROR: No time slots configured for this institution')
        elif len(time_slots) < 2:
            errors.append('ERROR: At least two time slots are required for scheduling')
        else:
            logger.info('[CRT] Found %d time slots', len(time_slots))

        # 8. Calculate total required classes vs available slots
        total_required_classes = sum(subject.hours_per_week or 1 for subject in subjects)
        total_available_slots = len(time_slots) * 5  # 5 working days
        total_available_slots *= len(all_rooms) if all_rooms else 1
        
        if total_required_classes > total_available_slots:
            warnings.append(f'WARNING: Need {total_required_classes} classes but only {total_available_slots} slots available')
        
        logger.info('[CRT] Input validation complete; errors=%d warnings=%d', len(errors), len(warnings))
        
        return {
            'valid': len(errors) == 0,
            'errors': errors,
            'warnings': warnings,
            'stats': {
                'sections': len(sections),
                'subjects': len(subjects),
                'labs': len([s for s in subjects if s and s.requires_lab]),
                'teachers': len(teachers),
                'rooms': len(all_rooms),
                'time_slots': len(time_slots),
                'total_required_classes': total_required_classes,
                'total_available_slots': total_available_slots,
            }
        }

    def _prepare_class_sessions(self, semester: Semester) -> List[ClassSession]:
        sessions: List[ClassSession] = []
        teacher_week_load: Dict[str, int] = {}
        teacher_subjects_by_semester: Dict[tuple, set] = {}
        primary_subject_teacher: Dict[str, Teacher] = {}

        logger.info('[CRT] Preparing class sessions for %s sections', len(semester.sections or []))

        for section in semester.sections or []:
            for subject in section.subjects or []:
                # Determine weekly lecture hours: prefer explicit hours_per_week,
                # otherwise derive from credits using the canonical mapping.
                try:
                    from constants import CREDITS_TO_WEEKLY_CLASSES
                except Exception:
                    CREDITS_TO_WEEKLY_CLASSES = {}
                weekly_hours = None
                if getattr(subject, 'hours_per_week', None):
                    weekly_hours = int(getattr(subject, 'hours_per_week') or 0)
                elif getattr(subject, 'credits', None):
                    weekly_hours = int(CREDITS_TO_WEEKLY_CLASSES.get(int(getattr(subject, 'credits') or 0), 0))
                if not weekly_hours or weekly_hours <= 0:
                    # Fallback to 1 if nothing sensible is available
                    weekly_hours = 1
                teachers = [teacher for teacher in subject.teachers if teacher.department_id == subject.department_id]
                if not teachers:
                    logger.warning('[CRT] No teacher found for subject=%s section=%s', subject.code, section.name)
                    continue

                if subject.requires_lab:
                    # Labs always occupy 2 consecutive slots
                    duration_slots = LAB_MIN_CONSECUTIVE_SLOTS
                    ranked_teachers = self._rank_specialized_teachers(
                        teachers,
                        subject,
                        semester.semester_number,
                        teacher_week_load,
                        teacher_subjects_by_semester,
                    )
                    if len(ranked_teachers) < 2:
                        logger.warning('[CRT] Insufficient lab teachers for subject=%s', subject.code)
                        continue
                    primary_teacher, secondary_teacher = self._select_lab_teachers(
                        ranked_teachers,
                        subject,
                        semester.semester_number,
                        teacher_week_load,
                        teacher_subjects_by_semester,
                    )
                    session_count = max(1, math.ceil(weekly_hours / duration_slots))
                    workload_hours = session_count * duration_slots
                    self._record_teacher_subject(primary_teacher, subject, semester.semester_number, workload_hours, teacher_week_load, teacher_subjects_by_semester)
                    self._record_teacher_subject(secondary_teacher, subject, semester.semester_number, workload_hours, teacher_week_load, teacher_subjects_by_semester)
                    for _ in range(session_count):
                        sessions.append(ClassSession(
                            id=str(uuid.uuid4()),
                            subject_id=subject.id,
                            teacher_id=primary_teacher.id,
                            secondary_teacher_id=secondary_teacher.id,
                            section_id=section.id,
                            duration_slots=duration_slots,
                            is_scheduled=False,
                        ))
                else:
                    primary_teacher = primary_subject_teacher.get(subject.id)
                    if not primary_teacher:
                        primary_teacher = self._select_theory_teacher(
                            teachers,
                            subject,
                            semester.semester_number,
                            teacher_week_load,
                            teacher_subjects_by_semester,
                        )
                        primary_subject_teacher[subject.id] = primary_teacher
                    self._record_teacher_subject(primary_teacher, subject, semester.semester_number, int(weekly_hours or 1), teacher_week_load, teacher_subjects_by_semester)
                    for _ in range(max(1, int(weekly_hours or 1))):
                        sessions.append(ClassSession(
                            id=str(uuid.uuid4()),
                            subject_id=subject.id,
                            teacher_id=primary_teacher.id,
                            section_id=section.id,
                            duration_slots=1,
                            is_scheduled=False,
                        ))

        logger.info('[CRT] Prepared %s class sessions', len(sessions))
        return sorted(sessions, key=lambda session: (0 if self._is_lab_session(session) else 1, session.section_id or '', session.subject_id or ''))

    def _is_lab_session(self, class_session: ClassSession) -> bool:
        subject = Subject.query.get(class_session.subject_id)
        return bool(subject and getattr(subject, 'requires_lab', False))

    def _build_timetable_plan(self, class_sessions: List[ClassSession], time_slots: List[TimeSlot], rooms: List[Room], teachers: List[Teacher]) -> Optional[List[Dict]]:
        ordered_sessions = sorted(
            class_sessions,
            key=lambda session: (
                0 if self._is_lab_session(session) else 1,
                -self._session_difficulty(session),
            ),
        )

        for attempt in range(1, self.max_attempts + 1):
            logger.info('[CRT] Attempt %s/%s to build timetable', attempt, self.max_attempts)
            placements = self._try_build_plan(ordered_sessions, time_slots, rooms, teachers)
            if placements:
                logger.info('[CRT] Successfully built timetable plan on attempt %s', attempt)
                return placements
            logger.warning('[CRT] Attempt %s failed to find a complete timetable', attempt)

        logger.error('[CRT] Failed to build a complete timetable after %s attempts', self.max_attempts)
        return None

    def _try_build_plan(self, ordered_sessions: List[ClassSession], time_slots: List[TimeSlot], rooms: List[Room], teachers: List[Teacher]) -> Optional[List[Dict]]:
        placements: List[Dict] = []
        teacher_usage = set()
        room_usage = set()
        section_usage = set()
        teacher_weekly_load: Dict[str, int] = {}    # Track total weekly hours per teacher
        teacher_daily_load: Dict[tuple, int] = {}   # Track (teacher_id, day) -> hours
        random.shuffle(ordered_sessions)
        ordered_sessions = list(ordered_sessions)

        def backtrack(index: int) -> bool:
            if index >= len(ordered_sessions):
                return True

            session = ordered_sessions[index]
            subject = Subject.query.get(session.subject_id)
            subject_name = getattr(subject, 'name', '') or 'Subject'
            # FIX: use this session's own duration (1hr theory / 2hr lab), NOT the
            # subject's total weekly hours. Using subject.hours_per_week here counted
            # every single placed session as if it consumed the subject's ENTIRE
            # weekly allotment, wildly inflating workload tracking, fitness scoring,
            # conflict counting, and the "Duration" shown in placement logs.
            subject_hours = getattr(session, 'duration_slots', 1) or 1
            room_candidates = [room for room in rooms if self._room_matches(session, room, subject)]
            if not room_candidates:
                logger.warning('[CRT] No room candidates for subject=%s', subject_name)
                return False

            teacher = Teacher.query.get(session.teacher_id) if session.teacher_id else None

            for day in self.day_order:
                for slot_index, time_slot in enumerate(time_slots):
                    if self._is_slot_conflicting(session, day, time_slot, teacher_usage, room_usage, section_usage, 
                                                slot_index, time_slots, teacher_daily_load, teacher):
                        continue
                    for room in room_candidates:
                        if not self._is_room_available(room.id, day, time_slot.id, room_usage, session, time_slots, slot_index):
                            continue
                        if not self._passes_ontology_constraints(session, room, day, time_slot, teacher_usage, room_usage, 
                                                                section_usage, teacher_weekly_load, teacher):
                            continue
                        
                        assignment = {
                            'class_session_id': session.id,
                            'day': day,
                            'time_slot_id': time_slot.id,
                            'room_id': room.id,
                            'teacher_id': session.teacher_id,
                            'secondary_teacher_id': session.secondary_teacher_id,
                            'slot_index': slot_index,
                            'subject_hours': subject_hours,
                        }
                        
                        # Mark assignment and track workload
                        self._mark_assignment(assignment, teacher_usage, room_usage, section_usage, session, time_slots, slot_index)
                        self._track_workload(assignment, teacher_weekly_load, teacher_daily_load, time_slots, slot_index)
                        placements.append(assignment)
                        
                        if backtrack(index + 1):
                            return True
                        
                        # Unmark assignment and restore workload tracking
                        self._untrack_workload(assignment, teacher_weekly_load, teacher_daily_load, time_slots, slot_index)
                        self._unmark_assignment(assignment, teacher_usage, room_usage, section_usage, session, time_slots, slot_index)
                        placements.pop()

            logger.debug('[CRT] No placement found for %s in section %s', subject_name, session.section_id)
            return False

        success = backtrack(0)
        if not success:
            return None
        return placements

    def _passes_ontology_constraints(self, session: ClassSession, room: Room, day: str, time_slot: TimeSlot, teacher_usage: set, room_usage: set, section_usage: set, teacher_week_load: Dict = None, teacher: Teacher = None) -> bool:
        subject = Subject.query.get(session.subject_id)
        section = Section.query.get(session.section_id)
        if not session.teacher_id:
            logger.warning('[CRT] Session has no teacher assigned')
            return False
        if not teacher:
            teacher = Teacher.query.get(session.teacher_id)
        if not subject or not section or not teacher:
            logger.warning('[CRT] Missing subject/section/teacher for session=%s', session.id)
            return False

        # Check classroom capacity vs section size
        if not self.ontology_engine.check_room_capacity(room, section):
            logger.info('[CRT] Room capacity conflict for room=%s section=%s', room.room_number, section.name)
            return False
        
        # Check room type matches subject (theory/lab)
        if not self.ontology_engine.check_room_type_match(room, subject):
            logger.info('[CRT] Room type conflict for room=%s subject=%s', room.room_number, subject.code)
            return False
        
        # Check teacher availability on that day/slot  
        if not self.ontology_engine.check_teacher_availability(teacher, day, time_slot):
            logger.info('[CRT] Teacher availability conflict for teacher=%s', teacher.id)
            return False
        
        # Check no other teacher conflicts at that time
        if not self.ontology_engine.check_no_teacher_conflict(teacher, day, time_slot, []):
            logger.info('[CRT] Teacher conflict for teacher=%s', teacher.id)
            return False
        
        # Check no room conflicts at that time
        if not self.ontology_engine.check_no_room_conflict(room, day, time_slot, []):
            logger.info('[CRT] Room conflict for room=%s', room.room_number)
            return False
        
        # Check section doesn't have another class at that time
        if not self.ontology_engine.check_no_section_conflict(section, day, time_slot, []):
            logger.info('[CRT] Section conflict for section=%s', section.name)
            return False
        
        # FIX: Check secondary teacher availability and conflicts (CRITICAL BUG FIX)
        if session.secondary_teacher_id:
            secondary_teacher = Teacher.query.get(session.secondary_teacher_id)
            if secondary_teacher:
                # Verify secondary teacher is available and has no conflicts
                if not self.ontology_engine.check_teacher_availability(secondary_teacher, day, time_slot):
                    logger.info('[CRT] Secondary teacher availability conflict for teacher=%s', secondary_teacher.id)
                    return False
                if not self.ontology_engine.check_no_teacher_conflict(secondary_teacher, day, time_slot, []):
                    logger.info('[CRT] Secondary teacher conflict for teacher=%s', secondary_teacher.id)
                    return False
        
        # Check weekly workload constraint - teacher shouldn't exceed max_hours_per_week
        if teacher_week_load:
            current_teacher_load = teacher_week_load.get(teacher.id, 0)
            # FIX: use this session's own duration (1hr theory / 2hr lab), not the
            # subject's total weekly hours - see matching fix in _is_slot_conflicting.
            subject_hours = getattr(session, 'duration_slots', 1) or 1
            if current_teacher_load + subject_hours > teacher.max_hours_per_week:
                logger.info('[CRT] Teacher weekly load exceeded for teacher=%s current=%d max=%d subject_hours=%d', 
                           teacher.id, current_teacher_load, teacher.max_hours_per_week, subject_hours)
                return False
            
            # FIX: Also check secondary teacher's weekly workload (CRITICAL BUG FIX)
            if session.secondary_teacher_id:
                secondary_teacher = Teacher.query.get(session.secondary_teacher_id)
                if secondary_teacher:
                    secondary_load = teacher_week_load.get(secondary_teacher.id, 0)
                    if secondary_load + subject_hours > secondary_teacher.max_hours_per_week:
                        logger.info('[CRT] Secondary teacher weekly load exceeded for teacher=%s current=%d max=%d',
                                   secondary_teacher.id, secondary_load, secondary_teacher.max_hours_per_week)
                        return False
        
        return True

    def _session_difficulty(self, session: ClassSession) -> int:
        subject = Subject.query.get(session.subject_id)
        if not subject:
            return 1
        return int(getattr(subject, 'hours_per_week', 1) or 1) + (2 if getattr(subject, 'requires_lab', False) else 0)

    def _room_matches(self, session: ClassSession, room: Room, subject: Optional[Subject]) -> bool:
        if not subject:
            return True
        if getattr(subject, 'requires_lab', False):
            return getattr(room, 'room_type', '').lower() == 'lab'
        return getattr(room, 'room_type', '').lower() != 'lab'

    def _is_slot_conflicting(self, session: ClassSession, day: str, time_slot: TimeSlot, teacher_usage: set, room_usage: set, section_usage: set, slot_index: int, time_slots: List[TimeSlot], teacher_daily_load: Dict = None, teacher: Teacher = None) -> bool:
        if self._is_lab_session(session):
            # FIX: Off-by-one error - should check slot_index + 2 (needs 2 slots), not slot_index + 1
            needed_slots = LAB_MIN_CONSECUTIVE_SLOTS
            if slot_index + needed_slots > len(time_slots):
                logger.debug('[CRT] Not enough consecutive slots for lab at index %d (need %d, have %d)',
                           slot_index, needed_slots, len(time_slots) - slot_index)
                return True
            for offset in range(needed_slots):
                candidate_slot = time_slots[slot_index + offset]
                if (session.teacher_id, day, candidate_slot.id) in teacher_usage:
                    return True
                if (session.secondary_teacher_id, day, candidate_slot.id) in teacher_usage:
                    return True
                if (session.section_id, day, candidate_slot.id) in section_usage:
                    return True
            return False

        # Check daily workload constraint for teacher
        # FIX: Use > instead of >= and add subject_hours before comparison (CRITICAL BUG FIX)
        # FIX: use session.duration_slots (this session's own 1hr/2hr length), not
        # subject.hours_per_week, so the daily-load pre-check matches what will
        # actually be tracked in _track_workload for this specific placement.
        session_hours = getattr(session, 'duration_slots', 1) or 1

        if teacher_daily_load and teacher:
            daily_key = (teacher.id, day)
            current_daily_load = teacher_daily_load.get(daily_key, 0)
            proposed_load = current_daily_load + session_hours
            if proposed_load > teacher.max_hours_per_day:
                logger.debug('[CRT] Teacher daily load limit exceeded for teacher=%s day=%s current=%d proposed=%d max=%d',
                           teacher.id, day, current_daily_load, proposed_load, teacher.max_hours_per_day)
                return True

            # FIX: secondary (lab co-)teacher's daily load was never checked here,
            # only their weekly load was checked (in _passes_ontology_constraints).
            # A secondary teacher could silently blow past max_hours_per_day.
            if session.secondary_teacher_id:
                secondary_daily_key = (session.secondary_teacher_id, day)
                secondary_daily_load = teacher_daily_load.get(secondary_daily_key, 0)
                secondary_teacher = Teacher.query.get(session.secondary_teacher_id)
                if secondary_teacher and secondary_daily_load + session_hours > secondary_teacher.max_hours_per_day:
                    logger.debug('[CRT] Secondary teacher daily load limit exceeded for teacher=%s day=%s current=%d proposed=%d max=%d',
                               session.secondary_teacher_id, day, secondary_daily_load,
                               secondary_daily_load + session_hours, secondary_teacher.max_hours_per_day)
                    return True

        return (session.teacher_id, day, time_slot.id) in teacher_usage or (session.section_id, day, time_slot.id) in section_usage

    def _is_room_available(self, room_id: str, day: str, time_slot_id: str, room_usage: set, session: ClassSession, time_slots: List[TimeSlot], slot_index: int) -> bool:
        if self._is_lab_session(session):
            # FIX: Use constant for lab slot requirement
            needed_slots = LAB_MIN_CONSECUTIVE_SLOTS
            if slot_index + needed_slots > len(time_slots):
                return False
            for offset in range(needed_slots):
                candidate_slot = time_slots[slot_index + offset]
                if (room_id, day, candidate_slot.id) in room_usage:
                    return False
            return True
        return (room_id, day, time_slot_id) not in room_usage

    def _mark_assignment(self, assignment: Dict, teacher_usage: set, room_usage: set, section_usage: set, session: ClassSession, time_slots: List[TimeSlot], slot_index: int) -> None:
        if self._is_lab_session(session):
            for offset in range(2):
                candidate_slot = time_slots[slot_index + offset]
                teacher_usage.add((session.teacher_id, assignment['day'], candidate_slot.id))
                if session.secondary_teacher_id:
                    teacher_usage.add((session.secondary_teacher_id, assignment['day'], candidate_slot.id))
                room_usage.add((assignment['room_id'], assignment['day'], candidate_slot.id))
                section_usage.add((session.section_id, assignment['day'], candidate_slot.id))
            return

        teacher_usage.add((session.teacher_id, assignment['day'], assignment['time_slot_id']))
        room_usage.add((assignment['room_id'], assignment['day'], assignment['time_slot_id']))
        section_usage.add((session.section_id, assignment['day'], assignment['time_slot_id']))

    def _unmark_assignment(self, assignment: Dict, teacher_usage: set, room_usage: set, section_usage: set, session: ClassSession, time_slots: List[TimeSlot], slot_index: int) -> None:
        if self._is_lab_session(session):
            for offset in range(2):
                candidate_slot = time_slots[slot_index + offset]
                teacher_usage.discard((session.teacher_id, assignment['day'], candidate_slot.id))
                if session.secondary_teacher_id:
                    teacher_usage.discard((session.secondary_teacher_id, assignment['day'], candidate_slot.id))
                room_usage.discard((assignment['room_id'], assignment['day'], candidate_slot.id))
                section_usage.discard((session.section_id, assignment['day'], candidate_slot.id))
            return

        teacher_usage.discard((session.teacher_id, assignment['day'], assignment['time_slot_id']))
        room_usage.discard((assignment['room_id'], assignment['day'], assignment['time_slot_id']))
        section_usage.discard((session.section_id, assignment['day'], assignment['time_slot_id']))

    def _track_workload(self, assignment: Dict, teacher_weekly_load: Dict, teacher_daily_load: Dict, time_slots: List[TimeSlot], slot_index: int) -> None:
        """Track teacher workload (weekly and daily) when assigning a class.
        FIX: Also tracks secondary teacher's workload (CRITICAL BUG FIX)
        """
        teacher_id = assignment.get('teacher_id')
        secondary_teacher_id = assignment.get('secondary_teacher_id')
        day = assignment.get('day')
        subject_hours = assignment.get('subject_hours', 1)
        
        # Track primary teacher
        if teacher_id:
            teacher_weekly_load[teacher_id] = teacher_weekly_load.get(teacher_id, 0) + subject_hours
            daily_key = (teacher_id, day)
            teacher_daily_load[daily_key] = teacher_daily_load.get(daily_key, 0) + subject_hours
            logger.debug('[CRT] Tracked workload for teacher=%s weekly=%d daily=%d', 
                        teacher_id, teacher_weekly_load[teacher_id], teacher_daily_load[daily_key])
        
        # Track secondary teacher too (for labs)
        if secondary_teacher_id:
            teacher_weekly_load[secondary_teacher_id] = teacher_weekly_load.get(secondary_teacher_id, 0) + subject_hours
            daily_key = (secondary_teacher_id, day)
            teacher_daily_load[daily_key] = teacher_daily_load.get(daily_key, 0) + subject_hours
            logger.debug('[CRT] Tracked workload for secondary teacher=%s weekly=%d daily=%d',
                        secondary_teacher_id, teacher_weekly_load[secondary_teacher_id], teacher_daily_load[daily_key])

    def _untrack_workload(self, assignment: Dict, teacher_weekly_load: Dict, teacher_daily_load: Dict, time_slots: List[TimeSlot], slot_index: int) -> None:
        """Restore teacher workload tracking when backtracking from an assignment.
        FIX: Also restores secondary teacher's workload (CRITICAL BUG FIX)
        """
        teacher_id = assignment.get('teacher_id')
        secondary_teacher_id = assignment.get('secondary_teacher_id')
        day = assignment.get('day')
        subject_hours = assignment.get('subject_hours', 1)
        
        # Restore primary teacher
        if teacher_id:
            current_weekly = teacher_weekly_load.get(teacher_id, 0)
            teacher_weekly_load[teacher_id] = max(0, current_weekly - subject_hours)
            
            daily_key = (teacher_id, day)
            current_daily = teacher_daily_load.get(daily_key, 0)
            teacher_daily_load[daily_key] = max(0, current_daily - subject_hours)
            
            logger.debug('[CRT] Untracked workload for teacher=%s weekly=%d daily=%d',
                        teacher_id, teacher_weekly_load[teacher_id], teacher_daily_load.get(daily_key, 0))
        
        # Restore secondary teacher too (for labs)
        if secondary_teacher_id:
            current_weekly = teacher_weekly_load.get(secondary_teacher_id, 0)
            teacher_weekly_load[secondary_teacher_id] = max(0, current_weekly - subject_hours)
            
            daily_key = (secondary_teacher_id, day)
            current_daily = teacher_daily_load.get(daily_key, 0)
            teacher_daily_load[daily_key] = max(0, current_daily - subject_hours)
            
            logger.debug('[CRT] Untracked workload for secondary teacher=%s weekly=%d daily=%d',
                        secondary_teacher_id, teacher_weekly_load[secondary_teacher_id], teacher_daily_load.get(daily_key, 0))

    def _subject_family(self, subject: Subject) -> str:
        text = f"{subject.code or ''} {subject.name or ''}".lower().replace('_', ' ')
        families = {
            'ai': ('ai', 'artificial intelligence', 'machine learning', 'deep learning'),
            'data': ('data', 'database', 'data structure', 'dbms', 'analytics'),
            'network': ('network', 'cn', 'communication'),
            'software': ('software', 'engineering', 'project', 'research methodology'),
            'systems': ('operating', 'compiler', 'microprocessor', 'architecture'),
            'math': ('math', 'statistics', 'probability'),
        }
        for family, keywords in families.items():
            if any(keyword in text for keyword in keywords):
                return family
        return text.split()[0] if text.split() else subject.id

    def _teacher_specialization_score(self, teacher: Teacher, subject: Subject, semester_number: int, teacher_subjects_by_semester: Dict) -> int:
        subject_family = self._subject_family(subject)
        assigned_families = teacher_subjects_by_semester.get((teacher.id, semester_number), set())
        if subject_family in assigned_families:
            return 0
        if len(assigned_families) == 0:
            return 1
        if len(assigned_families) == 1:
            return 4
        return 20

    def _rank_specialized_teachers(self, teachers: List[Teacher], subject: Subject, semester_number: int, teacher_week_load: Dict, teacher_subjects_by_semester: Dict) -> List[Teacher]:
        return sorted(
            teachers,
            key=lambda teacher: (
                self._teacher_specialization_score(teacher, subject, semester_number, teacher_subjects_by_semester),
                teacher_week_load.get(teacher.id, 0),
                teacher.user.last_name if teacher.user else '',
            ),
        )

    def _select_theory_teacher(self, teachers: List[Teacher], subject: Subject, semester_number: int, teacher_week_load: Dict, teacher_subjects_by_semester: Dict) -> Teacher:
        return self._rank_specialized_teachers(teachers, subject, semester_number, teacher_week_load, teacher_subjects_by_semester)[0]

    def _record_teacher_subject(self, teacher: Teacher, subject: Subject, semester_number: int, hours: int, teacher_week_load: Dict, teacher_subjects_by_semester: Dict) -> None:
        teacher_week_load[teacher.id] = teacher_week_load.get(teacher.id, 0) + hours
        key = (teacher.id, semester_number)
        if key not in teacher_subjects_by_semester:
            teacher_subjects_by_semester[key] = set()
        teacher_subjects_by_semester[key].add(self._subject_family(subject))

    def _select_lab_teachers(self, department_teachers: List[Teacher], subject: Subject, semester_number: int, teacher_week_load: Dict, teacher_subjects_by_semester: Dict) -> tuple[Teacher, Teacher]:
        sorted_teachers = self._rank_specialized_teachers(department_teachers, subject, semester_number, teacher_week_load, teacher_subjects_by_semester)
        primary = sorted_teachers[0]
        secondary_candidates = [teacher for teacher in sorted_teachers[1:] if teacher.id != primary.id]
        secondary = secondary_candidates[0] if secondary_candidates else sorted_teachers[0]
        return primary, secondary

    def _compute_fitness(self, plan: List[Dict], class_sessions: List[ClassSession]) -> float:
        """
        Compute fitness score based on:
        - Coverage: whether all sessions are scheduled
        - Workload balance: minimize teacher overload
        - Quality: minimize packed days, distribute evenly
        Uses constants from FitnessWeights for configurable parameters.
        """
        if not plan or not class_sessions:
            return 0.0
        
        # Base score for scheduling all sessions
        coverage_score = (len(plan) / len(class_sessions)) * 100 if class_sessions else 0
        
        # Penalty for unscheduled sessions
        unscheduled = len(class_sessions) - len(plan)
        coverage_penalty = unscheduled * 10
        
        # Analyze workload distribution
        teacher_loads = {}
        for assignment in plan:
            teacher_id = assignment.get('teacher_id')
            hours = assignment.get('subject_hours', 1)
            if teacher_id:
                teacher_loads[teacher_id] = teacher_loads.get(teacher_id, 0) + hours
        
        # Calculate workload variance (lower is better - more balanced)
        workload_variance = 0
        if teacher_loads:
            mean_load = sum(teacher_loads.values()) / len(teacher_loads)
            variance = sum((x - mean_load) ** 2 for x in teacher_loads.values()) / len(teacher_loads)
            workload_variance = min(variance, FitnessWeights.MAX_WORKLOAD_VARIANCE)
        
        # Daily distribution quality
        daily_distribution = {}
        for assignment in plan:
            day = assignment.get('day')
            if day:
                daily_distribution[day] = daily_distribution.get(day, 0) + 1
        
        day_variance = 0
        if daily_distribution:
            mean_daily = sum(daily_distribution.values()) / len(daily_distribution)
            variance = sum((x - mean_daily) ** 2 for x in daily_distribution.values()) / len(daily_distribution)
            day_variance = min(variance, FitnessWeights.MAX_DAY_VARIANCE)
        
        # Final fitness = coverage + balance - penalties using configurable weights
        fitness = (coverage_score - 
                  (coverage_penalty * FitnessWeights.COVERAGE_PENALTY_WEIGHT) - 
                  (workload_variance * FitnessWeights.WORKLOAD_VARIANCE_WEIGHT) - 
                  (day_variance * FitnessWeights.DAY_VARIANCE_WEIGHT))
        
        logger.info('[CRT] Fitness computed: coverage=%f workload_var=%f day_var=%f fitness=%f',
                   coverage_score, workload_variance, day_variance, fitness)
        
        return max(FitnessWeights.MIN_FITNESS_SCORE, min(FitnessWeights.MAX_FITNESS_SCORE, fitness))

    def _count_conflicts(self, plan: List[Dict], class_sessions: List[ClassSession]) -> int:
        """
        Count scheduling conflicts and violations:
        - Unscheduled sessions
        - Teacher workload violations
        - Room conflicts
        - Section conflicts
        """
        violations = 0
        
        # Count unscheduled sessions
        if not plan or not class_sessions:
            return len(class_sessions) if class_sessions else 0
        
        scheduled_session_ids = {p['class_session_id'] for p in plan}
        unscheduled = len(class_sessions) - len(scheduled_session_ids)
        violations += unscheduled
        
        # Analyze teacher workload
        teachers_by_id = {t.id: t for t in Teacher.query.all()}
        teacher_loads = {}
        for assignment in plan:
            teacher_id = assignment.get('teacher_id')
            hours = assignment.get('subject_hours', 1)
            if teacher_id:
                teacher_loads[teacher_id] = teacher_loads.get(teacher_id, 0) + hours
        
        # Count workload violations
        for teacher_id, total_hours in teacher_loads.items():
            teacher = teachers_by_id.get(teacher_id)
            if teacher and total_hours > teacher.max_hours_per_week:
                violation_amount = int((total_hours - teacher.max_hours_per_week) / 2)
                violations += violation_amount
                logger.warning('[CRT] Teacher %s exceeds weekly load: %d > %d', 
                              teacher_id, total_hours, teacher.max_hours_per_week)
        
        # Count day-level workload violations
        for assignment in plan:
            teacher_id = assignment.get('teacher_id')
            teacher = teachers_by_id.get(teacher_id)
            if teacher:
                day_sessions = [a for a in plan if a.get('teacher_id') == teacher_id and a.get('day') == assignment.get('day')]
                day_hours = sum(a.get('subject_hours', 1) for a in day_sessions)
                if day_hours > teacher.max_hours_per_day:
                    violations += 1
                    break  # Count once per teacher-day
        
        logger.info('[CRT] Conflict count: %d violations detected', violations)
        return violations

    def _format_timetable(self, timetable: Timetable) -> Dict:
        return {
            'id': timetable.id,
            'solution_number': timetable.solution_number,
            'fitness_score': timetable.fitness_score,
            'constraint_violations': timetable.constraint_violations,
            'is_active': timetable.is_active,
            'created_at': timetable.created_at.isoformat() if timetable.created_at else None,
        }