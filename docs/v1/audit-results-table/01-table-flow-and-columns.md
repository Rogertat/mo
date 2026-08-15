# 01 — Audit Results Table: Flow & Columns

## High-level flow

```text
User runs audit (Page / Deep / Tag Scan)
        │
        ▼
Backend engines (Launch / AEP / GTM / CDP) or Tag Scan mapper
        │
        ▼
Saved in DB
  • analytics_presence_audits     → header (score, counts, technical_details)
  • analytics_presence_scenarios  → one row per finding (page/deep)
  • OR technical_details.tag_scan → Tag Scan mapping items
        │
        ▼
Frontend loads
  GET /api/analytics-presence-audit/{id}
  GET /api/analytics-presence-audit/{id}/scenarios   (page/deep)
        │
        ▼
Group by URL → categories → table rows
  buildUrlGroupTableRows()  or  Tag Scan builders
        │
        ▼
9-column table in AuditResults (audit-results-real.tsx)
```

**UI entry:** `frontend/app/audit/page.tsx` → `AuditResults` in `frontend/components/audit-results-real.tsx`.

---

## Where results are produced

### Entry APIs

| Endpoint | Role |
|---|---|
| `POST /api/analytics-presence-audit/run` | Start page/deep/tag scan |
| `GET /api/analytics-presence-audit/{audit_id}` | Audit header (score, counts, `technical_details`) |
| `GET /api/analytics-presence-audit/{audit_id}/scenarios` | **Table row source** for page/deep scans |

### Pipelines

| Scan type | Producers | Persist |
|---|---|---|
| Page / Deep | Engines (`launch.py`, `aep.py`, GTM) + CDP slice + ExactValidation | `analytics_presence_scenarios` |
| Tag Scan | `tag_scan/service.py` + `xdr_mapper.py` | `technical_details.tag_scan.mapping.items` |

Prescriptive fields (`gap_code`, `expected_contract`, `observed_contract`, `gap_details`) live in **`element_metadata`** (and may be promoted top-level on API read).

---

## Status meanings (Issue Type / Johari)

| Backend `status` | UI label | Meaning |
|---|---|---|
| `PASS` | **Accurate** | Expected tracking matches observation |
| `WARN` | **Mistracked** | Tracking present but wrong / incomplete |
| `FAIL` | **Dark Data** | Expected tracking missing |
| `ORPHAN` | **Unutilized** | Observed tracking with no XDR/goal expectation |
| `INFO` | **Not Present** | Interaction checked; control not on page — **hidden from table** |

Health scoring (typical): PASS = 1.0, WARN = 0.5, FAIL/ORPHAN = 0.0.

### Tag Scan classification → status

| Classification | Status | UI Issue Type |
|---|---|---|
| `mapped` / `observed` | PASS | Accurate |
| `missing` | FAIL | Dark Data |
| `ambiguous` / `unsupported` | WARN | Mistracked |
| `not_applicable` | INFO | Not Present |

---

## The 9 columns

### 1. Interaction Type

**Show:** Bucket — Page Load, Button click, Form, Vertical scroll, etc.  
**Source:** `interaction_filter_key` → taxonomy label (`getFilterKeyLabelSync`). Missing → `Unclassified`.  
**Tag Scan:** `interaction_type` on mapping item.

### 2. Tracking Event

**Show:** Named tracking event / control label.  
**Source:** Expected event (scoped platforms), `element_metadata.control_label`, parsed details/evidence, or `scenario_title`.  
**Tag Scan:** `tracking_event` / `xdr_item`.

### 3. Metadata

**Show:** Where/how the control was observed.

| Interaction family | Typical content |
|---|---|
| Click / CTA / Form / Tab | Label, section, placement |
| Page Load / Scroll | Page URL (`page is …`) |
| Tag Scan | Always **Not Applicable** |

### 4. Issue Type

**Show:** Johari label from status (table above).  
Optional heal-channel sublabel (Launch / CMS / Embed) when enabled.

### 5. Detail

**Show:** Human explanation. Prefer `ui_details`.  
For **WARN / Mistracked:** `Current: …` + `Expected: …`.  
Tag Scan: `formatTagScanDetail`.

### 6. Technical Fix

**Show:** Remediation snippet for healable statuses only (`FAIL` / `WARN` / `ORPHAN`).

| When | What |
|---|---|
| Has `expected_contract` | Contract → platform snippet |
| No contract, has filter key | Filter-key fallback |
| PASS / INFO | Empty |
| Tag Scan | **Not Applicable** |

### 7. Select

Checkbox for bulk Auto Heal / Rollback.  
Enabled for editors/admins when deploy is connected and row is healable (or rollback-ready).  
Tag Scan: **Not in scope**.

### 8. Auto Heal

| Condition | UI |
|---|---|
| Healable FAIL/WARN | Heal Now / Request Heal |
| Rollback-ready | Rollback / Request Rollback |
| In progress | Progress chip |
| `heal_supported === false` or Tag Scan | Hidden |

### 9. Heal Status

History from heal records (published / verifying / verified / failed / rolled back).  
**Not** a scenario DB column — keyed by URL + row key.

---

## Page/Deep vs Tag Scan

| Aspect | Page / Deep | Tag Scan |
|---|---|---|
| Row source | `analytics_presence_scenarios` | `technical_details.tag_scan` |
| Metadata / Technical Fix | Real values | **Not Applicable** |
| Select / Auto Heal | Yes (when configured) | No |
| Extra action | Heal / Rollback | Save draft blueprint |

---

## Ideal scenario payload (page/deep)

```json
{
  "scenario_id": "cta_interaction_1",
  "scenario_title": "Button Click Tracking",
  "status": "FAIL",
  "interaction_filter_key": "button_click",
  "ui_details": "CTA \"Shop\" was clicked but no tracking call was detected.",
  "details": "...",
  "recommendation": "Fire an internalCampaign click on CTA Shop.",
  "source_url": "https://example.com/",
  "element_metadata": {
    "control_label": "Shop",
    "section_heading": "Hero",
    "placement_id": "header_nav",
    "gap_code": "missing_tracking",
    "expected_contract": {},
    "observed_contract": {}
  },
  "heal_supported": true
}
```

Then:

```text
GET scenarios
  → group by URL/category
  → buildUrlGroupTableRows
  → enrichAuditRow + getMistrackedDetailDisplay
  → 9-column table + heal gates
```

---

## Related

- [Column behavior tests](./02-column-behavior-test-cases.md)
- [Sample tables](./03-sample-tables.md)
- [All interactions matrix](./04-all-interactions-behavior-matrix.md)
