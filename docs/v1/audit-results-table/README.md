# Audit Results Table — Documentation Pack

**Audience:** QA, frontend, backend  
**UI:** `frontend/components/audit-results-real.tsx`  
**Registry:** `backend/core/constants/audit_interaction_registry.json` (70 keys + Unclassified edge case = 71)

This pack explains the **audit results table**: where rows come from, what each column means, how to make each column correct, sample rows, and behavior test cases for every interaction.

## Documents

| Doc | Contents |
|---|---|
| [01 — Table flow & columns](./01-table-flow-and-columns.md) | End-to-end data flow, APIs, storage, Johari statuses, 9-column contract |
| [02 — Column behavior test cases](./02-column-behavior-test-cases.md) | Per-column Given/When/Then tests + how to make each column work |
| [03 — Sample tables](./03-sample-tables.md) | Visual sample rows (page/deep scan + Tag Scan) |
| [04 — All interactions behavior matrix](./04-all-interactions-behavior-matrix.md) | Sample row + behavior focus for all 71 interactions |
| [05 — Before & after implementation](./05-before-after-implementation.md) | Side-by-side Before vs After for architecture, columns, JSON, and QA checks |

## Related implementation guide

- [`../audit-results-71-interaction-types-implementation.md`](../audit-results-71-interaction-types-implementation.md) — engineering rollout for contracts/blueprints across platforms

## Quick column map

| # | Column | Primary source |
|---|---|---|
| 1 | Interaction Type | `interaction_filter_key` → taxonomy label |
| 2 | Tracking Event | Expected event / control label / scenario title |
| 3 | Metadata | `element_metadata` or page URL (scroll / page load) |
| 4 | Issue Type | Scenario `status` → Johari label |
| 5 | Detail | `ui_details` / gap evidence; WARN → Current + Expected |
| 6 | Technical Fix | `expected_contract` or filter-key fallback (not PASS) |
| 7 | Select | Local selection for heal/rollback |
| 8 | Auto Heal | Deploy / request / rollback actions |
| 9 | Heal Status | Heal records history (not scenario DB column) |

## Key code paths

| Layer | Path |
|---|---|
| Results UI | `frontend/components/audit-results-real.tsx` |
| Row builder | `frontend/lib/audit-results-filters.ts` → `buildUrlGroupTableRows` |
| Column enricher | `frontend/lib/audit-interaction-utils.ts` → `enrichAuditRow` |
| Status labels | `frontend/lib/scenario-status-display.ts` |
| Tag Scan rows | `frontend/lib/tag-scan-results.ts` |
| Unit tests | `frontend/tests/lib/audit-interaction-utils.test.ts` |
| Johari / filters tests | `frontend/tests/lib/audit-results-filters-johari.test.ts` |
| Tag Scan tests | `frontend/tests/lib/tag-scan-results.test.ts` |
| Heal e2e | `frontend/e2e/audit-heal.spec.ts` |
