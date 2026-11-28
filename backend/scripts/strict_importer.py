"""
Strict sheet-by-sheet importer.

Persists subjects, faculty (users+teachers), sections, semesters, rooms, room_availability,
semester_subjects -> section_subject associations, faculty_subject -> teacher_subject associations.

Produces IMPORT SUMMARY and per-section diagnostics (Semester 3 sections A/B/C).

Usage:
  python strict_importer.py --workbook /path/to/Ontology_Timetable_Dataset.csv

This will commit changes to the DB.
"""
import argparse
import os
import sys
import tempfile
from openpyxl import load_workbook

# Make backend importable
HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from app import create_app
from models.db_models import (
    db, Institution, Department, Semester, Subject, Teacher, User, Section,
    Room, RoomAvailability, TimeSlot, teacher_subject, section_subject
)


def real_workbook_path(path):
    try:
        with open(path, 'rb') as fh:
            sig = fh.read(4)
            if sig == b'PK\x03\x04':
                tf = tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx')
                fh.seek(0)
                tf.write(fh.read())
                tf.close()
                return tf.name
    except Exception:
        pass
    return path


def parse_rows(ws):
    rows = []
    for row in ws.iter_rows(values_only=True):
        if all(cell is None for cell in row):
            continue
        rows.append([cell for cell in row])
    return rows


def get_or_create_institution(sess):
    inst = sess.query(Institution).first()
    if not inst:
        inst = Institution(name='Imported Institution', code='IMPORT', email='import@local')
        sess.add(inst)
        sess.flush()
    return inst


def get_or_create_department(sess, code='CSE'):
    dep = sess.query(Department).filter(Department.code == code).first()
    inst = sess.query(Institution).first()
    inst_id = inst.id if inst else None
    if not dep:
        dep = Department(institution_id=inst_id, name='Imported Dept', code=code)
        sess.add(dep)
        sess.flush()
    return dep


def get_or_create_semester(sess, sem_number):
    # find by semester_number
    sem = sess.query(Semester).filter(Semester.semester_number == int(sem_number)).first()
    if not sem:
        from datetime import date, timedelta
        inst = sess.query(Institution).first()
        inst_id = inst.id if inst else None
        today = date.today()
        sem = Semester(institution_id=inst_id, name=f'Sem {sem_number}', semester_number=int(sem_number), start_date=today, end_date=today)
        sess.add(sem)
        sess.flush()
    return sem


