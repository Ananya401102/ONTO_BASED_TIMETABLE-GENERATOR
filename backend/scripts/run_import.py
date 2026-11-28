import sys
from pathlib import Path

# Ensure backend package root is on sys.path for local imports
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app
from csv_handler.unified_importer import UnifiedCSVImporter
from csv_handler.excel_table_parser import ExcelTableParser


def main():
    app = create_app('development')
    csv_path = Path(__file__).resolve().parents[2] / 'Ontology_Timetable_Dataset.csv'
    if not csv_path.exists():
        print('Dataset file not found:', csv_path)
        return
    # Detect file type: some workbooks are .xlsx but named .csv (zip signature PK)
    raw_bytes = csv_path.read_bytes()
    if raw_bytes.startswith(b'PK'):
        # treat as Excel workbook even if extension is .csv — write to temp .xlsx file
        import tempfile
        with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
            tmp.write(raw_bytes)
            tmp_path = tmp.name
        try:
            parsed = ExcelTableParser.parse_workbook(tmp_path)
        finally:
            try:
                os.remove(tmp_path)
            except Exception:
                pass
        if parsed.get('errors'):
            print('Excel parse errors:', parsed.get('message'))
            return
        if parsed.get('schedule_rows'):
            csv_content = ExcelTableParser._to_csv(parsed['schedule_rows'])
        elif parsed.get('schedule_plan', {}).get('sessions'):
            csv_content = ExcelTableParser._to_csv(parsed['schedule_plan']['sessions'])
        else:
            print('Excel workbook did not produce timetable sessions')
            return
    else:
        try:
            csv_content = csv_path.read_text(encoding='utf-8-sig')
        except UnicodeDecodeError:
            csv_content = csv_path.read_text(encoding='latin-1')

    with app.app_context():
        result = UnifiedCSVImporter.import_timetable_csv(
            institution_id='local-institution',
            institution_code='local',
            csv_content=csv_content,
        )
        print('Import result:')
        print(result)


if __name__ == '__main__':
    main()
