"""
Inspect Excel workbook sheets and print column names and sample rows.

Usage:
  python inspect_excel.py --workbook /path/to/Ontology_Timetable_Dataset.csv

This will handle files named .csv that actually contain XLSX bytes.
"""
import argparse
import os
import sys
import tempfile

from openpyxl import load_workbook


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


def first_non_empty_row(ws):
    for row in ws.iter_rows(values_only=True):
        if any(cell is not None for cell in row):
            return [str(cell).strip() if cell is not None else '' for cell in row]
    return []


def sample_rows(ws, n=10):
    out = []
    started = False
    for row in ws.iter_rows(values_only=True):
        if not started:
            if any(cell is not None for cell in row):
                started = True
                continue
            else:
                continue
        # now gather data rows
        if any(cell is not None for cell in row):
            out.append([cell for cell in row])
        if len(out) >= n:
            break
    return out


def inspect(path, targets):
    rp = real_workbook_path(path)
    wb = load_workbook(rp, data_only=True)
    print('Workbook sheets:', list(wb.sheetnames))
    for t in targets:
        if t in wb.sheetnames:
            ws = wb[t]
            header = first_non_empty_row(ws)
            rows = sample_rows(ws, n=10)
            print('\n--- Sheet:', t, '---')
            print('Header cols (first non-empty row):')
            for i, h in enumerate(header, start=1):
                print(f' {i}. {h}')
            print('\nSample rows:')
            for r in rows:
                print(' ', [str(x) if x is not None else '' for x in r])
        else:
            print('\n--- Sheet:', t, 'MISSING ---')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workbook', required=True)
    args = ap.parse_args()
    path = args.workbook
    if not os.path.exists(path):
        print('Workbook not found:', path)
        sys.exit(2)
    targets = [
        'batches', 'classrooms', 'faculty', 'faculty_availability', 'faculty_subject',
        'programs', 'room_availability', 'sections', 'semester_subjects', 'subjects', 'timetable_slots'
    ]
    inspect(path, targets)


if __name__ == '__main__':
    main()
