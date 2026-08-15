# Screen: Approvals (`/approvals`)

**Page:** `frontend/app/approvals/page.tsx`  
**APIs:** `listDeployRequests`, `approveDeployRequest`, `rejectDeployRequest`, `cancelDeployRequest`, `recheckDeployRequest`, `listDeployRequestRechecks` (`approvals-api`)  
**Run:** `runApprovedDeployRequest` (`lib/approvals-run.ts`) → heal/rollback via `audit-auto-heal-service`  
**Gate:** `isApprovalEnabled` / `loadApprovalMode` — when approvals are off, heal/rollback may run immediately elsewhere; this queue UI is for the gated path  
**Roles:** Viewers do not load/act on the queue; admins Approve & Run / Reject; editors see their requests, Cancel, Request rollback, Re-check (as rules allow)  
**Progress:** `GtmDeployProgressDialog` (also used for Launch/AEP labels) after heal run starts  
**Helpers:** `approvals-status.ts` (`matchesDeployRequestFilter`, `canRequestRollback`, `isStrandedApproval`, …), `approvals-nav.ts`

> Queue of Auto Heal / Rollback **deploy requests** filed from Audit Results. Admins review, approve, and execute; editors track outcomes and can cancel/re-request/rollback per status helpers.

**Verification (2026-08-05):** Code-path review of `page.tsx` + `approvals-run` / `approvals-status` / `approval-mode` / `approvals-api` (+ existing Jest/e2e coverage). No live browser pass in this check.  
**Legend:** ✓ pass · ✗ fail / gap

---

## Branch tree

```
Approvals `/approvals`
├── 0. Gate + role bootstrap
├── 1. Load / poll deploy requests
├── 2. Filter by status
├── 3. Approve & Run (admin)
├── 4. Reject with reason (admin)
├── 5. Cancel request (requester / allowed roles)
├── 6. Re-check heal (post-completed heal)
├── 7. Request rollback (from completed heal)
└── 8. Progress dialog while heal runs
```

---

## 0. Gate + role bootstrap

### Flow

```
UI: loadApprovalMode() → approvalGateOn
  → viewers: no list load / no actions
  → if approval mode off: informational copy that heals run immediately (no queue)
  → else: full queue UX
```

### Test cases (how it must work)

- ✓ Viewers must not manage deploy requests on this page. *(code: early return + `refresh` skips `listDeployRequests`; Jest)*
- ✓ When approval mode is disabled, the page must explain that heal/rollback is not queued here (no false empty-queue confusion without context). *(code: “Approvals disabled” + `APPROVAL_ENABLED` copy)*
- ✓ When approval mode is enabled, admins and editors see role-appropriate copy and actions. *(code: title “Approvals” vs “My Requests”; admin Approve & Run / Reject; editor Cancel / rollback)*
- ✓ Approvals / My Requests nav must appear only when the gate is on and role is admin or editor (not viewers). *(code: `shouldShowApprovalsNav`)*

---

## 1. Load / poll deploy requests

### Flow

```
UI: listDeployRequests()
  → refresh on mount + every ~30s while tab visible (useVisibleInterval)
  → for approved+completed heals → listDeployRequestRechecks(id)
DB: deploy_request rows (+ recheck history); payload holds heal/rollback inputs
```

### Test cases (how it must work)

- ✓ Non-viewer users must see their visible requests (admin: queue; editor: own requests as API returns). *(code: list call; backend scopes non-approvers to own rows)*
- ✓ Load failure must show an error, not a silent empty success. *(code: `setError` in `refresh` catch)*
- ✓ List must auto-refresh while the tab is visible so pending → running → completed transitions appear. *(code: `useVisibleInterval(refresh, 30_000)`)*
- ✓ Recheck history for completed approved heals must load when available. *(code: effect on approved+heal+completed → `listDeployRequestRechecks`)*
- ✓ Manual Refresh button must re-fetch the list without mutating request status. *(code: outline Refresh → `refresh()`)*

---

## 2. Filter by status

### Flow

