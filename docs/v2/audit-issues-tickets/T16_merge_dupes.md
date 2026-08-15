# T16 — Merge redundant / duplicate files (dedicated cleanup ticket)

**Status:** Done  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** Dead leftovers + duplicate clusters (dispatch, writers, hooks, link extract, exact-validation adapters, shims).

## Work (minimal, ordered — matches doc priority)

1. Quarantine/delete dead [category_validator.py](../../../backend/core/audit/category_validator.py); retire unused `presence.run_audit` / `_save_audit_results` (keep get/delete helpers if still used).
2. Merge `_top_up_page_dispatches` + `redispatch_queued_pages` + controller `retry_failed_pages` onto one helper (was sketched under cancelled T03; lands here only).
3. Deduplicate SendBeacon hook scripts into one module; one link-extract helper for crawler/CDP/analytics callers that share HTML extract.
4. Collapse exact-validation adapter dupes if identical (`aggregation` vs `tag_scan`).
5. Remove re-export shims (`real_time_audit_monitor.py`, `bfs_frontier.py`) after updating imports.
6. Move controller thread/dispatch helpers into core; controller stays HTTP-only (small extractions modules, files stay small).
7. Do **not** delete Playwright or dual browser stack in this ticket beyond gating; that is a later epic.

## Definition of done

- Dead files gone or clearly quarantined with zero production imports.
- One dispatch helper; one SendBeacon script source; one scenario live+finish write pair.
- Controller no longer owns Celery redispatch math or orchestrator thread runner bodies.

## Proof of done

- `rg` proof: no imports of deleted modules.
- Diff size note: lines removed >> added.
- Regression: unit tests for watchdog/tasks/scheduler green; one manual Page + one durable Deep smoke.

## Done this pass

1. Deleted `category_validator.py`; slimmed `presence.py` to get/delete helpers (retired `run_audit` / `_save_audit_results` / mock save).
2. **Dispatch merge:** `redispatch_queued_pages` is the single helper (`max_new_tasks` + inflight/cooldown + stale lease reconcile). `_top_up_page_dispatches` is a thin wrapper; `retry_failed_pages` calls the same helper. Removed duplicate `_dispatch_scan_page` / inlined top-up loop.
3. Consolidated production SendBeacon/fetch hooks into `sendbeacon_hook.py`; crawler HTML extract now uses `deep_scan.link_extractor`.
5. Deleted `real_time_audit_monitor.py` and `bfs_frontier.py` shims; callers import real modules.
6. Moved `_run_audit_in_thread` / `run_audit_background` to `core/audit/audit_thread_runner.py`; retry endpoint now calls `redispatch_queued_pages` (no inline Celery delay loop).

## Out of scope / intentional leave-as-is

4. Exact-validation adapters are **not identical** (aggregation vs tag_scan different APIs/sizes) — leave separate.
7. Playwright / dual browser stack untouched (by design).

## Implementation notes (item 2)

- Shared helper: `core/jobs/audit_watchdog.py`:`redispatch_queued_pages`
- Callers: orchestrator top-up (`_top_up_page_dispatches`), watchdog beat, HTTP `retry_failed_pages`
- Proof: `pytest tests/test_audit_watchdog.py tests/test_durable_kill_resume.py -o addopts=`
