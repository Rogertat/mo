# Diagnose Platform — Modular Architecture Reference

> **Document status:** Authoritative modular reference for the **Diagnose** workflow (Smart Scan + Full Diagnosis).  
> **Audience:** Engineers, solution architects, and operators deploying across **multiple independent instances**.  
> **Design constraint:** Instance-agnostic — use **explicit structured fields** and **database/API-backed configuration**. Do **not** rely on site-specific regex, hard-coded taxonomy arrays, silent fallback chains, or re-derivation of classification at render time.  
> **Code review:** 2026-06-22 — aligned with `interaction_probes/`, DB taxonomy (Module 5), scope gating (Module 6), and platform capability gaps (Appendix C).  
> **Interaction engine detail:** See [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) for taxonomy, scope gating, sub-engines, probes, classification, and extension guide.

---

## Table of contents

| Module | Section | Purpose |
|--------|---------|---------|
| 0 | [Design principles](#module-0-design-principles) | Cross-instance rules; prohibited patterns |
| 1 | [Project & domain entry](#module-1-project--domain-entry) | URL → project creation |
| 2 | [Smart Scan (Phase 1)](#module-2-smart-scan-phase-1) | Fast tag detection |
| 3 | [Platform detection](#module-3-platform-detection) | Launcher / container hints |
| 4 | [Configure diagnosis wizard](#module-4-configure-diagnosis-wizard) | Platform, interactions, depth, confirm |
| 5 | [Interaction taxonomy & configuration](#module-5-interaction-taxonomy--configuration) | DB registry + admin CRUD |
| 6 | [Interaction scope & engine gating](#module-6-interaction-scope--engine-gating) | Pre-audit engine selection |
| 7 | [Audit stage (URL preparation)](#module-7-audit-stage-url-preparation) | Normalize, crawl, cap URLs |
| 8 | [Diagnosis stage (orchestration)](#module-8-diagnosis-stage-orchestration) | Parallel Playwright runs |
| 8.1 | [Infrastructure / page load](#module-81-infrastructure--page-load) | Tag presence, RSID, pageName |
| 8.2 | [Form tracking](#module-82-form-tracking) | Form start / submit validation |
| 8.3 | [CTA tracking](#module-83-cta-tracking) | Buttons, links, banners, popups |
| 8.4 | [Scroll depth](#module-84-scroll-depth) | Scroll milestone events |
| 8.5 | [Internal search](#module-85-internal-search) | Site search interaction |
| 8.6 | [Interaction probes](#module-86-interaction-probes) | Phone, WhatsApp, dropdown, location, click-to-top |
| 8.7 | [Adobe Launch engine](#module-87-adobe-launch-engine) | `audit_type=launch` |
| 8.8 | [GTM engine](#module-88-gtm-engine) | `audit_type=gtm` |
| 8.9 | [AEP Web SDK engine](#module-89-aep-web-sdk-engine) | `audit_type=aep_websdk` |
| 9 | [Scenario persistence & classification](#module-9-scenario-persistence--classification) | Rows, filter keys, categories |
| 10 | [Scoring & aggregation](#module-10-scoring--aggregation) | Weighted health score |
| 11 | [Real-time progress](#module-11-real-time-progress) | WebSocket, logs, live partial results |
| 12 | [Results UI & filtering](#module-12-results-ui--filtering) | Diagnostic Score page |
| 13 | [Cancel & lifecycle](#module-13-cancel--lifecycle) | RUNNING → COMPLETED / CANCELLED |
| 14 | [Audit schedules](#module-14-audit-schedules) | Scheduled diagnosis runs |
| 15 | [Export & dashboard](#module-15-export--dashboard) | Excel, dashboard union |
| 16 | [Heal integration (adjacent)](#module-16-heal-integration-adjacent) | Post-diagnosis auto-heal |
| A | [Appendix: database tables](#appendix-database-tables) | Column reference |
| B | [Appendix: API reference](#appendix-api-reference) | Endpoints summary |
| C | [Appendix: platform capability matrix](#appendix-c-platform-capability-matrix) | Per-platform interaction support |
| D | [Appendix: backend file map](#appendix-d-backend-file-map) | Module → source files |
| R | [Document review](#document-review) | Gaps, migration notes, acceptance |

---

## End-to-end platform map

```mermaid
flowchart TB
    subgraph phase1 ["Phase 1 — Smart Scan"]
        M1[Module 1: Project entry]
        M2[Module 2: Smart Scan]
        M3[Module 3: Platform detection]
    end

    subgraph phase2config ["Phase 2 — Configuration"]
        M4[Module 4: Configure wizard]
        M5[Module 5: Taxonomy config]
        M6[Module 6: Scope gating]
    end

    subgraph phase2run ["Phase 2 — Execution"]
        M7[Module 7: Audit stage]
        M8[Module 8: Diagnosis stage]
        M9[Module 9: Scenario persistence]
        M10[Module 10: Scoring]
        M11[Module 11: Real-time progress]
    end

    subgraph phase2ui ["Phase 2 — Consumption"]
        M12[Module 12: Results UI]
        M15[Module 15: Export / dashboard]
        M16[Module 16: Heal]
    end

    M1 --> M2 --> M3
    M3 --> M4
    M4 --> M5
    M4 --> M6
    M6 --> M7 --> M8
    M8 --> M9 --> M10
    M8 --> M11
    M9 --> M12
    M10 --> M12
    M11 --> M12
    M12 --> M15
    M12 --> M16
```

---

## Module 0: Design principles

### Instance-agnostic classification

Every scenario row persisted during diagnosis **must** carry:

| Field | Set by | Consumed by |
|-------|--------|-------------|
| `interaction_filter_key` | Backend at emission time via DB resolver | Results filter, scope banner, heal bridge |
| `category` | Backend at emission time from engine/catalog | URL grouping, export headers |
| `element_metadata` | Backend collectors (structured JSON) | Resolver priority, display metadata |

### Classification priority (backend only)

When resolving `interaction_filter_key`, the engine applies **structured facts** in this order:

1. `element_metadata.link_kind` → DB mapping `link_kind_filter_key`
2. `element_metadata.interaction_kind` → DB mapping `interaction_kind_filter_key`
3. `element_metadata.placement_id` + `element_metadata.nav_role` → DB mapping `logo_home_rule`
4. `element_metadata.placement_id` → DB mapping `placement_filter_key`
5. `scenario_id` exact match → DB mapping `scenario_filter_key`
6. `scenario_id` prefix match → DB mapping `scenario_filter_key_prefix`
7. Unresolved → `interaction_filter_key: null` (**unclassified**; explicit admin bucket)

### Required behavior (no fallback chains)

| Situation | Required behavior |
|-----------|-------------------|
| Row has no `interaction_filter_key` | Excluded from scoped views; shown in **Unclassified** bucket |
| Filter key not in user's `interaction_scope` | Row hidden in scoped results |
| Unknown or inactive scope key at audit start | HTTP **422**; audit does not start |
| Engine not implemented for a filter key | Audit start returns `supported_interaction_keys`; UI states detection not enabled |
| Config API unavailable | UI shows explicit error; wizard does not render hard-coded key list |
| Define Goals metric missing for heal row | Technical Fix empty; heal blocked with explicit reason |

### Prohibited patterns (all modules)

| Prohibited | Replace with |
|------------|--------------|
| Regex on evidence/details/title to assign filter key | Persist `interaction_filter_key` at save time |
| Frontend `deriveInteractionType()` for filtering | Read persisted `interaction_filter_key`; label via taxonomy API |
| Frontend `mapScenarioToCategory()` for grouping | Read persisted `category` |
| Silent default to `"Page Load"` or `"Click"` when unclassified | Explicit `null` + Unclassified bucket |
| Hard-coded filter key arrays in application source | `audit_interaction_filter_keys` table + API |
| Site-specific path or label heuristics | Structured `element_metadata` + DB mappings |
| Mock or synthetic scenario data on engine failure | Explicit FAILED URL entry in `technical_details.failed_urls` |

---

## Module 1: Project & domain entry

### Purpose

Convert a user-entered domain/URL into a durable **project** record that anchors all subsequent scan and diagnosis runs.

### Functionality flow

```mermaid
sequenceDiagram
    participant User
    participant UI as frontend/app/page.tsx
    participant API as POST /api/projects
    participant DB as projects

    User->>UI: Enter URL, click Diagnose
    UI->>API: Create project (domain, name, industry)
    API->>DB: INSERT projects
    DB-->>UI: project_id
    UI->>UI: Trigger Smart Scan (Module 2)
```

### Operations

| Actor | Operation |
|-------|-----------|
| User | Enter domain; start Diagnose from dashboard |
| System | Derive `project_name` and `project_domain_url` from input |
| System | Log `activity_logs` entry for project creation |

### Configuration

| Source | Field | Notes |
|--------|-------|-------|
| User input | URL / domain | Normalized before persistence |
| `projects` | `platform`, `project_industry` | Set at creation or updated after scan |

### Backend handling

| Component | Path |
|-----------|------|
| UI entry | `frontend/app/page.tsx` — `handleStartSmartScan`, project create |
| Alternate entry | `frontend/components/create-project-form.tsx` — `SmartScanStep` |
| Model | `backend/models.py` — `ProjectDB` |
| Activity | `backend/services/activity_log_service.py` |

### Real-time usage example

```http
POST /api/projects
Content-Type: application/json

{
  "project_name": "Example Bank",
  "project_domain_url": "https://www.example.com",
  "platform": "Web",
  "project_industry": "Financial Services"
}
```

Response provides `id` used as `project_id` for all subsequent Diagnose calls.

### Instance-agnostic notes

- Project records are per-instance; no cross-instance project sharing.
- Domain normalization uses explicit URL rules (protocol, host); not site-specific content rules.

---

## Module 2: Smart Scan (Phase 1)

### Purpose

Fast, lightweight browser pass to detect **which analytics platforms exist** on a URL before full interaction diagnosis.

### Functionality flow

```mermaid
sequenceDiagram
    participant UI
    participant API as POST /api/quick-analytics-scan
    participant Svc as QuickAnalyticsScanService
    participant DB as quick_scan_sessions
    participant PW as Playwright

    UI->>API: { project_id, url }
    API->>DB: INSERT status=RUNNING
    API-->>UI: { scan_session_id }
    API->>Svc: Background thread
    Svc->>PW: Load page, collect signals
    Svc->>DB: progress updates
    Svc->>DB: status=COMPLETED, results_json
    Svc->>DB: UPDATE projects.project_detected_tools
    UI->>API: Poll GET .../status
    UI->>API: GET .../results
```

### Operations

| Phase | `current_phase` | Progress |
|-------|-----------------|----------|
| Initialize browser | `initializing` | 5–15% |
| Load & detect | `loading` | 20–70% |
| JS object analysis | `analyzing` | 80% |
| Finalize | `finalizing` | 90–100% |

### Configuration

| Source | Purpose |
|--------|---------|
| `quick_scan_sessions` | Session state, `results_json` |
| Web proxy settings (`/api/settings/integrations/web-proxy`) | Optional proxy for Playwright |
| Detection signal catalog | **Target:** shared DB catalog (see Module 0 review); today partially in service code |

### Backend handling

| Component | Path |
|-----------|------|
| Route | `backend/routers/base_routes.py` — `quick_analytics_scan` |
| Service | `backend/services/quick_analytics_scan_service.py` |
| Status | `backend/services/quick_scan_status_manager.py` |
| Thread entry | `run_quick_scan_in_thread()` |

### Database writes

| Table | Data |
|-------|------|
| `quick_scan_sessions` | `scan_session_id`, `project_id`, `url`, `status`, `progress_percentage`, `current_phase`, `current_activity`, `results_json`, **`scan_duration_seconds`** (planned), `start_time`, `completed_time`, `last_update` |
| `projects` | `project_analytics_tool`, `project_detected_tools` |
| `activity_logs` | `QUICK_SCAN_START`, `QUICK_SCAN_COMPLETE` |

### Real-time usage example

**Start scan:**

```http
POST /api/quick-analytics-scan
Content-Type: application/json

{
  "project_id": 42,
  "url": "https://www.example.com"
}
```

**Response:**

```json
{
  "scan_session_id": "qs_a1b2c3d4-...",
  "status": "RUNNING",
  "message": "Quick scan started"
}
```

**Poll status (every 500ms from UI):**

```http
GET /api/quick-analytics-scan/qs_a1b2c3d4-.../status
```

**Completed `results_json` shape (illustrative):**

```json
{
  "adobe_beacons_detected": true,
  "launch_container_detected": true,
  "rsids_found": ["exampleprod"],
  "websdk_detected": false,
  "js_objects": {
    "hasS": true,
    "hasSatellite": true,
    "hasAppMeasurement": true,
    "hasGoogleTagManager": false
  }
}
```

### Instance-agnostic notes

- Scan results are **detection flags** and structured lists (`rsids_found`, `js_objects`); UI maps flags to platform options for Module 4.
- On failure: persist explicit `error` on session; UI shows error message — **no synthetic pass results**.

---

## Module 3: Platform detection

### Purpose

Supplement Smart Scan with explicit launcher detection when the UI needs to confirm Adobe Launch vs GTM vs AEP before diagnosis configuration.

### Functionality flow

```mermaid
flowchart LR
    UI[Diagnostic Report step] --> API[POST /api/audit/detect-launchers]
    API --> Svc[launcher_detection_service.detect_launchers]
    Svc --> UI[Structured presence flags]
```

### Operations

| Input | Output |
|-------|--------|
| `url` | Structured booleans: Adobe Launch present, GTM present, AEP signals, etc. |

### Configuration

Optional; typically invoked from dashboard when scan results are ambiguous.

### Backend handling

| Component | Path |
|-----------|------|
| Route | `backend/routers/base_routes.py` — `detect_launchers_endpoint` |
| Service | `backend/services/launcher_detection_service.py` |

### Real-time usage example

```http
POST /api/audit/detect-launchers
Content-Type: application/json

{
  "url": "https://www.example.com"
}
```

### Instance-agnostic notes

- **Target state:** detection signals defined in a shared **detection signal catalog** (DB), same catalog used by Smart Scan and infrastructure scenarios.
- Response must be structured fields only; consumers must not parse free-text messages.

---

## Module 4: Configure diagnosis wizard

### Purpose

Collect user choices before full diagnosis: **platform**, **interaction types**, **audit depth**, and **infrastructure visibility**.

### Functionality flow

```mermaid
flowchart TD
    S1[Step 1: Platform] --> S2[Step 2: Interactions]
    S2 --> S3[Step 3: Depth]
    S3 --> S4[Step 4: Review & confirm]
    S4 --> API[POST /api/analytics-presence-audit/run]
```

### Operations

| Step | User action | Validation |
|------|-------------|------------|
| Platform | Select `adobe_launch`, `aep_websdk`, or `gtm` | Locked when scan detected single platform |
| Interactions | Multi-select filter keys from taxonomy API | **At least one** required on dashboard flow |
| Depth | `single`, `10`, `25`, `50`, `100`, `all` | Extended depths require admin role |
| Review | Confirm estimates | Duration/check estimates from scope + depth |

### Configuration

| Source | Used for |
|--------|----------|
| `GET /api/audit/interaction-filters` | Interaction picker labels, keys, sort order |
| `frontend/lib/audit-cost-estimate.ts` | UI estimates only (not backend SLA) |
| User role | Extended depth options |

### Backend handling

| Component | Path |
|-----------|------|
| Wizard UI | `frontend/components/audit-depth-dialog.tsx` |
| Dashboard inline wizard | `frontend/app/page.tsx` — platform + interaction scope before run |
| Interaction picker | `frontend/components/interaction-scope-picker.tsx` |
| Admin taxonomy UI | `frontend/components/audit-interaction-filters-settings.tsx` |
| Taxonomy load | `frontend/lib/audit-interaction-filter-config.ts` |
| Run trigger | `frontend/lib/audit-api.ts` — `runAnalyticsPresenceAudit` |

### Payload on confirm

```typescript
{
  depth: "25",
  auditType: "adobe_launch",       // maps to audit_type: "launch"
  interactionScope: ["page_load", "form", "cta"],
  showInfrastructureIssues: true
}
```

### Real-time usage example

After wizard confirm, UI navigates to `/audit?projectId=42&auditSessionId=...&interactionScope=page_load,form,cta`.

### Instance-agnostic notes

- Interaction options **must** load from Module 5 API; if load fails, wizard shows error — **no embedded key list**.
- Platform labels are product constants; platform **capability matrix** (which keys each platform supports) should come from API in target state.

---

## Module 5: Interaction taxonomy & configuration

> **Deep dive:** [Interaction-Engine-Architecture.md §4](./Interaction-Engine-Architecture.md#4-taxonomy-registry-module-a)

### Purpose

Central, instance-local registry of interaction filter keys and resolver mappings — the **single source of truth** for taxonomy across wizard, backend gating, results filtering, and heal bridging.

### Functionality flow

```mermaid
flowchart TB
    Admin[Admin CRUD UI / API] --> DB[(audit_interaction_filter_keys\naudit_interaction_filter_mappings)]
    DB --> Svc[audit_interaction_filter_service]
    Svc --> Cache[In-memory cache per instance]
    Cache --> BE[Backend engines + scope runner]
    Cache --> FE[Frontend wizard + results]
```

### Operations

| Operation | Endpoint |
|-----------|----------|
| Read full config | `GET /api/audit/interaction-filters` |
| Replace config | `PUT /api/audit/interaction-filters` |
| CRUD keys | `POST/PATCH/DELETE /api/audit/interaction-filters/keys[...]` |
| CRUD mappings | `POST/PATCH/DELETE /api/audit/interaction-filters/mappings[...]` |
| Bootstrap on startup | `bootstrap_audit_interaction_filters()` in `backend/main.py` |

### Configuration schema

**Table: `audit_interaction_filter_keys`**

| Column | Purpose |
|--------|---------|
| `key` | Stable identifier (e.g. `page_load`, `form`, `cta`) |
| `label` | User-facing label in wizard and results banner |
| `description` | Optional help text |
| `engine_gate` | Backend engine gate id (Module 6) |
| `is_active` | Included in validation and UI when true |
| `sort_order` | Wizard display order |

**Table: `audit_interaction_filter_mappings`**

| Column | Purpose |
|--------|---------|
| `mapping_kind` | Resolver type (see below) |
| `source_key` | Lookup key |
| `target_key` | Resolved `interaction_filter_key` |
| `canonical_trigger` | Optional trigger token (logo home rule) |
| `is_active`, `sort_order` | Admin control |

**Mapping kinds (instance-agnostic resolver types)**

| `mapping_kind` | Resolves from |
|----------------|---------------|
| `scenario_filter_key` | Exact `scenario_id` |
| `scenario_filter_key_prefix` | `scenario_id` prefix |
| `link_kind_filter_key` | `element_metadata.link_kind` |
| `placement_filter_key` | `element_metadata.placement_id` |
| `interaction_kind_filter_key` | `element_metadata.interaction_kind` |
| `logo_home_rule` | `placement_id` + `nav_role` pair |
| `default_click_filter_key` | Default when click scenario unmatched |
| `filter_key_to_issue_type` | Heal issue type bridge |

### Backend handling

| Component | Path |
|-----------|------|
| Service | `backend/services/audit_interaction_filter_service.py` |
| Model / resolver | `backend/services/audit_interaction_filter_mappings.py` — `AuditInteractionFilters.resolve_filter_key()` |
| Seed defaults | `backend/services/audit_interaction_filter_defaults.py` (**seed only**, not runtime) |
| Repository | `backend/repositories/audit_interaction_filter_repository.py` |
| Routes | `backend/routers/audit_interaction_filter_routes.py` |

### Real-time usage example

**Read taxonomy (frontend on app load):**

```http
GET /api/audit/interaction-filters
```

**Add a new interaction type on an instance (admin):**

```http
POST /api/audit/interaction-filters/keys
Content-Type: application/json

{
  "key": "video_play",
  "label": "Video play interaction",
  "engine_gate": "video_tracking",
  "is_active": true,
  "sort_order": 15
}
```

**Map a scenario to the new key:**

```http
POST /api/audit/interaction-filters/mappings
Content-Type: application/json

{
  "mapping_kind": "scenario_filter_key",
  "source_key": "video_start_tracking",
  "target_key": "video_play",
  "is_active": true,
  "sort_order": 0
}
```

### Instance-agnostic notes

- Each deployment owns its taxonomy rows; instances can differ without code changes.
- Deactivating a key (`is_active=false`) removes it from validation and UI — **no silent substitution** to another key.

---

## Module 6: Interaction scope & engine gating

> **Deep dive:** [Interaction-Engine-Architecture.md §5](./Interaction-Engine-Architecture.md#5-scope--engine-gating-module-b)

### Purpose

Before Playwright runs, map the user's selected `interaction_scope` keys to **engine gates** so only requested interaction modules execute.

### Functionality flow

```mermaid
flowchart TD
    Req[interaction_scope in POST /run] --> Val[validate_interaction_scope_keys]
    Val -->|unknown key| E422[HTTP 422]
    Val -->|ok| Runner[InteractionScopeRunner]
    Runner --> Gates[engine_gates_for_scope from DB engine_gate]
    Gates --> Eng[Engines call gate helpers]
    Eng -->|in scope| Run[Execute engine]
    Eng -->|out of scope| Skip[Log skip + record in skipped_engines]
```

### Engine gates (DB `engine_gate` column)

| Gate id | Filter keys (seed defaults) | Execution module | Cost profile |
|---------|----------------------------|------------------|--------------|
| `infrastructure_audit` | `page_load` | Tag presence, RSID, pageName, 404 (base URL) | Light |
| `form_tracking` | `form` | `form_tracking_engine.py` | Medium |
| `scroll_depth` | `scroll` | Scroll milestone analysis in platform engines | Medium |
| `internal_search` | `search` | `_try_internal_search` — **AEP engine only today** | Medium |
| `cta_tracking` | `cta`, `text_link`, `hero_banner`, `popup`, `logo_home`, `click_phone`, `click_whatsapp` | `cta_tracking_engine.py` (heavy) **or** phone/WhatsApp probes when only tel/WhatsApp keys scoped | Heavy / Light |
| `hover_probe` | `hover` | **Not implemented** — selecting `hover` currently runs full CTA engine via `FULL_CTA_TRACKING_KEYS` | — |
| `dropdown_probe` | `dropdown` | `interaction_probes/dropdown_probe.py` | Light |
| `location_probe` | `location` | `interaction_probes/location_probe.py` | Light |
| `click_to_top_probe` | `click_to_top` | `interaction_probes/click_to_top_probe.py` | Light |

### Scope → execution mapping (code today)

`InteractionScopeRunner` resolves gates from DB (`engine_gates_for_scope`). Additional **hard-coded frozensets** in `audit_interaction_scope.py` still control which keys trigger the heavy CTA sweep:

| Constant | Keys | Purpose |
|----------|------|---------|
| `FULL_CTA_TRACKING_KEYS` | `cta`, `text_link`, `hero_banner`, `popup`, `logo_home`, `hover` | `full_cta_tracking_enabled()` |
| `INTERACTION_PROBE_KEYS` | `click_phone`, `click_whatsapp`, `dropdown`, `location`, `click_to_top` | `interaction_probes_enabled()` |

> **Target (Module 0):** Move `FULL_CTA_TRACKING_KEYS`, `INTERACTION_PROBE_KEYS`, and per-key platform support into DB columns (`execution_profile`, `gate_group`, `supported_platforms`). Until then, adding a new interaction type may require **both** a DB row and a code change to these frozensets — document as technical debt, not instance configuration.

### Operations

| `interaction_scope` value | Behavior |
|---------------------------|----------|
| `null` / omitted | All engine gates run (full unrestricted audit) |
| `[]` empty list | No interaction engines run |
| `["page_load", "form"]` | Only infrastructure + form engines |

### Configuration

- Keys and `engine_gate` from Module 5 tables.
- Persisted on audit row: `analytics_presence_audits.interaction_scope`.
- After run: `technical_details.ran_engines`, `technical_details.skipped_engines`.

### Backend handling

| Component | Path |
|-----------|------|
| Scope runner | `backend/services/audit_interaction_scope.py` |
| Validation at run | `backend/routers/base_routes.py` — `run_analytics_presence_audit` |
| Engine calls | `advanced_analytics_audit_engine.py`, `aep_websdk_audit_engine.py` |

### Real-time usage example

**Scoped diagnosis request:**

```http
POST /api/analytics-presence-audit/run
Content-Type: application/json

{
  "project_id": 42,
  "url": "https://www.example.com",
  "audit_type": "launch",
  "audit_depth": "single",
  "interaction_scope": ["page_load", "cta", "scroll"],
  "show_infrastructure_issues": true
}
```

**Invalid key (instance-agnostic rejection):**

```http
HTTP/1.1 422 Unprocessable Entity

{
  "detail": "Unknown or inactive interaction_scope keys: video_play"
}
```

### Instance-agnostic notes

- Scope validation always reads **active keys from DB** for that instance.
- Out-of-scope scenario rows filtered via `filter_out_of_scope_interaction_scenarios` using **hard-coded click/scroll scenario id lists** today — **target:** filter by persisted `interaction_filter_key` only (Appendix C).

---

## Module 7: Audit stage (URL preparation)

### Purpose

**Stage `audit`** in workflow timing: normalize the base URL, discover pages to test, dedupe, filter unreachable URLs, apply depth cap — before any Playwright diagnosis.

### Functionality flow

```mermaid
flowchart TD
    Start[create_comprehensive_audit] --> Norm[Normalize URL]
    Norm --> Mode{URL source}
    Mode -->|explicit urls[]| List[Use provided list — no crawl expansion when scoped]
    Mode -->|single depth| One[Single URL only]
    Mode -->|multi depth| Crawl[Crawl + dedupe + reachability]
    Crawl --> Cap[Apply depth limit]
    List --> Ready[urls_to_process]
    One --> Ready
    Cap --> Ready
    Ready --> Diagnosis[Start STAGE_DIAGNOSIS]
```

### Depth → page limit mapping

| `audit_depth` | Max pages |
|---------------|-----------|
| `single` | 1 |
| `10` | 10 |
| `25` | 25 |
| `50` | 50 |
| `100` | 100 |
| `all` / `entire` | 100000 (high cap) |

### Operations

| Condition | Crawl behavior |
|-----------|----------------|
| `audit_depth=single` | No crawl |
| Explicit `urls[]` + scoped `interaction_scope` | Use list as-is (no site expansion) |
| Multi-page depth | Crawl from base URL, dedupe, reachability filter, cap |

### Configuration

- `audit_depth` from wizard (Module 4).
- Optional `urls[]` on run request for re-audit of known page set.
- Persisted immediately: `technical_details.requested_urls`.

### Backend handling

| Component | Path |
|-----------|------|
| Orchestrator | `backend/services/comprehensive_audit_service.py` — `create_comprehensive_audit` |
| Depth limit | `_convert_audit_depth_to_limit` |
| Timing | `backend/services/audit_workflow_timing.py` — `STAGE_AUDIT` |

### Real-time usage example

**Multi-page with explicit URLs (re-audit):**

```http
POST /api/analytics-presence-audit/run
Content-Type: application/json

{
  "project_id": 42,
  "url": "https://www.example.com",
  "urls": [
    "https://www.example.com/",
    "https://www.example.com/personal/accounts",
    "https://www.example.com/business"
  ],
  "audit_type": "launch",
  "audit_depth": "25",
  "interaction_scope": ["form", "cta"]
}
```

**WebSocket status during audit stage:**

```json
{
  "type": "audit_status_update",
  "data": {
    "status": "RUNNING",
    "progress_percentage": 0,
    "current_activity": "Discovered 25 unique URLs, starting audit...",
    "total_urls": 25,
    "completed_urls": 0
  }
}
```

### Instance-agnostic notes

- URL discovery exclusions must be **configuration-driven** (per-instance crawl rules table), not embedded site-specific path lists.
- Failed crawl: record explicit error in logs; proceed with normalized base URL only if product policy allows — **never inject mock scenarios**.

---

## Module 8: Diagnosis stage (orchestration)

### Purpose

**Stage `diagnosis`**: run platform-specific Playwright engines across `urls_to_process` with concurrency control, scope gating, live persistence, and aggregation.

### Functionality flow

```mermaid
flowchart TB
    Orch[ComprehensiveAuditService] --> Browser[Shared Chromium browser]
    Orch --> Batch[URL batches MAX_CONCURRENT_AUDITS=6]
    Batch --> Sel{audit_type}
    Sel -->|aep_websdk| AEP[AepWebSdkAuditEngine]
    Sel -->|launch / gtm| Adv[AdvancedAnalyticsAuditEngine]
    AEP --> Sub[Sub-engines per scope]
    Adv --> Sub
    Sub --> Live[_persist_completed_url_live]
    Live --> WS[WebSocket + audit_session_logs]
    Sub --> Final[Final aggregation]
```

### Operations

| Parameter | Default | Source |
|-----------|---------|--------|
| `MAX_CONCURRENT_AUDITS` | 6 URLs parallel | `comprehensive_audit_service.py` |
| `MAX_CONCURRENT_PAGES` | Semaphore per browser | Same |
| `max_concurrent` | Request body (1–10) | Client override |

### Configuration

- `audit_type`: `launch`, `gtm`, `aep_websdk`
- `interaction_scope_runner` attached to engine instance
- `show_infrastructure_issues` controls infra row visibility in UI (Module 12)

### Backend handling

| Component | Path |
|-----------|------|
| Orchestrator | `backend/services/comprehensive_audit_service.py` |
| Per-URL dispatch | `_process_single_url`, `_process_url_batch` |
| Live save | `_persist_completed_url_live` |
| Engines | Modules 8.1–8.9 |

### Real-time usage example

**Immediate run response:**

```json
{
  "audit_session_id": "audit_sess_9f3e...",
  "audit_id": 1287,
  "status": "RUNNING",
  "message": "Analytics presence audit started"
}
```

**Per-URL completion log (`audit_session_logs.data`):**

```json
{
  "total_urls": 10,
  "completed_urls": 3,
  "completed_url_result": {
    "url": "https://www.example.com/personal",
    "health_score_partial": 72,
    "scenarios_saved": 14
  }
}
```

---

## Module 8.1: Infrastructure / page load

### Purpose

Validate tag presence, library load, RSID, pageName, duplicate beacons, 404 error-page tagging — gated by `page_load` in scope (gate: `infrastructure_audit`).

### Functionality flow

```mermaid
flowchart LR
    Page[Load page] --> Net[Network + DOM collectors]
    Net --> Ev[Evidence bundle]
    Ev --> Scenarios[Infrastructure scenario rows]
    Scenarios --> Tag[Assign interaction_filter_key=page_load via DB mapping]
```

### Scenario examples (structured ids)

| `scenario_id` | Emits when |
|---------------|------------|
| `adobe_analytics_beacons` | `/b/ss/` beacons observed |
| `adobe_launch` | Launch container scripts loaded |
| `rsid_detection` | RSID extracted from beacon params |
| `pagename_detection` | pageName parameter present |
| `multiple_report_suite` | More than one RSID on page |
| `gtm_tag_presence` | GTM container detected (GTM platform) |
| `aep_page_view` | AEP XDM page view (AEP platform) |

### Configuration

- Scenario → filter key via `scenario_filter_key` mappings in Module 5.
- Infrastructure scenario id list for UI hiding: `backend/services/audit_infrastructure_scenarios.py` — **target:** move to DB catalog.

### Backend handling

| Platform | Path |
|----------|------|
| Adobe / GTM | `advanced_analytics_audit_engine.py` — `_generate_scenario_results`, `_detect_adobe_analytics` |
| AEP | `aep_websdk_audit_engine.py` |
| 404 | `page404_tracking_engine.py` (base URL only) |

### Real-time usage example

**Scenario row persisted:**

```json
{
  "scenario_id": "rsid_detection",
  "scenario_title": "RSID Detection and Validation",
  "status": "PASS",
  "interaction_filter_key": "page_load",
  "category": "Tag Presence Audit",
  "source_url": "https://www.example.com/",
  "evidence": ["exampleprod"],
  "element_metadata": null
}
```

### Instance-agnostic notes

- Status derived from **structured evidence counts**, not page title or URL path heuristics.
- Anti-bot challenge: set explicit `challenge_detected` flag → `WARN` with structured reason — not fake `PASS`.

---

## Module 8.2: Form tracking

### Purpose

Detect forms, simulate fill/submit, validate form-start and form-complete analytics signals.

### Functionality flow

```mermaid
flowchart TD
    Gate{form in scope?} -->|no| Skip[Skip form_tracking engine]
    Gate -->|yes| Find[Discover forms in DOM]
    Find --> Interact[Fill + submit via Playwright]
    Interact --> Beacons[Capture form beacons / data layer]
    Beacons --> Rows[form_tracking_* scenarios]
    Rows --> Key[interaction_filter_key=form via DB mapping]
```

### Configuration

- Scope key: `form`
- Mapping prefix: `form_tracking_` → `form` (`scenario_filter_key_prefix`)
- `element_metadata`: form index, phase (`start`, `submit`)

### Backend handling

| Component | Path |
|-----------|------|
| Engine | `backend/services/form_tracking_engine.py` |
| Gate | `form_tracking_enabled()` in `audit_interaction_scope.py` |

### Real-time usage example

```json
{
  "scenario_id": "form_tracking_0_start",
  "status": "PASS",
  "interaction_filter_key": "form",
  "category": "Form & Engagement Tracking Audit",
  "element_metadata": {
    "form_index": 0,
    "phase": "start"
  }
}
```

---

## Module 8.3: CTA tracking

### Purpose

Exercise clickable elements (buttons, text links, hero banners, popups, logo/home) and validate interaction beacons or data layer events.

### Functionality flow

```mermaid
flowchart TD
    Gate{CTA keys in scope?} -->|no| Skip[Skip cta_tracking engine]
    Gate -->|yes| Discover[Discover clickable elements]
    Discover --> Meta[Set element_metadata: link_kind, placement_id, interaction_kind]
    Meta --> Click[Playwright click / hover]
    Click --> Validate[Match beacons to interaction]
    Validate --> Resolve[resolve_filter_key via Module 5]
    Resolve --> Save[Persist scenario row]
```

### Structured `element_metadata` (required for classification)

| Field | Example values |
|-------|----------------|
| `link_kind` | `tel`, `whatsapp`, `text_link`, `internal_campaign` |
| `placement_id` | `hero_banner`, `header_nav`, `carousel` |
| `interaction_kind` | `popup`, `dropdown` |
| `nav_role` | `logo_home` (with `placement_id=header_nav`) |

### Configuration

- DB mappings: `link_kind_filter_key`, `placement_filter_key`, `interaction_kind_filter_key`, `logo_home_rule`, `default_click_filter_key`
- Scope keys: `cta`, `text_link`, `hero_banner`, `popup`, `logo_home`, `hover` (full engine); phone/WhatsApp may use lightweight probes when only those keys selected

### Backend handling

| Component | Path |
|-----------|------|
| Engine | `backend/services/cta_tracking_engine.py` |
| Placement | `backend/services/cta_placement.py` |
| Gate | `full_cta_tracking_enabled()` |

### Real-time usage example

```json
{
  "scenario_id": "cta_interaction_3",
  "status": "WARN",
  "interaction_filter_key": "hero_banner",
  "category": "Interaction Tracking Audit",
  "element_metadata": {
    "link_kind": "text_link",
    "placement_id": "hero_banner",
    "cta_label": "Open an account"
  },
  "evidence": ["No link beacon within 3000ms"]
}
```

### Instance-agnostic notes

- Classification uses **`element_metadata` + DB resolver** — never parse `Placement:` strings from evidence at filter time.

---

## Module 8.4: Scroll depth

### Purpose

Scroll page to configured milestones; validate scroll depth analytics events.

### Scope key

`scroll` → gate `scroll_depth`

### Backend handling

| Component | Path |
|-----------|------|
| Engine | Scroll logic in platform engines |
| Output filter | `should_emit_scroll_tracking_scenario`, `is_scroll_tracking_scenario_id` — **target:** DB `scenario_id_patterns` |

### Real-time usage example

```json
{
  "scenario_id": "scroll_depth_tracking",
  "status": "PASS",
  "interaction_filter_key": "scroll",
  "category": "Form & Engagement Tracking Audit"
}
```

---

## Module 8.5: Internal search

### Purpose

Locate site search input, submit a query, validate internal search analytics signals for the selected platform.

### Functionality flow

```mermaid
flowchart TD
    Gate{search in interaction_scope?} -->|no| Skip[internal_search_enabled → skip]
    Gate -->|yes| Platform{audit_type}
    Platform -->|aep_websdk| Try[_try_internal_search page]
    Try --> Classify[Classify /ee payloads as internal_search in XDM]
    Classify --> Row[aep_internal_search_classified scenario]
    Platform -->|launch / gtm| NotImpl[No search runner invoked — gate logs skip]
```

### Operations

| Platform | `audit_type` | Behavior when `search` scoped |
|----------|--------------|-------------------------------|
| AEP Web SDK | `aep_websdk` | Playwright finds search input, submits query; classifies Edge `/ee` events |
| Adobe Launch | `launch` | `internal_search_enabled()` returns true but **no search probe runs** in `AdvancedAnalyticsAuditEngine` |
| GTM | `gtm` | Same as Launch — **not implemented** |

### Configuration

| Source | Purpose |
|--------|---------|
| Scope key | `search` |
| DB gate | `engine_gate = internal_search` |
| DB mapping | `scenario_filter_key` → `aep_internal_search_classified` → `search` |

### Backend handling

| Component | Path |
|-----------|------|
| Gate | `internal_search_enabled()` in `audit_interaction_scope.py` |
| AEP search attempt | `_try_internal_search()` in `aep_websdk_audit_engine.py` |
| Scenario emission | `_generate_aep_scenario_results()` — internal search classified row |

### Real-time usage example

**AEP scoped search audit:**

```http
POST /api/analytics-presence-audit/run
Content-Type: application/json

{
  "project_id": 42,
  "url": "https://www.example.com",
  "audit_type": "aep_websdk",
  "audit_depth": "single",
  "interaction_scope": ["page_load", "search"]
}
```

**Scenario row (structured):**

```json
{
  "scenario_id": "aep_internal_search_classified",
  "status": "PASS",
  "interaction_filter_key": "search",
  "category": "Interaction Tracking Audit",
  "evidence": ["Internal search events: 1"],
  "details": "Internal search events detected"
}
```

### Instance-agnostic notes

- Search validation must use **structured XDM / beacon fields** (`eventType`, `xdm.siteSearch`, classified `ee_counts`) — not URL path or page title heuristics.
- When search is scoped on Launch/GTM today, the audit completes without a search scenario row — **target:** explicit `NOT_IMPLEMENTED` scenario with `interaction_filter_key=search` and `status=INFO` so the UI shows a clear gap per platform (no silent skip).
- Do not substitute a PASS when no search interaction was attempted.

---

## Module 8.6: Interaction probes

### Purpose

Run **lightweight, targeted** Playwright checks for specific interaction types without invoking the full-page CTA discovery engine (`cta_tracking_engine.py`).

### Package structure

```
backend/services/interaction_probes/
├── runner.py                 # Orchestrator: scope-gated probe dispatch
├── probe_common.py           # Shared probe helpers
├── probe_config.py           # Selector / host registries (instance-overridable via project_config)
├── beacon_capture.py         # Capture beacons during probe click
├── link_utils.py             # Structured link classification helpers
├── phone_whatsapp_probe.py   # click_phone, click_whatsapp
├── dropdown_probe.py         # dropdown
├── location_probe.py         # location
└── click_to_top_probe.py     # click_to_top
```

### Functionality flow

```mermaid
flowchart TD
    Adv[AdvancedAnalyticsAuditEngine] --> Gate{interaction_probes_enabled?}
    Gate -->|no| Skip[Skip all probes]
    Gate -->|yes| Run[run_interaction_probes page, scope_runner]
    Run --> Phone{click_phone in scope?}
    Run --> WA{click_whatsapp in scope?}
    Run --> DD{dropdown gate?}
    Run --> Loc{location gate?}
    Run --> Top{click_to_top gate?}
    Phone --> PW[phone_whatsapp_probe]
    WA --> PW
    DD --> DP[dropdown_probe]
    Loc --> LP[location_probe]
    Top --> CT[click_to_top_probe]
    PW --> Tax[apply_interaction_filter_keys]
    DP --> Tax
    LP --> Tax
    CT --> Tax
```

### Operations

| Scope key | Probe module | `engine_gate` (DB) | Platforms |
|-----------|--------------|-------------------|-----------|
| `click_phone` | `phone_whatsapp_probe.py` | `cta_tracking` | Launch, GTM only |
| `click_whatsapp` | `phone_whatsapp_probe.py` | `cta_tracking` | Launch, GTM only |
| `dropdown` | `dropdown_probe.py` | `dropdown_probe` | Launch, GTM only |
| `location` | `location_probe.py` | `location_probe` | Launch, GTM only |
| `click_to_top` | `click_to_top_probe.py` | `click_to_top_probe` | Launch, GTM only |
| `hover` | — | `hover_probe` | **No probe file** — use dedicated hover module (target) |

**AEP Web SDK:** `AepWebSdkAuditEngine` does **not** call `run_interaction_probes()` — phone, dropdown, location, and click-to-top are **not diagnosed** on AEP audits today.

### Configuration

**Per-instance probe selectors** (`probe_config.py` defaults, overridable via `project_config` passed to runner):

| Config key | Purpose |
|------------|---------|
| `location_controls` | List of `{selector, label}` for branch/location UI |
| `back_to_top_controls` | List of `{selector, label}` for scroll-to-top controls |
| `whatsapp_hosts` | Allowed WhatsApp link hosts (`wa.me`, etc.) |
| `whatsapp_schemes` | Allowed URL schemes (`whatsapp`) |

**Target:** Persist probe selector registries in a DB table (`interaction_probe_selectors`) keyed by `interaction_filter_key` so each instance configures selectors via admin API — not embedded defaults only.

### Backend handling

| Component | Path |
|-----------|------|
| Orchestrator entry | `advanced_analytics_audit_engine._run_interaction_probes()` |
| Runner | `interaction_probes/runner.py` — `run_interaction_probes()` |
| Scope gate | `interaction_probes_enabled()` in `audit_interaction_scope.py` |
| Classification | `apply_interaction_filter_keys()` in `audit_interaction_taxonomy.py` |

### Real-time usage example

**Scoped probe-only audit (no full CTA sweep):**

```http
POST /api/analytics-presence-audit/run
Content-Type: application/json

{
  "project_id": 42,
  "url": "https://www.example.com/contact",
  "audit_type": "launch",
  "audit_depth": "single",
  "interaction_scope": ["click_phone", "click_whatsapp"]
}
```

`full_cta_tracking_enabled()` returns **false** (no `FULL_CTA_TRACKING_KEYS` match). `interaction_probes_enabled()` returns **true** — only tel/WhatsApp probes run.

**Probe scenario row:**

```json
{
  "scenario_id": "click_to_phone_tracking",
  "status": "PASS",
  "interaction_filter_key": "click_phone",
  "category": "Interaction Tracking Audit",
  "element_metadata": {
    "link_kind": "tel",
    "href": "tel:+18001234567"
  },
  "evidence": ["/b/ss/ link beacon within 3000ms"]
}
```

### Instance-agnostic notes

- Probes classify interactions via **`element_metadata.link_kind`** and DB `link_kind_filter_key` mappings — not by parsing evidence strings at filter time.
- Selector lists in `probe_config.py` are **deployment defaults**; instances with different DOM patterns must override via `project_config` (target: DB-backed selector registry).
- On probe failure: emit explicit `FAIL` or `WARN` with structured reason — **no synthetic PASS** and no fallback to CTA engine unless user scoped CTA keys.
- `hover` must not remain routed through the full CTA engine long term; add `hover_probe.py` with `mouseover` + beacon capture gated by `hover_probe`.

---

## Module 8.7: Adobe Launch engine

### Purpose

Full diagnosis for Adobe Launch + Adobe Analytics (`audit_type=launch`).

### Entry point

`AdvancedAnalyticsAuditEngine.run_comprehensive_audit(url, audit_logger, audit_session_id, base_url)`

### Sub-engine execution order (when in scope)

Launch path (`audit_type=launch`) in `AdvancedAnalyticsAuditEngine.run_comprehensive_audit`:

1. Stealth browser + consent cookies (`_initialize_browser`, `_apply_tracking_consent_cookies`)
2. Adobe Analytics / Launch detection (`_detect_adobe_analytics`) — infrastructure scenarios
3. CTA tracking (`_run_cta_tracking_analysis`) — if `full_cta_tracking_enabled`
4. Form tracking (`_run_form_tracking_analysis`) — if `form_tracking_enabled`
5. Scroll depth (`_run_scroll_depth_analysis`) — if `scroll_depth_enabled`
6. Interaction probes (`_run_interaction_probes`) — if `interaction_probes_enabled`
7. 404 error-page tagging (`_run_404_tracking_analysis`) — base URL only, if `infrastructure_enabled`
8. Late signal reconciliation (`_reconcile_late_detection_signals`)
9. Scenario assembly, scope filter, weighted score

**Not in Launch path today:** internal search (Module 8.5) — scoped `search` key does not invoke a runner.

### Cancellation checkpoints

Engine checks `ComprehensiveAuditService.is_audit_cancelled(audit_session_id)` after each major phase — exits with `_create_cancelled_result` without partial mock data.

### Backend handling

`backend/services/advanced_analytics_audit_engine.py` — sets `self.interaction_scope_runner` from orchestrator.

---

## Module 8.8: GTM engine

### Purpose

Diagnosis for Google Tag Manager + GA4 (`audit_type=gtm`) using the same orchestration shell with GTM-specific scenario ids (`gtm_cta_*`, `gtm_tag_presence`, GA4 scenarios).

### Entry point

`AdvancedAnalyticsAuditEngine(..., audit_type="gtm")`

### Backend handling

Same file as Module 8.7; GTM-specific collectors and `_generate_ga4_scenarios`.

---

## Module 8.9: AEP Web SDK engine

### Purpose

Diagnosis for Adobe Experience Platform Web SDK (`audit_type=aep_websdk`) — Alloy, Edge `/interact` / `/ee`, XDM payloads, datastream config ID.

### Entry point

`AepWebSdkAuditEngine.run_comprehensive_audit(url, audit_logger, audit_session_id, base_url)`

### Sub-engine execution order (when in scope)

1. Browser init + AEP detection (`_detect_aep_websdk`)
2. CTA tracking (`_run_cta_tracking_analysis`) — if `full_cta_tracking_enabled`
3. Form tracking (`_run_form_tracking_analysis`) — if `form_tracking_enabled`
4. Scroll depth (`_run_scroll_depth_analysis`) — if `scroll_depth_enabled`
5. Internal search attempt during detection — if `internal_search_enabled` (`_try_internal_search`)
6. 404 tagging — base URL, if `infrastructure_enabled`
7. `_generate_aep_scenario_results` + `filter_out_infrastructure_scenarios` + `filter_out_of_scope_interaction_scenarios`

**Not in AEP path today:** `interaction_probes` (Module 8.6) — phone, WhatsApp, dropdown, location, click-to-top.

### Platform-specific signals

| Signal | Collector |
|--------|-----------|
| `window.alloy` | JS evaluation in detection phase |
| Edge `/interact`, `/ee` | Network listener |
| XDM page view | `_has_valid_page_view_in_xdm` |
| Classified interactions | `ee_counts` by interaction type |

### Backend handling

`backend/services/aep_websdk_audit_engine.py` — separate from Launch/GTM shell; shares form/scroll/CTA helper method names but uses AEP beacon semantics.

### Real-time usage example

```http
POST /api/analytics-presence-audit/run
Content-Type: application/json

{
  "project_id": 42,
  "url": "https://www.example.com",
  "audit_type": "aep_websdk",
  "audit_depth": "single",
  "interaction_scope": ["page_load", "form", "scroll", "search"]
}
```

### Instance-agnostic notes

- AEP scenario ids use `aep_*` prefix; resolver mappings in Module 5 map them to shared filter keys (`form`, `scroll`, `search`, etc.).
- Parity target: invoke shared `interaction_probes` package with AEP beacon capture adapter — no duplicate probe logic per platform.

---

## Module 9: Scenario persistence & classification

### Purpose

Write per-check rows to `analytics_presence_scenarios` with full classification metadata for instance-agnostic consumption downstream.

### Functionality flow

```mermaid
sequenceDiagram
    participant Engine
    participant Resolver as AuditInteractionFilters
    participant DB as analytics_presence_scenarios

    Engine->>Engine: Build scenario dict
    Engine->>Resolver: resolve_filter_key(scenario_id, element_metadata)
    Resolver-->>Engine: interaction_filter_key | null
    Engine->>DB: INSERT row (live, per URL)
    Note over DB: Final replace with canonical set at audit end
```

### Row contract

| Column | Required | Notes |
|--------|----------|-------|
| `scenario_id` | Yes | Stable id for mapping |
| `scenario_title` | Yes | Display |
| `status` | Yes | PASS, WARN, FAIL, INFO, ORPHAN |
| `interaction_filter_key` | When classifiable | null = unclassified |
| `category` | Yes | Persisted at write time |
| `source_url` | Yes | Per-page attribution |
| `element_metadata` | When interaction row | Structured classification input |
| `evidence` | Recommended | JSON list of structured strings |
| `details`, `recommendation` | Optional | Human-readable |

### Backend handling

| Component | Path |
|-----------|------|
| Live persist | `comprehensive_audit_service._persist_completed_url_live` |
| Model | `models.AnalyticsPresenceScenarioDB` |
| Out-of-scope filter | `filter_out_of_scope_interaction_scenarios` |

### Real-time usage example

**Fetch scenarios during live run:**

```http
GET /api/analytics-presence-audit/1287/scenarios
```

Response grows as each URL completes while `overall_status=RUNNING`.

---

## Module 10: Scoring & aggregation

### Purpose

Compute weighted **health score** and category breakdown from scenario statuses; set final `overall_status`.

### Formula (PRD)

```
Health = Σ(category_score × category_weight) / Σ(weights) × 100

Status points: PASS=1.0, WARN=0.5, FAIL/ORPHAN/INFO=0.0
```

### Category weights (target: DB-configurable)

| Category | Weight |
|----------|--------|
| Tag Presence Audit | 1.5 |
| Library Validation | 1.4 |
| Interaction Tracking Audit | 1.2 |
| Form & Engagement Tracking Audit | 1.2 |
| Error Detection | 1.3 |
| Tracking Stability Audit | 1.1 |
| Tag Firing Behavior | 1.3 |

### Overall status bands

| Health score | `overall_status` |
|--------------|------------------|
| ≥ 90 | COMPLETED |
| ≥ 75 | COMPLETED |
| ≥ 60 | WARN |
| ≥ 40 | WARN |
| < 40 | FAIL |

### Backend handling

| Component | Path |
|-----------|------|
| Engine calculation | `advanced_analytics_audit_engine._calculate_weighted_score` |
| API read snapshot | `audit_weighted_scoring.build_weighted_audit_snapshot` |
| Persisted | `analytics_presence_audits.health_score`, `evidence_summary.category_scores`, `performance_metrics` |

### Real-time usage example

**Partial score during run (`evidence_summary`):**

```json
{
  "live_partial": true,
  "pages_scanned": 3,
  "total_pages": 10,
  "category_scores": {
    "Tag Presence Audit": 85,
    "Interaction Tracking Audit": 60
  }
}
```

---

## Module 11: Real-time progress

### Purpose

Stream diagnosis progress to the UI via WebSocket and pollable logs/status endpoints.

### Channels

| Channel | Path | Payload |
|---------|------|---------|
| WebSocket | `/ws/audit/{audit_session_id}` | `audit_status_update`, `scenario_update`, `audit_completed` |

Router: `backend/routers/websocket_routes.py` — prefix `/ws`, endpoint `/audit/{audit_session_id}`.
| Poll status | `GET /api/analytics-presence-audit/{session}/status` | Progress, counts |
| Poll logs | `GET /api/analytics-presence-audit/{session}/logs` | Structured log lines |

### Functionality flow

```mermaid
sequenceDiagram
    participant UI as audit-loading.tsx
    participant WS as audit-websocket.ts
    participant API as REST logs/status
    participant Orch as ComprehensiveAuditService
    participant DB as audit_session_logs

    Orch->>DB: INSERT log rows
    Orch->>WS: send_audit_status_update
    UI->>API: Poll every 2s
    UI->>WS: Subscribe for completion
    Orch->>WS: send_audit_completed
    UI->>UI: Navigate to results
```

### Frontend consumers

| Component | Mechanism |
|-----------|-----------|
| `audit-loading.tsx` | Poll logs + status every 2s |
| `audit-websocket.ts` | WebSocket + status poll |
| `audit-results-real.tsx` | Live mode: WS + poll `getAuditById` / `getAuditScenarios` |

### Real-time usage example

**WebSocket message:**

```json
{
  "type": "audit_status_update",
  "data": {
    "status": "RUNNING",
    "progress_percentage": 30,
    "current_activity": "Diagnosing URL 3/10: https://www.example.com/personal",
    "total_urls": 10,
    "completed_urls": 2
  }
}
```

**Completion message:**

```json
{
  "type": "audit_completed",
  "data": {
    "audit_id": 1287,
    "health_score": 78,
    "overall_status": "COMPLETED",
    "total_scenarios": 142
  }
}
```

### Instance-agnostic notes

- Progress counters use explicit integers (`total_urls`, `completed_urls`) in structured `data` JSON — UI must not parse free-text log messages for counts.

---

## Module 12: Results UI & filtering

### Purpose

**Diagnostic Score** page: load audit summary + scenarios; group by URL and category; apply interaction scope banner and filters.

### Functionality flow

```mermaid
flowchart TD
    Load[GET audit by id + scenarios] --> Banner[Show interaction_scope + diagnosis date]
    Load --> Group[Group by source_url → category]
    Group --> Filter[Apply row filters]
    Filter --> Infra{show_infrastructure_issues?}
    Infra -->|false| Hide[Hide page_load / infra rows]
    Infra -->|true| Show[Show all in-scope rows]
```

### Operations

| Filter | Source field |
|--------|--------------|
| Interaction type | `interaction_filter_key` (**not** derived regex type) |
| Category headers | `category` persisted column |
| Infrastructure visibility | `show_infrastructure_issues` on audit row |
| Scope banner | `interaction_scope` + labels from taxonomy API |

### Configuration

- Taxonomy from Module 5 API for labels.
- `applyInfrastructureVisibility` uses infrastructure scenario id registry.

### Backend handling

| Component | Path |
|-----------|------|
| Results UI | `frontend/components/audit-results-real.tsx` |
| Audit hub | `frontend/app/audit/page.tsx` |
| API | `GET /api/analytics-presence-audit/by-id/{id}`, `GET .../scenarios` |

### Instance-agnostic notes (required vs current)

| Rule | Required behavior | Current code state |
|------|-------------------|-------------------|
| Interaction filter | Use `interaction_filter_key` column only | `audit-results-filters.ts` prefers persisted key; `enrichAuditRow()` still calls `deriveInteractionType()` when key is null |
| Category grouping | Use `category` column only | `audit-results-real.tsx` still calls `mapScenarioToCategory(title, scenario_id)` for some group headers |
| Unclassified | Show explicit Unclassified bucket | Rows with `interaction_filter_key: null` must not be silently relabeled |
| Config load failure | Error UI, no embedded key list | `interaction-scope-picker.tsx` loads from API; throws if not loaded |
| Infrastructure hide | `show_infrastructure_issues` flag | `applyInfrastructureVisibility` uses scenario id registry |

**Migration (P0):** Remove `deriveInteractionType` / `mapScenarioToCategory` from filter and grouping paths; read persisted fields exclusively. Unclassified rows stay visible in dedicated bucket — **no default to Page Load or Click**.

### Real-time usage example

**Load completed audit:**

```http
GET /api/analytics-presence-audit/by-id/1287
```

```json
{
  "id": 1287,
  "health_score": 78,
  "overall_status": "COMPLETED",
  "interaction_scope": ["page_load", "form", "cta"],
  "show_infrastructure_issues": true,
  "evidence_summary": {
    "pages_scanned": 10,
    "category_scores": { "Tag Presence Audit": 90, "Interaction Tracking Audit": 65 }
  },
  "technical_details": {
    "audit_type": "launch",
    "ran_engines": ["infrastructure_audit", "form_tracking", "cta_tracking"],
    "skipped_engines": ["scroll_depth", "internal_search"]
  }
}
```

### Instance-agnostic notes

- **Target:** retire `deriveInteractionType`, `mapScenarioToCategory` for filtering/grouping.
- Unclassified rows (`interaction_filter_key: null`) appear only in explicit Unclassified section.

---

## Module 13: Cancel & lifecycle

### Purpose

Allow users to cancel in-flight diagnosis; transition audit through explicit states.

### State machine

```mermaid
stateDiagram-v2
    [*] --> RUNNING: POST /run
    RUNNING --> COMPLETED: All URLs succeed
    RUNNING --> WARN: Low health score bands
    RUNNING --> FAIL: Critical failure
    RUNNING --> CANCELLED: POST /cancel
    COMPLETED --> [*]
    WARN --> [*]
    FAIL --> [*]
    CANCELLED --> [*]
```

### Operations

```http
POST /api/analytics-presence-audit/{audit_session_id}/cancel
```

### Backend handling

- In-memory cancellation flag: `ComprehensiveAuditService._cancellation_flags`
- DB update: `overall_status=CANCELLED`
- WebSocket: status update with `CANCELLED`

---

## Module 14: Audit schedules

### Purpose

Schedule recurring diagnosis runs from Audit Controller with stored platform, depth, and interaction scope.

**Full Celery / Redis implementation guide:**  
[`docs/v2/AUDIT_SCHEDULER_CELERY_REDIS.md`](../v2/AUDIT_SCHEDULER_CELERY_REDIS.md)

### Configuration table: `audit_schedules`

| Column | Purpose |
|--------|---------|
| `project_id`, `target_url`, `target_urls_json` | What to diagnose |
| `audit_type`, `audit_depth` | Module 4 equivalents |
| `scan_type` | `page_scan` \| `tag_scan` \| `deep_scan` (routed via `ScanRouter`) |
| `interaction_scope` | JSON list of filter keys |
| `schedule_type`, `run_at`, `interval_days`, `next_run_at` | Timing |
| `is_active`, `last_status`, `last_audit_session_id` | Operational state |

### Runtime (how schedules execute)

| Piece | Implementation |
|-------|----------------|
| Preferred timer | Celery Beat → `audit.sweep_due_schedules` (`run-audit-beat.bat`) |
| Optional backup | FastAPI `scheduler_loop` if `AUDIT_SCHEDULE_API_LOOP_ENABLED=1` |
| Due query / claim | `process_due_schedules_once_sync` — advances `next_run_at` before start |
| Durable Page/Deep | `try_enqueue_durable_scheduled_scan` → Celery (no FastAPI) |
| Tag / non-durable | Background thread via `ScanRouter._run_in_thread` |
| Progress | Redis pub/sub → `AuditProgressBridge` → WebSocket |

**Browser and FastAPI are not required for schedules to fire** when Beat + worker + Redis + DB are up. See [`docs/v2/AUDIT_SCHEDULER_CELERY_REDIS.md`](../v2/AUDIT_SCHEDULER_CELERY_REDIS.md).

### Ops (durable + Beat schedules)

```env
REDIS_URL=redis://<host>:6379/0
AUDIT_DEEP_DURABLE_ORCHESTRATION=true
AUDIT_SCHEDULE_BEAT_ENABLED=1
AUDIT_SCHEDULE_API_LOOP_ENABLED=0
```

Start: `run-audit-worker.bat` and `run-audit-beat.bat`.

---

## Module 15: Export & dashboard

### Purpose

Aggregate audit history and export scenario data for offline analysis.

### Operations

| Operation | Endpoint |
|-----------|----------|
| Dashboard union | `GET /api/analytics-presence-audit/dashboard` |
| Excel export | `GET /api/analytics-presence-audit/by-session/{session}/export/excel` |
| Summary stats | `GET /api/analytics-presence-audit/summary` |

### Instance-agnostic notes

- Export columns must include `interaction_filter_key`, `category`, `element_metadata` as structured fields.

---

## Module 16: Heal integration (adjacent)

### Purpose

Post-diagnosis **Auto Heal** uses a separate but parallel mapping registry — bridged from diagnosis via `filter_key_to_issue_type`.

### Configuration

| Table | API |
|-------|-----|
| `heal_interaction_mappings` | `GET/PUT /api/heal/interaction-mappings` |

### Instance-agnostic notes

- Heal selection must respect the same `interaction_scope` as diagnosis (see `filter_implementation.md` Module 3.1).
- Technical Fix snippets from Define Goals explicit fields only.

---

## Appendix: Database tables

### Diagnosis runtime

| Table | Module |
|-------|--------|
| `projects` | 1 |
| `quick_scan_sessions` | 2 |
| `analytics_presence_audits` | 8–10 |
| `analytics_presence_scenarios` | 9 |
| `audit_session_logs` | 11 |
| `activity_logs` | 1, 2, 8 |

### Configuration

| Table | Module |
|-------|--------|
| `audit_interaction_filter_keys` | 5 |
| `audit_interaction_filter_mappings` | 5 |
| `heal_interaction_mappings` | 16 |
| `audit_schedules` | 14 |

### Not used by Diagnose

| Table | Notes |
|-------|-------|
| `audits`, `audit_logs` | Legacy |

---

## Appendix: API reference

### Phase 1 — Smart Scan

| Method | Path |
|--------|------|
| POST | `/api/quick-analytics-scan` |
| GET | `/api/quick-analytics-scan/{scan_session_id}/status` |
| GET | `/api/quick-analytics-scan/{scan_session_id}/results` |

### Phase 2 — Full diagnosis

| Method | Path |
|--------|------|
| POST | `/api/analytics-presence-audit/run` |
| GET | `/api/analytics-presence-audit/by-id/{audit_id}` |
| GET | `/api/analytics-presence-audit/{audit_id}/scenarios` |
| GET | `/api/analytics-presence-audit/{audit_session_id}/status` |
| GET | `/api/analytics-presence-audit/{audit_session_id}/logs` |
| POST | `/api/analytics-presence-audit/{audit_session_id}/cancel` |

### Configuration

| Method | Path |
|--------|------|
| GET/PUT | `/api/audit/interaction-filters` |
| CRUD | `/api/audit/interaction-filters/keys[...]` |
| CRUD | `/api/audit/interaction-filters/mappings[...]` |

### Real-time

| Type | Path |
|------|------|
| WebSocket | `/ws/audit/{audit_session_id}` |

---

---

## Appendix C: Platform capability matrix

Authoritative **current** support per seed filter key (`audit_interaction_filter_defaults.py`). Target: expose via `GET /api/diagnosis/capabilities` so UI disables unsupported keys per platform without hard-coded matrices.

| Filter key | Launch | GTM | AEP Web SDK | Execution module |
|------------|:------:|:---:|:-----------:|------------------|
| `page_load` | ✅ | ✅ | ✅ | Infrastructure / detection |
| `form` | ✅ | ✅ | ✅ | `form_tracking_engine.py` |
| `scroll` | ✅ | ✅ | ✅ | Scroll depth in platform engine |
| `cta` | ✅ | ✅ | ✅ | `cta_tracking_engine.py` |
| `text_link` | ✅ | ✅ | ✅ | CTA engine (link_kind metadata) |
| `hero_banner` | ✅ | ✅ | ✅ | CTA engine (placement metadata) |
| `popup` | ✅ | ✅ | ✅ | CTA engine (interaction_kind metadata) |
| `logo_home` | ✅ | ✅ | ✅ | CTA engine (logo_home_rule mapping) |
| `hover` | ⚠️ | ⚠️ | ⚠️ | Full CTA engine only — no hover probe |
| `click_phone` | ✅ | ✅ | ❌ | `interaction_probes` |
| `click_whatsapp` | ✅ | ✅ | ❌ | `interaction_probes` |
| `dropdown` | ✅ | ✅ | ❌ | `interaction_probes` |
| `location` | ✅ | ✅ | ❌ | `interaction_probes` |
| `click_to_top` | ✅ | ✅ | ❌ | `interaction_probes` |
| `search` | ❌ | ❌ | ⚠️ | AEP `_try_internal_search` only |

Legend: ✅ implemented · ⚠️ partial · ❌ not implemented

When a user scopes an unsupported key for a platform, **target behavior:** audit start returns `supported_interaction_keys` and HTTP **422** or explicit per-key `NOT_IMPLEMENTED` scenarios — **not** silent skip.

---

## Appendix D: Backend file map

| Module | Primary files |
|--------|---------------|
| 1 Project entry | `routers/base_routes.py` (`POST /api/projects`), `models.ProjectDB` |
| 2 Smart Scan | `quick_analytics_scan_service.py`, `quick_scan_status_manager.py` |
| 3 Platform detection | `launcher_detection_service.py`, `POST /api/audit/detect-launchers` |
| 4 Configure wizard | `frontend/components/audit-depth-dialog.tsx`, `interaction-scope-picker.tsx` |
| 5 Taxonomy | `audit_interaction_filter_service.py`, `audit_interaction_filter_mappings.py`, `audit_interaction_filter_defaults.py`, `routers/audit_interaction_filter_routes.py`, `repositories/audit_interaction_filter_repository.py` |
| 6 Scope gating | `audit_interaction_scope.py` |
| 7 Audit stage | `comprehensive_audit_service.py` (`create_comprehensive_audit`, URL crawl) |
| 8 Orchestration | `comprehensive_audit_service.py` (`_process_url_batch`, `_persist_completed_url_live`) |
| 8.1 Infrastructure | `advanced_analytics_audit_engine.py`, `aep_websdk_audit_engine.py`, `audit_infrastructure_scenarios.py`, `page404_tracking_engine.py` |
| 8.2 Form | `form_tracking_engine.py` |
| 8.3 CTA | `cta_tracking_engine.py`, `cta_placement.py` |
| 8.4 Scroll | Scroll methods in platform engines |
| 8.5 Search | `aep_websdk_audit_engine._try_internal_search` |
| 8.6 Probes | `interaction_probes/*` |
| 8.7 Launch | `advanced_analytics_audit_engine.py` (`audit_type=launch`) |
| 8.8 GTM | `advanced_analytics_audit_engine.py` (`audit_type=gtm`) |
| 8.9 AEP | `aep_websdk_audit_engine.py` |
| 9 Persistence | `comprehensive_audit_service._persist_completed_url_live`, `models.AnalyticsPresenceScenarioDB` |
| 9 Classification | `audit_interaction_taxonomy.py` (`apply_interaction_filter_key`) |
| 10 Scoring | `audit_weighted_scoring.py`, engine `_calculate_weighted_score` methods |
| 11 Real-time | `websocket_manager.py`, `websocket_routes.py`, `audit_logger.py` |
| 13 Cancel | `ComprehensiveAuditService.cancel_audit`, `POST .../cancel` |
| 14 Schedules | `audit_scheduler_service.py`, `models.AuditScheduleDB` |
| 15 Export | `audit_excel_export.py` |
| 16 Heal | `heal_interaction_mappings`, `adobe_heal_scenario_registry.py` |

---

## Document review

### Alignment with instance-agnostic goals (code review 2026-06-22)

| Area | Current state | Target state |
|------|---------------|--------------|
| Interaction taxonomy | DB-backed with admin CRUD + startup bootstrap | **Met** — Module 5 |
| Scope validation | DB active keys → HTTP 422 on unknown | **Met** — Module 6 |
| Scenario classification | DB resolver + `apply_interaction_filter_key` | **Partial** — emit on every row; some legacy paths omit key |
| Results filtering | `interaction_filter_key` preferred | **Partial** — `deriveInteractionType()` still used when key null — Module 12 |
| URL/category grouping | `category` persisted | **Partial** — `mapScenarioToCategory()` still used in results UI |
| Engine gate grouping | DB `engine_gate` + hard-coded frozensets | **Partial** — move to DB `execution_profile` / `gate_group` |
| Platform parity | Launch/GTM share engine; AEP separate | **Gap** — probes + search missing on some platforms — Appendix C |
| Hover interaction | DB gate `hover_probe` | **Gap** — no probe; routes to CTA engine |
| Detection signals | Partially in service code | **Target:** shared detection catalog (DB) — Modules 2, 3, 8.1 |
| Scoring weights | Hard-coded in engines | **Target:** DB table — Module 10 |
| Probe selectors | `probe_config.py` defaults | **Target:** DB `interaction_probe_selectors` per instance |
| Engine failure | Explicit `failed_urls` in orchestrator | **Met** for orchestrator; legacy mock path noted in Module 0 |
| Config load failure | Frontend throws if filters not loaded | **Met** — `audit-interaction-filter-config.ts` |
| `supported_interaction_keys` API | Documented only | **Not implemented** — add to audit start response |

### Module independence checklist

| Module | Independent? | Depends on |
|--------|--------------|------------|
| 1 Project entry | Yes | — |
| 2 Smart Scan | Yes | 1 |
| 3 Platform detection | Yes | — |
| 4 Configure wizard | Yes | 5 API |
| 5 Taxonomy config | Yes | — |
| 6 Scope gating | Yes | 5 |
| 7 Audit stage | Yes | — |
| 8 Diagnosis orchestration | Yes | 5, 6, 7 |
| 8.1–8.9 Sub-engines | Pluggable | 6 gates |
| 9 Persistence | Yes | 8 |
| 10 Scoring | Yes | 9 |
| 11 Real-time | Yes | 8 |
| 12 Results UI | Yes | 5, 9, 10 |
| 13 Cancel | Yes | 8 |
| 14 Schedules | Yes | 4 payload shape |
| 15 Export | Yes | 9 |
| 16 Heal | Adjacent | 5 bridge mappings |

### Recommended implementation order (post code review)

1. **P0** — Results UI: filter/group by `interaction_filter_key` + `category` only; remove `deriveInteractionType` / `mapScenarioToCategory` from active paths.  
2. **P0** — Emit `interaction_filter_key` on every scenario row at source (engines + probes).  
3. **P1** — DB columns: `execution_profile`, `gate_group`, `supported_platforms`; remove frozensets from `audit_interaction_scope.py`.  
4. **P1** — `GET /api/diagnosis/capabilities` (Appendix C matrix from DB).  
5. **P1** — Implement `hover_probe.py`; stop routing `hover` through full CTA engine.  
6. **P1** — Internal search runner for Launch/GTM OR explicit `NOT_IMPLEMENTED` rows per platform.  
7. **P1** — Wire `interaction_probes` into `AepWebSdkAuditEngine` with AEP beacon adapter.  
8. **P2** — Detection signal catalog (Smart Scan + infrastructure shared).  
9. **P2** — Scoring weights in DB.  
10. **P3** — Interaction plugin registry (`InteractionPlugin` contract) for 50+ types without orchestrator edits.

### Acceptance criteria (instance-agnostic)

- [ ] New interaction type addable via Module 5 API only (no application code deploy for taxonomy).  
- [ ] Results filter uses `interaction_filter_key` column only.  
- [ ] URL grouping uses `category` column only.  
- [ ] Unclassified rows visible in dedicated bucket — never silently bucketed.  
- [ ] Unknown scope keys rejected at audit start with HTTP 422.  
- [ ] No frontend hard-coded list of 14/15 interaction keys.  
- [ ] Multi-instance deployments can diverge in taxonomy without forked code.  
- [ ] Platform capability matrix served from API (Appendix C).  
- [ ] No `FULL_CTA_TRACKING_KEYS` / `INTERACTION_PROBE_KEYS` frozensets in application code.  
- [ ] Hover uses dedicated probe — not full CTA engine.  
- [ ] AEP audits support same probe keys as Launch/GTM (or API marks unsupported).  
- [ ] Scoped `search` on Launch/GTM emits explicit outcome — not silent skip.

---

*Last updated: 2026-06-22 (code review against current backend + frontend). Complements `docs/filter_implementation.md` with full Diagnose modular drill-down.*
