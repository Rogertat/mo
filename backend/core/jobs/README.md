# Durable Deep Scan workers (Phase 4 + Phase 13)

> **FastAPI-only (no Celery/Beat/Redis queue):** see repo-root
> [`OPERATOR_FASTAPI_ONLY_AUDITS.md`](../../OPERATOR_FASTAPI_ONLY_AUDITS.md) and
> `run-backend-fastapi-only.bat`. This README is the **durable Celery** path.

## Enable

```bash
AUDIT_DEEP_DURABLE_ORCHESTRATION=1
REDIS_URL=redis://localhost:6379/0
# optional dedicated broker (defaults to REDIS_URL, else redis://localhost:6379/0)
# AUDIT_CELERY_BROKER_URL=redis://localhost:6379/0

# Large-site inventory (defaults are 200 without these)
AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES=12000
AUDIT_DEEP_SITEMAP_SEED_LIMIT=12000
AUDIT_DEEP_FRONTIER_REDIS=1
AUDIT_DEEP_PAGE_LEDGER_REDIS=1

# Phase 13 guardianship
AUDIT_PAGE_WORKERS=2                 # page worker processes (Windows solo) / prefork -c
AUDIT_TASK_PER_DOMAIN_CONCURRENCY=2  # size ≈ page workers for single-domain sites
# AUDIT_RUN_DEADLINE_S=14400         # optional hard whole-run deadline (else auto-scales)
AUDIT_WATCHDOG_INTERVAL_S=60
AUDIT_ORPHAN_REAPER_STALE_S=900

# Optional Celery worker/beat file logs under logs/celery/ (default off)
# ENABLE_CELERY_LOGS=true

# Always-on schedules (Celery Beat) — sole timer when durable workers run
AUDIT_SCHEDULE_BEAT_ENABLED=1
AUDIT_SCHEDULE_BEAT_SECONDS=30
AUDIT_SCHEDULE_API_LOOP_ENABLED=0
AUDIT_SCHEDULE_USE_INPROCESS_EXECUTOR=0
# Tag / Page / Deep (manual + scheduled) enqueue via core.jobs.enqueue_scan
```

## Phase-aligned timeouts (operator knobs)

Deep Scan discovery and stuck recovery use **different** clocks on purpose.
Do not raise the schedule stuck timer to “cover” CDP discovery.

| Knob | Default | Role |
|------|---------|------|
| `AUDIT_DEEP_DISCOVERY_BATCH_SIZE` | `10` | Progressive handoff: enqueue + fan-out page work every N discovered URLs while BFS continues |
| `AUDIT_DEEP_CDP_DISCOVERY_BUDGET_S` | `900` | **Floor** for CDP BFS discovery wall time |
| `AUDIT_DEEP_CDP_DISCOVERY_BUDGET_BASE_S` | `300` | Fixed overhead (browser + seeds) |
| `AUDIT_DEEP_CDP_DISCOVERY_AVG_S_PER_PAGE` | `1.5` | Average seconds per page in the page-length estimate |
| `AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S` | ideal for page-cap (~30300) | Optional hard throttle; **unset = use ideal time** |
| `AUDIT_SCHEDULE_STUCK_AUDIT_SECONDS` | `420` | Scheduled zero-scenario cancel (short). Deep discovering is **skipped** by phase-aware recovery |
| `AUDIT_DISCOVERING_STUCK_SECONDS` | `budget + 180` (≥1080) | Redispatch / fail-loud for stuck `DISCOVERING` (uses per-run scaled budget when stamped) |
| `AUDIT_DURABLE_STUCK_AUDIT_SECONDS` | floor `1800`, never &lt; discovering stuck | Zero-progress durable fail-loud (page hangs / no workers) |
| `AUDIT_DEFER_MAX_ATTEMPTS` | `1` | First fail → end of queue → one retry → fail that page only |

Scaled discovery budget:

```text
ideal  = base + pages × avg × url_factor
budget = max(floor=900, ideal)          # early-exit when frontier empties
# MAX only applied when AUDIT_DEEP_CDP_DISCOVERY_BUDGET_MAX_S is set
```

Example: 10k-page site → `300 + 10000×1.5 = 15300s` (~4.25h deadline, not a fixed 7200 cut-off).

Alignment rule (enforced in code for durable stuck):

```text
durable_stuck >= discovering_stuck >= discovery_budget
schedule_stuck may stay < discovery_budget (Deep discovering is phase-skipped)
```

Health print includes ``deep_scan_timeouts`` from ``aligned_deep_scan_timeouts()``.

## Start worker + Beat (Windows)

From repo root:

```bat
run-audit-worker.bat
run-audit-beat.bat
```

`run-audit-worker.bat` (Phase 13 / P1) starts:

1. One **control** solo worker: `audit-orchestrator`, `audit-aggregate` (no discovery)
2. One **discovery** solo worker: `audit-discovery` only (CDP BFS cannot starve control)
3. **`AUDIT_PAGE_WORKERS`** solo workers on `audit-page` only (default 2)

Solo pools do not enforce Celery hard time limits; Phase 10 page budgets still bound each page. Multiple page processes keep one hung page from freezing the run.

When ``AUDIT_SCHEDULE_BEAT_ENABLED=0``, delete ``backend/celerybeat-schedule.*``
before restarting Beat so stale ``audit.sweep_due_schedules`` entries do not
flood the control worker. Prefer the FastAPI schedule loop in that recipe.

