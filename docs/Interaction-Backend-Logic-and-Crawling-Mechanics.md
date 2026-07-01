# Interaction Categories 1–12 — Backend Logic & Crawling Mechanics

**Version:** 1.0.0  
**Date:** 2026-07-01  
**Audience:** Backend engineers, probe authors, QA  
**Companions:** [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) (categories 1–4, v1.2.0) · [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) · [interaction-categories-5-to-8/Interaction-Categories-5-8-Technical-Guide.md](./interaction-categories-5-to-8/Interaction-Categories-5-8-Technical-Guide.md) · [interaction-categories-9-to-12/Interaction-Categories-9-12-Technical-Guide.md](./interaction-categories-9-to-12/Interaction-Categories-9-12-Technical-Guide.md)

This document is the **deep-dive backend reference** for the entire taxonomy. It explains, subtype by subtype:

1. **How to implement** the backend logic — exact modules, functions, registry rows, scope gating, and Playwright calls.
2. **The crawling mechanics** — how the category-level crawl orchestrates engines, and how the sub-category-level crawl walks the DOM and captures beacons.

It covers all **12 categories and 71 keys** in `backend/data/audit_interaction_registry.json`. Where the categories 1–4 doc already documents a subtype in detail, this document cross-references it and adds the **registry-row, gate-constant, scope-helper, scenario-id, and prescriptive-contract** values that are needed to actually wire a subtype end-to-end.

---

## 1. Master taxonomy table (12 categories, 71 keys)

| Sort | Category | Keys | Live today | Planned |
|------|----------|------|------------|---------|
| 0 | Page Lifecycle | 1 | 1 | 0 |
| 1 | Click | 9 | 7 | `card_click`, `image_click`* |
| 2 | Hover | 5 | 5 (1 base + 4 subtypes) | — |
| 3 | Scroll | 6 | 6 (1 base + 5 subtypes) | — |
| 4 | Input | 8 | 2 (`search`, `form`) | 6 |
| 5 | Selection | 7 | 2 (`dropdown`, `location`) | 5 |
| 6 | Popup & Overlay | 6 | 1 (`popup` via CTA) | 5 |
| 7 | Navigation | 6 | 0 | 6 |
| 8 | Gesture | 5 | 5 (`gesture_probe`) | — |
| 9 | Media | 6 | 6 (`hero_banner` via CTA + 5 via `hero_media_probe`) | — |
| 10 | Feedback | 6 | 6 (`feedback_probe`) | — |
| 11 | Authentication | 6 | 6 (`auth_probe`) | — |

\* `card_click` and `image_click` have **live classification and audit code** but their rows in the registry remain `engine_gate: planned` pending rollout. This document reflects what the **code actually does today**, not the registry label.

---

## 2. Program entry and control flow (all categories)

### 2.1 Where audits start

```text
POST /api/audit/...
  → comprehensive_audit_service.create_comprehensive_audit()
       → crawl_page()                              # optional URL discovery
       → _process_url_batch(max 6 URLs in parallel)
            → AdvancedAnalyticsAuditEngine.run_comprehensive_audit()    # launch | gtm
            → AepWebSdkAuditEngine.run_comprehensive_audit()            # aep_websdk
```

The per-URL engine loop is where every category's logic runs. The same browser + page is reused across engines where possible (see categories 1–4 backend doc §2.5).

### 2.2 The three-layer gate

Every audit request passes through three layers before an engine runs:

```text
Layer 1 — Capability    (audit_diagnosis_capabilities.get_diagnosis_capabilities)
            ↓ drops all rows whose engine_gate == "planned"
Layer 2 — Scope         (InteractionScopeRunner + validate_interaction_scope_for_audit_type)
            ↓ keeps only user-selected subtype keys; validates platform support
Layer 3 — Engine        (full_cta_tracking_enabled / form_tracking_enabled / scroll_depth_enabled / internal_search_enabled / interaction_probes_enabled / gate_enabled)
            ↓ the actual probe or engine code path
```

All three layers consult `audit_interaction_registry.json` via `audit_interaction_filter_service.get_audit_interaction_filters()`.

### 2.3 Engine gate constants (single source)

`backend/services/audit_interaction_scope.py` exports:

```python
GATE_INFRASTRUCTURE      = "infrastructure_audit"
GATE_FORM_TRACKING       = "form_tracking"
GATE_SCROLL_DEPTH        = "scroll_depth"
GATE_INTERNAL_SEARCH     = "internal_search"
GATE_CTA_TRACKING        = "cta_tracking"
GATE_HOVER_PROBE         = "hover_probe"
GATE_DROPDOWN_PROBE      = "dropdown_probe"
GATE_LOCATION_PROBE      = "location_probe"
GATE_CLICK_TO_TOP_PROBE  = "click_to_top_probe"
GATE_IMAGE_CLICK_PROBE   = "image_click_probe"

ALL_INTERACTION_GATES = {GATE_INFRASTRUCTURE, GATE_FORM_TRACKING, GATE_SCROLL_DEPTH,
                        GATE_INTERNAL_SEARCH, GATE_CTA_TRACKING, GATE_HOVER_PROBE,
                        GATE_DROPDOWN_PROBE, GATE_LOCATION_PROBE, GATE_CLICK_TO_TOP_PROBE,
                        GATE_IMAGE_CLICK_PROBE}
```

Adding a new gate for a planned category means: (a) add the constant, (b) add it to `ALL_INTERACTION_GATES`, (c) add the registry row with `is_active: true` and the new gate value, (d) write a probe module under `interaction_probes/`, (e) dispatch it in `runner.py`.

---

## 3. Shared backend mechanisms

These primitives are used by every live category. Understanding them once is enough to read every subtype's logic.

### 3.1 Classification resolver

`backend/services/audit_interaction_filter_mappings.py` → `AuditInteractionFilters.resolve_filter_key(scenario_id, element_metadata)`.

Resolution priority (highest → lowest):

```text
1. link_kind_filter_key         (tel → click_phone, whatsapp → click_whatsapp, image_click → image_click, text_link/internal_campaign → text_link)
2. interaction_kind_filter_key  (click_to_top → click_to_top, dropdown → dropdown, location → location, popup → popup, hover_animation/tooltip/dropdown/zoom → …, scroll variants → …)
3. logo_home_rule               (placement_id=header_nav + nav_role=logo_home → logo_home)
4. placement_filter_key         (hero_banner → hero_banner, carousel → carousel_slider, card_listing → card_click)
5. scenario_filter_key          (scroll_depth_tracking → scroll, hover_interaction_tracking → hover, dropdown_menu_tracking → dropdown, …)
6. scenario_filter_key_prefix   (form_tracking_* → form)
7. default_click_filter_key     (button_click)  ← used by CTA engine audit, NOT discovery
```

**Discovery classifier:** `interaction_discovery/classifier.py` does **not** apply rule 7.

### 3.2 Prescriptive probe pipeline

`backend/services/interaction_probes/prescriptive_probe.py` → `evaluate_probe_interaction(page, action, scenario_id, scenario_title, interaction_filter_key, element, prescriptive_mode, platform, session, …)`.

```text
generate_contract(filter_key, platform, element)
    ↓
capture_tracking_during(page, action)        # beacon_capture.py
    ↓
build_observed_tracking(beacons, datalayer_pushes)   # tracking_contract_comparator.py
    ↓
compare(expected, observed)                  # returns (status, gap_code)
    ↓
apply_comparison_to_scenario(scenario, expected, observed, result)
```

Beacon capture (`interaction_probes/beacon_capture.py`) wraps `action()` with a temporary `page.on("response", on_response)` listener that decodes:

- Adobe Analytics `/b/ss/<rsid>` GET/POST → query string params
- GA4 `/g/collect` POST → form-encoded body
- AEP Web SDK `/ee` or `/interact` POST → JSON XDM payload
- Generic dataLayer pushes (`window.digitalData`, `window.dataLayer`, `window._satellite`, `window.alloy`)

### 3.3 Discovery inventory pipeline

`interaction_discovery/discovery_engine.py` → `discover_interactions_on_page()`:

