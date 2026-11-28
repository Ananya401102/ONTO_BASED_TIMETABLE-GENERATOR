from app import create_app
from extensions import db
from models.db_models import Institution, Semester, Section, Subject, Teacher, Room, TimeSlot

app = create_app()
with app.app_context():
    print('institutions', Institution.query.count())
    for inst in Institution.query.all():
        print('inst', inst.id, inst.name, inst.code)
    print('semesters', Semester.query.count())
    for sem in Semester.query.all():
        print('sem', sem.id, sem.name, sem.semester_number, 'sections', len(sem.sections))
    print('sections', Section.query.count())
    print('subjects', Subject.query.count())
    print('teachers', Teacher.query.count())
    print('rooms', Room.query.count())
    print('timeslots', TimeSlot.query.count())
