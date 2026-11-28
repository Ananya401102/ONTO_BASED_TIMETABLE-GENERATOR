import os
import tempfile

from openpyxl import Workbook

from csv_handler.excel_table_parser import ExcelTableParser


def test_parser_builds_sessions_from_related_resource_sheets():
    """Faculty/subject mapping workbooks are converted to upload-ready sessions."""
    workbook = Workbook()
    teachers = workbook.active
    teachers.title = 'teachers'
    teachers.append(['Faculty ID', 'Faculty Name', 'Initials'])
    teachers.append(['F001', 'Dr. Rao', 'DR'])

    mapping = workbook.create_sheet('teacher_subject_mapping')
    mapping.append(['Faculty ID', 'Subject Code', 'Role'])
    mapping.append(['F001', 'CS301', 'Theory'])

    workload = workbook.create_sheet('subject_workload')
    workload.append(['Subject Code', 'Hours/Week', 'Credits'])
    workload.append(['CS301', 3, 3])

    batches = workbook.create_sheet('batch_details')
    batches.append(['Department', 'Semester', 'Section', 'Batch'])
    batches.append(['CSE', 3, 'A', 'B1'])

    rooms = workbook.create_sheet('classrooms')
    rooms.append(['Room ID', 'Room Name', 'Room Type'])
    rooms.append(['R001', 'L3-13', 'Classroom'])

    with tempfile.NamedTemporaryFile(suffix='.xlsx', delete=False) as handle:
        path = handle.name
    try:
        workbook.save(path)
        parsed = ExcelTableParser.parse_workbook(path)
        assert parsed['errors'] == []
        assert parsed['subjects'][0]['code'] == 'CS301'
        assert parsed['subjects'][0]['teacher'] == 'Dr. Rao'
        assert parsed['schedule_plan']['sessions']
        assert parsed['schedule_plan']['sessions'][0]['room'] == 'L3-13'
    finally:
        if os.path.exists(path):
            try:
                os.remove(path)
            except PermissionError:
                # openpyxl can retain a read-only workbook handle on Windows.
                pass
