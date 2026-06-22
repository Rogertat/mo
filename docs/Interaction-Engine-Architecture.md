# Interaction Engine — Architecture Reference

> **Document status:** Authoritative reference for the **Diagnose interaction engine** — taxonomy, scope gating, sub-engines, probes, classification, and platform behavior.  
> **Parent document:** [diagnose-modular-architecture.md](./diagnose-modular-architecture.md) (full Diagnose workflow: Smart Scan → configure → audit stage → results).  
> **Audience:** Engineers extending interaction types across **multiple independent instances**.  
> **Design constraint:** Instance-agnostic — **explicit structured fields**, **database/API-backed configuration**. No site-specific regex for classification, no hard-coded taxonomy arrays in application logic, no silent fallback chains.

**Code review:** 2026-06-22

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
| A | [Appendix: file map](#appendix-file-map) |
| B | [Appendix: API quick reference](#appendix-api-quick-reference) |

---

## 1. Overview

The **interaction engine** is the backend layer that:

1. Accepts a user-selected **`interaction_scope`** (list of filter keys) at audit start.
2. Maps keys to **engine gates** via the DB taxonomy.
3. Runs only the requested **sub-engines** (form, CTA, scroll, probes, etc.) inside platform shells (Launch, GTM, AEP).
4. Emits **scenario rows** with persisted `interaction_filter_key`, `category`, and `element_metadata`.
5. Filters out-of-scope rows before persistence using structured keys — not title parsing.

The orchestrator (`ComprehensiveAuditService`) attaches `InteractionScopeRunner` to each per-URL engine run. The interaction engine does **not** own URL crawling or final health-score aggregation — see the parent Diagnose document.

---

## 2. Design principles

### Instance-agnostic rules

| Rule | Required behavior |
|------|-------------------|
| Taxonomy source | `audit_interaction_filter_keys` + mappings API — per instance |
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

Single source of truth for interaction **filter keys**, UI labels, engine gate assignment, and resolver mappings — per deployment instance.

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

| Column | Purpose |
|--------|---------|
| `key` | Stable id (`page_load`, `form`, `cta`, …) |
| `label` | Wizard + results banner label |
| `description` | Optional help text |
| `engine_gate` | Backend gate id (Module B) |
| `is_active` | Included in validation/UI when true |
| `sort_order` | Display order |

**Seed keys (15 defaults)** — `audit_interaction_filter_defaults.py`:

| key | label | engine_gate |
|-----|-------|-------------|
| `page_load` | Page Load / Page view | `infrastructure_audit` |
| `popup` | Pop-up interaction | `cta_tracking` |
| `search` | Search interaction | `internal_search` |
| `click_phone` | Click to phone | `cta_tracking` |
| `click_whatsapp` | Click to WhatsApp | `cta_tracking` |
| `dropdown` | Dropdown menus | `dropdown_probe` |
| `logo_home` | Logo / Home interaction | `cta_tracking` |
| `form` | Form interaction | `form_tracking` |
| `text_link` | Text link interaction | `cta_tracking` |
| `hero_banner` | Hero banner interaction | `cta_tracking` |
| `hover` | Hover | `hover_probe` |
| `scroll` | Scroll | `scroll_depth` |
| `cta` | CTA's | `cta_tracking` |
| `location` | Location interaction | `location_probe` |
| `click_to_top` | Click to top | `click_to_top_probe` |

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

```http
GET /api/audit/interaction-filters
Authorization: Bearer <token>
```

```json
{
  "filter_keys": [
    {
      "key": "form",
      "label": "Form interaction",
      "engine_gate": "form_tracking",
      "is_active": true,
      "sort_order": 7
    }
  ],
  "scenario_filter_key": { "button_click_tracking": "cta" },
  "link_kind_filter_key": { "tel": "click_phone", "text_link": "text_link" },
  "placement_filter_key": { "hero_banner": "hero_banner" },
  "interaction_kind_filter_key": { "popup": "popup", "dropdown": "dropdown" }
}
```

Frontend: `frontend/lib/audit-interaction-filter-config.ts` — must load before wizard; throws if unavailable (no embedded key list).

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

| Gate id | Filter keys (seed) | Sub-engine |
|---------|-------------------|------------|
| `infrastructure_audit` | `page_load` | Tag presence, RSID, pageName, 404 |
| `form_tracking` | `form` | `form_tracking_engine.py` |
| `scroll_depth` | `scroll` | Scroll milestone analysis |
| `internal_search` | `search` | AEP search attempt only (today) |
| `cta_tracking` | `cta`, `text_link`, `hero_banner`, `popup`, `logo_home` | `cta_tracking_engine.py` |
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

| Component | Uses taxonomy for |
|-----------|-------------------|
| `interaction-scope-picker.tsx` | Wizard multi-select |
| `audit-interaction-filters-settings.tsx` | Admin CRUD |
| `audit-results-real.tsx` | Scope banner labels |
| `audit-interaction-filter-taxonomy.ts` | Label lookup by key |

### Audit start (interaction scope)

```http
POST /api/analytics-presence-audit/run
```

Body fields: `interaction_scope`, `audit_type`, `show_infrastructure_issues` — see parent Diagnose doc Module 7–8.

---

## 12. Extending to 50+ interaction types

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
| 1 | Insert row in `audit_interaction_filter_keys` (via admin API) |
| 2 | Add resolver mappings (`scenario_filter_key`, `element_metadata` kinds) |
| 3 | Implement collector in new probe file or extend sub-engine |
| 4 | Register gate in `audit_interaction_scope.py` if new gate id |
| 5 | Add to `FULL_CTA_TRACKING_KEYS` or `INTERACTION_PROBE_KEYS` if needed (**debt**) |
| 6 | Wire gate helper in platform shell(s) |
| 7 | Update platform capability matrix + tests |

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

| Gap | Impact | Priority |
|-----|--------|----------|
| `FULL_CTA_TRACKING_KEYS` / `INTERACTION_PROBE_KEYS` hard-coded | New types need code + DB | P1 |
| `hover` → full CTA engine, no `hover_probe.py` | Misleading label, slow | P1 |
| `search` not on Launch/GTM | Silent skip when scoped | P1 |
| AEP missing `interaction_probes` | No phone/dropdown/location on AEP sites | P1 |
| `filter_out_of_scope_interaction_scenarios` uses scenario id lists | Does not scale to 50+ types | P1 → filter by `interaction_filter_key` |
| `deriveInteractionType` in frontend when key null | Instance-agnostic violation | P0 |
| `supported_interaction_keys` not on audit start response | UI cannot pre-validate platform | P1 |
| Probe selectors only in `probe_config.py` | Per-instance DOM variance | P2 → DB selector registry |
| No `InteractionPlugin` registry | God-class engines | P3 |

### Recommended order

1. **P0** — Filter/group results by persisted `interaction_filter_key` only.  
2. **P1** — DB `execution_profile` + `supported_platforms`; remove frozensets.  
3. **P1** — `hover_probe`, Launch/GTM search, AEP probes.  
4. **P1** — `GET /api/diagnosis/capabilities`.  
5. **P3** — Plugin registry for 50+ types.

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

*Complements [diagnose-modular-architecture.md](./diagnose-modular-architecture.md) Modules 5–6 and 8.1–8.9. Last updated: 2026-06-22.*
