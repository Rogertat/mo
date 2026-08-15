# Per-Interaction Reference

**Version:** 1.0.0
**Date:** 2026-07-02
**Purpose:** Full per-interaction specification for each of the 11 events.
Each section provides: trigger, payload, transport, frequency rules, comparator
expectations, and platform-specific binding summary.

> For full JSON examples see [02-Universal-Payload-Catalog.md](./02-Universal-Payload-Catalog.md).
> For platform-specific build steps see [04-GTM-Implementation-Guide.md](./04-GTM-Implementation-Guide.md)
> and [05-Adobe-Analytics-Implementation-Guide.md](./05-Adobe-Analytics-Implementation-Guide.md).

---

## Form family — overview

The seven form events observe the lifecycle of a single form submission. The
lifecycle model is:

```text
  ┌──────────┐  first focus/input   ┌──────────┐  step transition(s)  ┌──────────────────┐
  │ formLoad │ ──────────────────▶ │ formStart│ ───────────────────▶ │ formStepsComplete │
  └──────────┘                      └────┬─────┘                      └────────┬─────────┘
        │                                 │                                    │
        │ unload/dirty                    │ blur+invalid                       │ submit=success
        ▼                                 ▼                                    ▼
  ┌──────────────────┐           ┌─────────────────────┐  submit=success   ┌───────────────┐
  │ formAbandonment  │           │ formValidationError │ ────────────────▶ │ formComplete  │
  └──────────────────┘           └─────────────────────┘                  └──────┬────────┘
                                                                                 │
                                                                                 ▼
                                                                       ┌──────────────────────┐
                                                                       │ formCompletionTime   │
                                                                       └──────────────────────┘
```

Form events share the same payload (`02-Universal-Payload-Catalog.md` § 3),
so each entry below only enumerates the trigger, frequency and transport
rules; the payload shape itself does not differ.

### Common fields carried by every form event

| Field | eVar (Adobe) | GA4 dim/param | Notes |
|---|---|---|---|
| `form.name` | `eVar40` | custom dimension `form_name` | Stable lowercase snake_case identifier. |
| `form.category` | `eVar41` | custom dimension `form_category` | Top-level grouping. |
| `form.applicationStatus` | `eVar42` | custom dimension `application_status` | Lifecycle state. |
| `form.fieldAbandonment` | `eVar43` | custom dimension `field_abandonment` | Last touched field; empty when not applicable. |
| `form.validationError` | `eVar46` | event param `validation_error` | Error name + field. |

---

## 1. Form Load

| Field | Value |
|---|---|
| `interaction_filter_key` | `form_load` |
| Event key | `formLoad` |
| Adobe event | `event40` |
| GA4 event | `form_load` |
| Trigger | `gtm.dom` (or `DOMContentLoaded`) AND a form container is present in the DOM at that moment. |
| Frequency guard | Once per page view per form. Set `form.alreadyLoaded=true` after first fire. |
| Transport | page-view beacon (`s.t()`). |
| Required fields | `form.name`, `form.category`, `form.applicationStatus`, `form.fieldAbandonment`, `form.validationError` |

**Push example**

```js
window.dataLayer.push({
  event: "formLoad",
  form: { name: "credit_card_application", category: "card",
          applicationStatus: "draft", fieldAbandonment: "",
          validationError: "" }
});
```

**Comparator expectations**

- 1 fire per form per page view (no duplicates).
- `form.name` and `form.category` MUST be non-empty strings.
- All five required fields present (no `missing_field` gaps).
- ⚠️ Ad-blocker note: GTM may not fire `gtm.dom` if blocked. Implement a
  noscript fallback in [07-Implementation-Cookbook.md](./07-Implementation-Cookbook.md).

---

## 2. Form Start

| Field | Value |
|---|---|
| `interaction_filter_key` | `form_start` |
| Event key | `formStart` |
| Adobe event | `event41,event8` (counter `event8` MUST be present) |
| GA4 event | `form_start` |
| Trigger | First `focus` or `input` event inside any field of the form. |
| Frequency guard | Once per session per form (reset on full page reload). |
| Transport | page-view beacon. |
| Required fields | Same five as Form Load. |

**Push example**

```js
window.dataLayer.push({
  event: "formStart",
  form: { name: "credit_card_application", category: "card",
          applicationStatus: "draft", fieldAbandonment: "",
          validationError: "" }
});
```

**Comparator expectations**

