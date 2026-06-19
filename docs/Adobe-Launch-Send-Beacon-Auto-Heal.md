# Adobe Launch Send Beacon — Auto-Heal Module Reference

**Version:** 1.0.0  
**Date:** 2026-06-16  
**Scope:** `adobe_launch` Auto-Heal only  
**Parent:** [Adobe-Launch-Heal-Deploy-Modules.md](./Adobe-Launch-Heal-Deploy-Modules.md) · [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md)

This document explains how **Send Beacon** fits into the Adobe Launch Auto-Heal pipeline. Send Beacon is the Adobe Analytics action that serializes `s.*` tracker variables into an HTTP request (`/b/ss/<rsid>/...`) and delivers it to Adobe Analytics. Without a published rule that includes Send Beacon, Set Variables alone never reaches the Analytics server.

All behavior described here is **instance-agnostic**: rule shape, beacon type, eVar bindings, and library publish decisions are derived from Define Goals contracts, structured audit scenario identity, and live Reactor API payloads — not from per-customer URL patterns, domain regex, or hardcoded site assumptions.

---

## Design principles

| Principle | Meaning for Send Beacon |
|-----------|-------------------------|
| **Contract-driven rules** | Every heal rule is built from Define Goals metrics that expose `datalayer_event_name`, `event_trigger_type`, `event_id`, and dimension `data_layer_path` values. Missing contract fields stop deploy with an explicit validation error. |
| **Structured scenario identity** | Audit rows are keyed by `scenario_id`, `row_key`, `category`, and `source_url` from the audit engine. Form heals use `form_tracking_{index}_{phase}` parsed by the scenario registry — not free-text metric name matching. |
| **Reactor descriptor constants** | Send Beacon is always `adobe-analytics::actions::send-beacon`. Set Variables is `adobe-analytics::actions::set-variables`. These delegate IDs are Adobe extension contracts, not instance-specific strings. |
| **Trigger-type branching only** | `beacon_type` (`page` vs `link`) is chosen from `event_trigger_type` via normalized pageload detection (`_is_pageload_trigger`). No per-property or per-URL overrides. |
| **No silent substitution** | If a data element cannot be resolved for an eVar, deploy does not invent a value. If library publish cannot complete, the rule never reaches the website embed. |
| **Publish before runtime** | Send Beacon executes in the browser only after Module 5 (library publish) succeeds. Deploy errors in library build occur **before** any beacon can fire on the live site. |

---

## End-to-end flow

```text
User selects FAIL/WARN audit rows
        ↓
Module 1 — Heal selection scopes Define Goals → rule intent (beacon_type, events, eVars)
        ↓
Module 2 — Data elements created/updated for dimension paths
        ↓
Module 3 — Rule components: Event → Set Variables → Send Beacon → Clear Variables
        ↓
Module 5 — Library build + publish to staging
        ↓
Website loads staging embed → rule fires on data layer push
        ↓
Send Beacon → GET https://<tracking-server>/b/ss/<rsid>/...
        ↓
Module 6 — Verification re-audit + optional DevTools b/ss check
```

```mermaid
flowchart TB
  subgraph M1 [Module 1 — Rule Intent]
    A[Heal selection] --> B[build_adobe_deploy_plan]
    B --> C[extract_rules]
  end
  subgraph M2 [Module 2 — Data Elements]
    C --> D[extract_data_elements]
    D --> E[data_elements_map]
  end
  subgraph M3 [Module 3 — Rule Components]
    E --> F[create_rule_components]
    F --> G[Set Variables]
    G --> H[Send Beacon]
    H --> I[Clear Variables]
  end
  subgraph M5 [Module 5 — Publish Gate]
    I --> J[publish_launch_library_to_staging]
    J --> K[Staging embed active]
  end
  subgraph M6 [Module 6 — Runtime]
    K --> L[Browser rule execution]
    L --> M["/b/ss/ request"]
    M --> N[Post-heal verification audit]
  end
```

---

## Module index

