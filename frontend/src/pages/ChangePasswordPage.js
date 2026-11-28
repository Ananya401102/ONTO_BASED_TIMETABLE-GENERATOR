import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';

import { apiFetch, clearAuth, getStoredUser } from '../lib/api';
import '../styles/auth.css';

const ChangePasswordPage = () => {
  const navigate = useNavigate();
  const user = getStoredUser();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [formData, setFormData] = useState({
    currentPassword: '',
    newPassword: '',
    confirmPassword: '',
  });

  const handleChange = (event) => {
    const { name, value } = event.target;
    setFormData((previous) => ({ ...previous, [name]: value }));
    setError('');
  };

  const handleLogout = () => {
    clearAuth();
    navigate('/login', { replace: true });
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');

    try {
      if (formData.newPassword !== formData.confirmPassword) {
        throw new Error('New password and confirmation do not match');
      }

      const data = await apiFetch('/api/auth/change-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          current_password: formData.currentPassword,
          new_password: formData.newPassword,
        }),
      });

      localStorage.setItem('user', JSON.stringify(data.user));
      navigate('/dashboard', { replace: true });
    } catch (requestError) {
      setError(requestError.message || 'Password change failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-container">
      <div className="login-box">
        <div className="login-header">
          <h1>Change Password</h1>
          <p>{user?.email} must set a new password before continuing.</p>
        </div>

        <form onSubmit={handleSubmit} className="login-form">
          <div className="form-group">
            <label htmlFor="currentPassword">Current Password</label>
            <input
              id="currentPassword"
              name="currentPassword"
              type="password"
              value={formData.currentPassword}
              onChange={handleChange}
              placeholder="Enter current password"
              required
            />
          </div>

          <div className="form-group">
            <label htmlFor="newPassword">New Password</label>
            <input
              id="newPassword"
              name="newPassword"
              type="password"
              minLength={8}
              value={formData.newPassword}
              onChange={handleChange}
              placeholder="Enter new password"
              required
            />
          </div>

          <div className="form-group">
            <label htmlFor="confirmPassword">Confirm New Password</label>
            <input
              id="confirmPassword"
              name="confirmPassword"
              type="password"
              minLength={8}
              value={formData.confirmPassword}
              onChange={handleChange}
              placeholder="Confirm new password"
              required
            />
          </div>

          {error ? <div className="alert alert-error">{error}</div> : null}

          <button type="submit" disabled={loading} className="btn-login">
            {loading ? 'Updating...' : 'Update Password'}
          </button>
          <button type="button" className="btn-link" onClick={handleLogout}>
            Logout
          </button>
        </form>
      </div>
    </div>
  );
};

export default ChangePasswordPage;
