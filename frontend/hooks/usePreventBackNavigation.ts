"use client"

import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';

/**
 * Prevent authenticated users from landing on login/signup via Browser Back.
 * Does not hijack other history entries (e.g. Back from 404 to the prior in-app page).
 */
import { getAuthToken } from '@/lib/auth';

const AUTH_ENTRY_PATHS = new Set(['/login', '/signup']);

export const usePreventBackNavigation = (redirectPath: string = '/') => {
  const navigate = useNavigate();

  useEffect(() => {
    const handlePopState = () => {
      if (!getAuthToken()) return;

      const path = window.location.pathname;
      if (!AUTH_ENTRY_PATHS.has(path)) return;

      window.history.pushState(null, '', redirectPath);
      navigate(redirectPath, { replace: true });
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
