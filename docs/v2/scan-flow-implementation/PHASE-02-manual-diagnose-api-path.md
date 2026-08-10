# Phase 02 — Manual & Diagnose API Path

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-02-manual-diagnose` |
| **Status** | Completed |
| **Depends on** | Phase 01 |
| **Flow segment** | UI → Backend API → DB → enqueue (Manual / Diagnose) |
| **Owns** | `/api/analytics-presence-audit/run`, Quick Scan handoff, multi-platform create |

---

## Goal

Ensure Manual and Diagnose full audits always: validate → create Website Audit Results row(s) `RUNNING` → enqueue (or terminal-fail) → emit structured logs, for all platforms (`launch`, `gtm`, `aep_websdk`) and engines (`tag_scan`, `page_scan`, `deep_scan`).

## In scope

- `run_analytics_presence_audit` / `_schedule_presence_platform_audit`
- Multi-platform group create (`audit_group_id`)
- Diagnose home path after Quick Scan (full audit start only — not Quick Scan internals redesign)
- Frontend request logging hooks only if needed for correlation (prefer backend completeness first)
- Tests for create + enqueue stamps on Manual path

## Out of scope

- Schedule CRUD / Beat (Phases 03–04)
- Run Now (Phase 05)
- Aggregate finish details (Phase 07)
- Deep CDP crawler internals (Phase 06)

## Gaps this phase closes

- Manual durable enqueue fall-throughs that can leave inconsistent state
- Insufficient create/validation logs
- Multi-platform create without consistent per-platform stamps

## Investigation checklist

1. Trace UI: `frontend/lib/audit-multi-platform.ts`, `frontend/app/audit/page.tsx`, `frontend/app/page.tsx`.
2. Trace API: `run_analytics_presence_audit` in `base_controller.py`.
3. Confirm Diagnose Quick Scan does **not** write Website Audit Results; full `/run` does.
4. Confirm multi-platform creates one row per platform.

## Implementation tasks

1. Use Phase 01 helper for Manual enqueue-or-fail.
2. On audit row create, log `database_operation=INSERT` with full correlation context.
3. On validation failure, log `operation=create`, `status=rejected`, `error=...` (no DB row or clear reason).
4. Ensure each platform row gets `scan_type`, `platforms`, `enqueue_trigger=manual`.
5. Optionally add lightweight frontend console/structured client log of returned `audit_session_id` / `audit_group_id` (no PII sprawl).

## Required logs

| Step | Event | Fields |
|------|-------|--------|
| 1 | ui_scan_request (if touched) | project_id, platforms, scan_type, execution_source=UI |
| 2 | api_scan_received | payload summary, project_id |
| 3 | validation_result | status=ok\|rejected, error? |
| 4 | db_audit_created | audit_id, audit_session_id, audit_group_id?, database_operation=INSERT, status=RUNNING |
| 5 | enqueue_* | from Phase 01 |

## Tests

- API/unit: single-platform Manual create + enqueue trigger stamp
- API/unit: multi-platform creates N rows + shared `audit_group_id`
- API/unit: durable enqueue failure → terminal FAIL row (not orphan RUNNING)
- Existing diagnose / presence-audit tests still pass

## Sonar / Quality Gate

- Avoid growing `base_controller.py` complexity — extract helpers if edits are large
- Cover new branches with tests
- No dead code / unused imports

## Done criteria

- [x] Manual + Diagnose full audit always INSERT Website Audit Results before work
- [x] Enqueue failure → terminal FAIL via shared helper
- [x] Structured logs for validation, create, enqueue
- [x] GTM / Launch / AEP create paths covered by tests or explicit matrix notes
- [x] No new Sonar issues

### Completion notes (2026-08-10)

- Added `backend/core/audit/manual_presence_run.py` (validate, INSERT, correlation logs, create stamps)
- `run_analytics_presence_audit` uses helpers; `_schedule_presence_platform_audit` keeps Phase 01 `enqueue_or_persist_failure`
- Frontend `startAnalyticsPresenceAudit` logs `ui_scan_request` / `ui_scan_request_ack` with session/group ids
- Tests: `test_manual_presence_run_phase02.py` (matrix platforms × engines) + Phase 01 / enqueue / group query — 25 passed

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-02-manual-diagnose.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-02-manual-diagnose-api-path.md
docs/v2/scan-flow-implementation/PHASE-01-correlation-and-enqueue-contract.md
docs/v2/scan-flow-implementation/README.md

Mission:
1) Investigate Manual/Diagnose UI → POST /api/analytics-presence-audit/run → DB create → enqueue.
2) Wire Phase 01 enqueue-or-fail helper into the Manual path.
3) Add structured logs for validation, DB create, and enqueue.
4) Guarantee multi-platform and single-platform audits always persist a Website Audit Results row and never silently disappear on enqueue failure.
5) Test; keep Sonar/QG clean (zero new issues; no coverage/bug/vuln regression on new code).

Constraints:
- Do not implement Beat/Run Now/CRUD schedule fixes here.
- Diagnose Quick Scan may remain as prelude; full audit must use /run.
- Minimal diffs; extract helpers rather than ballooning base_controller complexity.

Deliverable summary: files, behavior, tests, logs, follow-ups.
```
