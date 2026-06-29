# Interaction Categories 1–4 — Backend Program Logic

**Version:** 1.2.0  
**Date:** 2026-06-29  
**Audience:** Backend engineers  
**Related:** [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) · [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md) · [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) · [crawl-flow.md](./crawl-flow.md) · [filter_implementation.md](./filter_implementation.md)

**Changelog (1.2.0):** Aligned §2.3–§2.5, §4.1, §5.1, §6.1, §7, and §11 with current code — `AuditPipeline`, shared browser/page reuse, internal inventory when `discovery_mode=off`, inventory-fed probes, per-stage timing, and `INTERACTION_CRAWL` logs.

**Changelog (1.1.0):** Added §11 known limitations and link to performance improvement roadmap.

This document explains **how the backend code implements** each interaction subtype listed in §13 of the Technical Guide (implementation status summary). It maps registry keys → engine gates → Python modules → runtime logic.

---

## 1. Program entry and control flow

### 1.1 Where audits start

```text
POST audit request
    → comprehensive_audit_service.create_comprehensive_audit()
        → crawl_page()                    # optional URL list
        → _process_url_batch()            # up to 6 URLs in parallel
            → AdvancedAnalyticsAuditEngine.run_comprehensive_audit()   # launch / gtm
            → AepWebSdkAuditEngine.run_comprehensive_audit()           # aep_websdk
```

Each URL gets an isolated Playwright browser context. All interaction logic in categories 1–4 runs **inside this per-URL engine loop**.

### 1.2 Scope gating (`interaction_scope`)

Before any engine runs, `InteractionScopeRunner` is built from the request’s `interaction_scope` list (subtype keys like `scroll`, `click_phone`, `cta`).

| Helper | File | Question it answers |
|--------|------|---------------------|
| `infrastructure_enabled()` | `audit_interaction_scope.py` | Run page-load / tag presence scenarios? |
| `full_cta_tracking_enabled()` | same | Run heavy CTA click engine? |
| `scroll_depth_enabled()` | same | Run scroll analyzer? |
| `interaction_probes_enabled()` | same | Run light probes (phone, hover, click-to-top, …)? |
| `gate_enabled(runner, engine_gate)` | same | Is this engine gate allowed? |

**Logic:**

- If `interaction_scope` is **empty/null** → all active gates run (full audit).
- If **set** → only subtype keys whose `engine_gate` matches are executed; others log `Skipping …` and return early.

Registry rows (`engine_gate`, `execution_profile`, `is_active`) come from `audit_interaction_filter_service.get_audit_interaction_filters()` backed by `audit_interaction_registry.json` / DB.

At audit start, `validate_interaction_scope_for_audit_type()` returns **422** if the request includes subtype keys not supported for the audit platform (e.g. AEP-only keys on a Launch audit). The start response includes `supported_interaction_keys` for the UI (`interaction-scope-picker.tsx` disables unsupported options via `GET /api/diagnosis/capabilities`).

### 1.3 Three execution modes per interaction

| Mode | Trigger | What happens |
|------|---------|--------------|
| **Discovery** | `discovery_mode`: `inventory_only` or `prescriptive` | DOM scan only; no PASS/FAIL |
| **Audit (legacy)** | `discovery_mode`: `off` | Click/hover/scroll; PASS/FAIL from beacon counts |
| **Prescriptive** | `discovery_mode`: `prescriptive` | Audit + compare to blueprint contract (`gap_code`) |

---

## 2. Shared backend mechanisms

### 2.1 Classification resolver

**File:** `audit_interaction_filter_mappings.py` → `AuditInteractionFilters.resolve_filter_key(scenario_id, element_metadata)`

Priority when mapping DOM facts → `interaction_filter_key`:

```text
1. link_kind          → link_kind_filter_key map     (tel → click_phone, …)
2. interaction_kind   → interaction_kind_filter_key  (click_to_top → click_to_top, …)
3. logo_home_rule     → placement_id + nav_role      (header_nav + logo_home → logo_home)
4. placement_id       → placement_filter_key         (hero_banner → hero_banner)
5. scenario_id        → scenario_filter_key          (scroll_depth_tracking → scroll)
6. scenario_id prefix → scenario_filter_key_prefix   (form_tracking_* → form)
7. (audit CTA only)   → default_click_filter_key     (button_click) — NOT used in discovery classifier
```

