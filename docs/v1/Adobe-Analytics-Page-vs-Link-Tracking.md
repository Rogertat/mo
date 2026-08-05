# Adobe Analytics Page View (`s.t`) vs Link Tracking (`s.tl`) — Root Cause, Fix, and Module Reference

**Version:** 1.0.0  
**Date:** 2026-06-18  
**Scope:** Adobe Launch + AppMeasurement (`audit_type: launch` / `adobe_launch`)  
**Related:** [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) · [Adobe-Launch-Website-Integration.md](./Adobe-Launch-Website-Integration.md) · [Deployment-and-Publish-Flow.md](./Deployment-and-Publish-Flow.md)

This document explains **why** page-view vs link-tracking failures occur in Accelerator XDR, the **root causes** in the current implementation, the **instance-agnostic fix** (no URL regex, no per-customer overrides, no silent fallbacks), and a **module-by-module drill-down** of how the platform handles the full flow.

---

## Executive summary

| Adobe manual | Adobe Launch UI | Accelerator XDR rule intent |
|--------------|-----------------|-----------------------------|
| `s.t()` | Send Beacon → `type: page` | `beacon_type: "page"` |
| `s.tl()` | Send Beacon → `type: link` | `beacon_type: "link"` + `linkName` + `linkType: "o"` |

**Simple rule (unchanged from Adobe):**

- **New page / virtual page view** → page beacon (`s.t`)
- **User interaction on the same page** → link beacon (`s.tl`)

The platform does **not** inject `s.t()` / `s.tl()` into site source. It generates **Adobe Launch rules** that fire when the **client data layer** receives an explicit event defined in **Define Goals**.

---

## Part 1 — Why errors occur (root cause analysis)

### 1.1 Symptom catalog

| Audit / runtime symptom | What users see | Underlying Adobe issue |
|-------------------------|----------------|------------------------|
| `button_click_tracking` FAIL | CTA click does not prove link tracking | Click sent as page view (`s.t`) or no beacon |
| `multiple_server_calls` CRITICAL | Page views inflated | Multiple `s.t()` on initial load |
| `adobe_analytics_beacons` FAIL | No `/b/ss/` hit | Rule not published or data layer event never pushed |
| Auto-Heal blocked (400) | Deploy refuses to run | Missing `datalayer_event_name` or invalid `event_trigger_type` |
| Heal deploy succeeds, audit still FAIL | Launch rule exists but site unchanged | Library not published to embedded environment |
| CTA beacon present but link check FAIL | `/b/ss/` without `pe=lnk_o` | Send Beacon `type: page` used for a click metric |

### 1.2 Root causes in the implementation (before fix)

#### Gap A — Inconsistent trigger normalization across layers

| Layer | Old behavior | Impact |
|-------|--------------|--------|
| `extract_rules` (`autotag_main.py`) | Regex collapse: `"Page Load"` → `pageload` | Deploy chose correct `beacon_type` |
| `adobe_heal_metrics.py` / frontend heal matching | `.strip().lower()` only: `"Page Load"` → `"page load"` | Heal row ↔ metric matching failed across instances |
| Frontend / heal services | Default `event_trigger_type \|\| "Pageload"` when missing | Click metrics silently treated as pageload → **wrong page beacon** |

**Result:** Same Define Goals payload could deploy a link rule on one code path but fail heal scoping on another, or default clicks to page views.

#### Gap B — Legacy `"Non-Page Load"` label not in heal trigger sets

Define Goals often stores `event_trigger_type: "Non-Page Load"` for interactions. Heal matching expected canonical tokens like `click`, `focus`, `submit`. The label `"non-page load"` never intersected `INTERACTION_TRIGGER_TYPES["Click"]` → **heal could not scope the right metric**.

#### Gap C — Data layer contract is mandatory (not a code bug)

