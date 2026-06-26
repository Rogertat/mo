# Interaction Categories 1–4 — Technical Guide

**Version:** 1.0.0  
**Date:** 2026-06-26  
**Audience:** Backend, frontend, and QA engineers  
**Related:** [crawl-flow.md](./crawl-flow.md) · [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) · [tracking-discovery/02-Interaction-Discovery-Engine.md](./tracking-discovery/02-Interaction-Discovery-Engine.md) · [tracking-discovery/10-Implementation-Process.md](./tracking-discovery/10-Implementation-Process.md)

---

## 1. Purpose

This document explains **how the system discovers, classifies, and audits** interactions in the first four taxonomy categories:

| # | Category | Subcategories (registry) |
|---|----------|--------------------------|
| 1 | Page Lifecycle Interactions | Page Load |
| 2 | Click Interactions | Button click, Text link, Logo/Home, Click to phone, Click to WhatsApp, CTA click, Click to top, Card click *(planned)*, Image click *(planned)* |
| 3 | Hover Interactions | Hover highlight, Hover animation *(planned)*, Hover tooltip *(planned)*, Hover dropdown *(planned)*, Hover zoom *(planned)* |
| 4 | Scroll Interactions | Vertical scroll, Horizontal scroll *(planned)*, Infinite scroll *(planned)*, Sticky scroll *(planned)*, Scroll reveal animation *(planned)*, Parallax scroll *(planned)* |

**Live** = registry row has a real `engine_gate` (not `"planned"`) and an audit module runs.  
**Planned** = taxonomy row exists in `audit_interaction_registry.json` but no probe/engine is wired yet.

---

## 2. Architecture overview

The system uses **two separate layers**. Do not confuse URL crawl with interaction discovery.

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  STAGE 1: URL CRAWL (which pages?)                                     │
│  url_crawler.crawl_page() → sitemap + BFS → urls_to_process[]           │
│  Technology: aiohttp + BeautifulSoup (no Playwright, no DOM UI scan)  │
└─────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  STAGE 2: PER-URL DIAGNOSIS (what UI + does tracking fire?)             │
│  Playwright opens each URL → engines + probes → scenario_results[]      │
│                                                                         │
│  Optional sub-step (discovery_mode ≠ off):                              │
│    interaction_discovery/ → DOM inventory → discovered_interactions[]     │
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Five-plane model (prescriptive pipeline)

```text
PLANE 1  Configuration     Taxonomy registry · Blueprints · Scope mappings
PLANE 2  Discovery           DOM collectors · classifier · discovered_interactions[]
PLANE 3  Prescription        Blueprint registry · contract generator
PLANE 4  Diagnosis            Engines · probes · beacon capture · comparator
PLANE 5  Remediation           Goal generator · autotag · heal deploy
```

### 2.2 Three-level taxonomy model

```text
Category (taxonomy_category_key)     e.g. click, hover, scroll
    ↓
Subtype (interaction_filter_key)     e.g. click_phone, hover, scroll
    ↓
Audit engine (engine_gate)           e.g. cta_tracking, hover_probe, scroll_depth
```

- `interaction_scope` always lists **subtype keys** (`cta`, `scroll`, …), never category keys.
- Categories are for **UI grouping and reporting**; engines are for **execution**.

**Source of truth:** `backend/data/audit_interaction_registry.json` (loaded into DB via `audit_interaction_filter_repository.py`).

---

## 3. End-to-end execution flow

### 3.1 Audit entry point

| Item | Location |
|------|----------|
| Orchestrator | `backend/services/comprehensive_audit_service.py` → `create_comprehensive_audit()` |
| API | `backend/routers/base_routes.py` |
| Frontend | `frontend/app/audit/page.tsx`, `frontend/components/create-project-form.tsx` |

**Key request parameters:**

