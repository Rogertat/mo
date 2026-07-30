# Auto-Implementation Plan — Page Load, Scroll, Click & Hover

**Version:** 1.0.0  
**Date:** 2026-06-29  
**Audience:** Backend, frontend, QA  
**Parent:** [Interaction-Auto-Heal-Dynamic-Fix-Guide.md](./Interaction-Auto-Heal-Dynamic-Fix-Guide.md)  
**Related:** [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md) · [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) · [tracking-discovery/05-Prescriptive-Audit-Comparator.md](./tracking-discovery/05-Prescriptive-Audit-Comparator.md) · [Interaction-Auto-Heal-Subtype-Gap-Fix.md](./Interaction-Auto-Heal-Subtype-Gap-Fix.md) (close-out for 9 unfinished subtypes + page_load)

---

## 1. Purpose

This document is the **category-level technical plan** for auto-implementing (auto-healing) tracking fixes across four interaction families and all their **active subtypes**:

| Category | `taxonomy_category_key` | Active subtypes | Coarse heal bucket |
|----------|-------------------------|-----------------|-------------------|
| **Page Load** | `page_lifecycle` | 1 key + 18 infrastructure `scenario_id`s (3 platforms) | `Page Load` |
| **Scroll** | `scroll` | 6 keys | `Scroll` |
| **Click** | `click` | 13 keys (CTA family 7 + dedicated probes 6) — see §12.1 canonical count | `Click` |

> **Source of truth:** the **canonical subtype counts, AEP scope, `beacon_type` decision logic, runtime-proof rules, and score-delta formula** are in **§12** of this document and in the Dynamic Fix Guide §3.2.1, §3.2.2, §AEP-SCOPE, §VERIFY-SPEC, §SCORE-DELTA. If this document and the Dynamic Fix Guide disagree, §12 / Dynamic §3.2.1 / §AEP-SCOPE / §VERIFY-SPEC wins.
| **Hover** | `hover` | 5 keys | `Hover` |

**Auto-implementation** means: audit FAIL → dynamic deploy plan → Launch/GTM artifacts → runtime verify (with correlation eVar + retries, see §12.4) → PASS on same URL. AEP heal is **out of MVP** (see §AEP-SCOPE in Dynamic Fix Guide).

---

## 2. Shared architecture (all four categories)

Every subtype uses the same pipeline. Category-specific behavior is **data-driven** via registry + blueprint, not separate heal modules.

```mermaid
flowchart TD
    subgraph diagnosis
        A[Engine / probe] --> B[scenario row]
        B --> C{prescriptive_mode?}
        C -->|yes| D[generate_contract filter_key]
        D --> E[compare expected vs observed]
        E --> F[gap_code + expected_contract]
        C -->|no| G[legacy tracking_count PASS/FAIL]
    end
    subgraph auto_implement
        F --> H[heal_gap_resolver]
        H --> I[scoped adobe_heal_plan]
        I --> J[autotag deploy]
        J --> K[adobe_heal_runtime_proof]
        K --> L[log_verification_step]
    end
```

### 2.1 Universal row contract (required on every healable FAIL)

| Field | Set by | Notes |
|-------|--------|-------|
| `interaction_filter_key` | Discovery, probe, or `enrich_*_prescriptive` | Must be non-null before heal |
| `scenario_id` | Engine / probe | Verify target |
| `gap_code` | `tracking_contract_comparator.compare()` | Routes fix actions |
| `expected_contract` | `tracking_contract_generator.generate_contract()` | Deploy payload source |
| `source_url` | Audit session | Proof page |
| `element_metadata` | Probe / CTA worker | Dynamic field bindings |

### 2.2 Gap code → deploy actions (all categories)

| `gap_code` | Launch auto-implement | GTM auto-implement |
|------------|----------------------|-------------------|
| `missing_tracking` | DL push guidance + click/scroll/hover rule + **Send Beacon** (`link` or `page`) | `dataLayer.push` + GA4 event tag |
| `missing_datalayer` | Rule on custom event / direct call + Set Variables | Custom Event trigger |
| `wrong_event` | Fix rule condition to `datalayer_event_name` | Fix GA4 `event_name` |
| `wrong_beacon_type` | Send Beacon → `s.tl` link not `s.tl` page | N/A (event-based) |
| `missing_field` | Add data elements for `required_field_paths` | Add GA4 event parameters |
| `duplicate_tracking` | Single-fire guard on rule | One tag per event |
| `no_blueprint` | Block heal; run Goal Generator or seed blueprint | Same |
| `unclassified_element` | Fix classification only — no deploy | Same |

### 2.3 Core modules (implement once, use everywhere)

| Module | Path | Role |
|--------|------|------|
| Contract generator | `tracking_contract_generator.py` | Subtype → `TrackingContract` |
| Comparator | `tracking_contract_comparator.py` | Observed → `gap_code` |
| Gap resolver | `heal_gap_resolver.py` **(NEW)** | `gap_code` + contract → `HealFixAction[]` |
| Deploy plan | `adobe_heal_plan.py` | Scope goals/metrics to selected rows |
| Runtime proof | `adobe_heal_runtime_proof.py` | Re-probe same scenario on live page |
| Blueprint seeds | `tracking_blueprint_defaults.py` | Default contracts per subtype × platform |
| Registry | `audit_interaction_registry.json` | Keys, gates, `filter_key_to_issue_type` |
| Heal mappings | `heal_interaction_defaults.py` | `scenario_id` → issue type |

---

## 3. Page Load (`page_load`)

### 3.1 Scope

Page load is **infrastructure**, not a user interaction probe. It covers whether analytics loads and fires correctly on initial page view.

