# CDP Scan Contract

> **Status:** Phase 0 contract freeze (Tag Scan TS-0 + Deep/Page runtime fields)  
> **Audience:** Backend, frontend, product, reporting  
> **Sources:** [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md) §6–§9, [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md)  
> **Code types:** `backend/core/audit/tag_scan/verification_contract.py`, `backend/core/audit/coverage/completeness_gate.py`, `backend/core/audit/scan_types.py`

This document freezes terminology and JSON shapes for CDP scan products. **Tag Scan verification** is fully specified in §3–§11. **Deep Scan and Page Scan** runtime fields are specified in §12–§16 and must not contradict the shared status model in §2–§4.

---

## 1. Scan types

| `scan_type` | Product intent |
|-------------|----------------|
| `tag_scan` | Deployed public container artifact assessment vs XDR — **not** per-page runtime proof |
| `page_scan` | 1–5 supplied URLs, CDP page executor, no site-wide BFS |
| `deep_scan` | Full declared inventory via CDP-rendered BFS + durable page queue |

Tag Scan must be selected explicitly. Do not map legacy `audit_depth` values to `tag_scan`.

---

## 2. Separate statuses (all scan types)

Three independent concepts must never be conflated:

| Field | Question it answers | Owner phase |
|-------|---------------------|-------------|
| `completeness_status` | Was the declared scope fully accounted for? | Coverage ledger + completeness gate |
| `validation_status` | Did recoverable evidence conform to XDR? | ExactValidation (or Tag Scan container adapter) |
| `overall_status` | Existing product-level PASS/WARN/FAIL derived from health score | Existing scoring (unchanged semantics) |

**Rules:**

- A scan can be **complete** and still have **validation issues** — that means TrueMeasure checked the full scope and found problems.
- Validation failure affects `validation_status` only; it does **not** make evidence collection incomplete.
- Complete collection does **not** imply correct analytics implementation.
- `pending` is allowed only while a scan is in flight. Completed scans must not persist `pending`.

---

## 3. `completeness_status`

### Allowed values

| Value | Meaning | User-facing label |
|-------|---------|-------------------|
| `complete` | All declared scope reached a terminal disposition | Scan complete |
| `partial` | Some scope could not be fetched, interpreted, or classified with full confidence | Scan completed with gaps |
| `failed` | Primary evidence collection did not succeed | Scan could not be completed |
| `pending` | Scan still running (transient) | — |
| `awaiting_blueprint` | **Tag Scan only.** Inventory recovered but no XDR blueprint exists to classify mapped vs missing | Configure XDR to enable mapping |

### Tag Scan gate rules

**Complete** when all of the following hold:

- Primary container artifact was fetched.
- Required referenced chunks were fetched **or** reported with a terminal reason.
- Parse completed without fatal error (`parse_status` is `complete` or `partial` with no fatal failure).
- Every XDR expectation row has a terminal classification: `mapped`, `missing`, `ambiguous`, `unsupported`, or `not_applicable`.
- Inventory-only scans (no XDR) use `awaiting_blueprint`, not `complete`.

**Partial** when:

- Some referenced resources could not be fetched or interpreted (`missing`, `auth_required`, `inaccessible`).
- Parse returned `partial` or parser warnings exist.
- True unresolved mapping issues exist (`ambiguous` / `unsupported` excluding inventory-only `no_xdr_expectations`).

**Failed** when:

- No container was detected for the selected platform.
- Primary container artifact was not fetched.
- Primary parse failed (`parse_status == failed`).

**Not failures for completeness:**

- XDR items classified `missing` — that is a validation/mapping outcome, not incomplete collection.
- `ambiguous` or `unsupported` with a reason code — valid terminal states.

---

## 4. `validation_status`

### Allowed values

| Value | Meaning | User-facing label |
|-------|---------|-------------------|
| `no_issues` | ExactValidation (or Tag Scan adapter) ran; no contract issues in checked scope | No issues found in checked scope |
| `issues_found` | Validation ran; one or more XDR contract issues detected | Issues found |
| `not_run` | Validation intentionally skipped (e.g. no XDR blueprint, inventory-only Tag Scan) | Validation not applicable |
| `failed` | Validation engine error; not a business-rule failure | Validation could not run |
| `pending` | Scan still running (transient) | — |

