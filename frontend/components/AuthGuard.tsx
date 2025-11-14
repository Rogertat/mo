"use client"

import React, { useEffect, useState } from 'react';
import { useRouter, usePathname, useSearchParams } from 'next/navigation';

interface AuthGuardProps {
  readonly children: React.ReactNode;
}

const AuthGuard: React.FC<AuthGuardProps> = ({ children }) => {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const [isAuthenticated, setIsAuthenticated] = useState<boolean | null>(null);

  useEffect(() => {
    const checkAuth = () => {
      // Get audit session IDs from URL params
      const auditSessionId = searchParams.get('auditSessionId');
      const auditId = searchParams.get('auditId');
      
      // If audit session IDs are present in URL, store a flag in sessionStorage
      // This allows navigation to any app route without authentication
      if (auditSessionId || auditId) {
        sessionStorage.setItem('hasAuditSession', 'true');
        // Store the session IDs for potential future use
        if (auditSessionId) {
          sessionStorage.setItem('auditSessionId', auditSessionId);
        }
        if (auditId) {
          sessionStorage.setItem('auditId', auditId);
        }
        setIsAuthenticated(true);
        return;
      }

      // Check if user has an active audit session from previous navigation
      // This allows navigation between app routes without URL params
      const hasAuditSession = sessionStorage.getItem('hasAuditSession');
      if (hasAuditSession === 'true') {
        // User has an active audit session, allow access to any app route
        // Skip login page redirect if they're already authenticated via audit session
        setIsAuthenticated(true);
        return;
      }

      // Check sessionStorage first (more secure)
      let authToken = sessionStorage.getItem('authToken');
      let sessionExpiry = sessionStorage.getItem('sessionExpiry');
      
      // If no session, check localStorage (remember me)
      if (!authToken) {
        authToken = localStorage.getItem('authToken');
      }
      
      // If user is on login page but already authenticated, redirect to dashboard
      if (pathname === '/login' && authToken) {
        // Check session expiry if available
        if (sessionExpiry) {
          const expiryTime = new Date(sessionExpiry);
          const currentTime = new Date();
          
          if (currentTime > expiryTime) {
            // Session expired, clear storage and allow login
            sessionStorage.clear();
            localStorage.removeItem('authToken');
            setIsAuthenticated(true);
            return;
          }
        }
        
        // User is authenticated, redirect away from login
        router.replace('/');
        setIsAuthenticated(true);
        return;
      }
      
      // Allow login page to render without authentication
      if (pathname === '/login') {
        setIsAuthenticated(true);
        return;
      }
      
      if (!authToken) {
        // No token found, redirect to login
        router.push('/login');
        setIsAuthenticated(false);
        return;
      }
      
      // Check session expiry if available
      if (sessionExpiry) {
        const expiryTime = new Date(sessionExpiry);
        const currentTime = new Date();
        
        if (currentTime > expiryTime) {
          // Session expired, clear storage and redirect
          sessionStorage.clear();
          localStorage.removeItem('authToken');
          router.push('/login');
          setIsAuthenticated(false);
          return;
        }
      }
      
      // Token found and valid, user is authenticated
      setIsAuthenticated(true);
    };

    checkAuth();
  }, [router, pathname, searchParams]);

  // Show loading or nothing while checking authentication
  if (isAuthenticated === null) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-900"></div>
      </div>
    );
  }

  // Don't render children if not authenticated (redirect is in progress)
  if (!isAuthenticated) {
    return null;
  }

  // Render children if authenticated
  return <>{children}</>;
};

export default AuthGuard;