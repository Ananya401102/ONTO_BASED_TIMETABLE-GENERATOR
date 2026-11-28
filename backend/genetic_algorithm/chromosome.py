import random
from typing import List, Dict
from copy import deepcopy
from models.db_models import ClassSession, TimeSlot, Room, Teacher
from datetime import datetime

class Chromosome:
    """Represents a timetable solution"""
    
    DAYS_OF_WEEK = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
    
    def __init__(self, class_sessions: List[ClassSession], time_slots: List[TimeSlot], 
                 rooms: List[Room], teachers: List[Teacher], subjects: List = None):
        self.genes = self._copy_class_sessions(class_sessions)
        self.time_slots = time_slots
        self.rooms = rooms
        self.teachers = teachers
        self.subjects = subjects or []
        self.fitness_score = None
        self.constraints_violated = 0
    
    def _copy_class_sessions(self, classes: List[ClassSession]) -> List[Dict]:
        """Convert class sessions to dictionaries for manipulation"""
        genes = []
        for cls in classes:
            genes.append({
                'id': cls.id,
                'subject_id': cls.subject_id,
                'teacher_id': cls.teacher_id,
                'secondary_teacher_id': getattr(cls, 'secondary_teacher_id', None),
                'section_id': cls.section_id,
                'room_id': cls.room_id,
                'time_slot_id': cls.time_slot_id,
                'day_of_week': None,
                'is_scheduled': False,
                'duration_slots': cls.duration_slots or 1
            })
        return genes
    
    def initialize_random(self):
        """Initialize with constraint-aware assignments prioritizing morning slots for labs"""
        sorted_slots = sorted(self.time_slots, key=lambda s: s.slot_order)
        morning_slots = [slot for slot in sorted_slots if slot.slot_order <= 3]
        teacher_day_hours = {}
        teacher_week_hours = {}

        for gene_index, gene in enumerate(self.genes):
            duration_slots = gene.get('duration_slots', 1)
            primary_teacher = next((t for t in self.teachers if t.id == gene['teacher_id']), None)
            subject = next((s for s in self.subjects if s.id == gene['subject_id']), None)
            is_lab = subject and getattr(subject, 'requires_lab', False)

            # LAB RULE: Assign a secondary teacher for lab sessions
            if is_lab:
                gene['secondary_teacher_id'] = self._assign_secondary_teacher_for_lab(
                    gene, primary_teacher, teacher_day_hours, teacher_week_hours
                )
            else:
                gene['secondary_teacher_id'] = None

            secondary_teacher = next((t for t in self.teachers if t.id == gene.get('secondary_teacher_id')), None)
            gene['day_of_week'] = None
            gene['time_slot_id'] = None
            gene['room_id'] = None
            gene['is_scheduled'] = False

            candidate_rooms = self.rooms
            if is_lab:
                lab_rooms = [r for r in self.rooms if getattr(r, 'room_type', '').lower() == 'lab']
                candidate_rooms = lab_rooms or self.rooms
            else:
                lecture_rooms = [r for r in self.rooms if getattr(r, 'room_type', '').lower() != 'lab']
                candidate_rooms = lecture_rooms or self.rooms

            days = list(self.DAYS_OF_WEEK)
            random.shuffle(days)
            slots = morning_slots if is_lab and morning_slots else sorted_slots
            candidate_blocks = []

            if is_lab:
                for day in days:
                    for block in self._find_consecutive_slots(slots, duration_slots):
                        if block:
                            for room in candidate_rooms:
                                candidate_blocks.append((day, block[0].id, room.id))
            else:
                for day in days:
                    for slot in slots:
                        for room in candidate_rooms:
                            candidate_blocks.append((day, slot.id, room.id))

            random.shuffle(candidate_blocks)
            for day, slot_id, room_id in candidate_blocks:
                if self.is_valid_assignment(gene_index, day, slot_id, room_id):
                    gene['day_of_week'] = day
                    gene['time_slot_id'] = slot_id
                    gene['room_id'] = room_id
                    gene['is_scheduled'] = True
                    break

            if gene['is_scheduled']:
                for teacher in (primary_teacher, secondary_teacher):
                    if teacher:
                        teacher_day_hours[(teacher.id, gene['day_of_week'])] = (
                            teacher_day_hours.get((teacher.id, gene['day_of_week']), 0) + duration_slots
                        )
                        teacher_week_hours[teacher.id] = (
                            teacher_week_hours.get(teacher.id, 0) + duration_slots
                        )
            else:
                # Fallback: assign the first available slot/room combination, even if it may violate soft constraints.
                fallback_blocks = candidate_blocks
                for day, slot_id, room_id in fallback_blocks:
                    gene['day_of_week'] = day
                    gene['time_slot_id'] = slot_id
                    gene['room_id'] = room_id
                    gene['is_scheduled'] = True
                    break

        return self
    
    def _assign_secondary_teacher_for_lab(self, gene, primary_teacher, teacher_day_hours, teacher_week_hours):
        """Assign a secondary teacher for lab sessions"""
        if not primary_teacher:
            return None
        
        # Get all teachers from the same department
        department_teachers = [t for t in self.teachers if t.department_id == primary_teacher.department_id and t.id != primary_teacher.id]
        
        if not department_teachers:
            return None
        
        # Sort by workload (prefer teachers with lower current load)
        sorted_teachers = sorted(department_teachers, key=lambda t: (
            teacher_week_hours.get(t.id, 0),  # Primary: lower week load
            teacher_day_hours.get((t.id, gene['day_of_week']), 0)  # Secondary: lower day load
        ))
        
        # Return the best available teacher
        return sorted_teachers[0].id if sorted_teachers else None
    
    def _find_consecutive_slots(self, sorted_slots: List, duration: int) -> List[List]:
        """Find all consecutive time slot blocks for multi-slot sessions"""
        if len(sorted_slots) < duration:
            return []
        
        consecutive_blocks = []
        # Look for consecutive slots, preferring morning
        for i in range(len(sorted_slots) - duration + 1):
            candidate_slots = sorted_slots[i:i + duration]
            # Check if they are consecutive (slot_order increases by 1)
            if all(candidate_slots[j+1].slot_order == candidate_slots[j].slot_order + 1 
                   for j in range(len(candidate_slots) - 1)):
                consecutive_blocks.append(candidate_slots)
        
        return consecutive_blocks
    
    def _get_session_slots(self, start_slot_id: str, duration: int) -> List[str]:
        """Get all slot IDs for a multi-slot session"""
        start_slot = next((s for s in self.time_slots if s.id == start_slot_id), None)
        if not start_slot:
            return []
        
        session_slots = []
        current_order = start_slot.slot_order
        
        for i in range(duration):
            slot = next((s for s in self.time_slots if s.slot_order == current_order + i), None)
            if slot:
                session_slots.append(slot.id)
            else:
                return []  # Incomplete consecutive slots
        
        return session_slots
    
    def _teacher_is_available(self, teacher, day: str, slot) -> bool:
        """Return False when teacher is unavailable for the given day and slot."""
        if not teacher or not getattr(teacher, 'unavailable_slots', None):
            return True

        for unavailable in teacher.unavailable_slots:
            if unavailable.day_of_week.lower() != day.lower():
                continue
            if self._times_overlap(
                unavailable.start_time,
                unavailable.end_time,
                slot.start_time,
                slot.end_time,
            ):
                return False

        return True

    @staticmethod
    def _times_overlap(start1, end1, start2, end2) -> bool:
        return start1 < end2 and start2 < end1

    def _get_gene_teachers(self, gene):
        teachers = []
        if gene.get('teacher_id'):
            primary_teacher = next((t for t in self.teachers if t.id == gene['teacher_id']), None)
            if primary_teacher:
                teachers.append(primary_teacher)
        if gene.get('secondary_teacher_id'):
            secondary_teacher = next((t for t in self.teachers if t.id == gene['secondary_teacher_id']), None)
            if secondary_teacher and secondary_teacher.id != gene.get('teacher_id'):
                teachers.append(secondary_teacher)
        return teachers

    def copy(self):
        new_chromosome = Chromosome([], self.time_slots, self.rooms, self.teachers, self.subjects)
        new_chromosome.genes = deepcopy(self.genes)
        new_chromosome.fitness_score = self.fitness_score
        new_chromosome.constraints_violated = self.constraints_violated
        return new_chromosome

    def get_schedule_grid(self) -> Dict:
        """Create 2D grid of schedule"""
        grid = {}
        for gene in self.genes:
            if gene['is_scheduled']:
                key = (gene['day_of_week'], gene['time_slot_id'])
                if key not in grid:
                    grid[key] = []
                grid[key].append(gene)
        return grid
    
    def is_valid_assignment(self, gene_index: int, day: str, slot_id: str, room_id: str) -> bool:
        """Check if assignment is valid for single or multi-slot sessions"""
        gene = self.genes[gene_index]
        duration_slots = gene.get('duration_slots', 1)
        session_slots = self._get_session_slots(slot_id, duration_slots)
        if not session_slots:
            return False

        for other_gene in self.genes:
            if other_gene['id'] == gene['id'] or not other_gene['is_scheduled']:
                continue

            other_slots = self._get_session_slots(other_gene['time_slot_id'], other_gene.get('duration_slots', 1))
            if not other_slots or other_gene['day_of_week'] != day:
                continue

            overlap = any(slot in other_slots for slot in session_slots)
            if not overlap:
                continue

            occupied_teacher_ids = [other_gene['teacher_id']]
            if other_gene.get('secondary_teacher_id'):
                occupied_teacher_ids.append(other_gene['secondary_teacher_id'])

            if any(teacher_id and teacher_id in [gene.get('teacher_id'), gene.get('secondary_teacher_id')] for teacher_id in occupied_teacher_ids):
                return False

            if other_gene['room_id'] == room_id:
                return False

            if other_gene['section_id'] == gene['section_id']:
                return False

        for teacher in self._get_gene_teachers(gene):
            for session_slot_id in session_slots:
                slot = next((s for s in self.time_slots if s.id == session_slot_id), None)
                if slot and not self._teacher_is_available(teacher, day, slot):
                    return False

        return True
    
    def __repr__(self):
        return f"Chromosome(fitness={self.fitness_score}, violations={self.constraints_violated})"