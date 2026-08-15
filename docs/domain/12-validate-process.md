# Screen: Validate Process (`/validate/process/:id`)

**Page:** `frontend/app/xrapper/process/[id]/page.tsx`  
**Route:** `/validate/process/:id` (legacy `/xrapper/process/:id` redirects here)  
**APIs:** `getProjectById` (`app/actions`); `ValidationApi.getLogs()`  
**Note:** Primary live validate UX is `/validate/results` (Screen 13). This process page is a thinner project-scoped logs/preview view.

---

## Branch tree

```
Validate Process `/validate/process/:projectId`
├── 0. Load project by id
├── 1. Fetch validation logs (once on load)
├── 2. Back to Validate dashboard
├── 3. Left panel — Analytics Test Logs
└── 4. Right panel — Preview / results placeholder
```

---

## 0. Load project by id

### Flow

```
UI: parse :id → projectId
  → getProjectById(projectId)
  → on success → fetchLogsAndResults()
  → on missing/error → error message
DB: project (read)
```

### Test cases (how it must work)

- Valid project id must show the project name in the page title (“Analytics Test: {name}”).
- Invalid/missing project must show a clear error (“Project not found” / “Failed to load”) — not a blank layout.
- Loading state must display until the project fetch finishes.

---

## 1. Fetch validation logs

### Flow

```
UI: fetchLogsAndResults
  → set isProcessRunning true
  → ValidationApi.getLogs()
  → set logs array
  → set isProcessRunning false
  → on failure → empty logs + stop running flag
Backend: return current/global validation log buffer as defined by validation API
DB/files: validation log store (read-only from this page)
```

### Test cases (how it must work)

- On successful project load, logs must be requested once and rendered in the left panel.
- Failed log fetch must not crash the page; logs panel may be empty with the process marked not running.
- This page does **not** call `beginValidateSyncRequest` — it does not start a new validation run by itself.
- Logs shown may be the latest global validation logs (API is not project-filtered on this call) — UI must not pretend they are guaranteed project-isolated if the API is global.

---

## 2. Back to Validate dashboard

### Flow

```
UI: Back → Link `/validate`
```

### Test cases (how it must work)

- Back must return to the Validate dashboard without starting or aborting a validation from this page.
- Navigation must work even when logs failed to load.

---

## 3. Left panel — Analytics Test Logs

### Flow

```
UI: scrollable monospace log list
  → while isProcessRunning && no logs → “Starting analytics test…”
  → when idle && no logs → empty state mentioning “Rerun”
```

### Test cases (how it must work)

- Each log line must render without breaking layout (pre-wrap / scroll).
- Empty + running must show a starting message.
- Empty + not running must show an empty-state hint (copy may mention Rerun even if no Rerun control is wired on this page — treat as display-only unless a Rerun button is added).

---

## 4. Right panel — Preview / results placeholder

### Flow

```
UI while isProcessRunning:
  → iframe preview of a fixed demo banking URL (sandbox attributes)
UI when not running:
  → if jobResults present → Analytics Validation Report card (pages, errors, platform)
  → else empty state (“Process not started…”)
```

### Test cases (how it must work)

- While the fetch marks process running, the preview iframe may load (demo URL is fixed in code — not necessarily the project’s domain).
- When `jobResults` is populated, the report must show pages tested, total errors, and per-URL error issues; zero errors → Validated badge, else Issues Found.
- As currently implemented, `jobResults` is initialized null and not set from `ValidationApi.getResults()` — so the detailed results card may not appear after a normal load. Testers should expect logs + empty/preview behavior unless results wiring is restored.
- Preview iframe must remain sandboxed (`allow-scripts allow-same-origin allow-popups allow-forms`) and must not break the page if the remote demo site is unreachable.

---

## Cross-cutting / product positioning

### Test cases (how it must work)

- Starting Validate from the dashboard should primarily land on `/validate/results` (Screen 13), not necessarily this process page.
- Deep-linking `/validate/process/{id}` must still load project + attempt logs for inspection.
- This screen is largely **read/display**; abort, re-run, and live poll of an in-flight validate-sync belong on `/validate/results`.
- Role gates are not specially enforced here beyond whatever protects `getProjectById` / validation APIs globally.
