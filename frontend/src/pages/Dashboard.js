import React, { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  FiActivity,
  FiAlertTriangle,
  FiBell,
  FiBookOpen,
  FiCalendar,
  FiChevronRight,
  FiClock,
  FiDatabase,
  FiDownload,
  FiGrid,
  FiHome,
  FiLayers,
  FiLogOut,
  FiMoon,
  FiSettings,
  FiSun,
  FiUploadCloud,
  FiFileText,
  FiFile,
  FiUsers,
  FiUser,
  FiBriefcase,
  FiMail,
  FiPhone,
  FiTrendingUp,
} from 'react-icons/fi';

import { apiFetch, clearAuth, getStoredUser } from '../lib/api';
import { exportTimetableSectionsToExcel, exportTimetableSectionsToPdf } from '../lib/exportTimetable';
import Modal from '../components/Modal';
import DownloadTimetable from '../components/DownloadTimetable';
import NotificationCenter from '../components/NotificationCenter';
import UserDetailsModal from '../components/UserDetailsModal';
import RoomDetailsModal from '../components/RoomDetailsModal';
import '../styles/dashboard.css';

const initialStats = {
  totalDepartments: 0,
  totalTeachers: 0,
  totalSections: 0,
  totalTimetables: 0,
};

const initialUserForm = {
  first_name: '',
  last_name: '',
  email: '',
  password: '',
  role: 'teacher',
};

const initialRoomForm = {
  name: '',
  room_number: '',
  capacity: '',
  room_type: 'lecture',
  building: '',
  floor: '',
  has_projector: false,
  has_whiteboard: true,
  has_computers: false,
};

const initialTimeSlotForm = {
  start_time: '',
  end_time: '',
  duration_minutes: '',
  slot_order: '',
};

const initialFilters = {
  dept: '',
  sem: '',
  section: '',
};

const initialTeacherFilters = {
  search: '',
  department: '',
  subject: '',
  semester: '',
  mode: '',
};

const initialLabFilters = {
  search: '',
  room: '',
  batch: '',
  subject: '',
  semester: '',
  section: '',
  teacher: '',
};

const USERS_PAGE_SIZE = 8;
const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const timetableDayOrder = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'];
const chartPalette = ['#2563eb', '#7c3aed', '#06b6d4', '#10b981', '#f59e0b', '#ef4444'];
const fixedTimelineColumns = [
  { type: 'slot', key: 'slot-09:00-10:00', label: '09:00 - 10:00', slot: '09:00 - 10:00', startTime: '09:00', endTime: '10:00' },
  { type: 'slot', key: 'slot-10:00-11:00', label: '10:00 - 11:00', slot: '10:00 - 11:00', startTime: '10:00', endTime: '11:00' },
  { type: 'break', key: 'break-11:00-11:20', label: 'Short Break', startTime: '11:00', endTime: '11:20' },
  { type: 'slot', key: 'slot-11:20-12:20', label: '11:20 - 12:20', slot: '11:20 - 12:20', startTime: '11:20', endTime: '12:20' },
  { type: 'slot', key: 'slot-12:20-13:20', label: '12:20 - 13:20', slot: '12:20 - 13:20', startTime: '12:20', endTime: '13:20' },
  { type: 'break', key: 'break-13:20-14:00', label: 'Lunch Break', startTime: '13:20', endTime: '14:00' },
  { type: 'slot', key: 'slot-14:00-15:00', label: '14:00 - 15:00', slot: '14:00 - 15:00', startTime: '14:00', endTime: '15:00' },
  { type: 'slot', key: 'slot-15:00-16:00', label: '15:00 - 16:00', slot: '15:00 - 16:00', startTime: '15:00', endTime: '16:00' },
];

const sessionCellKey = (session) => [
  session.day_of_week || '',
  session.start_time || '',
  session.end_time || '',
  // Prefer a human-friendly subject name/display when available
  session.subject_name || session.subject_display || session.subject || session.subject_code || session.subject_id || '',
  session.teacher_id || session.teacher || '',
  session.room || '',
].join('::');

const buildTimetableSections = (timetable, filters, lookupOptions) => {
  const seenSessions = new Set();
  const sessions = (timetable.sessions || []).filter((session) => {
    if (!session.day_of_week || !session.start_time || !session.end_time) {
      return false;
    }
    const key = sessionCellKey(session);
    if (seenSessions.has(key)) {
      return false;
    }
    seenSessions.add(key);
    return true;
  });
  const groupedBySection = sessions.reduce((accumulator, session) => {
    const key = `${session.section_id || session.section || 'section'}::${session.department_id || session.department || 'department'}`;
    if (!accumulator[key]) {
      accumulator[key] = [];
    }
    accumulator[key].push(session);
    return accumulator;
  }, {});

  const selectedDepartment = lookupOptions.departments.find((department) => department.id === filters.dept);
  const selectedSemester = lookupOptions.semesters.find((semester) => semester.id === filters.sem);
  const selectedSection = lookupOptions.sections.find((section) => section.id === filters.section);

  return Object.values(groupedBySection).map((sectionSessions) => {
    const timelineColumns = fixedTimelineColumns;
    const rooms = Array.from(new Set(sectionSessions.map((session) => session.room).filter(Boolean)));

    // Track which sesssions have been consumed by multi-slot sessions (LABs)
    const consumedSlots = new Set();

    const grid = timetableDayOrder.map((day) => ({
      day,
      cells: timelineColumns.map((column) => {
        if (column.type === 'break') {
          return [];
        }
        
        // Skip this slot if it's already been consumed by a multi-slot session
        if (consumedSlots.has(`${day}::${column.slot}`)) {
          return [];
        }
        
        const matchingSessions = sectionSessions.filter((session) => {
          if (session.day_of_week !== day) {
            return false;
          }

          if ((session.duration_slots || 1) > 1 || session.is_lab) {
            return session.start_time === column.startTime;
          }

          return session.start_time === column.startTime && session.end_time === column.endTime;
        });
        
        // Check for multi-slot sessions (LABs with duration_slots >= 2)
        for (const session of matchingSessions) {
          if (session.duration_slots >= 2) {
            // Mark the next slots as consumed
            for (let i = 1; i < session.duration_slots; i++) {
              const nextSlotIndex = timelineColumns.findIndex(col => col.slot === column.slot) + i;
              if (nextSlotIndex < timelineColumns.length) {
                consumedSlots.add(`${day}::${timelineColumns[nextSlotIndex].slot}`);
              }
            }
          }
        }
        
        return matchingSessions;
      }),
    }));

    return {
      sectionName: selectedSection?.name || sectionSessions[0]?.section || 'Section',
      semesterName: selectedSemester?.name || timetable.semester || 'Semester',
      departmentName: selectedDepartment?.name || sectionSessions[0]?.department || 'Department',
      roomLabel: rooms.length > 0 ? rooms.join(', ') : 'Room not assigned',
      timelineColumns,
      grid,
    };
  });
};

const dayOrderIndex = timetableDayOrder.reduce((accumulator, day, index) => ({
  ...accumulator,
  [day]: index,
}), {});

const sortSessions = (sessions = []) => [...sessions].sort((a, b) => {
  const dayDiff = (dayOrderIndex[a.day_of_week] ?? 99) - (dayOrderIndex[b.day_of_week] ?? 99);
  if (dayDiff !== 0) {
    return dayDiff;
  }
  return String(a.start_time || '').localeCompare(String(b.start_time || ''));
});

const groupSessionsByDay = (sessions = []) => sortSessions(sessions).reduce((accumulator, session) => {
  const day = session.day_of_week || 'Unscheduled';
  if (!accumulator[day]) {
    accumulator[day] = [];
  }
  accumulator[day].push(session);
  return accumulator;
}, {});

const groupSessionsBySubject = (sessions = []) => sortSessions(sessions).reduce((accumulator, session) => {
  // Use subject_name/subject_display when available so UI shows readable names
  const subjectKey = session.subject_id || session.subject_code || session.subject_name || session.subject_display || session.subject || 'subject';
  if (!accumulator[subjectKey]) {
    accumulator[subjectKey] = {
      id: subjectKey,
      title: session.subject_name || session.subject_display || session.subject || session.subject_code || 'Lab Subject',
      code: session.subject_code,
      sessions: [],
    };
  }
  accumulator[subjectKey].sessions.push(session);
  return accumulator;
}, {});

const formatLongDate = (date) => date.toLocaleDateString(undefined, {
  weekday: 'long',
  month: 'long',
  day: 'numeric',
  year: 'numeric',
});

const formatDateLabel = (date) => new Date(date).toLocaleDateString(undefined, {
  year: 'numeric',
  month: 'long',
  day: 'numeric',
});

const formatClock = (date) => date.toLocaleTimeString(undefined, {
  hour: '2-digit',
  minute: '2-digit',
});

const getGreeting = (date) => {
  const hour = date.getHours();
  if (hour < 12) return 'Good Morning';
  if (hour < 17) return 'Good Afternoon';
  return 'Good Evening';
};

const buildCalendarDays = (date) => {
  const year = date.getFullYear();
  const month = date.getMonth();
  const firstDay = new Date(year, month, 1);
  const lastDay = new Date(year, month + 1, 0);
  const days = [];

  for (let index = 0; index < firstDay.getDay(); index += 1) {
    days.push(null);
  }

  for (let day = 1; day <= lastDay.getDate(); day += 1) {
    days.push(new Date(year, month, day));
  }

  return days;
};

const DashboardStatCard = ({ icon: Icon, label, value, accent, helper, trend, loading }) => (
  <motion.article
    className="modern-stat-card"
    style={{ '--accent': accent }}
    whileHover={{ y: -6, scale: 1.01 }}
    transition={{ type: 'spring', stiffness: 260, damping: 20 }}
  >
    <div className="modern-stat-icon">
      <Icon />
    </div>
    <div>
      <span>{label}</span>
      <strong>{loading ? '...' : value}</strong>
      <small><b>{trend}</b>{helper}</small>
    </div>
  </motion.article>
);

const DashboardPanel = ({ title, subtitle, children, className = '' }) => (
  <motion.section
    className={`modern-panel ${className}`}
    initial={{ opacity: 0, y: 12 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.28 }}
  >
    <div className="modern-panel-header">
      <div>
        <h3>{title}</h3>
        {subtitle ? <p>{subtitle}</p> : null}
      </div>
    </div>
    {children}
  </motion.section>
);

const DashboardSkeleton = () => (
  <div className="dashboard dashboard-loading-shell">
    <div className="dashboard-topbar skeleton-topbar">
      <div className="skeleton-block skeleton-title" />
      <div className="skeleton-block skeleton-search" />
    </div>
    <div className="dashboard-shell">
      <aside className="dashboard-sidebar skeleton-sidebar">
        <div className="skeleton-block skeleton-brand" />
        <div className="skeleton-block skeleton-nav" />
        <div className="skeleton-block skeleton-nav" />
      </aside>
      <main className="dashboard-main">
        <div className="modern-stats-grid">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="modern-stat-card skeleton-card" />
          ))}
        </div>
      </main>
    </div>
  </div>
);

const PerformanceBar = ({ label, value, accent, hasData = true }) => (
  <div className="performance-row">
    <div>
      <span>{label}</span>
      <strong>{hasData ? `${value}%` : 'No data'}</strong>
    </div>
    <div className="performance-track">
      <motion.span
        style={{ '--accent': accent }}
        initial={{ width: 0 }}
        animate={{ width: `${hasData ? Math.min(100, Math.max(0, value)) : 0}%` }}
        transition={{ duration: 0.7, ease: 'easeOut' }}
      />
    </div>
  </div>
);

