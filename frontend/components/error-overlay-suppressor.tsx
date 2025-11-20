"use client"

import { useEffect } from 'react'

/**
 * Suppresses Next.js error overlay for client-side exceptions
 * Prevents "Application error: a client-side exception has occurred" from showing
 * 
 * This component:
 * 1. Intercepts console.error calls that trigger the overlay
 * 2. Handles unhandled errors and promise rejections
 * 3. Removes Next.js error overlay elements from the DOM
 * 4. Suppresses error messages in the console
 */
export function ErrorOverlaySuppressor() {
  useEffect(() => {
    if (typeof window === 'undefined') return
    
    // Function to remove Next.js error overlay from DOM
    const removeErrorOverlay = () => {
      // Remove Next.js error overlay iframes and divs
      const overlaySelectors = [
        '#__next-build-watcher',
        'iframe[src*="__nextjs"]',
        'div[id*="__next"]',
        '[data-nextjs-dialog]',
        '[data-nextjs-toast]',
      ]
      
      overlaySelectors.forEach(selector => {
        try {
          const elements = document.querySelectorAll(selector)
          elements.forEach(el => {
            // Check if element is related to error overlay
            const isErrorOverlay = 
              el.textContent?.includes('Application error') ||
              el.textContent?.includes('client-side exception') ||
              el.getAttribute('data-nextjs-dialog') === 'true'
            
            if (isErrorOverlay) {
              el.remove()
            }
          })
        } catch (e) {
          // Ignore errors when removing elements
        }
      })
    }
    
    // Override console.error to suppress errors that trigger overlay
    const originalConsoleError = console.error
    console.error = (...args: any[]) => {
      const errorString = args.join(' ')
      
      // Check if this is a Next.js error overlay trigger
      const isNextJsOverlayError = 
        /application error|client-side exception|unhandled error|hydration/i.test(errorString) ||
        /next-dev-overlay|__next.*error|next.*overlay/i.test(errorString) ||
        /tagkpidev\.xerago\.com.*error/i.test(errorString)
      
      // Suppress Next.js overlay errors completely (don't log at all)
      if (isNextJsOverlayError) {
        // Silently suppress - don't log anything
        return
      }
      
      // For other errors, call original console.error
      originalConsoleError.apply(console, args)
    }
    
    // Handle unhandled errors
    const handleError = (event: ErrorEvent) => {
      const errorMessage = event.message || event.error?.message || ''
      const errorSource = event.filename || ''
      const isNextJsOverlayError = 
        /application error|client-side exception|unhandled error|hydration/i.test(errorMessage) ||
        /next-dev-overlay|__next.*error|next.*overlay/i.test(errorMessage) ||
        /tagkpidev\.xerago\.com.*error/i.test(errorMessage) ||
        /__next/i.test(errorSource)
      
      if (isNextJsOverlayError) {
        // Prevent default error handling (which shows overlay)
        event.preventDefault()
        event.stopPropagation()
        // Remove overlay from DOM
        setTimeout(removeErrorOverlay, 0)
        // Silently suppress - don't log
        return false
      }
    }
    
    // Handle unhandled promise rejections
    const handleUnhandledRejection = (event: PromiseRejectionEvent) => {
      const errorMessage = event.reason?.message || String(event.reason || '')
      const isNextJsOverlayError = 
        /application error|client-side exception|unhandled error|hydration/i.test(errorMessage) ||
        /next-dev-overlay|__next.*error|next.*overlay/i.test(errorMessage) ||
        /tagkpidev\.xerago\.com.*error/i.test(errorMessage)
      
      if (isNextJsOverlayError) {
        // Prevent default error handling
        event.preventDefault()
        // Remove overlay from DOM
        setTimeout(removeErrorOverlay, 0)
        // Silently suppress - don't log
        return false
      }
    }
    
    // Monitor DOM for error overlay elements and remove them
    const observer = new MutationObserver(() => {
      removeErrorOverlay()
    })
    
    // Start observing DOM changes
    observer.observe(document.body, {
      childList: true,
      subtree: true,
    })
    
    // Initial cleanup
    removeErrorOverlay()
    
    // Add event listeners with capture phase to catch errors early
    window.addEventListener('error', handleError, true)
    window.addEventListener('unhandledrejection', handleUnhandledRejection, true)
    
    // Periodically check and remove overlay (in case it appears after initial load)
    const intervalId = setInterval(removeErrorOverlay, 1000)
    
    // Cleanup function
    return () => {
      console.error = originalConsoleError
      window.removeEventListener('error', handleError, true)
      window.removeEventListener('unhandledrejection', handleUnhandledRejection, true)
      observer.disconnect()
      clearInterval(intervalId)
    }
  }, [])
  
  return null // This component doesn't render anything
}

