"""
Enhanced Ontology Engine
Integrates with OWL ontology from Protégé
"""

import logging
from typing import List, Dict, Tuple, Optional
from datetime import time
from models.db_models import (
    Teacher, Room, TimeSlot, Section, Subject, 
    UnavailableSlot, RoomAvailability, ClassSession
)
from .owl_loader import OWLOntologyLoader

logger = logging.getLogger(__name__)

class OntologyEngine:
    """
    Core Ontology Engine - Connected to Protégé OWL
    
    This engine uses the OWL ontology to:
    1. Define and validate constraints
    2. Check entity relationships
    3. Enforce domain rules
    """
    
    def __init__(self, institution_id: str, owl_file_path: str = None):
        self.institution_id = institution_id
        
        # ✅ LOAD OWL ONTOLOGY
        logger.info("🔗 [ONTOLOGY] Initializing OWL Ontology Engine...")
        self.owl_loader = OWLOntologyLoader(owl_file_path)
        
        # Extract constraints from OWL
        self.hard_constraints = self.owl_loader.get_hard_constraints()
        self.soft_constraints = self.owl_loader.get_soft_constraints()
        
        logger.info(f"✅ [ONTOLOGY] Loaded {len(self.hard_constraints)} hard constraints")
        logger.info(f"✅ [ONTOLOGY] Loaded {len(self.soft_constraints)} soft constraints")
    
    # ========================================
    # HARD CONSTRAINTS (from OWL)
    # ========================================
    
    def check_no_teacher_conflict(self, teacher: Teacher, day: str, 
                                  time_slot: TimeSlot, existing_classes: List) -> bool:
        """
        ✅ OWL CONSTRAINT: NoTeacherConflict
        Teacher cannot teach multiple classes at same time
        
        Ontology Rule:
        Teacher → teaches → Subject
        ClassSession → classHasTeacher → Teacher
        → Functional: max(teaches) = 1 per time slot
        """
        constraint = next((c for c in self.hard_constraints if c['name'] == 'NoTeacherConflict'), None)
        
        if not constraint:
            logger.warning("NoTeacherConflict constraint not found in ontology")
            return True
        
        logger.debug(f"🔍 [ONTOLOGY] Checking: {constraint['name']}")
        logger.debug(f"   Rule: {constraint.get('comment', 'N/A')}")
        
        for cls in existing_classes:
            if (cls.teacher_id == teacher.id and 
                cls.day_of_week == day and 
                cls.time_slot_id == time_slot.id):
                logger.debug(f"   ❌ Violation found: Teacher {teacher.user.email} has conflict")
                return False
        
        logger.debug(f"   ✅ Passed")
        return True
    
    def check_no_room_conflict(self, room: Room, day: str, 
                               time_slot: TimeSlot, existing_classes: List) -> bool:
        """
        ✅ OWL CONSTRAINT: NoRoomConflict
        Room cannot host multiple classes at same time
        
        Ontology Rule:
        Room → contains → ClassSession (implicit)
        → max(contains) = 1 per time slot
        """
        constraint = next((c for c in self.hard_constraints if c['name'] == 'NoRoomConflict'), None)
        
        if not constraint:
            logger.warning("NoRoomConflict constraint not found in ontology")
            return True
        
        logger.debug(f"🔍 [ONTOLOGY] Checking: {constraint['name']}")
        
        for cls in existing_classes:
            if (cls.room_id == room.id and 
                cls.day_of_week == day and 
                cls.time_slot_id == time_slot.id):
                logger.debug(f"   ❌ Violation: Room {room.room_number} double-booked")
                return False
        
        logger.debug(f"   ✅ Passed")
        return True
    
    def check_no_section_conflict(self, section: Section, day: str, 
                                  time_slot: TimeSlot, existing_classes: List) -> bool:
        """
        ✅ OWL CONSTRAINT: NoSectionConflict
        Section cannot have simultaneous classes
        
        Ontology Rule:
        Section → hasSectionSubject → Subject
        ClassSession → classHasSection → Section
        → max(classHasSection) = 1 per time slot
        """
        constraint = next((c for c in self.hard_constraints if c['name'] == 'NoSectionConflict'), None)
        
        if not constraint:
            logger.warning("NoSectionConflict constraint not found in ontology")
            return True
        
        logger.debug(f"🔍 [ONTOLOGY] Checking: {constraint['name']}")
        
        for cls in existing_classes:
            if (cls.section_id == section.id and 
                cls.day_of_week == day and 
                cls.time_slot_id == time_slot.id):
                logger.debug(f"   ❌ Violation: Section has conflict")
                return False
        
        logger.debug(f"   ✅ Passed")
        return True
    
    def check_room_capacity(self, room: Room, section: Section) -> bool:
        """
        ✅ OWL CONSTRAINT: RoomCapacityConstraint
        Room.capacity >= Section.studentCount
        
        Ontology Rules:
        Room.capacity (datatype: integer)
        Section.studentCount (datatype: integer)
        """
        constraint = next((c for c in self.hard_constraints if c['name'] == 'RoomCapacityConstraint'), None)
        
        if not constraint:
            logger.warning("RoomCapacityConstraint not found in ontology")
            return True
        
        logger.debug(f"🔍 [ONTOLOGY] Checking: {constraint['name']}")
        logger.debug(f"   Rule: {constraint.get('comment', 'N/A')}")
        
        if room.capacity < section.student_count:
            logger.debug(f"   ❌ Violation: Room capacity ({room.capacity}) < Section size ({section.student_count})")
            return False
        
        logger.debug(f"   ✅ Passed")
        return True
    
    def check_room_type_match(self, room: Room, subject: Subject) -> bool:
        """
        ✅ OWL CONSTRAINT: RoomTypeConstraint
        Lab subjects require lab rooms
        
        Ontology Rules:
        Room → hasRoomType → RoomType
        Subject → requiredRoomType → RoomType
        RoomType instances: Laboratory, LectureHall, SeminarHall
        """
        constraint = next((c for c in self.hard_constraints if c['name'] == 'RoomTypeConstraint'), None)
        
        if not constraint:
            logger.warning("RoomTypeConstraint not found in ontology")
            return True
        
        logger.debug(f"🔍 [ONTOLOGY] Checking: {constraint['name']}")
        logger.debug(f"   Rule: {constraint.get('comment', 'N/A')}")
        
        if subject.requires_lab:
            # Property from OWL: hasRoomType relationship
            if room.room_type != 'lab':
                logger.debug(f"   ❌ Violation: Lab subject requires lab room, got {room.room_type}")
                return False
            logger.debug(f"   ✅ Lab room requirement met")
        
        logger.debug(f"   ✅ Passed")
        return True
    
    def check_teacher_availability(self, teacher: Teacher, day: str, 
                                   time_slot: TimeSlot) -> bool:
        """
        ✅ OWL CONSTRAINT: TeacherAvailabilityConstraint
        Teacher must be available (not on leave, not in unavailable slots)
        
        Ontology Rules:
        Teacher.isOnLeave (datatype: boolean)
        Teacher → unavailableOn → TimeSlot
        TimeSlot.startTime, TimeSlot.endTime (datatype: time)
        """
        constraint = next((c for c in self.hard_constraints if c['name'] == 'TeacherAvailabilityConstraint'), None)
        
        if not constraint:
            logger.warning("TeacherAvailabilityConstraint not found in ontology")
            return True
        
        logger.debug(f"🔍 [ONTOLOGY] Checking: {constraint['name']}")
        logger.debug(f"   Rule: {constraint.get('comment', 'N/A')}")
        
        # Property from OWL: isOnLeave
        if teacher.is_on_leave:
            logger.debug(f"   ❌ Violation: Teacher {teacher.user.email} is on leave")
            return False
        
        # Property from OWL: unavailableOn relationship
        unavailable = UnavailableSlot.query.filter_by(
            teacher_id=teacher.id,
            day_of_week=day
        ).first()
        
        if unavailable:
            if (unavailable.start_time <= time_slot.start_time < unavailable.end_time):
                logger.debug(f"   ❌ Violation: Teacher unavailable in this slot")
                return False
        
        logger.debug(f"   ✅ Passed")
        return True
    
    # ========================================
    # SOFT CONSTRAINTS (from OWL)
    # ========================================
    
    def check_teacher_preferences(self, teacher: Teacher, time_slot: TimeSlot) -> float:
        """
        ✅ OWL CONSTRAINT: PreferenceConstraint (Soft)
        Respect teacher morning/evening preferences
        
        Ontology Properties:
        Teacher.prefersMorning (datatype: boolean)
        Teacher.prefersEvening (datatype: boolean)
        TimeSlot.startTime (datatype: time)
        
        Returns penalty (0.0 = no penalty, 1.0 = full penalty)
        """
        constraint = next((c for c in self.soft_constraints if c['name'] == 'PreferenceConstraint'), None)
        
        if not constraint:
            logger.debug("PreferenceConstraint not found in ontology")
            return 0.0
        
        logger.debug(f"🔍 [ONTOLOGY] Checking: {constraint['name']} (Soft)")
        
        morning_boundary = 12  # 12:00 noon
        is_morning = time_slot.start_time.hour < morning_boundary
        
        if is_morning and not teacher.prefers_morning:
            logger.debug(f"   ⚠️  Soft violation: Teacher prefers non-morning but assigned morning")
            return 1.0
        elif not is_morning and not teacher.prefers_evening:
            logger.debug(f"   ⚠️  Soft violation: Teacher prefers non-evening but assigned evening")
            return 1.0
        
        logger.debug(f"   ✅ Preference satisfied")
        return 0.0
    
    def check_balanced_workload(self, teacher: Teacher, proposed_hours: float) -> float:
        """
        ✅ OWL CONSTRAINT: BalancedWorkloadConstraint (Soft)
        Balance workload across teachers
        
        Ontology Properties:
        Teacher.maxHoursPerDay (datatype: integer)
        Teacher.maxHoursPerWeek (datatype: integer)
        
        Returns penalty for imbalance
        """
        constraint = next((c for c in self.soft_constraints if c['name'] == 'BalancedWorkloadConstraint'), None)
        
        if not constraint:
            logger.debug("BalancedWorkloadConstraint not found in ontology")
            return 0.0
        
        logger.debug(f"🔍 [ONTOLOGY] Checking: {constraint['name']} (Soft)")
        
        # Penalty for exceeding comfortable hours
        comfortable_max = teacher.max_hours_per_week * 0.8
        
        if proposed_hours > comfortable_max:
            penalty = (proposed_hours - comfortable_max) / teacher.max_hours_per_week
            logger.debug(f"   ⚠️  Soft violation: Workload imbalance penalty={penalty:.2f}")
            return penalty
        
        logger.debug(f"   ✅ Workload balanced")
        return 0.0
    
    # ========================================
    # VALIDATION METHODS
    # ========================================
    
    def validate_resources(self, class_sessions: List[ClassSession], 
                          time_slots: List[TimeSlot], 
                          rooms: List[Room], 
                          teachers: List[Teacher]) -> Dict:
        """
        Comprehensive validation against OWL ontology
        """
        logger.info("\n🔗 [ONTOLOGY] Running comprehensive resource validation...")
        errors = []
        
        # Validate class requirements
        for cls in class_sessions:
            if not cls.subject or not cls.teacher or not cls.section:
                errors.append(f"Class {cls.id}: Missing required attributes from ontology")
                logger.warning(f"   ❌ {errors[-1]}")
        
        # Validate teacher-subject relationships (from OWL: teaches property)
        for cls in class_sessions:
            if cls.subject not in cls.teacher.subjects:
                errors.append(f"Teacher {cls.teacher.user.email} not qualified for {cls.subject.name}")
                logger.warning(f"   ❌ {errors[-1]}")
        
        # Validate rooms
        lab_rooms = [r for r in rooms if r.room_type == 'lab']
        lab_subjects = [c.subject for c in class_sessions if c.subject.requires_lab]
        
        if lab_subjects and not lab_rooms:
            errors.append("Lab subjects exist but no lab rooms available")
            logger.warning(f"   ❌ {errors[-1]}")
        
        logger.info(f"✅ [ONTOLOGY] Validation complete: {len(errors)} errors found")
        
        return {
            'valid': len(errors) == 0,
            'errors': errors
        }
    
    def validate_entity_against_ontology(self, entity_type: str, attributes: Dict) -> Tuple[bool, List[str]]:
        """
        Validate entity properties against OWL ontology
        
        Example:
        validate_entity_against_ontology('Teacher', {
            'maxHoursPerDay': 6,
            'prefersEvening': True
        })
        """
        logger.debug(f"🔍 [ONTOLOGY] Validating {entity_type} against OWL")
        
        errors = []
        
        # Get class from OWL
        class_info = self.owl_loader.get_class(entity_type)
        if not class_info:
            errors.append(f"Entity type '{entity_type}' not found in OWL ontology")
            return False, errors
        
        # Get applicable properties
        applicable_properties = [p for p in self.owl_loader.get_all_properties().values()
                               if entity_type in p.get('domain', [])]
        
        # Validate each attribute
        for attr_name, attr_value in attributes.items():
            # Check if property exists in OWL
            matching_props = [p for p in applicable_properties if p['name'] == attr_name]
            if not matching_props:
                logger.warning(f"   ⚠️  Property '{attr_name}' not defined in OWL for {entity_type}")
                continue
            
            prop = matching_props[0]
            
            # Validate value type based on range
            if prop['type'] == 'data' and prop['range']:
                range_type = prop['range'][0]
                
                if range_type == 'integer' and not isinstance(attr_value, int):
                    errors.append(f"Property '{attr_name}' must be integer, got {type(attr_value)}")
                elif range_type == 'boolean' and not isinstance(attr_value, bool):
                    errors.append(f"Property '{attr_name}' must be boolean, got {type(attr_value)}")
        
        return len(errors) == 0, errors
    
    def get_ontology_info(self) -> Dict:
        """Get ontology information"""
        return {
            'classes': len(self.owl_loader.get_all_classes()),
            'properties': len(self.owl_loader.get_all_properties()),
            'hard_constraints': len(self.hard_constraints),
            'soft_constraints': len(self.soft_constraints),
            'constraints': {
                'hard': self.hard_constraints,
                'soft': self.soft_constraints
            }
        }
    
    def print_ontology_summary(self):
        """Print ontology summary"""
        self.owl_loader.print_ontology_info()