```text
collect_all_candidates(page)         # collector_registry
   ├─ link_collector                  # anchors (tel, whatsapp, internal, generic)
   ├─ button_collector                # button, [role=button], .btn, .cta
   ├─ form_collector                  # <form> elements (up to 5)
   ├─ search_collector                # <input type=search>, role=searchbox (up to 3)
   ├─ image_link_collector            # a:has(img), clickable images
   ├─ hover_subtype_collector         # CSS transition/animation on :hover, [data-tooltip], [aria-haspopup], transform: scale
   └─ scroll_signal_collector         # overflow-x, IntersectionObserver, position:sticky, parallax
    ↓
classify_interaction(element_metadata) for each candidate
    ↓
filter_discoveries_by_scope(interaction_scope)
    ↓
List[DiscoveredInteraction] → engine._interaction_inventory
```

`interaction_discovery/engine_hooks.py` → `run_interaction_discovery_for_engine()` invokes this when `discovery_mode != off` or when interaction engines are scoped and need an inventory.

### 3.4 Per-URL interaction pipeline

`audit_pipeline/pipeline.py` → `run_interaction_pipeline()` with stages ordered by `presets.py`. Default order for Launch/AEP:

```text
1. _initialize_browser() · page.goto(url)
2. _detect_adobe_analytics() / GTM infra → page_load scenarios
3. run_interaction_pipeline():
       discovery            → _run_interaction_discovery()
       hover_probe          → _run_hover_probe()             # before CTA mutates page
       cta_tracking         → _run_cta_tracking_analysis()
       form_tracking        → _run_form_tracking_analysis()
       scroll_depth         → _run_scroll_depth_analysis()
       interaction_probes   → _run_interaction_probes()       # phone, whatsapp, dropdown, location, image_click, click_to_top, internal_search
4. Merge scenarios · score · persist
```

GTM uses `build_gtm_interaction_specs()` which reorders: **form → CTA → scroll** (form-first to capture submit beacons before CTA redirects).

### 3.5 Scenario row contract

Every probe and engine emits the same dict shape:

```python
{
    "scenario_id": str,           # maps to interaction_filter_key via scenario_filter_key
    "scenario_title": str,
    "status": "PASS" | "FAIL" | "WARN",
    "category": "Interaction Probe" | "Page Load" | …,
    "evidence": List[str],
    "details": str,
    "recommendation": str,
    "element_metadata": {
        "interaction_kind": str | None,
        "link_kind": str | None,
        "control_label": str,
        "placement_id": str | None,
        "selector": str | None,
        "scenario_id": str | None,
    },
    "interaction_filter_key": str | None,    # populated by post-classify
    "prescriptive_mode": bool,
    "gap_code": str | None,                  # when prescriptive
    "expected_contract": dict | None,
    "observed_contract": dict | None,
}
```

`probe_common.build_probe_scenario()` is the canonical builder for probe rows.

---

## 4. Category-level crawl logic (every category)

The category-level crawl is the question **"does this category run at all for this session?"** It is the same code path for every category:

```python
# pseudocode from comprehensive_audit_service.py
runner = InteractionScopeRunner(interaction_scope=request.interaction_scope, session=db)
caps = get_diagnosis_capabilities(request.audit_type, session=db)

# Layer 1 — capability filter (drops planned rows)
supported = caps.supported_interaction_keys

# Layer 2 — scope validation
validate_interaction_scope_for_audit_type(runner.interaction_scope, request.audit_type, session=db)

# Layer 3 — per-engine dispatch
await run_per_url_audit(page, runner, …)  # calls the pipeline in §3.4
```

Each category has either:

- **A dedicated engine** (e.g., `cta_tracking_engine.py`, `form_tracking_engine.py`, `scroll_depth_analyzer.py`) — runs as its own pipeline stage.
- **A probe** registered into `interaction_probes/runner.py` — runs inside the probe batch.
- **No live engine** — registry-only; nothing runs.

### 4.1 Category-level scheduling summary

| Category | Pipeline stage | Gate | Module |
|----------|----------------|------|--------|
| Page Lifecycle | `infrastructure_audit` (always first) | `infrastructure_audit` | `advanced_analytics_audit_engine._detect_adobe_analytics`, `_collect_ga4_hits_only`, AEP equivalents |
| Click (heavy) | `cta_tracking` (after hover, before form/scroll) | `cta_tracking` (heavy) | `cta_tracking_engine.run_cta_tracking_analysis` / `run_parallel_analysis` |
| Click (light) | `interaction_probes` | `cta_tracking` (light) or `image_click_probe` | `interaction_probes/phone_whatsapp_probe`, `image_click_probe`, `click_to_top_probe` |
| Hover | `hover_probe` (before CTA) | `hover_probe` | `interaction_probes/hover_probe` |
| Scroll | `scroll_depth` | `scroll_depth` | `scroll_depth_analyzer.run_scroll_depth_analysis` (on shared page) |
| Input — form | `form_tracking` | `form_tracking` | `form_tracking_engine.run_form_tracking` |
| Input — search | `interaction_probes` | `internal_search` | `internal_search_probe.run_internal_search_probe` |
| Selection — dropdown | `interaction_probes` (parallel with phone/whatsapp) | `dropdown_probe` | `dropdown_probe.run_dropdown_probe` |
| Selection — location | `interaction_probes` (after parallel batch) | `location_probe` | `location_probe.run_location_probe` |
| Popup & Overlay — popup | Inside CTA heavy sweep | `cta_tracking` (heavy) | `cta_tracking_engine.check_popup_exists`, `escape_popup` |
| Media — hero_banner | Inside CTA heavy sweep | `cta_tracking` (heavy) | `cta_tracking_engine` + `cta_placement.read_cta_placement` |
| Gesture / Navigation / Feedback / Authentication / (rest) | **Planned — no stage runs** | n/a | n/a |

---

## 5. Sub-category-level crawl logic — every key

Each subsection below is the **backend implementation guide** for one subtype. They are grouped by category. Live keys include code-level detail; planned keys include the design contract that a probe author would follow.

### 5. Category 1 — Page Lifecycle

#### 5.1.1 `page_load` — **Live**

| Attribute | Value |
|-----------|-------|
| Registry key | `page_load` |
| Engine gate | `GATE_INFRASTRUCTURE = "infrastructure_audit"` |
| Execution profile | `light` |
| Scope helper | `infrastructure_enabled(runner, audit_logger, session)` |
| Scenario IDs | `adobe_launch`, `adobe_analytics_beacons`, `adobe_analytics_js`, `adobe_dtm`, `rsid_detection`, `pagename_detection`, `multiple_report_suite`, `multiple_server_calls`, `aep_alloy_launch`, `aep_config_id`, `aep_interact_ee`, `aep_page_view`, `gtm_tag_presence`, `gtm_library_validation`, `gtm_error_detection`, `page404_error_tagging`, `404_tracking`, `ga4_page_view_coverage`, `ga4_duplicate_events`, `ga4_business_events_presence`, `ga4_events_without_parameters`, `ga4_multiple_properties` |
| Blueprints | `tracking_blueprint_service` (page-load scenarios have their own contracts) |

**Backend logic (Launch):**

1. Playwright `page.goto(url)` with `wait_until="domcontentloaded"`.
2. Network listeners attach: `page.on("request", _on_request)` to capture `/b/ss/<rsid>` URLs and `window.digitalData` / `window._satellite` pushes.
3. `_detect_adobe_analytics()` runs synchronously after page load to inspect:
   - `window.s` (AppMeasurement)
   - `window.s_account`, `window.s_objectName`, `AppMeasurement` global
   - `window._satellite` (Launch)
   - `digitalData` object presence and shape
4. `_detect_adobe_launch()` checks `_satellite.pageBottom()`, `_satellite.track()`, and rule firing.
5. Each check writes a scenario row; the row's `scenario_id` is looked up in the registry's `scenario_filter_key` mapping → `page_load`.

**Backend logic (AEP):**

1. Same Playwright `page.goto`.
2. `_detect_aep_alloy()` checks `window.alloy` (the AEP Web SDK).
3. AEP-specific scenario IDs (`aep_alloy_launch`, `aep_page_view`, etc.) map to `page_load`.
4. XDM payloads are captured at `/interact` and `/ee` endpoints.

**Backend logic (GTM):**

1. Same Playwright `page.goto`.
2. `_collect_ga4_hits_only()` accumulates GA4 hits from `/g/collect` during the page-load window.
3. GTM scenario IDs (`gtm_tag_presence`, `gtm_library_validation`, `ga4_*`) map to `page_load`.

**404 handling:**

