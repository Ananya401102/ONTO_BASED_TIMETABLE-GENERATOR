from .chromosome import Chromosome
from ontology.engine import OntologyEngine

class FitnessEvaluator:
    """Evaluates chromosome fitness"""
    
    def __init__(self, ontology_engine: OntologyEngine):
        self.ontology_engine = ontology_engine
    
    def evaluate(self, chromosome: Chromosome) -> float:
        """Calculate fitness score (higher is better)"""
        score = 100.0
        
        # Count hard constraint violations
        hard_violations = self._count_hard_violations(chromosome)
        soft_penalty = self._calculate_soft_penalties(chromosome)
        optimization_bonus = self._calculate_optimization_bonus(chromosome)
        
        score -= hard_violations * 50  # Heavy penalty for hard violations
        score -= soft_penalty * 5      # Moderate penalty for soft violations
        score += optimization_bonus    # Bonus for optimization
        
        chromosome.constraints_violated = hard_violations
        
        return max(score, 0.0)
    
    def _count_hard_violations(self, chromosome: Chromosome) -> int:
        """Count hard constraint violations including multi-slot sessions and lab rules"""
        violations = 0
        
        # Check teacher conflicts
        teacher_slots = {}
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                duration_slots = gene.get('duration_slots', 1)
                session_slots = chromosome._get_session_slots(gene['time_slot_id'], duration_slots)
                teacher_ids = [gene['teacher_id']]
                if gene.get('secondary_teacher_id'):
                    teacher_ids.append(gene['secondary_teacher_id'])

                for slot_id in session_slots:
                    for teacher_id in teacher_ids:
                        if not teacher_id:
                            continue
                        key = (teacher_id, gene['day_of_week'], slot_id)
                        if key in teacher_slots:
                            violations += 1
                        teacher_slots[key] = gene
        
        # Check room conflicts
        room_slots = {}
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                duration_slots = gene.get('duration_slots', 1)
                session_slots = chromosome._get_session_slots(gene['time_slot_id'], duration_slots)
                
                for slot_id in session_slots:
                    key = (gene['room_id'], gene['day_of_week'], slot_id)
                    if key in room_slots:
                        violations += 1
                    room_slots[key] = gene
        
        # Check section conflicts
        section_slots = {}
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                duration_slots = gene.get('duration_slots', 1)
                session_slots = chromosome._get_session_slots(gene['time_slot_id'], duration_slots)
                
                for slot_id in session_slots:
                    key = (gene['section_id'], gene['day_of_week'], slot_id)
                    if key in section_slots:
                        violations += 1
                    section_slots[key] = gene

        # LAB RULE: Labs must have both teachers assigned
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                # Check if this is a lab by looking up the subject
                subject = next((s for s in chromosome.subjects if s.id == gene['subject_id']), None)
                if subject and getattr(subject, 'requires_lab', False):
                    if not gene.get('secondary_teacher_id'):
                        violations += 5  # Heavy penalty for lab without secondary teacher

        # LAB RULE: Labs must be scheduled in morning slots only
        morning_slot_ids = {s.id for s in chromosome.time_slots if s.slot_order <= 3}
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                subject = next((s for s in chromosome.subjects if s.id == gene['subject_id']), None)
                if subject and getattr(subject, 'requires_lab', False):
                    if gene['time_slot_id'] not in morning_slot_ids:
                        violations += 10  # Very heavy penalty for lab in afternoon

        # LAB RULE: Labs must have consecutive slots
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                subject = next((s for s in chromosome.subjects if s.id == gene['subject_id']), None)
                if subject and getattr(subject, 'requires_lab', False):
                    duration_slots = gene.get('duration_slots', 1)
                    session_slots = chromosome._get_session_slots(gene['time_slot_id'], duration_slots)
                    if len(session_slots) != duration_slots:
                        violations += 8  # Heavy penalty for non-consecutive lab slots

        # Check teacher availability and workload
        teacher_by_id = {t.id: t for t in chromosome.teachers}
        teacher_day_load = {}
        teacher_week_load = {}

        for gene in chromosome.genes:
            if not gene['is_scheduled'] or not gene['teacher_id']:
                continue

            teacher_ids = [gene['teacher_id']]
            if gene.get('secondary_teacher_id'):
                teacher_ids.append(gene['secondary_teacher_id'])

            duration_slots = gene.get('duration_slots', 1)
            session_slots = chromosome._get_session_slots(gene['time_slot_id'], duration_slots)

            for teacher_id in teacher_ids:
                teacher = teacher_by_id.get(teacher_id)
                if not teacher:
                    continue

                for slot_id in session_slots:
                    slot = next((s for s in chromosome.time_slots if s.id == slot_id), None)
                    if slot and not chromosome._teacher_is_available(teacher, gene['day_of_week'], slot):
                        violations += 1

                teacher_day_load[(teacher.id, gene['day_of_week'])] = (
                    teacher_day_load.get((teacher.id, gene['day_of_week']), 0) + len(session_slots)
                )
                teacher_week_load[teacher.id] = teacher_week_load.get(teacher.id, 0) + len(session_slots)

        for (teacher_id, day), total_slots in teacher_day_load.items():
            teacher = teacher_by_id.get(teacher_id)
            if teacher and total_slots > (teacher.max_hours_per_day or 6):
                violations += 1

        for teacher_id, total_slots in teacher_week_load.items():
            teacher = teacher_by_id.get(teacher_id)
            if teacher and total_slots > (teacher.max_hours_per_week or 20):
                violations += 1

        return violations
    
    def _calculate_soft_penalties(self, chromosome: Chromosome) -> float:
        """Calculate soft constraint penalties"""
        penalty = 0.0
        
        # Workload imbalance penalty
        teacher_hours = {}
        teacher_semester_subjects = {}
        for gene in chromosome.genes:
            if gene['is_scheduled'] and gene['teacher_id']:
                teacher_hours[gene['teacher_id']] = teacher_hours.get(gene['teacher_id'], 0) + gene.get('duration_slots', 1)
                teacher_semester_subjects.setdefault(gene['teacher_id'], set()).add(gene['subject_id'])
            if gene['is_scheduled'] and gene.get('secondary_teacher_id'):
                teacher_hours[gene['secondary_teacher_id']] = teacher_hours.get(gene['secondary_teacher_id'], 0) + gene.get('duration_slots', 1)
                teacher_semester_subjects.setdefault(gene['secondary_teacher_id'], set()).add(gene['subject_id'])
        
        if teacher_hours:
            avg_hours = sum(teacher_hours.values()) / len(teacher_hours)
            for hours in teacher_hours.values():
                penalty += abs(hours - avg_hours) ** 2

        # Prefer one primary subject plus one optional/lab subject per teacher in a semester.
        for subject_ids in teacher_semester_subjects.values():
            overflow = max(len(subject_ids) - 2, 0)
            penalty += overflow * 12.0
        
        # LAB RULE: Heavy penalty for labs scheduled in afternoon slots
        morning_slot_ids = {s.id for s in chromosome.time_slots if s.slot_order <= 3}
        lab_afternoon_penalty = 0.0
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                subject = next((s for s in chromosome.subjects if s.id == gene['subject_id']), None)
                if subject and getattr(subject, 'requires_lab', False):
                    if gene['time_slot_id'] not in morning_slot_ids:
                        lab_afternoon_penalty += 20.0  # Heavy penalty for lab in afternoon
        
        penalty += lab_afternoon_penalty
        
        # Penalty for afternoon slot usage (prefer morning) - lighter for theory classes
        afternoon_penalty = 0.0
        for gene in chromosome.genes:
            if gene['is_scheduled'] and gene.get('duration_slots', 1) == 1:
                slot = next((s for s in chromosome.time_slots if s.id == gene['time_slot_id']), None)
                if slot and slot.slot_order > 3:  # Assuming slots 1-3 are morning
                    afternoon_penalty += 2.0
        
        penalty += afternoon_penalty
        
        # Penalty for sparse daily schedules (gaps between classes)
        gap_penalty = self._calculate_gap_penalty(chromosome)
        penalty += gap_penalty
        
        return penalty
    
    def _calculate_optimization_bonus(self, chromosome: Chromosome) -> float:
        """Calculate optimization bonus"""
        bonus = 0.0
        
        # Bonus for fully scheduled
        fully_scheduled = sum(1 for gene in chromosome.genes if gene['is_scheduled'])
        bonus += (fully_scheduled / len(chromosome.genes)) * 20
        
        # Bonus for consecutive classes
        consecutive_count = self._count_consecutive_classes(chromosome)
        bonus += consecutive_count * 2
        
        # LAB RULE: Bonus for labs in morning slots
        morning_slot_ids = {s.id for s in chromosome.time_slots if s.slot_order <= 3}
        lab_morning_bonus = 0.0
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                subject = next((s for s in chromosome.subjects if s.id == gene['subject_id']), None)
                if subject and getattr(subject, 'requires_lab', False):
                    if gene['time_slot_id'] in morning_slot_ids:
                        lab_morning_bonus += 15.0  # Significant bonus for lab in morning
        
        bonus += lab_morning_bonus
        
        # LAB RULE: Bonus for labs with consecutive slots
        lab_consecutive_bonus = 0.0
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                subject = next((s for s in chromosome.subjects if s.id == gene['subject_id']), None)
                if subject and getattr(subject, 'requires_lab', False):
                    duration_slots = gene.get('duration_slots', 1)
                    session_slots = chromosome._get_session_slots(gene['time_slot_id'], duration_slots)
                    if len(session_slots) == duration_slots:
                        lab_consecutive_bonus += 10.0  # Bonus for consecutive lab slots
        
        bonus += lab_consecutive_bonus
        
        # Bonus for morning slot usage (theory classes)
        morning_bonus = self._calculate_morning_bonus(chromosome)
        bonus += morning_bonus
        
        # Bonus for balanced daily schedules
        balance_bonus = self._calculate_balance_bonus(chromosome)
        bonus += balance_bonus
        
        return bonus
    
    def _count_consecutive_classes(self, chromosome: Chromosome) -> int:
        """Count classes scheduled consecutively"""
        consecutive = 0
        
        classes_by_section = {}
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                section_id = gene['section_id']
                if section_id not in classes_by_section:
                    classes_by_section[section_id] = []
                classes_by_section[section_id].append(gene)
        
        for section_classes in classes_by_section.values():
            sorted_classes = sorted(
                section_classes,
                key=lambda x: (x['day_of_week'], x['time_slot_id'])
            )
            
            for i in range(len(sorted_classes) - 1):
                curr = sorted_classes[i]
                next_cls = sorted_classes[i + 1]
                
                if curr['day_of_week'] == next_cls['day_of_week']:
                    consecutive += 1
        
        return consecutive
    
    def _calculate_gap_penalty(self, chromosome: Chromosome) -> float:
        """Calculate penalty for gaps in daily schedules"""
        penalty = 0.0
        
        # Group classes by section and day
        section_day_classes = {}
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                key = (gene['section_id'], gene['day_of_week'])
                if key not in section_day_classes:
                    section_day_classes[key] = []
                section_day_classes[key].append(gene)
        
        for (section_id, day), classes in section_day_classes.items():
            if len(classes) <= 1:
                continue
                
            # Sort by time slot order
            sorted_classes = sorted(classes, key=lambda x: next(
                (s.slot_order for s in chromosome.time_slots if s.id == x['time_slot_id']), 999))
            
            # Calculate gaps between consecutive classes
            for i in range(len(sorted_classes) - 1):
                curr_order = next((s.slot_order for s in chromosome.time_slots 
                                  if s.id == sorted_classes[i]['time_slot_id']), 0)
                next_order = next((s.slot_order for s in chromosome.time_slots 
                                  if s.id == sorted_classes[i+1]['time_slot_id']), 0)
                
                gap = next_order - curr_order - 1
                if gap > 0:
                    penalty += gap * 1.5  # Penalty for each gap hour
        
        return penalty
    
    def _calculate_morning_bonus(self, chromosome: Chromosome) -> float:
        """Calculate bonus for morning slot usage"""
        bonus = 0.0
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                slot = next((s for s in chromosome.time_slots if s.id == gene['time_slot_id']), None)
                if slot and slot.slot_order <= 3:  # Morning slots
                    bonus += 1.0
        return bonus
    
    def _calculate_balance_bonus(self, chromosome: Chromosome) -> float:
        """Calculate bonus for balanced daily class distribution"""
        bonus = 0.0
        
        # Group by section and day
        section_day_counts = {}
        for gene in chromosome.genes:
            if gene['is_scheduled']:
                key = (gene['section_id'], gene['day_of_week'])
                section_day_counts[key] = section_day_counts.get(key, 0) + 1
        
        # Reward sections with 3-5 classes per day
        for count in section_day_counts.values():
            if 3 <= count <= 5:
                bonus += 2.0
            elif count >= 6:
                bonus += 1.0  # Some bonus for full days
        
        return bonus
