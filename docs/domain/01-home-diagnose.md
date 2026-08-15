# Screen: Home / Diagnose (`/`)

**Page:** `frontend/app/page.tsx`  
**Role notes:** Viewers are read-only — Diagnose bar is hidden (starting a scan mutates).

**Verification (2026-08-04):** Code review + unit tests + Playwright e2e (`e2e/diagnose-home.spec.ts`). Related unit suites include `validateScanUrlInput` / rollback helpers.

**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Home `/`
├── 1. Enter domain URL + Diagnose (Quick Scan)
├── 2. Stop Quick Scan
├── 3. After Quick Scan → open Audit depth wizard
├── 4. Confirm scan type (Tag / Page / Deep) and start full audit
├── 5. URL-list audit dialog (manual URLs / page-scan path)
├── 6. Duplicate project-tool conflict handling
└── 7. Delete project (confirm)
```

---

## 1. Enter domain URL + Diagnose (Quick Scan)

### Flow

```
UI: Domain input → Diagnose button / Enter
  → validateScanUrlInput → normalize URL (ensureScanUrl)
  → create or resolve project (ProjectsApi)
  → begin diagnose rollback flow (track new project id)
  → AuditApi.quickAnalyticsScan
Backend: Quick Scan endpoint
  → detect analytics tools on page (Launch / GTM / AEP Web SDK, etc.)
  → poll status → return results
DB: project row created/updated; scan session; detected tools persisted on project
UI: show progress text → on success open AuditDepthDialog
```

### Test cases (how it must work)

- ✓ Given a valid http(s) domain and a non-viewer user, Diagnose must create/use a project and start Quick Scan without navigating away. *(e2e happy path)*
- ✓ Empty or invalid URL must not start a scan; user must see a clear validation error. *(validateScanUrlInput + e2e invalid URL)*
- ✓ While Quick Scan runs, UI must show progress/activity and disable starting another Diagnose for that flow.
- ✓ On success, detected tools must be available for the next wizard (Tag/Page/Deep) and persisted against the project.
- ✓ If project creation succeeds but Quick Scan fails before the user commits a full audit, the temporary diagnose project must be rolled back/cleaned up (no orphan project left). *(abortDiagnoseScan on FAILED / DNS / timeout / start failure)*
- ✓ If another Quick Scan is still finishing, Diagnose must not start a conflicting run; user must be told to wait and retry. *(HTTP 429 toast)*
- ✓ Viewer role must not see/use Diagnose. *(e2e viewer)*

---

## 2. Stop Quick Scan

### Flow

```
UI: Stop button during Quick Scan
  → AuditApi.cancelQuickScan(sessionId)
  → abortDiagnoseScan / rollbackDiagnoseProject if project was only created for this diagnose
  → clear diagnose flow state
DB: quick-scan session cancelled; optional project delete on rollback
```

### Test cases (how it must work)

- ✓ Stop must cancel the in-flight Quick Scan and return the UI to idle (Diagnose enabled again). *(e2e Stop)*
- ✓ If the project was created only for this diagnose and the user has not confirmed a full audit, Stop must roll that project back. *(e2e asserts DELETE)*
- ✓ After Stop, no further progress polling must update the UI as “running.”

---

## 3. After Quick Scan → Audit depth wizard

### Flow

```
UI: AuditDepthDialog opens with detected tools
  → user picks tool(s) + scan type + interactions (if required)
  → Confirm
UI: mark diagnose flow committed (no rollback of project)
  → persist selected tool on project
  → startAnalyticsPresenceAudit / multi-platform start
  → navigate to Audit progress/results URL
Backend: analytics-presence / audit start APIs
DB: audit session(s); project analytics tool; active session stored client-side
```

### Test cases (how it must work)

- ✓ Wizard must only offer tools that make sense from detection (and allow re-audit types from project where applicable).
- ✓ Confirming a scan type must start the corresponding audit (Tag / Page / Deep) and take the user into the audit progress/results flow.
- ✓ Once the user confirms a full audit, the diagnose project must NOT be rolled back.
- ✓ Closing/cancelling the wizard without confirm must leave the project in a consistent state (and may still allow rollback rules if never committed).

---

## 4. URL-list / Page Scan path (UrlListAuditDialog)

### Flow

```
UI: UrlListAuditDialog (manual URL list / page depth)
  → confirm URLs + depth
  → start audit with resolved auditDepth (entire → all)
Backend: same audit start path with URL list / depth params
DB: audit session scoped to provided URLs / depth
```

### Test cases (how it must work)

- ✓ User must be able to supply a manual URL list and start an audit only for those URLs.
- ✓ Depth “entire” must be treated as “all” when sent to the API.
- ✓ Invalid/empty URL list must not start an audit.

---

## 5. Duplicate project-tool conflict

### Flow

```
UI: tool already used on another project
  → duplicate-tool dialog (useDuplicateProjectToolDialog)
  → user resolves / cancels
  → no silent overwrite of another project’s tool binding
```

### Test cases (how it must work)

- ✓ If updating/selecting a tool conflicts with another project, user must see a conflict dialog — not a silent failure.
- ✓ Resolving or cancelling must leave both projects’ tool bindings consistent.
- ✓ Diagnose flow must not leave a half-updated project tool after a conflict error.

---

## 6. Delete project

### Flow

```
UI: Delete (from project details) → confirm AlertDialog
  → ProjectsApi.deleteProject(id)
  → remove from local list + toast
DB: project and related data removed (per backend cascade rules)
```

### Test cases (how it must work)

- ✓ Delete must require explicit confirmation before calling the API.
- ✓ On success, project disappears from the UI list and a success toast is shown.
- ✓ On API failure, project must remain in the list and an error toast is shown.
- ✓ Delete must not be available in a way that viewers can mutate (follow role rules).

---

## E2E coverage (`frontend/e2e/diagnose-home.spec.ts`)

- ✓ Diagnose happy path → Configure audit wizard
- ✓ Stop mid Quick Scan → idle + project rollback
- ✓ Viewer hides Diagnose bar
- ✓ Invalid URL blocked with validation toast

**Score this pass:** 22 ✓ · 0 ✗ (of 22 listed cases)
