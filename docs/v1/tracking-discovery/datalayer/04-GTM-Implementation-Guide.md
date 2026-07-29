# GTM Implementation Guide

**Version:** 1.0.0
**Date:** 2026-07-02
**Audience:** GTM container administrators, frontend engineers wiring up data
to GTM and GA4.
**Project:** `Embedur` (and any future consumer using the same taxonomy).

---

## 1. Container prerequisites

1. **GTM container version:** Web container, GA4-compatible.
2. **GA4 config tag:**
   - Tag ID: `<G-XXXXXXX>` (project-specific).
   - `send_page_view: true`.
   - `linker`: enabled for cross-domain forms (default domains from blueprint).
3. **Built-in variables:** enable `Event`, `Form Element`, `Form URL`,
   `Click ID`, `Click Text`, `Click URL`, `Page Path`.
4. **Data Layer version:** `2` (default — do NOT use `1`).
5. **Environment:** publish to `live` only after Preview validation against
   [08-QA-and-Validation-Playbook.md](./08-QA-and-Validation-Playbook.md).

---

## 2. Data Layer Variables (DLV) — register once

These DLVs are referenced by every tag below. Create them in
**Variables → User-Defined Variables → Data Layer Variable**:

| Variable name in GTM | Type | Data Layer Variable Path | Used by events |
|---|---|---|---|
| `DLV - form.name` | DLV | `form.name` | 1–7 |
| `DLV - form.category` | DLV | `form.category` | 1–7 |
| `DLV - form.applicationStatus` | DLV | `form.applicationStatus` | 1–7 |
| `DLV - form.fieldAbandonment` | DLV | `form.fieldAbandonment` | 1–7 |
| `DLV - form.validationError` | DLV | `form.validationError` | 1–7 |
| `DLV - form.stepNumber` | DLV | `form.stepNumber` | 4 (optional) |
| `DLV - form.stepName` | DLV | `form.stepName` | 4 (optional) |
| `DLV - form.completionTimeMs` | DLV | `form.completionTimeMs` | 6 (optional) |
| `DLV - internalCampaign.category` | DLV | `internalCampaign.category` | 8 |
| `DLV - internalCampaign.title` | DLV | `internalCampaign.title` | 8 |
| `DLV - internalCampaign.ctatext` | DLV | `internalCampaign.ctatext` | 8 |
| `DLV - internalCampaign.slot` | DLV | `internalCampaign.slot` | 8 |
| `DLV - search.withResult` | DLV | `searches.withResult` | 9 |
| `DLV - search.withoutResult` | DLV | `searches.withoutResult` | 10 |
| `DLV - search.resultClick` | DLV | `search.resultClick` | 11 |

---

## 3. Triggers — one per event

Create these in **Triggers → New**:

| # | Trigger name | Type | Condition |
|---|---|---|---|
| T1 | `CE - formLoad` | Custom Event | `Event equals formLoad` |
| T2 | `CE - formStart` | Custom Event | `Event equals formStart` |
| T3 | `CE - formComplete` | Custom Event | `Event equals formComplete` |
| T4 | `CE - formStepsComplete` | Custom Event | `Event equals formStepsComplete` |
| T5 | `CE - formAbandonment` | Custom Event | `Event equals formAbandonment` |
| T6 | `CE - formCompletionTime` | Custom Event | `Event equals formCompletionTime` |
| T7 | `CE - formValidationError` | Custom Event | `Event equals formValidationError` |
| T8 | `CL - internalCampaignClick` | Click — All Elements | `Click Element matches CSS selector [data-campaign-slot]` |
| T9 | `CE - searcheswithResult` | Custom Event | `Event equals searcheswithResult` |
| T10 | `CE - searcheswithoutResult` | Custom Event | `Event equals searcheswithoutResult` |
| T11 | `CL - searchresultClick` | Click — Link Only | `Click URL contains hostname AND Click Element matches CSS selector [data-search-results] a, [data-search-results] button` |

> ⚠️ T8 and T11 use **Click triggers**, not Custom Event triggers — the
> `internalcampaignClick` and `searchresultClick` `dataLayer.push` calls
> happen from inside `document.addEventListener('click', …)` handlers in
> the application code. See [07-Implementation-Cookbook.md](./07-Implementation-Cookbook.md).

---

## 4. Tags — one GA4 event per interaction

Create one **Google Analytics: GA4 Event** tag per interaction in
**Tags → New**:

### 4.1 GA4 event — form_load

| Setting | Value |
|---|---|
| Configuration tag | (the GA4 config tag from §1) |
| Event Name | `form_load` |
| Trigger | `CE - formLoad` |
| Event parameters | `form_name` ← `{{DLV - form.name}}`<br>`form_category` ← `{{DLV - form.category}}`<br>`application_status` ← `{{DLV - form.applicationStatus}}`<br>`field_abandonment` ← `{{DLV - form.fieldAbandonment}}`<br>`validation_error` ← `{{DLV - form.validationError}}` |

### 4.2 GA4 event — form_start
Same as §4.1 with `Event Name = form_start`. Trigger `CE - formStart`.

### 4.3 GA4 event — form_complete
Same as §4.1 with `Event Name = form_complete`. Trigger `CE - formComplete`.