| `interaction_filter_key` | `engine_gate` | Coarse heal | Issue types |
|--------------------------|---------------|-------------|-------------|
| `page_load` | `infrastructure_audit` | Page Load | `Tag presence`, `Library validation`, `Tag firing behavior`, `Error page` |

### 3.2 Infrastructure scenario IDs (map to `page_load`)

From `audit_infrastructure_scenarios.py` and registry `scenario_filter_key` mappings:

| Platform | `scenario_id` | Validates |
|----------|---------------|-----------|
| **Launch** | `adobe_launch` | Launch / AppMeasurement present |
| | `adobe_analytics_beacons` | `/b/ss/` page beacons |
| | `adobe_analytics_js` | AppMeasurement library |
| | `rsid_detection` | Report suite ID in beacon |
| | `pagename_detection` | Page name (c7/pev2) in beacon |
| | `multiple_report_suite` | Duplicate RSID / double fire |
| | `multiple_server_calls` | Duplicate page calls |
| **GTM** | `gtm_tag_presence` | GTM container on page |
| | `gtm_library_validation` | dataLayer + gtag/GTM runtime |
| | `gtm_error_detection` | 404 / error page tagging |
| | `ga4_page_view_coverage` | GA4 `page_view` on load |
| | `ga4_duplicate_events` | Duplicate GA4 events |
| | `ga4_business_events_presence` | Business events on load |
| | `ga4_events_without_parameters` | Params on GA4 events |
| | `ga4_multiple_properties` | Multiple GA4 properties |
| **AEP** | `aep_alloy_launch`, `aep_config_id`, `aep_interact_ee`, `aep_page_view` | Alloy / XDM page view |

### 3.3 Current diagnosis state

| Area | Status | Entry point |
|------|--------|-------------|
| Launch detection | Production | `AdvancedAnalyticsAuditEngine` — `_run_adobe_launch_detection`, beacon listeners |
| GTM/GA4 infra | Production | `_run_gtm_tag_presence_audit`, `_generate_ga4_scenarios` |
| Prescriptive contract | **Partial** | Blueprint exists for `page_load` in `tracking_blueprint_defaults.py` (`pagename_detection`) |
| `interaction_filter_key` on rows | Production | Registry maps infra scenarios → `page_load` |

### 3.4 Default tracking contract (Launch)

```text
interaction_filter_key: page_load
datalayer_event_name: pageLoad
datalayer_root: page
event_trigger_type: pageload
beacon_type: page          ← NOT link — critical for heal
required_fields: pageName, pageType
scenario_id: pagename_detection
issue_types: [Tag presence]
```

GTM equivalent uses `page_view` event, no `beacon_type`.

### 3.5 Auto-implementation plan

Page load heal is **different** from click/scroll/hover: deploy targets **global pageload rule** + **Send Beacon (page view)** / **GA4 page_view tag**, not per-element rules.

```mermaid
sequenceDiagram
    participant UI as Audit UI
    participant Plan as adobe_heal_plan
    participant Tag as autotag_main
    participant Proof as runtime_proof

    UI->>Plan: heal pagename_detection FAIL
    Plan->>Plan: infrastructure_heal_requires_pageload_metric() = true
    Plan->>Plan: include pageload metric + global rule
    Plan->>Tag: scoped deploy (skip_global_rule=false)
    Tag->>Tag: pageload rule + Send Beacon s.tl page
    Tag-->>UI: implementation_id
    UI->>Proof: reload URL, capture /b/ss/ pev2
    Proof-->>UI: pagename_detection PASS
```

#### Step-by-step implementation

| Step | Task | File(s) |
|------|------|---------|
| **PL-1** | `infrastructure_heal_requires_pageload_metric()` — already exists | `adobe_heal_plan.py` |
| **PL-2** | When true: force pageload metric in scoped goals; `skip_global_rule=False` | `adobe_heal_plan.py`, `autotag_main.py` |
| **PL-3** | Send Beacon chain for page view (not link) | `adobe_launch_rule_components.py`, [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) |
| **PL-4** | Prerequisite: Launch/GTM snippet detected on audited URL | `audit-adobe-heal-validation.ts` |
| **PL-5** | Proof: reload page, assert `/b/ss/` with `pe=pf` or pagename eVar | `adobe_heal_runtime_proof.py` |
| **PL-6** | GTM: scope `gtm_tag_presence` / `ga4_page_view_coverage` to page_view tag only | `audit-auto-heal-service.ts` GTM branch |
| **PL-7** | UI: infrastructure-specific heal copy; block when container missing | `audit-results-real.tsx` |

#### Gap-specific fixes (page load)

| Typical FAIL | `gap_code` | Auto-implement |
|--------------|------------|----------------|
| No Launch on page | `missing_tracking` | Deploy embed snippet (manual/CMS) + pageload rule — **partial** (container out of scope) |
| Launch loads, no beacon | `missing_tracking` | Global pageload rule + Send Beacon |
| Beacon fires, wrong page name | `missing_field` / `wrong_event` | Data elements: `page.pageName`, rule Set Variables |
| Duplicate page calls | `duplicate_tracking` | Dedupe global rule; single pageload trigger |
| RSID missing | `missing_field` | RSID data element + beacon config |

### 3.6 Acceptance criteria (page load)

- [ ] Healing `pagename_detection` deploys pageload metric + global rule + Send Beacon (page).
- [ ] Post-heal proof: same URL → `pagename_detection` PASS.
- [ ] GTM `ga4_page_view_coverage` heal deploys scoped `page_view` tag only.
- [ ] Heal blocked when no container detected (clear validation message).

---

## 4. Scroll (`scroll` + subtypes)

