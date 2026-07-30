# Roles & Manager-Approval Gate — Rebuild Progress (living doc)

| | |
|---|---|
| **Branch** | `feature/aep-approval-rebuild` (from refactored `develop` @ `c980031a`) |
| **Plan** | `docs/aep/Roles-Approval-Rebuild-Plan.md` (full design mapped to current files) |
| **Reference** | Old build (intent only): `feature/aep_deploy_continue` — old plan + `Roles-Approval-Gap-Audit-2026-07-11.md` (54 findings, all folded into the plan) |
| **Status** | 🟢 **GO received 2026-07-11 (product owner).** Implementing per plan; baselines first, then Phase 1. No push until explicit yes. |
| **Last updated** | 2026-07-11 |

## How to read this doc
One row per plan item. An item is ✅ only when it is BOTH implemented AND tested (its own tests + touched suite slice green). "Where" names the actual files touched on THIS branch. This doc is the single source of truth for rebuild progress.

## Phase 0 — Understand & plan

| # | Item | Status | Notes |
|---|------|--------|-------|
| 0.1 | Read both reference docs (old plan + 54-gap audit) | ✅ 2026-07-11 | D1–D7 decisions, corrected P1–P5 design, all 54 findings digested |
| 0.2 | Explore refactored codebase | ✅ 2026-07-11 | 4 exploration agents + spot checks; current-tree map in plan §0 |
| 0.3 | Fresh implementation plan mapped to current files | ✅ 2026-07-11 | `Roles-Approval-Rebuild-Plan.md`; presented to user, **awaiting go** |
| 0.4 | Record pre-change test baselines (backend pytest; frontend tsc+vite build, jest) | ✅ 2026-07-11 | Backend: **89 failed / 2327 passed / 9 skipped** (pristine tree, verified uncontaminated). Frontend: build GREEN; jest **10 suites / 24 tests** failing pre-existing. Full failure lists: `docs/aep/Rebuild-Test-Baselines-2026-07-11.md` — any failure not on those lists is new. |

## Phase 1 — Backend foundations

| # | Item | Status | Notes |
|---|------|--------|-------|
| B1 | `core/governance/deploy_authz.py` — role guards, atomic consume-once, run-outcome writer, runnable-config resolver (+ tests) | ✅ 2026-07-11 | New module (role guards + `assert_project_read_access` + `is_config_connected` + `resolve_runnable_config` + atomic `consume_approved_request` stamping run_status='running' + `release_consumed_request` + `record_deploy_request_run_outcome` w/ stale-writer guard). Verified: 24 tests in `tests/test_deploy_authz.py` incl. simulated stale-read race — exactly one consumer wins. |
| B2 | `deploy_requests` columns action/payload/run_status/run_completed_at/run_error + canonical migration + startup ensure (+ tests) | ✅ 2026-07-11 | `models/deploy.py` +5 nullable cols; `db/migration/add_deploy_request_governance_columns.py` (idempotent, sqlite/MySQL, exports `ensure_…`); wired into `main.py` startup after `create_db_and_tables()`; `DeployRequestSubmit` gains optional action/payload/config_id; submit route persists+validates action/payload (legacy action-less contract preserved — `test_submit_requires_config_id` still green). Verified: 6 migration tests + full deploy suite 169/169 green. |
| B3 | `core/governance/deploy_credentials_session.py` + `controllers/deploy_credentials_controller.py` (3 session routes) + main.py wiring (+ tests) | ✅ 2026-07-11 | TTL 24 h thread-safe store; `resolve_deploy_credentials` → 428 (`CREDENTIALS_REQUIRED_DETAIL`), company_id backfilled from target schema (secrets never); POST/GET admin-only, DELETE any-authed (logout hook); wired into main.py import + include loop. Verified: 12 tests in `tests/test_deploy_credentials_session.py`; main.py compiles; router serves 3 routes. |

## Phase 2 — Deploy surface

