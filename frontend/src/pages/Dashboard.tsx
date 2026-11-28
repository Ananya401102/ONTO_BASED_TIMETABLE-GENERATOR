import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import '../styles/dashboard.css';

interface DashboardStats {
  totalSemesters: number;
  totalTeachers: number;
  totalSections: number;
  activeTimetables: number;
}

const Dashboard: React.FC = () => {
  const navigate = useNavigate();
  const [stats, setStats] = useState<DashboardStats>({
    totalSemesters: 0,
    totalTeachers: 0,
    totalSections: 0,
    activeTimetables: 0
  });
  const [activeTab, setActiveTab] = useState('overview');
  const [user, setUser] = useState<any>(null);

  useEffect(() => {
    const userStr = localStorage.getItem('user');
    if (userStr) {
      setUser(JSON.parse(userStr));
    }
    fetchStats();
  }, []);

  const fetchStats = async () => {
    try {
      const response = await fetch('/api/admin/stats', {
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('access_token')}`
        }
      });
      const data = await response.json();
      setStats(data);
    } catch (error) {
      console.error('Error fetching stats:', error);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('user');
    navigate('/login');
  };

  return (
    <div className="dashboard">
      {/* Header */}
      <header className="dashboard-header">
        <div className="header-left">
          <h1>Academic Timetable Dashboard</h1>
          <p>Academic scheduling and resource management</p>
        </div>
        <div className="header-right">
          <span className="user-name">{user?.first_name} {user?.last_name}</span>
          <button onClick={handleLogout} className="btn-logout">Logout</button>
        </div>
      </header>

      {/* Navigation Tabs */}
      <nav className="dashboard-nav">
        <button
          className={`tab ${activeTab === 'overview' ? 'active' : ''}`}
          onClick={() => setActiveTab('overview')}
        >
          📈 Overview
        </button>
        <button
          className={`tab ${activeTab === 'users' ? 'active' : ''}`}
          onClick={() => setActiveTab('users')}
        >
          👥 Users
        </button>
        <button
          className={`tab ${activeTab === 'resources' ? 'active' : ''}`}
          onClick={() => setActiveTab('resources')}
        >
          🏫 Resources
        </button>
        <button
          className={`tab ${activeTab === 'timetable' ? 'active' : ''}`}
          onClick={() => setActiveTab('timetable')}
        >
          📅 Timetable
        </button>
        <button
          className={`tab ${activeTab === 'upload' ? 'active' : ''}`}
          onClick={() => setActiveTab('upload')}
        >
          📁 Upload
        </button>
      </nav>

      {/* Content Area */}
      <div className="dashboard-content">
        {activeTab === 'overview' && (
          <section className="overview-section">
            <h2>System Overview</h2>
            <div className="stats-grid">
              <div className="stat-card">
                <div className="stat-icon">📚</div>
                <div className="stat-info">
                  <h3>Semesters</h3>
                  <p className="stat-number">{stats.totalSemesters}</p>
                </div>
              </div>
              <div className="stat-card">
                <div className="stat-icon">👨‍🏫</div>
                <div className="stat-info">
                  <h3>Teachers</h3>
                  <p className="stat-number">{stats.totalTeachers}</p>
                </div>
              </div>
              <div className="stat-card">
                <div className="stat-icon">👥</div>
                <div className="stat-info">
                  <h3>Sections</h3>
                  <p className="stat-number">{stats.totalSections}</p>
                </div>
              </div>
              <div className="stat-card">
                <div className="stat-icon">✅</div>
                <div className="stat-info">
                  <h3>Active Timetables</h3>
                  <p className="stat-number">{stats.activeTimetables}</p>
                </div>
              </div>
            </div>
          </section>
        )}

        {activeTab === 'users' && (
          <section className="users-section">
            <h2>Manage Users</h2>
            <button className="btn-primary" onClick={() => navigate('/admin/users/create')}>
              + Add New User
            </button>
            <div className="users-table">
              {/* Users list will be populated here */}
              <p>User management interface</p>
            </div>
          </section>
        )}

        {activeTab === 'resources' && (
          <section className="resources-section">
            <h2>Manage Resources</h2>
            <div className="resource-tabs">
              <button className="resource-tab">Rooms</button>
              <button className="resource-tab">Time Slots</button>
              <button className="resource-tab">Departments</button>
            </div>
            <p>Resource management interface</p>
          </section>
        )}

        {activeTab === 'timetable' && (
          <section className="timetable-section">
            <h2>Timetable Management</h2>
            <button className="btn-success" onClick={() => navigate('/admin/timetable/generate')}>
              🔧 Generate New Timetable
            </button>
            <p>Timetable management interface</p>
          </section>
        )}

        {activeTab === 'upload' && (
          <section className="upload-section">
            <h2>CSV Data Upload</h2>
            <div className="upload-area">
              <p>Drag and drop CSV files here or click to upload</p>
            </div>
          </section>
        )}
      </div>
    </div>
  );
};

export default Dashboard;