### 4.1 Subtype inventory

| `interaction_filter_key` | Label | `scenario_id` | Engine | Prescriptive today |
|--------------------------|-------|---------------|--------|-------------------|
| `scroll` | Vertical scroll | `scroll_depth_tracking` | `scroll_depth` — `_build_scroll_depth_scenario` | Yes — `enrich_scroll_scenario_prescriptive` |
| `horizontal_scroll` | Horizontal scroll | `horizontal_scroll_tracking` | `scroll_subtype_probes._audit_horizontal_scroll` | **No** — DOM scan only |
| `infinite_scroll` | Infinite scroll | `infinite_scroll_tracking` | `_audit_infinite_scroll` | **No** |
| `sticky_scroll` | Sticky scroll | `sticky_scroll_tracking` | `_audit_sticky_scroll` | **No** |
| `scroll_reveal_animation` | Scroll reveal | `scroll_reveal_animation_tracking` | `_audit_scroll_reveal` | **No** |
| `parallax_scroll` | Parallax | `parallax_scroll_tracking` | `_audit_parallax_scroll` | **No** |

**Engine gate:** `scroll_depth` (`GATE_SCROLL_DEPTH` in `audit_interaction_scope.py`).

### 4.2 Current diagnosis flow

```text
AdvancedAnalyticsAuditEngine
  → scroll depth analyzer (milestones 25/50/75/100)
  → _build_scroll_depth_scenario() → scroll_depth_tracking
  → enrich_scroll_scenario_prescriptive() [if prescriptive_mode]
  → run_scroll_subtype_audits() → 5 subtype rows (DOM pattern detection)
```

Subtype probes (`scroll_subtype_probes.py`) today:
- Detect DOM patterns (overflow-x containers, height growth, sticky headers, etc.).
- Emit `interaction_filter_key` on the row.
- Do **not** capture beacons or run comparator.

### 4.3 Blueprint status

| Subtype | Launch blueprint | GTM blueprint | AEP blueprint |
|---------|------------------|---------------|---------------|
| `scroll` | Yes — `scrollDepth` / `scroll.percent` | Yes — scroll event | Yes |
| `horizontal_scroll` | **Missing** | **Missing** | **Missing** |
| `infinite_scroll` | **Missing** | **Missing** | **Missing** |
| `sticky_scroll` | **Missing** | **Missing** | **Missing** |
| `scroll_reveal_animation` | **Missing** | **Missing** | **Missing** |
| `parallax_scroll` | **Missing** | **Missing** | **Missing** |

Default vertical scroll contract (`tracking_blueprint_defaults.py`):

```text
datalayer_event_name: scrollDepth
datalayer_root: scroll
event_trigger_type: scroll
beacon_type: o                  # `s.tl` other — see §12.3 (scrolls never use `lnk_o`)
required_fields: [percent]
issue_types: [Scroll depth]
```

### 4.4 Auto-implementation plan

#### 4.4.1 Vertical scroll (`scroll`) — P0

| Step | Task | File(s) |
|------|------|---------|
| **SC-1** | Ensure `interaction_filter_key: scroll` preserved after taxonomy | `audit_interaction_taxonomy.py` |
| **SC-2** | Prescriptive enrich on all audit types (Launch/GTM/AEP) | `advanced_analytics_audit_engine.py`, `aep_websdk_audit_engine.py` |
| **SC-3** | Heal: map `scroll_depth_tracking` → issue `Scroll depth` | Already in `heal_interaction_defaults.py` |
| **SC-4** | Deploy: scroll trigger rule + `scrollDepth` event + milestone vars | `adobe_heal_plan` + autotag `extract_rules` |
| **SC-5** | Proof: programmatic scroll to 50%, capture scroll beacon / GA4 scroll | `adobe_heal_runtime_proof.py` — add scroll action |

**Gap → fix (scroll):**

| `gap_code` | Auto-implement |
|------------|----------------|
| `missing_tracking` | Scroll listener rule + DL `scrollDepth` + Send Beacon `s.tl` other (`pe=o`) — see §12.3 |
| `missing_datalayer` | Site DL push on scroll milestone + rule trigger |
| `wrong_event` | Fix event to `scrollDepth` (Launch) / `scroll` (GTM) |
| `missing_field` | Add `scroll.percent` data element |

#### 4.4.2 Scroll subtypes — P1

For each subtype, extend in **three layers** (same pattern):

| Layer | Work |
|-------|------|
| **Blueprint** | Add row to `tracking_blueprint_defaults.py` |
| **Prescriptive probe** | Wrap subtype audit with `capture_tracking_during` + `compare()` |
| **Heal mapping** | Add `scenario_issue_type` + `filter_key_to_issue_type` in registry |

**Proposed contracts (seed templates):**

| Subtype | `datalayer_event_name` | `event_trigger_type` | `beacon_type` | Notes |
|---------|------------------------|----------------------|---------------|-------|
| `horizontal_scroll` | `horizontalScroll` | `scroll` | `o` | `scroll.axis: horizontal` — see §12.3 |
| `infinite_scroll` | `infiniteScroll` | `scroll` | `o` | Fire on content load after bottom reach — see §12.3 |
| `sticky_scroll` | `stickyScroll` | `scroll` | `o` | Fire when sticky element pins — see §12.3 |
| `scroll_reveal_animation` | `scrollReveal` | `scroll` | `o` | Intersection / reveal milestone — see §12.3 |
| `parallax_scroll` | `parallaxScroll` | `scroll` | `o` | Parallax layer visibility — see §12.3 |

**New function (shared):**