### Tag Scan validation scope (v1)

- Run only when project XDR expectations exist.
- Validate **mapped** items against recoverable container evidence.
- Do **not** re-validate items already terminal as `missing`, `ambiguous`, or `unsupported` in the mapper.
- `not_run` + `exact_validation_run: false` when `no_xdr_expectations` / inventory-only.
- Container assessment disclaimer remains required regardless of validation outcome.

### Legacy mapping (deprecated)

| Legacy value | Contract value |
|--------------|----------------|
| `valid` | `no_issues` |
| `invalid` | `issues_found` |
| `pending` (completed scan) | must not persist |

---

## 5. Coverage ledger

The ledger is the authoritative record of what was discovered, attempted, and terminal-dispositioned. `coverage_summary` is a **derived** projection of ledger totals.

### Ledger item types (Tag Scan)

| `item_type` | Description | Example |
|-------------|-------------|---------|
| `container_artifact` | Primary deployment file discovered on the page | Adobe Launch `launch-*.min.js` |
| `referenced_chunk` | Secondary file required to interpret the container | Split rule modules, GTM resource chunks |
| `parse_item` | Recoverable entity from a parser | Launch rule, GTM tag, AEP config signal |
| `xdr_expectation` | One XDR blueprint row compared to container evidence | Page Load event + eVar mapping |

### Terminal dispositions

| `disposition` | Meaning |
|---------------|---------|
| `observed` | Evidence recovered with acceptable confidence |
| `mapped` | XDR expectation matched to container evidence |
| `missing` | Expected configuration not found in container |
| `ambiguous` | Recoverable but not confidently matchable |
| `unsupported` | Construct type not supported by parser |
| `not_applicable` | XDR row excluded from this platform slice |
| `failed` | Fetch or parse failed for this item |
| `skipped` | Intentionally not attempted (policy, limit, duplicate) |

Every `failed` or `skipped` terminal row **must** include a `reason_code` and optional `reason_message`.

### Tag Scan ledger invariants

Before the completeness gate runs, these invariants must hold:

```text
artifacts_discovered
  = artifacts_fetched + artifacts_failed + artifacts_skipped

artifacts_failed + artifacts_skipped
  = terminal rows with disposition in { failed, skipped }

xdr_items_total
  = mapped + missing + ambiguous + unsupported + not_applicable + observed

xdr_items_total
  = count(ledger rows where item_type = xdr_expectation)
```

Additional rules:

- `attempted` is not equivalent to `observed` or `mapped`.
- Unclassified XDR rows prevent `completeness_status: complete`.
- Ledger is persisted at `technical_details.tag_scan.ledger` (JSON array in v1; optional DB table in later phases).

### Minimum ledger row shape

```json
{
  "item_id": "artifact:https://assets.adobedtm.com/.../launch-abc.min.js",
  "item_type": "container_artifact",
  "platform": "adobe_launch",
  "source_url": "https://example.com/",
  "artifact_url": "https://assets.adobedtm.com/.../launch-abc.min.js",
  "disposition": "observed",
  "reason_code": "",
  "reason_message": "",
  "metadata": {
    "http_status": 200,
    "sha256": "…"
  }
}
```

---

## 6. `coverage_summary` (Tag Scan)

Additive fields inside `evidence_summary.coverage_summary`. Existing keys (`container_files_checked`, `xdr_items_mapped`, etc.) are retained for backward compatibility.

### Required fields (after TS-1+)

| Field | Type | Description |
|-------|------|-------------|
| `scan_type` | `"tag_scan"` | Constant |
| `container_files_checked` | int | Artifacts discovered or fetch-attempted |
| `container_files_fetched` | int | `status == fetched` |
| `container_files_failed` | int | `missing`, `auth_required`, `inaccessible` |
| `parse_status` | string | Worst-case parse status across active platform parser |
| `xdr_items_total` | int | Total XDR expectation rows evaluated |
| `xdr_items_mapped` | int | |
| `xdr_items_missing` | int | |
| `xdr_items_ambiguous` | int | |
| `xdr_items_unsupported` | int | |
| `xdr_items_observed` | int | Inventory-only rows when no XDR |
| `exact_validation_run` | bool | Whether validation adapter executed |
| `exact_validation_pass` | bool \| null | `null` when `exact_validation_run` is false |
| `ledger_row_count` | int | Total ledger rows |
| `skipped_items` | array | See below |

