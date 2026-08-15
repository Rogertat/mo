# PageName & Adobe Beacon — End-to-End Module Reference (Simple English)

**Version:** 1.0.0  
**Date:** 2026-06-18  
**Audience:** Implementers, QA, and operators running Adobe Launch audits and Auto-Heal  
**Related:** [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) · [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md) · [Adobe-Analytics-Page-vs-Link-Tracking.md](./Adobe-Analytics-Page-vs-Link-Tracking.md)

This document explains **why PageName audits fail even after a data layer fix**, using plain language and **independent modules**. Each module can be understood, configured, and verified on its own.

---

## Simple summary (read this first)

| What people often think | What the platform actually checks |
|-------------------------|----------------------------------|
| “I pushed `pageLoad` to `adobeDataLayer`, so PageName should pass.” | The audit reads **`pageName` inside Adobe Analytics network beacons** (`/b/ss/…`), not the data layer. |
| “Auto-Heal fixed PageName, so the site is done.” | Auto-Heal for `pagename_detection` may only guide **data layer** work. A **Launch rule + RSID + published library** must still send the beacon. |
| “Launch is on the page, so tracking works.” | Launch loading is not enough. A rule must fire, `window.s` must exist, and Send Beacon must run. |

**Delivery chain:**

```text
Website push  →  Launch rule hears exact event name  →  Send Beacon  →  /b/ss/ hit  →  Audit reads pageName=
```

If any link is missing, PageName detection fails.

---

## Design principles (instance-agnostic)

These rules apply to **every customer / property**. Do not fix issues with per-site URL hacks, silent defaults, or pattern matching on domains.

| Principle | Meaning |
|-----------|---------|
| **Contract-driven** | Event names, trigger types, and data layer paths come from **Define Goals** (`datalayer_event_name`, `event_trigger_type`, `data_layer_path`). If a field is missing, deploy or heal stops with an explicit error. |
| **Exact event key match** | The website `event` string must **exactly match** the Launch rule `eventKey` (Client Data Layer extension). No automatic translation between `pageLoad` and `Global Page Load`. |
| **Structured scenario identity** | Audits and heals use stable `scenario_id` values (for example `pagename_detection`), not page titles or free text. |
| **Explicit trigger vocabulary** | Page load vs click is resolved through the **alias table** in `adobe_trigger_types.py` (labeled lookups), not free-form guessing. |
| **No silent fallbacks** | Missing `datalayer_event_name`, missing data element mapping, or missing RSID does not invent substitute values. |
| **Environment parity** | The script embedded on the site (development / staging / production) must match the environment where rules were **published**. |
| **Verification on beacons** | Success for PageName means a real `/b/ss/` request with `pageName=` or `gn=` — verified in the audit engine or browser Network tab. |

---

## Module map

