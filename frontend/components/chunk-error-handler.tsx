"use client"

import { useEffect } from 'react'

function ignoreError(): void {}

/**
 * Global error handler for ChunkLoadError
 * Handles chunk loading errors from webpack, Next.js, and React Server Components
 * Automatically reloads the page with retry logic
 */
export function ChunkErrorHandler() {
  const MAX_RELOAD_ATTEMPTS = 3

  useEffect(() => {
    // Enhanced detection function for all chunk error types
    const isChunkLoadError = (error: any): boolean => {
      if (!error) return false
      
      const errorName = error.name ?? ''
      const errorMessage = error.message || error.toString() || ''
      const errorStack = error.stack ?? ''
      const combined = errorMessage + errorStack
      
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
        /vendors.*lucide-react/i, // Lucide-react icon chunks
        /circle-check-big/i, // Specific icon chunk errors
        /timeout.*chunk/i, // Timeout errors for chunks
      ]
      
      const hasChunkPath = /_next\/static\/chunks/.test(combined)
      const hasChunkErrorPattern = chunkErrorPatterns.some(pattern => pattern.test(combined))
      const hasWebpackError = /webpack\.js.*chunk/i.test(combined)
      
      return hasChunkPath || hasWebpackError || hasChunkErrorPattern
    }

    // Icon/vendor chunk failures (e.g. lucide-react) are non-fatal: don't auto-reload, just log
    const isIconOrVendorChunkError = (error: any): boolean => {
      if (!error) return false
      const text = (error.message ?? '') + (error.stack ?? '')
      return /lucide-react|circle-check-big|icons\/.*\.js/i.test(text)
    }

    const handleError = (event: ErrorEvent) => {
      const error = event.error
      
      if (!isChunkLoadError(error)) return

      // Don't auto-reload for icon/vendor chunk errors (e.g. lucide-react) - just log; user can refresh
      if (isIconOrVendorChunkError(error)) {
        try {
          sessionStorage.removeItem('chunkReloadAttempts')
        } catch {
          // ignore
        }
        return
      }

      let attempt = 1
      try {
        const storedAttempts = Number.parseInt(sessionStorage.getItem('chunkReloadAttempts') ?? '0', 10)
        attempt = storedAttempts + 1
      } catch {
        // If we can't read, start at 1
      }

      event.preventDefault()

      if (attempt > MAX_RELOAD_ATTEMPTS) {
        try {
          if (typeof console !== 'undefined' && typeof console.error === 'function') {
            console.error('[ChunkErrorHandler] Max reload attempts reached. Please refresh the page manually.')
          }
        } catch {
          // never throw from handler
        }
        return
      }

      try {
        const storedAttempts = Number.parseInt(sessionStorage.getItem('chunkReloadAttempts') ?? '0', 10)
        if (storedAttempts >= MAX_RELOAD_ATTEMPTS) {
          sessionStorage.removeItem('chunkReloadAttempts')
          return
        }
        sessionStorage.setItem('chunkReloadAttempts', String(storedAttempts + 1))
      } catch {
        // ignore
      }

      const delay = Math.min(100 * Math.pow(2, attempt - 1), 2000)
      setTimeout(() => {
        if ('caches' in globalThis) {
          caches.keys().then(names => {
            for (const name of names) {
              caches.delete(name).catch(ignoreError)
            }
          }).catch(ignoreError)
        }
        globalThis.location.reload()
      }, delay)
    }

    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      const reason = event.reason
      if (!isChunkLoadError(reason)) return

      if (isIconOrVendorChunkError(reason)) {
        try {
          sessionStorage.removeItem('chunkReloadAttempts')
        } catch {
          // ignore
        }
        return
      }

      let attempt = 1
      try {
        const storedAttempts = Number.parseInt(sessionStorage.getItem('chunkReloadAttempts') ?? '0', 10)
        attempt = storedAttempts + 1
      } catch {
        // ignore
      }

      event.preventDefault()

      if (attempt > MAX_RELOAD_ATTEMPTS) {
        try {
          if (typeof console !== 'undefined' && typeof console.error === 'function') {
            console.error('[ChunkErrorHandler] Max reload attempts reached. Please refresh the page manually.')
          }
        } catch {
          // never throw
        }
        return
      }

      try {
        const storedAttempts = Number.parseInt(sessionStorage.getItem('chunkReloadAttempts') ?? '0', 10)
        if (storedAttempts >= MAX_RELOAD_ATTEMPTS) {
          sessionStorage.removeItem('chunkReloadAttempts')
          return
        }
        sessionStorage.setItem('chunkReloadAttempts', String(storedAttempts + 1))
      } catch {
        // ignore
      }

      const delay = Math.min(100 * Math.pow(2, attempt - 1), 2000)
      setTimeout(() => {
        if ('caches' in globalThis) {
          caches.keys().then(names => {
            for (const name of names) {
              caches.delete(name).catch(ignoreError)
            }
          }).catch(ignoreError)
        }
        globalThis.location.reload()
      }, delay)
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
    
    const originalConsoleError = typeof console !== 'undefined' && typeof console.error === 'function' ? console.error : (...a: unknown[]) => {}
    console.error = (...args: unknown[]) => {
      try {
        const errorString = String(args.map(a => (typeof a === 'object' && a !== null && 'message' in a ? (a as Error).message : a)).join(' '))
        const isApplicationError =
          /max retry|max reload|scan session|polling|timeout|failed to get|no complete details found|complete details not found|no autotag configuration found|autotag configuration not found|ChunkErrorHandler/i.test(errorString) &&
          !/_next\/static\/chunks|webpack|chunk.*failed|loading chunk/i.test(errorString)

        if (!isApplicationError && isChunkLoadError({ message: errorString, stack: errorString })) {
          handleError(new ErrorEvent('error', { error: new Error(errorString) }))
        }
      } catch {
        // never throw from console override
      }
      try {
        if (typeof originalConsoleError === 'function' && typeof console !== 'undefined') {
          originalConsoleError.apply(console, args)
        }
      } catch {
        try {
          if (typeof console !== 'undefined' && console.log) {
            console.log('[ChunkErrorHandler] Fallback log:', args)
          }
        } catch {
          // ignore
        }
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

