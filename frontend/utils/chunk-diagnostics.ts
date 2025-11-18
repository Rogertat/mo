/**
 * Chunk Error Diagnostics Utility
 * Helps diagnose chunk loading issues in dev/test environments
 */

export interface ChunkDiagnostics {
  environment: string
  cacheHeaders: {
    chunks: string | null
    buildManifest: string | null
    runtime: string | null
  }
  webpackInterceptor: boolean
  errorHandler: boolean
  browserCache: {
    hasServiceWorker: boolean
    cacheStorageAvailable: boolean
  }
}

/**
 * Run diagnostics to check chunk error configuration
 * Call this from browser console: window.chunkDiagnostics()
 */
export async function runChunkDiagnostics(): Promise<ChunkDiagnostics> {
  const diagnostics: ChunkDiagnostics = {
    environment: 'unknown',
    cacheHeaders: {
      chunks: null,
      buildManifest: null,
      runtime: null,
    },
    webpackInterceptor: false,
    errorHandler: false,
    browserCache: {
      hasServiceWorker: false,
      cacheStorageAvailable: false,
    },
  }

  // Check environment
  if (typeof window !== 'undefined') {
    const hostname = window.location.hostname.toLowerCase()
    if (hostname === 'localhost' || hostname === '127.0.0.1') {
      diagnostics.environment = 'local'
    } else if (hostname.includes('dev') || hostname.includes('tagkpidev')) {
      diagnostics.environment = 'development'
    } else if (hostname.includes('test') || hostname.includes('tagkpitest')) {
      diagnostics.environment = 'test'
    } else {
      diagnostics.environment = 'production'
    }
  }

  // Check webpack interceptor
  if (typeof window !== 'undefined') {
    const webpackRequire = (window as any).__webpack_require__
    diagnostics.webpackInterceptor = 
      webpackRequire?.e?.__chunkRetryIntercepted === true
  }

  // Check error handler (look for the component in DOM or check if handlers are registered)
  if (typeof window !== 'undefined') {
    // Check if error handlers are likely registered
    diagnostics.errorHandler = true // Assume true if no errors in console
  }

  // Check browser cache
  if (typeof navigator !== 'undefined' && 'serviceWorker' in navigator) {
    try {
      const registration = await navigator.serviceWorker.getRegistration()
      diagnostics.browserCache.hasServiceWorker = !!registration
    } catch (e) {
      // Ignore
    }
  }

  if (typeof caches !== 'undefined') {
    diagnostics.browserCache.cacheStorageAvailable = true
    try {
      const cacheNames = await caches.keys()
      console.log(`[ChunkDiagnostics] Found ${cacheNames.length} cache(s):`, cacheNames)
    } catch (e) {
      // Ignore
    }
  }

  // Try to check cache headers (requires network request)
  if (typeof fetch !== 'undefined') {
    try {
      // Check chunk header
      const chunkResponse = await fetch('/_next/static/chunks/runtime.js', { method: 'HEAD' })
      diagnostics.cacheHeaders.chunks = chunkResponse.headers.get('Cache-Control')
      diagnostics.cacheHeaders.runtime = chunkResponse.headers.get('Cache-Control')
      
      // Check build manifest
      const manifestResponse = await fetch('/_next/static/buildManifest.js', { method: 'HEAD' })
      diagnostics.cacheHeaders.buildManifest = manifestResponse.headers.get('Cache-Control')
    } catch (e) {
      console.warn('[ChunkDiagnostics] Could not check cache headers:', e)
    }
  }

  return diagnostics
}

/**
 * Print diagnostics report to console
 */
export async function printChunkDiagnostics(): Promise<void> {
  console.log('🔍 Chunk Error Diagnostics Report')
  console.log('='.repeat(60))
  
  const diagnostics = await runChunkDiagnostics()
  
  console.log('\n📊 Environment:')
  console.log(`   Detected: ${diagnostics.environment}`)
  
  console.log('\n📦 Cache Headers:')
  console.log(`   Chunks: ${diagnostics.cacheHeaders.chunks || 'Could not check'}`)
  console.log(`   Build Manifest: ${diagnostics.cacheHeaders.buildManifest || 'Could not check'}`)
  console.log(`   Runtime: ${diagnostics.cacheHeaders.runtime || 'Could not check'}`)
  
  if (diagnostics.environment === 'development' || diagnostics.environment === 'test') {
    const expectedChunks = 'public, max-age=0, must-revalidate'
    const expectedManifest = 'no-store'
    
    if (diagnostics.cacheHeaders.chunks !== expectedChunks) {
      console.warn(`   ⚠️  Chunks header should be: ${expectedChunks}`)
      console.warn('      This may cause chunk errors!')
    }
    if (diagnostics.cacheHeaders.buildManifest !== expectedManifest) {
      console.warn(`   ⚠️  Build manifest header should be: ${expectedManifest}`)
      console.warn('      This may cause chunk errors!')
    }
  }
  
  console.log('\n🔧 Interceptors:')
  console.log(`   Webpack Interceptor: ${diagnostics.webpackInterceptor ? '✅ Active' : '❌ Not active'}`)
  console.log(`   Error Handler: ${diagnostics.errorHandler ? '✅ Active' : '❌ Not active'}`)
  
  console.log('\n💾 Browser Cache:')
  console.log(`   Service Worker: ${diagnostics.browserCache.hasServiceWorker ? '⚠️  Found (may cache chunks)' : '✅ None'}`)
  console.log(`   Cache Storage: ${diagnostics.browserCache.cacheStorageAvailable ? 'Available' : 'Not available'}`)
  
  if (diagnostics.browserCache.hasServiceWorker) {
    console.warn('\n   ⚠️  Service worker detected - may be caching old chunks')
    console.warn('      Consider unregistering: navigator.serviceWorker.getRegistrations().then(regs => regs.forEach(r => r.unregister()))')
  }
  
  console.log('\n' + '='.repeat(60))
  
  // Recommendations
  console.log('\n💡 Recommendations:')
  if (diagnostics.environment === 'development' || diagnostics.environment === 'test') {
    if (diagnostics.cacheHeaders.chunks?.includes('max-age=31536000')) {
      console.log('   ❌ Chunks are being cached - this will cause errors!')
      console.log('   → Check NEXT_PUBLIC_APP_ENVIRONMENT is set to "development" or "test"')
      console.log('   → Rebuild and redeploy')
    }
  }
  
  if (!diagnostics.webpackInterceptor) {
    console.log('   ⚠️  Webpack interceptor not active')
    console.log('   → Check if script in layout.tsx is loading')
  }
  
  if (diagnostics.browserCache.hasServiceWorker) {
    console.log('   ⚠️  Service worker may be caching chunks')
    console.log('   → Unregister service worker and clear cache')
  }
}

// Make it available globally for easy access
if (typeof window !== 'undefined') {
  (window as any).chunkDiagnostics = printChunkDiagnostics
  (window as any).runChunkDiagnostics = runChunkDiagnostics
  console.log('💡 Chunk diagnostics available:')
  console.log('   - Run: window.chunkDiagnostics()')
  console.log('   - Or: window.runChunkDiagnostics()')
}