Launch rules listen for **Client Data Layer Push** events (`eventKey` = `datalayer_event_name`). Without `adobeDataLayer.push({ event: "…" })` on the site, **no Send Beacon runs**. This is correct Adobe architecture but commonly mistaken for a deploy failure.

#### Gap D — Duplicate page beacons on full deploy

Full deploy creates:

1. **Global Page Rule** → Send Beacon `type: page` on `Global Page Load`
2. Pageload **metric** rules → Set Variables + append-to-list only (no second page beacon)

If operators add manual page Send Beacon actions, or heal pageload rules while a global rule exists, **`multiple_server_calls`** fires.

#### Gap E — Publish gate

Rules exist in Reactor immediately after API create. The **website embed** only updates after **library build + publish** (Module 5). Unpublished rules produce zero runtime beacons.

### 1.3 What the fix does **not** do

- Does **not** auto-wire DOM click listeners (instance-agnostic by design).
- Does **not** guess `datalayer_event_name` from metric titles.
- Does **not** use URL/domain regex to choose beacon type.
- Does **not** substitute missing eVars with hardcoded tokens.
- Does **not** default missing `event_trigger_type` to Pageload.

---

## Part 2 — Instance-agnostic fix (canonical trigger contract)

### 2.1 Single source of truth

| Runtime | Module |
|---------|--------|
| Backend | `backend/services/adobe_trigger_types.py` |
| Frontend | `frontend/lib/adobe-trigger-types.ts` |

Both expose an **explicit alias map** (`TRIGGER_TYPE_ALIASES`). Lookup key is `str(value).strip().toLowerCase()` — **no regex collapse**.

### 2.2 Supported `event_trigger_type` labels

| Define Goals label | Canonical token | Send Beacon type | Adobe equivalent |
|--------------------|-----------------|------------------|------------------|
| `Pageload`, `Page Load`, `page-load`, `page_load`, `pageview`, `page view` | `pageload` | `page` | `s.t()` |
| `Non-Page Load`, `non page load`, `non-page-load`, `non_page_load` | `interaction` | `link` | `s.tl()` |
| `Click` | `click` | `link` | `s.tl()` |
| `Focus`, `Submit`, `Blur`, `Change`, `Scroll`, `Mouseover` | same name | `link` | `s.tl()` |

Unknown or missing values → **validation error** at heal deploy (HTTP 400 with supported label list). `extract_rules` skips the event and logs an error (no silent Pageload default).

### 2.3 Beacon type derivation

```text
canonical = canonicalize_trigger_type(event_trigger_type)
if canonical == "pageload":
    beacon_type = "page"      # s.t
else:
    beacon_type = "link"      # s.tl
    link_settings = { linkName: metric_name, linkType: "o" }
```

### 2.4 Heal matching alignment

`INTERACTION_TRIGGER_TYPES` now includes the `interaction` canonical token for all non–page-load interaction buckets, so legacy **Non-Page Load** metrics match CTA/form/search heals without per-instance configuration.

### 2.5 Removed fallbacks

| Location | Before | After |
|----------|--------|-------|
| `autotag_main.extract_rules` | `event_trigger_type` default `"Pageload"` | Required; unknown → skip + log |
| `adobe_heal_metrics._normalize_trigger_type` | default `"Pageload"` | `None` if missing/unknown |
| `audit-auto-heal-service.ts` | `\|\| "Pageload"` | pass-through only |
| `goals/[id]/page.tsx` | `\|\| "Pageload"` | `?? ""` (explicit empty) |
| `metricTriggerTypes()` frontend | inferred `pageload` from flag | empty set unless events define triggers |

### 2.6 Verification that the fix introduces no new issues

| Concern | Mitigation |
|---------|------------|
| Existing projects using `"Page Load"` | Listed in alias map → canonical `pageload` |
| Existing projects using `"Non-Page Load"` | Maps to `interaction` → link beacon + heal match |
| Full deploy double page view | Unchanged: global rule + pageload metrics without Send Beacon |
| Heal-only deploy without global rule | Unchanged: `skip_global_rule=True` → pageload metrics get Send Beacon |
| Stricter validation blocks deploy | Intentional: forces Define Goals correction before wrong beacon types ship |

