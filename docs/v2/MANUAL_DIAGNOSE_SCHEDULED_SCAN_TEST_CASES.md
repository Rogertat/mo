# Test Cases and CRUD Flow — Manual / Diagnose / Scheduled Scans

> **Purpose:** Document test cases and the end-to-end flow so every Manual, Diagnose, and Scheduled scan (GTM, Adobe Launch, AEP) is traceable and persisted in **Website Audit Results**.  
> **Primary result store:** `analytics_presence_audits` (+ `analytics_presence_scenarios`, `audit_page_collections`)  
> **Related:** [`AUDIT_SCHEDULER_CELERY_REDIS.md`](./AUDIT_SCHEDULER_CELERY_REDIS.md), [`THREE_SCAN_SYSTEM_COMPREHENSIVE.md`](./THREE_SCAN_SYSTEM_COMPREHENSIVE.md), [`scan-flow-implementation/README.md`](./scan-flow-implementation/README.md) (phased sub-agent implementation), [`FIX-SCHEDULED-AUDIT-EMPTY-RESULTS.md`](./FIX-SCHEDULED-AUDIT-EMPTY-RESULTS.md)

### Glossary (code ↔ product)


| Product term          | Code / DB                                                                  |
| --------------------- | -------------------------------------------------------------------------- |
| Website Audit Results | `AnalyticsPresenceAuditDB` → table `analytics_presence_audits`             |
| Scan ID / session     | `audit_session_id` (`audit_<uuid>`) and/or `audit_id` (row PK)             |
| Schedule ID           | `AuditScheduleDB.id` → `audit_schedules`                                   |
| Platform              | `launch` | `gtm` | `aep_websdk`                                            |
| Scan type (engine)    | `tag_scan` | `page_scan` | `deep_scan`                                     |
| Execution source      | `enqueue_trigger`: `manual` | `scheduled` | `run_now`                      |
| Task ID               | Celery `celery_task_id` in `technical_details`                             |
| Diagnose (home)       | Quick Scan (`/api/quick-analytics-scan`) **then** full audit via `/run`    |
| Manual Diagnose       | `POST /api/analytics-presence-audit/run` (same pipeline as scheduled work) |


---

## 1. Test Case Types


| Test Type                | Flow                                              | What to Verify                                                                                           | Primary APIs / code                                                                                                  |
| ------------------------ | ------------------------------------------------- | -------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Manual Scan              | UI → Backend → Scan → DB                          | Audit row created (`RUNNING` → terminal), executed, visible in Website Audit Results                     | `POST /api/analytics-presence-audit/run` → `_schedule_presence_platform_audit` → `enqueue_scan_work(TRIGGER_MANUAL)` |
| Diagnose Scan            | UI → Quick Scan → Configure → Backend → Scan → DB | Tools detected; full audit created and stored like Manual                                                | Quick: `/api/quick-analytics-scan*`; full: same `/run` as Manual                                                     |
| Scheduled Scan – Create  | UI → Backend → DB                                 | Row in `audit_schedules` with `next_run_at`, `scan_type`, platform, URLs, `is_active=true`               | `POST /api/audit-schedules` → `create_audit_schedule`                                                                |
| Scheduled Scan – Trigger | Beat → Celery/Redis → Backend → Scan              | Due schedule claimed; presence-audit `RUNNING` with `scheduled=True`, `schedule_id` stamped              | `audit.sweep_due_schedules` → `process_due_schedules_once_sync` → `_start_scheduled_audit`                           |
| Scheduled Scan – Result  | Scan → Aggregate → DB                             | Terminal status on `analytics_presence_audits`; schedule `last_audit_session_id` / `last_status` updated | `audit.aggregate_scan` / `runtime_finish` / `persist_terminal_audit_failure`                                         |
| Update Schedule          | UI → Backend → DB                                 | Config + `next_run_at` persisted; future runs use new config                                             | `PUT /api/audit-schedules/{schedule_id}`                                                                             |
| Delete Schedule          | UI → Backend → DB                                 | Soft-delete (`is_active=false`); **historical** Website Audit Results remain                             | `PUT` with `is_active=false` (no hard DELETE API)                                                                    |
| Failed Scan              | Scan → Error handling → DB                        | Terminal `FAIL` (or equivalent) row remains queryable; not deleted                                       | `persist_terminal_audit_failure`                                                                                     |
| Partial Failure          | Page error → Continue → Aggregate → DB            | Failed pages recorded; remaining pages continue; parent audit still terminal                             | Page `status=failed` in collections + aggregate                                                                      |
| Multi-Platform           | UI → Backend → Scan → DB                          | One row per platform + shared `audit_group_id`; GTM / Launch / AEP consistent                            | Multi-platform `/run` → `MultiPlatformAuditResponse`                                                                 |


