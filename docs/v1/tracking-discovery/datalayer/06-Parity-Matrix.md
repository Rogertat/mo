# Parity Matrix & Cross-Platform Reconciliation

**Version:** 1.0.0
**Date:** 2026-07-02
**Purpose:** Single reconciliation table that maps every interaction in the
shared taxonomy to its GTM binding, Adobe AppMeasurement binding, and AEP Web
SDK binding. Use this as the contract-of-record when integrating a new project.

---

## 1. Master parity matrix

| # | `interaction_filter_key` | Platform | Event key (`dataLayer` / `adobeDataLayer`) | GA4 event name | Adobe `s.events` | AEP `eventType` | Beacon transport |
|---|---|---|---|---|---|---|---|
| 1 | `form_load` | GTM | `formLoad` | `form_load` | — | — | page-view |
| 1 | `form_load` | Adobe | `formLoad` | — | `event40` | `form.load` | page-view |
| 2 | `form_start` | GTM | `formStart` | `form_start` | — | — | page-view |
| 2 | `form_start` | Adobe | `formStart` | — | `event41,event8` | `form.start` | page-view |
| 3 | `form_complete` | GTM | `formComplete` | `form_complete` | — | — | page-view |
| 3 | `form_complete` | Adobe | `formComplete` | — | `event42` | `form.complete` | page-view |
| 4 | `form_steps_complete` | GTM | `formStepsComplete` | `form_steps_complete` | — | — | page-view |
| 4 | `form_steps_complete` | Adobe | `formStepsComplete` | — | `event43` | `form.stepsComplete` | page-view |
| 5 | `form_abandonment` | GTM | `formAbandonment` | `form_abandonment` | — | — | link |
| 5 | `form_abandonment` | Adobe | `formAbandonment` | — | `event44` | `form.abandonment` | link (`pe=lnk_o`) |
| 6 | `form_completion_time` | GTM | `formCompletionTime` | `form_completion_time` | — | — | page-view |
| 6 | `form_completion_time` | Adobe | `formCompletionTime` | — | `event45` | `form.completionTime` | page-view |
| 7 | `form_validation_error` | GTM | `formValidationError` | `form_validation_error` | — | — | page-view |
| 7 | `form_validation_error` | Adobe | `formValidationError` | — | `event46` | `form.validationError` | page-view |
| 8 | `internal_campaign_click` | GTM | `internalcampaignClick` | `internal_campaign_click` | — | — | link |
| 8 | `internal_campaign_click` | Adobe | `internalcampaignClick` | — | `event20` | `internalCampaign.click` | link (`pe=lnk_o`) |
| 9 | `search_with_result` | GTM | `searcheswithResult` | `search_with_result` | — | — | page-view |
| 9 | `search_with_result` | Adobe | `searcheswithResult` | — | `event21` | `search.withResult` | page-view |
| 10 | `search_without_result` | GTM | `searcheswithoutResult` | `search_without_result` | — | — | page-view |
| 10 | `search_without_result` | Adobe | `searcheswithoutResult` | — | `event22` | `search.withoutResult` | page-view |
| 11 | `search_result_click` | GTM | `searchresultClick` | `search_result_click` | — | — | link |
| 11 | `search_result_click` | Adobe | `searchresultClick` | — | `event23` | `search.resultClick` | link (`pe=lnk_o`) |

---

## 2. Property-level parity matrix