def import_strict(path):
    rp = real_workbook_path(path)
    wb = load_workbook(rp, data_only=True)
    sess = db.session

    inst = get_or_create_institution(sess)
    dep = get_or_create_department(sess, code='CSE')

    report = {}

    # Subjects
    if 'subjects' in wb.sheetnames:
        rows = parse_rows(wb['subjects'])
        hdr = [c.strip() for c in rows[0]]
        report['subjects_excel'] = len(rows) - 1
        for r in rows[1:]:
            data = dict(zip(hdr, r))
            code = (data.get('Subject_Code') or '').strip()
            name = data.get('Subject_Name') or code
            sem_text = data.get('Semester') or ''
            sem_number = ''.join(ch for ch in str(sem_text) if ch.isdigit()) or '0'
            sub = sess.query(Subject).filter(Subject.code == code).first()
            requires_lab = (str(data.get('Type') or '').lower().strip() == 'lab') or (str(data.get('Lab_Hours') or '').strip() not in ('', '0'))
            if not sub:
                # need department_id
                sub = Subject(code=code, name=name, department_id=dep.id, credits=int(data.get('Credits') or 0), hours_per_week=int(data.get('Hours_Per_Week') or 0), requires_lab=requires_lab)
                sess.add(sub)
        sess.flush()
        report['subjects_db'] = sess.query(Subject).count()
    else:
        report['subjects_excel'] = 0
        report['subjects_db'] = sess.query(Subject).count()

    # Faculty -> create User+Teacher
    if 'faculty' in wb.sheetnames:
        rows = parse_rows(wb['faculty'])
        hdr = [c.strip() for c in rows[0]]
        report['faculty_excel'] = len(rows) - 1
        for r in rows[1:]:
            data = dict(zip(hdr, r))
            fid = (data.get('Faculty_ID') or '').strip()
            name = data.get('Faculty_Name') or fid
            email = data.get('Email') or f'{fid.lower()}@import.local'
            existing = sess.query(Teacher).filter(Teacher.employee_id == fid).first()
            if not existing:
                # find or create User
                existing_user = sess.query(User).filter(User.institution_id == inst.id, User.email == email).first()
                if existing_user:
                    user = existing_user
                else:
                    user = User(institution_id=inst.id, email=email, password_hash='imported')
                    sess.add(user)
                    sess.flush()
                teacher = Teacher(user_id=user.id, department_id=dep.id, employee_id=fid)
                sess.add(teacher)
        sess.flush()
        report['faculty_db'] = sess.query(Teacher).count()
    else:
        report['faculty_excel'] = 0
        report['faculty_db'] = sess.query(Teacher).count()

    # Classrooms -> Rooms
    if 'classrooms' in wb.sheetnames:
        rows = parse_rows(wb['classrooms'])
        hdr = [c.strip() for c in rows[0]]
        report['classrooms_excel'] = len(rows) - 1
        for r in rows[1:]:
            data = dict(zip(hdr, r))
            rid = (data.get('Room_ID') or '').strip()
            room_number = (data.get('Room_Number') or '').strip()
            room_type = (data.get('Room_Type') or '').strip().lower()
            if not room_type:
                room_type = 'lecture'
            cap = int((data.get('Capacity') or 0) or 0)
            existing = sess.query(Room).filter(
                Room.institution_id == inst.id,
                Room.room_number == room_number,
                Room.room_type == room_type,
            ).first()
            if not existing:
                room = Room(
                    institution_id=inst.id,
                    name=(data.get('Room_Name') or room_number) if room_type == 'lecture' else f"{room_number} ({room_type.title()})",
                    room_number=room_number,
                    capacity=cap,
                    room_type=room_type,
                )
                sess.add(room)
        sess.flush()
        report['classrooms_db'] = sess.query(Room).count()
    else:
        report['classrooms_excel'] = 0
        report['classrooms_db'] = sess.query(Room).count()

    # Room availability
    if 'room_availability' in wb.sheetnames:
        rows = parse_rows(wb['room_availability'])
        hdr = [c.strip() for c in rows[0]]
        report['room_availability_excel'] = len(rows) - 1
        for r in rows[1:]:
            data = dict(zip(hdr, r))
            room_number = (data.get('Room_ID') or '').strip()
            room_type = (data.get('Room_Type') or '').strip().lower() or 'lecture'
            room = sess.query(Room).filter(
                Room.institution_id == inst.id,
                Room.room_number == room_number,
                Room.room_type == room_type,
            ).first()
            if room:
                ra = RoomAvailability(room_id=room.id, day_of_week=data.get('Day') or '', is_available=(str(data.get('Status') or '').lower() == 'available'))
                sess.add(ra)
        sess.flush()
        report['room_availability_db'] = sess.query(RoomAvailability).count()
    else:
        report['room_availability_excel'] = 0
        report['room_availability_db'] = sess.query(RoomAvailability).count()

    # Sections
    if 'sections' in wb.sheetnames:
        rows = parse_rows(wb['sections'])
        hdr = [c.strip() for c in rows[0]]
        report['sections_excel'] = len(rows) - 1
        for r in rows[1:]:
            data = dict(zip(hdr, r))
            sec_id = (data.get('Section_ID') or '').strip()
            sem_no = data.get('Semester')
            section_name = (data.get('Section') or '').strip()
            strength = int((data.get('Strength') or 0) or 0)
            sem = get_or_create_semester(sess, sem_no)
            existing = sess.query(Section).filter(Section.name == section_name, Section.semester_id == sem.id).first()
            if not existing:
                s = Section(semester_id=sem.id, name=section_name, student_count=strength)
                sess.add(s)
        sess.flush()
        report['sections_db'] = sess.query(Section).count()
    else:
        report['sections_excel'] = 0
        report['sections_db'] = sess.query(Section).count()

    # Semester_subjects -> map to section_subject for all sections in that semester
    if 'semester_subjects' in wb.sheetnames:
        rows = parse_rows(wb['semester_subjects'])
        hdr = [c.strip() for c in rows[0]]
        report['semester_subjects_excel'] = len(rows) - 1
        for r in rows[1:]:
            data = dict(zip(hdr, r))
            sem_no = data.get('Semester')
            subj_code = (data.get('Subject_Code') or '').strip()
            sem = get_or_create_semester(sess, sem_no)
            subj = sess.query(Subject).filter(Subject.code == subj_code).first()
            if subj:
                # associate with every section in this semester
                sections = sess.query(Section).filter(Section.semester_id == sem.id).all()
                for s in sections:
                    exists = sess.execute(section_subject.select().where(section_subject.c.section_id == s.id).where(section_subject.c.subject_id == subj.id)).first()
                    if not exists:
                        sess.execute(section_subject.insert().values(section_id=s.id, subject_id=subj.id))
        sess.flush()
        # Count semester_subject mappings as number of section_subject rows
        report['semester_subjects_db'] = sess.execute(section_subject.select()).rowcount
    else:
        report['semester_subjects_excel'] = 0
        report['semester_subjects_db'] = 0

    # Faculty_subject -> teacher_subject associations (global)
    if 'faculty_subject' in wb.sheetnames:
        rows = parse_rows(wb['faculty_subject'])
        hdr = [c.strip() for c in rows[0]]
        report['faculty_subject_excel'] = len(rows) - 1
        for r in rows[1:]:
            data = dict(zip(hdr, r))
            fid = (data.get('Faculty_ID') or '').strip()
            subj_code = (data.get('Subject_Code') or '').strip()
            teacher = sess.query(Teacher).filter(Teacher.employee_id == fid).first()
            subj = sess.query(Subject).filter(Subject.code == subj_code).first()
            if teacher and subj:
                exists = sess.execute(teacher_subject.select().where(teacher_subject.c.teacher_id == teacher.id).where(teacher_subject.c.subject_id == subj.id)).first()
                if not exists:
                    sess.execute(teacher_subject.insert().values(teacher_id=teacher.id, subject_id=subj.id))
        sess.flush()
        # report count
        report['faculty_subject_db'] = sess.execute(teacher_subject.select()).rowcount
    else:
        report['faculty_subject_excel'] = 0
        report['faculty_subject_db'] = 0

    sess.commit()

    return wb, report


