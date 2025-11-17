# Chunk Error Quick Fix Guide

## 🚨 If Chunk Errors Still Occur in Dev Environment

### Immediate Actions (Do These First)

#### 1. **Check Environment Variable** ⚠️ MOST IMPORTANT
```bash
# Verify it's set in your deployment
echo $NEXT_PUBLIC_APP_ENVIRONMENT
# Should output: development (for dev) or test (for test)
```

**If not set:**
```bash
export NEXT_PUBLIC_APP_ENVIRONMENT=development
# Then rebuild and redeploy
npm run build
```

#### 2. **Run Verification Script**
```bash
cd frontend
npm run verify:chunks
```

This will tell you exactly what's wrong.

#### 3. **Check Cache Headers in Browser**
1. Open dev site in browser
2. DevTools → Network tab
3. Reload page (Ctrl+Shift+R)
4. Click on any chunk file (e.g., `/_next/static/chunks/main-[hash].js`)
5. Check Response Headers

**Expected in Dev:**
```
Cache-Control: public, max-age=0, must-revalidate
CDN-Cache-Control: no-store
```

**If you see `max-age=31536000` or `immutable`:**
- Environment variable is NOT set correctly
- Rebuild with `NEXT_PUBLIC_APP_ENVIRONMENT=development`

#### 4. **Purge CDN Cache** 🔥 CRITICAL
Even with no-cache headers, existing CDN cache persists. **Always purge after deployment:**

**Cloudflare:**
```bash
# Purge specific files
curl -X POST "https://api.cloudflare.com/client/v4/zones/ZONE_ID/purge_cache" \
  -H "Authorization: Bearer API_TOKEN" \
  -H "Content-Type: application/json" \
  --data '{
    "files": [
      "https://tagkpidev.xerago.com/_next/static/chunks/*",
      "https://tagkpidev.xerago.com/_next/static/buildManifest.js",
      "https://tagkpidev.xerago.com/_next/static/chunks/runtime.js"
    ]
  }'

# Or purge everything (nuclear option)
curl -X POST "https://api.cloudflare.com/client/v4/zones/ZONE_ID/purge_cache" \
  -H "Authorization: Bearer API_TOKEN" \
  -H "Content-Type: application/json" \
  --data '{"purge_everything":true}'
```

#### 5. **Run Browser Diagnostics**
Open browser console and run:
```javascript
window.chunkDiagnostics()
```

This will show:
- ✅/❌ Environment detection
- ✅/❌ Cache headers
- ✅/❌ Webpack interceptor status
- ✅/❌ Service worker issues
- 💡 Recommendations

---

## 🔍 Diagnostic Checklist

Run through this checklist in order:

- [ ] **Environment variable set?** 
  ```bash
  echo $NEXT_PUBLIC_APP_ENVIRONMENT
  # Must be: development or test
  ```

- [ ] **Cache headers correct?**
  - Open DevTools → Network → Check chunk file headers
  - Should show: `max-age=0, must-revalidate` (NOT `max-age=31536000`)

- [ ] **Build manifest not cached?**
  - Check `/_next/static/buildManifest.js` headers
  - Should show: `Cache-Control: no-store`

- [ ] **CDN cache purged?**
  - Purge after EVERY deployment
  - Don't skip this step!

- [ ] **Browser cache cleared?**
  - Hard reload: Ctrl+Shift+R (Windows) or Cmd+Shift+R (Mac)
  - Or clear browser cache completely

- [ ] **Service worker cleared?**
  - DevTools → Application → Service Workers → Unregister
  - DevTools → Application → Cache Storage → Clear all

- [ ] **Chunk files exist on server?**
  - Check if chunk file returns 404
  - If 404, chunk is missing from deployment

- [ ] **Webpack interceptor active?**
  - Check console for: `[WebpackInterceptor] Webpack chunk loader intercepted`
  - If missing, check layout.tsx script

---

## 🛠️ Common Issues & Fixes

### Issue: Cache headers show `max-age=31536000` in dev

**Cause:** Environment variable not set at build time

**Fix:**
```bash
# Set before building
export NEXT_PUBLIC_APP_ENVIRONMENT=development
npm run build
# Then deploy
```

### Issue: Chunk errors after deployment

**Cause:** CDN still has old chunks cached

**Fix:**
1. Purge CDN cache (see step 4 above)
2. Hard reload browser (Ctrl+Shift+R)
3. Verify cache headers are correct

### Issue: "Max reload attempts reached"

**Cause:** Chunk file doesn't exist or CDN cache not cleared

**Fix:**
1. Check if chunk file exists on server
2. Purge CDN cache
3. Clear browser cache
4. Check build manifest is correct

### Issue: Webpack interceptor not working

**Cause:** Script not loading or webpack not ready

**Fix:**
1. Check console for `[WebpackInterceptor]` logs
2. Verify script in `layout.tsx` is present
3. Check if there are JavaScript errors preventing script execution

---

## 📞 Still Not Working?

If chunk errors persist after all steps:

1. **Collect Diagnostic Info:**
   ```javascript
   // Run in browser console
   const diagnostics = await window.runChunkDiagnostics()
   console.log(JSON.stringify(diagnostics, null, 2))
   ```

2. **Check Build Logs:**
   Look for:
   ```
   [Next Config] Environment Detection: {
     NEXT_PUBLIC_APP_ENVIRONMENT: 'development',
     isDev: true,
     cacheStrategy: 'NO-CACHE (dev/test)'
   }
   ```

3. **Check Error Details:**
   - Exact error message
   - Which chunk is failing
   - Browser console logs
   - Network tab (check failed requests)

4. **Temporary Nuclear Option:**
   Force no caching for ALL environments (temporarily):
   
   In `next.config.mjs`, change:
   ```javascript
   // Force no cache (temporary - for debugging only)
   const chunkCacheControl = 'public, max-age=0, must-revalidate'
   const staticCacheControl = 'public, max-age=0, must-revalidate'
   ```
   
   This will eliminate chunk errors but impact performance. Use only to verify the issue is cache-related.

---

## ✅ Success Indicators

You'll know it's fixed when:

- ✅ Cache headers show `max-age=0, must-revalidate` in dev
- ✅ No chunk errors in console
- ✅ Page loads without manual refresh
- ✅ `window.chunkDiagnostics()` shows all green checkmarks
- ✅ Build logs show `cacheStrategy: 'NO-CACHE (dev/test)'`

---

## 📝 Deployment Checklist

**Before deploying to dev/test:**

- [ ] Set `NEXT_PUBLIC_APP_ENVIRONMENT=development` (or `test`)
- [ ] Run `npm run verify:chunks` - should pass
- [ ] Build application: `npm run build`
- [ ] Check build logs for environment detection
- [ ] Deploy application
- [ ] **Purge CDN cache immediately after deployment**
- [ ] Verify cache headers in browser DevTools
- [ ] Test page load
- [ ] Run `window.chunkDiagnostics()` in browser console

**After deployment:**

- [ ] Monitor for chunk errors
- [ ] Check error tracking (if configured)
- [ ] Verify no user reports of refresh issues

---

**Quick Reference:**
- Verify config: `npm run verify:chunks`
- Browser diagnostics: `window.chunkDiagnostics()`
- Full documentation: See `CHUNK_ERROR_FIXES.md`

