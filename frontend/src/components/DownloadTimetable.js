import React, { useEffect, useRef, useState } from 'react';
import { FiDownload, FiFileText, FiFile, FiPrinter } from 'react-icons/fi';
import '../styles/dashboard.css';

const DownloadTimetable = ({
  onExcel, onPdf, onPrint,
  disabled = false,
  loading = { excel: false, pdf: false },
  label = 'Download Timetable',
}) => {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    const onDocClick = (e) => {
      if (ref.current && !ref.current.contains(e.target)) {
        setOpen(false);
      }
    };
    document.addEventListener('click', onDocClick);
    return () => document.removeEventListener('click', onDocClick);
  }, []);

  const anyLoading = loading.excel || loading.pdf;

  return (
    <div className="download-root" ref={ref}>
      <button
        type="button"
        className={`download-button ${disabled ? 'disabled' : ''}`}
        onClick={() => !disabled && setOpen((v) => !v)}
        aria-haspopup="true"
        aria-expanded={open}
      >
        {anyLoading ? 'Preparing...' : <><FiDownload /> {label}</>}
      </button>

      {open && (
        <div className="download-menu" role="menu">
          <button type="button" className="download-menu-item" onClick={() => { setOpen(false); onExcel && onExcel(); }} disabled={disabled || loading.excel}>
            <FiFileText /> Download as Excel
          </button>
          <button type="button" className="download-menu-item" onClick={() => { setOpen(false); onPdf && onPdf(); }} disabled={disabled || loading.pdf}>
            <FiFile /> Download as PDF
          </button>
          {onPrint ? (
            <button type="button" className="download-menu-item" onClick={() => { setOpen(false); onPrint && onPrint(); }}>
              <FiPrinter /> Print Timetable
            </button>
          ) : null}
        </div>
      )}
    </div>
  );
};

export default DownloadTimetable;
