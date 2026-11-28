import csv
import io
from typing import List, Dict, Tuple
from datetime import datetime
from werkzeug.security import generate_password_hash
from models.db_models import (
    Teacher, Subject, Section, Semester, Room, TimeSlot,
    Department, User, Institution, CSVUploadLog, UnavailableSlot
)
from extensions import db
import uuid


class CSVUploader:
    """Handles CSV file uploads and processing"""
    
    @staticmethod
    def upload_teachers(institution_id: str, csv_content: str) -> Tuple[bool, str, int]:
        """Upload and parse teachers CSV"""
        try:
            reader = csv.DictReader(io.StringIO(csv_content))
            
            required_fields = ['employee_id', 'name', 'email', 'department_code', 'max_hours_per_day']
            
            # Validate headers
            if reader.fieldnames is None or not all(f in reader.fieldnames for f in required_fields):
                return False, "Missing required fields in CSV", 0
            
            count = 0
            for row in reader:
                # Find department
                dept = Department.query.filter_by(
                    institution_id=institution_id,
                    code=row['department_code']
                ).first()
                
                if not dept:
                    continue
                
                # Check if user exists
                user = User.query.filter_by(
                    institution_id=institution_id,
                    email=row['email']
                ).first()
                
                if not user:
                    # Create new user and teacher
                    user = User(
                        id=str(uuid.uuid4()),
                        institution_id=institution_id,
                        email=row['email'],
                        password_hash=generate_password_hash(row.get('password', 'ChangeMe123!')),
                        first_name=row['name'].split()[0] if row.get('name') else '',
                        last_name=' '.join(row['name'].split()[1:]) if row.get('name') else '',
                        role='teacher'
                    )
                    db.session.add(user)
                    db.session.flush()
                
                # Create or update teacher
                teacher = Teacher.query.filter_by(
                    user_id=user.id
                ).first()
                
                if not teacher:
                    teacher = Teacher(
                        id=str(uuid.uuid4()),
                        user_id=user.id,
                        department_id=dept.id,
                        employee_id=row['employee_id'],
                        max_hours_per_day=int(row.get('max_hours_per_day', 6)),
                        max_hours_per_week=int(row.get('max_hours_per_week', 20))
                    )
                    db.session.add(teacher)
                
                count += 1
            
            db.session.commit()
            return True, f"Uploaded {count} teachers", count
        
        except Exception as e:
            db.session.rollback()
            return False, str(e), 0

    @staticmethod
    def upload_departments(institution_id: str, csv_content: str) -> Tuple[bool, str, int]:
        """Upload and parse departments CSV"""
        try:
            reader = csv.DictReader(io.StringIO(csv_content))
            required_fields = ['code', 'name']

            if reader.fieldnames is None or not all(f in reader.fieldnames for f in required_fields):
                return False, "Missing required fields", 0

            count = 0
            for row in reader:
                existing = Department.query.filter_by(
                    institution_id=institution_id,
                    code=row['code']
                ).first()

                if existing:
                    continue

                department = Department(
                    id=str(uuid.uuid4()),
                    institution_id=institution_id,
                    code=row['code'],
                    name=row['name'],
                    head_name=row.get('head_name') or None,
                )
                db.session.add(department)
                count += 1

            db.session.commit()
            return True, f"Uploaded {count} departments", count
        except Exception as e:
            db.session.rollback()
            return False, str(e), 0
    
    @staticmethod
    def upload_subjects(institution_id: str, csv_content: str) -> Tuple[bool, str, int]:
        """Upload and parse subjects CSV"""
        try:
            reader = csv.DictReader(io.StringIO(csv_content))
            
            required_fields = ['code', 'name', 'credits', 'hours_per_week', 'department_code']
            
            if reader.fieldnames is None or not all(f in reader.fieldnames for f in required_fields):
                return False, "Missing required fields", 0
            
            count = 0
            for row in reader:
                dept = Department.query.filter_by(
                    institution_id=institution_id,
                    code=row['department_code']
                ).first()
                
                if not dept:
                    continue
                
                # Check if subject exists
                existing = Subject.query.filter_by(
                    department_id=dept.id,
                    code=row['code']
                ).first()
                
                if not existing:
                    subject = Subject(
                        id=str(uuid.uuid4()),
                        department_id=dept.id,
                        name=row['name'],
                        code=row['code'],
                        credits=int(row['credits']),
                        hours_per_week=int(row['hours_per_week']),
                        requires_lab=row.get('requires_lab', 'False').lower() == 'true'
                    )
                    db.session.add(subject)
                    count += 1
            
            db.session.commit()
            return True, f"Uploaded {count} subjects", count
        
        except Exception as e:
            db.session.rollback()
            return False, str(e), 0
    
    @staticmethod
    def upload_rooms(institution_id: str, csv_content: str) -> Tuple[bool, str, int]:
        """Upload and parse rooms CSV"""
        try:
            reader = csv.DictReader(io.StringIO(csv_content))
            
            required_fields = ['room_number', 'name', 'capacity', 'room_type']
            
            if reader.fieldnames is None or not all(f in reader.fieldnames for f in required_fields):
                return False, "Missing required fields", 0
            
            count = 0
            for row in reader:
                # Check if room exists
                existing = Room.query.filter_by(
                    institution_id=institution_id,
                    room_number=row['room_number']
                ).first()
                
                if not existing:
                    room = Room(
                        id=str(uuid.uuid4()),
                        institution_id=institution_id,
                        room_number=row['room_number'],
                        name=row['name'],
                        capacity=int(row['capacity']),
                        room_type=row['room_type'],  # lecture, lab, seminar
                        building=row.get('building'),
                        floor=int(row.get('floor', 0)),
                        has_projector=row.get('has_projector', 'False').lower() == 'true',
                        has_computers=row.get('has_computers', 'False').lower() == 'true'
                    )
                    db.session.add(room)
                    count += 1
            
            db.session.commit()
            return True, f"Uploaded {count} rooms", count
        
        except Exception as e:
            db.session.rollback()
            return False, str(e), 0
    
    @staticmethod
    def upload_time_slots(institution_id: str, csv_content: str) -> Tuple[bool, str, int]:
        """Upload and parse time slots CSV"""
        try:
            reader = csv.DictReader(io.StringIO(csv_content))
            
            required_fields = ['start_time', 'end_time', 'duration_minutes', 'slot_order']
            
            if reader.fieldnames is None or not all(f in reader.fieldnames for f in required_fields):
                return False, "Missing required fields", 0
            
            count = 0
            for idx, row in enumerate(reader):
                # Parse times
                start = datetime.strptime(row['start_time'], '%H:%M').time()
                end = datetime.strptime(row['end_time'], '%H:%M').time()
                
                # Check if slot exists
                existing = TimeSlot.query.filter_by(
                    institution_id=institution_id,
                    start_time=start,
                    end_time=end
                ).first()
                
                if not existing:
                    slot = TimeSlot(
                        id=str(uuid.uuid4()),
                        institution_id=institution_id,
                        start_time=start,
                        end_time=end,
                        duration_minutes=int(row['duration_minutes']),
                        slot_order=int(row.get('slot_order', idx + 1))
                    )
                    db.session.add(slot)
                    count += 1
            
            db.session.commit()
            return True, f"Uploaded {count} time slots", count
        
        except Exception as e:
            db.session.rollback()
            return False, str(e), 0

    @staticmethod
    def upload_semesters(institution_id: str, csv_content: str) -> Tuple[bool, str, int]:
        """Upload and parse semesters CSV"""
        try:
            reader = csv.DictReader(io.StringIO(csv_content))
            required_fields = ['name', 'semester_number', 'start_date', 'end_date']

            if reader.fieldnames is None or not all(f in reader.fieldnames for f in required_fields):
                return False, "Missing required fields", 0

            count = 0
            for row in reader:
                semester_number = int(row['semester_number'])
                existing = Semester.query.filter_by(
                    institution_id=institution_id,
                    semester_number=semester_number
                ).first()

                if existing:
                    continue

                semester = Semester(
                    id=str(uuid.uuid4()),
                    institution_id=institution_id,
                    name=row['name'],
                    semester_number=semester_number,
                    start_date=datetime.strptime(row['start_date'], '%Y-%m-%d').date(),
                    end_date=datetime.strptime(row['end_date'], '%Y-%m-%d').date(),
                    is_active=row.get('is_active', 'true').lower() == 'true'
                )
                db.session.add(semester)
                count += 1

            db.session.commit()
            return True, f"Uploaded {count} semesters", count
        except Exception as e:
            db.session.rollback()
            return False, str(e), 0

    @staticmethod
    def upload_sections(institution_id: str, csv_content: str) -> Tuple[bool, str, int]:
        """Upload and parse sections CSV"""
        try:
            reader = csv.DictReader(io.StringIO(csv_content))
            required_fields = ['name', 'student_count', 'semester_number']

            if reader.fieldnames is None or not all(f in reader.fieldnames for f in required_fields):
                return False, "Missing required fields", 0

            count = 0
            for row in reader:
                semester = Semester.query.filter_by(
                    institution_id=institution_id,
                    semester_number=int(row['semester_number'])
                ).first()

                if not semester:
                    continue

                existing = Section.query.filter_by(
                    semester_id=semester.id,
                    name=row['name']
                ).first()
                if existing:
                    continue

                section = Section(
                    id=str(uuid.uuid4()),
                    semester_id=semester.id,
                    name=row['name'],
                    student_count=int(row['student_count'])
                )
                db.session.add(section)
                count += 1

            db.session.commit()
            return True, f"Uploaded {count} sections", count
        except Exception as e:
            db.session.rollback()
            return False, str(e), 0
