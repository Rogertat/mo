# 05 — Before & After Implementation

**Purpose:** Side-by-side view of the audit results table **before** (current / incomplete) vs **after** (target contract-driven implementation).

**Audience:** QA, product, frontend, backend  
**Related:** [Implementation guide](../audit-results-71-interaction-types-implementation.md) · [Column contract](./01-table-flow-and-columns.md)

---

## 1. One-line summary

| | Before | After |
|---|---|---|
| **How columns fill** | Mix of engine text + frontend regex + static GA4/filter-key fallbacks | Scenario row + registry + blueprint `expected_contract` only |
| **Coverage** | ~15 keys have blueprints; many show weak Detail / empty or generic Technical Fix | All registry keys (70 + Unclassified edge) have correct 9-column behavior |
| **Heal** | Often offered on rows without a real fix recipe | Gated by `heal_supported` + contract / recipe |

---

## 2. Architecture — before vs after

### Before

```text
Discovery / probe
  → loose details / recommendation strings
  → often missing interaction_filter_key or expected_contract
  → persist partial scenario
       │
       ▼
Frontend enrichAuditRow()
  → regex parse CTA labels from details
  → static GA4 Detail templates
  → filter-key / Define Goals Technical Fix fallbacks
  → "Unclassified" when taxonomy not ready or key null
```

**Problems**

- Interaction Type flashes **Unclassified** or stays null when taxonomy/key missing
- Tracking Event can show probe counts (`Tracking calls: 2`) as labels
- Metadata scraped from evidence text instead of `element_metadata`
- Detail shows engine jargon (`Prescriptive audit: FAIL`) instead of `ui_details` / `gap_details`
- Technical Fix invents snippets from filter keys even when no blueprint exists (`gap_code: no_blueprint`)
- Select / Heal appears on infra / non-healable rows

### After

```text
CONFIG: registry + tracking_blueprint (key × platform) + heal mappings
       │
Discovery → classify (stamp interaction_filter_key)
  → probe / engine
  → generate_contract(blueprint, element)
  → compare(expected, observed)
  → scenario with:
       interaction_filter_key, element_metadata,
       ui_details, gap_details, expected_contract,
       observed_contract, gap_code, heal_supported
       │
       ▼
Frontend enrichAuditRow()
  → label from registry only
  → Tracking Event from control_label / expected event
  → Metadata from element_metadata (or page URL for scroll/page_load)
  → Issue Type from status (Johari)
  → Detail from ui_details / gap_details (WARN → Current + Expected)
  → Technical Fix from expected_contract only
  → Select / Heal only when heal_supported and FAIL/WARN
```

**Design rule:** If a column cannot be derived from `scenario + registry + contract`, fix the **backend scenario builder**, not a new frontend regex.

---

## 3. Column-by-column — before vs after

| Column | Before (broken / incomplete) | After (correct) |
|---|---|---|
| **1. Interaction Type** | `null` key → **Unclassified**; taxonomy race → wrong label | Always stamped `interaction_filter_key` → registry label |
| **2. Tracking Event** | Regex on `details`; HTML tags; probe telemetry as label | `control_label` / expected event name; plain text |
| **3. Metadata** | Parsed from evidence bullets; inconsistent | Structured `element_metadata` (CTA/form/tab) or `page is {url}` |
| **4. Issue Type** | Raw PASS/FAIL sometimes shown; INFO cluttered table | Johari only; INFO **hidden** from table |
| **5. Detail** | Generic / technical engine strings; WARN without Expected | Prefer `ui_details`; WARN = `Current` + `Expected` |
| **6. Technical Fix** | Static filter-key / Define Goals fallbacks; shown on PASS | From `expected_contract` only; empty on PASS; Tag Scan N/A |
| **7. Select** | Offered on non-healable / Tag Scan rows | Only healable FAIL/WARN or rollback-ready |
| **8. Auto Heal** | Heal Now even when no recipe (`heal_supported` missing) | Hidden when `heal_supported === false` or Tag Scan |
| **9. Heal Status** | Empty or stale / wrong tone (green before verified) | Truthful history: pending → verifying → verified / failed / rolled back |

---

## 4. Sample table — BEFORE (same URL, incomplete payload)

What users often see today when blueprints / metadata / contracts are missing:

| Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status |
|---|---|---|---|---|---|---|---|---|
| Unclassified | Tracking calls after interaction: 0 | — | FAIL | Prescriptive audit: FAIL (no_blueprint) | *(generic dataLayer.push from filter fallback or empty)* | ☑ | Heal Now | — |
| Unclassified | CTA "\<button\> Shop" | CTA "Shop" was clicked… | WARN | Some GA4 events fire without custom parameters | Hardcoded GA4 template | ☐ | Heal Now | — |
| Scroll | — | — | Mistracked | Scroll depth analysis completed… | Define Goals fallback snippet | ☐ | Heal Now | — |
| Page Load | ga4_page_view_coverage | — | Accurate | GA4 page_view detected | *(sometimes still shows fix)* | — | — | — |
| — | menu_navigation_tracking | — | Dark Data | No analytics beacons… | Empty or wrong platform snippet | ☑ | Heal Now | — |

**Symptoms**

- Unclassified / raw scenario ids in Tracking Event  
- HTML in labels  
- Detail not human-readable  
- Technical Fix not tied to a real blueprint  
- Heal offered when there is nothing safe to deploy  

---

## 5. Sample table — AFTER (same interactions, correct payload)

| Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status |
|---|---|---|---|---|---|---|---|---|
| Button click | Shop Now | Placement: header_nav \| Section: "Hero" \| CTA: "Shop Now" | Dark Data | CTA "Shop Now" was clicked but no tracking call was detected. | Contract snippet for `button_click` × platform (Steps 1–3) | ☑ | Heal Now | — |
| Text link click | Read more | Placement: body \| Section: "Articles" \| CTA: "Read more" | Mistracked | Current: event `link_click`.<br><br>Expected: `internalCampaign` with link name. | Contract snippet for `text_link` | ☐ | Heal Now | — |
| Vertical scroll | scroll | page is https://example.com/home | Mistracked | Current: only 25% observed.<br><br>Expected: 25/50/75/100 milestones. | Scroll blueprint contract | ☐ | Heal Now | — |
| Page Load | page_view | page is https://example.com/home | Accurate | Page view detected on this page. | — | — | — | — |
| Menu navigation | Products | Placement: header_nav \| control: "Products" | Dark Data | No analytics beacons or data layer pushes after menu click. | Menu navigation contract | ☑ | Heal Now | — |

**Guarantees**

- Interaction Type = registry label  
- Tracking Event = clean control / event  
- Metadata = structured or page URL  
- Detail = comparator / `ui_details`  
- Technical Fix = contract only  
- Heal only when `heal_supported`  

---

## 6. Same row — JSON before vs after

### Example: Button click Dark Data

#### Before (incomplete scenario)

```json
{
  "scenario_id": "cta_interaction_1",
  "scenario_title": "Button Click Tracking",
  "status": "FAIL",
  "interaction_filter_key": null,
  "details": "Tracking calls after interaction: 0",
  "recommendation": "Add tracking",
  "element_metadata": null,
  "ui_details": null,
  "expected_contract": null,
  "heal_supported": null
}
```

**UI result:** Unclassified · bad Tracking Event · empty Metadata · weak Detail · fallback or empty Technical Fix · Heal may still show.

#### After (complete scenario)

```json
{
  "scenario_id": "cta_interaction_1",
  "scenario_title": "Button Click Tracking",
  "status": "FAIL",
  "interaction_filter_key": "button_click",
  "ui_details": "CTA \"Shop Now\" was clicked but no tracking call was detected.",
  "details": "CTA \"Shop Now\" was clicked but no tracking call was detected.",
  "recommendation": "Implement button click tracking per blueprint",
  "gap_code": "missing_tracking",
  "gap_details": ["No analytics beacons or data layer pushes captured after interaction"],
  "prescriptive_mode": true,
  "element_metadata": {
    "control_label": "Shop Now",
    "section_heading": "Hero",
    "placement_id": "header_nav",
    "gap_code": "missing_tracking",
    "expected_contract": {
      "platform": "gtm",
      "event_name": "cta_click",
      "datalayer_paths": ["event", "click_text"]
    },
    "observed_contract": {},
    "prescriptive_mode": true
  },
  "heal_supported": true,
  "source_url": "https://example.com/"
}
```

