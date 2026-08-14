# Adobe Launch Auto-Heal — Integrity & Analytics Modules

**Version:** 1.0.0  
**Date:** 2026-06-16  
**Scope:** `adobe_launch` Auto-Heal only  
**Parent:** [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) · [Adobe-Launch-Heal-Deploy-Modules.md](./Adobe-Launch-Heal-Deploy-Modules.md) · [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md)

This document separates Adobe Launch Auto-Heal **integrity and analytics guarantees** into **fourteen independent modules**. Each module can be read, implemented, tested, and operated on its own. All behavior is **instance-agnostic**: decisions come from Define Goals contracts, structured audit scenario identity (`scenario_id`, `row_key`, `category`, `source_url`), connected Launch property metadata, and live Reactor API payloads — never from per-customer URL patterns, domain regex, or hardcoded site assumptions.

**No silent fallback:** When a module’s prerequisites cannot be satisfied, the flow **stops with an explicit error**. The product does not substitute generic rules, alternate properties, guessed data-element tokens, or full-catalog deploy when scoped heal is requested.

---

## Design principles (all modules)

| Principle | Meaning |
|-----------|---------|
| **Contract-driven deploy** | Rules, data elements, and beacon shape are derived from Define Goals fields: `datalayer_event_name`, `event_trigger_type`, `event_id`, `data_layer_path`, dimension eVars. Missing contract fields block deploy. |
| **Structured scenario identity** | Audit rows are keyed by `scenario_id`, `row_key`, `category`, and `source_url`. Form heals use `form_tracking_{index}_{phase}` from `adobe_heal_scenario_registry.py` — not free-text metric name matching. |
| **Reactor descriptor constants** | Send Beacon = `adobe-analytics::actions::send-beacon`. Set Variables = `adobe-analytics::actions::set-variables`. These are Adobe extension contracts, not instance strings. |
| **Trigger-type branching only** | `beacon_type` (`page` vs `link`) is chosen from `event_trigger_type` via pageload label normalization (`is_pageload_trigger`). No per-property URL overrides. |
| **Relationship-driven publish** | Library resources and extension revisions are resolved from Reactor `relationships.extension`, `dirty`, `revision_number`, and revisions list — not hardcoded extension ids. |
| **Fail closed** | Invalid RSID, missing data element reference, incomplete variable mapping, or failed beacon proof → deploy or verification fails. No “best effort” publish. |
| **Manifest auditability** | Every entity created or updated during heal is recorded in `deploy_manifest` for rollback, inspection, and doc-to-code alignment. |

---

## End-to-end integrity flow

```text
User selects FAIL/WARN audit rows
        ↓
Module 2  — RSID validation (pre-deploy gate)
Module 10 — Host validation (pre-deploy gate)
Module 11 — Environment consistency (pre-deploy gate)
        ↓
Module 1  — Send Beacon rule component assembly
Module 6  — Data element dependency validation
Module 8  — Analytics variable mapping validation
        ↓
Module 9  — Safe rule update (transactional refresh)
        ↓
Module 3  — Extension revision upstream skip
Module 12 — Library resource deduplication
Module 5  — Library publish to staging
        ↓
Module 4  — Runtime Send Beacon verification (/b/ss/)
Module 5b — Data layer runtime validation
Module 7  — Event trigger / data-layer push validation
        ↓
Module 13 — Analytics collection proof layer
Module 14 — Manifest + documentation alignment
```

```mermaid
flowchart TB
  subgraph PreDeploy [Pre-Deploy Gates]
    M2[Module 2 RSID]
    M10[Module 10 Host]
    M11[Module 11 Env Consistency]
  end
  subgraph Deploy [Deploy Assembly]
    M1[Module 1 Send Beacon]
    M6[Module 6 DE Dependencies]
    M8[Module 8 Variable Mapping]
    M9[Module 9 Safe Rule Update]
  end
  subgraph Publish [Publish]
    M3[Module 3 Extension Upstream]
    M12[Module 12 Dedup]
    M5[Module 5 Library Publish]
  end
  subgraph Verify [Post-Deploy Proof]
    M4[Module 4 Beacon Network]
    M5b[Module 5 Data Layer Runtime]
    M7[Module 7 Event Trigger]
    M13[Module 13 Analytics Proof]
    M14[Module 14 Manifest Alignment]
  end
  PreDeploy --> Deploy --> Publish --> Verify
```

---

## Module index

