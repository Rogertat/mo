# T05 — Deep Scan large-site crawl interrupted before all pages audited

**Status:** Done  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** Inventory capped (default discovery 200), depth tiers, run deadline, Celery soft/hard vs in-page budget, API death/reaper, sitemap caps; drain can look “complete” while truncated (`inventory_truncated`).

## Work

- Surface `inventory_truncated` (and effective caps) on audit `evidence_summary` / `technical_details` at discovery finish and aggregate.
- Align Celery page soft/hard with in-page budget **or** document the mismatch and set defaults so Celery does not kill before CDP budget (prefer raising Celery page limits to match ~180s budget — minimal config change in [audit_task_config.py](../../../backend/core/jobs/audit_task_config.py)).
- Pass `requested_page_target` into Celery discovery so `max(env_cap, target)` lifts inventory as depth intends.
- Operator knobs remain: `AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES`, depth, workers, inflight, domain concurrency, `AUDIT_RUN_DEADLINE_S`.

## Definition of done

- Large-site run with default caps finishes with explicit truncated flag when frontier non-empty at cap.
- Raising env + depth increases audited page count as documented.
- Completeness UI/API does not imply “whole site” when truncated.

## Proof of done

- DB: `technical_details`/`evidence_summary` shows `inventory_truncated=true`, `completed_urls` ≈ cap (e.g. 200).
- Second run with `AUDIT_DEEP_CDP_DISCOVERY_MAX_PAGES=500` (or higher depth): higher `total_urls` / scenario URL count screenshot.
- Optional: deadline abort row with reason `run_deadline_exceeded`.

## Implemented (2026-08-07)

- Discovery stamp + aggregate finish now surface `inventory_truncated`, `discovery_max_pages`, `requested_page_target` on evidence/technical/coverage.
- Deep gate returns **partial** / `inventory_truncated` (not “complete” / whole-site) when capped.
- Celery page defaults raised to soft **195** / hard **210** (visibility **210**) above ~180s CDP page budget.
- `requested_page_target` passed through Deep service → orchestrate → discover (and scheduler durable enqueue).
- UI disclaimer / export warning / coverage lines call out capped inventory.
- Unit tests: `test_t05_deep_caps.py`, gate + task-config + durable delay kwargs + frontend truncation case.

## Remaining human PoD

- Live large-site Deep Scan with default caps; screenshot DB/API `inventory_truncated=true`.
- Second run with raised env/depth; confirm higher page count.
