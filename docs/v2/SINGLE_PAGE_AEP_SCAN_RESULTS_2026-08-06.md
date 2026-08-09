# Single-Page AEP Scan Results

> Scan date: 2026-08-06  
> Scan mode: single-page CDP page scan only  
> Scope: exact URLs only, not full-site traversal

## Summary

Both requested URLs were scanned as single pages. The page-scan pipeline successfully collected interaction inventories for each homepage, but both scans hit the `180s` page budget before returning usable AEP beacon evidence.

That means:

- The interaction counts below are valid page-scan inventory results.
- Reliable per-interaction AEP beacon payload details were **not** returned by this page-scan run.
- The only scenario row returned for each page was a `page_budget_exceeded` warning on `page_load`.

---

## 1. Citibank Singapore

**URL:** `https://www.citibank.com.sg/`

### Result

- Total detected interaction instances: `52`
- AEP beacon details captured: `No`
- Scan outcome: `WARN`
- Reason: `timed out before expected beacon/interaction evidence was observed (page_budget_exceeded, budget=180s)`

### Detected interactions

| Interaction | Count |
|---|---:|
| `hover` | 45 |
| `image_click` | 4 |
| `button_click` | 3 |

### Beacon result

- Interactions that triggered confirmed AEP beacons in this **single-page scan**: `None confirmed`
- Returned scenario row:
  - `page_load` -> `WARN`
  - Evidence: `timed out before expected beacon/interaction evidence was observed (page_budget_exceeded, budget=180s)`

---

## 2. Xera Bank

**URL:** `https://xerabank.xerago.com/`

### Result

- Total detected interaction instances: `63`
- AEP beacon details captured: `No`
- Scan outcome: `WARN`
- Reason: `timed out before expected beacon/interaction evidence was observed (page_budget_exceeded, budget=180s)`

### Detected interactions

| Interaction | Count |
|---|---:|
| `hover` | 15 |
| `card_click` | 12 |
| `button_click` | 9 |
| `text_link` | 4 |
| `hover_zoom` | 4 |
| `hover_animation` | 3 |
| `hover_dropdown` | 2 |
| `checkbox_selection` | 1 |
| `click_to_top` | 1 |
| `click_whatsapp` | 1 |
| `form` | 1 |
| `hero_banner` | 1 |
| `horizontal_scroll` | 1 |
| `infinite_scroll` | 1 |
| `logo_home` | 1 |
| `menu_navigation` | 1 |
| `parallax_scroll` | 1 |
| `scroll` | 1 |
| `scroll_reveal_animation` | 1 |
| `sticky_scroll` | 1 |
| `text_input` | 1 |

### Beacon result

- Interactions that triggered confirmed AEP beacons in this **single-page scan**: `None confirmed`
- Returned scenario row:
  - `page_load` -> `WARN`
  - Evidence: `timed out before expected beacon/interaction evidence was observed (page_budget_exceeded, budget=180s)`

---

## Interpretation

This markdown captures the result of the lighter single-page page-scan path only. It is useful for:

- seeing which interaction types were discovered on each homepage
- comparing relative interaction density between pages
- confirming that the page scan did not complete far enough to produce reliable AEP beacon evidence

It is **not sufficient** to claim that these pages have no AEP beacons at all. It only shows that the bounded single-page scan did not finish with beacon-level evidence within the page budget.
