# 02 — Column Behavior Test Cases & How to Make Correct

Primary unit suites:

- `frontend/tests/lib/audit-interaction-utils.test.ts` — columns 1–6
- `frontend/tests/lib/audit-results-filters-johari.test.ts` — Issue Type / Johari / Select
- `frontend/tests/lib/tag-scan-results.test.ts` — Tag Scan overrides
- Heal suites + `frontend/e2e/audit-heal.spec.ts` — Select / Auto Heal / Heal Status

---

## Column 1 — Interaction Type

### Behavior cases

| # | Given | Expect |
|---|---|---|
| 1.1 | `interaction_filter_key: "scroll"` + taxonomy label `"Scroll Depth"` / `"Vertical scroll"` | Shows registry label |
| 1.2 | `interaction_filter_key: null` and no scenario mapping | Shows **Unclassified** |
| 1.3 | No filter key, but `scenario_id` mapped → key | Resolves from scenario→filter map |
| 1.4 | Runtime override: `final_interaction_filter_key` ≠ detected | Prefer **final** key for type |
| 1.5 | Tag Scan `interaction_type: "click"` | Shows **Click** |
| 1.6 | Tag Scan `libraryLoaded` / `page_load` | Shows **Page Load** |

### How to make correct

Backend must stamp a real `interaction_filter_key` (or a mappable `scenario_id`).  
UI resolves only via `resolveRowInteractionFilterKey` → `getFilterKeyLabelSync`.

```text
interaction_filter_key (or scenario_id map)
  → taxonomy label
  → Interaction Type cell
```

---

## Column 2 — Tracking Event

### Behavior cases

| # | Given | Expect |
|---|---|---|
| 2.1 | CTA details `CTA "Talk to Us"…` | **Talk to Us** |
| 2.2 | `control_label: '<button> "Slide 2"'` | Strip HTML → **Slide 2** |
| 2.3 | Probe details `"Tracking calls after interaction: 2"` | **Not** `"2"` — use Control line or scenario title |
| 2.4 | Evidence `Control: Matt Black` | **Matt Black** |
| 2.5 | Empty parse + title `"Scroll Depth Tracking"` | Scenario title (never empty / em dash) |
| 2.6 | GTM/AEP scoped audit + goals | Expected event name when platform convention requires it |
| 2.7 | Tag Scan | `tracking_event` / `xdr_item` |

### How to make correct

Prefer structured fields in order:

1. `element_metadata.control_label` / expected event from contract  
2. Else parse details/evidence carefully  
3. Else `scenario_title`

Use `resolveExpectedEventNameForRow` for scoped AEP/GTM/Launch audits when the cell should be the **event name**.

---

## Column 3 — Metadata

### Behavior cases

| # | Given | Expect |
|---|---|---|
| 3.1 | Click + placement / section / control_label | Placement / Section / CTA summary |
| 3.2 | Scroll or Page Load | `page is {url}` |
| 3.3 | Form + `form_name` | Prefer form name + section |
| 3.4 | AEP tab row | Tab-scoped metadata |
| 3.5 | Runtime beacon override hover→click | Append runtime classification note |
| 3.6 | Tag Scan (any classification) | **Not Applicable** |

### How to make correct

Persist rich `element_metadata` at scan time:

```json
{
  "control_label": "Shop Now",
  "section_heading": "Hero",
  "placement_id": "header_nav",
  "form_name": "Contact Us"
}
```

Page/scroll: only need `source_url`. Tag Scan always short-circuits to **Not Applicable**.

---

## Column 4 — Issue Type

### Behavior cases

| # | Given `status` | Expect label | In table? |
|---|---|---|---|
| 4.1 | `PASS` | Accurate | Yes |
| 4.2 | `WARN` | Mistracked | Yes |
| 4.3 | `FAIL` | Dark Data | Yes |
| 4.4 | `ORPHAN` | Unutilized | Yes |
| 4.5 | `INFO` | Not Present | **No** |
| 4.6–4.8 | Tag Scan classifications | Mapped Johari labels | Yes (except N/A→INFO) |

### How to make correct

Only use `scenarioStatusDisplayLabel(status)`.  
Engines emit correct Johari status. Frontend filters `INFO` out of table builders.

---

## Column 5 — Detail

### Behavior cases

