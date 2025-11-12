"use client"

import { useEffect } from 'react'

/**
 * Global error handler for ChunkLoadError
 * Only handles chunk loading errors and reloads the page automatically
 * Does not interfere with other error handling
 */
export function ChunkErrorHandler() {
  useEffect(() => {
    // Very specific detection function to avoid false positives
    const isChunkLoadError = (error: any): boolean => {
      if (!error) return false
      
      const errorName = error.name || ''
      const errorMessage = error.message || error.toString() || ''
      
      // Check for ChunkLoadError by name
      if (errorName === 'ChunkLoadError') return true
      
      // Check for specific chunk-related error messages
      const chunkErrorPatterns = [
        /Loading chunk .* failed/i,
        /Failed to fetch dynamically imported module/i,
        /Loading CSS chunk .* failed/i,
        /ChunkLoadError/i,
      ]
      
      // Check if error message contains chunk path
      const hasChunkPath = /_next\/static\/chunks/.test(errorMessage)
      
      // Check if error message contains chunk error patterns
      const hasChunkErrorPattern = chunkErrorPatterns.some(pattern => 
        pattern.test(errorMessage)
      )
      
      // Only return true if we have BOTH chunk path AND error pattern
      // This prevents false positives from other network errors
      return hasChunkPath && hasChunkErrorPattern
    }

    const handleError = (event: ErrorEvent) => {
      const error = event.error
      
      if (isChunkLoadError(error)) {
        console.warn('[ChunkErrorHandler] ChunkLoadError detected, reloading page...', {
          errorName: error?.name,
          errorMessage: error?.message,
          timestamp: new Date().toISOString()
        })
        
        // Prevent default error handling only for chunk errors
        event.preventDefault()
        
        // Small delay to ensure error is logged
        setTimeout(() => {
          window.location.reload()
        }, 100)
      }
      // For all other errors, let them propagate normally
    }

    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      const reason = event.reason
      const errorMessage = reason?.message || reason?.toString() || ''
      
      if (isChunkLoadError(reason)) {
        console.warn('[ChunkErrorHandler] ChunkLoadError in promise rejection, reloading page...', {
          reason: errorMessage,
          timestamp: new Date().toISOString()
        })
        
        // Prevent default handling only for chunk errors
        event.preventDefault()
        
        setTimeout(() => {
          window.location.reload()
        }, 100)
      }
      // For all other rejections, let them propagate normally
    }

    // Add listeners with capture: false (default) so other handlers can still run
    window.addEventListener('error', handleError, false)
    window.addEventListener('unhandledrejection', handleUnhandledRejection, false)

    return () => {
      window.removeEventListener('error', handleError, false)
      window.removeEventListener('unhandledrejection', handleUnhandledRejection, false)
    }
  }, [])

  return null // This component doesn't render anything
}

