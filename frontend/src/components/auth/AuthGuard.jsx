import React, { useEffect } from 'react';
import { useNavigate } from '@tanstack/react-router';

const AuthGuard = ({ children }) => {
  const navigate = useNavigate();

  useEffect(() => {
    // Check for auth token in localStorage
    const authToken = localStorage.getItem('authToken');
    
    if (!authToken) {
      // No token found, redirect to login
      navigate({ to: '/login' });
    }
  }, [navigate]);

  // Simplified version - always render children and let the useEffect handle redirects
  return <>{children}</>;
};

export default AuthGuard;