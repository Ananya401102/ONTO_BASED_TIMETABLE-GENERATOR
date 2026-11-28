from typing import Dict, List, Set
from models.db_models import ClassSession, Teacher, Room, TimeSlot, Section, Semester

class OntologyGraph:
    """
    Ontology knowledge graph representation
    Stores relationships and entities for constraint reasoning
    """
    
    def __init__(self):
        self.nodes = {}      # Entity nodes
        self.edges = {}      # Relationships
        self.constraints = []  # Ontology constraints
    
    def build_from_resources(self, class_sessions: List[ClassSession],
                            teachers: List[Teacher], rooms: List[Room],
                            time_slots: List[TimeSlot], semester: Semester):
        """
        ✅ BUILD ONTOLOGY GRAPH FROM DATABASE RESOURCES
        """
        
        # Add entity nodes
        for cls in class_sessions:
            self.add_node('class', cls.id, {
                'subject': cls.subject.name,
                'teacher': cls.teacher.user.email if cls.teacher else None,
                'section': cls.section.name,
                'room': cls.room.room_number if cls.room else None
            })
        
        for teacher in teachers:
            self.add_node('teacher', teacher.id, {
                'name': teacher.user.email,
                'max_hours_day': teacher.max_hours_per_day,
                'max_hours_week': teacher.max_hours_per_week,
                'on_leave': teacher.is_on_leave
            })
        
        for room in rooms:
            self.add_node('room', room.id, {
                'name': room.room_number,
                'capacity': room.capacity,
                'type': room.room_type
            })
        
        for slot in time_slots:
            self.add_node('timeslot', slot.id, {
                'start': str(slot.start_time),
                'end': str(slot.end_time)
            })
        
        # Add relationships
        for cls in class_sessions:
            if cls.teacher:
                self.add_edge('teaches', cls.teacher.id, cls.id)
            if cls.room:
                self.add_edge('uses_room', cls.id, cls.room.id)
            if cls.section:
                self.add_edge('for_section', cls.id, cls.section.id)
        
        # Define ontology constraints
        self._define_constraints()
    
    def add_node(self, node_type: str, node_id: str, attributes: Dict):
        """Add node to graph"""
        self.nodes[f"{node_type}:{node_id}"] = {
            'type': node_type,
            'id': node_id,
            'attributes': attributes
        }
    
    def add_edge(self, edge_type: str, from_id: str, to_id: str):
        """Add relationship edge"""
        key = f"{edge_type}:{from_id}-{to_id}"
        if key not in self.edges:
            self.edges[key] = {
                'type': edge_type,
                'from': from_id,
                'to': to_id
            }
    
    def _define_constraints(self):
        """
        ✅ DEFINE ONTOLOGY CONSTRAINTS AS RULES
        """
        self.constraints = [
            {
                'name': 'NoTeacherConflict',
                'type': 'hard',
                'rule': 'A teacher cannot teach multiple classes at the same time'
            },
            {
                'name': 'NoRoomConflict',
                'type': 'hard',
                'rule': 'A room cannot host multiple classes at the same time'
            },
            {
                'name': 'NoSectionConflict',
                'type': 'hard',
                'rule': 'A section cannot have multiple classes at the same time'
            },
            {
                'name': 'RoomCapacity',
                'type': 'hard',
                'rule': 'Room capacity must be >= section student count'
            },
            {
                'name': 'RoomTypeMatch',
                'type': 'hard',
                'rule': 'Lab subjects must use lab rooms'
            },
            {
                'name': 'TeacherAvailability',
                'type': 'hard',
                'rule': 'Teacher must not be on leave or marked unavailable'
            },
            {
                'name': 'TeacherMaxHoursDay',
                'type': 'soft',
                'rule': 'Teacher should not exceed max_hours_per_day'
            },
            {
                'name': 'TeacherMaxHoursWeek',
                'type': 'soft',
                'rule': 'Teacher should not exceed max_hours_per_week'
            },
            {
                'name': 'TeacherPreferences',
                'type': 'soft',
                'rule': 'Prefer teacher morning/evening preferences'
            },
            {
                'name': 'MinimizeGaps',
                'type': 'soft',
                'rule': 'Minimize gaps between classes'
            }
        ]
    
    def get_constraint_info(self) -> Dict:
        """Get constraint information"""
        hard = [c for c in self.constraints if c['type'] == 'hard']
        soft = [c for c in self.constraints if c['type'] == 'soft']
        
        return {
            'total_constraints': len(self.constraints),
            'hard_constraints': len(hard),
            'soft_constraints': len(soft),
            'constraints': self.constraints
        }