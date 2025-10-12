"use client"

import React, { useEffect, useState } from 'react';
import { useRouter, usePathname } from 'next/navigation';

interface AuthGuardProps {
  readonly children: React.ReactNode;
}

const AuthGuard: React.FC<AuthGuardProps> = ({ children }) => {
  const router = useRouter();
  const pathname = usePathname();
  const [isAuthenticated, setIsAuthenticated] = useState<boolean | null>(null);

  useEffect(() => {
    const checkAuth = () => {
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
  }, [router, pathname]);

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