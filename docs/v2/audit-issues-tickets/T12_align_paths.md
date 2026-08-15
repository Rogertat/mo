# T12 — Single-page audit uses FastAPI instead of audit workers

**Status:** Pending  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** Manual Page in FastAPI vs scheduled durable Celery is inconsistent; also dual finish / filter-key / orchestrator vs PageScanService.

## Work (aligned with locked decision)

- Keep manual Page on `PageScanService` in-process.
- Align inconsistencies without Celery cutover:
  - Same finish spine as durable aggregate (`runtime_finish`).
  - Same write-time filter keys (T09).
  - Same scenario helpers (T10).
  - Legacy `scan_type` omitted path remains until callers opt in (doc: leave intact).
- Scheduled Page/Deep when durable on continue via Celery; document the intentional split.

## Definition of done

- Manual Page and durable Page produce comparable scenario schema/keys via shared finish helpers.
- No requirement that manual Page has `celery_task_id`.
- Inconsistencies listed in the doc (filter-key repair, multi-save) closed by T09–T10.

## Proof of done

- Two audits (manual page_scan vs scheduled durable page_scan): DB schema parity for scenarios (columns/keys).
- Screenshot: manual run has no worker dependency; scheduled durable shows worker tasks.
