# T11 — Beat reuses/re-implements audit logic instead of only queueing

**Status:** Pending  
**Plan:** [AUDIT_ISSUES_TICKET_PLAN.md](../AUDIT_ISSUES_TICKET_PLAN.md)

**Problem (doc):** `sweep_due_schedules` claims, creates audit rows, chooses durable vs in-process, recovers stuck; watchdog does guardianship.

## Work

- Keep claim + audit row creation in [scheduler.py](../../../backend/core/audit/scheduler.py) (needed for CAS).
- Thin Beat tasks to call scheduler/watchdog modules only (already mostly true); move any duplicated start/branch logic so `run_audit_schedule_now` and Beat share `_start_scheduled_audit`.
- Stuck recovery stays in scheduler once; Beat does not re-own it separately.
- Default Beat schedule sweep off when FastAPI loop on (T01).
- Do **not** expand watchdog scope (T03 cancelled); leave guardianship as-is aside from any shared helper merge in T16.

## Definition of done

- Single start path for schedules (Beat, API loop, run-now).
- Beat task bodies stay thin wrappers.
- No double-fire with CAS still proven by tests.

## Proof of done

- Test: API loop alone fires schedule; Beat alone fires when API loop off.
- DB: one audit row per due fire (not two).
- Code review checklist: no second copy of ScanRouter vs legacy branch outside scheduler/core helper.
