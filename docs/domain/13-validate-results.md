# Screen: Validate Results (`/validate/results`)

**Page:** `frontend/app/xrapper/results/page.tsx`  
**Route:** `/validate/results` (legacy `/xrapper/results` redirects here)  
**Context:** `sessionStorage` — `xrapper_project_id`, `xrapper_project_name`, `xrapper_project_domain`, `xrapper_view_only`  
**APIs:** `ValidationApi.getLogs` / `getResults` / `requestAbort`; `beginValidateSyncRequest` / `abortInflightValidateSyncFetch`; `updateProjectStatus`  
**Entry:** Validate button or View (eye) from `/validate` dashboard; also after Deploy Process “Proceed to Validate”

> Primary live validation screen: poll logs, detect completion, load summary/errors, Abort / Rerun, mark project `validate_status = 100`.

---

## Branch tree

```
Validate Results `/validate/results`
├── 0. Read session context (project + view-only flag)
├── 1. Live mode — poll logs until complete
├── 2. View-only mode — load results without new run
├── 3. Fetch & display validation report
├── 4. Abort in-flight validation
├── 5. Rerun validation
├── 6. Back to Validate dashboard
└── 7. Sync project validate_status on success
```

---

## 0. Read session context

### Flow

```
UI: mount
  → read xrapper_project_id / name / domain from sessionStorage
  → if xrapper_view_only === "1":
       view-only → fetchResults(), show CTAs, do not start as “running”
     else:
       startPollingLogs() (expects validate-sync already started from dashboard, or idle until Rerun)
  → clear local logs/results display state on mount
```

### Test cases (how it must work)

- Project name must appear in the page title when session has `xrapper_project_name`.
- View from dashboard (completed) must set view-only and must **not** start a new validate-sync automatically.
- Validate from dashboard must clear view-only, start sync on dashboard, then this page polls logs for that run.
- Opening results with no session project context must still render; Rerun must no-op without `storedProjectId`.

---

## 1. Live mode — poll logs until complete

### Flow

```
UI: startPollingLogs
  → setInterval ~2s → ValidationApi.getLogs()
  → replace full log snapshot each poll; auto-scroll to bottom
  → isValidationComplete(logLines) heuristic (SUCCESS lines / substantial log patterns)
  → on complete:
       stop polling
       updateProjectStatus(validate_status: 100)
       delay → fetchResults()
Backend: validation worker writes log lines + final artifacts
DB/files: validation logs; project.validate_status
```

### Test cases (how it must work)

- While running, left panel must show growing logs and “Starting…” when empty.
- Right panel must show “Validation In-Progress…” until completion/abort.
- Polling must stop when completion is detected (no endless 2s loop after success).
- Mid-navigation onto an already-running run must still show the full log buffer (full snapshot each poll).
- Log fetch failure must stop polling and clear running UI (fail closed, not fake success).
- Completion detection must recognize success/completion log patterns used by the backend scripts.

---

## 2. View-only mode

### Flow

```
UI: xrapper_view_only=1
  → isProcessRunning false, validationCompleted true, showCTAs true
  → fetchResults() immediately (no live poll required)
```

### Test cases (how it must work)

- View-only must load the latest results for the session project/domain without starting validate-sync.
- Abort must not be shown as an active running control in view-only (process not running).
- Rerun remains available to start a new run from this page when allowed.

---

## 3. Fetch & display validation report

### Flow

```
UI: fetchResults
  → ValidationApi.getResults({ project_id, website_url? })
  → map summary: total/passed/failed pages; errors map by URL
  → show Detailed Validation Report + accordion/details
  → badge Validated if failed_pages === 0 else Issues Found
  → optional external links where UI provides them
  → sync validate_status=100 again after results load
```

### Test cases (how it must work)

- After a successful run, user must see page counts and per-URL error details when present.
- Zero failed pages → Validated; any failed pages → Issues Found.
- Results fetch failure must hide the success report and stop the in-progress spinner (no stuck “In-Progress”).
- Results should be scoped with project_id / website_url when session context exists.

---

## 4. Abort in-flight validation

### Flow

```
UI: Abort (only while isProcessRunning && !isAborted)
  → set aborted; stop polling; show CTAs
  → abortInflightValidateSyncFetch() (cancel browser fetch)
  → ValidationApi.requestAbort() (tell backend to stop active run)
DB/backend: run marked aborted/stopped; validate_status should not be forced to 100 by abort path
```

### Test cases (how it must work)

- Abort must stop log polling immediately and leave the UI out of “In-Progress.”
- Abort must cancel the in-tab validate-sync fetch and request backend abort.
- After abort, user must see an aborted state and be able to Rerun or go Back.
- Abort must not mark the project as Validated (`validate_status=100`).
- Backend abort API failure must still leave the UI aborted locally (best-effort); error may be logged.

---

## 5. Rerun validation

### Flow

```
UI: Rerun (when showCTAs or not running)
  → require storedProjectId
  → normalize website URL from domain/name
  → beginValidateSyncRequest({ project_id, website_url, headless: false })
  → reset UI state → startPollingLogs again
  → on conflict/null in-flight → show validationStartError
```

### Test cases (how it must work)

- Rerun without a stored project id must not start.
- Rerun must refuse if another validate-sync is already in flight (clear already-in-progress message).
- Successful Rerun must clear prior results, show In-Progress, and poll logs again.
- Failed Rerun (non-conflict) must surface the error and restore CTAs (not leave a permanent spinner with no Abort).

---

## 6. Back to Validate dashboard

### Flow

```
UI: Back → navigate('/validate')
```

### Test cases (how it must work)

- Back must return to the Validate dashboard.
- Leaving mid-run does not by itself guarantee backend abort (user should Abort if they need the server stop); refresh of dashboard should reflect eventual status.

---

## 7. Sync project `validate_status`

### Flow

```
On log-completion heuristic AND/OR after successful fetchResults:
  → updateProjectStatus(projectId, { validate_status: 100 })
DB: project.validate_status = 100 → dashboard shows Validated + View eye
```

### Test cases (how it must work)

- Successful completion must set validate_status to 100 so the dashboard badge becomes Validated.
- Failure to update status must not wipe the on-screen results report (log error; UI still shows results).
- Abort / failed runs must not falsely set validate_status to 100.
- Dual sync (on log complete + on results fetch) must be idempotent (setting 100 twice is OK).

---

## Cross-cutting

### Test cases (how it must work)

- Only one validate-sync per browser tab (shared flight lock with dashboard start).
- Auto-scroll must keep the latest logs visible during a live run.
- Session project keys must remain available for Rerun after completion.
- This screen is the source of truth for Abort / Rerun / live results; `/validate/process/:id` is a lighter alternate view.