| # | Item | Status | Notes |
|---|------|--------|-------|
| B4 | Admin gate + deploy_request_id consume flow on 8 trigger/rollback handlers, correct ordering (validate+lock BEFORE consume), run-outcome stamping incl. rollback truth (+ tests) | ✅ 2026-07-11 | `require_admin_deployer` on gtm/adobe/aep triggers + 3 rollbacks + `/trigger-implementation` + `/dynamic-implementations` (now authed) + `/{id}/process` GET/POST. `deploy_request_id` on all 6 heal/rollback schemas. Ordering: GTM/AEP heal validate→consume→stamp (release on post-consume failure); Adobe heal lock→consume→dispatch w/ compensating release in `finally`; rollbacks validate first (new `validate_adobe_rollback_request` exported from `core/platform/launch/rollback.py`), consume w/ fresh `rollback_<cfg>_<ts>` run id, outcome recorded (rolled_back / failed / DbSaveError→rolled_back). Heal outcomes via `run_deploy_request_bound_task` **probing the config row** (legacy executor swallows errors — coerced 'completed' is never trusted). AEP rollback persists `aep_rollback_result.completed_at` + `rolled_back_by_*`. Verified: 33 tests `tests/test_deploy_surface_gate.py` (role matrix, consume-once, lock-conflict-no-burn, pre-dispatch release, swallowed-failure→failed, P3 re-point) — deploy slice 232/233 green (1 = pre-existing baseline failure). |
| B5 | Session-credential resolution (428) at the 5 heal/rollback call sites; `credentials_override` threaded through Launch rollback (+ tests) | ✅ 2026-07-11 | Swapped at call sites only (never `normalize_credentials` — greenfield `/trigger-implementation`, `/dynamic-implementations`, configure-verify untouched): Adobe heal (verify + ImplementationRequest reuse one resolve), AEP heal (resolved BEFORE stamping), AEP rollback, Adobe rollback → `credentials_override` through `RollbackOrchestrator` scope → `LaunchRollback.revert_async` → `execute_adobe_rollback`. GTM heal/rollback need no session (stored refresh token). 428s raised pre-consume everywhere. `tests/test_aep_rollback_endpoint.py` + `test_aep_partial_rollback.py` updated to the D4 contract (session creds win, schema ignored, company_id backfilled, new 428 test). |
| B6 | Auth + secret masking on config-read GETs; `/by-project` returns completion_details (+ tests) | ✅ 2026-07-11 | New `core/deploy/credential_masking.py` (`mask_credentials_deep`, mask "***", keys: client_secret/secret/gtm_client_secret/gtm_refresh_token/access_token/bearer_token/key). Auth on `GET /api/autotag/` list, `/active-implementations`, `/{id}`, `/project/{id}`, `/stats/summary`, `/by-project/{id}`, `/{id}/adobe-config`, `/implementation-status/{id}`, `POST /poll-implementation-status/{id}`. Autotag responses masked via `_masked_autotag`; `/by-project` deep-masked + now returns `completion_details` (cross-browser heal state, F8). Verified: `tests/test_config_read_hardening.py` (15) + `test_routers_comprehensive.py` 45/45 unchanged. |
| B7 | Auth on Adobe-writing side doors incl. /configure + /gtm/configure; GTM configure becomes UPSERT (+ tests) | ✅ 2026-07-11 | `require_admin_deployer` on `/property`, `/extension`, `/extensions/create-all`, `/extensions/create-background`; `/configure` + `/gtm/configure` admin-only (`CONNECT_ADMIN_ONLY_DETAIL`, P2). `/gtm/configure` now UPSERTs the project's newest config row (mirrors `/configure`, preserves heal histories via `preserve_heal_histories_in_schema_update`) — fills editor placeholders instead of orphaning pending requests (P3-GTM). Verified in same test file (UPSERT test with mocked Google probe: same row id across saves, single row, history preserved). |

## Phase 3 — Queue + reconciliation

