# Clear Cache and Rebuild Instructions

## Issue
If you're still seeing `loading="lazy"` or `data-nimg="1"` attributes on the logo image, the build cache needs to be cleared.

## Solution

### Step 1: Clear Next.js Cache
```bash
cd frontend
rm -rf .next
# On Windows:
# rmdir /s /q .next
```

### Step 2: Clear Node Modules Cache (Optional but Recommended)
```bash
rm -rf node_modules/.cache
# On Windows:
# rmdir /s /q node_modules\.cache
```

### Step 3: Rebuild
```bash
npm run build
# Or for development:
npm run dev
```

### Step 4: Hard Refresh Browser
- **Chrome/Edge**: Ctrl+Shift+R (Windows) or Cmd+Shift+R (Mac)
- **Firefox**: Ctrl+F5 (Windows) or Cmd+Shift+R (Mac)
- Or open DevTools → Network tab → Check "Disable cache"

## Verification

After rebuilding, check the HTML source:
1. Open DevTools (F12)
2. Go to Elements/Inspector tab
3. Find the logo image
4. It should show:
   - `loading="eager"` (NOT `loading="lazy"`)
   - `fetchPriority="high"` or `fetchpriority="high"`
   - NO `data-nimg` attribute
   - NO `data-next-image` attribute

## Expected Result

The image tag should look like:
```html
<img 
  alt="TagKPI Logo" 
  loading="eager" 
  fetchPriority="high" 
  decoding="sync"
  width="250" 
  height="125" 
  class="mx-auto" 
  src="/tagkpi_logo.png"
/>
```

