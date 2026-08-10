# Phase 10 — E2E Matrix & Quality Gate

| Field | Value |
|-------|-------|
| **Sub-agent name** | `scan-flow-phase-10-e2e-qg` |
| **Status** | Pending |
| **Depends on** | Phases 01–09 |
| **Flow segment** | Full chain verification + Sonar/QG/coverage gate |
| **Owns** | End-to-end test matrix, regression pack, quality evidence |

---

## Goal

Prove the complete flow works for **Manual, Diagnose, Scheduled** × **GTM / Launch / AEP** × CRUD, with failures/partial failures persisted, logs correlatable, and **no Sonar/QG regressions**.

## In scope

- Automated test pack spanning backend (required) + targeted frontend/e2e (where stable)
- Trace exercise: pick one scheduled run and one manual run and document log correlation hop-by-hop
- Sonar/QG checklist for all files touched across phases
- Coverage gaps on new code closed with tests
- Update phase README progress checklist

## Out of scope

- New feature work not required to close matrix gaps
- Production infra provisioning (document operator prerequisites only)

## Gaps this phase closes

- Missing proof that “every scan lands in Website Audit Results”
- Undocumented QG/Sonar risk on multi-phase diffs
- Incomplete cross-phase acceptance evidence

## Investigation checklist

1. Collect all tests added in Phases 01–09; find matrix holes.
2. Run focused pytest modules for enqueue, schedules, stuck recovery, runtime finish, scan router.
3. Identify any remaining path that can create RUNNING without terminalization.
4. Review touched files for Sonar smells (complexity, duplication, empty catches).

## Implementation tasks

1. Fill missing automated tests for highest-risk holes only.
2. Add a short evidence doc section (in this file or `EVIDENCE.md`) with:
   - commands run
   - pass/fail
   - sample correlated log lines (redacted)
3. Verify operator prerequisites listed: Redis, worker, beat, durable flags.
4. Mark all phase checkboxes in `README.md` when accepted.
5. If a defect is found, file it against the owning phase and fix there (or fix here if trivial and owned by integration).

## Required verification matrix

| ID | Case | Platforms | Engines | Must assert |
|----|------|-----------|---------|-------------|
| TC-M-01 | Manual happy | launch, gtm, aep_websdk | tag/page/deep (automate feasible subset) | Terminal Website Audit Results |
| TC-D-01 | Diagnose → full audit | detected tools | at least one engine | Result in same store as Manual |
| TC-S-01 | Create schedule | one each platform | page_scan | Row + logs |
| TC-S-02 | Beat trigger | one | page or deep | Stamped scheduled audit |
| TC-S-03 | Result persist | one | deep or page | Terminal + collections |
| TC-S-04 | Update schedule | — | — | next_run_at/config |
| TC-S-05 | Deactivate | — | — | No future fire; history kept |
| TC-S-06 | Run Now | — | tag/page/deep subset | Stamps + result |
| TC-F-01 | Enqueue fail | — | page/deep | FAIL row |
| TC-F-02 | Partial page fail | — | deep/page | Failed pages + terminal parent |
| TC-F-03 | Stuck recovery | — | — | Terminal or redispatch + logs |
| TC-CRUD | Schedule CRUD logs | — | — | create/read/update/delete trace |

## Quality Gate / Sonar checklist

- [ ] No new bugs/vulns in touched files
- [ ] No new code smells introduced intentionally left unfixed in touched files
- [ ] New code covered by tests (aim for team/QG threshold; add tests if below)
- [ ] No secrets in logs or tests
- [ ] No `--no-verify` or skipped hooks
- [ ] Diff review: controllers not grown unchecked; helpers extracted

## Operator prerequisites (document, do not “code around”)

```text
Redis up
AUDIT_DEEP_DURABLE_ORCHESTRATION=1 (for durable Page/Deep)
AUDIT_SCHEDULE_BEAT_ENABLED=1
run-audit-worker.bat
run-audit-beat.bat
FastAPI backend running for UI/API
```

## Done criteria

- [ ] Matrix covered or gaps explicitly waived with owner/date
- [ ] Sample end-to-end log trace attached
- [ ] README progress checkboxes updated
- [ ] QG/Sonar evidence recorded
- [ ] Program-level DoD from README satisfied

## Sub-Agent Prompt

```text
You are sub-agent scan-flow-phase-10-e2e-qg.

Read and follow:
docs/v2/scan-flow-implementation/PHASE-10-e2e-quality-gate.md
docs/v2/scan-flow-implementation/README.md
docs/v2/MANUAL_DIAGNOSE_SCHEDULED_SCAN_TEST_CASES.md
All PHASE-01..09 files (status + done criteria)

Mission:
1) Verify Phases 01–09 are complete enough to exercise the full flow.
2) Run/extend automated tests to cover the verification matrix; close coverage holes on new code.
3) Produce evidence that Manual/Diagnose/Scheduled scans for GTM/Launch/AEP persist in Website Audit Results, with failure/partial failure handling and correlatable logs.
4) Review touched files for Sonar risks; fix issues in-scope; do not degrade Quality Gate metrics.
5) Update README progress checklist and record commands/results.

Constraints:
- Prefer fixing defects in the owning phase files’ scope; only apply integration fixes here when necessary.
- Do not disable quality gates or skip tests to “pass”.
- Keep evidence redacted (no secrets).

Deliverable summary:
- Matrix results table
- Commands run
- Remaining waivers
- Sonar/QG notes
- Final go/no-go recommendation
```