**Discovery classifier:** `interaction_discovery/classifier.py` → `classify_interaction()` — same resolver, **no** default click fallback.

### 2.2 Prescriptive probe pipeline

**File:** `interaction_probes/prescriptive_probe.py`

Used by light probes (phone, WhatsApp, hover, click-to-top) and enrichment helpers (CTA, scroll):

```text
generate_contract(filter_key, platform, element)     # tracking_contract_generator.py
    ↓
capture_tracking_during(page, action)              # beacon_capture.py — run click/hover, collect beacons + dataLayer
    ↓
build_observed_tracking(beacons, datalayer_pushes)
    ↓
compare(expected, observed)                        # tracking_contract_comparator.py
    ↓
apply_comparison_to_scenario() → gap_code, expected_contract, observed_contract
```

### 2.3 Discovery inventory pipeline

**File:** `interaction_discovery/discovery_engine.py` → `discover_interactions_on_page()`

```text
collect_link_candidates(page)      # via collector_registry.collect_all_candidates
collect_button_candidates(page)
collect_form_candidates(page)
collect_search_candidates(page)
    ↓
for each candidate:
    classify_interaction(element_metadata)
    optional: generate_contract() if include_contracts
    ↓
filter_discoveries_by_scope(interaction_scope)
    ↓
List[DiscoveredInteraction] → engine._interaction_inventory + technical_details
```

**Hook from audit engine:** `interaction_discovery/engine_hooks.py` → `run_interaction_discovery_for_engine()`

| `discovery_mode` | Discovery behaviour |
|------------------|---------------------|
| `inventory_only` / `prescriptive` | Full discovery run; contracts when prescriptive |
| `off` + interaction engines scoped | **Internal inventory** — same collectors run once; stored on `engine._interaction_inventory` for CTA/probes (no PASS/FAIL from discovery alone) |
| `off` + no interaction engines | Discovery skipped |

Collectors and discovery summary emit structured **`INTERACTION_CRAWL`** logs (`interaction_crawl_logging.py`) — grep audit logs for `collector_run`, `discovery_summary`, `scope_plan`.

### 2.4 Per-URL interaction pipeline (Launch / AEP)

**Files:** `audit_pipeline/presets.py`, `audit_pipeline/pipeline.py`, `audit_pipeline/helpers.py` → `run_interaction_pipeline()`

Infrastructure (page load) runs **before** the pipeline. Interaction stages run in order with per-stage timing (`AuditStageTimer`):

```text
1. _initialize_browser() · page.goto(url)
2. _detect_adobe_analytics() / GTM or AEP infra   → page_load scenarios
3. run_interaction_pipeline():
       discovery          → _run_interaction_discovery()
       hover_probe        → _run_hover_probe()        # before CTA mutates page
       cta_tracking       → _run_cta_tracking_analysis()
       form_tracking      → _run_form_tracking_analysis()
       scroll_depth       → _run_scroll_depth_analysis()
       interaction_probes → _run_interaction_probes()  # phone · whatsapp · dropdown · location · click_to_top
       internal_search    → _run_internal_search_probe()
4. Merge scenarios · score · persist
```

**GTM** uses the same pipeline with stage order **form → CTA → scroll** (see `build_gtm_interaction_specs()`).

Each stage logs `INTERACTION_CRAWL pipeline_stage` (started / completed / skipped) when an `audit_logger` is attached.

### 2.5 Shared inventory and browser reuse (audit path)

| Engine | Browser source | DOM source |
|--------|----------------|------------|
| Main audit | Shared batch browser or `audit_browser_pool` · one context per URL | `self.page` |
| CTA (Launch, no proxies) | **Same `self.page`** via `shared_page=` → `run_launch_cta_tracking_with_page()` | `interaction_inventory` first, then `CTA_LOCATOR_SELECTOR` DOM fallback |
| CTA (proxies enabled) | `run_parallel_analysis()` — worker browsers | Inventory when passed |
| Scroll (audit path) | **Same `self.page`** — `run_scroll_depth_analysis(page, url, …)` | N/A (milestone scroll on current page) |
| Hover / phone / WhatsApp / search | **Same `self.page`** | `interaction_inventory` first via `inventory_utils`, DOM selector fallback |

**Standalone CLI** (`ScrollDepthAnalyzer.analyze_scroll()`, dev CTA workers) may still launch their own browser — not used by the audit engine loop.

---

