# 03 — Sample Audit Results Tables

Visual examples of the same **9-column** table used in `AuditResults`.

---

## Page / Deep scan — mixed statuses

| Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status |
|---|---|---|---|---|---|---|---|---|
| Button click | Shop Now | Placement: header_nav \| Section: "Hero" \| CTA: "Shop Now" | Dark Data | CTA "Shop Now" was clicked but no tracking call was detected. | Step 1: Include dataLayer/adobeDataLayer snippet… Step 2: Publish… Step 3: Validate… | ☑ | Heal Now | — |
| Text link click | Learn More | Placement: footer \| Section: "Resources" \| CTA: "Learn More" | Mistracked | Current: CTA click used unexpected event name `btn_click`.<br><br>Expected: Fire `internalCampaign` on Learn More. | Step 1: …event: "internalCampaign"… | ☐ | Heal Now | — |
| Page Load | page_view | page is https://example.com/home | Accurate | GA4 / platform page view detected on this page. | — | — | — | — |
| Vertical scroll | scroll | page is https://example.com/home | Mistracked | Current: Only 25% milestone observed.<br><br>Expected: Fire 25/50/75/100% scroll milestones. | Step 1: dataLayer.push scrollDepth… | ☐ | Heal Now | Published — verification pending |
| Form | form_submit | form is Contact Us section is Get in Touch | Dark Data | Form submit completed but no collect hit was detected. | Step 1: …event: "formSubmit"… | ☑ | Heal Now | — |
| Click to WhatsApp | WhatsApp | — | Not Present | No WhatsApp control on this page. | — | — | — | — |

> **Note:** `Not Present` (INFO) rows are usually **hidden** from the live table and Johari totals; shown here for illustration.

---

## How to read one Dark Data row

```text
Button click | Shop Now | Placement/Section/CTA | Dark Data | missing beacon detail | fix snippet | ☑ | Heal Now | —
```

| Cell | Meaning |
|---|---|
| Interaction Type | Bucket (`button_click` → Button click) |
| Tracking Event | Control / event name (`Shop Now`) |
| Metadata | Where it was on the page |
| Issue Type | Johari label from `FAIL` → Dark Data |
| Detail | What went wrong |
| Technical Fix | How to remediate |
| Select / Auto Heal / Heal Status | Heal workflow (Heal Status empty until you heal) |

---

## Tag Scan style

| Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status |
|---|---|---|---|---|---|---|---|---|
| Page Load | event1 | Not Applicable | Accurate | Current: Rule mapped to XDR expectation… | Not Applicable | Not in scope | — | — |
| Click | cta_shop | Not Applicable | Dark Data | Current: Expected rule missing from container… Expected: … | Not Applicable | Not in scope | — | — |
| Click | unknown_click | Not Applicable | Mistracked | Current: Ambiguous match… Expected: … | Not Applicable | Not in scope | — | — |

Tag Scan rules:

- Metadata = **Not Applicable**
- Technical Fix = **Not Applicable**
- Select / Auto Heal = out of scope (`heal_supported === false`)

---

## Example backend JSON → UI cells

```json
{
  "scenario_id": "cta_interaction_1",
  "scenario_title": "Button Click Tracking",
  "status": "FAIL",
  "interaction_filter_key": "button_click",
  "ui_details": "CTA \"Shop Now\" was clicked but no tracking call was detected.",
  "recommendation": "Fire an internalCampaign click on CTA Shop Now.",
  "source_url": "https://example.com/",
  "element_metadata": {
    "control_label": "Shop Now",
    "section_heading": "Hero",
    "placement_id": "header_nav",
    "expected_contract": { "event_name": "internalCampaign" }
  },
  "heal_supported": true
}
```

| Column | Resolved value |
|---|---|
| Interaction Type | Button click |
| Tracking Event | Shop Now |
| Metadata | Placement / Section / CTA from `element_metadata` |
| Issue Type | Dark Data |
| Detail | ui_details text |
| Technical Fix | From `expected_contract` (or filter-key fallback) |
| Select / Auto Heal | Enabled (FAIL + heal_supported) |
| Heal Status | — until heal runs |

---

## Full per-interaction samples

See [04 — All interactions behavior matrix](./04-all-interactions-behavior-matrix.md) for all 71 interactions with different behavior focuses.

---

## Related

- [Table flow & columns](./01-table-flow-and-columns.md)
- [Column behavior tests](./02-column-behavior-test-cases.md)