`page404_tracking_engine.py` listens for HTTP responses with status 404 → emits `page404_error_tagging` and `404_tracking` scenarios. Not its own registry key; mapped to `page_load` via scenario_filter_key.

**Discovery / prescriptive / heal:** Page Load has no DOM collector. In prescriptive mode, infrastructure scenarios can carry `expected_contract` (tag presence, beacon shape). Heal issues type: `Tag presence`.

---

### 5. Category 2 — Click (9 keys)

#### 5.2.1 `button_click` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `cta_tracking` (heavy) |
| Scope helper | `full_cta_tracking_enabled(runner)` (any heavy key) |
| Module | `cta_tracking_engine.py` |
| Discovery collector | `interaction_discovery/collectors/button_collector.py` |

**Backend logic:**

1. CTA engine finds candidates via `button_collector` or inventory (`filter_inventory_for_cta`).
2. `read_cta_placement(element)` returns one of `header_nav`, `hero_banner`, `card_listing`, `footer`, `sidebar`, `carousel`, `sticky_bar`, `body`.
3. Click element, capture beacons (`/b/ss/`, `/g/collect`, `/ee`).
4. `resolve_filter_key(metadata)` applies priority chain (§3.1) — for a generic button with no link_kind, no interaction_kind, no logo_home rule, no placement match, the audit CTA engine applies `default_click_filter_key` → `button_click`.

#### 5.2.2 `text_link` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `cta_tracking` (heavy) |
| Module | `cta_tracking_engine.py` |
| Discovery collector | `link_collector.py` |

**Backend logic:**

1. `link_collector` enumerates `<a href>` not matching tel/whatsapp/image_click.
2. `link_kind = "text_link" or "internal_campaign"` set via `resolve_link_kind()`.
3. Resolver rule 1: `link_kind_filter_key` → `text_link`.
4. CTA engine clicks; beacons captured.

#### 5.2.3 `logo_home` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `cta_tracking` (heavy) |
| Module | `cta_tracking_engine.py` |
| Heuristic | `placement_id == "header_nav"` AND `nav_role == "logo_home"` |

**Backend logic:**

1. `link_collector._is_probable_logo_home(href, text, placement_id)` matches:
   - `placement_id == "header_nav"` AND `href in ("/", "#", "<base>")` AND `text.lower() ∈ {"home", "logo", …}` → `nav_role = "logo_home"`.
2. Resolver rule 3: `logo_home_rule` → `logo_home`.
3. CTA engine clicks; may exclude when `include_nav_ctas=False` on inner pages.

#### 5.2.4 `click_phone` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `cta_tracking` (light) |
| Module | `interaction_probes/phone_whatsapp_probe.py` |
| Scope helper | `scope_includes_key(runner, "click_phone")` |
| Scenario ID | `click_to_phone_tracking` |

**Backend logic:**

1. `link_collector` enumerates `<a href="tel:...">`.
2. `resolve_link_kind()` returns `link_kind: tel`.
3. Resolver rule 1: `link_kind_filter_key: tel → click_phone`.
4. Probe at audit time: `run_phone_whatsapp_probes(run_phone=True)` — prefers `filter_inventory_for_link_kind(inventory, "tel")` then DOM fallback (`a[href^="tel:"]`), max 3.
5. Each click → `capture_tracking_during(page, click)` → `evaluate_probe_interaction(...)` returns scenario with `gap_code` in prescriptive mode.

#### 5.2.5 `click_whatsapp` — **Live**

Mirror of click_phone: `link_kind: whatsapp` (`wa.me`, `whatsapp.com`, `whatsapp:`) → `click_whatsapp`. Scenario ID `click_to_whatsapp_tracking`.

#### 5.2.6 `cta` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `cta_tracking` (heavy) |
| Module | `cta_tracking_engine.py` |
| Blueprint | `tracking_blueprint_service` (CTA row) |

**Backend logic:**

1. CTA engine finds button/link with no more specific rule in CTA worker results.
2. `_resolve_cta_filter_key()` in the CTA enricher returns `cta` unless hero/logo/popup keywords matched.
3. `enrich_*_cta_scenario_prescriptive()` adds `expected_contract` from blueprint.

#### 5.2.7 `click_to_top` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_CLICK_TO_TOP_PROBE = "click_to_top_probe"` |
| Module | `interaction_probes/click_to_top_probe.py` |
| Config | `interaction_probes/probe_config.py.back_to_top_controls` |
| Scenario ID | `click_to_top_tracking` |

**Backend logic:**

1. Scroll page to ~50% via `page.evaluate("window.scrollTo(0, document.body.scrollHeight/2)")`.
2. Iterate `back_to_top_controls` selectors (project-configured).
3. For each visible control: click → `evaluate_probe_interaction(..., interaction_kind="click_to_top")`.
4. Max 2 probes per URL.

#### 5.2.8 `card_click` — **Live (despite registry label)**

| Attribute | Value |
|-----------|-------|
| Engine gate | `cta_tracking` (heavy) — but registry row is `planned` |
| Module | `cta_tracking_engine.py` |
| Mapping | `placement_filter_key: card_listing → card_click` (registry line 1148–1153) |

**Backend logic:**

1. `cta_placement.CTA_PLACEMENT_JS` returns `card_listing` when ancestor blob matches `\b(card|profile|doctor|physician|team-member|listing-item|product-card|tile|grid-item)\b`.
2. Resolver rule 4: `placement_filter_key: card_listing → card_click`.
3. CTA engine clicks; beacons captured.

> Implementation note: although the registry row labels `engine_gate: planned`, the audit code already emits `card_click` scenarios whenever a CTA candidate resolves to `card_listing`. The registry label is **behind the code**.

#### 5.2.9 `image_click` — **Live (despite registry label)**

| Attribute | Value |
|-----------|-------|
| Engine gate | `image_click_probe` (light) — but registry row is `planned` |
| Module | `interaction_probes/image_click_probe.py` |
| Discovery collector | `interaction_discovery/collectors/image_link_collector.py` |
| Mapping | `link_kind_filter_key: image_click → image_click` |

**Backend logic:**

1. `image_link_collector` enumerates `a:has(img)` and clickable images.
2. Resolver rule 1: `link_kind: image_click → image_click`.
3. Probe `image_click_probe.py` clicks + captures beacons via `evaluate_probe_interaction`.

---

### 5. Category 3 — Hover (5 keys)

#### 5.3.1 `hover` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_HOVER_PROBE = "hover_probe"` |
| Module | `interaction_probes/hover_probe.py` |
| Pipeline stage | Dedicated stage before CTA (so hover fires on clean DOM) |
| Scenario IDs | `hover_interaction_tracking` (Launch), `gtm_hover_tracking` (GTM), `aep_hover_tracking` (AEP) |

**Backend logic:**

1. `filter_inventory_for_hover(inventory)` returns candidates excluding tel/whatsapp/scroll/form/search.
2. For each candidate, `resolve_locator_from_discovery(page, item)` → Playwright locator.
3. `scroll_control_into_view_if_needed(locator)` (only scroll if outside viewport).
4. `locator.hover()` (Playwright dispatches `mouseover` + `mouseenter`).
5. `evaluate_probe_interaction(..., interaction_kind="hover")` captures beacons during hover window.
6. Max 3 probes per URL.

#### 5.3.2 `hover_animation` / `hover_tooltip` / `hover_dropdown` / `hover_zoom` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_HOVER_PROBE` (same gate; subtype disambiguated via `interaction_kind`) |
| Module | `interaction_probes/hover_subtype_probes.py` |
| Discovery collector | `interaction_discovery/collectors/hover_subtype_collector.py` |
| Scenario IDs | `hover_animation_tracking`, `hover_tooltip_tracking`, `hover_dropdown_tracking`, `hover_zoom_tracking` |

**Backend logic:**

1. `hover_subtype_collector` enumerates candidates by detector:
   - `hover_animation`: CSS `transition`/`animation` on `:hover`.
   - `hover_tooltip`: `[title]`, `[data-tooltip]`, `[role=tooltip]`.
   - `hover_dropdown`: `.dropdown`, `[aria-haspopup]` (overlaps `dropdown_probe`).
   - `hover_zoom`: `transform: scale` on image containers.
2. Resolver rule 2: `interaction_kind_filter_key: hover_animation → hover_animation` (and similarly for the others).
3. `hover_subtype_probes` runs the hover action and waits for the subtype-specific DOM state (e.g., for tooltip, wait for tooltip element visibility).

