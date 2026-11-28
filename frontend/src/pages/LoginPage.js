import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';

import { apiFetch, hasStoredSession } from '../lib/api';
import '../styles/login.css';

const LoginPage = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [passwordVisible, setPasswordVisible] = useState(false);
  const [formData, setFormData] = useState({
    email: '',
    password: '',
    institutionCode: '',
  });

  useEffect(() => {
    document.title = 'Ontology-Based Academic Timetable System';
  }, []);

  useEffect(() => {
    if (hasStoredSession()) {
      navigate('/dashboard', { replace: true });
    }
  }, [navigate]);

  const handleChange = (event) => {
    const { name, value } = event.target;
    setFormData((previous) => ({ ...previous, [name]: value }));
    setError('');
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setLoading(true);
    setError('');

    try {
      const data = await apiFetch('/api/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email: formData.email.trim(),
          password: formData.password,
          institution_code: formData.institutionCode.trim(),
        }),
      });

      localStorage.setItem('access_token', data.access_token);
      localStorage.setItem('refresh_token', data.refresh_token);
      localStorage.setItem('user', JSON.stringify(data.user));

      navigate(
        data.user?.must_change_password
          ? '/change-password'
          : location.state?.from || '/dashboard',
        { replace: true },
      );
    } catch (requestError) {
      setError(requestError.message || 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  const togglePasswordVisibility = () => {
    setPasswordVisible((previous) => !previous);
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
            <h1 className="login-title">Academic Timetable System</h1>
            <p className="login-subtitle">Secure Login</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="login-form" noValidate>
          <div className="input-group">
            <label htmlFor="institutionCode">Institution Code</label>
            <div className="password-field-wrapper">
              <span className="input-icon" aria-hidden="true">
                <svg viewBox="0 0 20 20" fill="currentColor" width="20" height="20">
                  <path d="M4 4a2 2 0 012-2h8a2 2 0 012 2v3H4V4z" />
                  <path fillRule="evenodd" d="M4 8h12v6a2 2 0 01-2 2H6a2 2 0 01-2-2V8zm4 2a1 1 0 100 2 1 1 0 000-2z" clipRule="evenodd" />
                </svg>
              </span>
              <input
                id="institutionCode"
                name="institutionCode"
                type="text"
                className="input-field"
                value={formData.institutionCode}
                onChange={handleChange}
                placeholder="e.g. RVIT"
                required
              />
            </div>
          </div>

          <div className="input-group">
            <label htmlFor="email">Username</label>
            <div className="password-field-wrapper">
              <span className="input-icon" aria-hidden="true">
                <svg viewBox="0 0 20 20" fill="currentColor" width="20" height="20">
                  <path d="M10 2a4 4 0 100 8 4 4 0 000-8z" />
                  <path fillRule="evenodd" d="M2 16.5A6.5 6.5 0 0110 10h0a6.5 6.5 0 016.5 6.5V18H2v-1.5z" clipRule="evenodd" />
                </svg>
              </span>
              <input
                id="email"
                name="email"
                type="email"
                className="input-field"
                value={formData.email}
                onChange={handleChange}
                placeholder="Enter your username"
                required
              />
            </div>
          </div>

          <div className="input-group">
            <label htmlFor="password">Password</label>
            <div className="password-field-wrapper">
              <span className="input-icon" aria-hidden="true">
                <svg viewBox="0 0 20 20" fill="currentColor" width="20" height="20">
                  <path fillRule="evenodd" d="M5 8a5 5 0 1110 0v2h1a2 2 0 012 2v6a2 2 0 01-2 2H4a2 2 0 01-2-2v-6a2 2 0 012-2h1V8zm2 0V6a3 3 0 116 0v2H7z" clipRule="evenodd" />
                </svg>
              </span>
              <input
                id="password"
                name="password"
                type={passwordVisible ? 'text' : 'password'}
                className="input-field"
                value={formData.password}
                onChange={handleChange}
                placeholder="Enter your password"
                required
              />
              <button
                type="button"
                className="password-toggle"
                onClick={togglePasswordVisibility}
                aria-label={passwordVisible ? 'Hide password' : 'Show password'}
              >
                {passwordVisible ? (
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" width="20" height="20">
                    <path d="M17.94 17.94A10.67 10.67 0 0112 20.5C7 20.5 2.73 17.18 1 12c.82-2.04 2.18-3.84 3.94-5.06" />
                    <path d="M4.5 4.5l15 15" />
                    <path d="M9.88 9.88A3 3 0 0114.12 14.12" />
                    <path d="M15 8a3 3 0 00-3-3" />
                  </svg>
                ) : (
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" width="20" height="20">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                )}
              </button>
            </div>
          </div>

          <div className="forgot-password-row">
            <Link to="/forgot-password" className="forgot-password-link">
              Forgot Password?
            </Link>
          </div>

          {error ? <div className="alert-card" role="alert">{error}</div> : null}

          <button type="submit" disabled={loading} className="btn-login">
            <span className="btn-label">{loading ? 'Signing in...' : 'Login'}</span>
            {loading && <span className="spinner" aria-hidden="true" />}
          </button>
        </form>

        <div className="login-footer">© 2026 Ontology-Based Academic Timetable System</div>
      </div>
    </div>
  );
};

export default LoginPage;
