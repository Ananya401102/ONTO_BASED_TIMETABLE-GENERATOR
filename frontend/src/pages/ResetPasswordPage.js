import React, { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';

import { apiFetch, clearAuth } from '../lib/api';
import '../styles/login.css';

const getPasswordChecks = (password) => [
  { label: 'At least 8 characters', valid: password.length >= 8 },
  { label: 'One uppercase letter', valid: /[A-Z]/.test(password) },
  { label: 'One lowercase letter', valid: /[a-z]/.test(password) },
  { label: 'One number', valid: /\d/.test(password) },
  { label: 'One special character', valid: /[^A-Za-z0-9]/.test(password) },
];

const ResetPasswordPage = () => {
  const { token } = useParams();
  const navigate = useNavigate();
  const [formData, setFormData] = useState({
    newPassword: '',
    confirmPassword: '',
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    // A password reset must finish at login, never in an existing session.
    clearAuth();
    document.title = 'Create New Password - Academic Timetable System';
  }, []);

  const passwordChecks = useMemo(
    () => getPasswordChecks(formData.newPassword),
    [formData.newPassword]
  );
  const isStrongPassword = passwordChecks.every((check) => check.valid);
  const passwordsMatch = formData.newPassword === formData.confirmPassword;

  const handleChange = (event) => {
    const { name, value } = event.target;
    setFormData((previous) => ({ ...previous, [name]: value }));
    setError('');
    setSuccess('');
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');

    if (!token) {
      setError('Invalid reset link. Please request a new one.');
      return;
    }

    if (!isStrongPassword) {
      setError('Please choose a stronger password.');
      return;
    }

    if (!passwordsMatch) {
      setError('New password and confirmation do not match.');
      return;
    }

    setLoading(true);

    try {
      const data = await apiFetch('/api/auth/reset-password', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          token,
          new_password: formData.newPassword,
          confirm_password: formData.confirmPassword,
        }),
      });

      clearAuth();
      setSuccess(data.message || 'Password has been reset successfully. Please log in with your new password.');
      window.setTimeout(() => navigate('/login', { replace: true }), 1800);
    } catch (requestError) {
      setError(requestError.message || 'Unable to reset password. Please request a new link.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-screen">
      <div className="login-background-shapes">
        <span className="login-shape shape-1" />
        <span className="login-shape shape-2" />
        <span className="login-shape shape-3" />
        <span className="login-shape shape-4" />
      </div>

      <div className="login-card" role="main">
        <div className="login-brand">
          <div className="logo-badge" aria-hidden="true">
            UB
          </div>
          <div>
            <h1 className="login-title">Create New Password</h1>
            <p className="login-subtitle">Create a new password for your account.</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="login-form" noValidate>
          <div className="input-group">
            <label htmlFor="newPassword">New Password</label>
            <div className="password-field-wrapper">
              <span className="input-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="currentColor" width="20" height="20">
                  <path d="M12 2.25a4.5 4.5 0 00-4.5 4.5v2.1A3.75 3.75 0 005.25 12.3v5.7A3.75 3.75 0 009 21.75h6A3.75 3.75 0 0018.75 18v-5.7a3.75 3.75 0 00-2.25-3.45v-2.1A4.5 4.5 0 0012 2.25zm-2.25 6.3v-1.8a2.25 2.25 0 114.5 0v1.8h-4.5z" />
                </svg>
              </span>
              <input
                id="newPassword"
                name="newPassword"
                type="password"
                className="input-field"
                value={formData.newPassword}
                onChange={handleChange}
                placeholder="Enter new password"
                required
                minLength={8}
              />
            </div>
          </div>

          <div className="password-strength-list" aria-live="polite">
            {passwordChecks.map((check) => (
              <span key={check.label} className={check.valid ? 'strength-valid' : 'strength-muted'}>
                {check.label}
              </span>
            ))}
          </div>

          <div className="input-group">
            <label htmlFor="confirmPassword">Confirm Password</label>
            <div className="password-field-wrapper">
              <span className="input-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="currentColor" width="20" height="20">
                  <path d="M9 12.75l2.25 2.25L15.75 9.75A7.5 7.5 0 109 12.75z" />
                </svg>
              </span>
              <input
                id="confirmPassword"
                name="confirmPassword"
                type="password"
                className="input-field"
                value={formData.confirmPassword}
                onChange={handleChange}
                placeholder="Confirm new password"
                required
                minLength={8}
              />
            </div>
          </div>

          {formData.confirmPassword && !passwordsMatch && (
            <div className="inline-validation" role="alert">
              Passwords do not match.
            </div>
          )}

          {error && (
            <div className="alert-card" role="alert">
              {error}
            </div>
          )}
          {success && (
            <div className="alert-success" role="status">
              {success}
            </div>
          )}

          <button type="submit" disabled={loading || Boolean(success)} className="btn-login">
            <span className="btn-label">{loading ? 'Resetting...' : 'Save New Password'}</span>
            {loading && <span className="spinner" aria-hidden="true" />}
          </button>
        </form>

        <div className="auth-footer-row">
          <Link to="/login" className="forgot-password-link">
            Back to Login
          </Link>
        </div>
      </div>
    </div>
  );
};

export default ResetPasswordPage;