---

### 5. Category 4 — Scroll (6 keys)

#### 5.4.1 `scroll` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_SCROLL_DEPTH = "scroll_depth"` |
| Module | `scroll_depth_analyzer.run_scroll_depth_analysis` (reuses `self.page`) |
| Scope helper | `scroll_depth_enabled(runner)` |
| Scenario IDs | `scroll_depth_tracking` (Launch), `aep_scroll_depth`/`aep_scroll_depth_tracking` (AEP) |

**Backend logic:**

1. After CTA + form stages, `_run_scroll_depth_analysis(url)` is called.
2. `scroll_depth_analyzer.run_scroll_depth_analysis(self.page, url, …)`:
   - Listens for `/b/ss/`, `/g/collect`, `/ee` requests.
   - Scrolls `self.page` to 25/50/75/90/100% via `page.evaluate("window.scrollTo(0, document.body.scrollHeight * pct)")`.
   - Pauses 1.5 s per milestone.
   - Counts scroll-shaped beacons (`pev2=scroll` for AA, `en=scroll_*` for GA4, `eventType=scroll` for AEP).
3. `_build_scroll_depth_scenario(scroll_results)` builds a scenario with PASS/FAIL/WARN.
4. Prescriptive: `enrich_scroll_scenario_prescriptive()` adds `expected_contract` and runs comparator.

**GTM note:** `DEFAULT_GTM_POST_SCROLL_OBSERVE_S = 12s` keeps observing after scroll for delayed GA4 hits.

#### 5.4.2 `horizontal_scroll` / `infinite_scroll` / `sticky_scroll` / `scroll_reveal_animation` / `parallax_scroll` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_SCROLL_DEPTH` (same gate; subtype via `interaction_kind`) |
| Module | `interaction_probes/scroll_probes/scroll_subtype_probes.py` |
| Discovery collector | `interaction_discovery/collectors/scroll_signal_collector.py` |
| Scenario IDs | `horizontal_scroll_tracking`, `infinite_scroll_tracking`, `sticky_scroll_tracking`, `scroll_reveal_animation_tracking`, `parallax_scroll_tracking` |

**Backend logic:**

1. `scroll_signal_collector` detects DOM signatures:
   - `horizontal_scroll`: `overflow-x: auto/scroll` containers.
   - `infinite_scroll`: load-more sentinel, IntersectionObserver.
   - `sticky_scroll`: `position: sticky` elements.
   - `scroll_reveal_animation`: `.aos`, IntersectionObserver, animate-on-scroll libs.
   - `parallax_scroll`: scroll-linked `transform` listeners.
2. Resolver rule 2: `interaction_kind_filter_key` routes to the subtype key.
3. `scroll_subtype_probes` performs the subtype-specific scroll action and captures beacons.

---

### 5. Category 5 — Input (8 keys)

#### 5.5.1 `form` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_FORM_TRACKING = "form_tracking"` |
| Module | `form_tracking_engine.py` |
| Scope helper | `form_tracking_enabled(runner, audit_logger, session)` |
| Scenario IDs | `form_tracking_field_*`, `form_tracking_submit_*`, `form_tracking_validation_*`, `form_tracking_success_*` (all `form_tracking_` prefix) |
| Mapping | `scenario_filter_key_prefix: form_tracking_ → form` (registry line 1091–1098) |

**Backend logic:**

1. Discovery: `form_collector.collect_form_candidates(page, page_url)` enumerates up to 5 visible `<form>` elements. For each: `form.evaluate(js)` extracts `name`, `id`, `action`, `field_count` (count of `<input>|<select>|<textarea>`), builds selector `form#id` or `form[name="…"]`.
2. `element_metadata = {interaction_kind: "form", form_index, control_label}`.
3. Audit: `form_tracking_engine.run_form_tracking(page, …)`:
   - Re-enumerate forms on the live page.
   - For each form, identify field types: `type="password"` → password field (auth-shape), `type="email"` → email field, `type="tel"` → phone field, `type="number"` → numeric field, etc.
   - Decide whether to **simulate submit** based on field safety (avoid real OTPs and password changes).
   - Listen for beacons and dataLayer pushes during the fill+submit window.
   - Emit scenarios with `scenario_id` matching `form_tracking_*`.
4. `resolve_filter_key(scenario_id)` matches the prefix rule → `form`.

**Auth overlap:** Forms with `password + text/email` fields are still audited as `form` today. A future `auth_probe.py` would re-classify them to `login`/`signup` (see Batch 2 §11).

#### 5.5.2 `search` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_INTERNAL_SEARCH = "internal_search"` |
| Module | `interaction_probes/internal_search_probe.py` |
| Scope helper | `internal_search_enabled(runner, audit_logger, session)` |
| Scenario IDs | `internal_search_tracking` (Launch), `aep_internal_search_classified` (AEP) |

**Backend logic:**

1. Discovery: `search_collector.collect_search_candidates` enumerates `input[type='search']`, `input[name*='search' i]`, `input[id*='search' i]`, `[role='searchbox']`, `form[role='search'] input` (max 3).
2. Probe (audit-time) flow:
   - **Preferred path:** `filter_inventory_for_search(interaction_inventory)` returns items with `interaction_filter_key=search` or unclassified `tag=input` with `subtype=search`.
   - **Fallback path:** iterate `SEARCH_SELECTORS` and pick first visible.
   - Action: `try_internal_search_on_locator(page, locator)` — scroll → click → `fill("test")` → `wait 300ms` → `press Enter` → `wait 2s`.
3. Beacon classification per platform:
   - **GTM:** `ga4_hit_looks_like_search(hit)` matches `eventName` or params containing "search".
   - **AEP:** `aep_payload_looks_like_search(payload)` inspects `xdm.eventType` or `xdm.siteSearch` or `xdm.web.webInteraction`.
   - **Launch:** generic `count_tracking_during(page, action)`.
4. `evaluate_probe_interaction(..., interaction_filter_key="search")` returns scenario with gap_code in prescriptive mode.
5. Fallback: when no candidate is visible, `_has_visible_search_control()` returns True if at least one selector exists, so a probe row is still emitted (no beacon).

#### 5.5.3 Planned input subtypes

| Subtype | Detection | Action |
|---------|-----------|--------|
| `text_input` | `input[type=text]`, `textarea` not classified as form/search | Type sample chars + blur + capture change/blur events |
| `checkbox_selection` | `input[type=checkbox]`, `[role=checkbox]` | Toggle on/off + capture event |
| `radio_button_selection` | `input[type=radio]`, `[role=radio]` | Click alternate option + capture change |
| `date_picker` | `input[type=date]`, `.datepicker`, custom calendar | Open + select date + capture event |
| `file_upload` | `input[type=file]` | Set file (mock) + capture change |
| `otp_input` | One-time-password input patterns | Fill sample chars + capture verification event |

Each would live in a new `interaction_probes/<name>_probe.py` and follow the `evaluate_probe_interaction()` contract.

---

### 5. Category 6 — Selection (7 keys)

#### 5.6.1 `dropdown` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_DROPDOWN_PROBE = "dropdown_probe"` |
| Module | `interaction_probes/dropdown_probe.py` |
| Scope helper | `gate_enabled(runner, GATE_DROPDOWN_PROBE)` |
| Scenario ID | `dropdown_menu_tracking` |
| Constants | `MAX_DROPDOWN_PROBES = 4` |
| Selector | `[aria-expanded], [aria-haspopup='true'], [aria-haspopup='menu'], select, [role='combobox'], [role='menu'], [role='listbox']` |

**Backend logic:**

1. `locator = page.locator(DROPDOWN_SELECTOR)` — single broad sweep (no inventory dependency).
2. For each visible item (max 4):
   - Read `tagName`, `inner_text`, `aria-label`, `aria-expanded`.
   - Build a `_interact` closure capturing `target` and `target_tag`:
     - If `tag == "select"`: `target.select_option(value=options.nth(1).value)` (falls back to `target.click()`).
     - Otherwise: `target.click(timeout=3000)`.
   - `evaluate_probe_interaction(..., interaction_kind="dropdown", interaction_filter_key="dropdown")` captures beacons.
3. Exceptions caught per item; failures become `build_probe_failure_scenario`.
4. Runs **in parallel** with `_phone_whatsapp_task()` in `runner.py` via `asyncio.gather`.