### `skipped_items` entry shape

```json
{
  "type": "referenced_chunk",
  "url": "https://assets.adobedtm.com/.../rules.min.js",
  "reason": "auth_required",
  "message": "HTTP 403"
}
```

`type` is one of: `container_artifact`, `referenced_chunk`, `parse_item`, `xdr_expectation`.

### Example (complete Tag Scan with validation issues)

```json
{
  "scan_type": "tag_scan",
  "container_files_checked": 4,
  "container_files_fetched": 3,
  "container_files_failed": 1,
  "platforms_detected": ["adobe_launch"],
  "platforms_detected_display": ["Adobe Launch"],
  "launch_rules_found": 12,
  "gtm_tags_found": null,
  "aep_config_signals_found": null,
  "parse_status": "partial",
  "xdr_items_total": 25,
  "xdr_items_mapped": 20,
  "xdr_items_missing": 3,
  "xdr_items_ambiguous": 1,
  "xdr_items_unsupported": 1,
  "xdr_items_observed": 0,
  "exact_validation_run": true,
  "exact_validation_pass": false,
  "ledger_row_count": 42,
  "skipped_items": [
    {
      "type": "referenced_chunk",
      "url": "https://assets.adobedtm.com/.../rules.min.js",
      "reason": "auth_required",
      "message": "HTTP 403"
    }
  ]
}
```

---

## 7. Evidence summary persistence

Tag Scan writes these additive fields to `analytics_presence_audits.evidence_summary`:

| Field | Contract type |
|-------|---------------|
| `scan_type` | `"tag_scan"` |
| `completeness_status` | §3 |
| `validation_status` | §4 |
| `coverage_summary` | §6 |
| `tag_scan_disclaimer` | Required human-readable limitation text |

Full structured payload remains at `technical_details.tag_scan` including optional `ledger` array (TS-1+).

---

## 8. Verification pipeline (Tag Scan)

```text
discovery  → ledger.record_artifact_discovered
fetch      → ledger.record_artifact_result
parse      → ledger.record_parse_result
map        → ledger.record_xdr_item
validation → run_tag_scan_exact_validation (if XDR exists)     [TS-4+]
gate       → CompletenessGate.evaluate_tag_scan               [TS-2+]
persist    → evidence_summary + technical_details.tag_scan
```

---

## 9. Out of scope for Tag Scan contract

The following belong to Deep/Page Scan phases and are **not** required on Tag Scan `coverage_summary`:

- `urls_discovered`, `urls_audited`, `bfs_frontier_empty`
- `interactions_discovered`, `interactions_eligible`, `journeys_completed`
- Celery task IDs, worker leases, page interaction ledger DB tables

Use `null` or omit these keys on Tag Scan responses.

---

## 12. Legacy `audit_depth` compatibility (Phase 0 freeze)

Legacy requests without `scan_type` retain existing behaviour. The table below documents **intent only** — no silent conversion to `scan_type` occurs.

| `audit_depth` | Implied product | Maps to `scan_type` (documentation) |
|---------------|-----------------|-------------------------------------|
| `single` | One or few explicit URLs | `page_scan` |
| `10`, `25`, `50`, `100`, `all`, `entire` | Full-site presence audit | `deep_scan` |

Tag Scan is never inferred from `audit_depth`. Code helper: `map_audit_depth_to_scan_type()` in `scan_types.py`.

### URL normalization (all runtime scans)

Canonical URL identity uses `UrlPolicy` (`backend/core/audit/deep_scan/url_policy.py`):

- same-domain filter for Deep Scan discovery
- strip tracking params (`utm_*`, `gclid`, `fbclid`, …)
- remove fragments
- normalize `www.` host prefix
- trailing-slash policy on paths
- configurable query allowlist