### 4.4 GA4 event — form_steps_complete
Same as §4.1 plus:
- `form_step_number` ← `{{DLV - form.stepNumber}}`
- `form_step_name` ← `{{DLV - form.stepName}}`

Trigger `CE - formStepsComplete`.

### 4.5 GA4 event — form_abandonment
Same as §4.1. Trigger `CE - formAbandonment`. In the GA4 config tag, set
`send_page_view: false` to avoid polluting page-view metrics when fired
during unload.

### 4.6 GA4 event — form_completion_time
Same as §4.1 plus:
- `completion_time_ms` ← `{{DLV - form.completionTimeMs}}`

Trigger `CE - formCompletionTime`.

### 4.7 GA4 event — form_validation_error
Same as §4.1. Trigger `CE - formValidationError`.

### 4.8 GA4 event — internal_campaign_click
| Setting | Value |
|---|---|
| Event Name | `internal_campaign_click` |
| Trigger | `CL - internalCampaignClick` |
| Event parameters | `internal_campaign_category` ← `{{DLV - internalCampaign.category}}`<br>`internal_campaign_title` ← `{{DLV - internalCampaign.title}}`<br>`internal_campaign_cta_text` ← `{{DLV - internalCampaign.ctatext}}`<br>`internal_campaign_slot` ← `{{DLV - internalCampaign.slot}}` |

### 4.9 GA4 event — search_with_result
| Setting | Value |
|---|---|
| Event Name | `search_with_result` |
| Trigger | `CE - searcheswithResult` |
| Event parameters | `search_keyword` ← `{{DLV - search.withResult}}` |

### 4.10 GA4 event — search_without_result
Same as §4.9 with Event Name `search_without_result`,
keyword = `{{DLV - search.withoutResult}}`, Trigger `CE - searcheswithoutResult`.

### 4.11 GA4 event — search_result_click
Same as §4.9 with Event Name `search_result_click`,
keyword = `{{DLV - search.resultClick}}`, Trigger `CL - searchresultClick`.

---

## 5. Cross-event settings

1. **Tag sequencing:** none required. All 11 tags fire independently.
2. **Tag priority:** default (0).
3. **Tag firing options:** *Once per event* for all 11.
4. **Blocking triggers:** none by default. If a page-specific opt-out is
   needed, add a blocking "Consent Denied" trigger referencing the consent
   state.

---

## 6. GA4 custom dimensions to register (admin UI)

Required for parity with Adobe Analytics eVars
(see [06-Parity-Matrix.md](./06-Parity-Matrix.md)):

| GA4 dimension | Source DLV | Scope |
|---|---|---|
| `form_name` | `{{DLV - form.name}}` | Event |
| `form_category` | `{{DLV - form.category}}` | Event |
| `application_status` | `{{DLV - form.applicationStatus}}` | Event |
| `field_abandonment` | `{{DLV - form.fieldAbandonment}}` | Event |
| `validation_error` | `{{DLV - form.validationError}}` | Event |
| `internal_campaign_category` | `{{DLV - internalCampaign.category}}` | Event |
| `internal_campaign_title` | `{{DLV - internalCampaign.title}}` | Event |
| `internal_campaign_cta_text` | `{{DLV - internalCampaign.ctatext}}` | Event |
| `internal_campaign_slot` | `{{DLV - internalCampaign.slot}}` | Event |
| `search_keyword` | `{{DLV - search.withResult}}`, `{{DLV - search.withoutResult}}`, `{{DLV - search.resultClick}}` | Event |

> Register these in the GA4 Admin → Custom definitions panel after the first
> deploy but BEFORE you cut traffic over. Without them, the dimensions will
> appear as `(not set)` in Looker Studio reports.

---

## 7. Link-beacon (transport) handling in GTM

GA4 event tags by default emit as **engagement events** that are counted as
page views only if `send_page_view` is on. For `formAbandonment`,
`internalcampaignClick`, and `searchresultClick` we do **not** want a page
view increment, so:

1. Keep the GA4 config tag with `send_page_view: true`.
2. Do **not** override `send_page_view` on the event tags themselves.
3. Trust GA4's natural behavior: these events will be counted as engagement
   events but will not spawn a separate `page_view` event.

If a higher-fidelity match to Adobe's `pe=lnk_o` is required, pair each link
event tag with a **`Google Analytics: GA4 Event` tag** with the trigger
configured as **Link Click** with `wait_for_tags: true` and a 200ms timeout
— see [08-QA-and-Validation-Playbook.md §4](./08-QA-and-Validation-Playbook.md).

---

## 8. Tag manager publishing checklist

Before clicking **Submit** in the GTM UI:

- [ ] All 11 GA4 Event tags created.
- [ ] All 15 DLVs created.
- [ ] All 11 triggers created.
- [ ] GA4 custom dimensions registered in GA4 Admin.
- [ ] GA4 config tag installed with `send_page_view: true`.
- [ ] Container version named `YYYY-MM-DD-tracking-v1.0.0`.
- [ ] Workspace changes documented in `08-QA-and-Validation-Playbook.md`.

Publishing is allowed only after Preview validation passes — see the QA
playbook.
