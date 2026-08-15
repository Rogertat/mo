# Audit Interaction Filter — Modular Reference

> **Document status:** Architecture reference for the 14-type interaction filter. Filter keys and resolver mappings are **database-backed** with admin CRUD (Module 2.2) — not hard-coded in application source.  
> **Design constraint:** Instance-agnostic across deployments — use **explicit structured fields** and **database/API-backed configuration**, not site-specific regex, hard-coded filter key arrays, or silent fallback chains.

---

## Table of contents

| # | Module | Purpose |
| --- | --- | --- |
| 0 | [Design principles](#module-0-design-principles) | Instance-agnostic rules shared by all modules |
| 0.1 | [Legacy classifier retirement](#module-01-legacy-classifier-retirement) | Replace three parallel classifiers with `interaction_filter_key` |
| 0.2 | [Existing implementation (as-is)](#module-02-existing-implementation-as-is) | What the codebase does today — files, flow, types, gaps |
| 1 | [Platform architecture](#module-1-platform-architecture) | End-to-end flow across audit → results → heal |
| 1.1 | [Multi-engine matrix](#module-11-multi-engine-matrix) | `launch` / `gtm` / `aep_websdk` engine routing |
| 2 | [Taxonomy & configuration API](#module-2-taxonomy--configuration-api) | Canonical 14 keys and shared config contract |
| 2.1 | [Persistence contract](#module-2-1-persistence-contract) | DB columns on scenario rows |
| 2.2 | [Database filter registry & CRUD](#module-2-2-database-filter-registry--crud) | Store all 14 keys + mappings in DB; admin create/update/manage |
| 2.3 | [Database storage contract (complete)](#module-2-3-database-storage-contract-complete) | All tables/columns for interaction-scope flow; minimum v1 migrations |
| 3 | [Results filter pipeline](#module-3-results-filter-pipeline) | Frontend row build, classify, filter, gate |
| 3.1 | [Heal selection wiring](#module-31-heal-selection-wiring) | Select All / Auto Heal must respect active scope |
| 4 | [Pre-audit interaction scope](#module-4-pre-audit-interaction-scope) | Backend engine gating via `interaction_scope` API |
| 4.1 | [Diagnosis selection & execution UX](#module-41-diagnosis-selection--execution-ux) | Dashboard: pick types after GTM/Adobe; scoped progress & results |
| 5 | [Heal & Define Goals alignment](#module-5-heal--define-goals-alignment) | Auto-heal scoping and Technical Fix source |
| 6 | [Pop-up interaction](#module-6-pop-up-interaction) | |
| 7 | [Search interaction](#module-7-search-interaction) | |
| 8 | [Click to phone](#module-8-click-to-phone) | |
| 9 | [Dropdown menus](#module-9-dropdown-menus) | |
| 10 | [Logo / Home interaction](#module-10-logo--home-interaction) | |
| 11 | [Click to WhatsApp](#module-11-click-to-whatsapp) | |
| 12 | [Form interaction](#module-12-form-interaction) | |
| 13 | [Text link interaction](#module-13-text-link-interaction) | |
| 14 | [Hero banner interaction](#module-14-hero-banner-interaction) | |
| 15 | [Hover](#module-15-hover) | |
| 16 | [Scroll](#module-16-scroll) | |
| 17 | [CTA's](#module-17-ctas) | |
| 18 | [Location interaction](#module-18-location-interaction) | |
| 19 | [Click to top](#module-19-click-to-top) | |
| 20 | [Phased delivery](#module-20-phased-delivery) | Rollout order and file touchpoints (includes P0) |
| 21 | [Acceptance criteria](#module-21-acceptance-criteria) | Verification checklist |
| 22 | [Document review](#module-22-document-review) | Gaps, risks, and alignment with codebase |
| 23 | [Out-of-scope rows](#module-23-out-of-scope-rows) | Page Load, Video, infrastructure vs 14-type panel |
| 24 | [Export & dashboard](#module-24-export--dashboard) | Excel export, issue counts, scheduled audits |

---

## Module 0: Design principles

### Instance-agnostic classification

Every audit row must carry an **`interaction_filter_key`** set by the backend at scenario emission time. The frontend filter reads this field directly.

| Do | Do not |
| --- | --- |
| Emit `interaction_filter_key` on each scenario dict before persistence | Re-derive filter bucket from free-text evidence via regex |
| Map `scenario_id` → filter key in a shared taxonomy config (API or DB) | Hard-code site-specific label or href heuristics |
| Use structured element metadata: `placement_id`, `link_kind`, `interaction_kind`, `popup_detected` | Parse `Placement: "..."` strings at filter time when structured fields exist |
| Load filter keys and resolver mappings from **database** via API (see Module 2.2) | Hard-code the 14 keys or mapping tables in frontend/backend application code |
| Extend heal mappings with `filter_key_to_issue_types` | Duplicate mapping tables in frontend-only constants |

### Instance-agnostic Technical Fix

Technical Fix snippets come from **Define Goals** via `define-goals-contract.ts`:

- Read **explicit** `datalayer_event_name` / `datalayer_path` fields from the linked project.
- Pair rows to metrics through `healRowMatchesMetricSpec` and the heal interaction mappings registry — not free-text metric name matching.
- No placeholder substitution chains beyond what the metric dimensions declare.

### No fallback chains

| Situation | Required behavior |
| --- | --- |
| Row has no `interaction_filter_key` | Row is **unclassified**; excluded from scoped views; surfaced in an explicit “Unclassified” admin bucket |
| Filter key not in user’s selected scope | Row hidden |
| Engine not implemented for a filter key | Audit start returns `supported_interaction_keys`; UI shows “No issues — detection not enabled” |
| Define Goals metric not found for row | Technical Fix column empty; heal deploy blocked for that row with explicit reason |

### Classification priority (backend only)

When a scenario could match multiple keys, the **engine** resolves exclusivity at write time using structured facts — never deferred to frontend guessing:

1. `link_kind` (phone, whatsapp, text_link, …)
2. `interaction_kind` (popup, dropdown, location, click_to_top, …)
3. `placement_id` (header_nav, hero_banner, …)
4. `scenario_id` registry lookup
5. If still unresolved → `interaction_filter_key: null` (unclassified)

---

## Module 0.1: Legacy classifier retirement

Today **three parallel classifiers** run alongside the target `interaction_filter_key` path. They can disagree on the same row and must be retired or demoted to display-only.

| Classifier | File | Used for today | Migration |
| --- | --- | --- | --- |
| `deriveInteractionType` | `frontend/lib/audit-interaction-utils.ts` | Results table “Interaction type” column; single-select filter | **Filter:** read `interaction_filter_key` only. **Display column:** map key → label via taxonomy API; do not regex-classify for filtering |
| `deriveHealInteractionType` | `frontend/lib/audit-heal-scenario-registry.ts` | Heal deploy, data-layer requirements | Keep for heal **issue type** resolution; add `filter_key_to_issue_types` bridge from `interaction_filter_key` |
| `mapScenarioToCategory` | `frontend/lib/audit-scenario-category-utils.ts` | URL grouping, export, category headers in `audit-results-real.tsx` | Replace with `category` persisted on scenario at save time (from engine), not re-derived from title/id strings |

### Known misclassifications in legacy code

| Issue | Location | Impact on filter |
| --- | --- | --- |
| Scroll grouped with Form | `mapScenarioToCategory` — scroll scenarios land in `"Form & Engagement Tracking Audit"` | Scroll rows appear under wrong category group |
| Internal campaign → `"Click"` | `deriveInteractionType` via `INTERNAL_CAMPAIGN_RE` | Distinct from `text_link` product bucket; needs explicit `link_kind: internal_campaign` |
| Filter options data-driven | `collectInteractionTypes()` in `audit-results-filters.ts` | Dropdown shows only types present in audit — never surfaces empty canonical keys |

**Rule:** After P1, no code path may assign an `interaction_filter_key` on the frontend. Backend resolver + persisted field only.

---

## Module 0.2: Existing implementation (as-is in code)

This module documents **what is implemented today** — the baseline the 14-type filter will replace or extend. Target design remains in Modules 1–24.

### End-to-end flow (current)

```mermaid
flowchart TD
    A[User starts audit] --> B[POST AnalyticsPresenceAuditRequest]
    B --> C[All engines run — no interaction_scope]
    C --> D[Scenarios saved to analytics_presence_scenarios]
    D --> E[Results page loads scenarios]
    E --> F[mapScenarioToCategory groups by UI category]
    F --> G[buildUrlGroupTableRows + enrichAuditRow]
    G --> H[deriveInteractionType sets coarse interactionType]
    H --> I[Full table renders]
    I --> J[Optional single-select interaction filter on results only]

    style J fill:#fef3c7
```

**Note:** Interaction type selection is **not** on the diagnosis dialog today (`audit-depth-dialog.tsx` only has platform + depth). Target: **Module 4.1** adds picker after GTM/Adobe and scopes the run.

There is **no** pre-audit interaction scope, **no** `interaction_filter_key` on scenarios, and **no** filter-key database tables.

### Coarse interaction types (results filter today)

Produced at render time by `deriveInteractionType()` in `frontend/lib/audit-interaction-utils.ts` from `scenario_id`, `category`, and `scenario_title` (regex / string rules):

| `interactionType` value | How it is derived (simplified) |
| --- | --- |
| `Form` | `FORM_SCENARIO_RE` on id/title/category, or category contains `form` |
| `Scroll` | `SCROLL_SCENARIO_RE` |
| `Video` | `VIDEO_SCENARIO_RE` |
| `Search` | `SEARCH_SCENARIO_RE` |
| `Hover` | `/hover/i` on combined blob |
| `Click` | CTA scenarios, internal campaign, or click/button/link/cta in blob |
| `Page Load` | `ga4_*`, GTM infra scenarios, tag/library/error categories, default fallback |

**Not in filter UI:** the 14 product keys (phone, WhatsApp, dropdown, logo/home, hero, text link, etc.) — they all collapse into `Click`, `Form`, `Scroll`, etc.

### Results filter pipeline (implemented)

| File | What it does today |
| --- | --- |
| `frontend/lib/audit-results-filters.ts` | `AuditResultsRowFilters` with **single** `interactionType: string` (`"all"` or one coarse type). Johari gate, heal/issue/search filters, `buildUrlGroupTableRows`, `filterAuditTableRows`, `collectInteractionTypes` |
| `frontend/components/audit-results-filters-panel.tsx` | **Single-select** dropdown for interaction type; heal status, heal user, issue type, date range, search; Select All / Auto Heal toolbar |
| `frontend/components/audit-results-real.tsx` | Owns `rowFilters` state; `rowFilterMeta` builds interaction type options from **current audit data**; table uses `filterAuditTableRows`; heal uses `collectHealableIssueEntries(urlGroups, johariFilter)` **without** `rowFilters` |

**Filter application order:**

1. Johari status filter (`johariFilter`) — in `buildUrlGroupTableRows` / `collectHealableIssueEntries`
2. Row filters (`rowFilters`) — interaction type, heal status, issue type, dates, search — in `filterAuditTableRows` only for **display**
3. Heal selection — **does not** intersect with `rowFilters` (known bug; Module 3.1)

**Default filters** (`defaultAuditResultsRowFilters`):

```ts
{
  interactionType: "all",
  healStatus: "all",
  healUser: "all",
  issueType: "all",
  healFrom: "",
  healTo: "",
  searchText: "",
}
```

**Interaction type dropdown options:** `collectInteractionTypes(rows)` — unique `row.interactionType` values from loaded audit only (not a fixed taxonomy).

### Row enrichment (implemented)

`enrichAuditRow()` in `frontend/lib/audit-interaction-utils.ts` adds per-row display fields:

| Field | Source |
| --- | --- |
| `interactionType` | `deriveInteractionType(scenario_id, category, scenario_title)` |
| `interaction` | `parseInteractionLabel()` from details/evidence/title |
| `metadata` | `buildClickMetadataSummary()` for Click rows (parses `Placement:`, `CTA:`, `Section:` from evidence); `"Not Applicable"` otherwise |
| `technicalFix` | `buildTechnicalFixSnippet()` from Define Goals metric via `findMatchingGoalMetricForHeal` |
| `issueType` | Johari label from `scenarioStatusDisplayLabel(status)` |

**Technical Fix:** instance-agnostic via `define-goals-contract.ts` + heal scenario registry (explicit datalayer paths) — **already aligned** with target design.

### UI category grouping (implemented)

`mapScenarioToCategory()` in `frontend/lib/audit-scenario-category-utils.ts` — maps `scenario_title` + `scenario_id` to display categories:

| UI category | Example scenario signals |
| --- | --- |
| `Internal Search Audit` | title/id contains search |
| `Interaction Tracking Audit` | button click, CTA, link tracking |
| `Error Detection` | 404, error page |
| `Form & Engagement Tracking Audit` | form **and scroll** (scroll grouped here) |
| `Tag Firing Behavior` | duplicate events, multiple properties |
| `Library Validation` | rsid, pagename, dtm |
| `Tag Presence Audit` | launch, beacon, analytics (default) |
| `Tracking Stability Audit` | tracking stability |

Used in `audit-results-real.tsx` for `categoryGroups`, `urlGroups`, and `audit-export-utils.ts` for export.

**Not persisted:** `category` is computed client-side; `AnalyticsPresenceScenarioDB` has no `category` column.

### Heal interaction mappings (implemented — DB-backed)

Unlike results filters, heal classification **already uses database config**:

| Layer | File / endpoint |
| --- | --- |
| DB table | `heal_interaction_mappings` (`HealInteractionMappingDB` in `backend/models.py`) |
| Seed | `backend/services/heal_interaction_defaults.py` |
| API | `GET/PUT /api/heal/interaction-mappings` (`backend/routers/heal_interaction_routes.py`) |
| Service | `backend/services/heal_interaction_config_service.py` |
| Frontend cache | `frontend/lib/heal-interaction-config.ts` — `ensureHealInteractionMappingsLoaded()` |
| Admin UI | `frontend/components/heal-interaction-mappings-settings.tsx` on Settings page |

**Coarse heal interactions** (7 values in defaults): `Form`, `Click`, `Scroll`, `Search`, `Video`, `Hover`, `Page Load`.

`deriveHealInteractionType()` in `audit-heal-scenario-registry.ts` uses `scenario_issue_types` map from DB, then category fallbacks.

### Audit API & persistence (implemented)

**Start audit** — `AnalyticsPresenceAuditRequest` (`backend/schemas.py`):

| Field | Present today |
| --- | --- |
| `project_id`, `url`, `urls` | Yes |
| `audit_depth`, `audit_type` (`launch` \| `gtm` \| `aep_websdk`) | Yes |
| `interaction_scope` | **No** |

**Scenario row** — `AnalyticsPresenceScenarioDB` (`backend/models.py`):

| Column | Present today |
| --- | --- |
| `scenario_id`, `scenario_title`, `status` | Yes |
| `evidence` (JSON array), `details`, `recommendation`, `source_url` | Yes |
| `interaction_filter_key`, `category`, `ui_details`, `element_metadata` | **No** |

**Save path:** `comprehensive_category_validator.py` — truncates `details`/`recommendation` to 1000 chars, evidence lines to 2000 chars. Does **not** persist `ui_details` even when engines emit it.

**Frontend type** — `AnalyticsPresenceScenario` in `frontend/lib/audit-api.ts` includes optional `category?` but API/DB do not populate it.

### Backend audit engines (implemented)

| `audit_type` | Engine | Interaction-related probes |
| --- | --- | --- |
| `launch`, `gtm` | `AdvancedAnalyticsAuditEngine` | `_run_form_tracking_analysis`, `_run_scroll_depth_analysis`, CTA loop, GTM validators |
| `aep_websdk` | `AepWebSdkAuditEngine` | Internal search (`aep_internal_search_classified`), button click, scroll |

All engines run on every audit — no scope gating.

**Representative scenario ids produced today:**

| Coarse area | Example `scenario_id` values |
| --- | --- |
| Form | `form_tracking_{n}_{phase}`, `form_tracking_analysis` |
| Scroll | `scroll_depth_tracking`, `aep_scroll_depth` |
| Search | `aep_internal_search_classified`, GTM search scenarios |
| CTA / Click | `button_click_tracking`, `cta_interaction_{n}`, `aep_button_click_tracking` |
| Page Load | `ga4_*`, `gtm_tag_presence`, `adobe_launch`, … |

### CTA placement & popup (partial — in engines, not on filter)

| Capability | File | Stored for filter? |
| --- | --- | --- |
| DOM placement | `backend/services/cta_placement.py` — `read_cta_placement()` → `header_nav`, `hero_banner`, etc. | Only as evidence string `Placement: "Header CTA"` |
| Popup flag | `backend/services/cta_tracking_engine.py` — `popup_detected` on worker results | Not on persisted scenario rows |
| `tel:` exclusion | `advanced_analytics_audit_engine.py`, `cta_tracking_engine.py` | Phone links not audited |
| Menu skip | `cta_tracking_engine.py` — `is_menu_element()` | Dropdown candidates skipped |

### What does **not** exist in code today

| Planned (Modules 1–24) | In repo today |
| --- | --- |
| `interaction_filter_key` | Absent |
| `audit_interaction_filter_keys` / `_mappings` tables | Absent |
| `GET /api/audit/interaction-filters` | Absent |
| Multi-select 14-type scope panel | Absent |
| Scope gate before table render | Absent |
| `sessionStorage` interaction scope | Absent |
| `interaction_scope` on audit request | Absent |
| Diagnosis interaction picker on dashboard | Absent — only depth + platform today |
| Scoped progress on `AuditLoading` | Absent |
| `audit-interaction-filter-config.ts` | Absent |
| Admin UI for filter keys | Absent (heal mappings UI only) |

### Current vs planned mapping (quick reference)

| Planned `interaction_filter_key` | Current `deriveInteractionType` bucket |
| --- | --- |
| `form` | `Form` |
| `scroll` | `Scroll` |
| `search` | `Search` |
| `hover` | `Hover` |
| `cta`, `hero_banner`, `text_link`, `logo_home`, `popup`, `click_phone`, `click_whatsapp` | `Click` (undifferentiated) |
| `dropdown`, `location`, `click_to_top` | Usually no scenario / not audited |
| Infrastructure / GA4 | `Page Load` |
| Video scenarios | `Video` (not in 14-key product list) |

### Key files index (existing)

| Area | Path |
| --- | --- |
| Interaction type derivation | `frontend/lib/audit-interaction-utils.ts` |
| Results filter logic | `frontend/lib/audit-results-filters.ts` |
| Filter panel UI | `frontend/components/audit-results-filters-panel.tsx` |
| Results page | `frontend/components/audit-results-real.tsx` |
| Category grouping | `frontend/lib/audit-scenario-category-utils.ts` |
| Heal scenario registry | `frontend/lib/audit-heal-scenario-registry.ts` |
| Heal mappings config | `frontend/lib/heal-interaction-config.ts` |
| Define Goals contract | `frontend/lib/define-goals-contract.ts` |
| Export | `frontend/lib/audit-export-utils.ts` |
| Scenario DB model | `backend/models.py` → `AnalyticsPresenceScenarioDB` |
| Heal mappings DB | `backend/models.py` → `HealInteractionMappingDB` |
| Audit request schema | `backend/schemas.py` → `AnalyticsPresenceAuditRequest` |
| GTM/Launch engine | `backend/services/advanced_analytics_audit_engine.py` |
| AEP engine | `backend/services/aep_websdk_audit_engine.py` |
| Form engine | `backend/services/form_tracking_engine.py` |
| Scroll analyzer | `backend/services/scroll_depth_analyzer.py` |
| CTA engine | `backend/services/cta_tracking_engine.py` |
| CTA placement | `backend/services/cta_placement.py` |
| Scenario save | `backend/services/comprehensive_category_validator.py` |
| Heal mappings API | `backend/routers/heal_interaction_routes.py` |

---

## Module 1: Platform architecture

### Current state

See **[Module 0.2](#module-02-existing-implementation-as-is)** for full as-is documentation. Summary:

| Stage | Behavior today |
| --- | --- |
| 5. Run audit | All interaction engines run unconditionally |
| 6. Review findings | Full issue list renders; coarse single-select filter (`Click`, `Form`, `Scroll`, …) applied post-render via `deriveInteractionType` |

### Target state

```mermaid
flowchart TD
    subgraph dashboard [Audit dashboard — diagnosis selection]
        A[User starts diagnosis] --> B[Select GTM or Adobe / AEP]
        B --> C[Select interaction types — multi-select, required]
        C --> D[Select audit depth]
        D --> D2[Review summary — cost estimate + infrastructure toggle]
        D2 --> E[POST audit with interaction_scope]
    end

    subgraph execution [Audit execution screen]
        E --> F[AuditLoading — Selected / Running / Skipped]
        F --> G[Progress logs scoped to ran_engines only]
        G --> H[Live results — only in-scope scenarios]
    end

    subgraph crawl [Backend]
        E --> I{engine_gate in interaction_scope?}
        I -->|Yes| J[Run probe]
        I -->|No| K[Skip engine]
        J --> L[Emit scenario + interaction_filter_key]
    end

    subgraph results [Review findings]
        L --> M[Scope banner + pre-select interaction_scope from audit record]
        M --> N[Table shows only scoped interaction types]
    end
```

### Layer map

| Layer | Responsibility | Primary files |
| --- | --- | --- |
| Taxonomy | 14 canonical keys, labels, engine gates — **DB-backed** | `audit_interaction_filter_keys` table, Module 2.2 API, `audit-interaction-filter-config.ts` |
| Engine emission | Probes, structured metadata, `interaction_filter_key` | `advanced_analytics_audit_engine.py`, `aep_websdk_audit_engine.py`, `cta_tracking_engine.py`, `form_tracking_engine.py`, `scroll_depth_analyzer.py`, `cta_placement.py` |
| Persistence | Store key + metadata on scenario row | See [Module 2.1](#module-2-1-persistence-contract) — DB columns, not evidence prefixes |
| Results filter | Multi-select, scope gate, sessionStorage | `audit-results-filters.ts`, `audit-results-filters-panel.tsx`, `audit-results-real.tsx` |
| Heal pairing | Scope-aware deploy | `audit-heal-scenario-registry.ts`, `heal-interaction-config.ts`, `define-goals-contract.ts` |
| Pre-audit scope | Pass `interaction_scope` to API | `audit-depth-dialog.tsx`, `launcher-choice-dialog.tsx`, `audit/page.tsx`, Module 4.1 |
| Execution UI | Show scoped progress | `audit-loading.tsx`, WebSocket / poll metadata |

### Implementation status (codebase today)

| Capability | Status |
| --- | --- |
| `interaction_filter_key` / `interaction_scope` | **Not implemented** — zero references in repo |
| Multi-select interaction filter | **Not implemented** — single-select `interactionType` string |
| Taxonomy config API for 14 keys | **Not implemented** — no `audit_interaction_filter_*` tables |
| DB CRUD for filter keys | **Not implemented** — see Module 2.2 |
| Heal Select All respects filter | **Bug** — `collectHealableIssueEntries` ignores `rowFilters` (see [Module 3.1](#module-31-heal-selection-wiring)) |

---

## Module 1.1: Multi-engine matrix

Audits route to **two engines** by `audit_type`. Engine gates and scenario emission must be defined for **both** — not only `AdvancedAnalyticsAuditEngine`.

| `audit_type` | Engine class | Primary interaction scenarios |
| --- | --- | --- |
| `launch` | `AdvancedAnalyticsAuditEngine` | `form_tracking_*`, `button_click_tracking`, `scroll_depth_tracking`, CTA loop |
| `gtm` | `AdvancedAnalyticsAuditEngine` (`audit_type == "gtm"`) | Same as launch + GTM-specific GA4 validators |
| `aep_websdk` | `AepWebSdkAuditEngine` | `aep_internal_search_classified`, `aep_button_click_tracking`, `aep_scroll_depth`, WebSDK `/ee` classification |

**Orchestration entry:** `comprehensive_audit_service.py` selects engine at L1712–1718.

### Engine gate table (extended)

| Filter key | `launch` / `gtm` | `aep_websdk` |
| --- | --- | --- |
| `form` | `_run_form_tracking_analysis` | Form phases in AEP engine |
| `scroll` | `_run_scroll_depth_analysis` | `aep_scroll_depth` scenario path |
| `search` | GTM search validators | `_try_internal_search` → `aep_internal_search_classified` |
| `cta`, placements, link kinds | CTA candidate loop | AEP button/click classification |
| `hover`, `dropdown`, `location`, `click_to_top` | P3 probes in `AdvancedAnalyticsAuditEngine` | Same probes when AEP session supports Playwright interaction |

**WebSocket / progress:** Scoped runs must include `skipped_engines` and `ran_engines` in live audit status payloads.

---

## Module 2: Taxonomy & configuration API

### Canonical 14 keys (seed reference)

These rows are **seeded into the database** on first deploy (`bootstrap_audit_interaction_filters`). Runtime code reads them via `GET /api/audit/interaction-filters` — never from hard-coded arrays in the app.

| `key` | `label` | `engine_gate` | `detection_status` | `sort_order` |
| --- | --- | --- | --- | --- |
| `popup` | Pop-up interaction | `cta_tracking` | `partial` | 1 |
| `search` | Search interaction | `internal_search` | `ready` | 2 |
| `click_phone` | Click to phone | `cta_tracking` | `unsupported` | 3 |
| `dropdown` | Dropdown menus | `dropdown_probe` | `unsupported` | 4 |
| `logo_home` | Logo / Home interaction | `cta_tracking` | `partial` | 5 |
| `click_whatsapp` | Click to WhatsApp | `cta_tracking` | `unsupported` | 6 |
| `form` | Form interaction | `form_tracking` | `ready` | 7 |
| `text_link` | Text link interaction | `cta_tracking` | `partial` | 8 |
| `hero_banner` | Hero banner interaction | `cta_tracking` | `partial` | 9 |
| `hover` | Hover | `hover_probe` | `partial` | 10 |
| `scroll` | Scroll | `scroll_depth` | `ready` | 11 |
| `cta` | CTA's | `cta_tracking` | `ready` | 12 |
| `location` | Location interaction | `location_probe` | `unsupported` | 13 |
| `click_to_top` | Click to top | `click_to_top_probe` | `unsupported` | 14 |

**Manage keys in DB:** create, update, deactivate, and reorder via Module 2.2 — no application redeploy required for label/gate/mapping changes.

### Shared config contract (API response shape)

`GET /api/audit/interaction-filters` aggregates DB tables into this JSON (same shape the frontend cache consumes):

```json
{
  "filter_keys": [
    {
      "key": "form",
      "label": "Form interaction",
      "engine_gate": "form_tracking",
      "detection_status": "ready",
      "is_active": true,
      "sort_order": 7,
      "heal_issue_types": ["Form"]
    }
  ],
  "scenario_filter_key": {
    "scroll_depth_tracking": "scroll",
    "form_tracking_1_formStart": "form",
    "aep_internal_search_classified": "search",
    "button_click_tracking": "cta"
  },
  "link_kind_filter_key": {
    "tel": "click_phone",
    "whatsapp": "click_whatsapp",
    "text_link": "text_link",
    "internal_campaign": "text_link"
  },
  "placement_filter_key": {
    "hero_banner": "hero_banner",
    "carousel": "hero_banner"
  },
  "logo_home_rule": {
    "requires_placement_id": "header_nav",
    "requires_nav_role": "logo_home"
  },
  "interaction_kind_filter_key": {
    "popup": "popup",
    "dropdown": "dropdown",
    "location": "location",
    "click_to_top": "click_to_top"
  },
  "filter_key_to_issue_types": {
    "form": ["Form"],
    "scroll": ["Scroll depth"],
    "search": ["Internal search"],
    "cta": ["Button / CTA"],
    "text_link": ["Button / CTA"]
  }
}
```

**Operations (summary — full CRUD in Module 2.2)**

| Operation | Actor | Effect |
| --- | --- | --- |
| `GET /api/audit/interaction-filters` | Frontend on app load | Load keys + mappings into memory cache |
| `PUT /api/audit/interaction-filters` | Admin Settings (bulk) | Replace full mapping payload (like heal mappings) |
| `POST/PATCH/DELETE` on keys & mappings | Admin Settings (granular) | Create, update, soft-delete individual rows |
| Validate keys | Backend on audit start | Reject unknown `interaction_scope` entries with 422 |

**Configuration notes**

- `scenario_filter_key` is the primary lookup — keyed by exact `scenario_id`. Prefix rules (e.g. `form_tracking_` → `form`) live in config, not code.
- `link_kind`, `placement_id`, `interaction_kind`, `nav_role` are **structured fields** on each CTA sub-result; engines set them during DOM evaluation.
- **`logo_home` is never inferred from `placement_id` alone.** Resolver applies `logo_home_rule`: both `placement_id: header_nav` and `nav_role: logo_home` must be set. Other `header_nav` CTAs remain `cta`.
- **Scope panel always lists all active keys** from `filter_keys` in DB (`is_active: true`) — ordered by `sort_order`. Each chip shows `detection_status` for empty-state copy.

### Per-project probe config storage

Instance selector registries (`location_controls`, `back_to_top_controls`, `nav_role_selectors`) are stored on **project settings** (or an extension table keyed by `project_id`), loaded at audit start, and passed into probe modules. Not hard-coded in shared engine code.

---

## Module 2.2: Database filter registry & CRUD

All 14 interaction filter keys and their resolver mappings live in the **database**. Application code loads them at runtime (with in-memory cache + invalidation on write). **No hard-coded filter key arrays** in `audit-interaction-utils.ts`, `audit-results-filters.ts`, or `audit_interaction_taxonomy.py`.

Pattern reference: same architecture as `heal_interaction_mappings` (`HealInteractionMappingDB`, `GET/PUT /api/heal/interaction-mappings`, `heal-interaction-mappings-settings.tsx`).

### Database tables

#### Table 1: `audit_interaction_filter_keys`

One row per filter key (seed 14 rows on bootstrap).

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `INTEGER` | PK | |
| `key` | `VARCHAR(32)` | UNIQUE, NOT NULL | Stable slug, e.g. `form`, `click_phone` — referenced by scenarios and `interaction_scope` |
| `label` | `VARCHAR(128)` | NOT NULL | UI chip label, e.g. `Form interaction` |
| `description` | `TEXT` | nullable | Admin help text / empty-state explanation |
| `engine_gate` | `VARCHAR(64)` | nullable | Engine gate id for pre-audit scope (Module 4) |
| `detection_status` | `VARCHAR(16)` | NOT NULL, default `unsupported` | `ready` \| `partial` \| `unsupported` — drives UI empty states |
| `is_active` | `BOOLEAN` | NOT NULL, default `true` | Soft delete; inactive keys hidden from scope panel |
| `sort_order` | `INTEGER` | NOT NULL, default `0` | Chip order in scope panel |
| `created_at` | `TIMESTAMP` | | |
| `updated_at` | `TIMESTAMP` | | |

**SQLModel:** `AuditInteractionFilterKeyDB` in `backend/models.py`.

#### Table 2: `audit_interaction_filter_mappings`

Resolver rules: how engines and the backend taxonomy service map facts → `interaction_filter_key`. Same row pattern as `heal_interaction_mappings`.

| Column | Type | Constraints | Description |
| --- | --- | --- | --- |
| `id` | `INTEGER` | PK | |
| `mapping_kind` | `VARCHAR(64)` | NOT NULL, indexed | See mapping kinds below |
| `source_key` | `VARCHAR(128)` | NOT NULL, indexed | e.g. `scroll_depth_tracking`, `tel`, `hero_banner` |
| `target_key` | `VARCHAR(32)` | nullable | Filter `key` from table 1 |
| `canonical_trigger` | `VARCHAR(64)` | nullable | Reserved for prefix rules (e.g. `form_tracking_`) |
| `is_active` | `BOOLEAN` | NOT NULL, default `true` | |
| `sort_order` | `INTEGER` | NOT NULL, default `0` | Priority when multiple rules could match |
| `updated_at` | `TIMESTAMP` | | |

**Unique constraint:** `(mapping_kind, source_key, target_key, canonical_trigger)` — same as heal mappings.

**SQLModel:** `AuditInteractionFilterMappingDB` in `backend/models.py`.

#### Mapping kinds (`mapping_kind`)

| `mapping_kind` | `source_key` | `target_key` | Example |
| --- | --- | --- | --- |
| `scenario_filter_key` | `scenario_id` | filter `key` | `scroll_depth_tracking` → `scroll` |
| `scenario_filter_key_prefix` | prefix | filter `key` | `form_tracking_` → `form` |
| `link_kind_filter_key` | `link_kind` | filter `key` | `tel` → `click_phone` |
| `placement_filter_key` | `placement_id` | filter `key` | `hero_banner` → `hero_banner` |
| `interaction_kind_filter_key` | `interaction_kind` | filter `key` | `popup` → `popup` |
| `filter_key_to_issue_type` | filter `key` | heal issue type | `form` → `Form` — **stored in `heal_interaction_mappings`** (see Module 2.3 §7); re-exported by filter API for admin convenience |
| `logo_home_rule` | `requires_placement_id` | `requires_nav_role` | `header_nav` + `logo_home` (composite; both columns used) |
| `default_click_filter_key` | `_default` | filter `key` | `_default` → `cta` |

Engines and `audit_interaction_taxonomy.py` call `get_audit_interaction_filters(db)` — **never** embed mapping dicts in Python/TS source.

### Seed data (idempotent bootstrap)

**File:** `backend/services/audit_interaction_filter_defaults.py`  
**Bootstrap:** `bootstrap_audit_interaction_filters(session)` in `audit_interaction_filter_service.py` — called from `main.py` on startup (same as `bootstrap_heal_interaction_mappings`).

#### Seed: 14 filter keys

```python
DEFAULT_FILTER_KEYS = [
    {"key": "popup", "label": "Pop-up interaction", "engine_gate": "cta_tracking", "detection_status": "partial", "sort_order": 1},
    {"key": "search", "label": "Search interaction", "engine_gate": "internal_search", "detection_status": "ready", "sort_order": 2},
    {"key": "click_phone", "label": "Click to phone", "engine_gate": "cta_tracking", "detection_status": "unsupported", "sort_order": 3},
    {"key": "dropdown", "label": "Dropdown menus", "engine_gate": "dropdown_probe", "detection_status": "unsupported", "sort_order": 4},
    {"key": "logo_home", "label": "Logo / Home interaction", "engine_gate": "cta_tracking", "detection_status": "partial", "sort_order": 5},
    {"key": "click_whatsapp", "label": "Click to WhatsApp", "engine_gate": "cta_tracking", "detection_status": "unsupported", "sort_order": 6},
    {"key": "form", "label": "Form interaction", "engine_gate": "form_tracking", "detection_status": "ready", "sort_order": 7},
    {"key": "text_link", "label": "Text link interaction", "engine_gate": "cta_tracking", "detection_status": "partial", "sort_order": 8},
    {"key": "hero_banner", "label": "Hero banner interaction", "engine_gate": "cta_tracking", "detection_status": "partial", "sort_order": 9},
    {"key": "hover", "label": "Hover", "engine_gate": "hover_probe", "detection_status": "partial", "sort_order": 10},
    {"key": "scroll", "label": "Scroll", "engine_gate": "scroll_depth", "detection_status": "ready", "sort_order": 11},
    {"key": "cta", "label": "CTA's", "engine_gate": "cta_tracking", "detection_status": "ready", "sort_order": 12},
    {"key": "location", "label": "Location interaction", "engine_gate": "location_probe", "detection_status": "unsupported", "sort_order": 13},
    {"key": "click_to_top", "label": "Click to top", "engine_gate": "click_to_top_probe", "detection_status": "unsupported", "sort_order": 14},
]
```

#### Seed: starter mappings (extend via admin UI)

| Kind | Examples to seed |
| --- | --- |
| `scenario_filter_key` | `scroll_depth_tracking`→`scroll`, `aep_internal_search_classified`→`search`, `button_click_tracking`→`cta`, `aep_button_click_tracking`→`cta` |
| `scenario_filter_key_prefix` | `form_tracking_`→`form` |
| `link_kind_filter_key` | `tel`→`click_phone`, `whatsapp`→`click_whatsapp`, `text_link`→`text_link`, `internal_campaign`→`text_link` |
| `placement_filter_key` | `hero_banner`→`hero_banner`, `carousel`→`hero_banner` |
| `interaction_kind_filter_key` | `popup`→`popup`, `dropdown`→`dropdown`, `location`→`location`, `click_to_top`→`click_to_top` |
| `filter_key_to_issue_type` | All 14 keys → appropriate heal issue types (Module 5) |
| `logo_home_rule` | `header_nav` + `logo_home` → `logo_home` |
| `default_click_filter_key` | `_default` → `cta` |

**Migration:** `backend/migrations/add_audit_interaction_filter_tables.py`.

### Backend service layer

| File | Responsibility |
| --- | --- |
| `backend/services/audit_interaction_filter_mappings.py` | In-memory model `AuditInteractionFilters` — `from_rows()`, `to_api_dict()`, `resolve_filter_key(scenario_id, element_metadata)` |
| `backend/services/audit_interaction_filter_service.py` | `get_audit_interaction_filters(db)`, `refresh_*`, `update_*`, `bootstrap_*`, cache invalidation |
| `backend/repositories/audit_interaction_filter_repository.py` | `load_*`, `replace_*`, `seed_default_*`, CRUD for single key/mapping rows |
| `backend/services/audit_interaction_taxonomy.py` | Calls service resolver at scenario emit time; sets `interaction_filter_key` on scenario dict |

```python
# Resolver usage at scenario emit (no hard-coded dicts)
filters = get_audit_interaction_filters(db)
scenario["interaction_filter_key"] = filters.resolve_filter_key(
    scenario_id=scenario["scenario_id"],
    element_metadata=scenario.get("element_metadata"),
)
```

### REST API

**Router:** `backend/routers/audit_interaction_filter_routes.py`  
**Prefix:** `/api/audit/interaction-filters`

#### Read (all clients)

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/interaction-filters` | Full aggregated payload (keys + all mapping kinds) — same shape as Module 2 JSON |
| `GET` | `/interaction-filters/keys` | List active filter keys only (lightweight; scope panel) |
| `GET` | `/interaction-filters/keys/{key}` | Single key + its mappings |

#### Manage (admin — authenticated)

| Method | Path | Description |
| --- | --- | --- |
| `PUT` | `/interaction-filters` | **Bulk replace** entire config (Settings page save — mirrors heal `PUT`) |
| `POST` | `/interaction-filters/keys` | **Create** new filter key |
| `PATCH` | `/interaction-filters/keys/{key}` | **Update** label, description, engine_gate, detection_status, sort_order, is_active |
| `DELETE` | `/interaction-filters/keys/{key}` | **Deactivate** key (`is_active=false`); fail if scenarios reference key unless `force=true` |
| `POST` | `/interaction-filters/mappings` | **Create** mapping row |
| `PATCH` | `/interaction-filters/mappings/{id}` | **Update** mapping |
| `DELETE` | `/interaction-filters/mappings/{id}` | **Delete** or deactivate mapping |
| `POST` | `/interaction-filters/bootstrap` | Re-seed missing defaults (idempotent; admin only) |

#### Request / response examples

**Create filter key:**

```http
POST /api/audit/interaction-filters/keys
Content-Type: application/json

{
  "key": "video",
  "label": "Video interaction",
  "engine_gate": "video_probe",
  "detection_status": "partial",
  "sort_order": 15,
  "description": "Play/pause video tracking"
}
```

**Update filter key:**

```http
PATCH /api/audit/interaction-filters/keys/click_phone
Content-Type: application/json

{
  "detection_status": "ready",
  "description": "Enabled after P3 tel probe shipped"
}
```

**Add scenario mapping (no code deploy):**

```http
POST /api/audit/interaction-filters/mappings
Content-Type: application/json

{
  "mapping_kind": "scenario_filter_key",
  "source_key": "click_to_phone_tracking",
  "target_key": "click_phone",
  "is_active": true,
  "sort_order": 0
}
```

**Bulk save from Settings UI:**

```http
PUT /api/audit/interaction-filters
Content-Type: application/json

{
  "filter_keys": [ ... ],
  "scenario_filter_key": { ... },
  "link_kind_filter_key": { ... }
}
```

### Frontend integration

| File | Responsibility |
| --- | --- |
| `frontend/lib/audit-interaction-filter-config.ts` | Cache, `ensureAuditInteractionFiltersLoaded()`, `fetch/save` API — mirror `heal-interaction-config.ts` |
| `frontend/lib/audit-interaction-filter-taxonomy.ts` | Thin helpers: `getFilterKeyLabel(key)`, `getActiveFilterKeys()` — read from loaded config only |
| `frontend/components/audit-interaction-filters-settings.tsx` | **Admin UI:** CRUD for keys + mappings (new section on Settings page) |
| `frontend/app/settings/page.tsx` | Mount `<AuditInteractionFiltersSettings />` below heal mappings |
| `frontend/components/audit-results-filters-panel.tsx` | Chips from `getActiveFilterKeys()` — not hard-coded list |
| `frontend/components/audit-results-real.tsx` | `ensureAuditInteractionFiltersLoaded()` on mount (with heal mappings) |

#### Admin UI operations (`audit-interaction-filters-settings.tsx`)

| Section | Admin can |
| --- | --- |
| **Filter keys** | Add key, edit label/description/engine_gate/detection_status, reorder (`sort_order`), deactivate |
| **Scenario mappings** | Add/remove `scenario_id` → key; add prefix rules |
| **Link / placement / kind mappings** | Edit resolver tables |
| **Heal bridge** | Edit `filter_key_to_issue_type` rows |
| **Bootstrap** | Button: “Restore default 14 keys” (idempotent seed) |
| **Save** | `PUT` full payload or per-row `PATCH` |

### Runtime load flow

```mermaid
sequenceDiagram
    participant App as Frontend app
    participant API as GET /interaction-filters
    participant DB as audit_interaction_filter_*
    participant Engine as Audit engine

    App->>API: ensureAuditInteractionFiltersLoaded()
    API->>DB: load keys + mappings
    DB-->>API: rows
    API-->>App: aggregated JSON cache

    Note over Engine: On audit run
    Engine->>DB: get_audit_interaction_filters(db)
    Engine->>Engine: resolve_filter_key per scenario
    Engine->>DB: persist scenario.interaction_filter_key
```

**Cache invalidation:** Any `POST/PATCH/DELETE/PUT` on filter routes calls `invalidate_audit_interaction_filters_cache()` — next read refreshes from DB.

### Validation rules

| Rule | Enforcement |
| --- | --- |
| `key` slug | Lowercase `[a-z0-9_]` only; unique |
| `target_key` on mappings | Must reference an existing active key in `audit_interaction_filter_keys` |
| `interaction_scope` on audit start | Each value must match an active key |
| Deactivate key | Blocked if `is_active` scenarios exist with that key unless admin confirms |
| Minimum keys | Bootstrap always ensures 14 default keys exist; admin may add more (e.g. `video`) |

### What stays out of the database

| Item | Storage |
| --- | --- |
| Per-project probe selectors (`location_controls`, etc.) | Project settings table (Module 2) |
| Define Goals metrics | Project `complete-details` payload |
| Scenario result rows | `analytics_presence_scenarios` — stores resolved `interaction_filter_key` per row (Module 2.1) |

### Files to add (implementation checklist)

| Layer | File |
| --- | --- |
| Models | `backend/models.py` — `AuditInteractionFilterKeyDB`, `AuditInteractionFilterMappingDB` |
| Defaults | `backend/services/audit_interaction_filter_defaults.py` |
| Service | `backend/services/audit_interaction_filter_service.py`, `audit_interaction_filter_mappings.py` |
| Repository | `backend/repositories/audit_interaction_filter_repository.py` |
| Routes | `backend/routers/audit_interaction_filter_routes.py` |
| Migration | `backend/migrations/add_audit_interaction_filter_tables.py` |
| Taxonomy resolver | `backend/services/audit_interaction_taxonomy.py` |
| Frontend config | `frontend/lib/audit-interaction-filter-config.ts` |
| Frontend taxonomy helpers | `frontend/lib/audit-interaction-filter-taxonomy.ts` |
| Admin UI | `frontend/components/audit-interaction-filters-settings.tsx` |
| Tests | `backend/tests/test_audit_interaction_filter_config.py`, `frontend/tests/lib/audit-interaction-filter-config.test.ts` |

---

## Module 2.1: Persistence contract

### Problem today

`AnalyticsPresenceScenarioDB` persists only: `scenario_id`, `scenario_title`, `status`, `evidence`, `details`, `recommendation`, `source_url`. Engines emit fields that are **dropped at save**:

| Field emitted by engines | Persisted today? | Impact |
| --- | --- | --- |
| `ui_details` | **No** | UI re-parses `details` after reload |
| `category` | **No** | Frontend re-derives via `mapScenarioToCategory` (string matching) |
| `interaction_filter_key` | **No** | Cannot filter instance-agnostically |
| `placement_id`, `link_kind`, etc. | **No** (only in evidence prose) | Forces evidence string parsing |

Evidence items are truncated at **2000 characters** per line in `comprehensive_category_validator.py`, which can strip per-CTA metadata from aggregate `button_click_tracking` rows.

### Target schema

Add columns to `analytics_presence_scenarios` (and mirror in API types):

| Column | Type | Required | Notes |
| --- | --- | --- | --- |
| `interaction_filter_key` | `VARCHAR(32)` nullable | Per interaction row | `null` = unclassified |
| `category` | `VARCHAR(128)` | Yes | Engine-set audit category; replaces `mapScenarioToCategory` |
| `ui_details` | `TEXT` nullable | No | Short UI copy for Detail column |
| `element_metadata` | `JSON` nullable | No | `{ placement_id, link_kind, interaction_kind, nav_role, popup_detected, … }` |

**Rejected transport:** Do not encode filter keys in evidence prefixes (e.g. `[filter_key:form]`). That reintroduces evidence parsing and conflicts with Module 0.

### API type (`frontend/lib/audit-api.ts`)

```ts
export interface AnalyticsPresenceScenario {
  // ...existing fields...
  interaction_filter_key?: string | null
  category?: string
  ui_details?: string
  element_metadata?: Record<string, unknown>
}
```

---

## Module 2.3: Database storage contract (complete)

All persistence for the interaction-scope audit flow. **Filtering must read from the database** (`interaction_filter_key` on scenario rows), not regex on evidence strings.

### Overview — seven storage areas

| # | Table | Purpose | Phase |
| --- | --- | --- | --- |
| 1 | `audit_interaction_filter_keys` | Master list of 14 interaction types | P1 — **required** |
| 2 | `audit_interaction_filter_mappings` | Resolver: scenario / link_kind / placement → filter key | P1 — **required** |
| 3 | `analytics_presence_audits.interaction_scope` | User's selection at audit start | P2 — **required** |
| 4 | `analytics_presence_scenarios.*` | Classification on every finding | P1 — **required** |
| 5 | `audit_schedules.interaction_scope` | Scheduled / recurring run configuration | P2 |
| 6 | `analytics_presence_audits.technical_details` | Execution progress metadata (`ran_engines`, `skipped_engines`) | P2 |
| 7 | `heal_interaction_mappings` | Bridge filter key → heal issue type | P1 |

### Minimum required DB changes (v1)

These five are **required** before the interaction-scope system works end-to-end:

```text
1. audit_interaction_filter_keys          (new table)
2. audit_interaction_filter_mappings      (new table)
3. analytics_presence_audits.interaction_scope   (new JSON column)
4. analytics_presence_scenarios.interaction_filter_key   (new column)
5. analytics_presence_scenarios.element_metadata         (new JSON column)
```

`category` and `ui_details` on scenarios, `audit_schedules.interaction_scope`, and progress metadata can follow in the same migration batch or shortly after — but **filtering and scoped heal require items 1–5**.

---

### 1. Interaction filter master table

**Table:** `audit_interaction_filter_keys` (new)

| Column | Type | Notes |
| --- | --- | --- |
| `id` | INTEGER PK | |
| `key` | VARCHAR(32) UNIQUE | Stable slug — referenced by scenarios and `interaction_scope` |
| `label` | VARCHAR(128) | UI chip label |
| `description` | TEXT | Admin help / empty-state copy |
| `engine_gate` | VARCHAR(64) | Engine gate id for pre-audit scope (Module 4) |
| `detection_status` | VARCHAR(16) | `ready` \| `partial` \| `unsupported` |
| `is_active` | BOOLEAN | Soft delete |
| `sort_order` | INTEGER | Chip order in scope panel |
| `created_at` | TIMESTAMP | |
| `updated_at` | TIMESTAMP | |

**Seed keys (14 rows):**

```text
form, scroll, cta, search, popup, click_phone, click_whatsapp,
dropdown, logo_home, hero_banner, text_link, hover, location, click_to_top
```

Full column spec and bootstrap: [Module 2.2](#module-22-database-filter-registry--crud).

---

### 2. Interaction mapping table

**Table:** `audit_interaction_filter_mappings` (new)

Resolver rules: map engine facts → `interaction_filter_key`.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | INTEGER PK | |
| `mapping_kind` | VARCHAR(64) | See kinds in Module 2.2 |
| `source_key` | VARCHAR(128) | e.g. `scroll_depth_tracking`, `tel`, `hero_banner` |
| `target_key` | VARCHAR(32) | Filter key from table 1 |
| `canonical_trigger` | VARCHAR(64) | Prefix rules (e.g. `form_tracking_`) |
| `is_active` | BOOLEAN | |
| `sort_order` | INTEGER | Match priority |
| `updated_at` | TIMESTAMP | |

**Example mappings:**

```text
scroll_depth_tracking        → scroll
button_click_tracking        → cta
aep_internal_search_classified → search
tel                          → click_phone
whatsapp                     → click_whatsapp
hero_banner                  → hero_banner
popup                        → popup
dropdown                     → dropdown
```

---

### 3. Audit run table — store user selection

**Table:** `analytics_presence_audits` (existing — add column)

```sql
ALTER TABLE analytics_presence_audits
  ADD COLUMN interaction_scope JSON NULL;
```

Optional companion columns (P2):

```sql
ADD COLUMN show_infrastructure_issues BOOLEAN NOT NULL DEFAULT TRUE;
```

**Example value:**

```json
["form", "scroll", "cta"]
```

**Why a dedicated column (not only `technical_details`):**

| Without `interaction_scope` column | Impact |
| --- | --- |
| Resume in-progress audit | Cannot restore scope after navigation |
| Re-audit | Cannot pre-fill interaction picker |
| Scheduled audit | Cannot copy configuration into each run |
| Results reload | Cannot show “Showing Results For: …” from audit API |
| Heal scope | Cannot enforce `interaction_filter_key IN scope` on historical audits |

**Write:** Set on audit create in `comprehensive_audit_service.py` from `AnalyticsPresenceAuditRequest.interaction_scope`.

**Read:** Include in `_analytics_presence_audit_response` and `AnalyticsPresenceAudit` schema; results page and re-audit flows read this field first.

**SQLModel:**

```python
# AnalyticsPresenceAuditDB — add to models.py
interaction_scope: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
show_infrastructure_issues: bool = Field(default=True)
```

---

### 4. Audit scenario table — classification on every finding

**Table:** `analytics_presence_scenarios` (existing — add columns)

```sql
ALTER TABLE analytics_presence_scenarios
  ADD COLUMN interaction_filter_key VARCHAR(32) NULL,
  ADD COLUMN category VARCHAR(128) NULL,
  ADD COLUMN ui_details TEXT NULL,
  ADD COLUMN element_metadata JSON NULL;
```

**This is the most important table for filtering** — the results UI and export must filter on `interaction_filter_key` from the DB, not `deriveInteractionType` regex.

**Example rows:**

```json
{
  "scenario_id": "form_tracking_1_formStart",
  "interaction_filter_key": "form"
}
```

```json
{
  "scenario_id": "cta_interaction_3",
  "interaction_filter_key": "hero_banner",
  "element_metadata": {
    "placement_id": "hero_banner",
    "link_kind": "text_link"
  }
}
```

**Write:** `comprehensive_category_validator.py` persists all four fields when saving scenario results; `audit_interaction_taxonomy.py` sets `interaction_filter_key` before save.

Full contract: [Module 2.1](#module-2-1-persistence-contract).

---

### 5. Scheduled audit table

**Table:** `audit_schedules` (existing — add column)

```sql
ALTER TABLE audit_schedules
  ADD COLUMN interaction_scope JSON NULL;
```

**Example:**

```json
["form", "search"]
```

**Write:** `AuditScheduleCreate` / `AuditScheduleUpdate` accept `interaction_scope`; scheduler copies it into each `analytics_presence_audits` row at run time.

**SQLModel:**

```python
# AuditScheduleDB — add to models.py
interaction_scope: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
```

---

### 6. Audit progress metadata

**Table:** `analytics_presence_audits.technical_details` (existing JSON column — extend shape)

Store execution metadata alongside the audit record. Updated during the run; returned in status / WebSocket payloads.

```json
{
  "interaction_scope": ["form", "scroll"],
  "ran_engines": ["form_tracking", "scroll_depth"],
  "skipped_engines": ["cta_tracking", "internal_search"],
  "current_engine_gate": "form_tracking",
  "current_activity": "Form tracking analysis"
}
```

| Field | Source of truth | Notes |
| --- | --- | --- |
| `interaction_scope` | **`analytics_presence_audits.interaction_scope` column** | Duplicated in `technical_details` during run for convenience; column wins on read after complete |
| `ran_engines` / `skipped_engines` | `technical_details` only | Drives audit-loading UI; audit history / troubleshooting |

---

### 7. Heal mapping table (existing — extend)

**Table:** `heal_interaction_mappings` (existing)

Add mapping kind **`filter_key_to_issue_type`** to bridge the 14 filter keys to coarse heal issue types.

| `mapping_kind` | `source_key` | `target_key` | Example |
| --- | --- | --- | --- |
| `filter_key_to_issue_type` | filter key | heal issue type | `form` → `Form` |
| `filter_key_to_issue_type` | `scroll` | `Scroll depth` | |
| `filter_key_to_issue_type` | `search` | `Internal search` | |
| `filter_key_to_issue_type` | `cta` | `Button / CTA` | |
| `filter_key_to_issue_type` | `hero_banner` | `Button / CTA` | |
| `filter_key_to_issue_type` | `text_link` | `Button / CTA` | |

**Bootstrap:** Extend `default_heal_interaction_mapping_rows()` in `heal_interaction_defaults.py` with one row per filter key.

**Read:** `heal_interaction_config_service.py` loads these rows; `collectIssueTypesFromHealContext` uses `filter_key_to_issue_type` after resolving row `interaction_filter_key`.

---

### Migration files (target)

| Migration | Changes |
| --- | --- |
| `add_audit_interaction_filter_tables.py` | Tables 1 + 2 + bootstrap seed |
| `add_scenario_classification_columns.py` | Table 4 columns on `analytics_presence_scenarios` |
| `add_interaction_scope_to_audits.py` | Table 3 column on `analytics_presence_audits` |
| `add_interaction_scope_to_schedules.py` | Table 5 column on `audit_schedules` |
| `add_heal_filter_key_mappings.py` | Table 7 seed rows in `heal_interaction_mappings` |

Migrations 1, 3, and 4 (scenario columns + audit scope) can ship as a single migration for v1 if preferred.

### Data flow summary

```mermaid
flowchart LR
    Keys[audit_interaction_filter_keys] --> Mappings[audit_interaction_filter_mappings]
    Mappings --> Resolver[audit_interaction_taxonomy]
    Resolver --> Scenarios[analytics_presence_scenarios.interaction_filter_key]
    Scope[analytics_presence_audits.interaction_scope] --> Engine[Engine gates]
    Scope --> Results[Results filter + heal scope]
    Scenarios --> Results
    Schedule[audit_schedules.interaction_scope] --> Scope
    HealMap[heal_interaction_mappings filter_key_to_issue_type] --> Heal[Auto Heal deploy]
    Scenarios --> Heal
```

---

## Module 3: Results filter pipeline

### Functionality flow

```mermaid
sequenceDiagram
    participant UI as audit-results-real
    participant Panel as filters-panel
    participant Build as buildUrlGroupTableRows
    participant Filter as filterAuditTableRows

    UI->>Build: urlGroup + johariFilter + goalMetrics
    Build->>Build: iterationMatchesJohariFilter
    Build->>Build: enrichAuditRow (display columns)
    UI->>Panel: render scope chips
    Panel->>UI: interactionTypes[] selected
    UI->>Filter: rows + filters.interactionTypes
    Filter->>Filter: row.interaction_filter_key in scope?
    Filter->>UI: visible rows
```

### Operations

| Step | Function | Input | Output |
| --- | --- | --- | --- |
| 1 | `buildUrlGroupTableRows` | Raw audit categories/iterations | `AuditTableRow[]` with display fields |
| 2 | Johari gate | `johariFilter` | Excludes `INFO` rows before interaction filter |
| 3 | Scope gate | `interactionTypes.length > 0 \|\| showAllInteractions` | Blocks table render when empty |
| 4 | `rowMatchesAuditResultsFilters` | `interaction_filter_key` vs selected keys | Boolean match |
| 5 | sessionStorage | `audit_interaction_scope_{projectId}` | Restores last scope on return |

### Configuration

```ts
// Target shape — audit-results-filters.ts
export type AuditResultsRowFilters = {
  interactionTypes: AuditInteractionFilterKey[]  // replaces interactionType: string
  healStatus: string
  healUser: string
  issueType: string
  healFrom: string
  healTo: string
  searchText: string
}
```

### Backend handling

- API returns `interaction_filter_key` on each scenario iteration (persisted column — see Module 2.1).
- `buildUrlGroupTableRows` copies `interaction_filter_key` onto `AuditTableRow`; filter compares keys, not `deriveInteractionType` output.
- **Aggregate row splitting:** `processAggregatedScenario` in `audit-results-real.tsx` splits `button_click_tracking` into per-interaction sub-rows client-side today. After P2, backend emits one scenario per CTA each with its own `interaction_filter_key`; client split becomes optional.

### Taxonomy-driven scope panel

| Current (`collectInteractionTypes`) | Target |
| --- | --- |
| Options = distinct `row.interactionType` from current audit | Options = all 14 keys from `GET /api/audit/interaction-filter-config` |
| Missing types invisible in dropdown | Every chip visible; `supported: false` or count `0` with explicit empty-state copy |

### Real-time usage example

**User action:** Select `Form` + `Scroll` on results page for project `42`.

```json
{
  "sessionStorage": {
    "audit_interaction_scope_42": ["form", "scroll"]
  },
  "visible_rows": [
    { "scenario_id": "form_tracking_1_formStart", "interaction_filter_key": "form", "status": "FAIL" },
    { "scenario_id": "scroll_depth_tracking", "interaction_filter_key": "scroll", "status": "WARN" }
  ],
  "hidden_rows": [
    { "scenario_id": "button_click_tracking", "interaction_filter_key": "cta" }
  ],
  "ui_message": "Showing 2 of 14 issues (Form, Scroll selected)"
}
```

---

## Module 3.1: Heal selection wiring

### Critical bug today

The results table respects `rowFilters` via `filterAuditTableRows`, but **heal selection does not**:

```text
healableIssueEntries = collectHealableIssueEntries(urlGroups, johariFilter)
  → does NOT pass rowFilters or interaction_filter_key
selectAllHealableIssues → selects all healable rows, not scoped rows
```

**Risk (must fix in P0):** User selects Form only at diagnosis → clicks Auto Heal → CTA issues get healed. Auto Heal must only process rows where `interaction_filter_key IN selected_scope` (from active `rowFilters.interactionTypes` or audit record `interaction_scope`).

**File:** `frontend/components/audit-results-real.tsx` (L2193–2293).

### Required fix (P0 — before or with P1)

```mermaid
flowchart TD
    A[urlGroups] --> B[buildUrlGroupTableRows per URL]
    B --> C[filterAuditTableRows with rowFilters]
    C --> D[healable rows = FAIL/WARN/ORPHAN in filtered set]
    D --> E[selectAllHealableIssues / Auto Heal All]
```

| Function | Change |
| --- | --- |
| `collectHealableIssueEntries` | Accept `rowFilters` + `goalMetrics` + `auditType`; intersect with `filterAuditTableRows` output |
| `selectableForAutoHealEntries` | Depend on `rowFilters.interactionTypes` |
| `collectIssueTypesFromHealContext` | Called only with `scenario_ids` from **scoped** selection |
| `audit-adobe-heal-validation.ts` | Replace `deriveInteractionType` checks with `interaction_filter_key` where applicable |

### Real-time usage example

**User:** Filters to `form` only, clicks Select All.

```json
{
  "rowFilters": { "interactionTypes": ["form"] },
  "selected_for_heal": [
    { "scenario_id": "form_tracking_1_formStart", "interaction_filter_key": "form" }
  ],
  "excluded_despite_visible_in_unfiltered_audit": [
    { "scenario_id": "button_click_tracking", "interaction_filter_key": "cta" }
  ]
}
```

---

## Module 4: Pre-audit interaction scope

### Functionality flow

```mermaid
flowchart LR
    A[AuditDepthDialog] --> B[User selects interaction_scope]
    B --> C[POST AnalyticsPresenceAuditRequest]
    C --> D[run_audit_background]
    D --> E[ComprehensiveAuditService]
    E --> F{audit_type}
    F -->|launch or gtm| G[AdvancedAnalyticsAuditEngine.audit_url]
    F -->|aep_websdk| H[AepWebSdkAuditEngine.run]
    G --> I{engine_gate in scope?}
    H --> I
    I -->|Yes| J[Run probe]
    I -->|No| K[Skip — log skipped_engines]
```

### Operations

| `interaction_scope` value | Engine behavior |
| --- | --- |
| `null` / omitted | Run all engines (current behavior) |
| `["form", "scroll"]` | Only `_run_form_tracking_analysis` and `_run_scroll_depth_analysis` |
| `["cta", "hero_banner", …]` | CTA loop runs; candidates filtered by emitted `link_kind` / `placement_id` before click |

### Configuration

```python
# schemas.py — AnalyticsPresenceAuditRequest
interaction_scope: Optional[List[str]] = Field(
    None,
    description="Subset of interaction_filter_key values; omit to run all checks",
)
show_infrastructure_issues: bool = Field(
    True,
    description="When false, infrastructure/Page Load rows are hidden in results (probes still run)",
)
```

### Engine gate table

| Filter key | Engine gate id | Entry point |
| --- | --- | --- |
| `form` | `form_tracking` | `_run_form_tracking_analysis` |
| `scroll` | `scroll_depth` | `_run_scroll_depth_analysis` |
| `search` | `internal_search` | `_try_internal_search` (AEP), GTM search path |
| `cta`, `hero_banner`, `text_link`, `click_phone`, `click_whatsapp`, `logo_home` | `cta_tracking` | CTA candidate loop |
| `hover` | `hover_probe` | New hover pass |
| `popup` | `cta_tracking` | Popup detection path in CTA click |
| `dropdown` | `dropdown_probe` | New module |
| `location` | `location_probe` | New module |
| `click_to_top` | `click_to_top_probe` | New module |

### Real-time usage example

**Request:**

```http
POST /api/analytics-presence-audit
Content-Type: application/json

{
  "project_id": 42,
  "urls": ["https://example.com/contact"],
  "audit_type": "gtm",
  "interaction_scope": ["form"]
}
```

**Response metadata (in progress / complete):**

```json
{
  "skipped_engines": ["scroll_depth", "cta_tracking", "internal_search"],
  "ran_engines": ["form_tracking"],
  "interaction_scope": ["form"]
}
```

### Scheduled audits

`audit_schedules.interaction_scope` (JSON column) stores the recurring configuration. API types `AuditSchedule` / `AuditScheduleCreate` / `AuditScheduleUpdate` (`frontend/lib/audit-api.ts`, `backend/schemas.py`) must accept optional `interaction_scope: string[]`. Each scheduled run copies scope into the new `analytics_presence_audits.interaction_scope` row.

See [Module 2.3 §5](#module-2-3-database-storage-contract-complete).

---

## Module 4.1: Diagnosis selection & execution UX

Interaction scope must be chosen **during diagnosis setup on the audit dashboard** — not only as a post-hoc filter on the results page. The user selects **GTM or Adobe (or AEP)**, then **which interaction types to diagnose**; the backend runs **only** those probes and the UI reflects that scope through execution and results.

### Current diagnosis flow (as-is)

| Step | Screen / component | What happens today |
| --- | --- | --- |
| 1 | `audit-dashboard.tsx` | User clicks Run / Diagnose on a project |
| 2 | `launcher-choice-dialog.tsx` | If both GTM + Adobe detected → user picks platform |
| 3 | `audit-depth-dialog.tsx` | User picks **Audit Type** (Adobe Launch / AEP / GTM) + **Depth** |
| 4 | `audit/page.tsx` → `doRunAudit` | `POST` audit with `project_id`, `url`, `audit_depth`, `audit_type` — **no `interaction_scope`** |
| 5 | `audit-loading.tsx` | Progress for full audit (all engines) |
| 6 | `audit-results-real.tsx` | All scenarios; optional post-hoc interaction filter |

**Gap:** Steps 3–5 do not ask for or display interaction types. All engines run regardless of user intent.

### Target diagnosis flow (wizard order)

Enterprise-grade flow — platform → interactions → depth → **review summary** → start:

```text
1. Select Platform        GTM / Adobe Launch / AEP
2. Select Interaction Types   Form, CTA, Scroll, Search, … (multi-select, required)
3. Select Audit Depth     Basic / Standard / Comprehensive
4. Review Summary         Platform, interactions, estimated checks & duration, infrastructure toggle
5. Start Audit
6. Audit Execution        Selected / Running / Skipped engines + progress
7. Results                Auto-filtered to same scope; heal respects scope
```

```mermaid
flowchart TD
    A[Audit Dashboard — Run diagnosis] --> B{Both GTM and Adobe?}
    B -->|Yes| C[LauncherChoiceDialog — pick GTM or Adobe]
    B -->|No| D[Platform resolved]
    C --> D
    D --> E[AuditDepthDialog — Step 1: confirm platform]
    E --> F[AuditDepthDialog — Step 2: Interaction types multi-select]
    F --> G{At least one type selected?}
    G -->|No| H[Block Next — validation message]
    G -->|Yes| I[AuditDepthDialog — Step 3: Depth]
    I --> R[AuditDepthDialog — Step 4: Review summary + cost estimate]
    R --> J[doRunAudit with interaction_scope + show_infrastructure]
    J --> K[AuditLoading — scoped execution UI]
    K --> L[Results — scoped scenarios + matching filter state + scope banner]
```

### Place 1 — Diagnosis selection screen

**Where:** Extend **`audit-depth-dialog.tsx`** (and mirror in **`url-list-audit-dialog.tsx`** for URL-list re-audits) immediately **after** the user selects GTM, Adobe Launch, or AEP.

**UI requirements**

| Requirement | Detail |
| --- | --- |
| Data source | Load active keys from `GET /api/audit/interaction-filters` via `ensureAuditInteractionFiltersLoaded()` (Module 2.2) |
| Control | Multi-select chip group (or checkbox list) — all 14 keys from DB, ordered by `sort_order` |
| Selection | **One or more required** before “Start Audit” is enabled |
| Labels | `label` from DB; show `detection_status` badge (`ready` / `partial` / `unsupported`) |
| Select all | Optional “Select all” / “Clear all” for the list |
| Persistence | Store last selection per project: `audit_interaction_scope_{projectId}` in `sessionStorage` |
| API payload | Pass selected keys as `interaction_scope: string[]` on audit start |

**Component contract change**

```ts
// audit-depth-dialog.tsx — today
onConfirm: (depth: string, auditType: string) => void

// target
onConfirm: (
  depth: string,
  auditType: string,
  interactionScope: string[],
  showInfrastructureIssues: boolean
) => void
```

**`audit/page.tsx` — `doRunAudit` payload**

```ts
await AuditApiService.runAnalyticsPresenceAudit({
  project_id: selectedProject.id,
  url: auditUrl,
  audit_depth: cleanDepth,
  audit_type: cleanAuditType,
  interaction_scope: interactionScope,
  show_infrastructure_issues: showInfrastructureIssues,
})
```

**`launcher-choice-dialog.tsx`:** No interaction picker here — platform only. Interaction selection happens in the next dialog after platform is known (engine gates may differ by `audit_type`).

**Validation**

| Rule | Behavior |
| --- | --- |
| Empty selection | Disable “Start Audit”; show “Select at least one interaction type” |
| Unknown key | Frontend only offers keys from API |
| Unsupported key selected | Allow selection; engine may produce zero scenarios; show `detection_status` hint |

### Place 1b — Review summary & estimated audit cost (before Start)

**Where:** Final step inside **`audit-depth-dialog.tsx`** (Step 4), after platform, interaction types, and depth are chosen.

**UI — review summary**

```text
Platform: Adobe Launch
Interactions: Form, CTA, Scroll
Depth: Standard (25 pages)

Selected:
✓ Form
✓ Scroll
✓ CTA

Estimated Checks: 37
Estimated Duration: ~3 min

☑ Show Infrastructure Issues
```

| Field | Source | Notes |
| --- | --- | --- |
| Platform | Selected `audit_type` | Display label (Adobe Launch / GTM / AEP Web SDK) |
| Interactions | `interactionScope` chip labels | Comma-separated summary line |
| Depth | `audit_depth` | Map to Basic / Standard / Comprehensive labels |
| Estimated checks | `estimateAuditCost(...)` | Sum of per-engine check counts for selected keys × page budget from depth |
| Estimated duration | `estimateAuditCost(...)` | Derived from historical p50 per engine gate + depth page count; show range when uncertain |
| Infrastructure toggle | `showInfrastructureIssues` | Default **on** — see [Module 23](#module-23-out-of-scope-rows) |

**Cost estimation contract**

```ts
// frontend/lib/audit-cost-estimate.ts (new)
interface AuditCostEstimate {
  estimatedChecks: number
  estimatedDurationSeconds: number
  estimatedDurationLabel: string  // e.g. "~3 min"
  enginesInScope: string[]        // engine_gate ids that will run
  enginesSkipped: string[]          // engine_gate ids not in interaction_scope
}

function estimateAuditCost(
  auditType: string,
  auditDepth: string,
  interactionScope: string[],
  filterConfig: AuditInteractionFilterConfig
): AuditCostEstimate
```

| Input | How it affects estimate |
| --- | --- |
| `interaction_scope` | Only count checks for engines whose `engine_gate` maps to a selected key |
| `audit_depth` | Page budget (`single` = 1, `25` = 25, `all` = site cap) multiplies crawl + per-page probes |
| `audit_type` | Adobe vs GTM vs AEP may use different per-engine weights from config |
| Infrastructure toggle | Does **not** add engine runs — infrastructure probes always execute; toggle only affects **results visibility** |

Per-key weights live in `audit_interaction_filter_keys` (optional columns `estimated_checks_per_page`, `estimated_seconds_per_page`) so admins can tune without redeploy. Bootstrap seeds conservative defaults.

**Start Audit** is enabled only when review step is shown and at least one interaction type is selected.

### Place 1c — Persist scope on the audit record (not session only)

`interaction_scope` must be stored on the **audit record** as a **dedicated JSON column** so re-audit, scheduled audits, and historical results reload the same configuration.

**Persist on audit create** (`comprehensive_audit_service.py` → `analytics_presence_audits.interaction_scope`):

```json
["form", "scroll", "cta"]
```

**Companion fields** (same row):

| Column / field | Example |
| --- | --- |
| `interaction_scope` | `["form", "scroll", "cta"]` |
| `show_infrastructure_issues` | `true` |
| `technical_details` (during run) | `{ "ran_engines": [...], "skipped_engines": [...], "current_engine_gate": "form_tracking" }` |

Full schema: [Module 2.3](#module-2-3-database-storage-contract-complete).

| Consumer | Behavior |
| --- | --- |
| Re-audit / URL-list audit | Pre-fill interaction picker from last audit's `interaction_scope` for the project |
| Scheduled audits | `AuditSchedule.interaction_scope` copied into each run's audit record |
| Results reload | Read `interaction_scope` from completed audit API — do not rely on `sessionStorage` alone |
| Export / dashboard | Include scope in audit metadata summary |

`sessionStorage` (`audit_interaction_scope_{projectId}`, `active-audit-session.ts`) remains for in-flight navigation; **audit record is source of truth** after completion.

### Place 2 — Audit execution screen

**Where:** **`audit-loading.tsx`** (`view === "loading"` in `audit/page.tsx`) while diagnosis is **In Progress**.

**UI requirements**

| Area | Behavior |
| --- | --- |
| **Platform + scope header** | `Platform: Adobe` + selected interaction chips |
| **Running / Skipped sections** | Three explicit blocks — user always knows what was selected, what is active, what was intentionally skipped |
| **Progress phases** | Step list or log sections **only for engines in `ran_engines`** |
| **WebSocket / poll metadata** | Backend includes `interaction_scope`, `ran_engines`, `skipped_engines`, optional `current_engine_gate` in status payload |
| **URL progress** | Existing URL counters unchanged; optional per-engine sub-progress when `current_engine_gate` is set |
| **Live results link** | `audit-results-real.tsx` with `isLive=true` shows **only in-scope** scenarios |

**Execution screen layout (target)**

```text
Platform: Adobe

Selected Interactions:
✓ Form
✓ CTA
✓ Scroll

Running:
✓ Form Tracking Analysis
✓ Scroll Depth Analysis
⏳ CTA Tracking Analysis

Skipped:
✗ Search
✗ Dropdown
✗ Location
```

**Session carry-over**

Save on audit start (`audit/page.tsx`):

```ts
saveActiveAuditSession({
  auditSessionId,
  auditType,
  interactionScope,  // NEW
  // ...existing fields
})
```

Read in `audit-loading.tsx` and `audit-results-real.tsx` to drive scoped UI without re-prompting.

**Progress log examples (scoped)**

```text
Diagnosis scope: Form interaction, Scroll, CTA's
Skipped: internal_search, dropdown_probe, location_probe (not in scope)
Running: form_tracking on https://example.com/contact ...
Running: scroll_depth on https://example.com/contact ...
Running: cta_tracking on https://example.com/contact ...
```

**Backend progress fields** (extend audit status / `technical_details`):

```json
{
  "interaction_scope": ["form", "scroll", "cta"],
  "ran_engines": ["form_tracking", "scroll_depth", "cta_tracking"],
  "skipped_engines": ["internal_search", "dropdown_probe"],
  "current_engine_gate": "form_tracking",
  "current_activity": "Form tracking analysis"
}
```

### Results alignment after execution

When the user lands on Review findings (during or after run):

| Behavior | Detail |
| --- | --- |
| Scope banner | Persistent header: **“Showing Results For: Form, Scroll, CTA”** — labels from audit record `interaction_scope`; user does not re-select |
| Default filter | Pre-apply `interactionTypes` = same keys as `interaction_scope` from diagnosis / audit record |
| Rows shown | Only scenarios with `interaction_filter_key` in scope (out-of-scope interaction rows hidden) |
| Infrastructure | Page Load / tag presence rows shown when `show_infrastructure_issues: true` on audit record (default on); hidden when off — see Module 23 |
| Heal | **Critical:** Select All / Auto Heal operate only on rows where `interaction_filter_key IN interaction_scope` (Module 3.1, P0) |
| Re-open later | Reloading a completed audit restores filter state from stored `interaction_scope`, not empty “Show all” |

### File touchpoints (implementation)

| File | Change |
| --- | --- |
| `frontend/components/audit-depth-dialog.tsx` | 4-step wizard: platform → interactions → depth → review summary + cost estimate; extend `onConfirm` |
| `frontend/lib/audit-cost-estimate.ts` | `estimateAuditCost` from scope + depth + filter config |
| `frontend/components/url-list-audit-dialog.tsx` | Same interaction picker for URL-list audits |
| `frontend/components/launcher-choice-dialog.tsx` | Unchanged (platform only); passes through to depth dialog |
| `frontend/app/audit/page.tsx` | `handleDepthConfirm`, `doRunAudit`, `doRunUrlListAudit` — pass `interaction_scope`; persist on session |
| `frontend/app/audit/environments/page.tsx` | Same pattern if environment audits use depth dialog |
| `frontend/components/audit-loading.tsx` | Scope chips, filtered progress, read session `interactionScope` |
| `frontend/lib/active-audit-session.ts` | Store / read `interactionScope` |
| `frontend/lib/audit-api.ts` | `runAnalyticsPresenceAudit` request type + `technical_details` response fields |
| `backend/schemas.py` | `interaction_scope` on request; scope metadata on status response |
| `backend/services/comprehensive_audit_service.py` | Persist `interaction_scope` column + progress in `technical_details` |
| `backend/routers/base_routes.py` | Validate scope keys against DB |

### User journey summary

| Phase | User sees | System does |
| --- | --- | --- |
| **Diagnosis selection** | GTM/Adobe → interactions → depth → review summary (cost + infrastructure toggle) → Start | Sends `interaction_scope` + `show_infrastructure_issues`; persists on audit record |
| **Execution** | Selected / Running / Skipped sections; progress for in-scope probes only | Skips non-selected engines; logs `skipped_engines` |
| **Results** | “Showing Results For: …” banner; issues for selected types only | Filter state from audit record; heal scoped |

### Acceptance (Module 4.1)

1. User cannot start diagnosis without selecting at least one interaction type.
2. Review summary shows platform, interactions, estimated checks, and estimated duration before Start.
3. `interaction_scope` and `show_infrastructure_issues` are persisted on the audit record and returned by the audit API.
4. Selecting only `form` + `scroll` does not run CTA, search, or other out-of-scope engines.
5. Execution screen shows Selected / Running / Skipped interaction and engine labels for the full run.
6. Progress activity text references only in-scope engine gates.
7. Results page shows scope banner and defaults to the same `interaction_scope` from diagnosis (no re-selection).
8. Re-audit and scheduled audits pre-fill from stored `interaction_scope`.
9. URL-list audits use the same wizard and persistence.
10. With scope `["form"]` only, Auto Heal / Select All never includes rows where `interaction_filter_key` ∉ scope (even if infrastructure rows are visible).

---

## Module 5: Heal & Define Goals alignment

### Functionality flow

1. User selects interaction scope on results page.
2. “Select all” / Auto Heal collects rows **only within active scope**.
3. `collectIssueTypesFromHealContext` maps scoped rows → heal issue types via `scenario_issue_types` config.
4. `findMatchingGoalMetricForHeal` pairs each row to a Define Goals metric using path roots and trigger types from heal mappings.
5. `buildTechnicalFixSnippet` reads explicit `datalayer_event_name` and dimension paths from the matched metric.

### Operations

| Concern | Mechanism |
| --- | --- |
| Filter key → heal issue type | New mapping `filter_key_to_issue_types` in interaction config API |
| Metric pairing | `healRowMatchesMetricSpec` — scenario registry + path roots |
| Technical Fix | `buildTechnicalFixSnippet` — explicit event name and dimension paths only |
| Deploy manifest | Scoped `scenario_ids` list respects `interaction_filter_key` |

### Filter key vs heal issue type

The **14 filter keys** are a product UX taxonomy. **Heal issue types** remain the coarser registry (`Form`, `Button / CTA`, `Scroll depth`, …). Many filter keys map to one heal issue type (e.g. `text_link`, `popup`, `hero_banner` → `Button / CTA`). UI shows filter labels; heal deploy uses `filter_key_to_issue_types` → `scenario_issue_types` → Define Goals metrics.

### Configuration

Add to **`heal_interaction_mappings`** (existing table) via `mapping_kind: filter_key_to_issue_type`:

```json
{
  "filter_key_to_issue_types": {
    "form": ["Form"],
    "scroll": ["Scroll depth"],
    "search": ["Internal search"],
    "cta": ["Button / CTA"],
    "text_link": ["Button / CTA"],
    "hero_banner": ["Button / CTA"]
  }
}
```

Rows stored as `mapping_kind=filter_key_to_issue_type`, `source_key=<filter key>`, `target_key=<heal issue type>`. See [Module 2.3 §7](#module-2-3-database-storage-contract-complete).

### Real-time usage example

**Context:** Project linked to Define Goals with metric `formStart` (`event: formStart`, path `form.name`).

**Scoped heal:**

```json
{
  "active_scope": ["form"],
  "selected_rows": [
    {
      "scenario_id": "form_tracking_1_formStart",
      "interaction_filter_key": "form",
      "matched_metric": {
        "eventName": "formStart",
        "dimensions": [{ "name": "form name", "datalayerPaths": ["form.name"] }]
      },
      "technical_fix": "dataLayer.push({ \"event\": \"formStart\", \"form\": { \"name\": \"<form name>\" } });"
    }
  ]
}
```

---

## Module 6: Pop-up interaction

### Overview

Tracks whether clicks that open modals, dialogs, or new tabs/popups fire analytics.

### Functionality flow

```mermaid
flowchart TD
    A[CTA click probe] --> B{popup_detected?}
    B -->|true| C[Set interaction_kind: popup]
    C --> D[interaction_filter_key: popup]
    D --> E[Persist scenario]
    E --> F[Results filter shows row when popup selected]
```

### Operations

| Operation | Detail |
| --- | --- |
| Detect | Compare `page.context.pages` count before/after click; set `popup_detected: true` |
| Classify | `interaction_kind: popup` → `interaction_filter_key: popup` |
| Filter | User selects “Pop-up interaction” chip |
| Heal | Maps to `Button / CTA` issue type; metric from Define Goals click/popup metric |

### Configuration

| Field | Type | Set by |
| --- | --- | --- |
| `popup_detected` | `boolean` | CTA engine after click |
| `interaction_kind` | `"popup"` | CTA engine |
| `interaction_filter_key` | `"popup"` | Taxonomy resolver |

Register scenarios: any CTA sub-scenario where `popup_detected` is true.

### Backend handling

| Component | Role |
| --- | --- |
| `cta_tracking_engine.py` | `popup_detected` on worker results (L38, L713–774) |
| `advanced_analytics_audit_engine.py` | `saw_popup_after_click`, `cta_popup_events` in summary |
| Aggregate row challenge | `button_click_tracking` may bundle many CTAs — emit **per-CTA sub-rows** each with own `interaction_filter_key` |

### Real-time usage example

```json
{
  "scenario_id": "cta_interaction_3",
  "interaction_filter_key": "popup",
  "interaction_kind": "popup",
  "popup_detected": true,
  "evidence": [
    "popup_detected: true",
    "Placement: \"Hero / Banner CTA\"",
    "CTA: \"Apply Now\""
  ],
  "status": "FAIL",
  "details": "Popup opened after click; no analytics beacon observed"
}
```

---

## Module 7: Search interaction

### Overview

Internal site search tracking — search submit, results page, result click.

### Functionality flow

```mermaid
flowchart TD
    A[Page load] --> B[internal_search engine]
    B --> C[Simulate search input + submit]
    C --> D[Classify /ee or GA4 payloads]
    D --> E[Emit aep_internal_search_classified or GTM equivalent]
    E --> F[interaction_filter_key: search]
```

### Operations

| Operation | Detail |
| --- | --- |
| Audit probe | `_try_internal_search` (AEP), GTM search validator |
| Classify | `scenario_id` in `scenario_filter_key` → `search` |
| Scope gate | Skip search engine when `search` not in `interaction_scope` |
| Filter | User selects “Search interaction” |

### Configuration

```json
{
  "scenario_filter_key": {
    "aep_internal_search_classified": "search",
    "gtm_internal_search_tracking": "search"
  }
}
```

### Backend handling

| File | Role |
| --- | --- |
| `aep_websdk_audit_engine.py` | `_try_internal_search`, `aep_internal_search_classified` scenario |
| `audit_issue_counting.py` | Category `Internal Search Audit` |
| `comprehensive_category_validator.py` | GTM search scenarios |

### Real-time usage example

```json
{
  "scenario_id": "aep_internal_search_classified",
  "interaction_filter_key": "search",
  "status": "FAIL",
  "evidence": ["Internal search events: 0"],
  "details": "Search interaction was attempted but no internal_search event was classified"
}
```

---

## Module 8: Click to phone

### Overview

`tel:` link clicks must fire analytics (click-to-call).

### Functionality flow

```mermaid
flowchart TD
    A[CTA discovery] --> B{link_kind: tel}
    B --> C[Dedicated tel probe — click anchor]
    C --> D[Assert GA4/AEP/AA beacon]
    D --> E[scenario_id: click_to_phone_tracking]
    E --> F[interaction_filter_key: click_phone]
```

### Operations

| Operation | Detail |
| --- | --- |
| Today | `tel:` links **excluded** from CTA audits — no rows produced |
| Target | Include `link_kind: tel` candidates; run isolated probe |
| Classify | `link_kind_filter_key.tel` → `click_phone` |
| Heal | Define Goals metric with explicit `tel` / click event |

### Configuration

```json
{
  "link_kind_filter_key": { "tel": "click_phone" },
  "scenario_filter_key": { "click_to_phone_tracking": "click_phone" }
}
```

### Backend handling

| Change | Location |
| --- | --- |
| Stop excluding `tel:` when scope includes `click_phone` | `advanced_analytics_audit_engine.py` (L571, L1883), `cta_tracking_engine.py` (L1295) |
| Emit `link_kind: tel` on discovery | CTA candidate `_element_facts` |
| New scenario generator | `click_to_phone_tracking` |

### Real-time usage example

```json
{
  "scenario_id": "click_to_phone_tracking",
  "interaction_filter_key": "click_phone",
  "link_kind": "tel",
  "evidence": [
    "Target Element: <a href=\"tel:+18005551212\">",
    "Tracking calls: 0"
  ],
  "status": "FAIL"
}
```

---

## Module 9: Dropdown menus

### Overview

Opening nav/menu dropdowns or `<select>` controls must fire tracking.

### Functionality flow

```mermaid
flowchart TD
    A[dropdown_probe] --> B[Find aria-expanded / menu controls]
    B --> C[Simulate open + optional item click]
    C --> D[Check beacons]
    D --> E[interaction_kind: dropdown]
    E --> F[interaction_filter_key: dropdown]
```

### Operations

| Operation | Detail |
| --- | --- |
| Today | Dropdown selectors skipped as noise in `cta_tracking_engine.py` |
| Target | Dedicated probe; remove skip when `dropdown` in scope |
| Detect | Structured signals: `aria-expanded`, `role=menu`, `<select>` — evaluated in Playwright, stored as `interaction_kind` |

### Configuration

```json
{
  "interaction_kind_filter_key": { "dropdown": "dropdown" },
  "scenario_filter_key": { "dropdown_menu_tracking": "dropdown" }
}
```

### Backend handling

- New module: `backend/services/interaction_probes/dropdown_probe.py`
- Orchestration hook in `advanced_analytics_audit_engine.py`
- Do not re-enable dropdown elements in main CTA loop without explicit `interaction_kind` tagging

### Real-time usage example

```json
{
  "scenario_id": "dropdown_menu_tracking",
  "interaction_filter_key": "dropdown",
  "interaction_kind": "dropdown",
  "evidence": [
    "Control: nav [aria-expanded]",
    "Menu open: true",
    "Analytics events after open: 0"
  ],
  "status": "FAIL"
}
```

---

## Module 10: Logo / Home interaction

### Overview

Header logo or primary Home navigation link clicks not tracked.

### Functionality flow

```mermaid
flowchart TD
    A[CTA discovery] --> B[read_cta_placement → placement_id]
    B --> C{nav_role: logo_home?}
    C -->|yes| D[interaction_filter_key: logo_home]
    C -->|no| E[Other CTA classification]
```

### Operations

| Operation | Detail |
| --- | --- |
| Placement | `read_cta_placement` → `header_nav` (`cta_placement.py`) |
| Logo/home flag | Engine sets `nav_role: logo_home` when element is designated home/logo control (explicit DOM role or `data-analytics-role` — instance config, not text matching) |
| Classify | `placement_id: header_nav` + `nav_role: logo_home` → `logo_home` |
| Phase 1 | Filter existing CTA evidence where structured fields present |

### Configuration

Per-instance DOM role mapping (admin config):

```json
{
  "nav_role_selectors": [
    { "selector": "[data-nav-role=logo]", "nav_role": "logo_home" },
    { "selector": "header a.brand", "nav_role": "logo_home" }
  ]
}
```

### Backend handling

| File | Role |
| --- | --- |
| `cta_placement.py` | `placement_id` emission |
| `advanced_analytics_audit_engine.py` | Evidence `Placement: "Header CTA"` (L2439–2442) |
| Engine extension | Add `nav_role` to `_element_facts` |

### Real-time usage example

```json
{
  "scenario_id": "cta_interaction_1",
  "interaction_filter_key": "logo_home",
  "placement_id": "header_nav",
  "nav_role": "logo_home",
  "evidence": [
    "Placement: \"Header CTA\"",
    "CTA: \"Home\"",
    "nav_role: logo_home"
  ],
  "status": "WARN"
}
```

---

## Module 11: Click to WhatsApp

### Overview

WhatsApp deep links (`wa.me`, `api.whatsapp.com`, `whatsapp://`) must fire analytics.

### Functionality flow

Same as [Module 8](#module-8-click-to-phone), with `link_kind: whatsapp`.

### Operations

| Operation | Detail |
| --- | --- |
| Discovery | CTA engine tags `link_kind: whatsapp` from resolved `href` scheme/host (structured URL parse — host allowlist in config, not prose matching) |
| Probe | Click + beacon assertion |
| Scenario | `click_to_whatsapp_tracking` |

### Configuration

```json
{
  "link_kind_filter_key": { "whatsapp": "click_whatsapp" },
  "whatsapp_hosts": ["wa.me", "api.whatsapp.com"],
  "whatsapp_schemes": ["whatsapp"]
}
```

### Backend handling

- Shared `link_kind` resolver in engine (URL components → kind enum)
- New probe parallel to click-to-phone
- Define Goals metric with explicit event for WhatsApp CTA

### Real-time usage example

```json
{
  "scenario_id": "click_to_whatsapp_tracking",
  "interaction_filter_key": "click_whatsapp",
  "link_kind": "whatsapp",
  "href": "https://wa.me/15551234567",
  "status": "FAIL",
  "evidence": ["Tracking calls: 0"]
}
```

---

## Module 12: Form interaction

### Overview

Form load, start, submit, field error, abandon — full funnel tracking.

### Functionality flow

```mermaid
flowchart TD
    A[form_tracking_engine] --> B[Discover forms on page]
    B --> C[For each phase: load, start, submit, error, abandon]
    C --> D[scenario_id: form_tracking_N_phase]
    D --> E[interaction_filter_key: form]
```

### Operations

| Operation | Detail |
| --- | --- |
| Engine | `_run_form_tracking_analysis` → `form_tracking_engine.py` |
| Phases | `formStart`, `formSubmit`, `fieldError`, `formLoad`, `formAbandon` |
| Classify | All `form_tracking_*` scenario ids → `form` via config |
| Scope gate | Skip when `form` not in `interaction_scope` |

### Configuration

```json
{
  "scenario_filter_key": {
    "form_tracking_analysis": "form"
  },
  "scenario_filter_key_prefix": {
    "form_tracking_": "form"
  },
  "form_phase_trigger_types": {
    "formstart": ["focus"],
    "formsubmit": ["submit"]
  }
}
```

### Backend handling

| File | Role |
| --- | --- |
| `form_tracking_engine.py` | Phase scenarios `form_tracking_{i}_{phase}` |
| `advanced_analytics_audit_engine.py` | `_run_form_tracking_analysis` (L4954) |
| Heal | `scenarioToIssueTypes` → `["Form"]` |

### Real-time usage example

```json
{
  "scenario_id": "form_tracking_1_formStart",
  "interaction_filter_key": "form",
  "category": "Form & Engagement Tracking Audit",
  "status": "FAIL",
  "details": "Form start event not detected",
  "evidence": ["Form: \"Contact Us\"", "Phase: formStart"]
}
```

---

## Module 13: Text link interaction

### Overview

In-content anchor links (not primary CTAs) missing campaign / link tracking.

### Functionality flow

```mermaid
flowchart TD
    A[CTA candidate scoring] --> B{tag: a, placement_id: body|card_listing}
    B --> C[link_kind: text_link]
    C --> D[interaction_filter_key: text_link]
```

### Operations

| Operation | Detail |
| --- | --- |
| Distinguish from CTA | `tag_name: a` + `placement_id` in (`body`, `card_listing`, `sidebar`) + `link_kind` not tel/whatsapp |
| Internal campaign | Engine sets `link_kind: internal_campaign` → filter key `text_link` (same bucket); heal pairs via `internalcampaign` path root + `internalcampaignClick` event from Define Goals |
| Engine | Tag candidates with `link_kind` in `_element_facts` — never infer from scenario title regex |

### Configuration

```json
{
  "link_kind_filter_key": {
    "text_link": "text_link",
    "internal_campaign": "text_link"
  },
  "text_link_placements": ["body", "card_listing", "sidebar"]
}
```

### Backend handling

- Sub-classify in CTA candidate loop (`advanced_analytics_audit_engine.py` L2170–2267)
- `internal_campaign_click` scenario path in engine — emit explicit `link_kind: internal_campaign`
- Remove reliance on `INTERNAL_CAMPAIGN_RE` in `audit-interaction-utils.ts` for filtering

### Real-time usage example

```json
{
  "scenario_id": "cta_interaction_7",
  "interaction_filter_key": "text_link",
  "link_kind": "text_link",
  "placement_id": "body",
  "evidence": [
    "Target Element: <a href=\"/rates\">",
    "Placement: \"Body CTA\"",
    "Link tracking: No"
  ],
  "status": "FAIL"
}
```

---

## Module 14: Hero banner interaction

### Overview

Clicks on hero, banner, or carousel promos not tracked.

### Functionality flow

```mermaid
flowchart TD
    A[read_cta_placement] --> B{placement_id: hero_banner|carousel}
    B --> C[interaction_filter_key: hero_banner]
```

### Operations

| Operation | Detail |
| --- | --- |
| Placement | `cta_placement.py` → `hero_banner`, `carousel` |
| Evidence | `Placement: "Hero / Banner CTA"` |
| Phase 1 | No new engine — filter on `placement_id` |

### Configuration

```json
{
  "placement_filter_key": {
    "hero_banner": "hero_banner",
    "carousel": "hero_banner"
  }
}
```

### Backend handling

| File | Role |
| --- | --- |
| `cta_placement.py` | `CTA_PLACEMENT_LABELS` — `hero_banner`, `carousel` |
| `comprehensive_category_validator.py` | Static hero scenario (L1223) |

### Real-time usage example

```json
{
  "scenario_id": "cta_interaction_2",
  "interaction_filter_key": "hero_banner",
  "placement_id": "hero_banner",
  "evidence": [
    "Placement: \"Hero / Banner CTA\"",
    "CTA: \"Open Account\"",
    "Section: \"Grow with Confidence\""
  ],
  "status": "FAIL"
}
```

---

## Module 15: Hover

### Overview

Hover interactions (menus, cards) not tracked.

### Functionality flow

```mermaid
flowchart TD
    A[hover_probe] --> B[Top N nav/card elements]
    B --> C[Playwright hover]
    C --> D[Listen GA4/AEP hover events]
    D --> E[scenario_id: hover_tracking]
    E --> F[interaction_filter_key: hover]
```

### Operations

| Operation | Detail |
| --- | --- |
| Today | `gtm_hover_tracking` scenario exists in tests; limited engine coverage |
| Target | Systematic hover pass, scope-gated |
| Classify | `scenario_filter_key.hover_tracking` → `hover` |

### Configuration

```json
{
  "scenario_filter_key": {
    "gtm_hover_tracking": "hover",
    "hover_tracking": "hover"
  }
}
```

### Backend handling

- Extend `advanced_analytics_audit_engine.py` with hover pass
- `analytics_service.py` has `.hover()` — wire into audit probe

### Real-time usage example

```json
{
  "scenario_id": "hover_tracking",
  "interaction_filter_key": "hover",
  "evidence": [
    "Element: nav.menu-item",
    "Hover duration_ms: 800",
    "Events after hover: 0"
  ],
  "status": "FAIL"
}
```

---

## Module 16: Scroll

### Overview

Scroll depth milestones (25%, 50%, 75%, 100%) not observed in analytics payloads.

### Functionality flow

```mermaid
flowchart TD
    A[scroll_depth_analyzer] --> B[Simulate scroll milestones]
    B --> C[Collect GA4/AA/WebSDK scroll events]
    C --> D[scenario_id: scroll_depth_tracking]
    D --> E[interaction_filter_key: scroll]
```

### Operations

| Operation | Detail |
| --- | --- |
| Engine | `_run_scroll_depth_analysis` → `scroll_depth_analyzer.py` |
| Classify | `scroll_depth_tracking` → `scroll` |
| Scope gate | Skip when `scroll` not in scope |
| Johari | Apply interaction scope **after** Johari filter |

### Configuration

```json
{
  "scenario_filter_key": {
    "scroll_depth_tracking": "scroll",
    "aep_scroll_depth": "scroll"
  }
}
```

### Backend handling

| File | Role |
| --- | --- |
| `scroll_depth_analyzer.py` | Milestone simulation and payload analysis |
| `advanced_analytics_audit_engine.py` | `_build_scroll_depth_scenario` (L4853) |

### Real-time usage example

```json
{
  "scenario_id": "scroll_depth_tracking",
  "interaction_filter_key": "scroll",
  "status": "WARN",
  "evidence": [
    "ga4_scroll_percents: [25, 50]",
    "expected_milestones: [25, 50, 75, 100]"
  ],
  "details": "Missing scroll depth milestones (75%, 100%) in GA4 payloads"
}
```

---

## Module 17: CTA's

### Overview

Primary call-to-action buttons (book, contact, apply) missing click tracking. Default bucket for scored button clicks not classified elsewhere.

### Functionality flow

```mermaid
flowchart TD
    A[CTA loop] --> B{link_kind / placement / interaction_kind set?}
    B -->|specialized| C[Other filter key]
    B -->|none| D[interaction_filter_key: cta]
```

### Operations

| Operation | Detail |
| --- | --- |
| Engine | Main CTA loop (`advanced_analytics_audit_engine.py` L2161–2864) |
| Scenarios | `button_click_tracking`, `gtm_cta_*`, `aep_button_click_tracking` |
| Exclusion | Specialized keys win when structured fields present |
| Heal | `"Button / CTA"` issue type |

### Configuration

```json
{
  "scenario_filter_key": {
    "button_click_tracking": "cta",
    "aep_button_click_tracking": "cta",
    "button_tracking_summary": "cta"
  },
  "default_click_filter_key": "cta"
}
```

### Backend handling

- Aggregate `button_click_tracking` row: prefer per-CTA sub-rows with individual keys
- Success rate threshold for PASS/WARN/FAIL unchanged

### Real-time usage example

```json
{
  "scenario_id": "button_click_tracking",
  "interaction_filter_key": "cta",
  "status": "FAIL",
  "evidence": [
    "Placement: \"Body CTA\" | CTA: \"Contact Us\" | Section: \"Get Started\"",
    "Placement: \"Card CTA\" | CTA: \"Learn More\" | Section: \"Products\""
  ],
  "details": "Button click tracking analysis completed with 35.0% success rate"
}
```

---

## Module 18: Location interaction

### Overview

Branch locator, store finder, map, or “near me” interactions not tracked.

### Functionality flow

```mermaid
flowchart TD
    A[location_probe] --> B[Instance config: location_controls]
    B --> C[Click designated control]
    C --> D[Assert beacon]
    D --> E[interaction_filter_key: location]
```

### Operations

| Operation | Detail |
| --- | --- |
| Today | No dedicated detection in repo |
| Target | Admin-configured selectors / `data-analytics-role` for location controls |
| Classify | `interaction_kind: location` or `scenario_id: location_interaction_tracking` |

### Configuration

Per-instance location control registry (not global text heuristics):

```json
{
  "location_controls": [
    { "selector": "[data-locator=branch-finder]", "label": "Branch Finder" },
    { "selector": "a[href=\"/locations\"]", "label": "Find a Branch" }
  ],
  "scenario_filter_key": { "location_interaction_tracking": "location" }
}
```

### Backend handling

- New module: `interaction_probes/location_probe.py`
- Product confirms KPI mapping in Define Goals per deployment

### Real-time usage example

```json
{
  "scenario_id": "location_interaction_tracking",
  "interaction_filter_key": "location",
  "interaction_kind": "location",
  "control_label": "Branch Finder",
  "status": "FAIL",
  "evidence": ["Analytics events after click: 0"]
}
```

---

## Module 19: Click to top

### Overview

“Back to top” / scroll-to-top control not tracked.

### Functionality flow

```mermaid
flowchart TD
    A[click_to_top_probe] --> B[Instance config: back_to_top_controls]
    B --> C[Click control]
    C --> D[Assert scroll/top event]
    D --> E[interaction_filter_key: click_to_top]
```

### Operations

| Operation | Detail |
| --- | --- |
| Today | Not audited (`quick_analytics_scan_service.py` scrolls to top internally only) |
| Target | Config-driven selector list per instance |
| Classify | `interaction_kind: click_to_top` |

### Configuration

```json
{
  "back_to_top_controls": [
    { "selector": "a[href=\"#top\"]", "label": "Back to top" },
    { "selector": ".back-to-top", "label": "Scroll to top" }
  ],
  "scenario_filter_key": { "click_to_top_tracking": "click_to_top" }
}
```

### Backend handling

- New probe module
- Scenario `click_to_top_tracking`

### Real-time usage example

```json
{
  "scenario_id": "click_to_top_tracking",
  "interaction_filter_key": "click_to_top",
  "interaction_kind": "click_to_top",
  "control_label": "Back to top",
  "status": "FAIL",
  "evidence": ["Tracking calls after click: 0"]
}
```

---

## Module 23: Out-of-scope rows

The **14-type interaction panel** covers user-interaction tracking gaps. Other audit rows remain in the product but are **outside** the interaction scope panel unless the user explicitly enables infrastructure visibility.

### Infrastructure toggle (diagnosis + results)

Infrastructure probes (Adobe Launch missing, data layer missing, GA4 not installed, RSID detection, etc.) affect **every** interaction type. They always run during the audit; the toggle controls **visibility only**.

| Setting | Diagnosis (review step) | Results | Heal |
| --- | --- | --- | --- |
| ☑ Show Infrastructure Issues (default) | Checkbox on | Page Load / tag presence rows visible | Heal still scoped to `interaction_scope` — infrastructure rows heal only when explicitly selected |
| ☐ Hide Infrastructure Issues | Checkbox off | Infrastructure rows hidden from table | Same — heal never expands beyond `interaction_scope` via Select All |

```text
User selects: Form only
Infrastructure toggle: ON  → sees "Adobe Launch Missing" alongside form issues
Infrastructure toggle: OFF → form issues only; Launch row hidden (still in DB)
Auto Heal with Form scope  → never heals CTA rows regardless of infrastructure toggle
```

### Rows outside the 14 keys

| Bucket | Examples | `interaction_filter_key` | UI behavior |
| --- | --- | --- | --- |
| **Page Load / infrastructure** | `ga4_tag_presence`, `gtm_library_validation`, `adobe_launch`, `rsid_detection`, `ga4_duplicate_events` | `null` or reserved `infrastructure` | Controlled by `show_infrastructure_issues` on audit record; default visible |
| **Error pages** | `page404_error_tagging`, `gtm_error_detection` | `null` or `infrastructure` | Same as infrastructure |
| **Video** | Video play/pause scenarios (`comprehensive_category_validator.py`) | Not in 14 keys today — product decision: add `video` as 15th key or map under `cta` | Heal registry already has `Video` interaction + `video` path root |

### Relationship to heal coarse types

Heal mappings use 7 coarse interactions (`Form`, `Click`, `Scroll`, `Search`, `Video`, `Hover`, `Page Load`). The 14 filter keys are a **finer product taxonomy** for results review. Infrastructure rows map to heal `Page Load`; video rows map to heal `Video` — neither is a subset of the 14 keys unless product adds them.

### Johari vs interaction scope

| Filter | Applies to |
| --- | --- |
| Johari (`open` / `blind` / `hiddenUnknown` / `orphan`) | Status-based — runs first |
| 14-type interaction scope | `interaction_filter_key` — runs second |
| Infrastructure toggle | Non-interaction rows — orthogonal |

---

## Module 24: Export & dashboard

### Excel / CSV export

**Today:** `audit-export-utils.ts` and `backend/services/audit_excel_export.py` export all scenarios; grouping uses `mapScenarioToCategory` (legacy string matching).

**Target:**

| Concern | Change |
| --- | --- |
| Export scope | Respect active `interactionTypes` filter (or export all with `interaction_filter_key` column) |
| Category column | Read persisted `category`, not `mapScenarioToCategory` |
| Counts | Per-key issue counts in export summary |

### Dashboard health scores

`audit_issue_counting.py` counts failing **categories** per URL, not interaction filter keys. Dashboard health score and filtered results view **can disagree**.

**Target:** Optional breakdown `issues_by_interaction_filter_key` in audit summary API for consistency with results scope panel.

### Scheduled audits

Extend `AuditSchedule` / `CreateAuditScheduleRequest` with `interaction_scope?: string[]` (see Module 4).

### Files

| File | Role |
| --- | --- |
| `frontend/lib/audit-export-utils.ts` | Client export — add filter key column + scope |
| `backend/services/audit_excel_export.py` | Server Excel — same |
| `backend/services/audit_issue_counting.py` | Summary counts — optional key breakdown |
| `frontend/lib/audit-api.ts` | `AuditSchedule` type extension |

---

## Module 20: Phased delivery

| Phase | Scope | Outcome |
| --- | --- | --- |
| **P0 — Heal scope bug** | Wire `collectHealableIssueEntries` through `rowFilters` / `interaction_filter_key` | Select All / Auto Heal respects active filter (even before full 14-type taxonomy) |
| **P1 — Filter UX + DB taxonomy** | Filter registry tables, seed 14 keys, CRUD API + Settings UI, multi-select chips, scope gate | Users filter by DB-managed keys; admins manage without redeploy |
| **P2 — Scoped diagnosis run** | `interaction_scope` on API, review summary + cost estimate, engine gating, execution UI (Selected/Running/Skipped), audit-record persistence, results scope banner | Diagnosis runs only selected types; progress and results reflect scope |
| **P3 — New probes** | Phone, WhatsApp, dropdown, location, click-to-top, systematic hover | All 14 types produce scenarios |

### P0 files

| File | Change |
| --- | --- |
| `frontend/components/audit-results-real.tsx` | `collectHealableIssueEntries` intersects with `filterAuditTableRows`; fix `selectableForAutoHealEntries` deps |
| `frontend/lib/audit-results-filters.ts` | Shared helper `healableRowsInFilterScope(...)` |

### P1 files

| File | Change |
| --- | --- |
| **DB filter registry (Module 2.2)** | |
| `backend/models.py` | `AuditInteractionFilterKeyDB`, `AuditInteractionFilterMappingDB`; `interaction_scope` on `AnalyticsPresenceAuditDB` + `AuditScheduleDB`; scenario classification columns |
| `backend/migrations/add_audit_interaction_filter_tables.py` | Tables 1–2 + seed |
| `backend/migrations/add_scenario_classification_columns.py` | Table 4 — `interaction_filter_key`, `element_metadata`, etc. |
| `backend/migrations/add_interaction_scope_to_audits.py` | Table 3 — `analytics_presence_audits.interaction_scope` |
| `backend/migrations/add_heal_filter_key_mappings.py` | Table 7 — `filter_key_to_issue_type` seed in heal mappings |
| `backend/services/audit_interaction_filter_defaults.py` | 14 key seed + starter mappings |
| `backend/services/audit_interaction_filter_service.py` | Load, cache, bootstrap, CRUD |
| `backend/services/audit_interaction_filter_mappings.py` | `AuditInteractionFilters` model + `resolve_filter_key` |
| `backend/repositories/audit_interaction_filter_repository.py` | DB access |
| `backend/routers/audit_interaction_filter_routes.py` | `GET/PUT/POST/PATCH/DELETE` |
| `backend/main.py` | Register router + `bootstrap_audit_interaction_filters` |
| `frontend/lib/audit-interaction-filter-config.ts` | Fetch/cache/save — mirror heal config |
| `frontend/lib/audit-interaction-filter-taxonomy.ts` | Helpers reading loaded config only |
| `frontend/components/audit-interaction-filters-settings.tsx` | Admin CRUD UI on Settings page |
| `frontend/app/settings/page.tsx` | Mount filter settings component |
| **Results filter + scenario persistence** | |
| `frontend/lib/audit-interaction-utils.ts` | Read `interaction_filter_key`; demote `deriveInteractionType` |
| `frontend/lib/audit-scenario-category-utils.ts` | Read persisted `category` |
| `frontend/lib/audit-results-filters.ts` | Multi-select `interactionTypes[]`, scope gate |
| `frontend/components/audit-results-filters-panel.tsx` | Chips from `getActiveFilterKeys()` |
| `frontend/components/audit-results-real.tsx` | Scope gate, sessionStorage, P0 heal wiring, load filter config |
| `backend/models.py` (scenario columns) | `interaction_filter_key`, `category`, `ui_details`, `element_metadata` |
| `backend/services/comprehensive_category_validator.py` | Persist new scenario fields |
| `backend/services/audit_interaction_taxonomy.py` | Resolver using DB mappings at emit |
| `frontend/lib/audit-api.ts` | Extended types |
| `backend/tests/test_audit_interaction_filter_config.py` | DB + API + resolver tests |
| `frontend/tests/lib/audit-interaction-filter-config.test.ts` | Frontend cache tests |

### P2 files

| File | Change |
| --- | --- |
| `backend/schemas.py`, `backend/routers/base_routes.py` | `interaction_scope` on request + `skipped_engines` on response |
| `backend/services/audit_interaction_taxonomy.py` | Uses DB resolver at scenario emit (no hard-coded dicts) |
| `backend/services/comprehensive_audit_service.py` | Thread scope to both engines |
| `backend/services/advanced_analytics_audit_engine.py` | Engine gates |
| `backend/services/aep_websdk_audit_engine.py` | Engine gates (search, scroll, click paths) |
| `frontend/app/audit/page.tsx`, `audit-depth-dialog.tsx` | 4-step wizard, review summary, `interaction_scope` + `show_infrastructure_issues` on start |
| `frontend/lib/audit-cost-estimate.ts` | Estimated checks + duration for review step |
| `frontend/components/audit-loading.tsx` | Selected / Running / Skipped sections + scoped activity log |
| `frontend/components/url-list-audit-dialog.tsx` | Interaction picker for URL-list audits |
| `frontend/lib/active-audit-session.ts` | Persist `interactionScope` on session |
| `frontend/lib/audit-api.ts` | `interaction_scope` on `AuditSchedule` |

### P3 files

| File | Change |
| --- | --- |
| `backend/services/interaction_probes/` | New modules per gap type |
| `advanced_analytics_audit_engine.py` | Orchestrate probes |
| Interaction config API | Instance selector registries for location, back-to-top, logo/home (project settings) |

---

## Module 21: Acceptance criteria

1. User selects one or more of 14 interaction types **before** the issue table renders (or explicitly chooses “Show all interactions”).
2. Scope panel lists **all active keys from DB** (`audit_interaction_filter_keys`, `is_active=true`) — ordered by `sort_order`.
3. With scope `[form, scroll]`, only rows with `interaction_filter_key` in that set appear.
4. Filter persists in `sessionStorage` per project when navigating away and back.
5. **(P0)** Auto-heal “Select all” and “Run Actions” operate only on rows matching active `rowFilters` / `interactionTypes`.
6. **(P1)** Admin can create, update, deactivate, and reorder filter keys via Settings UI without application redeploy.
7. **(P1)** Admin can add/edit scenario and resolver mappings via DB; new `scenario_id` → key mapping works without code change.
8. **(P1)** Bootstrap seeds all 14 default keys idempotently on empty database.
9. Classifier tests use fixture rows with explicit `interaction_filter_key` — no evidence regex fixtures.
10. **(P2)** Audit with `interaction_scope: ["form"]` does not run scroll/CTA engines on both `AdvancedAnalyticsAuditEngine` and `AepWebSdkAuditEngine`; `skipped_engines` returned in metadata and WebSocket progress.
11. **(P2)** `interaction_scope` values validated against active keys in `audit_interaction_filter_keys`.
12. **(P3)** Each net-new type produces at least one scenario on a reference fixture page with structured metadata.
13. Rows missing `interaction_filter_key` appear only under “Unclassified” — never silently assigned to `cta`.
14. Technical Fix renders only when Define Goals metric matches via explicit paths — empty otherwise.
15. Reloaded audit sessions preserve `ui_details`, `category`, and `element_metadata` from DB.
16. Export includes `interaction_filter_key` and respects export scope when filter is active.
17. Infrastructure / Page Load rows excluded from interaction scope panel unless infrastructure toggle enabled (Module 23).
18. **(P2 / Module 4.1)** Diagnosis dialog requires at least one interaction type after GTM/Adobe selection before audit starts.
19. **(P2 / Module 4.1)** Audit runs only in-scope engines; `skipped_engines` recorded in audit metadata.
20. **(P2 / Module 4.1)** Review summary shows estimated checks and duration before Start.
21. **(P2 / Module 4.1)** `interaction_scope` persisted in `analytics_presence_audits.interaction_scope` column; re-audit and scheduled runs reuse it.
22. **(P2 / Module 4.1)** Results show “Showing Results For: …” banner; filter defaults from audit record.
23. **(P0)** Auto Heal processes only rows with `interaction_filter_key IN interaction_scope` — never out-of-scope CTA/form/etc. when user selected Form only.
24. **(P2 / Module 23)** `show_infrastructure_issues` defaults true; infrastructure rows hidden when false without affecting engine runs.

---

## Module 22: Document review

### Implementation status summary

| Area | Status |
| --- | --- |
| Doc architecture | Complete — 14 interaction modules + platform modules |
| Code implementation | **~0%** — no `interaction_filter_key`, `interaction_scope`, or taxonomy API in repo |
| P0 heal bug | **Open** — `collectHealableIssueEntries` ignores filters |
| Legacy classifiers | **Active** — three parallel paths can disagree (Module 0.1) |

### Alignment with codebase

| Area | Current | Doc target | Phase |
| --- | --- | --- | --- |
| Filter UI | Single-select `interactionType` in `audit-results-filters-panel.tsx` | Multi-select chips, all 14 keys | P1 |
| Classification for filter | `deriveInteractionType` regex (`audit-interaction-utils.ts`) | `interaction_filter_key` persisted | P1–P2 |
| Category grouping | `mapScenarioToCategory` string matching; scroll mis-bucketed with form | Persisted `category` from engine | P1 |
| Heal classification | `deriveHealInteractionType` via heal mappings | `filter_key_to_issue_types` bridge | P1 |
| Heal Select All | Ignores `rowFilters` (`audit-results-real.tsx` L2193+) | Intersect with filtered rows | **P0** |
| Taxonomy / filter keys | Not in DB; no API | `audit_interaction_filter_keys` + Module 2.2 CRUD | P1 |
| Filter mappings | Hard-coded / absent | `audit_interaction_filter_mappings` + admin UI | P1 |
| Admin filter Settings | Only heal mappings exist | `audit-interaction-filters-settings.tsx` | P1 |
| DB schema (scenarios) | No `interaction_filter_key`, `ui_details`, `element_metadata` | Module 2.1 columns | P1 |
| `ui_details` at save | Dropped in `comprehensive_category_validator.py` | Persisted | P1 |
| Evidence truncation | 2000 char limit per evidence line | Structured JSON in `element_metadata`; avoid losing CTA bundles | P1 |
| Pre-audit scope | Not in `AnalyticsPresenceAuditRequest`; no picker on `audit-depth-dialog` | `interaction_scope` + review summary + cost estimate (Module 4.1) | P2 |
| Audit record scope | Not persisted on audit | `analytics_presence_audits.interaction_scope` JSON column + `show_infrastructure_issues` | P1–P2 |
| Scenario classification | Not on `analytics_presence_scenarios` | `interaction_filter_key`, `element_metadata` (required v1) | P1 |
| Estimated audit cost | Not shown | Review step before Start | P2 |
| Diagnosis interaction picker | Absent after GTM/Adobe | Multi-select in depth dialog | P2 |
| Execution scope display | `audit-loading.tsx` shows full audit progress | Chips + scoped log lines | P2 |
| AEP engine | `AepWebSdkAuditEngine` separate from GTM/Launch | Engine gates for both (Module 1.1) | P2 |
| Heal mappings | 7 coarse interactions via `/api/heal/interaction-mappings` | `filter_key_to_issue_type` rows in filter mappings DB | P1 |
| Define Goals | `define-goals-contract.ts` — explicit paths | Technical Fix source | Aligned |
| Export | `audit-export-utils.ts` — no filter key | Scoped export + key column | P1 |
| Dashboard counts | `audit_issue_counting.py` — category-based | Optional `issues_by_interaction_filter_key` | P2 |
| Scheduled audits | No `interaction_scope` on `audit_schedules` | `audit_schedules.interaction_scope` JSON column | P2 |
| Heal filter bridge | No `filter_key_to_issue_type` rows | Extend `heal_interaction_mappings` | P1 |
| Phone/WhatsApp/dropdown/location/top | Not detected; `tel:` excluded; menus skipped | P3 probes + project config | P3 |
| Video | In heal defaults, not in 14 keys | Product decision (Module 23) | TBD |
| Internal campaign | `INTERNAL_CAMPAIGN_RE` → `"Click"` | `link_kind: internal_campaign` → `text_link` | P1 |
| `audit-adobe-heal-validation.ts` | Uses `deriveInteractionType` | Use `interaction_filter_key` | P0–P1 |

### Readiness by filter key (code today)

| Key | Doc readiness | Code reality |
| --- | --- | --- |
| `form`, `scroll`, `search` | Ready | Scenarios exist; no `interaction_filter_key`; scroll miscategorized in UI grouping |
| `cta`, `hero_banner`, `popup`, `text_link`, `logo_home` | Partial | Placement in evidence strings only; `popup_detected` on worker not persisted |
| `hover` | Partial | `gtm_hover_tracking` in tests; limited engine coverage |
| `click_phone`, `click_whatsapp`, `dropdown`, `location`, `click_to_top` | New engine | `tel:` excluded; `is_menu_element` skips dropdown candidates |

### Risks

| Risk | Mitigation |
| --- | --- |
| Aggregate `button_click_tracking` bundles many CTAs | Per-CTA scenarios with individual keys; `processAggregatedScenario` split until backend emits sub-rows |
| Three legacy classifiers drift | Retire for filtering (Module 0.1); single backend resolver |
| Heal Select All before P1 ships | **P0 fix** — wire heal to `rowFilters` immediately |
| Empty filter results for P3 types | `supported_interaction_keys` on API; distinct empty-state copy per key |
| Johari + interaction filter order | Johari first (`iterationMatchesJohariFilter`), then interaction scope |
| Export/dashboard vs filtered UI counts disagree | Module 24 — key column + optional summary breakdown |
| `logo_home` over-classification | `logo_home_rule` — never map `header_nav` alone (Module 2) |

### Intentionally excluded (per design constraint)

- Regex-based row classification at filter time
- Evidence-prefix transport for `interaction_filter_key` (e.g. `[filter_key:form]`)
- Deterministic Technical Fix templates not sourced from Define Goals
- Silent fallback to `cta` or `Page Load` when key is missing
- Site-specific href/text heuristics in shared code (belong in per-project probe config only)

### Reviewer checklist

- [x] Each of 14 modules is independently implementable
- [x] Every module specifies structured fields engines must emit
- [x] Configuration examples use API/DB shapes, not hard-coded string tables
- [x] Real-time examples show JSON payloads an engineer can assert in tests
- [x] Phased delivery maps to concrete files in the repo (includes P0)
- [x] Heal and Define Goals paths reuse `heal-interaction-config` + `define-goals-contract`
- [x] Legacy classifier retirement documented (Module 0.1)
- [x] Multi-engine matrix documented (Module 1.1)
- [x] Persistence contract documented (Module 2.1)
- [x] Heal selection wiring documented (Module 3.1)
- [x] Out-of-scope rows documented (Module 23)
- [x] Database filter registry with CRUD documented (Module 2.2)
- [x] All 14 keys defined as seed data with full column spec
- [x] Existing codebase documented (Module 0.2)
- [x] Admin create/update/manage path documented (API + Settings UI)
- [x] Complete database storage contract documented (Module 2.3)
- [x] Diagnosis selection & execution UX documented (Module 4.1)
- [x] Export and dashboard documented (Module 24)

---

*End of document.*