- ≥ 0 fires per page view (zero is valid if user never engages).
- Adobe deployments: must observe BOTH `event41` AND `event8`.
- A `formStart` without a preceding `formLoad` is acceptable in SPA flows
  where the form mounts lazily; otherwise it is a `late_start` gap.

---

## 3. Form Complete

| Field | Value |
|---|---|
| `interaction_filter_key` | `form_complete` |
| Event key | `formComplete` |
| Adobe event | `event42` |
| GA4 event | `form_complete` |
| Trigger | `submit` handler returns `success === true`. |
| Frequency guard | Once per submission attempt. |
| Transport | page-view beacon. |
| Required fields | Same five as Form Load. |

**Push example**

```js
window.dataLayer.push({
  event: "formComplete",
  form: { name: "credit_card_application", category: "card",
          applicationStatus: "submitted", fieldAbandonment: "",
          validationError: "" }
});
```

**Comparator expectations**

- Must be preceded by `formStart` (optional rule — flag `orphan_complete`).
- `form.applicationStatus` SHOULD equal `"submitted"` (configurable).

---

## 4. Form Steps Complete

| Field | Value |
|---|---|
| `interaction_filter_key` | `form_steps_complete` |
| Event key | `formStepsComplete` |
| Adobe event | `event43` |
| GA4 event | `form_steps_complete` |
| Trigger | Multi-step form's "Next" handler successfully transitions to a new step. |
| Frequency guard | Once per step transition. |
| Transport | page-view beacon. |
| Required fields | Same five as Form Load + optional `form.stepNumber`, `form.stepName`. |

**Push example**

```js
window.dataLayer.push({
  event: "formStepsComplete",
  form: { name: "credit_card_application", category: "card",
          applicationStatus: "draft", fieldAbandonment: "",
          validationError: "", stepNumber: 2, stepName: "Address" }
});
```

**Comparator expectations**

- Field-by-field funnel: count and order of `formStepsComplete` per `form.name`
  SHOULD match the configured step count. Detected via the `form_step_count`
  configured in the blueprint.

---

## 5. Form Abandonment

| Field | Value |
|---|---|
| `interaction_filter_key` | `form_abandonment` |
| Event key | `formAbandonment` |
| Adobe event | `event44` |
| GA4 event | `form_abandonment` |
| Trigger | One of:<br/>a. `visibilitychange` → document `hidden` while form is dirty.<br/>b. `beforeunload` while form is dirty.<br/>c. Inactivity ≥ N minutes (N from blueprint). |
| Frequency guard | Once per form per abandonment signal (the three signals may collide — de-dupe within 5s). |
| Transport | **link beacon** (`pe=lnk_o`) for `beforeunload`; page-view beacon otherwise. |
| Required fields | Same five as Form Load; `form.fieldAbandonment` MUST be non-empty. |

**Push example (beforeunload)**

```js
window.dataLayer.push({
  event: "formAbandonment",
  form: { name: "credit_card_application", category: "card",
          applicationStatus: "draft", fieldAbandonment: "phone_number",
          validationError: "" }
});
```

**Comparator expectations**

- Transport MUST be `link` — a page-view beacon here pollutes bounce metrics.
- `form.fieldAbandonment` MUST equal the field name string.
- A `formComplete` after `formAbandonment` within 30s is acceptable (user came
  back); later one is suspicious.

---

## 6. Form Completion Time

| Field | Value |
|---|---|
| `interaction_filter_key` | `form_completion_time` |
| Event key | `formCompletionTime` |
| Adobe event | `event45` |
| GA4 event | `form_completion_time` |
| Trigger | Fired immediately after `formComplete`; `form.completionTimeMs` computed from `formStart`. |
| Frequency guard | Once per successful submission. |
| Transport | page-view beacon. |
| Required fields | Same five as Form Load + `form.completionTimeMs`. |

**Push example**

```js
window.dataLayer.push({
  event: "formCompletionTime",
  form: { name: "credit_card_application", category: "card",
          applicationStatus: "submitted", fieldAbandonment: "",
          validationError: "", completionTimeMs: 42310 }
});
```

**Comparator expectations**

- `form.completionTimeMs` MUST be > 0 and < 7,200,000 (2h cap).
- Must follow `formComplete`.

---

## 7. Form Validation Error

