import React from 'react';
import { Navigate, useLocation } from 'react-router-dom';

import { getStoredUser, hasStoredSession } from '../lib/api';

const ProtectedRoute = ({ children, adminOnly = false }) => {
  const location = useLocation();
  const user = getStoredUser();
  const hasSession = hasStoredSession();

  if (!hasSession || !user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  if (user.must_change_password && location.pathname !== '/change-password') {
    return <Navigate to="/change-password" replace state={{ from: location.pathname }} />;
  }

  if (adminOnly && user.role !== 'admin') {
    return <Navigate to="/dashboard" replace state={{ accessDenied: true }} />;
  }

  return children;
};

export default ProtectedRoute;
