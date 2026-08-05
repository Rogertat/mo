# Tracking Specification — GTM & Adobe Analytics

**Version:** 1.0.0
**Date:** 2026-07-02
**Status:** Authoritative cross-platform tracking contract.
**Audience:** Implementation engineers, analytics leads, QA, Auto Heal operators.

---

## Purpose

This directory is the **single, canonical specification** for the 11-interaction
tracking taxonomy used by both the `Citibank` (Adobe Analytics) and `Embedur`
(Google Tag Manager / GA4) projects. Every interaction documented here is
specified once, with the GTM binding and the Adobe Analytics binding produced
from the same payload definition.

It replaces the duplicated logic that previously lived in:

- `Citibank_Project_2026_03_20_14_14_Datalayer.md` (Adobe payload)
- `Citibank_Project_2026_03_20_14_14_Adobe_Analytics_Tech_Spec.md` (Adobe eVar map)
- `Embedur_Project_2026_03_20_14_06_Datalayer.md` (GTM payload)
- `Embedur_Project_2026_03_20_14_06_Google_Analytics_Tech_Spec.md` (GA4 event map)

Those four files are now **legacy reference material**. New work in code,
tests, and audits must consult this suite instead.

---

## Document map

Read in this order for onboarding:

| # | Document | Purpose |
|---|----------|---------|
| 1 | [01-README.md](./01-README.md) | This file — index & navigation. |
| 2 | [02-Universal-Payload-Catalog.md](./02-Universal-Payload-Catalog.md) | Single source of truth for every data-layer payload, with type definitions and constraints. |
| 3 | [03-Per-Interaction-Reference.md](./03-Per-Interaction-Reference.md) | All 11 events: trigger, payload, transport, required fields, comparator rules. |
| 4 | [04-GTM-Implementation-Guide.md](./04-GTM-Implementation-Guide.md) | GTM variable map, triggers, tags, GA4 custom dimensions, link-beacon handling. |
| 5 | [05-Adobe-Analytics-Implementation-Guide.md](./05-Adobe-Analytics-Implementation-Guide.md) | AppMeasurement eVar/event map, link-beacon handling, Launch rule skeleton. |
| 6 | [06-Parity-Matrix.md](./06-Parity-Matrix.md) | Cross-platform reconciliation table; eVar↔dimension; event↔event. |
| 7 | [07-Implementation-Cookbook.md](./07-Implementation-Cookbook.md) | Developer-facing snippets for every event in both `dataLayer` and `adobeDataLayer`. |
| 8 | [08-QA-and-Validation-Playbook.md](./08-QA-and-Validation-Playbook.md) | Test cases, debug recipes, sampling, observability, rollback. |

---

## Interaction taxonomy at a glance

| # | Interaction filter key | Family | Event key (`dataLayer`) | Adobe `s.events` |
|---|---|---|---|---|
| 1 | `form_load` | Form | `formLoad` | `event40` |
| 2 | `form_start` | Form | `formStart` | `event41,event8` |
| 3 | `form_complete` | Form | `formComplete` | `event42` |
| 4 | `form_steps_complete` | Form | `formStepsComplete` | `event43` |
| 5 | `form_abandonment` | Form | `formAbandonment` | `event44` |
| 6 | `form_completion_time` | Form | `formCompletionTime` | `event45` |
| 7 | `form_validation_error` | Form | `formValidationError` | `event46` |
| 8 | `internal_campaign_click` | Campaign | `internalcampaignClick` | `event20` |
| 9 | `search_with_result` | Search | `searcheswithResult` | `event21` |
| 10 | `search_without_result` | Search | `searcheswithoutResult` | `event22` |
| 11 | `search_result_click` | Search | `searchresultClick` | `event23` |

---

## Cross-platform conventions

| Concern | GTM | Adobe Analytics |
|---|---|---|
| Wrapper array | `window.dataLayer` | `window.adobeDataLayer` |
| Event key | `event` (string) | `event` (string) |
| Casing | `camelCase` event names | identical |
| Payload shape | nested objects under semantic keys | identical |
| Value type | string for every placeholder | identical |
| Transport | GA4 event via `event_name` | `s.tl()` link beacon (`pe=lnk_o`) for click/abandonment; `s.t()` page-view beacon otherwise |

> **Only the wrapper array name differs.** Everything below the wrapper is
> byte-identical between the two platforms by design.

---

## Companion documents

| Document | Relationship |
|---|---|
| `../11-Universal-Contract-Logic.md` | Canonical data model (`TrackingContract` dataclass) and code paths. |
| `../12-Per-Interaction-Reference.md` | Engineering-level per-subtype resolution rules. |
| `../03-Tracking-Blueprint-Registry.md` | Where `interaction_filter_key` rows are registered. |
| `../04-Tracking-Contract-Generator.md` | How blueprints are resolved into contracts. |
| `../05-Prescriptive-Audit-Comparator.md` | How the comparator enforces this spec. |

---

## Acceptance gate

A deployment of this spec is considered compliant when:

- All 11 `interaction_filter_key` rows exist in the blueprint registry for both
  `gtm` and `adobe_launch` platforms.
- Every page hosting a form fires all 7 form events end-to-end in GTM Preview
  *and* Adobe Debugger.
- The comparator reports zero `missing_field` gaps.
- `eVar 40–43`, `eVar 46`, `eVar 50`, `eVar 20–23` are populated verbatim from
  the DLV payloads.
- GA4 custom dimensions listed in `04-GTM-Implementation-Guide.md` § 6 are
  registered and report the same values.
- Link-beacon transport rules are honoured so page-view and bounce KPIs remain
  uncorrupted.

---

## Versioning

| Version | Date | Notes |
|---|---|---|
| 1.0.0 | 2026-07-02 | Initial consolidated spec derived from the four legacy files. |

All changes must bump the major version and update the parity matrix.