| # | Given | Expect |
|---|---|---|
| 5.1 | WARN + ui_details + recommendation | `Current: …` + `Expected: …` |
| 5.2 | PASS | Plain text only — **no** Current/Expected |
| 5.3 | `ui_details` + gap_details | Prefer **ui_details** |
| 5.4 | GA4 missing params + structured `gap_details` | Live list of missing `ep.*` |
| 5.5 | GA4 multiple properties / duplicates | Live IDs / event names |
| 5.6 | No gap_details | Generic fallback for scenario |
| 5.7 | Tag Scan | `formatTagScanDetail` Current/Expected style |

### How to make correct

Backend should set:

- `ui_details` — short plain-language “what happened”
- `recommendation` — expected behavior (feeds Expected for WARN)
- `gap_details` / `observed_contract` — structured evidence

UI path: `getMistrackedDetailDisplay(...)` only.

---

## Column 6 — Technical Fix

### Behavior cases

| # | Given | Expect |
|---|---|---|
| 6.1 | PASS / INFO | Empty |
| 6.2 | FAIL/WARN/ORPHAN + `expected_contract` | Platform snippet |
| 6.3 | FAIL/WARN + filter key, no contract | Filter-key fallback |
| 6.4 | Infrastructure, no key, no contract | Empty |
| 6.5 | Snippet formatting | Numbered Steps 1–3 |
| 6.6 | Tag Scan | **Not Applicable** |

### How to make correct

1. Attach `expected_contract` (or stamp filter key for fallback).  
2. Gate with `shouldShowTechnicalFix(status)`.  
3. Prefer contract → `contractToTechnicalFix`; else filter-key fallback.  
4. Tag Scan: never generate a real fix.

---

## Column 7 — Select

### Behavior cases

| # | Given | Expect |
|---|---|---|
| 7.1 | Viewer | No checkbox |
| 7.2 | Editor + FAIL/WARN + `heal_supported !== false` + deploy connected | Checkbox enabled |
| 7.3 | `heal_supported === false` | No Select / no heal |
| 7.4 | PASS but heal rollback-ready | Checkbox still available |
| 7.5 | Tag Scan | Not in scope |
| 7.6 | Bulk heal with 0 selected | Error: select at least one |

### How to make correct

Stamp `heal_supported` (AEP `stamp_heal_supported`).  
Row key = `{category}::{scenario_id}::{iterationIndex}`.  
Keep Select visible after PASS when rollback-ready.

---

## Column 8 — Auto Heal

### Behavior cases

| # | Given | Expect |
|---|---|---|
| 8.1 | FAIL/WARN + healable + admin + connected | **Heal Now** |
| 8.2 | Editor request flow | **Request Heal** |
| 8.3 | Rollback-ready | **Rollback** |
| 8.4 | Deploy in progress | Progress chip |
| 8.5 | Platform not connected | Disabled + connect title |
| 8.6 | No projectId | Block with link-project message |
| 8.7 | Tag Scan / `heal_supported === false` | Hidden |
| 8.8 | Prerequisites fail | Validation blockers before deploy |

### How to make correct

Gate order:

1. Not Tag Scan  
2. FAIL/WARN (or rollback path)  
3. `heal_supported !== false`  
4. Role + deploy configured + project linked  
5. Platform prerequisites  
6. Heal service / preview→apply

---

## Column 9 — Heal Status

### Behavior cases

| # | Given | Expect |
|---|---|---|
| 9.1 | Publish success, proof pending | Published — verification pending |
| 9.2 | Proof running | Verifying… |
| 9.3 | Proof VERIFIED | Verification passed (green only when verified) |
| 9.4 | Proof failed | Verification failed |
| 9.5 | Inconclusive | Amber — not green |
| 9.6 | Rolled back | Rolled back |
| 9.7 | Recheck regression | Regression / still-verified labels |
| 9.8 | No heal history | Empty / none |

### How to make correct

Heal Status comes from heal records merged from local storage + backend manifests + deferred proof.  
Never paint green unless truly verified. Merge by strict storage key (`url::rowKey`).

---

## Quick map: column → how to verify

| Column | Run / look at |
|---|---|
| 1–6 | `frontend/tests/lib/audit-interaction-utils.test.ts` |
| 4 + INFO hide | `audit-results-filters-johari.test.ts` |
| Tag Scan 1–8 | `tag-scan-results.test.ts` |
| 7–9 | heal unit suites + `frontend/e2e/audit-heal.spec.ts` |

---

## Related

- [Table flow & columns](./01-table-flow-and-columns.md)
- [Sample tables](./03-sample-tables.md)
- [All interactions matrix](./04-all-interactions-behavior-matrix.md)
