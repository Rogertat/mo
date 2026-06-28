# Interaction Engine — Architecture Reference

> **Crawl + per-interaction flow diagrams:** [crawl-flow.md](./crawl-flow.md)  
> **Performance & scalability roadmap:** [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md)  
> **Backend logic (categories 1–4):** [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md)  
> **Document status:** Authoritative reference for the **Diagnose interaction engine** — taxonomy, scope gating, sub-engines, probes, classification, and platform behavior.  
> **Parent document:** [diagnose-modular-architecture.md](./diagnose-modular-architecture.md) (full Diagnose workflow: Smart Scan → configure → audit stage → results).  
> **Audience:** Engineers extending interaction types across **multiple independent instances**.  
> **Design constraint:** Instance-agnostic — **explicit structured fields**, **database/API-backed configuration**. No site-specific regex for classification, no hard-coded taxonomy arrays in application logic, no silent fallback chains.  
> **Implementation note:** Sections marked **(target)** describe the designed state. [§14 Implementation status](#14-implementation-status-code-vs-document) records what is built in code today vs gaps. **Step-by-step build guide:** [Interaction-Engine-Taxonomy-Implementation.md](./Interaction-Engine-Taxonomy-Implementation.md). **Prescriptive tracking (greenfield):** [tracking-discovery/README.md](./tracking-discovery/README.md).

**Code review:** 2026-06-23

---

## Table of contents

| Section | Topic |
|---------|--------|
| 1 | [Overview](#1-overview) |
| 2 | [Design principles](#2-design-principles) |
| 3 | [Architecture map](#3-architecture-map) |
| 4 | [Taxonomy registry (Module A)](#4-taxonomy-registry-module-a) |
| 5 | [Scope & engine gating (Module B)](#5-scope--engine-gating-module-b) |
| 6 | [Classification resolver (Module C)](#6-classification-resolver-module-c) |
| 7 | [Platform shells (Module D)](#7-platform-shells-module-d) |
| 8 | [Sub-engines](#8-sub-engines) |
| 8.1 | [Infrastructure / page load](#81-infrastructure--page-load) |
| 8.2 | [Form tracking](#82-form-tracking) |
| 8.3 | [CTA tracking (heavy)](#83-cta-tracking-heavy) |
| 8.4 | [Scroll depth](#84-scroll-depth) |
| 8.5 | [Internal search](#85-internal-search) |
| 8.6 | [Interaction probes (light)](#86-interaction-probes-light) |
| 9 | [Scenario row contract](#9-scenario-row-contract) |
| 10 | [Platform capability matrix](#10-platform-capability-matrix) |
| 11 | [Configuration & admin APIs](#11-configuration--admin-apis) |
| 12 | [Extending to 50+ interaction types](#12-extending-to-50-interaction-types) |
| 13 | [Known gaps & roadmap](#13-known-gaps--roadmap) |
| 14 | [Implementation status (code vs document)](#14-implementation-status-code-vs-document) |
| — | **[Taxonomy implementation guide](./Interaction-Engine-Taxonomy-Implementation.md)** (how to build) |
| A | [Appendix: file map](#appendix-file-map) |
| B | [Appendix: API quick reference](#appendix-api-quick-reference) |

---

## 1. Overview

The **interaction engine** is the backend layer that:

1. Accepts a user-selected **`interaction_scope`** (list of subtype / filter keys) at audit start.
2. Maps subtype keys to **engine gates** via the DB taxonomy (`audit_interaction_filter_keys`).
3. Runs only the requested **sub-engines** (form, CTA, scroll, probes, etc.) inside platform shells (Launch, GTM, AEP).
4. Emits **scenario rows** with persisted `interaction_filter_key` (subtype key), `category`, and `element_metadata`.
5. Filters out-of-scope rows before persistence using structured keys — not title parsing *(partial today: click/scroll only via scenario id lists — see §14)*.

Taxonomy is organized as **Category → Subtype → Engine** for UI and reporting; execution always routes through a small set of shared audit engines.

The orchestrator (`ComprehensiveAuditService`) attaches `InteractionScopeRunner` to each per-URL engine run. The interaction engine does **not** own URL crawling or final health-score aggregation — see the parent Diagnose document.

---

## 2. Design principles

### Instance-agnostic rules

| Rule | Required behavior |
|------|-------------------|
| Taxonomy source | `audit_interaction_filter_keys` + mappings API — per instance |
| Taxonomy hierarchy | **Category → Subtype (interaction key) → Engine** — stored on `audit_interaction_filter_keys`; scope uses leaf `key` only |
| Organize UI by category | Do **not** organize interactions by audit engine in the wizard — engines are a property of each subtype row |
| Scope validation | Unknown/inactive keys → HTTP **422** at audit start |
| Classification input | `scenario_id` + structured `element_metadata` only |
| Classification output | `interaction_filter_key` persisted at emit time |
| Unresolved classification | `interaction_filter_key: null` → **Unclassified** bucket in UI |
| Out-of-scope rows | Hidden in scoped results; never re-labeled via heuristics |
| Probe selectors | Instance-overridable via `project_config` (target: DB selector registry) |
| Engine failure | Explicit `FAIL` / `WARN` / `failed_urls` — no synthetic PASS rows |
| Platform unsupported | Explicit `NOT_IMPLEMENTED` or API rejection — not silent skip |

### Prohibited patterns

| Prohibited | Replace with |
|------------|--------------|
| Regex on `evidence` / `details` / `title` to assign filter key | DB resolver + `element_metadata` |
| Frontend `deriveInteractionType()` for filtering | Read `interaction_filter_key` column |
| Hard-coded filter key lists in Python/TypeScript | DB + `GET /api/audit/interaction-filters` |
| Hard-coded taxonomy category trees in frontend | Group `filter_keys` by `taxonomy_category_*` from API |
| Organizing wizard by audit engine name | Group by taxonomy category; show `engine_gate` as metadata per subtype |
| Silent default to `cta` when resolver returns null | Leave `null`; show Unclassified |
| Routing all click-like types through full CTA engine | Lightweight probe per type where possible |
| Site-specific URL path heuristics | Structured collectors + DB mappings |

### `default_click_filter_key` note

The taxonomy stores `default_click_filter_key` (seed: `cta`) for admin/heal bridging. **`resolve_filter_key()` does not apply it** — unresolved rows return `null`. This is intentional: no silent bucketing.

---

## 3. Architecture map

```mermaid
flowchart TB
    subgraph config [Configuration layer]
        DB[(audit_interaction_filter_keys\naudit_interaction_filter_mappings)]
        API[GET /api/audit/interaction-filters]
        DB --> API
    end

    subgraph scope [Scope layer]
        Req[interaction_scope on POST /run]
        Val[validate_interaction_scope_keys]
        Runner[InteractionScopeRunner]
        Req --> Val --> Runner
        API --> Val
        Runner --> Gates[engine_gates_for_scope]
    end

    subgraph platform [Platform shells]
        Launch[AdvancedAnalyticsAuditEngine\naudit_type=launch]
        GTM[AdvancedAnalyticsAuditEngine\naudit_type=gtm]
        AEP[AepWebSdkAuditEngine\naudit_type=aep_websdk]
    end

    subgraph sub [Sub-engines]
        Infra[Infrastructure / page_load]
        Form[form_tracking_engine]
        CTA[cta_tracking_engine]
        Scroll[Scroll depth]
        Search[Internal search]
        Probes[interaction_probes/]
    end

    Gates --> Launch
    Gates --> GTM
    Gates --> AEP
    Launch --> sub
    GTM --> sub
    AEP --> sub

    sub --> Resolver[apply_interaction_filter_key]
    Resolver --> Rows[(analytics_presence_scenarios)]
```

### Execution phases (per URL, per platform)

| Phase | Sub-engines | Typical cost |
|-------|-------------|--------------|
| 0 Setup | Browser, consent cookies, beacon listeners | Light |
| 1 Passive | Infrastructure / page_load | Light |
| 2 Heavy interaction | CTA sweep (if scoped) | Heavy (up to 300s) |
| 3 Medium | Form, scroll | Medium |
| 4 Light | Interaction probes | Light |
| 5 Page mutation | 404 test (base URL, infrastructure scope) | Medium |

Launch/GTM and AEP order sub-engines slightly differently — see [§7 Platform shells](#7-platform-shells-module-d).

---

## 4. Taxonomy registry (Module A)

### Purpose

Single source of truth for interaction **filter keys**, **taxonomy grouping** (wizard + admin UI), UI labels, engine gate assignment, and resolver mappings — per deployment instance.

### Taxonomy design principle

For scalability, **do not organize interactions directly by individual audit engines** in the UI or mental model. Instead, use a **taxonomy hierarchy**:

```text
Category (Type)
    ↓
Interaction / Subtype  (interaction key — scope + classification id)
    ↓
Audit Engine(s)      (engine_gate — execution routing)
    ↓
Audit Rules          (resolver mappings + sub-engine collectors)
```

Many subtypes share one engine (e.g. eight Click subtypes may route to `cta_tracking`). One engine serves many subtypes — the category tree is for **UI, reporting, and admin**; engines are for **execution**.

### Three-level model

| Level | DB / API field | Example | Used for |
|-------|----------------|---------|----------|
| **1. Category (Type)** | `taxonomy_category_key` + `taxonomy_category_label` | Click Interactions | Wizard grouping, results sections, reporting |
| **2. Subtype (Interaction)** | `key` + `label` | `text_link` / Text Link Click | `interaction_scope`, `interaction_filter_key`, heal bridging |
| **3. Audit Engine** | `engine_gate` | `cta_tracking` | Scope runner, sub-engine dispatch |

**Rules:**

- `interaction_scope` always lists **subtype keys** (`cta`, `text_link`, …) — never category keys (`click`).
- `resolve_filter_key()` always returns a **subtype key** (or `null`).
- `engine_gate` is assigned per **subtype row** — categories do not have gates.
- Multiple subtypes may share the same `engine_gate`; the runner deduplicates engines per URL run.
- No hard-coded taxonomy trees in Python or TypeScript — load from `GET /api/audit/interaction-filters`.

### Two tables, two jobs

| Table | Role | Maps |
|-------|------|------|
| **`audit_interaction_filter_keys`** | Taxonomy + engine assignment | Category + Subtype + Engine (one row per interaction key) |
| **`audit_interaction_filter_mappings`** | Classification resolver | Engine facts → subtype key (`scenario_id`, `link_kind`, `placement_id`, …) |

The keys table **is** the canonical mapping table for Category → Subtype → Engine. The mappings table answers a different question: *given what the engine detected, which subtype key applies?*

```text
Detection: link_kind=tel
    ↓  audit_interaction_filter_mappings
interaction_filter_key: click_phone
    ↓  audit_interaction_filter_keys lookup
Category: Click Interactions | Subtype: Click to Phone | Engine: cta_tracking
```

### Functionality flow

```mermaid
sequenceDiagram
    participant Admin
    participant API as /api/audit/interaction-filters
    participant DB
    participant Cache as audit_interaction_filter_service
    participant Engine

    Admin->>API: CRUD keys / mappings
    API->>DB: Persist
    Note over DB: Startup bootstrap seeds defaults if empty
    Engine->>Cache: get_audit_interaction_filters()
    Cache->>DB: Load + cache
    Cache-->>Engine: AuditInteractionFilters
```

### Operations

| Operation | Endpoint / function |
|-----------|---------------------|
| Read full config | `GET /api/audit/interaction-filters` |
| Replace config | `PUT /api/audit/interaction-filters` |
| CRUD keys | `/api/audit/interaction-filters/keys[...]` |
| CRUD mappings | `/api/audit/interaction-filters/mappings[...]` |
| Startup seed | `bootstrap_audit_interaction_filters()` in `main.py` |

### Configuration schema

**Table: `audit_interaction_filter_keys`**

#### Current schema (as implemented in code)

`models.AuditInteractionFilterKeyDB` today:

| Column | Purpose | Status |
|--------|---------|--------|
| `id` | Primary key | Implemented |
| `key` | Stable subtype id (`page_load`, `cta`, …) | Implemented |
| `label` | Subtype display name | Implemented |
| `description` | Optional help text | Implemented |
| `engine_gate` | Backend gate id (Module B) | Implemented |
| `is_active` | Included in validation/UI when true | Implemented |
| `sort_order` | Display order (flat list today) | Implemented |
| `created_at` / `updated_at` | Timestamps | Implemented |

#### Target schema additions **(not yet in model or migrations)**

| Column | Purpose | Status |
|--------|---------|--------|
| `taxonomy_category_key` | Stable category id (`click`, `engagement`, …) | **Not implemented** |
| `taxonomy_category_label` | Category heading (`Click Interactions`, …) | **Not implemented** |
| `taxonomy_category_sort_order` | Order of category sections in grouped UI | **Not implemented** |
| `execution_profile` | `light` \| `medium` \| `heavy` — replaces `FULL_CTA_TRACKING_KEYS` frozensets | **Not implemented** |

> **Schema note:** The taxonomy hierarchy in §4 is the **target design**. `taxonomy_category_*` and `execution_profile` must be added via model migration before seed/API/frontend wiring. No separate mapping table is required for Category → Subtype → Engine — those fields live on each key row.

**Table: `audit_interaction_filter_mappings`** (classification resolver — unchanged by taxonomy wiring)

| Column | Purpose |
|--------|---------|
| `id` | Primary key |
| `mapping_kind` | Resolver kind (`scenario_filter_key`, `link_kind_filter_key`, `placement_filter_key`, `interaction_kind_filter_key`, `logo_home_rule`, `filter_key_to_issue_type`, …) |
| `source_key` | Engine fact (`button_click_tracking`, `tel`, `hero_banner`, `popup`, …) |
| `target_key` | Subtype key (`cta`, `click_phone`, `hero_banner`, …) |
| `canonical_trigger` | Optional trigger token (e.g. `logo_home` nav rule) |
| `is_active` | Active mapping |
| `sort_order` | Priority hint |
| `updated_at` | Last update |

**Unique constraint:** `(mapping_kind, source_key, target_key, canonical_trigger)`

### Full taxonomy hierarchy

Target tree: **Category → Subtype → Engine**. Subtypes marked *(planned)* are future rows with `is_active: false` until engines support them.

```text
Interactions
│
├── 1. Click Interactions                    (taxonomy_category_key: click)
│   ├── CTA Click                            → key: cta              → cta_tracking
│   ├── Text Link Click                      → key: text_link        → cta_tracking
│   ├── Logo / Home Click                    → key: logo_home        → cta_tracking
│   ├── Click to Phone                       → key: click_phone      → cta_tracking *
│   ├── Click to WhatsApp                    → key: click_whatsapp   → cta_tracking *
│   ├── Click to Top                         → key: click_to_top     → click_to_top_probe
│   ├── Hero Banner Click                    → key: hero_banner      → cta_tracking
│   ├── Card Click                           → key: card_click       (planned)
│   └── Image Click                          → key: image_click      (planned)
│
├── 2. Form Interactions                     (taxonomy_category_key: form)
│   ├── Form Start                           → element_metadata.phase (planned split)
│   ├── Form Field Interaction               → element_metadata.phase (planned split)
│   ├── Form Submit                          → element_metadata.phase (planned split)
│   ├── Form Error                           → element_metadata.phase (planned split)
│   └── Form Interaction                     → key: form             → form_tracking
│
├── 3. Search Interactions                   (taxonomy_category_key: search)
│   ├── Site Search                          → key: search           → internal_search
│   ├── Search Result Click                  (planned)
│   ├── Search Filter                        (planned)
│   └── Search Refinement                    (planned)
│
├── 4. Navigation Interactions               (taxonomy_category_key: navigation)
│   ├── Dropdown Menu                        → key: dropdown         → dropdown_probe
│   ├── Breadcrumb Click                     (planned)
│   ├── Menu Navigation                      (planned)
│   └── Mega Menu                            (planned)
│
├── 5. Page Lifecycle Interactions           (taxonomy_category_key: page_lifecycle)
│   ├── Page Load                            → key: page_load        → infrastructure_audit
│   ├── Page View                            (planned)
│   ├── Virtual Page View                    (planned)
│   └── Route Change                         (planned)
│
├── 6. Engagement Interactions               (taxonomy_category_key: engagement)
│   ├── Scroll Depth                         → key: scroll           → scroll_depth
│   ├── Hover                                → key: hover            → hover_probe
│   ├── Hover Highlight                      → key: hover_highlight  (planned)
│   ├── Hover Animation                      → key: hover_animation  (planned)
│   ├── Hover Tooltip                        → key: hover_tooltip    (planned)
│   ├── Hover Dropdown                       → key: hover_dropdown   (planned)
│   ├── Hover Zoom                           → key: hover_zoom       (planned)
│   ├── Time on Page                         (planned)
│   └── Session Activity                     (planned)
│
├── 7. Overlay & Modal Interactions          (taxonomy_category_key: overlay_modal)
│   ├── Pop-up Open                          → key: popup            → cta_tracking
│   ├── Pop-up Close                         (planned)
│   ├── Modal Open                           (planned)
│   └── Modal Close                          (planned)
│
└── 8. Location Interactions                 (taxonomy_category_key: location)
    ├── Location Click                       → key: location         → location_probe
    ├── Store Locator                        (planned)
    └── Map Interaction                      (planned)
```

\* `click_phone` and `click_whatsapp` have `engine_gate: cta_tracking` in the registry but execute via **light probes** when scoped without other full-CTA keys — see [§5 Scope → execution](#scope--execution-additional-code-paths).

### Canonical mapping table (15 seed keys)

Each row in `audit_interaction_filter_keys` is one line in this table:

| Interaction Key | Category | Subtype | Engine |
|-----------------|----------|---------|--------|
| `page_load` | Page Lifecycle | Page Load | `infrastructure_audit` |
| `popup` | Overlay & Modal | Pop-up Open | `cta_tracking` |
| `search` | Search | Site Search | `internal_search` |
| `click_phone` | Click | Click to Phone | `cta_tracking` |
| `click_whatsapp` | Click | Click to WhatsApp | `cta_tracking` |
| `dropdown` | Navigation | Dropdown Menu | `dropdown_probe` |
| `logo_home` | Click | Logo / Home Click | `cta_tracking` |
| `form` | Form | Form Interaction | `form_tracking` |
| `text_link` | Click | Text Link Click | `cta_tracking` |
| `hero_banner` | Click | Hero Banner Click | `cta_tracking` |
| `hover` | Engagement | Hover | `hover_probe` |
| `scroll` | Engagement | Scroll Depth | `scroll_depth` |
| `cta` | Click | CTA Click | `cta_tracking` |
| `location` | Location | Location Click | `location_probe` |
| `click_to_top` | Click | Click to Top | `click_to_top_probe` |

**Category key reference:**

| `taxonomy_category_key` | `taxonomy_category_label` | `taxonomy_category_sort_order` |
|-------------------------|---------------------------|--------------------------------|
| `click` | Click Interactions | 1 |
| `form` | Form Interactions | 2 |
| `search` | Search Interactions | 3 |
| `navigation` | Navigation Interactions | 4 |
| `page_lifecycle` | Page Lifecycle Interactions | 5 |
| `engagement` | Engagement Interactions | 6 |
| `overlay_modal` | Overlay & Modal Interactions | 7 |
| `location` | Location Interactions | 8 |

### Why this scales to 50–100+ interactions

If you add many interactions later, you **do not** create 50 separate top-level wizard items. You add new **subtypes under existing categories**:

```text
Click Interactions
├── CTA Click
├── Text Link Click
├── Product Click          (new key row)
├── Card Click
├── Download Click
├── Video Play Click
├── Social Share Click
├── Banner Click
└── ...
```

Each new subtype is one row: set category fields, `engine_gate`, resolver mappings, and collector — no taxonomy redesign.

**Planned subtype states:**

| State | `is_active` | `engine_gate` | Wizard | Scope |
|-------|-------------|---------------|--------|-------|
| Live (15 today) | `true` | set | selectable | runs audit |
| Planned | `false` | `null` or set | hidden / greyed | not selectable |
| New + ready | `true` | set | selectable | add mappings + collector |

Form phases (start, submit, error) may stay as `element_metadata.phase` on the single `form` key until split into `form_start`, `form_submit`, etc.

### Execution flow

```mermaid
flowchart TD
    UI[User selects subtypes in grouped wizard]
    Scope[interaction_scope = leaf keys]
    Lookup[Lookup engine_gate per key from DB]
    Dedup[Deduplicate engines per URL run]
    Run[Run sub-engines: cta_tracking, form_tracking, probes, …]
    Emit[Emit scenario rows]
    Resolve[Resolver mappings → interaction_filter_key]
    Display[Results grouped by Category → Subtype]

    UI --> Scope --> Lookup --> Dedup --> Run --> Emit --> Resolve --> Display
```

```text
Category          → never executed; UI / reporting only
Interaction Type  → interaction_scope + interaction_filter_key
Audit Engine      → engine_gate → sub-engine module
Audit Rules       → audit_interaction_filter_mappings + collectors
```

**Seed keys (15 defaults)** — `audit_interaction_filter_defaults.py`:

| key | label (subtype) | engine_gate | taxonomy_category_key | taxonomy_category_label | taxonomy_category_sort_order |
|-----|-----------------|-------------|----------------------|-------------------------|------------------------------|
| `cta` | CTA Click | `cta_tracking` | `click` | Click Interactions | 1 |
| `text_link` | Text Link Click | `cta_tracking` | `click` | Click Interactions | 1 |
| `logo_home` | Logo / Home Click | `cta_tracking` | `click` | Click Interactions | 1 |
| `click_phone` | Click to Phone | `cta_tracking` | `click` | Click Interactions | 1 |
| `click_whatsapp` | Click to WhatsApp | `cta_tracking` | `click` | Click Interactions | 1 |
| `click_to_top` | Click to Top | `click_to_top_probe` | `click` | Click Interactions | 1 |
| `hero_banner` | Hero Banner Click | `cta_tracking` | `click` | Click Interactions | 1 |
| `form` | Form Interaction | `form_tracking` | `form` | Form Interactions | 2 |
| `search` | Site Search | `internal_search` | `search` | Search Interactions | 3 |
| `dropdown` | Dropdown Menu | `dropdown_probe` | `navigation` | Navigation Interactions | 4 |
| `page_load` | Page Load | `infrastructure_audit` | `page_lifecycle` | Page Lifecycle Interactions | 5 |
| `scroll` | Scroll Depth | `scroll_depth` | `engagement` | Engagement Interactions | 6 |
| `hover` | Hover | `hover_probe` | `engagement` | Engagement Interactions | 6 |
| `popup` | Pop-up Open | `cta_tracking` | `overlay_modal` | Overlay & Modal Interactions | 7 |
| `location` | Location Click | `location_probe` | `location` | Location Interactions | 8 |

Within each category, `sort_order` on the key row controls subtype order (e.g. `cta` before `text_link` before `logo_home`).

### Seed data vs canonical mapping (current code gap)

`audit_interaction_filter_defaults.py` seeds 15 keys with `key`, `label`, `engine_gate`, `sort_order` only — **no taxonomy categories** and **legacy labels**:

| key | Code seed label (today) | Target subtype label | Target category |
|-----|-------------------------|----------------------|-----------------|
| `cta` | CTA's | CTA Click | Click |
| `popup` | Pop-up interaction | Pop-up Open | Overlay & Modal |
| `search` | Search interaction | Site Search | Search |
| `page_load` | Page Load / Page view | Page Load | Page Lifecycle |
| `hover` | Hover | Hover | Engagement |
| `scroll` | Scroll | Scroll Depth | Engagement |
| *(others)* | Legacy labels | Per canonical table §4 | Per canonical table §4 |

### Taxonomy implementation checklist

> **How-to:** See [Interaction-Engine-Taxonomy-Implementation.md](./Interaction-Engine-Taxonomy-Implementation.md) for phased steps, code snippets, and verification.

| Step | Layer | Action | Status |
|------|-------|--------|--------|
| 0 | Model | Add `taxonomy_category_*` + `execution_profile` columns to `AuditInteractionFilterKeyDB`; migration script | **Not started** |
| 1 | Seed | Add taxonomy fields + subtype labels to all 15 rows in `DEFAULT_FILTER_KEYS` | **Not started** |
| 2 | Repository | Read/write taxonomy columns on create, update, seed, backfill | **Not started** |
| 3 | In-memory model | Extend `AuditInteractionFilterKey` + `to_api_dict` / `from_api_dict` / `from_rows` | **Not started** |
| 4 | API | Include taxonomy fields in `GET`/`PUT`/`POST`/`PATCH` key payloads; optional grouped `taxonomy[]` view | **Not started** |
| 5 | Backfill | Migration or bootstrap patch for existing DB rows | **Not started** |
| 6 | Frontend types | Extend `AuditInteractionFilterKeySpec` in `audit-interaction-filter-config.ts` | **Not started** |
| 7 | Frontend UI | Group `interaction-scope-picker.tsx` by category → subtype | **Not started** (flat chips today) |
| 8 | Scope runner | Replace `FULL_CTA_TRACKING_KEYS` / `INTERACTION_PROBE_KEYS` with DB `execution_profile` | **Not started** |
| 9 | Docs/tests | Update API examples and interaction-filter tests | Partial (this doc) |

**Unchanged for taxonomy wiring:** `audit_interaction_filter_mappings` resolver rows for the 15 keys; classification priority; sub-engine modules.

### Backend handling

| Component | Path |
|-----------|------|
| Defaults (seed only) | `services/audit_interaction_filter_defaults.py` |
| In-memory model | `services/audit_interaction_filter_mappings.py` |
| Cached service | `services/audit_interaction_filter_service.py` |
| Repository | `repositories/audit_interaction_filter_repository.py` |
| Routes | `routers/audit_interaction_filter_routes.py` |
| Model | `models.AuditInteractionFilterKeyDB`, `AuditInteractionFilterMappingDB` |

### Real-time usage example

**Current API response** (no taxonomy fields today):

```json
{
  "filter_keys": [
    {
      "key": "cta",
      "label": "CTA's",
      "engine_gate": "cta_tracking",
      "is_active": true,
      "sort_order": 12
    }
  ],
  "scenario_filter_key": { "button_click_tracking": "cta" },
  "link_kind_filter_key": { "tel": "click_phone", "text_link": "text_link" }
}
```

**Target API response** (after taxonomy wiring):

```http
GET /api/audit/interaction-filters
Authorization: Bearer <token>
```

```json
{
  "filter_keys": [
    {
      "key": "cta",
      "label": "CTA Click",
      "engine_gate": "cta_tracking",
      "taxonomy_category_key": "click",
      "taxonomy_category_label": "Click Interactions",
      "taxonomy_category_sort_order": 1,
      "is_active": true,
      "sort_order": 0
    },
    {
      "key": "popup",
      "label": "Pop-up Open",
      "engine_gate": "cta_tracking",
      "taxonomy_category_key": "overlay_modal",
      "taxonomy_category_label": "Overlay & Modal Interactions",
      "taxonomy_category_sort_order": 7,
      "is_active": true,
      "sort_order": 0
    },
    {
      "key": "form",
      "label": "Form Interaction",
      "engine_gate": "form_tracking",
      "taxonomy_category_key": "form",
      "taxonomy_category_label": "Form Interactions",
      "taxonomy_category_sort_order": 2,
      "is_active": true,
      "sort_order": 0
    }
  ],
  "scenario_filter_key": { "button_click_tracking": "cta" },
  "link_kind_filter_key": { "tel": "click_phone", "text_link": "text_link" },
  "placement_filter_key": { "hero_banner": "hero_banner" },
  "interaction_kind_filter_key": { "popup": "popup", "dropdown": "dropdown" }
}
```

**Optional grouped API shape** (derivable from `filter_keys` on frontend or server):

```json
{
  "taxonomy": [
    {
      "category_key": "click",
      "category_label": "Click Interactions",
      "sort_order": 1,
      "interactions": [
        { "key": "cta", "label": "CTA Click", "engine_gate": "cta_tracking", "is_active": true },
        { "key": "text_link", "label": "Text Link Click", "engine_gate": "cta_tracking", "is_active": true }
      ]
    }
  ]
}
```

**Grouped wizard scope** (UI uses category → subtype; API request uses subtype keys only):

```http
POST /api/analytics-presence-audit/run
Content-Type: application/json

{
  "project_id": 42,
  "interaction_scope": ["cta", "text_link", "hover"],
  "audit_type": "launch"
}
```

Frontend: `frontend/lib/audit-interaction-filter-config.ts` — loads keys from API before wizard (**implemented**). Grouped picker by `taxonomy_category_key` in `interaction-scope-picker.tsx` is **target** — today the picker renders a **flat** chip list.

**Grouped wizard UI (target):**

```text
☑ Click Interactions
    ☑ CTA Click
    ☑ Text Link Click
    ☐ Card Click (planned)

☑ Engagement Interactions
    ☑ Scroll Depth
    ☑ Hover

☑ Overlay & Modal Interactions
    ☑ Pop-up Open
```

Stored scope: `["cta", "text_link", "scroll", "hover", "popup"]` — subtype keys only.

---

## 5. Scope & engine gating (Module B)

### Purpose

Map `interaction_scope` → engine gates so only requested sub-engines execute.

### Functionality flow

```mermaid
flowchart TD
    POST[POST /run with interaction_scope] --> Val[validate_interaction_scope_keys]
    Val -->|unknown key| E422[HTTP 422]
    Val --> Runner[InteractionScopeRunner]
    Runner --> DBgate[engine_gates_for_scope from DB engine_gate]
    DBgate --> Helpers[gate helpers per sub-engine]
    Helpers -->|in scope| Run[Execute]
    Helpers -->|out of scope| Skip[record_skip + log]
```

### Engine gates

Engines are the **third level** of the taxonomy — many subtypes map to one gate. Registry source: `engine_gate` column on each key row.

| Gate id | Subtype keys (seed) | Sub-engine |
|---------|---------------------|------------|
| `infrastructure_audit` | `page_load` | Tag presence, RSID, pageName, 404 |
| `form_tracking` | `form` | `form_tracking_engine.py` |
| `scroll_depth` | `scroll` | Scroll milestone analysis |
| `internal_search` | `search` | AEP search attempt only (today) |
| `cta_tracking` | `cta`, `text_link`, `hero_banner`, `popup`, `logo_home`, `click_phone`, `click_whatsapp` | `cta_tracking_engine.py` and/or light probes |
| `hover_probe` | `hover` | **Not implemented** — see §13 |
| `dropdown_probe` | `dropdown` | `interaction_probes/dropdown_probe.py` |
| `location_probe` | `location` | `interaction_probes/location_probe.py` |
| `click_to_top_probe` | `click_to_top` | `interaction_probes/click_to_top_probe.py` |

### Scope → execution (additional code paths)

`audit_interaction_scope.py` contains **hard-coded frozensets** (technical debt — target: DB columns):

| Constant | Keys | Controls |
|----------|------|----------|
| `FULL_CTA_TRACKING_KEYS` | `cta`, `text_link`, `hero_banner`, `popup`, `logo_home`, `hover` | `full_cta_tracking_enabled()` |
| `INTERACTION_PROBE_KEYS` | `click_phone`, `click_whatsapp`, `dropdown`, `location`, `click_to_top` | `interaction_probes_enabled()` |

**Code gaps in this module:**

| Issue | Current behavior | Target |
|-------|------------------|--------|
| `hover` in `FULL_CTA_TRACKING_KEYS` | Scoped `hover` runs **full CTA engine**, not `hover_probe` | Dedicated `hover_probe.py` or remove `hover` from frozenset |
| `filter_out_of_scope_interaction_scenarios` | Filters click/scroll only via `CLICK_TRACKING_SCENARIO_IDS` / `SCROLL_TRACKING_SCENARIO_IDS` | Filter all subtypes by persisted `interaction_filter_key` |
| `engine_gates_for_scope` | **Implemented** — reads `engine_gate` from DB per scoped key | Keep |

Phone/WhatsApp keys have DB `engine_gate=cta_tracking` but execute via **light probes** when only those keys are scoped (full CTA sweep skipped).

### Operations

| `interaction_scope` | Behavior |
|---------------------|----------|
| `null` / omitted | All gates run (unrestricted audit) |
| `[]` | Rejected at API — at least one key required on dashboard flow |
| `["page_load", "form"]` | Infrastructure + form only |
| `["click_phone"]` | Probes only — no full CTA engine |

### Configuration

- Persisted on audit: `analytics_presence_audits.interaction_scope`
- After run: `technical_details.ran_engines`, `technical_details.skipped_engines` from `InteractionScopeRunner.to_metadata()`

### Backend handling

| Component | Path |
|-----------|------|
| Scope runner | `services/audit_interaction_scope.py` |
| Validation | `routers/base_routes.py` — `run_analytics_presence_audit` |
| Attachment to engines | `comprehensive_audit_service._process_url_batch` |

### Real-time usage example

```http
POST /api/analytics-presence-audit/run
Content-Type: application/json

{
  "project_id": 42,
  "url": "https://www.example.com",
  "audit_type": "launch",
  "audit_depth": "single",
  "interaction_scope": ["click_phone", "click_whatsapp"],
  "show_infrastructure_issues": false
}
```

`full_cta_tracking_enabled()` → **false**. `interaction_probes_enabled()` → **true**. Only tel/WhatsApp probes run.

**Invalid key:**

```json
HTTP/1.1 422
{ "detail": "Unknown or inactive interaction_scope keys: video_play" }
```

---

## 6. Classification resolver (Module C)

### Purpose

Assign `interaction_filter_key` to each scenario row at **emit time** using structured facts — never at UI render time.

> **Code gap (P0):** Backend resolver is implemented. Frontend `enrichAuditRow()` in `audit-interaction-utils.ts` still calls `deriveInteractionType()` (regex on `scenario_id` / `category` / `title`) when `interaction_filter_key` is null — see §14.

### Resolver priority

`AuditInteractionFilters.resolve_filter_key(scenario_id, element_metadata)`:

| Priority | Input | Mapping kind |
|----------|-------|--------------|
| 1 | `element_metadata.link_kind` | `link_kind_filter_key` |
| 2 | `element_metadata.interaction_kind` | `interaction_kind_filter_key` |
| 3 | `placement_id` + `nav_role` match logo rule | `logo_home_rule` |
| 4 | `element_metadata.placement_id` | `placement_filter_key` |
| 5 | Exact `scenario_id` | `scenario_filter_key` |
| 6 | `scenario_id` prefix (longest first) | `scenario_filter_key_prefix` |
| 7 | No match | **`null`** (unclassified) |

### Structured `element_metadata` fields

| Field | Example values | Typical source |
|-------|----------------|----------------|
| `link_kind` | `tel`, `whatsapp`, `text_link`, `internal_campaign` | CTA / probe collectors |
| `placement_id` | `hero_banner`, `header_nav`, `carousel` | `cta_placement.py` |
| `interaction_kind` | `popup`, `dropdown`, `location`, `click_to_top` | Probe collectors |
| `nav_role` | `logo_home` | Nav CTA collector |
| `form_index`, `phase` | `0`, `start` / `submit` | Form engine |

### Backend handling

| Component | Path |
|-----------|------|
| Resolver | `audit_interaction_filter_mappings.py` — `resolve_filter_key` |
| Apply to scenarios | `audit_interaction_taxonomy.py` — `apply_interaction_filter_keys` |
| Out-of-scope filter | `audit_interaction_scope.py` — `filter_out_of_scope_interaction_scenarios` |

### Real-time usage example

**CTA row with placement metadata:**

```json
{
  "scenario_id": "cta_interaction_3",
  "status": "WARN",
  "element_metadata": {
    "link_kind": "text_link",
    "placement_id": "hero_banner",
    "cta_label": "Open an account"
  },
  "interaction_filter_key": "hero_banner"
}
```

Resolver path: `placement_id=hero_banner` → `placement_filter_key` mapping.

---

## 7. Platform shells (Module D)

Platform shells own browser lifecycle, beacon listeners, and sub-engine orchestration. They do **not** own taxonomy or scope validation.

### Dispatch (orchestrator)

```python
# comprehensive_audit_service._process_url_batch
if audit_type == "aep_websdk":
    engine = AepWebSdkAuditEngine(...)
else:
    engine = AdvancedAnalyticsAuditEngine(..., audit_type=audit_type)  # launch | gtm
engine.interaction_scope_runner = scope_runner
```

### Adobe Launch (`audit_type=launch`)

**File:** `advanced_analytics_audit_engine.py`

**Sub-engine order (when in scope):**

1. Browser + consent
2. `_detect_adobe_analytics` (infrastructure)
3. CTA (`_run_cta_tracking_analysis`)
4. Form (`_run_form_tracking_analysis`)
5. Scroll (`_run_scroll_depth_analysis`)
6. Interaction probes (`_run_interaction_probes`)
7. 404 (`_run_404_tracking_analysis`, base URL)
8. Reconcile + score

**Signals:** `/b/ss/` beacons, Launch scripts, AppMeasurement / `s` object.

### GTM (`audit_type=gtm`)

**File:** same class, `audit_type="gtm"` branch in `run_comprehensive_audit`

**Sub-engine order:**

1. GA4 collect listener (`_collect_ga4_hits_only`)
2. GTM tag presence + library validation (infrastructure)
3. GTM form checks (`_run_gtm_form_checks`)
4. GTM CTA checks (`_run_gtm_cta_checks`)
5. Scroll depth
6. GTM error detection + GA4 core scenarios
7. Interaction probes
8. 404 (base URL)

**Signals:** GA4 `collect`, GTM script, dataLayer.

### AEP Web SDK (`audit_type=aep_websdk`)

**File:** `aep_websdk_audit_engine.py`

**Sub-engine order:**

1. `_detect_aep_websdk` (includes internal search attempt when scoped)
2. CTA, form, scroll (gated)
3. 404 (base URL, infrastructure)
4. `_generate_aep_scenario_results` + scope filters

**Signals:** `window.alloy`, Edge `/interact` / `/ee`, XDM.

**Not wired today:** `interaction_probes` package — see [§10](#10-platform-capability-matrix).

---

## 8. Sub-engines

### 8.1 Infrastructure / page load

| Item | Detail |
|------|--------|
| Scope key | `page_load` |
| Gate | `infrastructure_audit` |
| Gate helper | `infrastructure_enabled()` |
| Platforms | Launch, GTM, AEP |

**Functionality flow:**

```mermaid
flowchart LR
    Load[Load page] --> Listen[Network + DOM collectors]
    Listen --> Scenarios[Infrastructure scenario rows]
    Scenarios --> Map[scenario_filter_key → page_load]
```

**Scenario ids (examples):** `adobe_launch`, `rsid_detection`, `pagename_detection`, `gtm_tag_presence`, `aep_page_view`, `page404_error_tagging`

**Backend:** `advanced_analytics_audit_engine._detect_adobe_analytics`, `_generate_scenario_results`; `aep_websdk_audit_engine._detect_aep_websdk`; `page404_tracking_engine.py`

**Real-time example:**

```json
{
  "scenario_id": "rsid_detection",
  "status": "PASS",
  "interaction_filter_key": "page_load",
  "category": "Tag Presence Audit",
  "source_url": "https://www.example.com/"
}
```

**Instance-agnostic:** Status from structured beacon counts and detection flags — not page title or URL path rules.

---

### 8.2 Form tracking

| Item | Detail |
|------|--------|
| Scope key | `form` |
| Gate | `form_tracking` |
| Gate helper | `form_tracking_enabled()` |
| Platforms | Launch, GTM, AEP |

**Functionality flow:**

```mermaid
flowchart TD
    Gate{form in scope?} -->|yes| Find[Discover forms]
    Find --> Fill[Fill fields + submit]
    Fill --> Beacons[Capture form beacons / data layer / XDM]
    Beacons --> Rows[form_tracking_* scenarios]
    Rows --> Prefix[scenario_filter_key_prefix form_tracking_ → form]
```

**Backend:** `form_tracking_engine.py`; GTM path uses `_run_gtm_form_checks` in advanced engine.

**Real-time example:**

```json
{
  "scenario_id": "form_tracking_0_start",
  "status": "PASS",
  "interaction_filter_key": "form",
  "element_metadata": { "form_index": 0, "phase": "start" }
}
```

---

### 8.3 CTA tracking (heavy)

| Item | Detail |
|------|--------|
| Scope keys | `cta`, `text_link`, `hero_banner`, `popup`, `logo_home`, `hover` |
| Gate | `cta_tracking` (via `full_cta_tracking_enabled`) |
| Platforms | Launch, GTM, AEP |
| Timeout | `CTA_ANALYSIS_TIMEOUT_SECONDS = 300` per URL |
| Workers | `NUM_WORKERS=2`, `MAX_ITERATIONS=4` in `cta_tracking_engine.py` |

**Functionality flow:**

```mermaid
flowchart TD
    Gate{FULL_CTA_TRACKING_KEYS ∩ scope?} -->|yes| Discover[Discover clickables]
    Discover --> Meta[Set element_metadata]
    Meta --> Click[Playwright click]
    Click --> Validate[Match beacons / GA4 / XDM]
    Validate --> Resolve[resolve_filter_key]
```

**Backend:** `cta_tracking_engine.py`, `cta_placement.py`

**Classification:** Prefer `element_metadata` (link_kind, placement_id, interaction_kind) over scenario_id alone.

**Real-time example:**

```json
{
  "scenario_id": "button_click_tracking",
  "status": "FAIL",
  "interaction_filter_key": "cta",
  "element_metadata": { "cta_label": "Apply now", "placement_id": "hero_banner" },
  "evidence": ["No /b/ss/ link beacon within 3000ms"]
}
```

**Performance note:** Selecting `hover` today triggers this heavy engine — dedicated `hover_probe` is required for scale (§13).

---

### 8.4 Scroll depth

| Item | Detail |
|------|--------|
| Scope key | `scroll` |
| Gate | `scroll_depth` |
| Gate helper | `scroll_depth_enabled()` |
| Platforms | Launch, GTM, AEP |

**Functionality flow:** Scroll page to milestones → capture scroll events in beacons / GA4 / XDM → emit `scroll_depth_tracking` or `aep_scroll_depth_tracking`.

**Out-of-scope filter:** `should_emit_scroll_tracking_scenario`, `is_scroll_tracking_scenario_id` — target: filter by `interaction_filter_key` only.

**Real-time example:**

```json
{
  "scenario_id": "scroll_depth_tracking",
  "status": "PASS",
  "interaction_filter_key": "scroll",
  "evidence": ["Scroll milestones met: 25%, 50%, 75%, 100%"]
}
```

---

### 8.5 Internal search

| Item | Detail |
|------|--------|
| Scope key | `search` |
| Gate | `internal_search` |
| Gate helper | `internal_search_enabled()` |

| Platform | Implemented |
|----------|-------------|
| AEP Web SDK | Yes — `_try_internal_search` during detection |
| Adobe Launch | No runner (gate may log skip) |
| GTM | No runner |

**AEP flow:**

```mermaid
flowchart TD
    Gate{search in scope?} -->|yes| Find[Locate search input]
    Find --> Submit[Submit query]
    Submit --> Classify[Classify /ee as internal_search in XDM]
    Classify --> Row[aep_internal_search_classified]
```

**Real-time example (AEP):**

```http
POST /api/analytics-presence-audit/run
{ "audit_type": "aep_websdk", "interaction_scope": ["page_load", "search"], ... }
```

```json
{
  "scenario_id": "aep_internal_search_classified",
  "status": "PASS",
  "interaction_filter_key": "search",
  "evidence": ["Internal search events: 1"]
}
```

---

### 8.6 Interaction probes (light)

| Item | Detail |
|------|--------|
| Package | `backend/services/interaction_probes/` |
| Entry | `run_interaction_probes(page, scope_runner, ...)` |
| Gate helper | `interaction_probes_enabled()` |
| Platforms | **Launch, GTM only** |

**Package layout:**

```
interaction_probes/
├── runner.py
├── probe_config.py          # Selector registries (instance-overridable)
├── probe_common.py
├── beacon_capture.py
├── link_utils.py
├── phone_whatsapp_probe.py  # click_phone, click_whatsapp
├── dropdown_probe.py
├── location_probe.py
└── click_to_top_probe.py
```

**Per-probe scope:**

| Scope key | Module | DB gate |
|-----------|--------|---------|
| `click_phone` | `phone_whatsapp_probe.py` | `cta_tracking` (DB) / probe runner |
| `click_whatsapp` | `phone_whatsapp_probe.py` | same |
| `dropdown` | `dropdown_probe.py` | `dropdown_probe` |
| `location` | `location_probe.py` | `location_probe` |
| `click_to_top` | `click_to_top_probe.py` | `click_to_top_probe` |

**Configuration (`probe_config.py`):**

| Key | Purpose |
|-----|---------|
| `location_controls` | `{selector, label}` list for branch finders |
| `back_to_top_controls` | Scroll-to-top control selectors |
| `whatsapp_hosts` | Allowed WhatsApp hosts |
| `whatsapp_schemes` | Allowed URL schemes |

Override via `project_config` passed to `run_interaction_probes`. **Target:** DB table `interaction_probe_selectors` per instance.

**Invocation path:**

```
AdvancedAnalyticsAuditEngine._run_interaction_probes()
  → run_interaction_probes()
  → apply_interaction_filter_keys()
```

**Real-time example:**

```json
{
  "scenario_id": "click_to_phone_tracking",
  "status": "PASS",
  "interaction_filter_key": "click_phone",
  "element_metadata": { "link_kind": "tel", "href": "tel:+18001234567" }
}
```

---

## 9. Scenario row contract

Every sub-engine must emit rows conforming to this contract before persistence.

| Field | Required | Notes |
|-------|----------|-------|
| `scenario_id` | Yes | Stable, namespaced id |
| `scenario_title` | Yes | Display |
| `status` | Yes | `PASS`, `WARN`, `FAIL`, `INFO`, `ORPHAN` |
| `interaction_filter_key` | When classifiable | `null` = unclassified |
| `category` | Yes | Persisted at write time |
| `source_url` | Yes | Per-page attribution |
| `element_metadata` | When interaction row | Structured classification input |
| `evidence` | Recommended | JSON list of structured strings |
| `details`, `recommendation` | Optional | Human-readable |

**Live persistence:** `comprehensive_audit_service._persist_completed_url_live` — per URL as each finishes.

**Final persistence:** Full replace at audit completion.

---

## 10. Platform capability matrix

Current implementation status per seed filter key.

| Filter key | Launch | GTM | AEP | Execution |
|------------|:------:|:---:|:---:|-----------|
| `page_load` | ✅ | ✅ | ✅ | Infrastructure |
| `form` | ✅ | ✅ | ✅ | `form_tracking_engine` |
| `scroll` | ✅ | ✅ | ✅ | Scroll depth |
| `cta` | ✅ | ✅ | ✅ | CTA engine |
| `text_link` | ✅ | ✅ | ✅ | CTA engine |
| `hero_banner` | ✅ | ✅ | ✅ | CTA engine |
| `popup` | ✅ | ✅ | ✅ | CTA engine |
| `logo_home` | ✅ | ✅ | ✅ | CTA engine |
| `hover` | ⚠️ | ⚠️ | ⚠️ | Full CTA only — no hover probe |
| `click_phone` | ✅ | ✅ | ❌ | `interaction_probes` |
| `click_whatsapp` | ✅ | ✅ | ❌ | `interaction_probes` |
| `dropdown` | ✅ | ✅ | ❌ | `interaction_probes` |
| `location` | ✅ | ✅ | ❌ | `interaction_probes` |
| `click_to_top` | ✅ | ✅ | ❌ | `interaction_probes` |
| `search` | ❌ | ❌ | ⚠️ | AEP `_try_internal_search` only |

**Target:** `GET /api/diagnosis/capabilities?audit_type=launch` returns this matrix from DB so UI disables unsupported combinations.

---

## 11. Configuration & admin APIs

### Interaction taxonomy admin

| Method | Path |
|--------|------|
| GET | `/api/audit/interaction-filters` |
| PUT | `/api/audit/interaction-filters` |
| GET/POST/PATCH/DELETE | `/api/audit/interaction-filters/keys[...]` |
| GET/POST/PATCH/DELETE | `/api/audit/interaction-filters/mappings[...]` |
| POST | `/api/audit/interaction-filters/bootstrap` |

### Frontend consumers

| Component | Uses taxonomy for | Status |
|-----------|-------------------|--------|
| `interaction-scope-picker.tsx` | Wizard multi-select | **Flat chips today**; target: grouped by `taxonomy_category_*` |
| `audit-interaction-filters-settings.tsx` | Admin CRUD (key + category fields) | Keys/mappings only — **no category fields** |
| `audit-results-real.tsx` | Scope banner labels (leaf `label` via key) | Partial |
| `audit-interaction-filter-taxonomy.ts` | Label lookup by leaf key | Done |
| `audit-interaction-utils.ts` | `enrichAuditRow` display column | **P0 gap** — `deriveInteractionType` fallback |

### Audit start (interaction scope)

```http
POST /api/analytics-presence-audit/run
```

Body fields: `interaction_scope`, `audit_type`, `show_infrastructure_issues` — see parent Diagnose doc Module 7–8.

---

## 12. Extending to 50+ interaction types

### Scalability model

Add new **subtype rows** under existing categories — do not add top-level wizard sections per interaction:

```text
Click Interactions
├── cta              (existing)
├── text_link        (existing)
├── product_click    (new row → same or new engine_gate)
├── card_click       (new row)
└── download_click   (new row)
```

| Step | Action |
|------|--------|
| 1 | Insert subtype row in `audit_interaction_filter_keys` with category + `engine_gate` |
| 2 | Set `is_active: true` when collector is ready |
| 3 | Add resolver mappings in `audit_interaction_filter_mappings` |
| 4 | Implement or extend sub-engine / probe collector |
| 5 | *(target)* Set `execution_profile` on row — no frozenset edit in `audit_interaction_scope.py` |

A normalized `audit_interaction_taxonomy_categories` table is only needed at 3+ hierarchy levels or shared category metadata — not required for 50–100 subtypes under 8 categories.

### Target plugin model (not yet implemented)

```python
class InteractionPlugin(Protocol):
    key: str
    gate: str
    phase: int
    supported_platforms: set[str]
    cost_class: Literal["light", "medium", "heavy"]
    async def run(self, ctx: InteractionContext) -> list[ScenarioDict]: ...
```

### Adding a type today (interim process)

| Step | Action |
|------|--------|
| 1 | Insert row in `audit_interaction_filter_keys` (via admin API) — set `taxonomy_category_key`, `taxonomy_category_label`, `taxonomy_category_sort_order` |
| 2 | Add resolver mappings (`scenario_filter_key`, `element_metadata` kinds) |
| 3 | Implement collector in new probe file or extend sub-engine |
| 4 | Register gate in `audit_interaction_scope.py` if new gate id |
| 5 | Add to `FULL_CTA_TRACKING_KEYS` or `INTERACTION_PROBE_KEYS` if needed (**debt**) |
| 6 | Wire gate helper in platform shell(s) |
| 7 | Update platform capability matrix + tests |

### Adding a taxonomy category or subtype

| Goal | Action |
|------|--------|
| New **category** | New shared `taxonomy_category_key` / `taxonomy_category_label` on subtype rows |
| New **subtype** under Click, Form, etc. | New `key` row + mappings + collector; assign existing category |
| Form phases without split keys | `element_metadata.phase` on `form` rows until `form_start`, `form_submit` keys exist |
| Hover subtypes without split keys | `element_metadata.hover_kind` for display; or new keys `hover_tooltip`, etc. |
| 3+ level tree | `audit_interaction_taxonomy_categories` table with `parent_key` |

### Adding a type (target process)

| Step | Action |
|------|--------|
| 1 | DB row with `runner_id`, `execution_profile`, `supported_platforms` |
| 2 | One plugin file under `services/interactions/` |
| 3 | Registry auto-discovery — no orchestrator edit |
| 4 | Capabilities API reflects support per platform |

### Cost classes (planning)

| Class | Max duration | Examples |
|-------|--------------|----------|
| `light` | &lt; 10s | phone, dropdown, click_to_top probes |
| `medium` | &lt; 60s | form, scroll, search |
| `heavy` | capped 300s | full CTA sweep |

Scoped audits should default to **light + medium** unless user explicitly selects heavy keys.

---

## 13. Known gaps & roadmap

Summary table — see [§14](#14-implementation-status-code-vs-document) for file-level detail.

| Gap | Impact | Priority | Code location |
|-----|--------|----------|---------------|
| `taxonomy_category_*` not in model, seed, API, frontend | Flat wizard; no Category → Subtype UI | P1 | `models.py`, `audit_interaction_filter_defaults.py`, `audit-interaction-filter-config.ts`, `interaction-scope-picker.tsx` |
| `deriveInteractionType()` regex fallback when `interaction_filter_key` null | Instance-agnostic violation; wrong labels | P0 | `frontend/lib/audit-interaction-utils.ts` — `enrichAuditRow()` |
| `FULL_CTA_TRACKING_KEYS` / `INTERACTION_PROBE_KEYS` hard-coded | New types need code deploy | P1 | `backend/services/audit_interaction_scope.py` |
| `hover` in `FULL_CTA_TRACKING_KEYS`; no `hover_probe.py` | Slow/misleading hover audits | P1 | `audit_interaction_scope.py`, missing `interaction_probes/hover_probe.py` |
| `search` not on Launch/GTM | Silent skip when `search` scoped | P1 | `advanced_analytics_audit_engine.py` (AEP has `_try_internal_search`) |
| AEP missing `interaction_probes` | No phone/dropdown/location on AEP | P1 | `aep_websdk_audit_engine.py` vs `advanced_analytics_audit_engine._run_interaction_probes` |
| `filter_out_of_scope_interaction_scenarios` — scenario id lists only | Does not scale; misses most subtypes | P1 | `audit_interaction_scope.py` |
| `GET /api/diagnosis/capabilities` | UI cannot disable unsupported combos | P1 | Not implemented |
| `supported_interaction_keys` on audit start response | No platform pre-validation | P1 | Not implemented |
| Probe selectors in `probe_config.py` only | Per-instance DOM variance | P2 | `interaction_probes/probe_config.py` |
| `InteractionPlugin` registry | God-class engines | P3 | Not implemented |
| Multiple Playwright browsers per URL (CTA + scroll + audit) | Slow audits; high memory | **P1** | `cta_tracking_engine.py`, `scroll_depth_analyzer.py` — see [Performance Improvements](./Interaction-Engine-Performance-Improvements.md) §4.1 |
| Duplicate DOM traversal (probes vs discovery) | Redundant locator work | **P1** | `interaction_probes/`, `interaction_discovery/` — see §4.2 |
| No per-stage timing metrics | Cannot profile bottlenecks | **P0** | `audit_workflow_timing.py` — see §4.9 |
| Sequential engine await chain | Long wall-clock per URL | **P2** | `advanced_analytics_audit_engine.py` — see §4.4 |

### Recommended order

See **[Interaction-Engine-Taxonomy-Implementation.md](./Interaction-Engine-Taxonomy-Implementation.md)** for detailed steps per phase.

1. **P0** — Show **Unclassified** when `interaction_filter_key` is null; remove `deriveInteractionType()` from results display/filter path.  
2. **P1** — Model migration: add `taxonomy_category_*` + `execution_profile`; wire seed, API, backfill, grouped picker per §4.  
3. **P1** — DB-driven `execution_profile`; remove `FULL_CTA_TRACKING_KEYS` / `INTERACTION_PROBE_KEYS` frozensets.  
4. **P1** — `hover_probe`, Launch/GTM search, AEP `interaction_probes`.  
5. **P1** — `filter_out_of_scope_interaction_scenarios` by `interaction_filter_key`.  
6. **P1** — `GET /api/diagnosis/capabilities`.  
7. **P3** — Plugin registry for 50+ subtypes; optional normalized category table.
8. **P0–P2** — Performance: profile stages, reuse browser, shared inventory, parallel probes — **[Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md)**.

---

## 14. Implementation status (code vs document)

> **Reviewed:** 2026-06-23. This section tracks **what is built** vs the **target** in §4–§12.

### Implemented (aligned with doc)

| Area | Status | Key files |
|------|--------|-----------|
| DB tables `audit_interaction_filter_keys` + `audit_interaction_filter_mappings` | Done | `models.py`, `audit_interaction_filter_repository.py` |
| 15 seed keys + resolver mappings | Done | `audit_interaction_filter_defaults.py` |
| `GET`/`PUT` interaction-filters API | Done | `audit_interaction_filter_routes.py` |
| `interaction_scope` on audit start + validation | Done | `base_routes.py`, `schemas.py` |
| `engine_gates_for_scope` from DB `engine_gate` | Done | `audit_interaction_scope.py` |
| `apply_interaction_filter_keys()` at emit time | Done | `audit_interaction_taxonomy.py` |
| `interaction_filter_key` column on scenarios | Done | `models.py` — `analytics_presence_scenarios` |
| Light probes (phone, dropdown, location, click_to_top) | Done — **Launch/GTM only** | `interaction_probes/*`, `advanced_analytics_audit_engine.py` |
| Flat wizard scope picker (loads from API) | Done | `interaction-scope-picker.tsx` |
| Admin CRUD for keys/mappings (no taxonomy fields) | Done | `audit-interaction-filters-settings.tsx` |

### Not implemented (target in §4)

| Area | Gap |
|------|-----|
| `taxonomy_category_key` / `taxonomy_category_label` / `taxonomy_category_sort_order` on model | Columns absent from `AuditInteractionFilterKeyDB` |
| `execution_profile` on model | Not defined |
| Seed labels + category assignment per canonical table | Seed uses legacy flat labels |
| Taxonomy in API `filter_keys` payload | `to_api_dict()` omits taxonomy fields |
| Grouped Category → Subtype picker | Flat chip list only |
| Optional `taxonomy[]` grouped API shape | Not exposed |
| Backfill migration for taxonomy on existing rows | None |

### Partial / violates design principles

| Area | Current behavior | Doc target |
|------|------------------|------------|
| Results interaction type column | `enrichAuditRow()` uses `getFilterKeyLabelSync(filterKey)` when key set; **falls back to `deriveInteractionType()` regex** when null | Show **Unclassified**; never regex-classify |
| Out-of-scope scenario filter | `filter_out_of_scope_interaction_scenarios()` — click + scroll scenario ids only | Filter by `interaction_filter_key` vs `interaction_scope` |
| Hover audits | `hover` in `FULL_CTA_TRACKING_KEYS` → full CTA sweep | `hover_probe` engine |
| Internal search | AEP only (`aep_websdk_audit_engine._try_internal_search`) | Launch/GTM + AEP |
| Interaction probes | `advanced_analytics_audit_engine._run_interaction_probes` | Also on AEP shell |
| Platform capabilities API | Matrix in §10 is manual doc | `GET /api/diagnosis/capabilities` from DB |

### Classification resolver (Module C) — implemented

`audit_interaction_filter_mappings` resolver is **unchanged** and **working** for the 15 keys:

| `mapping_kind` | Example | Status |
|----------------|---------|--------|
| `scenario_filter_key` | `button_click_tracking` → `cta` | Done |
| `link_kind_filter_key` | `tel` → `click_phone` | Done |
| `placement_filter_key` | `hero_banner` → `hero_banner` | Done |
| `interaction_kind_filter_key` | `popup` → `popup` | Done |
| `logo_home_rule` | `header_nav` + `logo_home` → `logo_home` | Done |

Taxonomy wiring does **not** require changes to these mapping rows for the existing 15 subtypes.

| **Maturity summary** | See [implementation guide](./Interaction-Engine-Taxonomy-Implementation.md) Phase 9 for QA checklist |

### Bottom line

| Layer | Maturity |
|-------|----------|
| **Target architecture** (§4 taxonomy, §12 scaling) | Documented |
| **Classification + DB keys + scope gating (basic)** | Implemented |
| **Taxonomy UI + model columns** | Not started |
| **Engine/platform parity** | Gaps (hover, search, AEP probes) |
| **Instance-agnostic results display** | P0 gap (`deriveInteractionType` fallback) |

---

## Appendix: file map

| Concern | Files |
|---------|-------|
| Taxonomy | `audit_interaction_filter_*.py`, `audit_interaction_filter_routes.py` |
| Scope | `audit_interaction_scope.py` |
| Classification | `audit_interaction_taxonomy.py`, `audit_interaction_filter_mappings.py` |
| Orchestrator attachment | `comprehensive_audit_service.py` |
| Launch / GTM shell | `advanced_analytics_audit_engine.py` |
| AEP shell | `aep_websdk_audit_engine.py` |
| Form | `form_tracking_engine.py` |
| CTA | `cta_tracking_engine.py`, `cta_placement.py` |
| Probes | `interaction_probes/*` |
| 404 | `page404_tracking_engine.py` |
| Infrastructure filter | `audit_infrastructure_scenarios.py` |
| Frontend taxonomy | `audit-interaction-filter-config.ts`, `interaction-scope-picker.tsx` |
| Frontend results / display fallback | `audit-interaction-utils.ts` (`deriveInteractionType`, `enrichAuditRow`) |
| Frontend results | `audit-results-filters.ts`, `audit-results-real.tsx` |

---

## Appendix: API quick reference

| Purpose | Method | Path |
|---------|--------|------|
| Load taxonomy | GET | `/api/audit/interaction-filters` |
| Start scoped audit | POST | `/api/analytics-presence-audit/run` |
| Live scenarios | GET | `/api/analytics-presence-audit/{audit_id}/scenarios` |
| Audit scope on record | GET | `/api/analytics-presence-audit/by-id/{audit_id}` → `interaction_scope` |

---

*Complements [diagnose-modular-architecture.md](./diagnose-modular-architecture.md) Modules 5–6 and 8.1–8.9. Last updated: 2026-06-23.*
