# Adobe Auto-Heal: Health Score & Heal Impact Architecture

**Version:** 1.0.0  
**Date:** 2026-06-18  
**Parent:** [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md)  
**Related:** [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md), [PRD-updated.md](./PRD-updated.md)

> **Instance-agnostic rule:** All scoring, patching, and verification in this document operate on **stable audit row identity** (`source_url`, `scenario_id`, heal `row_keys` / `storage_key`) and **live scenario evidence** from the original audit. No site-specific URLs, no hard-coded scenario catalogs, and no pattern-matching shortcuts that assume a single customer layout.

---

## 1. Purpose

This document defines the **correct architecture** for:

1. **Health Score** — how overall audit health is calculated.
2. **Heal Impact (score delta)** — how much a heal improved the **same** audit the user started from.
3. **Verification audit** — what role a post-heal re-audit plays (evidence only, not the score source of truth).

It replaces the anti-pattern of comparing two independent audit runs’ top-level `health_score` values.

---

## 2. Core principles

### 2.1 Health Score = business criticality

Not all failures are equal.

| Scenario (example)        | Status | Business impact |
| ------------------------- | ------ | --------------- |
| Adobe Launch missing      | FAIL   | Critical        |
| RSID missing              | FAIL   | Critical        |
| Form tracking missing     | FAIL   | Medium          |
| Scroll tracking missing   | FAIL   | Low             |

A simple pass ratio:

```text
PASS count / TOTAL scenarios × 100
```

treats every scenario equally and ignores **which** failures matter most. That is insufficient for product decisions (dashboard priority, heal ROI, executive summary).

The correct health score is a **weighted business-criticality score** derived from PRD categories and category weights.

### 2.2 Heal impact = change on the original audit

User expectation:

```text
Audit before heal
    → apply heal
    → recalculate the same audit scenario set
    → show improvement
```

Heal impact is meaningful only when:

- Same URLs (scope of the original audit)
- Same scenarios (same row identities)
- Same weights (same PRD formula)
- Only **statuses** change for healed rows

### 2.3 Verification audit = proof, not score

A post-heal verification re-audit proves that selected scenarios now pass on live pages. It is **evidence**. It must **not** become the source of truth for heal score delta.

---

## 3. Definitions

| Term | Definition |
| ---- | ---------- |
| **Original audit** | The audit the user is viewing when they select rows and run Auto-Heal. Stored in `analytics_presence_audits` with its scenario rows in `analytics_presence_scenarios`. |
| **Health score** | Integer 0–100 from `_calculate_weighted_score()` over the full scenario set for that audit. |
| **Category score** | Per–PRD-category percentage from the same weighted engine (`category_scores` / `category_breakdown`). |
| **Heal selection** | Rows chosen by the user, identified by `row_keys` / `storage_key` (`source_url` + stable row key). |
| **Before snapshot** | Per-row `scenario_id`, `source_url`, `status`, `category` captured at heal time from the original audit. |
| **Verification audit** | A separate re-audit run on healed URLs to confirm live behavior. Produces `verification_status` per row. |
| **Patched scenario set** | Copy of the **original audit’s** scenarios with statuses updated only where verification (and runtime proof, when required) confirms improvement. |
| **Heal impact (score delta)** | `patched_health_score − original_health_score`, using the same weighted formula on the same scenario population. |

---

## 4. Health score formula (source of truth)

**Engine:** `backend/services/advanced_analytics_audit_engine.py` → `_calculate_weighted_score()`

**Category mapping:** `_map_scenario_to_prd_category(scenario_id, scenario_title)` — driven by audit engine output, not by static site configuration.

### 4.1 Status points

| Status | Points |
| ------ | ------ |
| PASS   | 1.0    |
| WARN   | 0.5    |
| FAIL   | 0.0    |
| ORPHAN | 0.0    |
| INFO   | 0.0    |

### 4.2 Category weights (PRD)

| PRD category                         | Weight |
| ------------------------------------ | ------ |
| Tag Presence Audit                   | 1.5×   |
| Library Validation                   | 1.4×   |
| Error Detection                      | 1.3×   |
| Tag Firing Behavior                  | 1.3×   |
| Interaction Tracking Audit           | 1.2×   |
| Form & Engagement Tracking Audit     | 1.2×   |
| Tracking Stability Audit             | 1.1×   |

### 4.3 Overall score

For each PRD category present in the scenario set:

```text
category_score = average(status_points) across scenarios in that category
```

Then:

```text
overall_score =
  Σ(category_score × category_weight)
  /
  Σ(category_weight)
  × 100
```

Rounded to integer 0–100 for storage and display.

### 4.4 What must use this formula

| Consumer | Must use weighted score |
| -------- | ----------------------- |
| `analytics_presence_audits.health_score` (persisted) | Yes |
| Audit results header / gauge | Yes |
| Dashboard `latest_health_score` (derived from audits) | Yes |
| Heal **before** score | Yes |
| Heal **after** score (patched set) | Yes |
| Category deltas on heal records | Yes (same engine, per category) |

