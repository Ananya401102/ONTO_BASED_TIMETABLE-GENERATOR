import os
import tempfile

import pytest
from openpyxl import Workbook

from csv_handler.excel_table_parser import ExcelParseError, ExcelTableParser


def test_excel_parser_collects_rows_from_multiple_sheets():
    workbook = Workbook()
    first_sheet = workbook.active
    first_sheet.title = 'Timetable A'
    first_sheet.append(['Department', 'Semester', 'Section', 'Teacher', 'Subject', 'Room', 'Day', 'Start Time', 'End Time'])
    first_sheet.append(['CSE', '3', 'A', 'Dr. Rao', 'DSA', '101', 'Monday', '09:00', '10:00'])

    second_sheet = workbook.create_sheet('Timetable B')
    second_sheet.append(['Department', 'Semester', 'Section', 'Teacher', 'Subject', 'Room', 'Day', 'Start Time', 'End Time'])
    second_sheet.append(['ISE', '4', 'B', 'Dr. Priya', 'DBMS', '205', 'Tuesday', '10:00', '11:00'])

    workbook.create_sheet('Empty Sheet')

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as handle:
        path = handle.name

    try:
        workbook.save(path)
        csv_text = ExcelTableParser.excel_to_csv_text(path)
        assert 'CSE' in csv_text and 'ISE' in csv_text
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except PermissionError:
                pass


def test_excel_parser_can_limit_import_to_selected_sheets():
    workbook = Workbook()
    first_sheet = workbook.active
    first_sheet.title = 'Timetable A'
    first_sheet.append(['Department', 'Semester', 'Section', 'Teacher', 'Subject', 'Room', 'Day', 'Start Time', 'End Time'])
    first_sheet.append(['CSE', '3', 'A', 'Dr. Rao', 'DSA', '101', 'Monday', '09:00', '10:00'])

    second_sheet = workbook.create_sheet('Timetable B')
    second_sheet.append(['Department', 'Semester', 'Section', 'Teacher', 'Subject', 'Room', 'Day', 'Start Time', 'End Time'])
    second_sheet.append(['ISE', '4', 'B', 'Dr. Priya', 'DBMS', '205', 'Tuesday', '10:00', '11:00'])

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as handle:
        path = handle.name

    try:
        workbook.save(path)
        parsed = ExcelTableParser.parse_workbook(path, selected_sheets=['Timetable B'])
        assert [sheet['name'] for sheet in parsed['sheets']] == ['Timetable B']
        assert parsed['schedule_plan']['summary']['total_sessions'] == 1

        csv_text = ExcelTableParser.excel_to_csv_text(path, selected_sheets=['Timetable B'])
        assert 'ISE' in csv_text
        assert 'CSE' not in csv_text
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except PermissionError:
                pass


def test_excel_parser_reports_missing_required_columns_with_sheet_names():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Roster'
    sheet.append(['Name', 'Email', 'Phone'])
    sheet.append(['Dr. Rao', 'rao@example.com', '12345'])

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as handle:
        path = handle.name

    try:
        workbook.save(path)
        with pytest.raises(ExcelParseError) as exc_info:
            ExcelTableParser.excel_to_csv_text(path)
        message = str(exc_info.value).lower()
        assert 'roster' in message
        assert 'department' in message
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except PermissionError:
                pass


def test_excel_parser_supports_mixed_multi_sheet_workbooks():
    workbook = Workbook()
    first_sheet = workbook.active
    first_sheet.title = 'Timetable A'
    first_sheet.append(['Department', 'Semester', 'Section', 'Teacher', 'Subject', 'Room', 'Day', 'Start Time', 'End Time'])
    first_sheet.append(['CSE', '3', 'A', 'Dr. Rao', 'DSA', '101', 'Monday', '09:00', '10:00'])

    second_sheet = workbook.create_sheet('Combined Dataset')
    second_sheet.append(['Teacher Name', 'Subject Name', 'Weekly Hours', 'Department', 'Semester', 'Classroom Name'])
    second_sheet.append(['Dr. Priya', 'DBMS', '3', 'ISE', '4', '205'])

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as handle:
        path = handle.name

    try:
        workbook.save(path)
        csv_text = ExcelTableParser.excel_to_csv_text(path)
        assert 'CSE' in csv_text
        assert 'ISE' in csv_text
        assert 'Dr. Priya' in csv_text
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except PermissionError:
                pass