Page Scan selected URLs are normalized via `normalize_audit_url()` before validation.

---

## 13. Deep Scan `coverage_summary` (runtime)

Additive fields inside `evidence_summary.coverage_summary` for `scan_type: deep_scan`.

| Field | Type | Description |
|-------|------|-------------|
| `scan_type` | `"deep_scan"` | Constant |
| `urls_declared` | int | Final declared inventory size |
| `urls_checked` | int | Pages reaching terminal success |
| `urls_failed` | int | Pages with terminal failure |
| `urls_skipped` | int | Pages skipped with reason |
| `interactions_discovered` | int | Interaction ledger denominator |
| `interactions_terminal` | int | Interactions with terminal disposition |
| `interactions_eligible` | int | Safe/eligible interactions |
| `interactions_attempted` | int | Executed interactions |
| `journeys_completed` | int | Approved journeys reaching terminal state |
| `frontier_empty` | bool | BFS frontier drained (queued + leased = 0) |
| `bfs_frontier_empty` | bool | Alias for frontier exhaustion flag |
| `exact_validation_run` | bool | Runtime EV executed |
| `exact_validation_pass` | bool \| null | `null` when EV not run |
| `mandatory_work_non_terminal` | bool | True when ledger has non-terminal mandatory rows |
| `skipped_items` | array | Expandable skip/fail reasons |

### Deep Scan completeness gate rules

Implemented in `evaluate_deep_scan_gate()`:

| Result | Condition |
|--------|-----------|
| `failed` | Frontier not empty, mandatory work non-terminal, >5% page failures, or global validation failure |
| `partial` | Interaction terminal gap, some page failures within threshold, or EV not run |
| `complete` | All gate checks pass and EV ran |

User-facing labels (§2) apply to `completeness_status` on the audit row.

---

## 14. Page Scan `coverage_summary` (runtime)

Additive fields for `scan_type: page_scan`.

| Field | Type | Description |
|-------|------|-------------|
| `scan_type` | `"page_scan"` | Constant |
| `urls_declared` | int | Requested URLs (1–5) |
| `urls_checked` | int | Terminal success count |
| `urls_failed` | int | Terminal failure count |
| `urls_skipped` | int | Skipped with reason |
| `interactions_eligible` | int | Eligible interactions across declared URLs |
| `interactions_attempted` | int | Executed interactions |
| `journeys_completed` | int | 0 or 1 for optional bounded journey |
| `exact_validation_run` | bool | Runtime EV executed |
| `exact_validation_pass` | bool \| null | `null` when EV not run |
| `skipped_items` | array | Per-URL or per-interaction skip reasons |

### Page Scan completeness gate rules

Implemented in `evaluate_page_scan_gate()`:

| Result | Condition |
|--------|-----------|
| `failed` | >50% declared URLs failed |
| `partial` | Some URL or interaction gaps, or EV not run |
| `complete` | All declared URLs terminal, interactions accounted for, EV ran |

Page Scan does **not** crawl beyond the declared 1–5 URLs. UI must show scope disclaimer.

---

## 15. Runtime verification pipeline (Deep / Page — target)

```text
discovery / page tasks
  → coverage ledger (DB + in-memory)
  → audit_aggregator
  → run_exact_validation_from_runtime (if XDR exists)
  → evaluate_deep_scan_gate / evaluate_page_scan_gate
  → persist evidence_summary + technical_details
  → WebSocket completion (once, after gate)
```

Until Phases 4–6 are wired, Deep/Page may stamp URL-count-derived `coverage_summary` via `stamp_runtime_scan_metadata()` — this is **not** the final contract path.

---

## 16. Benchmark workloads (Phase 0 freeze)

| Workload | Shape | Purpose |
|----------|-------|---------|
| `page-like-1` | 1 URL | Page Scan baseline |
| `page-like-5` | 5 URLs | Page Scan baseline |
| `presence-10-pages` | 10 pages | Deep Scan small baseline |
| `presence-50-pages` | 50 pages | Deep Scan medium baseline |
| `tag-scan-parser-throughput` | fixture | Parser throughput target only |