def diagnostics(sess):
    out = []
    # For Semester 3, list Sections and their subjects and teacher mappings
    sem = sess.query(Semester).filter(Semester.semester_number == 3).first()
    if not sem:
        return 'No Semester 3 found'
    sections = sess.query(Section).filter(Section.semester_id == sem.id).all()
    for s in sections:
        row = {'section': s.name, 'subjects': []}
        # find subject ids
        res = sess.execute(section_subject.select().where(section_subject.c.section_id == s.id)).all()
        for rec in res:
            subj = sess.query(Subject).get(rec.subject_id)
            teachers = sess.execute(teacher_subject.select().where(teacher_subject.c.subject_id == subj.id)).all()
            teacher_names = []
            for trow in teachers:
                t = sess.query(Teacher).get(trow.teacher_id)
                # map to user name if available
                u = sess.query(User).get(t.user_id) if t else None
                teacher_names.append((t.employee_id if t else None, (u.first_name + ' ' + (u.last_name or '')) if u and getattr(u, 'first_name', None) else None))
            row['subjects'].append({'code': subj.code, 'name': subj.name, 'requires_lab': subj.requires_lab, 'teachers': teacher_names or []})
        out.append(row)
    return out


def print_report(wb, report):
    print('\n========== IMPORT SUMMARY ===========')
    for k in ['subjects', 'faculty', 'sections', 'semester_subjects', 'faculty_subject', 'classrooms', 'room_availability']:
        ex = report.get(f'{k}_excel', 'n/a')
        dbv = report.get(f'{k}_db', 'n/a')
        print(f'{k}: Excel={ex}  DB={dbv}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workbook', required=True)
    args = ap.parse_args()
    path = args.workbook
    if not os.path.exists(path):
        print('Workbook not found:', path)
        sys.exit(2)

    app = create_app()
    with app.app_context():
        wb, report = import_strict(path)
        print_report(wb, report)
        sess = db.session
        diag = diagnostics(sess)
        print('\n========== SEMESTER 3 DIAGNOSTICS ===========')
        if isinstance(diag, str):
            print(diag)
        else:
            for s in diag:
                print('\nSection:', s['section'])
                print(' Subjects:')
                for sub in s['subjects']:
                    teacher_list = sub['teachers']
                    if teacher_list:
                        teachers_str = ', '.join([f"{t[0]} ({t[1]})" for t in teacher_list])
                    else:
                        teachers_str = 'MISSING FACULTY MAPPING'
                    print(f"  {sub['code']} | {sub['name']} | Lab={sub['requires_lab']} | Teachers: {teachers_str}")
        # root cause provisional
        print('\n========== ROOT CAUSE ===========')
        print('Imported faculty_subject sheet contains only Faculty_ID and Subject_Code (no semester/section/batch).')
        print('Therefore per-section teacher mappings are not present in the workbook and must be supplied separately (or marked missing).')


if __name__ == '__main__':
    main()
