import ExcelJS from 'exceljs';
import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';

const sanitizeFilenameSegment = (value) => String(value || 'All')
  .replace(/[^a-zA-Z0-9_-]/g, '_')
  .replace(/_+/g, '_')
  .replace(/^_+|_+$/g, '')
  .slice(0, 32) || 'All';

const formatDateLabel = (date) => new Date(date).toLocaleDateString(undefined, {
  year: 'numeric',
  month: 'long',
  day: 'numeric',
});

const formatDateForFilename = (date) => new Date(date).toISOString().split('T')[0];

const safeSheetName = (value, fallback) => {
  const cleaned = String(value || fallback || 'Sheet')
    .replace(/[\\/*?:[\]]/g, '-')
    .slice(0, 31);
  return cleaned || fallback || 'Sheet';
};

const buildSheetHeaderRows = (sheet, section, metadata) => {
  const institutionName = metadata.institutionName || 'Institution';
  const generatedOn = metadata.generatedOn || formatDateLabel(new Date());
  const titleRow = [`${institutionName} Timetable`];
  const subtitleRow = [`Department: ${section.departmentName}`];
  const detailsRow = [`Semester: ${section.semesterName} | Section: ${section.sectionName} | Generated: ${generatedOn}`];

  sheet.addRow(titleRow);
  sheet.mergeCells(1, 1, 1, section.timelineColumns.length + 1);
  sheet.getCell(1, 1).font = { bold: true, size: 14 };
  sheet.getCell(1, 1).alignment = { horizontal: 'center', vertical: 'middle' };

  sheet.addRow(subtitleRow);
  sheet.mergeCells(2, 1, 2, section.timelineColumns.length + 1);
  sheet.getCell(2, 1).font = { bold: true, size: 11 };
  sheet.getCell(2, 1).alignment = { horizontal: 'left', vertical: 'middle' };

  sheet.addRow(detailsRow);
  sheet.mergeCells(3, 1, 3, section.timelineColumns.length + 1);
  sheet.getCell(3, 1).font = { italic: true, size: 10 };
  sheet.getCell(3, 1).alignment = { horizontal: 'left', vertical: 'middle' };

  sheet.addRow([]);
};

const buildTableHeader = (sheet, section) => {
  const headerRow = ['Day / Time', ...section.timelineColumns.map((column) => {
    if (column.type === 'break') {
      return `${column.label} (${column.startTime} - ${column.endTime})`;
    }
    return column.label;
  })];

  const row = sheet.addRow(headerRow);
  row.eachCell((cell) => {
    cell.font = { bold: true };
    cell.alignment = { horizontal: 'center', vertical: 'middle', wrapText: true };
    cell.fill = {
      type: 'pattern',
      pattern: 'solid',
      fgColor: { argb: 'FFDBEAFE' },
    };
    cell.border = {
      top: { style: 'thin' },
      left: { style: 'thin' },
      bottom: { style: 'thin' },
      right: { style: 'thin' },
    };
  });
};

const createExcelWorksheet = (workbook, section, metadata) => {
  const sheetName = safeSheetName(`${section.departmentName}-${section.semesterName}-${section.sectionName}`, 'Timetable');
  const sheet = workbook.addWorksheet(sheetName, {
    views: [{ state: 'frozen', xSplit: 1, ySplit: 4 }],
  });

  const columns = [
    { width: 18 },
    ...section.timelineColumns.map(() => ({ width: 20 })),
  ];
  sheet.columns = columns;
  sheet.properties.defaultRowHeight = 26;
  sheet.pageSetup.orientation = 'landscape';
  sheet.pageSetup.fitToWidth = 1;

  buildSheetHeaderRows(sheet, section, metadata);
  buildTableHeader(sheet, section);

  section.grid.forEach((dayRow) => {
    const rowIndex = sheet.lastRow.number + 1;
    sheet.getCell(rowIndex, 1).value = dayRow.day;
    sheet.getCell(rowIndex, 1).alignment = { horizontal: 'left', vertical: 'top' };

    let skipUntilIndex = -1;

    dayRow.cells.forEach((cellSessions, columnIndex) => {
      if (columnIndex <= skipUntilIndex) {
        return;
      }

      const targetCell = sheet.getCell(rowIndex, columnIndex + 2);
      const columnDefinition = section.timelineColumns[columnIndex];

      if (columnDefinition.type === 'break') {
        targetCell.value = `${columnDefinition.label}\n${columnDefinition.startTime} - ${columnDefinition.endTime}`;
        targetCell.alignment = { horizontal: 'center', vertical: 'middle', wrapText: true };
        targetCell.fill = {
          type: 'pattern',
          pattern: 'solid',
          fgColor: { argb: 'FFE2E8F0' },
        };
        targetCell.font = { italic: true };
        targetCell.border = {
          top: { style: 'thin' },
          left: { style: 'thin' },
          bottom: { style: 'thin' },
          right: { style: 'thin' },
        };
        return;
      }

      if (!cellSessions || cellSessions.length === 0) {
        targetCell.value = '-';
        targetCell.alignment = { horizontal: 'center', vertical: 'middle' };
        targetCell.font = { color: { argb: 'FF64748B' } };
        targetCell.border = {
          top: { style: 'thin' },
          left: { style: 'thin' },
          bottom: { style: 'thin' },
          right: { style: 'thin' },
        };
        return;
      }

      const sessionText = cellSessions.map((session) => {
        const lines = [];
        // Add subject code and name
        if (session.subject_code && session.subject) {
          lines.push(`${session.subject_code} ${session.subject}`);
        } else {
          lines.push(session.subject_code || session.subject || 'Subject');
        }
        if (session.time_slot_display || session.time_slot) {
          lines.push(session.time_slot_display || session.time_slot);
        }
        if (session.teacher) {
          lines.push(session.teacher);
        }
        if (session.secondary_teacher) {
          lines.push(`Co-teacher: ${session.secondary_teacher}`);
        }
        return lines.join('\n');
      }).join('\n\n');

      targetCell.value = sessionText;
      targetCell.alignment = { horizontal: 'left', vertical: 'top', wrapText: true };
      targetCell.border = {
        top: { style: 'thin' },
        left: { style: 'thin' },
        bottom: { style: 'thin' },
        right: { style: 'thin' },
      };

      const sessionSpan = cellSessions[0]?.duration_slots || 1;
      if (sessionSpan > 1) {
        const mergeEnd = columnIndex + sessionSpan + 1;
        sheet.mergeCells(rowIndex, columnIndex + 2, rowIndex, mergeEnd);
        skipUntilIndex = columnIndex + sessionSpan - 1;
      }
    });
  });

  // Auto-size columns by measuring text lengths
  try {
    const colCount = sheet.columnCount || sheet.columns.length;
    for (let ci = 1; ci <= colCount; ci += 1) {
      let maxLen = 0;
      sheet.eachRow((row) => {
        const cell = row.getCell(ci);
        if (cell && cell.value) {
          const text = (typeof cell.value === 'string') ? cell.value : (cell.value.richText ? cell.value.richText.map(t => t.text).join('') : String(cell.value));
          maxLen = Math.max(maxLen, (text || '').toString().length);
        }
      });
      const width = Math.min(50, Math.max(12, Math.ceil(maxLen * 1.2)));
      try { sheet.getColumn(ci).width = width; } catch (e) { /* ignore */ }
    }
  } catch (e) {
    // ignore autosize errors
  }
};