## 3. Category 1 — Page Lifecycle

### 3.1 Page Load (`page_load`)

| Field | Value |
|-------|-------|
| Registry key | `page_load` |
| Engine gate | `infrastructure_audit` |
| Scope check | `infrastructure_enabled()` |

#### Backend logic

1. **Navigate** — Playwright opens URL; network listeners attach for Adobe `/b/ss/`, GA4 `/g/collect`, AEP `/interact`.
2. **Detect tags** — `_detect_adobe_analytics()` (Launch) or `_collect_ga4_hits_only()` (GTM) or AEP alloy detection.
3. **Emit scenarios** — Each infrastructure check becomes a scenario row with a fixed `scenario_id`:

| scenario_id | Maps to filter key |
|-------------|-------------------|
| `adobe_launch` | `page_load` |
| `adobe_analytics_beacons` | `page_load` |
| `rsid_detection`, `pagename_detection` | `page_load` |
| `gtm_tag_presence`, `gtm_library_validation` | `page_load` |
| `ga4_page_view_coverage` | `page_load` |
| `aep_page_view`, `aep_alloy_launch` | `page_load` |

4. **Post-classification** — Frontend/results layer calls `resolve_filter_key(scenario_id, …)` using `scenario_filter_key` mappings in the registry.

#### Discovery / prescriptive / heal

| Capability | Logic |
|------------|-------|
| Discovery | N/A — one implicit page view per URL (no DOM collector) |
| Audit | Live — always first step when infrastructure gate is enabled |
| Prescriptive | Live — infrastructure scenarios can carry `expected_contract` when prescriptive mode is on |
| Heal | Partial — pageload metrics and Send Beacon chain; see heal issue type `Tag presence` |

**Key files:** `advanced_analytics_audit_engine.py`, `aep_websdk_audit_engine.py`, `audit_interaction_filter_mappings.py` (scenario → `page_load` mappings)

---

## 4. Category 2 — Click Interactions

Click subtypes use **two execution paths**:

| Path | Gate | Module |
|------|------|--------|
| Heavy CTA sweep | `cta_tracking` | `cta_tracking_engine.py` |
| Light probes | `cta_tracking` (light) or dedicated probe gates | `interaction_probes/*.py` |

---

### 4.1 Button click (`button_click`)

| Stage | Logic |
|-------|-------|
| **Discovery** | `button_collector.py` finds `button`, `[role=button]`, `.btn`. Classifier often returns `null` unless placement/link signals exist. Generic buttons classified at **audit** time via `default_click_filter_key` → `button_click`. |
| **Audit** | `full_cta_tracking_enabled()` → `cta_tracking_engine.run_cta_tracking_analysis(shared_page=self.page, interaction_inventory=…)`. Reuses the audit page when web proxies are off; falls back to `run_parallel_analysis()` (worker browsers) only when proxy rotation is enabled. |
| **Classification** | `resolve_filter_key()` with no specific metadata → `default_click_filter_key` = `button_click`. |
| **Prescriptive** | `enrich_cta_scenario_prescriptive()` / `enrich_gtm_cta_scenario_prescriptive()` / `enrich_aep_cta_scenario_prescriptive()` — `_resolve_cta_filter_key()` returns `cta` unless hero/logo/popup keywords; generic buttons often map to `cta` in prescriptive enricher, registry default is `button_click`. |

**Execution profile:** `heavy` — triggers full CTA engine when in scope.

---

### 4.2 Text link click (`text_link`)

| Stage | Logic |
|-------|-------|
| **Discovery** | `link_collector.py` — non-tel, non-WhatsApp anchors (`http`, `/`, `#`). Sets `placement_id` via `read_cta_placement()`. |
| **Audit** | Same CTA engine clicks `<a href>` elements. |
| **Classification** | Registry mapping: `link_kind: text_link` or `internal_campaign` → `text_link`. Resolver priority 1 (`link_kind_filter_key`). |
| **Prescriptive** | CTA enricher uses placement/section text; filter key resolved from metadata or `_resolve_cta_filter_key()`. |

---

### 4.3 Logo/Home click (`logo_home`)