```python
# backend/services/scroll_probes/scroll_subtype_probes.py

async def _audit_with_prescriptive(page, subtype_key, audit_fn, *, prescriptive_mode, platform, session):
    capture = await capture_tracking_during(page, lambda: audit_fn(page))
    scenario = await audit_fn(page)  # or merge capture into audit_fn
    if prescriptive_mode:
        return enrich_scroll_subtype_prescriptive(scenario, subtype_key, capture, platform, session)
    return scenario
```

Add `enrich_scroll_subtype_prescriptive()` in `prescriptive_probe.py` — mirror `enrich_scroll_scenario_prescriptive` but pass `filter_key=subtype_key`.

**Heal scenario mappings to add** (`heal_interaction_defaults.py`):

```python
"horizontal_scroll_tracking": ["Scroll depth"],
"infinite_scroll_tracking": ["Scroll depth"],
"sticky_scroll_tracking": ["Scroll depth"],
"scroll_reveal_animation_tracking": ["Scroll depth"],
"parallax_scroll_tracking": ["Scroll depth"],
```

### 4.5 Files to modify (scroll)

| File | Change |
|------|--------|
| `tracking_blueprint_defaults.py` | 5 subtype blueprint rows × 3 platforms |
| `scroll_subtype_probes.py` | Prescriptive capture + comparator |
| `prescriptive_probe.py` | `enrich_scroll_subtype_prescriptive()` |
| `heal_interaction_defaults.py` | Subtype scenario → issue type |
| `audit_interaction_registry.json` | `filter_key_to_issue_type` for subtypes |
| `adobe_heal_runtime_proof.py` | Scroll + horizontal scroll proof actions |

### 4.6 Acceptance criteria (scroll)

- [ ] `scroll_depth_tracking` prescriptive FAIL → heal deploys scroll rule → verify PASS.
- [ ] Each subtype row has non-null `interaction_filter_key`.
- [ ] Subtype blueprints seeded; prescriptive mode produces `gap_code` (not legacy WARN only).
- [ ] Heal uses subtype contract when user selects subtype FAIL row.

---

## 5. Click (`click` + subtypes)

### 5.1 Subtype inventory

| `interaction_filter_key` | Label | Primary `scenario_id` | Probe / engine | Blueprint (Launch) |
|--------------------------|-------|----------------------|----------------|-------------------|
| `button_click` | Button click | `cta_interaction_*` / `button_click_tracking` | `cta_tracking_engine` | Via `default_click` → `button_click` |
| `text_link` | Text link | `cta_interaction_*` | CTA engine + link collector | Yes |
| `logo_home` | Logo / Home | `cta_interaction_*` | CTA + `logo_home_rule` | Yes |
| `cta` | CTA click | `cta_interaction_*` | CTA engine | Yes — `internalcampaignClick` |
| `hero_banner` | Hero banner | `cta_interaction_*` | CTA + `placement_filter_key` | Yes |
| `popup` | Pop-up | `cta_interaction_*` | CTA + `interaction_kind: popup` | Yes |
| `card_click` | Card click | `cta_interaction_*` | CTA + `card_listing` placement | **Missing blueprint** |
| `click_phone` | Click to phone | `click_to_phone_tracking` | `phone_whatsapp_probe` | Yes |
| `click_whatsapp` | Click to WhatsApp | `click_to_whatsapp_tracking` | `phone_whatsapp_probe` | Yes |
| `dropdown` | Dropdown menu | `dropdown_menu_tracking` | `dropdown_probe` | Yes |
| `location` | Location | `location_interaction_tracking` | `location_probe` | Yes |
| `click_to_top` | Back to top | `click_to_top_tracking` | `click_to_top_probe` | Yes |
| `image_click` | Image click | `image_click_tracking` | `image_click_probe` | **Missing blueprint** |

**Engine gates:** `cta_tracking` (bulk), `dropdown_probe`, `location_probe`, `click_to_top_probe`, `image_click_probe`.

### 5.2 Current diagnosis flow

```mermaid
flowchart LR
    D[Discovery inventory] --> CTA[cta_tracking_engine]
    CTA --> WR[Worker: click + capture beacons]
    WR --> ENRICH[enrich_cta_scenario_prescriptive]
    ENRICH --> KEY[_resolve_cta_filter_key]
    KEY --> CONTRACT[generate_contract]
    PROBES[interaction_probes/runner] --> PHONE[phone_whatsapp]
    PROBES --> DD[dropdown]
    PROBES --> LOC[location]
    PROBES --> TOP[click_to_top]
    PROBES --> IMG[image_click]
    PHONE & DD & LOC & TOP & IMG --> EVAL[evaluate_probe_interaction]
```

**CTA scenario ID pattern:** `cta_interaction_{n}` (dynamic per button).  
**Filter key resolution:** `prescriptive_probe._resolve_cta_filter_key()` uses label, section, placement, `link_kind`, `interaction_kind`, registry resolver.

### 5.3 Default Launch contract (internal campaign clicks)

Most click subtypes share:

```text
datalayer_event_name: internalcampaignClick
datalayer_root: internalCampaign
event_trigger_type: click
beacon_type: lnk_o            # default for <a href>; resolver upgrades to `o` for <button>/programmatic — see §12.3
required_fields: [ctatext, category]
field_bindings: element.text → ctatext, literal category per subtype
```

GTM uses flat `cta_click` with `link_text`, `link_url` (no root object).

### 5.4 Known gaps (click)

