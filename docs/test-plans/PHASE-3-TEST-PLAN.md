# Phase 3 — Approval & proof (WBS 3.1–3.6)

Status: all ✅. **No live Adobe deps to exercise the queue/approval/bundle paths** — runnable now in SQLite dev mode. The 3.3/3.6 live audit-vs-tagged-page needs a **test website URL** (DEFERRED). All routes are under `/api/deploy-requests` and require a Bearer JWT. The `deploy_requests` table is the real prod schema (`deployment_type`, `requested_by_role`, `reviewed_by_*`, `review_comment`); `deploy_request_rechecks` is a new table created by `create_all`.

> Auth/roles for manual API testing: the queue uses the real role vocabulary `{admin, reviewer, auditor, editor, publisher, viewer}`. **submit** = any non-viewer; **approve/reject** = admin or reviewer (and never your own request — separation of duties); **viewer** = read-only.

---

## 3.1 Deploy request queue
- **What to test:** submit → pending → approved/rejected/cancelled state machine + routes.
- **Preconditions:** logged-in user; a `project_id` and a `config_id` (autotag_configure row). SQLite dev mode.
- **Automated:** `pytest tests/test_deploy_request_queue.py tests/test_deploy_request_routes.py`.
- **Manual steps (API):**
  1. `POST /api/deploy-requests` body `{"project_id":1,"config_id":1,"deployment_type":"adobe"}` as an **auditor/editor** → 200, `status:"pending"`, `available_actions:["approve","reject","cancel"]`.
  2. `GET /api/deploy-requests` as an **admin/reviewer** → sees all; as the submitter → sees own only.
  3. `POST /api/deploy-requests/{id}/approve` body `{"comment":"ok"}` as a **reviewer** → 200, `status:"approved"`.
  4. Re-`approve` or `reject` the same id → **409** (terminal).
- **Pass criteria:** state transitions enforced; 409 on terminal; list scoping correct.
- **Status:** Runnable now.

## 3.2 Permission checks (roles + separation of duties)
- **What to test:** role×action matrix + SoD (no self-review, incl. admin).
- **Automated:** `pytest tests/test_deploy_request_queue.py -k role` and the route 403/SoD tests in `test_deploy_request_routes.py`.
- **Manual steps:**
  1. Submit as **viewer** → **403**.
  2. Approve as **auditor/editor/publisher/viewer** → **403**.
  3. Approve as the **same reviewer who submitted** it → **403** (separation of duties).
  4. Approve as a **different** reviewer/admin → 200.
- **Pass criteria:** matrix enforced exactly.
- **Status:** Runnable now.

## 3.3 Re-check after deploy
- **What to test:** an approved request runs the credential-free scan against the project URL, persists a linked `deploy_request_rechecks` row with pass/fail/error.
- **Preconditions:** the request is **approved**; its project has `project_domain_url`. Live scan needs a real reachable URL (DEFERRED — use mock/stub for now).
- **Automated:** `pytest tests/test_deploy_recheck.py` (stubbed scanner).
- **Manual steps (mock-ish, runnable now):**
  1. Approve a request (3.1).
  2. `POST /api/deploy-requests/{id}/recheck` → 200; with a project URL pointing at a real tagged page it returns `status:"passed"` when Web SDK/Launch (adobe) or GTM is detected; else `"failed"`; scan error → `"error"`.
  3. `GET /api/deploy-requests/{id}/rechecks` → the recheck row(s), linked by `deploy_request_id` (+ `implementation_id`).
  4. Recheck a **non-approved** request → **409**; recheck with **no project URL** → **400**; as an **unrelated viewer** → **403**.
- **Pass criteria:** verdict matches detection; linkage persisted; gates enforced.
- **Status:** Orchestration runnable now (with a stub or any URL); **live audit-vs-tagged-page DEFERRED (no test URL)**. Productionizing to background execution is a follow-up.

## 3.4 Download package
- **What to test:** a per-request zip bundling the request + rechecks (audit results) + activity log (deploy log) + the linked config's execution log.
- **Automated:** `pytest tests/test_deploy_bundle.py`.
- **Manual steps:**
  1. `GET /api/deploy-requests/{id}/bundle` as owner or approver → 200, `application/zip`, `Content-Disposition: attachment; filename="deploy-request-{id}-bundle.zip"`.
  2. Open the zip → `manifest.json` (request + `audit_results.rechecks` + `deploy_log.activity` + `deploy_execution_log`) and `summary.txt`.
  3. As an **unrelated viewer** → **403**; missing id → **404**.
- **Pass criteria:** zip opens with both members; data scoped to the request.
- **Status:** Runnable now.

## 3.5 Approval notifications
- **What to test:** submit notifies approvers; approve/reject notify the requester; cancel is silent; best-effort.
- **Preconditions:** **default OFF** — `DEPLOY_EMAIL_NOTIFICATIONS` unset → no real mail (the template still builds). To actually send: set `DEPLOY_EMAIL_NOTIFICATIONS=true` + reachable SMTP (`env_smtp_settings`).
- **Automated (no real mail):** `pytest tests/test_deploy_notifications.py` (mock SMTP / injected recording sender).
- **Manual steps (mock):** drive submit/approve/reject with notifications **off** → confirm no mail and the action still succeeds (best-effort).
- **Live email (DEFERRED, supervised):** set the env flag true + a test inbox, submit a request, confirm the approver receives "[Deploy] Review needed…". **Do NOT enable in an unattended run.**
- **Status:** Runnable now (mock); **real email DEFERRED (opt-in)**.

## 3.6 Scheduled re-check
- **What to test:** approved requests become "due" and a scheduled sweep runs the 3.3 recheck path.
- **Preconditions:** **default OFF** — `SCHEDULED_RECHECK_ENABLED` unset. Celery worker/beat + Redis required to run periodically; **not auto-started** by the app.
- **Automated:** `pytest tests/test_deploy_scheduler.py` (due logic + batch with stubbed scanner + celery smoke).
- **Manual steps (DEFERRED, supervised):**
  1. `SCHEDULED_RECHECK_ENABLED=true`, set `SCHEDULED_RECHECK_INTERVAL_SECONDS`.
  2. `celery -A services.deploy_recheck_tasks worker -l info` and `celery -A services.deploy_recheck_tasks beat -l info` (Redis up).
  3. Confirm approved, never-rechecked requests get a `deploy_request_rechecks` row each interval.
- **Pass criteria:** only approved + due requests are re-checked; nothing fires when disabled.
- **Status:** Logic runnable now (automated); **live scheduled run DEFERRED (needs Redis + a test URL + opt-in)**.