| Parameter | Values | Effect |
|-----------|--------|--------|
| `audit_depth` | `single`, `10`, `25`, `50`, `100`, `all` | How many URLs to audit; `single` skips crawl |
| `interaction_scope` | `["scroll", "click_phone", …]` or omitted | Gates which engines/probes run |
| `discovery_mode` | `off`, `inventory_only`, `prescriptive` | Whether DOM discovery + contract comparison run |
| `audit_type` | `launch`, `gtm`, `aep_websdk` | Platform-specific engines and blueprints |

### 3.2 Per-URL diagnosis pipeline (Adobe Launch / GTM)

```mermaid
flowchart TD
    URL([Crawled URL opened in Playwright]) --> PL[page_load · infrastructure_audit]
    PL --> DISC{discovery_mode ≠ off?}
    DISC -->|Yes| DISCR[Interaction discovery DOM scan]
    DISC -->|No| CTA
    DISCR --> CTA{cta_tracking scoped?}
    CTA -->|Yes| CTAR[CTA engine · classify clicks]
    CTA -->|No| Form
    CTAR --> Form{form_tracking scoped?}
    Form -->|No| Scroll
    Form -->|Yes| FormR[Form engine]
    FormR --> Scroll{scroll_depth scoped?}
    Scroll -->|Yes| ScrollR[Scroll analyzer]
    Scroll -->|No| Probes
    ScrollR --> Probes{interaction probes scoped?}
    Probes -->|Yes| PR[phone · whatsapp · hover · click_to_top · …]
    Probes -->|No| Val
    PR --> Val[Validate · score · prescriptive compare]
    Val --> OUT([scenario_results for this URL])
```

**Probe orchestrator:** `backend/services/interaction_probes/runner.py` → `run_interaction_probes()`

**Scope gating:** `backend/services/audit_interaction_scope.py` → `InteractionScopeRunner`

When `interaction_scope` is omitted, all active subtype keys run. When set, only matching `engine_gate` modules execute.

---

## 4. Interaction discovery engine (DOM inventory)

Runs when `discovery_mode` is `inventory_only` or `prescriptive`. Does **not** click elements or emit PASS/FAIL — it inventories DOM and classifies.

### 4.1 Module layout

```text
backend/services/interaction_discovery/
    discovery_engine.py       # discover_interactions_on_page()
    classifier.py               # element_metadata → interaction_filter_key
    models.py                   # DiscoveredInteraction, RawInteractionCandidate
    engine_hooks.py             # run_interaction_discovery_for_engine()
    scope_filter.py             # filter by interaction_scope
    collectors/
        link_collector.py       # anchors: tel, WhatsApp, generic links
        button_collector.py     # button, role=button, .btn, .cta
        form_collector.py       # <form> elements
        search_collector.py     # search inputs
```

### 4.2 Discovery sequence

```mermaid
sequenceDiagram
    participant ENG as Audit engine
    participant DE as discovery_engine
    participant Col as collectors
    participant Cls as classifier
    participant BP as contract generator

    ENG->>DE: discover_interactions_on_page(page, scope, platform)
    par Parallel collectors
        DE->>Col: link_collector
        DE->>Col: button_collector
        DE->>Col: form_collector
        DE->>Col: search_collector
    end
    Col-->>DE: RawInteractionCandidate[]
    loop Each candidate
        DE->>Cls: classify_interaction(element_metadata)
        Cls-->>DE: filter_key + confidence + signals
        opt prescriptive / include_contracts
            DE->>BP: generate_contract(filter_key, platform, element)
            BP-->>DE: tracking_contract
        end
    end
    DE->>DE: dedupe by discovery_id
    DE-->>ENG: DiscoveredInteraction[] (as dicts)
```

### 4.3 Data contract — `DiscoveredInteraction`