**Do not** persist or display pass-ratio `PASS / TOTAL × 100` as the canonical health score when the PRD weighted engine is available for the same scenario list.

---

## 5. Heal impact formula

```text
heal_impact =
  _calculate_weighted_score(patched_scenarios).health_score
  −
  _calculate_weighted_score(original_scenarios).health_score
```

Category-level heal impact uses the same engine on the same category keys:

```text
category_heal_impact =
  patched_category_score − original_category_score
```

Only categories touched by healed rows are required in per-row heal history; overall delta is always computed on the **full** original scenario set.

---

## 6. End-to-end flow

```mermaid
flowchart TD
  A[Original audit persisted] --> B[User selects heal rows]
  B --> C[Capture before snapshots from original scenarios]
  C --> D[Deploy heal]
  D --> E[Verification re-audit on healed URLs]
  E --> F{Row verified?}
  F -->|yes| G[Patch status on copy of original scenarios]
  F -->|no| H[Keep original status on patched copy]
  G --> I[_calculate_weighted_score patched set]
  H --> I
  A --> J[_calculate_weighted_score original set]
  J --> K[before_health_score]
  I --> L[after_health_score]
  K --> M[heal_impact = after − before]
  L --> M
  M --> N[Persist on heal record + optional UI patch]
```

### Step 1 — Store the original audit

```text
Audit A
  N scenarios (all URLs in scope)
  health_score = weighted score over N scenarios
```

Persisted in DB. This is the baseline; it does not change when heal runs.

### Step 2 — Run heal

User selects rows by stable identity (`row_keys`, `scenario_id`, `source_url`). Deploy scoped Adobe configuration.

### Step 3 — Verification proves the heal

Re-audit **only** the URLs implicated by the heal selection. For each selected row:

- Match verification scenario to original row by `scenario_id` + `source_url` (same rules as `findScenarioStatusOnUrl`).
- Set `verification_status`: `verified`, `partial`, or `failed`.
- Optionally attach runtime proof (analytics beacon / data layer) when the heal type requires site-side evidence.

Verification output: **boolean / status evidence per row**. Not a replacement health score.

### Step 4 — Patch the original scenario set

```text
patched_scenarios = deep_copy(original_audit_scenarios)

for each healed row_key:
  if verification_status == verified:
    patched_scenarios[matching_row].status = after_status from verification
  else:
    patched_scenarios[matching_row].status = unchanged
```

Rules:

- Patch **only** rows in the heal selection that verification addresses.
- Do not add or remove scenarios from the original set for scoring purposes.
- Do not import the verification audit’s full scenario list into the patched set.

### Step 5 — Recalculate weighted score

```python
before = _calculate_weighted_score(original_scenarios)
after  = _calculate_weighted_score(patched_scenarios)
```

### Step 6 — Compute and persist delta

```text
before_health_score = before["health_score"]
after_health_score  = after["health_score"]
heal_impact         = after_health_score − before_health_score
```

Store on heal record (`before_health_score`, `after_health_score`, `score_delta`) and in `adobe_heal_history` verification payload. Link `verification_audit_id` for traceability only.

### Step 7 — UI update

- **Audit results view:** Patch displayed scenario statuses for healed rows; update header health score to `after_health_score` from the **patched original set**, not from the verification audit row.
- **Heal banner:** `Health score {before} → {after} ({±delta})`.
- **Per-row heal record:** Show verification label (`Healed ✓ Verified`) and optional category delta for that row’s category.

---

## 7. Worked example

### Original audit

| Scenario            | Status | Category (PRD)        |
| ------------------- | ------ | --------------------- |
| Launch missing      | FAIL   | Tag Presence          |
| RSID missing        | PASS   | Library Validation    |
| Form tracking       | FAIL   | Form & Engagement     |

```text
Health score = 45   (weighted)
```

### After heal (Launch + Form rows selected; Launch verified PASS, Form still FAIL)

Patched set — same three scenarios, statuses updated only where verified:

| Scenario            | Status |
| ------------------- | ------ |
| Launch missing      | PASS   |
| RSID missing        | PASS   |
| Form tracking       | FAIL   |

```text
Health score = 72   (weighted, same formula, same scenario count)
Heal impact  = +27
```

---

## 8. Anti-patterns (do not implement)

### 8.1 Verification audit score as “after” score

```text
❌ heal_impact = verification_audit.health_score − original_audit.health_score
```

**Why wrong:**

- Verification audit may cover **fewer URLs** than the original.
- Verification may emit a **different number of scenarios** (dynamic forms, CTAs, scroll rows).
- Verification is a **different dataset**, not a recalculation of the same audit.

### 8.2 Pass-ratio aggregation overriding weighted score

```text
❌ health_score = PASS_count / TOTAL_count × 100
```

when persisting multi-URL audit results, if the scenario list is available for `_calculate_weighted_score()`.

**Why wrong:** WARN rows get no partial credit; category weights are ignored; heal impact diverges from PRD and from per-URL engine output.

### 8.3 Replacing original audit row in DB with verification audit scores

The original `analytics_presence_audits` row remains the audit the user ran. Heal impact is a **derived** update on a patched view or explicit heal metadata — not overwriting history with a new audit’s global score.

