# Screen: Schedule (`/schedule`)

**Page:** `frontend/app/schedule/page.tsx`  
**Helpers:** `lib/schedule-diagnose.ts`, `SmartScanStep`, `ScanTypePicker`, `ManualUrlEntryPanel`  
**Backend runtime:** schedule rows in DB; due runs claimed by Celery Beat `audit.sweep_due_schedules` → worker starts analytics-presence audits (`core/audit/scheduler.py`)  
**Role notes:** Viewers are read-only — no create form / Stop. View result remains available when a session exists.

**Verification (2026-08-05):** Code-path review of `page.tsx` + `schedule-diagnose.ts` + `core/audit/scheduler.py` + list reconcile in `base_controller` (no dedicated schedule e2e yet). Gaps fixed: Diagnose URL validation (`validateScanUrlInput`); atomic schedule claim (CAS on `next_run_at`).  
**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Schedule `/schedule`
├── 0. Load schedules + projects list
├── 1. Toggle New schedule form
├── 2. Diagnose / Re-scan URL (Quick Scan → project + tools)
├── 3. Configure schedule
│   ├── Pick platform (audit type)
│   ├── Pick scan type (Tag / Page / Deep)
│   ├── Page Scan: single URL vs manual URL list (max 5)
│   ├── Interaction scope (when required)
│   └── Once (run_at) vs interval_days
├── 4. Create schedule
├── 5. Table: View result
├── 6. Table: Stop (deactivate)
└── 7. Background: Beat sweeps due schedules → audit runs
```

---

## 0. Load schedules + projects

### Flow

```
UI: mount
  → AuditApiService.getAllAuditSchedules(include inactive as requested, page…)
  → ProjectsApi.getProjects()
  → if any schedule last_status in running/triggered/manual_triggered → poll reload ~15s
DB: audit_schedule rows; project rows for name/tool lookup
```

### Test cases (how it must work)

- ✓ Schedule table must load existing schedules (active and historical as API returns). *(code — `getAllAuditSchedules(true, …, "all")`)*
- ✓ Load failure must show an error toast and not crash the page. *(code)*
- ✓ While any schedule shows a running/triggered status, the list must auto-refresh periodically until idle. *(code — 15s interval)*
- ✓ Project names/tools used in the create flow must come from the loaded project list / diagnose project. *(code)*

---

## 1. Toggle New schedule form

### Flow

```
UI: New schedule / cancel
  → showCreate true/false
  → reset form on close
Viewers: create controls hidden
```

### Test cases (how it must work)

- ✓ Non-viewer users must open/close the create form without creating a schedule until Submit. *(code)*
- ✓ Closing/resetting must clear URL, diagnose state, scan options, and schedule timing fields. *(code — `resetCreateForm`)*
- ✓ Viewer must not see the create form. *(code — `!isViewerUser`)*

---

## 2. Diagnose / Re-scan URL

### Flow

```
UI: enter URL → Diagnose (or Re-scan)
  → normalize URL (ensureScanUrl / https scheme)
  → createOrReuseScheduleProject (new project or reuse existing for URL)
  → SmartScanStep Quick Scan (detect Launch / GTM / AEP, …)
  → persistScheduleDiagnoseResults on project
  → diagnoseStatus: preparing → scanning → ready | no_tools | failed
  → Stop/cancel smart scan returns diagnose to idle
DB: project created/reused; detected tools / analytics_tool updated
```

### Test cases (how it must work)

- ✓ Empty/invalid URL must not start Diagnose; user sees a clear URL required error. *(code — `validateScanUrlInput`)*
- ✓ Diagnose on a new site must create (or prepare) a project and run Quick Scan. *(code)*
- ✓ Diagnose on an existing Audit site must reuse that project and its known platforms when available. *(code — `projectHasKnownTools` short-circuit)*
- ✓ Re-scan must force a fresh Quick Scan even if tools were already known. *(code — `forceRescan=true`)*
- ✓ Changing the URL after a completed Diagnose must reset diagnose state (cannot create on stale tools for a different URL). *(code — `handleUrlChange`)*
- ✓ Successful Diagnose with tools → status `ready` and platform options appear. *(code — select, not radios)*
- ✓ Diagnose with no tools detected → `no_tools`; user must not create a schedule until tools exist / re-scan succeeds. *(code — Create disabled)*
- ✓ Diagnose failure → `failed` with error; Create must remain blocked. *(code)*
- ✓ User can stop/cancel an in-flight smart scan and return to idle without a half-ready schedule. *(code — `onCancelled` → idle)*

---

## 3. Configure schedule (after Diagnose ready)

### Flow

```
UI (only when diagnoseStatus === ready + project):
  → select platform (audit_type) from detected/known tools
  → ScanTypePicker: Tag | Page | Deep
  → Page Scan mode: single | manual_entry (≤ 5 URLs, same-domain rules)
  → interaction picker when Page Scan requires explicit scope
     (Tag: no scope; Deep/auto: all active interaction keys loaded)
  → schedule_type: once (run_at required) | interval_days (≥ 1)