| Issue | Impact | Fix |
|-------|--------|-----|
| Taxonomy overwrites probe key to `null` | Unclassified in UI | `audit_interaction_taxonomy.py` — preserve non-null keys |
| `card_click`, `image_click` no blueprint seed | `no_blueprint` on heal | Add to `tracking_blueprint_defaults.py` |
| CTA prescriptive without DL pushes in observed | `missing_datalayer` even when `s.tl` fires | Comparator already distinguishes — heal must wire **both** DL + beacon |
| `cta_interaction_*` not in `heal_interaction_defaults` scenario map | Heal falls back to category string | Prefix map: `cta_interaction_` → `Button / CTA` (registry has `is_cta_interaction_scenario_id`) |

### 5.5 Auto-implementation plan

#### 5.5.1 CTA family (`button_click`, `text_link`, `logo_home`, `cta`, `hero_banner`, `popup`, `card_click`) — P0

| Step | Task | File(s) |
|------|------|---------|
| **CK-1** | Fix taxonomy key preservation | `audit_interaction_taxonomy.py` |
| **CK-2** | Seed `card_click` blueprint (category: `Card Click`) | `tracking_blueprint_defaults.py` |
| **CK-3** | `enrich_cta_scenario_prescriptive` — include DL pushes from `__healProofPushes` in observed | `prescriptive_probe.py`, `cta_tracking_engine.py` |
| **CK-4** | Heal plan: one rule per selected `cta_interaction_{n}` metric match | `adobe_heal_plan.py`, `find_matching_metric_for_row` |
| **CK-5** | Deploy: click trigger + Set Variables + Send Beacon (`decide_beacon_type` — `lnk_o` for `<a href>`, `o` for `<button>`/programmatic — see §12.3) | `adobe_launch_rule_components.py` |
| **CK-6** | Proof: re-click same selector from `element_metadata.selector` | `adobe_heal_runtime_proof.py` |

**Per-subtype category literals** (for `internalCampaign.category`):

| Subtype | `category` literal |
|---------|-------------------|
| `cta` | Internal Campaign |
| `text_link` | Text Link |
| `logo_home` | Logo / Home |
| `hero_banner` | Hero Banner |
| `popup` | Pop-up |
| `card_click` | Card Click |
| `button_click` | Button Click |

#### 5.5.2 Dedicated click probes — P0

| Subtype | Probe | Prescriptive | Heal proof action |
|---------|-------|--------------|-------------------|
| `click_phone` | `phone_whatsapp_probe` | `evaluate_probe_interaction` | Click `tel:` link |
| `click_whatsapp` | `phone_whatsapp_probe` | Same | Click WhatsApp link |
| `dropdown` | `dropdown_probe` | Same | Open dropdown + select |
| `location` | `location_probe` | Same | Click location control |
| `click_to_top` | `click_to_top_probe` | Same | Click back-to-top |
| `image_click` | `image_click_probe` | Same | Click image link |

| Step | Task | File(s) |
|------|------|---------|
| **CK-7** | Seed `image_click` blueprint (`link_kind: image_click`) | `tracking_blueprint_defaults.py` |
| **CK-8** | Generalize runtime proof beyond phone/WhatsApp | `adobe_heal_runtime_proof.py` |
| **CK-9** | Scenario mappings already exist for probe IDs | `heal_interaction_defaults.py` ✓ |

**Gap → fix (click family):**

| `gap_code` | Auto-implement |
|------------|----------------|
| `missing_tracking` | Full chain: site `internalcampaignClick` push + Launch click rule + `s.tl` (beacon type from `decide_beacon_type`, see §12.3) |
| `missing_datalayer` | DL push snippet + rule on custom event (beacon may already fire) |
| `wrong_beacon_type` | Send Beacon action: `lnk_o` (`pe=lnk_o`) — only valid for `<a href>` elements. Resolver picks `o` for `<button>`; never `page`. |
| `wrong_event` | Fix to `internalcampaignClick` (Launch) / `cta_click` (GTM) |
| `missing_field` | Data elements: `internalCampaign.ctatext`, `.category` |

### 5.6 Files to modify (click)

| File | Change |
|------|--------|
| `audit_interaction_taxonomy.py` | Preserve `interaction_filter_key` |
| `tracking_blueprint_defaults.py` | `card_click`, `image_click` rows |
| `prescriptive_probe.py` | DL pushes in CTA observed; `_resolve_cta_filter_key` tests |
| `cta_tracking_engine.py` | Pass datalayer capture to enrich |
| `adobe_heal_runtime_proof.py` | Generic click proof by `interaction_filter_key` |
| `heal_gap_resolver.py` **(NEW)** | `decide_beacon_type` (see Dynamic §3.2.1, Category §12.3) — not a blanket `link` |

### 5.7 Acceptance criteria (click)

- [ ] `cta_interaction_*` FAIL with `missing_datalayer` → heal deploys click rule + DL contract → verify PASS.
- [ ] `click_phone` / `dropdown` / `image_click` each heal through same orchestrator.
- [ ] `wrong_beacon_type` deploy changes Send Beacon to link, not page.
- [ ] No `interaction_filter_key: null` on CTA rows after taxonomy fix.

---

## 6. Hover (`hover` + subtypes)

### 6.1 Subtype inventory

| `interaction_filter_key` | Label | `scenario_id` | Probe | Prescriptive |
|--------------------------|-------|---------------|-------|--------------|
| `hover` | Hover highlight | `hover_interaction_tracking` / `gtm_hover_tracking` / `aep_hover_tracking` | `hover_probe.py` | Yes — `evaluate_probe_interaction` |
| `hover_animation` | Hover animation | `hover_animation_tracking` | `hover_subtype_probes.py` | Yes — `evaluate_probe_interaction` |
| `hover_tooltip` | Hover tooltip | `hover_tooltip_tracking` | `hover_subtype_probes.py` | Yes |
| `hover_dropdown` | Hover dropdown | `hover_dropdown_tracking` | `hover_subtype_probes.py` | Yes |
| `hover_zoom` | Hover zoom | `hover_zoom_tracking` | `hover_subtype_probes.py` | Yes |

