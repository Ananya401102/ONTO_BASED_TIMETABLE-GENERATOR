"""
Laboratory Session Scheduler
Handles scheduling of laboratory sessions with strict adherence to lab-specific rules.
"""

import logging
from typing import Dict, List, Optional, Tuple
from models.db_models import ClassSession, Room, Subject, Teacher, TimeSlot

logger = logging.getLogger(__name__)


class LabSchedulingRules:
    """Encapsulates laboratory scheduling rules and validation."""
    
    # Lab scheduling constants
    LAB_CONSECUTIVE_SLOTS = 2  # Labs must occupy exactly 2 consecutive time slots
    MIN_REQUIRED_LAB_ROOMS = 1  # Minimum lab rooms required before scheduling can proceed
    
    @staticmethod
    def is_lab_class(subject: Optional[Subject]) -> bool:
        """Determine if a subject requires laboratory sessions."""
        if not subject:
            return False
        return bool(getattr(subject, 'requires_lab', False))
    
    @staticmethod
    def calculate_required_lab_sessions(subject: Subject) -> int:
        """
        Calculate how many 2-hour lab sessions are required per week.
        
        Lab workload is in hours (e.g., 2, 4, 6, 8 hours/week).
        Each lab session is 2 consecutive hours.
        
        Args:
            subject: Subject object with hours_per_week attribute
            
        Returns:
            Number of 2-hour lab sessions required per week
            
        Examples:
            2 hours/week → 1 session (2-hour lab)
            4 hours/week → 2 sessions (two 2-hour labs)
            6 hours/week → 3 sessions (three 2-hour labs)
        """
        if not subject:
            return 0
            
        lab_hours = subject.hours_per_week or 0
        
        # Validate lab hours are even (divisible by 2)
        if lab_hours % 2 != 0:
            logger.warning('[LAB] Subject %s has odd lab hours (%d), rounding down',
                          subject.code, lab_hours)
            lab_hours = (lab_hours // 2) * 2
        
        sessions_needed = lab_hours // 2
        logger.debug('[LAB] Subject %s requires %d lab sessions (%d hours/week)',
                    subject.code, sessions_needed, lab_hours)
        
        return sessions_needed
    
    @staticmethod
    def calculate_required_theory_sessions(subject: Subject) -> int:
        """
        Calculate theory sessions needed based on credits.
        
        Typically: 1 credit = 1 theory class per week
        This can be overridden by hours_per_week if higher.
        
        Args:
            subject: Subject with credits and hours_per_week
            
        Returns:
            Number of 1-hour theory sessions required per week
        """
        if not subject:
            return 0
            
        # Use credits as default, but respect hours_per_week if higher
        sessions_needed = max(
            subject.credits or 1,
            subject.hours_per_week or 1
        )
        
        logger.debug('[THEORY] Subject %s requires %d theory sessions (%d credits, %d hours/week)',
                    subject.code, sessions_needed, subject.credits, subject.hours_per_week)
        
        return sessions_needed


class LabPlacementValidator:
    """Validates whether a lab session can be placed at a specific time/room."""
    
    @staticmethod
    def validate_consecutive_slots_available(
        slot_index: int,
        time_slots: List[TimeSlot],
        day: str,
        room_id: str,
        room_usage: set,
        teacher_ids: List[str],
        teacher_usage: set,
        section_id: str,
        section_usage: set
    ) -> Tuple[bool, str]:
        """
        Validate that TWO consecutive time slots are available for a lab.
        
        Checks:
        1. Slots exist (not at end of day)
        2. Both slots are time-adjacent
        3. Room is free for both slots
        4. All teachers are free for both slots
        5. Section is free for both slots
        
        Args:
            slot_index: Starting slot index (0-based)
            time_slots: List of all time slots in order
            day: Day of week (e.g., 'Monday')
            room_id: Lab room identifier
            room_usage: Set of (room_id, day, slot_id) tuples currently in use
            teacher_ids: List of teacher IDs (primary + secondary)
            teacher_usage: Set of (teacher_id, day, slot_id) tuples in use
            section_id: Section identifier
            section_usage: Set of (section_id, day, slot_id) tuples in use
            
        Returns:
            Tuple of (is_valid: bool, reason: str)
        """
        # Check: Enough consecutive slots exist
        if slot_index + LabSchedulingRules.LAB_CONSECUTIVE_SLOTS > len(time_slots):
            return False, f"Insufficient consecutive slots: need {LabSchedulingRules.LAB_CONSECUTIVE_SLOTS}, have only {len(time_slots) - slot_index}"
        
        # Collect both slot indices
        consecutive_slots = [
            time_slots[slot_index + i]
            for i in range(LabSchedulingRules.LAB_CONSECUTIVE_SLOTS)
        ]
        
        # Check: Slots are time-adjacent (no breaks between them)
        for i, slot in enumerate(consecutive_slots[:-1]):
            next_slot = consecutive_slots[i + 1]
            
            # Verify they're consecutive in the time_slots list
            if time_slots.index(next_slot) != time_slots.index(slot) + 1:
                return False, f"Slots are not consecutive: gap found between {slot.start_time} and {next_slot.start_time}"
        
        # Check: Room available for both slots
        for slot in consecutive_slots:
            if (room_id, day, slot.id) in room_usage:
                return False, f"Room {room_id} already occupied at {slot.start_time} on {day}"
        
        # Check: All teachers available for both slots
        for teacher_id in teacher_ids:
            for slot in consecutive_slots:
                if (teacher_id, day, slot.id) in teacher_usage:
                    return False, f"Teacher {teacher_id} has conflict at {slot.start_time} on {day}"
        
        # Check: Section available for both slots
        for slot in consecutive_slots:
            if (section_id, day, slot.id) in section_usage:
                return False, f"Section {section_id} has conflict at {slot.start_time} on {day}"
        
        return True, "All slots available"
    
    @staticmethod
    def validate_lab_room_suitable(room: Optional[Room], subject: Subject) -> Tuple[bool, str]:
        """
        Validate that a room is actually a laboratory (not a classroom).
        
        Args:
            room: Room object to validate
            subject: Subject requiring lab
            
        Returns:
            Tuple of (is_valid: bool, reason: str)
        """
        if not room:
            return False, "Room not found"
        
        room_type = getattr(room, 'room_type', '').lower()
        
        if room_type != 'lab':
            return False, f"Room {room.room_number} is type '{room_type}', not a laboratory"
        
        if not getattr(room, 'is_available', True):
            return False, f"Lab room {room.room_number} is marked unavailable"
        
        return True, f"Room {room.room_number} is suitable lab"
    
    @staticmethod
    def validate_lab_capacity(room: Room, section_size: int) -> Tuple[bool, str]:
        """
        Validate that lab room capacity is sufficient for section size.
        
        Args:
            room: Lab room object
            section_size: Number of students in section
            
        Returns:
            Tuple of (is_valid: bool, reason: str)
        """
        room_capacity = getattr(room, 'capacity', 0)
        
        if room_capacity == 0:
            return False, f"Lab room {room.room_number} has no capacity defined"
        
        if section_size > room_capacity:
            return False, f"Section size ({section_size}) exceeds lab capacity ({room_capacity})"
        
        return True, f"Lab capacity {room_capacity} sufficient for {section_size} students"


class LabSessionBuilder:
    """Builds lab ClassSession objects and tracks allocation."""
    
    @staticmethod
    def create_lab_sessions(
        subject: Subject,
        section_id: str,
        primary_teacher_id: str,
        secondary_teacher_id: Optional[str]
    ) -> List[ClassSession]:
        """
        Create ClassSession objects for all required lab sessions.
        
        For a subject requiring 4 hours/week:
        - Creates 2 ClassSession objects (each 2 hours)
        - Marks duration_slots = 2
        - Marks is_scheduled = False (until successfully placed)
        
        Args:
            subject: Lab subject
            section_id: Section to schedule for
            primary_teacher_id: Primary teacher for lab
            secondary_teacher_id: Secondary teacher for lab (required for labs)
            
        Returns:
            List of ClassSession objects (unscheduled)
        """
        import uuid
        
        if not LabSchedulingRules.is_lab_class(subject):
            return []
        
        sessions_needed = LabSchedulingRules.calculate_required_lab_sessions(subject)
        sessions = []
        
        for i in range(sessions_needed):
            session = ClassSession(
                id=str(uuid.uuid4()),
                subject_id=subject.id,
                teacher_id=primary_teacher_id,
                secondary_teacher_id=secondary_teacher_id,
                section_id=section_id,
                duration_slots=LabSchedulingRules.LAB_CONSECUTIVE_SLOTS,  # Always 2
                is_scheduled=False,
                is_lab=True  # Mark as lab for tracking
            )
            sessions.append(session)
            logger.debug('[LAB] Created lab session %d/%d for subject %s',
                        i + 1, sessions_needed, subject.code)
        
        logger.info('[LAB] Created %d lab sessions for subject %s (%d hours/week)',
                   len(sessions), subject.code, subject.hours_per_week)
        
        return sessions
    
    @staticmethod
    def create_theory_sessions(
        subject: Subject,
        section_id: str,
        teacher_id: str
    ) -> List[ClassSession]:
        """
        Create ClassSession objects for all required theory sessions.
        
        Each theory session is 1 hour (1 time slot).
        For 3-credit subject: creates 3 separate ClassSession objects.
        
        Args:
            subject: Theory subject (or lab subject for theory component)
            section_id: Section to schedule for
            teacher_id: Teacher for this subject
            
        Returns:
            List of ClassSession objects (unscheduled)
        """
        import uuid
        
        sessions_needed = LabSchedulingRules.calculate_required_theory_sessions(subject)
        sessions = []
        
        for i in range(sessions_needed):
            session = ClassSession(
                id=str(uuid.uuid4()),
                subject_id=subject.id,
                teacher_id=teacher_id,
                section_id=section_id,
                duration_slots=1,  # Theory is 1 hour
                is_scheduled=False
            )
            sessions.append(session)
            logger.debug('[THEORY] Created theory session %d/%d for subject %s',
                        i + 1, sessions_needed, subject.code)
        
        logger.info('[THEORY] Created %d theory sessions for subject %s (%d credits)',
                   len(sessions), subject.code, subject.credits)
        
        return sessions


class LabScheduler:
    """Orchestrates lab scheduling with fallback strategies."""
    
    @staticmethod
    def schedule_lab_session(
        lab_session: ClassSession,
        day: str,
        slot_index: int,
        time_slots: List[TimeSlot],
        room: Room,
        room_usage: set,
        teacher_usage: set,
        section_usage: set,
        subject: Subject,
        teachers: List[Teacher]
    ) -> Tuple[bool, Optional[Dict]]:
        """
        Attempt to schedule a single lab session at a specific time and room.
        
        Returns placement dict if successful:
        {
            'class_session_id': session.id,
            'day': 'Monday',
            'time_slot_id': first_slot.id,
            'time_slot_id_end': second_slot.id,
            'room_id': room.id,
            'teacher_id': primary_teacher_id,
            'secondary_teacher_id': secondary_teacher_id,
            'slot_index': 0,
            'is_lab': True,
            'duration_slots': 2,
        }
        
        Args:
            lab_session: ClassSession to schedule
            day: Day of week
            slot_index: Starting slot index
            time_slots: All time slots
            room: Lab room to use
            room_usage: Set of booked (room, day, slot) tuples
            teacher_usage: Set of booked (teacher, day, slot) tuples
            section_usage: Set of booked (section, day, slot) tuples
            subject: Subject object
            teachers: Available teachers
            
        Returns:
            Tuple of (success: bool, placement: Optional[Dict])
        """
        # Validate room is actually a lab
        is_suitable, reason = LabPlacementValidator.validate_lab_room_suitable(room, subject)
        if not is_suitable:
            logger.debug('[LAB] Room validation failed: %s', reason)
            return False, None
        
        # Collect all teacher IDs for this lab
        teacher_ids = [lab_session.teacher_id]
        if lab_session.secondary_teacher_id:
            teacher_ids.append(lab_session.secondary_teacher_id)
        
        # Validate consecutive slots available
        is_available, reason = LabPlacementValidator.validate_consecutive_slots_available(
            slot_index, time_slots, day, room.id, room_usage,
            teacher_ids, teacher_usage, lab_session.section_id, section_usage
        )
        
        if not is_available:
            logger.debug('[LAB] Slots validation failed: %s', reason)
            return False, None
        
        # Get the actual time slot objects
        first_slot = time_slots[slot_index]
        second_slot = time_slots[slot_index + 1]
        
        # Create placement record
        placement = {
            'class_session_id': lab_session.id,
            'day': day,
            'time_slot_id': first_slot.id,
            'time_slot_id_end': second_slot.id,
            'room_id': room.id,
            'teacher_id': lab_session.teacher_id,
            'secondary_teacher_id': lab_session.secondary_teacher_id,
            'slot_index': slot_index,
            'is_lab': True,
            'duration_slots': LabSchedulingRules.LAB_CONSECUTIVE_SLOTS,
            'subject_hours': 2  # Lab always counts as 2 hours
        }
        
        logger.info('[LAB] Successfully scheduled lab %s at %s %s-%s (room: %s, teacher: %s + %s)',
                   subject.code, day, first_slot.start_time, second_slot.end_time,
                   room.room_number, lab_session.teacher_id, lab_session.secondary_teacher_id)
        
        return True, placement
    
    @staticmethod
    def find_consecutive_lab_slots(
        time_slots: List[TimeSlot],
        day: str,
        room_id: str,
        room_usage: set,
        teacher_ids: List[str],
        teacher_usage: set,
        section_id: str,
        section_usage: set
    ) -> Optional[int]:
        """
        Search for a pair of consecutive available time slots suitable for lab.
        
        Searches from morning to evening for the first available 2-slot pair.
        Strategically places lab early in the day when possible (student focus).
        
        Args:
            time_slots: All time slots for the institution
            day: Day of week
            room_id: Lab room ID
            room_usage: Set of booked (room, day, slot) tuples
            teacher_ids: List of teacher IDs that must be free
            teacher_usage: Set of booked (teacher, day, slot) tuples
            section_id: Section that must be free
            section_usage: Set of booked (section, day, slot) tuples
            
        Returns:
            Starting slot_index if found, None otherwise
        """
        # Need at least 2 slots available
        if len(time_slots) < LabSchedulingRules.LAB_CONSECUTIVE_SLOTS:
            logger.warning('[LAB] Insufficient time slots for lab: need %d, have %d',
                          LabSchedulingRules.LAB_CONSECUTIVE_SLOTS, len(time_slots))
            return None
        
        # Search for available consecutive pair
        for slot_index in range(len(time_slots) - 1):
            slot1 = time_slots[slot_index]
            slot2 = time_slots[slot_index + 1]
            
            # Check if slots are adjacent in time
            if slot2.slot_order != slot1.slot_order + 1:
                continue
            
            # Check room availability
            if ((room_id, day, slot1.id) in room_usage or
                (room_id, day, slot2.id) in room_usage):
                continue
            
            # Check all teachers available
            teachers_available = all(
                (tid, day, slot1.id) not in teacher_usage and
                (tid, day, slot2.id) not in teacher_usage
                for tid in teacher_ids
            )
            if not teachers_available:
                continue
            
            # Check section available
            if ((section_id, day, slot1.id) in section_usage or
                (section_id, day, slot2.id) in section_usage):
                continue
            
            # Found a valid consecutive pair!
            logger.debug('[LAB] Found consecutive slots at index %d: %s-%s',
                        slot_index, slot1.start_time, slot2.end_time)
            return slot_index
        
        logger.warning('[LAB] No consecutive lab slots found on %s for room %s',
                      day, room_id)
        return None