**UI result:** Button click · Shop Now · Placement/Section/CTA · Dark Data · clear Detail · contract Technical Fix · Select + Heal Now.

---

## 7. Behavior test — before fail vs after pass

Use the same Given for each interaction; assert After expectations.

| Check | Before (fail) | After (pass) |
|---|---|---|
| Interaction Type | Unclassified / wrong | Registry label for key |
| Tracking Event | Probe count / HTML / scenario_id | Plain control or expected event |
| Metadata | Empty or copied Detail | Structured meta or page URL |
| Issue Type | Raw status string | Johari label; INFO not in table |
| Detail | `no_blueprint` / engine jargon | `ui_details` / gap list; WARN has Expected |
| Technical Fix | Static fallback or empty wrongly | Contract snippet only when FAIL/WARN/ORPHAN |
| Select | Always on FAIL | Only healable FAIL/WARN |
| Auto Heal | Shown without recipe | Hidden if `heal_supported === false` |
| Heal Status | Green before verified | Pending until verified |

### Assertion template (after)

```text
GIVEN scenario with interaction_filter_key, element_metadata, ui_details, expected_contract
WHEN results table builds the row
THEN all 9 columns match the After contract in §3
 AND INFO rows are excluded
 AND Technical Fix is empty when status is PASS
 AND Heal is hidden when heal_supported is false or Tag Scan
```

---

## 8. Interaction coverage — before vs after

| Layer | Before | After |
|---|---|---|
| Registry keys | Present (~70–71) | Same (source of Interaction Type labels) |
| Tracking blueprints | ~15 keys × 3 platforms | **All** active keys × GTM / Launch / AEP |
| Prescriptive compare | Partial; many `no_blueprint` | Every key has contract compare |
| Persist fields | Often drops `gap_details` / contract | `prepare_scenario_db_kwargs` always stores full set |
| Frontend | Regex + static TF fallbacks | Contract + registry only |
| Tag Scan | N/A columns inconsistently | Always Metadata/TF = Not Applicable; no Heal |

Full per-key sample After rows: [04 — All interactions behavior matrix](./04-all-interactions-behavior-matrix.md).

---

## 9. Implementation checklist (move Before → After)

### Backend

- [ ] Stamp `interaction_filter_key` on every probe/CTA/form/scroll row (never null for classified controls)
- [ ] Persist `element_metadata` with `control_label`, placement, section
- [ ] Add / complete blueprints for remaining keys (see implementation guide §8)
- [ ] `generate_contract` + `compare` → `ui_details`, `gap_details`, `expected_contract`, `observed_contract`
- [ ] Persist via `prepare_scenario_db_kwargs` / promote on API
- [ ] Stamp `heal_supported` (AEP and equivalents)

### Frontend

- [ ] Gate labels on `interactionFiltersReady`
- [ ] Prefer metadata / contract over regex and static GA4 Detail templates
- [ ] Technical Fix from `expected_contract` only (remove static filter-key fallbacks when After is enforced)
- [ ] Hide INFO; gate Select / Heal on `heal_supported`
- [ ] Heal Status tones only green when verified

### QA

- [ ] Run column cases in [02 — Column behavior tests](./02-column-behavior-test-cases.md)
- [ ] Spot-check Before vs After tables in §4–§5 on a real audit
- [ ] Walk matrix rows in [04](./04-all-interactions-behavior-matrix.md) for priority keys first (click, form, scroll, page_load)

---

## 10. Tag Scan — before vs after

| Column | Before | After |
|---|---|---|
| Metadata | Sometimes empty / invents context | Always **Not Applicable** |
| Technical Fix | Sometimes empty / wrong heal copy | Always **Not Applicable** |
| Select / Auto Heal | Confusing if shown | **Not in scope** / hidden |
| Detail | Inconsistent | `formatTagScanDetail` Current/Expected |
| Issue Type | Mixed labels | Same Johari map as page/deep |

---

## Related docs

- [README](./README.md)
- [01 — Table flow & columns](./01-table-flow-and-columns.md)
- [02 — Column behavior tests](./02-column-behavior-test-cases.md)
- [03 — Sample tables](./03-sample-tables.md)
- [04 — All interactions matrix](./04-all-interactions-behavior-matrix.md)
- [71 interaction implementation guide](../audit-results-71-interaction-types-implementation.md)