---

## Part 3 — Module reference (independent sections)

---

### Module 1 — Define Goals contract (configuration source)

#### Purpose

Store the **tracking contract** per project: what events exist, how they fire, and which data layer paths populate eVars.

#### Functionality flow

```text
User completes Define Goals UI
        ↓
Saved to ProjectCompleteDetailsDB (goals → kpi_categories → kpis → metrics → events)
        ↓
Each event must expose:
  - event_trigger_type   (canonical label from alias map)
  - datalayer_event_name (Launch rule eventKey)
  - event_id / event_name (Set Variables events entry)
        ↓
Dimensions → evars → data_layer_path (data element sources)
```

#### Operations

| Operation | Actor | Result |
|-----------|-------|--------|
| Save metric event | Define Goals UI | Persists `event_trigger_type` verbatim |
| Validate before heal | `validate_goals_event_trigger_types` | 400 if missing/unknown trigger |
| Scope for heal | `scope_project_data_for_heal` | Subset of metrics matching audit `scenario_id` |

#### Backend handling

| File | Role |
|------|------|
| `backend/services/adobe_trigger_types.py` | Canonical trigger map + validation |
| `backend/services/adobe_heal_plan.py` | `validate_heal_deploy_project_data` calls trigger validation |
| `backend/services/adobe_heal_metrics.py` | Builds metric specs with canonical `trigger_types` set |
| `frontend/lib/define-goals-contract.ts` | Reads goals; builds `GoalMetricSpec` |

#### Configuration checklist (per metric event)

| Field | Page view example | Click example |
|-------|-------------------|---------------|
| `event_trigger_type` | `Page Load` | `Click` or `Non-Page Load` |
| `datalayer_event_name` | `virtualPageView` | `ctaClick` |
| `event_id` / `event_name` | `event1` / display name | `event5` / `CTA Click` |
| eVar `data_layer_path` | `page.pageInfo.pageName` | `cta.label` |

#### Real-time example

```json
{
  "metric_name": "CTA Click",
  "events": [{
    "event_name": "event5",
    "event_trigger_type": "Click",
    "datalayer_event_name": "ctaClick",
    "event_scope": "Global"
  }]
}
```

---

### Module 2 — Rule intent extraction (`extract_rules`)

#### Purpose

Transform Define Goals into Launch **rule intent** objects including `beacon_type`, `link_settings`, and `trigger_type` (canonical).

#### Functionality flow

```text
XDR config goals[]
        ↓
For each metric → each event:
  canonical = canonicalize_trigger_type(event_trigger_type)
  if canonical is None → skip (log error)
  beacon_type = page if canonical == pageload else link
        ↓
Rule intent JSON appended to deploy plan
```

#### Operations

| Input | Output field | Value |
|-------|--------------|-------|
| `event_trigger_type: Page Load` | `beacon_type` | `page` |
| `event_trigger_type: Click` | `beacon_type` | `link` |
| `event_trigger_type: Click` | `link_settings` | `{ linkName, linkType: "o" }` |
| any canonical | `trigger_type` | canonical token (e.g. `click`, `pageload`) |

#### Backend handling

| File | Entry point |
|------|-------------|
| `backend/autotag_main.py` | `AutotagService.extract_rules` |
| `backend/services/adobe_trigger_types.py` | `canonicalize_trigger_type`, `beacon_type_for_canonical_trigger` |

#### Real-time example

**Input:** CTA metric with `event_trigger_type: "Non-Page Load"`, `datalayer_event_name: "ctaClick"`

**Output rule intent:**

```json
{
  "name": "01|Global|Non-Page Load|Adobe Analytics|CTA Click",
  "trigger_type": "interaction",
  "beacon_type": "link",
  "link_settings": { "linkName": "CTA Click", "linkType": "o" },
  "event_key": "ctaClick"
}
```

