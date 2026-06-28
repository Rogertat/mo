# Accelerator XDR — Implementation Report (Phases 0–4)

**Scope of this report:** the full multi-phase build tracked in
[../AEP-Implementation-Progress.md](../AEP-Implementation-Progress.md) — AEP "build-now,
switch-on-later" foundations (Phase 0), deploy setup & saved settings (Phase 1),
website tracking / Web SDK (Phase 2), **approval & proof** (Phase 3), and **fix-one /
preview / rollback** (Phase 4).

**Ground truth:** derived from the working-tree diff (read-only `git status`/`git diff`)
on branch `feature/r_ui`, cross-checked against the progress doc. No discrepancies were
found between what the progress doc claims and what the code shows (see §4).

**Regression baseline:** **67 failed / 1149 passed / 9 skipped** (2026-06-25). The 67 are
pre-existing (auth/bcrypt + stale `get_db` mocks), unrelated to this work and unchanged
throughout. The passed count grew from 836 (start of Phase 0) to 1149.

**Safety posture:** every Adobe-touching path is **behind a mock** — no live Reactor/AEP/IMS
write was made. `TAGS_MODE` stays `mock`; `AEP_MODE=auto` resolves to Mock (Platform 403);
new email + scheduler features ship **default-OFF**. The 25 visible Launch properties are
live client production and were never touched.

---

## 1. Executive summary (plain language)

This work turned the Adobe deploy tool from a one-shot, cloud-only AEP stub into a
**governed, provable deploy pipeline**, and laid all the scaffolding to flip the Adobe
parts from simulated to live with config + an entitlement (no rewrite).

- **Phase 0** built the "build-now, switch-on-later" machinery: a read-only **preflight**
  probe, an **AEPClient** interface (Mock + Real) chosen by an `AEP_MODE` factory, and
  config-driven IDs — so the cloud steps run simulated today and go live automatically when
  Adobe entitlement arrives.