| Field | Description |
|-------|-------------|
| `discovery_id` | SHA-256 hash of `page_url + tag + selector + href + text` (first 32 chars) |
| `page_url` | URL where element was found |
| `interaction_filter_key` | Subtype key (`click_phone`, `hover`, …) or `null` if unclassified |
| `classification_confidence` | 0.0–1.0 |
| `classification_signals` | Which rule matched (`link_kind_filter_key`, `placement_filter_key`, …) |
| `element` | `tag`, `text`, `href`, `selector`, `aria_label`, `placement_id`, … |
| `element_metadata` | Feeds `resolve_filter_key()` — same shape as audit scenario rows |
| `discovery_source` | `link_collector`, `button_collector`, `form_collector`, `search_collector` |
| `tracking_contract` | Present when `include_contracts=true` and key resolves |

**API:** `GET /api/audit/{session}/discovered-interactions`  
**Storage:** `technical_details.discovered_interactions` on audit session

### 4.4 Classification rules (priority order)

Implemented in `classifier.py` and `audit_interaction_filter_mappings.py` → `resolve_filter_key()`:

| Priority | Mapping kind | `element_metadata` field | Example |
|----------|--------------|--------------------------|---------|
| 1 | `link_kind_filter_key` | `link_kind` | `tel` → `click_phone`, `whatsapp` → `click_whatsapp` |
| 2 | `interaction_kind_filter_key` | `interaction_kind` | `dropdown` → `dropdown`, `click_to_top` → `click_to_top` |
| 3 | `logo_home_rule` | `placement_id` + `nav_role` | `header_nav` + `logo_home` → `logo_home` |
| 4 | `placement_filter_key` | `placement_id` | `hero_banner` → `hero_banner`, `carousel` → `carousel_slider` |
| 5 | `scenario_filter_key` | `scenario_id` | `scroll_depth_tracking` → `scroll` |
| 6 | `scenario_filter_key_prefix` | `scenario_id` prefix | `form_tracking_*` → `form` |

**Discovery classifier difference:** Does **not** apply `default_click_filter_key`. Unresolved elements stay `null` (fail closed).

**Audit CTA engine difference:** Applies `default_click_filter_key` → `button_click` for generic buttons.

---

## 5. Category 1 — Page Lifecycle Interactions

### 5.1 Page Load (`page_load`)

| Attribute | Value |
|-----------|-------|
| Registry key | `page_load` |
| Category | `page_lifecycle` / Page Lifecycle Interactions |
| Engine gate | `infrastructure_audit` |
| Execution profile | `light` |
| Status | **Live** |

#### What it does

Runs **first on every URL** after Playwright navigation. Verifies analytics infrastructure — not a DOM element interaction.

```mermaid
flowchart LR
    A[Navigate URL] --> B[Detect Launch / AA / GTM / AEP tags]
    B --> C[Cookie consent handling]
    C --> D[Capture network + data layer]
    D --> E[Emit infrastructure scenarios]
```

#### Key modules

| Module | File |
|--------|------|
| Adobe Launch / GTM | `advanced_analytics_audit_engine.py` |
| AEP Web SDK | `aep_websdk_audit_engine.py` |

#### Output scenarios (mapped to `page_load`)

| scenario_id | Platform |
|-------------|----------|
| `adobe_launch` | Launch |
| `adobe_analytics_beacons` | Launch |
| `rsid_detection`, `pagename_detection` | Launch |
| `gtm_tag_presence`, `gtm_library_validation` | GTM |
| `ga4_page_view_coverage`, `ga4_duplicate_events` | GTM |
| `aep_page_view`, `aep_alloy_launch` | AEP |

#### Discovery note

Page Load is **not** discovered via DOM collectors. It is implicit per crawled URL. Optional future enhancement: emit a synthetic `DiscoveredInteraction` per URL for inventory mode.

#### Prescriptive mode

Infrastructure scenarios map to `page_load` via `scenario_filter_key` mappings. Blueprint defines expected pageload contract (tag presence, beacon shape).

---

## 6. Category 2 — Click Interactions

### 6.1 Overview

Click subtypes split across two execution paths:

| Path | Engine gate | Subtypes | Behavior |
|------|-------------|----------|----------|
| **Heavy CTA sweep** | `cta_tracking` | `button_click`, `cta`, `text_link`, `logo_home`, `hero_banner`, `popup` | Separate Playwright workers; clicks many elements |
| **Light probes** | `cta_tracking` (light profile) | `click_phone`, `click_whatsapp` | Targeted tel/WhatsApp link clicks |
| **Dedicated probe** | `click_to_top_probe` | `click_to_top` | Scroll down → find scroll-to-top control → click |

### 6.2 Live subtypes — technical detail

#### Button click (`button_click`)

| Item | Detail |
|------|--------|
| Discovery | `button_collector.py` — `button`, `[role=button]`, `input[type=submit]`, `.btn` |
| Classification | `default_click_filter_key` in audit; discovery may return `null` without extra signals |
| Audit | `cta_tracking_engine.py` → `run_parallel_analysis()` |
| Prescriptive | `generate_contract("button_click", platform, element)` |

#### Text link click (`text_link`)

| Item | Detail |
|------|--------|
| Discovery | `link_collector.py` — generic `http`, `/`, `#` anchors |
| Classification | `link_kind_filter_key`: `text_link` or `internal_campaign` → `text_link` |
| Audit | CTA engine clicks link; resolver assigns `text_link` |
| Placement | `read_cta_placement()` from `cta_placement.py` |

#### Logo/Home click (`logo_home`)

| Item | Detail |
|------|--------|
| Discovery | `link_collector.py` — header nav link with home/root href heuristic |
| Classification | `nav_role: logo_home` + `placement_id: header_nav` → `logo_home_rule` |
| Audit | CTA engine; may exclude inner-page nav CTAs when not on base URL |

#### Click to phone (`click_phone`)

| Item | Detail |
|------|--------|
| Discovery | `link_collector.py` — `href^="tel:"` |
| Classification | `link_kind: tel` → `click_phone` |
| Audit | `phone_whatsapp_probe.py` (can run without full CTA sweep when scoped) |
| Prescriptive MVP | Full contract compare: event, datalayer, beacon type |

#### Click to WhatsApp (`click_whatsapp`)

| Item | Detail |
|------|--------|
| Discovery | `link_collector.py` — `wa.me`, `whatsapp.com`, `whatsapp:` schemes |
| Classification | `link_kind: whatsapp` → `click_whatsapp` |
| Audit | `phone_whatsapp_probe.py` |

#### CTA click (`cta`)

| Item | Detail |
|------|--------|
| Discovery | `button_collector.py` with CTA placement signals |
| Classification | Heavy profile; default CTA when no more specific rule matches |
| Audit | CTA engine — `execution_profile: heavy` keys trigger full sweep |
| Scope | `full_cta_tracking_enabled()` in `audit_interaction_scope.py` |

#### Click to top (`click_to_top`)

| Item | Detail |
|------|--------|
| Discovery | Classified via `interaction_kind: click_to_top` when detected |
| Audit | `click_to_top_probe.py` — scroll page → find control → click → capture beacons |
| Engine gate | `click_to_top_probe` |

### 6.3 CTA engine flow (heavy click path)

```mermaid
flowchart TD
    A[Scope includes heavy CTA keys?] -->|Yes| B[Spawn separate Playwright workers]
    B --> C[Reload page in worker]
    C --> D[Find buttons + links]
    D --> E[Click each visible element]
    E --> F[Capture /b/ss/ or GA4 beacons]
    F --> G[resolve_filter_key via element_metadata]
    G --> H{Classification}
    H -->|tel:| click_phone
    H -->|wa.me| click_whatsapp
    H -->|hero_banner placement| hero_banner
    H -->|logo_home rule| logo_home
    H -->|popup pattern| popup
    H -->|generic link| text_link
    H -->|default| button_click / cta
```