---

### Module 3 — Launch rule components (Set Variables + Send Beacon)

#### Purpose

Materialize rule intent as Reactor `rule_components`: Data Layer event → Set Variables → Send Beacon → Clear Variables.

#### Functionality flow

```text
Data Layer Push (eventKey = datalayer_event_name)
        ↓
Set Variables (eVars from data elements, events, pageName if pageload)
        ↓
Send Beacon (type = beacon_type from rule intent)
        ↓
Clear Variables
```

#### Send Beacon settings mapping

| `beacon_type` | Launch `settings` | Runtime |
|---------------|-------------------|---------|
| `page` | `{ "type": "page" }` | `s.t()` |
| `link` | `{ "type": "link", "linkName": "…", "linkType": "o" }` | `s.tl()` custom link |

#### Pageload vs interaction Send Beacon gate

| Deploy mode | Pageload metric rule | Interaction rule |
|-------------|----------------------|------------------|
| Full deploy (`skip_global_rule=False`) | No Send Beacon (append-to-list only) | Always Send Beacon `link` |
| Heal deploy (`skip_global_rule=True`) | Send Beacon `page` if no global baseline | Always Send Beacon `link` |

Implemented in `rule_requires_send_beacon()` — `backend/services/adobe_launch_rule_components.py`.

#### Backend handling

| Function | Role |
|----------|------|
| `build_send_beacon_settings` | JSON for Send Beacon action |
| `build_rule_component_payloads` | Ordered component POST bodies |
| `validate_rule_components_have_send_beacon` | Post-create verification |

#### Real-time example — click on pricing page

```text
Site: adobeDataLayer.push({ event: "ctaClick", cta: { label: "Buy Now" } })
  → Rule: 02|Global|Click|Adobe Analytics|CTA Click
  → Set Variables: eVar10 = %03|Global|ButtonLabel%, events = event5: CTA Click
  → Send Beacon: type=link, linkName=CTA Click, linkType=o
  → GET /b/ss/<rsid>/...?pe=lnk_o&events=...
  → Clear Variables
```

---

### Module 4 — Global Page Rule (baseline `s.t`)

#### Purpose

On **full** deploy, one property-wide page-view beacon when `Global Page Load` fires.

#### Functionality flow

```text
create_rules (skip_global_rule=False)
  └─ create_global_page_view_rule
       ├─ Event: Data Layer Push (eventKey: Global Page Load)
       ├─ Send Beacon (type: page)
       └─ Clear Variables
```

#### Operations

| Component | Delegate ID |
|-----------|-------------|
| Event | `gcoe-adobe-client-data-layer::events::datalayer-push` |
| Send Beacon | `adobe-analytics::actions::send-beacon` |
| Clear Variables | `adobe-analytics::actions::clear-variables` |

#### Backend handling

`backend/autotag_main.py` → `create_global_page_view_rule`  
Settings via `build_global_page_send_beacon_settings()` → `{ "type": "page" }`.

#### Real-time example

```text
Initial HTML load → site pushes { event: "Global Page Load" }
  → Page View Rule Using API fires
  → /b/ss/ page view hit (no pe=lnk_o)
  → Page Views +1
```

**Site requirement:** Every full page load (and SPA bootstrap) must push `Global Page Load` (or your configured global event name).

---

### Module 5 — Heal selection and metric scoping

#### Purpose

Map audit FAIL rows (`scenario_id`) to Define Goals metrics without URL or name-regex matching.

#### Functionality flow

```text
Audit row (scenario_id: button_click_tracking)
        ↓
derive_interaction_type(row) → "Click"
        ↓
find_matching_metric_for_row(specs, row)
  - interaction type match
  - data layer path roots (e.g. internalcampaign.*)
  - trigger_types ∩ INTERACTION_TRIGGER_TYPES["Click"]
        ↓
prune_goals_to_selection_keys → scoped deploy payload
```