### Acceptance checklist (all scan paths)

- Presence-audit row exists before work starts (`overall_status=RUNNING`)
- Terminal status written (`PASS` / `WARN` / `FAIL` / cancelled) — never silent disappearance
- `technical_details` includes `scan_type`, platform(s), and when applicable `schedule_id` / `scheduled` / `celery_task_id` / `enqueue_trigger`
- UI can load result via list / by-id / by-session / dashboard APIs
- Deleting/deactivating a schedule does **not** delete historical audit rows

---

## 2. Manual / Diagnose Scan Flow


| Step | Component                  | What Happens                                                            | Code / API                                                                                                             | Log Required                                                          |
| ---- | -------------------------- | ----------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| 1    | UI                         | User selects project, platform(s), scan type, URLs, depth, interactions | `frontend/app/audit/page.tsx`, `frontend/app/page.tsx`, `AuditDepthDialog`                                             | Log scan request intent (project, platforms, scan_type)               |
| 2    | Frontend API               | Client posts audit configuration                                        | `startAnalyticsPresenceAudit` → `POST /api/analytics-presence-audit/run`                                               | Log request payload + returned `audit_session_id` / `audit_group_id`  |
| 3    | Backend                    | Validates project, platform, URLs, scan_type, interaction_scope         | `run_analytics_presence_audit` + schema validators                                                                     | Log validation result / 4xx reasons                                   |
| 4    | Backend                    | Creates `analytics_presence_audits` row(s) `RUNNING`                    | `AnalyticsPresenceAuditDB` insert; multi-platform → N rows + `audit_group_id`                                          | Log DB create: `audit_id`, `audit_session_id`, `project_id`           |
| 5    | Scan Service               | Starts work (Celery preferred when durable ON)                          | `_schedule_presence_platform_audit` → `enqueue_scan_work(TRIGGER_MANUAL)` or `ScanRouter` / legacy thread              | Log scan started + `enqueue_trigger=manual` + `celery_task_id` if any |
| 6    | Crawler / Playwright / CDP | Discovers / scans pages                                                 | Page: CDP `collect_page_via_cdp`; Deep: BFS discovery + page workers; Tag: container parse; Legacy: Playwright engines | Log page start / completion / `page_url` / `page_status`              |
| 7    | Platform Scanner           | Checks GTM / Launch / AEP                                               | `core/platform/registry.py` adapters + detectors                                                                       | Log platform detection and per-platform results                       |
| 8    | Result Processor           | Aggregates scenarios, scoring, completeness                             | `audit.aggregate_scan`, `runtime_finish.apply_terminal_audit_fields`                                                   | Log result processing / completeness gate                             |
| 9    | Website Audit Results      | Persists terminal audit + page collections / scenarios                  | Update `analytics_presence_audits`; upsert `audit_page_collections` / scenarios                                        | Log DB insert/update: `result_id`=`audit_id`, status                  |
| 10   | UI                         | Fetches and displays result                                             | `GET /api/analytics-presence-audit*`, WebSocket progress                                                               | Log response / result status                                          |


### Diagnose-specific prelude (Home)