| Stage | Logic |
|-------|-------|
| **Discovery** | `link_collector.py` → `_is_probable_logo_home(href, text, placement_id)` when `placement_id == header_nav` and href points to `/` or text is home/logo. Sets `nav_role: logo_home`. |
| **Audit** | CTA engine clicks header nav links; inner pages may exclude nav CTAs when `include_nav_ctas=False`. |
| **Classification** | `logo_home_rule`: requires `placement_id=header_nav` + `nav_role=logo_home` → `logo_home`. |
| **Prescriptive** | `_resolve_cta_filter_key()` checks `"logo" in haystack or "home" in haystack` → `logo_home`. |

---

### 4.4 Click to phone (`click_phone`)

| Stage | Logic |
|-------|-------|
| **Discovery** | `link_collector.py` — `href^="tel:"`. Sets `link_kind: tel`. Classifier → `click_phone` (confidence 0.98). |
| **Audit** | `interaction_probes/runner.py` → `run_phone_whatsapp_probes(run_phone=True)`. Uses **`filter_inventory_for_link_kind`** when inventory exists; falls back to tel `dom_locator` scan (max 3). Logs `INTERACTION_CRAWL probe_crawl` with `method: interaction_inventory` or `dom_locator`. |
| **Scope** | Runs when `click_phone` in scope OR scope unrestricted. `full_cta_tracking_enabled()` **not** required. |
| **Prescriptive** | `evaluate_probe_interaction()` → contract for `click_phone` → `capture_tracking_during(click)` → `compare()` → `gap_code` (`missing_tracking`, `wrong_beacon_type`, …). |

**Files:** `phone_whatsapp_probe.py`, `link_utils.resolve_link_kind()`, `prescriptive_probe.py`

---

### 4.5 Click to WhatsApp (`click_whatsapp`)

Same pattern as click to phone:

| Stage | Logic |
|-------|-------|
| **Discovery** | `link_kind: whatsapp` from `resolve_link_kind()` (`wa.me`, `whatsapp.com`, `whatsapp:` schemes). |
| **Audit** | `run_phone_whatsapp_probes(run_whatsapp=True)` — max 3 links. |
| **Prescriptive** | `interaction_filter_key: click_whatsapp`, scenario_id `click_to_whatsapp_tracking`. |

---

### 4.6 CTA click (`cta`)

| Stage | Logic |
|-------|-------|
| **Discovery** | `button_collector.py` with CTA placement; hero/banner signals. |
| **Audit** | Full CTA engine on **shared audit page** when proxies off (`run_launch_cta_tracking_with_page`); parallel workers only when proxy rotation is enabled. Primary path for marketing CTAs. |
| **Classification** | Default when no more specific rule in CTA worker results; `_resolve_cta_filter_key()` returns `cta` unless hero/logo/popup matched. |
| **Prescriptive** | Blueprint row for `cta`; enricher attaches `expected_contract`. |

**Scope:** Any key with `execution_profile: heavy` enables `full_cta_tracking_enabled()` (includes `cta`, `button_click`, `text_link`, `hero_banner`, `popup`, …).

---

### 4.7 Click to top (`click_to_top`)

| Stage | Logic |
|-------|-------|
| **Discovery** | No dedicated collector; classified at probe via `interaction_kind: click_to_top` when configured controls match. |
| **Audit** | `click_to_top_probe.py` — scroll page halfway → iterate `probe_config.back_to_top_controls` selectors → click visible control (max 2). |
| **Scope** | `gate_enabled(GATE_CLICK_TO_TOP_PROBE)` — requires `click_to_top` in scope when scoped. |
| **Prescriptive** | `evaluate_probe_interaction()` with `interaction_kind: click_to_top`. |

**Config:** `interaction_probes/probe_config.py` → `back_to_top_controls` list (selectors + labels).

---

### 4.8 Card click (`card_click`) — Planned

| Stage | Status |
|-------|--------|
| Registry | `engine_gate: "planned"`, `is_active: false` |
| Discovery | Mapping exists: `placement_filter_key: card → card_click` but no collector sets `placement_id: card` yet |
| Audit | No probe; would reuse `cta_tracking` gate |
| Prescriptive | Blueprint/heal mappings stubbed in registry (`filter_key_to_issue_type`) |

**No runtime code path today** — scope gating skips planned gates via `audit_diagnosis_capabilities.is_diagnosis_supported_filter_key()`.

---

### 4.9 Image click (`image_click`) — Planned

Same as card click — registry + heal mapping only; no collector for `a:has(img)` or `link_kind: image_click` yet.

---

## 5. Category 3 — Hover Interactions

### 5.1 Hover highlight (`hover`)

