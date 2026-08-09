# Operator runbook: FastAPI-only audits (no Celery / Beat / Redis queue)

Date: 2026-08-06

Most manual `/run` audits already execute **in-process** inside FastAPI. This recipe keeps **tag_scan**, **page_scan**, and **deep_scan** (durable off) on that path so a fresh env needs only **FastAPI + DB + browser**.

For the durable Celery path, use `docs/v2/AUDIT_SCHEDULER_CELERY_REDIS.md` and `backend/core/jobs/README.md` instead. Do **not** cut over production to Celery for local/manual demos.

Facts source: `docs/v2/AUDIT_QUEUE_AND_INTERACTION_FILTER_FACTS_2026-08-06.md` (FastAPI-only Q&A).

---

## 1. Environment

Set in the shell, in `run-backend-fastapi-only.bat`, or copy from `backend/env.example` into `backend/.env` (shell wins over `.env` because dotenv loads with `override=False`):

```bat
AUDIT_DEEP_DURABLE_ORCHESTRATION=0
AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=1
AUDIT_SCHEDULE_API_LOOP_ENABLED=1
AUDIT_SCHEDULE_BEAT_ENABLED=0
```

| Variable | Value | Why |
|----------|-------|-----|
| `AUDIT_DEEP_DURABLE_ORCHESTRATION` | `0` | Deep Scan stays in-process (`AuditOrchestrator`); no Celery enqueue |
| `AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR` | `1` | Due schedules use thread/executor, not durable Celery tasks |
| `AUDIT_SCHEDULE_API_LOOP_ENABLED` | `1` | FastAPI `scheduler_loop` fires due schedules without Beat |
| `AUDIT_SCHEDULE_BEAT_ENABLED` | `0` | Do not expect Celery Beat when you are not running it |

**Schedule health:** if both `AUDIT_SCHEDULE_API_LOOP_ENABLED=0` and `AUDIT_SCHEDULE_BEAT_ENABLED=0`, startup/monitor logs:

`AUDIT_SCHEDULE_RUNTIME_ERROR code=no_schedule_timer`

(both timers off = fail loud). FastAPI-only keeps the API loop **on** and Beat **off**.

---

## 2. Processes

| Process | Required? | How |
|---------|-----------|-----|
| FastAPI backend | **Yes** | `run-backend-fastapi-only.bat` (preferred) or `run-backend.bat` with the env above |
| Database | **Yes** | Same DB as normal local setup |
| Browser / CDP (nodriver) | **Yes** for Page/Deep runtime | Tag Scan is config/artifact-based and does not need a full CDP crawl |
| `run-audit-worker.bat` | **No** | Durable page/deep workers only |
| `run-audit-beat.bat` | **No** | Celery schedule sweep + durable watchdog only |
| Redis | **No** for this recipe | Required only for durable Celery broker / page ledger |

If the FastAPI process dies, in-process audits die with it (no watchdog redispatch).

---

## 3. API `scan_type` matrix (`POST /api/analytics-presence-audit/run`)

| `scan_type` | Where it runs (this recipe) | Notes |
|-------------|----------------------------|--------|
| `tag_scan` | In-process `TagScanService.run_tag_scan()` | Never durable today |
| `page_scan` | In-process `PageScanService.run_page_scan()` | Never durable on manual `/run` |
| `deep_scan` | In-process via `DeepScanService` → `AuditOrchestrator` | Durable only if `AUDIT_DEEP_DURABLE_ORCHESTRATION=1` |
| omitted | Legacy in-process `run_audit_background()` → `AuditOrchestrator` | Same thread/executor family |

Expect status to reach **COMPLETED** (or PASS/FAIL terminal) without workers or Beat when durable is off.

### Durable vs in-process (mode, not scan type)

Durable is an execution mode for Deep/Page, not a separate product `scan_type`. Tag and manual Page are never durable. Deep may be durable when the flag is on. Markers live in existing `technical_details` (no parallel status enum).

| | **Durable** | **In-process / ScanRouter / legacy** |
|---|---|---|
| Trigger | Scheduled page/deep when durable flags on; manual `deep_scan` when `AUDIT_DEEP_DURABLE_ORCHESTRATION=1` | Manual `/run` (default); scheduled fallback; `scan_type` omitted |
| Where it runs | Celery workers (outside FastAPI) | FastAPI thread/executor |
| Work shape | orchestrator → discovery → `scan_page` → aggregate | One continuous run (`PageScanService`, `TagScanService`, or `AuditOrchestrator`) |
| State | Redis page ledger + optional frontier; watchdog | No page ledger; no watchdog |
| Survives API restart | Yes (workers + Redis up) | No |
| After-start markers | `durable_orchestration=true`, `celery_task_id`, `mode=celery_cutover` or `celery_beat_or_worker_*` | No `celery_task_id` / no durable markers; may have `page_scan_pipeline=cdp_direct` or legacy meta |

| Path | Durable markers? |
|------|------------------|
| Manual `tag_scan` / `page_scan` | None |
| Manual `deep_scan`, durable off | In-process only (no durable markers) |
| Manual `deep_scan`, durable on | `durable_orchestration=true`, `celery_task_id`, `mode=celery_cutover` |
| Scheduled durable Deep/Page | Same three fields; `mode=celery_beat_or_worker_deep` or `celery_beat_or_worker_page` |

---

## 4. Quick start (Windows)

From repo root:

```bat
run-backend-fastapi-only.bat
```

That bat sets the four env vars above, then starts the same FastAPI entry as `run-backend.bat`.

Do **not** also start `run-audit-worker.bat` / `run-audit-beat.bat` unless you intentionally switch to the durable Celery recipe.

---

## 5. Caveats

- Large multi-page Deep Scans run inside the API process and can load the server heavily.
- Scheduled durable page/deep still needs Celery unless durable is off **and** `AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=1`.
- This recipe does **not** add a new execution path; it documents and pins the existing in-process defaults.