| Field | Value |
|---|---|
| `interaction_filter_key` | `form_validation_error` |
| Event key | `formValidationError` |
| Adobe event | `event46` |
| GA4 event | `form_validation_error` |
| Trigger | Inline validator returns error on `blur`/`focusout` of the offending field. |
| Frequency guard | Once per field per session (de-dupe per field within 10s). |
| Transport | page-view beacon. |
| Required fields | Same five as Form Load; `form.validationError` MUST be non-empty. |

**Push example**

```js
window.dataLayer.push({
  event: "formValidationError",
  form: { name: "credit_card_application", category: "card",
          applicationStatus: "draft", fieldAbandonment: "email",
          validationError: "Invalid Email with email" }
});
```

**Comparator expectations**

- `form.validationError` MUST contain BOTH the error name and the field name.
- Multiple errors in close succession are aggregated by `form.fieldAbandonment`
  overriding with the most recent field.

---

## Campaign family

### 8. Internal Campaign Click

| Field | Value |
|---|---|
| `interaction_filter_key` | `internal_campaign_click` |
| Event key | `internalcampaignClick` |
| Adobe event | `event20` |
| GA4 event | `internal_campaign_click` |
| Trigger | Click on any element whose `[data-campaign-slot]` attribute is present. |
| Frequency guard | Once per click. |
| Transport | **link beacon** (`pe=lnk_o`). |
| Required fields | `internalCampaign.category`, `internalCampaign.title`, `internalCampaign.ctatext`, `internalCampaign.slot`. |

**Push example**

```js
window.dataLayer.push({
  event: "internalcampaignClick",
  internalCampaign: { category: "promo", title: "0% APR Balance Transfer",
                       ctatext: "Apply Now", slot: "hero" }
});
```

**Comparator expectations**

- All four `internalCampaign.*` fields non-empty.
- Transport = `link`.
- Multi-card clicks within 100ms SHOULD not be deduped — they are real and
  different.

---

## Search family

### 9. Searches with Result

| Field | Value |
|---|---|
| `interaction_filter_key` | `search_with_result` |
| Event key | `searcheswithResult` |
| Adobe event | `event21` |
| GA4 event | `search_with_result` |
| Trigger | Search API returns ≥ 1 hit and the results page renders. |
| Frequency guard | Once per query that yields ≥ 1 hit. |
| Transport | page-view beacon. |
| Required fields | `searches.withResult`. |

**Push example**

```js
window.dataLayer.push({ event: "searcheswithResult", searches: { withResult: "balance transfer" } });
```

### 10. Searches without Result

| Field | Value |
|---|---|
| `interaction_filter_key` | `search_without_result` |
| Event key | `searcheswithoutResult` |
| Adobe event | `event22` |
| GA4 event | `search_without_result` |
| Trigger | Search API returns 0 hits and the empty-state UI renders. |
| Frequency guard | Once per empty query. |
| Transport | page-view beacon. |
| Required fields | `searches.withoutResult`. |

**Push example**

```js
window.dataLayer.push({ event: "searcheswithoutResult", searches: { withoutResult: "asdfgh qwerty" } });
```

### 11. Search Result Click

| Field | Value |
|---|---|
| `interaction_filter_key` | `search_result_click` |
| Event key | `searchresultClick` |
| Adobe event | `event23` |
| GA4 event | `search_result_click` |
| Trigger | Click on any item inside `[data-search-results]`. |
| Frequency guard | Once per click. |
| Transport | **link beacon**. |
| Required fields | `search.resultClick`. |

**Push example**

```js
window.dataLayer.push({ event: "searchresultClick", search: { resultClick: "rewards card" } });
```

---

## Cross-event comparator rules

1. **Frequency cap.** Any event observed more than its frequency guard allows
   is flagged `over_fire`.
2. **Transport enforcement.** `formAbandonment`, `internalcampaignClick`, and
   `searchresultClick` MUST fire on a link beacon. Page-view beacons for
   these produce `wrong_transport` gaps.
3. **Late event.** An event whose `interaction_filter_key` is not in the
   blueprint registry produces `unknown_event`.
4. **Missing field.** Any absent required field in the payload produces a
   `missing_field` per-field entry, not a generic `Mistracked`.
5. **Order rules.** `formComplete` should follow `formStart`; `formCompletionTime`
   should follow `formComplete`. Out-of-order fires are `out_of_sequence` gaps.

See [08-QA-and-Validation-Playbook.md](./08-QA-and-Validation-Playbook.md) for
how these rules are exercised in QA.
