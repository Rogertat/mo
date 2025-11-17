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
    // Intercept webpack's chunk loading mechanism to add retry logic
    const interceptWebpackChunkLoading = () => {
      if (typeof window === 'undefined') return
      
      // Get webpack's chunk loading function
      const webpackRequire = (window as any).__webpack_require__
      if (!webpackRequire || !webpackRequire.e) return
      
      const originalChunkLoader = webpackRequire.e
      const MAX_CHUNK_RETRIES = 3
      
      // Wrap webpack's chunk loader with retry logic
      webpackRequire.e = function(chunkId: string | number) {
        let lastError: Error | null = null
        
        const attemptLoad = async (attempt: number = 0): Promise<any> => {
          try {
            return await originalChunkLoader.call(this, chunkId)
          } catch (error) {
            lastError = error instanceof Error ? error : new Error(String(error))
            
            // Check if it's a chunk loading error
            const isChunkError = 
              lastError.name === 'ChunkLoadError' ||
              /Loading chunk .* failed/i.test(lastError.message) ||
              /Failed to fetch/i.test(lastError.message) ||
              /_next\/static\/chunks/.test(lastError.message) ||
              lastError.message.includes('ChunkLoadError')
            
            // If it's not a chunk error or we've exhausted retries, throw
            if (!isChunkError || attempt >= MAX_CHUNK_RETRIES) {
              throw lastError
            }
            
            console.warn(`[ChunkErrorHandler] Retrying webpack chunk load (attempt ${attempt + 1}/${MAX_CHUNK_RETRIES}):`, chunkId)
            
            // Clear cache before retry
            if ('caches' in window && attempt > 0) {
              try {
                const cacheNames = await caches.keys()
                await Promise.all(cacheNames.map(name => caches.delete(name)))
              } catch (e) {
                // Ignore cache deletion errors
              }
            }
            
            // Exponential backoff
            const delay = Math.min(100 * Math.pow(2, attempt), 2000)
            await new Promise(resolve => setTimeout(resolve, delay))
            
            // Retry
            return attemptLoad(attempt + 1)
          }
        }
        
        return attemptLoad()
      }
      
      console.log('[ChunkErrorHandler] Webpack chunk loader intercepted with retry logic')
    }
    
    // Intercept webpack chunk loading as early as possible
    if (typeof window !== 'undefined') {
      // Try to intercept immediately
      interceptWebpackChunkLoading()
      
      // Also try after a short delay in case webpack hasn't loaded yet
      setTimeout(interceptWebpackChunkLoading, 100)
      setTimeout(interceptWebpackChunkLoading, 500)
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
        /__webpack_require__\.e/i, // Webpack chunk loader errors
        /loadChunk/i, // React Server Component loadChunk errors
        /preloadModule/i, // React Server Component preload errors
        /resolveModule/i, // React Server Component resolve errors
      ]
      
      // Check if error message or stack contains chunk path
      const hasChunkPath = /_next\/static\/chunks/.test(errorMessage + errorStack)
      
      // Check if error message contains chunk error patterns
      const hasChunkErrorPattern = chunkErrorPatterns.some(pattern => 
        pattern.test(errorMessage + errorStack)
      )
      
      // Also check for webpack.js errors (from the error stack trace)
      const hasWebpackError = /webpack\.js.*chunk/i.test(errorMessage + errorStack)
      
      // Check for webpack runtime errors
      const hasWebpackRuntimeError = /__webpack_require__/i.test(errorMessage + errorStack) && 
                                     (/_next\/static\/chunks/.test(errorMessage + errorStack) || 
                                      /ChunkLoadError/i.test(errorMessage + errorStack))
      
      // Check for React Server Component errors
      const hasRSCError = /react-server-dom-webpack/i.test(errorMessage + errorStack) &&
                         (/_next\/static\/chunks/.test(errorMessage + errorStack) ||
                          /loadChunk|preloadModule|resolveModule/i.test(errorStack))
      
      // Return true if we have chunk path OR webpack error OR chunk error pattern OR RSC error
      return hasChunkPath || hasWebpackError || hasWebpackRuntimeError || hasRSCError || hasChunkErrorPattern
    }

    const handleError = (event: ErrorEvent) => {
      const error = event.error
      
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
          timestamp: new Date().toISOString(),
          // Additional diagnostic info
          userAgent: typeof navigator !== 'undefined' ? navigator.userAgent : 'unknown',
          url: typeof window !== 'undefined' ? window.location.href : 'unknown',
          chunkPath: error?.message?.match(/_next\/static\/chunks\/[^\s]+/)?.[0] || 'unknown'
        })
        
        // Prevent default error handling only for chunk errors
        event.preventDefault()
        
        // Check if we've exceeded max reload attempts
        if (attempt > MAX_RELOAD_ATTEMPTS) {
          console.error('[ChunkErrorHandler] Max reload attempts reached. Showing error to user.')
          
          // Show user-friendly error message with manual recovery option
          if (typeof window !== 'undefined' && !document.getElementById('chunk-error-overlay')) {
            const overlay = document.createElement('div')
            overlay.id = 'chunk-error-overlay'
            overlay.style.cssText = 'position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.8);z-index:99999;display:flex;align-items:center;justify-content:center;'
            
            const errorCard = document.createElement('div')
            errorCard.style.cssText = 'background:white;padding:2rem;border-radius:8px;max-width:500px;margin:1rem;box-shadow:0 4px 6px rgba(0,0,0,0.1);'
            errorCard.innerHTML = `
              <h2 style="margin:0 0 1rem 0;color:#dc2626;font-size:1.5rem;font-weight:bold;">⚠️ Application Update Detected</h2>
              <p style="margin:0 0 1.5rem 0;color:#374151;line-height:1.6;">
                The application has been updated, but we couldn't automatically reload. Please refresh the page to get the latest version.
              </p>
              <div style="display:flex;gap:0.75rem;justify-content:flex-end;">
                <button id="chunk-error-refresh" style="padding:0.5rem 1rem;background:#dc2626;color:white;border:none;border-radius:4px;cursor:pointer;font-weight:500;">
                  Refresh Page
                </button>
                <button id="chunk-error-clear" style="padding:0.5rem 1rem;background:#6b7280;color:white;border:none;border-radius:4px;cursor:pointer;font-weight:500;">
                  Clear Cache & Refresh
                </button>
              </div>
            `
            
            overlay.appendChild(errorCard)
            document.body.appendChild(overlay)
            
            // Refresh button handler
            const refreshBtn = document.getElementById('chunk-error-refresh')
            if (refreshBtn) {
              refreshBtn.onclick = () => {
                sessionStorage.removeItem('chunkReloadAttempts')
                window.location.reload()
              }
            }
            
            // Clear cache and refresh button handler
            const clearBtn = document.getElementById('chunk-error-clear')
            if (clearBtn) {
              clearBtn.onclick = async () => {
                // Clear all caches
                if ('caches' in window) {
                  try {
                    const cacheNames = await caches.keys()
                    await Promise.all(cacheNames.map(name => caches.delete(name)))
                  } catch (e) {
                    console.warn('Error clearing caches:', e)
                  }
                }
                // Clear session storage
                sessionStorage.clear()
                // Hard reload
                window.location.href = window.location.href.split('?')[0]
              }
            }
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
      // For all other errors, let them propagate normally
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
          console.error('[ChunkErrorHandler] Max reload attempts reached in promise rejection.')
          
          // Show user-friendly error message (same as in handleError)
          if (typeof window !== 'undefined' && !document.getElementById('chunk-error-overlay')) {
            const overlay = document.createElement('div')
            overlay.id = 'chunk-error-overlay'
            overlay.style.cssText = 'position:fixed;top:0;left:0;right:0;bottom:0;background:rgba(0,0,0,0.8);z-index:99999;display:flex;align-items:center;justify-content:center;'
            
            const errorCard = document.createElement('div')
            errorCard.style.cssText = 'background:white;padding:2rem;border-radius:8px;max-width:500px;margin:1rem;box-shadow:0 4px 6px rgba(0,0,0,0.1);'
            errorCard.innerHTML = `
              <h2 style="margin:0 0 1rem 0;color:#dc2626;font-size:1.5rem;font-weight:bold;">⚠️ Application Update Detected</h2>
              <p style="margin:0 0 1.5rem 0;color:#374151;line-height:1.6;">
                The application has been updated, but we couldn't automatically reload. Please refresh the page to get the latest version.
              </p>
              <div style="display:flex;gap:0.75rem;justify-content:flex-end;">
                <button id="chunk-error-refresh" style="padding:0.5rem 1rem;background:#dc2626;color:white;border:none;border-radius:4px;cursor:pointer;font-weight:500;">
                  Refresh Page
                </button>
                <button id="chunk-error-clear" style="padding:0.5rem 1rem;background:#6b7280;color:white;border:none;border-radius:4px;cursor:pointer;font-weight:500;">
                  Clear Cache & Refresh
                </button>
              </div>
            `
            
            overlay.appendChild(errorCard)
            document.body.appendChild(overlay)
            
            const refreshBtn = document.getElementById('chunk-error-refresh')
            if (refreshBtn) {
              refreshBtn.onclick = () => {
                sessionStorage.removeItem('chunkReloadAttempts')
                window.location.reload()
              }
            }
            
            const clearBtn = document.getElementById('chunk-error-clear')
            if (clearBtn) {
              clearBtn.onclick = async () => {
                if ('caches' in window) {
                  try {
                    const cacheNames = await caches.keys()
                    await Promise.all(cacheNames.map(name => caches.delete(name)))
                  } catch (e) {
                    console.warn('Error clearing caches:', e)
                  }
                }
                sessionStorage.clear()
                window.location.href = window.location.href.split('?')[0]
              }
            }
          }
          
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
      const errorString = args.join(' ')
      if (isChunkLoadError({ message: errorString, stack: errorString })) {
        console.warn('[ChunkErrorHandler] Detected chunk error in console.error')
        handleError(new ErrorEvent('error', { error: new Error(errorString) }))
      }
      originalConsoleError.apply(console, args)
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