| Field | Value |
|-------|-------|
| Registry key | `hover` |
| Engine gate | `hover_probe` |

| Stage | Logic |
|-------|-------|
| **Discovery** | No hover-specific collector. Buttons/links appear in shared inventory from link/button collectors. |
| **Audit** | Dedicated pipeline stage **`hover_probe`** (runs before CTA). `hover_probe.py` — prefers inventory via `filter_inventory_for_hover` + `resolve_locator_from_discovery`; falls back to `HOVER_SELECTOR` DOM scan. Max **3** controls; `control.hover()` after `scroll_into_view_if_needed`. |
| **Scope** | `gate_enabled(GATE_HOVER_PROBE)` — key `hover` must be in scope when scoped. |
| **Scenario IDs** | `hover_interaction_tracking` (Launch), `gtm_hover_tracking`, `aep_hover_tracking` |
| **Prescriptive** | `evaluate_probe_interaction(..., interaction_kind="hover", interaction_filter_key="hover")`. |

**Files:** `interaction_probes/runner.py`, `hover_probe.py`, `prescriptive_probe.py`

---

### 5.2 Planned hover subtypes (animation, tooltip, dropdown, zoom)

| Subtype | Backend today |
|---------|---------------|
| `hover_animation` | Registry row only; `engine_gate: planned` |
| `hover_tooltip` | Registry row only |
| `hover_dropdown` | Overlaps future `dropdown_probe` patterns |
| `hover_zoom` | Registry row only |

No probe modules, collectors, or scope gates — **not executed** by `run_interaction_probes()`.

---

## 6. Category 4 — Scroll Interactions

### 6.1 Vertical scroll (`scroll`)

| Field | Value |
|-------|-------|
| Registry key | `scroll` |
| Engine gate | `scroll_depth` |

| Stage | Logic |
|-------|-------|
| **Discovery** | N/A — scroll is page-level behavior, not a DOM element inventory row. |
| **Audit** | `scroll_depth_enabled()` → `_run_scroll_depth_analysis(url)` → `scroll_depth_analyzer.run_scroll_depth_analysis(self.page, url, …)` on the **audit engine page** (not a separate browser). Scrolls to 25/50/75/90/100% milestones with pauses; listens for beacons. GTM may force a fresh `page.goto` before scroll when needed. |
| **Scenario build** | `_build_scroll_depth_scenario(scroll_results)` — scenario_id `scroll_depth_tracking`; PASS/FAIL/WARN from beacon counts (`pev2=scroll`, GA4 `en=scroll_*`, WebSDK scroll events). |
| **Scope** | Requires `scroll` key in scope (maps to `scroll_depth` gate via `_scope_keys_for_gate`). |
| **Prescriptive** | `enrich_scroll_scenario_prescriptive()` — filter_key `scroll`, expected contract from blueprint, observed from scroll event list, `compare()` for gap codes. |

**GTM note:** Post-scroll observe window (`DEFAULT_GTM_POST_SCROLL_OBSERVE_S = 12s`) for delayed GA4 hits. Session-level scroll evidence can uplift FAIL → WARN if scroll events appeared earlier in the audit session.

**Files:** `scroll_depth_analyzer.py`, `advanced_analytics_audit_engine.py` (`_run_scroll_depth_analysis`, `_build_scroll_depth_scenario`), `prescriptive_probe.enrich_scroll_scenario_prescriptive`

---

### 6.2 Planned scroll subtypes

| Subtype | Backend today |
|---------|---------------|
| `horizontal_scroll` | Registry only; no analyzer |
| `infinite_scroll` | Registry only |
| `sticky_scroll` | Registry only |
| `scroll_reveal_animation` | Registry only |
| `parallax_scroll` | Registry only |

All use `engine_gate: "planned"`. Vertical scroll analyzer is the only scroll code path.

---

## 7. Master logic diagram (categories 1–4)

