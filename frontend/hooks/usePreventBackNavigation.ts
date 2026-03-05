"use client"

import { useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';

/**
 * Custom hook to prevent users from navigating back to login page after authentication
 * This hook should be used in components where back navigation should be restricted
 */
export const usePreventBackNavigation = (redirectPath: string = '/') => {
  const navigate = useNavigate();

  useEffect(() => {
    const handlePopState = () => {
      const authToken = sessionStorage.getItem('authToken') || localStorage.getItem('authToken');
      if (authToken) {
        window.history.pushState(null, '', redirectPath);
        navigate(redirectPath);
      }
    };

    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, [navigate, redirectPath]);
};

/**
 * Hook to replace current history entry to prevent back navigation
 * Useful after successful login or authentication
 */
export const useReplaceHistory = () => {
  const replaceHistory = (path: string) => {
    window.history.replaceState(null, '', path);
  };

  return { replaceHistory };
};