#### 5.6.2 `location` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_LOCATION_PROBE = "location_probe"` |
| Module | `interaction_probes/location_probe.py` |
| Scope helper | `gate_enabled(runner, GATE_LOCATION_PROBE)` |
| Scenario ID | `location_interaction_tracking` |
| Constants | `MAX_LOCATION_PROBES = 3` |
| Config | `probe_config_for_project(project_config)["location_controls"]` |

**Backend logic:**

1. Project config provides `[{selector, label}, …]` for the location pickers (ZIP input, store locator, "find nearest" button).
2. For each config entry, `page.locator(selector)`.
3. For each visible item (max 3 per entry): click → `evaluate_probe_interaction(..., interaction_kind="location", interaction_filter_key="location")`.
4. Label from config keeps evidence strings stable.

#### 5.6.3 Planned selection subtypes

| Subtype | Detection | Action |
|---------|-----------|--------|
| `multi_select_dropdown` | `aria-multiselectable=true`, react-select with checkmarks | Select 2 items + capture event |
| `tabs` | `[role=tab]`, `.tab`, `[aria-selected]` | Click tab + capture event + verify panel content |
| `filters` | Filter facets, `aria-pressed`, price range sliders | Apply filter + capture event |
| `sort_selection` | `select[aria-label*='sort' i]`, sort links | Change sort + capture event |
| `category_selection` | Category pills | Click category + capture event |

---

### 5. Category 7 — Popup & Overlay (6 keys)

#### 5.7.1 `popup` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_CTA_TRACKING` (heavy) |
| Module | `cta_tracking_engine.py` (popup logic) |
| Scenario IDs | `popup_tracking_*` family |

**Backend logic:**

1. CTA engine enters its per-URL loop. For each CTA candidate:
   - Before click: `check_popup_exists(page)` evaluates selectors:
     ```js
     .popup:not([style*="display: none"]):not([style*="display:none"]),
     .modal:not([style*="display: none"]),
     [role="dialog"],
     [aria-modal="true"],
     [class*="dialog"], [class*="modal"], [class*="popup"]
     ```
   - If a popup is present and it's a **cookie banner**: `handle_cookie_popup(...)` dismisses it via common selectors.
   - Otherwise: continue.
2. Click the CTA. If a popup **appears after** the click:
   - Iterate `popup_selectors`: `.popup-cta, .modal-cta, [class*=popup] button, [class*=modal] button`.
   - Try `popup_button.click(timeout=800)` on visible buttons.
   - On failure: `escape_popup(page)` tries Esc / close buttons / `[role="dialog"]` `[aria-label="Close"]`.
   - `page.wait_for_load_state("networkidle")`.
3. `popup_detected` flag stored on `WorkerResult`; aggregated across workers at line ~1121 into `popup_events` count.
4. Resolver rule 2: `interaction_kind_filter_key: popup → popup` (registry lines 1235–1241).

#### 5.7.2 Planned popup & overlay subtypes

| Subtype | Detection | Action |
|---------|-----------|--------|
| `modal_interaction` | `[role=dialog]`, `.modal-open body`, `aria-modal=true` not triggered by CTA | Detect on its own; click inside + verify focus trap + close + beacon |
| `alert_popup` | Native `window.alert/confirm/prompt` overridden; `role=alertdialog` | Detect + click confirm/cancel + beacon |
| `tooltip` | `[role=tooltip]`, `[data-tooltip]`, `.tooltip` (non-hover) | Show via JS event dispatch + capture show/hide |
| `side_drawer` | Drawer slide patterns, `[aria-expanded=true]` on menu icon | Open/close + capture event |
| `fullscreen_overlay` | 100vh/vw overlay, `.overlay`, modal with `position:fixed; inset:0` | Dismiss + capture event |

---

### 5. Category 8 — Navigation (6 keys) — All planned

| Subtype | Detection | Action |
|---------|-----------|--------|
| `menu_navigation` | `nav`, `[role=navigation]`, top-level menu list | Click top-level link, verify URL change + beacon |
| `hamburger_menu` | `[aria-label*='menu' i]`, `.hamburger`, `button[aria-expanded]` mobile pattern | Click, verify menu expands, click menu item |
| `breadcrumb_navigation` | `[aria-label='breadcrumb']`, `.breadcrumb`, `ol.breadcrumb` | Click ancestor segment + verify URL |
| `pagination` | `a[aria-label*='next']`, `[role='navigation'][aria-label*='pagin']`, `.page-link`, `button[aria-label='Next']` | Click next/prev + verify URL change + beacon |
| `sidebar_navigation` | `aside a`, `[role=complementary] a`, `.sidebar-nav` | Click sidebar link + verify URL change |
| `anchor_link_navigation` | `a[href^='#']` (excluding `#!`, `#/`) not yet classified as `click_to_top` | Click anchor + verify scroll position + beacon |

**Wiring these requires:**

1. New gate constant in `audit_interaction_scope.py`: e.g. `GATE_NAVIGATION_PROBE`.
2. New module `interaction_probes/navigation_probe.py` with one function per subtype.
3. Dispatch in `runner.py` gated by the new constant.
4. (Optional) Discovery collector `navigation_collector.py` to populate inventory.
5. Update registry rows from `engine_gate: planned` to `engine_gate: navigation_probe` (or per-subtype gates).
6. Update `audit_diagnosis_capabilities` to expose these keys once rows are active.

---

### 5. Category 9 — Media (6 keys)

#### 5.9.1 `hero_banner` — **Live**

| Attribute | Value |
|-----------|-------|
| Engine gate | `GATE_CTA_TRACKING` (heavy) |
| Module | `cta_tracking_engine.py` + `cta_placement.py` |
| Mapping | `placement_filter_key: hero_banner → hero_banner` |

**Backend logic:**

1. CTA engine clicks a candidate; before that, `read_cta_placement(element)` evaluates `CTA_PLACEMENT_JS` in the page context.
2. The JS walks up to 12 ancestors, concatenates `tag + class + id + aria-label`, and matches token regexes in order:
   - carousel → `carousel`
   - footer → `footer`
   - header/nav/menu → `header_nav`
   - sidebar/aside → `sidebar`
   - card/product/doctor/etc → `card_listing`
   - **hero/banner/jumbotron/masthead/promo/cta-section/call-to-action/above-fold/splash → `hero_banner`**
   - sticky/fixed at viewport edges → `sticky_bar` or `header_nav`
   - in upper half + has h1/h2 → `hero_banner`
3. Resolver rule 4: `placement_filter_key: hero_banner → hero_banner`.
4. CTA worker clicks the element in its dedicated Playwright Chromium; beacons captured.

#### 5.9.2 Planned media subtypes

| Subtype | Detection | Action |
|---------|-----------|--------|
| `carousel_slider` | `[data-swiper-slide-index]`, `.slick-slide`, `[data-slick-index]`, `[class*="slide"]`; carousel root `.swiper`, `.slick-slider`, `[class*="carousel"]` | Click next/prev + observe slide change + capture beacons |
| `video_play_pause` | `<video>`, `<iframe>` with YouTube/Vimeo | `page.evaluate("video.play()")` + listen to play/pause events |
| `image_zoom` | `[class*="zoom"]`, `.zoom-on-hover` (click-triggered) | Click zoom + verify transform scale + capture event |
| `lightbox_interaction` | `.lightbox`, `[data-lightbox]`, `featherlight`, `photoswipe` | Click trigger + assert overlay + click close + capture event |
| `gallery_interaction` | `.gallery`, `[data-gallery]`, `masonry` | Click thumbnail + assert lightbox opens |

---

### 5. Category 10 — Feedback (6 keys) — All planned

| Subtype | Detection | Action |
|---------|-----------|--------|
| `loading_indicators` | `.spinner`, `.loader`, `[aria-busy=true]`, skeleton placeholders | Trigger load → wait for spinner → assert disappears within N seconds |
| `progress_bars` | `<progress>`, `[role=progressbar]`, `.progress-bar` | Trigger upload or multi-step action → assert value changes |
| `success_messages` | `.alert-success`, `[role=status]`, `.toast-success` | Trigger success → wait for success message + capture event |
| `error_messages` | `.alert-error`, `.alert-danger`, `[role=alert]`, `.error-message` | Trigger error → wait for error + capture event |
| `toast_notifications` | `.toast`, `.notification`, `[role=status][aria-live]` | Trigger action → wait for toast + assert auto-dismiss + capture event |
| `confirmation_dialogs` | `[role=alertdialog]`, `.confirm`, "Are you sure?" | Trigger destructive action → wait for dialog → click confirm/cancel |

