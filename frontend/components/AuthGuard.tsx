"use client"

import React, { useEffect, useState, useMemo } from 'react';
import { useNavigate, useLocation, useSearchParams } from 'react-router-dom';

interface AuthGuardProps {
  readonly children: React.ReactNode;
}

const AuthGuard: React.FC<AuthGuardProps> = ({ children }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const pathname = location.pathname;
  const [searchParams] = useSearchParams();
  const [isAuthenticated, setIsAuthenticated] = useState<boolean | null>(null);
  // Ensure server and client render the same initial output to avoid hydration mismatch
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    // Helper: Check if session is expired
    const isSessionExpired = (sessionExpiry: string | null): boolean => {
      if (!sessionExpiry) return false;
      const expiryTime = new Date(sessionExpiry);
      const currentTime = new Date();
      return currentTime > expiryTime;
    };

    // Helper: Clear authentication storage
    const clearAuthStorage = () => {
      sessionStorage.clear();
      localStorage.removeItem('authToken');
    };

    // Helper: Handle audit session from URL params
    const handleAuditSessionFromUrl = (): boolean => {
      const auditSessionId = searchParams.get('auditSessionId');
      const auditId = searchParams.get('auditId');
      
      if (!auditSessionId && !auditId) {
        return false;
      }

      sessionStorage.setItem('hasAuditSession', 'true');
      if (auditSessionId) {
        sessionStorage.setItem('auditSessionId', auditSessionId);
      }
      if (auditId) {
        sessionStorage.setItem('auditId', auditId);
      }
      setIsAuthenticated(true);
      return true;
    };

    // Helper: Check for existing audit session
    const hasExistingAuditSession = (): boolean => {
      const hasAuditSession = sessionStorage.getItem('hasAuditSession');
      if (hasAuditSession === 'true') {
        setIsAuthenticated(true);
        return true;
      }
      return false;
    };

    // Helper: Get auth token from storage
    const getAuthToken = (): { token: string | null; expiry: string | null } => {
      let authToken = sessionStorage.getItem('authToken');
      let sessionExpiry = sessionStorage.getItem('sessionExpiry');
      
      if (!authToken) {
        authToken = localStorage.getItem('authToken');
      }
      
      return { token: authToken, expiry: sessionExpiry };
    };

    // Helper: Handle public auth pages authentication logic
    const handleLoginPageAuth = (authToken: string | null, sessionExpiry: string | null): boolean => {
      const isPublicAuthPage = pathname === '/login' || pathname === '/signup';
      if (!isPublicAuthPage) {
        return false;
      }

      if (!authToken) {
        setIsAuthenticated(true);
        return true;
      }

      // User is on a public auth page but has token - check expiry
      if (isSessionExpired(sessionExpiry)) {
        clearAuthStorage();
        setIsAuthenticated(true);
        return true;
      }

      // User is authenticated, redirect away from login
      navigate('/', { replace: true });
      setIsAuthenticated(true);
      return true;
    };

    // Helper: Handle protected route authentication
    const handleProtectedRouteAuth = (authToken: string | null, sessionExpiry: string | null): void => {
      if (!authToken) {
        navigate('/login');
        setIsAuthenticated(false);
        return;
      }

      if (isSessionExpired(sessionExpiry)) {
        clearAuthStorage();
        navigate('/login');
        setIsAuthenticated(false);
        return;
      }

      setIsAuthenticated(true);
    };

    const checkAuth = () => {
      // Check audit session from URL first
      if (handleAuditSessionFromUrl()) {
        return;
      }

      // Check for existing audit session
      if (hasExistingAuditSession()) {
        return;
      }

      // Get authentication token
      const { token: authToken, expiry: sessionExpiry } = getAuthToken();

      // Handle login page separately
      if (handleLoginPageAuth(authToken, sessionExpiry)) {
        return;
      }

      // Handle protected routes
      handleProtectedRouteAuth(authToken, sessionExpiry);
    };

    checkAuth();
  }, [navigate, pathname, searchParams]);

  // Optimize public auth pages: Skip loading state to improve performance
  const isPublicAuthPage = pathname === '/login' || pathname === '/signup';

  // Before mount: render same placeholder on server and client to prevent hydration mismatch.
  // After mount: show loading spinner or content based on auth state.
  if (!mounted) {
    // Single consistent placeholder (no spinner) so server HTML matches client initial render
    return (
      <div className="flex items-center justify-center min-h-screen" suppressHydrationWarning />
    );
  }

  // Show loading while checking authentication (client-only, after mount)
  if (isAuthenticated === null && !isPublicAuthPage) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-900"></div>
      </div>
    );
  }

  // On public auth pages, render immediately (AuthGuard will handle redirect if needed)
  if (isPublicAuthPage && isAuthenticated === null) {
    return <>{children}</>;
  }

  // Don't render children if not authenticated (redirect is in progress)
  if (!isAuthenticated) {
    return null;
  }

  // Render children if authenticated
  return <>{children}</>;
};

export default AuthGuard;