```
UI: Select filter
  → all | pending | awaiting_run | completed | failed | rejected | cancelled
  → matchesDeployRequestFilter(request, filter)
```

### Test cases (how it must work)

- ✓ Each filter must show only matching request states. *(code + `approvals-status` Jest)*
- ✓ Empty filter result must show a clear empty message (distinct from “you have no requests yet”). *(code: “No requests match this filter.” vs admin/editor empty-queue copy)*
- ✓ Filtering must not call approve/reject. *(code: client-side `visible` filter only)*

---

## 3. Approve & Run (admin)

### Flow

```
UI: Approve & Run on pending request
  → if pending: POST /deploy-requests/{id}/approve
  → runApprovedDeployRequest(approved)
       heal → runAuditAutoHealDeploy(…, deployRequestId)
       rollback → platform rollback APIs with implementation_id from payload
  → heal: open progress dialog with implementationId
  → refresh list
UI: Run on stranded / awaiting_run (approved, no run yet) → executeRun only (no re-approve)
Backend: mark approved; consume request exactly once on trigger; execute heal/rollback
DB: deploy_request status/run_status; implementation job; heal records
```

### Test cases (how it must work)

- ✓ Admin Approve & Run on a pending heal must approve then start the same heal pipeline the payload describes (categories, rows, audit ids, publish env, etc.). *(code: `approveDeployRequest` then `runApprovedDeployRequest` payload replay; Jest)*
- ✓ Credentials must come from saved project Configuration (not re-typed on this page); disconnected projects must block Approve & Run with clear connect guidance. *(code: no cred form; `project_connected` disables button + amber note)*
- ✓ Runtime credential/session failures (e.g. API 428) must surface as an error banner (not a silent success). *(code: `executeRun` / `handleApproveAndRun` catch → `setError`)*
- ✓ Non-runnable legacy requests must fail with a message to resubmit (no silent no-op). *(code: badge “legacy — cannot run”; no Approve & Run; `runApprovedDeployRequest` throws resubmit message)*
- ✓ Successful heal run must open a progress dialog and refresh status to running/completed as the job advances. *(code: `setProgressOpen` + `trackActiveDeployment` + `refresh`)*
- ✓ Successful rollback run must complete and notice success (with warnings if returned). *(code: notice + optional warning suffix; no progress dialog for rollback)*
- ✓ Failed Approve & Run must show an error and refresh so the request is not left looking falsely completed. *(code: catch sets error; `executeRun`/`handleApproveAndRun` refresh)*
- ✓ Double-click / concurrent Approve & Run on the same busy id must be blocked (`busyId`). *(code: `if (busyId != null) return`; button `disabled={busy}`)*
- ✓ Editors must not get Approve & Run controls. *(code: `isAdmin && …`; Jest)*
- ✓ Stranded approvals (`isStrandedApproval`) must expose admin **Run** (execute without re-approve) when runnable and connected. *(code: stranded branch → `executeRun`)*

---

## 4. Reject with reason (admin)

### Flow

```
UI: Reject → dialog requiring reason
  → POST /deploy-requests/{id}/reject { reason }
  → requester sees reason next to rejected status
DB: deploy_request status=rejected + reason
```

### Test cases (how it must work)

- ✓ Reject without a reason must be blocked. *(code: Confirm disabled when `!rejectReason.trim()`; `handleReject` early return)*
- ✓ Successful reject must close the dialog, refresh the list, and show rejected status with the reason visible to the requester. *(code: clear target; refresh; `describeDeployRequest` → `review_comment` under failure tone)*
- ✓ Failed reject must keep the dialog usable with an error. *(code: `setRejectError` inside dialog; 409 closes + refreshes as already decided)*
- ✓ Reject must not start a heal/rollback implementation. *(code: only `rejectDeployRequest`)*

---

## 5. Cancel request

### Flow

```
UI: Cancel on pending request (editor / non-admin requester)
  → POST /deploy-requests/{id}/cancel
DB: status=cancelled
```

### Test cases (how it must work)