| Step | Component  | What Happens                                               | API                                                |
| ---- | ---------- | ---------------------------------------------------------- | -------------------------------------------------- |
| D1   | UI         | User enters URL → Diagnose                                 | `frontend/app/page.tsx`                            |
| D2   | Quick Scan | Tool detection (not full Website Audit Result)             | `POST /api/quick-analytics-scan`                   |
| D3   | Configure  | Wizard opens with detected tools → same Manual `/run` path | `AuditDepthDialog` → `startAnalyticsPresenceAudit` |


---

## 3. Scheduled Scan Flow


| Step | Component             | What Happens                                      | Code / API                                                                                               | Log Required                                     |
| ---- | --------------------- | ------------------------------------------------- | -------------------------------------------------------------------------------------------------------- | ------------------------------------------------ |
| 1    | UI                    | User creates or updates a schedule                | `frontend/app/schedule/page.tsx`, `frontend/app/audit/controller/page.tsx`                               | Log schedule request                             |
| 2    | Backend               | Validates schedule configuration                  | `create_audit_schedule` / `update_audit_schedule`                                                        | Log validation                                   |
| 3    | Backend               | Saves schedule in DB                              | `INSERT`/`UPDATE` `audit_schedules` (`next_run_at`, `last_status=scheduled`)                             | Log schedule create/update + `schedule_id`       |
| 4    | Scheduler             | Detects due execution time                        | Celery Beat `audit.sweep_due_schedules` (~30s) **or** optional FastAPI `scheduler_loop`                  | Log scheduler trigger / due claim                |
| 5    | Claim                 | CAS claim on `next_run_at` (prevents double-fire) | `_try_claim_due_schedule`                                                                                | Log claim success/fail                           |
| 6    | Celery / Redis        | Creates presence-audit + queues scan task         | `_start_scheduled_audit` → `try_enqueue_durable_scheduled_scan` → `enqueue_scan_work(TRIGGER_SCHEDULED)` | Log `task_id`, `audit_session_id`, `schedule_id` |
| 7    | Worker                | Picks up orchestrator / page / aggregate task     | Queues: `audit-orchestrator`, `audit-discovery`, `audit-page`, `audit-aggregate`                         | Log task started                                 |
| 8    | Scan Service          | Executes Tag / Page / Deep                        | `orchestrate_*_task` → services                                                                          | Log scan started (`execution_source=scheduler`)  |
| 9    | Crawler / CDP         | Scans required pages                              | Same as Manual for given `scan_type`                                                                     | Log page-level status                            |
| 10   | Platform Scanner      | GTM / Launch / AEP                                | Same adapters as Manual                                                                                  | Log platform + interaction results               |
| 11   | Result Processor      | Builds final audit result                         | Aggregate + finish spine                                                                                 | Log result creation                              |
| 12   | Website Audit Results | Stores terminal result                            | `analytics_presence_audits` update                                                                       | Log DB insert/update                             |
| 13   | Scheduler             | Marks schedule execution outcome                  | `last_status` (`triggered` / `trigger_failed`), `last_audit_session_id`, advance `next_run_at`           | Log final schedule status                        |
| 14   | UI                    | Displays scheduled scan result                    | Same presence-audit GET APIs; deep-link via `last_audit_session_id`                                      | Log result retrieval                             |


### Run Now (immediate schedule trigger)


| Item | Behavior                                                                                                                      |
| ---- | ----------------------------------------------------------------------------------------------------------------------------- |
| API  | `POST /api/audit-schedules/{schedule_id}/run-now` → `run_audit_schedule_now`                                                  |
| Path | Reuses `run_analytics_presence_audit` (Manual enqueue path)                                                                   |
| Gap  | May **not** stamp `technical_details.scheduled` / `schedule_id` the same way as Beat-fired runs — treat as separate test case |


### Required processes for scheduled success


| Process               | Script / flag                                                                                       |
| --------------------- | --------------------------------------------------------------------------------------------------- |
| Redis broker          | `REDIS_URL` / `AUDIT_CELERY_BROKER_URL`                                                             |
| Celery worker(s)      | `run-audit-worker.bat`                                                                              |
| Celery Beat           | `run-audit-beat.bat` + `AUDIT_SCHEDULE_BEAT_ENABLED=1`                                              |
| Durable orchestration | `AUDIT_DEEP_DURABLE_ORCHESTRATION=1` (Page/Deep refuse fragile in-process fallback when durable ON) |


