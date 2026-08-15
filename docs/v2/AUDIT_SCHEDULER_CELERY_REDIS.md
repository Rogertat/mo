# Audit Scheduler + Celery / Redis — Implementation Guide

> **Audience:** Backend engineers implementing always-on scheduled Deep Scan and Page Scan  
> **Related code:** `backend/core/audit/scheduler.py`, `backend/core/jobs/audit_tasks.py`, `backend/core/jobs/audit_celery_app.py`  
> **Related plans:** [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md), [`THREE_SCAN_SYSTEM_COMPREHENSIVE.md`](./THREE_SCAN_SYSTEM_COMPREHENSIVE.md)

> **FastAPI-only (no Celery/Beat/Redis queue):** operators who only need in-process
> `tag_scan` / `page_scan` / `deep_scan` should use
> [`OPERATOR_FASTAPI_ONLY_AUDITS.md`](../../OPERATOR_FASTAPI_ONLY_AUDITS.md) and
> `run-backend-fastapi-only.bat`. This document is the durable always-on Celery path.

---

## 1. Design rule

| Concern | Owns it | Mechanism |
|---------|---------|-----------|
| **When** a scheduled audit fires | **Celery Beat** (sole production timer) | `audit.sweep_due_schedules` every N seconds |
| **When** (FastAPI-only backup) | FastAPI API loop | `scheduler_loop` if `AUDIT_SCHEDULE_API_LOOP_ENABLED=1` |
| **How** Tag/Page/Deep work runs when durable | Celery workers | `enqueue_scan_work` → Redis queues |
| **Progress to UI** | API + Redis | Workers publish → `AuditProgressBridge` → WebSocket |

**Definitions stay in** `AuditScheduleDB` (UI/API CRUD).  
**Beat only wakes due rows** — it does not store cron expressions per schedule.  
**Do not** reuse deploy-recheck Celery (`core/deploy/recheck_tasks.py`).

```text
UI / CRUD  →  AuditScheduleDB (next_run_at, scan_type, urls, scope)
                    │
     ┌──────────────┴──────────────┐
     │                             │
Celery Beat (always-on)     FastAPI loop (optional)
audit.sweep_due_schedules   scheduler_loop every 30s
     │                             │
     └──────────────┬──────────────┘
                    ▼
         claim due row in DB (prevents double-fire)
         create AnalyticsPresenceAuditDB (RUNNING)
                    │
         durable ON + page/deep?
           ├─ yes → orchestrate_page_scan / orchestrate_deep_scan.delay()
           │         (no FastAPI / no asyncio loop required)
           └─ no  → background thread (Tag / in-process fallback)
                    │
                    ▼
              Redis → Celery page/discovery/aggregate workers
```

**Browser may be closed.** With Beat + worker + Redis + DB, schedules fire even if FastAPI is down.

---

## 2. Files to know

| Path | Role |
|------|------|
| `backend/core/audit/scheduler.py` | Claim due rows; durable enqueue; sync sweep |
| `backend/core/jobs/audit_tasks.py` | `audit.sweep_due_schedules`, orchestrators, page tasks |
| `backend/core/jobs/audit_celery_app.py` | Celery app + Beat schedule |
| `backend/core/jobs/audit_task_config.py` | Flags: durable, Beat, API loop, interval |
| `backend/main.py` | Optional API poll loop + progress bridge |
| `run-audit-worker.bat` | Celery worker |
| `run-audit-beat.bat` | Celery Beat (schedule timer) |

---

## Environment

```env
REDIS_URL=redis://<host>:6379/0
AUDIT_DEEP_DURABLE_ORCHESTRATION=true
AUDIT_DEEP_FRONTIER_REDIS=true
AUDIT_DEEP_PAGE_LEDGER_REDIS=true
AUDIT_BROWSER_ENGINE=nodriver

# Schedule timer — Beat only (API loop off)
AUDIT_SCHEDULE_BEAT_ENABLED=1
AUDIT_SCHEDULE_BEAT_SECONDS=30
AUDIT_SCHEDULE_API_LOOP_ENABLED=0
AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=0
```

Celery worker/beat **auto-load** `backend/.env` via `load_backend_dotenv()` (no need to
`set REDIS_URL=...` in the shell). Health output prints `broker_url` so you can confirm
it matches your Redis instance (code default is `redis://localhost:6379/0`).

| Flag | Default | Effect |
|------|---------|--------|
| `AUDIT_SCHEDULE_BEAT_ENABLED` | `1` | Beat registers / runs `audit.sweep_due_schedules` |
| `AUDIT_SCHEDULE_BEAT_SECONDS` | `30` | Sweep interval |
| `AUDIT_SCHEDULE_API_LOOP_ENABLED` | `0` | FastAPI `scheduler_loop` (set `1` only for FastAPI-only) |
| `AUDIT_DEEP_DURABLE_ORCHESTRATION` | off | Tag/Page/Deep enqueue to Celery when on |

---

## 4. How the sweep works (code)

### 4.1 Beat → worker

`audit_celery_app.conf.beat_schedule` enqueues `audit.sweep_due_schedules` on `audit-orchestrator`.

Task body (`audit_tasks.sweep_due_schedules_task`):

1. Exit if `AUDIT_SCHEDULE_BEAT_ENABLED` is off.
2. Call `process_due_schedules_once_sync()` in `scheduler.py`.