Stored in `docs/benchmarks/playwright-baseline.json`. Capture via `backend/scripts/capture_playwright_baseline.py`.

### User-facing outcome labels (all scan types)

| Concept | Label |
|---------|-------|
| Full scope accounted for | Scan complete |
| Scope gaps remain | Scan completed with gaps |
| Collection failed | Scan could not be completed |
| XDR issues in checked scope | Issues found |
| No XDR issues in checked scope | No issues found in checked scope |

---

## 17. Phase 0 exit checklist (platform contract)

- [x] `scan_type` values approved (`page_scan`, `tag_scan`, `deep_scan`)
- [x] `audit_depth` compatibility mapping documented
- [x] URL normalization policy referenced
- [x] Safety policy documented (`cdp-safety-policy.md`)
- [x] Benchmark workloads defined
- [x] User-facing labels defined
- [x] Deep/Page `coverage_summary` field shapes defined
- [x] Deep/Page gate rules documented
- [ ] Measured baselines captured (E0-S1 — operator action)

---

## 10. Phase TS-0 exit checklist

- [x] `completeness_status` values documented
- [x] `validation_status` values documented
- [x] Ledger item types and terminal dispositions defined
- [x] Tag Scan `coverage_summary` additive fields defined
- [x] Tag Scan ledger invariants defined
- [x] Python contract types in `verification_contract.py`
- [x] TS-1 implements ledger writes (TagScanService + persistence)
- [x] TS-2 implements shared completeness gate
- [x] TS-3 makes ExactValidation concurrency-safe (in-memory + audit-scoped output)
- [x] TS-4 implements ExactValidation adapter (`exact_validation_adapter.py` + service wiring)
- [x] TS-5 wires TagScanService verification pipeline (ledger → EV → gate → persist)
- [x] TS-6 surfaces verification in frontend (`tag-scan-summary.tsx`, exports)

---

## 11. Phase TS-7 exit gate (Tag Scan verification complete)

Run the automated test gates before merging Tag Scan verification work:

```powershell
# Backend (from repo root)
.\backend\scripts\run_tag_scan_verification_test_gate.ps1

# Frontend (from repo root)
.\frontend\scripts\run_tag_scan_verification_test_gate.ps1
```

Manual equivalent:

```powershell
cd backend
python -m pytest tests/test_tag_scan_verification_contract.py `
       tests/test_coverage_ledger_tag_scan.py `
       tests/test_completeness_gate_tag_scan.py `
       tests/test_exact_validation_concurrency.py `
       tests/test_tag_scan_exact_validation_adapter.py `
       tests/test_tag_scan_service.py `
       tests/test_tag_scan_verification_exit_gate.py `
       tests/test_xdr_mapper.py -o "addopts=" -q --tb=short

cd ..\frontend
npm test -- tag-scan-results tag-scan-export tag-scan-summary --no-coverage
```

### Exit checklist

| # | Criterion | Automated test |
|---|-----------|----------------|
| 1 | `exact_validation_run` is `true` when XDR exists and EV ran | `test_tag_scan_verification_exit_gate.py::TestExitCriterion1*` |
| 2 | `validation_status` is never `"pending"` on completed scans | `TestExitCriterion2*` + `tag-scan-summary.test.tsx` |
| 3 | `completeness_status` comes from shared `CompletenessGate` | `TestExitCriterion3*` |
| 4 | Coverage summary includes artifact fetch disposition + ledger invariants | `TestExitCriterion4*` + `test_coverage_ledger_tag_scan.py` |
| 5 | Complete scan with XDR gaps → `complete` + `validation: issues_found` | `TestExitCriterion5*` |
| 6 | No-XDR inventory → `validation: not_run`, `exact_validation_run: false` | `TestExitCriterion6*` |
| 7 | UI shows disclaimer + completeness/validation badges | `tag-scan-summary.test.tsx` |
| 8 | Concurrent ExactValidation runs do not corrupt output | `TestExitCriterion8*` + `test_exact_validation_concurrency.py` |

- [x] TS-7 test gate scripts and exit-criteria tests added

---

*Prefer this document over ad-hoc field names when implementing TS-1 through TS-7.*