| # | Item | Status | Notes |
|---|------|--------|-------|
| B9 | Queue upgrades: submit (action/payload/project-access/placeholder config), serialize (run fields, project_title, project_connected, runnable), list scoping fix + viewer read-all, reject-comment required, decision race guard (+ tests) | ✅ 2026-07-11 | Submit (action path only — legacy contract preserved): `assert_project_read_access` (editor own-only), config↔project validation, P3 placeholder (`pending_connection`) / newest-config reuse. `_serialize` + `_payload_summary` (heal_url, environment, categories, scenario_ids, row_keys/count, include_base, rollback target) + persisted `run_status/run_completed_at/run_error` + `runnable:false` for legacy rows; `_serialize_enriched` adds `project_title` + `project_connected` (P1 grey-out). List: approvers+viewers all (read-only), others by user_id OR lower(email) (rename-proof). `_decide`: reject needs a reason (422, after transition check so terminal rows stay 409); decisions via conditional `UPDATE … WHERE status='pending'` (concurrent 2nd → 409). GET single: viewers read-only allowed. Verified: 13 tests `tests/test_deploy_request_gate_upgrades.py` + queue suites 139/139 (2 colleague tests updated to new contract: reject-reason + viewer-read). |
| B10 | `core/governance/deploy_run_reconciliation.py` — startup sweep of dead 'implementing'/'running' work (+ tests) | ✅ 2026-07-11 | Configs 'implementing' → 'failed' (+error_details note); consumed requests with run_status NULL/'running' → 'failed' + "Backend restarted…" + completion time. Stranded approvals (approved, unconsumed) untouched — stay runnable. Wired into main.py startup after column ensure; best-effort (never blocks boot). Verified in same test file (incl. idempotency); Phase 1–3 regression slice 257/258 green (1 = pre-existing baseline failure). |

## Phase 4 — Viewer model + users

| # | Item | Status | Notes |
|---|------|--------|-------|
| B8 | Viewer sees-all-read-only: owner-filter bypass, read-access asserts, deny_viewer_write on all mutations, auth on loginless writers (xrapper, heal-interaction, interaction-filters, presence-audit delete, audits/audit-logs POST/PUT/DELETE, validation, detect-launchers, presence cancel) (+ tests) | ✅ 2026-07-12 (full-suite diff clean) | `_get_effective_owner_filter` viewer→all; 4 read sites → `assert_project_read_access`; `deny_viewer_write` on project CRUD/status, schedules create/update/run-now, presence run/cancel/delete, audits+audit-logs CRUD (now authed), detect-launchers (now authed), web-proxy/pixel PUTs, quick-scan, xrapper PUT (now authed), validation validate-*/abort (auth now REQUIRED, choke point in validate_synchronous); heal-interaction PUT + interaction-filter CRUD/bootstrap → admin-only. `tests/test_viewer_read_only.py` (26). **Full-suite diff vs baseline pending** (running). |
| B11 | User management: admin-only gating on 6+list endpoints; register/create honor+validate role (+ tests) | ✅ 2026-07-12 (full-suite diff clean) | `require_admin` on register/list/create/update/status/delete/bulk; `_normalized_assignable_role` (400 invalid, omitted→admin back-compat) on both create paths incl. reactivation. `tests/test_user_admin_endpoints.py` (30). Full-suite diff pending. |

## Phase 5 — Frontend