- **Phase 1** made deploy settings persist in the DB, gave the deploy a **step-by-step
  screen** with a per-step **"Mock" badge** and a **preflight banner** ("AEP not connected —
  cloud steps simulated"), plain-language Adobe error messages, and built the missing
  **datastream / data-link** module behind the mock.
- **Phase 2** unified the previously cloud-only Web SDK path with a **Tags sub-flow** (alloy
  extension → XDM data elements → Web SDK rules → build/publish) and wired the cloud
  datastream id end-to-end into the tag — all behind mocks, live-Reactor deferred.
- **Phase 3 (this session's focus)** added a full **deploy approval workflow**: submit →
  pending → approve/reject/cancel, **role-based permissions with separation of duties**, a
  **post-deploy re-check** (reusing the credential-free scanner) linked to each request,
  a one-click **download package** (zip of audit + deploy log), **approval emails**
  (default-OFF), and a **scheduled re-check** (Celery, default-OFF).
- **Phase 4** added **scope-to-one fixes**, a **dry-run preview diff**, and a **rollback
  plan + executor** over the existing deploy manifest — all behind injectable mocks.

**Why it matters:** before, an Adobe deploy was unaccountable and dead-ended without AEP
access. Now a deploy is requested, reviewed by the right role, proven on the live page,
packaged for the record, and reversible — and the whole thing ships today on mocks, with a
clear, small path to live.

---

## 2. Before → After (per area)

| Area | Before | After |
|---|---|---|
| **AEP cloud deploy** | Dead-ended at the tenant step when the key wasn't entitled (Platform 403). | Runs datatypes→field-group→schema→dataset→**datastream** behind `MockAEPClient`; completes "simulated"; flips live via `AEP_MODE=auto` + entitlement with no code change. |
| **Web SDK vs Tags** | Web SDK path was **cloud-only** and never touched Tags; the two paths were mutually exclusive. | One unified path runs cloud **+** Tags (alloy extension, XDM data elements, Web SDK rules, build/publish); datastream id flows into the tag. (mock; live-Reactor deferred) |
| **Deploy visibility** | Opaque single action; raw Adobe errors. | Step-by-step screen with **Mock** badges + a **preflight banner**; Adobe/HTTP errors mapped to plain messages + next action. |
| **Deploy approval** | **None** — anyone could trigger a deploy. | Full **submit → pending → approve/reject/cancel** queue, persisted in the real `deploy_requests` table. |
| **Permissions** | A single admin lock. | Real role matrix `{admin, reviewer, auditor, editor, publisher, viewer}`: submit = non-viewer; approve/reject = admin/reviewer; **separation of duties** (no self-review, incl. admin). |
| **Proof of deploy** | No post-deploy verification tied to anything. | **Re-check** reuses the credential-free scanner against the deployed URL and records pass/fail per request. |
| **Audit/record export** | Audit Excel only, not deploy-linked. | One-click **zip package** per request: request + re-checks + activity log + the config's execution log. |
| **Notifications** | None. | Email on submit/approve/reject (default-OFF, opt-in, best-effort). |
| **Scheduled validation** | None. | Celery task re-checks approved deploys on a schedule (default-OFF, not auto-started). |
| **Fix / undo** | Whole-deploy heal/rollback only. | **Scope-to-one** fix, **dry-run preview** diff, and a **rollback plan** over the manifest (mock; live rollback = existing `execute_adobe_rollback`). |

---

## 3. Scope vs delivered (every WBS item, verified in code)

Legend — **Status**: Implemented (code + tests verified) · Partial · Not-found · Not-started.
**Real/Mock**: Live (runs against real Adobe) · Mock (behind a mock; live deferred) · N/A.

| WBS | Item | Status | Real/Mock | Evidence (file · test) |
|---|---|---|---|---|
| 0.1 | Preflight access module | Implemented | Mock (read-only probe) | `services/adobe_preflight.py` · `test_adobe_preflight.py` |
| 0.2 | AEP client interface + Mock | Implemented | Mock | `services/aep_client.py` · `test_aep_client.py` |
| 0.3 | Mode switch + factory | Implemented | N/A | `env_defaults.env_aep_mode` · `test_aep_mode_factory.py` |
| 0.4 | Config-driven IDs | Implemented | N/A | `services/aep_config.py` · `test_aep_config.py` |
| 0.5 | Test harness + CI gate | Implemented | N/A | `tests/conftest.py`, `.github/workflows` · `test_aep_test_harness.py` |
| 1.0 | Audit/scan hardening | Implemented | N/A (mock); live URL deferred | `routers/quick_scan_routes.py` · `test_audit_excel_export.py` |
| 1.1 | Persist deploy settings | Implemented | N/A | `auto_tag_schema_details` (existing) · `test_deploy_settings_persistence.py` |
| 1.2 | Step screen + mock badge | Implemented | Mock | `frontend/lib/deploy-step-view.ts` · `deploy-step-view.test.ts` |
| 1.3 | Plain error messages | Implemented | N/A | `services/adobe_error_messages.py` · `test_adobe_error_messages.py` |
| 1.4 | Cloud setup behind mock | Implemented | **Mock** (live-AEP deferred) | `services/aep_cloud_setup.py` · `test_aep_cloud_setup.py` |
| 1.5 | Datastream + dataset binding | Implemented | **Mock** (live-AEP deferred; payload unvalidated) | `services/aep_datastream.py` · `test_aep_datastream.py` |
| 1.6 | Preflight banner | Implemented | Mock | `frontend/lib/aep-preflight-banner.ts` · `aep-preflight-banner.test.ts` |
| 2.0 | Path unification | Implemented | Mock | `services/websdk_tags_setup.py` · `test_websdk_tags_setup.py` |
| 2.1 | Web SDK extension install | Implemented | **Mock** (live-Reactor deferred) | `services/websdk_extension.py` · `test_websdk_extension.py` |
| 2.2 | Goal-driven Web SDK rules + XDM | Implemented | **Mock** (live-Reactor deferred; payload unvalidated) | `services/websdk_rules.py` · `test_websdk_rules.py` |
| 2.3 | Build + publish (Web SDK) | Implemented | **Mock** (live-Reactor deferred) | `services/websdk_publish.py` · `test_websdk_publish.py` |
| 2.4 | Environments + host check | Implemented | Mock | `services/websdk_environments.py` · `test_websdk_environments.py` |
| 2.5 | "Ready" status indicator | Implemented | N/A | `services/deploy_readiness.py`, `frontend/lib/deploy-readiness.ts` · `test_deploy_readiness.py` |
| 2.6 | End-to-end link (cloud↔tag) | Implemented | **Mock** (live-AEP E2E deferred) | `services/aep_tag_link.py` · `test_end_to_end_link.py` |
| 3.1 | Deploy request queue | Implemented | N/A | `models.DeployRequestDB`, `routers/deploy_request_routes.py` · `test_deploy_request_queue.py`, `test_deploy_request_routes.py` |
| 3.2 | Permission checks + SoD | Implemented | N/A | `services/deploy_request_queue.py` (`APPROVER_ROLES`, `can_submit_deploy`) · `test_deploy_request_*` |
| 3.3 | Re-check after deploy | Implemented | **Mock** (live audit deferred — no test URL) | `services/deploy_recheck.py`, `deploy_recheck_runner.py` · `test_deploy_recheck.py` |
| 3.4 | Download package | Implemented | N/A | `services/deploy_bundle.py` · `test_deploy_bundle.py` |
| 3.5 | Approval notifications | Implemented | **Mock** (default-OFF; real email opt-in) | `services/deploy_notifications.py` · `test_deploy_notifications.py` |
| 3.6 | Scheduled re-check | Implemented | **Mock** (default-OFF; not auto-started) | `services/deploy_scheduler.py`, `deploy_recheck_tasks.py` · `test_deploy_scheduler.py` |
| 4.1 | Fix a single flagged issue | Implemented | **Mock** (live-Reactor deferred) | `services/deploy_fix.py` (`select_manifest_entity`…) · `test_deploy_fix.py` |
| 4.2 | Preview before apply | Implemented | Mock | `services/deploy_fix.py` (`diff_manifests`, `build_fix_preview`) · `test_deploy_fix.py` |
| 4.3 | Undo / rollback | Implemented | **Mock** (live rollback = existing `adobe_rollback_service`) | `services/deploy_fix.py` (`plan_rollback`, `execute_mock_rollback`) · `test_deploy_fix.py` |

**No item is Not-found or fabricated.** Every row's file and test exist in the tree and pass
in the suite.

---

## 4. What changed (from the diff)

### New backend services (`backend/services/`)
Phase 0–2: `adobe_preflight.py`, `aep_client.py`, `aep_config.py`, `aep_cloud_setup.py`,
`aep_datastream.py`, `aep_tag_link.py`, `adobe_error_messages.py`, `tags_client.py`,
`websdk_tags_setup.py`, `websdk_extension.py`, `websdk_rules.py`, `websdk_publish.py`,
`websdk_environments.py`, `deploy_readiness.py`.
Phase 3–4: `deploy_request_queue.py`, `deploy_recheck.py`, `deploy_recheck_runner.py`,
`deploy_scheduler.py`, `deploy_recheck_tasks.py` (Celery), `deploy_bundle.py`,
`deploy_notifications.py`, `deploy_fix.py`.

### New backend route group — `routers/deploy_request_routes.py` (prefix `/api/deploy-requests`, registered in `main.py`)
| Method · Path | Purpose | Auth |
|---|---|---|
| `POST /api/deploy-requests` | Submit a deploy request | non-viewer |
| `GET /api/deploy-requests` | List (approver: all; else own) | any |
| `GET /api/deploy-requests/{id}` | Fetch one | owner/approver |
| `POST /api/deploy-requests/{id}/approve` | Approve (notify requester) | admin/reviewer, not own |
| `POST /api/deploy-requests/{id}/reject` | Reject | admin/reviewer, not own |
| `POST /api/deploy-requests/{id}/cancel` | Cancel | owner/approver |
| `POST /api/deploy-requests/{id}/recheck` | Run a post-deploy re-check | owner/approver, approved |
| `GET /api/deploy-requests/{id}/rechecks` | List re-checks | owner/approver |
| `GET /api/deploy-requests/{id}/bundle` | Download zip package | owner/approver |

### New models / tables (created by `create_all(checkfirst=True)`; verified read-only against prod)
- `DeployRequestDB` → `deploy_requests` — **already existed in prod**; the model now matches its DDL exactly (`deployment_type`, `requested_by_role`, `reviewed_by_*`, `review_comment`, FKs to projects/autotag_configure/users).
- `DeployRequestRecheckDB` → `deploy_request_rechecks` — **new** (confirmed absent in prod before adding).

### Modified backend (tracked)
`models.py` (+81, the new tables), `env_defaults.py` (+57: AEP/Tags modes + notification/scheduler flags), `main.py` (+3: include the new router), `autotag_main.py` (+529/−152: the AEP cloud + Web SDK/Tags integration behind the client interfaces), `pytest.ini` (markers + thread timeout), `requirements.txt` (`pytest-timeout`), `tests/conftest.py` (AEP/HTTP mock fixtures), `routers/quick_scan_routes.py` (observability), `tests/test_adobe_credentials.py` (missing-import fix).

### New frontend (`frontend/lib/`)
Pure, jest-tested view-models: `deploy-step-view.ts` (1.2), `aep-preflight-banner.ts` (1.6),
`deploy-readiness.ts` (2.5), `deploy-request-queue.ts` (3.1). Modified: `app/auto-tag/process/[id]/page.tsx`
(Mock badge + preflight banner) and `lib/api/autotag-api.ts` (`mock?`/`simulated?` fields).

### New config / env (all safe defaults)
`AEP_MODE` (auto), `TAGS_MODE` (mock, no `auto`), `AEP_SANDBOX_NAME`, datastream id config,
`DEPLOY_EMAIL_NOTIFICATIONS` (**false**), `SCHEDULED_RECHECK_ENABLED` (**false**),
`SCHEDULED_RECHECK_INTERVAL_SECONDS` (86400), `CELERY_BROKER_URL`/`REDIS_URL`.

---

## 5. Resulting state — how a user uses it end-to-end

1. **Configure a deploy** (existing Deploy wizard, `13-deploy-configure-id`) → settings persist
   in the DB.
2. **Submit for approval** — `POST /api/deploy-requests` (an auditor/editor). It lands `pending`.
   Approvers are notified (if email is enabled).
3. **Review** — an admin/reviewer (not the submitter) approves or rejects with a comment;
   the requester is notified. The deploy runs via the existing process screen
   (`14-deploy-process-id`), whose cloud steps show the **Mock** badge and the **preflight
   banner** while AEP is unentitled.
4. **Prove it** — `POST …/recheck` runs the credential-free scan against the project's URL and
   records pass/fail (Web SDK / Launch / GTM presence), linked to the request. A scheduled
   sweep can repeat this (when enabled).
5. **Package the record** — `GET …/bundle` downloads a zip (request + re-checks + deploy log +
   execution log) for the audit trail.
6. **Fix / undo** — scope a fix to a single rule/data element, preview the diff, or plan a
   rollback over the deploy manifest (live apply/rollback deferred to a test property).

The **queue, re-check, bundle, notifications and scheduler are API-only** (no new screens were
built — Phase 3/4 frontend was intentionally limited to pure view-models). They're exercised via
the routes in §4. The only new on-screen surface is the Mock badge + preflight banner on the
existing deploy process page.

### Visual evidence (captured live on SQLite — see §8 + [api-evidence.md](./api-evidence.md))

**The AEP deploy runs simulated/behind-mocks today** — the Deploy Process page shows the **1.6
preflight banner** ("AEP not connected — cloud steps simulated") and a **"Mock" badge (1.2/1.4) on
every AEP cloud step** (Tenant ID, XDM Data Types, Field Group, Web Event Schema/Dataset, Data Link):

![Deploy Process — preflight banner + per-cloud-step Mock badges](./screenshots/07-deploy-process-mock-badges.png)

**The full Phase-3 approval API** (no new screens; exercised via these routes, proven in
`api-evidence.md`):

![Swagger — Deploy Request Queue routes](./screenshots/06-swagger-deploy-routes.png)

The submit → separation-of-duties (403 on self-approve) → approval by a *different* admin (200) →
package download (zip with the deploy log) flow is captured response-by-response in
[`api-evidence.md`](./api-evidence.md), with the real bundle at
[`screenshots/bundle-sample.zip`](./screenshots/bundle-sample.zip).

---

## 6. Manual testing required (lead's checklist)

See the per-phase **[../test-plans/](../test-plans/)** for full numbered steps. The items
below need supervised attention / live access and were **not** run in this build.

### Runnable now (no Adobe creds) — recommended smoke
- [ ] **Approval flow (SQLite dev mode):** log in as the seeded admin, then via the API
  (Bearer JWT): submit (auditor) → 200 pending; approve as a *different* reviewer → 200;
  re-approve → 409; submit as viewer → 403; approve your own → 403. *Why:* core governance.
- [ ] **Re-check + bundle:** approve a request whose project has a real `project_domain_url`,
  `POST …/recheck`, then `GET …/bundle` → open the zip (manifest.json + summary.txt).
  *Why:* proof + record export. *Pass:* verdict matches page tags; zip scoped to the request.
- [ ] **Deploy screen Mock badge + banner:** run a deploy in SQLite mode → cloud steps show
  **Mock**; banner reads "AEP not connected — cloud steps simulated".

### DEFERRED — needs real Adobe creds + a designated **throwaway test Launch property** (never the 25 client props)
- [ ] **2.1 alloy extension install** (live-Reactor): `TAGS_MODE=live` + test property; verify `edgeConfigId`.
- [ ] **2.2 Web SDK rules + XDM** (live-Reactor): verify the send-event XDM shape. ⚠️ payload not live-validated.
- [ ] **2.3 build + publish to staging** (live-Reactor). ⚠️ publish-to-staging transition not live-validated.
- [ ] **2.4 environments/host check** (live read-only).
- [ ] **4.1 re-apply one entity** (live-Reactor) and **4.3 rollback** (live `execute_adobe_rollback`) on the test property.

### DEFERRED — needs AEP entitlement + a confirmed sandbox + datastream
- [ ] **1.4 schema/dataset**, **1.5 datastream** (⚠️ Edge Config payload not live-validated), **2.6 cloud↔tag E2E** — re-verify read-only (`GET schemaregistry/stats`) before any live write.

### DEFERRED — needs a test website URL
- [ ] **3.3 / 3.6 live audit-vs-tagged-page** — the credential-free re-check against a real tagged page.

### Opt-in (supervised), not for unattended runs
- [ ] **3.5 real email:** `DEPLOY_EMAIL_NOTIFICATIONS=true` + a test inbox.
- [ ] **3.6 scheduled run:** `SCHEDULED_RECHECK_ENABLED=true` + Redis + Celery worker/beat.

---

## 7. Known gaps / risks / follow-ups

- **Deferred live tests** (above): live-Reactor for 2.1–2.4 / 4.1 / 4.3; live-AEP for 1.4 / 1.5 / 2.6.
  All coded + mock-tested, never run live (no test property / sandbox entitlement).
- **Three unvalidated payload shapes** (best-effort to spec): 2.2 alloy data-element/send-event,
  2.3 publish-to-staging transition, 1.5 datastream Edge Config — validate read-only before any live write.
- **Stale role allowlist:** `routers/base_routes.py:2291` user-management allows only
  `{"admin","editor","viewer"}`, but the real DB has `{…, reviewer, auditor, publisher}`. Pre-existing;
  untouched here — would reject creating a reviewer/auditor user via that endpoint.
- **Re-check runs inline:** the `/recheck` route calls the (deferred) live scanner inline;
  productionize to **background execution** (mirroring quick-scan's `run_in_executor`) before live use.
- **Phase 3/4 are API-only:** no queue/recheck/bundle UI was built (intentional). A UI pass is a follow-up.
- **Notifications/scheduler ship default-OFF** by design — enabling is a supervised step.
- **Frontend test infra:** the broader jest suite has 22 pre-existing failures (`import.meta.env` not parsed by
  ts-jest); run `npm ci` in `frontend/` to ensure `ts-jest` is present before jest/tsc.
- **No git operations were performed** during this run (per instruction) — nothing is committed.

---

## 8. Appendix — running locally & screenshots

### Run in SQLite dev mode (safe; never prod MySQL)
```powershell
# backend (:8000) — SQLite, seeds admin automatically
$env:USE_SQLITE = "true"
cd backend; python start_backend.py
# frontend (:3000)
cd frontend; npm ci; npm run dev
```
- **Seeded admin:** `tkadmin@xerago.com` / `Xera@123` (created by `init_admin_user` in SQLite mode).
  Do **not** create users against prod.
- Backend has **no auto-reload** — restart `python start_backend.py` after backend changes.

### Test suite (baseline gate)
From `backend/` with the venv, the canonical no-hang command (see
[../test-plans/INDEX.md](../test-plans/INDEX.md)); expect **67 failed / 1149 passed / 9 skipped**.

### Screenshots & live evidence (captured 2026-06-25, supervised, SQLite dev mode)
Captured against the running **SQLite** backend (`/health/pool` → `"database_url": "sqlite"`,
`environment: development`) — verified before any write. Auth used the seeded admin
`tkadmin@xerago.com` (one runtime fix was required: the stale SQLite `users` table was missing
the `allowed_domain` column, which broke login with a 500; adding the column to the **throwaway
dev DB** fixed it — the same gap the live MySQL handles via its startup `ALTER`). All deploy-request
data is throwaway SQLite; no Adobe calls, no prod writes, no git.

**Screenshot index**

| # | File | What it shows | Real / Mock |
|---|---|---|---|
| 1 | [`screenshots/01-home-dashboard.png`](./screenshots/01-home-dashboard.png) | Authenticated home (Audit/Diagnose landing) — confirms the app + JWT auth render | Real app |
| 2 | [`screenshots/03-settings.png`](./screenshots/03-settings.png) | Settings → Integrations (SSO, Web Proxy) + the **Activity** tab the deploy log reads from | Real app |
| 3 | [`screenshots/08-deploy-configure.png`](./screenshots/08-deploy-configure.png) | **Deploy Configure wizard** — Integration=AEP, AEP credentials step → Launch setup (Phase-1 deploy setup, persisted in DB) | Real app |
| 4 | [`screenshots/07-deploy-process-mock-badges.png`](./screenshots/07-deploy-process-mock-badges.png) | **KEY** — Deploy Process page in a populated run: the **1.6 preflight banner** "AEP not connected — cloud steps simulated" + per-cloud-step **"Mock" badges (1.2/1.4)** on Tenant ID / XDM Data Types / Field Group / Web Event Schema / Web Event Dataset / Data Link, with the Tags steps pending | **Mock / simulated** |
| 5 | [`screenshots/05-deploy-process.png`](./screenshots/05-deploy-process.png) | Deploy Process page (auto fallback) — log reads *"starting with **mock** process… 🚀 Starting **simulated** Auto-Tag process…"* | **Mock / simulated** |
| 6 | [`screenshots/06-swagger-deploy-routes.png`](./screenshots/06-swagger-deploy-routes.png) | Swagger "Deploy Request Queue" — all **9 new routes** (submit/list/get/approve/reject/cancel/recheck/rechecks/bundle) | Real API surface |
| — | [`screenshots/bundle-sample.zip`](./screenshots/bundle-sample.zip) | A real downloaded 3.4 package (manifest.json + summary.txt) from `GET …/{id}/bundle` | Real artifact |

**Live API evidence:** [`api-evidence.md`](./api-evidence.md) — the actual submit → SoD-403 →
cross-approver-200 → recheck-409 → cancel → terminal-409 → list → **bundle (zip)** responses,
captured live on SQLite.

**Populated deploy screens (supervised add-on):** the deploy **configure wizard** (#3) and a
fully *populated* deploy run with per-cloud-step **Mock badges** + the **preflight banner** (#4)
were captured by seeding **one throwaway project + a canned "simulated" implementation result**
into the SQLite dev DB — **no deploy was triggered and no Adobe call was made** (the steps are
static `result.mock:true` data the page renders). The **queue / approve / re-check / bundle have
no UI** (API-only) — proven via [`api-evidence.md`](./api-evidence.md) + Swagger (#6). The login
*form* isn't shown because the seeded JWT redirects straight to the home.

### How to run locally (SQLite dev mode)
See §8 top. Backend on `:8000` (`USE_SQLITE=true`, `python start_backend.py`), frontend on
`:3000` (`npm ci; npm run dev`). Seeded admin `tkadmin@xerago.com` / `Xera@123`.