def test_parser_detects_resource_sheets_and_builds_schedule_plan():
    workbook = Workbook()
    workbook.active.title = 'Teachers'
    workbook['Teachers'].append(['Teacher Name', 'Department', 'Email'])
    workbook['Teachers'].append(['Dr. Rao', 'CSE', 'rao@example.com'])

    subjects_sheet = workbook.create_sheet('Subjects')
    subjects_sheet.append(['Subject Name', 'Code', 'Department', 'Hours per Week', 'Lab'])
    subjects_sheet.append(['Data Structures', 'DSA', 'CSE', '3', 'No'])

    departments_sheet = workbook.create_sheet('Departments')
    departments_sheet.append(['Department', 'Code'])
    departments_sheet.append(['Computer Science', 'CSE'])

    sections_sheet = workbook.create_sheet('Sections')
    sections_sheet.append(['Section', 'Semester', 'Department'])
    sections_sheet.append(['A', '3', 'CSE'])

    rooms_sheet = workbook.create_sheet('Classrooms')
    rooms_sheet.append(['Room Number', 'Capacity', 'Room Type'])
    rooms_sheet.append(['101', '60', 'Lecture'])

    slots_sheet = workbook.create_sheet('Time Slots')
    slots_sheet.append(['Start Time', 'End Time', 'Slot Order'])
    slots_sheet.append(['09:00', '10:00', '1'])
    slots_sheet.append(['10:00', '11:00', '2'])

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as handle:
        path = handle.name

    try:
        workbook.save(path)
        parsed = ExcelTableParser.parse_workbook(path)
        assert parsed['teachers'][0]['name'] == 'Dr. Rao'
        assert parsed['subjects'][0]['name'] == 'Data Structures'
        assert parsed['sections'][0]['name'] == 'A'
        assert parsed['rooms'][0]['room_number'] == '101'

        plan = ExcelTableParser.build_schedule_plan(parsed)
        assert plan['sessions']
        assert plan['summary']['total_sessions'] >= 1
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except PermissionError:
                pass


def test_parser_detects_lab_subjects_by_type_and_uses_default_lab_room():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Subjects'
    sheet.append(['Subject Code', 'Subject Name', 'Semester', 'Department', 'Credits', 'Theory Hours', 'Lab Hours', 'Tutorial Hours', 'Hours Per Week', 'Type', 'Category'])
    sheet.append(['BCSL305', 'Data Structures Laboratory', 'Semester 3', 'CSE', '1', '0', '2', '0', '2', 'Lab', 'Core'])

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as handle:
        path = handle.name

    try:
        workbook.save(path)
        parsed = ExcelTableParser.parse_workbook(path)
        subject = parsed['subjects'][0]
        assert subject['name'] == 'Data Structures Laboratory'
        assert subject['code'] == 'BCSL305'
        assert subject['hours_per_week'] == '2'
        assert subject['requires_lab'].lower() == 'lab'
        assert any(room['room_type'] == 'lab' for room in parsed['rooms'])

        plan = ExcelTableParser.build_schedule_plan(parsed)
        assert plan['sessions']
        assert all(session['duration_slots'] == 2 for session in plan['sessions'])
        assert any(session['room'] and 'Lab' in session['room'] for session in plan['sessions'])
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except PermissionError:
                pass


def test_parser_merges_duplicate_subject_entries_by_code_and_preserves_subject_names():
    workbook = Workbook()
    subjects_sheet = workbook.active
    subjects_sheet.title = 'Subjects'
    subjects_sheet.append([
        'Subject_Code', 'Subject_Name', 'Semester', 'Department', 'Credits',
        'Theory_Hours', 'Lab_Hours', 'Tutorial_Hours', 'Hours_Per_Week', 'Type', 'Category'
    ])
    subjects_sheet.append([
        'BCS301', 'Mathematics for CSE', 'Semester 3', 'CSE', '4', '4', '0', '0', '4', 'Theory', 'Core'
    ])

    semester_sheet = workbook.create_sheet('Semester Subjects')
    semester_sheet.append(['Semester', 'Subject_Code', 'Mandatory'])
    semester_sheet.append(['3', 'BCS301', 'Yes'])

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as handle:
        path = handle.name

    try:
        workbook.save(path)
        parsed = ExcelTableParser.parse_workbook(path)
        assert len(parsed['subjects']) == 1
        assert parsed['subjects'][0]['code'] == 'BCS301'
        assert parsed['subjects'][0]['name'] == 'Mathematics for CSE'

        plan = parsed['schedule_plan']
        assert plan['sessions']
        assert all(session['subject_name'] == 'Mathematics for CSE' for session in plan['sessions'] if session['subject_code'] == 'BCS301')
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except PermissionError:
                pass