```mermaid
flowchart TD
    REQ[Audit request per URL] --> SCOPE[InteractionScopeRunner]
    SCOPE --> PL{infrastructure_enabled?}
    PL -->|Yes| INFRA[_detect_adobe_analytics / GTM / AEP infra]
    INFRA --> PLSC[Emit page_load scenarios]

    SCOPE --> INV[discovery stage]
    INV --> COLL[collect_all_candidates · link · button · form · search]
    COLL --> INVSTORE[_interaction_inventory]

    INVSTORE --> HOVER{hover_probe_enabled?}
    HOVER -->|Yes| HPRB[hover_probe · inventory then DOM]
    HOVER --> CTA{full_cta_tracking_enabled?}
    CTA -->|Yes| CTAE[cta_tracking · shared_page + inventory]
    CTAE --> CLK[Click · capture beacons]
    CLK --> RESOLVE[resolve_filter_key]

    RESOLVE --> SCR{scroll_depth_enabled?}
    SCR -->|Yes| SCROLL[scroll_depth · same page]
    SCROLL --> SCSC[scroll_depth_tracking scenario]

    SCSC --> PRB{interaction_probes_enabled?}
    PRB -->|Yes| PROBE[phone · whatsapp · dropdown · location · click_to_top]
    PROBE --> EVAL[evaluate_probe_interaction · inventory first]

    EVAL --> PRE{discovery_mode prescriptive?}
    PRE -->|Yes| COMP[generate_contract + compare → gap_code]
    PLSC --> OUT[scenario_results[]]
    HPRB --> OUT
    RESOLVE --> OUT
    SCSC --> OUT
    EVAL --> OUT
    COMP --> OUT
```

---

## 8. Implementation status → code mapping

### Category 1 — Page Lifecycle

| Subtype | Discovery | Audit module | Prescriptive module |
|---------|-----------|--------------|---------------------|
| Page Load | N/A | `advanced_analytics_audit_engine._detect_adobe_analytics()` | Infrastructure scenario enrichment |

### Category 2 — Click

| Subtype | Discovery collector | Audit module | Prescriptive |
|---------|---------------------|--------------|--------------|
| Button click | `button_collector` | `cta_tracking_engine` | `enrich_*_cta_scenario_prescriptive` |
| Text link | `link_collector` | `cta_tracking_engine` | same |
| Logo/Home | `link_collector` + logo heuristic | `cta_tracking_engine` | `_resolve_cta_filter_key` |
| Click to phone | `link_collector` (tel) | `phone_whatsapp_probe` | `evaluate_probe_interaction` |
| Click to WhatsApp | `link_collector` (wa) | `phone_whatsapp_probe` | `evaluate_probe_interaction` |
| CTA click | `button_collector` | `cta_tracking_engine` | `enrich_*_cta_scenario_prescriptive` |
| Click to top | — | `click_to_top_probe` | `evaluate_probe_interaction` |
| Card click | — *(planned)* | — | — |
| Image click | — *(planned)* | — | — |

### Category 3 — Hover

| Subtype | Discovery | Audit module | Prescriptive |
|---------|-----------|--------------|--------------|
| Hover highlight | Inventory (link/button rows) or DOM fallback | `hover_probe` (dedicated pipeline stage) | `evaluate_probe_interaction` |
| Hover animation/tooltip/dropdown/zoom | — | — | — |

### Category 4 — Scroll

| Subtype | Discovery | Audit module | Prescriptive |
|---------|-----------|--------------|--------------|
| Vertical scroll | N/A | `scroll_depth_analyzer` | `enrich_scroll_scenario_prescriptive` |
| All other scroll subtypes | — | — | — |

---

## 9. Key file index

| Concern | File |
|---------|------|
| Audit orchestration | `comprehensive_audit_service.py` |
| Per-URL Launch/GTM engine | `advanced_analytics_audit_engine.py` |
| Per-URL AEP engine | `aep_websdk_audit_engine.py` |
| Interaction pipeline | `audit_pipeline/presets.py`, `audit_pipeline/pipeline.py` |
| Per-stage timing | `audit_stage_timing.py` |
| Crawl verification logs | `interaction_crawl_logging.py` — grep `INTERACTION_CRAWL` |
| Probe inventory helpers | `interaction_probes/inventory_utils.py` |
| Scope gating | `audit_interaction_scope.py` |
| Registry + resolver | `audit_interaction_filter_mappings.py`, `audit_interaction_filter_service.py` |
| Collector registry | `interaction_discovery/collector_registry.py` |
| DOM discovery | `interaction_discovery/discovery_engine.py` |
| Discovery hook | `interaction_discovery/engine_hooks.py` |
| Collectors | `interaction_discovery/collectors/*.py` |
| Classifier | `interaction_discovery/classifier.py` |
| CTA click engine | `cta_tracking_engine.py` |
| Probe runner | `interaction_probes/runner.py` |
| Phone/WhatsApp | `interaction_probes/phone_whatsapp_probe.py` |
| Hover | `interaction_probes/hover_probe.py` |
| Click to top | `interaction_probes/click_to_top_probe.py` |
| Internal search | `interaction_probes/internal_search_probe.py` |
| Prescriptive core | `interaction_probes/prescriptive_probe.py` |
| Beacon capture | `interaction_probes/beacon_capture.py` |
| Scroll analyzer | `scroll_depth_analyzer.py` |
| Browser pool | `audit_browser_pool.py` |
| Blueprint contracts | `tracking_contract_generator.py`, `tracking_contract_comparator.py` |
| Registry data | `data/audit_interaction_registry.json` |

