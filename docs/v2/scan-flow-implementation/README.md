# Scan Flow Implementation — Phase Pack (Sub-Agent Plan)

> **Goal:** Implement end-to-end traceability and persistence so every **Manual**, **Diagnose**, and **Scheduled** scan for **GTM / Adobe Launch / AEP** is stored in **Website Audit Results**, with structured logs across:  
> **UI → Backend API → DB → Scheduler → Celery/Redis → Scan → Result Processing → Website Audit Results → UI**
>
> **Related:** [`../MANUAL_DIAGNOSE_SCHEDULED_SCAN_TEST_CASES.md`](../MANUAL_DIAGNOSE_SCHEDULED_SCAN_TEST_CASES.md), [`../AUDIT_SCHEDULER_CELERY_REDIS.md`](../AUDIT_SCHEDULER_CELERY_REDIS.md), [`../FIX-SCHEDULED-AUDIT-EMPTY-RESULTS.md`](../FIX-SCHEDULED-AUDIT-EMPTY-RESULTS.md)

---

## How to run with sub-agents

1. Run phases **in order** unless marked parallel-safe.
2. For each phase, open its MD and paste the **Sub-Agent Prompt** into a Cursor Task / sub-agent.
3. Each sub-agent must: **investigate → implement → test → add structured logs → verify Sonar/QG constraints**.
4. After a phase completes, update the phase file status table and the checklist below.
5. Do **not** expand scope beyond the phase MD. Cross-phase fixes go into the owning phase or a follow-up note.

### Global constraints (every sub-agent)

- Zero new SonarQube issues in touched files.
- Do not degrade Quality Gate: bugs, vulnerabilities, coverage on new code.
- Prefer extending `audit_session_id` + `technical_details` over inventing a second ID system.
- Website Audit Results = `analytics_presence_audits` (+ scenarios / page collections).
- Failures and partial failures must leave a **terminal, queryable** audit row — never silent disappearance.
- Keep changes minimal and scoped to the phase.

### Correlation fields (minimum)

`project_id`, `schedule_id`, `scan_id` (`audit_session_id` / `audit_id`), `task_id`, `platform`, `scan_type` (manual|diagnose|scheduled **and** tag|page|deep), `operation`, `status`, `started_at`, `completed_at`, `page_url`, `page_status`, `result_id`, `error`, `execution_source`, `database_operation`

---

## Phase index

| Phase | File | Flow segment | Depends on | Parallel-safe? |
|-------|------|--------------|------------|----------------|
| 01 | [`PHASE-01-correlation-and-enqueue-contract.md`](./PHASE-01-correlation-and-enqueue-contract.md) | Shared logging + enqueue contract | — | No (foundation) |
| 02 | [`PHASE-02-manual-diagnose-api-path.md`](./PHASE-02-manual-diagnose-api-path.md) | UI → API → DB → enqueue (Manual/Diagnose) | 01 | After 01 |
| 03 | [`PHASE-03-schedule-crud.md`](./PHASE-03-schedule-crud.md) | Schedule Create/Read/Update/Delete | 01 | After 01 (parallel with 02) |
| 04 | [`PHASE-04-scheduler-beat-trigger.md`](./PHASE-04-scheduler-beat-trigger.md) | Scheduler → claim → Celery enqueue | 01, 03 | After 01+03 |
| 05 | [`PHASE-05-run-now-and-schedule-lifecycle.md`](./PHASE-05-run-now-and-schedule-lifecycle.md) | Run Now + once-claim + status writeback | 01, 02, 04 | After 02+04 |
| 06 | [`PHASE-06-celery-scan-execution.md`](./PHASE-06-celery-scan-execution.md) | Celery/Redis → Scan (3 platforms × 3 engines) | 01 | After 01 (parallel with 03–05 once enqueue stamps exist) |
| 07 | [`PHASE-07-result-processing-and-persistence.md`](./PHASE-07-result-processing-and-persistence.md) | Result processing → Website Audit Results | 01, 06 | After 06 |
| 08 | [`PHASE-08-failure-stuck-recovery.md`](./PHASE-08-failure-stuck-recovery.md) | Failed / partial / stuck RUNNING recovery | 05, 07 | After 05+07 |
| 09 | [`PHASE-09-ui-results-and-traceability.md`](./PHASE-09-ui-results-and-traceability.md) | Website Audit Results → UI | 02, 07 | After 02+07 |
| 10 | [`PHASE-10-e2e-quality-gate.md`](./PHASE-10-e2e-quality-gate.md) | Full matrix + Sonar/QG/coverage | 01–09 | Last |
| FIX | [`PHASE-FIX-SCHEDULED-PIPELINE-EXECUTION.md`](./PHASE-FIX-SCHEDULED-PIPELINE-EXECUTION.md) | Scheduled empty Website Audit Results (ops → enqueue → orchestrate → UI) | 01, 04, 05, 08, 09 | After 10 baseline; run Phase A before code |

### Suggested execution order

```text
01 Foundation
 ├── 02 Manual/Diagnose API          ┐
 └── 03 Schedule CRUD                ┘ (parallel after 01)
      └── 04 Beat trigger
           └── 05 Run Now + lifecycle
01 also unlocks → 06 Scan execution
      └── 07 Result persistence
           └── 08 Failure / stuck recovery
02+07 → 09 UI results
All → 10 E2E + Quality Gate
      └── FIX Scheduled pipeline (empty results) — ops first, then scoped code
```

---

## Progress checklist

- [x] Phase 01 — Correlation + enqueue contract
- [x] Phase 02 — Manual / Diagnose API path
- [x] Phase 03 — Schedule CRUD
- [x] Phase 04 — Scheduler Beat trigger
- [x] Phase 05 — Run Now + schedule lifecycle
- [x] Phase 06 — Celery scan execution
- [x] Phase 07 — Result processing + persistence
- [x] Phase 08 — Failure / stuck recovery
- [x] Phase 09 — UI results + traceability
- [x] Phase 10 — E2E + Quality Gate
- [ ] FIX — Scheduled pipeline execution (empty Website Audit Results)

---

## Definition of done (program-level)

1. Manual, Diagnose, and Scheduled scans for `launch` / `gtm` / `aep_websdk` always create a Website Audit Results row that reaches a terminal status.
2. Schedule CRUD is logged and does not delete historical results on deactivate.
3. Logs allow tracing one change across the full hop chain with `audit_session_id` (+ `schedule_id` / `task_id` when present).
4. Failed and partial-failure scans remain visible and correctly marked.
5. Touched files introduce no new Sonar issues; QG metrics are not degraded.
6. **FIX phase:** Scheduled page/deep runs complete the durable crawl when workers are healthy; otherwise fail loudly with queryable reasons — without regressing Manual Diagnose.