**Engine gate:** `hover_probe` (`GATE_HOVER_PROBE`). Runs **before** CTA clicks in the audit pipeline.

### 6.2 DOM selectors (subtype probes)

From `hover_subtype_probes.py`:

| Subtype | Selector focus |
|---------|----------------|
| `hover_tooltip` | `[aria-describedby]`, `[data-tooltip]`, `[title]` |
| `hover_dropdown` | `[aria-haspopup]`, `.dropdown-toggle`, `[data-hover]` |
| `hover_animation` | `[class*="animate"]`, `[class*="transition"]` |
| `hover_zoom` | `[class*="zoom"]`, `[class*="magnify"]`, `img` |

### 6.3 Blueprint status

| Subtype | Launch blueprint | GTM | AEP |
|---------|------------------|-----|-----|
| `hover` | Yes — `hover` / `hover.element` | Yes | Yes |
| `hover_animation` | **Missing** | **Missing** | **Missing** |
| `hover_tooltip` | **Missing** | **Missing** | **Missing** |
| `hover_dropdown` | **Missing** | **Missing** | **Missing** |
| `hover_zoom` | **Missing** | **Missing** | **Missing** |

Default `hover` contract:

```text
datalayer_event_name: hover
datalayer_root: hover
event_trigger_type: mouseover
beacon_type: o                # `s.tl` other — see §12.3 (hover never uses `lnk_o`)
required_fields: [element]
field_bindings: element.text → element
issue_types: [Hover]
```

### 6.4 Auto-implementation plan

#### 6.4.1 Base hover (`hover`) — P0

| Step | Task | File(s) |
|------|------|---------|
| **HV-1** | Prescriptive on Launch/GTM/AEP via `run_hover_probe` | `hover_probe.py` ✓ |
| **HV-2** | Heal mapping: `hover_interaction_tracking` → `Hover` | `heal_interaction_defaults.py` ✓ |
| **HV-3** | Deploy: mouseover/custom event rule + `hover` DL + `s.tl` other beacon (`pe=o`) — see §12.3 | autotag |
| **HV-4** | Proof: `page.hover(selector)` + capture tracking | `adobe_heal_runtime_proof.py` |

#### 6.4.2 Hover subtypes — P1

| Step | Task | File(s) |
|------|------|---------|
| **HV-5** | Seed 4 subtype blueprints (extend base `hover` contract) | `tracking_blueprint_defaults.py` |
| **HV-6** | Registry `filter_key_to_issue_type` → `Hover` for subtypes | `audit_interaction_registry.json` |
| **HV-7** | Heal scenario map for `hover_*_tracking` IDs | `heal_interaction_defaults.py` |
| **HV-8** | Subtype-specific proof (dropdown may need `post_hover_check`) | `hover_subtype_probes.py`, runtime proof |

**Proposed subtype contract deltas:**

| Subtype | `datalayer_event_name` | Extra fields |
|---------|------------------------|--------------|
| `hover_animation` | `hoverAnimation` | `hover.subtype: animation` |
| `hover_tooltip` | `hoverTooltip` | `hover.tooltipText` |
| `hover_dropdown` | `hoverDropdown` | `hover.menuId` |
| `hover_zoom` | `hoverZoom` | `hover.zoomLevel` |

**Gap → fix (hover family):**

| `gap_code` | Auto-implement |
|------------|----------------|
| `missing_tracking` | mouseover rule + `hover` event + `s.tl` other beacon (`pe=o`) — see §12.3 |
| `missing_datalayer` | DL push on mouseenter + rule trigger |
| `wrong_event` | Fix to subtype event name |
| `missing_field` | `hover.element` data element |

**Note:** Many sites do not track hover — product should show WARN/blocker when Define Goals has no Hover metrics.

### 6.5 Files to modify (hover)

| File | Change |
|------|--------|
| `tracking_blueprint_defaults.py` | 4 subtype rows × 3 platforms |
| `heal_interaction_defaults.py` | `hover_*_tracking` scenario mappings |
| `audit_interaction_registry.json` | `filter_key_to_issue_type` for subtypes |
| `adobe_heal_runtime_proof.py` | Hover + subtype proof actions |
| `heal_gap_resolver.py` | `event_trigger_type: mouseover` profile |

### 6.6 Acceptance criteria (hover)

- [ ] `hover_interaction_tracking` prescriptive heal → verify PASS on same control.
- [ ] `hover_dropdown_tracking` has blueprint + heal path (not `no_blueprint`).
- [ ] Inventory-first probe path used when discovery row exists (`_run_from_inventory`).

---

## 7. Cross-category implementation matrix

### 7.1 Priority summary

| Priority | Category | Subtype scope | Blocker |
|----------|----------|---------------|---------|
| **P0** | Page Load | `pagename_detection`, `gtm_tag_presence` | Send Beacon + global rule |
| **P0** | Scroll | `scroll` | Proof driver |
| **P0** | Click | `cta`, probes (`click_phone`, `dropdown`, …) | Taxonomy key fix + `card_click`/`image_click` blueprints |
| **P0** | Hover | `hover` | Proof driver |
| **P1** | Scroll | 5 subtypes | Blueprints + prescriptive wrap |
| **P1** | Hover | 4 subtypes | Blueprints + heal mappings |
| **P2** | Click | All keys | `heal_gap_resolver` + scoped verify |
| **P2** | Page Load | All infra scenarios | Full closed loop per [Interaction-Crawl-Heal-Gap-Fix-Guide §4](./Interaction-Crawl-Heal-Gap-Fix-Guide.md) |

