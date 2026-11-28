"""
Generate a fixed Excel workbook with explicit per-section faculty_subject rows.

Heuristic used:
- For each semester_subject (semester, subject_code), gather all sections in that semester.
- For each subject, pick the top-preference faculty from original faculty_subject sheet
  where Preference == 'High' and Role matches (Lab/Theory) if possible; otherwise pick first available.
- Produce a new sheet `faculty_subject_explicit` with columns: Faculty_ID, Subject_Code, Semester, Section, Batch, Role, Preference, Experience_Years

Then save the new workbook as Ontology_Timetable_Dataset_fixed.xlsx in the repo root.
"""
import os
import sys
import tempfile
from openpyxl import load_workbook, Workbook

HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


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


def load_sheets(path):
    rp = real_workbook_path(path)
    wb = load_workbook(rp, data_only=True)
    data = {}
    for name in wb.sheetnames:
        ws = wb[name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header = [c.strip() if c is not None else '' for c in rows[0]]
        data[name] = [dict(zip(header, r)) for r in rows[1:]]
    return wb, data


def pick_teacher_for_subject(faculty_subject_rows, subject_code, role_preference=None):
    # Prefer exact role match and Preference 'High'
    candidates = [r for r in faculty_subject_rows if (r.get('Subject_Code') or '').strip() == subject_code]
    if not candidates:
        return None
    if role_preference:
        exact_role = [r for r in candidates if (r.get('Role') or '').strip().lower() == role_preference.lower() and (r.get('Preference') or '').strip().lower() == 'high']
        if exact_role:
            return exact_role[0]
        role_high = [r for r in candidates if (r.get('Role') or '').strip().lower() == role_preference.lower()]
        if role_high:
            return role_high[0]
    high = [r for r in candidates if (r.get('Preference') or '').strip().lower() == 'high']
    if high:
        return high[0]
    return candidates[0]


def generate_fixed(workbook_path, out_path):
    wb_orig, data = load_sheets(workbook_path)
    sections = data.get('sections', [])
    sem_subj = data.get('semester_subjects', [])
    faculty_subject = data.get('faculty_subject', [])
    # normalized sections by semester
    sections_by_sem = {}
    for s in sections:
        sem = str(s.get('Semester') or '').strip()
        sec_name = str(s.get('Section') or '').strip()
        batch = None
        # try to find batch from batches sheet
        sections_by_sem.setdefault(sem, []).append({'Section': sec_name, 'Section_ID': s.get('Section_ID')})

    # Build explicit rows
    explicit_rows = []
    for ss in sem_subj:
        sem = str(ss.get('Semester') or '').strip()
        subj_code = (ss.get('Subject_Code') or '').strip()
        # determine role: look up in subjects sheet
        subj_row = next((x for x in data.get('subjects', []) if (x.get('Subject_Code') or '').strip() == subj_code), {})
        subj_type = (subj_row.get('Type') or '').strip() if subj_row else ''
        role_pref = 'Lab' if subj_type.lower() == 'lab' else 'Theory'
        secs = sections_by_sem.get(sem, [])
        for s in secs:
            chosen = pick_teacher_for_subject(faculty_subject, subj_code, role_preference=role_pref)
            if chosen:
                explicit_rows.append({
                    'Faculty_ID': chosen.get('Faculty_ID'),
                    'Subject_Code': subj_code,
                    'Role': chosen.get('Role'),
                    'Preference': chosen.get('Preference'),
                    'Experience_Years': chosen.get('Experience_Years'),
                    'Semester': sem,
                    'Section': s['Section'],
                    'Batch': ''
                })

    # Create new workbook copy
    new_wb = Workbook()
    # copy sheets from original
    new_wb.remove(new_wb.active)
    for name in wb_orig.sheetnames:
        ws_old = wb_orig[name]
        ws_new = new_wb.create_sheet(title=name)
        for row in ws_old.iter_rows(values_only=True):
            ws_new.append(row)

    # add explicit faculty_subject sheet
    ws = new_wb.create_sheet(title='faculty_subject_explicit')
    hdr = ['Faculty_ID', 'Subject_Code', 'Role', 'Preference', 'Experience_Years', 'Semester', 'Section', 'Batch']
    ws.append(hdr)
    for r in explicit_rows:
        ws.append([r.get(c) for c in hdr])

    new_wb.save(out_path)


def main():
    orig = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'Ontology_Timetable_Dataset.csv'))
    out = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'Ontology_Timetable_Dataset_fixed.xlsx'))
    if not os.path.exists(orig):
        print('Original workbook not found at', orig)
        return
    generate_fixed(orig, out)
    print('Generated fixed workbook at', out)


if __name__ == '__main__':
    main()
