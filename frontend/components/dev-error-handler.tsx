"use client";

import { useEffect } from 'react';

export function DevErrorHandler() {
  useEffect(() => {
    // Handle chunk loading errors in development
    const handleChunkError = (event: ErrorEvent) => {
      if (event.error?.message?.includes('ChunkLoadError') || 
          event.error?.message?.includes('Loading chunk')) {
        console.error('🔄 Chunk loading error detected in development:', event.error);
        
        // Simple reload for development
        console.log('🔄 Reloading page to fix chunk loading issue...');
        window.location.reload();
      }
    };

    // Handle unhandled promise rejections
    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      if (event.reason?.message?.includes('ChunkLoadError') || 
          event.reason?.message?.includes('Loading chunk')) {
        console.error('🔄 Chunk loading promise rejection in development:', event.reason);
        
        // Simple reload for development
        console.log('🔄 Reloading page to fix chunk loading issue...');
        window.location.reload();
      }
    };

    // Add event listeners
    window.addEventListener('error', handleChunkError);
    window.addEventListener('unhandledrejection', handleUnhandledRejection);

    // Cleanup
    return () => {
      window.removeEventListener('error', handleChunkError);
      window.removeEventListener('unhandledrejection', handleUnhandledRejection);
    };
  }, []);

  return null; // This component doesn't render anything
}