**File:** `backend/services/cta_tracking_engine.py`  
**Note:** Does not use the shared audit browser — spawns its own Chromium per worker (2 workers × 4 iterations).

### 6.4 Light probe flow (phone, WhatsApp, click-to-top)

```mermaid
flowchart LR
    A[Find target element] --> B[Execute action click/hover]
    B --> C[capture_tracking_during]
    C --> D{prescriptive_mode?}
    D -->|Yes| E[generate_contract + compare]
    D -->|No| F[Legacy beacon count PASS/FAIL]
    E --> G[Scenario with gap_code]
```

**Shared evaluator:** `interaction_probes/prescriptive_probe.py` → `evaluate_probe_interaction()`

### 6.5 Planned subtypes

| Subtype | Registry status | Planned approach |
|---------|-----------------|------------------|
| Card click (`card_click`) | `engine_gate: planned` | Detect parent `.card` / `[data-card]`; map `placement_id: card` → `card_click`; reuse `cta_tracking` |
| Image click (`image_click`) | `engine_gate: planned` | Detect `a:has(img)`, clickable images; new `link_kind: image_click`; reuse `cta_tracking` |

Mappings for heal issue types already exist in registry (`filter_key_to_issue_type`).

---

## 7. Category 3 — Hover Interactions

### 7.1 Hover highlight (`hover`) — Live

| Attribute | Value |
|-----------|-------|
| Registry key | `hover` |
| Category | `hover` / Hover Interactions |
| Engine gate | `hover_probe` |
| Execution profile | `light` |
| Status | **Live** |

#### Technical flow

```mermaid
flowchart LR
    A[Find hoverable controls] --> B[scroll_into_view + hover]
    B --> C[capture_tracking_during]
    C --> D{prescriptive_mode?}
    D -->|Yes| E[Compare to hover blueprint]
    D -->|No| F[Legacy PASS/FAIL]
```

#### Implementation details

| Item | Detail |
|------|--------|
| File | `interaction_probes/hover_probe.py` |
| Selector | `a[href]`, `button`, `[role=button]`, `[role=link]`, submit/button inputs |
| Max probes | 3 controls per page |
| Scenario IDs | `hover_interaction_tracking` (Launch), `gtm_hover_tracking`, `aep_hover_tracking` |
| Scope gate | `GATE_HOVER_PROBE` in `audit_interaction_scope.py` |

#### Discovery

Hover is **not** collected by a dedicated hover collector today. The hover probe finds elements at audit time. Discovery may classify buttons/links that could be hovered, but subtype `hover` is assigned at probe execution via `interaction_kind: hover`.

### 7.2 Planned hover subtypes

| Subtype | Planned detection | Planned audit |
|---------|-------------------|---------------|
| Hover animation | CSS `transition`/`animation` on `:hover` | Hover + verify animation class + beacon |
| Hover tooltip | `[title]`, `[data-tooltip]`, `[role=tooltip]` | Hover + wait for tooltip visibility |
| Hover dropdown | `.dropdown`, `[aria-haspopup]` | Hover + submenu visible (may overlap `dropdown_probe`) |
| Hover zoom | `transform: scale` on image containers | Hover on image/card + beacon |

**Recommended future structure:** `hover_collector.py` at discovery time + subtype-specific probe functions under `hover_probe.py`.

---

## 8. Category 4 — Scroll Interactions

### 8.1 Vertical scroll (`scroll`) — Live

| Attribute | Value |
|-----------|-------|
| Registry key | `scroll` |
| Category | `scroll` / Scroll Interactions |
| Engine gate | `scroll_depth` |
| Execution profile | `medium` |
| Status | **Live** |

#### Technical flow

```mermaid
flowchart LR
    A[Open NEW browser instance] --> B[Navigate URL · networkidle]
    B --> C[Scroll 25% · 50% · 75% · 90% · 100%]
    C --> D[Pause per milestone]
    D --> E[Count scroll beacons / GA4 en=scroll_*]
    E --> F[Emit scroll_depth_tracking scenario]
```