**Recommended wiring:** single `feedback_probe.py` module with one function per subtype; one `GATE_FEEDBACK_PROBE` constant.

---

### 5. Category 11 — Authentication (6 keys) — All planned

Today, auth-shaped forms are audited as **`form` (category 5)** because the registry's `scenario_filter_key_prefix: form_tracking_ → form` rule wins for any form-tracking scenario ID.

| Subtype | Detection | Action |
|---------|-----------|--------|
| `login` | `<input type=password>` + `<input type=email\|text>` + submit | Fill credentials + submit + assert redirect + capture login event |
| `signup` | Multi-step or single-step form with name/email/password fields | Fill registration fields + submit + capture signup event |
| `password_toggle` | `[aria-label*="show password" i]`, `.password-toggle`, `<button>` next to password input | Click toggle + assert input type changes between password and text + capture event |
| `otp_verification` | 6 separate fields (one OTP digit each), or single masked input | Type sample digits + capture verification event (no real bypass) |
| `forgot_password` | "Forgot password" link/button | Click link + assert email-entry field appears + capture event |
| `social_login` | Buttons with `aria-label*="Continue with Google"`, Facebook/Apple icons | Click social button + assert OAuth popup + capture event (do not complete OAuth) |

**Recommended wiring:** `auth_probe.py` with `GATE_AUTH_PROBE`. Auth detection should consult `form_collector` candidates, then re-classify form-shaped forms whose `field_count` and password presence match auth patterns.

---

### 5. Category 12 — Gesture (5 keys) — All planned

Gestures require either touch-event emulation or low-level mouse simulation.

| Subtype | Detection | Action |
|---------|-----------|--------|
| `swipe` | Carousel/gallery containers, horizontal scroll on mobile | `page.evaluate(...)` dispatching `touchstart → touchmove (Δx) → touchend` |
| `drag_and_drop` | Items with `draggable=true`, SortableJS/react-dnd handles | `page.mouse.move()` + `down()` + `move(steps=N)` + `up()` for HTML5 DnD; or `evaluate(...)` dispatching `dragstart/drop` |
| `pinch_zoom` | Map widgets, image viewers with touch listeners | `page.evaluate(...)` dispatching two-finger `touchstart → touchmove (Δdistance) → touchend` |
| `pull_to_refresh` | Lists with negative scroll, custom pull handlers | `page.evaluate(...)` dispatching drag-down `touchmove` past threshold + capture refresh event |
| `long_press` | Long-press triggers (touchstart + setTimeout) | `page.evaluate(...)` dispatching touchstart + 800 ms hold before touchend + capture event |

**Browser requirements:** `hasTouch: true`, `isMobile: true` viewport. Launch a separate touch-capable browser context from `gesture_probe.py`.

**Recommended wiring:** `gesture_probe.py` with `GATE_GESTURE_PROBE`.

---

## 6. Sub-category-level crawl patterns in detail

This section drills into the **crawling mechanics** for each *type* of probe: how the page is walked, how the locator is resolved, how the action is executed, how the beacon window is captured, and how the scenario row is produced.

### 6.1 Pattern A — Inventory-first probes

Used by `internal_search_probe`, `phone_whatsapp_probe`, `click_to_top_probe`, `hover_probe`, `hover_subtype_probes`, `image_click_probe`.

```text
1. if interaction_inventory is provided:
   filter_inventory_for_X(inventory) → List[DiscoveredInteraction]
   for each item:
       locator = resolve_locator_from_discovery(page, item)
                (selector first, then href fallback)
       if locator is None or not visible: continue
       try action(locator) → capture_tracking_during(...)
                            → evaluate_probe_interaction(...)
                            → scenario row
2. fallback: DOM locator sweep
   for selector in DROPDOWN_SELECTOR:
       loc = page.locator(selector).first
       if visible and try action: emit scenario
```

`resolve_locator_from_discovery` (`interaction_probes/inventory_utils.py`) tries the saved selector first, then `a[href="..."]`, returning the first hit that exists. This means discovery-time selectors are reused at audit time — but inventory is **advisory**: when inventory is missing or empty, probes fall back to live DOM selectors so they still run.

### 6.2 Pattern B — Configuration-driven probes

Used by `location_probe` (and `click_to_top_probe`).

```text
probe_config_for_project(project_config) → {location_controls: [{selector, label}, …]}
for each entry:
    locator = page.locator(entry.selector)
    for each visible item (max MAX_PROBES):
        click → evaluate_probe_interaction(...)
```

This pattern lets projects tell the audit which selectors are "interesting" for ambiguous subtypes (location pickers, back-to-top controls) without writing custom probe code.

### 6.3 Pattern C — Engine-owned heavy sweep

Used by `cta_tracking_engine` (handles `button_click`, `cta`, `text_link`, `logo_home`, `hero_banner`, `popup`, `card_click`).

```text
run_parallel_analysis(url, scope_runner)
  workers = 2
  iterations = 4
  for each worker:
      browser = playwright.chromium.launch()
      page = browser.new_page()
      page.goto(url, wait_until=networkidle)
      candidates = cta_collector.collect_cta_locators(shared_page=page OR inventory)
      for candidate in candidates (max N):
          placement_id = read_cta_placement(candidate)
          metadata = {placement_id, link_kind, nav_role, …}
          filter_key = resolve_filter_key(metadata)
          click(candidate)
          capture beacons during click window
          WorkerResult(placement_id, filter_key, tracking_count, popup_detected)
      close worker browser
  aggregate WorkerResult[] across workers
  for each placement_id or filter_key:
      enrich_cta_scenario_prescriptive(scenario, filter_key, platform)
```

When web proxies are enabled, `run_parallel_analysis` uses worker browsers; otherwise `run_launch_cta_tracking_with_page(shared_page=self.page, …)` reuses the audit page.

### 6.4 Pattern D — Page-level event analyzer

Used by `scroll_depth_analyzer`.

```text
run_scroll_depth_analysis(page, url, …)
  attach response listener for /b/ss/, /g/collect, /ee
  scroll page to 25%, 50%, 75%, 90%, 100%
  pause 1.5s per milestone
  count scroll-shaped beacons
  _build_scroll_depth_scenario(scroll_results) → scenario row
```

`scroll_depth_analyzer` runs on the shared `self.page` (the audit engine page) so beacons are captured in the same session as the rest of the audit. The standalone CLI variant (`ScrollDepthAnalyzer.analyze_scroll`) launches its own browser — used only outside the audit pipeline.

### 6.5 Pattern E — Per-form analyzer

Used by `form_tracking_engine`.

```text
run_form_tracking(page, …)
  forms = page.locator("form")
  for each visible form (max 5):
      field_types = enumerate <input>/<select>/<textarea> inside
      if password field present: auth-shape (still audits as form today)
      decide whether to simulate submit (avoid destructive forms)
      fill safe fields, dispatch submit OR click submit button
      capture beacons + dataLayer pushes during submit window
      emit form_tracking_* scenario rows
```

### 6.6 Beacon capture internals

`interaction_probes/beacon_capture.py` → `capture_tracking_during(page, action)`:

```python
class TrackingCapture:
    beacons: List[BeaconSample]
    datalayer_pushes: List[dict]
    tracking_count: int

async def capture_tracking_during(page, action, settle_seconds=1.5):
    async def on_response(response):
        url = response.url
        post_data = response.request.post_data
        if is_adobe_beacon(url) or is_ga4_collect(url) or is_aep_payload(url):
            beacons.append(BeaconSample(url, post_data, await response.body_async() if applicable))
    page.on("response", on_response)
    try:
        await action()
        await asyncio.sleep(settle_seconds)
    finally:
        page.remove_listener("response", on_response)
    return TrackingCapture(...)
```

`build_observed_tracking()` then normalizes each beacon into a `{event_type, event_name, params, beacon_url}` shape for the comparator.

### 6.7 Comparator internals

`tracking_contract_comparator.py` → `compare(expected: TrackingContract, observed: TrackingObservation) → ComparisonResult`:

```python
class ComparisonResult:
    status: "PASS" | "FAIL" | "WARN"
    gap_code: str | None   # "missing_tracking" | "wrong_beacon_type" | "wrong_event" | "no_blueprint" | …
    notes: List[str]
```

