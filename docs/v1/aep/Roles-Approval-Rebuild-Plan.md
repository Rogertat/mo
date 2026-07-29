# Roles & Manager-Approval Gate — Rebuild Plan (mapped to the refactored tree)

| | |
|---|---|
| **Status** | DRAFT — awaiting product-owner go-ahead before implementation |
| **Date** | 2026-07-11 |
| **Branch** | `feature/aep-approval-rebuild` (base: refactored `develop` @ `c980031a`) |
| **Line numbers** | All file:line refs below are pinned to THIS branch's current tree (verified 2026-07-11 by a 4-agent exploration sweep + spot checks). |
| **References** | Intent: old plan on `feature/aep_deploy_continue`. Authoritative corrections: `docs/aep/Roles-Approval-Gap-Audit-2026-07-11.md` (54 findings) — every finding is folded in below. The old build (`d73637d9`, 44 files) is behavior reference ONLY; nothing is copied by location. |
| **Progress tracking** | `docs/aep/Roles-Approval-Rebuild-Progress.md` (living checklist, updated after each item is built + tested) |

## 0. What the refactored tree actually looks like (verified)

- **Auth**: `backend/middleware/jwt_auth.py` — `get_current_user` / `get_optional_current_user` (Depends pattern). JWT carries `sub/iat/exp` only; role is re-read from `UserDB` per request. **No role-guard dependency exists anywhere.**
- **Queue**: `backend/core/governance/deploy_request.py` = DB-free state machine + role helpers (`can_approve_deploy`, `can_submit_deploy`); routes in `backend/controllers/deploy_request_controller.py` (submit :239, list :283, get :309, approve :322, reject :334, cancel :346, recheck :358/:403, bundle :474; `_serialize` :113, `_decide` :169). **No `action`/`payload`/run-outcome columns** (`backend/models/deploy.py:9`), **no frontend consumer**, **no credentials session / 428 anywhere**.
- **Deploy surface** (all `backend/controllers/autotag_controller.py`, prefix `/api/autotag`, 5318 lines): full deploy `/trigger-implementation` :4767; Adobe heal `/adobe/trigger-implementation` :3734; GTM heal `/gtm/trigger-implementation` :3485; AEP heal `/aep/trigger-implementation` :4255; rollbacks `/adobe/rollback` :4614, `/gtm/rollback` :4684, `/aep/rollback` :4434; **`/dynamic-implementations` :1623 is UNAUTHENTICATED** (creds in body); legacy `/{autotag_id}/process` GET :976 / POST :1050. All triggers have `get_current_user` but **no role check**.
- **Rollback logic**: `core/platform/launch/rollback.py` (`execute_adobe_rollback` :403, async, creds from stored schema :471/:503, preconditions `_validate_rollback_preconditions` :215); `core/platform/gtm/rollback.py` (`execute_gtm_rollback` :209, sync, stored refresh token); `core/platform/aep_websdk/rollback_executor.py` + handler logic at :4434-4574 (manifest from `completion_details`, creds :4529). Unified dispatch `core/rollback/orchestrator.py` (`RollbackOrchestrator.rollback_async` :58 → platform `rollback_executor` wrappers).
- **Credentials**: canonical resolver `core/deploy/orchestrator.py` — `AdobeCredentials` :290, `resolve_adobe_credentials_from_storage` :330; controller wrapper `SimpleDataProcessor.normalize_credentials` `autotag_controller.py:140`. Heal/rollback read sites: :3797, :3925 (Adobe heal), :4323 (AEP heal), :4529 (AEP rollback), `launch/rollback.py:503` (Launch rollback). Greenfield sites (stay unchanged): :4812 (full deploy), :1664 (dynamic).
- **Config storage**: `AutotagConfigureDB` (`backend/models/autotag.py:81`), secrets in plaintext inside `auto_tag_schema_details`. `/configure` :2494 **UPSERTs** newest row (:2542-2546); `/gtm/configure` :2986 **always INSERTs** (:3356-3366). Both configure endpoints and the config-read GETs (`/by-project/{id}` :1271 returns full schema incl. `client_secret` at :1312; `/{autotag_id}` :777 `response_model=Autotag` incl. secret) are **unauthenticated**.
- **Heal dispatch**: triggers → `BackgroundTasks.add_task` → `HealOrchestrator().start_heal` (`core/heal/orchestrator.py:51`; its `_check_deploy_approval` :258 is only a trivial `deploy_request_status` string check behind an unset flag — not a queue integration) or legacy `execute_autotag_implementation_with_db_update` (`autotag_controller.py:2312`). Outcomes land on `config.auto_tag_status` / `implementation_results` / `completion_details`.
- **Deploy lock**: `core/platform/launch/deploy_lock.py` (`acquire_launch_property_deploy_lock` :195, `release_…` :211, conflict message :228).
- **Ownership**: `base_controller.py` — `_get_effective_owner_filter` :1056 (non-admin forced to own email), `_assert_project_access` :1067; role predicates `_is_admin/_is_editor/_is_viewer` :113-121.
- **User management** (`base_controller.py`): register :1822 (**hardcodes role="admin"** :1829), create :2204 (**hardcodes** :2212), update :2253 (honors+validates role), status :2309, delete :2345, bulk :2377, list :2190 — **all only token-gated, none admin-gated**. No `/api/me`.
- **Loginless/weak writers found on this tree**: PUT `/api/xrapper` (`mapping_controller.py:2886`), PUT `/api/heal/interaction-mappings` (`heal_interaction_controller.py:34`), interaction-filter CRUD (`audit_interaction_filter_controller.py:92-182`), DELETE `/api/analytics-presence-audit/{id}` (`base_controller.py:4930`), POST `/api/audits` :3216, POST `/api/audit-logs` :3811, validation `validate-sync/custom/gtm/batch` (`validation_controller.py:677/1155/1177/1270`, optional auth). Web-proxy PUT :1962 and pixel-archive PUT :2059 are authed but have **no viewer deny**. (Pre-existing loginless metadata CRUD — industries/platforms/events/goals/KPIs — is colleague-owned and OUT of this feature's scope; flagged, not fixed.)
- **Frontend**: Vite+React SPA. Routes `frontend/src/App.tsx` (children :57-111), pages `frontend/app/<route>/page.tsx`. Role utils `lib/user-roles.ts` (`canDownloadAuditReport` editor-only :34). Auth store `lib/auth.ts`; Bearer via `lib/api-config.ts` `ApiClient` (:333-336). Heal service `lib/audit-auto-heal-service.ts` (heal :148-524 — adobe :195-232, gtm :381-404, aep :429-457; rollbacks :542-641). Heal records `lib/audit-heal-records.ts` (storage keys :8, merge :586-818 — **no AEP merge**). Results UI `components/audit-results-real.tsx` (5658 lines; heal cell :5337-5519, connect banner :4653-4693, connect dialog :3996-4009, rollback proceed :3280-3348, `deployConfigured` :653/:824/:2988). Sidebar `components/app-sidebar.tsx` (menuItems :78-91, `roleDisplayName` viewer→"Analyst" :72-77). Create-user hardcodes role admin `app/actions.ts:297`. Dashboard owner filter `app/page.tsx:288-299` + `actions.ts getProjects` :195-221. **Zero approvals frontend exists.**

## 1. Product behavior being built (unchanged intent, corrected design)

Three roles. **Admin**: sees/does everything, deploys directly, approves editor requests, is the only credential holder — Adobe creds typed once per login into an in-memory session store (heal/rollback → HTTP 428 when absent; heal flow never writes creds to DB). **Editor**: sees only own projects; heal/rollback buttons become *Request Auto Heal / Request Rollback* — clicking only files a deploy request (never connects, never deploys, never mutates project goals); tracks status on *My Requests* + row chips. **Viewer**: sees ALL projects read-only; every mutation 403s; Diagnose/connect/heal/action UI hidden. Plus: admin *Approvals* page (Approve & Run / Reject-with-reason), create-user honors selected role, heal/rollback state consistent across browsers/roles.

Corrected decisions baked in from day one (supersede the old build where they conflict):
- **P1** Approve & Run greyed out until the request's project has a saved, credentialed platform connection (Reject always enabled).
- **P2** Editors never see connect/credentials UI anywhere (banner, dialogs, tooltips, error copy).
- **P3** Editor requests ALWAYS file — submit-time placeholder config when the project has none + run-time resolution to the newest connected config (incl. the `/gtm/configure` always-INSERT problem).
- **P4** Real run outcomes persisted ON the request row (`run_status`/`run_completed_at`/`run_error` columns) — never inferred from a live config join; failed/partial runs (incl. rollbacks) show "Failed — re-request needed" everywhere.
- **P5** ~30 s auto-refresh (editor chips + My Requests, admin queue + pending badge, viewer dashboards), paused while the tab is hidden.
- Consume-once is atomic (conditional UPDATE), ordered so validation + deploy-lock happen BEFORE consume; rollback requests carry `row_keys`; terminal chips release the row button (re-request path); reject requires a reason server-side; approve/reject race-guarded; editor submit checks project access; startup reconciliation marks orphaned "running" work failed.

## 2. Backend work items

### B1 — Governance authz module — NEW `backend/core/governance/deploy_authz.py`
DB-facing companion to the DB-free state machine (documented as such). Contents:
- `require_admin(user, detail=…)` — generic admin gate (used by deploy surface + user management + session routes).
- `require_admin_deployer(user)` — 403 with editor-directed detail ("Editors: submit a deploy request…").
- `deny_viewer_write(user)` — 403 "Viewers have read-only access…".
- `assert_project_read_access(project, user)` — admin: all; viewer: all (read); editor: owner match (case-insensitive email, same semantics as `_assert_project_access`).
- `consume_approved_request(db, deploy_request_id, *, config_id, action, implementation_id)` — **atomic** `UPDATE deploy_requests SET implementation_id=… WHERE id=… AND status='approved' AND (implementation_id IS NULL OR implementation_id='')`; rowcount 0 → 409. Requires non-empty `action` match (no legacy skip), config match, **non-blank** `implementation_id` (422 otherwise). Fixes gap-audit findings: check-then-set race, blank-id infinite reuse, cross-action consume.
- `release_consumed_request(db, deploy_request_id, implementation_id)` — compensating clear for the narrow consume→dispatch failure window.
- `record_deploy_request_run_outcome(deploy_request_id, *, run_status, completed_at=None, error=None)` — fresh-session writer used by completion hooks and rollback handlers (P4).
- `resolve_runnable_config(db, project_id, requested_config_id)` — P3 run-time resolution: if the request's config is a placeholder / credential-less and a newer connected config exists on the project, return the newest connected one (callers re-point `request.config_id`).
**Tests**: `backend/tests/test_deploy_authz.py` — role guards, atomic consume (two-session race → exactly one winner), blank-id rejection, action mismatch 409, release, outcome writer.

### B2 — Queue columns + migration
- `backend/models/deploy.py` `DeployRequestDB`: add `action` (str 20, indexed, NULL=legacy), `payload` (JSON), `run_status` (str 20: running|completed|failed|rolled_back), `run_completed_at` (datetime), `run_error` (str 1000).
- Migration NEW `backend/db/migration/add_deploy_request_governance_columns.py` — canonical shape (inspector guard, sqlite/MySQL branches, `run_migration()`, idempotent), plus an importable `ensure_deploy_request_governance_columns(engine)`.
- Startup wiring: call the ensure right after `create_db_and_tables()` in `backend/main.py` startup (:714-717) so a restart can never 500 on "Unknown column". (Precedent: `db/engine.py:367-388` additive guard.)
- `backend/models/deploy_api_schemas.py`: `DeployRequestSubmit` gains `action: str`, `payload: dict`, `config_id: Optional[int]` (P3).
**Tests**: migration idempotency (run twice on sqlite), model round-trip.

### B3 — Credentials session store
- NEW `backend/core/governance/deploy_credentials_session.py` — per-user-id in-memory store `{user_id: {credentials, saved_at}}`, TTL 24 h (matches JWT default in `middleware/jwt_auth.py:29`), `store/status/clear`, `resolve_deploy_credentials(user) -> AdobeCredentials` raising HTTP **428** when absent. Single-process assumption verified against how `main.py` runs uvicorn (re-check at impl).
- NEW `backend/controllers/deploy_credentials_controller.py` — router prefix `/api/autotag/deploy-credentials`: `POST /session` (admin; validates shape via `resolve_adobe_credentials_from_storage`), `GET /session` (admin; `{present, saved_at}`, never echoes secrets), `DELETE /session` (any authed; logout hook). Wired in `backend/main.py` controller imports (:141 area) + include loop (:927-939). Keeps the colleague-owned `autotag_controller.py` untouched for this concern; URL shape matches the old build so the frontend contract is stable.
**Tests**: `backend/tests/test_deploy_credentials_session.py` — lifecycle, TTL expiry, editor 403, 428 resolution.

### B4 — Deploy-surface gate + consume flow + run tracking (`autotag_controller.py` injections)
- `require_admin_deployer` on: :4767, :3734, :3485, :4255, :4614, :4684, :4434, plus `get_current_user` + admin on `/dynamic-implementations` :1623 and `/{autotag_id}/process` :976/:1050.
- Heal/rollback request schemas (`backend/models/autotag_api_schemas.py`) gain optional `deploy_request_id`.
- **Ordering (fixes the approval-burning findings):**
  - Adobe heal :3734 — validate config/property → `acquire_launch_property_deploy_lock` → `consume_approved_request` → stamp `run_status='running'` → dispatch. Lock-conflict 409 happens BEFORE consume; consume failure releases the lock; dispatch-setup exception → `release_consumed_request` + lock release.
  - GTM heal :3485 / AEP heal :4255 — validate config → consume → `run_status='running'` → dispatch.
  - Rollbacks — validate preconditions BEFORE consume: Adobe gets a new light `validate_adobe_rollback_preconditions(...)` exported from `core/platform/launch/rollback.py` (re-using `_validate_rollback_preconditions` :215 + config lookup) called in the handler pre-consume; GTM already validates first (keep); AEP manifest validation moved ahead of consume. Then consume → execute → `record_deploy_request_run_outcome(rolled_back|failed, rollback's own timestamp)`.
- P3 run-time config resolution: each trigger passes the request through `resolve_runnable_config` before the config↔request match, re-pointing `request.config_id` when a placeholder was superseded.
- Heal completion hook (P4): thread `deploy_request_id` into the background execution — `execute_autotag_implementation_with_db_update` (:2312) gains an optional param and writes `run_status=completed|failed` + `run_completed_at` at its end; the GTM heal background lambda gets a try/finally recorder. On rollback success ALL platforms also set `config.auto_tag_status='rolled_back'` + `completion_details.rollback_completed_at` (fixes rollback-shows-as-success + wrong timestamp).
**Tests**: guard matrix (viewer/editor 403, admin passes, anon 401 on :1623), consume-once double-trigger, lock-conflict-does-not-burn, rollback-validation-before-consume, run outcome persisted on success/failure for heal + all 3 rollbacks.

### B5 — Session-credential resolution at the heal/rollback call sites (never the wrapper)
- Swap to `resolve_deploy_credentials(current_user)` (428) at: :3797, :3925 (Adobe heal), :4323 (AEP heal), :4529 (AEP rollback).
- Launch rollback: `execute_adobe_rollback` (`core/platform/launch/rollback.py:403`) gains `credentials_override: Optional[AdobeCredentials]`; the `/adobe/rollback` handler resolves from the session and threads it through `RollbackOrchestrator.rollback_async` scope → `LaunchRollback.revert_async` (`core/platform/launch/rollback_executor.py:44`); `_credentials_from_schema` (:503) is skipped when the override is present.
- UNTOUCHED: greenfield full deploy :4812, `/dynamic-implementations` :1664, save-time verification :2570, GTM (server-side refresh token; no session needed).
**Tests**: heal without session → 428 + nothing dispatched; with session → resolver values used (stored schema ignored); greenfield path unchanged.

### B6 — Config-read hardening (the old W-1b) + cross-browser payload
- `get_current_user` on all autotag config-read GETs: list :~722, `/active-implementations`, `/{autotag_id}` :777, `/project/{project_id}`, `/stats/summary`, `/by-project/{project_id}` :1271, `/{autotag_id}/adobe-config` :935, `/implementation-status/{id}` :4876, `/poll-implementation-status/{id}` :5158 (exact lines re-verified at impl).
- Recursive credential masking ("***") in every config-bearing response: `client_secret`, `secret`, `gtm_client_secret`, `gtm_refresh_token`, `access_token`, `bearer_token`, `key`. `/{autotag_id}`'s `response_model=Autotag` masked at serialization.
- `/by-project/{project_id}` response includes `completion_details` (feeds the frontend AEP heal-state merge, F8).
**Tests**: anon 401; editor GET → no secret substring in body; completion_details present.

### B7 — Adobe-writing side doors (the old W-1c) + GTM configure UPSERT
- Auth (admin) on: `/property`, `/extension`, `/extensions/create-all`, `/extensions/create-background` (lines located at impl — they exist per route inventory), `/configure` :2494, `/gtm/configure` :2986 (connect is admin-only under P2; frontend adds the missing Bearer headers — F9).
- `/gtm/configure` becomes an UPSERT of the project's newest row (mirror :2542-2546 → update-in-place :2696-2703 pattern) instead of always-INSERT (:3356-3366) — required for P3-GTM (placeholder must be fillable, not orphaned).
**Tests**: anon 401 on each; GTM re-save updates the same row id.

### B8 — Viewer = sees-ALL-read-only
- `_get_effective_owner_filter` (:1056): viewer → no owner filter (sees all); editor unchanged (own only).
- Read access: project detail :1152 & related reads use `assert_project_read_access` (B1) so viewers read everything, editors only their own.
- `deny_viewer_write` on every authed mutation: projects create/update/delete/status (:1173/:1325/:1407/:1521), audit-schedule create/update/run-now (:3354/:3572/:3701), presence-audit run/cancel (:3993/…), quick-scan start (`quick_scan_controller.py`), detect-launchers, web-proxy PUT :1962, pixel-archive PUT :2059, validation `validate-sync/custom/gtm/batch` + cancel (auth becomes REQUIRED `get_current_user` + viewer deny).
- Auth + viewer-deny (admin-only where the UI is admin-only) on the loginless writers: PUT `/api/xrapper` (`mapping_controller.py:2886`), PUT `/api/heal/interaction-mappings` (`heal_interaction_controller.py:34`), interaction-filter CRUD (`audit_interaction_filter_controller.py` :92/:104/:113/:126/:134/:152/:173/:181 — admin-only, matching the admin-gated settings tab), DELETE `/api/analytics-presence-audit/{id}` :4930, POST `/api/audits` :3216, POST `/api/audit-logs` :3811.
**Tests**: `backend/tests/test_viewer_read_only.py` — viewer sees all projects, 403 on the full mutation matrix, editors unaffected.

### B9 — Queue endpoint upgrades (`deploy_request_controller.py`)
- **submit** :239 — `action ∈ {heal, rollback}` (422 otherwise), payload must be dict; **project-access check** (editor must own the project — B1 helper; fixes file-against-any-project); `config_id` optional (P3): missing → newest project config, else CREATE placeholder `AutotagConfigureDB` (`auto_tag_status='pending_connection'`, empty schema) and stamp its id.
- **`_serialize`** :113 — add `action`, `payload`, `payload_summary` (heal_url, environment, categories/scenario count, row count, `include_base` flag), `run_status`/`run_completed_at`/`run_error` **from the persisted columns**, `project_title` (join `ProjectDB`), `config_connected` (P1: newest project config has credentials — shared `is_config_connected(schema_details)` helper), `runnable: false` for legacy action-less rows.
- **list** :283 — approvers: all; **viewer: all, read-only** (pending product-owner confirmation — see §5 Q1); others: `requested_by_user_id == user.id OR lower(email) == lower(requested_by_email)` (fixes email-rename stranding); add `project_id`/`status` query filters for the chips fetch.
- **`_decide`** :169 — decision writes via conditional `UPDATE … WHERE status='pending'` (rowcount 0 → 409; fixes approve/reject race); **reject requires non-empty comment** (422).
**Tests**: extend queue route tests — placeholder creation, access check, viewer list behavior, race, reject-comment, serialization fields.

### B10 — Startup reconciliation — NEW `backend/core/governance/deploy_run_reconciliation.py`
On startup (called from `main.py` after B2's ensure): configs stuck `auto_tag_status='implementing'` → `'failed'` (+ note in `error_details`); deploy requests with `implementation_id` set and `run_status IN (NULL,'running')` → `run_status='failed'`, `run_error='interrupted by backend restart'` (a fresh process has no live background tasks, so these are provably dead). Fixes "Run started / Healing… forever".
**Tests**: seeded stuck rows get reconciled; healthy rows untouched.

### B11 — User management honors roles + admin-only gating (`base_controller.py`)
- `require_admin` on register :1822, create :2204, update :2253, status :2309, delete :2345, bulk-delete :2377 (and list :2190 — admin-only after verifying no non-settings consumer).
- register :1829 + create :2212 stop hardcoding: honor `payload.role`, validate ∈ {admin, editor, viewer} (400 invalid), omitted → `admin` (back-compat with existing callers).
**Tests**: `backend/tests/test_user_admin_endpoints.py` — editor/viewer 403 on all six, role honored/validated, self-demote/last-admin rules unchanged.

## 3. Frontend work items

### F1 — NEW `frontend/lib/api/approvals-api.ts`
Typed client over `ApiClient` (auto-Bearer): `submitDeployRequest` (config_id optional), `listDeployRequests({projectId?, status?})`, `approveDeployRequest`, `rejectDeployRequest(reason)`, `cancelDeployRequest`, `runApprovedDeployRequest` (applies `payload.pending_goal_updates` via `saveProjectCompleteDetailsAction` FIRST — deferred goal mutation — then replays the stored payload + `deploy_request_id` to the matching trigger endpoint), credentials-session `get/save/clear`. Types for the serialized request row (incl. run fields, `project_title`, `config_connected`, `runnable`).

### F2 — NEW `frontend/lib/approvals-status.ts` (+ jest)
`describeDeployRequest` — status/run_status → label/tone table incl. **"Failed — re-request needed"**, rollback verbs stamped with the ROLLBACK's own `run_completed_at`; `isTerminalRunState`, `isStrandedApproval` (approved + empty implementation_id), `canRequestRollback` (persisted `run_status==='completed'`), derived filter predicates (Failed / Completed / Awaiting run) for both queue views.
**Tests**: `frontend/tests/lib/approvals-status.test.ts` — full mapping matrix.

### F3 — Editor request submission — `lib/audit-auto-heal-service.ts`
- Role branch moved AHEAD of every config/deployConfigured throw (:148-524): editors always build the trigger body (adobe :195-232, gtm :381-404, aep :429-457) and `submitDeployRequest` — with `config_id` omitted when unconnected (P3), **without** calling `saveProjectCompleteDetailsAction`/goal-resolver saves (computed goal updates ride in `payload.pending_goal_updates`).
- ALL payloads carry `heal_url` + `row_keys` (incl. GTM/AEP heals and all three rollback bodies :542-641) so chips map and the admin sees the target site.
- Error copy branched by role (editors never told to "connect X").

### F4 — Audit-results role UI — `components/audit-results-real.tsx` (+ `audit-heal-status-cell.tsx`, `audit-results-filters-panel.tsx`, `lib/audit-deploy-connection.ts`)
- Buttons: editor sees "Request Auto Heal"/"Request Rollback" (heal cell :5337-5519, toolbar :4817-4919, column header); the editor path skips `openConnectForHeal` gating (:5478) and checkbox `deployConfigured` disable; **viewer sees no action buttons/checkboxes** (cells render "—").
- P2: connect banner (:4653-4693), connect dialog (:3996-4009), and connect-flavored tooltips/errors (`lib/audit-deploy-connection.ts` titles) are **admin-only**; editor/viewer get role-appropriate strings.
- Confirm dialogs: role-branched copy ("This files a request an admin must approve…", button "Send request"/"Sending…"), plus the missing `aep_websdk` branch on the heal dialog (correct product name).
- Chips: fetch project requests via F1 (newest per `payload.row_keys` key); chip replaces the button ONLY for pending / approved-awaiting-run / running; **terminal outcomes (completed/failed/rolled_back/rejected/cancelled) render chip + the appropriate next-action button** (re-request path). Request events feed the history cell through a consolidation pass (dedupe by `action::implementationId` — no double "Auto Healed" rows).
- Rollback requests filed from rows carry the group's storage keys as `payload.row_keys` (`handleRollbackProceed` :3280-3348 editor branch).
- Editor success notices say "My Requests" (not "Approvals").

### F5 — Approvals page + nav — NEW `frontend/app/approvals/page.tsx`, route in `src/App.tsx` (children array, before the `*` catch-all :~109), `components/app-sidebar.tsx`
- **Admin queue**: rows show `project_title` + site (payload heal_url) + scope lines (categories/scenarios/row count, publish environment, `include_base` → "also removes the base deployment"); expandable detail; **Approve & Run disabled until `config_connected`** (P1, tooltip: "Connect the platform for this project first — Save Configuration on the audit page"); **Reject always enabled** (reason required, dialog); stranded approvals (approved + no implementation_id) get a bare **Run**; legacy `runnable:false` rows labeled "legacy request — cannot run"; credentials pre-check (`GET …/session`) before Approve & Run → opens F6 dialog on absence; run hands off to the existing `gtm-deploy-progress-dialog.tsx`.
- **Editor "My Requests"**: statuses/timestamps from run fields; Cancel (pending); **Request rollback** on completed heals (builds from server-side `implementation_id` + payload, carries `row_keys`); re-request affordance after failed/rolled_back; status filter includes derived Failed / Completed / Awaiting run.
- **Viewer**: no sidebar entry; direct URL → accurate read-only note ("Viewers have read-only access to all projects and audit results…").
- Sidebar: "Approvals" + pending-count badge (admin) / "My Requests" (editor); `roleDisplayName` → Admin/Editor/Viewer (:72-77); profile-name fallback no longer shows "Admin" for missing names.

### F6 — Credentials dialog + 428 + logout — NEW `components/deploy-credentials-dialog.tsx`, `components/logout.tsx`
Admin-only dialog (fields mirror the connect form's Adobe section) POSTing the session; every trigger call site maps HTTP 428 → reopen dialog; logout fires `DELETE …/session` (fire-and-forget) before `clearAuthSession()`.

### F7 — 30 s auto-refresh — NEW `frontend/hooks/use-visible-interval.ts`
`useVisibleInterval(callback, 30_000)` — pauses on `document.hidden` (visibilitychange), immediate tick on resume. Wired to: audit-results request-chip fetch, approvals/My-Requests list, sidebar pending badge, dashboard + audit-dashboard project/status fetches (viewer freshness).

### F8 — Cross-browser AEP heal state — `lib/audit-heal-records.ts` (+ jest)
New `mergeAepHealRecordsFromBackend` reading `/by-project` `completion_details.aep_heal_manifest`, built correctly from the start: actor fields from `manifest.healed_by_email`/`rolled_back_by_email` (no "Unknown user"), configs iterated so the NEWEST manifest wins per row key, scenario matched by strict equality on the parsed scenario segment (never `key.includes`), per-rule timestamps when present, and orphan pruning (local records whose implementation/keys match no manifest are cleared — AEP analog of `pruneOrphanLocalHealRecords` :829). Wired in `audit-results-real.tsx`'s record-load path.
**Tests**: `frontend/tests/lib/audit-heal-records-aep.test.ts`.

### F9 — Role plumbing + user-management + viewer hides (many small, listed exhaustively in the progress doc)
- `lib/user-roles.ts:34` — `canDownloadAuditReport` includes admin.
- `app/actions.ts:297` — `addUser` honors the selected role; `getProjects` (:195-221) — viewer → no owner filter; `app/page.tsx:288-299` — same, + Diagnose bar hidden for viewer.
- Missing Bearer headers added in `lib/api/autotag-api.ts` raw-fetch callers of newly-authed endpoints (e.g. `fetchActiveImplementations` :100-108) and the configure POSTs.
- `components/auto-tag-configure-form.tsx` — masked "***" values never re-submitted; non-admin lock copy branched by role (viewer: read-only note; editor: "connections are managed by admins — request heals from the audit page") replacing the wrong "Payment Required / product pack Conqure" messaging.
- Viewer gating sweep: audit-dashboard action buttons + delete-project, `/audit/controller` page (read-only + note), `/audit/environments` actions, xrapper `/validate` button, multi-platform "Cancel all", settings web-proxy/pixel buttons; "Periodic Analysis" button shown to editors+viewers (page is read-only).

## 4. Execution order, testing gates, and tracking

0. **Baselines first**: record current backend pytest + frontend `tsc -b && vite build` + jest results before any change (regression yardstick).
1. B1 → B2 → B3 (foundations) — each with its tests green.
2. B4 → B5 (gate + credentials) — the deploy surface is safe end-to-end.
3. B6 → B7 (read/write hardening).
4. B9 → B10 (queue upgrades + reconciliation).
5. B8 → B11 (viewer model, user management).
6. F1 → F2 → F3 → F4 → F5 → F6 → F7 → F8 → F9.
7. End-to-end dry run (editor request → admin approve & run → chips/timestamps → rollback request → reject → viewer read-only), backend restart mid-flow to prove reconciliation. Live/browser runs only with the user's go-ahead.

After EACH item: run its tests + the touched suite slice, then update `docs/aep/Roles-Approval-Rebuild-Progress.md` (what was built, where, how verified, date). No pushes without an explicit yes.

## 5. Open questions for the product owner

1. **Viewer & request chips**: should viewers see deploy-request state (pending/approved/failed chips) on audit rows? Recommendation: **yes** — viewer gets read-only access to `GET /api/deploy-requests` and chips render; without it, a viewer watching a row cannot tell why it's changing. (No Approvals page for viewers either way.)
2. **`/api/users` list endpoint**: plan makes it admin-only (it feeds only the admin-gated settings tab). Flag if any other consumer matters.
3. Pre-existing loginless metadata CRUD (industries/platforms/events/goals/KPIs deletes in `base_controller.py`) is colleague-owned and left as-is — confirm that stays out of scope.

## 6. Explicitly out of scope
Email notifications (no SMTP), approval expiry, per-project sharing model, encrypting stored DB secrets (masking + session store cover demo-day; purging stored secrets remains a parked follow-up), the pre-existing loginless metadata CRUD, and any edits to colleague-owned duplicate route registrations in `autotag_controller.py` (`/oauth`, `/create-with-property`, `/verify/{project_id}` are each declared twice — noted, untouched).
