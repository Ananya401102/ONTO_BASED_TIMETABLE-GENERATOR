import sys
from pathlib import Path
import tempfile
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]

WB_XLSX = Path(__file__).resolve().parents[2] / 'Ontology_Timetable_Dataset.xlsx'
WB_CSV = Path(__file__).resolve().parents[2] / 'Ontology_Timetable_Dataset.csv'

def load_path():
    if WB_XLSX.exists():
        raw = WB_XLSX.read_bytes()
    elif WB_CSV.exists():
        raw = WB_CSV.read_bytes()
    else:
        print('Workbook not found')
        sys.exit(1)
    if raw.startswith(b'PK'):
        import tempfile
        tf = tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx')
        tf.write(raw)
        tf.close()
        return tf.name
    return str(WB_XLSX if WB_XLSX.exists() else WB_CSV)

def find_targets(targets):
    path = load_path()
    wb = load_workbook(path, data_only=True, read_only=True)
    results = {t: [] for t in targets}
    for sheet in wb.sheetnames:
        ws = wb[sheet]
        for r_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
            row_text = ' '.join(str(c).strip() for c in row if c is not None).lower()
            for t in targets:
                if t.lower() in row_text:
                    results[t].append({'sheet': sheet, 'row': r_idx, 'row_text': row_text})
    wb.close()
    return results

if __name__ == '__main__':
    targets = ['Data Structures & Applications', 'BCS304', 'Object Oriented Programming', 'BCS306A', 'Data Structures Laboratory', 'BCSL305', 'Data Visualization with Python', 'BCS358D']
    res = find_targets(targets)
    for t, hits in res.items():
        print(f"Target: {t} -> {len(hits)} hits")
        for h in hits:
            print(f" - Sheet={h['sheet']} Row={h['row']} Text='{h['row_text']}'")
