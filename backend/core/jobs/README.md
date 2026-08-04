# Durable Deep Scan workers (Phase 4)

## Enable

```bash
AUDIT_DEEP_DURABLE_ORCHESTRATION=1
REDIS_URL=redis://localhost:6379/1
# optional dedicated broker
# AUDIT_CELERY_BROKER_URL=redis://localhost:6379/1

# Large-site inventory (defaults are 200 without these)
AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES=12000
AUDIT_DEEP_SITEMAP_SEED_LIMIT=12000
AUDIT_DEEP_FRONTIER_REDIS=1
AUDIT_DEEP_PAGE_LEDGER_REDIS=1
```

Keep the API process and audit Celery workers running together. The scheduler only
triggers Deep Scan; durable workers own page completion for 1k–10k+ URLs.

## Start worker (Windows)

From repo root:

```bat
run-audit-worker.bat
```

Or manually from `backend/`:

```bat
celery -A core.jobs.audit_celery_app.audit_celery_app worker -Q audit-orchestrator,audit-discovery,audit-page,audit-aggregate -l info -c 1 --prefetch-multiplier=1
```

## Health check

```bat
py -m core.jobs.audit_worker_health
```

## Queues

| Queue | Task |
|-------|------|
| `audit-orchestrator` | `audit.orchestrate_deep_scan` |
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

## Notes

- Keep API (`run-backend.bat`) and audit workers as separate processes.
- Cancel sets Redis key `xdr:audit:cancel:{session}` so workers stop new leases.
- Progress events publish to `xdr:audit:progress:{session}` and are bridged to WebSockets when durable mode is on.
