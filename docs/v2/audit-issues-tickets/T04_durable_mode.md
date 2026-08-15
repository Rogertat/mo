# T04 — Durable scan vs other audit execution modes

**Status:** Done  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** Durable is a mode, not a scan type; Tag/manual Page never durable; Deep may be; markers differ.

## Work

- Ensure after-start markers are consistently written where durable starts: `durable_orchestration=true`, `celery_task_id`, mode strings.
- Document the comparison table from the facts doc in operator docs (no product rewrite).
- Optional tiny API field already present in `technical_details` — do not invent parallel status enums.

## Definition of done

- Manual `page_scan` / `tag_scan`: no durable markers.
- Manual `deep_scan` with durable off: in-process markers only.
- Manual/scheduled durable Deep/Page: markers match the doc table.

## Proof of done

- Side-by-side screenshots of `technical_details` JSON for in-process Page vs durable Deep.
- DB query screenshots for both audit rows showing presence/absence of `celery_task_id` and `durable_orchestration`.

## Done notes

- Operator comparison table already in `OPERATOR_FASTAPI_ONLY_AUDITS.md` (§ Durable vs in-process); pointed from `backend/core/jobs/README.md`.
- Manual Deep durable stamps via `DeepScanService._stamp_discovery_source` (`mode=celery_cutover`).
- Scheduled durable stamps via `_stamp_schedule_trigger_meta` (`celery_beat_or_worker_page|deep`); durable markers now written from mode even when `celery_task_id` is briefly missing.
- In-process / fallback paths omit durable markers (unit coverage for stamp helpers).
- Human PoD still needed: live side-by-side `technical_details` / DB screenshots.