### 7.2 Blueprint seed checklist (missing today)

Add to `tracking_blueprint_defaults.py` and DB seed:

```text
# Click
card_click, image_click

# Scroll subtypes
horizontal_scroll, infinite_scroll, sticky_scroll, scroll_reveal_animation, parallax_scroll

# Hover subtypes
hover_animation, hover_tooltip, hover_dropdown, hover_zoom
```

**Total new blueprint rows:** 11 keys × 3 platforms = **33 rows**.

### 7.3 Heal mapping checklist (missing today)

Add to `heal_interaction_defaults.py` `MAPPING_KIND_SCENARIO_ISSUE_TYPE`:

```text
horizontal_scroll_tracking      → Scroll depth
infinite_scroll_tracking        → Scroll depth
sticky_scroll_tracking          → Scroll depth
scroll_reveal_animation_tracking → Scroll depth
parallax_scroll_tracking        → Scroll depth
hover_animation_tracking        → Hover
hover_tooltip_tracking          → Hover
hover_dropdown_tracking         → Hover
hover_zoom_tracking             → Hover
image_click_tracking            → Button / CTA   (registry only today)
```

### 7.4 Registry `filter_key_to_issue_type` (missing for subtypes)

Add to `audit_interaction_registry.json` for scroll/hover subtypes:

```json
{ "mapping_kind": "filter_key_to_issue_type", "source_key": "horizontal_scroll", "target_key": "Scroll depth" }
```

(Repeat for each scroll/hover subtype.)

---

## 8. Verify & proof actions per category

| Category | Proof action on page | Pass signal |
|----------|---------------------|-------------|
| Page Load | `page.reload()` | `/b/ss/` page beacon or GA4 `page_view` |
| Scroll (`scroll`) | `window.scrollTo(0, 50% height)` | `scrollDepth` DL + `s.tl` other beacon (`pe=o`) — see §12.3 |
| Scroll subtypes | Subtype-specific scroll (horizontal `scrollLeft`, etc.) | Contract event + `s.tl` other beacon |
| Click | `page.click(selector)` from `element_metadata` | `internalcampaignClick` + `s.tl` (`pe=lnk_o` for `<a href>` / `pe=o` for `<button>`) — see §12.3 |
| Hover | `page.hover(selector)` | `hover` event + `s.tl` other beacon (`pe=o`) — see §12.3 |

Implement in `adobe_heal_runtime_proof.build_runtime_proof_contracts()`:

```python
PROOF_ACTION_BY_FILTER_KEY = {
    "scroll": "scroll_vertical",
    "horizontal_scroll": "scroll_horizontal",
    "click_phone": "click_tel",
    "hover": "hover",
    "hover_dropdown": "hover_dropdown",
    "page_load": "reload",
    # ...
}
```

---

## 9. Frontend touchpoints

| UI behavior | File |
|-------------|------|
| Show heal for row when `heal_supported` + non-null key | `audit-results-real.tsx` |
| Category-specific confirm copy | `audit-adobe-heal-validation.ts` |
| Pass `expected_contract` + `gap_code` in heal context | `audit-auto-heal-service.ts` |
| Infrastructure heal blocker dialog | `audit-adobe-heal-blockers-dialog.tsx` |
| Technical fix snippet from contract | `audit-interaction-utils.ts` → `buildTechnicalFixSnippet` |

---

## 10. Test plan

| Test file | Coverage |
|-----------|----------|
| `test_heal_gap_resolver.py` | Parametrize all 23 active keys × gap codes |
| `test_tracking_blueprint_coverage.py` | Every active key has Launch blueprint |
| `test_prescriptive_scroll_subtypes.py` | Subtype prescriptive enrich |
| `test_prescriptive_hover_subtypes.py` | Subtype prescriptive enrich |
| `test_cta_taxonomy_key_preservation.py` | Keys survive `apply_interaction_filter_keys` |
| `test_adobe_heal_runtime_proof_click.py` | Click proof contracts |
| `test_infrastructure_heal_plan.py` | `pagename_detection` includes pageload metric |

---

## 11. Document map

| Topic | Document |
|-------|----------|
| Overall dynamic heal architecture | [Interaction-Auto-Heal-Dynamic-Fix-Guide.md](./Interaction-Auto-Heal-Dynamic-Fix-Guide.md) |
| Null key / Unclassified fixes | [Unclassified-And-Click-Key-Fix-Guide.md](./Unclassified-And-Click-Key-Fix-Guide.md) |
| Page load Send Beacon | [Adobe-Launch-Send-Beacon-Auto-Heal.md](./Adobe-Launch-Send-Beacon-Auto-Heal.md) |
| Platform capability gaps | [Interaction-Crawl-Heal-Gap-Fix-Guide.md](./Interaction-Crawl-Heal-Gap-Fix-Guide.md) |
| Prescriptive comparator | [tracking-discovery/05-Prescriptive-Audit-Comparator.md](./tracking-discovery/05-Prescriptive-Audit-Comparator.md) |
| Heal ↔ deploy wiring | [tracking-discovery/07-Heal-Deploy-Integration.md](./tracking-discovery/07-Heal-Deploy-Integration.md) |

---

## 12. Summary

### 12.1 Reconciled subtype counts (single source of truth)

Counts below are canonical. The Dynamic Fix Guide §6.1, §6.3, §7.4, and §11 must reference this table, not their own internal counts.

