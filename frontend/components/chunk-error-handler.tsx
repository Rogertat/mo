"use client"

import { useEffect } from 'react'

/**
 * Global error handler for ChunkLoadError
 * Handles chunk loading errors from webpack, Next.js, and React Server Components
 * Automatically reloads the page with retry logic
 */
export function ChunkErrorHandler() {
  const MAX_RELOAD_ATTEMPTS = 3

  useEffect(() => {
    // Safety check - ensure we're on client side
    if (typeof window === 'undefined') {
      return
    }

    // Enhanced detection function for all chunk error types
    const isChunkLoadError = (error: any): boolean => {
      if (!error) return false
      
      const errorName = error.name || ''
      const errorMessage = error.message || error.toString() || ''
      const errorStack = error.stack || ''
      
      // Check for ChunkLoadError by name
      if (errorName === 'ChunkLoadError') return true
      
      // Check for webpack chunk errors
      const chunkErrorPatterns = [
        /Loading chunk .* failed/i,
        /Failed to fetch dynamically imported module/i,
        /Loading CSS chunk .* failed/i,
        /ChunkLoadError/i,
        /Chunk.*failed to load/i,
        /Failed to load chunk/i,
        /Error loading chunk/i,
        /webpack.*chunk/i,
        /react-server-dom-webpack/i, // React Server Component chunk errors
      ]
      
      // Check if error message or stack contains chunk path
      const hasChunkPath = /_next\/static\/chunks/.test(errorMessage + errorStack)
      
      // Check if error message contains chunk error patterns
      const hasChunkErrorPattern = chunkErrorPatterns.some(pattern => 
        pattern.test(errorMessage + errorStack)
      )
      
      // Also check for webpack.js errors (from the error stack trace)
      const hasWebpackError = /webpack\.js.*chunk/i.test(errorMessage + errorStack)
      
      // Return true if we have chunk path OR webpack error OR chunk error pattern
      return hasChunkPath || hasWebpackError || hasChunkErrorPattern
    }

    const handleError = (event: ErrorEvent) => {
      const error = event.error
      
      // Log all errors for debugging (but don't interfere with non-chunk errors)
      if (error && !isChunkLoadError(error)) {
        // Log non-chunk errors for debugging but don't prevent them
        console.error('[ChunkErrorHandler] Non-chunk error detected (allowing normal error handling):', {
          errorName: error?.name,
          errorMessage: error?.message,
          errorStack: error?.stack?.substring(0, 200), // Limit stack trace length
          timestamp: new Date().toISOString()
        })
        // Let the error propagate to Next.js error boundary
        return
      }
      
      if (isChunkLoadError(error)) {
        // Get current attempt count from sessionStorage
        let attempt = 1
        try {
          const storedAttempts = Number.parseInt(sessionStorage.getItem('chunkReloadAttempts') || '0', 10)
          attempt = storedAttempts + 1
        } catch {
          // If we can't read, start at 1
        }
        
        console.warn('[ChunkErrorHandler] ChunkLoadError detected', {
          errorName: error?.name,
          errorMessage: error?.message,
          errorStack: error?.stack,
          attempt,
          maxAttempts: MAX_RELOAD_ATTEMPTS,
          timestamp: new Date().toISOString()
        })
        
        // Prevent default error handling only for chunk errors
        event.preventDefault()
        
        // Check if we've exceeded max reload attempts
        if (attempt > MAX_RELOAD_ATTEMPTS) {
          console.error('[ChunkErrorHandler] Max reload attempts reached. Showing error to user.')
          // Clear session storage and let error propagate to error boundary
          try {
            sessionStorage.removeItem('chunkReloadAttempts')
          } catch {
            // Ignore sessionStorage errors
          }
          return
        }
        
        // Store reload attempt in sessionStorage to track across reloads
        try {
          const storedAttempts = Number.parseInt(sessionStorage.getItem('chunkReloadAttempts') || '0', 10)
          if (storedAttempts >= MAX_RELOAD_ATTEMPTS) {
            console.error('[ChunkErrorHandler] Max reload attempts reached in session.')
            sessionStorage.removeItem('chunkReloadAttempts')
            return
          }
          sessionStorage.setItem('chunkReloadAttempts', String(storedAttempts + 1))
        } catch (e) {
          // sessionStorage might not be available
          console.warn('[ChunkErrorHandler] Could not access sessionStorage:', e)
        }
        
        // Exponential backoff: wait longer on each retry
        const delay = Math.min(100 * Math.pow(2, attempt - 1), 2000)
        
        setTimeout(() => {
          // Clear cache and reload
          if ('caches' in globalThis) {
            caches.keys().then(names => {
              for (const name of names) {
                caches.delete(name).catch(() => {
                  // Ignore cache deletion errors
                })
              }
            }).catch(() => {
              // Ignore cache deletion errors
            })
          }
          
          // Force reload with cache bypass
          globalThis.location.reload()
        }, delay)
      }
    }

    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      const reason = event.reason
      const errorMessage = reason?.message || reason?.toString() || ''
      const errorStack = reason?.stack || ''
      
      if (isChunkLoadError(reason)) {
        // Get current attempt count from sessionStorage
        let attempt = 1
        try {
          const storedAttempts = Number.parseInt(sessionStorage.getItem('chunkReloadAttempts') || '0', 10)
          attempt = storedAttempts + 1
        } catch {
          // If we can't read, start at 1
        }
        
        console.warn('[ChunkErrorHandler] ChunkLoadError in promise rejection', {
          reason: errorMessage,
          errorStack,
          attempt,
          maxAttempts: MAX_RELOAD_ATTEMPTS,
          timestamp: new Date().toISOString()
        })
        
        // Prevent default handling only for chunk errors
        event.preventDefault()
        
        // Check if we've exceeded max reload attempts
        if (attempt > MAX_RELOAD_ATTEMPTS) {
          console.error('[ChunkErrorHandler] Max reload attempts reached.')
          return
        }
        
        // Store reload attempt
        try {
          const storedAttempts = Number.parseInt(sessionStorage.getItem('chunkReloadAttempts') || '0', 10)
          if (storedAttempts >= MAX_RELOAD_ATTEMPTS) {
            console.error('[ChunkErrorHandler] Max reload attempts reached in session.')
            sessionStorage.removeItem('chunkReloadAttempts')
            return
          }
          sessionStorage.setItem('chunkReloadAttempts', String(storedAttempts + 1))
        } catch (e) {
          console.warn('[ChunkErrorHandler] Could not access sessionStorage:', e)
        }
        
        // Exponential backoff
        const delay = Math.min(100 * Math.pow(2, attempt - 1), 2000)
        
        setTimeout(() => {
          // Clear cache and reload
          if ('caches' in globalThis) {
            caches.keys().then(names => {
              for (const name of names) {
                caches.delete(name).catch(() => {})
              }
            }).catch(() => {})
          }
          
          globalThis.location.reload()
        }, delay)
      }
      // For all other rejections, let them propagate normally
    }
    
    // Clear reload attempts counter on successful page load
    const clearReloadAttempts = () => {
      try {
        sessionStorage.removeItem('chunkReloadAttempts')
      } catch {
        // Ignore sessionStorage errors
      }
    }
    
    // Clear attempts after a successful load (wait a bit to ensure page is stable)
    const clearAttemptsTimeout = setTimeout(clearReloadAttempts, 5000)

    // Add listeners with capture: false (default) so other handlers can still run
    globalThis.addEventListener('error', handleError, false)
    globalThis.addEventListener('unhandledrejection', handleUnhandledRejection, false)
    
    // Also listen for React Server Component errors
    // These might not always trigger the standard error handlers
    const originalConsoleError = console.error
    console.error = (...args) => {
      try {
        const errorString = args.join(' ')
        
        // Only intercept if it's actually a chunk error
        // Ignore application-level errors like "Max retry attempts" or "Scan session not found"
        const isApplicationError = 
          /max retry|scan session|polling|timeout|failed to get/i.test(errorString) &&
          !/_next\/static\/chunks|webpack|chunk.*failed|loading chunk/i.test(errorString)
        
        if (!isApplicationError && isChunkLoadError({ message: errorString, stack: errorString })) {
          console.warn('[ChunkErrorHandler] Detected chunk error in console.error')
          handleError(new ErrorEvent('error', { error: new Error(errorString) }))
        }
      } catch (e) {
        // If error handler itself fails, just log and continue
        console.warn('[ChunkErrorHandler] Error in console.error handler:', e)
      }
      // Always call original console.error
      try {
        originalConsoleError.apply(console, args)
      } catch (e) {
        // Fallback if apply fails
        originalConsoleError(...args)
      }
    }

    return () => {
      globalThis.removeEventListener('error', handleError, false)
      globalThis.removeEventListener('unhandledrejection', handleUnhandledRejection, false)
      console.error = originalConsoleError
      clearTimeout(clearAttemptsTimeout)
    }
  }, [])

  return null // This component doesn't render anything
}