```

### Test cases (how it must work)

- ✓ Platform selection is required before Create. *(code — ready + `auditType` check; Create disabled until ready)*
- ✓ Tag / Page / Deep must map to the correct `scan_type` and `audit_depth` sent to the API. *(code — `auditDepthForScanType`)*
- ✓ Page Scan manual entry must reject empty/invalid lists and enforce max URL count (5) and domain policy. *(code — `normalizeManualUrlList`, `allowAnyDomain=false`)*
- ✓ Page Scan that requires interactions must block Create until at least one interaction is selected. *(code)*
- ✓ One-time schedule must require a future date/time (past datetime rejected). *(code — `min` + `isPastDateTimeInput`)*
- ✓ Interval schedule must require `interval_days >= 1`. *(code)*
- ✓ Switching scan type must reset/adjust interaction defaults appropriately (auto-select all vs manual picker). *(code — `applyScanTypeChange`)*

---

## 4. Create schedule

### Flow

```
UI: Create schedule
  → validate diagnose ready + tool + scan options + timing
  → AuditApiService.createAuditSchedule({
       project_id, target_url, target_urls,
       audit_type, audit_depth, scan_type,
       interaction_scope?, schedule_type,
       run_at?, interval_days?
     })
Backend: persist audit_schedule; compute next_run_at
DB: audit_schedule row (active); links to project
UI: success toast → close form → reload table
```

### Test cases (how it must work)

- ✓ Create without Diagnose ready must be blocked with “Diagnose required.” *(code)*
- ✓ Create without platform must be blocked. *(code — “Tool required”)*
- ✓ Successful Create must insert an active schedule visible in the table with correct type/URL/tool/next run. *(code — API create + `loadData`)*
- ✓ `manual_entry` depth must be sent as backend `single` when an explicit URL list is provided (same as audit wizard). *(code)*
- ✓ Failed Create must keep the form open with an error and must not show a fake schedule row. *(code — form stays open; toast only)*
- ✓ After success, form resets and list refreshes; message should indicate results will also appear on Audit when the run completes. *(code)*

---

## 5. View result

### Flow

```
UI: View (eye) on a schedule row
  → if last_audit_session_id present:
       navigate to Audit Results URL (skipLoading)
     else toast “No result yet”
```

### Test cases (how it must work)

- ✓ Schedules that have produced a session must open the matching Audit Results page for that project/session/tool. *(code — `buildAuditResultsPageUrl`)*
- ✓ Schedules that have never run must not navigate; user sees “No result yet.” *(code — Result button disabled + tooltip; toast if handler invoked)*
- ✓ Viewers may view results when a session exists. *(code — Result not role-gated)*

---

## 6. Stop (deactivate) schedule

### Flow

```
UI: Stop on active schedule (non-viewer)
  → AuditApiService.updateAuditSchedule(id, { is_active: false })
  → reload list
DB: schedule.is_active = false (no further Beat claims)
```

### Test cases (how it must work)

- ✓ Stop must deactivate the schedule so it is no longer due for future automatic runs. *(code — `is_active: false`; due query filters active)*
- ✓ Stopped schedules must not keep showing as active actionable Stop targets. *(code — Stop only when `is_active`)*
- ✓ Failed Stop must leave the schedule active and show an error. *(code — no optimistic deactivate)*
- ✓ Viewer must not see/use Stop. *(code)*

---

## 7. Background execution (Beat → audit)

### Flow

```
Celery Beat (enabled): audit.sweep_due_schedules on interval
  → list/claim due audit_schedule rows
  → enqueue/start analytics-presence audit (Tag/Page/Deep per schedule fields)
  → update schedule last_status / last_audit_session_id / next_run_at
Worker: runs same audit pipeline as manual Audit screen
DB: audit_schedule + new analytics_presence_audit (+ scenarios)
UI: table polls while running; View result opens finished session; Audit dashboard also shows the run
```

### Test cases (how it must work)

- ✓ When Beat/worker are enabled, a due one-time schedule must run once and record a last session/status. *(code — claim deactivates `once`; sets `last_audit_session_id`)*
- ✓ An interval schedule must run when due and compute a future `next_run_at` after a successful claim/run cycle. *(code — `_compute_next_run_at`)*
- ✓ A stopped (`is_active=false`) schedule must not be claimed for new runs. *(code — `list_due_audit_schedules`)*
- ✓ Concurrent sweep must not double-claim the same due schedule (claim/lock semantics). *(code — CAS update on `next_run_at` + `is_active`; loser counted as `skipped_claimed`)*
- ✓ If scheduling/Beat is disabled in env, due schedules must not silently pretend to run; ops/config must control enablement. *(code — `AUDIT_SCHEDULE_BEAT_ENABLED` → `schedule_beat_disabled`)*
- ✓ Failed scheduled run must surface a failed/non-running last status rather than leaving the UI stuck on “running” forever. *(code — `trigger_failed` on claim error; list API `_reconcile_schedule_statuses` maps audit outcome)*
- ✓ Completed scheduled audits must be viewable from Schedule (View result) and appear on the Audit dashboard for that project. *(code — session link + project-scoped audits)*