`expected` comes from `tracking_contract_generator.generate_contract(filter_key, platform, element)` which consults `tracking_blueprint_service` (the blueprint registry).

`apply_comparison_to_scenario(scenario, expected, observed, result)` attaches `gap_code`, `expected_contract`, `observed_contract` to the scenario dict so the frontend can render prescriptive diffs.

---

## 7. Failure handling and observability

Every probe and engine logs structured events for the audit trail. Most emit `INTERACTION_CRAWL` events that can be grepped:

| Event | Stage | What it confirms |
|-------|-------|------------------|
| `scope_plan` | Pre-audit | Categories, subtype keys, `engine_gates` in scope |
| `collector_run` | Discovery | Which collector ran, how many candidates |
| `discovery_summary` | Discovery | Per-subtype counts, sources, element samples |
| `pipeline_stage` | Per-URL | Which pipeline stage ran / skipped |
| `probe_crawl` | Audit | Subtype, method (`interaction_inventory` vs `dom_locator`), samples |
| `PROBE FAILED` | Audit | Stage, selector, control_label, reason, retry_count, duration_ms |

Helper: `interaction_crawl_logging.py` → `log_probe_crawl`, `log_interaction_crawl`.

Helper: `interaction_probes/probe_common.py`:
- `ProbeDiagnostics` dataclass captures failure context.
- `log_probe_failure()` emits both `logger.warning` and `audit_logger.warning` and returns the diagnostics.
- `build_probe_failure_scenario()` converts diagnostics into a `status=WARN` scenario so the audit **never silently fails** — operators always see a row.

Helper: `probe_common.scroll_control_into_view_if_needed()` scrolls only when the control is outside the current viewport, saving time on long pages.

---

## 8. Per-stage timing

`audit_stage_timing.py` → `AuditStageTimer` measures each pipeline stage:

```python
with AuditStageTimer(audit_logger, stage="hover_probe", url=url):
    scenarios.extend(await run_hover_probe(...))
```

The timer logs `PERF url=… stage=… duration_ms=…` and attaches `stage_timings` to `technical_details`. This is the primary tool for diagnosing slow categories.

---

## 9. Implementation status table (all 71 keys)

### Category 1 — Page Lifecycle

| Subtype | Discovery | Audit | Prescriptive | Heal |
|---------|-----------|-------|--------------|------|
| `page_load` | N/A | Live | Live | Partial (`Tag presence`) |

### Category 2 — Click

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `button_click` | Live | Live | Live |
| `text_link` | Live | Live | Live |
| `logo_home` | Live | Live | Live |
| `click_phone` | Live | Live | Live |
| `click_whatsapp` | Live | Live | Live |
| `cta` | Live | Live | Live |
| `click_to_top` | Probe-time | Live | Live |
| `card_click` | Live (placement detector) | Live (CTA sweep) | Live |
| `image_click` | Live (`image_link_collector`) | Live (`image_click_probe`) | Live |

### Category 3 — Hover

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `hover` | Inventory (link/button rows) | Live | Live |
| `hover_animation` | Live (`hover_subtype_collector`) | Live (`hover_subtype_probes`) | Live |
| `hover_tooltip` | Live | Live | Live |
| `hover_dropdown` | Live | Live | Live |
| `hover_zoom` | Live | Live | Live |

### Category 4 — Scroll

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `scroll` | N/A | Live | Live |
| `horizontal_scroll` | Live (`scroll_signal_collector`) | Live | Live |
| `infinite_scroll` | Live | Live | Live |
| `sticky_scroll` | Live | Live | Live |
| `scroll_reveal_animation` | Live | Live | Live |
| `parallax_scroll` | Live | Live | Live |

### Category 5 — Input

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `text_input` | Planned | Planned | Planned |
| `search` | Live (`search_collector`) | Live (`internal_search_probe`) | Live |
| `form` | Live (`form_collector`) | Live (`form_tracking_engine`) | Live |
| `checkbox_selection` | Planned | Planned | Planned |
| `radio_button_selection` | Planned | Planned | Planned |
| `date_picker` | Planned | Planned | Planned |
| `file_upload` | Planned | Planned | Planned |
| `otp_input` | Planned | Planned | Planned |

### Category 6 — Selection

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `dropdown` | Probe-time | Live (`dropdown_probe`) | Live |
| `multi_select_dropdown` | Planned | Planned | Planned |
| `tabs` | Planned | Planned | Planned |
| `filters` | Planned | Planned | Planned |
| `sort_selection` | Planned | Planned | Planned |
| `category_selection` | Planned | Planned | Planned |
| `location` | Probe-time (config) | Live (`location_probe`) | Live |

### Category 7 — Popup & Overlay

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `popup` | Live (CTA placement detector) | Live (CTA heavy sweep) | Live |
| `modal_interaction` | Planned | Planned | Planned |
| `alert_popup` | Planned | Planned | Planned |
| `tooltip` | Planned | Planned | Planned |
| `side_drawer` | Planned | Planned | Planned |
| `fullscreen_overlay` | Planned | Planned | Planned |

### Category 8 — Navigation

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `menu_navigation` | Planned | Planned | Planned |
| `hamburger_menu` | Planned | Planned | Planned |
| `breadcrumb_navigation` | Planned | Planned | Planned |
| `pagination` | Planned | Planned | Planned |
| `sidebar_navigation` | Planned | Planned | Planned |
| `anchor_link_navigation` | Planned | Planned | Planned |

### Category 9 — Media

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `hero_banner` | Live (placement detector) | Live (CTA heavy sweep) | Live |
| `carousel_slider` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |
| `video_play_pause` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |
| `image_zoom` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |
| `lightbox_interaction` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |
| `gallery_interaction` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |

### Category 10 — Feedback

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `loading_indicators` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `progress_bars` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `success_messages` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `error_messages` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `toast_notifications` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `confirmation_dialogs` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |

### Category 11 — Authentication

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `login` | Probe-time (`auth_probe`) | Live (`auth_probe`); also `form` when scoped | Live |
| `signup` | Probe-time (`auth_probe`) | Live (`auth_probe`); also `form` when scoped | Live |
| `password_toggle` | Probe-time (dom_locator) | Live (`auth_probe`) | Live |
| `otp_verification` | Probe-time (dom_locator) | Live (`auth_probe`) | Live |
| `forgot_password` | Probe-time (dom_locator) | Live (`auth_probe`) | Live |
| `social_login` | Probe-time (dom_locator) | Live (`auth_probe`) | Live |

### Category 12 — Gesture

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `swipe` | Probe-time (touch dispatch) | Live (`gesture_probe`) | Live |
| `drag_and_drop` | Probe-time (dom_locator) | Live (`gesture_probe`) | Live |
| `pinch_zoom` | Probe-time (touch dispatch) | Live (`gesture_probe`) | Live |
| `pull_to_refresh` | Probe-time (touch dispatch) | Live (`gesture_probe`) | Live |
| `long_press` | Probe-time (touch dispatch) | Live (`gesture_probe`) | Live |

---

## 10. Step-by-step recipe: adding a new subtype

This recipe applies to every planned row above (e.g. `tabs`, `hamburger_menu`, `login`, `swipe`).

### 10.1 Backend changes

```text
1. Registry (backend/data/audit_interaction_registry.json):
   - Update the filter_key row: engine_gate: "my_new_gate", execution_profile: "light"
   - is_active: true
   - Add scenario_filter_key(s): scenario_id "my_subtype_tracking" → filter_key "my_subtype"

2. Scope (backend/services/audit_interaction_scope.py):
   - Add GATE_MY_NEW = "my_new_gate"
   - ALL_INTERACTION_GATES.add(GATE_MY_NEW)
   - Add helper: def my_new_enabled(runner, audit_logger=None): return gate_enabled(runner, GATE_MY_NEW, audit_logger)

3. Probe (backend/services/interaction_probes/my_new_probe.py):
   - async def run_my_new_probe(page, *, audit_logger=None, prescriptive_mode=False, platform="adobe_launch", session=None, interaction_inventory=None) -> List[Dict]:
       ...
   - Use filter_inventory_for_filter_key if you want inventory-first
   - Use evaluate_probe_interaction(...) for the prescriptive contract

4. Runner (backend/services/interaction_probes/runner.py):
   - Import run_my_new_probe
   - Inside run_interaction_probes(...):
       if gate_enabled(scope_runner, GATE_MY_NEW, audit_logger):
           try: scenarios.extend(await run_my_new_probe(page, ...))
           except Exception as exc: log_probe_failure(...)

5. Capabilities (backend/services/audit_diagnosis_capabilities.py):
   - get_diagnosis_capabilities returns filter_keys with engine_gate != "planned"
   - Once the row is active, the key appears in supported_interaction_keys

6. Frontend (frontend/components/add-interaction-filter-dialog.tsx):
   - The taxonomy admin picks up the new row from /api/audit/interaction-filters
   - interaction-scope-picker.tsx disables it on platforms that don't support it
```