- ✓ Requester (editor) must be able to cancel a still-pending request that has not been run. *(code: `!isAdmin && status === "pending"` → `cancelDeployRequest`)*
- ✓ Cancel must not be available after the request was already approved/executed (or non-pending). *(code: Cancel only for pending; approved/completed show no Cancel)*
- ✓ Failed cancel must leave prior status and show an error. *(code: catch `setError` without optimistic status flip)*
- ✓ Admins must not see Cancel on this page (they Reject instead); SoD stays editor-cancel / admin-reject. *(code: Cancel gated on `!isAdmin`)*

---

## 6. Re-check heal

### Flow

```
UI: Re-check heal on eligible completed approved heal
  → POST /deploy-requests/{id}/recheck
  → listDeployRequestRechecks → show latest method + summary
Backend: presence_scan / interaction_proof (or configured method)
DB: deploy_request_recheck rows
```

### Test cases (how it must work)

- ✓ Re-check must only run when the request is an approved completed heal (not on pending/rejected). *(code: `canRecheck` = approved + heal + completed)*
- ✓ Successful re-check must show a human summary (method + outcome) and update the latest recheck display. *(code: notice + `formatRecheckSummary` / `recheckMethodLabel`)*
- ✓ Concurrent re-checks must be serialized with peer buttons disabled — `recheckBusyId` blocks a second call and every Re-check button is `disabled` while any re-check is in flight. *(code: `disabled={recheckBusyId != null}`)*
- ✓ Failed re-check must show an error without wiping prior recheck history. *(code: catch `setError` only; `recheckByRequest` unchanged on failure)*

---

## 7. Request rollback

### Flow

```
UI: Request rollback when canRequestRollback(request) (editor)
  → submitAuditRollbackRequest(…) from completed heal context
  → creates a new deploy_request action=rollback (pending)
DB: new deploy_request; links to prior implementation_id in payload
```

### Test cases (how it must work)

- ✓ Rollback request must only appear when status helpers say the heal can be rolled back (and no blocking rollback exists). *(code: `canRequestRollback(request, requests)`; Jest)*
- ✓ Successful filing must create a pending rollback request visible in the queue for admin Approve & Run. *(code: `submitAuditRollbackRequest` + refresh notice)*
- ✓ Failed filing must show an error and must not invent a completed rollback. *(code: catch `setError`; no local status invent)*
- ✓ Approving a rollback request must execute platform rollback against the named implementation_id. *(code: `runApprovedDeployRequest` rollback branch; Jest)*
- ✓ Editors only see Request rollback (admins approve/run the resulting rollback request). *(code: button under `!isAdmin && canRequestRollback`)*

---

## 8. Progress dialog while heal runs

### Flow

```
UI: after heal run starts
  → GtmDeployProgressDialog open with implementationId + platform label
  → trackActiveDeployment for cross-page awareness
  → on close / complete → refresh requests
```

### Test cases (how it must work)

- ✓ Progress dialog must track the implementation started by Approve & Run. *(code: `result.implementationId` → dialog)*
- ✓ Closing or completing the dialog must not corrupt request status; list refresh / poll should show final `run_status`. *(code: `onComplete` / `onDeployFailed` → `refresh`; 30s poll; close does not mutate row)*
- ✓ Platform label must reflect GTM / AEP / Adobe Launch for the request’s deployment_type. *(code: `platformLabel` / `normalizeDeployRequestPlatform`)*

---

## Cross-cutting

### Test cases (how it must work)

- ✓ Filing heal/rollback from Audit Results (`Request Heal` / `Request Rollback`) must appear here when approval mode is on. *(code: `shouldQueueDeployRequests` → submit path; Approvals `listDeployRequests`)*
- ✓ Admin direct **Heal Now** on Audit bypasses this queue; Approvals is for the request/approve path. *(code: `isDirectDeployAllowed` for admins)*
- ✓ Stranded / awaiting_run states (approved but not yet run) must remain actionable for admin Run per `isStrandedApproval` / filter `awaiting_run`. *(code: stranded Run button + filter)*
- ✓ Separation of duties: editors request; admins approve/run/reject (UI must enforce role-visible actions even if API also enforces). *(code + Jest role actions)*
