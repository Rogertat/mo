# Phase 06 — Celery/Redis Scan Execution

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-06-celery-scan` |
| **Status** | Completed |
| **Depends on** | Phase 01 |
| **Flow segment** | Celery/Redis → Worker → Scan (Tag / Page / Deep) × platforms |
| **Owns** | Orchestrator/page/discovery task logging, page-level status, platform scan entry logs |

---

## Goal

Ensure workers pick up tasks and execute scans with structured logs at task start, page start/complete/fail, and platform detection — for **GTM, Adobe Launch, AEP** across **tag_scan, page_scan, deep_scan** — without dropping correlation context (`audit_session_id`, `schedule_id`, `task_id`).

## In scope

- `audit.orchestrate_tag_scan` / `page_scan` / `deep_scan`
- `audit.discover_urls`, `audit.scan_page`
- Propagation of correlation fields into worker logs / crawl logs
- Partial page failure: mark page failed, continue remaining pages
- Platform adapter entry/exit logs (`launch`, `gtm`, `aep_websdk`)

## Out of scope

- Changing scoring formulas
- Aggregate terminalization (Phase 07) except ensuring page failures are visible to aggregate
- UI

## Gaps this phase closes

- Insufficient page-level / task-level structured logs
- Correlation loss inside workers (`request_id=N/A`)
- Partial failures not consistently recorded for later aggregation

## Investigation checklist

1. Read `backend/core/jobs/audit_tasks.py`, `enqueue_scan.py`.
2. Read Tag/Page/Deep services and platform registry.
3. Inspect crawl log writers (`AuditLogger`, `durable_crawl_log`).
4. Confirm failed page persistence path into `audit_page_collections`.

## Implementation tasks

1. At each Celery task entry: log `task_id`, `audit_session_id`, `audit_id`, `schedule_id?`, `platform`, `scan_type`, `execution_source=Celery`, `status=started`.
2. Page loop: log `page_url`, `page_status=started|passed|failed`, errors without aborting whole deep/page scan incorrectly.
3. Ensure failed pages persist a collection/scenario record aggregatable later.
4. Platform scanner: log detection + summary counts.
5. Do not strip `technical_details` correlation keys during progress updates.

## Required logs

| Event | Fields |
|-------|--------|
| task_started | task_id, scan_id, project_id, platform, scan_type, schedule_id?, execution_source=Celery |
| page_started / page_completed | page_url, page_status, scan_id, task_id |
| page_failed | page_url, page_status=failed, error, scan_id |
| platform_scan_result | platform, status, summary metrics |
| task_finished_handoff | status=aggregating\|failed, scan_id |

## Tests

- Unit/integration: page failure recorded, siblings continue (where architecture allows)
- Task logging includes correlation keys (mock logger)
- Regression: existing tag/page/deep tests, platform tests
- Matrix note: launch/gtm/aep_websdk × tag/page/deep (automate what is feasible; document manual soak for heavy deep)

## Sonar / Quality Gate

- Avoid logging entire page HTML/payloads (noise + possible sensitive data)
- Keep cognitive complexity down in task wrappers
- Cover new failure branches

## Done criteria

- [x] Worker tasks log correlation at start/end
- [x] Partial page failure persisted + logged
- [x] Platform entry/exit logged for all three platforms
- [x] Tests green; no new Sonar issues

### Completion notes (2026-08-10)

- Added `backend/core/jobs/audit_worker_trace.py` (task/page/platform/handoff helpers; `execution_source=Celery`)
- Wired orchestrate tag/page/deep, `discover_urls`, `scan_page`, aggregate handoff, Tag Scan parse, correlation-key preserve on phase/platform stamps
- Tests: `test_audit_worker_trace.py` + eager task regression — 18 passed (`-o addopts=`)
- Manual soak still recommended for heavy deep × launch/gtm/aep_websdk

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-06-celery-scan.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-06-celery-scan-execution.md
docs/v2/scan-flow-implementation/PHASE-01-correlation-and-enqueue-contract.md
docs/v2/THREE_SCAN_SYSTEM_COMPREHENSIVE.md
docs/v2/scan-flow-implementation/README.md

Mission:
1) Investigate Celery orchestrator/page/discovery tasks and Tag/Page/Deep + platform adapters.
2) Add structured correlation logs across task and page lifecycle.
3) Ensure partial page failures are recorded and remaining pages continue.
4) Preserve schedule_id/audit_session_id/task_id through worker execution.
5) Test; zero new Sonar issues; protect Quality Gate coverage on new code.

Constraints:
- Do not redesign aggregate scoring (Phase 07).
- Do not change schedule CRUD/Beat claim.
- Minimize log volume; structured fields over verbose dumps.

Deliverable summary: files, behavior, tests, logs, follow-ups.
```