#### Key registry modules

| File | Role |
|------|------|
| `backend/services/adobe_heal_scenario_registry.py` | `scenario_id` → issue type → interaction |
| `backend/services/adobe_heal_metrics.py` | Metric spec + row matching |
| `frontend/lib/audit-heal-scenario-registry.ts` | Mirror for UI heal preview |

#### Configuration

Heal selection payload:

```json
{
  "scenario_ids": ["button_click_tracking"],
  "row_keys": ["https://customer.com/pricing::Interaction::button_click_tracking::0"]
}
```

#### Real-time example

| Audit row | Matched metric | Why |
|-----------|----------------|-----|
| `button_click_tracking` | `CTA Click` | interaction=Click, trigger `click` or `interaction` |
| `form_tracking_1_formStart` | `Form Start` | phase `formstart` → trigger `focus` |
| `adobe_analytics_beacons` | any pageload metric | infrastructure → `has_pageload_trigger` |

---

### Module 6 — Data elements (eVar binding)

#### Purpose

Resolve `data_layer_path` from Define Goals into Launch data elements referenced as `%DataElementName%` in Set Variables.

#### Functionality flow

```text
extract_data_elements(goals)
        ↓
create_data_elements (reuse_existing on heal)
        ↓
data_elements_map[evar_name] → Launch DE display name
        ↓
Set Variables eVars[].value = %DE token%
```

#### Validation (no fallback tokens)

`validate_data_element_dependencies` fails deploy if an eVar with `data_layer_path` has no created data element.

#### Real-time example

| eVar | data_layer_path | Data element | Set Variables value |
|------|-----------------|--------------|---------------------|
| eVar10 | `cta.label` | `03|Global|ButtonLabel` | `%03|Global|ButtonLabel%` |

---

### Module 7 — Library publish gate

#### Purpose

Ensure Send Beacon actions reach the browser embed.

#### Functionality flow

```text
create_rules + create_data_elements
        ↓
publish_launch_library_to_staging
        ↓
Build succeeds → staging launch-*.min.js includes new rules
        ↓
Browser loads embed → rules execute
```

#### Failure boundary

If library build fails, rules exist in Launch UI but **no runtime beacons**. Deploy returns error; audit unchanged.

See [Deployment-and-Publish-Flow.md](./Deployment-and-Publish-Flow.md).

---

### Module 8 — Diagnostics and audit proof

#### Purpose

Read-only verification that runtime beacons match Adobe page vs link semantics.

#### Functionality flow

```text
Playwright / browser capture network
        ↓
Detect /b/ss/ (AppMeasurement) requests
        ↓
Classify:
  - Page load: no pe=lnk_* in early window
  - Link tracking: pe=lnk_o | lnk_d | lnk_e
        ↓
Emit scenario rows (PASS/FAIL)
```

#### Scenario mapping

| scenario_id | Pass condition |
|-------------|----------------|
| `adobe_analytics_beacons` | ≥1 `/b/ss/` hit |
| `button_click_tracking` | CTA interaction + `pe=lnk_o` in beacon |
| `multiple_server_calls` | ≤1 early page beacon within 3s of load |

#### Backend handling

| File | Role |
|------|------|
| `backend/services/cta_tracking_engine.py` | `check_link_tracking_in_payload` |
| `backend/services/advanced_analytics_audit_engine.py` | Duplicate beacon analysis, recommendations |

#### Real-time example

```
User clicks "Apply Now"
  → dataLayer ctaClick
  → /b/ss/...?pe=lnk_o&linkName=CTA+Click&events=...
  → button_click_tracking: PASS
  → Page Views unchanged
```

---

### Module 9 — Website data layer (operator responsibility)

#### Purpose

Connect user actions to Launch rules. **Required for every instance**; not generated by deploy.

