/**
 * This script intercepts webpack's chunk loading mechanism to add retry logic
 * It should be injected as early as possible, before React loads
 */

if (typeof window !== 'undefined') {
  // Wait for webpack to be available
  const setupWebpackInterceptor = () => {
    const webpackRequire = (window as any).__webpack_require__
    if (!webpackRequire || !webpackRequire.e) {
      return false
    }
    
    // Don't intercept if already intercepted
    if (webpackRequire.e.__chunkRetryIntercepted) {
      return true
    }
    
    const originalChunkLoader = webpackRequire.e
    const MAX_CHUNK_RETRIES = 3
    
    // Wrap webpack's chunk loader with retry logic
    const wrappedChunkLoader = function(chunkId: string | number) {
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
          
          console.warn(`[WebpackInterceptor] Retrying chunk load (attempt ${attempt + 1}/${MAX_CHUNK_RETRIES}):`, chunkId)
          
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
    
    // Mark as intercepted
    wrappedChunkLoader.__chunkRetryIntercepted = true
    
    // Replace the chunk loader
    webpackRequire.e = wrappedChunkLoader
    
    console.log('[WebpackInterceptor] Webpack chunk loader intercepted with retry logic')
    return true
  }
  
  // Try to intercept immediately
  if (!setupWebpackInterceptor()) {
    // If webpack isn't ready, try multiple times
    let attempts = 0
    const maxAttempts = 20
    const interval = setInterval(() => {
      attempts++
      if (setupWebpackInterceptor() || attempts >= maxAttempts) {
        clearInterval(interval)
      }
    }, 100)
  }
}

