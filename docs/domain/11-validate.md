# Screen: Validate Dashboard (`/validate`)

**Page:** `frontend/app/xrapper/page.tsx` (route alias; legacy `/xrapper` redirects here)  
**Data:** `getProjectsPage` (stages Validate + Complete), `getXrapperValidatedProjectsCount`  
**Validation:** `beginValidateSyncRequest` → `POST /api/validation/validate-sync` or `/api/validation/validate-gtm`  
**Also:** `ValidationApi.getResults` / `getLogs` / `downloadFile` / `clearLogs`; connection test via `useValidationApi`  
**Role notes:** Viewers cannot start Validate; View (eye) remains for completed (`validateStatus === 100`).

> Lists projects ready for post-deploy validation. Starting Validate kicks off a sync validation run and navigates to `/validate/results` for live logs.

---

## Branch tree

```
Validate `/validate`
├── 0. Load projects + counts + service health
├── 1. Stat cards (Validated / Yet to Validate / Action Needed)
├── 2. Search / filter / sort / pagination
├── 3. Refresh validation artifacts (results/logs)
├── 4. Download Summary / Error Log
├── 5. Clear logs (when shown)
├── 6. View completed validation result
├── 7. Start Validate → results page
└── 8. Service unavailable / conflict errors
```

---

## 0. Load projects + counts + service health

### Flow

```
UI: mount
  → getProjectsPage({ includeStages: "Validate,Complete", filters, page, sort })
  → getXrapperValidatedProjectsCount()
  → optional validation service connection probe
  → BroadcastChannel PROJECT_STATUS_UPDATED → refresh lists/counts
DB: projects in Validate/Complete stages; validate_status field
```

### Test cases (how it must work)

- Dashboard must only list projects in Validate or Complete stages (not arbitrary Design-only projects).
- Counts for validated / initiated must load without blocking the table forever on failure (degrade with zeros/error as implemented).
- When another tab updates project status, this list should refresh.
- If the Python validation service is unreachable, UI must warn and disable starting Validate.

---

## 1. Stat cards

### Flow

```
UI: Projects Validated | Yet to Validate | Action Needed
  → click toggles status/stage filters
  → Validated ↔ validateStatus === 100
  → Yet to Validate ↔ not 100
  → Action Needed ↔ stage Validate + In Progress
```

### Test cases (how it must work)

- Clicking a stat card must filter the table to that cohort (toggle off when clicked again as implemented).
- Card numbers must match the filtered universe of Validate/Complete projects used for stats.
- Cards are filters only — they must not start validation.

---

## 2. Search / filter / sort / pagination

### Flow

```
UI: search box; filters industry / platform / tool / stage / status; sort; page size
  → debounced reload getProjectsPage
  → client filter status Validated vs In Progress from validateStatus
```

### Test cases (how it must work)

- Search and filters must narrow the project list without starting a run.
- Pagination must request the correct page and show total counts.
- Clearing filters must restore the default Validate/Complete list.
- Sort order changes must reload consistently.

---

## 3. Refresh validation artifacts

### Flow

```
UI: Refresh (when a validation response context exists)
  → ValidationApi.getResults()
  → ValidationApi.getLogs()
```

### Test cases (how it must work)

- Refresh must update in-dashboard results/logs panels when present.
- Refresh failure must not crash the dashboard; prior data may remain with console/error handling.

---

## 4. Download Summary / Error Log

### Flow

```
UI: Download Summary → ValidationApi.downloadFile('summary_report.json')
UI: Download Error Log → downloadFile('final_Error_log1.json')
  → browser save as summary_report.json / error_log.json
Backend: serve last global validation artifacts (as API defines)
```

### Test cases (how it must work)

- Allowed users must download the summary and error artifacts when files exist.
- Missing file / API error must show failure without navigating away.
- Download must not mutate project validate_status.

---

## 5. Clear logs

### Flow

```
UI: Clear logs control (when logs UI shown)
  → ValidationApi.clearLogs()
```

### Test cases (how it must work)

- Clear must remove displayed validation logs after a successful API call.
- Failed clear must leave logs visible and report an error.

---

## 6. View completed validation result

### Flow

```
UI: Eye on row where validateStatus === 100
  → sessionStorage: xrapper_project_id/name/domain, xrapper_view_only=1
  → navigate /validate/results
```

### Test cases (how it must work)

- View must open results in view-only mode (no new validate-sync start).
- Rows not yet validated (status ≠ 100) must not show a working View result action (show `--`).
- Viewers may use View when a completed result exists.

---

## 7. Start Validate

### Flow

```
UI: Validate button (hidden for viewers)
  → stash project id/name/domain in sessionStorage
  → clear xrapper_view_only
  → normalize website URL (https + www heuristics)
  → validation_type from analytics tool (adobe vs gtm, …)
  → beginValidateSyncRequest({ project_id, website_url, headless: false, validation_type })
       GTM → POST /api/validation/validate-gtm
       else → POST /api/validation/validate-sync
  → navigate /validate/results
Backend: run sync validation against site/tags; write results/logs; update project validate_status toward 100 on success
DB: validation run artifacts; project.validate_status
```

### Test cases (how it must work)

- Non-viewer clicking Validate must start at most one in-flight validate-sync per browser tab.
- If a validation is already running, Validate must refuse with a clear “already in progress” message (no second concurrent sync).
- Payload must include the correct project id and normalized website URL.
- GTM projects must hit the GTM validation endpoint; Adobe/other mapped types must hit validate-sync.
- On accepted start, user must land on `/validate/results` for live progress/logs.
- Viewers must not see/use Validate.
- Validate must be disabled when the validation service is known disconnected.
- Failed start (non-conflict) must surface an error on the dashboard (and/or results) without pretending success.

---

## 8. Service unavailable / conflict errors

### Flow

```
UI: pythonServiceConnected === false → warning card + Retry Connection + Open API Docs
UI: validationError card → Dismiss → clear error and go to /validate/results
```

### Test cases (how it must work)

- Unavailable service warning must appear when connection test fails.
- Retry Connection must re-probe and re-enable Validate when the service recovers.
- Conflict/already-in-progress errors must be human-readable and must not spawn a second run.
- Dismiss on error must clear the banner and can route to the results/log page for inspection.

---

## Cross-cutting

### Test cases (how it must work)

- This screen is the launcher/dashboard; detailed live abort/re-run behavior lives on `/validate/results` (Screen 13) and process on `/validate/process/:id` (Screen 12).
- `validateStatus === 100` means Validated; anything else treated as In Progress for badges/filters.
- Session keys (`xrapper_project_*`) must be set before navigating so the results page knows which project context to show.
