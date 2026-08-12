# Phase FIX — Scheduled Pipeline Execution (Empty Website Audit Results)

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-fix-scheduled-pipeline` |
| **Status** | Planned |
| **Depends on** | Phase 01 (enqueue contract), Phase 04 (Beat trigger), Phase 05 (lifecycle), Phase 08 (stuck recovery), Phase 09 (UI results) |
| **Flow segment** | Sweep → enqueue → orchestrate → discover/page → aggregate → persist → Website Audit Results UI |
| **Owns** | Ops validation, scheduled enqueue observability, fail-loud when orchestrate never starts, optional dashboard latest-row policy for empty scheduled FAIL |
| **Overview** | [`../FIX-SCHEDULED-AUDIT-EMPTY-RESULTS.md`](../FIX-SCHEDULED-AUDIT-EMPTY-RESULTS.md) |

---

## Goal

Make scheduled Tag/Page/Deep audits execute the **same durable Celery crawl path** as Manual Diagnose end-to-end when workers are healthy, and **fail loudly** (queryable Website Audit Results + logs) when workers/queues cannot run the job — without changing unrelated Manual/Diagnose behavior.

---

## Mandatory constraints

| Constraint | Rule |
|------------|------|
| **Scope** | Only scheduled scan + Website Audit Results visibility for those runs |
| **No collateral** | Do not refactor Manual Diagnose, heal, OAuth, schedule CRUD UI, or crawler scoring unless RCA proves it is required for this bug |
| **No regressions** | Keep Manual / Diagnose / healthy Run Now paths unchanged in behavior |
| **SonarQube** | Zero new issues in touched files; no QG degradation |
| **Logging** | Structured correlation logs for the full scheduled hop |
| **Tests** | Cover success, failure, and regression paths before merge |
| **Diff size** | Minimal, focused; extend existing Phase 01/04/08/09 patterns |

If a change would alter Manual enqueue defaults, page worker pool settings for all triggers, or aggregate scoring — **stop** and document why; prefer a scheduled-only branch.

---

## In scope

- Ops validation of `run-audit-worker.bat` / Beat / Redis broker isolation
- `try_enqueue_durable_scheduled_scan` / `enqueue_or_persist_failure` observability for `trigger=scheduled`
- Scheduled deep deferred discovery (`urls=None` → `audit-discovery`) health gating / logging
- Watchdog / stuck recovery reason when `celery_task_id` exists but orchestrate never starts
- Optional dashboard latest-row policy so empty scheduled FAIL does not hide meaningful prior results
- Tests + structured logs for the complete scheduled flow

## Out of scope

- Manual Diagnose happy-path redesign
- Schedule CRUD / calendar UX
- Crawler algorithm / scenario scoring changes
- New Celery apps or new ID systems
- Broad frontend redesign

---

## Gaps this phase closes

- Website Audit Results row created for schedule, but crawl never runs → empty FAIL
- Weak signal when `orchestrate_*` is enqueued but never consumed
- Scheduled deep depending on idle `audit-discovery` without clear failure
- Dashboard latest-only policy promoting empty scheduled FAIL over good manual results (optional C4)

---

## Key code anchors (read-only investigation first)

| Area | Path |
|------|------|
| Schedule start / enqueue | `backend/core/audit/scheduler.py` |
| Enqueue + deep `urls=None` | `backend/core/jobs/enqueue_scan.py` |
| Enqueue contract | `backend/core/jobs/audit_enqueue_contract.py` |
| Task routes | `backend/core/jobs/audit_celery_app.py` |
| Orchestrate / discover / page / aggregate | `backend/core/jobs/audit_tasks.py` |
| Stuck recovery | `backend/core/jobs/audit_stuck_recovery.py` |
| Worker health | `backend/core/jobs/audit_worker_health.py` |
| Worker start | `run-audit-worker.bat`, `run-audit-beat.bat` |
| Dashboard latest row | `frontend/lib/audit-dashboard-rows.ts` |
| Results open | `frontend/components/audit-dashboard.tsx`, `frontend/app/audit/page.tsx` |

---

## Phase A — Ops validation (do first; no code)

### Tasks

1. Stop all Celery windows (`audit-control`, `audit-discovery`, `audit-page-*`, Beat).
2. Restart from repo root:
   - `run-audit-worker.bat`
   - `run-audit-beat.bat`
3. From `backend`, run:

   ```bat
   py -m core.jobs.audit_worker_health
   ```

4. Require:
   - `broker_reachable: true`
   - Workers: `audit-control@…`, `audit-discovery@…`, `audit-page-…`
   - `workers.foreign == []`
5. Confirm `backend/.env` matches durable Beat recipe:
   - Durable orchestration ON
   - Beat ON / API schedule loop OFF when using Beat
   - Dedicated `AUDIT_CELERY_BROKER_URL` Redis DB (avoid shared `/0` with foreign workers)
6. Create a short **once** schedule (page_scan first, then deep_scan) for a known project.

### Expected log sequence (control worker)

1. Sweep / claim / `scheduled_audit_created`
2. Enqueue success + `celery_task_id`
3. `audit.orchestrate_page_scan` **or** `audit.orchestrate_deep_scan` **received**
4. Pages / discovery progress
5. `aggregate_scan` → `result_persisted` (`total_scenarios > 0`)

### Exit criteria

- If scheduled runs succeed after restart → treat as ops incident; skip code unless C4 UX hardening is still desired.
- If row creates but step 3 never happens → proceed to Phase B.

---

## Phase B — Diagnose enqueue → consume gap

### Investigation checklist

| Check | Where |
|-------|--------|
| `celery_task_id` stamped? | Website Audit Results `technical_details` |
| Enqueue phases logged? | Crawl/application logs: `enqueue_preflight_*`, `scheduled_durable_enqueue` |
| Task received? | `backend/logs/celery/*` control log for `orchestrate_*` |
| Discovery idle? | Discovery celery log |
| Queue depth / stolen tasks? | Redis + `audit_worker_health` foreign workers |
| Preflight bypass? | `enqueue_preflight_scheduled_bypass` in `enqueue_scan.py` |

### Tasks

1. For one failing `audit_id`, dump `technical_details` and correlate enqueue logs by `audit_session_id`.
2. Confirm whether `.delay()` returned a task id that never appears as “received”.
3. Inspect Redis queue lengths for `audit-orchestrator`, `audit-discovery`, `audit-page`.
4. Confirm Beat and workers share the same broker URL.

### Exit criteria

- Written RCA: ops-only vs enqueue bug vs consumer starvation vs wrong broker.
- Decide which Phase C items are required (avoid coding unused paths).

---

## Phase C — Code hardening (only what RCA requires)

### C1 — Scheduled enqueue observability (required if gap remains)

**Allowed files (prefer):** `scheduler.py`, `enqueue_scan.py`, `audit_enqueue_contract.py` (as needed)

1. On scheduled enqueue success, log structured event with:
   - `schedule_id`, `audit_id`, `audit_session_id`, `scan_type`, `celery_task_id`, `queue`, `trigger=scheduled`, `deferred_discovery` (deep)
2. Stamp `technical_details` with the same fields plus `enqueue_at`.
3. Empty task id → terminal FAIL via existing `enqueue_or_persist_failure` (assert tests for page + deep).

**Must not:** Change Manual enqueue payload shape or Manual trigger defaults.

### C2 — Fail loud when orchestrate never starts

**Allowed files (prefer):** `audit_stuck_recovery.py`, runtime finish helpers already used by Phase 08

1. If `celery_task_id` set, durable ON, age > N minutes, and no orchestrate/page_started progress → terminal FAIL with explicit reason e.g. `orchestrate_never_started`.
2. Persist `background_failure` + operator hint: check `audit-control` / `audit-discovery` / broker.
3. Do not invent a second recovery framework; extend existing reason codes / skip reasons.

**Must not:** Change recovery thresholds for healthy Manual in-flight runs unless the predicate is clearly `enqueue_trigger=scheduled` (or equivalent stamp).

### C3 — Deep scan discovery dependency (scheduled only)

**Allowed files (prefer):** `enqueue_scan.py`, `audit_worker_health.py`, deep orchestrate task logging

1. For scheduled deep preflight: require or clearly fail when `audit-discovery` consumer is missing.
2. Keep scheduled deep `urls=None` (do not collapse to one-page).
3. Log discovery dispatch and discovery worker receive.

**Must not:** Force Manual deep to change URL semantics.

### C4 — Dashboard “latest” policy (optional product)

**Allowed files (prefer):** `frontend/lib/audit-dashboard-rows.ts` (+ minimal results UI if needed)

1. Prefer latest **meaningful** result (e.g. scenarios / non-empty pipeline) over empty scheduled FAIL — **or** keep latest-by-time but surface `background_failure` clearly.
2. Add/extend unit tests in `frontend/tests/lib/audit-dashboard-rows.test.ts`.

**Must not:** Redesign the dashboard layout or pagination model beyond row selection / provenance display.

---

## Phase D — Tests, logging, Sonar

### Required structured logs (complete scheduled flow)

| Event / phase | Minimum fields |
|---------------|----------------|
| `schedule_sweep` / `schedule_claim` | `schedule_id`, `status`, `execution_source=scheduler` |
| `scheduled_audit_created` | `schedule_id`, `audit_session_id`, `audit_id`, `scan_type` |
| `enqueue_preflight_*` / enqueue success/fail | `trigger=scheduled`, `celery_task_id?`, `reason?`, `queue?` |
| `orchestrate_*` start | `audit_session_id`, `audit_id`, `scan_type`, `deferred_discovery?` |
| `discover_urls` (deep) | `audit_session_id`, page count / status |
| `page_started` / page terminal | `audit_session_id`, `page_url`, `status` |
| `aggregate_scan` / `result_persisted` | `audit_session_id`, `total_scenarios`, `overall_status` |
| Recovery / `orchestrate_never_started` | `audit_id`, `reason`, `background_failure` |

Reuse Phase 01 field dictionary naming; do not invent parallel correlation IDs.

### Automated tests (must add/extend)

| ID | Area | Assert |
|----|------|--------|
| T1 | Scheduled page enqueue | Stamps `scheduled`, `schedule_id`, `celery_task_id`, `enqueue_trigger=scheduled` |
| T2 | Scheduled deep enqueue | Passes `urls=None` / deferred discovery; stamps task id |
| T3 | Enqueue blocked | Terminal FAIL + schedule `trigger_failed` (or equivalent); no silent RUNNING forever |
| T4 | Orchestrate never started | Recovery marks FAIL with explicit reason + `background_failure` |
| T5 | Manual regression | Manual page enqueue / contract still succeeds with prior expectations |
| T6 | Dashboard rows (if C4) | Empty scheduled FAIL does not displace meaningful prior latest when policy enabled |
| T7 | Provenance | `resolveAuditProvenance` still marks scheduled rows correctly |

Prefer existing suites:

- `backend` schedule beat / enqueue contract tests
- `frontend/tests/lib/audit-dashboard-rows.test.ts`

### Manual test matrix (no regressions)

| Case | Trigger | Scan type | Expect |
|------|---------|-----------|--------|
| M1 | Manual | page_scan | scenarios > 0 (baseline; must stay green) |
| M2 | Manual | deep_scan | scenarios > 0 (if used in env; no behavior change) |
| S1 | Scheduled once | page_scan | orchestrate received → scenarios > 0 |
| S2 | Scheduled once | deep_scan | discover_urls activity → scenarios > 0 |
| S3 | Scheduled | workers stopped | clear FAIL + `background_failure` |
| S4 | Scheduled | foreign worker on broker | health degraded; document isolation |
| U1 | UI | open latest | Website Audit Results shows terminal row + scenarios when pipeline ran |
| U2 | UI | empty FAIL (if C4) | does not silently replace good prior as “the” result without signal |

### Sonar / Quality Gate checklist

- [ ] No new bugs / vulnerabilities / code smells in touched files
- [ ] New code covered by tests (failure branches included)
- [ ] Avoid deep nesting / duplicated blocks; extract small helpers if complexity rises
- [ ] No unused imports, empty catches, or hardcoded secrets
- [ ] Keep functions focused; do not expand unrelated modules “while here”

### Log proof pack (attach to PR / ticket)

- Control celery log (enqueue → orchestrate received → aggregate)
- Discovery celery log (deep only)
- Application / crawl session file
- `audit_worker_health` JSON snapshot
- DB row `technical_details` for the audit_id
- Screenshot or API dump of Website Audit Results for that session

---

## Implementation order

| Step | Owner | Effort | Gate |
|------|-------|--------|------|
| A Ops restart + health | Ops/Dev | 30–60 min | Scheduled success? stop or continue |
| B RCA on one failing audit | Dev | 1–2 h | Written root cause |
| C1 Observability | Dev | S | Logs/DB stamps complete |
| C2 Fail loud | Dev | M | No silent empty pipeline |
| C3 Deep discovery preflight | Dev | S–M | Deep cannot silently enqueue without discovery |
| C4 Dashboard policy | FE | S | Latest row not misleading |
| D Tests + Sonar + matrix | Dev/QA | M | All cases green; zero new Sonar issues |

---

## Done criteria

- [ ] Scheduled page + deep store real Website Audit Results (`total_scenarios > 0`) when topology is healthy
- [ ] Missing workers / never-started orchestrate → explicit `technical_details` reason
- [ ] Manual / Diagnose regression tests green
- [ ] Complete-flow structured logs present for scheduled success and failure
- [ ] Health topology documented (`run-audit-worker.bat`)
- [ ] Touched files: **zero new Sonar issues**; QG not degraded
- [ ] Diff limited to scheduled + Website Audit Results flow (no unrelated drive-bys)

---

## Rollback

- Revert only C1–C4 commits; leave ops docs intact.
- Feature behavior should degrade to prior Phase 04/08 behavior (row + existing recovery), not break Manual.
- Ops rollback: restore previous Redis DB / worker start if broker isolation caused issues.

---

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-fix-scheduled-pipeline.

Read and follow:
docs/v2/FIX-SCHEDULED-AUDIT-EMPTY-RESULTS.md
docs/v2/scan-flow-implementation/PHASE-FIX-SCHEDULED-PIPELINE-EXECUTION.md
docs/v2/scan-flow-implementation/PHASE-01-correlation-and-enqueue-contract.md
docs/v2/scan-flow-implementation/PHASE-04-scheduler-beat-trigger.md
docs/v2/scan-flow-implementation/PHASE-08-failure-stuck-recovery.md
docs/v2/scan-flow-implementation/PHASE-09-ui-results-and-traceability.md
docs/v2/AUDIT_SCHEDULER_CELERY_REDIS.md
docs/v2/scan-flow-implementation/README.md

Mission:
1) Run Phase A ops validation before coding. If scheduled audits work after healthy workers, document and only do optional C4 if product still wants it.
2) If enqueue→orchestrate gap remains, implement only the Phase C items justified by RCA (C1/C2/C3/C4).
3) Add structured logs for the complete scheduled hop and tests T1–T7 as applicable.
4) Prove Manual regression (T5 / M1) still passes.
5) Zero new Sonar issues; minimal scoped diffs.

Constraints:
- Do NOT change unrelated Manual Diagnose behavior, crawlers, heal, or schedule CRUD.
- Limit work to scheduled scan + Website Audit Results flow.
- Do NOT introduce regressions.
- Prefer extending existing enqueue/recovery/dashboard helpers.

Deliverable summary: RCA, files touched, behavior, tests, log samples, Sonar note, follow-ups.
```
