"""
Parse Ontology_Timetable_Dataset.csv (likely XLSX) with ExcelTableParser and print summary
"""
from csv_handler.excel_table_parser import ExcelTableParser
import logging

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

path = r"c:\Users\gsinc\Downloads\Time_table\copy\Onto\Ontology_Timetable_Dataset.csv"

try:
    parsed = ExcelTableParser.parse_workbook(path)
    logger.info('Sheets:')
    for s in parsed.get('sheets', []):
        logger.info(f"  - {s['name']}: {s['row_count']} rows")
    logger.info('\nSubjects found: %d', len(parsed.get('subjects', [])))
    for subj in parsed.get('subjects', [])[:50]:
        logger.info(f"  - {subj.get('code')} | {subj.get('name')} | sem={subj.get('semester')} | hours={subj.get('hours_per_week')} | requires_lab={subj.get('requires_lab')}")
    logger.info('\nSchedule rows: %d', len(parsed.get('schedule_rows', [])))
    for r in parsed.get('schedule_rows', [])[:50]:
        logger.info(f"  - {r.get('section')} | {r.get('subject_code') or r.get('subject')} | {r.get('teacher')} | {r.get('room')} | {r.get('day')} {r.get('start_time')}-{r.get('end_time')}")
    logger.info('\nRooms: %d', len(parsed.get('rooms', [])))
    for room in parsed.get('rooms', []):
        logger.info(f"  - {room.get('room_number')} ({room.get('room_type')})")
    
    logger.info('\nParse warnings:')
    for w in parsed.get('warnings', []):
        logger.info('  - ' + str(w))
    logger.info('\nParse errors:')
    for e in parsed.get('errors', []):
        logger.info('  - ' + str(e))

except Exception as e:
    logger.error('Error parsing workbook: %s', e)
    import traceback
    traceback.print_exc()
