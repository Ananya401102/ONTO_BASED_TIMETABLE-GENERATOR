"""
Sheet-by-sheet importer preserving Excel IDs and relationships.

Usage: python backend/scripts/sheet_importer.py --workbook /path/to/Ontology_Timetable_Dataset.xlsx --dry-run

This script reads the workbook sheets and upserts rows into the DB using existing models.
It attempts to preserve provided codes/ids (subject codes, teacher ids, section names) and avoids duplicates.
"""
import argparse
import os
import sys
from contextlib import contextmanager

from openpyxl import load_workbook

# Ensure backend package is importable
HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from models.db_models import db, Subject, Teacher, Section, Room, Semester, TimeSlot, ClassSession
from app import create_app


def parse_sheet_rows(ws):
    rows = []
    for i, row in enumerate(ws.iter_rows(values_only=True), start=1):
        # skip empty rows and header guess
        if all(v is None for v in row):
            continue
        rows.append((i, list(row)))
    return rows


@contextmanager
def app_context(database_url=None):
    app = create_app()
    with app.app_context():
        yield


def upsert_subject(session, row):
    # Expected simple format: code name other cols
    code = (row[0] or '').strip().lower()
    name = (row[1] or '').strip() if len(row) > 1 else None
    if not code:
        return None
    subj = session.query(Subject).filter(Subject.code == code).one_or_none()
    if subj:
        updated = False
        if name and subj.name != name:
            subj.name = name
            updated = True
        if updated:
            session.add(subj)
    else:
        # assign department if available, set minimal required fields
        try:
            Department = __import__('models.db_models', fromlist=['Department']).Department
            dep = session.query(Department).first()
            dep_id = dep.id if dep is not None else None
        except Exception:
            dep_id = None
        subj = Subject(code=code, name=name or code, department_id=dep_id or None, credits=0, hours_per_week=0)
        session.add(subj)
    return subj


def upsert_teacher(session, row):
    # Expected: teacher_id, name, email...
    tid = (row[0] or '').strip().lower()
    name = (row[1] or '').strip() if len(row) > 1 else None
    if not tid:
        return None
    # map to User+Teacher with required fields
    User = __import__('models.db_models', fromlist=['User']).User
    Department = __import__('models.db_models', fromlist=['Department']).Department
    Institution = __import__('models.db_models', fromlist=['Institution']).Institution

    t = session.query(Teacher).filter(Teacher.employee_id == tid).one_or_none()
    if t:
        # update user name if present
        if name and t.user and getattr(t.user, 'first_name', None) != name:
            t.user.first_name = name
            session.add(t)
    else:
        inst = session.query(Institution).first()
        inst_id = inst.id if inst is not None else None
        # create minimal User
        user = User(institution_id=inst_id or None, email=f"{tid}@import.local", password_hash='imported')
        session.add(user)
        session.flush()
        dept = session.query(Department).first()
        dept_id = dept.id if dept is not None else None
        t = Teacher(user_id=user.id, department_id=dept_id or None, employee_id=tid)
        if name:
            user.first_name = name
        session.add(t)
    return t


def upsert_room(session, row):
    # Expected: room_code, capacity, type
    code = (row[0] or '').strip().lower()
    if not code:
        return None
    r = session.query(Room).filter(Room.room_number == code).one_or_none()
    if not r:
        Institution = __import__('models.db_models', fromlist=['Institution']).Institution
        inst = session.query(Institution).first()
        inst_id = inst.id if inst is not None else None
        r = Room(institution_id=inst_id or None, name=code, room_number=code, capacity=30, room_type='lecture')
        session.add(r)
    return r


def import_workbook(path, dry_run=True):
    # Support files that are named .csv but contain XLSX bytes (PK zip)
    real_path = path
    try:
        with open(path, 'rb') as fh:
            sig = fh.read(4)
            if sig == b'PK\x03\x04':
                # write to temp .xlsx
                import tempfile
                tf = tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx')
                fh.seek(0)
                data = fh.read()
                tf.write(data)
                tf.close()
                real_path = tf.name
    except Exception:
        real_path = path

    wb = load_workbook(filename=real_path, data_only=True)
    from flask import current_app
    sess = db.session
    report = {
        'subjects': 0,
        'teachers': 0,
        'rooms': 0,
        'sections': 0,
    }

    # Ensure minimal required records exist: institution, department, semester
    from datetime import date, timedelta
    try:
        Institution = __import__('models.db_models', fromlist=['Institution']).Institution
        Department = __import__('models.db_models', fromlist=['Department']).Department
        Semester = __import__('models.db_models', fromlist=['Semester']).Semester
        User = __import__('models.db_models', fromlist=['User']).User
    except Exception:
        Institution = Department = Semester = User = None

    default_institution = None
    default_dept = None
    default_sem = None
    if Institution is not None:
        default_institution = sess.query(Institution).first()
        if not default_institution:
            default_institution = Institution(name='Imported Institution', code='IMPORT', email='import@local')
            sess.add(default_institution)
            sess.flush()

        default_dept = sess.query(Department).filter(Department.institution_id == default_institution.id).first()
        if not default_dept:
            default_dept = Department(institution_id=default_institution.id, name='Imported Dept', code='IMP')
            sess.add(default_dept)
            sess.flush()

        default_sem = sess.query(Semester).filter(Semester.institution_id == default_institution.id).first()
        if not default_sem:
            today = date.today()
            default_sem = Semester(institution_id=default_institution.id, name='Imported Semester', semester_number=1, start_date=today, end_date=today + timedelta(days=120))
            sess.add(default_sem)
            sess.flush()

    # Subjects sheet
    if 'subjects' in wb.sheetnames:
        ws = wb['subjects']
        rows = parse_sheet_rows(ws)
        for idx, r in rows:
            try:
                subj = upsert_subject(sess, r)
                if subj:
                    report['subjects'] += 1
            except Exception:
                continue

    # Faculty sheet
    if 'faculty' in wb.sheetnames:
        ws = wb['faculty']
        rows = parse_sheet_rows(ws)
        for idx, r in rows:
            try:
                t = upsert_teacher(sess, r)
                if t:
                    report['teachers'] += 1
            except Exception:
                continue

    # Classrooms / rooms
    if 'classrooms' in wb.sheetnames:
        ws = wb['classrooms']
        rows = parse_sheet_rows(ws)
        for idx, r in rows:
            try:
                room = upsert_room(sess, r)
                if room:
                    report['rooms'] += 1
            except Exception:
                continue

    # Sections - simple upsert by name
    if 'sections' in wb.sheetnames:
        ws = wb['sections']
        rows = parse_sheet_rows(ws)
        for idx, r in rows:
            name = (r[0] or '').strip() if r else None
            if not name:
                continue
            s = sess.query(Section).filter(Section.name == name).one_or_none()
            if not s:
                sem_id = default_sem.id if 'default_sem' in locals() and default_sem is not None else None
                s = Section(semester_id=sem_id or None, name=name, student_count=0)
                sess.add(s)
                report['sections'] += 1

    if dry_run:
        sess.rollback()
    else:
        sess.commit()

    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workbook', required=True)
    ap.add_argument('--dry-run', action='store_true', default=True)
    args = ap.parse_args()

    if not os.path.exists(args.workbook):
        print('Workbook not found:', args.workbook)
        sys.exit(2)

    with app_context():
        report = import_workbook(args.workbook, dry_run=args.dry_run)
        print('Import report (dry-run=%s):' % args.dry_run)
        for k, v in report.items():
            print(' - %s: %s' % (k, v))


if __name__ == '__main__':
    main()
