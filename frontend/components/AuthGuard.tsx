"use client"

import React, { useEffect, useState, useMemo } from 'react';
import { useNavigate, useLocation, useSearchParams } from 'react-router-dom';
import { getAuthToken } from '@/lib/auth';
import { canAccessWorkspaceAdminScreens, getStoredUserRole, isWorkspaceAdminPath } from '@/lib/user-roles';

interface AuthGuardProps {
  readonly children: React.ReactNode;
}

const AUDIT_ROUTE_PREFIX = '/audit';

function isAuditRoute(pathname: string): boolean {
  return pathname === AUDIT_ROUTE_PREFIX || pathname.startsWith(`${AUDIT_ROUTE_PREFIX}/`);
}

const AuthGuard: React.FC<AuthGuardProps> = ({ children }) => {
  const navigate = useNavigate();
  const location = useLocation();
  const pathname = location.pathname;
  const [searchParams] = useSearchParams();
  const [isAuthenticated, setIsAuthenticated] = useState<boolean | null>(null);
  const [mounted, setMounted] = useState(false);

  const isPublicAuthPage = useMemo(
    () => pathname === '/login' || pathname === '/signup' || pathname === '/onboarding',
    [pathname]
  );

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    const handleAuditSessionFromUrl = (): boolean => {
      if (!isAuditRoute(pathname)) {
        return false;
      }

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

      const token = getAuthToken();
      setIsAuthenticated(!!token);
      if (!token) {
        navigate('/login', { replace: true });
      }
      return true;
    };

    const handleLoginPageAuth = (): boolean => {
      if (!isPublicAuthPage) {
        return false;
      }

      const token = getAuthToken();

      if (pathname === '/login' || pathname === '/signup') {
        if (token) {
          navigate('/', { replace: true });
          setIsAuthenticated(true);
          return true;
        }
        setIsAuthenticated(true);
        return true;
      }

      // Onboarding is public for steps 1–2; steps 3–4 use the session created in step 2.
      setIsAuthenticated(true);
      return true;
    };

    const handleProtectedRouteAuth = (): void => {
      const token = getAuthToken();
      if (!token) {
        navigate('/login', { replace: true });
        setIsAuthenticated(false);
        return;
      }

      if (isWorkspaceAdminPath(pathname) && !canAccessWorkspaceAdminScreens(getStoredUserRole())) {
        navigate('/', { replace: true });
        setIsAuthenticated(true);
        return;
      }

      setIsAuthenticated(true);
    };

    const checkAuth = () => {
      if (handleAuditSessionFromUrl()) {
        return;
      }

      if (handleLoginPageAuth()) {
        return;
      }

      handleProtectedRouteAuth();
    };

    checkAuth();
  }, [navigate, pathname, searchParams, isPublicAuthPage]);

  if (!mounted) {
    return (
      <div className="flex items-center justify-center min-h-screen" suppressHydrationWarning />
    );
  }

  if (isAuthenticated === null && !isPublicAuthPage) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-900"></div>
      </div>
    );
  }

  if (isPublicAuthPage && isAuthenticated === null) {
    return <>{children}</>;
  }

  if (!isAuthenticated) {
    return null;
  }

  return <>{children}</>;
};

export default AuthGuard;