const createPdfDocument = (sections, metadata) => {
  const dateLabel = metadata.generatedOn || formatDateLabel(new Date());
  const title = `${metadata.institutionName || 'Institution'} Timetable`;
  const doc = new jsPDF({ orientation: 'landscape', unit: 'pt', format: 'a4' });

  // Filter out empty sections (FIX: Don't create blank pages)
  const validSections = sections.filter(section => {
    // Check if section has any content
    if (!section.grid || section.grid.length === 0) return false;
    
    // Check if any day has any sessions
    return section.grid.some(dayRow => 
      dayRow.cells && dayRow.cells.some(cellSessions => cellSessions && cellSessions.length > 0)
    );
  });

  if (validSections.length === 0) {
    // If all sections are empty, just return empty PDF
    return doc;
  }

  const pages = validSections.map((section) => {
    const sectionTitle = `${title} - ${section.departmentName} ${section.semesterName} ${section.sectionName}`;
    const subtitle = `Generated: ${dateLabel}`;
    const body = [];
    const columnHeadings = ['Day / Time', ...section.timelineColumns.map((column) => (
      column.type === 'break'
        ? `${column.label} (${column.startTime} - ${column.endTime})`
        : column.label
    ))];

    section.grid.forEach((dayRow) => {
      const row = [{ content: dayRow.day, styles: { halign: 'left', valign: 'top' } }];
      let skipUntilIndex = -1;

      dayRow.cells.forEach((cellSessions, columnIndex) => {
        if (columnIndex <= skipUntilIndex) {
          return;
        }

        const columnDefinition = section.timelineColumns[columnIndex];
        if (columnDefinition.type === 'break') {
          row.push({
            content: `${columnDefinition.label}\n${columnDefinition.startTime} - ${columnDefinition.endTime}`,
            styles: { halign: 'center', valign: 'middle', fontStyle: 'italic' },
          });
          return;
        }

        if (!cellSessions || cellSessions.length === 0) {
          row.push({ content: '-', styles: { halign: 'center', valign: 'middle', textColor: 120 } });
          return;
        }

        const text = cellSessions.map((session) => {
          const lines = [];
          // NEW: Format as "CODE - Name" with code bold, name regular
          if (session.subject_code && session.subject) {
            lines.push(`${session.subject_code} - ${session.subject}`);
          } else {
            lines.push(session.subject_code || session.subject || 'Subject');
          }
          if (session.time_slot_display || session.time_slot) {
            lines.push(session.time_slot_display || session.time_slot);
          }
          if (session.teacher) {
            lines.push(session.teacher);
          }
          if (session.is_lab && session.room) {
            lines.push(session.room);
          }
          if (session.secondary_teacher) {
            lines.push(`Co-teacher: ${session.secondary_teacher}`);
          }
          if (session.is_lab && session.batch) {
            lines.push(`Batch: ${session.batch}`);
          }
          return lines.join('\n');
        }).join('\n\n');

        const span = cellSessions[0]?.duration_slots || 1;
        row.push({
          content: text,
          colSpan: span,
          styles: { halign: 'left', valign: 'top', fontSize: 9 },
        });

        if (span > 1) {
          skipUntilIndex = columnIndex + span - 1;
        }
      });

      body.push(row);
    });

    return {
      title: sectionTitle,
      subtitle,
      head: [columnHeadings],
      body,
    };
  });

  // Add pages to PDF - separate page for each section
  pages.forEach((page, pageIndex) => {
    if (pageIndex > 0) {
      doc.addPage();
    }

    autoTable(doc, {
      startY: 70,
      head: page.head,
      body: page.body,
      theme: 'grid',
      styles: {
        fontSize: 9,
        cellPadding: 6,
        overflow: 'linebreak',
        valign: 'top',
      },
      headStyles: {
        fillColor: [37, 99, 235],
        textColor: 255,
        halign: 'center',
      },
      columnStyles: {
        0: { cellWidth: 80 },
      },
      margin: { left: 40, right: 40, top: 80, bottom: 60 },
      pageBreak: 'auto',
      didDrawPage: (data) => {
        // Header
        doc.setFontSize(14);
        doc.text(page.title, 40, 40);
        doc.setFontSize(10);
        doc.text(page.subtitle, 40, 58);

        // Footer
        const pageInfo = doc.internal.getCurrentPageInfo();
        const pageCount = doc.internal.getNumberOfPages();
        doc.setFontSize(9);
        const footerY = doc.internal.pageSize.getHeight() - 30;
        doc.text(`Generated: ${dateLabel}`, 40, footerY);
        doc.text(`Page ${pageInfo.pageNumber} / ${pageCount}`, doc.internal.pageSize.getWidth() - 100, footerY);
      },
    });
  });

  return doc;
};