#### Page view (`s.t`)

```javascript
adobeDataLayer.push({
  event: "Global Page Load"
});
```

SPA route change:

```javascript
adobeDataLayer.push({
  event: "virtualPageView",
  page: { pageInfo: { pageName: "Products", pageURL: location.href } }
});
```

#### Link tracking (`s.tl`)

```javascript
document.querySelector("#apply-now").addEventListener("click", () => {
  adobeDataLayer.push({
    event: "ctaClick",
    cta: { label: "Apply Now", location: "hero" }
  });
});
```

`define Goals datalayer_event_name` must equal the `event` string exactly.

---

## Part 4 — End-to-end decision matrix

| User action | Define Goals trigger | Site push | Launch Send Beacon | Counts as page view? |
|-------------|----------------------|-----------|-------------------|----------------------|
| Home page load | `Page Load` | `Global Page Load` | `type: page` | Yes |
| SPA `/home` → `/products` | `Page Load` | `virtualPageView` | `type: page` (heal) or global only (full) | Yes |
| Button click | `Click` | `ctaClick` | `type: link` | No |
| Form start | `Focus` | `formStart` | `type: link` | No |
| PDF download | `Click` (manual `linkType: d` in Launch if needed) | `downloadClick` | `type: link` | No |

---

## Part 5 — Operator runbook (fix failing audits)

### Step 1 — Identify failure class

| FAIL scenario | First check |
|---------------|-------------|
| `adobe_analytics_beacons` | Launch embed loaded? Any `/b/ss/`? |
| `button_click_tracking` | `pe=lnk_o` present? |
| `multiple_server_calls` | Count Send Beacon `type: page` rules on load |
| Heal 400 trigger error | Open Define Goals → set valid `event_trigger_type` |

### Step 2 — Correct Define Goals

- Pageload metrics → `Page Load` or `Pageload`
- Interactions → `Click`, `Focus`, `Submit`, or `Non-Page Load`
- Every event → explicit `datalayer_event_name`

### Step 3 — Implement site pushes

Match `datalayer_event_name` on every interaction and page transition.

### Step 4 — Deploy

- **Full deploy** for new properties (includes Global Page Rule)
- **Auto-Heal** for scoped audit fixes (`skip_global_rule=True`)

### Step 5 — Publish library

Confirm staging/production embed URL updated.

### Step 6 — Re-audit

Same URLs as original audit; confirm PASS on targeted scenarios.

---

## Part 6 — API and file index

| Concern | Path |
|---------|------|
| Canonical triggers (backend) | `backend/services/adobe_trigger_types.py` |
| Canonical triggers (frontend) | `frontend/lib/adobe-trigger-types.ts` |
| Rule extraction | `backend/autotag_main.py` → `extract_rules` |
| Rule components | `backend/services/adobe_launch_rule_components.py` |
| Heal validation | `backend/services/adobe_heal_plan.py` → `validate_heal_deploy_project_data` |
| Heal matching | `backend/services/adobe_heal_metrics.py` |
| Scenario registry | `backend/services/adobe_heal_scenario_registry.py` |
| Send Beacon heal reference | `docs/Adobe-Launch-Send-Beacon-Auto-Heal.md` |
| Unit tests | `backend/tests/test_adobe_trigger_types.py` |

---

## Part 7 — Testing the fix locally

```bash
cd backend
python -m pytest tests/test_adobe_trigger_types.py tests/test_adobe_launch_rule_components.py -o addopts=
```

Preview Send Beacon payload for a heal plan:

```bash
POST /api/autotag/adobe/heal/send-beacon-preview
```

(requires auth + project context — see `backend/scripts/verify_send_beacon_curl.py`)

---

## Revision history

| Version | Date | Change |
|---------|------|--------|
| 1.0.0 | 2026-06-18 | Initial root-cause doc; canonical trigger contract; removed Pageload fallbacks; aligned heal matching for `Non-Page Load` |