#### Implementation details

| Item | Detail |
|------|--------|
| Analyzer | `backend/services/scroll_depth_analyzer.py` |
| Engine wire | `advanced_analytics_audit_engine.py` → `_run_scroll_depth_analysis()` |
| Scope gate | `scroll_depth_enabled()` — requires `scroll` key in scope (maps to `scroll_depth` gate) |
| Scenario ID | `scroll_depth_tracking` (Launch), `aep_scroll_depth_tracking` (AEP) |
| Browser | Uses **its own** Playwright browser — not the shared audit page |

#### Beacon detection

| Platform | Signals |
|----------|---------|
| Adobe Analytics | `pev2=scroll` or scroll-related link tracking |
| GA4 | `en=scroll`, `scroll_25`, `scroll_50`, etc. in `/g/collect` |
| GTM | Post-scroll observe window (`DEFAULT_GTM_POST_SCROLL_OBSERVE_S = 12s`) |

#### Prescriptive mode

`enrich_scroll_scenario_prescriptive()` adds `expected_contract` when `discovery_mode: prescriptive`.

### 8.2 Planned scroll subtypes

| Subtype | Planned detection | Planned audit |
|---------|-------------------|---------------|
| Horizontal scroll | `overflow-x: auto/scroll` containers | `scrollLeft` on container + beacon capture |
| Infinite scroll | Load-more sentinel, IntersectionObserver | Multi-pass scroll to bottom + content height check |
| Sticky scroll | `position: sticky` elements | Scroll past threshold + sticky state assertion |
| Scroll reveal animation | `.aos`, IntersectionObserver, animate-on-scroll | Scroll into view + wait for animation class |
| Parallax scroll | Scroll-linked `transform` listeners | Scroll with parallax layer + event capture |

**Recommended future structure:** `scroll_collector.py` at discovery + `scroll_probe_runner.py` orchestrating subtype-specific analyzers.

---

## 9. Scope gating reference

`InteractionScopeRunner` maps subtype keys → engine gates via DB registry.

| Engine gate | Subtype keys (examples) | Enable function |
|-------------|-------------------------|-----------------|
| `infrastructure_audit` | `page_load` | Always runs on every URL |
| `cta_tracking` | `button_click`, `cta`, `text_link`, `logo_home`, `hero_banner`, `popup`, `click_phone`, `click_whatsapp` | `full_cta_tracking_enabled()`, light probes |
| `click_to_top_probe` | `click_to_top` | `gate_enabled(GATE_CLICK_TO_TOP_PROBE)` |
| `hover_probe` | `hover` | `gate_enabled(GATE_HOVER_PROBE)` |
| `scroll_depth` | `scroll` | `scroll_depth_enabled()` |
| `form_tracking` | `form` | `form_tracking_enabled()` |
| `internal_search` | `search` | `internal_search_enabled()` |

**File:** `backend/services/audit_interaction_scope.py`

When scope is set and a gate has no matching keys, the engine logs e.g. `Skipping scroll depth (no 'scroll_depth' keys in interaction_scope)` and skips.

---

## 10. Prescriptive audit modes

| `discovery_mode` | Discovery inventory | Contract generation | Comparator on probes |
|------------------|--------------------|--------------------|----------------------|
| `off` | No | No | No (legacy PASS/FAIL) |
| `inventory_only` | Yes | Optional | No |
| `prescriptive` | Yes | Yes | Yes (`gap_code`, `expected_contract`, `observed_contract`) |

### 10.1 Gap codes (prescriptive)

| gap_code | Meaning |
|----------|---------|
| `missing_tracking` | No beacon / dataLayer push observed |
| `wrong_beacon_type` | Beacon fired but wrong type (e.g. page vs link) |
| `wrong_event` | Event name mismatch |
| `no_blueprint` | No blueprint row for subtype + platform |

