import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { apiFetch } from '../lib/api';
import '../styles/login.css';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const ForgotPasswordPage = () => {
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    document.title = 'Forgot Password - Academic Timetable System';
  }, []);

  const validateEmail = (value) => EMAIL_REGEX.test(value.trim());

  const sendPasswordResetLink = async (userEmail) => {
    return apiFetch('/api/auth/forgot-password', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: userEmail }),
    });
  };

  const handleChange = (event) => {
    setEmail(event.target.value);
    setError('');
    setSuccess('');
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setTouched(true);
    setError('');
    setSuccess('');

    if (!validateEmail(email)) {
      setError('Please enter a valid email address.');
      return;
    }

    setLoading(true);

    try {
      const data = await sendPasswordResetLink(email.trim());
      setSuccess(data.message || 'If an account with that email exists, a reset link has been sent.');
      setEmail('');
    } catch (requestError) {
      setError(requestError.message || 'Unable to send reset link. Please try again.');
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
            <h1 className="login-title">Forgot Password</h1>
            <p className="login-subtitle">Enter your registered email to receive a password reset link.</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="login-form" noValidate>
          <div className="input-group">
            <label htmlFor="resetEmail">Email</label>
            <div className="password-field-wrapper">
              <span className="input-icon" aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="currentColor" width="20" height="20">
                  <path d="M2.25 6.75A3 3 0 015.25 3.75h13.5a3 3 0 013 3v10.5a3 3 0 01-3 3H5.25a3 3 0 01-3-3V6.75z" />
                  <path d="M3.75 6.75L12 13.5l8.25-6.75" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </span>
              <input
                id="resetEmail"
                name="resetEmail"
                type="email"
                className="input-field"
                value={email}
                onChange={handleChange}
                placeholder="Enter your email"
                required
                aria-invalid={touched && !validateEmail(email)}
              />
            </div>
          </div>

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

          <button type="submit" disabled={loading} className="btn-login">
            <span className="btn-label">{loading ? 'Sending...' : 'Send Reset Link'}</span>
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

export default ForgotPasswordPage;
