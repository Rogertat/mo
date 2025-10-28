"use client"

import { useEffect } from 'react';
import { useRouter } from 'next/navigation';

/**
 * Custom hook to prevent users from navigating back to login page after authentication
 * This hook should be used in components where back navigation should be restricted
 */
export const usePreventBackNavigation = (redirectPath: string = '/') => {
  const router = useRouter();

  useEffect(() => {
    const handlePopState = (event: PopStateEvent) => {
      // Check if user is authenticated
      const authToken = sessionStorage.getItem('authToken') || localStorage.getItem('authToken');
      
      if (authToken) {
        // User is authenticated, prevent going back to login
        window.history.pushState(null, '', redirectPath);
        router.push(redirectPath);
      }
    };

    // Add popstate listener
    window.addEventListener('popstate', handlePopState);

    // Cleanup listener on unmount
    return () => {
      window.removeEventListener('popstate', handlePopState);
    };
  }, [router, redirectPath]);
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