### 4.2 Claim before start (double-fire safe)

For each due row (`next_run_at <= now`, `is_active`):

1. Set `last_status=triggering`, advance `next_run_at` (or deactivate `once`), **commit**.
2. Create audit + start work.
3. Set `last_status=triggered` + `last_audit_session_id`, or `trigger_failed`.

API loop and Beat can both run; the claim commit prevents two audits for the same due slot.

### 4.3 Durable enqueue without FastAPI

`try_enqueue_durable_scheduled_scan(...)`:

| `scan_type` | Action |
|-------------|--------|
| `page_scan` | `orchestrate_page_scan_task.delay(urls…)` — no BFS |
| `deep_scan` | `orchestrate_deep_scan_task.delay(...)` |
| `tag_scan` / durable off | Returns `None` → `_dispatch_in_background` (thread; works without event loop) |

No `asyncio.get_running_loop()` is required for the durable path.

### 4.4 Page Scan orchestrator

`audit.orchestrate_page_scan`:

- `prepare_durable_deep_scan` with the 1–5 URLs (ledger only; no frontier/BFS)
- `scan_page.delay` per URL
- Aggregate still follows existing page-completion → `aggregate_scan` path

---

## 5. Process topology (always-on schedules)

| Process | Command | Required for schedules to fire |
|---------|---------|--------------------------------|
| Redis | server on `REDIS_URL` | Yes |
| DB | MySQL/SQLite | Yes |
| Celery worker | `run-audit-worker.bat` | Yes |
| Celery Beat | `run-audit-beat.bat` | Yes (preferred timer) |
| FastAPI | `run-backend.bat` | No (only for UI / CRUD / WebSocket) |
| Browser | — | No |

```bat
REM Window 1 — workers (must include audit-orchestrator for sweep)
run-audit-worker.bat

REM Window 2 — timer
run-audit-beat.bat

REM Window 3 — optional API/UI
run-backend.bat
```

Worker command (queues include orchestrator for sweep + page orchestrators):

```bat
celery -A core.jobs.audit_celery_app.audit_celery_app worker ^
  -Q audit-orchestrator,audit-discovery,audit-page,audit-aggregate ^
  -l info -c 1 --prefetch-multiplier=1
```

Beat:

```bat
celery -A core.jobs.audit_celery_app.audit_celery_app beat -l info
```

---

## 6. Deep Scan / Page Scan / Scheduler roles

| Piece | Role |
|-------|------|
| Scheduler (Beat sweep) | Alarm clock: due? → create audit → enqueue |
| Deep Scan tasks | Discover + many `scan_page` + aggregate |
| Page Scan tasks | 1–5 `scan_page` + aggregate (no discovery) |
| API | Create/edit schedules; show results; optional backup timer; WS bridge |

---

## 7. UI during a run

- User can close the browser after creating a schedule.
- Schedule table shows **Running** when `last_status` is triggered/running (refreshes ~15s if page open).
- **Result** opens the audit session (live poll if still `RUNNING`).
- Celery/Redis are not shown in the UI — only stages / progress / results.

---

## 8. Acceptance checklist

- [ ] Redis + worker + Beat running; API stopped; a due schedule still triggers.
- [ ] Durable Deep schedule enqueues `orchestrate_deep_scan` (check worker logs / `technical_details.celery_task_id`).
- [ ] Durable Page schedule enqueues `orchestrate_page_scan` (no discovery task).
- [ ] After durable start: `technical_details.durable_orchestration=true`, `celery_task_id`, and `mode=celery_beat_or_worker_page|celery_beat_or_worker_deep` (manual durable Deep uses `mode=celery_cutover`). See comparison table in `OPERATOR_FASTAPI_ONLY_AUDITS.md`.
- [ ] With API loop and Beat both on, only one audit per due slot (claim works).
- [ ] `AUDIT_SCHEDULE_BEAT_ENABLED=0` → sweep task no-ops.
- [ ] Tag Scan schedule still starts via background thread when durable does not apply.
- [ ] Manual `tag_scan` / `page_scan` and non-durable Deep have **no** durable markers.
- [ ] Cancel still uses Redis cancel key (not Celery revoke alone).

---

## 9. Anti-patterns

| Avoid | Why |
|-------|-----|
| Both timers off (`API_LOOP=0` and `BEAT=0`) | Schedules never fire — health fails loud (`no_schedule_timer`) |
| Relying only on FastAPI loop for always-on durable schedules | Schedules die when API is down; use Beat+worker for that topology (FastAPI-only local recipe is intentional — see `OPERATOR_FASTAPI_ONLY_AUDITS.md`) |
| Calling Celery from the browser | Timer must be server-side |
| Sharing deploy-recheck Beat app | Different broker/config |
| Skipping DB claim with dual timers | Double audits |
| Prefork `-c N` with shared browser | Use `-c 1` for page workers |

---

## 10. Quick reference — queues and tasks

```text
audit-orchestrator  →  audit.sweep_due_schedules
                    →  audit.orchestrate_page_scan
                    →  audit.orchestrate_deep_scan
audit-discovery     →  audit.discover_urls            (Deep only)
audit-page          →  audit.scan_page
audit-aggregate     →  audit.aggregate_scan
```

Primary always-on entrypoint: **Celery Beat** → `audit.sweep_due_schedules` → `process_due_schedules_once_sync()`.
