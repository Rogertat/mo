# Screen: Audit Environments (`/audit/environments`)

**Page:** `frontend/app/audit/environments/page.tsx`  
**Entry:** `/audit/environments?projectId={id}` (project-scoped; missing/invalid id → error/empty with Back to Audit)  
**Dialogs:** `AuditDepthDialog`, `EditProjectUrlsDialog`, cancel-diagnosis confirm, duplicate-tool conflict  
**Role notes:** Viewers are read-only — no Edit URLs / Audit / Re-Audit. Report download follows `canDownloadAuditReport`.

> Per-project environment table: Production / Development / QA URLs, status, health, audit actions, and report download. Starting an audit reuses the same wizard + run APIs as `/audit`.

**Verification (2026-08-05):** Code-path review of `page.tsx` + `EditProjectUrlsDialog` + `ProjectsApi.updateProject` + `update_project_fields` (no dedicated e2e yet). Gaps below fixed in app code.  
**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Audit Environments `/audit/environments?projectId=`
├── 0. Load project + build environment rows
├── 1. Back to Audit Dashboard
├── 2. Edit URLs (prod / dev / QA)
├── 3. Sort by health score
├── 4. Audit / Re-Audit (per environment) → depth wizard → start run
├── 5. Cancel in-progress diagnosis
├── 6. Download report (CSV / Excel / PDF)
└── 7. Duplicate project-tool conflict (on start)
```

---

## 0. Load project + build environment rows

### Flow

```
UI: read projectId from query
  → ProjectsApi.getProjectById(projectId)
  → build rows:
       Production  ← project_domain_url
       Development ← project_dev_url
       QA          ← project_qa_url
  → for each env with a URL (and always attempt enrichment for prod):
       AuditApiService.getProjectAudits(projectId)
       → enrich status + health from latest audits
DB: project (domain/dev/qa URLs, analytics tool, platform); analytics_presence_audit history
```

### Test cases (how it must work)

- ✓ Opening with a valid `projectId` must show the project name and three environment rows (Production, Development, QA). *(code)*
- ✓ Missing/invalid `projectId` must not hang; user must get a clear empty/error state and a path Back to Audit. *(code)*
- ✓ Production URL comes from `project_domain_url`; Dev from `project_dev_url`; QA from `project_qa_url`. *(code)*
- ✓ Dev/QA with no configured URL must still appear, typically as “Yet to start”, and must not pretend an audit exists. *(code)*
- ✓ When audits exist, each row’s status and health score must reflect the latest project audit enrichment (running / completed / cancelled / yet to start, etc.). *(code — enrichment is project-level latest, shared across env rows that have a URL)*
- ✓ Reload after URL edits must refresh both URLs and status. *(code — `onSuccess` → `loadProject`)*

---

## 1. Back to Audit Dashboard

### Flow

```
UI: Back / return control → navigate('/audit')
```

### Test cases (how it must work)

- ✓ Back must return to the Audit dashboard without starting or cancelling any audit. *(code)*
- ✓ Unsaved Edit URLs dialog state must not be written if the user navigates away without saving (dialog cancel semantics). *(code)*

---

## 2. Edit URLs

### Flow

```
UI: Edit URLs (hidden for viewers)
  → EditProjectUrlsDialog
  → edit production / dev / QA URL fields
  → ProjectsApi.updateProject(projectId, { … urls … })
  → onSuccess → reload project + environment rows
DB: project.project_domain_url / project_dev_url / project_qa_url updated
```

### Test cases (how it must work)

- ✓ Non-viewer users must be able to open Edit URLs and change Production, Development, and QA URLs. *(code)*
- ✓ Viewer must not see/use Edit URLs. *(code)*
- ✓ Saving valid URLs must persist to the project and refresh the environment table. *(code)*
- ✓ Clearing Dev/QA URLs must remove them from the project (or set empty) and show those rows as not configured / yet to start. *(code — dialog sends `""`; API includes empty strings; backend `normalize_project_url` → null)*
- ✓ Invalid URL input must be rejected or surfaced as an error without corrupting other URL fields. *(code — client `isValidHttpUrl` + field errors)*
- ✓ Failed update must keep prior URLs on screen and show an error. *(code)*

---

## 3. Sort by health score

### Flow

```
UI: Health / Overall Score column header
  → cycle sort none → desc → asc → none (client-side on loaded rows)
```

### Test cases (how it must work)

- ✓ Clicking the health sort control must reorder environment rows by health score (desc → asc → clear/none as implemented). *(code)*
- ✓ Rows without a score must sort in a stable, predictable way (not scatter randomly on each click). *(code — unscored rows sort to end)*
- ✓ Sorting must not trigger a new audit or change URLs. *(code)*

---

## 4. Audit / Re-Audit (per environment)

### Flow

```
UI: Audit or Re-Audit on a row (disabled for viewer / no-analytics / missing URL as applicable)
  → resolve re-audit allowed tools from project
  → open AuditDepthDialog (may seed manual URLs / depth from prior run)
  → on confirm:
       persist selected tool on project
       → AuditApiService.runAnalyticsPresenceAudit({ url: env.url, … scan payload })
       → saveActiveAuditSession
       → navigate to `/audit` progress/results URL for the new session