**Comparator:** `backend/services/tracking_contract_comparator.py`  
**Blueprint registry:** `backend/services/tracking_blueprint_service.py`

---

## 11. Key file reference

| Area | Path |
|------|------|
| Master taxonomy + mappings | `backend/data/audit_interaction_registry.json` |
| Filter service | `backend/services/audit_interaction_filter_service.py` |
| Classification resolver | `backend/services/audit_interaction_filter_mappings.py` |
| Scope runner | `backend/services/audit_interaction_scope.py` |
| URL crawl | `backend/services/url_crawler.py` |
| Audit orchestrator | `backend/services/comprehensive_audit_service.py` |
| DOM discovery | `backend/services/interaction_discovery/` |
| Interaction probes | `backend/services/interaction_probes/` |
| CTA click audit | `backend/services/cta_tracking_engine.py` |
| Scroll audit | `backend/services/scroll_depth_analyzer.py` |
| Placement detection | `backend/services/cta_placement.py` |
| Blueprint defaults | `backend/services/tracking_blueprint_defaults.py` |
| Capabilities API | `backend/services/audit_diagnosis_capabilities.py` |
| Frontend scope picker | `frontend/components/interaction-scope-picker.tsx` |
| Audit results UI | `frontend/components/audit-results-real.tsx` |

---

## 12. API summary

| Endpoint | Purpose |
|----------|---------|
| `POST /api/audit/...` | Start audit with `interaction_scope`, `discovery_mode`, `audit_depth` |
| `GET /api/audit/interaction-filters` | Taxonomy groups + filter keys + mappings |
| `GET /api/audit/{session}/discovered-interactions` | DOM inventory for session |
| `GET /api/audit/diagnosis-capabilities` | Per-platform supported subtypes |
| `POST /api/tracking/contracts/preview` | Preview contract for an element + subtype |
| `GET /api/tracking/blueprints` | Blueprint registry |

---

## 13. Implementation status summary

### Category 1 — Page Lifecycle

| Subtype | Discovery | Audit | Prescriptive | Heal |
|---------|-----------|-------|--------------|------|
| Page Load | N/A (per URL) | Live | Live | Partial |

### Category 2 — Click

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| Button click | Live | Live | Live |
| Text link | Live | Live | Live |
| Logo/Home | Live | Live | Live |
| Click to phone | Live | Live | Live |
| Click to WhatsApp | Live | Live | Live |
| CTA click | Live | Live | Live |
| Click to top | Live | Live | Live |
| Card click | Planned | Planned | Planned |
| Image click | Planned | Planned | Planned |

### Category 3 — Hover

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| Hover highlight | Probe-time | Live | Live |
| Hover animation | Planned | Planned | Planned |
| Hover tooltip | Planned | Planned | Planned |
| Hover dropdown | Planned | Planned | Planned |
| Hover zoom | Planned | Planned | Planned |

### Category 4 — Scroll

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| Vertical scroll | N/A | Live | Live |
| Horizontal scroll | Planned | Planned | Planned |
| Infinite scroll | Planned | Planned | Planned |
| Sticky scroll | Planned | Planned | Planned |
| Scroll reveal animation | Planned | Planned | Planned |
| Parallax scroll | Planned | Planned | Planned |

---

## 14. Related documentation

| Document | Content |
|----------|---------|
| [crawl-flow.md](./crawl-flow.md) | Full URL crawl + all 15 interaction keys |
| [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) | Taxonomy design, engine gates, scaling model |
| [tracking-discovery/02-Interaction-Discovery-Engine.md](./tracking-discovery/02-Interaction-Discovery-Engine.md) | Discovery engine specification |
| [tracking-discovery/10-Implementation-Process.md](./tracking-discovery/10-Implementation-Process.md) | Phased implementation playbook |
| [filter_implementation.md](./filter_implementation.md) | Scope gating and filter key wiring |
