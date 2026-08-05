# Audit Results: Full 71 Interaction Type Implementation Guide

**Version:** 1.0.0  
**Date:** 2026-07-02  
**Audience:** Backend and frontend engineers  
**Goal:** Populate all six audit-results table columns correctly for every
`interaction_filter_key` in the registry, on **GTM**, **Adobe Launch**, and
**AEP Web SDK**, using a **config-driven, instance-agnostic** pipeline (no
per-site regex tables or frontend fallback snippets).

**Related:** [11-Universal-Contract-Logic.md](./tracking-discovery/datalayer/11-Universal-Contract-Logic.md)  
**QA / behavior pack:** [audit-results-table/](./audit-results-table/) (flow, column tests, sample tables, all-interactions matrix, [before & after](./audit-results-table/05-before-after-implementation.md))

---

## Table of contents

1. [Problem statement](#1-problem-statement)
2. [Target architecture](#2-target-architecture)
3. [Column contract](#3-column-contract)
4. [Implementation layers](#4-implementation-layers)
5. [Per-layer file map](#5-per-layer-file-map)
6. [Step-by-step: one new interaction type](#6-step-by-step-one-new-interaction-type)
7. [Rollout plan for all 71 types](#7-rollout-plan-for-all-71-types)
8. [Category checklist (71 keys)](#8-category-checklist-71-keys)
9. [Platform matrix](#9-platform-matrix)
10. [Frontend de-staticization](#10-frontend-de-staticization)
11. [Testing requirements](#11-testing-requirements)
12. [Acceptance criteria](#12-acceptance-criteria)

---

## 1. Problem statement

### Current state

| Layer | Status |
|-------|--------|
| **Registry** | 71 `interaction_filter_key` rows in `audit_interaction_registry.json` |
| **Probes / engines** | Most keys have a probe or engine gate |
| **Tracking blueprints** | **15 keys only** (× 3 platforms = 45 rows) |
| **Prescriptive compare** | Runs for probes when `discovery_mode=prescriptive` |
| **Results table** | Mix of dynamic (registry + contract) and **static** (regex, hardcoded GA4 copy, `CLICK_FILTER_KEYS` fallback) |

### Gap

56 interaction types are **audited** but lack a **tracking blueprint**. In
prescriptive mode they receive `gap_code: no_blueprint` and the UI cannot show
contract-based **Detail** or **Technical Fix**.

Additionally, several display rules discard dynamic comparator output
(`gap_details`) or use static frontend templates instead of the contract API.

### Target state

For **every** `interaction_filter_key`:

1. DOM discovery produces structured `element_metadata`.
2. A platform blueprint exists in `tracking_blueprint_registry`.
3. Prescriptive probe/engine produces `expected_contract`, `gap_details`, `ui_details`.
4. Persistence stores all prescriptive fields (including during multi-URL crawl).
5. Frontend reads **only** persisted scenario data + loaded registry — no regex
   classification or hardcoded Technical Fix templates.

---

## 2. Target architecture

```text
┌─────────────────────────────────────────────────────────────────────────┐
│ CONFIG (DB, seeded from JSON defaults)                                   │
│  • audit_interaction_registry  → filter_keys + mappings                 │
│  • tracking_blueprint_registry → (interaction_filter_key, platform)     │
│  • heal_interaction_mappings   → issue types, heal triggers             │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────────────┐
│ RUNTIME AUDIT (per URL, per platform engine)                             │
│  discovery → classify → probe/CTA/form/scroll → capture beacons          │
│           → generate_contract(blueprint, element)                        │
│           → compare(expected, observed) → scenario row                     │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────────────┐
│ PERSISTENCE                                                              │
│  prepare_scenario_db_kwargs() → analytics_presence_scenarios             │
│  (interaction_filter_key, element_metadata, ui_details, category, …)   │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────────────┐
│ API                                                                      │
│  enrich_scenario_api_dict() promotes prescriptive fields to top-level    │
│  GET /audit/interaction-filters → taxonomy for UI                        │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────────────┐
│ FRONTEND TABLE                                                           │
│  enrichAuditRow() — registry labels, element_metadata, expected_contract │
└─────────────────────────────────────────────────────────────────────────┘
```

**Design rule:** If a column cannot be derived from `scenario row + registry +
blueprint contract`, the fix belongs in the **backend scenario builder**, not
in a new frontend regex or fallback map.

---

## 3. Column contract

| UI column | Backend field(s) | Producer | Consumer |
|-----------|------------------|----------|----------|
| **Interaction Type** | `interaction_filter_key` | Comparator, classifier, `apply_interaction_filter_keys` | `getFilterKeyLabelSync(key)` |
| **Error** (interaction label) | `element_metadata.control_label`, `element_metadata.text` | Collectors, probes, CTA engine | `parseInteractionLabel()` — metadata first |
| **Metadata** | `element_metadata.placement_id`, `section_heading`, `control_label`, `placement_display` | CTA enrichers, collectors | `buildMetadataSummary()` — metadata only |
| **Issue Type** | `status` | Comparator / engine | `scenarioStatusDisplayLabel()` (Johari) |
| **Detail** | `ui_details` ← `gap_details`; legacy `details` for non-prescriptive | `apply_comparison_to_scenario`, engines | `getMistrackedDetailDisplay()` |
| **Technical Fix** | `expected_contract` in `element_metadata` | `generate_contract()` | `contractToTechnicalFix()` — **contract only** |

### Required scenario row shape (prescriptive)

```json
{
  "scenario_id": "menu_navigation_tracking",
  "scenario_title": "Menu Navigation Tracking",
  "status": "FAIL",
  "category": "Interaction Probe",
  "interaction_filter_key": "menu_navigation",
  "prescriptive_mode": true,
  "gap_code": "missing_tracking",
  "gap_details": ["No analytics beacons or data layer pushes captured after interaction"],
  "ui_details": "No analytics beacons or data layer pushes captured after interaction",
  "details": "No analytics beacons or data layer pushes captured after interaction",
  "recommendation": "Implement menu navigation tracking per blueprint",
  "element_metadata": {
    "control_label": "Products",
    "interaction_kind": "menu_navigation",
    "placement_id": "header_nav",
    "gap_code": "missing_tracking",
    "expected_contract": { "...": "..." },
    "observed_contract": { "...": "..." },
    "prescriptive_mode": true,
    "gap_details": ["..."]
  },
  "source_url": "https://example.com/"
}
```

---

## 4. Implementation layers

### Layer 1 — Interaction registry (mostly complete)

**Purpose:** Define the 71 keys, labels, engine gates, taxonomy, and
classification mappings.

| Item | Location |
|------|----------|
| Seed JSON | `backend/data/audit_interaction_registry.json` |
| DB sync | `backend/services/audit_interaction_filter_service.py` |
| Resolver | `backend/services/audit_interaction_filter_mappings.py` → `resolve_filter_key()` |
| Apply at emit | `backend/services/audit_interaction_taxonomy.py` |
| Frontend load | `frontend/lib/audit-interaction-filter-config.ts` → `GET /audit/interaction-filters` |
| Frontend resolver | `frontend/lib/audit-interaction-filter-taxonomy.ts` |

**Changes needed:**

- Verify each of the 71 keys has:
  - `filter_keys` row with `engine_gate` ≠ `planned`
  - At least one mapping: `scenario_filter_key`, `interaction_kind_filter_key`, `link_kind_filter_key`, or `placement_filter_key`
  - `filter_key_to_issue_type` row (for heal; optional for table)
- Remove hardcoded shortcuts in `backend/services/interaction_discovery/classifier.py` — delegate entirely to `resolve_filter_key()` so registry is the single source of truth.

---

### Layer 2 — Tracking blueprints (**primary gap: 56 keys missing**)

**Purpose:** One blueprint per `(interaction_filter_key, platform)` triple.

| Item | Location |
|------|----------|
| Seed rows | `backend/services/tracking_blueprint_defaults.py` |
| Models | `backend/services/tracking_blueprint_models.py` |
| DB loader | `backend/services/tracking_blueprint_service.py` |
| Contract generator | `backend/services/tracking_contract_generator.py` |
| API | `backend/routers/adobe_aep_routes.py` (`/api/tracking/blueprints`) |

**Blueprint row fields (all required per key × platform):**

```python
{
    "interaction_filter_key": "menu_navigation",
    "platform": "adobe_launch",  # or "gtm" | "aep_websdk"
    "label": "Menu Navigation",
    "coarse_interaction": "Navigation",
    "datalayer_event_name": "...",
    "datalayer_root": "...",
    "event_trigger_type": "click",
    "beacon_type": "link",       # Launch only; None for GTM/AEP
    "required_fields": [...],
    "optional_fields": [...],
    "field_bindings": {
        "field_name": "element.text" | "element.href" | "literal:<value>"
    },
    "dimension_mappings": [{"name": "...", "data_layer_path": "..."}],
    "scenario_id": "menu_navigation_tracking",
    "issue_types": ["Navigation"],
    "is_active": True,
}
```

**Add rows in three places per key:**

1. `_internal_campaign_row()` or bespoke builder in `tracking_blueprint_defaults.py` for **Adobe Launch**
2. `_gtm_*` helper section for **GTM**
3. `_aep_*` helper section for **AEP Web SDK**

**Already seeded (15 keys):**  
`cta`, `text_link`, `logo_home`, `click_phone`, `click_whatsapp`, `click_to_top`, `hero_banner`, `popup`, `dropdown`, `location`, `form`, `search`, `scroll`, `hover`, `page_load`

**Need blueprints (56 keys):** all remaining registry keys (see [§8](#8-category-checklist-71-keys)).

After seeding, run DB sync (app startup seeds empty tables) or migration script.

---

### Layer 3 — Discovery collectors

**Purpose:** Emit `element_metadata` with `interaction_kind`, `link_kind`,
`placement_id`, `control_label`, `nav_role`, etc.

| Collector | Path | Keys covered |
|-----------|------|--------------|
| Link | `collectors/link_collector.py` | tel, mailto, text links |
| Button | `collectors/button_collector.py` | CTA, card, hero |
| Hover subtypes | `collectors/hover_subtype_collector.py` | hover_* |
| Scroll signals | `collectors/scroll_signal_collector.py` | scroll subtypes |
| Search | `collectors/search_collector.py` | search |
| Image link | `collectors/image_link_collector.py` | image_click |
| Classifier | `classifier.py` | resolves filter key from metadata |

**Changes per missing key:**

1. Ensure collector sets `interaction_kind` matching registry `interaction_kind_filter_key` source.
2. Set `control_label` from visible text / `aria-label`.
3. Set `placement_id` via `read_cta_placement()` where applicable.
4. For keys without a dedicated collector, extend the relevant probe to pass `element_metadata` into `evaluate_probe_interaction()`.

---

### Layer 4 — Probes and engine stages

**Purpose:** Simulate interaction, capture beacons, run prescriptive compare.

| Engine gate | Runner | Path |
|-------------|--------|------|
| `cta_tracking` | CTA engine | `cta_tracking_engine.py`, `advanced_analytics_audit_engine._run_*_cta_*` |
| `form_tracking` | Form engine | `form_tracking_engine.py`, `enrich_form_scenario_prescriptive` |
| `scroll_depth` | Scroll analysis | `advanced_analytics_audit_engine._run_scroll_depth_analysis`, `enrich_scroll_scenario_prescriptive` |
| `internal_search` | Search probe | `interaction_probes/internal_search_probe.py` |
| `hover_probe` | Hover probes | `hover_probe.py`, `hover_subtype_probes.py` |
| `*_probe` gates | Subtype probes | `interaction_probes/*.py` |
| `infrastructure_audit` | Page-load checks | `advanced_analytics_audit_engine` GA4/GTM infra scenarios |

**Pipeline registration:** `backend/services/audit_pipeline/presets.py`

**Prescriptive entry point (all probes):**

```python
# interaction_probes/prescriptive_probe.py
await evaluate_probe_interaction(
    page, action,
    scenario_id=...,
    interaction_filter_key=...,  # must match registry key
    element={"text": label, "control_label": label, ...},
    prescriptive_mode=...,
    platform=...,  # audit_type_to_platform(audit_type)
)
```

**CTA prescriptive enrichers (platform-specific):**

| Platform | Function | File |
|----------|----------|------|
| Launch | `enrich_cta_scenario_prescriptive` | `prescriptive_probe.py` |
| GTM | `enrich_gtm_cta_scenario_prescriptive` | `prescriptive_probe.py` |
| AEP | `enrich_aep_cta_scenario_prescriptive` | `prescriptive_probe.py` |

**Changes:**

- Every probe must call `evaluate_probe_interaction` with the correct `interaction_filter_key` (not a generic key).
- Subtype probes already follow this pattern — they need **blueprints**, not new probe code, once `generate_contract()` succeeds.

---

### Layer 5 — Comparator output (Detail column fix)

**Purpose:** Surface human-readable findings without generic overwrite.

| Item | Location |
|------|----------|
| Compare | `tracking_contract_comparator.py` → `compare()`, `gap_details` |
| Merge | `apply_comparison_to_scenario()` |

**Required change in `apply_comparison_to_scenario()`:**

```python
# DO: promote gap_details to ui_details and details
if result.gap_details:
    scenario["gap_details"] = list(result.gap_details)
    joined = "\n".join(result.gap_details)
    scenario["ui_details"] = joined
    # Preserve richer pre-existing details (CTA engine) when present
    prior = str(scenario.get("details") or "").strip()
    if prior and not prior.startswith("Prescriptive audit:"):
        scenario["details"] = prior
    else:
        scenario["details"] = joined
else:
    scenario["details"] = prior or f"Prescriptive audit: {result.status} ..."
```

**Prescriptive metadata keys:** `backend/services/prescriptive_audit_fields.py`

```python
PRESCRIPTIVE_METADATA_KEYS = (
    "gap_code", "expected_contract", "observed_contract",
    "prescriptive_mode", "gap_details",
)
```

---

### Layer 6 — Persistence

**Purpose:** Identical field set for live crawl and final save.

| Item | Location |
|------|----------|
| Shared normalizer | `prescriptive_audit_fields.prepare_scenario_db_kwargs()` |
| Live per-URL save | `comprehensive_audit_service._persist_completed_url_live()` |
| Final save | `comprehensive_audit_service._save_audit_data()` |

**Must persist:** `interaction_filter_key`, `category`, `ui_details`, `element_metadata` (with prescriptive fields merged).

---

### Layer 7 — API

| Item | Location |
|------|----------|
| Scenario list | `routers/base_routes.py` → `get_analytics_presence_audit_scenarios` |
| Promote fields | `enrich_scenario_api_dict()` |
| Resolve missing keys | `get_audit_interaction_filters().resolve_filter_key()` |

**Optional:** Add top-level `gap_details: Optional[List[str]]` to `AnalyticsPresenceScenario` in `schemas.py` (today it lives inside `element_metadata` only).

---

### Layer 8 — Frontend display

| Item | Location | Change |
|------|----------|--------|
| Row enrichment | `audit-interaction-utils.ts` → `enrichAuditRow()` | Contract-only Technical Fix |
| Detail | `getMistrackedDetailDisplay()` | Read `gap_details` from row/metadata |
| Table rows | `audit-results-filters.ts` → `buildUrlGroupTableRows()` | Pass `gap_details` |
| Filter load gate | `audit-results-real.tsx` | Await `interactionFiltersReady` before resolving labels |
| **Remove** | `tracking-contract.ts` → `CLICK_FILTER_KEYS`, `buildFallbackDataLayerFromFilterKey` | Delete static Technical Fix fallbacks |
| **Remove** | `audit-interaction-utils.ts` → `deriveInteractionType` regex for display | Use `interaction_filter_key` taxonomy only |
| **Remove** | `AUDIT_DETAIL_UI_BY_SCENARIO` | Move GA4 copy to backend `ui_details` on scenario emit |

**Technical Fix rule:**

```typescript
if (shouldShowTechnicalFix(status)) {
  const contract = readExpectedContract(row)
  if (contract) {
    technicalFix = contractToTechnicalFix(contract, isGtm)
    technicalFixAvailable = true
  }
  // No Define Goals fallback, no filter-key fallback
}
```

---

## 5. Per-layer file map

| Concern | Files to touch |
|---------|----------------|
| Registry seed | `backend/data/audit_interaction_registry.json` |
| Blueprint seed | `backend/services/tracking_blueprint_defaults.py` |
| Classification | `backend/services/interaction_discovery/classifier.py` |
| Collectors | `backend/services/interaction_discovery/collectors/*.py` |
| Probes | `backend/services/interaction_probes/*.py` |
| Prescriptive | `backend/services/interaction_probes/prescriptive_probe.py` |
| Comparator | `backend/services/tracking_contract_comparator.py` |
| Contract gen | `backend/services/tracking_contract_generator.py` |
| Persistence | `backend/services/prescriptive_audit_fields.py`, `comprehensive_audit_service.py` |
| API schema | `backend/schemas.py` |
| API routes | `backend/routers/base_routes.py` |
| Frontend utils | `frontend/lib/audit-interaction-utils.ts` |
| Frontend filters | `frontend/lib/audit-results-filters.ts` |
| Frontend contract | `frontend/lib/tracking-contract.ts` |
| Results UI | `frontend/components/audit-results-real.tsx` |
| Tests | `backend/tests/test_tracking_contract_*.py`, `test_prescriptive_*.py`, `frontend/tests/lib/audit-interaction-utils.test.ts` |
| Docs | `docs/tracking-discovery/datalayer/11-Universal-Contract-Logic.md` §13 |

---

## 6. Step-by-step: one new interaction type

Example: **`card_click`** (registry exists; blueprint missing).

### Step 1 — Blueprint (3 platforms)

In `tracking_blueprint_defaults.py`:

- Launch: `_internal_campaign_row(interaction_filter_key="card_click", category_literal="Card", ...)`
- GTM: `_gtm_flat_click_row(interaction_filter_key="card_click", event_name="cta_click", ...)`
- AEP: add row in `_aep_tracking_blueprint_rows()` with XDM `web.webinteraction.linkClicks`

### Step 2 — Verify registry mappings

Confirm in `audit_interaction_registry.json`:

```json
{ "mapping_kind": "placement_filter_key", "source_key": "card_listing", "target_key": "card_click" }
```

### Step 3 — Discovery

`button_collector.py` / CTA path already sets `placement_id`. Classifier resolves via `placement_filter_key`.

### Step 4 — Probe / engine

CTA engine (`cta_tracking`) already exercises card placements. Ensure `enrich_*_cta_scenario_prescriptive` passes `element_metadata` with `placement_id: card_listing`.

### Step 5 — Comparator

No change — generic `compare()` uses blueprint `required_field_paths`.

### Step 6 — Tests

```python
# backend/tests/test_tracking_contract_generator.py
def test_card_click_contract_launch():
    contract = generate_contract("card_click", "adobe_launch", element, session=...)
    assert contract.datalayer_event_name == "internalcampaignClick"
```

### Step 7 — Frontend

No per-key frontend change if contract is persisted — `contractToTechnicalFix()` handles display.

---

## 7. Rollout plan for all 71 types

### Phase A — Platform fixes (all types benefit)

1. Fix `apply_comparison_to_scenario()` → `ui_details` / `gap_details`
2. Ensure `prepare_scenario_db_kwargs()` used everywhere scenarios are saved
3. Frontend: read `gap_details`; gate on `interactionFiltersReady`
4. Remove static Technical Fix fallbacks from frontend

### Phase B — Blueprint batch 1 (15 keys already done)

Validate end-to-end for existing keys on GTM, Launch, AEP.

### Phase C — Blueprint batch 2 (click + navigation + selection = 22 keys)

Add blueprints for keys with probes but no contract:

`button_click`, `card_click`, `image_click`, `menu_navigation`, `hamburger_menu`, `breadcrumb_navigation`, `pagination`, `sidebar_navigation`, `anchor_link_navigation`, `multi_select_dropdown`, `tabs`, `filters`, `sort_selection`, `category_selection`, `modal_interaction`, `alert_popup`, `tooltip`, `side_drawer`, `fullscreen_overlay`, ...

### Phase D — Blueprint batch 3 (hover + scroll subtypes = 9 keys)

`hover_animation`, `hover_tooltip`, `hover_dropdown`, `hover_zoom`, `horizontal_scroll`, `infinite_scroll`, `sticky_scroll`, `scroll_reveal_animation`, `parallax_scroll`

### Phase E — Blueprint batch 4 (input + media + gesture + feedback + auth = 28 keys)

All remaining keys in §8.

### Phase F — De-staticize frontend

Remove regex parsers used for classification/display; keep only structured metadata readers.

---

## 8. Category checklist (71 keys)

Status legend: **BP** = blueprint needed · **OK** = blueprint exists · **Probe** = engine gate

### Page Lifecycle (1)

| Key | Probe | BP | Notes |
|-----|-------|----|-------|
| `page_load` | infrastructure_audit | OK | GA4 infra scenarios map via `scenario_filter_key` |

### Click (10)

| Key | Probe | BP |
|-----|-------|-----|
| `button_click` | cta_tracking | BP |
| `text_link` | cta_tracking | OK |
| `logo_home` | cta_tracking | OK |
| `click_phone` | cta_tracking + probe | OK |
| `click_whatsapp` | cta_tracking + probe | OK |
| `cta` | cta_tracking | OK |
| `click_to_top` | click_to_top_probe | OK |
| `card_click` | cta_tracking | BP |
| `image_click` | image_click_probe | BP |
| `hero_banner` | cta_tracking | OK |
| `popup` | cta_tracking | OK |

### Hover (5)

| Key | Probe | BP |
|-----|-------|-----|
| `hover` | hover_probe | OK |
| `hover_animation` | hover_probe | BP |
| `hover_tooltip` | hover_probe | BP |
| `hover_dropdown` | hover_probe | BP |
| `hover_zoom` | hover_probe | BP |

### Scroll (6)

| Key | Probe | BP |
|-----|-------|-----|
| `scroll` | scroll_depth | OK |
| `horizontal_scroll` | scroll_depth | BP |
| `infinite_scroll` | scroll_depth | BP |
| `sticky_scroll` | scroll_depth | BP |
| `scroll_reveal_animation` | scroll_depth | BP |
| `parallax_scroll` | scroll_depth | BP |

### Input (7)

| Key | Probe | BP |
|-----|-------|-----|
| `text_input` | input_probe | BP |
| `search` | internal_search | OK |
| `form` | form_tracking | OK |
| `checkbox_selection` | input_probe | BP |
| `radio_button_selection` | input_probe | BP |
| `date_picker` | input_probe | BP |
| `file_upload` | input_probe | BP |
| `otp_input` | input_probe | BP |

### Selection (6)

| Key | Probe | BP |
|-----|-------|-----|
| `dropdown` | dropdown_probe | OK |
| `multi_select_dropdown` | selection_probe | BP |
| `tabs` | selection_probe | BP |
| `filters` | selection_probe | BP |
| `sort_selection` | selection_probe | BP |
| `category_selection` | selection_probe | BP |
| `location` | location_probe | OK |

### Popup & Overlay (5)

| Key | Probe | BP |
|-----|-------|-----|
| `modal_interaction` | popup_overlay_probe | BP |
| `alert_popup` | popup_overlay_probe | BP |
| `tooltip` | popup_overlay_probe | BP |
| `side_drawer` | popup_overlay_probe | BP |
| `fullscreen_overlay` | popup_overlay_probe | BP |

### Navigation (6)

| Key | Probe | BP |
|-----|-------|-----|
| `menu_navigation` | navigation_probe | BP |
| `hamburger_menu` | navigation_probe | BP |
| `breadcrumb_navigation` | navigation_probe | BP |
| `pagination` | navigation_probe | BP |
| `sidebar_navigation` | navigation_probe | BP |
| `anchor_link_navigation` | navigation_probe | BP |

### Gesture (5)

| Key | Probe | BP |
|-----|-------|-----|
| `swipe` | gesture_probe | BP |
| `drag_and_drop` | gesture_probe | BP |
| `pinch_zoom` | gesture_probe | BP |
| `pull_to_refresh` | gesture_probe | BP |
| `long_press` | gesture_probe | BP |

### Media (5)

| Key | Probe | BP |
|-----|-------|-----|
| `carousel_slider` | hero_media_probe | BP |
| `video_play_pause` | hero_media_probe | BP |
| `image_zoom` | hero_media_probe | BP |
| `lightbox_interaction` | hero_media_probe | BP |
| `gallery_interaction` | hero_media_probe | BP |

### Feedback (6)

| Key | Probe | BP |
|-----|-------|-----|
| `loading_indicators` | feedback_probe | BP |
| `progress_bars` | feedback_probe | BP |
| `success_messages` | feedback_probe | BP |
| `error_messages` | feedback_probe | BP |
| `toast_notifications` | feedback_probe | BP |
| `confirmation_dialogs` | feedback_probe | BP |

### Authentication (6)

| Key | Probe | BP |
|-----|-------|-----|
| `login` | auth_probe | BP |
| `signup` | auth_probe | BP |
| `password_toggle` | auth_probe | BP |
| `otp_verification` | auth_probe | BP |
| `forgot_password` | auth_probe | BP |
| `social_login` | auth_probe | BP |

**Summary:** 15 OK · **56 need blueprints** (probes largely exist).

---

## 9. Platform matrix

Each blueprint key requires **three rows** in `tracking_blueprint_registry`:

| Platform | `platform` value | Beacon / transport | Contract shape |
|----------|------------------|------------------|----------------|
| Adobe Launch | `adobe_launch` | `s.tl` / `s.t` via `beacon_type` | `adobeDataLayer.push` + AppMeasurement |
| GTM | `gtm` | GA4 collect / dataLayer | Flat `dataLayer.push` |
| AEP Web SDK | `aep_websdk` | `/interact` XDM | `alloy("sendEvent", { xdm: ... })` |

**Comparator branches:** `tracking_contract_comparator.py`

- `_compare_launch()`
- `_compare_gtm()`
- `_compare_aep()`

Adding a blueprint does **not** require comparator changes if `required_field_paths` and `datalayer_event_name` are set correctly.

**Engine selection:** `comprehensive_audit_service._process_url_batch()`

```python
if audit_type_val == "aep_websdk":
    engine = AepWebSdkAuditEngine(...)
else:
    engine = AdvancedAnalyticsAuditEngine(..., audit_type=audit_type_val)
engine.discovery_mode = discovery_mode  # must be "prescriptive"
```

---

## 10. Frontend de-staticization

### Remove (do not extend)

| Artifact | File | Reason |
|----------|------|--------|
| `CLICK_FILTER_KEYS`, `LAUNCH_CLICK_CATEGORY` | `tracking-contract.ts` | Duplicates blueprint registry |
| `buildFallbackDataLayerFromFilterKey()` | `tracking-contract.ts` | Static Technical Fix |
| Define Goals fallback in `enrichAuditRow()` | `audit-interaction-utils.ts` | Bypasses contract |
| `CTA_SCENARIO_RE`, `FORM_SCENARIO_RE`, … | `audit-interaction-utils.ts` | Regex classification |
| `AUDIT_DETAIL_UI_BY_SCENARIO` | `audit-interaction-utils.ts` | Move to backend `ui_details` |
| Regex in `buildClickMetadataSummary()` | `audit-interaction-utils.ts` | Use `element_metadata` only |

### Keep

| Artifact | Reason |
|----------|--------|
| `getFilterKeyLabelSync()` | Reads dynamic registry |
| `resolveInteractionFilterKeySync()` | Mirrors backend resolver |
| `readExpectedContract()` | Reads persisted contract |
| `contractToTechnicalFix()` | Renders contract JSON as snippet |
| `scenarioStatusDisplayLabel()` | Fixed Johari vocabulary |

### Add

| Artifact | Purpose |
|----------|---------|
| `readGapDetails(row)` | Read `gap_details` from top-level or `element_metadata` |
| `buildMetadataFromElementMetadata(meta)` | Placement label from config API (optional: expose `cta_placement` labels via `/audit/interaction-filters`) |
| `interactionFiltersReady` gate | Prevent "Unclassified" flash |

---

## 11. Testing requirements

### Per new blueprint key (× 3 platforms)

| Test | File |
|------|------|
| Contract generation | `backend/tests/test_tracking_contract_generator.py` |
| Comparator PASS/FAIL/WARN | `backend/tests/test_tracking_contract_comparator.py` |
| Probe E2E (optional) | `backend/tests/test_prescriptive_*_probe*.py` |

### Integration

| Test | File |
|------|------|
| Persistence fields | `backend/tests/test_prescriptive_audit_fields.py` |
| Live crawl parity | New: `test_persist_completed_url_live_preserves_prescriptive_fields` |
| API promotion | `test_prescriptive_audit_fields.test_enrich_scenario_api_dict_*` |
| Frontend Detail | `frontend/tests/lib/audit-interaction-utils.test.ts` |
| No fallback TF | Update tests that assert `buildFallbackDataLayerFromFilterKey` |

### Manual QA matrix

For each platform, run a multi-URL crawl audit and verify per interaction row:

- [ ] Interaction Type = registry label (not "Unclassified")
- [ ] Error = `control_label`
- [ ] Metadata = structured fields
- [ ] Issue Type = Johari label
- [ ] Detail = `gap_details` text (not "Prescriptive audit: FAIL")
- [ ] Technical Fix = contract snippet (FAIL/WARN only)

---

## 12. Acceptance criteria

1. **All 71 keys** have active blueprints for `adobe_launch`, `gtm`, and `aep_websdk`.
2. Prescriptive audits never emit `gap_code: no_blueprint` for registry-active keys.
3. Live crawl and final save produce identical scenario columns.
4. Frontend displays **zero** Technical Fix rows sourced from static templates.
5. Detail column shows comparator `gap_details` for prescriptive rows.
6. No new regex-based interaction classification in frontend or backend classifier.
7. Adding a 72nd interaction type requires only: registry row + 3 blueprint rows + collector/probe wiring — no frontend code change.

---

## Appendix — Effort estimate

| Work package | Keys | Effort |
|--------------|------|--------|
| Phase A platform fixes | 71 | 2–3 days |
| Blueprint batch (56 keys × 3 platforms) | 168 rows | 10–15 days (templatable) |
| Frontend de-staticization | — | 2 days |
| Test coverage | — | 3–5 days |

Blueprint rows for similar subtypes (e.g. all `hover_*`) can share a generator function to reduce duplication — add `_hover_subtype_row()`, `_scroll_subtype_row()`, etc. in `tracking_blueprint_defaults.py`.