---

## 4. CRUD Impact


| Operation          | UI                                     | Backend                                           | DB                                           | Possible Impact                                                                 |
| ------------------ | -------------------------------------- | ------------------------------------------------- | -------------------------------------------- | ------------------------------------------------------------------------------- |
| Create Schedule    | Create schedule                        | Validate → `create_audit_schedule`                | `INSERT audit_schedules`                     | Future executions; no Website Audit Result yet                                  |
| Read Schedule      | Load schedule list                     | `list_*_audit_schedules`                          | `SELECT`                                     | No modification                                                                 |
| Update Schedule    | Edit schedule                          | Validate → `update_audit_schedule`                | `UPDATE audit_schedules`                     | May change `next_run_at` / platform / scan_type / URLs                          |
| Delete Schedule    | Deactivate schedule                    | `is_active=false` via PUT                         | Soft `UPDATE` (no hard DELETE)               | Stops future runs; **historical results kept**; may cancel linked RUNNING audit |
| Create Scan        | Start Manual/Diagnose or schedule fire | Validate → create presence-audit                  | `INSERT analytics_presence_audits`           | Starts scan workflow (`RUNNING`)                                                |
| Update Scan Status | Progress / worker updates              | Worker / watchdog / finish                        | `UPDATE` status, progress, technical_details | Lifecycle transitions                                                           |
| Store Result       | Scan completion                        | Aggregate → persist                               | `UPDATE` terminal audit + page/scenario rows | Website Audit Results row complete                                              |
| Failed Scan        | Error handling                         | `persist_terminal_audit_failure`                  | `UPDATE`/`INSERT` failure evidence           | Failure remains traceable in Website Audit Results                              |
| Delete Result      | Delete audit from UI                   | `DELETE /api/analytics-presence-audit/{audit_id}` | Deletes that result row                      | Independent of schedule soft-delete                                             |


---

## 5. Required Logging (correlation)

Use a common correlation key on every hop. Prefer `**audit_session_id`** as the primary key (already used across workers, crawl logs, and APIs). Attach schedule/task context when present.

### Minimum fields


| Field                         | Source                                                                                                    |
| ----------------------------- | --------------------------------------------------------------------------------------------------------- |
| `project_id`                  | Request / schedule / audit row                                                                            |
| `schedule_id`                 | `audit_schedules.id` (scheduled path)                                                                     |
| `scan_id`                     | Alias: `audit_session_id` (+ numeric `audit_id`)                                                          |
| `task_id`                     | Celery `celery_task_id`                                                                                   |
| `platform`                    | `launch` / `gtm` / `aep_websdk`                                                                           |
| `scan_type`                   | Product sense: `manual` / `diagnose` / `scheduled` **and** engine: `tag_scan` / `page_scan` / `deep_scan` |
| `operation`                   | `create` / `read` / `update` / `delete`                                                                   |
| `status`                      | Audit / schedule / page status                                                                            |
| `started_at` / `completed_at` | Timestamps                                                                                                |
| `page_url` / `page_status`    | Page worker / collection                                                                                  |
| `result_id`                   | `audit_id` of Website Audit Results row                                                                   |
| `error`                       | Exception / failure reason                                                                                |
| `execution_source`            | `UI` / `scheduler` / `Celery` (map from `enqueue_trigger`)                                                |
| `database_operation`          | `INSERT` / `UPDATE` / `SELECT` / soft-delete                                                              |


### Traceability goal

```text
UI → API → validation → DB (schedule and/or RUNNING audit)
  → Beat/scheduler → Celery/Redis → worker
  → scan (Tag/Page/Deep) → result processing
  → Website Audit Results (terminal row) → UI
```

Existing hooks to extend (do not invent a second ID system):

