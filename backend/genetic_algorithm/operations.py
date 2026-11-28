import random
from typing import List
from .chromosome import Chromosome
from models.db_models import TimeSlot, Room, Teacher

class GeneticOperations:
    """Crossover and mutation operations"""
    
    def __init__(self, time_slots: List[TimeSlot], rooms: List[Room], teachers: List[Teacher]):
        self.time_slots = time_slots
        self.rooms = rooms
        self.teachers = teachers
    
    def crossover(self, parent1: Chromosome, parent2: Chromosome) -> Chromosome:
        """One-point crossover with secondary teacher handling"""
        child = parent1.copy()
        crossover_point = random.randint(0, len(child.genes) - 1)
        
        for i in range(crossover_point, len(child.genes)):
            if i < len(parent2.genes):
                child.genes[i]['day_of_week'] = parent2.genes[i]['day_of_week']
                child.genes[i]['time_slot_id'] = parent2.genes[i]['time_slot_id']
                child.genes[i]['room_id'] = parent2.genes[i]['room_id']
                # LAB RULE: Inherit secondary teacher from parent
                child.genes[i]['secondary_teacher_id'] = parent2.genes[i].get('secondary_teacher_id')
        
        return child
    
    def mutate(self, chromosome: Chromosome):
        """Mutation operation with constraint repair"""
        mutation_type = random.choice(['day', 'time', 'room', 'secondary_teacher', 'swap'])
        
        if mutation_type == 'day':
            gene = random.choice(chromosome.genes)
            gene_index = chromosome.genes.index(gene)
            old_day = gene['day_of_week']
            gene['day_of_week'] = random.choice(Chromosome.DAYS_OF_WEEK)
            # Repair if conflict created or teacher load becomes invalid
            if not self._is_gene_valid(chromosome, gene_index):
                gene['day_of_week'] = old_day  # Revert
        
        elif mutation_type == 'time':
            gene = random.choice(chromosome.genes)
            gene_index = chromosome.genes.index(gene)
            old_slot_id = gene['time_slot_id']
            
            # LAB RULE: Labs must stay in morning slots and have consecutive slots
            subject = next((s for s in chromosome.subjects if s.id == gene['subject_id']), None)
            is_lab = subject and getattr(subject, 'requires_lab', False)
            duration_slots = gene.get('duration_slots', 1)
            
            if is_lab:
                # Only morning slots for labs, find consecutive blocks
                morning_slots = sorted([s for s in self.time_slots if s.slot_order <= 3], key=lambda s: s.slot_order)
                available_blocks = chromosome._find_consecutive_slots(morning_slots, duration_slots)
                
                candidates = []
                for block in available_blocks:
                    if block and self._is_slot_available_for_gene(chromosome, gene_index, gene['day_of_week'], block[0].id, gene['room_id']):
                        candidates.append(block[0])
                
                if not candidates:
                    # Fallback to any morning slot if no consecutive block available
                    candidates = [s for s in morning_slots if self._is_slot_available_for_gene(chromosome, gene_index, gene['day_of_week'], s.id, gene['room_id'])]
            else:
                # Theory classes - prefer morning slots
                morning_slots = [s for s in self.time_slots if s.slot_order <= 3]
                available_slots = morning_slots if morning_slots else self.time_slots
                
                candidates = [s for s in available_slots
                              if self._is_slot_available_for_gene(chromosome, gene_index, gene['day_of_week'], s.id, gene['room_id'])]
                if not candidates:
                    candidates = [s for s in self.time_slots
                                  if self._is_slot_available_for_gene(chromosome, gene_index, gene['day_of_week'], s.id, gene['room_id'])]
            
            if candidates:
                slot = random.choice(candidates)
                gene['time_slot_id'] = slot.id
                # Repair if conflict
                if not self._is_gene_valid(chromosome, gene_index):
                    gene['time_slot_id'] = old_slot_id
        
        elif mutation_type == 'room':
            gene = random.choice(chromosome.genes)
            gene_index = chromosome.genes.index(gene)
            old_room_id = gene['room_id']
            
            # Smart room selection based on subject type
            subject = next((s for s in chromosome.subjects if s.id == gene['subject_id']), None)
            is_lab = subject and getattr(subject, 'requires_lab', False)
            
            if is_lab:
                # Lab - prefer lab rooms
                suitable_rooms = [r for r in self.rooms if getattr(r, 'room_type', '').lower() == 'lab']
            else:
                # Regular class - prefer non-lab rooms
                suitable_rooms = [r for r in self.rooms if getattr(r, 'room_type', '').lower() != 'lab']
            
            if not suitable_rooms:
                suitable_rooms = self.rooms
            
            candidates = [r for r in suitable_rooms
                          if self._is_room_available_for_gene(chromosome, gene_index, gene['day_of_week'], gene['time_slot_id'], r.id)]
            if not candidates:
                candidates = [r for r in self.rooms
                              if self._is_room_available_for_gene(chromosome, gene_index, gene['day_of_week'], gene['time_slot_id'], r.id)]
            if candidates:
                room = random.choice(candidates)
                gene['room_id'] = room.id
                # Repair if conflict
                if not self._is_gene_valid(chromosome, gene_index):
                    gene['room_id'] = old_room_id
        
        elif mutation_type == 'secondary_teacher':
            # LAB RULE: Only mutate secondary teacher for lab sessions
            lab_genes = [g for g in chromosome.genes if next((s for s in chromosome.subjects if s.id == g['subject_id']), None) and getattr(next((s for s in chromosome.subjects if s.id == g['subject_id']), None), 'requires_lab', False)]
            if lab_genes:
                gene = random.choice(lab_genes)
                gene_index = chromosome.genes.index(gene)
                old_secondary_id = gene.get('secondary_teacher_id')
                
                primary_teacher = next((t for t in self.teachers if t.id == gene['teacher_id']), None)
                if primary_teacher:
                    # Get available secondary teachers from same department
                    department_teachers = [t for t in self.teachers 
                                         if t.department_id == primary_teacher.department_id and t.id != primary_teacher.id]
                    
                    # Remove currently assigned secondary teacher to allow reassignment
                    available_teachers = [t for t in department_teachers if t.id != old_secondary_id]
                    
                    if available_teachers:
                        # Choose new secondary teacher
                        new_secondary = random.choice(available_teachers)
                        gene['secondary_teacher_id'] = new_secondary.id
                        
                        # Repair if conflict
                        if not self._is_gene_valid(chromosome, gene_index):
                            gene['secondary_teacher_id'] = old_secondary_id
        
        elif mutation_type == 'swap' and len(chromosome.genes) > 1:
            idx1, idx2 = random.sample(range(len(chromosome.genes)), 2)
            g1, g2 = chromosome.genes[idx1], chromosome.genes[idx2]
            
            # Swap assignments
            g1['day_of_week'], g2['day_of_week'] = g2['day_of_week'], g1['day_of_week']
            g1['time_slot_id'], g2['time_slot_id'] = g2['time_slot_id'], g1['time_slot_id']
            g1['room_id'], g2['room_id'] = g2['room_id'], g1['room_id']
            # LAB RULE: Also swap secondary teachers
            g1['secondary_teacher_id'], g2['secondary_teacher_id'] = g2['secondary_teacher_id'], g1['secondary_teacher_id']
            
            # Repair if conflicts created or teacher availability/load invalid
            if not (self._is_gene_valid(chromosome, idx1) and self._is_gene_valid(chromosome, idx2)):
                # Revert swap
                g1['day_of_week'], g2['day_of_week'] = g2['day_of_week'], g1['day_of_week']
                g1['time_slot_id'], g2['time_slot_id'] = g2['time_slot_id'], g1['time_slot_id']
                g1['room_id'], g2['room_id'] = g2['room_id'], g1['room_id']
                g1['secondary_teacher_id'], g2['secondary_teacher_id'] = g2['secondary_teacher_id'], g1['secondary_teacher_id']
    
    def _is_gene_valid(self, chromosome: Chromosome, gene_index: int) -> bool:
        """Check if a gene assignment is valid (no conflicts)"""
        gene = chromosome.genes[gene_index]
        
        if not gene['is_scheduled']:
            return True
        
        # Check teacher conflict
        for i, other_gene in enumerate(chromosome.genes):
            if i != gene_index and other_gene['is_scheduled']:
                occupied_teacher_ids = [other_gene['teacher_id']]
                if other_gene.get('secondary_teacher_id'):
                    occupied_teacher_ids.append(other_gene['secondary_teacher_id'])

                for teacher_id in occupied_teacher_ids:
                    if teacher_id and teacher_id in [gene.get('teacher_id'), gene.get('secondary_teacher_id')]:
                        if (other_gene['day_of_week'] == gene['day_of_week'] and
                            other_gene['time_slot_id'] == gene['time_slot_id']):
                            return False
        
        # Check room conflict
        for i, other_gene in enumerate(chromosome.genes):
            if i != gene_index and other_gene['is_scheduled']:
                if (other_gene['room_id'] == gene['room_id'] and
                    other_gene['day_of_week'] == gene['day_of_week'] and
                    other_gene['time_slot_id'] == gene['time_slot_id']):
                    return False
        
        # Check section conflict
        for i, other_gene in enumerate(chromosome.genes):
            if i != gene_index and other_gene['is_scheduled']:
                if (other_gene['section_id'] == gene['section_id'] and
                    other_gene['day_of_week'] == gene['day_of_week'] and
                    other_gene['time_slot_id'] == gene['time_slot_id']):
                    return False
        
        # Check teacher availability and workload for the candidate assignment
        teachers = [t for t in self.teachers if t.id in {gene.get('teacher_id'), gene.get('secondary_teacher_id')}]
        if teachers:
            duration_slots = gene.get('duration_slots', 1)
            session_slots = chromosome._get_session_slots(gene['time_slot_id'], duration_slots)
            if not session_slots:
                return False

            teacher_day_hours = {t.id: 0 for t in teachers}
            teacher_week_hours = {t.id: 0 for t in teachers}
            for i, other_gene in enumerate(chromosome.genes):
                if not other_gene['is_scheduled']:
                    continue

                other_duration = other_gene.get('duration_slots', 1)
                active_teacher_ids = [other_gene['teacher_id']]
                if other_gene.get('secondary_teacher_id'):
                    active_teacher_ids.append(other_gene['secondary_teacher_id'])

                for teacher_id in active_teacher_ids:
                    if teacher_id in teacher_day_hours:
                        if other_gene['day_of_week'] == gene['day_of_week']:
                            teacher_day_hours[teacher_id] += other_duration
                        teacher_week_hours[teacher_id] += other_duration

            for teacher in teachers:
                if teacher_day_hours[teacher.id] > (teacher.max_hours_per_day or 6):
                    return False
                if teacher_week_hours[teacher.id] > (teacher.max_hours_per_week or 20):
                    return False

            for slot_id in session_slots:
                slot = next((s for s in chromosome.time_slots if s.id == slot_id), None)
                if slot:
                    for teacher in teachers:
                        if not chromosome._teacher_is_available(teacher, gene['day_of_week'], slot):
                            return False

        return True
    
    def _is_slot_available_for_gene(self, chromosome: Chromosome, gene_index: int, day: str, slot_id: str, room_id: str) -> bool:
        """Check if a time slot is available for a gene (no teacher/room/section conflicts)"""
        gene = chromosome.genes[gene_index]
        
        # Check teacher availability
        teachers = [t for t in self.teachers if t.id in {gene.get('teacher_id'), gene.get('secondary_teacher_id')}]
        slot = next((s for s in self.time_slots if s.id == slot_id), None)
        if slot and teachers:
            for teacher in teachers:
                if not chromosome._teacher_is_available(teacher, day, slot):
                    return False
        
        # Check for conflicts with other genes
        duration_slots = gene.get('duration_slots', 1)
        session_slots = chromosome._get_session_slots(slot_id, duration_slots)
        
        for i, other_gene in enumerate(chromosome.genes):
            if i == gene_index or not other_gene['is_scheduled']:
                continue
            
            # Check teacher conflict
            other_teacher_ids = [other_gene['teacher_id']]
            if other_gene.get('secondary_teacher_id'):
                other_teacher_ids.append(other_gene['secondary_teacher_id'])
            
            gene_teacher_ids = [gene.get('teacher_id'), gene.get('secondary_teacher_id')]
            if any(tid in other_teacher_ids for tid in gene_teacher_ids if tid):
                other_session_slots = chromosome._get_session_slots(other_gene['time_slot_id'], other_gene.get('duration_slots', 1))
                if day == other_gene['day_of_week'] and any(sid in session_slots for sid in other_session_slots):
                    return False
            
            # Check room conflict
            if room_id == other_gene['room_id'] and day == other_gene['day_of_week'] and any(sid in session_slots for sid in other_session_slots):
                return False
            
            # Check section conflict
            if gene['section_id'] == other_gene['section_id'] and day == other_gene['day_of_week'] and any(sid in session_slots for sid in other_session_slots):
                return False
        
        return True
    
    def _is_room_available_for_gene(self, chromosome: Chromosome, gene_index: int, day: str, slot_id: str, room_id: str) -> bool:
        """Check if a room is available for a gene (no conflicts)"""
        gene = chromosome.genes[gene_index]
        
        duration_slots = gene.get('duration_slots', 1)
        session_slots = chromosome._get_session_slots(slot_id, duration_slots)
        
        for i, other_gene in enumerate(chromosome.genes):
            if i == gene_index or not other_gene['is_scheduled']:
                continue
            
            if room_id == other_gene['room_id'] and day == other_gene['day_of_week']:
                other_session_slots = chromosome._get_session_slots(other_gene['time_slot_id'], other_gene.get('duration_slots', 1))
                if any(sid in session_slots for sid in other_session_slots):
                    return False
        
        return True