### 8.4 Instance-specific scoring shortcuts

```text
❌ Hard-coded URLs, customer names, or scenario catalogs for scoring
❌ Pattern-based overrides (“if URL contains X, weight Y”)
❌ Single-property or single-form assumptions in the delta path
```

Scoring must work for **any** project, URL set, and scenario instances the audit engine produced.

### 8.5 Silent fallbacks

```text
❌ If category_scores missing, assume 0 or copy verification score
❌ If patch match fails, treat row as PASS
❌ If weighted recalc unavailable, use pass ratio
```

If required inputs are missing (no original scenarios, no match for a healed row), **do not compute a misleading delta** — surface an explicit “score unavailable” state and keep verification status separate.

---

## 9. Instance-agnostic row identity

Heal and patch logic must key rows the same way across environments:

| Field | Role |
| ----- | ---- |
| `source_url` | Page where the scenario was evaluated |
| `scenario_id` | Engine-assigned scenario identity (e.g. form instance + phase) |
| `row_key` / `storage_key` | Stable UI row identity: `{source_url}::{row_key}` |
| `category` | PRD category label from audit row (for category delta display) |

Matching verification results to original rows:

```text
match when:
  scenario_id equal (case-normalized)
  AND source_url equal when both present
```

No regex. No URL canonicalization beyond what the audit and heal pipelines already use for row keys.

---

## 10. Persistence model

| Data | Where | Notes |
| ---- | ----- | ----- |
| Original `health_score` | `analytics_presence_audits.health_score` | Weighted; full scenario set |
| Category scores (audit) | `evidence_summary.category_scores` | Integer % per PRD category |
| Category breakdown (audit) | `technical_details.category_breakdown` | Full weighted engine payload |
| Original scenarios | `analytics_presence_scenarios` | Updated on verified heal (status patch) |
| Post-heal audit metadata | `evidence_summary.heal_impact`, `technical_details.heal_impact` | Before/after scores, deltas, category maps |
| Heal before/after/delta | `auto_tag_schema_details` → `adobe_heal_history[].heal_manifest.verification` | `original_audit_id`, category maps, `scenario_count`, `row_results` |
| `verification_audit_id` | Heal verification payload | Traceability only |

---

## 11. Component responsibilities

| Layer | Responsibility |
| ----- | -------------- |
| `advanced_analytics_audit_engine._calculate_weighted_score` | **Single** scoring function for audit + heal |
| `comprehensive_audit_service` | Persist weighted score for final audit; stop replacing with pass-ratio when scenarios are known |
| `audit-adobe-heal-verify.runAdobePostHealVerification` | Run verification; return per-row status evidence |
| **New or extended:** `computeHealImpactFromOriginalAudit` | Patch original scenarios → recalc weighted score → delta |
| `audit-heal-score-delta.ts` | Format and subtract only; no alternate scoring logic |
| `audit-results-real.tsx` | Use patched recalc for banner and header; not `verification_audit.health_score` |
| `persistAdobeHealVerification` | Store before/after/delta from patched recalc |

---

## 12. Acceptance criteria

1. **Same population:** Before and after scores use the **same** scenario count and URLs as the original audit.
2. **Weighted only:** Stored and displayed health scores use `_calculate_weighted_score`, not pass ratio.
3. **Verification isolated:** `verification_audit.health_score` is never used as `after_health_score` for heal impact.
4. **Verified rows only:** Only rows with `verification_status === verified` (and runtime proof when required) get status patches.
5. **Instance-agnostic:** Works for any project URL and any dynamic `scenario_id` the engine emits.
6. **No false deltas:** If patch or recalc cannot run with integrity, delta is omitted — not guessed.
7. **Category deltas:** Computed from the same weighted engine on the same category keys before and after patch.

---

## 13. Migration note (current vs target)

| Area | Previous behavior | Current behavior |
| ---- | ----------------- | ---------------- |
| Multi-URL audit persist | `PASS/TOTAL × 100` | `_calculate_weighted_score(all_scenario_results)` + `evidence_summary.category_scores` |
| Live partial audit | Pass ratio | Weighted score + category maps on each URL completion |
| Heal after score | `verification_audit.health_score` | Recalc on patched **original** scenarios via `/adobe/heal-impact` |
| Heal persist | JSON only on autotag config | Also updates original audit row + scenarios in DB |
| UI after heal | Client patch only | Refetches audit from DB when `original_audit_updated` |

---

## 14. Summary rules

```text
Health Score
=
Weighted business-criticality score
calculated from the audit’s full scenario set
using _calculate_weighted_score()
```

```text
Heal Score Delta
=
_calculate_weighted_score(patched_original_scenarios).health_score
−
_calculate_weighted_score(original_scenarios).health_score
```

```text
Verification Audit
=
Evidence that healed scenarios now pass on live pages
(linked by scenario_id + source_url + row_keys)
```

```text
Verification Audit ≠ Source of truth for heal score delta
```

This is the architectural correction required for Adobe Auto-Heal scoring to match user expectation and PRD intent.