### 10.2 Testing

```text
1. Unit tests:
   - Resolve_filter_key returns the new key with the right metadata
   - Probe action emits a scenario with the right scenario_id

2. Integration test on a known site:
   - Page with a dropdown → run audit → confirm dropdown_menu_tracking scenario present
   - Page without → run audit → confirm probe_failure_scenario (WARN)

3. INTERACTION_CRAWL log assertion:
   - probe_batch_plan event should include run_my_new=True/False based on scope
   - probe_crawl event should include method=interaction_inventory or dom_locator
```

---

## 11. Key file index (all 71 keys)

| Concern | File |
|---------|------|
| Master taxonomy + mappings | `backend/data/audit_interaction_registry.json` |
| Filter service + resolver | `backend/services/audit_interaction_filter_service.py`, `backend/services/audit_interaction_filter_mappings.py` |
| Scope gating (all gates) | `backend/services/audit_interaction_scope.py` |
| Capabilities (planned vs live) | `backend/services/audit_diagnosis_capabilities.py` |
| URL crawl | `backend/services/url_crawler.py` |
| Playwright browser config | `backend/services/playwright_audit_browser.py` |
| Audit orchestrator | `backend/services/comprehensive_audit_service.py` |
| Per-URL Launch/GTM engine | `backend/services/advanced_analytics_audit_engine.py` |
| Per-URL AEP engine | `backend/services/aep_websdk_audit_engine.py` |
| Pipeline (ordered stages) | `backend/services/audit_pipeline/presets.py`, `pipeline.py` |
| Per-stage timing | `backend/services/audit_stage_timing.py` |
| Crawl verification logs | `backend/services/interaction_crawl_logging.py` |
| Browser pool | `backend/services/audit_browser_pool.py` |
| Classification cache | `backend/services/audit_interaction_classification_cache.py` |
| DOM discovery | `backend/services/interaction_discovery/discovery_engine.py`, `discovery_graph.py` |
| Discovery hook from engine | `backend/services/interaction_discovery/engine_hooks.py` |
| Collector registry | `backend/services/interaction_discovery/collector_registry.py` |
| Classifiers | `backend/services/interaction_discovery/classifier.py` |
| Collectors (link, button, form, search, image_link, hover_subtype, scroll_signal) | `backend/services/interaction_discovery/collectors/*.py` |
| CTA click engine (button, text_link, logo_home, cta, hero_banner, popup, card_click) | `backend/services/cta_tracking_engine.py` |
| Placement detector | `backend/services/cta_placement.py` |
| Form audit engine | `backend/services/form_tracking_engine.py` |
| Scroll analyzer | `backend/services/scroll_depth_analyzer.py` |
| 404 tracking | `backend/services/page404_tracking_engine.py` |
| Probe runner | `backend/services/interaction_probes/runner.py` |
| Probe inventory helpers | `backend/services/interaction_probes/inventory_utils.py` |
| Phone/WhatsApp probe | `backend/services/interaction_probes/phone_whatsapp_probe.py` |
| Hover probe | `backend/services/interaction_probes/hover_probe.py` |
| Hover subtype probes | `backend/services/interaction_probes/hover_subtype_probes.py` |
| Click to top probe | `backend/services/interaction_probes/click_to_top_probe.py` |
| Image click probe | `backend/services/interaction_probes/image_click_probe.py` |
| Internal search probe | `backend/services/interaction_probes/internal_search_probe.py` |
| Dropdown probe | `backend/services/interaction_probes/dropdown_probe.py` |
| Location probe | `backend/services/interaction_probes/location_probe.py` |
| Prescriptive core | `backend/services/interaction_probes/prescriptive_probe.py` |
| Beacon capture | `backend/services/interaction_probes/beacon_capture.py` |
| Probe utilities | `backend/services/interaction_probes/probe_common.py`, `probe_config.py`, `link_utils.py` |
| Blueprint contracts | `backend/services/tracking_contract_generator.py`, `tracking_contract_comparator.py`, `tracking_blueprint_service.py`, `tracking_blueprint_defaults.py`, `tracking_blueprint_models.py` |
| Frontend scope picker | `frontend/components/interaction-scope-picker.tsx` |
| Taxonomy admin | `frontend/components/audit-interaction-filters-settings.tsx`, `add-interaction-filter-dialog.tsx` |
| Heal / contracts (frontend) | `frontend/lib/tracking-contract.ts`, `audit-heal-goals-resolver.ts`, `heal-interaction-config.ts`, `diagnosis-capabilities.ts` |

---

## 12. Verifying crawls in production logs

After an audit, filter logs for **`INTERACTION_CRAWL`**:

```text
collector_run          → which DOM collector ran and how many candidates
discovery_summary      → per-subtype counts and element samples
scope_plan             → categories, subtype keys, engine_gates in scope
pipeline_stage         → which stage ran / skipped (hover_probe, cta_tracking, …)
probe_crawl            → subtype, method (interaction_inventory vs dom_locator), samples
PROBE FAILED           → stage, selector, control_label, reason, retry, duration
PERF                   → per-stage timing (duration_ms)
```

A complete crawl of all live categories produces:

- 1 `page_load` row per URL (always).
- N `cta_tracking_*` rows (heavy path) when scope includes a heavy key.
- 0–3 `hover_interaction_tracking` rows + 0–4 per subtype.
- 1 `scroll_depth_tracking` row + 0–5 per subtype.
- N `form_tracking_*` rows (one or more per form).
- 0–4 `dropdown_menu_tracking` rows + 0–3 `location_interaction_tracking` rows.
- 0–3 `click_phone_tracking` / `click_whatsapp_tracking` rows.
- 0–2 `click_to_top_tracking` rows.
- 0–N `image_click_tracking` rows.
- 0–1 `internal_search_tracking` rows.

---

## 13. Performance characteristics

| Concern | Today | Recommendation |
|---------|-------|----------------|
| CTA with proxies off | Reuses `self.page` | Keep |
| CTA with proxies on | Worker browsers per URL | See Interaction-Engine-Performance-Improvements |
| Hover runs before CTA | Necessary (CTA mutates DOM) | Keep |
| Search re-resolves locators per item | Cache resolved locators per page | Cache by selector + href |
| Dropdown broad selector sweep | Works on most sites | Add inventory-first path |
| Form re-enumeration at audit time | Re-runs form finder | Reuse discovery candidates |
| Pop-up logic inside CTA sweep | Free | Keep |
| Planned probes (gesture, etc.) | Touch events need separate browser context | Launch touch-capable context |

See [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md) for the full roadmap.

---

## 14. Related documentation

| Document | Use when |
|----------|----------|
| [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) | Architecture + per-category 1–4 reference |
| [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) | Backend program logic for categories 1–4 |
| [interaction-categories-5-to-8/Interaction-Categories-5-8-Technical-Guide.md](./interaction-categories-5-to-8/Interaction-Categories-5-8-Technical-Guide.md) | Input / Selection / Popup / Navigation guide |
| [interaction-categories-9-to-12/Interaction-Categories-9-12-Technical-Guide.md](./interaction-categories-9-to-12/Interaction-Categories-9-12-Technical-Guide.md) | Media / Feedback / Authentication / Gesture guide |
| [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) | Taxonomy, engine gates, scaling |
| [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md) | Performance + scalability roadmap |
| [crawl-flow.md](./crawl-flow.md) | Full URL crawl walkthrough |
| [filter_implementation.md](./filter_implementation.md) | Engine gate design + scope rules |
| [Interaction-Planned-Subtypes-Implementation.md](./Interaction-Planned-Subtypes-Implementation.md) | Wave plan for planned subtypes |
| [tracking-discovery/02-Interaction-Discovery-Engine.md](./tracking-discovery/02-Interaction-Discovery-Engine.md) | Discovery data contract |