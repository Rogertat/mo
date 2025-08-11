"use client";

import { useEffect } from 'react';

export function DevErrorHandler() {
  useEffect(() => {
    // Handle chunk loading errors in development
    const handleChunkError = (event: ErrorEvent) => {
      try {
        if (event.error?.message?.includes('ChunkLoadError') || 
            event.error?.message?.includes('Loading chunk')) {
          console.error('🔄 Chunk loading error detected in development:', event.error);
          
          // Simple reload for development
          console.log('🔄 Reloading page to fix chunk loading issue...');
          window.location.reload();
        }
      } catch (error) {
        console.error('Error in chunk error handler:', error);
      }
    };

    // Handle unhandled promise rejections
    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      try {
        if (event.reason?.message?.includes('ChunkLoadError') || 
            event.reason?.message?.includes('Loading chunk')) {
          console.error('🔄 Chunk loading promise rejection in development:', event.reason);
          
          // Simple reload for development
          console.log('🔄 Reloading page to fix chunk loading issue...');
          window.location.reload();
        }
      } catch (error) {
        console.error('Error in unhandled rejection handler:', error);
      }
    };

    // Add event listeners with error handling
    try {
      window.addEventListener('error', handleChunkError);
      window.addEventListener('unhandledrejection', handleUnhandledRejection);
    } catch (error) {
      console.error('Error adding event listeners:', error);
    }

    // Cleanup
    return () => {
      try {
        window.removeEventListener('error', handleChunkError);
        window.removeEventListener('unhandledrejection', handleUnhandledRejection);
      } catch (error) {
        console.error('Error removing event listeners:', error);
      }
    };
  }, []);

  return null; // This component doesn't render anything
}
