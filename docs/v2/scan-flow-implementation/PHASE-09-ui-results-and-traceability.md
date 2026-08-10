# Phase 09 — UI Results & Traceability

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-09-ui-results` |
| **Status** | Completed |
| **Depends on** | Phase 02, Phase 07 |
| **Flow segment** | Website Audit Results → UI (+ request/result client logs) |
| **Owns** | Dashboard/results display for Manual, Diagnose, Scheduled; client-side correlation logs |

---

## Goal

UI must show every persisted Website Audit Result (including FAIL / partial) for Manual, Diagnose, and Scheduled scans across platforms, and emit enough client logs to connect UI actions to `audit_session_id` / `schedule_id`.

## In scope

- Website Audit Results table/dashboard rows (`frontend/lib/audit-dashboard-rows.ts`, audit pages)
- Fetch APIs: list / by-id / by-session / by-group / project audits
- Display of scheduled vs manual provenance if available in payload
- Client logs on start scan, schedule CRUD actions, result load, error states
- Multi-platform group display consistency (GTM / Launch / AEP)

## Out of scope

- Backend aggregate algorithms
- Celery worker changes
- Visual redesign beyond what’s required for correctness/traceability

## Gaps this phase closes

- UI appearing “empty” when backend has RUNNING/FAIL rows
- Missing client correlation for support/debug
- Scheduled results not obviously linked from schedule controller

## Investigation checklist

1. Trace dashboard data path from API → row builder → table.
2. Confirm FAIL/cancelled rows are not filtered out unintentionally.
3. Confirm schedule controller deep-links via `last_audit_session_id`.
4. Check multi-platform group rendering.

## Implementation tasks

1. Ensure result queries/filters include terminal failures and scheduled runs.
2. Surface status + basic provenance (`scheduled` / trigger) when API provides it.
3. Add concise client logs: scan start response ids; schedule create/update/deactivate ids; result fetch status.
4. Verify Diagnose → audit result appears in same Website Audit Results surface as Manual.
5. Add/adjust frontend unit tests for row building filters.

## Required logs (client)

| Event | Fields |
|-------|--------|
| ui_scan_started | project_id, platforms, scan_type, execution_source=UI |
| ui_scan_accepted | audit_session_id / audit_group_id, result_id? |
| ui_schedule_crud | operation, schedule_id, project_id, status |
| ui_results_loaded | project_id?, count, status summary |
| ui_results_error | error, project_id?, scan_id? |

## Tests

- Frontend unit tests for dashboard row inclusion of FAIL/scheduled
- Existing e2e smoke if present (`diagnose-home`, audit deeplink) — extend lightly if stable
- Manual checklist for schedule → result deep link

## Sonar / Quality Gate

- Frontend: no unused vars; avoid `any` sprawl; keep components simple
- Do not log secrets/tokens
- Prefer existing logging patterns (`console.info` with namespaced prefix is OK if that’s the project norm)

## Done criteria

- [x] FAIL and scheduled results visible in Website Audit Results UI
- [x] Multi-platform groups render consistently
- [x] Client logs connect UI actions to backend ids
- [x] Tests green; no new Sonar issues in touched frontend files

### Completion notes (2026-08-10)

- Client correlation helper: `frontend/lib/ui-scan-trace.ts` (`ui_scan_started` / `ui_scan_accepted` / `ui_schedule_crud` / `ui_results_loaded` / `ui_results_error`)
- Dashboard rows keep FAIL / FAILED / CANCELLED / scheduled provenance (`is_scheduled`, `latest_schedule_id`, `latest_enqueue_trigger`)
- Deep-link + result load treat FAILED/CANCELLED as terminal (no stuck loading / no hide View for cancelled)
- Minimal backend alignment: multi-platform group status uses any-Failed → Failed (`base_controller._expand_dashboard_audit_runs`)
- Tests: `audit-dashboard-rows`, `ui-scan-trace`, `audit-in-progress-polling` — 19 passed
- Schedule deep-link via `last_audit_session_id` + `skipLoading` unchanged on Schedule page

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-09-ui-results.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-09-ui-results-and-traceability.md
docs/v2/scan-flow-implementation/PHASE-02-manual-diagnose-api-path.md
docs/v2/MANUAL_DIAGNOSE_SCHEDULED_SCAN_TEST_CASES.md
docs/v2/scan-flow-implementation/README.md

Mission:
1) Investigate Website Audit Results UI + schedule deep-link paths.
2) Ensure Manual/Diagnose/Scheduled results (including failures) display correctly for GTM/Launch/AEP.
3) Add concise client logs for start/CRUD/result load.
4) Add/adjust frontend tests; zero new Sonar issues; no QG regression.

Constraints:
- No visual redesign for its own sake.
- Do not change backend finish spine except if a missing API field is required — if so, keep backend change minimal and document it.
- Preserve existing design system patterns.

Deliverable summary: files, behavior, tests, logs, follow-ups.
```
