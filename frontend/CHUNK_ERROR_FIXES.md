# Chunk Error Fixes - Complete Documentation

## 📋 Table of Contents
1. [Problem Statement](#problem-statement)
2. [Root Causes Identified](#root-causes-identified)
3. [Solutions Implemented](#solutions-implemented)
4. [Configuration Details](#configuration-details)
5. [Environment-Specific Fixes](#environment-specific-fixes)
6. [Troubleshooting Guide](#troubleshooting-guide)
7. [Future Maintenance](#future-maintenance)
8. [Testing & Verification](#testing--verification)

---

## Problem Statement

### Symptoms
- **ChunkLoadError** occurring frequently in dev and test environments
- Errors like: `TypeError: Cannot read properties of undefined (reading 'call')`
- Errors from webpack runtime: `__webpack_require__.e` failing to load chunks
- React Server Component chunk loading failures
- Users seeing "Max reload attempts reached" errors

### Impact
- Application fails to load after deployments
- Users need to manually refresh multiple times
- Poor user experience in dev/test environments
- Production stability concerns

---

## Root Causes Identified

### 1. **CDN/Proxy Caching in Dev/Test Environments**
**Primary Cause:**
- Dev and test environments use CDNs (Cloudflare, AWS CloudFront, etc.)
- When a new build is deployed:
  - New HTML is served with new chunk references
  - CDN still serves old chunks (cached with `immutable, max-age=31536000`)
  - Mismatch causes chunk loading errors

**Why Localhost Works:**
- No CDN/proxy caching
- Always fetches fresh chunks directly from server

### 2. **Static Imports Creating Large Bundles**
- Heavy components (like `AuditResults`, `Tabs`, etc.) were statically imported
- Created large initial bundles that were more prone to chunk errors
- No retry mechanism for failed chunk loads

### 3. **Webpack Chunk Loader Not Handling Failures**
- Webpack's `__webpack_require__.e` function had no retry logic
- React Server Component chunk loading had no error recovery
- Single failure caused entire page load to fail

### 4. **Build Manifest Caching**
- Build manifest was being cached by CDN
- Clients got stale chunk references from cached manifest
- New chunks couldn't be found because manifest was outdated

---

## Solutions Implemented

### Solution 1: Environment-Aware Cache Headers
**File:** `frontend/next.config.mjs`

**What It Does:**
- Detects environment (dev/test vs production)
- Applies different cache strategies:
  - **Dev/Test:** No caching (`max-age=0, must-revalidate`)
  - **Production:** Aggressive caching (`max-age=31536000, immutable`)

**Key Changes:**
```javascript
const isDev = process.env.NEXT_PUBLIC_APP_ENVIRONMENT === 'development' || 
              process.env.NEXT_PUBLIC_APP_ENVIRONMENT === 'test' ||
              process.env.NODE_ENV === 'development'

const chunkCacheControl = isDev
  ? 'public, max-age=0, must-revalidate'  // No caching in dev/test
  : 'public, max-age=31536000, immutable' // Cache forever in production
```

**Files Affected:**
- `/_next/static/chunks/*` - Chunks with environment-aware caching
- `/_next/static/chunks/runtime.js` - Never cached (critical)
- `/_next/static/buildManifest.js` - Never cached (critical)
- `/_next/static/webpack.js` - Never cached

**CDN Headers Added:**
- `CDN-Cache-Control: no-store` (for dev/test)
- `Cloudflare-CDN-Cache-Control: no-store` (for dev/test)

---

### Solution 2: Dynamic Imports with Retry Logic
**Files:** 
- `frontend/utils/dynamic-import-with-retry.ts` (new)
- `frontend/utils/retry-dynamic-import.ts` (existing, now used)

**What It Does:**
- Wraps Next.js dynamic imports with automatic retry
- Retries failed chunk loads up to 3 times with exponential backoff
- Clears browser cache between retries

**Implementation:**
```typescript
// Usage example
const MyComponent = dynamicWithRetry(
  () => import('@/components/MyComponent').then(m => ({ default: m.MyComponent })),
  { loading: () => <LoadingSpinner /> }
)
```

**Components Converted:**
- `frontend/app/audit/page.tsx`:
  - `AuditDashboard` → Dynamic import
  - `AuditLoading` → Dynamic import
  - `AuditResults` → Dynamic import
  - `AuditDepthDialog` → Dynamic import
  - `ProjectSelectionDialog` → Dynamic import

- `frontend/app/xrapper/page.tsx`:
  - `Tabs` → Dynamic import (was causing errors)
  - `TabsContent`, `TabsList`, `TabsTrigger` → Dynamic imports

**Benefits:**
- Smaller initial bundle size
- Automatic retry on chunk load failures
- Better code splitting

---

### Solution 3: Webpack Chunk Loader Interception
**File:** `frontend/app/layout.tsx`

**What It Does:**
- Intercepts webpack's `__webpack_require__.e` function before React loads
- Adds automatic retry logic (3 attempts) with exponential backoff
- Clears cache between retries

**Implementation:**
- Script runs with `strategy="beforeInteractive"` to execute before React
- Wraps webpack's chunk loader with retry mechanism
- Handles both synchronous and asynchronous chunk loading

**Key Features:**
- Early interception (before React Server Components load)
- Automatic cache clearing on retry
- Exponential backoff (100ms, 200ms, 400ms, max 2000ms)

---

### Solution 4: Enhanced Global Chunk Error Handler
**File:** `frontend/components/chunk-error-handler.tsx`

**What It Does:**
- Catches chunk errors at multiple levels:
  - `window.onerror` (global error handler)
  - `unhandledrejection` (promise rejections)
  - `console.error` interception (React Server Component errors)

**Features:**
1. **Enhanced Error Detection:**
   - Detects `ChunkLoadError` by name
   - Detects webpack chunk errors
   - Detects React Server Component errors
   - Detects chunk path patterns (`/_next/static/chunks/`)

2. **Automatic Recovery:**
   - Retries up to 3 times with exponential backoff
   - Clears browser cache before retry
   - Clears service worker cache if present
   - Reloads page with cache bypass

3. **User-Friendly Error UI:**
   - Shows overlay when max retries reached
   - Provides "Refresh Page" button
   - Provides "Clear Cache & Refresh" button
   - Clear error messaging

**Error Patterns Detected:**
- `ChunkLoadError`
- `Loading chunk .* failed`
- `Failed to fetch dynamically imported module`
- `react-server-dom-webpack` errors
- `__webpack_require__` errors
- `loadChunk`, `preloadModule`, `resolveModule` errors

---

### Solution 5: Optimized Webpack Chunking Strategy
**File:** `frontend/next.config.mjs`

**What It Does:**
- Better chunk splitting to reduce chunk size
- Separates large libraries into their own chunks
- Isolates webpack runtime

**Chunk Groups Created:**
1. **Framework Chunk:** React, React-DOM, Next.js
2. **Vendor Chunk:** All node_modules
3. **Radix UI Chunk:** All @radix-ui components
4. **Charts Chunk:** Recharts library
5. **Export Libs Chunk:** xlsx, jspdf, docx, file-saver, html2canvas, jszip
6. **Audit Components Chunk:** Audit-related components
7. **Runtime Chunk:** Webpack runtime (isolated)

**Benefits:**
- Smaller chunks = faster loading
- Better cache efficiency
- Reduced chance of chunk conflicts

---

## Configuration Details

### Environment Variables Required

**For Dev Environment:**
```bash
NEXT_PUBLIC_APP_ENVIRONMENT=development
```

**For Test Environment:**
```bash
NEXT_PUBLIC_APP_ENVIRONMENT=test
```

**For Production:**
```bash
NEXT_PUBLIC_APP_ENVIRONMENT=production
# or omit (defaults to production behavior)
```

### Cache Header Strategy

| Environment | Chunks Cache | Static Assets Cache | Build Manifest |
|------------|--------------|---------------------|----------------|
| **Local** | No cache | No cache | No cache |
| **Dev** | `max-age=0` | `max-age=0` | No cache |
| **Test** | `max-age=0` | `max-age=0` | No cache |
| **Production** | `max-age=31536000, immutable` | `max-age=31536000, immutable` | No cache |

### Files Never Cached (All Environments)
- `/_next/static/chunks/runtime.js`
- `/_next/static/buildManifest.js`
- `/_next/static/webpack.js`
- All HTML pages

---

## Environment-Specific Fixes

### Dev/Test Environment Issues

**Problem:**
- CDN caching old chunks after deployment
- New HTML references new chunks, but CDN serves old ones

**Solution:**
1. **No Chunk Caching:** Set `max-age=0, must-revalidate` for chunks
2. **CDN Headers:** Add `CDN-Cache-Control: no-store`
3. **Build Manifest:** Never cache (always fresh chunk references)

**Deployment Checklist:**
- [ ] Set `NEXT_PUBLIC_APP_ENVIRONMENT=development` or `test`
- [ ] Purge CDN cache after deployment:
  - `/_next/static/chunks/*`
  - `/_next/static/buildManifest.js`
  - `/_next/static/chunks/runtime.js`
- [ ] Verify headers in browser DevTools

### Production Environment

**Strategy:**
- Aggressive caching for performance
- Chunks are immutable (content-hashed filenames)
- Build manifest never cached (ensures fresh references)

**Note:** Production should have fewer issues because:
- Less frequent deployments
- Better CDN cache invalidation processes
- More stable chunk references

---

## Troubleshooting Guide

### Quick Diagnostic Tools

**1. Run Verification Script (Before Deployment):**
```bash
cd frontend
npm run verify:chunks
```

This will check:
- Environment variable is set
- Configuration files are correct
- All required files exist
- Pages are using dynamic imports

**2. Browser Console Diagnostics (After Deployment):**
Open browser console and run:
```javascript
// Run full diagnostics
window.chunkDiagnostics()

// Or get raw data
window.runChunkDiagnostics().then(console.log)
```

This will show:
- Detected environment
- Cache headers for chunks
- Webpack interceptor status
- Service worker status
- Recommendations

**3. Check Build Logs:**
Look for this in your build output:
```
[Next Config] Environment Detection: {
  NEXT_PUBLIC_APP_ENVIRONMENT: 'development',
  NODE_ENV: 'production',
  isDev: true,
  cacheStrategy: 'NO-CACHE (dev/test)'
}
```

If you see `cacheStrategy: 'AGGRESSIVE (production)'` in dev/test, the environment variable is not set correctly.

---

### Issue: Chunk errors still occurring after deployment

**Checklist:**
1. **Verify Environment Variable:**
   ```bash
   # Check if environment variable is set
   echo $NEXT_PUBLIC_APP_ENVIRONMENT
   ```

2. **Check Cache Headers:**
   - Open browser DevTools → Network tab
   - Reload page
   - Check chunk files (`/_next/static/chunks/*`)
   - Verify `Cache-Control` header:
     - Dev/Test: Should be `max-age=0, must-revalidate`
     - Production: Should be `max-age=31536000, immutable`

3. **Check Build Manifest:**
   - Open `/_next/static/buildManifest.js` in browser
   - Verify it's not cached (check `Cache-Control: no-store`)
   - Verify chunk IDs match current build

4. **Purge CDN Cache:**
   ```bash
   # Example for Cloudflare
   curl -X POST "https://api.cloudflare.com/client/v4/zones/ZONE_ID/purge_cache" \
     -H "Authorization: Bearer API_TOKEN" \
     -H "Content-Type: application/json" \
     --data '{"files":["https://your-domain.com/_next/static/chunks/*","https://your-domain.com/_next/static/buildManifest.js"]}'
   ```

5. **Check Browser Console:**
   - Look for `[WebpackInterceptor]` logs
   - Look for `[ChunkErrorHandler]` logs
   - Check if retries are happening

### Issue: "Max reload attempts reached"

**What It Means:**
- Automatic retry mechanism exhausted (3 attempts)
- Chunk still failing to load

**Solutions:**
1. **User Action:** Error overlay will appear with buttons:
   - "Refresh Page" - Simple reload
   - "Clear Cache & Refresh" - Clears all caches and reloads

2. **Developer Action:**
   - Check if chunk file exists on server
   - Verify CDN cache is purged
   - Check network connectivity
   - Verify build manifest is correct

### Issue: Chunk errors in production

**Possible Causes:**
1. **CDN Cache Not Invalidated:** Old chunks still cached
2. **Build Manifest Cached:** CDN caching build manifest
3. **Service Worker:** Old service worker caching chunks

**Solutions:**
1. Purge CDN cache for:
   - `/_next/static/chunks/*`
   - `/_next/static/buildManifest.js`
2. Verify build manifest is not cached
3. Update/clear service worker if present

---

## Future Maintenance

### When Adding New Heavy Components

**Best Practice:**
Use dynamic imports with retry for large components:

```typescript
import { dynamicWithRetry } from "@/utils/dynamic-import-with-retry"

// Instead of:
import { HeavyComponent } from "@/components/heavy-component"

// Use:
const HeavyComponent = dynamicWithRetry(
  () => import("@/components/heavy-component").then(m => ({ default: m.HeavyComponent })),
  { 
    ssr: false,  // Disable SSR for client-heavy components
    loading: () => <LoadingSpinner />  // Show loading state
  }
)
```

**When to Use Dynamic Imports:**
- Components > 50KB (check bundle analyzer)
- Components with heavy dependencies (charts, editors, etc.)
- Components not needed on initial page load
- Components that cause chunk errors

### When Deploying to Dev/Test

**Required Steps:**
1. **Set Environment Variable:**
   ```bash
   export NEXT_PUBLIC_APP_ENVIRONMENT=development  # or 'test'
   ```

2. **Build Application:**
   ```bash
   npm run build
   ```

3. **Deploy Application**

4. **Purge CDN Cache:**
   - Purge `/_next/static/chunks/*`
   - Purge `/_next/static/buildManifest.js`
   - Purge `/_next/static/chunks/runtime.js`

5. **Verify:**
   - Check cache headers in browser DevTools
   - Test page load after deployment
   - Monitor for chunk errors

### When Updating Dependencies

**Potential Issues:**
- New dependencies might create new chunks
- Chunk splitting might change
- Webpack configuration might need updates

**Actions:**
1. Test locally first
2. Check bundle size (use `@next/bundle-analyzer`)
3. Verify chunk splitting is optimal
4. Test in dev environment before production

### Monitoring Chunk Errors

**What to Monitor:**
1. **Error Tracking:**
   - Monitor `ChunkLoadError` occurrences
   - Track error rates by environment
   - Monitor retry success rates

2. **Performance Metrics:**
   - Chunk load times
   - Cache hit rates
   - Bundle sizes

3. **User Reports:**
   - "Max reload attempts reached" errors
   - Manual refresh requirements
   - Page load failures

---

## Testing & Verification

### Local Testing

**Test Chunk Error Recovery:**
1. Build application: `npm run build`
2. Start server: `npm run start`
3. Open application in browser
4. Delete a chunk file from `.next/static/chunks/`
5. Reload page
6. Verify:
   - Error is caught
   - Retry mechanism activates
   - Page reloads successfully

**Test Dynamic Imports:**
1. Navigate to pages with dynamic imports (audit page, xrapper page)
2. Open DevTools → Network tab
3. Verify chunks load on demand
4. Verify retry logic works if chunk fails

### Dev/Test Environment Testing

**After Deployment:**
1. **Check Cache Headers:**
   ```bash
   curl -I https://your-dev-domain.com/_next/static/chunks/main.js
   # Should show: Cache-Control: public, max-age=0, must-revalidate
   ```

2. **Check Build Manifest:**
   ```bash
   curl -I https://your-dev-domain.com/_next/static/buildManifest.js
   # Should show: Cache-Control: no-store, no-cache, must-revalidate
   ```

3. **Browser Testing:**
   - Open DevTools → Network tab
   - Reload page
   - Check all chunks load successfully
   - Verify no chunk errors in console

4. **Error Simulation:**
   - Temporarily block a chunk file (using browser DevTools)
   - Verify retry mechanism activates
   - Verify error overlay appears if all retries fail

### Production Testing

**Before Production Deployment:**
1. Test in dev/test environments first
2. Verify cache headers are correct
3. Test CDN cache invalidation process
4. Monitor error rates after deployment

**After Production Deployment:**
1. Monitor error tracking for chunk errors
2. Check CDN cache hit rates
3. Verify no increase in chunk load failures
4. Monitor user reports

---

## Key Files Reference

### Configuration Files
- `frontend/next.config.mjs` - Cache headers, webpack config
- `frontend/app/layout.tsx` - Webpack interceptor script

### Error Handling Files
- `frontend/components/chunk-error-handler.tsx` - Global error handler
- `frontend/utils/retry-dynamic-import.ts` - Retry utility
- `frontend/utils/dynamic-import-with-retry.ts` - Dynamic import wrapper

### Pages Using Dynamic Imports
- `frontend/app/audit/page.tsx` - Audit components
- `frontend/app/xrapper/page.tsx` - Tabs component

---

## Common Questions

### Q: Why do we need different cache strategies for dev/test vs production?

**A:** Dev/test environments have frequent deployments. If chunks are cached, CDN serves old chunks while HTML references new ones, causing errors. Production has fewer deployments and better cache invalidation, so aggressive caching is safe and improves performance.

### Q: Can we use the same cache strategy everywhere?

**A:** No. Production needs aggressive caching for performance. Dev/test need no caching to prevent stale chunk issues. The environment-aware approach gives us the best of both worlds.

### Q: What if chunk errors still occur after all fixes?

**A:** 
1. Verify environment variable is set correctly
2. Check CDN cache is purged
3. Verify build manifest is not cached
4. Check browser console for specific error
5. Verify chunk file exists on server
6. Check network connectivity

### Q: How do I know if a component should use dynamic imports?

**A:** Use dynamic imports for:
- Components > 50KB
- Components with heavy dependencies
- Components not needed on initial load
- Components causing chunk errors

Use static imports for:
- Small components (< 10KB)
- Components needed immediately
- Core UI components

### Q: What's the difference between the webpack interceptor and the error handler?

**A:**
- **Webpack Interceptor:** Prevents errors by retrying at the webpack level (before React loads)
- **Error Handler:** Catches errors that slip through and provides recovery UI

Both work together for comprehensive error handling.

---

## Summary

### What Was Fixed
✅ Environment-aware cache headers (dev/test vs production)  
✅ Dynamic imports with retry for heavy components  
✅ Webpack chunk loader interception with retry  
✅ Enhanced global error handler with user-friendly UI  
✅ Optimized webpack chunking strategy  
✅ CDN-specific cache control headers  

### Result
- **Dev/Test:** No chunk caching = no stale chunk errors
- **Production:** Aggressive caching = better performance
- **All Environments:** Automatic retry + user-friendly error recovery

### Maintenance
- Set `NEXT_PUBLIC_APP_ENVIRONMENT` in deployments
- Purge CDN cache after deployments
- Use dynamic imports for heavy components
- Monitor chunk error rates

---

---

## Diagnostic Tools

### Pre-Deployment Verification

Run this before deploying to verify configuration:
```bash
npm run verify:chunks
```

### Browser Diagnostics

After deployment, open browser console and run:
```javascript
// Full diagnostic report
window.chunkDiagnostics()

// Get raw diagnostic data
const diagnostics = await window.runChunkDiagnostics()
console.log(diagnostics)
```

### Build-Time Diagnostics

Check your build logs for:
```
[Next Config] Environment Detection: {
  NEXT_PUBLIC_APP_ENVIRONMENT: 'development',
  isDev: true,
  cacheStrategy: 'NO-CACHE (dev/test)'
}
```

If `cacheStrategy` shows `AGGRESSIVE (production)` in dev/test, the environment variable is not set.

---

**Last Updated:** 2024  
**Maintained By:** Development Team  
**Related Issues:** Chunk loading errors in dev/test environments

**Quick Commands:**
- Verify config: `npm run verify:chunks`
- Browser diagnostics: `window.chunkDiagnostics()`