| Category | Active subtypes | Engine gate | Blueprint rows needed (Launch + GTM + AEP) |
|----------|-----------------|-------------|----------------------------------------------|
| **Page Load** | 1 (`page_load`) + 18 infra scenario IDs (3 platforms) | `infrastructure_audit` | `page_load` × 3 platforms |
| **Scroll** | 6 (`scroll`, `horizontal_scroll`, `infinite_scroll`, `sticky_scroll`, `scroll_reveal_animation`, `parallax_scroll`) | `scroll_depth` (`GATE_SCROLL_DEPTH`) | 6 × 3 = **18** |
| **Click** | 11 (`button_click`, `text_link`, `logo_home`, `cta`, `card_click`, `hero_banner`, `popup`, `click_phone`, `click_whatsapp`, `dropdown`, `location`, `click_to_top`, `image_click` — note: 13 listed in Dynamic, 11 active. Reconcile in registry pass) — **CTA family: 7, dedicated probes: 6, total 13** (13 × 3 = 39); of these, `cta_family + image_click + card_click` are P0/P1 | `cta_tracking` + 5 probe gates | **CTA family 7 + dedicated probes 6 = 13 × 3 = 39** |
| **Hover** | 5 (`hover`, `hover_animation`, `hover_tooltip`, `hover_dropdown`, `hover_zoom`) | `hover_probe` (`GATE_HOVER_PROBE`) | 5 × 3 = **15** |

**Total active subtype keys: 1 + 6 + 13 + 5 = 25.** Total new blueprint rows: 3 + 18 + 39 + 15 = **75 rows** (was 33 in original §7.2 — updated).

> AEP column reflects **diagnosis only** for this MVP. Heal for AEP is out of scope per Dynamic Fix Guide §AEP-SCOPE. AEP-blueprint rows are seeded for diagnosis and future heal; their presence in the table must not imply AEP heal is supported.

### 12.2 Readiness summary

| Category | Subtypes | Ready to auto-implement today | Needs blueprint / wiring |
|----------|----------|------------------------------|--------------------------|
| **Page Load** | 1 + infra IDs | Partial — plan exists, Send Beacon gap | Global rule + verify loop |
| **Scroll** | 6 | `scroll` only (prescriptive) | 5 subtypes: blueprint + prescriptive wrap + **`beacon_type` decision fix (see §12.3)** |
| **Click** | 13 | 11 with blueprints | `card_click`, `image_click` + taxonomy fix + **`beacon_type` decision fix** |
| **Hover** | 5 | `hover` only | 4 subtypes: blueprint + heal mappings + **`beacon_type` decision fix** |

### 12.3 `beacon_type` decision matrix (replaces "universal link" assumption)

The previous table §5.6 and §4.4.2 claimed `beacon_type: link` for all clicks / scrolls. That is incorrect: AppMeasurement `s.tl` with `link` (`pe=lnk_o`) requires a tracked link element with an `href`. Buttons without `<a href>` and Scroll/Hover events must use `pe=o` (other).

| Element / event type | `beacon_type` (AppMeasurement `s.tl` payload) |
|----------------------|----------------------------------------------|
| Page load (`event_trigger_type=pageload`) | `s.t()` page view — **do NOT use `s.tl`** |
| `<a href="...">` click | `s.tl` with `lnk_o` (link) |
| `<button>` click / `<a>` without href / programmatic CTA | `s.tl` with `o` (other) |
| Scroll (`scroll`, `horizontal_scroll`, `infinite_scroll`, etc.) | `s.tl` with `o` (other) — **never `link`** |
| Hover (`hover`, `hover_dropdown`, etc.) | `s.tl` with `o` (other) — **never `link`** |
| Form submit | `s.tl` with `o` (other) unless `<a href>` |

Implementation: replace the hardcoded "link" everywhere with a call into `heal_gap_resolver.decide_beacon_type(contract, element_context)` (Dynamic Fix Guide §3.2.1).

### 12.4 Verification & rollback (mirrors Dynamic Guide §VERIFY-SPEC, §Phase 6)

Per-row runtime proof must:

1. Generate a `correlation_id` in the resolver, propagate it into Launch custom eVar, propagate to runtime proof.
2. Run up to **3 attempts**, **1.5 s** apart.
3. Match beacons on event name **and** correlation eVar. Match on event name alone = `LOW_CONFIDENCE` (manual re-audit required).
4. Negative control: an unrelated filter_key should NOT fire as a side effect.
5. On `LOW_CONFIDENCE` or `FAIL`: orchestrator invokes `heal_gap_resolver.rollback(token)` where supported; otherwise writes a manual-revert note to the heal record.

### 12.5 Next implementation order (corrected)

1. **Phase 0 gate test** — `test_interaction_filter_key_preservation.py` (Dynamic §3.2.2).
2. **Taxonomy key fix** (click) — `audit_interaction_taxonomy.py` preserve non-null keys.
3. **`heal_gap_resolver.py`** — implement exact API from Dynamic §3.2.1; add `decide_beacon_type`; add `rollback`.
4. **Missing blueprints** (75 rows total — catalog from §12.1) into `tracking_blueprint_defaults.py` + DB seed + admin UI.
5. **`InteractionHealOrchestrator`** — wires §3 above to plan + autotag + runtime proof.
6. **Runtime proof drivers** — generalize `adobe_heal_runtime_proof.py` to all coarse + subtype action profiles (Dynamic §VERIFY-SPEC).
7. **Page load Send Beacon closed loop** — `pagename_detection` verify, correlation eVar.
8. **Operational hardening (Dynamic §Phase 6)** — async execution, concurrency lock, rollback, per-platform capabilities, step-log wiring.
9. **AEP heal** — out of scope per Dynamic §AEP-SCOPE; begin follow-up epic after #8 ships green.
