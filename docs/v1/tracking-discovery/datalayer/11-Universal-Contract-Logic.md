# Universal Tracking Contract Logic

**Version:** 1.0.0
**Date:** 2026-07-01
**Audience:** Implementation engineers, analytics leads, Auto Heal operators
**Scope:** The "Universal Contract" that prescribes what a correct tag firing
must look like for every interaction subtype, on every supported platform
(Adobe Launch + AppMeasurement, Google Tag Manager, Adobe Experience Platform
Web SDK).

---

## Table of contents

1. [Purpose and high-level overview](#1-purpose-and-high-level-overview)
2. [Design principles](#2-design-principles)
3. [Data model — `TrackingContract`](#3-data-model--trackingcontract)
4. [Trigger specification — what initiates execution](#4-trigger-specification--what-initiates-execution)
5. [Operational workflow](#5-operational-workflow)
6. [Per-platform specification](#6-per-platform-specification)
   - 6.1 [Adobe Launch (AppMeasurement)](#61-adobe-launch-appmeasurement)
   - 6.2 [Google Tag Manager](#62-google-tag-manager)
   - 6.3 [Adobe Experience Platform Web SDK](#63-adobe-experience-platform-web-sdk)
7. [Per-subtype reference matrix](#7-per-subtype-reference-matrix)
8. [Generation algorithm](#8-generation-algorithm)
9. [Comparator and gap resolution](#9-comparator-and-gap-resolution)
10. [Goal generation](#10-goal-generation)
11. [Validation, error handling and edge cases](#11-validation-error-handling-and-edge-cases)
12. [Integration points and consumption map](#12-integration-points-and-consumption-map)
13. [Extending the contract to a new subtype](#13-extending-the-contract-to-a-new-subtype)
14. [Glossary](#14-glossary)

---

## 1. Purpose and high-level overview

The **Universal Tracking Contract** is the single, machine-readable prescription
of what a *correct* tag firing looks like for any given user interaction on
any supported tag manager. It answers four questions per element on a page:

1. **What event name** should be pushed to the data layer?
2. **What payload shape** should the data-layer entry have?
3. **What trigger condition** in the tag manager should fire it?
4. **What beacon type / transport** should the platform emit?

It is *universal* in two senses:

- **Universal across platforms** — the same `interaction_filter_key` resolves
  to the correct contract on Adobe Launch, GTM and AEP Web SDK, with platform-
  specific translations handled in one place.
- **Universal across the product** — the same contract object drives the audit
  comparator, the technical-fix UI, the Auto Heal deploy, and the Define Goals
  generator. There is exactly one source of truth.

It replaces the older pattern where each tool (frontend fallback,
industry KPI matcher, autotag builder) carried its own copy of the tracking
semantics. Today those copies are still present (migration is incremental) but
all new writes route through this contract.

**Source files**

| Layer | File |
|---|---|
| Blueprint registry (DB rows) | `backend/services/tracking_blueprint_defaults.py` |
| Blueprint loader / cache | `backend/services/tracking_blueprint_service.py` |
| Blueprint models | `backend/services/tracking_blueprint_models.py` |
| Contract generator | `backend/services/tracking_contract_generator.py` |
| Contract comparator | `backend/services/tracking_contract_comparator.py` |
| Goal generator | `backend/services/goal_generator.py` |
| Heal gap resolver | `backend/services/heal_gap_resolver.py` |
| Frontend mirror | `frontend/lib/tracking-contract.ts` |
| Frontend UI helpers | `frontend/lib/audit-interaction-utils.ts` |
| API surface | `backend/routers/adobe_aep_routes.py` (`/api/tracking/contracts/preview`, `/api/tracking/blueprints`) |

---

## 2. Design principles

| # | Principle | Rationale |
|---|---|---|
| 1 | **One contract per element.** | A phone-link CTA in the header must produce a different `category` literal than the same `interaction_filter_key` in the footer. The contract is the resolved, *element-specific* prescription — not the template. |
| 2 | **Blueprint is declarative, contract is resolved.** | The blueprint defines *what* the tracking should look like and *where* to pull each field from (`element.text`, `literal:Phone Click`, …). The generator resolves those bindings against the discovered element to produce the contract. |
| 3 | **Platform is a first-class axis.** | Every blueprint is keyed by `(interaction_filter_key, platform)`. The contract generator and comparator branch on `platform` so the same audit flow works against Launch, GTM or AEP sites. |
| 4 | **Schema is the integration surface.** | The contract object is JSON-serialisable and consumed by four independent subsystems (audit, UI, Auto Heal, Define Goals). Adding a field is a non-breaking change as long as older readers ignore unknown keys. |
| 5 | **Beacon type matters.** | A `link` beacon (`s.tl`, `pe=lnk_o`) inflates page-exit metrics; an `other` beacon (`pe=o`) does not. Scroll and infinite-scroll rules must emit `other` so they don't poison bounce/exit KPIs. The contract carries this explicitly. |
| 6 | **Trigger type and event name are tied.** | A `scrollDepth` event with a `click` trigger is a bug. The contract binds them so deploy cannot silently mis-wire them. |
| 7 | **Required fields are enforced.** | `required_field_paths` is what the comparator checks against observed beacons. If a field is missing the comparator flags it as a `missing_field` gap, not as a generic `Mistracked`. |

---

## 3. Data model — `TrackingContract`

Defined in `backend/services/tracking_contract_generator.py:13`.

```python
@dataclass
class TrackingContract:
    interaction_filter_key: str               # e.g. "click_phone"
    platform: str                             # "adobe_launch" | "gtm" | "aep_websdk"
    expected_datalayer_push: Dict[str, Any]   # resolved JSON payload
    datalayer_event_name: str                 # e.g. "internalcampaignClick"
    datalayer_root: str                       # e.g. "internalCampaign" | "" (flat)
    event_trigger_type: str                   # "click" | "submit" | "focus" | "scroll" | "pageload" | "mouseover"
    beacon_type: Optional[str]                # "link" | "page" | None
    dimension_mappings: List[Dict[str, Any]]  # name + data_layer_path
    required_field_paths: List[str]           # fully-qualified paths used by comparator
    scenario_id: Optional[str]                # audit scenario this contract satisfies
    coarse_interaction: Optional[str]         # "Click" | "Form" | "Page Load" | "Scroll" | ...
    issue_types: List[str]
    discovery_id: Optional[str]               # links back to DiscoveredInteraction
```

`to_api_dict()` (`tracking_contract_generator.py:28`) produces the wire format
used by the preview API and stored in scenario rows' `expected_contract`.

### Field semantics

| Field | Used by | Notes |
|---|---|---|
| `expected_datalayer_push` | Comparator, technical-fix UI, Auto Heal deploy | Exact JSON the site must push. |
| `datalayer_event_name` | Goal generator, comparator | The discriminator the comparator matches on the network tab. |
| `datalayer_root` | Snippet builder, comparator | If non-empty, payload is nested under this key (`internalCampaign.*`); otherwise flat. |
| `event_trigger_type` | Launch rule builder, GTM trigger builder, AEP decisioning | Drives which Launch event / GTM trigger / AEP event type to wire. |
| `beacon_type` | Launch rule builder | `link` → `s.tl` with `pe=lnk_o`; `page` → `s.t`; `None` for GTM/AEP. |
| `dimension_mappings` | Goal generator, autotag builder | Each entry is `{name, data_layer_path}` — used to create eVars/props or XDM fields. |
| `required_field_paths` | Comparator | Subset of paths the comparator will assert exist on the resolved payload. |
| `scenario_id` | Heal orchestrator | Maps the contract to an audit scenario row. |
| `coarse_interaction` | UI grouping | "Click" / "Form" / "Page Load" / "Scroll" / "Hover" / "Search". |

---

## 4. Trigger specification — what initiates execution

The contract specifies triggers at two levels:

1. **In-tag-manager trigger** — what the Launch rule / GTM trigger / AEP
   event subscription must listen for.
2. **In-data-layer discriminator** — what value of `event` (or equivalent
   XDM field) the comparator expects on the network panel.

The matrix below is the canonical source (`tracking_blueprint_defaults.py`
combined with `frontend/lib/tracking-contract.ts`):

| `interaction_filter_key` | Trigger condition (Launch) | Trigger condition (GTM) | AEP event type | In-data-layer discriminator |
|---|---|---|---|---|
| `cta` | Click on element matching selector | Click – All Elements / Just Links | `web.webinteraction.linkClicks` | `event=internalcampaignClick` (Launch) / `event=cta_click` (GTM) |
| `text_link` | Click on `<a>` | Click – Just Links | `web.webinteraction.linkClicks` | same as cta |
| `logo_home` | Click on logo / `a[href="/"]` | Click | `web.webinteraction.linkClicks` | same as cta |
| `hero_banner` | Click on hero CTA | Click | `web.webinteraction.linkClicks` | same as cta |
| `click_phone` | Click on `a[href^="tel:"]` | Click – Just Links | `web.webinteraction.linkClicks` | same as cta |
| `click_whatsapp` | Click on `a[href*="wa.me"]` / `api.whatsapp.com` | Click – Just Links | `web.webinteraction.linkClicks` | same as cta |
| `click_to_top` | Click on back-to-top control | Click | `web.webinteraction.linkClicks` | same as cta |
| `popup` | Click on popup trigger | Click | `web.webinteraction.linkClicks` | same as cta |
| `dropdown` | Click on dropdown opener | Click | `web.webinteraction.linkClicks` | same as cta |
| `location` | Click on location card / "Find branch" | Click | `web.webinteraction.linkClicks` | same as cta |
| `form` | Focus first input → `formStart`; submit → `formSubmit` | Form Submission + custom event trigger | `web.webinteraction.formStart` / `formComplete` | `event=formStart` / `event=formSubmit` (Launch), `event=form_start` / `event=form_submit` (GTM) |
| `scroll` | Built-in Scroll Depth trigger (25/50/75/90/100%) | Built-in Scroll Depth trigger | `web.webinteraction.scroll` | `event=scrollDepth` (Launch), `event=scroll` with `percent_scrolled` (GTM) |
| `infinite_scroll` / `horizontal_scroll` / `sticky_scroll` / `parallax_scroll` / `scroll_reveal_animation` | Same as `scroll` | Same as `scroll` | Same as `scroll` | Same as `scroll` |
| `search` | Form submit on site-search input | Form Submission | `siteSearch` (custom XDM object) | `event=search` with `search.keyword` (Launch) / `search_term` (GTM) / `siteSearch.term` (AEP) |
| `hover` | Custom event "mouseover" with delay | Custom trigger (timer + mousemove) | `web.webinteraction.linkClicks` with custom filter | `event=hover` (Launch/GTM) / `web.webinteraction.name=<hover label>` (AEP) |
| `page_load` | Core – Page Bottom (or DOM Ready / Window Loaded) | All Pages | `web.webpagedetails.pageViews` | `event=pageLoad` (Launch), `event=page_view` (GTM), `web.webPageDetails.pageViews.value=1` (AEP) |

### Universal vs site-specific parts of the trigger

| Part | Universal? | Notes |
|---|---|---|
| Event name in the data layer (`scrollDepth`, `formStart`, `pageLoad`, …) | **Yes** | Hard-coded in the blueprint. |
| Trigger type (click / scroll / form submit / page load) | **Yes** | Hard-coded in the blueprint. |
| **Which DOM element** triggers it (CSS selector, element text, placement) | **No** | Derived per site during discovery. |
| Field values pushed into the payload (`pageName`, `pageType`, `category`, `ctatext`, `percent`) | **No** | Site-specific; bound by `field_bindings`. |

This split is what makes the contract *universal in shape* and *per-site in
values*.

---

## 5. Operational workflow

End-to-end, the contract flows through five stages:

```mermaid
flowchart LR
    A[1. Discovery<br/>DOM crawls + interaction collectors] -->
    B[2. Blueprint lookup<br/>get_tracking_blueprint(key, platform)] -->
    C[3. Contract generation<br/>generate_contract_from_blueprint] -->
    D[4a. Audit comparator<br/>compares expected vs observed beacons] -->
    D2[4b. Technical-fix UI<br/>renders expected_datalayer_push snippet] -->
    D3[4c. Auto Heal deploy<br/>builds Launch rule / GTM tag / AEP rule] -->
    D4[4d. Goal generator<br/>emits Define Goals metrics] -->
    E[5. Heal gap resolver<br/>produces instruction set for deploy]
```

### Stage 1 — Discovery

The Interaction Discovery Engine
(`backend/services/interaction_discovery/discovery_engine.py`) walks the DOM
with subtype-specific collectors. For each candidate element it produces a
`DiscoveredInteraction` containing:

- `interaction_filter_key` (e.g. `click_phone`)
- `element` context dict (text, href, placement_id, aria-label, …)

For page-load there is no element — the discovery produces a single synthetic
interaction per audited URL with key `page_load`.

### Stage 2 — Blueprint lookup

```python
blueprint = get_tracking_blueprint(
    interaction_filter_key="click_phone",
    platform="adobe_launch",
    session=session,
)
```

Returns `None` if no row exists for `(key, platform)`. The caller logs
`gap_code = no_blueprint` and the row is surfaced as `WARN` (Mistracked).

### Stage 3 — Contract generation

`generate_contract_from_blueprint(blueprint, element)`
(`tracking_contract_generator.py:113`) runs:

1. `resolve_field_bindings()` evaluates each entry in `blueprint.field_bindings`
   against `element` via `resolve_binding()`.
2. `build_datalayer_push()` produces the nested object:
   ```python
   { "event": "<datalayer_event_name>", "<datalayer_root>": { ...resolved } }
   ```
3. `_required_field_paths()` turns the blueprint's `required_fields` into
   fully-qualified paths (`"internalCampaign.ctatext"`).
4. The dataclass is populated and returned.

The contract is then stored on the scenario row as `expected_contract`
(`interaction_discovery/models.py:19`).

### Stage 4 — Multi-consumer fan-out

The same `TrackingContract.to_api_dict()` is consumed by:

| Consumer | What it does with the contract |
|---|---|
| Comparator | Matches `datalayer_event_name` on observed beacons; asserts every `required_field_paths` is present. |
| Technical-fix UI | Renders `adobeDataLayer.push({...expected_datalayer_push...})` snippet via `contractToSnippet` (frontend `tracking-contract.ts:76`). |
| Auto Heal | Translates it into a Launch rule / GTM tag / AEP event subscription via `services/adobe_launch_rule_components.py` and `routers/adobe_aep_routes.py`. |
| Goal generator | Emits Define Goals metrics + KPI tree via `goal_generator.generate_metric_from_contract`. |
| Heal gap resolver | Builds the instruction set that Auto Heal deploys (which rule to create, which data element, which beacon). |

### Stage 5 — Heal gap resolution

`heal_gap_resolver.py` walks the comparator output and groups missing pieces
into a single deploy plan. Each gap (missing beacon, wrong event name,
missing field) maps to a specific Launch rule / data element / beacon change.

---

## 6. Per-platform specification

### 6.1 Adobe Launch (AppMeasurement)

**Blueprint row shape** (`tracking_blueprint_defaults.py:27`):

```python
{
  "interaction_filter_key": "click_phone",
  "platform": "adobe_launch",
  "coarse_interaction": "Click",
  "datalayer_event_name": "internalcampaignClick",
  "datalayer_root": "internalCampaign",
  "event_trigger_type": "click",
  "beacon_type": "link",
  "required_fields": ["ctatext", "category"],
  "field_bindings": {
    "ctatext": "element.text",
    "category": "literal:Phone Click",
    "title": "element.text",
    "slot": "element.placement_id",
  },
  "dimension_mappings": [
    {"name": "CTA Text", "data_layer_path": "internalCampaign.ctatext"},
    {"name": "Category", "data_layer_path": "internalCampaign.category"},
  ],
  "scenario_id": "click_to_phone_tracking",
  "issue_types": ["Button / CTA"],
}
```

**Resolved snippet** (for `element = {text: "Call Us", href: "tel:+911234567890", placement_id: "header_nav"}`):

```js
adobeDataLayer.push({
  "event": "internalcampaignClick",
  "internalCampaign": {
    "category": "Phone Click",
    "title": "Call Us",
    "ctatext": "Call Us",
    "slot": "header_nav"
  }
});
```

**Launch rule generated by Auto Heal:**

- **Event:** Core – Custom Event `internalcampaignClick` (or click on the element selector).
- **Action 1:** Adobe Analytics – Set Variables
  - `eVar<CTA Text>` ← `_satellite.getVar('ctaText')`
  - `eVar<Category>` ← `_satellite.getVar('internalCampaignCategory')`
- **Action 2:** Adobe Analytics – Send Beacon `s.tl()` with `linkType=lnk_o` (`beacon_type=link`) **or** `linkType=o` (`beacon_type=page`/`other` for scroll/form-submit-only cases).
- **Action 3 (page-load only):** Adobe Analytics – Send Beacon `s.t()` (page-view) without `linkType`.

**Comparator checks** (`tracking_contract_comparator.py`):

1. Network panel contains a beacon on `/b/ss/<RSID>/` with `events` containing
   the value bound to `datalayer_event_name`.
2. Query params (or `s.*` mapping) carry values at every `required_field_path`.
3. Beacon type matches: `pe=lnk_o` for `link`, `pe=o` for `other`, no `pe` for
   `page` (s.t()).

**Specifics by subtype (Adobe Launch)**

| Subtype | Trigger in Launch | Beacon | `event` value | Required fields |
|---|---|---|---|---|
| `page_load` | Core – Page Bottom | `s.t()` (page) | `pageLoad` | `page.pageName`, optional `page.pageType` (required `errorPage` on 404) |
| `cta`, `text_link`, `logo_home`, `hero_banner`, `popup`, `dropdown`, `location`, `click_phone`, `click_whatsapp`, `click_to_top` | Click on element | `s.tl()` (link, `pe=lnk_o`) | `internalcampaignClick` | `internalCampaign.ctatext`, `internalCampaign.category` |
| `form` (start) | Focus first input | `s.tl()` (link) | `formStart` | `form.name` |
| `form` (submit) | Form submit | `s.tl()` (link) | `formSubmit` | `form.name` |
| `scroll` (+ horizontal / infinite / sticky / parallax / scroll-reveal) | Scroll Depth trigger | `s.tl()` (other, `pe=o`) | `scrollDepth` | `scroll.percent` |
| `search` | Form submit | `s.tl()` (link) | `search` | `search.keyword` |
| `hover` | Custom event `mouseover` w/ delay | `s.tl()` (link) | `hover` | `hover.element` |

### 6.2 Google Tag Manager

**Blueprint row shape** (`tracking_blueprint_defaults.py:248`):

```python
{
  "interaction_filter_key": "click_phone",
  "platform": "gtm",
  "coarse_interaction": "Click",
  "datalayer_event_name": "cta_click",
  "datalayer_root": "",          # flat!
  "event_trigger_type": "click",
  "beacon_type": None,           # GA4 event, not an s.tl() beacon
  "required_fields": ["link_text"],
  "field_bindings": {
    "link_text": "element.text",
    "link_url":  "element.href",
  },
  "dimension_mappings": [
    {"name": "Link Text", "data_layer_path": "link_text"},
    {"name": "Link URL",  "data_layer_path": "link_url"},
  ],
  "scenario_id": "click_to_phone_tracking",
}
```

**Resolved snippet:**

```js
dataLayer.push({
  "event": "cta_click",
  "link_text": "Call Us",
  "link_url": "tel:+911234567890"
});
```

**GTM tag generated by Auto Heal:**

- **Trigger:** Click – All Elements (or Just Links) with optional CSS selector
  bound to `placement_id`.
- **Tag:** GA4 Event
  - Event Name = `{{Event}}` (which equals `cta_click` after the trigger fires).
  - Event parameters: `link_text`, `link_url`, plus any extra dimensions.
- (For GTM Server-side / GA4 measurement-protocol the beacon_type is `None` and the comparator looks for a GA4 `collect` call with `en=<event_name>` and the matching parameters.)

**Comparator checks:**

1. Network panel has a `collect` request to `https://www.google-analytics.com/g/collect` (or the configured endpoint) with `en=<datalayer_event_name>`.
2. The payload contains every value at every `required_field_path`.
3. The trigger fired the right event (`event` key in `dataLayer` matches).

**Specifics by subtype (GTM)**

| Subtype | Trigger | `event` value | Required fields |
|---|---|---|---|
| `page_load` | All Pages | `page_view` | `page_location`, optional `page_title` |
| `cta`, `text_link`, `logo_home`, `hero_banner`, `popup`, `dropdown`, `location`, `click_phone`, `click_whatsapp`, `click_to_top` | Click | `cta_click` | `link_text`, `link_url` |
| `form` (start) | Form Submission or Custom Event | `form_start` | `form_id` |
| `form` (submit) | Form Submission | `form_submit` | `form_id` |
| `scroll` (+ siblings) | Scroll Depth trigger | `scroll` | `percent_scrolled` |
| `search` | Form Submission | `search` | `search_term` |
| `hover` | Custom Event (timer + mousemove) | `hover` | `link_text` |

### 6.3 Adobe Experience Platform Web SDK

**Blueprint row shape** (`tracking_blueprint_defaults.py:444`):

```python
{
  "interaction_filter_key": "click_phone",
  "platform": "aep_websdk",
  "coarse_interaction": "Click",
  "datalayer_event_name": "web.webinteraction.linkClicks",
  "datalayer_root": "web.webInteraction",
  "event_trigger_type": "click",
  "beacon_type": None,
  "required_fields": ["name"],
  "field_bindings": {
    "name": "element.text",
    "URL":  "element.href",
    "type": "literal:other",
  },
  "dimension_mappings": [
    {"name": "Link Name", "data_layer_path": "web.webInteraction.name"},
    {"name": "Link URL",  "data_layer_path": "web.webInteraction.URL"},
  ],
  "scenario_id": "click_to_phone_tracking",
}
```

**Resolved snippet** (note: AEP does *not* push to `adobeDataLayer`; the rule
itself calls `alloy("sendEvent", {...})`):

```js
alloy("sendEvent", {
  "xdm": {
    "eventType": "web.webinteraction.linkClicks",
    "web": {
      "webInteraction": {
        "name": "Call Us",
        "URL":  "tel:+911234567890",
        "type": "other"
      }
    }
  }
});
```

**AEP rule generated by Auto Heal:**

- **Event listener:** `click` on element matching selector.
- **Action:** `alloy("sendEvent", { xdm: {...} })` with the payload above.
- **Dataset mapping:** linkClicks → Analytics event `event10` (configurable in
  the dataset's report suite mapping).

**Comparator checks** (`backend/services/aep_websdk_audit_engine.py`):

1. Network panel has an Edge `/ee` or `/interact` request.
2. The XDM payload in the request body contains `eventType == datalayer_event_name`.
3. Every required XDM path is present and non-empty.
4. For `page_load` (`web.webpagedetails.pageViews`) the audit asserts
   `web.webPageDetails.pageViews.value == 1`.

**Specifics by subtype (AEP Web SDK)**

| Subtype | Trigger | `eventType` value | Required XDM paths |
|---|---|---|---|
| `page_load` | Library init (Web SDK auto-instrumented) | `web.webpagedetails.pageViews` | `web.webPageDetails.pageViews.value`; also `name` and `pageType` if mapped |
| `cta`, `text_link`, `logo_home`, `hero_banner`, `popup`, `dropdown`, `location`, `click_phone`, `click_whatsapp`, `click_to_top` | Click | `web.webinteraction.linkClicks` | `web.webInteraction.name`, optional `URL`, `type` |
| `form` (start) | Focus first input | `web.webinteraction.formStart` | `web.webInteraction.name` |
| `form` (submit) | Form submit | `web.webinteraction.formComplete` | `web.webInteraction.name` |
| `scroll` (+ siblings) | Scroll Depth trigger | `web.webinteraction.scroll` | `web.webInteraction.name` (carries the percent) |
| `search` | Form submit | `search` (custom event type) | `siteSearch.term` |
| `hover` | `mouseover` with delay | `web.webinteraction.linkClicks` (filtered) | `web.webInteraction.name` |

---

## 7. Per-subtype reference matrix

| `interaction_filter_key` | Adobe event | Adobe trigger | Adobe beacon | GTM event | GTM trigger | AEP `eventType` | AEP root |
|---|---|---|---|---|---|---|---|
| `cta` | `internalcampaignClick` | click | `s.tl` link `lnk_o` | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `text_link` | `internalcampaignClick` | click | `s.tl` link | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `logo_home` | `internalcampaignClick` | click | `s.tl` link | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `hero_banner` | `internalcampaignClick` | click | `s.tl` link | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `click_phone` | `internalcampaignClick` | click | `s.tl` link | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `click_whatsapp` | `internalcampaignClick` | click | `s.tl` link | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `click_to_top` | `internalcampaignClick` | click | `s.tl` link | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `popup` | `internalcampaignClick` | click | `s.tl` link | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `dropdown` | `internalcampaignClick` | click | `s.tl` link | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `location` | `internalcampaignClick` | click | `s.tl` link | `cta_click` | click | `web.webinteraction.linkClicks` | `web.webInteraction` |
| `form` (start) | `formStart` | focus | `s.tl` link | `form_start` | form submit / custom | `web.webinteraction.formStart` | `web.webInteraction` |
| `form` (submit) | `formSubmit` | submit | `s.tl` link | `form_submit` | form submit | `web.webinteraction.formComplete` | `web.webInteraction` |
| `scroll` | `scrollDepth` | scroll depth | `s.tl` other `pe=o` | `scroll` | scroll depth | `web.webinteraction.scroll` | `web.webInteraction` |
| `infinite_scroll` | `scrollDepth` | scroll depth | `s.tl` other `pe=o` | `scroll` | scroll depth | `web.webinteraction.scroll` | `web.webInteraction` |
| `horizontal_scroll` | `scrollDepth` | scroll depth | `s.tl` other | `scroll` | scroll depth | `web.webinteraction.scroll` | `web.webInteraction` |
| `sticky_scroll` | `scrollDepth` | scroll depth | `s.tl` other | `scroll` | scroll depth | `web.webinteraction.scroll` | `web.webInteraction` |
| `parallax_scroll` | `scrollDepth` | scroll depth | `s.tl` other | `scroll` | scroll depth | `web.webinteraction.scroll` | `web.webInteraction` |
| `scroll_reveal_animation` | `scrollDepth` | scroll depth | `s.tl` other | `scroll` | scroll depth | `web.webinteraction.scroll` | `web.webInteraction` |
| `search` | `search` | form submit | `s.tl` link | `search` | form submit | `search` | `siteSearch` |
| `hover` | `hover` | mouseover | `s.tl` link | `hover` | custom (timer+mousemove) | `web.webinteraction.linkClicks` (filtered) | `web.webInteraction` |
| `page_load` | `pageLoad` | page bottom | `s.t` page-view | `page_view` | all pages | `web.webpagedetails.pageViews` | `web.webPageDetails` |

---

## 8. Generation algorithm

```text
generate_contract_from_blueprint(blueprint, element) → TrackingContract
│
├─ if blueprint is None: return None     # caller sets gap_code=no_blueprint
│
├─ resolved = resolve_field_bindings(blueprint, element)
│       for (field_name, binding) in blueprint.field_bindings:
│           resolved[field_name] = resolve_binding(binding, element)
│
├─ resolve_binding(expression, element):
│       if expression starts with "literal:":
│           return expression[len("literal:"):]
│       if expression == "element.text":
│           return element.text || element.control_label ||
│                  element.aria_label || element.innerText || "<Interaction Label>"
│       if expression == "element.href":        return element.href || "<Click URL>"
│       if expression == "element.nearest_heading": return ... || "<Heading>"
│       if expression == "element.placement_id":    return ... || "<Placement>"
│       if expression == "element.aria_label":     return ... || fallback to element.text
│       return expression                          # unknown binding treated as literal
│
├─ payload = build_datalayer_push(blueprint, resolved)
│       { "event": blueprint.datalayer_event_name }
│       if blueprint.datalayer_root: payload[blueprint.datalayer_root] = resolved
│       else:                          payload.update(resolved)
│
├─ required_paths = _required_field_paths(blueprint)
│       for field in blueprint.required_fields:
│           paths.append(f"{blueprint.datalayer_root}.{field}" if root else field)
│
└─ return TrackingContract(
        interaction_filter_key = blueprint.interaction_filter_key,
        platform               = blueprint.platform,
        expected_datalayer_push= payload,
        datalayer_event_name   = blueprint.datalayer_event_name,
        datalayer_root         = blueprint.datalayer_root,
        event_trigger_type     = blueprint.event_trigger_type,
        beacon_type            = blueprint.beacon_type,
        dimension_mappings     = blueprint.dimension_mappings,
        required_field_paths   = required_paths,
        scenario_id            = blueprint.scenario_id,
        coarse_interaction     = blueprint.coarse_interaction,
        issue_types            = blueprint.issue_types,
        discovery_id           = <caller-supplied>,
    )
```

### Snippet emission

```python
def contract_to_adobe_snippet(contract: TrackingContract) -> str:
    return f"adobeDataLayer.push({json.dumps(contract.expected_datalayer_push, indent=2)});"

def contract_to_gtm_snippet(contract: TrackingContract) -> str:
    return f"dataLayer.push({json.dumps(contract.expected_datalayer_push, indent=2)});"
```

The AEP variant is generated by Auto Heal as a Launch rule action containing
`alloy("sendEvent", { xdm: {...} })` — there is no data-layer push for AEP.

---

## 9. Comparator and gap resolution

`tracking_contract_comparator.py` produces a gap per scenario. The constants:

```python
GAP_MISSING_TRACKING   # no beacon observed at all
GAP_WRONG_EVENT        # beacon exists but event name mismatches
GAP_MISSING_FIELD      # event matches but a required_field_path is absent
GAP_WRONG_BEACON_TYPE  # event matches but pe/linkType is wrong (s.tl vs s.t vs other)
GAP_WRONG_PAYLOAD      # payload shape does not match blueprint
```

The heal gap resolver (`heal_gap_resolver.py`) maps each gap to an
instruction:

| Gap | Instruction |
|---|---|
| `missing_tracking` | Create Launch rule / GTM tag / AEP rule that fires the prescribed event with the prescribed trigger, mapping dimensions to eVars/XDM. |
| `wrong_event` | Patch the existing rule's Custom Event value to `datalayer_event_name`. |
| `missing_field` | Create / fix a data element that reads from the DOM and assign it to the corresponding eVar / XDM field. |
| `wrong_beacon_type` | Change the action to the correct `s.tl` variant (`lnk_o` vs `o`) or `s.t`. |
| `wrong_payload` | Re-emit the resolved snippet to the site team (CMS-side fix). |

For interactions, the resolver additionally emits a CMS-side reminder:
`"define and push required data layer values from site code"`. For Launch
infrastructure (`page_load`) the CMS-side reminder is not emitted because
the Launch rule itself can supply the data layer entry from page-context
variables — that is the only subtype where Auto Heal can fully resolve a
mistracking without site-code changes.

---

## 10. Goal generation

`goal_generator.generate_metric_from_contract(contract)` (`goal_generator.py:141`)
turns the contract into a Define Goals metric entry:

```python
{
  "metric_name":      f"{coarse_interaction} – {scenario_id}",
  "datalayer_event_name": contract.datalayer_event_name,
  "datalayer_path":       [f"{contract.datalayer_root}.{field}" for field in required],
  "trigger_type":         contract.event_trigger_type,
  "beacon_type":          contract.beacon_type,
  "platform":             contract.platform,
  "source":               "blueprint_generated",
}
```

`generate_goal_tree_from_contracts()` groups these metrics into the KPI tree
the project UI shows, and `generate_from_contract_dicts()` is the API entry
point called by `POST /api/tracking/goals/generate`.

This is how Auto Heal can both fix the tag *and* create the matching KPI in
Define Goals without the operator writing it manually — provided the project
has an industry linked (see the "Site prerequisites missing" check in
`frontend/lib/audit-adobe-heal-validation.ts:214`).

---

## 11. Validation, error handling and edge cases

| Condition | Behavior | Source |
|---|---|---|
| `interaction_filter_key` empty/null | Return `None`; scenario flagged `unclassified` | `tracking_contract_generator.py:147` |
| No blueprint for `(key, platform)` | Return `None`; gap `no_blueprint`; row stays WARN (Mistracked) | `tracking_contract_generator.py:151` |
| Required binding resolves empty | Contract emits placeholder (`"<Interaction Label>"`, `"<Click URL>"`, …); comparator flags `missing_field` if not filled by site | `tracking_contract_generator.py:62–72` |
| Platform unsupported | Comparator falls back to legacy probe path; no contract generated | `tracking_contract_comparator.py` |
| Scroll rule emits `link` beacon | Comparator flags `wrong_beacon_type`; Auto Heal patches to `pe=o` (other) | `tracking_blueprint_defaults.py:183` |
| Page-load on 404 with `pageType != "errorPage"` | Comparator flags `missing_pageType`; row is Mistracked | `backend/services/page404_tracking_engine.py:265–288` |
| Duplicate contracts (same key + event + required_fields) | Deduped by `extractContractsFromHealRows` using dedupe key `(filter_key, event, *required_field_paths)` | `frontend/lib/tracking-contract.ts:56–73` |

---

## 12. Integration points and consumption map

| Caller | What it consumes from the contract |
|---|---|
| `services/interaction_discovery/discovery_engine.py` | Generates the contract after classifying each DOM element. |
| `services/interaction_probes/prescriptive_probe.py` | Reads `expected_datalayer_push` to know what to assert on the network tab. |
| `services/tracking_contract_comparator.py` | Reads `datalayer_event_name`, `required_field_paths`, `beacon_type` to score the gap. |
| `services/heal_gap_resolver.py` | Reads the full contract to build the heal instruction set. |
| `services/interaction_heal_orchestrator.py` | Reads `expected_contract` on each scenario row. |
| `services/goal_generator.py` | Reads deploy-metadata fields to emit Define Goals metrics. |
| `routers/adobe_aep_routes.py` (preview API) | Generates contracts on demand for QA. |
| `frontend/lib/tracking-contract.ts` | Mirrors the generator for client-side snippet rendering. |
| `frontend/lib/audit-interaction-utils.ts` | Falls back to the contract when no `expected_contract` is present on the row. |
| `frontend/lib/audit-adobe-heal-validation.ts` | Uses `requiresDataLayer` / `requiresSiteDataLayerPush` derived from contract presence to render the prerequisites dialog. |

---

## 13. Extending the contract to a new subtype

To add a new `interaction_filter_key` (e.g. `card_click`):

1. **Registry** — insert a row into `tracking_blueprint_registry` for each of
   the three platforms (Adobe Launch, GTM, AEP) with:
   - `datalayer_event_name`, `datalayer_root`, `event_trigger_type`, `beacon_type`
   - `field_bindings` (using `element.text`, `element.href`, `literal:...`)
   - `dimension_mappings`
   - `scenario_id`, `coarse_interaction`, `issue_types`

   Or seed via `tracking_blueprint_defaults.default_tracking_blueprint_rows()`.

2. **Filter keys** — add the key to `audit_interaction_filter_keys` and a
   `audit_interaction_filter_mappings` row that classifies DOM signals →
   key.

3. **Discovery** — extend the relevant collector in
   `services/interaction_discovery/collectors/` to surface candidate elements.

4. **Probe** — add a probe in `services/interaction_probes/` (or extend
   an existing one) that asserts the contract against the network panel.

5. **Frontend** — extend `CLICK_FILTER_KEYS` /
   `LAUNCH_CLICK_CATEGORY` in `frontend/lib/tracking-contract.ts` so the
   UI fallback knows about the new subtype.

6. **Tests** — add cases in
   `backend/tests/test_tracking_contract_generator.py` and
   `backend/tests/test_tracking_contract_comparator.py` covering all three
   platforms.

No changes are required to the comparator, the gap resolver, the goal
generator or the Auto Heal deploy engine — they all consume the contract
generically.

---

## 14. Glossary

| Term | Definition |
|---|---|
| **Blueprint** | A row in `tracking_blueprint_registry` describing the template contract for one `(interaction_filter_key, platform)` pair. |
| **Contract** | A resolved `TrackingContract` — the blueprint's bindings filled against a specific discovered element. |
| **Discovered interaction** | An element-level classification output (`interaction_filter_key`, `element` context) from the Interaction Discovery Engine. |
| **`interaction_filter_key`** | A stable string identifying an interaction subtype across all subsystems (`cta`, `scroll`, `click_phone`, …). |
| **`datalayer_event_name`** | The discriminator in the data-layer push (or the `eventType` in AEP). |
| **`datalayer_root`** | The nested object key under which field values are placed (`internalCampaign`, `form`, …). Empty for flat schemas (GTM, AEP scroll). |
| **`event_trigger_type`** | The semantic trigger — `click`, `submit`, `focus`, `scroll`, `pageload`, `mouseover`. |
| **`beacon_type`** | The Adobe Analytics beacon shape — `link` (`s.tl` `pe=lnk_o`), `other` (`s.tl` `pe=o`), `page` (`s.t`). `None` for GTM/AEP. |
| **`required_field_paths`** | The fully-qualified paths the comparator asserts on the observed beacon / XDM payload. |
| **Coarse interaction** | The high-level category shown in the UI ("Click", "Form", "Page Load", "Scroll", "Hover", "Search"). |
| **Gap code** | One of `GAP_MISSING_TRACKING`, `GAP_WRONG_EVENT`, `GAP_MISSING_FIELD`, `GAP_WRONG_BEACON_TYPE`, `GAP_WRONG_PAYLOAD`. |
| **Mistracked** | UI label for `WARN` audit status — the contract was matched but with an issue (wrong event, missing field, wrong beacon type). |

---

## Appendix A — Worked example: `click_phone` on Adobe Launch

**Element discovered**

```json
{
  "interaction_filter_key": "click_phone",
  "element": {
    "text": "Call Us",
    "href": "tel:+911234567890",
    "placement_id": "header_nav"
  }
}
```

**Blueprint row** (from `tracking_blueprint_defaults.py:80`)

```python
{
  "interaction_filter_key": "click_phone",
  "platform": "adobe_launch",
  "coarse_interaction": "Click",
  "datalayer_event_name": "internalcampaignClick",
  "datalayer_root": "internalCampaign",
  "event_trigger_type": "click",
  "beacon_type": "link",
  "required_fields": ["ctatext", "category"],
  "field_bindings": {
    "ctatext": "element.text",
    "category": "literal:Phone Click",
    "title": "element.text",
    "slot": "element.placement_id",
  },
}
```

**Resolved contract**

```json
{
  "interaction_filter_key": "click_phone",
  "platform": "adobe_launch",
  "expected_datalayer_push": {
    "event": "internalcampaignClick",
    "internalCampaign": {
      "ctatext": "Call Us",
      "category": "Phone Click",
      "title": "Call Us",
      "slot": "header_nav"
    }
  },
  "datalayer_event_name": "internalcampaignClick",
  "datalayer_root": "internalCampaign",
  "event_trigger_type": "click",
  "beacon_type": "link",
  "required_field_paths": ["internalCampaign.ctatext", "internalCampaign.category"],
  "coarse_interaction": "Click",
  "scenario_id": "click_to_phone_tracking"
}
```

**Launch rule generated by Auto Heal**

1. **Event:** Click on `a[href^="tel:"]` inside `header[role="banner"]`.
2. **Action – Set Variables:**
   - `eVar1` ← `digitalData.internalCampaign.ctatext`
   - `eVar2` ← `digitalData.internalCampaign.category`
   - `prop1` ← `digitalData.internalCampaign.title`
3. **Action – Send Beacon:** `s.tl(this, 'o', 'phone-click')` (linkType `o` because
   `beacon_type=link` maps to `pe=lnk_o`; per current Launch convention some
   clients use `o` directly — both are accepted by the comparator).

**Comparator verdict**

| Check | Expected | Observed | Verdict |
|---|---|---|---|
| Beacon exists | yes | yes | ✓ |
| Event name | `event10=internalcampaignClick` | matches | ✓ |
| `internalCampaign.ctatext` | "Call Us" | "Call Us" | ✓ |
| `internalCampaign.category` | "Phone Click" | "Phone Click" | ✓ |
| Beacon type | `pe=lnk_o` or `pe=o` | `pe=lnk_o` | ✓ |

→ **PASS (Accurate).**

If the site team forgets to push `category`:

| Check | Expected | Observed | Verdict |
|---|---|---|---|
| `internalCampaign.category` | "Phone Click" | `<missing>` | ✗ |
| Gap | `GAP_MISSING_FIELD` | | → Mistracked |

Auto Heal then emits the CMS-side reminder plus a Launch data element that
defaults `category` to `"Phone Click"` if the site never sets it.

---

## Appendix B — Cross-platform snippet comparison for one scenario

**Scenario:** user scrolls past 50 % on `https://example.com/about`.

**Adobe Launch:**

```js
// Pushed by site code (or Launch rule) — same snippet regardless of site
adobeDataLayer.push({
  "event": "scrollDepth",
  "scroll": { "percent": 50 }
});
// → s.tl() beacon with pe=o, events=event10 (where event10 = scrollDepth)
```

**Google Tag Manager:**

```js
dataLayer.push({
  "event": "scroll",
  "percent_scrolled": 50
});
// → GA4 collect with en=scroll, ep.percent_scrolled=50
```

**Adobe Experience Platform Web SDK:**

```js
alloy("sendEvent", {
  "xdm": {
    "eventType": "web.webinteraction.scroll",
    "web": {
      "webInteraction": { "name": "50", "type": "other" }
    }
  }
});
// → Edge /ee request with the XDM object above
```

Same logical interaction, three different platform-native shapes. The contract
is the glue that lets one audit flow produce the right prescription for each.

---

## Appendix C — Reference: contract → heal instruction trace

```text
audit_row.expected_contract = TrackingContract(
    interaction_filter_key="scroll",
    platform="adobe_launch",
    datalayer_event_name="scrollDepth",
    datalayer_root="scroll",
    event_trigger_type="scroll",
    beacon_type="link",                # → emitted as pe=o (other) at deploy
    required_field_paths=["scroll.percent"],
    scenario_id="scroll_depth_tracking",
)

observed_beacon:
    url = "https://metrics.example.com/b/ss/rsid/0/JS-2.27.0/s9999?...&pe=lnk_o&pev2=Scroll%2050"
    events  = "event10"  (where event10 maps to "scrollDepth")
    eVar42  = "50"       (scroll.percent)

comparator verdict:
    GAP_MISSING_TRACKING   = False
    GAP_WRONG_EVENT        = False
    GAP_MISSING_FIELD      = False
    GAP_WRONG_BEACON_TYPE  = False
    GAP_WRONG_PAYLOAD      = False
    → status = PASS (Accurate)

heal instructions emitted: []          # nothing to do
```

If `pe=lnk_o` were observed instead of `pe=o`:

```
comparator verdict:
    GAP_WRONG_BEACON_TYPE = True
    → status = WARN (Mistracked)

heal instructions:
    1. patch rule "Scroll Depth" → change Send Beacon to s.tl(this, 'o', ...)
    2. republish Launch library
```