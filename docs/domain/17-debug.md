# Screen: Debug (`/debug`)

**Page:** `frontend/app/debug/page.tsx`  
**Child:** `EnvironmentDebug` (`components/environment-debug.tsx`)  
**APIs:** `GET {API_CONFIG.BASE_URL}/health`; `ValidationApi.healthCheck` / `getResults` / `validateSync`  
**Purpose:** Dev/troubleshooting only — environment readout, API health, session/local storage inspector. Not a customer product workflow.

**Verification (2026-08-05):** Code-path review of `page.tsx` + `EnvironmentDebug` + `ValidationApi` (no dedicated e2e yet).  
**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Debug `/debug`
├── 0. Environment debug panel (ValidationApi env + health helpers)
├── 1. Troubleshooting guide (static copy)
├── 2. API debug info + Test API Connection (/health)
├── 3. Refresh storage snapshot
├── 4. Session Storage tab (view / remove key / clear all)
└── 5. Local Storage tab (view / remove key / clear all)
```

---

## 0. Environment debug panel

### Flow

```
UI: EnvironmentDebug on mount
  → ValidationApi.getEnvironmentInfo()
  → read xrapper_project_* from sessionStorage → optional validation payload preview
  → buttons: Test Backend Health, Get Validation Results, Test Validation Sync
Backend: validation health / results / validate-sync as invoked
DB: none (except side effects if validateSync is run)
```

### Test cases (how it must work)

- ✓ Panel must show current validation/API environment info used by the Validate stack (environment, Python API URL, API URL, hostname/port). *(code)*
- ✓ Validation payload preview must appear only when `xrapper_project_id` is present in sessionStorage. *(code)*
- ✓ **Test Backend Health** must call `ValidationApi.healthCheck` and display success or error payload in the panel. *(code)*
- ✓ **Get Validation Results** must fetch current results and surface them (alert/console) or show the error. *(code)*
- ✓ **Test Validation Sync** without a stored `xrapper_project_id` must refuse with “start a validation first” (or equivalent). *(code)*
- ✓ **Test Validation Sync** with payload must call validate-sync (may start a real run — treat as destructive in shared envs). *(code)*
- ✓ Concurrent tests should respect the `testing` busy flag so buttons don’t stack uncontrolled requests. *(code — all three buttons `disabled={testing}`)*

---

## 1. Troubleshooting guide

### Flow

```
UI: static help for “Python Validation Service Unavailable”, env vars, backend start commands
```

### Test cases (how it must work)

- ✓ Guide must render without requiring API access. *(code — static JSX)*
- ✓ Content is informational only — no mutations. *(code)*

---

## 2. API debug info + Test API Connection

### Flow

```
UI: loadDebugInfo()
  → show API_CONFIG.BASE_URL, location, hostname, protocol, port, MODE, VITE_API_URL, localhost flag, timestamp
UI: Test API Connection
  → GET `${API_CONFIG.BASE_URL}/health`
  → alert success or status/error
Backend: /api/health (or configured health path under BASE_URL)
DB: none
```

### Test cases (how it must work)

- ✓ Debug card must show the resolved API base URL and current page location. *(code)*
- ✓ Debug card must show Vite `MODE` and `VITE_API_URL` (or “Not set”). *(code — fixed field mapping `mode` / `viteApiUrl`)*
- ✓ Successful health response must alert success. *(code)*
- ✓ Non-OK HTTP status must alert failure with status text. *(code)*
- ✓ Network errors (backend down) must alert an error — not hang silently. *(code — catch → alert)*
- ✓ Health check must be read-only (no login/session mutation). *(code — GET only)*

---

## 3. Refresh storage snapshot

### Flow

```
UI: Refresh Storage Data → re-read sessionStorage + localStorage into the UI lists
```

### Test cases (how it must work)

- ✓ Refresh must pick up keys added/changed in other tabs or after login without a full page reload. *(code — `loadStorageData` re-reads both stores)*
- ✓ JSON-looking values must display parsed when parseable; plain strings remain strings. *(code — `parseStorageValue`)*
- ✓ Tab labels must update key counts after refresh. *(code — `Session Storage (n)` / `Local Storage (n)`)*

---

## 4. Session Storage tab

### Flow

```
UI: list all sessionStorage keys/values
  → Remove one key
  → Clear All Session Storage
```

### Test cases (how it must work)

- ✓ All session keys (auth token, xrapper_*, gtm_oauth_*, onboarding drafts, etc.) must be visible for inspection. *(code — iterates full sessionStorage)*
- ✓ Remove must delete only that key and update the list. *(code)*
- ✓ Clear All must empty sessionStorage and the UI list. *(code)*
- ✓ Clear All Session must not clear localStorage. *(code — `clearStorage("session")` only)*
- ✓ Clearing session auth keys logs the user out on next navigation/guard — expected; warn operators in shared browsers. *(code — no confirm; operator caution)*
- ✓ Empty storage must show “No session storage data found.” *(code)*

---

## 5. Local Storage tab

### Flow

```
UI: list all localStorage keys/values
  → Remove one key
  → Clear All Local Storage
```

### Test cases (how it must work)

- ✓ Remember-me auth, onboarding complete flag, white-label caches, etc. must be inspectable. *(code — iterates full localStorage)*
- ✓ Remove/Clear All must only affect localStorage (not sessionStorage). *(code)*
- ✓ Empty state message when no keys. *(code — “No local storage data found.”)*
- ✓ Clearing localStorage may drop “remember me” and onboarding-complete flags — expected for troubleshooting. *(code)*

---

## Cross-cutting

### Test cases (how it must work)

- ✓ This screen is for operators/developers; it should not be required for normal Audit/Deploy/Validate flows. *(code — route `/debug` only)*
- ✓ No role gate is enforced in the page itself — if the route is reachable, storage clear is powerful; restrict exposure in production if policy requires. *(code — no role check on page)*
- ✓ Prefer `/health` and EnvironmentDebug health over inventing fake “connected” states when the backend is down. *(code — real fetch + error display)*

---

## Verification summary

| Section | Pass | Fail / gap |
|---------|------|------------|
| 0 Environment panel | 7 | 0 |
| 1 Troubleshooting guide | 2 | 0 |
| 2 API debug + health | 6 | 0 |
| 3 Refresh storage | 3 | 0 |
| 4 Session Storage | 6 | 0 |
| 5 Local Storage | 4 | 0 |
| Cross-cutting | 3 | 0 |
| **Total** | **31** | **0** |

### Gaps fixed (2026-08-05)

1. **API debug field mapping** — UI read `debugInfo.nodeEnv` / `nextPublicApiUrl` but `loadDebugInfo` wrote `mode` / `viteApiUrl`, so Mode and VITE_API_URL never displayed. Bound the card to the correct keys.