const Dashboard = () => {
  const navigate = useNavigate();
  const fileInputRef = useRef(null);
  const userCsvInputRef = useRef(null);
  const [user, setUser] = useState(getStoredUser());
  const [activeTab, setActiveTab] = useState('overview');
  const [globalError, setGlobalError] = useState('');
  const [stats, setStats] = useState(initialStats);
  const [lookupOptions, setLookupOptions] = useState({ departments: [], semesters: [], sections: [] });
  const [users, setUsers] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [timeSlots, setTimeSlots] = useState([]);
  const [timetables, setTimetables] = useState([]);
  const [selectedTimetableId, setSelectedTimetableId] = useState('');
  const [teachers, setTeachers] = useState([]);
  const [teacherTimetable, setTeacherTimetable] = useState(null);
  const [labTimetable, setLabTimetable] = useState([]);
  const [labAnalytics, setLabAnalytics] = useState(null);
  const [userForm, setUserForm] = useState(initialUserForm);
  const [roomForm, setRoomForm] = useState(initialRoomForm);
  const [timeSlotForm, setTimeSlotForm] = useState(initialTimeSlotForm);
  const [editingRoomId, setEditingRoomId] = useState('');
  const [editingRoomForm, setEditingRoomForm] = useState(initialRoomForm);
  const [editingTimeSlotId, setEditingTimeSlotId] = useState('');
  const [editingTimeSlotForm, setEditingTimeSlotForm] = useState(initialTimeSlotForm);
  const [filters, setFilters] = useState(initialFilters);
  const [teacherFilters, setTeacherFilters] = useState(initialTeacherFilters);
  const [labFilters, setLabFilters] = useState(initialLabFilters);
  const [searchQuery, setSearchQuery] = useState('');
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [activeSearchIndex, setActiveSearchIndex] = useState(0);
  const [userSearchQuery, setUserSearchQuery] = useState('');
  const [userRoleFilter, setUserRoleFilter] = useState('all');
  const [userDepartmentFilter, setUserDepartmentFilter] = useState('all');
  const [userPage, setUserPage] = useState(1);
  const [theme, setTheme] = useState('light');
  const [now, setNow] = useState(new Date());
  const [uploadStatus, setUploadStatus] = useState('');
  const [userUploadStatus, setUserUploadStatus] = useState('');
  const [userUploadErrors, setUserUploadErrors] = useState([]);
  const [toastNotifications, setToastNotifications] = useState([]);
  const [exportStatus, setExportStatus] = useState('');
  const [exportError, setExportError] = useState('');
  const [isDragActive, setIsDragActive] = useState(false);
  const [selectedWorkbookSheets, setSelectedWorkbookSheets] = useState([]);
  const [detectedWorkbookSheets, setDetectedWorkbookSheets] = useState([]);
  const [loading, setLoading] = useState({
    boot: true,
    stats: false,
    users: false,
    resources: false,
    timetables: false,
    teachers: false,
    teacherTimetable: false,
    labs: false,
    generate: false,
    upload: false,
    addUser: false,
    addRoom: false,
    addSlot: false,
    editRoom: false,
    editSlot: false,
    uploadUsers: false,
    exportExcel: false,
    exportPdf: false,
  });

  const selectedTimetable = timetables.find((timetable) => timetable.id === selectedTimetableId) || timetables[0] || null;
  const scopedTimetables = selectedTimetable ? [selectedTimetable] : timetables;
  const exportDisabled = !scopedTimetables.length;

  const sanitizeForFilename = (value) => String(value || '').replace(/[^a-zA-Z0-9_-]/g, '_').replace(/_+/g, '_').slice(0, 40) || 'item';

  const addNotification = (notification) => {
    const id = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
    setToastNotifications((previous) => [{ id, ...notification }, ...previous].slice(0, 5));
    window.setTimeout(() => {
      setToastNotifications((previous) => previous.filter((item) => item.id !== id));
    }, 4000);
  };

  const dismissNotification = (id) => {
    setToastNotifications((previous) => previous.filter((item) => item.id !== id));
  };

  const exportTimetableCard = async (timetable, type) => {
    const sections = buildTimetableSections(timetable, filters, lookupOptions);
    if (!sections.length) {
      setExportError('No data available for this timetable.');
      return;
    }

    setExportStatus('');
    setExportError('');
    setLoading((prev) => ({ ...prev, exportExcel: type === 'excel', exportPdf: type === 'pdf' }));

    try {
      const metadata = {
        institutionName: user?.institution_code || user?.institution_name || 'Institution',
        generatedOn: formatDateLabel(new Date()),
      };
      const first = sections[0];
      const base = `${sanitizeForFilename(first.departmentName)}_${sanitizeForFilename(first.sectionName)}_Timetable`;
      if (type === 'excel') {
        await exportTimetableSectionsToExcel(sections, metadata, `${base}.xlsx`);
        setExportStatus('Excel exported');
      } else {
        await exportTimetableSectionsToPdf(sections, metadata, `${base}.pdf`);
        setExportStatus('PDF exported');
      }
    } catch (err) {
      setExportError(err?.message || 'Export failed');
    } finally {
      setLoading((prev) => ({ ...prev, exportExcel: false, exportPdf: false }));
    }
  };

  const exportTeacherTimetable = async (type) => {
    if (!teacherTimetable || !(teacherTimetable.sessions || []).length) {
      setExportError('No teacher timetable loaded.');
      return;
    }

    const synthetic = {
      sessions: teacherTimetable.sessions,
      semester: teacherTimetable.semester || '',
      name: teacherTimetable.teacher?.full_name || selectedTeacher?.full_name || 'Teacher',
    };

    setExportStatus('');
    setExportError('');
    setLoading((prev) => ({ ...prev, exportExcel: type === 'excel', exportPdf: type === 'pdf' }));

    try {
      const sections = buildTimetableSections(synthetic, {}, lookupOptions);
      const metadata = {
        institutionName: user?.institution_code || user?.institution_name || 'Institution',
        generatedOn: formatDateLabel(new Date()),
      };
      const teacherName = sanitizeForFilename(teacherTimetable.teacher?.full_name || selectedTeacher?.full_name || 'Teacher');
      if (type === 'excel') {
        await exportTimetableSectionsToExcel(sections, metadata, `Teacher_${teacherName}_Timetable.xlsx`);
        setExportStatus('Excel exported');
      } else {
        await exportTimetableSectionsToPdf(sections, metadata, `Teacher_${teacherName}_Timetable.pdf`);
        setExportStatus('PDF exported');
      }
    } catch (err) {
      setExportError(err?.message || 'Export failed');
    } finally {
      setLoading((prev) => ({ ...prev, exportExcel: false, exportPdf: false }));
    }
  };

  const exportRoomTimetable = async (roomObj, type) => {
    if (!roomObj) {
      setExportError('No room selected');
      return;
    }

    const allSessions = scopedTimetables.flatMap((tt) => tt.sessions || []);
    const roomKey = roomObj.room_number || roomObj.name;
    const filtered = allSessions.filter((s) => (s.room || '').toString() === roomKey.toString());
    if (!filtered.length) {
      setExportError('No scheduled sessions found for this room');
      return;
    }

    const synthetic = { sessions: filtered, name: roomKey };
    setExportStatus('');
    setExportError('');
    setLoading((prev) => ({ ...prev, exportExcel: type === 'excel', exportPdf: type === 'pdf' }));
    try {
      const sections = buildTimetableSections(synthetic, {}, lookupOptions);
      const metadata = { institutionName: user?.institution_code || user?.institution_name || 'Institution', generatedOn: formatDateLabel(new Date()) };
      const roomName = sanitizeForFilename(roomKey);
      if (type === 'excel') {
        await exportTimetableSectionsToExcel(sections, metadata, `Room_${roomName}_Timetable.xlsx`);
      } else {
        await exportTimetableSectionsToPdf(sections, metadata, `Room_${roomName}_Timetable.pdf`);
      }
      setExportStatus('Export complete');
    } catch (err) {
      setExportError(err?.message || 'Export failed');
    } finally {
      setLoading((prev) => ({ ...prev, exportExcel: false, exportPdf: false }));
    }
  };

  const exportLabGroup = async (group, type) => {
    if (!group || !group.sessions || group.sessions.length === 0) {
      setExportError('No lab sessions to export');
      return;
    }

    const synthetic = { sessions: group.sessions, name: group.title || group.code };
    setExportStatus('');
    setExportError('');
    setLoading((prev) => ({ ...prev, exportExcel: type === 'excel', exportPdf: type === 'pdf' }));
    try {
      const sections = buildTimetableSections(synthetic, {}, lookupOptions);
      const metadata = { institutionName: user?.institution_code || user?.institution_name || 'Institution', generatedOn: formatDateLabel(new Date()) };
      const base = sanitizeForFilename(group.code || group.title || 'Lab');
      if (type === 'excel') {
        await exportTimetableSectionsToExcel(sections, metadata, `Lab_${base}_Timetable.xlsx`);
      } else {
        await exportTimetableSectionsToPdf(sections, metadata, `Lab_${base}_Timetable.pdf`);
      }
      setExportStatus('Export complete');
    } catch (err) {
      setExportError(err?.message || 'Export failed');
    } finally {
      setLoading((prev) => ({ ...prev, exportExcel: false, exportPdf: false }));
    }
  };

  const getExportSections = () => {
    if (!timetables?.length) {
      return [];
    }

    return scopedTimetables.flatMap((timetable) => buildTimetableSections(timetable, filters, lookupOptions));
  };

  const getExportMetadata = () => ({
    institutionName: user?.institution_code || user?.institution_name || 'Institution',
    generatedOn: formatDateLabel(new Date()),
  });

  const handleExport = async (type) => {
    const sections = getExportSections();
    if (!sections.length) {
      setExportError('No generated timetable available for export. Load a timetable first.');
      return;
    }

    setExportStatus('');
    setExportError('');
    setLoading((previous) => ({
      ...previous,
      exportExcel: type === 'excel',
      exportPdf: type === 'pdf',
    }));

    try {
      const metadata = getExportMetadata();
      if (type === 'excel') {
        await exportTimetableSectionsToExcel(sections, metadata);
        setExportStatus('Excel export created successfully.');
      } else {
        await exportTimetableSectionsToPdf(sections, metadata);
        setExportStatus('PDF export created successfully.');
      }
    } catch (error) {
      setExportError(error?.message || 'Export generation failed.');
    } finally {
      setLoading((previous) => ({ ...previous, exportExcel: false, exportPdf: false }));
    }
  };

  const handleExportExcel = async () => handleExport('excel');
  const handleExportPdf = async () => handleExport('pdf');

  // Modal states
  const [selectedUser, setSelectedUser] = useState(null);
  const [selectedRoom, setSelectedRoom] = useState(null);
  const [selectedTeacher, setSelectedTeacher] = useState(null);
  const [isUserModalOpen, setIsUserModalOpen] = useState(false);
  const [isRoomModalOpen, setIsRoomModalOpen] = useState(false);
  const [isTeacherTimetableOpen, setIsTeacherTimetableOpen] = useState(false);
  const [isTeacherTimetableFullscreen, setIsTeacherTimetableFullscreen] = useState(false);
  const [timetableZoom, setTimetableZoom] = useState(1);
  const [accessDeniedMessage, setAccessDeniedMessage] = useState('');

  const isAdmin = user?.role === 'admin';
  const isTeacher = user?.role === 'teacher';
  const canViewUsers = isAdmin || isTeacher;
  const adminOnlyMessage = 'Only administrators can perform this action.';

  const showAccessDenied = (message = adminOnlyMessage) => {
    setAccessDeniedMessage(message);
  };

  const requireAdminAction = () => {
    if (!isAdmin) {
      showAccessDenied();
      return false;
    }
    return true;
  };

  useEffect(() => {
    document.title = 'Academic Timetable';
  }, []);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    const bootstrap = async () => {
      setGlobalError('');
      try {
        const [statsData, lookupData, roomsData, timeSlotsData, teachersData] = await Promise.all([
          apiFetch('/api/admin/stats'),
          apiFetch('/api/admin/lookup-options'),
          apiFetch('/api/resource/rooms'),
          apiFetch('/api/resource/timeslots'),
          apiFetch('/api/teacher'),
        ]);

        setStats(statsData);
        setLookupOptions(lookupData);
        setRooms(roomsData);
        setTimeSlots(timeSlotsData);
        setTeachers(Array.isArray(teachersData) ? teachersData : []);

        if (canViewUsers) {
          setLoading((previous) => ({ ...previous, users: true }));
          const usersData = await apiFetch('/api/admin/users');
          setUsers(Array.isArray(usersData) ? usersData : usersData?.users || []);
        }
      } catch (error) {
        setGlobalError(error.message || 'Failed to load dashboard data.');
      } finally {
        setLoading((previous) => ({ ...previous, boot: false, users: false }));
      }
    };

    bootstrap();
  }, [canViewUsers]);

  const refreshStats = async () => {
    setLoading((previous) => ({ ...previous, stats: true }));
    try {
      const statsData = await apiFetch('/api/admin/stats');
      setStats(statsData);
    } finally {
      setLoading((previous) => ({ ...previous, stats: false }));
    }
  };

  const refreshResources = async () => {
    setLoading((previous) => ({ ...previous, resources: true }));
    try {
      const [roomsData, timeSlotsData, lookupData] = await Promise.all([
        apiFetch('/api/resource/rooms'),
        apiFetch('/api/resource/timeslots'),
        apiFetch('/api/admin/lookup-options'),
      ]);
      setRooms(roomsData);
      setTimeSlots(timeSlotsData);
      setLookupOptions(lookupData);
    } finally {
      setLoading((previous) => ({ ...previous, resources: false }));
    }
  };

  const refreshTeachers = async () => {
    setLoading((previous) => ({ ...previous, teachers: true }));
    try {
      const teachersData = await apiFetch('/api/teacher');
      setTeachers(Array.isArray(teachersData) ? teachersData : []);
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, teachers: false }));
    }
  };

  const refreshUsers = async () => {
    if (!canViewUsers) {
      return;
    }

    setLoading((previous) => ({ ...previous, users: true }));
    try {
      const usersData = await apiFetch('/api/admin/users');
      setUsers(Array.isArray(usersData) ? usersData : usersData?.users || []);
      setUserPage(1);
    } finally {
      setLoading((previous) => ({ ...previous, users: false }));
    }
  };

  const refreshTimetables = async (nextFilters = filters) => {
    setLoading((previous) => ({ ...previous, timetables: true }));
    setGlobalError('');

    try {
      const query = new URLSearchParams({
        dept: nextFilters.dept || '',
        sem: nextFilters.sem || '',
        section: nextFilters.section || '',
      });
      const data = await apiFetch(`/api/timetable?${query.toString()}`);
      setTimetables(data);
      setSelectedTimetableId((current) => {
        if (current && data.some((timetable) => timetable.id === current)) {
          return current;
        }
        return data[0]?.id || '';
      });
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, timetables: false }));
    }
  };

  const refreshLabTimetable = async (nextFilters = labFilters) => {
    setLoading((previous) => ({ ...previous, labs: true }));
    setGlobalError('');
    try {
      const query = new URLSearchParams({
        search: nextFilters.search || '',
        batch: nextFilters.batch || '',
        subject: nextFilters.subject || '',
        semester: nextFilters.semester || '',
        section: nextFilters.section || '',
        teacher: nextFilters.teacher || '',
        timetable_id: selectedTimetableId || '',
      });
      const endpoint = nextFilters.room
        ? `/api/labs/${nextFilters.room}/timetable?${query.toString()}`
        : `/api/labs/timetable?${query.toString()}`;
      const data = await apiFetch(endpoint);
      setLabTimetable(data.sessions || []);
      setLabAnalytics(data.analytics || null);
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, labs: false }));
    }
  };

  const handleLogout = () => {
    clearAuth();
    navigate('/login', { replace: true });
  };

  const handleThemeToggle = () => {
    setTheme((previous) => (previous === 'light' ? 'dark' : 'light'));
  };

  const handleSearchChange = (event) => {
    setSearchQuery(event.target.value);
    setIsSearchOpen(true);
    setActiveSearchIndex(0);
  };

  const handleUserSearchChange = (event) => {
    setUserSearchQuery(event.target.value);
    setUserPage(1);
  };

  const handleSidebarClick = (tabId) => {
    const targetItem = sidebarItems.find((item) => item.id === tabId);
    if (targetItem?.adminOnly && !isAdmin) {
      showAccessDenied();
      return;
    }

    if (tabId === 'teacher') {
      setActiveTab(tabId);
      refreshTeachers();
      return;
    }

    if (tabId === 'lab') {
      setActiveTab(tabId);
      refreshLabTimetable(labFilters);
      return;
    }
    setActiveTab(tabId);
  };

  // Modal handlers
  const handleViewUserDetails = (user) => {
    setSelectedUser(user);
    setIsUserModalOpen(true);
  };

  const handleCloseUserModal = () => {
    setIsUserModalOpen(false);
    setSelectedUser(null);
  };

  const handleUserUpdated = (updatedUser) => {
    if (!updatedUser) {
      return;
    }
    setUsers((current) => current.map((item) => (
      item.id === updatedUser.id ? { ...item, ...updatedUser } : item
    )));
    if (updatedUser.id === user?.id) {
      setUser(updatedUser);
    }
  };

  const handleViewRoomDetails = (room) => {
    setSelectedRoom(room);
    setIsRoomModalOpen(true);
  };

  const handleCloseRoomModal = () => {
    setIsRoomModalOpen(false);
    setSelectedRoom(null);
  };

  const handleCloseTeacherTimetable = () => {
    setIsTeacherTimetableOpen(false);
    setIsTeacherTimetableFullscreen(false);
    setTimetableZoom(1);
    setSelectedTeacher(null);
    setTeacherTimetable(null);
  };

  const handleViewTeacherTimetable = async (teacher) => {
    if (!teacher.can_view_timetable) {
      showAccessDenied('Only administrators or the respective teacher can access this timetable.');
      return;
    }
    setSelectedTeacher(teacher);
    setIsTeacherTimetableOpen(true);
    setLoading((previous) => ({ ...previous, teacherTimetable: true }));
    setGlobalError('');
    try {
      const query = new URLSearchParams({
        semester: teacherFilters.semester || '',
        subject: teacherFilters.subject || '',
        view: 'fullscreen',
      });
      const data = await apiFetch(`/api/teacher/${teacher.id}/timetable?${query.toString()}`);
      setTeacherTimetable(data);
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, teacherTimetable: false }));
    }
  };

  const handleApiError = (error) => {
    const message = error.status === 403
      ? adminOnlyMessage
      : error.message || 'Something went wrong.';
    if (error.status === 403) {
      showAccessDenied(message);
    }
    setGlobalError(message);
    addNotification({
      title: 'Action required',
      message,
      type: 'error',
    });
  };

  const handleUserFormChange = (event) => {
    const { name, value } = event.target;
    setUserForm((previous) => ({ ...previous, [name]: value }));
  };

  const processUserCsvUpload = async (file) => {
    if (!requireAdminAction()) {
      return;
    }
    if (!file) {
      return;
    }

    setLoading((previous) => ({ ...previous, uploadUsers: true }));
    setGlobalError('');
    setUserUploadStatus('');
    setUserUploadErrors([]);

    try {
      const formData = new FormData();
      formData.append('file', file);
      const data = await apiFetch('/api/admin/users/upload-csv', {
        method: 'POST',
        body: formData,
      });
      setUserUploadStatus(`${data.created_count} users created successfully`);
      setUserUploadErrors(data.errors || []);
      addNotification({
        title: 'User upload completed',
        message: `${data.created_count} accounts were created successfully.`,
        type: 'success',
      });
      await Promise.all([refreshUsers(), refreshStats()]);
    } catch (error) {
      setUserUploadErrors(error.payload?.errors || []);
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, uploadUsers: false }));
      if (userCsvInputRef.current) {
        userCsvInputRef.current.value = '';
      }
    }
  };

  const handleUserCsvSelection = async (event) => {
    const [file] = event.target.files || [];
    await processUserCsvUpload(file);
  };

  const handleRoomFormChange = (event) => {
    const { name, value, type, checked } = event.target;
    setRoomForm((previous) => ({
      ...previous,
      [name]: type === 'checkbox' ? checked : value,
    }));
  };

  const handleTimeSlotChange = (event) => {
    const { name, value } = event.target;
    setTimeSlotForm((previous) => ({ ...previous, [name]: value }));
  };

  const handleEditingRoomChange = (event) => {
    const { name, value, type, checked } = event.target;
    setEditingRoomForm((previous) => ({
      ...previous,
      [name]: type === 'checkbox' ? checked : value,
    }));
  };

  const handleEditingTimeSlotChange = (event) => {
    const { name, value } = event.target;
    setEditingTimeSlotForm((previous) => ({ ...previous, [name]: value }));
  };

  const timeSlotRangeOverlaps = (aStart, aEnd, bStart, bEnd) => {
    return aStart < bEnd && bStart < aEnd;
  };

  const validateTimeSlotForm = (form, excludedSlotId = null) => {
    if (!form.start_time || !form.end_time) {
      throw new Error('Start time and end time are required');
    }
    if (form.end_time <= form.start_time) {
      throw new Error('End time must be greater than start time');
    }
    if (!/^[0-9]+$/.test(String(form.slot_order))) {
      throw new Error('Display order must be numeric');
    }

    const slotOrder = Number(form.slot_order);
    const duplicateOrder = timeSlots.some((slot) => slot.id !== excludedSlotId && slot.slot_order === slotOrder);
    if (duplicateOrder) {
      throw new Error('A time slot with this order already exists');
    }

    const overlapping = timeSlots.find((slot) => {
      if (slot.id === excludedSlotId) {
        return false;
      }
      return timeSlotRangeOverlaps(form.start_time, form.end_time, slot.start_time, slot.end_time);
    });
    if (overlapping) {
      throw new Error(`Time slot overlaps with existing slot ${overlapping.start_time} - ${overlapping.end_time}`);
    }
  };

  const handleFilterChange = (event) => {
    const { name, value } = event.target;
    setFilters((previous) => ({ ...previous, [name]: value }));
  };

  const handleResetFilters = () => {
    const nextFilters = {
      dept: '',
      sem: '',
      section: '',
    };
    setFilters(nextFilters);
    refreshTimetables(nextFilters);
  };

  const handleAddUser = async (event) => {
    event.preventDefault();
    if (!requireAdminAction()) {
      return;
    }
    setLoading((previous) => ({ ...previous, addUser: true }));
    setGlobalError('');

    try {
      if (!emailPattern.test(userForm.email.trim())) {
        throw new Error('Please enter a valid email address');
      }
      await apiFetch('/api/admin/add-user', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...userForm,
          email: userForm.email.trim(),
        }),
      });
      setUserForm(initialUserForm);
      await Promise.all([refreshUsers(), refreshStats()]);
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, addUser: false }));
    }
  };

  const handleDeleteUser = async (userId) => {
    if (!requireAdminAction()) {
      return;
    }
    setGlobalError('');
    try {
      await apiFetch(`/api/admin/users/${userId}`, {
        method: 'DELETE',
      });
      setUsers((current) => current.filter((item) => item.id !== userId));
      await refreshStats();
    } catch (error) {
      handleApiError(error);
    }
  };

  const handleUserRoleChange = async (userId, role) => {
    if (!requireAdminAction()) {
      return;
    }
    setGlobalError('');
    try {
      const data = await apiFetch(`/api/admin/users/${userId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role }),
      });
      setUsers((current) => current.map((item) => (
        item.id === userId ? { ...item, role: data.user.role } : item
      )));
      await refreshStats();
    } catch (error) {
      handleApiError(error);
    }
  };

  const handleResetUserPassword = async (userId) => {
    if (!requireAdminAction()) {
      return;
    }
    setGlobalError('');
    setUserUploadStatus('');
    try {
      const data = await apiFetch(`/api/admin/users/${userId}/reset-password`, {
        method: 'POST',
      });
      setUsers((current) => current.map((item) => (
        item.id === userId ? data.user : item
      )));
      setUserUploadStatus('Password reset to Default@123');
    } catch (error) {
      handleApiError(error);
    }
  };

  const handleAddRoom = async (event) => {
    event.preventDefault();
    if (!requireAdminAction()) {
      return;
    }
    setLoading((previous) => ({ ...previous, addRoom: true }));
    setGlobalError('');

    try {
      if (!roomForm.name.trim()) {
        throw new Error('Room Name is required');
      }
      if (!roomForm.room_number.trim()) {
        throw new Error('Room Number is required');
      }
      if (!roomForm.building.trim()) {
        throw new Error('Building is required');
      }
      if (!/^[0-9]+$/.test(String(roomForm.capacity))) {
        throw new Error('Capacity must be numeric');
      }
      if (roomForm.floor && !/^-?\d+$/.test(String(roomForm.floor))) {
        throw new Error('Floor must be numeric');
      }
      await apiFetch('/api/resource/rooms', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: roomForm.name.trim(),
          room_number: roomForm.room_number.trim(),
          capacity: Number(roomForm.capacity),
          room_type: roomForm.room_type,
          building: roomForm.building.trim(),
          floor: roomForm.floor ? Number(roomForm.floor) : 0,
          has_projector: roomForm.has_projector,
          has_whiteboard: roomForm.has_whiteboard,
          has_computers: roomForm.has_computers,
        }),
      });
      setRoomForm(initialRoomForm);
      await Promise.all([refreshResources(), refreshStats()]);
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, addRoom: false }));
    }
  };

  const handleDeleteRoom = async (roomId) => {
    if (!requireAdminAction()) {
      return;
    }
    if (!window.confirm('Delete this room? Any timetable sessions using it will be unscheduled.')) {
      return;
    }

    setGlobalError('');
    try {
      await apiFetch(`/api/resource/rooms/${roomId}`, {
        method: 'DELETE',
      });
      await Promise.all([
        refreshResources(),
        refreshTimetables(filters),
        refreshStats(),
      ]);
    } catch (error) {
      handleApiError(error);
    }
  };

  const startEditingRoom = (room) => {
    if (!requireAdminAction()) {
      return;
    }
    setEditingRoomId(room.id);
    setEditingRoomForm({
      name: room.name || '',
      room_number: room.room_number || '',
      capacity: room.capacity || '',
      room_type: room.room_type || 'lecture',
      building: room.building || '',
      floor: room.floor ?? '',
      has_projector: Boolean(room.has_projector),
      has_whiteboard: Boolean(room.has_whiteboard),
      has_computers: Boolean(room.has_computers),
    });
  };

  const cancelEditingRoom = () => {
    setEditingRoomId('');
    setEditingRoomForm(initialRoomForm);
  };

  const handleUpdateRoom = async (event) => {
    event.preventDefault();
    if (!requireAdminAction()) {
      return;
    }
    setLoading((previous) => ({ ...previous, editRoom: true }));
    setGlobalError('');

    try {
      if (!editingRoomForm.name.trim()) {
        throw new Error('Room Name is required');
      }
      if (!editingRoomForm.room_number.trim()) {
        throw new Error('Room Number is required');
      }
      if (!editingRoomForm.building.trim()) {
        throw new Error('Building is required');
      }
      if (!/^\d+$/.test(String(editingRoomForm.capacity))) {
        throw new Error('Capacity must be numeric');
      }
      if (editingRoomForm.floor && !/^-?\d+$/.test(String(editingRoomForm.floor))) {
        throw new Error('Floor must be numeric');
      }

      await apiFetch(`/api/resource/rooms/${editingRoomId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: editingRoomForm.name.trim(),
          room_number: editingRoomForm.room_number.trim(),
          capacity: Number(editingRoomForm.capacity),
          room_type: editingRoomForm.room_type,
          building: editingRoomForm.building.trim(),
          floor: editingRoomForm.floor ? Number(editingRoomForm.floor) : 0,
          has_projector: editingRoomForm.has_projector,
          has_whiteboard: editingRoomForm.has_whiteboard,
          has_computers: editingRoomForm.has_computers,
        }),
      });
      cancelEditingRoom();
      await Promise.all([
        refreshResources(),
        refreshTimetables(filters),
        refreshStats(),
      ]);
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, editRoom: false }));
    }
  };

  const handleAddTimeSlot = async (event) => {
    event.preventDefault();
    if (!requireAdminAction()) {
      return;
    }
    setLoading((previous) => ({ ...previous, addSlot: true }));
    setGlobalError('');

    try {
      validateTimeSlotForm(timeSlotForm);
      await apiFetch('/api/resource/timeslots', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...timeSlotForm,
          duration_minutes: timeSlotForm.duration_minutes ? Number(timeSlotForm.duration_minutes) : '',
          slot_order: Number(timeSlotForm.slot_order),
        }),
      });
      setTimeSlotForm(initialTimeSlotForm);
      await Promise.all([refreshResources(), refreshStats()]);
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, addSlot: false }));
    }
  };

  const handleDeleteTimeSlot = async (slotId) => {
    if (!requireAdminAction()) {
      return;
    }
    if (!window.confirm('Delete this time slot? Any timetable sessions using it will be unscheduled.')) {
      return;
    }

    setGlobalError('');
    try {
      await apiFetch(`/api/resource/timeslots/${slotId}`, {
        method: 'DELETE',
      });
      await Promise.all([
        refreshResources(),
        refreshTimetables(filters),
        refreshStats(),
      ]);
    } catch (error) {
      handleApiError(error);
    }
  };

  const startEditingTimeSlot = (slot) => {
    if (!requireAdminAction()) {
      return;
    }
    setEditingTimeSlotId(slot.id);
    setEditingTimeSlotForm({
      start_time: slot.start_time || '',
      end_time: slot.end_time || '',
      duration_minutes: slot.duration_minutes || '',
      slot_order: slot.slot_order || '',
    });
  };

  const cancelEditingTimeSlot = () => {
    setEditingTimeSlotId('');
    setEditingTimeSlotForm(initialTimeSlotForm);
  };

  const handleUpdateTimeSlot = async (event) => {
    event.preventDefault();
    if (!requireAdminAction()) {
      return;
    }
    setLoading((previous) => ({ ...previous, editSlot: true }));
    setGlobalError('');

    try {
      validateTimeSlotForm(editingTimeSlotForm, editingTimeSlotId);

      await apiFetch(`/api/resource/timeslots/${editingTimeSlotId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...editingTimeSlotForm,
          duration_minutes: editingTimeSlotForm.duration_minutes ? Number(editingTimeSlotForm.duration_minutes) : '',
          slot_order: Number(editingTimeSlotForm.slot_order),
        }),
      });
      cancelEditingTimeSlot();
      await Promise.all([
        refreshResources(),
        refreshTimetables(filters),
        refreshStats(),
      ]);
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, editSlot: false }));
    }
  };

  const fetchTimetables = async () => refreshTimetables(filters);

  const processCsvUpload = async (file, workbookSheets = []) => {
    if (!requireAdminAction()) {
      return;
    }
    if (!file) {
      return;
    }

    setLoading((previous) => ({ ...previous, upload: true }));
    setUploadStatus('');
    setGlobalError('');

    try {
      const formData = new FormData();
      formData.append('file', file);
      if (file.name.toLowerCase().endsWith('.xlsx') || file.name.toLowerCase().endsWith('.xlsm')) {
        if (workbookSheets.length > 0) {
          workbookSheets.forEach((sheet) => formData.append('selected_sheets', sheet));
        }
      }
      const response = await apiFetch('/api/resource/upload-csv', {
        method: 'POST',
        body: formData,
      });
      const nextFilters = {
        dept: '',
        sem: '',
        section: '',
      };
      setFilters(nextFilters);
      if (response?.detected_sheets?.length) {
        setDetectedWorkbookSheets(response.detected_sheets);
        setSelectedWorkbookSheets(response.detected_sheets);
      } else {
        setDetectedWorkbookSheets([]);
        setSelectedWorkbookSheets([]);
      }
      setUploadStatus(response?.message || 'Timetable generated successfully');
      addNotification({
        title: 'Import completed',
        message: response?.message || 'The uploaded timetable workbook was processed successfully.',
        type: 'success',
      });
      await Promise.all([
        refreshStats(),
        refreshResources(),
        refreshUsers(),
        refreshTimetables(nextFilters),
        refreshLabTimetable(initialLabFilters),
      ]);
      setActiveTab('timetable');
    } catch (error) {
      handleApiError(error);
    } finally {
      setLoading((previous) => ({ ...previous, upload: false }));
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
    }
  };

  const handleFileSelection = async (event) => {
    const [file] = event.target.files || [];
    const selectedSheets = selectedWorkbookSheets.length > 0 ? selectedWorkbookSheets : [];
    await processCsvUpload(file, selectedSheets);
  };

  const filteredSections = lookupOptions.sections.filter((section) => {
    const matchesSemester = !filters.sem || section.semester_id === filters.sem;
    const matchesDepartment = !filters.dept || (section.department_ids || []).includes(filters.dept);
    return matchesSemester && matchesDepartment;
  });

  const userDepartments = Array.from(new Set(users.map((item) => item.department).filter(Boolean))).sort();
  const filteredUsers = users.filter((item) => {
    const fullName = (item.name || `${item.first_name || ''} ${item.last_name || ''}`).trim().toLowerCase();
    const query = userSearchQuery.trim().toLowerCase();
    const matchesSearch = !query || fullName.includes(query);
    const matchesRole = userRoleFilter === 'all' || item.role === userRoleFilter;
    const matchesDepartment = userDepartmentFilter === 'all' || item.department === userDepartmentFilter;
    return matchesSearch && matchesRole && matchesDepartment;
  });
  const orderedUsers = [...filteredUsers].sort((a, b) => {
    if (a.id === user?.id) return -1;
    if (b.id === user?.id) return 1;
    return 0;
  });
  const totalUserPages = Math.max(1, Math.ceil(orderedUsers.length / USERS_PAGE_SIZE));
  const safeUserPage = Math.min(userPage, totalUserPages);
  const paginatedUsers = orderedUsers.slice(
    (safeUserPage - 1) * USERS_PAGE_SIZE,
    safeUserPage * USERS_PAGE_SIZE,
  );
  const userStats = {
    total: users.length,
    teachers: users.filter((item) => item.role === 'teacher').length,
    admins: users.filter((item) => item.role === 'admin').length,
    active: users.filter((item) => item.status !== 'inactive' && item.is_active !== false).length,
  };
  const allTeacherSubjects = Array.from(
    new Map(
      teachers.flatMap((teacher) => teacher.subjects || []).map((subject) => [subject.id, subject])
    ).values()
  ).sort((a, b) => String(a.name).localeCompare(String(b.name)));
  const teacherDepartments = Array.from(new Set(teachers.map((teacher) => teacher.department).filter(Boolean))).sort();
  const labRooms = rooms.filter((room) => room.room_type === 'lab');
  const labBatches = Array.from(new Set(
    labTimetable.map((session) => (session.batch || '').trim()).filter(Boolean)
  )).sort((a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' }));
  const labSubjects = Array.from(new Map(labTimetable.filter((session) => session.subject_id).map((session) => [
    session.subject_id,
    session.subject_code || session.subject,
  ])).entries());
  const labSections = Array.from(new Map(labTimetable.filter((session) => session.section_id).map((session) => [
    session.section_id,
    session.section,
  ])).entries());
  const filteredTeachers = teachers.filter((teacher) => {
    const query = teacherFilters.search.trim().toLowerCase();
    const matchesName = !query || teacher.full_name.toLowerCase().includes(query);
    const matchesDepartment = !teacherFilters.department || teacher.department === teacherFilters.department;
    const matchesSubject = !teacherFilters.subject || (teacher.subjects || []).some((subject) => subject.id === teacherFilters.subject);
    const matchesSemester = !teacherFilters.semester || (teacher.semesters || []).some((semester) => String(semester) === String(teacherFilters.semester));
    const matchesMode = !teacherFilters.mode
      || (teacherFilters.mode === 'lab' && teacher.lab_capability)
      || (teacherFilters.mode === 'theory' && (teacher.subjects || []).some((subject) => !subject.requires_lab));
    return matchesName && matchesDepartment && matchesSubject && matchesSemester && matchesMode;
  });
  const filteredLabSessions = sortSessions(labTimetable).filter((session) => {
    const query = labFilters.search.trim().toLowerCase().replace(/_/g, ' ');
    const searchableSubject = `${session.subject_code || ''} ${session.subject || ''}`.toLowerCase().replace(/_/g, ' ');
    const matchesSearch = !query || searchableSubject.includes(query);
    const matchesRoom = !labFilters.room || session.room_id === labFilters.room;
    const matchesBatch = !labFilters.batch || session.batch === labFilters.batch;
    const matchesSubject = !labFilters.subject || session.subject_id === labFilters.subject || session.subject_code === labFilters.subject || session.subject === labFilters.subject;
    const matchesSemester = !labFilters.semester || session.semester_id === labFilters.semester;
    const matchesSection = !labFilters.section || session.section_id === labFilters.section;
    const matchesTeacher = !labFilters.teacher || session.teacher_id === labFilters.teacher || session.secondary_teacher_id === labFilters.teacher;
    return matchesSearch && matchesRoom && matchesBatch && matchesSubject && matchesSemester && matchesSection && matchesTeacher;
  });
  const labSubjectGroups = Object.values(groupSessionsBySubject(filteredLabSessions));
  const globalSearchQuery = searchQuery.trim().toLowerCase().replace(/_/g, ' ');
  const globalSearchSuggestions = globalSearchQuery ? [
    ...teachers.map((teacher) => ({
      id: `teacher-${teacher.id}`,
      type: 'Teacher',
      title: teacher.full_name,
      subtitle: `${teacher.department || 'Department'} Department`,
      tab: 'teacher',
      action: () => {
        setTeacherFilters((previous) => ({ ...previous, search: teacher.full_name }));
        setActiveTab('teacher');
        refreshTeachers();
      },
      text: `${teacher.full_name} ${teacher.department || ''} ${(teacher.subjects || []).map((subject) => `${subject.name} ${subject.code}`).join(' ')}`,
    })),
    ...allTeacherSubjects.map((subject) => ({
      id: `subject-${subject.id}`,
      type: subject.requires_lab ? 'Lab' : 'Subject',
      title: subject.code || subject.name,
      subtitle: subject.name,
      tab: subject.requires_lab ? 'lab' : 'teacher',
      action: () => {
        if (subject.requires_lab) {
          const nextFilters = { ...initialLabFilters, search: subject.code || subject.name };
          setLabFilters(nextFilters);
          setActiveTab('lab');
          refreshLabTimetable(nextFilters);
        } else {
          setTeacherFilters((previous) => ({ ...previous, subject: subject.id }));
          setActiveTab('teacher');
        }
      },
      text: `${subject.name} ${subject.code || ''}`,
    })),
    ...rooms.map((room) => ({
      id: `room-${room.id}`,
      type: room.room_type === 'lab' ? 'Lab Room' : 'Room',
      title: room.room_number || room.name,
      subtitle: room.name || room.building || 'Room',
      tab: room.room_type === 'lab' ? 'lab' : 'resources',
      action: () => {
        if (room.room_type === 'lab') {
          const nextFilters = { ...initialLabFilters, room: room.id };
          setLabFilters(nextFilters);
          setActiveTab('lab');
          refreshLabTimetable(nextFilters);
        } else {
          setActiveTab('resources');
        }
      },
      text: `${room.room_number || ''} ${room.name || ''} ${room.building || ''}`,
    })),
    ...lookupOptions.departments.map((department) => ({
      id: `department-${department.id}`,
      type: 'Department',
      title: department.code || department.name,
      subtitle: department.name,
      tab: 'timetable',
      action: () => {
        const nextFilters = { ...initialFilters, dept: department.id };
        setFilters(nextFilters);
        setActiveTab('timetable');
        refreshTimetables(nextFilters);
      },
      text: `${department.name} ${department.code || ''}`,
    })),
    ...lookupOptions.sections.map((section) => ({
      id: `section-${section.id}`,
      type: 'Section',
      title: `Section ${section.name}`,
      subtitle: 'Class timetable',
      tab: 'timetable',
      action: () => {
        const nextFilters = { ...initialFilters, sem: section.semester_id || '', section: section.id };
        setFilters(nextFilters);
        setActiveTab('timetable');
        refreshTimetables(nextFilters);
      },
      text: `${section.name} section ${section.semester_name || ''}`,
    })),
    ...labTimetable.map((session) => ({
      id: `lab-session-${session.id}`,
      type: 'Lab',
      // Prefer explicit subject name/display when available
      title: session.subject_name || session.subject_display || session.subject || session.subject_code || 'Lab',
      subtitle: `${session.room || 'Lab'} | ${session.teacher || 'Teacher'}`,
      tab: 'lab',
      action: () => {
        const nextFilters = { ...initialLabFilters, search: session.subject_name || session.subject_display || session.subject || session.subject_code || '' };
        setLabFilters(nextFilters);
        setActiveTab('lab');
        refreshLabTimetable(nextFilters);
      },
      text: `${session.subject_code || ''} ${session.subject_name || session.subject_display || session.subject || ''} ${session.room || ''} ${session.teacher || ''}`,
    })),
  ].filter((item) => item.text.toLowerCase().replace(/_/g, ' ').includes(globalSearchQuery)).slice(0, 8) : [];

  const runGlobalSearch = (suggestion) => {
    if (!suggestion) {
      return;
    }
    suggestion.action();
    setSearchQuery(suggestion.title);
    setIsSearchOpen(false);
  };

  const handleGlobalSearchKeyDown = (event) => {
    if (!globalSearchSuggestions.length) {
      return;
    }
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      setActiveSearchIndex((index) => (index + 1) % globalSearchSuggestions.length);
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      setActiveSearchIndex((index) => (index - 1 + globalSearchSuggestions.length) % globalSearchSuggestions.length);
    } else if (event.key === 'Enter') {
      event.preventDefault();
      runGlobalSearch(globalSearchSuggestions[activeSearchIndex]);
    } else if (event.key === 'Escape') {
      setIsSearchOpen(false);
    }
  };

  useEffect(() => {
    if (!loading.boot) {
      refreshTimetables(filters);
    }
  }, [loading.boot]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!loading.boot && selectedTimetableId) {
      refreshLabTimetable(labFilters);
    }
  }, [selectedTimetableId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!filters.section) {
      return;
    }

    const stillValid = filteredSections.some((section) => section.id === filters.section);
    if (!stillValid) {
      setFilters((previous) => ({ ...previous, section: '' }));
    }
  }, [filters.section, filteredSections]);

  const sidebarItems = [
    { id: 'overview', label: 'Dashboard', icon: FiHome },
    { id: 'profile', label: 'My Profile', icon: FiSettings },
    { id: 'timetable', label: 'Timetables', icon: FiCalendar },
    { id: 'teacher', label: 'Teacher Timetables', icon: FiUsers },
    { id: 'lab', label: 'Lab Timetables', icon: FiDatabase },
    { id: 'resources', label: 'Resources', icon: FiLayers },
    { id: 'users', label: 'Users', roles: ['admin', 'teacher'], icon: FiUsers },
    { id: 'upload', label: 'Upload CSV', adminOnly: true, icon: FiUploadCloud },
  ].filter((item) => {
    if (item.roles) {
      return item.roles.includes(user?.role);
    }
    return isAdmin || !item.adminOnly;
  });

  const allSessions = scopedTimetables.flatMap((timetable) => timetable.sessions || []);
  const hasSessionData = allSessions.length > 0;
  const generatedTimetableCount = stats.totalTimetables || timetables.length;
  const totalSections = stats.totalSections || lookupOptions.sections.length;
  const totalSubjects = allTeacherSubjects.length;
  const detectedLabRooms = rooms.filter((room) => (
    String(room.room_type || '').toLowerCase() === 'lab'
    || String(room.name || '').toLowerCase().includes('lab')
  ));
  const classroomRooms = rooms.filter((room) => !detectedLabRooms.some((lab) => lab.id === room.id));
  const usedRoomIds = new Set(allSessions.map((session) => session.room_id || session.room).filter(Boolean));
  const usedClassroomCount = classroomRooms.filter((room) => usedRoomIds.has(room.id) || usedRoomIds.has(room.name)).length;
  const usedLabCount = detectedLabRooms.filter((room) => usedRoomIds.has(room.id) || usedRoomIds.has(room.name)).length;
  const scheduledSectionIds = new Set(allSessions.map((session) => session.section_id || session.section).filter(Boolean));
  const completionRate = totalSections > 0 ? Math.round((scheduledSectionIds.size / totalSections) * 100) : 0;
  const realDepartmentData = lookupOptions.departments.map((department, index) => {
    const scheduleCount = timetables.filter((timetable) => (
      timetable.department_id === department.id
      || timetable.department === department.name
      || timetable.department_code === department.code
    )).length;
    const sessions = allSessions.filter((session) => (
      session.department_id === department.id
      || session.department === department.name
      || session.department_code === department.code
    )).length;
    return { name: department.code || department.name || `Department ${index + 1}`, generated: scheduleCount, scheduled: sessions, pending: Math.max(0, 6 - scheduleCount) };
  }).filter((department) => department.scheduled > 0 || department.generated > 0).slice(0, 6);
  const departmentChartData = realDepartmentData;
  const realSubjectDistributionData = allTeacherSubjects.map((subject) => ({
    name: subject.code || subject.name || 'Subject',
    sessions: allSessions.filter((session) => (
      session.subject_id === subject.id
      || session.subject_code === subject.code
      || session.subject === subject.name
    )).length,
  })).filter((subject) => subject.sessions > 0).sort((a, b) => b.sessions - a.sessions).slice(0, 6);
  const subjectDistributionData = realSubjectDistributionData;
  const realTeacherWorkloadData = teachers.map((teacher) => ({
    name: teacher.full_name || `${teacher.first_name || ''} ${teacher.last_name || ''}`.trim() || 'Teacher',
    sessions: allSessions.filter((session) => (
      session.teacher_id === teacher.id
      || session.secondary_teacher_id === teacher.id
      || session.teacher === teacher.full_name
    )).length,
  })).filter((teacher) => teacher.sessions > 0).sort((a, b) => b.sessions - a.sessions).slice(0, 6);
  const teacherWorkloadData = realTeacherWorkloadData;
  const classroomUtilizationData = hasSessionData ? timetableDayOrder.map((day) => ({
    day: day.slice(0, 3),
    utilization: Math.round((allSessions.filter((session) => session.day_of_week === day && !detectedLabRooms.some((room) => room.id === session.room_id || room.name === session.room)).length / Math.max(1, classroomRooms.length)) * 100),
  })) : [];
  const labUtilizationData = hasSessionData && detectedLabRooms.length ? [
    { name: 'Allocated', value: usedLabCount }, { name: 'Available', value: Math.max(0, detectedLabRooms.length - usedLabCount) },
  ] : [];
  const weeklyTrendData = hasSessionData ? timetableDayOrder.map((day) => ({
    day: day.slice(0, 3),
    sessions: allSessions.filter((session) => session.day_of_week === day).length,
  })) : [];
  const visibleCompletionRate = completionRate;
  const dashboardStats = [
    { label: 'Total Teachers', value: stats.totalTeachers || teachers.length, icon: FiUsers, accent: '#2563eb', trend: 'Live', helper: ' active faculty' },
    { label: 'Total Subjects', value: totalSubjects, icon: FiBookOpen, accent: '#7c3aed', trend: 'Live', helper: ' assigned courses' },
    { label: 'Departments', value: stats.totalDepartments || lookupOptions.departments.length, icon: FiBriefcase, accent: '#0f766e', trend: 'Live', helper: ' academic units' },
    { label: 'Total Sections', value: totalSections, icon: FiGrid, accent: '#10b981', trend: 'Live', helper: ' active sections' },
    { label: 'Classrooms', value: classroomRooms.length, icon: FiLayers, accent: '#06b6d4', trend: 'Live', helper: ' teaching spaces' },
    { label: 'Laboratories', value: detectedLabRooms.length, icon: FiDatabase, accent: '#ef4444', trend: 'Live', helper: ' practical spaces' },
    { label: 'Generated Timetables', value: generatedTimetableCount, icon: FiCalendar, accent: '#f59e0b', trend: 'Live', helper: ' available schedules' },
    { label: 'Pending Timetables', value: Math.max(0, totalSections - scheduledSectionIds.size), icon: FiClock, accent: '#ea580c', trend: 'Review', helper: ' remaining sections' },
    { label: 'Active Users', value: userStats.active, icon: FiUser, accent: '#4f46e5', trend: 'Live', helper: ' enabled accounts' },
  ];
  const recentActivities = [
    { title: 'Timetable generated', detail: `${generatedTimetableCount} timetable records available`, time: 'Just now' },
    { title: 'Teacher added', detail: `${stats.totalTeachers || teachers.length} faculty profiles synced`, time: '12 min ago' },
    { title: 'Dataset uploaded', detail: 'Academic data is ready for timetable generation', time: '34 min ago' },
    { title: 'Department updated', detail: `${stats.totalDepartments || lookupOptions.departments.length || 1} department records reviewed`, time: '1 hr ago' },
  ];
  const dashboardAlerts = [
    { label: 'New faculty registered', tone: 'blue', count: userStats.teachers || 0 },
    { label: 'Pending timetable approval', tone: 'purple', count: generatedTimetableCount || 0 },
    { label: 'Room conflict detected', tone: 'red', count: 0 },
    { label: 'Upcoming semester', tone: 'amber', count: lookupOptions.semesters.length || 0 },
  ];
  const quickActions = [
    { title: 'Generate Timetable', description: 'Import data and create schedules.', icon: FiActivity, action: () => handleSidebarClick(isAdmin ? 'upload' : 'timetable') },
    { title: 'Upload Dataset', description: 'Import your academic timetable data.', icon: FiUploadCloud, action: () => handleSidebarClick('upload') },
    { title: 'Manage Teachers', description: 'View faculty profiles and workloads.', icon: FiUsers, action: () => handleSidebarClick('teacher') },
    { title: 'Manage Subjects', description: 'Review subject allocations.', icon: FiBookOpen, action: () => handleSidebarClick('teacher') },
    { title: 'View Reports', description: 'Review timetable schedules and activity.', icon: FiFileText, action: () => handleSidebarClick('timetable') },
    { title: 'Download Timetable', description: 'Open timetable downloads and exports.', icon: FiDownload, action: () => handleSidebarClick('timetable') },
  ];
  const performanceItems = [
    { label: 'Classroom utilization', value: classroomRooms.length ? Math.round((usedClassroomCount / classroomRooms.length) * 100) : 0, accent: '#2563eb', hasData: hasSessionData && classroomRooms.length > 0 },
    { label: 'Teacher workload coverage', value: teachers.length ? Math.round((teacherWorkloadData.length / teachers.length) * 100) : 0, accent: '#7c3aed', hasData: hasSessionData && teachers.length > 0 },
    { label: 'Timetable completion', value: completionRate, accent: '#10b981', hasData: totalSections > 0 && hasSessionData },
    { label: 'Lab utilization', value: detectedLabRooms.length ? Math.round((usedLabCount / detectedLabRooms.length) * 100) : 0, accent: '#f59e0b', hasData: hasSessionData && detectedLabRooms.length > 0 },
  ];
  const calendarDays = buildCalendarDays(now);

  useEffect(() => {
    if (!timeSlotForm.start_time || !timeSlotForm.end_time) {
      return;
    }

    if (timeSlotForm.end_time <= timeSlotForm.start_time) {
      setTimeSlotForm((previous) => ({ ...previous, duration_minutes: '' }));
      return;
    }

    const [startHour, startMinute] = timeSlotForm.start_time.split(':').map(Number);
    const [endHour, endMinute] = timeSlotForm.end_time.split(':').map(Number);
    const duration = ((endHour * 60) + endMinute) - ((startHour * 60) + startMinute);
    setTimeSlotForm((previous) => ({
      ...previous,
      duration_minutes: duration > 0 ? String(duration) : '',
    }));
  }, [timeSlotForm.start_time, timeSlotForm.end_time]);

  useEffect(() => {
    if (!editingTimeSlotForm.start_time || !editingTimeSlotForm.end_time) {
      return;
    }

    if (editingTimeSlotForm.end_time <= editingTimeSlotForm.start_time) {
      setEditingTimeSlotForm((previous) => ({ ...previous, duration_minutes: '' }));
      return;
    }

    const [startHour, startMinute] = editingTimeSlotForm.start_time.split(':').map(Number);
    const [endHour, endMinute] = editingTimeSlotForm.end_time.split(':').map(Number);
    const duration = ((endHour * 60) + endMinute) - ((startHour * 60) + startMinute);
    setEditingTimeSlotForm((previous) => ({
      ...previous,
      duration_minutes: duration > 0 ? String(duration) : '',
    }));
  }, [editingTimeSlotForm.start_time, editingTimeSlotForm.end_time]);

  if (loading.boot) {
    return <DashboardSkeleton />;
  }

  return (
    <div className={`dashboard ${theme}`}>
      <style>{`
        .slot-entry-clean {
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          text-align: center;
          gap: 3px;
          width: 100%;
          height: 100%;
          min-height: 76px;
          padding: 8px 6px;
          box-sizing: border-box;
        }
        .slot-entry-clean .slot-code {
          font-size: 14px;
          font-weight: 700;
          color: #111827;
          line-height: 1.25;
          word-break: break-word;
        }
        /* NEW: Separate bold code from regular name */
        .slot-subject-line {
          display: flex;
          flex-wrap: wrap;
          justify-content: center;
          gap: 0;
          font-size: 13px;
          line-height: 1.3;
        }
        .slot-code-bold {
          font-weight: 700;
          color: #111827;
          word-break: break-word;
        }
        .slot-name-regular {
          font-weight: 400;
          color: #374151;
          word-break: break-word;
        }
        .slot-batch {
          font-size: 9px;
          font-weight: 600;
          color: #6b7280;
          margin-top: 2px;
          display: block;
        }
        .slot-room {
          font-size: 9px;
          font-weight: 400;
          color: #9ca3af;
          display: block;
        }
        .slot-entry-clean .slot-subject {
          font-size: 12px;
          font-weight: 500;
          color: #374151;
          line-height: 1.25;
          word-break: break-word;
        }
        .slot-entry-clean .slot-teacher {
          font-size: 10.5px;
          font-weight: 400;
          color: #6b7280;
          line-height: 1.2;
          word-break: break-word;
        }
        .timetable-table td {
          text-align: center;
          vertical-align: middle;
          min-width: 128px;
          height: 88px;
          padding: 0;
        }
        .timetable-table td.break-cell {
          vertical-align: middle;
        }
        .weekly-session-clean {
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          text-align: center;
          gap: 3px;
          width: 100%;
          height: 100%;
          min-height: 76px;
          padding: 8px 6px;
          box-sizing: border-box;
          border-radius: 10px;
        }
        .weekly-session-clean .slot-code {
          font-size: 14px;
          font-weight: 700;
          line-height: 1.25;
        }
        /* NEW: Apply separate formatting to weekly sessions too */
        .weekly-session-clean .slot-subject-line {
          display: flex;
          flex-wrap: wrap;
          justify-content: center;
          gap: 0;
          font-size: 13px;
          line-height: 1.3;
        }
        .weekly-session-clean .slot-code-bold {
          font-weight: 700;
          word-break: break-word;
        }
        .weekly-session-clean .slot-name-regular {
          font-weight: 400;
          word-break: break-word;
        }
        .weekly-session-clean .slot-batch {
          font-size: 9px;
          font-weight: 600;
          margin-top: 2px;
          display: block;
        }
        .weekly-session-clean .slot-room {
          font-size: 9px;
          font-weight: 400;
          display: block;
        }
        .weekly-session-clean .slot-subject {
          font-size: 12px;
          font-weight: 500;
          line-height: 1.25;
        }
        .weekly-session-clean .slot-teacher {
          font-size: 10.5px;
          font-weight: 400;
          line-height: 1.2;
        }
        .dashboard.dark .slot-entry-clean .slot-code,
        .dashboard.dark .weekly-session-clean .slot-code {
          color: #f9fafb;
        }
        .dashboard.dark .slot-code-bold {
          color: #f9fafb;
        }
        .dashboard.dark .slot-name-regular {
          color: #d1d5db;
        }
        .dashboard.dark .slot-entry-clean .slot-subject,
        .dashboard.dark .weekly-session-clean .slot-subject {
          color: #e5e7eb;
        }
        .dashboard.dark .slot-entry-clean .slot-teacher,
        .dashboard.dark .weekly-session-clean .slot-teacher {
          color: #9ca3af;
        }
      `}</style>
      <header className="dashboard-topbar">
        <div className="topbar-brand">
          <div>
            <span className="brand-tag">Academic Timetable</span>
            <h1>Academic Management Workspace</h1>
          </div>
        </div>
        <div className="topbar-actions">
          <div className="toolbar-pill">
            <FiTrendingUp />
            <span>Live academic insights</span>
          </div>
          <div className="search-field">
            <input
              type="text"
              value={searchQuery}
              onChange={handleSearchChange}
              onFocus={() => setIsSearchOpen(true)}
              onKeyDown={handleGlobalSearchKeyDown}
              placeholder="Search teachers, rooms, subjects..."
              aria-label="Global search"
            />
            {searchQuery ? (
              <button
                type="button"
                className="search-clear"
                onClick={() => {
                  setSearchQuery('');
                  setIsSearchOpen(false);
                }}
                aria-label="Clear search"
              >
                x
              </button>
            ) : (
              <span className="search-icon">Search</span>
            )}
            {isSearchOpen && searchQuery ? (
              <div className="search-results" role="listbox">
                {globalSearchSuggestions.length ? globalSearchSuggestions.map((suggestion, index) => (
                  <button
                    key={suggestion.id}
                    type="button"
                    className={`search-result ${index === activeSearchIndex ? 'active' : ''}`}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => runGlobalSearch(suggestion)}
                    role="option"
                    aria-selected={index === activeSearchIndex}
                  >
                    <span className="search-result-type">{suggestion.type}</span>
                    <span>
                      <strong>{suggestion.title}</strong>
                      <small>{suggestion.subtitle}</small>
                    </span>
                  </button>
                )) : (
                  <div className="search-empty">No matches found</div>
                )}
              </div>
            ) : null}
          </div>
          <button type="button" className="icon-btn" aria-label="Notifications">
            <FiBell />
          </button>
          <button type="button" className="icon-btn theme-toggle" onClick={handleThemeToggle} aria-label="Toggle theme">
            {theme === 'light' ? <FiMoon /> : <FiSun />}
          </button>
          <div className="profile-chip">
            <span>{user?.first_name} {user?.last_name}</span>
            <button className="btn-logout" onClick={handleLogout}>
              <FiLogOut />
              Logout
            </button>
          </div>
        </div>
      </header>

      <NotificationCenter notifications={toastNotifications} onDismiss={dismissNotification} />

      <div className="dashboard-shell">
        <aside className="dashboard-sidebar">
          <div className="sidebar-brand">
            <div className="sidebar-logo">AT</div>
            <p>Academic Timetable</p>
          </div>
          <nav className="sidebar-nav">
            {sidebarItems.map((item) => {
              const SidebarIcon = item.icon;
              return (
                <button
                  key={item.id}
                  className={`sidebar-link ${activeTab === item.id ? 'active' : ''}`}
                  onClick={() => handleSidebarClick(item.id)}
                >
                  <SidebarIcon />
                  <span>{item.label}</span>
                  <FiChevronRight className="sidebar-chevron" />
                </button>
              );
            })}
          </nav>
          <div className="sidebar-footer">
            <span>Current role</span>
            <strong>{user?.role || 'teacher'}</strong>
          </div>
        </aside>

        <main className="dashboard-main">
          {globalError ? <div className="page-error">{globalError}</div> : null}
          {uploadStatus ? <div className="page-success">{uploadStatus}</div> : null}
          {userUploadStatus ? <div className="page-success">{userUploadStatus}</div> : null}

          <div className="dashboard-content">
        {activeTab === 'overview' ? (
          <section className="overview-section modern-overview">
            <motion.div
              className="welcome-panel"
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35 }}
            >
              <div>
                <span className="welcome-kicker">{getGreeting(now)}</span>
                <h2>Welcome back, {user?.first_name || 'there'}</h2>
                <p>{formatLongDate(now)} | {formatClock(now)}</p>
              </div>
              <div className="welcome-status">
                <FiClock />
                <span>Live academic operations</span>
              </div>
            </motion.div>

            <div className="modern-stats-grid">
              {dashboardStats.map((item) => (
                <DashboardStatCard
                  key={item.label}
                  {...item}
                  loading={loading.stats}
                />
              ))}
            </div>

            <div className="dashboard-analytics-grid">
              <DashboardPanel title="Timetables by Department" subtitle="Generated schedules grouped by department">
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={departmentChartData} layout="vertical" margin={{ left: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} />
                    <YAxis type="category" dataKey="name" width={66} />
                    <Tooltip cursor={{ fill: 'rgba(37, 99, 235, 0.06)' }} />
                    <Bar dataKey="generated" name="Timetables" fill="#2563eb" radius={[0, 8, 8, 0]} animationDuration={650} />
                  </BarChart>
                </ResponsiveContainer>
              </DashboardPanel>

              <DashboardPanel title="Teacher Workload" subtitle="Scheduled sessions per teacher">
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={teacherWorkloadData} layout="vertical" margin={{ left: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} />
                    <YAxis type="category" dataKey="name" width={92} tick={{ fontSize: 12 }} />
                    <Tooltip cursor={{ fill: 'rgba(124, 58, 237, 0.06)' }} />
                    <Bar dataKey="sessions" name="Sessions" fill="#7c3aed" radius={[0, 8, 8, 0]} animationDuration={650} />
                  </BarChart>
                </ResponsiveContainer>
              </DashboardPanel>

              <DashboardPanel title="Subject Distribution" subtitle="Sessions allocated by subject">
                <ResponsiveContainer width="100%" height={220}>
                  <PieChart>
                    <Pie data={subjectDistributionData} dataKey="sessions" nameKey="name" innerRadius={54} outerRadius={82} paddingAngle={3} animationDuration={650}>
                      {subjectDistributionData.map((entry, index) => <Cell key={entry.name} fill={chartPalette[index % chartPalette.length]} />)}
                    </Pie>
                    <Tooltip />
                    <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                  </PieChart>
                </ResponsiveContainer>
              </DashboardPanel>

              <DashboardPanel title="Classroom Utilization" subtitle="Daily allocation percentage">
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={classroomUtilizationData}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="day" /><YAxis unit="%" domain={[0, 100]} />
                    <Tooltip formatter={(value) => `${value}%`} />
                    <Line type="monotone" dataKey="utilization" name="Utilization" stroke="#06b6d4" strokeWidth={3} dot={{ r: 4 }} animationDuration={650} />
                  </LineChart>
                </ResponsiveContainer>
              </DashboardPanel>

              <DashboardPanel title="Lab Utilization" subtitle="Laboratory capacity allocation">
                <ResponsiveContainer width="100%" height={220}>
                  <PieChart>
                    <Pie data={labUtilizationData} dataKey="value" nameKey="name" innerRadius={54} outerRadius={82} paddingAngle={4} animationDuration={650}>
                      {labUtilizationData.map((entry, index) => <Cell key={entry.name} fill={index === 0 ? '#f59e0b' : '#dbeafe'} />)}
                    </Pie>
                    <Tooltip formatter={(value) => `${value}%`} />
                    <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
                  </PieChart>
                </ResponsiveContainer>
              </DashboardPanel>

              <DashboardPanel title="Weekly Timetable Generation" subtitle="Scheduled sessions across the academic week">
                <ResponsiveContainer width="100%" height={220}>
                  <AreaChart data={weeklyTrendData}>
                    <defs><linearGradient id="weeklyFill" x1="0" y1="0" x2="0" y2="1"><stop offset="5%" stopColor="#10b981" stopOpacity={0.32} /><stop offset="95%" stopColor="#10b981" stopOpacity={0} /></linearGradient></defs>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="day" /><YAxis allowDecimals={false} /><Tooltip />
                    <Area type="monotone" dataKey="sessions" name="Sessions" stroke="#10b981" strokeWidth={3} fill="url(#weeklyFill)" animationDuration={650} />
                  </AreaChart>
                </ResponsiveContainer>
              </DashboardPanel>

              <DashboardPanel title="Timetable Completion" subtitle="Section scheduling progress">
                <div className="completion-chart">
                  <ResponsiveContainer width="100%" height={180}>
                    <PieChart><Pie data={[{ name: 'Complete', value: visibleCompletionRate }, { name: 'Remaining', value: 100 - visibleCompletionRate }]} dataKey="value" innerRadius={56} outerRadius={76} startAngle={90} endAngle={-270} paddingAngle={2}><Cell fill="#10b981" /><Cell fill="#e2e8f0" /></Pie><Tooltip formatter={(value) => `${value}%`} /></PieChart>
                  </ResponsiveContainer>
                  <strong>{visibleCompletionRate}%</strong><span>{hasSessionData ? 'sections scheduled' : 'no timetable data'}</span>
                </div>
              </DashboardPanel>

              <DashboardPanel title="Department Comparison" subtitle="Scheduled versus pending workload" className="wide-panel">
                <ResponsiveContainer width="100%" height={260}>
                  <BarChart data={departmentChartData}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="name" /><YAxis allowDecimals={false} /><Tooltip /><Legend />
                    <Bar dataKey="scheduled" name="Scheduled" stackId="a" fill="#2563eb" radius={[0, 0, 4, 4]} animationDuration={650} />
                    <Bar dataKey="pending" name="Pending" stackId="a" fill="#f59e0b" radius={[4, 4, 0, 0]} animationDuration={650} />
                  </BarChart>
                </ResponsiveContainer>
              </DashboardPanel>
            </div>

            <div className="dashboard-workspace-grid">
              <DashboardPanel title="Quick Actions" subtitle="Jump into common admin workflows" className="quick-actions-panel">
                <div className="quick-action-grid">
                  {quickActions.map((action) => {
                    const ActionIcon = action.icon;
                    return (
                      <motion.button
                        key={action.title}
                        type="button"
                        className="quick-action-card"
                        whileHover={{ y: -4 }}
                        onClick={action.action}
                      >
                        <ActionIcon />
                        <strong>{action.title}</strong>
                        <span>{action.description}</span>
                      </motion.button>
                    );
                  })}
                </div>
              </DashboardPanel>

              <DashboardPanel title="Recent Activities" subtitle="Latest operational updates">
                <div className="activity-timeline">
                  {recentActivities.map((activity) => (
                    <div key={activity.title} className="activity-item">
                      <span />
                      <div>
                        <strong>{activity.title}</strong>
                        <p>{activity.detail}</p>
                        <small>{activity.time}</small>
                      </div>
                    </div>
                  ))}
                </div>
              </DashboardPanel>

              <DashboardPanel title="Notifications" subtitle="Items needing attention">
                <div className="notification-list">
                  {dashboardAlerts.map((notification) => (
                    <div key={notification.label} className={`notification-item ${notification.tone}`}>
                      <FiAlertTriangle />
                      <span>{notification.label}</span>
                      <strong>{notification.count}</strong>
                    </div>
                  ))}
                </div>
              </DashboardPanel>

              <DashboardPanel title="Academic Calendar" subtitle={now.toLocaleDateString(undefined, { month: 'long', year: 'numeric' })}>
                <div className="calendar-widget">
                  {['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].map((day) => (
                    <strong key={day}>{day}</strong>
                  ))}
                  {calendarDays.map((day, index) => {
                    const isToday = day
                      && day.getDate() === now.getDate()
                      && day.getMonth() === now.getMonth()
                      && day.getFullYear() === now.getFullYear();
                    return (
                      <span key={day ? day.toISOString() : `empty-${index}`} className={isToday ? 'today' : ''}>
                        {day ? day.getDate() : ''}
                      </span>
                    );
                  })}
                </div>
              </DashboardPanel>

              <DashboardPanel title="Performance Summary" subtitle="Operational health indicators">
                <div className="performance-list">
                  {performanceItems.map((item) => (
                    <PerformanceBar key={item.label} {...item} />
                  ))}
                </div>
              </DashboardPanel>
            </div>
          </section>
        ) : null}

        {activeTab === 'profile' ? (
          <section className="profile-section">
            <h2>My Profile</h2>
            <div className="panel">
              <div className="detail-grid">
                <div className="detail-item">
                  <label>Full Name</label>
                  <span>{user?.first_name} {user?.last_name}</span>
                </div>
                <div className="detail-item">
                  <label>Email</label>
                  <span>{user?.email}</span>
                </div>
                <div className="detail-item">
                  <label>Role</label>
                  <span className={`role-badge role-${user?.role || 'teacher'}`}>
                    {user?.role === 'admin' ? 'Administrator' : 'Teacher'}
                  </span>
                </div>
                <div className="detail-item">
                  <label>Institution</label>
                  <span>{user?.institution_code || 'Institution'}</span>
                </div>
              </div>
              <div className="form-actions">
                <button className="btn-secondary" type="button" onClick={() => navigate('/change-password')}>
                  Change My Password
                </button>
              </div>
            </div>
          </section>
        ) : null}

        {activeTab === 'users' ? (
          <section className="users-section">
            <h2>Institution Users</h2>
            {isAdmin ? (
              <>
              <div className="user-stats-grid">
                <div className="mini-stat-card">
                  <span>Total Users</span>
                  <strong>{userStats.total}</strong>
                </div>
                <div className="mini-stat-card">
                  <span>Teachers</span>
                  <strong>{userStats.teachers}</strong>
                </div>
                <div className="mini-stat-card">
                  <span>Admins</span>
                  <strong>{userStats.admins}</strong>
                </div>
                <div className="mini-stat-card">
                  <span>Active</span>
                  <strong>{userStats.active}</strong>
                </div>
              </div>

              <div className="split-grid">
                <form className="panel form-panel" onSubmit={handleAddUser}>
                  <h3>Add User</h3>
                  <input name="first_name" value={userForm.first_name} onChange={handleUserFormChange} placeholder="First name" required />
                  <input name="last_name" value={userForm.last_name} onChange={handleUserFormChange} placeholder="Last name" required />
                  <input name="email" type="email" value={userForm.email} onChange={handleUserFormChange} placeholder="Email" required />
                  <input name="password" type="password" value={userForm.password} onChange={handleUserFormChange} placeholder="Temporary password" required />
                  <select name="role" value={userForm.role} onChange={handleUserFormChange}>
                    <option value="teacher">Teacher</option>
                    <option value="admin">Admin</option>
                  </select>
                  <button className="btn-primary" type="submit" disabled={loading.addUser}>
                    {loading.addUser ? 'Saving...' : 'Create User'}
                  </button>
                </form>

                <div className="panel form-panel">
                  <h3>Bulk Upload Users</h3>
                  <input
                    ref={userCsvInputRef}
                    type="file"
                    accept=".csv,text/csv"
                    hidden
                    onChange={handleUserCsvSelection}
                  />
                  <span className="upload-hint">Required columns: first_name, last_name, email, role</span>
                  <span className="upload-hint">Accounts use Default@123 and must change password on first login.</span>
                  <button
                    type="button"
                    className="btn-primary"
                    onClick={() => userCsvInputRef.current?.click()}
                    disabled={loading.uploadUsers}
                  >
                    {loading.uploadUsers ? 'Uploading...' : 'Choose User CSV'}
                  </button>
                  {userUploadErrors.length > 0 ? (
                    <div className="upload-errors">
                      <strong>Skipped rows</strong>
                      {userUploadErrors.slice(0, 8).map((rowError) => (
                        <span key={`${rowError.row}-${rowError.email || 'blank'}`}>
                          Row {rowError.row}: {rowError.email || 'no email'} - {(rowError.errors || []).join(', ')}
                        </span>
                      ))}
                      {userUploadErrors.length > 8 ? <span>{userUploadErrors.length - 8} more rows skipped.</span> : null}
                    </div>
                  ) : null}
                </div>

                <div className="panel users-list-panel">
                  <div className="panel-header">
                    <div>
                      <h3>Directory</h3>
                      <p className="panel-subtitle">Search and review academic staff without exposing private details on the card.</p>
                    </div>
                    <button className="btn-secondary" onClick={refreshUsers} disabled={loading.users}>
                      {loading.users ? 'Refreshing...' : 'Refresh'}
                    </button>
                  </div>
                  <div className="user-toolbar">
                    <input
                      value={userSearchQuery}
                      onChange={handleUserSearchChange}
                      placeholder="Search users"
                      aria-label="Search users"
                    />
                    <select
                      value={userRoleFilter}
                      onChange={(event) => {
                        setUserRoleFilter(event.target.value);
                        setUserPage(1);
                      }}
                      aria-label="Filter by role"
                    >
                      <option value="all">All roles</option>
                      <option value="teacher">Teachers</option>
                      <option value="admin">Admins</option>
                    </select>
                    <select
                      value={userDepartmentFilter}
                      onChange={(event) => {
                        setUserDepartmentFilter(event.target.value);
                        setUserPage(1);
                      }}
                      aria-label="Filter by department"
                    >
                      <option value="all">All departments</option>
                      {userDepartments.map((department) => (
                        <option key={department} value={department}>{department}</option>
                      ))}
                    </select>
                  </div>

                  {loading.users ? (
                    <div className="empty-state">Loading institution users...</div>
                  ) : users.length === 0 ? (
                    <div className="empty-state">No users are available yet. Create a user or upload a CSV to populate the directory.</div>
                  ) : filteredUsers.length === 0 ? (
                    <div className="empty-state">No users match the current search and filters.</div>
                  ) : (
                    <div className="user-cards-grid">
                    {paginatedUsers.map((item) => {
                      const isCurrentUser = item.id === user?.id;
                      const canViewDetails = isAdmin || isCurrentUser;
                      const initials = `${item.first_name?.[0] || ''}${item.last_name?.[0] || ''}`.toUpperCase() || 'AT';

                      return (
                        <div key={item.id} className="user-card">
                          <div className="user-avatar" aria-hidden="true">{initials}</div>
                          <div className="user-card-header">
                            <h4 className="user-name">{item.first_name} {item.last_name}</h4>
                            <span className={`role-badge role-${item.role}`}>
                              {item.role === 'admin' ? 'Admin' : 'Teacher'}
                            </span>
                          </div>
                          <div className="availability-line">
                            <span className={`availability-dot ${item.status === 'inactive' ? 'inactive' : 'active'}`} />
                            {item.status === 'inactive' ? 'Inactive' : 'Available'}
                          </div>
                          {canViewDetails && (
                            <button
                              type="button"
                              className="btn-secondary btn-small view-details-btn"
                              onClick={() => handleViewUserDetails(item)}
                            >
                              View Details
                            </button>
                          )}
                        </div>
                      );
                    })}
                    </div>
                  )}
                  {filteredUsers.length > USERS_PAGE_SIZE ? (
                    <div className="pagination-row">
                      <button
                        className="btn-secondary btn-small"
                        type="button"
                        disabled={safeUserPage === 1}
                        onClick={() => setUserPage((page) => Math.max(1, page - 1))}
                      >
                        Previous
                      </button>
                      <span>Page {safeUserPage} of {totalUserPages}</span>
                      <button
                        className="btn-secondary btn-small"
                        type="button"
                        disabled={safeUserPage === totalUserPages}
                        onClick={() => setUserPage((page) => Math.min(totalUserPages, page + 1))}
                      >
                        Next
                      </button>
                    </div>
                  ) : null}
                </div>
              </div>
              </>
            ) : (
              <div className="panel users-list-panel">
                <div className="panel-header">
                  <div>
                    <h3>Directory</h3>
                    <p className="panel-subtitle">View institution user names.</p>
                  </div>
                  <button className="btn-secondary" onClick={refreshUsers} disabled={loading.users}>
                    {loading.users ? 'Refreshing...' : 'Refresh'}
                  </button>
                </div>
                <div className="user-toolbar">
                  <input
                    value={userSearchQuery}
                    onChange={handleUserSearchChange}
                    placeholder="Search users"
                    aria-label="Search users"
                  />
                </div>

                {loading.users ? (
                  <div className="empty-state">Loading institution users...</div>
                ) : users.length === 0 ? (
                  <div className="empty-state">No users are available yet.</div>
                ) : filteredUsers.length === 0 ? (
                  <div className="empty-state">No users match the current search.</div>
                ) : (
                  <div className="user-cards-grid">
                    {paginatedUsers.map((item, index) => {
                      const displayName = item.name || `${item.first_name || ''} ${item.last_name || ''}`.trim() || 'Unnamed user';
                      const initials = displayName
                        .split(/\s+/)
                        .slice(0, 2)
                        .map((part) => part[0] || '')
                        .join('')
                        .toUpperCase() || 'U';
                      const isCurrentUser = item.id === user?.id;

                      return (
                        <div key={`${displayName}-${index}`} className="user-card">
                          <div className="user-avatar" aria-hidden="true">{initials}</div>
                          <div className="user-card-header">
                            <h4 className="user-name">{displayName}</h4>
                            {item.role && (
                              <span className={`role-badge role-${item.role}`}>
                                {item.role === 'admin' ? 'Admin' : 'Teacher'}
                              </span>
                            )}
                          </div>
                          <div className="availability-line">
                            <span className={`availability-dot ${item.status === 'inactive' ? 'inactive' : 'active'}`} />
                            {item.status === 'inactive' ? 'Inactive' : 'Available'}
                          </div>
                          {isCurrentUser && (
                            <button
                              type="button"
                              className="btn-secondary btn-small view-details-btn"
                              onClick={() => handleViewUserDetails(item)}
                            >
                              View Details
                            </button>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
                {filteredUsers.length > USERS_PAGE_SIZE ? (
                  <div className="pagination-row">
                    <button
                      className="btn-secondary btn-small"
                      type="button"
                      disabled={safeUserPage === 1}
                      onClick={() => setUserPage((page) => Math.max(1, page - 1))}
                    >
                      Previous
                    </button>
                    <span>Page {safeUserPage} of {totalUserPages}</span>
                    <button
                      className="btn-secondary btn-small"
                      type="button"
                      disabled={safeUserPage === totalUserPages}
                      onClick={() => setUserPage((page) => Math.min(totalUserPages, page + 1))}
                    >
                      Next
                    </button>
                  </div>
                ) : null}
              </div>
            )}
          </section>
        ) : null}

        {activeTab === 'resources' ? (
          <section className="resources-section">
            <h2>Resources</h2>
            {isAdmin ? (
              <div className="split-grid">
                <div className="resource-forms-grid">
                <form className="panel form-panel" onSubmit={handleAddRoom}>
                  <h3>Add Room</h3>
                  <div className="resource-form-grid">
                    <input name="name" value={roomForm.name} onChange={handleRoomFormChange} placeholder="Room Name" required />
                    <input name="room_number" value={roomForm.room_number} onChange={handleRoomFormChange} placeholder="Room Number" required />
                    <input name="capacity" type="number" value={roomForm.capacity} onChange={handleRoomFormChange} placeholder="Capacity" required />
                    <select name="room_type" value={roomForm.room_type} onChange={handleRoomFormChange}>
                      <option value="lecture">Lecture</option>
                      <option value="lab">Lab</option>
                    </select>
                    <input name="building" value={roomForm.building} onChange={handleRoomFormChange} placeholder="Building / Location" required />
                    <input name="floor" type="number" value={roomForm.floor} onChange={handleRoomFormChange} placeholder="Floor" />
                    <label className="checkbox-row"><input name="has_projector" type="checkbox" checked={roomForm.has_projector} onChange={handleRoomFormChange} /> Projector</label>
                    <label className="checkbox-row"><input name="has_whiteboard" type="checkbox" checked={roomForm.has_whiteboard} onChange={handleRoomFormChange} /> Whiteboard</label>
                    <label className="checkbox-row"><input name="has_computers" type="checkbox" checked={roomForm.has_computers} onChange={handleRoomFormChange} /> Computers</label>
                  </div>
                  <div className="form-actions">
                    <button className="btn-primary" type="submit" disabled={!isAdmin || loading.addRoom}>
                      {loading.addRoom ? 'Saving...' : 'Add Room'}
                    </button>
                  </div>
                </form>

                <form className="panel form-panel" onSubmit={handleAddTimeSlot}>
                  <h3>Add Time Slot</h3>
                  <div className="resource-form-grid">
                    <input name="start_time" type="time" value={timeSlotForm.start_time} onChange={handleTimeSlotChange} required />
                    <input name="end_time" type="time" value={timeSlotForm.end_time} onChange={handleTimeSlotChange} required />
                    <input name="duration_minutes" type="number" value={timeSlotForm.duration_minutes} onChange={handleTimeSlotChange} placeholder="Duration minutes" />
                    <input name="slot_order" type="number" value={timeSlotForm.slot_order} onChange={handleTimeSlotChange} placeholder="Display order" required />
                  </div>
                  <div className="form-actions">
                    <button className="btn-success" type="submit" disabled={!isAdmin || loading.addSlot}>
                      {loading.addSlot ? 'Saving...' : 'Add Time Slot'}
                    </button>
                  </div>
                </form>
              </div>
              </div>
            ) : null}

            <div className="split-grid">
              <div className="panel">
                <h3>Rooms</h3>
                <div className="room-cards-grid">
                  {rooms.map((room) => (
                    isAdmin && editingRoomId === room.id ? (
                      <form key={room.id} className="room-card edit-resource-row" onSubmit={handleUpdateRoom}>
                        <div className="resource-edit-grid">
                          <input name="name" value={editingRoomForm.name} onChange={handleEditingRoomChange} placeholder="Room Name" required />
                          <input name="room_number" value={editingRoomForm.room_number} onChange={handleEditingRoomChange} placeholder="Room Number" required />
                          <input name="capacity" type="number" value={editingRoomForm.capacity} onChange={handleEditingRoomChange} placeholder="Capacity" required />
                          <select name="room_type" value={editingRoomForm.room_type} onChange={handleEditingRoomChange}>
                            <option value="lecture">Lecture</option>
                            <option value="lab">Lab</option>
                          </select>
                          <input name="building" value={editingRoomForm.building} onChange={handleEditingRoomChange} placeholder="Building" required />
                          <input name="floor" type="number" value={editingRoomForm.floor} onChange={handleEditingRoomChange} placeholder="Floor" />
                          <label className="checkbox-row"><input name="has_projector" type="checkbox" checked={editingRoomForm.has_projector} onChange={handleEditingRoomChange} /> Projector</label>
                          <label className="checkbox-row"><input name="has_whiteboard" type="checkbox" checked={editingRoomForm.has_whiteboard} onChange={handleEditingRoomChange} /> Whiteboard</label>
                          <label className="checkbox-row"><input name="has_computers" type="checkbox" checked={editingRoomForm.has_computers} onChange={handleEditingRoomChange} /> Computers</label>
                        </div>
                        <div className="resource-actions">
                          <button type="submit" className="btn-success btn-small" disabled={loading.editRoom}>
                            {loading.editRoom ? 'Saving...' : 'Save'}
                          </button>
                          <button type="button" className="btn-secondary btn-small" onClick={cancelEditingRoom} disabled={loading.editRoom}>
                            Cancel
                          </button>
                        </div>
                      </form>
                    ) : (
                      <div key={room.id} className="room-card">
                        <div className="room-card-header">
                          <h4 className="room-name">{room.name || room.room_number}</h4>
                          <span className={`type-badge type-${room.room_type}`}>
                            {room.room_type === 'lab' ? 'Lab' : 'Lecture'}
                          </span>
                        </div>
                        <button
                          type="button"
                          className="btn-secondary btn-small view-details-btn"
                          onClick={() => handleViewRoomDetails(room)}
                        >
                          View Room
                        </button>
                        {isAdmin && (
                          <div className="room-card-actions">
                            <button
                              type="button"
                              className="btn-secondary btn-small"
                              onClick={() => startEditingRoom(room)}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="btn-danger btn-small"
                              onClick={() => handleDeleteRoom(room.id)}
                            >
                              Delete
                            </button>
                          </div>
                        )}
                      </div>
                    )
                  ))}
                </div>
              </div>

              <div className="panel">
                <h3>Time Slots</h3>
                <div className="time-slot-cards-grid">
                  {timeSlots.map((slot) => (
                    isAdmin && editingTimeSlotId === slot.id ? (
                      <form key={slot.id} className="time-slot-card edit-resource-row" onSubmit={handleUpdateTimeSlot}>
                        <div className="resource-edit-grid">
                          <input name="start_time" type="time" value={editingTimeSlotForm.start_time} onChange={handleEditingTimeSlotChange} required />
                          <input name="end_time" type="time" value={editingTimeSlotForm.end_time} onChange={handleEditingTimeSlotChange} required />
                          <input name="duration_minutes" type="number" value={editingTimeSlotForm.duration_minutes} onChange={handleEditingTimeSlotChange} placeholder="Duration minutes" />
                          <input name="slot_order" type="number" value={editingTimeSlotForm.slot_order} onChange={handleEditingTimeSlotChange} placeholder="Display order" required />
                        </div>
                        <div className="form-actions resource-actions">
                          <button type="submit" className="btn-success btn-small" disabled={loading.editSlot}>
                            {loading.editSlot ? 'Saving...' : 'Save'}
                          </button>
                          <button type="button" className="btn-secondary btn-small" onClick={cancelEditingTimeSlot} disabled={loading.editSlot}>
                            Cancel
                          </button>
                        </div>
                      </form>
                    ) : (
                      <div key={slot.id} className="time-slot-card">
                        <div className="time-slot-header">
                          <div className="time-range">
                            <span className="start-time">{slot.start_time}</span>
                            <span className="time-separator">-</span>
                            <span className="end-time">{slot.end_time}</span>
                          </div>
                          <span className="duration">{slot.duration_minutes} minutes</span>
                        </div>
                        <div className="time-slot-meta">
                          <span className="slot-order">Order: {slot.slot_order}</span>
                        </div>
                        {isAdmin && (
                          <div className="time-slot-actions">
                            <button
                              type="button"
                              className="btn-secondary btn-small"
                              onClick={() => startEditingTimeSlot(slot)}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="btn-danger btn-small"
                              onClick={() => handleDeleteTimeSlot(slot.id)}
                            >
                              Delete
                            </button>
                          </div>
                        )}
                      </div>
                    )
                  ))}
                </div>
              </div>
            </div>
          </section>
        ) : null}

        {activeTab === 'timetable' ? (
          <section className="timetable-section">
            <h2>Timetable Management</h2>

            <div className="panel filters-panel">
              <h3>Academic / Class Timetable Filters</h3>
              <div className="filters-grid">
                <select
                  value={selectedTimetableId}
                  onChange={(event) => setSelectedTimetableId(event.target.value)}
                  disabled={!timetables.length}
                >
                  <option value="">Latest loaded timetable</option>
                  {timetables.map((timetable) => (
                    <option key={timetable.id} value={timetable.id}>
                      {timetable.name} - {timetable.semester || 'Semester'}
                    </option>
                  ))}
                </select>
                <select name="dept" value={filters.dept} onChange={handleFilterChange}>
                  <option value="">Select Department</option>
                  {lookupOptions.departments.map((department) => (
                    <option key={department.id} value={department.id}>{department.name}</option>
                  ))}
                </select>
                <select name="sem" value={filters.sem} onChange={handleFilterChange}>
                  <option value="">All Semesters</option>
                  {lookupOptions.semesters.map((semester) => (
                    <option key={semester.id} value={semester.id}>{semester.name}</option>
                  ))}
                </select>
                <select name="section" value={filters.section} onChange={handleFilterChange}>
                  <option value="">Select Section</option>
                  {filteredSections.map((section) => (
                    <option key={section.id} value={section.id}>{section.name}</option>
                  ))}
                </select>
              </div>
              <div className="row-actions">
                <button className="btn-secondary" onClick={fetchTimetables} disabled={loading.timetables}>
                  {loading.timetables ? 'Loading...' : 'Load Timetables'}
                </button>
                <button className="btn-secondary" onClick={handleResetFilters} disabled={loading.timetables}>
                  Reset Filters
                </button>
              </div>
            </div>

            <div className="panel">
              <h3>Results</h3>
              <div className="export-panel">
                <div>
                  <p className="export-heading">Download generated timetables</p>
                  <p className="export-help">Export the timetable view as Excel or PDF once it has been loaded.</p>
                </div>
                <div className="export-actions">
                  <button
                    className="btn-secondary export-button"
                    type="button"
                    onClick={handleExportExcel}
                    disabled={exportDisabled || loading.exportExcel}
                  >
                    {loading.exportExcel ? 'Preparing Excel...' : <><FiFileText /> Download as Excel</>}
                  </button>
                  <button
                    className="btn-secondary export-button"
                    type="button"
                    onClick={handleExportPdf}
                    disabled={exportDisabled || loading.exportPdf}
                  >
                    {loading.exportPdf ? 'Preparing PDF...' : <><FiFile /> Download as PDF</>}
                  </button>
                </div>
              </div>
              {exportError ? <div className="page-error export-message">{exportError}</div> : null}
              {exportStatus ? <div className="page-success export-message">{exportStatus}</div> : null}
              {timetables.length === 0 ? (
                <p>No timetable found.</p>
              ) : (
                <div className="timetable-list">
                  {timetables.map((timetable) => (
                    <div key={timetable.id} className={`timetable-card ${selectedTimetable?.id === timetable.id ? 'selected' : ''}`}>
                      <div className="panel-header">
                        <div>
                          <strong>{timetable.name}</strong>
                          <span>{timetable.semester}</span>
                        </div>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                          <span className="pill">Fitness {Number(timetable.fitness_score || 0).toFixed(2)}</span>
                          <button
                            className="btn-secondary btn-small"
                            type="button"
                            onClick={() => setSelectedTimetableId(timetable.id)}
                          >
                            {selectedTimetable?.id === timetable.id ? 'Selected' : 'Use'}
                          </button>
                          <div className="panel-actions">
                            <DownloadTimetable
                              onExcel={() => exportTimetableCard(timetable, 'excel')}
                              onPdf={() => exportTimetableCard(timetable, 'pdf')}
                              disabled={false}
                              loading={{ excel: loading.exportExcel, pdf: loading.exportPdf }}
                            />
                          </div>
                        </div>
                      </div>
                      <div className="timetable-grid-stack">
                        {buildTimetableSections(timetable, filters, lookupOptions).map((sectionGrid) => (
                          <div key={`${timetable.id}-${sectionGrid.sectionName}`} className="timetable-sheet">
                            <div className="timetable-sheet-header">
                              <h4>{user?.institution_code || 'Institution'} Timetable</h4>
                              <p>{sectionGrid.departmentName} | {sectionGrid.semesterName} | Section {sectionGrid.sectionName} | {sectionGrid.roomLabel}</p>
                            </div>
                            <div className="timetable-table-wrap">
                              <table className="timetable-table">
                                <thead>
                                  <tr>
                                    <th>Day / Time</th>
                                    {sectionGrid.timelineColumns.map((column) => (
                                      <th
                                        key={column.key}
                                        className={column.type === 'break' ? 'break-header' : ''}
                                      >
                                        {column.type === 'break'
                                          ? `${column.label}\n${column.startTime} - ${column.endTime}`
                                          : column.label}
                                      </th>
                                    ))}
                                  </tr>
                                </thead>
                                <tbody>
                                  {sectionGrid.grid.map((dayRow, rowIndex) => (
                                    <tr key={dayRow.day}>
                                      <th>{dayRow.day}</th>
                                      {dayRow.cells.map((cellSessions, index) => {
                                        const column = sectionGrid.timelineColumns[index];

                                        // Merge the break columns into a single cell spanning
                                        // every day row instead of repeating the label per day.
                                        if (column.type === 'break') {
                                          if (rowIndex !== 0) {
                                            return null;
                                          }
                                          return (
                                            <td
                                              key={`break-${column.key}`}
                                              className="break-cell"
                                              rowSpan={sectionGrid.grid.length}
                                            >
                                              <span className="break-label">{column.label}</span>
                                            </td>
                                          );
                                        }

                                        const previousSessions = dayRow.cells[index - 1] || [];
                                        const previousHasLabSpan = previousSessions.some((session) => session.duration_slots >= 2);
                                        if (previousHasLabSpan && previousSessions[0]) {
                                          const labSession = previousSessions[0];
                                          const labDuration = labSession.duration_slots || 1;
                                          const currentSlotIndex = sectionGrid.timelineColumns.findIndex(col => col.slot === column.slot);
                                          const labStartIndex = sectionGrid.timelineColumns.findIndex(col => col.slot === (labSession.time_slot || labSession.time_slot_display || ''));
                                          if (currentSlotIndex > labStartIndex && currentSlotIndex < labStartIndex + labDuration) {
                                            return null;
                                          }
                                        }

                                        const hasLabSpan = cellSessions.some((session) => session.duration_slots >= 2);
                                        const colSpan = hasLabSpan && cellSessions[0] ? cellSessions[0].duration_slots : 1;

                                        return (
                                          <td
                                            key={`${dayRow.day}-${column.key}`}
                                            colSpan={colSpan}
                                          >
                                            {cellSessions.length === 0 ? (
                                              <span className="slot-empty">-</span>
                                            ) : (
                                              cellSessions.map((session) => {
                                                const subjectCode = session.subject_code || '';
                                                const subjectName = session.subject || '';
                                                const lecturerName = [session.teacher, session.secondary_teacher]
                                                  .filter(Boolean)
                                                  .join(' / ') || 'Faculty TBD';
                                                const roomInfo = session.is_lab ? (session.room || '') : '';
                                                return (
                                                  <div
                                                    key={session.id}
                                                    className={`slot-entry-clean ${session.is_lab ? 'lab-entry' : ''}`}
                                                  >
                                                    {/* Subject code (BOLD) - Name (REGULAR) */}
                                                    <div className="slot-subject-line">
                                                      <span className="slot-code-bold">{subjectCode || 'Subject TBD'}</span>
                                                      {subjectName && <span className="slot-name-regular"> {subjectName}</span>}
                                                    </div>
                                                    <span className="slot-teacher">{lecturerName}</span>
                                                    {session.is_lab && <span className="slot-batch">{session.batch || ''}</span>}
                                                    {roomInfo && <span className="slot-room">{roomInfo}</span>}
                                                  </div>
                                                );
                                              })
                                            )}
                                          </td>
                                        );
                                      })}
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        ) : null}

        {activeTab === 'teacher' ? (
          <section className="teacher-section">
            <div className="panel dashboard-section-header">
              <div>
                <h2>Teacher Timetables</h2>
                <p>Select a teacher first. Detailed schedules are available only to administrators or the respective teacher.</p>
              </div>
              <button className="btn-secondary" type="button" onClick={refreshTeachers} disabled={loading.teachers}>
                {loading.teachers ? 'Refreshing...' : 'Refresh Teachers'}
              </button>
            </div>

            <div className="panel filters-panel">
              <h3>Find Teacher</h3>
              <div className="filters-grid">
                <input
                  value={teacherFilters.search}
                  onChange={(event) => setTeacherFilters((previous) => ({ ...previous, search: event.target.value }))}
                  placeholder="Search teacher name"
                />
                <select
                  value={teacherFilters.department}
                  onChange={(event) => setTeacherFilters((previous) => ({ ...previous, department: event.target.value }))}
                >
                  <option value="">All Departments</option>
                  {teacherDepartments.map((department) => (
                    <option key={department} value={department}>{department}</option>
                  ))}
                </select>
                <select
                  value={teacherFilters.subject}
                  onChange={(event) => setTeacherFilters((previous) => ({ ...previous, subject: event.target.value }))}
                >
                  <option value="">All Subjects</option>
                  {allTeacherSubjects.map((subject) => (
                    <option key={subject.id} value={subject.id}>{subject.code || subject.name}</option>
                  ))}
                </select>
                <select
                  value={teacherFilters.semester}
                  onChange={(event) => setTeacherFilters((previous) => ({ ...previous, semester: event.target.value }))}
                >
                  <option value="">All Semesters</option>
                  {lookupOptions.semesters.map((semester) => (
                    <option key={semester.id} value={semester.semester_number}>{semester.name}</option>
                  ))}
                </select>
                <select
                  value={teacherFilters.mode}
                  onChange={(event) => setTeacherFilters((previous) => ({ ...previous, mode: event.target.value }))}
                >
                  <option value="">Lab / Theory</option>
                  <option value="lab">Lab capable</option>
                  <option value="theory">Theory</option>
                </select>
              </div>
            </div>

            {loading.teachers ? (
              <div className="empty-state">Loading teachers...</div>
            ) : filteredTeachers.length === 0 ? (
              <div className="empty-state">No teachers match the current filters.</div>
            ) : (
              <div className="teacher-card-grid">
                {filteredTeachers.map((teacher) => {
                  const initials = teacher.full_name?.split(' ').map((part) => part[0]).join('').slice(0, 2).toUpperCase() || 'AT';
                  const subjectNames = (teacher.subjects || []).slice(0, 3).map((subject) => subject.name || subject.code || 'Subject');
                  const assignedClasses = Math.max(3, Math.min(20, (teacher.weekly_workload || 10) - 2));
                  return (
                    <motion.article
                      key={teacher.id}
                      className="teacher-card"
                      whileHover={{ y: -4, scale: 1.01 }}
                      transition={{ type: 'spring', stiffness: 220, damping: 18 }}
                    >
                      <div className="teacher-card-main">
                        <div className="user-avatar teacher-avatar-small">{initials}</div>
                        <div>
                          <h3>{teacher.full_name}</h3>
                          <p>{teacher.department_name || teacher.department || 'Department not assigned'}</p>
                        </div>
                      </div>
                      <div className="teacher-card-details">
                        <div className="detail-pill"><FiBriefcase /><span>{teacher.employee_id || 'EMP-000'}</span></div>
                        <div className="detail-pill"><FiMail /><span>{teacher.email || 'Email unavailable'}</span></div>
                        <div className="detail-pill"><FiPhone /><span>{teacher.phone || 'Phone unavailable'}</span></div>
                      </div>
                      <div className="teacher-card-badges">
                        <span className={`status-badge ${teacher.status === 'inactive' ? 'inactive' : 'active'}`}>
                          {teacher.status === 'inactive' ? 'Inactive' : 'Active'}
                        </span>
                        {teacher.lab_capability ? <span className="type-badge type-lab">Lab capable</span> : null}
                      </div>
                      <div className="teacher-card-stats">
                        <div><strong>{subjectNames.length}</strong><span>Subjects</span></div>
                        <div><strong>{assignedClasses}</strong><span>Classes</span></div>
                        <div><strong>{teacher.weekly_workload || 0}</strong><span>Weekly hrs</span></div>
                      </div>
                      <div className="teacher-card-actions">
                        <button className="btn-secondary btn-small" type="button" onClick={() => handleViewTeacherTimetable(teacher)}>
                          <FiCalendar /> View Timetable
                        </button>
                        <button className="btn-secondary btn-small" type="button">
                          <FiDownload /> Download
                        </button>
                      </div>
                    </motion.article>
                  );
                })}
              </div>
            )}
          </section>
        ) : null}

        {activeTab === 'lab' ? (
          <section className="lab-section">
            <div className="panel dashboard-section-header">
              <div>
                <h2>Lab Timetables</h2>
                <p>Lab schedules are separated from teacher timetable logic and filtered by lab-specific fields.</p>
              </div>
              <button className="btn-secondary" type="button" onClick={() => refreshLabTimetable(labFilters)} disabled={loading.labs}>
                {loading.labs ? 'Loading...' : 'Load Lab Schedule'}
              </button>
            </div>

            <div className="panel filters-panel">
              <h3>Lab Filters</h3>
              <div className="filters-grid">
                <input
                  value={labFilters.search}
                  onChange={(event) => setLabFilters((previous) => ({ ...previous, search: event.target.value }))}
                  placeholder="Search lab subjects, rooms, batches..."
                />
                <select
                  value={labFilters.subject}
                  onChange={(event) => setLabFilters((previous) => ({ ...previous, subject: event.target.value }))}
                >
                  <option value="">All Lab Subjects</option>
                  {labSubjects.map(([subjectId, subject]) => (
                    <option key={subjectId} value={subjectId}>{subject}</option>
                  ))}
                </select>
                <select
                  value={labFilters.room}
                  onChange={(event) => setLabFilters((previous) => ({ ...previous, room: event.target.value }))}
                >
                  <option value="">All Lab Rooms</option>
                  {labRooms.map((room) => (
                    <option key={room.id} value={room.id}>{room.room_number || room.name}</option>
                  ))}
                </select>
                <select
                  value={labFilters.batch}
                  onChange={(event) => setLabFilters((previous) => ({ ...previous, batch: event.target.value }))}
                >
                  <option value="">All Batches</option>
                  {labBatches.map((batch) => (
                    <option key={batch} value={batch}>{batch}</option>
                  ))}
                </select>
                <select
                  value={labFilters.section}
                  onChange={(event) => setLabFilters((previous) => ({ ...previous, section: event.target.value }))}
                >
                  <option value="">All Sections</option>
                  {labSections.map(([sectionId, section]) => (
                    <option key={sectionId} value={sectionId}>{section}</option>
                  ))}
                </select>
                <select
                  value={labFilters.semester}
                  onChange={(event) => setLabFilters((previous) => ({ ...previous, semester: event.target.value }))}
                >
                  <option value="">All Semesters</option>
                  {lookupOptions.semesters.map((semester) => (
                    <option key={semester.id} value={semester.id}>{semester.name}</option>
                  ))}
                </select>
                <select
                  value={labFilters.teacher}
                  onChange={(event) => setLabFilters((previous) => ({ ...previous, teacher: event.target.value }))}
                >
                  <option value="">All Teachers</option>
                  {teachers.map((teacher) => (
                    <option key={teacher.id} value={teacher.id}>{teacher.full_name}</option>
                  ))}
                </select>
              </div>
              <div className="row-actions">
                <button className="btn-primary" type="button" onClick={() => refreshLabTimetable(labFilters)} disabled={loading.labs}>
                  {loading.labs ? 'Loading...' : 'Apply Lab Filters'}
                </button>
                <button
                  className="btn-secondary"
                  type="button"
                  onClick={() => {
                    setLabFilters(initialLabFilters);
                    refreshLabTimetable(initialLabFilters);
                  }}
                  disabled={loading.labs}
                >
                  Reset
                </button>
              </div>
            </div>

            {labAnalytics ? (
              <div className="analytics-grid">
                <div className="mini-stat-card">
                  <span>Lab Sessions</span>
                  <strong>{filteredLabSessions.length}</strong>
                </div>
                <div className="mini-stat-card">
                  <span>Batch Occupancy</span>
                  <strong>{Object.keys(labAnalytics.batch_occupancy || {}).length}</strong>
                </div>
                <div className="mini-stat-card">
                  <span>Room Utilization</span>
                  <strong>{Object.keys(labAnalytics.room_utilization || {}).length}</strong>
                </div>
                <div className="mini-stat-card">
                  <span>Subject Allocation</span>
                  <strong>{Object.keys(labAnalytics.subject_allocation || {}).length}</strong>
                </div>
              </div>
            ) : null}

            <div className="weekly-schedule">
              {loading.labs ? (
                <div className="empty-state">Loading lab timetable...</div>
              ) : filteredLabSessions.length === 0 ? (
                <div className="empty-state">No lab sessions match the current filters.</div>
              ) : (
                <>
                {labSubjectGroups.map((group) => (
                  <section key={group.id} className="lab-subject-section">
                    <div className="lab-subject-header" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                        <span className="type-badge type-lab">{group.code || 'Lab'}</span>
                        <h3>{group.title}</h3>
                        <span className="muted-text">{group.sessions.length} sessions</span>
                      </div>
                      <div style={{ display: 'flex', gap: 8 }}>
                        <DownloadTimetable
                          onExcel={() => exportLabGroup(group, 'excel')}
                          onPdf={() => exportLabGroup(group, 'pdf')}
                          disabled={false}
                          loading={{ excel: loading.exportExcel, pdf: loading.exportPdf }}
                        />
                      </div>
                    </div>
                    <div className="lab-card-grid">
                      {group.sessions.map((session) => (
                        <article key={session.id} className="lab-session-card">
                          <div className="lab-session-top">
                            <span className="batch-chip">Batch {session.batch || 'TBD'}</span>
                            <strong>{session.day_of_week} · {session.time_slot_display || 'Time TBD'}</strong>
                          </div>
                          <p>{session.section ? `Section ${session.section}` : 'Section TBD'}</p>
                          <p>Room: {session.room || 'Lab TBD'}</p>
                          <div className="teacher-list">
                            <span>Teachers</span>
                            <strong>{session.teacher || 'Teacher TBD'}</strong>
                            <strong>{session.secondary_teacher || 'Second teacher TBD'}</strong>
                          </div>
                        </article>
                      ))}
                    </div>
                    <div className="weekly-schedule compact-week">
                      {Object.entries(groupSessionsByDay(group.sessions)).map(([day, sessions]) => (
                        <div key={day} className="day-schedule-card">
                          <h4>{day}</h4>
                          {sessions.map((session) => (
                            <div key={`${session.id}-row`} className="schedule-row lab-row">
                              <span className="schedule-time">{session.time_slot_display || 'Time TBD'}</span>
                              <div>
                                <strong>Batch {session.batch || 'TBD'} · {session.section || 'Section TBD'}</strong>
                                <p>{session.teacher || 'Teacher TBD'}{session.secondary_teacher ? ` / ${session.secondary_teacher}` : ''} · Room {session.room || 'TBD'}</p>
                              </div>
                            </div>
                          ))}
                        </div>
                      ))}
                    </div>
                  </section>
                ))}
                </>
              )}
            </div>
          </section>
        ) : null}

        {activeTab === 'upload' && isAdmin ? (
          <section className="upload-section">
            <h2>Workbook Upload</h2>
            <div className="panel upload-panel">
              <div className="upload-hero">
                <div>
                  <h3>Import ontology-style timetable data</h3>
                  <p>Upload an Excel workbook or CSV without manually reshaping the rows. The importer detects timetable sheets, resource sheets, and combined datasets automatically.</p>
                </div>
                <div className="upload-badges">
                  <span>Excel / CSV</span>
                  <span>Ontology datasets</span>
                  <span>Automatic validation</span>
                </div>
              </div>
              <div
                className={`upload-area ${isDragActive ? 'drag-active' : ''} ${loading.upload ? 'uploading' : ''}`}
                onClick={() => fileInputRef.current?.click()}
                onDragOver={(event) => {
                  event.preventDefault();
                  setIsDragActive(true);
                }}
                onDragLeave={(event) => {
                  event.preventDefault();
                  setIsDragActive(false);
                }}
                onDrop={async (event) => {
                  event.preventDefault();
                  setIsDragActive(false);
                  const [file] = event.dataTransfer.files || [];
                  const selectedSheets = selectedWorkbookSheets.length > 0 ? selectedWorkbookSheets : [];
                  await processCsvUpload(file, selectedSheets);
                }}
                role="button"
                tabIndex={0}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".csv,text/csv,.xlsx,.xlsm,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel.sheet.macroEnabled.12,.png,.jpg,.jpeg,.webp,.bmp,.tif,.tiff,image/png,image/jpeg,image/webp,image/bmp,image/tiff"
                  hidden
                  onChange={handleFileSelection}
                />
                <FiUploadCloud className="upload-icon" />
                <p>{loading.upload ? 'Processing workbook…' : 'Drop your timetable workbook here or browse files'}</p>
                <span className="upload-hint">Supports Excel workbooks, CSV files, and clear table images.</span>
                <span className="upload-hint">The parser will detect schedule sheets, teacher/subject/room/resource sheets, and combined datasets.</span>
                <button className="btn-primary" type="button" disabled={loading.upload}>
                  {loading.upload ? 'Importing...' : 'Choose file'}
                </button>
              </div>
              {detectedWorkbookSheets.length > 0 ? (
                <div className="upload-sheet-picker">
                  <strong>Detected worksheets</strong>
                  <p>Select one or more sheets to import. Leaving this empty imports all detected sheets.</p>
                  <div className="upload-sheet-list">
                    {detectedWorkbookSheets.map((sheet) => (
                      <label key={sheet} className="upload-sheet-option">
                        <input
                          type="checkbox"
                          checked={selectedWorkbookSheets.includes(sheet)}
                          onChange={(event) => {
                            const nextSelection = event.target.checked
                              ? [...selectedWorkbookSheets, sheet]
                              : selectedWorkbookSheets.filter((item) => item !== sheet);
                            setSelectedWorkbookSheets(nextSelection);
                          }}
                        />
                        <span>{sheet}</span>
                      </label>
                    ))}
                  </div>
                </div>
              ) : null}
              <div className="upload-guidance">
                <div>
                  <strong>Recommended workbook layout</strong>
                  <ul>
                    <li>One or more sheets with timetable columns such as department, semester, section, teacher, subject, room, day, start time, and end time.</li>
                    <li>Resource sheets for teachers, subjects, departments, sections, classrooms, or time slots.</li>
                    <li>Combined datasets that include weekly hour and room metadata.</li>
                  </ul>
                </div>
                <div>
                  <strong>What happens next</strong>
                  <ul>
                    <li>The system validates the workbook and creates the timetable records automatically.</li>
                    <li>Generated schedules appear in the Timetables view once the import is complete.</li>
                    <li>Any validation issues are surfaced directly in the UI.</li>
                  </ul>
                </div>
              </div>
            </div>
          </section>
        ) : null}
          </div>
        </main>
      </div>

      {/* Modals */}
      <UserDetailsModal
        isOpen={isUserModalOpen}
        onClose={handleCloseUserModal}
        userId={selectedUser?.id}
        currentUser={user}
        onRoleChange={handleUserRoleChange}
        onResetPassword={handleResetUserPassword}
        onDeleteUser={handleDeleteUser}
        onUserUpdated={handleUserUpdated}
      />

      <RoomDetailsModal
        isOpen={isRoomModalOpen}
        onClose={handleCloseRoomModal}
        room={selectedRoom}
        onExportExcel={(room) => exportRoomTimetable(room, 'excel')}
        onExportPdf={(room) => exportRoomTimetable(room, 'pdf')}
      />

      <Modal
        isOpen={isTeacherTimetableOpen}
        onClose={handleCloseTeacherTimetable}
        title={selectedTeacher ? `${selectedTeacher.full_name} Timetable` : 'Teacher Timetable'}
        size={isTeacherTimetableFullscreen ? 'fullscreen' : 'large'}
      >
        {loading.teacherTimetable ? (
          <div className="empty-state">Loading teacher timetable...</div>
        ) : !teacherTimetable || (teacherTimetable.sessions || []).length === 0 ? (
          <div className="empty-state">No scheduled classes found for this teacher.</div>
        ) : (
          <div className="modal-schedule">
            <div className="teacher-profile-summary">
              <div>
                <h3>{teacherTimetable.teacher?.full_name || selectedTeacher?.full_name}</h3>
                <p>{teacherTimetable.teacher?.department || selectedTeacher?.department || 'Department'} Department</p>
              </div>
              <div className="analytics-grid compact-analytics">
                <div className="mini-stat-card">
                  <span>Total Classes</span>
                  <strong>{teacherTimetable.summary?.total_classes ?? teacherTimetable.sessions.length}</strong>
                </div>
                <div className="mini-stat-card">
                  <span>Lab Hours</span>
                  <strong>{teacherTimetable.summary?.lab_hours ?? 0}</strong>
                </div>
                <div className="mini-stat-card">
                  <span>Free Slots</span>
                  <strong>{teacherTimetable.summary?.free_slots ?? 0}</strong>
                </div>
                <div className="mini-stat-card">
                  <span>Workload</span>
                  <strong>{teacherTimetable.summary?.workload_percentage ?? 0}%</strong>
                </div>
              </div>
            </div>
              <div className="timetable-modal-toolbar">
              <button
                type="button"
                className="btn-secondary btn-small"
                onClick={() => setIsTeacherTimetableFullscreen((value) => !value)}
              >
                {isTeacherTimetableFullscreen ? 'Exit Full Screen' : 'Expand'}
              </button>
              <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                <DownloadTimetable
                  onExcel={() => exportTeacherTimetable('excel')}
                  onPdf={() => exportTeacherTimetable('pdf')}
                  disabled={loading.teacherTimetable}
                  loading={{ excel: loading.exportExcel, pdf: loading.exportPdf }}
                />
              </div>
              <div className="zoom-control">
                <span>Zoom</span>
                <button type="button" className="btn-secondary btn-small" onClick={() => setTimetableZoom((value) => Math.max(0.8, Number((value - 0.1).toFixed(1))))}>-</button>
                <strong>{Math.round(timetableZoom * 100)}%</strong>
                <button type="button" className="btn-secondary btn-small" onClick={() => setTimetableZoom((value) => Math.min(1.4, Number((value + 0.1).toFixed(1))))}>+</button>
              </div>
            </div>
            <div className="weekly-grid-wrap" style={{ '--timetable-zoom': timetableZoom }}>
              <div className="weekly-grid">
                <div className="weekly-grid-corner">Time</div>
                {timetableDayOrder.map((day) => (
                  <div key={day} className="weekly-grid-header">{day}</div>
                ))}
                {fixedTimelineColumns.filter((column) => column.type === 'slot').map((slot) => (
                  <React.Fragment key={slot.key}>
                    <div className="weekly-grid-time">{slot.label}</div>
                    {timetableDayOrder.map((day) => {
                      const session = (teacherTimetable.sessions || []).find((item) => (
                        item.day_of_week === day && item.start_time === slot.startTime
                      ));
                      const subjectCode = session ? (session.subject_code || '') : '';
                      const subjectName = session ? (session.subject || '') : '';
                      const lecturerName = session
                        ? ([session.teacher, session.secondary_teacher].filter(Boolean).join(' / ') || 'Faculty TBD')
                        : '';
                      const roomInfo = session && session.is_lab ? (session.room || '') : '';

                      return (
                        <div key={`${day}-${slot.key}`} className="weekly-grid-cell">
                          {session ? (
                            <div className={`weekly-session-clean ${session.is_lab ? 'lab' : 'theory'}`}>
                              {/* Subject code (BOLD) - Name (REGULAR) */}
                              <div className="slot-subject-line">
                                <span className="slot-code-bold">{subjectCode || 'Subject TBD'}</span>
                                {subjectName && <span className="slot-name-regular"> – {subjectName}</span>}
                              </div>
                              <span className="slot-teacher">{lecturerName}</span>
                              {session.is_lab && <span className="slot-batch">{session.batch || ''}</span>}
                              {roomInfo && <span className="slot-room">{roomInfo}</span>}
                            </div>
                          ) : (
                            <span className="slot-empty">Free</span>
                          )}
                        </div>
                      );
                    })}
                  </React.Fragment>
                ))}
              </div>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        isOpen={Boolean(accessDeniedMessage)}
        onClose={() => setAccessDeniedMessage('')}
        title="Access Denied"
        size="small"
      >
        <p>{accessDeniedMessage}</p>
      </Modal>
    </div>
  );
};

export default Dashboard;
