/**
 * Utility function to retry dynamic imports with exponential backoff
 * This helps handle chunk loading errors gracefully
 */

interface RetryOptions {
  maxRetries?: number
  initialDelay?: number
  maxDelay?: number
  onRetry?: (attempt: number, error: Error) => void
}

const DEFAULT_OPTIONS: Required<RetryOptions> = {
  maxRetries: 3,
  initialDelay: 100,
  maxDelay: 2000,
  onRetry: () => {},
}

/**
 * Retry a dynamic import with exponential backoff
 * @param importFn Function that returns a dynamic import promise
 * @param options Retry options
 * @returns Promise resolving to the imported module
 */
export async function retryDynamicImport<T = any>(
  importFn: () => Promise<T>,
  options: RetryOptions = {}
): Promise<T> {
  const opts = { ...DEFAULT_OPTIONS, ...options }
  let lastError: Error | null = null

  for (let attempt = 0; attempt <= opts.maxRetries; attempt++) {
    try {
      return await importFn()
    } catch (error) {
      lastError = error instanceof Error ? error : new Error(String(error))
      
      // Check if it's a chunk loading error
      const isChunkError = 
        lastError.name === 'ChunkLoadError' ||
        /Loading chunk .* failed/i.test(lastError.message) ||
        /Failed to fetch dynamically imported module/i.test(lastError.message) ||
        /_next\/static\/chunks/.test(lastError.message)

      // If it's not a chunk error or we've exhausted retries, throw
      if (!isChunkError || attempt === opts.maxRetries) {
        throw lastError
      }

      // Call retry callback
      opts.onRetry(attempt + 1, lastError)

      // Calculate delay with exponential backoff
      const delay = Math.min(
        opts.initialDelay * Math.pow(2, attempt),
        opts.maxDelay
      )

      // Wait before retrying
      await new Promise(resolve => setTimeout(resolve, delay))

      // Clear cache before retry (if available)
      if ('caches' in window && attempt > 0) {
        try {
          const cacheNames = await caches.keys()
          await Promise.all(cacheNames.map(name => caches.delete(name)))
        } catch (e) {
          // Ignore cache deletion errors
        }
      }
    }
  }

  throw lastError || new Error('Failed to load module after retries')
}

/**
 * Wrapper for dynamic imports with automatic retry
 * Usage: retryImport(() => import('@/lib/api-config'))
 */
export function retryImport<T = any>(
  importFn: () => Promise<T>,
  options?: RetryOptions
): Promise<T> {
  return retryDynamicImport(importFn, options)
}

