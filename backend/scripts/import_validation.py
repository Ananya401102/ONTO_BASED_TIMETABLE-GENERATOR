import os
import sys
from pathlib import Path
import tempfile
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app
from csv_handler.excel_table_parser import ExcelTableParser
from models.db_models import Subject, Teacher, Section, Room, TimeSlot, RoomAvailability
from extensions import db

WORKBOOK = Path(__file__).resolve().parents[2] / 'Ontology_Timetable_Dataset.xlsx'
ALT_WORKBOOK = Path(__file__).resolve().parents[2] / 'Ontology_Timetable_Dataset.csv'

EXPECTED_SHEETS = [
    'batches', 'classrooms', 'faculty', 'faculty_availability', 'faculty_subject',
    'programs', 'room_availability', 'sections', 'semester_subjects', 'subjects', 'timetable_slots'
]


def load_workbook_path(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b'PK'):
        # write to temp .xlsx
        tf = tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx')
        tf.write(raw)
        tf.close()
        return tf.name
    return str(path)


def count_nonempty_rows(ws):
    count = 0
    for i, row in enumerate(ws.iter_rows(values_only=True), start=1):
        if any(cell not in (None, '') for cell in row):
            count += 1
    return count


def find_rows_containing(ws, targets):
    matches = []
    for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        for cell in row:
            if cell is None:
                continue
            text = str(cell).strip().lower()
            for targ in targets:
                if targ.lower() in text:
                    matches.append({'row': row_idx, 'sheet': ws.title, 'cell': text})
    return matches


def main():
    wb_path = None
    if WORKBOOK.exists():
        wb_path = load_workbook_path(WORKBOOK)
    elif ALT_WORKBOOK.exists():
        wb_path = load_workbook_path(ALT_WORKBOOK)
    else:
        print('Workbook not found:', WORKBOOK, 'or', ALT_WORKBOOK)
        return

    wb = load_workbook(wb_path, data_only=True, read_only=True)

    excel_counts = {}
    for sheet in EXPECTED_SHEETS:
        if sheet in wb.sheetnames:
            ws = wb[sheet]
            excel_counts[sheet] = count_nonempty_rows(ws)
        else:
            excel_counts[sheet] = 0

    # Search for DSA/OOPS/LAB rows across all sheets
    targets = ['Data Structures & Applications', 'Data Structures', 'Object Oriented Programming', 'OOPS', 'Data Visualization', 'Laboratory', 'Lab']
    found_matches = []
    for name in wb.sheetnames:
        ws = wb[name]
        found_matches.extend(find_rows_containing(ws, targets))

    # Query DB counts
    app = create_app('development')
    with app.app_context():
        db_counts = {
            'subjects': Subject.query.count(),
            'faculty': Teacher.query.count(),
            'sections': Section.query.count(),
            'classrooms': Room.query.count(),
            'timetable_slots': TimeSlot.query.count(),
            'room_availability': RoomAvailability.query.count(),
        }

        # Semester-subject mappings: count rows in section_subject association
        from sqlalchemy import text
        res = db.session.execute(text("SELECT count(*) FROM section_subject"))
        db_counts['semester_subjects'] = int(res.scalar() or 0)
        # faculty_subject mappings
        res2 = db.session.execute(text("SELECT count(*) FROM teacher_subject"))
        db_counts['faculty_subject'] = int(res2.scalar() or 0)

        # Print report
        print('\nEXCEL IMPORT VALIDATION REPORT')
        print('Workbook path:', wb_path)
        print('\nSheets read (presence):')
        for s in EXPECTED_SHEETS:
            print(f' - {s}: Excel rows = {excel_counts.get(s,0)}')

        print('\nDatabase counts:')
        for k, v in db_counts.items():
            print(f' - {k}: DB count = {v}')

        print('\nComparison results:')
        # Map expected sheet to DB key
        mapping = {
            'subjects': 'subjects',
            'faculty': 'faculty',
            'sections': 'sections',
            'classrooms': 'classrooms',
            'timetable_slots': 'timetable_slots',
            'room_availability': 'room_availability',
            'semester_subjects': 'semester_subjects',
            'faculty_subject': 'faculty_subject',
        }
        for sheet, dbkey in mapping.items():
            excel_n = excel_counts.get(sheet, 0)
            db_n = db_counts.get(dbkey, 0)
            status = 'PASS' if excel_n == db_n and excel_n > 0 else 'WARN' if excel_n > 0 and db_n > 0 else 'FAIL'
            print(f' - {sheet}: Excel={excel_n} DB={db_n} => {status}')

        print('\nRows matching target subjects (sample):')
        for m in found_matches[:50]:
            print(f" - Sheet={m['sheet']} Row={m['row']} Cell='{m['cell']}'")

        # Detailed checks for specific subject codes in DB
        codes = ['BCS304', 'BCS306A', 'BCSL305', 'BCS358D']
        print('\nSpecific subject presence in DB:')
        for code in codes:
            subj = Subject.query.filter(Subject.code.ilike(f'%{code}%')).all()
            print(f' - {code}: DB matches = {len(subj)}')
            for s in subj:
                print(f"    id={s.id} code={s.code} name={s.name} requires_lab={s.requires_lab}")

    wb.close()


if __name__ == '__main__':
    main()