| # | Module | Responsibility | Key entry points |
|---|--------|----------------|------------------|
| **1** | [Heal Selection & Rule Intent](#module-1-heal-selection--rule-intent) | Scope goals; derive `beacon_type`, events, eVars per rule | `build_adobe_deploy_plan`, `extract_rules`, `validate_heal_deploy_project_data` |
| **2** | [Data Element Binding](#module-2-data-element-binding) | Resolve dimension paths → Launch data elements referenced by Set Variables | `extract_data_elements`, `create_data_elements`, `data_elements_map` |
| **3** | [Rule Component Assembly](#module-3-rule-component-assembly) | Create Event, Set Variables, Send Beacon, Clear Variables on Reactor | `create_rules`, `create_rule_components`, `refresh_rule_components` |
| **4** | [Global Page Rule](#module-4-global-page-rule-baseline-beacon) | Baseline page-view beacon path (full deploy only) | `create_global_page_view_rule` |
| **5** | [Library Publish Gate](#module-5-library-publish-gate) | Publish rules so Send Beacon exists in the embed script | `publish_launch_library_to_staging`, `prepare_launch_resources_for_library` |
| **6** | [Runtime Verification](#module-6-runtime-verification) | Confirm beacons after deploy | DevTools `b/ss` filter, `runAdobePostHealVerification` |
| **7** | [Rule JSON Inspection](#module-7-rule-json-inspection) | Validate generated rule structure before/after deploy | Reactor `GET /rules/{id}/rule_components` |

---

# Module 1: Heal Selection & Rule Intent

## 1.1 Purpose

Convert the user's heal selection and scoped Define Goals into a **rule intent object** that Module 3 will materialize as Reactor rule components, including the correct Send Beacon `type` (`page` or `link`).

## 1.2 Functionality flow

```mermaid
flowchart TB
  A[User selects rows] --> B[ensureProjectGoalsForAdobeHeal]
  B --> C[validateAdobeHealPrerequisites]
  C --> D[runAuditAutoHealDeploy]
  D --> E[build_adobe_deploy_plan]
  E --> F[validate_heal_deploy_project_data]
  F --> G[execute_implementation]
  G --> H[extract_rules scoped XDR]
  H --> I[Rule dict per metric event]
```

### Call stack

```
runAuditAutoHealDeploy  (audit-auto-heal-service.ts)
  └─ ensureProjectGoalsForAdobeHeal  (audit-heal-goals-resolver.ts)
  └─ POST /adobe/trigger-implementation
       └─ build_adobe_deploy_plan  (adobe_heal_plan.py)
       └─ validate_heal_deploy_project_data
       └─ execute_implementation  (autotag_main.py)
            └─ extract_rules(deploy_xdr_config)
```

## 1.3 Operations

| Operation | Actor | Description |
|-----------|-------|-------------|
| **Goal scoping** | Frontend + backend | `scope_project_data_for_heal` keeps metrics matching `scenario_ids` / `heal_rows` |
| **Deploy plan** | Backend | `build_adobe_deploy_plan` emits `actions[]` with `type: rule` entries and `library_build` |
| **Validation** | Backend | Rejects deploy when metrics lack events or `datalayer_event_name` |
| **Rule extraction** | `AutotagService.extract_rules` | One rule per metric event in scoped goals |
| **Beacon type resolution** | `extract_rules` | `event_trigger_type` → `beacon_type` + `link_settings` |

## 1.4 Configurations

### Inputs that determine Send Beacon shape

| Field | Source | Effect on beacon |
|-------|--------|------------------|
| `event_trigger_type` | Define Goals event | Pageload → `beacon_type: page`; all other triggers → `beacon_type: link` |
| `datalayer_event_name` | Define Goals event | Client Data Layer event `eventKey`; rule does not fire without site push |
| `event_id` + `event_name` | Define Goals event | Set Variables `events` array entry (`eventXX: Metric Name`) |
| `dimensions[].evars[]` | Define Goals KPI | Set Variables `eVars` list |
| `skip_global_rule` | Heal deploy flag (`True`) | Module 4 global page rule is not created during heal |

### Pageload detection (instance-agnostic)

`_is_pageload_trigger(trigger_type)` normalizes whitespace, underscores, and hyphens, then compares to `pageload`. Accepts labels such as `Pageload`, `Page Load`, and `page-load` from any Define Goals export. Non-pageload triggers (Click, focus, submit, Scroll, etc.) produce **link** beacons.

### Rule intent object (per extracted rule)

```json
{
  "name": "01|Global|Click|Adobe Analytics|Add To Cart",
  "trigger_type": "click",
  "metric_name": "Add To Cart",
  "event_name": "event5",
  "event_datalayer_name": "addToCart",
  "rule_type": "non_page_load",
  "beacon_type": "link",
  "link_settings": {
    "linkName": "Add To Cart",
    "linkType": "o"
  },
  "associated_evars": [
    {
      "name": "eVar10",
      "dimension_name": "Product",
      "data_layer_path": ["product", "name"]
    }
  ],
  "event_id": "event5"
}
```

## 1.5 Backend handling

### `validate_heal_deploy_project_data` gates

| Condition | Error (deploy stops) |
|-----------|----------------------|
| No goals in scoped data | No deployable metrics |
| Dimensions without metric events | Data elements alone do not create tracking rules |
| `count_heal_ready_rules == 0` | Missing `datalayer_event_name` on selected events |

### `extract_rules` beacon branch

```python
if _is_pageload_trigger(trigger_type):
    beacon_type = "page"
    link_settings = {}
else:
    beacon_type = "link"
    link_settings = {"linkName": metric_name, "linkType": "o"}
```

`linkType: "o"` is the Adobe Analytics custom link type for non-navigation interactions (CTA click, form interaction, etc.). It is applied uniformly for all non-pageload heals.

## 1.6 Real-time usage examples

### Example A — CTA click heal

| Step | Value |
|------|-------|
| Audit row | `scenario_id: button_tracking_summary`, URL `https://customer.com/pricing` |
| Define Goals | Metric "CTA Click", `event_trigger_type: Click`, `datalayer_event_name: ctaClick` |
| Rule intent | `beacon_type: link`, `linkName: CTA Click` |
| Expected runtime | `/b/ss/...` with `events=` and `pe=lnk_o` style link tracking params |

### Example B — Form start heal

| Step | Value |
|------|-------|
| Audit row | `form_tracking_1_formStart` |
| Define Goals | `datalayer_event_name: formStart`, trigger from form phase mapping |
| Rule intent | `beacon_type: link` (form phases are non-pageload) |
| Site prerequisite | Page must push `formStart` to client data layer when user focuses form |

### Example C — Blocked before rule extraction

| Step | Value |
|------|-------|
| Selection | Form heal rows selected |
| Define Goals | Dimension paths exist but no metric events |
| Result | `400` — "Data elements alone do not create tracking rules" |
| Send Beacon | Never created |

---

# Module 2: Data Element Binding

## 2.1 Purpose

Set Variables references Launch **data element** tokens (`%01|Global|FormName%`) for each eVar. Module 2 creates those data elements from Define Goals `data_layer_path` values before Module 3 wires them into the rule.

## 2.2 Functionality flow

```mermaid
flowchart LR
  A[Scoped goals dimensions] --> B[extract_data_elements]
  B --> C[create_data_elements reuse_existing]
  C --> D[data_elements_map]
  D --> E[Set Variables eVars value field]
```

## 2.3 Operations

| Operation | Description |
|-----------|-------------|
| **Path extraction** | Walk `goals → kpi_categories → kpis → dimensions → evars → data_layer_path` |
| **DE naming** | `{counter}|{scope}|{dimension_name}` per `generate_data_element_name` |
| **Reuse** | `reuse_existing=True` on heal — update in place when name matches |
| **Map build** | `data_elements_map[evar_name_key] → full Launch data element name` |

## 2.4 Configurations

| Configuration | Required for Send Beacon payload |
|---------------|----------------------------------|
| `data_layer_path` on each eVar | Data element reads client data layer at runtime |
| Client Data Layer extension | Installed in step 2 (`gcoe-adobe-client-data-layer`) |
| `datalayer_event_name` on event | Event component `eventKey` — separate from eVar paths |

## 2.5 Backend handling

Set Variables eVar binding in `create_rule_components`:

```python
evars_list.append({
    "name": evar_info["name"],
    "type": "value",
    "value": f"%{data_element_full_name}%"
})
```

**Instance-agnostic requirement:** `data_element_full_name` must exist in `data_elements_map`. If the map has no entry for an associated eVar, that eVar is omitted from `evar_settings` rather than substituting a guessed token.

At runtime, when Send Beacon fires:

```text
Before Send Beacon:
  s.eVar10 = <value from %01|Global|ButtonText% data element>
  s.events = "event5"

Send Beacon generates:
  .../b/ss/<rsid>/...?events=event5&v10=<resolved value>
```

## 2.6 Real-time usage examples

### Example — Two eVars on one CTA rule

| Define Goals | Data element | Set Variables token |
|--------------|--------------|---------------------|
| `eVar10` → `["cta", "label"]` | `03|Global|ButtonLabel` | `%03|Global|ButtonLabel%` |
| `eVar41` → `["page", "section"]` | `04|Global|PageSection` | `%04|Global|PageSection%` |

After deploy and data layer push, one Send Beacon carries both `v10=` and `v41=` query parameters.

---

# Module 3: Rule Component Assembly

## 3.1 Purpose

Materialize each rule intent as ordered Reactor **rule components**. For interaction heals (CTA, form, scroll, etc.), the action chain is:

```text
Event (Data Layer Push)
  → Set Variables (order 0)
  → Send Beacon (order 1)
  → Clear Variables (order 2)
```

Without the Send Beacon component, variables set in order 0 are never transmitted.

## 3.2 Functionality flow

```mermaid
flowchart TB
  A[create_rules] --> B{reuse_existing name match?}
  B -->|yes| C[refresh_rule_components]
  B -->|no| D[POST /rules]
  D --> E[create_rule_components]
  C --> E
  E --> F[POST event component]
  F --> G[POST set-variables]
  G --> H{pageload trigger?}
  H -->|no| I[POST send-beacon]
  I --> J[POST clear-variables]
  H -->|yes| K[POST append-to-list plugins action]
```

## 3.3 Operations

| Component | `delegate_descriptor_id` | Order (non-pageload) | Settings source |
|-----------|------------------------|----------------------|-----------------|
| **Event** | `gcoe-adobe-client-data-layer::events::datalayer-push` | (event slot) | `eventKey` = `datalayer_event_name` |
| **Set Variables** | `adobe-analytics::actions::set-variables` | 0 | `trackerProperties`: eVars, events, optional pageName |
| **Send Beacon** | `adobe-analytics::actions::send-beacon` | 1 | `type` + `link_settings` from rule intent |
| **Clear Variables** | `adobe-analytics::actions::clear-variables` | 2 | `{}` |

### Send Beacon settings payload (non-pageload)

```json
{
  "type": "link",
  "linkName": "Add To Cart",
  "linkType": "o"
}
```

### Send Beacon settings payload (pageload intent — see note)

```json
{
  "type": "page"
}
```

### Pageload XDR rules — important distinction

When `event_trigger_type` is pageload, `create_rule_components` adds **Common Analytics Plugins append-to-list** at order 1 instead of Send Beacon. Pageload metric rules accumulate `pageName` into `digitalData.page.pageInfo.pageName`; they rely on the **Global Page Rule** (Module 4) or an existing property baseline for the actual page beacon.

| Rule source | Send Beacon in rule? |
|-------------|---------------------|
| Non-pageload interaction heal (CTA, form, scroll) | **Yes** — order 1 |
| Pageload metric rule from XDR | **No** — append-to-list at order 1 |
| Global Page Rule (full deploy, not heal) | **Yes** — order 0, `type: page` |

Auto-Heal sets `skip_global_rule=True`, so heal batches targeting interaction scenarios should always include Send Beacon on those interaction rules.

## 3.4 Configurations

| Flag | Heal value | Effect |
|------|------------|--------|
| `skip_global_rule` | `True` | Module 4 not invoked |
| `reuse_existing` | `True` | Match rule by name; `refresh_rule_components` replaces all components |
| `deploy_manifest` | populated | Records created/updated rule ids for publish + rollback |

### Required extensions (step 2)

| Extension key | Used by |
|---------------|---------|
| `adobe-analytics` | Set Variables, Send Beacon, Clear Variables |
| `client-data-layer` | Event component |
| `common-analytics-plugins` | Pageload append-to-list only |

## 3.5 Backend handling

### `create_rule_components` sequence

```
POST /properties/{property_id}/rule_components  (event)
POST /properties/{property_id}/rule_components  (set-variables, order 0)
if non_pageload:
  POST ... (send-beacon, order 1)
  POST ... (clear-variables, order 2)
else:
  POST ... (initialize-apl append-to-list, order 1)
```

### Set Variables `trackerProperties` shape

```json
{
  "eVars": [
    { "name": "eVar10", "type": "value", "value": "%03|Global|ButtonLabel%" }
  ],
  "events": [
    { "name": "event5: Add To Cart" }
  ]
}
```

For pageload rules, `pageName` is also set: `"{metric_name} Page"`.

### `refresh_rule_components` (heal re-run)

1. `GET /rules/{rule_id}/rule_components`
2. `DELETE` each existing component
3. `create_rule_components` — full replacement ensures Send Beacon is present after definition changes

## 3.6 Real-time usage examples

### Example A — CTA rule after deploy (expected Reactor structure)

```text
Rule: 02|Global|Click|Adobe Analytics|CTA Click
 ├─ Event:      Data Layer Push  (eventKey: ctaClick)
 ├─ Action 0:   Set Variables    (eVar10, event5)
 ├─ Action 1:   Send Beacon      (type: link, linkName: CTA Click)
 └─ Action 2:   Clear Variables
```

### Example B — User clicks "Add to Cart"

```text
Site pushes client-data-layer event "addToCart"
  → Rule fires
  → Set Variables: eVar1 = Product Name, events = event5
  → Send Beacon (link)
  → GET https://<tracking-server>/b/ss/<rsid>/...?events=event5&v1=iPhone
  → Clear Variables
```

### Example C — Heal updates existing rule

| Step | Reactor action |
|------|----------------|
| `find_property_resource_by_name` | Locates `02|Global|Click|...` |
| `refresh_rule_components` | Deletes old components including any missing Send Beacon |
| `create_rule_components` | Recreates full chain with current eVar map |

---

# Module 4: Global Page Rule (Baseline Beacon)

## 4.1 Purpose

On **full** Auto-Tag deploy (not heal), create a property-wide page view rule that sends a **page** beacon when the global data layer page event fires.

## 4.2 Functionality flow

```text
create_rules (skip_global_rule=False)
  └─ create_global_page_view_rule
       ├─ Event: Data Layer Push (eventKey: Global Page Load)
       ├─ Send Beacon (type: page, order 0)
       └─ Clear Variables (order 1)
```

**Note:** No Set Variables action on the global rule — page variables come from other configuration or the Analytics extension defaults.

## 4.3 Heal behavior

| Deploy mode | `skip_global_rule` | Module 4 runs? |
|-------------|-------------------|----------------|
| Full XDR deploy | `False` | Yes |
| Auto-Heal | `True` | No — assumes property already has page tracking baseline |

Interaction heals depend on Module 3 Send Beacon on scoped rules, not Module 4.

## 4.4 Real-time usage example

Full deploy on a new property:

```text
Rule: Page View Rule Using API
 ├─ Event:     Data Layer Push (Global Page Load)
 ├─ Action 0:  Send Beacon (type: page)
 └─ Action 1:  Clear Variables
```

---

# Module 5: Library Publish Gate

## 5.1 Purpose

Rules and Send Beacon actions exist in Reactor immediately after Module 3, but the **website embed** does not include them until a library is built and published. Module 5 is the gate between "rule created in Launch UI/API" and "Send Beacon executes in the browser."

## 5.2 Functionality flow

```mermaid
flowchart TB
  A[create_rules completed] --> B[collect_deploy_run_resource_ids]
  B --> C[publish_launch_library_to_staging]
  C --> D[prepare_launch_resources_for_library]
  D --> E[add rules + DEs + extension revisions]
  E --> F[dev build → submit → staging build]
  F --> G{build status}
  G -->|succeeded| H[Staging embed updated]
  G -->|failed| I[Deploy error — Send Beacon never on site]
```

### Deploy failure boundary

```text
Library Build
  → Publish to Staging
  → Adobe Build Fails   ← error surfaces here
  → Rule with Send Beacon NOT in published embed
  → No /b/ss/ from healed rule
```

Common Reactor build errors that block Send Beacon:

| Error pattern | Meaning | Instance-agnostic handling |
|---------------|---------|--------------------------|
| `relies on a revision of the extension EX…` | Rule/DE revision references an extension revision not in the library | `collect_launch_resource_extension_dependency_ids` from Reactor relationships; include required extension revisions |
| `EX… at revision N is already upstream` | Extension revision already in publishing baseline — must not be re-added | `launch_extension_revision_is_upstream_baseline` skips inclusion |
| Compiler errors in `meta.status_details.errors` | Invalid rule component settings | Surfaced via `extract_launch_build_failure_details`; fix Define Goals or component payload |

Extension inclusion policy uses **only** Reactor `relationships.extension`, `dirty`, `revision_number`, and revisions list — no property-name or URL pattern matching.

## 5.3 Operations

| Operation | Send Beacon impact |
|-----------|-------------------|
| `revise_launch_resource` on rules | New rule revision must enter library |
| `collect_launch_resource_extension_dependency_ids` | Ensures Analytics extension revision matches rule components |
| `launch_extension_revision_is_upstream_baseline` | Prevents duplicate upstream extension revision (already upstream error) |
| `wait_for_launch_build` | Poll until succeeded or surface compiler errors |
| `skipped: no_publishable_changes` | No new library; existing published rules already on site |

## 5.4 Configurations

| Setting | Value (heal) |
|---------|--------------|
| Library name | `Auto Heal {YYYYMMDDHHMMSS}` UTC |
| Target environment | Staging (step 6) |
| `deploy_resource_ids` | Rule + data element ids from this heal run |
| `deploy_manifest` | Created/updated buckets for resource resolution |

## 5.5 Real-time usage examples

### Example A — Successful heal publish

| Step | Result |
|------|--------|
| Module 3 | Created rule `03|Global|Click|...` with Send Beacon |
| Module 5 | Library dev build OK → submit → staging build OK |
| Website | Staging embed URL updated |
| User action | Trigger CTA → `/b/ss/` appears in Network tab |

### Example B — Build fails before Send Beacon runs

| Step | Result |
|------|--------|
| Module 3 | Rule created in Reactor (draft/working copy) |
| Module 5 | `wait_for_launch_build` → `failed` |
| Error example | `EXaa3cf3dd4ea54aafaa5061292fc3c6bd at revision 1 is already upstream` |
| Runtime | Old embed still active — healed Send Beacon not executed |
| UI | `GtmDeployProgressDialog` shows `library_build` step error |
| Module 6 | Does not run |

### Example C — No publishable changes

| Step | Result |
|------|--------|
| Re-heal same rule | `reuse_existing` updates idempotent |
| Resource prep | `total_resources == 0` |
| Module 5 | `skipped: true` |
| Runtime | Previously published Send Beacon still active |

---

# Module 6: Runtime Verification

## 6.1 Purpose

Confirm that tracking improved after deploy. Two complementary checks:

1. **Product verification** — scoped re-audit via `runAdobePostHealVerification`
2. **Beacon-level check** — browser Network tab filtered to `b/ss`

## 6.2 Functionality flow

```mermaid
flowchart TB
  A[Deploy dialog onComplete] --> B[runAdobePostHealVerification]
  B --> C[Re-audit healed URLs]
  C --> D[Compare before/after scenario status]
  D --> E[Score delta banner]
  F[Manual DevTools] --> G[Filter Network: b/ss]
  G --> H[Trigger interaction]
  H --> I[Inspect query params]
```

## 6.3 Operations

| Operation | What it proves |
|-----------|----------------|
| `runAdobePostHealVerification` | Audit scenario PASS/FAIL changed for selected `row_keys` |
| `persistAdobeHealVerification` | Backend record of verification outcome |
| DevTools `b/ss` filter | Adobe Analytics actually received a hit from Send Beacon |
| Query param inspection | `events=`, `vN=` (eVars), `pageName=`, `pe=` (link type) |

## 6.4 Manual verification procedure

```text
1. Open healed page (staging embed if applicable)
2. F12 → Network tab
3. Filter: b/ss
4. Trigger the interaction (click CTA, start form, etc.)
5. Confirm request URL:
     https://<company>.sc.omtrdc.net/b/ss/<rsid>/...
6. Inspect payload:
     events=     → must include healed event id
     v10= etc.   → eVar values from data elements
     pe=lnk_o    → present for link beacons
```

## 6.5 Real-time usage examples

### Example A — CTA heal verified

| Check | Before | After |
|-------|--------|-------|
| Audit `button_tracking_summary` | FAIL | PASS |
| Network `b/ss` on click | absent | present with `events=event5` |
| Score delta | — | +N points (if audit returns score) |

### Example B — Deploy failed — no beacon to verify

| Check | Result |
|-------|--------|
| `library_build` step | FAILED |
| Network `b/ss` after interaction | unchanged from pre-heal |
| Verification | Not started (`onComplete` only on full success) |

---

# Module 7: Rule JSON Inspection

## 7.1 Purpose

Inspect the **generated rule structure** in Reactor to confirm Send Beacon is present with correct settings before relying on runtime verification. Use this when deploy succeeds but beacons look wrong.

## 7.2 Inspection flow

```text
1. Identify rule id from deploy_manifest or implementation step 4 output
2. GET /rules/{rule_id}/rule_components
3. For each component, read attributes.delegate_descriptor_id and attributes.settings
4. Confirm ordered action chain
```

## 7.3 Expected component checklist (interaction heal)

| # | `delegate_descriptor_id` | `name` | `order` |
|---|--------------------------|--------|---------|
| 1 | `gcoe-adobe-client-data-layer::events::datalayer-push` | `<metric_name>` | — |
| 2 | `adobe-analytics::actions::set-variables` | Set Variables | 0 |
| 3 | `adobe-analytics::actions::send-beacon` | send-beacon | 1 |
| 4 | `adobe-analytics::actions::clear-variables` | clear-variables | 2 |

### Send Beacon settings to verify

```json
{
  "type": "link",
  "linkName": "<metric_name from Define Goals>",
  "linkType": "o"
}
```

## 7.4 Diagnostic matrix

| Observed structure | Likely cause | Module to fix |
|--------------------|--------------|---------------|
| Event + Set Variables only (no Send Beacon) | Pageload trigger on interaction metric | Module 1 — correct `event_trigger_type` in Define Goals |
| Send Beacon present, no `/b/ss/` | Library not published or wrong embed env | Module 5 |
| Send Beacon present, `/b/ss/` without `events=` | Set Variables missing event in `trackerProperties` | Module 1 — `event_id` on Define Goals event |
| `/b/ss/` with empty `vN=` | Data element not resolving at runtime | Module 2 + site data layer push |
| Rule exists, build failed | Extension revision mismatch | Module 5 — extension dependency inclusion |

## 7.5 Real-time usage example

After heal deploy for `form_tracking_1_formStart`:

```bash
# Pseudocode — use Reactor API with IMS token from project config
GET https://reactor.adobe.io/rules/{RULE_ID}/rule_components
```

Expected `settings` on send-beacon component:

```json
{"type":"link","linkName":"Form Start","linkType":"o"}
```

---

## Cross-module dependency map

```mermaid
flowchart LR
  M1[Module 1<br/>Rule Intent] --> M2[Module 2<br/>Data Elements]
  M2 --> M3[Module 3<br/>Rule Components]
  M3 --> M5[Module 5<br/>Publish Gate]
  M5 --> M6[Module 6<br/>Verification]
  M3 --> M7[Module 7<br/>JSON Inspection]
  M4[Module 4<br/>Global Page] -.->|full deploy only| M5
```

| If this fails… | Send Beacon state | Next module to inspect |
|----------------|-------------------|------------------------|
| Module 1 validation | No rule created | Define Goals contract |
| Module 2 DE creation | Rule may lack eVar values in beacon | `data_layer_path` + Client Data Layer |
| Module 3 component POST | Partial rule in Reactor | Reactor error response |
| Module 5 library build | Rule not in embed | Build `status_details.errors` |
| Module 6 re-audit FAIL | Beacon may fire but audit criteria unmet | Site data layer + scenario evidence |

---

## Source file reference

| Concern | File |
|---------|------|
| Rule extraction + beacon type | `backend/autotag_main.py` — `extract_rules` |
| Rule component creation (Send Beacon) | `backend/services/adobe_launch_rule_components.py` |
| Rule component POST + heal verification | `backend/autotag_main.py` — `create_rule_components`, `verify_heal_rules_send_beacon_components` |
| Global page Send Beacon | `backend/autotag_main.py` — `create_global_page_view_rule` |
| Heal plan + validation | `backend/services/adobe_heal_plan.py` |
| Library publish gate | `backend/autotag_main.py` — `publish_launch_library_to_staging`, `prepare_launch_resources_for_library` |
| Extension upstream detection | `backend/autotag_main.py` — `launch_extension_revision_is_upstream_baseline` |
| Frontend deploy trigger | `frontend/lib/audit-auto-heal-service.ts` |
| Prerequisite validation | `frontend/lib/audit-adobe-heal-validation.ts` |
| Post-heal verification | `frontend/lib/audit-adobe-heal-verify.ts` |
| Deploy modules (publish detail) | `docs/Adobe-Launch-Heal-Deploy-Modules.md` |

---

## Document review (self-assessment)

### Coverage checklist

| Area | Status | Notes |
|------|--------|-------|
| Adobe Launch Send Beacon concept | Covered | End-to-end flow from user action to `/b/ss/` |
| Auto-Heal rule creation | Covered | Modules 1–3 with Reactor delegate IDs and order |
| Set Variables → Send Beacon data flow | Covered | Module 2 + Module 3 payload shapes |
| Library publish prerequisite | Covered | Module 5 + deploy failure boundary |
| `already upstream` build error | Covered | Module 5 — upstream baseline skip policy |
| Runtime `b/ss` verification | Covered | Module 6 manual procedure |
| Rule JSON inspection | Covered | Module 7 checklist |
| Instance-agnostic principles | Covered | No per-site regex; contract + Reactor relationship driven |
| No fallback paths documented | Covered | Explicit stop conditions; no substitute rules or guessed eVar tokens |
| Pageload vs interaction distinction | Covered | Module 3 table — pageload XDR rules omit Send Beacon |

### Gaps / follow-up (not in this doc)

| Item | Reason deferred |
|------|-----------------|
| AEP Web SDK `sendEvent` path | Out of scope — `adobe_launch` only |
| Production publish | Heal currently targets staging only (step 6) |
| Automated `b/ss` assertion in verification audit | Product uses scenario re-audit, not HAR beacon parsing today |

### Consistency with codebase (2026-06-16)

- `create_rule_components` creates Send Beacon for **non-pageload** rules only; pageload metric rules use append-to-list — documented in Module 3.
- Heal sets `skip_global_rule=True` — Module 4 excluded from heal path — matches `execute_implementation`.
- Extension upstream skip in `prepare_launch_resources_for_library` matches `launch_extension_revision_is_upstream_baseline` and explains the user's `already upstream` deploy error in Module 5 Example B.