| Universal payload key | GA4 event param / dimension | Adobe `s.eVar` (eVar#) | AEP XDM path |
|---|---|---|---|
| `form.name` | `form_name` | `eVar40` | `experienceEvent.custom.form.name` |
| `form.category` | `form_category` | `eVar41` | `experienceEvent.custom.form.category` |
| `form.applicationStatus` | `application_status` | `eVar42` | `experienceEvent.custom.form.applicationStatus` |
| `form.fieldAbandonment` | `field_abandonment` | `eVar43` | `experienceEvent.custom.form.fieldAbandonment` |
| `form.validationError` | `validation_error` | `eVar46` | `experienceEvent.custom.form.validationError` |
| `form.completionTimeMs` | `completion_time_ms` | (eVar44 or unused) | `experienceEvent.custom.form.completionTimeMs` |
| `internalCampaign.category` | `internal_campaign_category` | `eVar20` | `experienceEvent.custom.internalCampaign.category` |
| `internalCampaign.title` | `internal_campaign_title` | `eVar21` | `experienceEvent.custom.internalCampaign.title` |
| `internalCampaign.ctatext` | `internal_campaign_cta_text` | `eVar22` | `experienceEvent.custom.internalCampaign.ctatext` |
| `internalCampaign.slot` | `internal_campaign_slot` | `eVar23` | `experienceEvent.custom.internalCampaign.slot` |
| `searches.withResult` | `search_keyword` | `eVar50` | `experienceEvent.custom.searches.withResult` |
| `searches.withoutResult` | `search_keyword` | `eVar50` | `experienceEvent.custom.searches.withoutResult` |
| `search.resultClick` | `search_keyword` | `eVar50` | `experienceEvent.custom.search.resultClick` |

> Three different namespaces (`searches.*` and `search.*`) all map to the same
> `eVar50` slot on the Adobe side and the same `search_keyword` dimension on
> the GA4 side. That is intentional and preserves the legacy spec fidelity.

---

## 3. Required-field parity by interaction

| Interaction | Required payload fields |
|---|---|
| All 7 form events | `form.name`, `form.category`, `form.applicationStatus`, `form.fieldAbandonment`, `form.validationError` (+`form.completionTimeMs` for completion-time) |
| Internal campaign click | `internalCampaign.category`, `internalCampaign.title`, `internalCampaign.ctatext`, `internalCampaign.slot` |
| Search with/without result | `searches.withResult` / `searches.withoutResult` respectively |
| Search result click | `search.resultClick` |

If a required field is absent on **either** platform, the comparator logs a
`missing_field` gap **per platform**. A unified audit will list the gap
twice (once per platform) for the same logical interaction.

---

## 4. Transport parity — the link-beacon rule

Three interactions MUST use a link beacon on Adobe (`s.tl(..., "o")`):
`form_abandonment`, `internal_campaign_click`, `search_result_click`. On GA4
the same three interactions MUST NOT increment `page_view`; that is achieved
implicitly by GA4's event semantics (engagement event ≠ page view event).

| Interaction | Adobe link beacon | GA4 page_view increment? |
|---|---|---|
| `formAbandonment` | yes | no |
| `internalcampaignClick` | yes | no |
| `searchresultClick` | yes | no |
| All other 8 events | no | yes (page-view beacon) |

---

## 5. Event-name casing rules

| Layer | Convention |
|---|---|
| `dataLayer` / `adobeDataLayer` `event` key | `camelCase` (`formLoad`, `searcheswithResult`) |
| GA4 event name | `snake_case` (`form_load`, `search_with_result`) |
| Adobe `s.events` | numeric (`event40`–`event46`, `event20`–`event23`) |
| AEP `eventType` | `camelCase.dotted` (`form.load`, `search.withResult`) |

> The blueprint registry's `interaction_filter_key` is always
> `snake_case` (`form_load`).

---

## 6. Cross-platform reconciliation procedure

When introducing a new project that uses this taxonomy, follow these steps:

1. Register `interaction_filter_key` rows for both `gtm` and `adobe_launch`
   in `../03-Tracking-Blueprint-Registry.md`.
2. Run the contract generator at `backend/services/tracking_contract_generator.py`
   once per platform; verify the resolved payloads match § 1.
3. Export the per-platform contracts via
   `GET /api/tracking/contracts/preview` (`backend/routers/adobe_aep_routes.py`).
4. Run the audit comparator against the live site; expect zero `missing_field`,
   zero `wrong_transport`, zero `unknown_event` gaps before sign-off.
5. Schedule the deploy window such that GTM publish and Launch publish happen
   within one minute of each other — otherwise a single page view mid-deploy
   will produce a one-platform-only fire.
6. After 48 hours, run the **cross-platform reconciliation report** that
   JOINs GA4 events against Adobe events on `(event name, form.name)` and
   verify the counts differ by ≤ 1% (HTTP loss tolerance).

---

## 7. Known parity divergences (deprecated, retained for audit history)

The following divergences between the legacy `Citibank` and `Embedur` source
files have been resolved in v1.0.0:

| Divergence | Resolution |
|---|---|
| Adobe spec lacked a `form.id` discriminator for multi-form pages. | Added as optional in § 3.1 of the payload catalog. |
| Adobe spec carried `Application Status` (`eVar42`) but GTM did not. | GA4 custom dimension `application_status` registered in § 6 of GTM guide. |
| Adobe spec used `event40`–`event46`; GTM used `Form Load` etc. for event name. | Both now specified; GA4 event name is `snake_case`. |
| Search namespace: `searches.*` vs `search.*`. | Both retained, captured in § 5. |
| Adobe added `event8` to `formStart`; GTM did not. | Adobe contract now hard-binds `event41,event8`. |

---

## 8. Sample parity assertions (production-ready contract tests)

These assertions are executed by the comparator when `run_parity_audit: true`
is set in the audit config (`backend/routers/adobe_aep_routes.py`):

```python
# pseudocode — actual lives in backend/services/tracking_contract_comparator.py
assert_contract(form_load, gtm_payload)
assert_contract(form_load, adobe_payload)
assert_parity(
    gtm_payload["form"]["name"],
    adobe_payload["form"]["name"],
)
assert_transport(form_abandonment, expected="link", actual_beacons)
```

Equality is asserted field-by-field; tolerance is 0 (exact match).