| # | Module | Responsibility | Status | Key entry points |
|---|--------|----------------|--------|------------------|
| **1** | [Send Beacon Auto-Heal](#module-1-send-beacon-auto-heal) | Materialize Event → Set Variables → Send Beacon → Clear Variables on interaction rules | **Implemented** (interaction rules) | `build_rule_component_payloads`, `create_rule_components` |
| **2** | [RSID Validation](#module-2-rsid-validation) | Verify dev/stage/prod report suites exist and are accessible before deploy | **Gap** | `execute_implementation`, `trigger_adobe_implementation` |
| **3** | [Extension Revision Upstream Skip](#module-3-extension-revision-upstream-skip) | Skip extension revisions already in publishing baseline | **Partial** | `launch_extension_revision_is_upstream_baseline`, `prepare_launch_resources_for_library` |
| **4** | [Runtime Send Beacon Verification](#module-4-runtime-send-beacon-verification) | Prove `/b/ss/` request after interaction | **Gap** (Reactor-only check exists) | `verify_heal_rules_send_beacon_components`, `runAdobePostHealVerification` |
| **5** | [Data Layer Runtime Validation](#module-5-data-layer-runtime-validation) | Prove site pushes configured `datalayer_event_name` at runtime | **Gap** | `audit-adobe-heal-validation.ts`, verification audit engine |
| **6** | [Data Element Dependency Validation](#module-6-data-element-dependency-validation) | Validate all `%DE%` tokens resolve before publish | **Gap** | `build_set_variables_tracker_properties`, `create_data_elements` |
| **7** | [Event Trigger Validation](#module-7-event-trigger-validation) | Prove interaction causes data-layer event (not DOM selector regex) | **Gap** | Client Data Layer event contract + verification audit |
| **8** | [Analytics Variable Mapping Validation](#module-8-analytics-variable-mapping-validation) | Validate eVars, events, props completeness before publish | **Partial** | `validate_rules_send_beacon_readiness` |
| **9** | [Safe Rule Update](#module-9-safe-rule-update) | Transactional rule component refresh without corrupting existing rules | **Gap** | `refresh_rule_components`, `create_rule_components` |
| **10** | [Host Validation](#module-10-host-validation) | Validate dev/staging hosts before library build | **Partial** | `validate_launch_publish_readiness`, `verify_launch_heal_publish_readiness` |
| **11** | [Environment Consistency Validation](#module-11-environment-consistency-validation) | Compare dev / staging / prod configuration | **Gap** | `list_property_environments`, extension inventory |
| **12** | [Duplicate Library Resource Detection](#module-12-duplicate-library-resource-detection) | Deduplicate rules, data elements, extension revisions in library | **Partial** | `merge_launch_library_resource_ids`, `seen_extension_revisions` |
| **13** | [Analytics Collection Proof](#module-13-analytics-collection-proof) | Audit PASS is insufficient — require beacon + variables proof | **Gap** | `runAdobePostHealVerification`, Module 4 + 5 + 8 |
| **14** | [Manifest & Doc Alignment](#module-14-manifest--documentation-alignment) | Store rule component chain in manifest; preview before deploy | **Partial** | `adobe_deploy_manifest.py`, `/adobe/heal/send-beacon-preview` |

---

# Module 1: Send Beacon Auto-Heal

## 1.1 Purpose

Guarantee that every **interaction heal** (form, CTA, scroll, etc.) produces a complete Adobe Analytics action chain in Reactor:

```text
Event (Data Layer Push)
  → Set Variables (order 0)
  → Send Beacon (order 1)
  → Clear Variables (order 2)
```

Without Send Beacon, Set Variables never reaches Adobe Analytics (`/b/ss/<rsid>/...`).

## 1.2 Functionality flow

```mermaid
flowchart TB
  A[extract_rules from scoped Define Goals] --> B{is_pageload_trigger?}
  B -->|no — interaction| C[beacon_type: link + link_settings]
  B -->|yes — pageload| D[beacon_type: page — append-to-list path]
  C --> E[build_rule_component_payloads]
  E --> F[POST event + set-variables + send-beacon + clear-variables]
  D --> G[POST event + set-variables + append-to-list]
  F --> H[verify_heal_rules_send_beacon_components]
```

### Call stack

```
execute_implementation  (autotag_main.py)
  └─ extract_rules(deploy_xdr_config)
  └─ validate_rules_send_beacon_readiness(rules_to_create)
  └─ create_rules(..., skip_global_rule=True, reuse_existing=True)
       └─ create_rule_components / refresh_rule_components
            └─ build_rule_component_payloads  (adobe_launch_rule_components.py)
  └─ verify_heal_rules_send_beacon_components  (interaction rules only)
```

## 1.3 Operations

| Operation | Actor | Description |
|-----------|-------|-------------|
| **Rule intent extraction** | `AutotagService.extract_rules` | One rule per metric event; sets `beacon_type`, `link_settings`, `associated_evars` |
| **Pageload detection** | `is_pageload_trigger` | Normalizes `event_trigger_type` label (whitespace/underscore/hyphen) and compares to `pageload` |
| **Component assembly** | `build_rule_component_payloads` | Ordered Reactor POST payloads with Adobe delegate descriptor ids |
| **Heal reuse** | `refresh_rule_components` | Replace all components on name-matched existing rule |
| **Post-create proof** | `verify_heal_rules_send_beacon_components` | GET rule components; validate Send Beacon chain in Reactor |

## 1.4 Configurations

| Field | Source | Effect |
|-------|--------|--------|
| `event_trigger_type` | Define Goals event | Non-pageload → `beacon_type: link`, `linkType: o` |
| `datalayer_event_name` | Define Goals event | Event component `eventKey` |
| `event_id` + `event_name` | Define Goals event | Set Variables `events` entry |
| `dimensions[].evars[]` | Define Goals KPI | Set Variables `eVars` via data element tokens |
| `skip_global_rule` | Heal deploy (`True`) | Module 4 global page rule not created during heal |

### Interaction vs pageload rule matrix

| Rule source | Send Beacon in rule? | Notes |
|-------------|---------------------|-------|
| Non-pageload interaction heal | **Yes** — order 1 | Primary heal path |
| Pageload metric rule from XDR | **No** — append-to-list at order 1 | Requires existing page beacon baseline on property |
| Global Page Rule (full deploy) | **Yes** — order 0, `type: page` | Not invoked when `skip_global_rule=True` |

## 1.5 Backend handling

### Gates (deploy stops)

| Condition | Error |
|-----------|-------|
| Interaction rule missing `beacon_type` | `validate_rules_send_beacon_readiness` |
| Interaction rule missing `datalayer_event_name` | `validate_rules_send_beacon_readiness` |
| Interaction rule has `event_name` but no `event_id` | `validate_rules_send_beacon_readiness` |
| Component POST fails | `ValueError` from `create_rule_components` |
| Reactor rule missing Send Beacon after create | `verify_heal_rules_send_beacon_components` raises HTTP 500 |

### Send Beacon settings (interaction)

```json
{
  "type": "link",
  "linkName": "<metric_name from Define Goals>",
  "linkType": "o"
}
```

## 1.6 Real-time usage examples

### Example A — Form start heal

| Step | Result |
|------|--------|
| User selects `form_tracking_1_formStart` FAIL row | Heal scoped to form start metric |
| `extract_rules` | `beacon_type: link`, `event_datalayer_name: formStart` |
| Reactor rule components | Event → Set Variables → Send Beacon → Clear Variables |
| User focuses form field | Site pushes `formStart` → `/b/ss/` with `events=` |

### Example B — Pageload metric in heal selection

| Step | Result |
|------|--------|
| `event_trigger_type: Pageload` | Rule gets append-to-list, not Send Beacon |
| `skip_global_rule: True` | No global page rule created |
| **Risk** | Page beacon may not exist unless property already has baseline |
| **Required action** | Use non-pageload trigger for interaction heals, or ensure property page baseline exists before heal |

### Example C — Empty report suite IDs

| Step | Result |
|------|--------|
| All RSID fields empty | `skip_adobe_analytics=True` — rule creation skipped entirely |
| **Required action** | Configure dev/stage/prod RSIDs before Analytics heal (Module 2) |

---

# Module 2: RSID Validation

## 2.1 Purpose

Verify that **development**, **staging**, and **production** report suite IDs configured in Auto-Tag exist in Adobe Analytics and are accessible to the connected IMS org **before** rules and Send Beacon actions are deployed.

## 2.2 Functionality flow

```mermaid
flowchart TB
  A[trigger_adobe_implementation] --> B[Load report_suite_dev/staging/prod from schema]
  B --> C{Any RSID empty?}
  C -->|all empty| D[Block Analytics heal — explicit error]
  C -->|values present| E[Adobe Analytics / Admin API lookup per RSID]
  E --> F{All exist + accessible?}
  F -->|no| G[HTTP 400 — deploy blocked]
  F -->|yes| H[Continue to execute_implementation]
```

## 2.3 Operations

| Operation | Actor | Description |
|-----------|-------|-------------|
| **Load RSIDs** | `AutotagConfigureDB.auto_tag_schema_details` | `report_suite_dev`, `report_suite_staging`, `report_suite_prod` |
| **Validate existence** | Backend (to implement) | Query Analytics report suite metadata per RSID |
| **Validate access** | Backend (to implement) | Confirm IMS org / company can use each suite |
| **Block deploy** | `trigger_adobe_implementation` | Return explicit error listing invalid RSIDs |

## 2.4 Configurations

| Configuration | Storage | Required for Analytics heal |
|---------------|---------|----------------------------|
| `report_suite_dev` | `auto_tag_schema_details` | Yes — written to Analytics extension `development` |
| `report_suite_staging` | `auto_tag_schema_details` | Yes — written to Analytics extension `staging` |
| `report_suite_prod` | `auto_tag_schema_details` | Yes — written to Analytics extension `production` |

**Instance-agnostic rule:** Validation uses the **configured RSID strings** and **IMS org from saved credentials** — not property name, domain, or industry.

## 2.5 Backend handling

### Current state

| Behavior | Location |
|----------|----------|
| RSIDs stored and passed to extension install | `autotag_routes.py`, `execute_implementation` |
| Empty RSIDs → skip all Launch rules | `skip_adobe_analytics` in `autotag_main.py` |
| No API check that RSID exists | **Gap** |

### Required handling (no fallback)

```text
FOR each configured RSID in (dev, staging, prod):
  IF RSID string is empty AND heal requires Analytics rules:
    STOP — "Report suite ID required for <environment>"
  IF Adobe API returns not found or no access:
    STOP — "Report suite '<rsid>' is invalid or not accessible for IMS org <ims_org>"
```

Do **not** substitute a default RSID, skip invalid suites, or route to Web SDK when Analytics heal was requested.

## 2.6 Real-time usage examples

### Example A — Valid RSIDs

| Input | Result |
|-------|--------|
| `report_suite_staging: mycompany-dev` | API confirms suite exists |
| Deploy proceeds | Send Beacon targets `mycompany-dev` in staging embed |

### Example B — Typo RSID

| Input | Result |
|-------|--------|
| `report_suite_prod: test123` | Analytics API: suite not found |
| Deploy blocked at trigger | Error: `test123` does not exist — fix Auto-Tag configuration |

### Example C — Heal requested with empty RSIDs

| Input | Result |
|-------|--------|
| All RSID fields empty | Explicit error: Analytics heal requires report suite configuration |
| No silent Web SDK path | User must configure RSIDs or select AEP heal scope |

---

# Module 3: Extension Revision Upstream Skip

## 3.1 Purpose

Prevent library build failure when Reactor rejects duplicate extension revisions:

```text
EXxxxx revision N is already upstream
```

Skip extension revisions that are already in the publishing baseline; include only extensions with unpublished changes required by healed rules and data elements.

## 3.2 Functionality flow

```mermaid
flowchart TB
  A[publish_launch_library_to_staging] --> B[prepare_launch_resources_for_library]
  B --> C[Revise dirty rules + data elements]
  C --> D[collect_launch_resource_extension_dependency_ids]
  D --> E{launch_extension_revision_is_upstream_baseline?}
  E -->|yes| F[Skip — log and continue]
  E -->|no| G[resolve_launch_library_revision_id]
  G --> H[Add to prepared extensions — dedupe by revision id]
```

## 3.3 Operations

| Operation | Description |
|-----------|-------------|
| **Pending change detection** | `launch_resource_has_pending_publish_changes` uses `dirty`, `revision_number`, existing revisions list |
| **Upstream baseline check** | `launch_extension_revision_is_upstream_baseline` — clean head with revision_number > 0 |
| **Dependency collection** | `collect_launch_resource_extension_dependency_ids` from Reactor `relationships.extension` on rules/DEs |
| **Dedup** | `seen_extension_revisions` set before appending to library |

## 3.4 Configurations

| Input | Source | Use |
|-------|--------|-----|
| Extension head `dirty` | Reactor GET extension | Determines if revision needed |
| Extension `revision_number` | Reactor attributes | Distinguishes upstream baseline vs reset head |
| Rule/DE extension relationships | Reactor GET rule/data_element | Which extensions must be in library |

**Instance-agnostic:** Extension ids come from **live Reactor relationships** on the connected property — never from a static map keyed by customer name.

## 3.5 Backend handling

### Current implementation

| Function | File |
|----------|------|
| `launch_extension_revision_is_upstream_baseline` | `autotag_main.py` |
| `prepare_launch_resources_for_library` | `autotag_main.py` |
| Tests | `test_adobe_launch_library.py` |

### Remaining risk cases

| Case | Required handling |
|------|-------------------|
| Extension head `dirty: false`, `revision_number: 0`, but revision chain exists | Use `existing_revisions` from Reactor — do not treat as brand-new |
| Extension included from multiple dependency paths | Final dedupe via `seen_extension_revisions` (Module 12) |
| Build still fails with upstream error | Parse `extract_launch_build_failure_details`; surface in `library_build` step |

## 3.6 Real-time usage examples

### Example A — Analytics extension already published

| Reactor state | Action |
|---------------|--------|
| Adobe Analytics ext: `dirty: false`, `revision_number: 1` | Skipped — already upstream |
| Only new rule revision added to library | Build succeeds |

### Example B — Client Data Layer extension has unpublished edit

| Reactor state | Action |
|---------------|--------|
| CDL ext: `dirty: true` | `resolve_launch_library_revision_id` — include in library |
| New form rule depends on CDL | Build includes matching extension revision |

### Example C — Build failure despite skip logic

| Symptom | Action |
|---------|--------|
| `EX… at revision 1 is already upstream` in build errors | Inspect `prepare_launch_resources_for_library` logs for extension id |
| Fix | Ensure upstream check runs on **resolved revision id** before `add_resources_to_launch_library` |

---

# Module 4: Runtime Send Beacon Verification

## 4.1 Purpose

Prove that after heal deploy and library publish, the browser **actually sends** an Adobe Analytics beacon (`/b/ss/<rsid>/...`) when the user performs the healed interaction.

Reactor structure verification (`verify_heal_rules_send_beacon_components`) proves the rule **exists in Launch** — not that data was **collected**.

## 4.2 Functionality flow

```mermaid
flowchart TB
  A[Library published to staging] --> B[Load healed URL with staging embed]
  B --> C[Perform interaction from scenario contract]
  C --> D[Capture network requests]
  D --> E{Any URL path contains /b/ss/?}
  E -->|no| F[Verification FAILED — no beacon]
  E -->|yes| G[Parse query: events=, vN=, pe=]
  G --> H{Matches Define Goals event_id + eVars?}
  H -->|no| I[Verification PARTIAL — incomplete payload]
  H -->|yes| J[Verification PASSED]
```

## 4.3 Operations

| Operation | Status | Description |
|-----------|--------|-------------|
| **Reactor component inspection** | Implemented | `verify_heal_rules_send_beacon_components` after step 4 |
| **Post-heal re-audit** | Implemented | `runAdobePostHealVerification` — scenario PASS/FAIL only |
| **Network `/b/ss/` capture** | **Gap** | Headless browser or HAR capture during verification audit |
| **Payload assertion** | **Gap** | Compare `events=` and `vN=` to scoped Define Goals contract |

## 4.4 Configurations

| Configuration | Source | Use in verification |
|---------------|--------|---------------------|
| `event_id` | Define Goals | Expected in `events=` query param |
| `associated_evars` | Define Goals + data elements | Expected `v1=`, `v10=`, etc. |
| `beacon_type` | Rule intent | Link beacon → `pe=lnk_o` in payload |
| Healed `source_url` | Audit row | Page to load for verification |
| Staging embed URL | `environment_details` from deploy | Correct Launch library on page |

## 4.5 Backend handling

### Current state

| Layer | Proves |
|-------|--------|
| `verify_heal_rules_send_beacon_components` | Send Beacon component exists in Reactor with correct settings |
| `runAdobePostHealVerification` | Audit scenario status delta |
| Neither | Analytics server received hit |

### Required handling (instance-agnostic)

```text
FOR each healed row in heal_context.heal_rows:
  LOAD source_url from audit evidence
  TRIGGER interaction type from scenario_id + deriveInteractionType (registry)
  WAIT for network idle
  ASSERT at least one request matches path segment "/b/ss/"
  ASSERT request query contains configured event_id from matched Define Goals metric
  FOR each eVar in metric contract with data_layer_path:
    ASSERT corresponding vN= present OR explicit failure with eVar name
  IF any assertion fails:
    verificationStatus = "failed" — do not mark heal verified
```

Use **scenario registry + Define Goals contract** to know what interaction to simulate — not CSS selectors or URL regex per customer.

## 4.6 Real-time usage examples

### Example A — CTA click heal verified end-to-end

| Check | Before | After |
|-------|--------|-------|
| Reactor Send Beacon component | absent | present |
| Audit `button_tracking_summary` | FAIL | PASS |
| Network `/b/ss/` on click | absent | present with `events=event5` |

### Example B — Rule exists, no beacon

| Check | Result |
|-------|--------|
| Reactor inspection | Send Beacon present |
| Library build | skipped — `no_publishable_changes` |
| Network after click | no `/b/ss/` |
| **Verdict** | Verification **failed** — publish gate did not update embed |

### Example C — Beacon without eVar

| Check | Result |
|-------|--------|
| `/b/ss/` present | `events=event10` |
| `v1=` empty | Module 6 DE resolution or Module 5 data layer push failure |
| **Verdict** | Verification **partial** — event tracked, dimension missing |

---

# Module 5: Data Layer Runtime Validation

## 5.1 Purpose

Prove the **live website** pushes the configured `datalayer_event_name` and data layer values when the user performs the healed interaction — not only that Define Goals contains the field.

## 5.2 Functionality flow

```mermaid
flowchart TB
  A[Prerequisite: data_layer_values_missing check] --> B[Static contract check in Define Goals]
  B --> C[Deploy completes]
  C --> D[Verification audit loads healed URL]
  D --> E[Observe client data layer / adobeDataLayer pushes]
  E --> F{Push contains datalayer_event_name?}
  F -->|no| G[FAIL — site never emits event]
  F -->|yes| H{Paths from data_layer_path present at push time?}
  H -->|no| I[FAIL — values missing at runtime]
  H -->|yes| J[PASS — data layer contract satisfied]
```

## 5.3 Operations

| Operation | Status | Description |
|-----------|--------|-------------|
| **Static contract check** | Implemented | `metricHasHealableDataLayerContract`, `data_layer_values_missing` blocker |
| **Runtime push observation** | **Gap** | Verification audit must capture data layer pushes during interaction |
| **Path value assertion** | **Gap** | Compare push payload to `data_layer_path` from Define Goals |

## 5.4 Configurations

| Field | Source | Runtime check |
|-------|--------|---------------|
| `datalayer_event_name` | Define Goals event | Must appear as `event` key in push payload |
| `data_layer_path` | Define Goals dimension eVar | Dot-path must resolve to non-empty value at push time |
| `scenario_id` | Audit row | Determines which interaction to perform |

## 5.5 Backend handling

### Current prerequisite (frontend)

`audit-adobe-heal-validation.ts` blocks heal when selected rows require a data-layer contract but Define Goals lack `datalayer_event_name` or paths. This is **configuration** validation only.

### Required runtime handling

```text
DURING verification audit for healed URL:
  REGISTER listener on client data layer extension key (from property config)
  PERFORM interaction from scenario registry (form focus, CTA click, etc.)
  ON datalayer-push event:
    IF eventKey != metric.datalayer_event_name: FAIL
    FOR each path in metric.data_layer_paths:
      IF resolved value is empty: FAIL with path in error message
```

**No fallback:** Do not assume page-level variables, substitute static strings, or skip eVars when paths are empty.

## 5.6 Real-time usage examples

### Example A — Configured but never pushed

| Define Goals | Site behavior | Result |
|--------------|---------------|--------|
| `datalayer_event_name: formStart` | No push on form focus | Runtime validation **FAIL** |
| Prerequisite check | Passed (field exists in goals) | Deploy may succeed but verification must fail |

### Example B — Push with missing dimension path

| Define Goals | Site push | Result |
|--------------|-----------|--------|
| `data_layer_path: ["form", "name"]` | `{ event: "formStart" }` only | **FAIL** — `form.name` not in payload |

### Example C — Successful push

| Site push | Result |
|-----------|--------|
| `{ event: "formStart", form: { name: "Apply" } }` | Runtime validation **PASS** |

---

# Module 6: Data Element Dependency Validation

## 6.1 Purpose

Ensure every data element token referenced in Set Variables (`%<data_element_name>%`) exists in Launch **before** publish. Prevent rules that publish with broken eVar references.

## 6.2 Functionality flow

```mermaid
flowchart TB
  A[extract_data_elements] --> B[data_elements_map built]
  B --> C[build_set_variables_tracker_properties]
  C --> D{Every associated eVar has map entry?}
  D -->|no — current| E[eVar silently omitted]
  D -->|no — required| F[STOP — deploy blocked]
  D -->|yes| G[Include %DE% token in Set Variables]
  G --> H[Pre-publish scan all %...% in component settings]
  H --> I[Confirm each DE exists in Reactor or manifest]
```

## 6.3 Operations

| Operation | Status | Description |
|-----------|--------|-------------|
| **DE creation** | Implemented | `create_data_elements` with `reuse_existing=True` |
| **Map build** | Implemented | `evar_name_key → full Launch data element name` |
| **Silent omission** | Current behavior | Missing map entry → eVar excluded from Set Variables |
| **Pre-publish validation** | **Gap** | Scan tokens; fail if any unresolved |

## 6.4 Configurations

| Configuration | Required |
|---------------|----------|
| `data_layer_path` on each eVar | Drives data element creation |
| `evar_name` on dimension | Key in `data_elements_map` |
| Data element naming convention | `generate_data_element_name` from scope + dimension |

## 6.5 Backend handling

### Required validation (no fallback)

```text
FOR each rule in rules_to_create:
  FOR each eVar in rule.associated_evars:
  IF data_elements_map[eVar.name] is missing:
    STOP — "Rule '<name>' requires data element for <eVar.name> — create DE or fix data_layer_path"
  BUILD set-variables payload
  FOR each token matching %...% in settings JSON:
    IF token not in created_or_existing_de_names:
      STOP — "Unresolved data element reference <token>"
```

Do **not** omit eVars, substitute literal values, or publish with partial mapping.

## 6.6 Real-time usage examples

### Example A — Missing DE

| Rule | Set Variables | Result |
|------|---------------|--------|
| `eVar1 = %DE_Form_Name%` | `DE_Form_Name` not created | Deploy **blocked** before Reactor POST |

### Example B — Complete mapping

| eVar | Data element | Set Variables |
|------|--------------|---------------|
| `eVar10` | `03|Global|FormName` | `%03|Global|FormName%` | Deploy proceeds |

---

# Module 7: Event Trigger Validation

## 7.1 Purpose

Prove the healed interaction causes the **Client Data Layer event** to fire. Heal rules listen for `datalayer-push` with `eventKey = datalayer_event_name` — not DOM selectors.

This module validates the **event contract chain**: user action → site code pushes event → Launch rule fires.

## 7.2 Functionality flow

```mermaid
flowchart TB
  A[deriveInteractionType from scenario_id] --> B[Map to expected datalayer_event_name]
  B --> C[Verification: perform interaction type]
  C --> D[Observe data layer push with eventKey]
  D --> E{eventKey matches contract?}
  E -->|no| F[FAIL — rule will never fire]
  E -->|yes| G[PASS — trigger chain valid]
```

## 7.3 Operations

| Operation | Description |
|-----------|-------------|
| **Interaction type derivation** | `deriveInteractionType(scenario_id, category, scenario_title)` — registry-driven |
| **Event key binding** | Rule event component `eventKey` = `datalayer_event_name` |
| **Runtime proof** | Same observation as Module 5 — push must occur on interaction |

**Not in scope:** Per-site CSS selector validation (`#submitBtn` vs `#applyBtn`). That is application code responsibility surfaced by Modules 5 and 7 together.

## 7.4 Configurations

| Configuration | Source |
|---------------|--------|
| `scenario_id` | Audit engine (e.g. `form_tracking_1_formStart`) |
| `datalayer_event_name` | Define Goals matched metric |
| `event_trigger_type` | Define Goals (determines beacon type only) |

## 7.5 Backend handling

### Instance-agnostic interaction map

| `deriveInteractionType` | Verification action |
|-------------------------|---------------------|
| `Form` | Focus or interact with form identified in audit evidence |
| `Click` | Activate CTA identified in audit evidence |
| `Scroll` | Scroll to milestone from scenario contract |

Evidence comes from **audit row `details` / `evidence`** for that `source_url` — not hardcoded selectors.

### Required gate

```text
IF verification performs interaction AND no datalayer-push with expected eventKey within timeout:
  FAIL — "Event '<datalayer_event_name>' did not fire on <source_url> for scenario <scenario_id>"
```

## 7.6 Real-time usage examples

### Example A — Wrong site code

| Expected | Actual | Result |
|----------|--------|--------|
| `formStart` on focus | Never pushed | Rule never fires — verification **FAIL** |

### Example B — Correct chain

| User action | Site push | Launch rule |
|-------------|-----------|-------------|
| Form focus | `event: formStart` | Fires → Send Beacon |

---

# Module 8: Analytics Variable Mapping Validation

## 8.1 Purpose

Validate completeness of **eVars**, **events**, and **props** mapping in Set Variables before publish — not only that Send Beacon exists.

## 8.2 Functionality flow

```mermaid
flowchart TB
  A[Scoped Define Goals metric] --> B[extract_rules + associated_evars]
  B --> C[validate_rules_send_beacon_readiness]
  C --> D[validate_analytics_mapping_completeness — to implement]
  D --> E{All contract fields mapped?}
  E -->|no| F[HTTP 400 — mapping incomplete]
  E -->|yes| G[create_rule_components]
```

## 8.3 Operations

| Check | Status | Validates |
|-------|--------|-----------|
| `beacon_type` present | Implemented | `validate_rules_send_beacon_readiness` |
| `datalayer_event_name` present | Implemented | Same |
| `event_id` when `event_name` set | Implemented | Same |
| All `associated_evars` in Set Variables | **Gap** | Each eVar with `data_layer_path` must appear in `trackerProperties.eVars` |
| Props mapping | **Gap** | If metric defines props, must be in trackerProperties |
| Events array format | Partial | `event_id: event_name` format required |

## 8.4 Configurations

| Define Goals field | Set Variables destination |
|--------------------|---------------------------|
| `event_id` + `event_name` | `trackerProperties.events[]` |
| `evar_name` + `data_layer_path` | `trackerProperties.eVars[]` with `%DE%` token |
| Prop definitions (if any) | `trackerProperties.props[]` |

## 8.5 Backend handling

### Required validation

```text
FOR each interaction rule:
  ASSERT trackerProperties.events contains entry built from event_id + event_name
  FOR each associated_evar with non-empty data_layer_path:
    ASSERT eVar appears in trackerProperties.eVars with non-empty %DE% value
  IF metric contract defines props:
    FOR each prop:
      ASSERT prop appears in trackerProperties.props
  IF any assertion fails:
    HTTP 400 — list missing mappings by rule name and variable name
```

## 8.6 Real-time usage examples

### Example A — Event without eVar

| Beacon | Payload | Verdict |
|--------|---------|---------|
| `/b/ss/` sent | `events=event10`, no `v1=` | Mapping validation should have **blocked** deploy |

### Example B — Complete mapping

| Set Variables | Beacon query |
|---------------|--------------|
| `eVar10` + `event5` | `events=event5` + `v10=ProductName` |

---

# Module 9: Safe Rule Update

## 9.1 Purpose

When `reuse_existing=True`, updating a rule must not leave a **broken partial rule** if component recreation fails mid-way.

## 9.2 Functionality flow

### Current (risky) flow

```mermaid
flowchart TB
  A[find_property_resource_by_name] --> B[GET all rule_components]
  B --> C[DELETE each component]
  C --> D[create_rule_components]
  D --> E{All POSTs succeed?}
  E -->|no| F[RULE CORRUPTED — missing components]
  E -->|yes| G[Rule complete]
```

### Required (safe) flow

```mermaid
flowchart TB
  A[find existing rule] --> B[Build new component payloads in memory]
  B --> C[validate_rule_components_have_send_beacon on payloads]
  C --> D[POST all new components with new orders]
  D --> E{All succeed?}
  E -->|yes| F[DELETE old components]
  E -->|no| G[DELETE new partial components — old rule unchanged]
  F --> H[Rule updated atomically]
```

## 9.3 Operations

| Operation | Current | Required |
|-----------|---------|----------|
| `refresh_rule_components` | Delete-all then create | Create-then-delete or temp-rule swap |
| Failure on Send Beacon POST | Rule left without actions | Roll back new components; preserve old |
| `fail_on_rule_error` | Stops loop on create failure | Must also restore on refresh failure |

## 9.4 Configurations

| Flag | Heal value |
|------|------------|
| `reuse_existing` | `True` |
| `fail_on_rule_error` | `True` on heal |

## 9.5 Backend handling

### Required pattern (instance-agnostic)

```text
ON refresh_rule_components(rule_id):
  old_component_ids = list existing
  new_component_ids = []
  TRY:
    FOR each payload in build_rule_component_payloads(...):
      response = POST rule_component
      new_component_ids.append(response.id)
    validate_rule_components_have_send_beacon(new components)
    FOR each id in old_component_ids:
      DELETE rule_component/id
  CATCH:
    FOR each id in new_component_ids:
      DELETE rule_component/id
    RE-RAISE error — rule unchanged from pre-heal state
```

## 9.6 Real-time usage examples

### Example A — Send Beacon POST fails mid-refresh

| Step | Current risk | Required result |
|------|--------------|-----------------|
| Delete old components | Done | Not until new chain validated |
| Set Variables POST OK | Done | — |
| Send Beacon POST fails | Rule has only Set Variables | Old chain restored; explicit error |

---

# Module 10: Host Validation

## 10.1 Purpose

Fail fast when **development** or **staging** Launch environments cannot accept a library build — before Reactor surfaces Akamai/SFTP errors during compile.

## 10.2 Functionality flow

```mermaid
flowchart TB
  A[trigger_adobe_implementation] --> B[verify_launch_heal_publish_readiness]
  B --> C[list_property_environments]
  C --> D[validate_launch_publish_readiness]
  D --> E{dev + staging exist with host id?}
  E -->|no| F[HTTP 400 — explicit host error]
  E -->|yes| G[Deploy continues]
  G --> H[publish_launch_library_to_staging — re-check]
```

## 10.3 Operations

| Operation | Status | Description |
|-----------|--------|-------------|
| **Environment exists** | Implemented | `find_launch_environment_payload` for development + staging |
| **Host id assigned** | Implemented | `launch_environment_host_id` non-empty |
| **Host health / expiry** | **Gap** | Reactor host status not validated |
| **Pre-trigger check** | Implemented | `verify_launch_heal_publish_readiness` on trigger route |

## 10.4 Configurations

| Environment | Required for heal publish |
|-------------|--------------------------|
| `development` | Yes — dev library build |
| `staging` | Yes — staging build + embed update |
| `production` | Not required for heal publish target (staging embed) |

## 10.5 Backend handling

### Current `validate_launch_publish_readiness`

```text
FOR stage IN (development, staging):
  IF environment missing: STOP
  IF environment has no host id: STOP with environment display name
```

### Extended validation (to implement)

```text
FOR each required environment:
  GET host resource from Reactor using host relationship id
  IF host status indicates invalid or unavailable: STOP
  INCLUDE host name and environment name in error — from Reactor attributes only
```

## 10.6 Real-time usage examples

### Example A — Staging environment without host

| State | Result |
|-------|--------|
| Staging env exists, `host` relationship empty | Trigger blocked: assign host in Adobe Tags |

### Example B — Valid configuration

| State | Result |
|-------|--------|
| Dev + staging each have Akamai host id | `verify_launch_heal_publish_readiness` passes |

---

# Module 11: Environment Consistency Validation

## 11.1 Purpose

Compare **development**, **staging**, and **production** Launch environments on the connected property for configuration drift before heal publish — preventing “dev works, staging fails” outcomes.

## 11.2 Functionality flow

```mermaid
flowchart TB
  A[list_property_environments] --> B[Load extension inventory per property]
  B --> C[Compare extension package versions across env baselines]
  C --> D[Compare host assignments dev vs staging vs prod]
  D --> E{Drift detected?}
  E -->|yes| F[HTTP 400 — list differences from Reactor data]
  E -->|no| G[Proceed to publish]
```

## 11.3 Operations

| Comparison | Source | Instance-agnostic |
|------------|--------|-----------------|
| Extension versions | Reactor GET property extensions | Package `name` + `version` attributes |
| Host ids per environment | Reactor GET environment → host relationship | Id comparison only |
| Published library state | Reactor GET environment published libraries | Optional warning |

## 11.4 Configurations

No per-customer thresholds. Drift = **any difference** in extension version or host assignment between environments on the **same property id**.

## 11.5 Backend handling

### Required validation

```text
extensions = list_extensions(property_id)
FOR each extension package name:
  RECORD version from Reactor attributes
IF staging library build requires extension revision incompatible with prod baseline:
  STOP — report extension name and versions from Reactor
COMPARE host ids on dev, staging, prod environments:
  IF prod host differs from staging and heal targets staging embed:
    WARN or STOP based on product policy — surface host names from Reactor
```

## 11.6 Real-time usage examples

### Example A — Extension version drift

| Environment | Analytics extension version |
|-------------|----------------------------|
| Dev baseline | 1.9.3 |
| Staging baseline | 1.8.0 |
| Result | Consistency check **FAIL** — align versions in Adobe Tags |

### Example B — Consistent property

| Check | Result |
|-------|--------|
| Same extension versions on all envs | Proceed to Module 5 publish |

---

# Module 12: Duplicate Library Resource Detection

## 12.1 Purpose

Ensure each rule, data element, and extension revision id appears **once** in the library resource list before `add_resources_to_launch_library`.

## 12.2 Functionality flow

```mermaid
flowchart TB
  A[collect_deploy_run_resource_ids] --> B[manifest_deploy_resource_ids]
  B --> C[merge_launch_library_resource_ids]
  C --> D[prepare_launch_resources_for_library]
  D --> E[seen_extension_revisions dedupe]
  E --> F[final dedupe pass — all resource types]
  F --> G[add_resources_to_launch_library]
```

## 12.3 Operations

| Operation | Status | Description |
|-----------|--------|-------------|
| `merge_launch_library_resource_ids` | Implemented | Union with per-type `seen` set |
| `seen_extension_revisions` | Implemented | In `prepare_launch_resources_for_library` |
| Final dedupe before library POST | **Recommended** | Apply `set()` per `LAUNCH_LIBRARY_RESOURCE_TYPES` |

## 12.4 Configurations

| Source | May contribute duplicate ids |
|--------|------------------------------|
| Current deploy `rules_results` | Rule ids |
| `deploy_manifest` created/updated buckets | Same rule ids on re-heal |
| Extension dependency scan | Extension head + revision ids |

## 12.5 Backend handling

```text
merged = merge_launch_library_resource_ids(deploy_ids, manifest_ids)
prepared = prepare_launch_resources_for_library(merged)
FOR each resource_type:
  prepared[resource_type] = unique ordered list (set dedupe, preserve first-seen order)
LOG skipped duplicate ids at INFO for debugging
```

## 12.6 Real-time usage examples

### Example A — Re-heal same rule

| Input | Without dedupe | With dedupe |
|-------|----------------|-------------|
| Rule `RL123` in deploy + manifest | Twice in library POST | Once |

### Example B — Shared Analytics extension

| Input | Result |
|-------|--------|
| Two rules depend on same extension revision | `seen_extension_revisions` includes revision once |

---

# Module 13: Analytics Collection Proof

## 13.1 Purpose

Define the **success criteria** for heal verification. Audit PASS alone is insufficient. Full proof requires Modules 4, 5, and 8 evidence combined.

## 13.2 Functionality flow

```mermaid
flowchart TB
  A[Deploy + library publish complete] --> B[Layer 1: Reactor structure]
  B --> C[Layer 2: Data layer runtime — Module 5]
  C --> D[Layer 3: Network beacon — Module 4]
  D --> E[Layer 4: Payload mapping — Module 8]
  E --> F[Layer 5: Audit scenario delta]
  F --> G{All layers pass?}
  G -->|yes| H[heal verificationStatus: verified]
  G -->|no| I[heal verificationStatus: failed or partial]
```

## 13.3 Operations

| Layer | Proves | Status |
|-------|--------|--------|
| 1 — Reactor | Send Beacon component exists | Implemented |
| 2 — Data layer | Site pushes configured event + paths | Gap |
| 3 — Network | `/b/ss/` request sent | Gap |
| 4 — Payload | `events=` and `vN=` match contract | Gap |
| 5 — Audit | Scenario FAIL→PASS | Implemented |

## 13.4 Configurations

| Output field | Storage |
|--------------|---------|
| `verificationStatus` | `audit-heal-records` per `row_key` |
| `send_beacon_verification` | Implementation step 4 result |
| `library_build` | Step 6 result — must succeed before runtime layers |

### Verification status rules (required)

| Condition | Status |
|-----------|--------|
| All layers pass | `verified` |
| Audit improved but no `/b/ss/` | `failed` |
| `/b/ss/` but missing eVars | `partial` |
| Library build failed | `failed` — no runtime layers attempted |

## 13.5 Backend handling

Extend `runAdobePostHealVerification` or add `runAdobeAnalyticsHealProof` that orchestrates layers 2–4 using the same scoped metric contract as deploy — keyed by `scenario_id` + matched Define Goals metric from `find_matching_metric_for_row`.

## 13.6 Real-time usage examples

### Example A — Full proof

| Layer | Result |
|-------|--------|
| Reactor Send Beacon | present |
| Data layer `formStart` | pushed on focus |
| Network | `/b/ss/` with `events=event2` |
| Audit | `form_tracking_1_formStart` FAIL→PASS |
| **Status** | `verified` |

### Example B — Audit-only pass (insufficient)

| Layer | Result |
|-------|--------|
| Audit | PASS (Launch script detected) |
| Network | no `/b/ss/` on interaction |
| **Status** | `failed` — analytics not collected |

---

# Module 14: Manifest & Documentation Alignment

## 14.1 Purpose

Keep **deploy_manifest**, preview API, and published docs aligned with runtime behavior: every healed rule records its component chain, and operators can preview Send Beacon shape before deploy.

## 14.2 Functionality flow

```mermaid
flowchart TB
  A[User confirms heal] --> B[POST /adobe/heal/send-beacon-preview]
  B --> C[build_adobe_deploy_plan + extract_rules]
  C --> D[build_rule_component_payloads — in memory]
  D --> E[UI shows component chain per rule]
  E --> F[User proceeds → trigger-implementation]
  F --> G[create_rule_components]
  G --> H[record_rule_components in deploy_manifest]
```

## 14.3 Operations

| Operation | Status | Description |
|-----------|--------|-------------|
| `POST /adobe/heal/send-beacon-preview` | Implemented (backend) | Preview without Reactor calls |
| Frontend preview integration | **Gap** | Not called from heal confirm dialog |
| `deploy_manifest` rules only | Current | Stores rule id + name, not components |
| `record_rule_components` | **Gap** | Store delegate ids, orders, settings per rule |

## 14.4 Configurations

### Manifest extension (required shape)

```json
{
  "created": {
    "rules": [
      {
        "id": "RL...",
        "name": "02|Global|Click|Adobe Analytics|CTA Click",
        "scenario_id": "button_tracking_summary",
        "components": [
          {
            "delegate_descriptor_id": "gcoe-adobe-client-data-layer::events::datalayer-push",
            "order": null,
            "settings": { "eventKey": "ctaClick" }
          },
          {
            "delegate_descriptor_id": "adobe-analytics::actions::set-variables",
            "order": 0
          },
          {
            "delegate_descriptor_id": "adobe-analytics::actions::send-beacon",
            "order": 1,
            "settings": { "type": "link", "linkName": "CTA Click", "linkType": "o" }
          },
          {
            "delegate_descriptor_id": "adobe-analytics::actions::clear-variables",
            "order": 2
          }
        ]
      }
    ]
  }
}
```

## 14.5 Backend handling

```text
AFTER create_rule_components succeeds:
  inspection = inspect_rule_send_beacon_structure(components from Reactor GET)
  record_created_or_updated(manifest, rule, components=inspection)

BEFORE deploy (optional UI gate):
  preview = send-beacon-preview endpoint
  IF preview.ready is false: block confirm dialog
```

## 14.6 Real-time usage examples

### Example A — Preview before deploy

| UI shows | User action |
|----------|-------------|
| 3 rules, 3 with Send Beacon planned | Confirms deploy |
| 1 rule missing `event_id` | Blocked — fix Define Goals |

### Example B — Rollback inspection

| Operator | Action |
|----------|--------|
| Opens heal history | Manifest shows exact component chain that was deployed |
| Rollback | Deletes manifest-tracked rule ids |

---

## Cross-module dependency map

```mermaid
flowchart LR
  M2[2 RSID] --> M1[1 Send Beacon]
  M6[6 DE Deps] --> M1
  M8[8 Mapping] --> M1
  M1 --> M9[9 Safe Update]
  M9 --> M3[3 Extension Skip]
  M3 --> M12[12 Dedup]
  M10[10 Host] --> M5[5 Publish]
  M11[11 Env Consistency] --> M5
  M12 --> M5
  M5 --> M4[4 Beacon Network]
  M5 --> M5b[5 Data Layer]
  M4 --> M13[13 Analytics Proof]
  M5b --> M13
  M7[7 Event Trigger] --> M5b
  M1 --> M14[14 Manifest]
  M13 --> M14
```

| If this fails… | Symptom | Inspect module |
|----------------|---------|----------------|
| Module 2 | Rules skipped or beacon to invalid RSID | Auto-Tag RSID configuration |
| Module 6 | Empty `vN=` in beacon | Data elements + `data_layer_path` |
| Module 3 | Library build `already upstream` | Extension revision logs |
| Module 5 | Rule never fires | Site data layer implementation |
| Module 4 | No `/b/ss/` despite PASS audit | Module 5 publish + staging embed |
| Module 9 | Partial rule in Launch UI | Reactor rule components list |
| Module 13 | False positive heal success | Enable analytics proof layers |

---

## Implementation priority

| Priority | Modules | Rationale |
|----------|---------|-----------|
| **P0** | 1 (complete edge cases), 3, 4, 13 | Analytics data must reach Adobe |
| **P1** | 5, 6, 8, 2 | Contract completeness and RSID validity |
| **P2** | 9, 10 (extend), 11, 12, 14 | Operational safety and auditability |

---

## Related documents

| Document | Relationship |
|----------|--------------|
| [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) | Deep dive on Module 1 + publish + Reactor inspection |
| [Adobe-Launch-Heal-Deploy-Modules.md](./Adobe-Launch-Heal-Deploy-Modules.md) | Orchestration, library publish, audit verification |
| [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) | Product-level heal overview and prerequisites |

---

## Document review notes

| Area | Assessment |
|------|------------|
| **Instance-agnostic** | All modules use Define Goals contracts, `scenario_id` registry, and Reactor API fields — no per-customer URL regex or domain rules |
| **No fallback** | Each gap module specifies fail-closed behavior; current silent omissions (eVars, empty RSID skip) are documented as gaps to close |
| **Accuracy vs code** | Module 1, 3, 10, 12 reflect implemented code in `adobe_launch_rule_components.py` and `autotag_main.py`; Modules 2, 4, 5, 6, 7, 9, 11, 13 document required work |
| **Independence** | Each module has its own flow, operations, config, backend handling, and examples — can be implemented and tested separately |
| **Overlap intentional** | Modules 4, 5, 7, 13 share verification runtime but prove different claims; Module 6 feeds Module 8; Module 14 records output of Module 1 |
