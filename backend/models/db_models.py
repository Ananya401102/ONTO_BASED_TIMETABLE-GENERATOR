from extensions import db
from datetime import datetime
from enum import Enum as PyEnum
import uuid

class Institution(db.Model):
    """Academic Institution"""
    __tablename__ = 'institutions'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(255), nullable=False, unique=True)
    code = db.Column(db.String(50), nullable=False, unique=True)
    email = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    users = db.relationship('User', back_populates='institution', cascade='all, delete-orphan')
    departments = db.relationship('Department', back_populates='institution', cascade='all, delete-orphan')
    semesters = db.relationship('Semester', back_populates='institution', cascade='all, delete-orphan')
    rooms = db.relationship('Room', back_populates='institution', cascade='all, delete-orphan')
    time_slots = db.relationship('TimeSlot', back_populates='institution', cascade='all, delete-orphan')
    timetables = db.relationship('Timetable', back_populates='institution', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Institution {self.name}>'

class User(db.Model):
    """User account"""
    __tablename__ = 'users'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    first_name = db.Column(db.String(100))
    last_name = db.Column(db.String(100))
    role = db.Column(db.String(20), default='teacher')  # admin, teacher
    is_active = db.Column(db.Boolean, default=True)
    must_change_password = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Add constraint for unique email per institution
    __table_args__ = (db.UniqueConstraint('institution_id', 'email', name='unique_email_per_institution'),)
    
    # Relationships
    institution = db.relationship('Institution', back_populates='users')
    teacher = db.relationship('Teacher', back_populates='user', uselist=False, cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<User {self.email}>'

class Department(db.Model):
    """Academic Department"""
    __tablename__ = 'departments'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    code = db.Column(db.String(50), nullable=False)
    head_name = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    __table_args__ = (db.UniqueConstraint('institution_id', 'code', name='unique_dept_code_per_institution'),)
    
    # Relationships
    institution = db.relationship('Institution', back_populates='departments')
    teachers = db.relationship('Teacher', back_populates='department', cascade='all, delete-orphan')
    subjects = db.relationship('Subject', back_populates='department', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Department {self.name}>'

class Teacher(db.Model):
    """Teacher/Faculty member"""
    __tablename__ = 'teachers'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey('users.id'), nullable=False)
    department_id = db.Column(db.String(36), db.ForeignKey('departments.id'), nullable=False)
    employee_id = db.Column(db.String(50), nullable=False)
    designation = db.Column(db.String(100))
    status = db.Column(db.String(20), default='ACTIVE', nullable=False)
    can_teach_theory = db.Column(db.Boolean, default=True, nullable=False)
    can_teach_lab = db.Column(db.Boolean, default=False, nullable=False)
    allowed_semester_numbers = db.Column(db.String(100))
    phone = db.Column(db.String(20))
    max_hours_per_day = db.Column(db.Integer, default=6)
    max_hours_per_week = db.Column(db.Integer, default=20)
    prefers_morning = db.Column(db.Boolean, default=True)
    prefers_evening = db.Column(db.Boolean, default=False)
    is_on_leave = db.Column(db.Boolean, default=False)
    leave_start_date = db.Column(db.Date)
    leave_end_date = db.Column(db.Date)
    is_available_for_substitute = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    __table_args__ = (db.UniqueConstraint('department_id', 'employee_id', name='unique_employee_per_dept'),)
    
    # Relationships
    user = db.relationship('User', back_populates='teacher')
    department = db.relationship('Department', back_populates='teachers')
    subjects = db.relationship('Subject', back_populates='teachers', secondary='teacher_subject')
    preferred_subjects = db.relationship('Subject', secondary='teacher_preferred_subject')
    unavailable_slots = db.relationship('UnavailableSlot', back_populates='teacher', cascade='all, delete-orphan')
    class_sessions = db.relationship('ClassSession', back_populates='teacher', foreign_keys='ClassSession.teacher_id', cascade='all, delete-orphan')
    secondary_class_sessions = db.relationship('ClassSession', back_populates='secondary_teacher', foreign_keys='ClassSession.secondary_teacher_id', cascade='all, delete-orphan')
    substitutions = db.relationship(
        'Substitution',
        back_populates='substitute_teacher',
        foreign_keys='Substitution.substitute_teacher_id'
    )
    substitution_requests = db.relationship(
        'Substitution',
        back_populates='original_teacher',
        foreign_keys='Substitution.original_teacher_id'
    )
    
    def __repr__(self):
        return f'<Teacher {self.user.email}>'

class Subject(db.Model):
    """Academic Subject/Course"""
    __tablename__ = 'subjects'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    department_id = db.Column(db.String(36), db.ForeignKey('departments.id'), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    code = db.Column(db.String(50), nullable=False)
    credits = db.Column(db.Integer, nullable=False)
    hours_per_week = db.Column(db.Integer, nullable=False)
    requires_lab = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    __table_args__ = (db.UniqueConstraint('department_id', 'code', name='unique_subject_code_per_dept'),)
    
    # Relationships
    department = db.relationship('Department', back_populates='subjects')
    teachers = db.relationship('Teacher', back_populates='subjects', secondary='teacher_subject')
    sections = db.relationship('Section', back_populates='subjects', secondary='section_subject')
    class_sessions = db.relationship('ClassSession', back_populates='subject', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Subject {self.code}>'

class Section(db.Model):
    """Class Section"""
    __tablename__ = 'sections'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    semester_id = db.Column(db.String(36), db.ForeignKey('semesters.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    student_count = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    semester = db.relationship('Semester', back_populates='sections')
    subjects = db.relationship('Subject', back_populates='sections', secondary='section_subject')
    class_sessions = db.relationship('ClassSession', back_populates='section', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Section {self.name}>'

class Semester(db.Model):
    """Academic Semester"""
    __tablename__ = 'semesters'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    semester_number = db.Column(db.Integer, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    institution = db.relationship('Institution', back_populates='semesters')
    sections = db.relationship('Section', back_populates='semester', cascade='all, delete-orphan')
    timetables = db.relationship('Timetable', back_populates='semester', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Semester {self.name}>'

class Room(db.Model):
    """Academic classroom/lab room"""
    __tablename__ = 'rooms'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    room_number = db.Column(db.String(50), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    room_type = db.Column(db.String(20), nullable=False)  # lecture, lab, seminar
    building = db.Column(db.String(100))
    floor = db.Column(db.Integer)
    has_projector = db.Column(db.Boolean, default=False)
    has_whiteboard = db.Column(db.Boolean, default=True)
    has_computers = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    __table_args__ = (db.UniqueConstraint('institution_id', 'room_number', 'room_type', name='unique_room_per_institution_and_type'),)
    
    # Relationships
    institution = db.relationship('Institution', back_populates='rooms')
    class_sessions = db.relationship('ClassSession', back_populates='room', cascade='all, delete-orphan')
    available_slots = db.relationship('RoomAvailability', back_populates='room', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Room {self.room_number}>'

class TimeSlot(db.Model):
    """Time slot for scheduling"""
    __tablename__ = 'time_slots'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False)
    slot_order = db.Column(db.Integer, nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    institution = db.relationship('Institution', back_populates='time_slots')
    class_sessions = db.relationship('ClassSession', back_populates='time_slot')
    
    def __repr__(self):
        return f'<TimeSlot {self.start_time}-{self.end_time}>'

class ClassSession(db.Model):
    """Individual class session"""
    __tablename__ = 'class_sessions'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    subject_id = db.Column(db.String(36), db.ForeignKey('subjects.id'), nullable=False)
    teacher_id = db.Column(db.String(36), db.ForeignKey('teachers.id'))
    secondary_teacher_id = db.Column(db.String(36), db.ForeignKey('teachers.id', name='fk_class_sessions_secondary_teacher_id'))
    section_id = db.Column(db.String(36), db.ForeignKey('sections.id'), nullable=False)
    room_id = db.Column(db.String(36), db.ForeignKey('rooms.id'))
    time_slot_id = db.Column(db.String(36), db.ForeignKey('time_slots.id'))
    day_of_week = db.Column(db.String(10))  # Monday-Sunday
    timetable_id = db.Column(db.String(36), db.ForeignKey('timetables.id'))
    is_scheduled = db.Column(db.Boolean, default=False)
    duration_slots = db.Column(db.Integer, default=1)
    batch = db.Column(db.String(10))  # e.g. A1/A2/B1/B2, carried through from the uploaded Batch column
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    subject = db.relationship('Subject', back_populates='class_sessions')
    teacher = db.relationship('Teacher', back_populates='class_sessions', foreign_keys=[teacher_id])
    secondary_teacher = db.relationship('Teacher', back_populates='secondary_class_sessions', foreign_keys=[secondary_teacher_id])
    section = db.relationship('Section', back_populates='class_sessions')
    room = db.relationship('Room', back_populates='class_sessions')
    time_slot = db.relationship('TimeSlot', back_populates='class_sessions')
    timetable = db.relationship('Timetable', back_populates='class_sessions')
    
    def __repr__(self):
        return f'<ClassSession {self.subject.code}>'

class UnavailableSlot(db.Model):
    """Teacher unavailable time slots"""
    __tablename__ = 'unavailable_slots'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    teacher_id = db.Column(db.String(36), db.ForeignKey('teachers.id'), nullable=False)
    day_of_week = db.Column(db.String(10), nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    reason = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    teacher = db.relationship('Teacher', back_populates='unavailable_slots')
    
    def __repr__(self):
        return f'<UnavailableSlot {self.teacher_id}>'

class RoomAvailability(db.Model):
    """Room availability"""
    __tablename__ = 'room_availability'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    room_id = db.Column(db.String(36), db.ForeignKey('rooms.id'), nullable=False)
    day_of_week = db.Column(db.String(10), nullable=False)
    is_available = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    room = db.relationship('Room', back_populates='available_slots')
    
    def __repr__(self):
        return f'<RoomAvailability {self.room_id}>'

class Timetable(db.Model):
    """Generated timetable"""
    __tablename__ = 'timetables'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False)
    semester_id = db.Column(db.String(36), db.ForeignKey('semesters.id'), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)
    solution_number = db.Column(db.Integer)  # 1st, 2nd, 3rd solution
    fitness_score = db.Column(db.Float)
    constraint_violations = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=False)
    generated_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    institution = db.relationship('Institution', back_populates='timetables')
    semester = db.relationship('Semester', back_populates='timetables')
    class_sessions = db.relationship('ClassSession', back_populates='timetable', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Timetable {self.name}>'

class Substitution(db.Model):
    """Teacher substitution records"""
    __tablename__ = 'substitutions'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    original_teacher_id = db.Column(db.String(36), db.ForeignKey('teachers.id'), nullable=False)
    substitute_teacher_id = db.Column(db.String(36), db.ForeignKey('teachers.id'), nullable=False)
    class_session_id = db.Column(db.String(36), db.ForeignKey('class_sessions.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    reason = db.Column(db.String(255))
    status = db.Column(db.String(20), default='pending')  # pending, approved, rejected
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    original_teacher = db.relationship(
        'Teacher',
        back_populates='substitution_requests',
        foreign_keys=[original_teacher_id]
    )
    substitute_teacher = db.relationship(
        'Teacher',
        back_populates='substitutions',
        foreign_keys=[substitute_teacher_id]
    )
    
    def __repr__(self):
        return f'<Substitution {self.id}>'

class CSVUploadLog(db.Model):
    """CSV upload logs for tracking"""
    __tablename__ = 'csv_upload_logs'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False)
    file_name = db.Column(db.String(255), nullable=False)
    file_type = db.Column(db.String(50), nullable=False)  # teachers, subjects, etc
    status = db.Column(db.String(20), default='pending')  # pending, success, failed
    record_count = db.Column(db.Integer, default=0)
    error_message = db.Column(db.Text)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def __repr__(self):
        return f'<CSVUploadLog {self.file_name}>'

class AuditLog(db.Model):
    """Security audit trail for privileged changes."""
    __tablename__ = 'audit_logs'

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    institution_id = db.Column(db.String(36), db.ForeignKey('institutions.id'), nullable=False)
    actor_user_id = db.Column(db.String(36), nullable=True)
    actor_role = db.Column(db.String(20))
    action = db.Column(db.String(80), nullable=False)
    target_type = db.Column(db.String(80), nullable=False)
    target_id = db.Column(db.String(36))
    summary = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f'<AuditLog {self.action} {self.target_type}:{self.target_id}>'

# Association table for teacher-subject
teacher_subject = db.Table(
    'teacher_subject',
    db.Column('teacher_id', db.String(36), db.ForeignKey('teachers.id'), primary_key=True),
    db.Column('subject_id', db.String(36), db.ForeignKey('subjects.id'), primary_key=True)
)

teacher_preferred_subject = db.Table(
    'teacher_preferred_subject',
    db.Column('teacher_id', db.String(36), db.ForeignKey('teachers.id'), primary_key=True),
    db.Column('subject_id', db.String(36), db.ForeignKey('subjects.id'), primary_key=True)
)

# Association table for section-subject
section_subject = db.Table(
    'section_subject',
    db.Column('section_id', db.String(36), db.ForeignKey('sections.id'), primary_key=True),
    db.Column('subject_id', db.String(36), db.ForeignKey('subjects.id'), primary_key=True)
)
