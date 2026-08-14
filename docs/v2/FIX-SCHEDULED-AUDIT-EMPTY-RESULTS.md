# Fix — Scheduled Audits Create Empty Website Audit Results

| Field | Value |
|-------|-------|
| **Status** | Planned |
| **Severity** | High (scheduled path broken; manual OK) |
| **Affected** | Project schedules → Website Audit Results |
| **Example** | audit_id `1715`, schedule_id `98`, project `836` |
| **Implementation plan** | [`scan-flow-implementation/PHASE-FIX-SCHEDULED-PIPELINE-EXECUTION.md`](./scan-flow-implementation/PHASE-FIX-SCHEDULED-PIPELINE-EXECUTION.md) |
| **Related** | [`AUDIT_SCHEDULER_CELERY_REDIS.md`](./AUDIT_SCHEDULER_CELERY_REDIS.md), Phase 04/05/08/09 scan-flow docs, [`MANUAL_DIAGNOSE_SCHEDULED_SCAN_TEST_CASES.md`](./MANUAL_DIAGNOSE_SCHEDULED_SCAN_TEST_CASES.md) |

---

## Problem in plain English

Manual Diagnose works: the system crawls the site and stores real findings.

Scheduled audits create a Website Audit Results row, but the crawl often never really runs. The UI then opens that empty/failed row. Because the dashboard shows the **latest** run per project, a bad scheduled run can hide a good manual result.

---

## Problem statement (technical)

Scheduled audits insert a Website Audit Results row (`RUNNING` → terminal `FAIL`) but **do not complete the durable crawl pipeline**. Manual Diagnose for the same project stores real scenarios.

### Observed symptoms

- Website Audit Results row exists (often empty / zero scenarios).
- Watchdog reasons include `not_durable`, `below_stuck_threshold`, `durable_zero_scenarios`, `awaiting_aggregate`.
- No crawl files under `backend/logs/main/*_crawl/` for the scheduled session.
- No `result_persisted` with `total_scenarios > 0` for the scheduled session.
- Discovery worker may stay idle while page workers only show manual sessions.

### Working path (manual)

```text
FastAPI → enqueue → audit.orchestrate_page_scan
  → audit.scan_page → audit.aggregate_scan → result_persisted (scenarios > 0)
```

### Broken path (scheduled)

```text
Beat sweep → claim → INSERT Website Audit Results (RUNNING)
  → try_enqueue_durable_scheduled_scan / enqueue_or_persist_failure
  → [orchestrate_* never consumed OR pipeline never starts]
  → watchdog / terminal FAIL with empty payload
```

Scheduled **deep_scan** always sets `urls=None` (deferred discovery → `audit.discover_urls` on `audit-discovery`). If discovery/orchestrator workers are unhealthy, deep schedules fail after row create.

---

## Root cause hypotheses (validate in order)

1. **Ops / topology** — Missing or unhealthy `audit-control` / `audit-discovery` / `audit-page` workers; foreign workers on a shared Redis DB stealing tasks.
2. **Enqueue → consume gap** — Task id stamped but `orchestrate_*` never received on `audit-orchestrator`.
3. **Scheduled deep dependency** — Deep always needs `audit-discovery`; page_scan does not.
4. **Product UX** — Empty FAIL becomes “latest” on the dashboard and hides good manual results.

Validate with DB `technical_details` (`celery_task_id`, `durable_orchestration`, `background_failure`, `enqueue_trigger`, `scan_type`) before coding.

---

## Hard scope constraints (mandatory)

These constraints apply to **all** work under this fix:

| Rule | Requirement |
|------|-------------|
| **No unrelated changes** | Do not touch Manual Diagnose happy path, crawler algorithms, heal, OAuth, schedule CRUD UX, or unrelated frontend modules unless required for this bug. |
| **Limited blast radius** | Changes only in the **scheduled scan trigger → durable enqueue → orchestrate/discover/page/aggregate → Website Audit Results → dashboard/results** flow. |
| **No regressions** | Manual / Diagnose / Run Now that already work must keep working. Add regression tests that prove it. |
| **SonarQube** | Zero new issues in touched files; do not degrade Quality Gate (bugs, vulnerabilities, coverage on new code). |
| **Logging** | Structured logs for the complete scheduled hop (claim → enqueue → orchestrate start → discovery/pages → aggregate → persist / terminal fail). |
| **Tests** | Unit + targeted integration/manual matrix covering success, enqueue fail, orchestrate-never-started, and dashboard latest-row behavior. |
| **Minimal diffs** | Prefer extending existing helpers (`enqueue_or_persist_failure`, recovery reasons, dashboard row builder) over new frameworks. |

### Explicitly out of scope

- Redesigning schedule CRUD / once-lifecycle (Phase 03–05 already own that).
- Changing Manual Diagnose enqueue when healthy.
- Rewriting page/deep crawler internals unless RCA proves they are the scheduled-only failure.
- Visual redesign of the Audit UI beyond correctness (empty FAIL visibility / latest-row policy).

---

## Success criteria

- [ ] Scheduled **page_scan** and **deep_scan** both produce `result_persisted` with `total_scenarios > 0` when workers are healthy.
- [ ] Control log shows `orchestrate_*` **received** within seconds of enqueue.
- [ ] Deep shows discovery worker activity (`discover_urls`).
- [ ] Crawl log file exists for the scheduled session.
- [ ] When workers/queues cannot run the job, FAIL is explicit (`technical_details.background_failure` / reason), not a silent empty completion.
- [ ] Dashboard does not prefer empty scheduled FAIL over a meaningful prior result (if product chooses that policy in Phase C4).
- [ ] Manual Diagnose regression suite remains green.
- [ ] Touched files: **zero new Sonar issues**.

---

## How Website Audit Results are shown (UI)

1. **Dashboard (`/audit`)** — `GET /analytics-presence-audit/dashboard` → `buildAuditDashboardRows()`; default **one latest row per project** by timestamp.
2. **Open results** — Navigate with `projectId` + `auditSessionId` + `auditId` (optional `skipLoading` when terminal).
3. **Detail** — `getAuditById` / `getAuditBySessionId` + `getAuditScenarios(audit.id)`.

Empty scheduled rows appear because the DB row exists but scenarios were never persisted — not because the UI fails to call the APIs.

---

## Execution

Follow phases **A → D** in:

[`scan-flow-implementation/PHASE-FIX-SCHEDULED-PIPELINE-EXECUTION.md`](./scan-flow-implementation/PHASE-FIX-SCHEDULED-PIPELINE-EXECUTION.md)

**Do Phase A (ops validation) before any code change.**