| # | Module | One-line responsibility |
|---|--------|-------------------------|
| **1** | [Website Data Layer](#module-1-website-data-layer-client) | Page pushes structured events to `adobeDataLayer` |
| **2** | [Define Goals Contract](#module-2-define-goals-contract) | Source of truth for event names, triggers, dimensions |
| **3** | [Launch Rule Assembly](#module-3-launch-rule-assembly) | Turns contracts into Event → Set Variables → Send Beacon |
| **4** | [Global Page Rule vs Heal Deploy](#module-4-global-page-rule-vs-heal-only-deploy) | Who sends the baseline page-view beacon |
| **5** | [Library Publish & Environment](#module-5-library-publish--environment-alignment) | Rules reach the browser only after publish |
| **6** | [Browser Runtime](#module-6-browser-runtime-tracker--beacon) | `window.s`, AppMeasurement, `/b/ss/` |
| **7** | [Audit — PageName Detection](#module-7-audit--pagename-detection) | Playwright capture and scenario `pagename_detection` |
| **8** | [Auto-Heal Selection](#module-8-auto-heal-selection--infrastructure-scenarios) | What heal does for `pagename_detection` vs click/form |
| **9** | [Audit Persistence](#module-9-audit-persistence--reporting) | How results land in the database and UI |
| **10** | [Failure Modes & Fixes](#module-10-failure-modes--instance-agnostic-fixes) | Symptom → cause → contract-level fix |

---

# Module 1: Website Data Layer (Client)

## What it does

The website declares events in JavaScript by pushing objects into **`window.adobeDataLayer`** (or the name configured in the Client Data Layer extension).

## Functionality flow

```text
Page loads
    → adobeDataLayer initialized (array)
    → push({ event: "<name>", pageInfo: { name: "<title>", ... } })
    → (optional) other events: formLoad, formStart, internalcampaignClick, etc.
```

## Operations (what operators do)

1. Confirm the site uses the same data layer name as Launch (`adobeDataLayer` by default in Auto-Tag config).
2. Push page-load **after** the array exists and **before or after** Launch loads (queued pushes are supported by the Client Data Layer extension).
3. Use **one canonical event name** per page-load metric — agreed in Define Goals.

## Configuration

| Setting | Where | Example |
|---------|--------|---------|
| Data layer object name | Launch Client Data Layer extension | `adobeDataLayer` |
| Page-load event name | Define Goals → event `datalayer_event_name` | `pageLoad` |
| Page name field | Dimension `data_layer_path` in Define Goals | `pageInfo.name` |

## Backend handling

The platform does **not** execute website JavaScript during heal deploy. It only stores expected shapes in project / XDR data (`datalayer_json`, Define Goals export).

Validation services (`core_services.py`, `final_json_validation.py`) compare captured console payloads against XDR templates using **explicit key lists** — not site-specific URL logic.

## Real-time usage example

```javascript
window.adobeDataLayer = window.adobeDataLayer || [];
window.adobeDataLayer.push({
  event: "pageLoad",                    // must match Define Goals + Launch eventKey exactly
  pageInfo: {
    name: document.title,               // path used if a data element points here
    url: location.href,
    applicationStatus: "Test"
  }
});
```

**Important:** Pushing to GTM’s `dataLayer` does **not** trigger Adobe Launch rules unless Launch is explicitly wired to that object (default in this platform is `adobeDataLayer`).

---

# Module 2: Define Goals Contract

## What it does

Define Goals is the **contract** between the website, Launch rules, and Auto-Heal. Every trackable event needs structured fields.

## Functionality flow

```text
Goal → KPI → Metric → Event row
                    ├── event_trigger_type   (Page Load vs Click vs Focus, …)
                    ├── datalayer_event_name (exact push "event" string)
                    ├── event_id / event_name (Adobe Analytics events)
                    └── dimensions → eVars → data_layer_path
```

## Operations

| Task | Required fields |
|------|-----------------|
| Page view tracking | Metric with `event_trigger_type` = page load label from alias table; `datalayer_event_name` set |
| PageName in beacon | Pageload metric and/or dimension path for page name; RSID in Launch Analytics extension |
| Form / CTA heals | Separate metrics with non-pageload triggers and their own `datalayer_event_name` |

## Configuration

**Trigger type labels** accepted via explicit alias map (`backend/services/adobe_trigger_types.py`):

- Page load labels: `Pageload`, `Page Load`, `page-load`, `page_load`, `pageview`, `page view` → canonical token `pageload`
- Interaction labels: `Click`, `Focus`, `Submit`, … → canonical tokens used for link beacons

Unknown trigger text → deploy validation error. **No default** to pageload.

**Event name:** `datalayer_event_name` is copied **verbatim** to Launch `eventKey`. Empty value → rule cannot deploy (`validate_rules_send_beacon_readiness`).

## Backend handling

| Component | Role |
|-----------|------|
| `autotag_main.extract_rules` | Reads goals; builds rule intent with `event_key` = `datalayer_event_name` |
| `adobe_heal_metrics.find_matching_metric_for_row` | Matches audit heal rows to metrics by `scenario_id` + trigger metadata |
| `validate_heal_deploy_project_data` | Blocks heal when metrics lack `datalayer_event_name` |

## Real-time usage example

Define Goals row for page load:

| Field | Value |
|-------|-------|
| Metric name | Page Load |
| `event_trigger_type` | Page Load |
| `datalayer_event_name` | `pageLoad` |
| Dimension | Page Name → `data_layer_path`: `pageInfo.name` |

Website must push `event: "pageLoad"` — character-for-character.

---

# Module 3: Launch Rule Assembly

## What it does

Converts one Define Goals metric into Adobe Launch rule components.

## Functionality flow

```text
Rule intent (from extract_rules)
    → Event: Client Data Layer — specificEvent, eventKey = datalayer_event_name
    → Set Variables: eVars from data elements, events, pageName (pageload metrics)
    → Send Beacon: type page OR link
    → Clear Variables
```

## Operations

| Step | Adobe Launch UI equivalent |
|------|----------------------------|
| Event | Client Data Layer → `specificEvent` → Event Key |
| Set Variables | Adobe Analytics → events, eVars, pageName |
| Send Beacon | type `page` (s.t) or `link` (s.tl) |
| Clear Variables | Reset tracker |

## Configuration

| `beacon_type` | When | Send Beacon `type` |
|---------------|------|-------------------|
| `page` | Canonical trigger = pageload | `page` |
| `link` | Click, focus, submit, scroll, … | `link` + linkName + linkType `o` |

**PageName in Set Variables (pageload rules):** built as `{metric_name} Page` unless eVars/data elements map page name from the data layer path (`build_set_variables_tracker_properties`).

**Pageload rule without Send Beacon:** On full deploy when Global Page Rule exists, pageload **metric** rules may only append to a list (`append-to-list`) — the **global** rule sends the actual page beacon. See Module 4.

## Backend handling

| File | Entry point |
|------|-------------|
| `adobe_launch_rule_components.py` | `build_rule_component_payloads`, `build_send_beacon_settings` |
| `autotag_main.py` | `create_rules`, `create_rule_components`, `refresh_rule_components` |

Delegate IDs are fixed Adobe extension contracts (instance-agnostic):

- `gcoe-adobe-client-data-layer::events::datalayer-push`
- `adobe-analytics::actions::set-variables`
- `adobe-analytics::actions::send-beacon`
- `adobe-analytics::actions::clear-variables`

## Real-time usage example

After deploy, a rule for metric “Page Load” with `datalayer_event_name: pageLoad` fires when:

```javascript
adobeDataLayer.push({ event: "pageLoad", pageInfo: { name: "Contact Us - Xera Bank" } });
```

Launch runs Set Variables → Send Beacon → browser requests `https://<tracking-host>/b/ss/<rsid>/...`.

---

# Module 4: Global Page Rule vs Heal-Only Deploy

## What it does

Controls **which rule** sends the baseline page-view beacon.

## Two modes

| Mode | When | Page beacon sender |
|------|------|-------------------|
| **Full deploy** | New property; `skip_global_rule = false` | **Global Page View Rule** + pageload metrics may use append-to-list only |
| **Heal on existing property** | `skip_global_rule = true` | Global rule **not** created; each **pageload metric** must include its own Send Beacon |

## Functionality flow — full deploy

```text
create_global_page_view_rule
    → eventKey = "Global Page Load" (fixed string in current implementation)
    → Send Beacon type page
    +
Pageload metric rules
    → may NOT include Send Beacon (rely on global baseline)
```

## Functionality flow — heal deploy

```text
skip_global_rule = true
    → no global rule
    → pageload metrics MUST have Send Beacon (rule_requires_send_beacon returns true)
    → if no pageload metric in scoped goals → no page beacon path
```

## Configuration

| Flag | Set where | Effect |
|------|-----------|--------|
| `skip_global_rule` | `execute_implementation` when `is_heal_deploy and existing_property_id` | Skips global rule |
| `reuse_launch_entities` | Same condition | Reuse property; refresh rule components |

## Backend handling

- `rule_requires_send_beacon` in `adobe_launch_rule_components.py`
- `create_global_page_view_rule` in `autotag_main.py`

## Real-time usage example

**Mismatch scenario (common):**

- Site pushes `event: "pageLoad"`
- Global rule listens for `eventKey: "Global Page Load"`
- Heal on existing property skipped global rule
- Define Goals has no pageload metric with `datalayer_event_name: pageLoad`

**Result:** Data layer looks correct; **no** `/b/ss/` call.

**Instance-agnostic fix:** Pick **one** event name in Define Goals and align **both** the website push and Launch `eventKey` to that exact string. Add a pageload metric if heal deploy skips the global rule.

---

# Module 5: Library Publish & Environment Alignment

## What it does

Rules exist in Adobe Launch but do not run on the site until a **library is built and published** to the environment whose embed URL is on the page.

## Functionality flow

```text
Rules + data elements created in Reactor
    → Library build (development / staging / production)
    → Publish to environment
    → embed script URL on site must match that environment
```

## Operations

1. Note the script on the page: `launch-<id>-development.min.js` → requires **Development** publish.
2. After Auto-Heal, confirm library build succeeded (Module 5 gate in deploy pipeline).
3. Re-open the site with cache disabled and verify new library timestamp.

## Configuration

| Field | Storage | Purpose |
|-------|---------|---------|
| `environment_stage` | `autotag` / configure record | Target publish environment |
| `report_suite_dev` / `_staging` / `_prod` | `AutotagDB` | RSID per environment |

## Backend handling

- `publish_launch_library_to_staging` (and environment-specific publish helpers) in `autotag_main.py`
- Deploy fails closed if publish cannot complete — no “assume live” fallback

## Real-time usage example

Site embed:

```html
<script src="https://assets.adobedtm.com/.../launch-7f68937d2e8f-development.min.js" async></script>
```

Operator must publish to **Development**. Publishing only to Staging leaves Development embed without the new rules.

---

# Module 6: Browser Runtime (Tracker & Beacon)

## What it does

Executes Launch rules and sends Analytics hits.

## Functionality flow

```text
Launch script loads → _satellite available
    → Analytics extension configures tracker → window.s
    → Rule fires on data layer event
    → Send Beacon serializes variables → HTTP request to /b/ss/<rsid>/
```

## Signals operators can check (any instance)

| Signal | Healthy | Problem |
|--------|---------|---------|
| `window._satellite` | defined | Launch not loaded |
| `window.s` | object with `account` / `pageName` | RSID not configured or tracker not initialized |
| `window.AppMeasurement` | defined (class) | Library chunk loaded; **does not** alone mean tracking works |
| Network: `/b/ss/` | at least one hit on page load | Rule / RSID / event key failure |

## Configuration

- Adobe Analytics extension in Launch: **report suite(s)** for the active environment.
- No RSID → tracker may not initialize → **zero beacons** even when data layer is correct.

## Backend handling

Audit engine polls JS objects after navigation (`advanced_analytics_audit_engine._detect_adobe_analytics`):

- `hasSatellite`, `hasS`, `hasAppMeasurement`

These are **diagnostic**, not pass/fail for PageName. Pass/fail uses network beacons.

## Real-time usage example

Browser DevTools → Network → filter `b/ss`:

```text
https://<host>/b/ss/exampleresdev/...?pageName=Contact%20Us%20-%20Xera%20Bank&...
```

That URL is what Module 7 searches for.

---

# Module 7: Audit — PageName Detection

## What it does

Runs automated browser session, captures Adobe Analytics requests, and sets scenario **`pagename_detection`**.

## Functionality flow

```text
Playwright navigates to URL
    → listen all network requests
    → collect URLs containing path segment /b/ss/
    → parse query/body for keys pageName or gn
    → scenario PASS if at least one unique pageName found
```

## Operations

| Phase | Timing (approx.) | Purpose |
|-------|------------------|---------|
| post-navigation | wait up to 4s for beacon | catch early page hits |
| post-interactions | scroll / click simulation + wait | catch lazy tags (not substitute for missing page load) |

## Configuration

| Scenario ID | Title | PASS condition |
|-------------|-------|----------------|
| `pagename_detection` | PageName Detection and Validation | ≥1 pageName in `/b/ss/` beacons |
| `adobe_analytics_beacons` | Adobe Analytics Beacons Detection | ≥1 `/b/ss/` hit |
| `rsid_detection` | RSID Detection | RSID present in beacon path |

**Coupling:** If `adobe_analytics_beacons` fails, `pagename_detection` will almost always fail too.

## Backend handling

| File | Responsibility |
|------|----------------|
| `advanced_analytics_audit_engine.py` | Network listener, `_generate_scenario_results`, pagename dedupe |
| `comprehensive_audit_service.py` | Multi-URL orchestration, weighted health score |

PageName extraction uses **query key names** (`pageName`, `gn`) via structured parsing (`parse_qs` / key checks) — not domain-specific logic.

## Real-time usage example

Audit log lines:

```text
Adobe Analytics beacons (/b/ss/): 0 found
PageNames found: 0 - []
```

Interpretation: **no beacon**, not “wrong pageName format.” Fix Modules 2–6 first.

---

# Module 8: Auto-Heal Selection & Infrastructure Scenarios

## What it does

Maps failed audit rows to deploy actions.

## Scenario classes

| Class | Examples | Heal needs Launch rules from metrics? |
|-------|----------|--------------------------------------|
| **Infrastructure** | `pagename_detection`, `rsid_detection`, `adobe_analytics_beacons` | **Not always** — see below |
| **Interaction** | `button_click_tracking`, `form_tracking_*` | **Yes** — metric with matching trigger + `datalayer_event_name` |
| **Form phased** | `form_tracking_1_formStart` | **Yes** — parsed from `scenario_id` structure |

## Functionality flow

```text
User selects FAIL row pagename_detection
    → heal_selection_requires_tracking_rules
        → if ONLY infrastructure scenario_ids → may return false
    → heal may recommend data layer / library work
    → does NOT automatically add pageload metric or global rule
```

Infrastructure heal row matching (`heal_row_matches_metric`):

- For `pagename_detection`, matches metrics where `has_pageload_trigger` is true.
- If no pageload metric exists in goals → **no rule** to deploy for that row.

## Configuration

Mappings live in `heal_interaction_mappings` (seed defaults in `heal_interaction_defaults.py`):

- `pagename_detection` → issue type **Library validation** → interaction **Page Load**

`Page Load` is **not** in `interaction_requires_rules` the same way Click/Form are — infrastructure heals are treated differently.

## Backend handling

| File | Role |
|------|------|
| `adobe_heal_scenario_registry.py` | `heal_selection_requires_tracking_rules`, `derive_interaction_type` |
| `adobe_heal_plan.py` | `build_adobe_deploy_plan`, scoped goals |
| `adobe_heal_metrics.py` | Metric ↔ heal row matching |

## Real-time usage example

Operator heals **only** `pagename_detection`:

1. Platform may surface “add data layer” guidance.
2. Operator adds `adobeDataLayer.push({ event: "pageLoad", ... })` on site.
3. Re-audit still fails because **Module 6** never sent `/b/ss/`.

**Instance-agnostic fix:** For infrastructure failures, run heal that includes a **pageload metric** (or full deploy with global rule), publish library, **and** align website event name — then verify beacons.

---

# Module 9: Audit Persistence & Reporting

## What it does

Stores audit outcomes for UI, Excel export, and re-audit dialogs.

## Functionality flow

```text
Engine produces scenario_results[]
    → comprehensive_audit_service aggregates
    → AnalyticsPresenceAuditDB row + AnalyticsPresenceScenarioDB rows
    → WebSocket live updates during run
```

## Operations

| UI need | Where to look |
|---------|----------------|
| Per-page URL | `technical_details.requested_urls`, scenario `source_url` |
| Top-level audit URL | `analytics_presence_audits.url` (often project entry URL) |
| PageName failure text | scenario `pagename_detection` → details + recommendation |

## Configuration

Only **FAIL** and **WARN** scenarios are persisted to `analytics_presence_scenarios` (plus a small allowlist such as scroll depth).

## Backend handling

| File | Role |
|------|------|
| `comprehensive_audit_service._save_audit_data` | Merge scenarios; store technical_details |
| `base_routes.run_analytics_presence_audit` | Creates RUNNING row with `requested_urls` |
| `audit_issue_counting.py` | Groups issues by `source_url` |

## Real-time usage example

Single-URL audit of `https://example.com/contact.html`:

- `technical_details.requested_urls`: `["https://example.com/contact.html"]`
- `analytics_presence_audits.url` may still show `https://example.com/` (project base)

Use **requested_urls** and **source_url** for per-page drill-down, not only the top-level `url` column.

---

# Module 10: Failure Modes & Instance-Agnostic Fixes

## Symptom → root cause → fix

| Symptom | Likely broken module | Root cause (plain English) | Fix (contract-level, any instance) |
|---------|----------------------|----------------------------|----------------------------------|
| Data layer has `pageLoad`; audit says “No PageName in beacons” | 6, 7 | No `/b/ss/` hit | Configure RSID; deploy + publish rule; verify Network tab |
| `hasAppMeasurement: true`, `s: false` | 6 | Tracker not initialized | Set report suite on Analytics extension for active environment |
| Pushes present; rules never fire | 1, 2, 3 | `event` string ≠ Launch `eventKey` | Set `datalayer_event_name` in Define Goals; match site push exactly |
| Heal done; still no beacon | 4, 8 | Heal on existing property skipped global rule; no pageload metric | Add pageload metric with Send Beacon path or full deploy with global rule |
| Rules in Launch; site unchanged | 5 | Library not published to matching environment | Publish to same stage as embed (`development` / `staging` / `production`) |
| Beacon fires; wrong pageName | 2, 3 | pageName from metric label, not data layer path | Add dimension + data element for `pageInfo.name`; map eVar / pageName in Set Variables |
| `rsid_detection` fails with PageName | 6 | Same as no beacon | Fix RSID in extension before PageName can pass |

## What **not** to do (per platform design)

| Anti-pattern | Why |
|--------------|-----|
| Hardcode event names per customer in backend | Breaks multi-instance; use Define Goals |
| Auto-map `pageLoad` ↔ `Global Page Load` silently | Violates exact `eventKey` contract |
| Pass PageName audit by reading `adobeDataLayer` only | Hides broken Launch / RSID / publish |
| Default missing `datalayer_event_name` to pageload | Creates wrong rules for click metrics |
| Publish to staging while site uses development embed | Rules never run |

## Recommended verification checklist (any site)

1. **Define Goals:** pageload metric exists; `datalayer_event_name` filled; trigger type is a known page-load label.
2. **Website:** push uses that exact `event` string on `adobeDataLayer`.
3. **Launch:** rule event key matches; Send Beacon present; RSID set.
4. **Publish:** library built for the environment on the page.
5. **Browser:** `/b/ss/` appears with `pageName=`.
6. **Re-audit:** `pagename_detection` and `adobe_analytics_beacons` pass together.

---

## Glossary

| Term | Meaning |
|------|---------|
| **Data layer push** | `adobeDataLayer.push({ event, ... })` on the site |
| **eventKey** | Launch Client Data Layer listener — must equal `datalayer_event_name` |
| **Beacon** | HTTP call to `/b/ss/<rsid>/…` (Adobe Analytics hit) |
| **pageName** | Analytics variable carried on the beacon URL or POST body |
| **RSID** | Report suite ID in the beacon path |
| **Infrastructure scenario** | Audit check about library/beacon presence (`pagename_detection`, etc.) |
| **skip_global_rule** | Heal mode that requires pageload metrics to send their own page beacon |

---

## Document review notes

| Area | Status |
|------|--------|
| Instance-agnostic | Uses contracts, scenario IDs, delegate IDs, alias tables — no per-domain logic |
| No silent fallbacks | Aligns with `adobe_trigger_types` and heal validation behavior |
| Simple English | Each module states purpose → flow → ops → config → backend → example |
| Known platform gaps (for future work) | Global rule fixed event name vs Define Goals; infrastructure heal vs beacon requirement; audit `url` column vs `requested_urls`; Launch detection should use structural signals (`_satellite`, script host) rather than brittle script filename parsing |

---

**End of document**
