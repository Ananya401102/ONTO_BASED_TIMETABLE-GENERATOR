import React, { useCallback, useState, useEffect } from 'react';
import Modal from './Modal';
import { apiFetch } from '../lib/api';

const formatRole = (role) => (role === 'admin' ? 'Admin' : 'Teacher');
const emptyText = 'Not configured';
const weekDays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'];

const UserDetailsModal = ({ isOpen, onClose, userId, currentUser, onRoleChange, onResetPassword, onDeleteUser, onUserUpdated }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [newRole, setNewRole] = useState('');
  const [profileForm, setProfileForm] = useState({
    first_name: '',
    last_name: '',
    email: '',
  });
  const [editMode, setEditMode] = useState(false);
  const [isSavingProfile, setIsSavingProfile] = useState(false);
  const [isResetting, setIsResetting] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);
  const [isSavingAvailability, setIsSavingAvailability] = useState(false);
  const [activeDetailTab, setActiveDetailTab] = useState('overview');
  const [availabilityForm, setAvailabilityForm] = useState({
    available_time: '09:00-16:00',
    preferred_slots: '',
    preference: 'morning',
    max_classes_per_day: 6,
    available_days: weekDays,
    lab_preference: false,
    unavailable_slots: '',
  });
  const [subjectOptions, setSubjectOptions] = useState([]);
  const [subjectSearch, setSubjectSearch] = useState('');
  const [editSubjectMapping, setEditSubjectMapping] = useState(false);
  const [isSavingSubjectMapping, setIsSavingSubjectMapping] = useState(false);
  const [subjectMappingForm, setSubjectMappingForm] = useState({
    subject_ids: [],
    preferred_subject_ids: [],
    allowed_semesters: [],
    can_teach_theory: true,
    can_teach_lab: false,
  });
  const [openSections, setOpenSections] = useState({
    subjects: true,
    availability: true,
    workload: false,
    admin: false,
  });

  const fetchUserDetails = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const userData = await apiFetch(`/api/admin/users/${userId}`);
      setUser(userData);
    } catch (err) {
      setError(err.message || 'Failed to load user details');
    } finally {
      setLoading(false);
    }
  }, [userId]);

  useEffect(() => {
    if (isOpen && userId) {
      fetchUserDetails();
    }
  }, [fetchUserDetails, isOpen, userId]);

  useEffect(() => {
    if (user) {
      setNewRole(user.role);
      setProfileForm({
        first_name: user.first_name || '',
        last_name: user.last_name || '',
        email: user.email || '',
      });
      setEditMode(false);
      const profile = user.teacher_profile || {};
      setAvailabilityForm({
        available_time: profile.available_time || '09:00-16:00',
        preferred_slots: (profile.preferred_slots || []).join(', '),
        preference: profile.prefers_evening ? 'evening' : profile.prefers_morning ? 'morning' : 'none',
        max_classes_per_day: profile.max_classes_per_day || 6,
        available_days: profile.available_days || weekDays,
        lab_preference: Boolean(profile.lab_preference),
        unavailable_slots: (profile.unavailable_slots || []).map((slot) => (
          `${slot.day_of_week} ${slot.start_time || ''}-${slot.end_time || ''}${slot.reason ? ` ${slot.reason}` : ''}`
        )).join('\n'),
      });
      setSubjectMappingForm({
        subject_ids: (profile.subjects || []).map((subject) => subject.id),
        preferred_subject_ids: (profile.preferred_subjects || []).map((subject) => subject.id),
        allowed_semesters: profile.configured_semesters || profile.semesters || [],
        can_teach_theory: profile.theory_capability !== false,
        can_teach_lab: Boolean(profile.lab_capability),
      });
      setEditSubjectMapping(false);
      setSubjectSearch('');
      setActiveDetailTab('overview');
    }
  }, [user]);

  useEffect(() => {
    if (!isOpen || currentUser?.role !== 'admin' || user?.role !== 'teacher') {
      return;
    }
    const fetchSubjectOptions = async () => {
      try {
        const data = await apiFetch('/api/teacher/subjects');
        setSubjectOptions(Array.isArray(data) ? data : []);
      } catch (err) {
        setError(err.message || 'Failed to load subject options');
      }
    };
    fetchSubjectOptions();
  }, [currentUser?.role, isOpen, user?.role]);

  const handleRoleChange = async () => {
    if (!user || !canEditRole) return;
    try {
      await onRoleChange(user.id, newRole);
      // Refresh user data
      await fetchUserDetails();
    } catch (error) {
      console.error('Failed to update role:', error);
    }
  };

  const handleProfileChange = (event) => {
    const { name, value } = event.target;
    setProfileForm((previous) => ({ ...previous, [name]: value }));
  };

  const saveProfile = async () => {
    if (!user || !canEditProfile) return;
    setError('');
    setIsSavingProfile(true);
    try {
      const data = await apiFetch(`/api/admin/users/${user.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(profileForm),
      });
      setUser(data.user);
      setEditMode(false);
      if (typeof onUserUpdated === 'function') {
        onUserUpdated(data.user);
      }
    } catch (err) {
      setError(err.message || 'Failed to save profile details');
    } finally {
      setIsSavingProfile(false);
    }
  };

  const handleResetPassword = async () => {
    if (!user || !canResetPassword) return;
    setIsResetting(true);
    try {
      await onResetPassword(user.id);
      // Refresh user data
      await fetchUserDetails();
    } catch (error) {
      console.error('Failed to reset password:', error);
    } finally {
      setIsResetting(false);
    }
  };

  const handleDelete = async () => {
    if (!user || !canDelete || !window.confirm(`Are you sure you want to delete ${user.first_name} ${user.last_name}?`)) return;
    setIsDeleting(true);
    try {
      await onDeleteUser(user.id);
      onClose();
    } catch (error) {
      console.error('Failed to delete user:', error);
    } finally {
      setIsDeleting(false);
    }
  };

  if (!isOpen) return null;

  if (loading) {
    return (
      <Modal isOpen={isOpen} onClose={onClose} title="Loading..." size="small">
        <div style={{ textAlign: 'center', padding: '20px' }}>
          Loading user details...
        </div>
      </Modal>
    );
  }

  if (error) {
    return (
      <Modal isOpen={isOpen} onClose={onClose} title="Error" size="small">
        <div style={{ color: 'red', padding: '20px' }}>
          {error}
        </div>
      </Modal>
    );
  }

  if (!user) return null;

  const isAdmin = currentUser?.role === 'admin';
  const isCurrentUser = currentUser?.id === user.id;
  const canViewDetails = isAdmin || isCurrentUser;
  const canEditProfile = isAdmin || isCurrentUser;
  const canEditRole = isAdmin && !isCurrentUser;
  const canResetPassword = isAdmin;
  const canDelete = isAdmin && !isCurrentUser;

  if (!canViewDetails) {
    return (
      <Modal isOpen={isOpen} onClose={onClose} title="Access Denied" size="small">
        <p>You don't have permission to view this user's details.</p>
      </Modal>
    );
  }

  const teacherProfile = user.teacher_profile || {};
  const isTeacher = user.role === 'teacher';
  const canEditPreferences = isTeacher && canViewDetails;
  const canEditTeacherMapping = isTeacher && isAdmin;
  const fullName = `${user.first_name || ''} ${user.last_name || ''}`.trim();
  const subjects = teacherProfile.subjects || [];
  const preferredSubjects = teacherProfile.preferred_subjects || [];
  const unavailableSlots = teacherProfile.unavailable_slots || [];
  const availableDays = teacherProfile.available_days || [];
  const semesters = teacherProfile.semesters || [];
  const semesterOptions = Array.from(new Set([
    ...Array.from({ length: 8 }, (_, index) => index + 1),
    ...semesters,
  ])).sort((a, b) => a - b);
  const filteredSubjectOptions = subjectOptions.filter((subject) => {
    const query = subjectSearch.trim().toLowerCase();
    if (!query) return true;
    return `${subject.name || ''} ${subject.code || ''}`.toLowerCase().includes(query);
  });
  const assignedSections = teacherProfile.assigned_sections || [];
  const toggleSection = (section) => {
    setOpenSections((previous) => ({ ...previous, [section]: !previous[section] }));
  };

  const handleAvailabilityChange = (event) => {
    const { name, value, type, checked } = event.target;
    setAvailabilityForm((previous) => ({
      ...previous,
      [name]: type === 'checkbox' ? checked : value,
    }));
  };

  const toggleAvailableDay = (day) => {
    setAvailabilityForm((previous) => {
      const days = new Set(previous.available_days);
      if (days.has(day)) {
        days.delete(day);
      } else {
        days.add(day);
      }
      return { ...previous, available_days: Array.from(days) };
    });
  };

  const saveAvailability = async () => {
    if (!user?.teacher_profile?.id) {
      return;
    }
    setIsSavingAvailability(true);
    setError('');
    try {
      const data = await apiFetch(`/api/teacher/${user.teacher_profile.id}/availability`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          available_time: availabilityForm.available_time,
          preferred_slots: availabilityForm.preferred_slots.split(',').map((slot) => slot.trim()).filter(Boolean),
          prefers_morning: availabilityForm.preference === 'morning',
          prefers_evening: availabilityForm.preference === 'evening',
          max_classes_per_day: availabilityForm.max_classes_per_day,
          available_days: availabilityForm.available_days,
          lab_preference: availabilityForm.lab_preference,
          unavailable_slots_text: availabilityForm.unavailable_slots,
        }),
      });
      setUser((previous) => ({ ...previous, teacher_profile: data }));
    } catch (err) {
      setError(err.message || 'Failed to update availability');
    } finally {
      setIsSavingAvailability(false);
    }
  };

  const subjectLabel = (subject) => (
    subject.code ? `${subject.name} (${subject.code})` : subject.name
  );

  const toggleMappedSubject = (subjectId) => {
    setSubjectMappingForm((previous) => {
      const selected = new Set(previous.subject_ids);
      if (selected.has(subjectId)) {
        selected.delete(subjectId);
      } else {
        selected.add(subjectId);
      }
      const subjectIds = Array.from(selected);
      return {
        ...previous,
        subject_ids: subjectIds,
        preferred_subject_ids: previous.preferred_subject_ids.filter((id) => subjectIds.includes(id)),
      };
    });
  };

  const togglePreferredSubject = (subjectId) => {
    setSubjectMappingForm((previous) => {
      if (!previous.subject_ids.includes(subjectId)) {
        return previous;
      }
      const selected = new Set(previous.preferred_subject_ids);
      if (selected.has(subjectId)) {
        selected.delete(subjectId);
      } else {
        selected.add(subjectId);
      }
      return { ...previous, preferred_subject_ids: Array.from(selected) };
    });
  };

  const toggleSemester = (semesterNumber) => {
    setSubjectMappingForm((previous) => {
      const selected = new Set(previous.allowed_semesters);
      if (selected.has(semesterNumber)) {
        selected.delete(semesterNumber);
      } else {
        selected.add(semesterNumber);
      }
      return { ...previous, allowed_semesters: Array.from(selected).sort((a, b) => a - b) };
    });
  };

  const toggleCapability = (field) => {
    setSubjectMappingForm((previous) => ({ ...previous, [field]: !previous[field] }));
  };

  const saveSubjectMapping = async () => {
    if (!user?.teacher_profile?.id) {
      return;
    }
    setIsSavingSubjectMapping(true);
    setError('');
    try {
      const data = await apiFetch(`/api/teacher/${user.teacher_profile.id}/subject-mapping`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(subjectMappingForm),
      });
      setUser((previous) => ({ ...previous, teacher_profile: data }));
      setEditSubjectMapping(false);
    } catch (err) {
      setError(err.message || 'Failed to update subject mapping');
    } finally {
      setIsSavingSubjectMapping(false);
    }
  };

  const renderTags = (items, getLabel, className = 'detail-chip') => {
    if (!items.length) {
      return <span className="muted-text">{emptyText}</span>;
    }
    return (
      <div className="chip-cloud">
        {items.map((item) => (
          <span key={typeof item === 'string' ? item : item.id || getLabel(item)} className={className}>
            {getLabel(item)}
          </span>
        ))}
      </div>
    );
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title={isTeacher ? 'Teacher Details' : 'User Details'} size="large">
      <div className="user-details teacher-details">
        <div className="teacher-hero">
          <div className="teacher-avatar">{`${user.first_name?.[0] || ''}${user.last_name?.[0] || ''}`.toUpperCase() || 'AT'}</div>
          <div>
            <h3>{fullName}</h3>
            <a href={`mailto:${user.email}`}>{user.email}</a>
            <div className="teacher-hero-badges">
              <span className={`role-badge role-${user.role}`}>{formatRole(user.role)}</span>
              <span className={`status-badge status-${teacherProfile.status === 'inactive' || !user.is_active ? 'inactive' : 'active'}`}>
                {teacherProfile.status === 'inactive' || !user.is_active ? 'Inactive' : 'Active'}
              </span>
            </div>
          </div>
        </div>

        {isTeacher ? (
          <div className="teacher-detail-tabs" role="tablist">
            {['overview', 'availability', 'workload', 'timetable'].map((tab) => (
              <button
                key={tab}
                type="button"
                className={activeDetailTab === tab ? 'active' : ''}
                onClick={() => setActiveDetailTab(tab)}
              >
                {tab[0].toUpperCase() + tab.slice(1)}
              </button>
            ))}
          </div>
        ) : null}

        {(!isTeacher || activeDetailTab === 'overview') ? (
        <details className="detail-section glass-section" open>
          <summary>Core Profile</summary>
          <div className="detail-grid">
            <div className="detail-item">
              <label>First Name</label>
              {editMode ? (
                <input
                  type="text"
                  name="first_name"
                  value={profileForm.first_name}
                  onChange={handleProfileChange}
                  placeholder="First name"
                />
              ) : (
                <span>{user.first_name}</span>
              )}
            </div>
            <div className="detail-item">
              <label>Last Name</label>
              {editMode ? (
                <input
                  type="text"
                  name="last_name"
                  value={profileForm.last_name}
                  onChange={handleProfileChange}
                  placeholder="Last name"
                />
              ) : (
                <span>{user.last_name}</span>
              )}
            </div>
            <div className="detail-item">
              <label>Gmail</label>
              {editMode ? (
                <input
                  type="email"
                  name="email"
                  value={profileForm.email}
                  onChange={handleProfileChange}
                  placeholder="Email"
                />
              ) : (
                <a href={`mailto:${user.email}`}>{user.email}</a>
              )}
            </div>
            {isTeacher ? (
              <div className="detail-item">
                <label>Department</label>
                <span>{teacherProfile.department || user.department || emptyText}</span>
              </div>
            ) : null}
            <div className="detail-item">
              <label>Role</label>
              {canEditRole ? (
                <div className="role-editor">
                  <select
                    value={newRole}
                    onChange={(e) => setNewRole(e.target.value)}
                  >
                    <option value="teacher">Teacher</option>
                    <option value="admin">Admin</option>
                  </select>
                  {newRole !== user.role && (
                    <button
                      type="button"
                      className="btn-primary btn-small"
                      onClick={handleRoleChange}
                    >
                      Update
                    </button>
                  )}
                </div>
              ) : (
                <span className={`role-badge role-${user.role}`}>
                  {user.role === 'admin' ? 'Administrator' : 'Teacher'}
                </span>
              )}
            </div>
            <div className="detail-item">
              <label>Status</label>
              <span className={`status-badge ${user.is_active ? 'active' : 'inactive'}`}>
                {user.is_active ? 'Active' : 'Inactive'}
              </span>
            </div>
            {canEditProfile && (
              <div className="form-actions profile-actions">
                {editMode ? (
                  <>
                    <button
                      type="button"
                      className="btn-primary"
                      onClick={saveProfile}
                      disabled={isSavingProfile}
                    >
                      {isSavingProfile ? 'Saving...' : 'Save'}
                    </button>
                    <button
                      type="button"
                      className="btn-secondary"
                      onClick={() => {
                        setEditMode(false);
                        setProfileForm({
                          first_name: user.first_name || '',
                          last_name: user.last_name || '',
                          email: user.email || '',
                        });
                        setError('');
                      }}
                    >
                      Cancel
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    className="btn-secondary"
                    onClick={() => setEditMode(true)}
                  >
                    Edit Profile
                  </button>
                )}
              </div>
            )}
            {error && editMode ? (
              <div className="form-error">{error}</div>
            ) : null}
          </div>
        </details>
        ) : null}

        {isTeacher && activeDetailTab === 'overview' ? (
          <>
            <section className="detail-section glass-section">
              <button type="button" className="section-toggle" onClick={() => toggleSection('subjects')}>
                <span>Subject Mapping</span>
                <span>{openSections.subjects ? 'Collapse' : 'Expand'}</span>
              </button>
              {openSections.subjects ? (
                <div className="detail-stack">
                  {editSubjectMapping ? (
                    <>
                      <label className="detail-item">
                        <span>Search Subjects</span>
                        <input
                          value={subjectSearch}
                          onChange={(event) => setSubjectSearch(event.target.value)}
                          placeholder="Search by subject name or code"
                        />
                      </label>
                      <div className="detail-item full-span">
                        <label>Subjects they can teach</label>
                        <div className="chip-cloud">
                          {filteredSubjectOptions.map((subject) => (
                            <label key={subject.id} className="checkbox-row">
                              <input
                                type="checkbox"
                                checked={subjectMappingForm.subject_ids.includes(subject.id)}
                                onChange={() => toggleMappedSubject(subject.id)}
                              />
                              {subjectLabel(subject)}
                            </label>
                          ))}
                        </div>
                      </div>
                      <div className="detail-item full-span">
                        <label>Preferred subjects</label>
                        <div className="chip-cloud">
                          {subjectOptions
                            .filter((subject) => subjectMappingForm.subject_ids.includes(subject.id))
                            .map((subject) => (
                              <label key={subject.id} className="checkbox-row">
                                <input
                                  type="checkbox"
                                  checked={subjectMappingForm.preferred_subject_ids.includes(subject.id)}
                                  onChange={() => togglePreferredSubject(subject.id)}
                                />
                                {subjectLabel(subject)}
                              </label>
                            ))}
                        </div>
                      </div>
                      <div className="detail-item full-span">
                        <label>Semesters they can teach</label>
                        <div className="day-toggle-row">
                          {semesterOptions.map((semester) => (
                            <button
                              key={semester}
                              type="button"
                              className={subjectMappingForm.allowed_semesters.includes(semester) ? 'active' : ''}
                              onClick={() => toggleSemester(semester)}
                            >
                              {semester}
                            </button>
                          ))}
                        </div>
                      </div>
                      <div className="detail-grid">
                        <label className="checkbox-row">
                          <input
                            type="checkbox"
                            checked={subjectMappingForm.can_teach_theory}
                            onChange={() => toggleCapability('can_teach_theory')}
                          />
                          Can teach Theory
                        </label>
                        <label className="checkbox-row">
                          <input
                            type="checkbox"
                            checked={subjectMappingForm.can_teach_lab}
                            onChange={() => toggleCapability('can_teach_lab')}
                          />
                          Can teach Laboratory
                        </label>
                      </div>
                      <div className="form-actions">
                        <button type="button" className="btn-primary" onClick={saveSubjectMapping} disabled={isSavingSubjectMapping}>
                          {isSavingSubjectMapping ? 'Saving...' : 'Save Subject Mapping'}
                        </button>
                        <button type="button" className="btn-secondary" onClick={() => setEditSubjectMapping(false)}>
                          Cancel
                        </button>
                      </div>
                    </>
                  ) : (
                    <>
                      <div className="detail-item">
                        <label>Subjects they can teach</label>
                        {renderTags(subjects, (subject) => subject.code ? `${subject.name} (${subject.code})` : subject.name)}
                      </div>
                      <div className="detail-item">
                        <label>Preferred subjects</label>
                        {renderTags(preferredSubjects, (subject) => subject.code ? `${subject.name} (${subject.code})` : subject.name, 'detail-chip preferred')}
                      </div>
                      <div className="detail-item">
                        <label>Semesters they can teach</label>
                        {renderTags(semesters, (semester) => `${semester}${semester === 1 ? 'st' : semester === 2 ? 'nd' : semester === 3 ? 'rd' : 'th'}`, 'semester-badge')}
                      </div>
                      <div className="detail-grid">
                        <div className="detail-item">
                          <label>Lab Capability</label>
                          <span>{teacherProfile.lab_capability ? 'Yes' : 'No'}</span>
                        </div>
                        <div className="detail-item">
                          <label>Theory Capability</label>
                          <span>{teacherProfile.theory_capability ? 'Yes' : 'No'}</span>
                        </div>
                      </div>
                      {canEditTeacherMapping ? (
                        <div className="form-actions">
                          <button type="button" className="btn-primary" onClick={() => setEditSubjectMapping(true)}>
                            Edit Subject Mapping
                          </button>
                        </div>
                      ) : null}
                    </>
                  )}
                </div>
              ) : null}
            </section>

            <section className="detail-section glass-section">
              <button type="button" className="section-toggle" onClick={() => toggleSection('availability')}>
                <span>Availability Configuration</span>
                <span>{openSections.availability ? 'Collapse' : 'Expand'}</span>
              </button>
              {openSections.availability ? (
                <div className="detail-stack">
                  {canEditPreferences ? (
                    <div className="availability-form-grid">
                      <label className="detail-item">
                        <span>Available Time</span>
                        <input name="available_time" value={availabilityForm.available_time} onChange={handleAvailabilityChange} placeholder="09:00-16:00" />
                      </label>
                      <label className="detail-item">
                        <span>Preferred Slots</span>
                        <input name="preferred_slots" value={availabilityForm.preferred_slots} onChange={handleAvailabilityChange} placeholder="09:00, 10:00" />
                      </label>
                      <label className="detail-item">
                        <span>Morning / Evening</span>
                        <select name="preference" value={availabilityForm.preference} onChange={handleAvailabilityChange}>
                          <option value="morning">Morning</option>
                          <option value="evening">Evening</option>
                          <option value="none">No preference</option>
                        </select>
                      </label>
                      <label className="detail-item">
                        <span>Max Classes Per Day</span>
                        <input name="max_classes_per_day" type="number" min="1" max="8" value={availabilityForm.max_classes_per_day} onChange={handleAvailabilityChange} />
                      </label>
                      <label className="checkbox-row">
                        <input name="lab_preference" type="checkbox" checked={availabilityForm.lab_preference} onChange={handleAvailabilityChange} />
                        Lab preference
                      </label>
                      <div className="detail-item full-span">
                        <span>Available Days</span>
                        <div className="day-toggle-row">
                          {['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday'].map((day) => (
                            <button key={day} type="button" className={availabilityForm.available_days.includes(day) ? 'active' : ''} onClick={() => toggleAvailableDay(day)}>
                              {day.slice(0, 3)}
                            </button>
                          ))}
                        </div>
                      </div>
                      <label className="detail-item full-span">
                        <span>Unavailable Slots</span>
                        <textarea name="unavailable_slots" rows={4} value={availabilityForm.unavailable_slots} onChange={handleAvailabilityChange} placeholder="Monday 14:00-15:00 Meeting" />
                      </label>
                    </div>
                  ) : (
                    <div className="detail-grid">
                      <div className="detail-item">
                        <label>Available Time</label>
                        <span>{teacherProfile.available_time || emptyText}</span>
                      </div>
                      <div className="detail-item">
                        <label>Max Classes Per Day</label>
                        <span>{teacherProfile.max_classes_per_day || emptyText}</span>
                      </div>
                      <div className="detail-item">
                        <label>Slot Preference</label>
                        <span>{teacherProfile.prefers_morning ? 'Morning' : teacherProfile.prefers_evening ? 'Evening' : emptyText}</span>
                      </div>
                      <div className="detail-item">
                        <label>Lab Preference</label>
                        <span>{teacherProfile.lab_preference ? 'Yes' : 'No'}</span>
                      </div>
                    </div>
                  )}
                  {!canEditPreferences && (
                    <>
                      <div className="detail-item">
                        <label>Available Days</label>
                        {renderTags(availableDays, (day) => day, 'availability-chip')}
                      </div>
                      <div className="detail-item">
                        <label>Unavailable Slots</label>
                        {unavailableSlots.length ? (
                          <div className="chip-cloud">
                            {unavailableSlots.map((slot) => (
                              <span key={slot.id} className="availability-chip unavailable">
                                {slot.day_of_week} {slot.start_time}-{slot.end_time}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="muted-text">No blocked slots configured</span>
                        )}
                      </div>
                    </>
                  )}
                </div>
              ) : null}
            </section>

            <section className="detail-section glass-section">
              <button type="button" className="section-toggle" onClick={() => toggleSection('workload')}>
                <span>Workload & Sections</span>
                <span>{openSections.workload ? 'Collapse' : 'Expand'}</span>
              </button>
              {openSections.workload ? (
                <div className="detail-grid">
                  <div className="detail-item">
                    <label>Weekly Workload</label>
                    <span>{teacherProfile.weekly_workload || emptyText}</span>
                  </div>
                  <div className="detail-item">
                    <label>Assigned Sections</label>
                    {renderTags(assignedSections, (section) => section)}
                  </div>
                  {canEditPreferences && (
                    <div className="form-actions">
                      <button
                        type="button"
                        className="btn-primary"
                        onClick={saveAvailability}
                        disabled={isSavingAvailability}
                      >
                        {isSavingAvailability ? 'Saving...' : 'Save Availability'}
                      </button>
                    </div>
                  )}
                </div>
              ) : null}
            </section>
          </>
        ) : null}

        {isTeacher && activeDetailTab === 'availability' ? (
          <section className="detail-section glass-section">
            <div className="section-toggle static-heading">
              <span>Availability Preferences</span>
              <span>{canEditPreferences ? 'Editable' : 'Read only'}</span>
            </div>
            <div className="availability-form-grid">
              <label className="detail-item">
                <span>Available Time</span>
                <input name="available_time" value={availabilityForm.available_time} onChange={handleAvailabilityChange} disabled={!canEditPreferences} placeholder="09:00-16:00" />
              </label>
              <label className="detail-item">
                <span>Preferred Slots</span>
                <input name="preferred_slots" value={availabilityForm.preferred_slots} onChange={handleAvailabilityChange} disabled={!canEditPreferences} placeholder="09:00, 10:00" />
              </label>
              <label className="detail-item">
                <span>Morning / Evening</span>
                <select name="preference" value={availabilityForm.preference} onChange={handleAvailabilityChange} disabled={!canEditPreferences}>
                  <option value="morning">Morning</option>
                  <option value="evening">Evening</option>
                  <option value="none">No preference</option>
                </select>
              </label>
              <label className="detail-item">
                <span>Max Classes Per Day</span>
                <input name="max_classes_per_day" type="number" min="1" max="8" value={availabilityForm.max_classes_per_day} onChange={handleAvailabilityChange} disabled={!canEditPreferences} />
              </label>
              <div className="detail-item full-span">
                <span>Available Days</span>
                <div className="day-toggle-row">
                  {weekDays.map((day) => (
                    <button key={day} type="button" className={availabilityForm.available_days.includes(day) ? 'active' : ''} onClick={() => toggleAvailableDay(day)} disabled={!canEditPreferences}>
                      {day.slice(0, 3)}
                    </button>
                  ))}
                </div>
              </div>
              <label className="checkbox-row">
                <input name="lab_preference" type="checkbox" checked={availabilityForm.lab_preference} onChange={handleAvailabilityChange} disabled={!canEditPreferences} />
                Lab preference
              </label>
              <label className="detail-item full-span">
                <span>Unavailable Slots</span>
                <textarea name="unavailable_slots" rows={4} value={availabilityForm.unavailable_slots} onChange={handleAvailabilityChange} disabled={!canEditPreferences} placeholder="Monday 14:00-15:00 Meeting" />
              </label>
            </div>
            {canEditPreferences ? (
              <div className="action-buttons">
                <button type="button" className="btn-primary" onClick={saveAvailability} disabled={isSavingAvailability}>
                  {isSavingAvailability ? 'Saving...' : 'Save Preferences'}
                </button>
              </div>
            ) : null}
          </section>
        ) : null}

        {isTeacher && activeDetailTab === 'workload' ? (
          <section className="detail-section glass-section">
            <div className="detail-grid">
              <div className="detail-item">
                <label>Weekly Workload</label>
                <span>{teacherProfile.weekly_workload || emptyText}</span>
              </div>
              <div className="detail-item">
                <label>Assigned Sections</label>
                {renderTags(assignedSections, (section) => section)}
              </div>
            </div>
          </section>
        ) : null}

        {isTeacher && activeDetailTab === 'timetable' ? (
          <section className="detail-section glass-section">
            <p className="muted-text">Use View Timetable on the Teacher Timetables page for the expandable weekly schedule.</p>
          </section>
        ) : null}

        {(!isTeacher || activeDetailTab === 'overview') ? (
        <section className="detail-section glass-section">
          <button type="button" className="section-toggle" onClick={() => toggleSection('admin')}>
            <span>Account Controls</span>
            <span>{openSections.admin ? 'Collapse' : 'Expand'}</span>
          </button>
          {openSections.admin ? (
          <>
          <div className="detail-grid">
            <div className="detail-item">
              <label>Password Reset Required</label>
              <span className={`status-badge ${user.must_change_password ? 'warning' : 'success'}`}>
                {user.must_change_password ? 'Yes' : 'No'}
              </span>
            </div>
            {user.created_at && (
              <div className="detail-item">
                <label>Account Created</label>
                <span>{new Date(user.created_at).toLocaleDateString()}</span>
              </div>
            )}
            {user.last_login && (
              <div className="detail-item">
                <label>Last Login</label>
                <span>{new Date(user.last_login).toLocaleDateString()}</span>
              </div>
            )}
          </div>

        {(canResetPassword || canDelete) && (
            <div className="action-buttons">
              {canResetPassword && (
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={handleResetPassword}
                  disabled={isResetting}
                >
                  {isResetting ? 'Resetting...' : 'Reset Password'}
                </button>
              )}
              {canDelete && (
                <button
                  type="button"
                  className="btn-danger"
                  onClick={handleDelete}
                  disabled={isDeleting}
                >
                  {isDeleting ? 'Deleting...' : 'Delete User'}
                </button>
              )}
            </div>
        )}
          </>
          ) : null}
        </section>
        ) : null}
      </div>
    </Modal>
  );
};

export default UserDetailsModal;
