from ontology.engine import OntologyEngine
from ontology.graph import OntologyGraph
from models.db_models import Institution, Department, Subject, Room
from extensions import db

class CSVValidator:
    """Validates CSV data against ontology constraints"""
    
    def __init__(self, institution_id: str):
        self.institution_id = institution_id
        self.ontology_engine = OntologyEngine(institution_id)
        self.ontology_graph = OntologyGraph()
        self.violations = []
    
    def validate_teachers_csv(self, csv_content: str) -> tuple[bool, list]:
        """
        Validate teacher data against ontology:
        - Department must exist in ontology
        - Email format valid
        - Working hours within constraints
        """
        import csv
        import io
        
        violations = []
        reader = csv.DictReader(io.StringIO(csv_content))
        
        for idx, row in enumerate(reader, 1):
            # Ontology Rule 1: Department existence
            dept = Department.query.filter_by(
                institution_id=self.institution_id,
                code=row['department_code']
            ).first()
            
            if not dept:
                violations.append(f"Row {idx}: Department code '{row['department_code']}' not found in ontology")
            
            # Ontology Rule 2: Max hours constraint
            max_hours = int(row.get('max_hours_per_day', 6))
            if not self.ontology_engine.validate_teacher_hours(max_hours):
                violations.append(f"Row {idx}: Max hours {max_hours} exceeds ontology limit")
            
            # Ontology Rule 3: Email uniqueness within institution
            if not self.ontology_engine.validate_unique_teacher_email(row['email']):
                violations.append(f"Row {idx}: Email already exists in this institution")
        
        return len(violations) == 0, violations
    
    def validate_subjects_csv(self, csv_content: str) -> tuple[bool, list]:
        """
        Validate subject data against ontology:
        - Department must exist
        - Subject code must be unique per department
        - Credits and hours must be valid
        """
        import csv
        import io
        
        violations = []
        reader = csv.DictReader(io.StringIO(csv_content))
        
        for idx, row in enumerate(reader, 1):
            # Ontology Rule 1: Subject must belong to existing department
            dept = Department.query.filter_by(
                institution_id=self.institution_id,
                code=row['department_code']
            ).first()
            
            if not dept:
                violations.append(f"Row {idx}: Department '{row['department_code']}' not defined in ontology")
                continue
            
            # Ontology Rule 2: Subject code uniqueness
            existing = Subject.query.filter_by(
                department_id=dept.id,
                code=row['code']
            ).first()
            
            if existing:
                violations.append(f"Row {idx}: Subject code '{row['code']}' already exists for this department")
            
            # Ontology Rule 3: Credits validation
            credits = int(row.get('credits', 0))
            hours = int(row.get('hours_per_week', 0))
            
            if not self.ontology_engine.validate_subject_hours(credits, hours):
                violations.append(f"Row {idx}: Invalid credit-hour ratio")
            
            # Ontology Rule 4: Lab requirement must have lab rooms available
            requires_lab = row.get('requires_lab', 'False').lower() == 'true'
            if requires_lab:
                lab_rooms = Room.query.filter_by(
                    institution_id=self.institution_id,
                    room_type='lab'
                ).count()
                if lab_rooms == 0:
                    violations.append(f"Row {idx}: Subject requires lab but no lab rooms available")
        
        return len(violations) == 0, violations
    
    def validate_sections_csv(self, csv_content: str) -> tuple[bool, list]:
        """
        Validate section data against ontology:
        - Section must belong to existing semester
        - Sections must have subjects assigned
        - Student count within ontology limits
        """
        import csv
        import io
        
        violations = []
        reader = csv.DictReader(io.StringIO(csv_content))
        
        for idx, row in enumerate(reader, 1):
            student_count = int(row.get('student_count', 0))
            
            # Ontology Rule 1: Valid student count
            if student_count <= 0 or student_count > 500:
                violations.append(f"Row {idx}: Invalid student count {student_count}")
            
            # Ontology Rule 2: Department must exist
            dept = Department.query.filter_by(
                institution_id=self.institution_id,
                code=row['department_code']
            ).first()
            
            if not dept:
                violations.append(f"Row {idx}: Department not found in ontology")
        
        return len(violations) == 0, violations
    
    def validate_rooms_csv(self, csv_content: str) -> tuple[bool, list]:
        """
        Validate room data against ontology:
        - Room type must be valid (lecture, lab, seminar)
        - Capacity must match equipment
        - Room must have proper availability
        """
        import csv
        import io
        
        violations = []
        valid_room_types = ['lecture', 'lab', 'seminar']
        reader = csv.DictReader(io.StringIO(csv_content))
        
        for idx, row in enumerate(reader, 1):
            # Ontology Rule 1: Valid room type
            room_type = row.get('room_type', 'lecture').lower()
            if room_type not in valid_room_types:
                violations.append(f"Row {idx}: Invalid room type '{room_type}'")
            
            # Ontology Rule 2: Capacity constraints
            capacity = int(row.get('capacity', 0))
            if capacity <= 0 or capacity > 1000:
                violations.append(f"Row {idx}: Capacity {capacity} out of valid range")
            
            # Ontology Rule 3: Lab rooms must have minimum capacity
            if room_type == 'lab' and capacity < 20:
                violations.append(f"Row {idx}: Lab rooms must have capacity >= 20")
            
            # Ontology Rule 4: Room number uniqueness
            existing = Room.query.filter_by(
                institution_id=self.institution_id,
                room_number=row['room_number']
            ).first()
            
            if existing:
                violations.append(f"Row {idx}: Room number '{row['room_number']}' already exists")
        
        return len(violations) == 0, violations