const downloadBlob = (blob, filename) => {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.URL.revokeObjectURL(url);
};

export const exportTimetableSectionsToExcel = async (sections, metadata = {}, filenameOverride) => {
  if (!sections || sections.length === 0) {
    throw new Error('No generated timetable data available for export.');
  }

  const workbook = new ExcelJS.Workbook();
  workbook.creator = 'Academic Timetable System';
  workbook.created = new Date();

  sections.forEach((section) => {
    createExcelWorksheet(workbook, section, metadata);
  });

  const buffer = await workbook.xlsx.writeBuffer();
  const blob = new Blob([buffer], {
    type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  });

  const firstSection = sections[0];
  const fileName = filenameOverride || `Timetable_${sanitizeFilenameSegment(firstSection.departmentName)}_${sanitizeFilenameSegment(firstSection.semesterName)}_${formatDateForFilename(new Date())}.xlsx`;
  downloadBlob(blob, fileName);
};

export const exportTimetableSectionsToPdf = async (sections, metadata = {}, filenameOverride) => {
  if (!sections || sections.length === 0) {
    throw new Error('No generated timetable data available for export.');
  }

  const doc = createPdfDocument(sections, metadata);
  const fileName = filenameOverride || `Timetable_${sanitizeFilenameSegment(sections[0].departmentName)}_${sanitizeFilenameSegment(sections[0].semesterName)}_${formatDateForFilename(new Date())}.pdf`;
  const blob = doc.output('blob');
  downloadBlob(blob, fileName);
};