### Linux / prod (prefork)

```bash
# Control plane (orchestrator + aggregate + watchdog consumer)
celery -A core.jobs.audit_celery_app.audit_celery_app worker \
  -Q audit-orchestrator,audit-aggregate -l info -c 1 -n audit-control@%h

# Discovery (separate process — long CDP BFS)
celery -A core.jobs.audit_celery_app.audit_celery_app worker \
  -Q audit-discovery -l info -c 1 --pool=solo -n audit-discovery@%h

# Page workers — hard time limits enforce here
celery -A core.jobs.audit_celery_app.audit_celery_app worker \
  -Q audit-page -l info --pool=prefork -c "${AUDIT_PAGE_WORKERS:-4}"

celery -A core.jobs.audit_celery_app.audit_celery_app beat -l info
```

Schedules fire via ``audit.sweep_due_schedules``; durable completion is guarded by
``audit.watchdog`` (redispatch queued pages, dispatch aggregate when drained,
enforce run deadline). See ``docs/v2/AUDIT_SCHEDULER_CELERY_REDIS.md``.

## Health check

```bat
py -m core.jobs.audit_worker_health
```

### Clock sync (Celery drift warnings)

Celery may log ``Substantial drift … may mean clocks are out of sync`` when **solo**
page/discovery workers block on Chrome/CDP and gossip heartbeats stall — that is
often a **false positive**, not bad NTP.

Verify real infrastructure skew (local host vs Redis ``TIME`` on the broker):

```bat
scripts\check-clock-sync.ps1
py -m core.jobs.infra_clock
```

If skew exceeds 2s, resync Windows (**Administrator** shell):

```bat
scripts\fix-windows-clock-sync.ps1
```

Also ensure the **Redis host** runs NTP/chrony. After any clock fix, restart
``run-audit-worker.bat`` and ``run-audit-beat.bat``.

Windows page/discovery workers use ``--without-gossip`` so long scans do not emit
misleading drift warnings; health still uses ``inspect.ping()`` / ``active_queues()``.

## Queues

| Queue | Task |
|-------|------|
| `audit-orchestrator` | `audit.sweep_due_schedules`, `audit.watchdog`, `audit.orchestrate_*` |
| `audit-discovery` | `audit.discover_urls` |
| `audit-page` | `audit.scan_page` |
| `audit-aggregate` | `audit.aggregate_scan` |

## Dead-letter queue

Terminal page failures (retries exhausted, non-retryable errors, or soft-fail
collection results) are recorded via ``core.jobs.audit_dead_letter``.

| Item | Value |
|------|-------|
| Redis list key | `xdr:audit:dlq:{audit_session_id}` |
| Operator queue name | `audit-dead-letter` (`AUDIT_DLQ_QUEUE`) |
| Max entries / session | `AUDIT_DLQ_MAX_ENTRIES` (default 500) |

Helpers:

```python
from core.jobs.audit_dead_letter import list_dead_letters, record_dead_letter

entries = list_dead_letters(audit_session_id)
```

`scan_page_task` calls ``record_dead_letter`` when a page fails terminally
(after retries) or returns a soft-fail collection result. Entries are
inspectable; requeue is an operator/tooling concern (not automatic).

## Pipeline hop logs

Structured checkpoints for claim → enqueue → lease → complete → aggregate.
Grep worker/API/Beat logs:

```text
audit_trace event=hop_claim
audit_trace event=hop_enqueue
audit_trace event=hop_lease
audit_trace event=hop_complete
audit_trace event=hop_fail
audit_trace event=hop_aggregate_dispatch
audit_trace event=hop_aggregate
```

Filter one run with ``scan_id`` / ``audit_session_id`` in the same line.
Helper: ``core.jobs.audit_worker_trace.log_pipeline_hop``.

## After-start mode markers

Durable is a Deep/Page **execution mode**, not a `scan_type`. After enqueue,
`technical_details` should show `durable_orchestration=true`, `celery_task_id`,
and `mode=celery_cutover` (manual Deep) or `celery_beat_or_worker_page|deep`
(scheduled). Manual `tag_scan` / `page_scan` never get these markers. Full
comparison table: [`OPERATOR_FASTAPI_ONLY_AUDITS.md`](../../OPERATOR_FASTAPI_ONLY_AUDITS.md).

## Notes

- Keep Beat + audit workers as separate processes for always-on schedules.
- API (`run-backend.bat`) is optional for firing; still needed for UI and WebSocket progress.
  Startup reaps orphaned `RUNNING` audits (`last_progress_at` / `orphaned_by_restart`).
- Worker/beat load ``backend/.env`` automatically (``REDIS_URL``, durable flags). Confirm
  health print shows your Redis host (code default broker is ``localhost:6379/0``).
- Durable audits with zero progress past ``AUDIT_DURABLE_STUCK_AUDIT_SECONDS``
  (default floor 1800, never below discovering stuck) are failed-loud by the
  watchdog / schedule sweep. See **Phase-aligned timeouts** above.
- Durable Redis failure **aborts** the run (`redis_unavailable`) — no silent memory downgrade.
- Cancel sets Redis key `xdr:audit:cancel:{session}` so workers stop new leases.
- Progress events publish to `xdr:audit:progress:{session}` and are bridged to WebSockets when durable mode is on.