---

## 10. Related documentation

| Document | Use when |
|----------|----------|
| [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md) | **Performance roadmap** — browser reuse, shared inventory, parallel engines, metrics |
| [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) | Architecture, Playwright, taxonomy overview |
| [crawl-flow.md](./crawl-flow.md) | URL crawl before per-URL diagnosis |
| [filter_implementation.md](./filter_implementation.md) | Engine gate design and scope rules |
| [tracking-discovery/02-Interaction-Discovery-Engine.md](./tracking-discovery/02-Interaction-Discovery-Engine.md) | Discovery data contract |

---

## 11. Performance & observability (code status as of 2026-06-29)

Taxonomy, scope gating, and category 1–4 logic are **implemented**. Performance work from [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md) is **partially landed**.

### Implemented in code

| Improvement | Where | Notes |
|-------------|-------|-------|
| Audit interaction pipeline | `audit_pipeline/` | Ordered stages + skip recording |
| Per-stage timing | `audit_stage_timing.py` | `PERF url=…` + `stage_timings` in `technical_details` |
| CTA reuses audit page | `advanced_analytics_audit_engine.py`, `cta_tracking_engine.py` | `shared_page=self.page` when proxies off |
| Scroll reuses audit page | `_run_scroll_depth_analysis` → `run_scroll_depth_analysis(page, …)` | Standalone CLI still owns browser |
| Internal inventory when `discovery_mode=off` | `engine_hooks.py` | Collectors run once when interaction engines scoped |
| Inventory-fed probes / CTA | `inventory_utils.py`, probes, CTA resolver | DOM fallback when inventory empty or locators not visible |
| Partial probe parallelization | `interaction_probes/runner.py` | Phone/WhatsApp + dropdown via `asyncio.gather` |
| Classification cache | `audit_interaction_classification_cache.py` | Discovery classifier hot path |
| Discovery graph | `interaction_discovery/discovery_graph.py` | `region_path` on discoveries |
| Browser pool | `audit_browser_pool.py` | Lazy Chromium pool for audits |
| Crawl verification logs | `interaction_crawl_logging.py` | Grep audit logs for `INTERACTION_CRAWL` |

### Remaining gaps

| Limitation | Where | Impact |
|------------|-------|--------|
| CTA with web proxies enabled | `run_parallel_analysis()` | Worker browsers per URL |
| Full pipeline parallelization | `AuditPipeline.run()` | Stages still sequential (hover → CTA → scroll → …) |
| Unified `Interaction` model end-to-end | `interaction_discovery/models.py` | Dataclass exists; pipeline still uses dicts |
| `InteractionPlugin` registry | Not built | New subtypes still need gate wiring |
| Standalone scroll CLI | `scroll_depth_analyzer.py` | Separate browser (dev/CLI only) |

### Verifying category / subtype crawls in logs

After an audit, filter logs for **`INTERACTION_CRAWL`**:

| Event | What it confirms |
|-------|------------------|
| `scope_plan` | Categories, subtype keys, and `engine_gates` in scope |
| `collector_run` | Which collector ran and how many candidates |
| `discovery_summary` | Per-subtype counts, collector sources, element samples |
| `pipeline_stage` | Which stage ran / skipped (discovery, hover_probe, cta_tracking, …) |
| `probe_crawl` | Subtype, `method` (`interaction_inventory` vs `dom_locator`), samples |

### Further reading

See **[Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md)** for the full improvement catalog and phased plan.

| Priority | Remaining item |
|----------|----------------|
| **P2** | Parallelize safe pipeline stages; unified `Interaction` model through heal |
| **P3** | `InteractionPlugin` registry; event bus |