- `technical_details`: `scheduled`, `schedule_id`, `celery_task_id`, `enqueue_trigger`, `scan_type`
- `AuditLogger` (`audit_session_id`, `project_id`, `task_id`, `audit_type`)
- Crawl files under `logs/main/<adobe|gtm|aep>_crawl/`
- `audit_session_logs` table
- Celery logs under `logs/celery/` (when enabled)

---

## 6. Where Scheduled Scans Are Lost (known gaps)

Use these as negative / regression test cases.


| #   | Failure mode                              | Symptom                                    | What to verify                                                                                   |
| --- | ----------------------------------------- | ------------------------------------------ | ------------------------------------------------------------------------------------------------ |
| 1   | Beat + workers down                       | Due `next_run_at` never claimed            | Health: `audit_schedule_health`; Beat/worker processes running                                   |
| 2   | Enqueue preflight block                   | Foreign/missing workers                    | Presence-audit terminal FAIL via `persist_terminal_audit_failure`; **not** stuck RUNNING forever |
| 3   | Empty `celery_task_id` treated as success | Historical bug: RUNNING with no worker     | `try_enqueue_durable_scheduled_scan` must return None if task id empty                           |
| 4   | Run Now ≠ Beat path                       | Missing `scheduled`/`schedule_id` stamps   | Stuck-recovery keyed on scheduled stamps may miss Run Now                                        |
| 5   | Once schedule claimed then trigger fails  | `is_active=false` + `trigger_failed`       | Reactivation / operator visibility                                                               |
| 6   | Stuck RUNNING / 0 scenarios               | Aggregate never ran                        | Watchdog redispatches `audit.aggregate_scan`                                                     |
| 7   | Broker topology mismatch                  | Wrong Redis DB / foreign `celery@` workers | Same `AUDIT_CELERY_BROKER_URL` everywhere                                                        |
| 8   | Missing `scan_type`                       | Legacy Playwright path                     | Prefer explicit `tag_scan` / `page_scan` / `deep_scan` on schedules                              |
| 9   | Soft-delete only                          | “Delete” leaves inactive row               | Confirm no future fire; history intact                                                           |


---

## 7. Suggested Test Matrix (minimal)


| ID      | Case                         | Platforms                              | Engines           | Expected Website Audit Results                             |
| ------- | ---------------------------- | -------------------------------------- | ----------------- | ---------------------------------------------------------- |
| TC-M-01 | Manual happy path            | launch, gtm, aep_websdk (each + multi) | tag / page / deep | Terminal row(s); multi → shared `audit_group_id`           |
| TC-D-01 | Diagnose → configure → audit | detected tools                         | page or deep      | Quick Scan ≠ result; full audit row present                |
| TC-S-01 | Create schedule              | one platform                           | page_scan         | `audit_schedules` row; `next_run_at` set                   |
| TC-S-02 | Beat trigger                 | same                                   | page / deep       | RUNNING then terminal; `scheduled=True`, `schedule_id` set |
| TC-S-03 | Result persistence           | same                                   | deep_scan         | Scenarios / page collections + parent terminal             |
| TC-S-04 | Update schedule              | change interval/URLs                   | —                 | Next fire uses new config                                  |
| TC-S-05 | Deactivate schedule          | —                                      | —                 | No new runs; old audits remain                             |
| TC-S-06 | Run Now                      | —                                      | tag/page/deep     | Result stored; document stamp differences vs Beat          |
| TC-F-01 | Durable enqueue fail         | —                                      | page/deep         | FAIL row in Website Audit Results                          |
| TC-F-02 | Partial page failure         | —                                      | deep              | Failed pages recorded; audit still completes               |
| TC-F-03 | Cancel mid-run               | —                                      | any               | Cancelled status persisted                                 |


---

## 8. Quality Gate Constraints

Any implementation (logging, recovery, CRUD fixes) must:

- Introduce **zero new SonarQube issues** in touched files
- Not regress Quality Gate metrics: bugs, vulnerabilities, or coverage on new code
- Prefer extending existing correlation (`audit_session_id` + `technical_details`) over parallel ID schemes