Backend: same analytics-presence run path as main Audit screen
DB: new analytics_presence_audit session; project tool update
```

### Test cases (how it must work)

- ✓ Audit/Re-Audit must only run against that environment’s URL (Production vs Dev vs QA). *(code — `selectedEnvironment.url` / wizard URLs)*
- ✓ Production without a URL must not start an audit; Dev/QA without a URL may open the wizard in manual-entry mode so the user can supply URLs. *(code — intentional; Audit button disabled only for prod missing URL / no-analytics / in-progress)*
- ✓ “No analytics implemented / not detected” projects must block or clearly disable audit start as designed. *(code)*
- ✓ Viewer must not start audits from this screen. *(code)*
- ✓ Confirming the wizard must start the run and take the user into the main Audit progress/results flow with a real session id. *(code)*
- ✓ Re-Audit must preselect allowed tools/types from the project’s prior configuration when available. *(code — `resolveReAuditDialogTypesFromProject`)*
- ✓ Failed start must keep the user on Environments (or return with an error) and must not show a fake running status. *(code — alert + stay; dialog already closed)*
- ✓ Duplicate tool conflict on persist must show the conflict dialog and must not silently overwrite another project’s tool. *(code — `useDuplicateProjectToolDialog`)*

---

## 5. Cancel in-progress diagnosis

### Flow

```
UI: Cancel on a running environment row → confirm AlertDialog
  → AuditApiService.getProjectAudits(projectId)
  → cancelAudit for each RUNNING session id
  → refresh environment status
DB: audit session(s) marked cancelled / stopped
```

### Test cases (how it must work)

- ✓ Cancel must require confirmation before calling the API. *(code — AlertDialog)*
- ✓ Confirm must cancel all running sessions for the project diagnosis tied to that action and refresh status away from “running.” *(code)*
- ✓ If there is nothing running, user must see a clear “cannot cancel” / nothing-to-cancel outcome. *(code — toast)*
- ✓ Failed cancel must leave running status intact and show an error. *(code — inspects `allSettled`; all-fail returns without success toast)*
- ✓ Cancel in progress must disable repeat clicks (no double-cancel storm). *(code — `cancellingDiagnosis`)*

---

## 6. Download report (CSV / Excel / PDF)

### Flow

```
UI: Download dropdown on a row (role-gated)
  → getProjectAudits → pick latest audit
  → getAuditScenarios(auditId)
  → transform + generate CSV | XLSX | PDF → browser download
DB/API: read-only audit + scenarios (no mutation)
```

### Test cases (how it must work)

- ✓ Users allowed to download must get CSV, Excel, and PDF options. *(code)*
- ✓ Users not allowed to download must not get a working download action. *(code — `canDownloadAuditReport`)*
- ✓ Download with no audit data must be disabled or show a clear “no audit data” message — not an empty fake file presented as success. *(code — disabled when Yet to start; alert if no audits)*
- ✓ Successful download must produce a file named consistently for the project/environment/format. *(code — `generateFilename`)*
- ✓ Failed scenario fetch must show a failure message and must not crash the page. *(code — alert)*
- ✓ Download must not change audit status or start a new run. *(code — read-only)*

---

## 7. Cross-cutting / navigation notes

### Test cases (how it must work)

- ✓ This screen is project-scoped; switching projects requires a different `projectId` (reload with new query). *(code)*
- ✓ After starting an audit, the user continues on `/audit` Progress/Results — environment page is the launcher, not the live progress host. *(code)*
- ✓ Role gates (viewer vs auditor/admin) must be consistent with the main Audit screen for mutate vs download actions. *(code)*

---

## Verification summary

| Section | Pass | Fail / gap |
|---------|------|------------|
| 0 Load | 6 | 0 |
| 1 Back | 2 | 0 |
| 2 Edit URLs | 6 | 0 |
| 3 Sort | 3 | 0 |
| 4 Audit / Re-Audit | 8 | 0 |
| 5 Cancel | 5 | 0 |
| 6 Download | 6 | 0 |
| 7 Cross-cutting | 3 | 0 |
| **Total** | **39** | **0** |

### Gaps fixed (2026-08-05)

1. **Clear Dev/QA URLs** — dialog always sends all three fields; empty strings persist; backend `update_project_fields` uses exclude_unset so explicit empty/null clears URLs.
2. **Invalid URL validation** — client rejects non-http(s) / unparseable URLs with per-field errors before save.
3. **Failed cancel feedback** — cancel inspects `allSettled` results; all-fail keeps running status and shows an error toast.
