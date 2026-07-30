# Durable Deep Scan workers (Phase 4)

## Enable

```bash
AUDIT_DEEP_DURABLE_ORCHESTRATION=1
REDIS_URL=redis://localhost:6379/1
# optional dedicated broker
# AUDIT_CELERY_BROKER_URL=redis://localhost:6379/1
```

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

## Notes

- Keep API (`run-backend.bat`) and audit workers as separate processes.
- Cancel sets Redis key `xdr:audit:cancel:{session}` so workers stop new leases.
- Progress events publish to `xdr:audit:progress:{session}` and are bridged to WebSockets when durable mode is on.
