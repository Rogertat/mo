# Tracking Discovery & Blueprint Architecture — Technical Drill-Down

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Status:** Design specification (not yet implemented)  
**Audience:** Backend, frontend, product, and QA engineers  

> **Documentation suite:** For feature-by-feature specs, improved flow comparison, and the implementation playbook, start at **[tracking-discovery/README.md](./tracking-discovery/README.md)**.

**Related:** [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) · [Adobe-Heal-Industry-KPI-Matching-Guide.md](./Adobe-Heal-Industry-KPI-Matching-Guide.md) · [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) · [research1.md](./research1.md)

---

## Table of contents

| Section | Topic |
|---------|--------|
| 1 | [Problem statement](#1-problem-statement) |
| 2 | [What exists today vs what is missing](#2-what-exists-today-vs-what-is-missing) |
| 3 | [Target architecture](#3-target-architecture) |
| 4 | [Module A — Interaction Discovery Engine](#4-module-a--interaction-discovery-engine) |
| 5 | [Module B — Tracking Blueprint Registry](#5-module-b--tracking-blueprint-registry) |
| 6 | [Module C — Tracking Contract Generator](#6-module-c--tracking-contract-generator) |
| 7 | [Module D — Prescriptive audit comparison](#7-module-d--prescriptive-audit-comparison) |
| 8 | [Module E — Goal Generator](#8-module-e--goal-generator) |
| 9 | [Module F — Heal & deploy integration](#9-module-f--heal--deploy-integration) |
| 10 | [Data model & persistence](#10-data-model--persistence) |
| 11 | [API surface](#11-api-surface) |
| 12 | [End-to-end flows](#12-end-to-end-flows) |
| 13 | [Classification rules reference](#13-classification-rules-reference) |
| 14 | [Blueprint seed catalog (15 keys)](#14-blueprint-seed-catalog-15-keys) |
| 15 | [File map & integration points](#15-file-map--integration-points) |
| 16 | [Implementation phases](#16-implementation-phases) |
| 17 | [MVP vertical slice](#17-mvp-vertical-slice) |
| 18 | [Design constraints & prohibited patterns](#18-design-constraints--prohibited-patterns) |
| 19 | [Open questions](#19-open-questions) |

---

## 1. Problem statement

Accelerator XDR today operates as a **verification and repair** system:

```text
Website (tracking partially exists)
    → Audit (compare observed vs expected)
    → Find error (wrong eVar, missing beacon, wrong beacon type)
    → Heal (fix Adobe Launch / GTM from Define Goals)
    → Deploy
```

This works when the site already has a data layer, goals, and container rules — even if they are wrong.

It **does not** work on a greenfield site:

```text
Website (zero data layer, zero goals, zero rules)
    → Crawler finds <button>Apply Now</button>
    → Audit asks: which event? which eVar? which goal?
    → No answer → heal blocked → auto-select from industry KPIs fails
```

The missing capability is **prescriptive tracking**:

> Given only what the crawler discovered on the page, decide what tracking **should** exist — event name, data layer shape, dimensions, trigger type, beacon type — before audit comparison and heal deploy.

This document specifies the two new layers that close that gap:

1. **Interaction Discovery Engine** — DOM → classified interaction inventory  
2. **Tracking Blueprint Registry** — interaction subtype → platform tracking contract

---

## 2. What exists today vs what is missing

### 2.1 Existing capabilities (reuse, do not rebuild)

| Capability | Location | What it does | What it does **not** do |
|------------|----------|--------------|-------------------------|
| URL discovery | `services/url_crawler.py` → `crawl_page()` | Discovers page URLs from links | Does not inventory interactions |
| Interaction taxonomy | `audit_interaction_filter_keys` + `GET /api/audit/interaction-filters` | 15 subtype keys, engine gates, wizard scope | User-selected scope; not DOM-derived |
| Post-audit classification | `AuditInteractionFilters.resolve_filter_key()` in `audit_interaction_filter_mappings.py` | Maps `scenario_id` + `element_metadata` → `interaction_filter_key` | Runs **after** probe emits a scenario; does not prescribe contracts |
| DOM probes | `interaction_probes/`, `cta_tracking_engine.py` | Finds tel/WhatsApp links, buttons; clicks; counts beacons | Emits PASS/FAIL only; no tracking contract |
| Heal interaction bridge | `heal_interaction_mappings` | `scenario_id` → issue type → coarse interaction (`Click`, `Form`) | No event names, no datalayer roots |
| Industry goal auto-select | `frontend/lib/audit-heal-goals-resolver.ts` | Picks KPI metrics when saved goals miss heal rows | Requires pre-existing industry templates |
| Fallback site snippet | `buildDefaultTechnicalFixDataLayerObject()` in `audit-interaction-utils.ts` | Hardcoded `internalcampaignClick` for any `Click` | Not registry-driven; not subtype-specific |
| Adobe deploy | `autotag_main.py` → `extract_rules()` | Builds Launch rules from Define Goals contract | Cannot deploy without goals |

### 2.2 The gap (one sentence)

**Nobody owns the decision:** `Apply Now` button → `internalcampaignClick` + `internalCampaign.ctatext` + link beacon.

That decision is scattered across frontend fallback code, industry KPI rows, and implicit product convention. There is no central registry that audit, heal, goal generation, and site integration all read.

### 2.3 Terminology

| Term | Meaning |
|------|---------|
| **Discovered interaction** | A DOM element + page context found by the crawler/probes before any tracking is verified |
| **Interaction subtype** | Leaf taxonomy key: `cta`, `click_phone`, `hero_banner`, … (`interaction_filter_key`) |
| **Tracking blueprint** | Registry row: subtype → platform contract (event, datalayer root, fields, trigger, beacon) |
| **Tracking contract** | Resolved instance of a blueprint for one discovered element (filled field values) |
| **Prescriptive audit** | Compare **expected contract** (from blueprint) vs **observed** (network / data layer) |

---

## 3. Target architecture

### 3.1 Layered pipeline

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  EXISTING: URL Crawler (crawl_page)                                     │
│  Output: page URLs                                                      │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  NEW Module A: Interaction Discovery Engine                             │
│  Input: Playwright page per URL                                         │
│  Output: discovered_interactions[] (classified inventory)               │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  NEW Module B: Tracking Blueprint Registry (DB + API)                   │
│  Input: interaction_filter_key + audit_type (launch / gtm / aep_websdk)  │
│  Output: blueprint template per subtype                                 │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  NEW Module C: Tracking Contract Generator                              │
│  Input: discovered interaction + blueprint                              │
│  Output: tracking_contract (filled expected payload + deploy metadata)  │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  EXTENDED Module D: Prescriptive Audit                                  │
│  Compare contract vs observed DL + beacons                              │
│  Output: scenario rows with expected_contract + gap_reason              │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  NEW Module E: Goal Generator (when industry/saved goals missing)     │
│  Output: Define Goals metrics from contracts                            │
└───────────────────────────────────┬─────────────────────────────────────┘
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  EXISTING Module F: Heal + Deploy (autotag)                             │
│  Unchanged rule builder; consumes generated goals                       │
└─────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Mermaid — full system context

```mermaid
flowchart TB
    subgraph crawl [Existing]
        CAS[ComprehensiveAuditService]
        URLC[crawl_page]
        CAS --> URLC
    end

    subgraph discovery [NEW — Module A]
        IDE[InteractionDiscoveryEngine]
        IDE --> Inv[(discovered_interactions)]
    end

    subgraph registry [NEW — Module B]
        TBR[(tracking_blueprint_registry)]
        API_B[GET /api/tracking/blueprints]
        TBR --> API_B
    end

    subgraph contract [NEW — Module C]
        TCG[TrackingContractGenerator]
        Inv --> TCG
        TBR --> TCG
        TCG --> TC[(tracking_contracts)]
    end

    subgraph audit [Extended — Module D]
        ENG[Platform audit engines]
        CMP[ContractComparator]
        TC --> CMP
        ENG --> CMP
        CMP --> Rows[(analytics_presence_scenarios)]
    end

    subgraph goals [NEW — Module E]
        GG[GoalGenerator]
        TC --> GG
        GG --> DG[Define Goals / project complete-details]
    end

    subgraph heal [Existing — Module F]
        HV[validateAdobeHealPrerequisites]
        AD[autotag extract_rules + deploy]
        DG --> HV --> AD
        Rows --> HV
    end

    URLC --> IDE
    CAS --> ENG
```

### 3.3 Design principle

Follow the same instance-agnostic rules as [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md):

- Blueprints live in **DB + API**, not hard-coded in Python/TypeScript (seed defaults only).
- Classification uses **structured `element_metadata`**, not regex on evidence text.
- Unresolved discovery → explicit `interaction_filter_key: null` + `discovery_status: unclassified`.
- No silent fallback to `cta` when classification fails.

---

## 4. Module A — Interaction Discovery Engine

### 4.1 Purpose

Scan a loaded Playwright page and emit an **inventory of trackable interactions** with enough structured metadata to:

1. Assign an `interaction_filter_key` (subtype)
2. Feed the Tracking Contract Generator with element context
3. Drive prescriptive audit expectations per element

Discovery runs **before** or **in parallel with** existing probes. It does not click every element on first pass (light scan); heavy CTA click analysis remains in `cta_tracking_engine.py`.

### 4.2 Proposed module location

```text
backend/services/interaction_discovery/
    __init__.py
    discovery_engine.py          # orchestrator: discover_interactions(page, config)
    collectors/
        link_collector.py        # tel, whatsapp, anchors
        button_collector.py        # button, [role=button], .btn, .cta
        form_collector.py          # <form> elements
        search_collector.py        # search inputs
        placement_detector.py      # hero_banner, header_nav (from cta_placement patterns)
    classifier.py                # element facts → interaction_filter_key
    models.py                    # DiscoveredInteraction dataclass
```

### 4.3 `DiscoveredInteraction` contract

```python
@dataclass
class DiscoveredInteraction:
    discovery_id: str              # stable hash: page_url + selector + href + text
    page_url: str
    interaction_filter_key: Optional[str]  # cta | click_phone | null
    classification_confidence: float         # 0.0–1.0
    classification_signals: Dict[str, Any]   # why this subtype was chosen

    element: Dict[str, Any]        # structured element record (see below)
    element_metadata: Dict[str, Any]  # same shape as audit scenario rows

    discovered_at: str             # ISO timestamp
    discovery_source: str          # link_collector | button_collector | ...
```

**`element` record (minimum fields):**

| Field | Type | Example |
|-------|------|---------|
| `tag` | string | `button`, `a` |
| `text` | string | `Apply Now` |
| `href` | string | `tel:+911234567890` |
| `selector` | string | `main .hero a.btn-primary` |
| `aria_label` | string | `Apply for loan` |
| `nearest_heading` | string | `Get started today` |
| `placement_id` | string | `hero_banner` |
| `is_visible` | bool | `true` |
| `bounding_box` | object | `{top, left, width, height}` |

**`element_metadata` (feeds existing resolver):**

| Field | Source | Maps via |
|-------|--------|----------|
| `link_kind` | `resolve_link_kind()` | `link_kind_filter_key` |
| `placement_id` | `placement_detector` | `placement_filter_key` |
| `interaction_kind` | probe collectors | `interaction_kind_filter_key` |
| `nav_role` | header logo heuristics | `logo_home_rule` |
| `control_label` | element text / aria | contract field binding |

### 4.4 Classifier behavior

`classifier.py` reuses **existing** `AuditInteractionFilters.resolve_filter_key()` logic but operates on **discovery facts** before a `scenario_id` exists:

```text
Priority (same as audit resolver):
  1. link_kind (tel → click_phone, whatsapp → click_whatsapp)
  2. interaction_kind (dropdown, location, click_to_top, popup)
  3. logo_home rule (placement_id + nav_role)
  4. placement_id (hero_banner → hero_banner)
  5. element tag/heuristics (button in hero → hero_banner if placement matches)
  6. default: null (unclassified) — NOT silent cta
```

**Important:** `default_click_filter_key` (`cta`) in the taxonomy is for **admin/heal bridging only**. The classifier must **not** apply it automatically. Unclassified buttons surface as `interaction_filter_key: null` with `classification_signals.reason: "no_matching_rule"`.

### 4.5 Discovery vs existing probes

| Aspect | Discovery (NEW) | Existing probes |
|--------|-----------------|-----------------|
| When | Light DOM scan per URL | After scope gating, may click |
| Clicks elements | No (inventory only) | Yes (verification) |
| Output | `DiscoveredInteraction[]` | `scenario` rows (PASS/FAIL) |
| Tracking check | No | Yes (beacon count) |
| Scope | Can run for all URLs regardless of `interaction_scope` when `discovery_mode=true` | Gated by `InteractionScopeRunner` |

**Recommended orchestration:** Discovery always runs (configurable). Existing probes consume the inventory to know **what** to verify, instead of re-scanning with duplicate selectors.

### 4.6 Example outputs

**Phone link:**

```json
{
  "discovery_id": "sha256:abc…",
  "page_url": "https://example.com/",
  "interaction_filter_key": "click_phone",
  "classification_confidence": 0.98,
  "classification_signals": { "link_kind": "tel", "rule": "link_kind_filter_key" },
  "element": {
    "tag": "a",
    "text": "Call Us",
    "href": "tel:+911234567890",
    "selector": "header a[href^='tel:']",
    "placement_id": "header_nav"
  },
  "element_metadata": {
    "link_kind": "tel",
    "control_label": "Call Us"
  }
}
```

**Generic CTA button (no placement signal):**

```json
{
  "interaction_filter_key": null,
  "classification_confidence": 0.0,
  "classification_signals": { "reason": "no_matching_rule", "tag": "button", "text": "Apply Now" },
  "element": { "tag": "button", "text": "Apply Now", "selector": "main button" }
}
```

Unclassified items are **first-class**. They appear in a UI bucket and can be manually mapped to a subtype in admin (future).

### 4.7 Reuse from existing code

| Existing code | Reuse in discovery |
|---------------|-------------------|
| `interaction_probes/link_utils.resolve_link_kind()` | Phone/WhatsApp classification |
| `cta_tracking_engine.get_comprehensive_button_info()` | Element context extraction |
| `CTA_LOCATOR_SELECTOR` | Button/link candidate query |
| `services/interaction_probes/probe_config.py` | WhatsApp hosts/schemes |
| Placement logic from `cta_placement.py` (if present) | `hero_banner`, `header_nav` |

---

## 5. Module B — Tracking Blueprint Registry

### 5.1 Purpose

Central **prescriptive** registry: for each `interaction_filter_key` + platform, define what tracking **should** look like.

This is distinct from:

| Table | Question answered |
|-------|-------------------|
| `audit_interaction_filter_keys` | Which engine runs? How is UI grouped? |
| `audit_interaction_filter_mappings` | Given engine facts, which subtype key? |
| `heal_interaction_mappings` | Given scenario, which coarse heal interaction? |
| **`tracking_blueprint_registry` (NEW)** | Given subtype + platform, what is the full tracking contract template? |

### 5.2 Proposed schema

**Table: `tracking_blueprint_registry`**

| Column | Type | Purpose |
|--------|------|---------|
| `id` | int PK | |
| `interaction_filter_key` | varchar(32) FK → `audit_interaction_filter_keys.key` | Subtype |
| `platform` | varchar(32) | `adobe_launch` \| `gtm` \| `aep_websdk` |
| `coarse_interaction` | varchar(32) | `Click`, `Form`, `Page Load`, … (heal bridge) |
| `datalayer_event_name` | varchar(128) | e.g. `internalcampaignClick` |
| `datalayer_root` | varchar(64) | e.g. `internalCampaign` |
| `event_trigger_type` | varchar(32) | `click`, `submit`, `pageload`, `scroll` |
| `beacon_type` | varchar(16) | `page` \| `link` (Adobe Launch only) |
| `required_fields` | JSON array | `["ctatext", "category"]` |
| `optional_fields` | JSON array | `["slot", "title"]` |
| `field_bindings` | JSON object | Maps contract field → element binding expression |
| `dimension_mappings` | JSON array | `{name, data_layer_path, evar?}` for deploy |
| `scenario_id_template` | varchar(64) | e.g. `click_to_phone_tracking` |
| `issue_types` | JSON array | `["Button / CTA"]` for heal |
| `is_active` | bool | |
| `sort_order` | int | |
| `updated_at` | datetime | |

**Unique constraint:** `(interaction_filter_key, platform)`

### 5.3 Blueprint JSON shape (API)

```json
{
  "interaction_filter_key": "click_phone",
  "platform": "adobe_launch",
  "label": "Click to Phone",
  "coarse_interaction": "Click",
  "contract": {
    "datalayer_event_name": "internalcampaignClick",
    "datalayer_root": "internalCampaign",
    "event_trigger_type": "click",
    "beacon_type": "link",
    "required_fields": ["ctatext", "category"],
    "optional_fields": ["title", "slot"],
    "field_bindings": {
      "ctatext": "element.text",
      "category": "literal:Phone Click",
      "title": "element.text",
      "slot": "element.placement_id"
    },
    "dimension_mappings": [
      { "name": "CTA Text", "data_layer_path": "internalCampaign.ctatext" },
      { "name": "Category", "data_layer_path": "internalCampaign.category" }
    ]
  },
  "heal": {
    "scenario_id": "click_to_phone_tracking",
    "issue_types": ["Button / CTA"]
  }
}
```

### 5.4 Field binding expressions

Bindings resolve at contract generation time from `DiscoveredInteraction.element`:

| Expression | Resolves to |
|------------|-------------|
| `element.text` | Visible text or aria-label |
| `element.href` | href attribute |
| `element.nearest_heading` | Nearest h1–h6 |
| `element.placement_id` | Detected placement |
| `literal:Phone Click` | Fixed string |
| `page.pageName` | From page context (future) |

No regex on free text. Bindings are declarative in the registry.

### 5.5 Relationship to `buildDefaultTechnicalFixDataLayerObject`

Today `frontend/lib/audit-interaction-utils.ts` hardcodes fallback payloads by coarse `interactionType` (`Click`, `Form`, …). **Target:** delete inline defaults; load blueprint from `GET /api/tracking/blueprints` and generate the same JSON server-side or via shared `@/lib/tracking-contract` module.

---

## 6. Module C — Tracking Contract Generator

### 6.1 Purpose

Merge **one discovered interaction** + **one blueprint** → **one resolved tracking contract** ready for audit comparison, goal creation, site snippet, and deploy.

### 6.2 Proposed module

```text
backend/services/tracking_contract_generator.py
frontend/lib/tracking-contract.ts   # mirror for UI / heal validation
```

### 6.3 `TrackingContract` output

```python
@dataclass
class TrackingContract:
    discovery_id: str
    interaction_filter_key: str
    platform: str

    # Expected data layer push (site integration)
    expected_datalayer_push: Dict[str, Any]

    # Deploy metadata (Define Goals / autotag)
    datalayer_event_name: str
    datalayer_root: str
    event_trigger_type: str
    beacon_type: Optional[str]
    dimension_mappings: List[Dict[str, Any]]

    # Heal bridge
    scenario_id: str
    coarse_interaction: str
    issue_types: List[str]

  # Audit comparison hints
    required_field_paths: List[str]   # e.g. internalCampaign.ctatext
```

### 6.4 Example — `click_phone` on Adobe Launch

**Input:** discovered phone link + `click_phone` blueprint

**Output `expected_datalayer_push`:**

```json
{
  "event": "internalcampaignClick",
  "internalCampaign": {
    "category": "Phone Click",
    "title": "Call Us",
    "ctatext": "Call Us",
    "slot": "header_nav"
  }
}
```

**Output deploy metadata:**

```json
{
  "datalayer_event_name": "internalcampaignClick",
  "datalayer_root": "internalCampaign",
  "event_trigger_type": "click",
  "beacon_type": "link",
  "scenario_id": "click_to_phone_tracking"
}
```

### 6.5 Site integration snippet generation

Reuse `formatTechnicalFixWithDeploymentGuidance()` pattern:

```javascript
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

Generated from contract — not hand-authored per row.

---

## 7. Module D — Prescriptive audit comparison

### 7.1 Purpose

Extend existing audit engines to compare **expected contract** vs **observed** data layer + network beacons.

Today probes only ask: *"Did any tracking fire?"* (`tracking_count > 0` → PASS).

Target: ask structured questions:

| Check | FAIL condition |
|-------|----------------|
| Event fired | No beacon / no DL push within window |
| Event name | Observed event ≠ `datalayer_event_name` |
| Beacon type | Click contract expects `link`; observed `page` (`pe` without `lnk_o`) |
| Required fields | `internalCampaign.ctatext` missing in payload |
| Duplicate | Multiple beacons for one interaction |

### 7.2 Scenario row extensions

Add optional fields to `analytics_presence_scenarios` (or `element_metadata`):

| Field | Type | Purpose |
|-------|------|---------|
| `discovery_id` | string | Link to discovered interaction |
| `expected_contract` | JSON | Full `TrackingContract` snapshot |
| `observed_contract` | JSON | Parsed from DL + beacon |
| `gap_code` | string | `missing_tracking` \| `wrong_event` \| `wrong_beacon_type` \| `missing_field` |
| `prescriptive_mode` | bool | `true` when contract-driven |

### 7.3 `gap_code` catalog

| Code | Meaning | Typical recommendation |
|------|---------|------------------------|
| `missing_tracking` | No DL push and no beacon | Deploy blueprint + site snippet |
| `missing_datalayer` | Beacon without DL push | Add `adobeDataLayer.push` on click |
| `wrong_event` | Event name mismatch | Fix site push or Launch rule event key |
| `wrong_beacon_type` | Page beacon on click interaction | Fix Send Beacon `type: link` |
| `missing_field` | Required dimension absent | Fix site push fields or eVar mapping |
| `unclassified_element` | Discovery could not assign subtype | Manual mapping or new blueprint row |
| `no_blueprint` | Subtype known but no registry row | Admin configuration required |

### 7.4 Comparator module

```text
backend/services/tracking_contract_comparator.py

compare(expected: TrackingContract, observed_dl: List[Dict], observed_beacons: List[Dict]) → ComparisonResult
```

Reuse:

- `services/adobe_analytics_beacon.classify_ss_beacon()` — page vs link
- `services/audit_data_layer_logging.format_data_layer_audit_log()` — expected vs observed events
- `check_link_tracking_in_payload()` — link tracking validation

### 7.5 Orchestration change in `ComprehensiveAuditService`

```text
Per URL:
  1. discover_interactions(page)           # NEW
  2. generate_contracts(discovered, platform)  # NEW
  3. Run existing probes (now contract-aware)
  4. comparator merges discovery + probe results
  5. apply_interaction_filter_key()        # existing
  6. Persist scenario rows
```

---

## 8. Module E — Goal Generator

### 8.1 Purpose

When `ensureProjectGoalsForAdobeHeal()` finds no saved or industry KPI match, **create** Define Goals metrics from tracking contracts instead of failing.

### 8.2 Current stop point (code today)

`frontend/lib/audit-heal-goals-resolver.ts`:

```text
if goalDetails.length === 0:
  throw "No deployable KPI metrics match the selected audit scenarios."
```

### 8.3 Target behavior

```text
if industry + saved goals do not cover heal rows:
  for each tracking_contract in heal selection:
    if no matching metric:
      generate_metric_from_contract(contract)
      mark source: "blueprint_generated"
  save via saveProjectCompleteDetailsAction
  proceed to heal validation
```

### 8.4 Generated metric shape (Adobe Launch)

Minimum fields for `validate_heal_deploy_project_data` / `extract_rules`:

| Field | Source |
|-------|--------|
| `datalayer_event_name` | `contract.datalayer_event_name` |
| `event_trigger_type` | `contract.event_trigger_type` |
| `datalayer_path` / dimension paths | `contract.dimension_mappings` |
| `event_id` | Generated stable id from `discovery_id` or subtype |
| Metric name | `{subtype label} - {element.text}` or subtype default |

### 8.5 Industry KPIs become defaults, not gate

| Priority | Source |
|----------|--------|
| 1 | Saved project Define Goals |
| 2 | Industry KPI templates (existing `loadIndustryGoalMetricSpecs`) |
| 3 | **Blueprint-generated metrics (NEW)** |

---

## 9. Module F — Heal & deploy integration

### 9.1 What stays the same

Adobe Launch deploy path is unchanged once Define Goals contains valid contracts:

```text
build_adobe_deploy_plan → extract_rules → extract_data_elements → create_rule_components → publish
```

See [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md).

### 9.2 What changes

| Step | Change |
|------|--------|
| Heal row matching | `healRowMatchesMetricSpec()` can match blueprint-generated metrics by `datalayer_event_name` + `event_trigger_type` + path roots |
| Prerequisite validation | `validateAdobeHealPrerequisites()` accepts `source: blueprint_generated` metrics |
| Technical fix UI | Snippet from `TrackingContract`, not `buildDefaultTechnicalFixDataLayerObject` fallback |
| Scenario registry | `scenario_id` comes from blueprint `heal.scenario_id` |

### 9.3 heal validation flow (target)

```mermaid
flowchart TD
    Rows[Audit FAIL rows with expected_contract] --> Resolve[resolveGoalMetricsForHealValidation]
    Resolve --> Saved{Saved goals cover?}
    Saved -->|yes| Validate
    Saved -->|no| Industry{Industry KPIs cover?}
    Industry -->|yes| Validate
    Industry -->|no| Gen[GoalGenerator from contracts]
    Gen --> Validate[validateAdobeHealPrerequisites]
    Validate --> Deploy[autotag trigger-implementation]
```

---

## 10. Data model & persistence

### 10.1 New tables

**`tracking_blueprint_registry`** — see §5.2

**`discovered_interactions`** (optional persistence per audit session)

| Column | Purpose |
|--------|---------|
| `id` | PK |
| `audit_session_id` | FK to audit run |
| `source_url` | Page URL |
| `discovery_id` | Stable element id |
| `interaction_filter_key` | Nullable |
| `element` | JSON |
| `element_metadata` | JSON |
| `classification_confidence` | float |
| `tracking_contract` | JSON (filled after Module C) |
| `created_date` | timestamp |

Persistence is **recommended** for debugging, re-heal without re-crawl, and UI "discovered inventory" tab. MVP can keep contracts in `technical_details` JSON on the audit record.

### 10.2 Existing table extensions

**`analytics_presence_scenarios`** — add nullable columns:

- `discovery_id` (varchar 64)
- `expected_contract` (JSON)
- `observed_contract` (JSON)
- `gap_code` (varchar 32)

Alternatively store under `element_metadata` for softer migration:

```json
{
  "discovery_id": "…",
  "expected_contract": { },
  "gap_code": "missing_tracking"
}
```

### 10.3 Bootstrap

Add to `main.py` startup (mirror existing pattern):

```python
bootstrap_tracking_blueprint_registry()  # seed from tracking_blueprint_defaults.py
```

---

## 11. API surface

### 11.1 New endpoints

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/tracking/blueprints` | List all blueprints (filter by platform, key) |
| `GET` | `/api/tracking/blueprints/{interaction_filter_key}` | Single subtype, all platforms |
| `PUT` | `/api/tracking/blueprints` | Admin replace (instance config) |
| `GET` | `/api/audit/{audit_session_id}/discovered-interactions` | Inventory for a run |
| `POST` | `/api/tracking/contracts/preview` | Preview contract for element JSON + subtype |

### 11.2 Extended audit run request

```json
{
  "project_id": 42,
  "url": "https://example.com",
  "audit_type": "launch",
  "interaction_scope": ["cta", "click_phone"],
  "discovery_mode": "prescriptive",
  "generate_goals_on_heal": true
}
```

| Field | Values | Default |
|-------|--------|---------|
| `discovery_mode` | `off` \| `inventory_only` \| `prescriptive` | `inventory_only` |
| `generate_goals_on_heal` | bool | `false` (enable in MVP+) |

### 11.3 Discovery mode behavior

| Mode | Discovery | Contract compare | Goal generation |
|------|-----------|------------------|-----------------|
| `off` | Skipped | No (legacy) | No |
| `inventory_only` | Yes | No | No |
| `prescriptive` | Yes | Yes | On heal if enabled |

---

## 12. End-to-end flows

### 12.1 Greenfield site (zero tracking)

```text
1. User runs audit with discovery_mode=prescriptive
2. Crawler finds https://example.com/contact
3. Discovery finds:
     - <a href="tel:+91…">Call Us</a>  → click_phone
     - <button>Apply Now</button>      → null (unclassified) OR cta if rules added
4. Blueprint registry resolves click_phone → internalcampaignClick contract
5. Probe clicks phone link → tracking_count=0
6. Comparator: gap_code=missing_tracking
7. Scenario row:
     status=FAIL
     expected_contract={ event: internalcampaignClick, … }
     recommendation="Implement tracking per blueprint"
8. User clicks Auto Heal
9. GoalGenerator creates metric from contract (no industry match needed)
10. validateAdobeHealPrerequisites → pass
11. autotag deploys Launch rule (Client Data Layer Push → Set Variables → Send Beacon link)
12. Technical fix shows adobeDataLayer.push snippet for site team
13. Re-audit → PASS when site adds push + published library
```

### 12.2 Existing site (wrong eVar — current strength)

```text
1. Discovery inventories element (optional)
2. Probe finds beacon with wrong mapping
3. Comparator: gap_code=missing_field or wrong_beacon_type
4. Heal uses saved/industry goals OR blueprint if aligned
5. Deploy fixes Launch rule only (site DL may already exist)
```

### 12.3 Flow diagram — greenfield

```mermaid
sequenceDiagram
    participant User
    participant CAS as ComprehensiveAuditService
    participant IDE as InteractionDiscoveryEngine
    participant TBR as BlueprintRegistry
    participant TCG as ContractGenerator
    participant Probe as phone_whatsapp_probe
    participant CMP as ContractComparator
    participant UI as Audit Results
    participant Heal as GoalGenerator + autotag

    User->>CAS: POST /run discovery_mode=prescriptive
    CAS->>IDE: discover_interactions(page)
    IDE-->>CAS: DiscoveredInteraction[]
    CAS->>TBR: get blueprint(click_phone, launch)
    CAS->>TCG: generate(discovered, blueprint)
    TCG-->>CAS: TrackingContract
    CAS->>Probe: verify click + capture beacons
    Probe-->>CAS: tracking_count=0
    CAS->>CMP: compare(contract, observed)
    CMP-->>CAS: gap_code=missing_tracking
    CAS-->>UI: FAIL row + expected_contract
    User->>Heal: Auto Heal
    Heal->>TCG: contracts from selected rows
    Heal->>Heal: generate Define Goals metrics
    Heal->>Heal: deploy Launch rules
    Heal-->>User: technical fix snippet + implementation_id
```

---

## 13. Classification rules reference

### 13.1 DOM signal → subtype (seed rules)

| DOM signal | `element_metadata` | `interaction_filter_key` |
|------------|-------------------|--------------------------|
| `href^="tel:"` | `link_kind: tel` | `click_phone` |
| `href` contains `wa.me` / `whatsapp:` | `link_kind: whatsapp` | `click_whatsapp` |
| Element in hero/carousel region | `placement_id: hero_banner` | `hero_banner` |
| Logo in header nav | `placement_id: header_nav`, `nav_role: logo_home` | `logo_home` |
| `<form>` with inputs | `interaction_kind: form` | `form` |
| Search input + submit | `interaction_kind: search` | `search` |
| Dropdown toggle | `interaction_kind: dropdown` | `dropdown` |
| Back-to-top control | `interaction_kind: click_to_top` | `click_to_top` |
| Popup/modal trigger | `interaction_kind: popup` | `popup` |
| Generic visible `<button>` | (none) | `null` until rules extended |

### 13.2 Extending classification (50+ types)

Add row to `audit_interaction_filter_keys` + blueprint + collector rule. **Do not** add Python `if text.contains("Apply")` branches. New types need:

1. Collector or placement detector signal
2. `audit_interaction_filter_mappings` entry
3. `tracking_blueprint_registry` row per platform
4. Probe or CTA engine verification hook

---

## 14. Blueprint seed catalog (15 keys)

Initial seed for `adobe_launch` (GTM/AEP columns follow same pattern).  
`category` in `field_bindings` uses `literal:` prefix.

| `interaction_filter_key` | `datalayer_event_name` | `datalayer_root` | `event_trigger_type` | `beacon_type` | `category literal` |
|--------------------------|------------------------|------------------|----------------------|---------------|-------------------|
| `page_load` | `pageLoad` | `page` | `pageload` | `page` | — |
| `cta` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Internal Campaign |
| `text_link` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Text Link |
| `hero_banner` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Hero Banner |
| `logo_home` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Logo / Home |
| `click_phone` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Phone Click |
| `click_whatsapp` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | WhatsApp Click |
| `popup` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Pop-up |
| `dropdown` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Dropdown |
| `location` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Location |
| `click_to_top` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Back to Top |
| `form` | `formStart` / phase-based | `form` | `focus`/`submit` | `link` | — |
| `scroll` | `scrollDepth` | `scroll` | `scroll` | `link` | — |
| `search` | `search` | `search` | `submit` | `link` | — |
| `hover` | `hover` | `hover` | `mouseover` | `link` | — |

**Note:** Form phases (`formstart`, `formsubmit`, …) remain separate contracts per phase — align with `form_phase_trigger` in `heal_interaction_defaults.py`.

### 14.1 GTM blueprint differences

| Field | GTM value |
|-------|-----------|
| `datalayer_event_name` | `cta_click`, `form_start`, `search`, etc. |
| `datalayer_root` | flat GA4-style params (`link_text`, `link_url`) |
| `beacon_type` | n/a (GA4 event) |

Seed from existing `buildDefaultTechnicalFixDataLayerObject` GTM branch.

---

## 15. File map & integration points

### 15.1 New files (proposed)

| File | Module |
|------|--------|
| `backend/services/interaction_discovery/discovery_engine.py` | A |
| `backend/services/interaction_discovery/classifier.py` | A |
| `backend/services/tracking_blueprint_registry.py` | B |
| `backend/services/tracking_blueprint_defaults.py` | B seed |
| `backend/services/tracking_contract_generator.py` | C |
| `backend/services/tracking_contract_comparator.py` | D |
| `backend/services/goal_generator.py` | E |
| `backend/routers/tracking_blueprint_routes.py` | API |
| `frontend/lib/tracking-contract.ts` | C (shared read model) |
| `backend/tests/test_interaction_discovery.py` | Tests |
| `backend/tests/test_tracking_contract_generator.py` | Tests |

### 15.2 Files to extend (minimal touch)

| File | Change |
|------|--------|
| `comprehensive_audit_service.py` | Wire discovery + contract generation per URL |
| `interaction_probes/phone_whatsapp_probe.py` | Accept optional `expected_contract`; emit `gap_code` |
| `cta_tracking_engine.py` | Feed discovered inventory; comparator integration |
| `comprehensive_category_validator.py` | Persist `expected_contract`, `discovery_id` |
| `audit-heal-goals-resolver.ts` | Call GoalGenerator fallback |
| `audit-interaction-utils.ts` | Replace fallback with blueprint-driven snippet |
| `audit-adobe-heal-validation.ts` | Accept blueprint-generated metrics |
| `models.py` | New tables + optional scenario columns |
| `main.py` | Bootstrap blueprints on startup |

### 15.3 Files that should **not** change initially

| File | Reason |
|------|--------|
| `autotag_main.py` `extract_rules()` | Already contract-driven |
| `audit_interaction_taxonomy.py` | Resolver stays post-emit; discovery uses same rules |
| `heal_interaction_defaults.py` | Coarse mappings remain; blueprints add fine-grained layer |

---

## 16. Implementation phases

### Phase 0 — Design sign-off (this document)

- [ ] Product approves blueprint seed catalog (§14)
- [ ] Confirm `discovery_mode` API contract
- [ ] Confirm unclassified element UX

### Phase 1 — Registry + generator (no audit wire)

- [ ] `tracking_blueprint_registry` table + bootstrap seed
- [ ] `GET /api/tracking/blueprints`
- [ ] `tracking_contract_generator.py` + unit tests
- [ ] `POST /api/tracking/contracts/preview`

### Phase 2 — Discovery inventory

- [ ] `interaction_discovery/` collectors (link, button)
- [ ] Classifier reusing `resolve_filter_key` facts
- [ ] Persist `discovered_interactions` on audit session
- [ ] `discovery_mode: inventory_only`

### Phase 3 — Prescriptive audit (MVP subtype)

- [ ] Comparator for `click_phone`, `click_whatsapp`
- [ ] Extend `phone_whatsapp_probe` with `gap_code`
- [ ] Scenario rows include `expected_contract`
- [ ] `discovery_mode: prescriptive` for probe keys only

### Phase 4 — Goal generator + heal

- [ ] `goal_generator.py` + frontend resolver integration
- [ ] Blueprint-driven technical fix snippets
- [ ] End-to-end heal test: greenfield tel link

### Phase 5 — Full 15-key rollout

- [ ] CTA / hero_banner / form / scroll / search blueprints in comparator
- [ ] Replace `buildDefaultTechnicalFixDataLayerObject` fallbacks
- [ ] Admin UI for blueprint CRUD

### Phase 6 — GTM + AEP

- [ ] Platform-specific blueprint columns
- [ ] AEP XDM contract mapping (`web.webinteraction.linkClicks`)

---

## 17. MVP vertical slice

**Scope:** `click_phone` + `click_whatsapp` only on `audit_type: launch`.

**Why:** Probes already exist, classification is deterministic (`tel` / `whatsapp`), blueprint is uniform (`internalcampaignClick`), heal scenario IDs exist.

**Acceptance criteria:**

1. Audit on page with `tel:` link and no tracking → FAIL with `gap_code: missing_tracking` and full `expected_contract` JSON.
2. `expected_contract` shows correct `ctatext` from link label.
3. Auto Heal creates Define Goals metric without industry KPI match.
4. Launch deploy creates Client Data Layer Push + Send Beacon `type: link`.
5. Technical fix shows `adobeDataLayer.push` with resolved field values.
6. Re-audit after site implements push + publish → PASS.

**Test URL fixtures:** Add `backend/tests/fixtures/discovery/` with HTML snippets.

---

## 18. Design constraints & prohibited patterns

| Rule | Rationale |
|------|-----------|
| No regex on `evidence` / `details` for classification | Same as Interaction Engine §2 |
| No silent `default_click_filter_key` in discovery | Unclassified is valid |
| No per-customer URL path heuristics | Instance-agnostic |
| Blueprints must define `beacon_type` for click interactions | Prevents page-beacon-on-click bug (see [Adobe-Analytics-Page-vs-Link-Tracking.md](./Adobe-Analytics-Page-vs-Link-Tracking.md)) |
| Goal generation must set `datalayer_event_name` explicitly | `extract_rules` fails closed without it |
| Discovery inventory ≠ audit PASS | Inventory is prescriptive input, not outcome |

---

## 19. Open questions

| # | Question | Options | Recommendation |
|---|----------|---------|----------------|
| 1 | Should generic `<button>` with no placement default to `cta`? | A) null B) auto `cta` | **A** — extend rules explicitly; avoid silent bucket |
| 2 | Persist discoveries per session or only on scenarios? | A) separate table B) scenario JSON only | **A** for debug; **B** for faster MVP |
| 3 | Who owns blueprint admin UI? | A) new admin page B) extend interaction-filters admin | **B** — same taxonomy mental model |
| 4 | Generate goals at audit time or heal time? | A) audit B) heal | **B** — avoid polluting project until user commits |
| 5 | Unclassified elements block heal? | A) yes B) no, heal as generic CTA | **A** with manual subtype picker (future) |

---

## Appendix A — Answer to the critical question

> If a completely new website has zero data layer, zero Adobe rules, and zero goals, how does the system decide event names, data layer structure, dimensions, and Adobe mappings?

**Answer (target state):**

```text
DOM element
  → Interaction Discovery (Module A) assigns interaction_filter_key
  → Tracking Blueprint Registry (Module B) returns platform template
  → Contract Generator (Module C) fills template from element context
  → That contract IS the decision — event, root, fields, trigger, beacon, eVars
  → Audit compares observed vs contract
  → Goal Generator materializes contract into Define Goals if needed
  → Existing autotag deploy builds Launch rules from Define Goals
```

The decision is **product configuration in the blueprint registry**, not inference from the website. The website only supplies **element context** (text, href, placement). The registry supplies **tracking semantics**.

---

## Appendix B — Related documents

| Document | Relationship |
|----------|--------------|
| [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) | Taxonomy + probes (Modules A–C there = classification post-emit; this doc adds pre-audit discovery + prescription) |
| [Adobe-Heal-Industry-KPI-Matching-Guide.md](./Adobe-Heal-Industry-KPI-Matching-Guide.md) | Tier B matching — blueprints become a third tier when industry fails |
| [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) | Deploy consumes generated contracts |
| [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md) | Platform gaps (AEP heal) — orthogonal to discovery |
| [research1.md](./research1.md) | Parent gap analysis that motivated this design |
