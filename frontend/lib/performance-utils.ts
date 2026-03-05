/**
 * Performance Utilities for Main Thread Optimization
 * 
 * These utilities help defer non-critical work and break up long tasks
 * to improve Total Blocking Time (TBT) and overall performance.
 */

/**
 * Defer execution until the browser is idle
 * Falls back to setTimeout if requestIdleCallback is not available
 */
export function deferToIdle(callback: () => void, timeout = 5000): void | (() => void) {
  if (typeof window === 'undefined') {
    // SSR: execute immediately
    callback();
    return;
  }

  if ('requestIdleCallback' in window) {
    const id = window.requestIdleCallback(
      callback,
      { timeout }
    );
    // Return cleanup function
    return () => window.cancelIdleCallback(id);
  } else {
    // Fallback for browsers without requestIdleCallback
    const timeoutId = setTimeout(callback, 0);
    return () => clearTimeout(timeoutId);
  }
}

/**
 * Break up long-running tasks into smaller chunks
 * Uses setTimeout to yield control back to the browser
 */
export function yieldToMain(): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, 0);
  });
}

/**
 * Process an array in chunks with yields between chunks
 * Prevents blocking the main thread with large data processing
 */
export async function processInChunks<T, R>(
  items: T[],
  processor: (item: T) => R,
  chunkSize = 10
): Promise<R[]> {
  const results: R[] = [];
  
  for (let i = 0; i < items.length; i += chunkSize) {
    const chunk = items.slice(i, i + chunkSize);
    const chunkResults = chunk.map(processor);
    results.push(...chunkResults);
    
    // Yield to main thread after each chunk
    if (i + chunkSize < items.length) {
      await yieldToMain();
    }
  }
  
  return results;
}

/**
 * Defer non-critical initialization work
 * Useful for analytics, non-essential features, etc.
 */
export function deferNonCritical(callback: () => void, delay = 2000): void {
  if (typeof window === 'undefined') {
    return;
  }

  // Wait for page to be interactive
  if (document.readyState === 'complete') {
    setTimeout(callback, delay);
  } else {
    window.addEventListener('load', () => {
      setTimeout(callback, delay);
    }, { once: true });
  }
}

/**
 * Check if the page is currently in the background
 * Useful for deferring non-visible work
 */
export function isPageVisible(): boolean {
  if (typeof document === 'undefined') {
    return true;
  }
  return !document.hidden;
}

/**
 * Execute callback when page becomes visible
 */
export function whenVisible(callback: () => void): () => void {
  if (typeof document === 'undefined') {
    callback();
    return () => {};
  }

  const handleVisibilityChange = () => {
    if (!document.hidden) {
      callback();
    }
  };

  document.addEventListener('visibilitychange', handleVisibilityChange);
  
  // Execute immediately if already visible
  if (!document.hidden) {
    callback();
  }

  // Return cleanup function
  return () => {
    document.removeEventListener('visibilitychange', handleVisibilityChange);
  };
}