| # | Item | Status | Notes |
|---|------|--------|-------|
| F1 | `lib/api/approvals-api.ts` — queue + session-credentials HTTP client | ✅ 2026-07-11 | Typed `DeployRequest` (run fields, `project_connected`, `runnable`), submit/list/approve/reject/cancel, session get/save/clear, `isCredentialsRequiredError` (428). `tsc -b` green. |
| F2 | `lib/approvals-status.ts` + jest — status mapping incl. Failed/terminal/stranded/derived filters | ✅ 2026-07-11 | `describeDeployRequest` from PERSISTED run outcome ("Failed — re-request needed", rollback's own timestamp), `isTerminalRunState`/`isStrandedApproval`/`canRequestRollback`/`canReRequest`, derived filters (failed/completed/awaiting_run). 11 jest tests green. |
| F3 | Editor request submission + admin replay — `lib/audit-auto-heal-service.ts` + NEW `lib/approvals-run.ts` | ✅ 2026-07-11 (service layer; UI wiring = F4) | **Design refinement over the plan:** payload = the editor's original UI INPUTS (categories/scenarios/rows/heal_url/row_keys), and Approve & Run replays them through `runAuditAutoHealDeploy` in the ADMIN's browser — goal resolution runs at run time (deferred mutation, per the corrected P3 design), scope stays verbatim, and the backend re-point keeps consume-once binding clean. `submitAuditAutoHealRequest` (files ALWAYS — config null → placeholder), `submitAuditRollbackRequest` (row_keys + heal_url in payload), `deploy_request_id` threaded through all 3 heal triggers + 3 rollbacks; `isDirectDeployAllowed()`. `tsc -b` green. |
| F4 | Audit-results role UI — buttons/labels/dialog copy, P2 connect hidden for editors, chips w/ terminal fall-through, viewer read-only cells | ✅ 2026-07-12 | `audit-results-real.tsx`: editor branches in `handleAutoHealProceed`/`handleRollbackProceed` (submit requests; rollback carries row_keys+heal_url), request-chip state (30 s visible-interval fetch, newest-per-row_key; chip replaces button ONLY for pending/awaiting/running — terminal outcomes fall through so re-request always exists), buttons "Request Auto Heal/Rollback" + "Requesting…", editor skips `deployConfigured` gates (P3) incl. select checkboxes, viewer sees "—" cells + no toolbar actions, connect banner+button admin-only (P2), confirm dialogs role-branched ("Send request"/"Sending…", editor note banner, `${lead} …` verbs) + missing aep_websdk heal-dialog branch added, toolbar labels/titles role-aware via new filters-panel label props, success notices say "My Requests", request-sent banner (dismissible), Periodic Analysis visible to all roles. `tsc -b` + `vite build` green. *(Deferred polish: request events inside the heal-history cell — chips carry live state.)* |
| F5 | `/approvals` page + route + sidebar (badge, My Requests, role labels) — P1 grey-out, stranded Run, legacy-row handling, reject dialog, rollback re-request | ✅ 2026-07-12 | NEW `app/approvals/page.tsx` (admin queue w/ project title+site+scope lines incl. include_base; **Approve & Run disabled until `project_connected`** w/ explanatory tooltip, Reject always enabled w/ required reason; stranded-approval bare Run; `runnable:false` → "legacy — cannot run"; creds pre-check → dialog → auto-resume; heal runs hand off to `GtmDeployProgressDialog` w/ platform label; editor My Requests: Cancel pending, Request rollback on completed heals (row_keys carried), re-request hint after failed/rejected/cancelled; derived filters). Route in `src/App.tsx`; sidebar: Approvals+pending badge (admin, 30 s refresh) / My Requests (editor), role labels Admin/Editor/Viewer (Analyst dropped), profile fallbacks fixed. |
| F6 | `components/deploy-credentials-dialog.tsx` + 428 mapping + logout DELETE session | ✅ 2026-07-12 | Dialog posts to the session store (secrets never echoed back); 428 detection via `isCredentialsRequiredError` reopens it mid-run and resumes the pending Approve & Run; `logout.tsx` fires DELETE session before clearing auth. |
| F7 | `hooks/use-visible-interval.ts` — 30 s visibility-paused refresh wired to chips/queue/badge | ✅ 2026-07-12 | New hook (immediate tick, pauses on hidden tab, catch-up on return); wired: audit-row request chips, approvals/My Requests list, sidebar pending badge. |
| F8 | `mergeAepHealRecordsFromBackend` in `lib/audit-heal-records.ts` (actors, newest-wins, strict scenario match, orphan prune) + jest | ✅ 2026-07-12 | Reads `/by-project` `completion_details.aep_heal_manifest` (backend B6 exposes it): real `healed_by_email`/rollback actor + the ROLLBACK's own timestamp (`aep_rollback_result.completed_at`), configs iterated oldest→newest so the newest manifest wins, rows bound by STRICT scenario-segment equality, AEP-scoped orphan pruning (ghost implementations lose their rollback buttons). Wired into `audit-results-real.tsx` aep_websdk load path. 5 jest tests green (`tests/lib/audit-heal-records-aep.test.ts`). |
| F9 | Role plumbing sweep | ✅ 2026-07-12 (two page-level gates deferred, see Remaining) | `user-roles.ts` `canDownloadAuditReport` += admin; `actions.ts` create-user honors the Role select + `getProjects` viewer sees all; dashboard `app/page.tsx` viewer: owner filter off, Diagnose bar hidden ("Website diagnostics overview"), Delete Project hidden; `audit-dashboard.tsx` action column "—" for viewers; xrapper Validate button "—" for viewers; multi-platform "Cancel all" hidden for viewers; `auto-tag-configure-form.tsx` role-accurate lock copy (no more "Payment Required/Conqure" for editors/viewers) + backend `preserve_masked_credentials` in BOTH configure endpoints (masked "***" round-trips never clobber stored secrets; GTM restores before its Google validation); all 13 raw-fetch `autotag-api.ts` calls now attach the JWT. `tsc -b` + build green; full jest = baseline's 10 pre-existing suites only, 0 new failures. |

## Phase 6 — End-to-end

| # | Item | Status | Notes |
|---|------|--------|-------|
| E1 | Full-suite regression check vs 0.4 baselines | ✅ 2026-07-12 | Backend 89F/2487P/9S — failures byte-identical to baseline, +160 passing. Frontend build green; jest = the 10 pre-existing suites only. |
| E2 | LIVE E2E walkthrough (user-driven, all on real Adobe demo property "Xerago - Web Property 4" / project #396 `?role-demo`, config #61, accounts demo-editor@/demo-viewer@ pw Editor@123/Viewer@123) | 🟡 ~90% 2026-07-12 — viewer pass remaining | PROVEN LIVE: editor request on UNCONNECTED project (placeholder config #61, P3) → admin grey-out w/ reason (P1) → admin connect fills placeholder in place (UPSERT) → Approve & Run w/ session creds (D4; 428 dialog after restarts) → real AEP heal deployed → "Healed at" both sides → rollback request (#4) → truthful "Rolled back at" both sides → reject w/ reason (#5) shown to editor → **mid-run backend kill (05:07:18) → reconciliation sweep marked config+request failed → "Failed — re-request needed" + restart reason on both sides, re-request button returns** → orphan rule from killed run deleted from property. Requests ledger: #1 heal completed, #2 rollback failed (honest artifact of the disable bug), #3 heal completed, #4 rollback rolled_back, #5 rejected, #6 failed (restart). **Live-found fixes during the run:** (1) app-JWT missing on configure-form + adobe-extension-api backend calls (8+2 fetches fixed); (2) AEP rollback disable step — PATCH meta.action=revise revision now read from PATCH response, disable hiccups demoted to `warnings` (rollback was succeeding on Adobe while reporting failed); (3) deploy-request timestamps serialized naive → now `_iso_utc` (+00:00) so cards show local time (+regression test); (4) `canRequestRollback` blocks duplicates once a rollback covers the heal's implementation_id (+6 jest cases) + reject dialog: in-dialog errors, 409→graceful close, 45s write timeouts (10s default was aborting committed writes on the remote DB); (5) grey-out reason made visible (disabled buttons eat hover → wrapper title + inline note). |

## Remaining tail (small, tracked)
1. ~~Full backend suite diff vs baseline~~ ✅ 2026-07-12 — final run: **89 failed / 2487 passed / 9 skipped (3:01)**; failure list byte-identical to the baseline's 89 pre-existing failures, **zero new**, +160 passing. The only 2 interim deltas were registration tests sending the never-valid role `"user"` (old code silently forced admin) — updated to `"editor"` per the honored-role contract (`test_routers_comprehensive.py`, `test_integration_comprehensive.py`), both suites 55/55.
   ⚠️ **Suite quirk (pre-existing, do not chase):** after printing its summary, the pytest PROCESS lingers (a suite component keeps non-daemon threads alive), so shells/background tasks look "hung" for a long time after the run is actually done — read the redirected output file for the summary instead of waiting for process exit, and never start a second suite while one lingers (two runs stall each other).
2. ~~`/audit/controller` + `/audit/environments` page-level viewer gating~~ ✅ 2026-07-12 — controller: Create Schedule disabled + per-row Run now/Stop replaced by a read-only status note for viewers; environments: Edit URLs + Audit/Re-Audit hidden for viewers. `tsc -b` green.
3. Request lifecycle events inside the heal-history cell (audit [minor] — live chips + My Requests already carry the state).
4. E2E dry run (editor→approve&run→chips→rollback→reject→viewer; restart mid-flow proves reconciliation) — needs user go for live/browser runs.

## Live-found fix — admin direct heal was dead-ended by the D4 gate (2026-07-12, FIXED)

**Symptom (found by the product owner clicking Auto Heal on an audit row as admin):** the confirm
dialog showed "Adobe credentials required — enter them for this session to run heals or rollbacks"
with **no way to enter them** — the direct-deploy path (P2: admins deploy without approval) was
unusable after any login or backend restart. Saving via *Reconfigure AEP Web SDK* does not help, and
must not: heal/rollback resolve secrets EXCLUSIVELY from the per-login session store, by design.

**Two root causes, both fixed:**
1. `DeployCredentialsDialog` was only wired into `app/approvals/page.tsx` — the audit-results page
   had no way to collect session credentials. Now `components/audit-results-real.tsx` renders it,
   with a `handleCredentialsRequired` helper that captures the 428, opens the dialog, and **retries
   the very action that was blocked** (heal or rollback) once the credentials are accepted. A
   pre-check probe (mirroring Approvals; skipped for GTM, which runs off its stored refresh token)
   opens the dialog *before* a doomed attempt.
2. `lib/audit-auto-heal-service.ts` raw-`fetch` helpers threw a bare `Error`, so `isCredentialsRequiredError`
   (`err instanceof ApiError && err.status === 428`) could never match. The AEP + Adobe Launch deploy
   triggers and both rollback helpers now throw `ApiError` carrying the HTTP status.

**Follow-up UX fix (same session, product owner: "one time if configured it should be taken from
there for the whole session"):** POST `/api/autotag/configure` now SEEDS the deploy-credentials
session store on a successful admin save (`store_deploy_credentials(current_user.id, schema)`,
best-effort — masked round-trips are restored first, an incomplete schema silently leaves the 428
flow in place). So saving the connect/reconfigure form counts as this-login credential entry and the
heal popup never re-asks; the dialog remains the fallback after a backend restart without a
reconfigure. Tests: `tests/test_configure_seeds_credentials_session.py` (2 green; the 12 existing
session-store tests untouched).

**Tests:** `tests/lib/audit-heal-credentials-428.test.ts` (5 green) locks the contract — a 428 is
recognisable, a 500 (e.g. the MySQL "Lost connection") is NOT routed into the credentials flow.
`tsc -b` green. Full jest: **9 failing suites vs the clean tree's 10 — zero new failures, and the
`^\.\./api-config$` moduleNameMapper added for this work repaired the pre-existing
`project-analytics-tool` suite** (lib/api/*.ts reach api-config relatively; jest was loading the real
Vite module and choking on `import.meta`).

## Deferred follow-ups (product owner 2026-07-12: "note in docs, will do later")
1. **"Unknown user" actor in viewer's Auto Heal history** — one heal event (`aep_impl_61_1783812896`) renders "Unknown user" instead of the actor's name (viewer pass, stop 3). Diagnose the manifest/merge actor resolution for that implementation and fix.
2. **Viewer Settings write-denial check** — viewer pass stop 4 was skipped: verify a viewer cannot change anything under Settings (UI hides controls AND backend rejects writes).
3. **In-place "Connect to <platform>" on the Approvals card** — admin approving a request on an unconnected project currently has to leave for the audit page to connect and come back; add the connect flow (D4-style dialog) directly on the Approvals card.

## Verification log
- 2026-07-11/12: per-item tests recorded in the tables above. Backend targeted totals: Phase 1–3 slice 257/258 (1 = pre-existing baseline failure), viewer+user suites 56/56, config hardening 15/15, surface gate 33/33. Frontend: `tsc -b` + `vite build` green; jest 16 new tests green (11 approvals-status + 5 AEP merge); full jest = exactly the 10 pre-existing baseline suites.

## Decisions (product owner, 2026-07-11)
1. ✅ Viewers DO see deploy-request chips (pending/approved/failed) on audit rows — viewer gets read-only access to `GET /api/deploy-requests` (all rows). No Approvals page for viewers.
2. ✅ `/api/users` list is admin-only; nothing else consumes it.
3. ✅ Loginless metadata CRUD stays OUT of scope (see below) — recorded, not fixed.

## Known pre-existing gaps (out of scope for this feature — for a later security pass)
- **Loginless metadata CRUD** in `backend/controllers/base_controller.py`: DELETE (and sibling create/update) endpoints for industries (:906), platforms (:947), environments (:976), analytics-tools (:1005), events (:2585), goals (:2647), kpi-categories (:2709), kpis (:2770) have no auth dependency at all. Colleague-owned; untouched by this feature.
- **Duplicate route registrations** in `backend/controllers/autotag_controller.py`: `/oauth`, `/create-with-property`, `/verify/{project_id}` each declared twice on the same router. Colleague-owned; untouched.
- Plaintext credentials remain stored in `auto_tag_schema_details` (this feature masks all READ paths and moves heal/rollback to session credentials; purging stored secrets is a parked follow-up).
