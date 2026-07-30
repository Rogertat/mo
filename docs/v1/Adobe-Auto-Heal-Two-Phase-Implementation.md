# Adobe Launch Auto Heal — Two-Phase Implementation Guide

**Version:** 1.1.0  
**Date:** 2026-07-04  
**Audience:** Developers implementing or extending Auto Heal  
**Platform:** `adobe_launch` only (not GTM deploy, not AEP Web SDK in this doc)

**Changelog (1.1.0):** Added dual-stack site model (GTM + Adobe), site vs Launch responsibility split, audit capture behavior, event/payload contract alignment, and greenfield definition updates based on production Xerabank-style implementations.

---

## 1. Purpose

This document defines **two Auto Heal modes** that must work for **every project** (instance-agnostic). No hardcoded site names, URL patterns, or per-customer regex.

| Phase | Name | When to use |
|-------|------|-------------|
| **Phase 1** | Heal existing project | Project already connected to a Launch property with rules/data elements (or partial setup). Reuse property + embed script. Deploy **only** what selected audit rows need. |
| **Phase 2** | Heal new project (greenfield) | New Launch property connected in app; site may already have **dual data layer** (`adobeDataLayer` + `dataLayer`), GTM, and Launch embed — but Launch property is **empty** (extensions only, no rules/DEs). User selects interactions (or **Select All**). System generates goals + Launch artifacts. |

Both phases share the same orchestration pipeline. They differ in **property strategy**, **goal source priority**, and **how much existing Launch state is preserved**.

### 1.1 Site vs Launch — who owns what (critical)

Many production sites (e.g. dual-stack banking sites) already satisfy **CMS / site** requirements while **Launch** is still empty. Auto Heal must not treat “no beacons” as “no data layer.”

```mermaid
flowchart LR
  subgraph Site["Website (CMS) — often DONE"]
    INIT["adobeDataLayer + dataLayer init"]
  PUSH["Central pushEvent()"]
  GTM["GTM container optional"]
  end

  subgraph Launch["Adobe Launch property — often EMPTY"]
  EXT["Extensions"]
  DE["Data elements"]
  RL["Rules"]
  LIB["Published library"]
  end

  subgraph Audit["Audit adobe_launch mode"]
  HOOK["__healProofPushes hook"]
  AA["/b/ss/ beacons"]
  end

  PUSH --> HOOK
  PUSH -.->|"does not create"| RL
  RL --> AA
  EXT & DE & RL --> LIB
```

| Layer | Variable / signal | Used by Adobe Auto Heal? | Used by GTM audit? |
|-------|-------------------|--------------------------|-------------------|
| Adobe data layer | `window.adobeDataLayer` | **Yes** — rule triggers + Client Data Layer DEs | No |
| GTM data layer | `window.dataLayer` | Hook captures, but deploy ignores | Yes (`audit_type=gtm`) |
| Adobe beacons | `/b/ss/` or Web SDK | **Yes** — success signal | No |
| GA4 collect | `google-analytics.com/g/collect` | **No** — not Adobe success | GTM path only |

**Adobe-only scope:** When `activePlatform=adobe_launch`, GTM may remain on the site. It does not block Adobe heal. Validation and deploy use **`adobeDataLayer`** contracts and Adobe beacons only.

### 1.2 Dual-stack site pattern (reference architecture)

Instance-agnostic pattern observed on production sites:

```html
<!-- head: both layers initialized before tags -->
<script>
  window.adobeDataLayer = window.adobeDataLayer || [];
  window.dataLayer = window.dataLayer || [];
</script>
<!-- GTM uses dataLayer; Adobe Launch uses adobeDataLayer -->
```

```javascript
// Central helper — same payload to both layers
function pushEvent(event, data) {
  var payload = Object.assign({ event: event }, data || {});
  window.adobeDataLayer.push(payload);
  window.dataLayer.push(payload);
}
```

**Implementation rule:** Auto Heal rules listen on **`adobeDataLayer`** (Client Data Layer extension, `dataLayerName: adobeDataLayer` in `autotag_routes.py`). Dual push to `dataLayer` is fine for GTM but does not satisfy Adobe heal by itself.

**Audit capture:** `audit_data_layer_hook.py` hooks `adobeDataLayer`, `dataLayer`, and `digitalData` into `window.__healProofPushes`. If `observed_contract.datalayer_pushes` is empty but GA4 beacons fire, the issue is **payload shape / event name / probe timing** — not missing initialization.

---

## 2. Design principles (non-negotiable)

| Principle | Implementation rule |
|-----------|---------------------|
| **Instance-agnostic** | Scope from `scenario_id`, `heal_rows`, `expected_contract`, industry KPIs — never from domain or project title. |
| **Scoped deploy** | Default: create/update only metrics matching selected rows. `deploy_all_goals: true` widens scope (Select All toolbar). |
| **Reuse on Phase 1** | `reuse_existing=True` on data elements + rules; `skip_global_rule=True` when property already has pageload config. |
| **No silent fallback** | Missing goals, property, or extensions → explicit 400 / blocker dialog. No generic rule substitution. |
| **Manifest tracking** | Every entity created/updated during heal is recorded in `deploy_manifest` for rollback. |
| **Dynamic validation** | Prerequisite messages include URLs and scenario evidence from the live audit response. |

---

## 3. High-level architecture

```mermaid
flowchart TB
  subgraph UI["Frontend"]
    AR[audit-results-real.tsx]
    VAL[audit-adobe-heal-validation.ts]
    RES[audit-heal-goals-resolver.ts]
    DEP[audit-auto-heal-service.ts]
  end

  subgraph API["Backend API"]
    TRG[POST /adobe/trigger-implementation]
    BG[execute_autotag_implementation_with_db_update]
  end

  subgraph Core["Deploy engine"]
    PLAN[adobe_heal_plan.py]
    AT[autotag_main.execute_implementation]
    MAN[adobe_deploy_manifest.py]
  end

  subgraph External["Adobe Reactor"]
    EXT[Extensions]
    DE[Data Elements]
    RL[Rules]
    LIB[Library build + publish]
  end

  AR --> VAL
  AR --> RES
  AR --> DEP
  DEP --> TRG --> BG --> AT
  AT --> PLAN
  AT --> EXT & DE & RL --> LIB
  AT --> MAN
```

---

## 4. Shared pipeline (both phases)

Every heal run follows this sequence.

### 4.1 User action

1. User selects FAIL/WARN audit rows (or **Select All** → `deployAllGoals: true`).
2. Clicks **Auto Heal** / **Run actions**.
3. Frontend runs prerequisite validation (may show blocker dialog; user can still **Proceed**).

### 4.2 Goal resolution (`ensureProjectGoalsForAdobeHeal`)

**File:** `frontend/lib/audit-heal-goals-resolver.ts`

Priority order (same for both phases):

| Priority | Source | Function | Persists to DB? |
|----------|--------|----------|-----------------|
| 1 | Saved Define Goals (scoped to selection) | `scopeProjectGoalsForHeal()` | Already saved |
| 2 | Industry KPI catalog | `buildIndustryGoalDetails()` | Yes — `saveProjectCompleteDetailsAction` |
| 3 | Audit `expected_contract` on heal rows | `generateBlueprintGoalsFromContracts()` | Yes |
| 4 | Infrastructure blueprint (pageload / Launch-only) | `generateInfrastructureBlueprintGoalsForHeal()` | Yes |

If all sources fail → throw before deploy:

```text
No deployable KPI metrics match the selected audit scenarios...
```

### 4.3 Property + config gate

**File:** `frontend/lib/audit-auto-heal-service.ts`

```typescript
const healableConfig = selectAdobeHealAutotagConfiguration(autotagRes?.configurations)
// Requires: auto_tag_schema_details.property_id starting with "PR"
```

**File:** `frontend/lib/adobe-launch-setup.ts`

- `resolveConfiguredLaunchPropertyId()` — reads `property_mode`, `selected_existing_property`, `property_id`
- `isUsableLaunchPropertyId()` — rejects placeholders (`mock_property_*`)

### 4.4 Trigger deploy

**Endpoint:** `POST {AUTOTAG_API_BASE}/adobe/trigger-implementation`

**Payload (heal-relevant fields):**

```json
{
  "config_id": 123,
  "project_id": 162,
  "audit_type": "launch",
  "issue_types": ["Form", "Click"],
  "categories": ["Form & Engagement Tracking Audit"],
  "scenario_ids": ["form_tracking_1_formStart"],
  "deploy_all_goals": false,
  "row_keys": ["https://site.com::...::form_tracking_1_formStart::0"],
  "heal_rows": [{ "scenario_id": "...", "expected_contract": {}, "gap_code": "..." }],
  "scoped_project_data": { "goals": [] },
  "publish_environment": "development",
  "original_audit_id": 110
}
```

### 4.5 Backend execution

**File:** `backend/autotag_main.py` → `execute_implementation()`

When `heal_context` is present (`is_heal_deploy = True`):

| Step | Id | Phase 1 behavior | Phase 2 behavior |
|------|-----|------------------|------------------|
| Auth | 0 | IMS token | Same |
| Property | 1 | **Reuse** `existing_property_id` | **Reuse** connected `PR…` (property already created in Adobe UI) |
| Extensions | 2 | `ensure_required_launch_extensions()` — install only missing | Same — empty property gets Analytics + Client Data Layer + Plugins |
| Data elements | 3 | `create_data_elements(..., reuse_existing=True)` | Same — upsert scoped DEs |
| Rules | 4 | `create_rules(..., reuse_existing=True, skip_global_rule=True)` | `skip_global_rule` may be false if no pageload rule exists |
| Environments | 5 | List / reuse | Same |
| Library | 6 | Build + publish to `publish_environment` | Same |

**Validation before deploy:** `validate_heal_deploy_project_data()` in `backend/services/adobe_heal_plan.py`

### 4.6 Scoping rules

**Files:**

- `backend/services/adobe_heal_plan.py` — `scope_project_data_for_heal()`
- `frontend/lib/define-goals-contract.ts` — `scopeProjectGoalsForHeal()`
- `backend/services/adobe_heal_metrics.py` — `collect_allowed_metric_keys()`

| Flag | Effect |
|------|--------|
| `deploy_all_goals: false` (default, **Run actions**) | Only metrics matching `heal_rows` / `scenario_ids` |
| `deploy_all_goals: true` (**Select All** / toolbar heal) | Full saved/generated goals tree for deploy |

Matching uses `findMatchingGoalMetricForHeal()` (`audit-heal-scenario-registry.ts`) + `adobe_heal_scenario_registry.py` — interaction type, path roots, trigger tokens, form phase parsing (`form_tracking_{n}_{phase}`).

---

## 5. Phase 1 — Heal existing project

### 5.1 Definition

A project that already has:

- Saved **Auto-Tag configuration** with a real Launch `property_id` (`PR…`)
- IMS credentials + report suite IDs
- Launch embed script on the website (audit `adobe_launch` = PASS)
- Optionally: existing rules, data elements, and/or Define Goals

**Goal:** Detect gaps from audit, regenerate **only** the Launch artifacts required for the **selected** interactions. Do not wipe or redeploy unrelated rules.

### 5.2 Preconditions

| Check | Source | Must pass to heal? |
|-------|--------|-------------------|
| Project linked to audit | `projectId` in URL / audit record | Yes |
| Launch property configured | `AutotagConfigureDB` | Yes |
| Launch on site | `adobe_launch` scenario | Warn/block via validation |
| Goals resolvable | Saved / industry / blueprint | Yes (before deploy) |
| Adobe credentials + RSIDs | `auto_tag_schema_details` | Yes |

### 5.3 What “reuse” means in code

```python
# autotag_main.py (heal path)
reuse_launch_entities = bool(is_heal_deploy and existing_property_id)

create_data_elements(..., reuse_existing=reuse_launch_entities, deploy_manifest=deploy_manifest)
create_rules(..., reuse_existing=reuse_launch_entities, skip_global_rule=bool(is_heal_deploy and existing_property_id))
```

| `reuse_existing=True` | Behavior |
|-----------------------|----------|
| Data element exists (same name/path) | Update in place, record in manifest |
| Rule exists for metric/event | Update components, do not duplicate |
| `skip_global_rule=True` | Do not add a second global pageload rule if property already configured |

**Rollback:** `POST /adobe/rollback` uses `deploy_manifest` to delete only entities created in that heal run.

### 5.4 Goal sources for Phase 1

Typical order:

1. **Saved Define Goals** — project already completed Define Goals wizard
2. **Industry KPIs** — fill gaps for rows not covered by saved goals
3. **Blueprint from audit** — prescriptive rows with `expected_contract`

Phase 1 rarely needs “infer goals from data layer alone” because industry + saved goals usually exist.

### 5.5 Developer flow diagram

```mermaid
sequenceDiagram
  participant U as User
  participant UI as audit-results-real
  participant GR as goals-resolver
  participant API as trigger-implementation
  participant AT as autotag_main
  participant RX as Reactor API

  U->>UI: Select FAIL rows
  UI->>UI: validateAdobeHealPrerequisites
  U->>UI: Proceed (if blockers)
  UI->>GR: ensureProjectGoalsForAdobeHeal
  GR->>GR: scope saved goals OR industry OR blueprint
  GR-->>UI: scoped_project_data
  UI->>API: POST heal payload
  API->>AT: background execute_implementation
  AT->>RX: reuse property PR...
  AT->>RX: ensure extensions
  AT->>RX: upsert scoped DEs (reuse_existing)
  AT->>RX: upsert scoped rules (reuse_existing)
  AT->>RX: build + publish library
  AT-->>UI: implementation_id + manifest
```

### 5.6 Phase 1 — site-side expectations

Auto Heal updates **Launch**. For interaction heals, the site must push `adobeDataLayer` with event names and paths matching the heal contract.

Audit captures pushes via `backend/services/audit_data_layer_hook.py` → `window.__healProofPushes` (both `adobeDataLayer` and `dataLayer`).

| Gap code | Meaning | Launch-only fix? | Common false positive |
|----------|---------|------------------|------------------------|
| `missing_tracking` | No Adobe beacon after interaction | Yes — if DL push exists and rules are deployed | Empty Launch property |
| `missing_datalayer` | No matching `adobeDataLayer` push in observed contract | **Only if site truly does not push** | Push uses different event name or nested shape vs blueprint paths |
| `wrong_event` | Push/beacon wrong shape | Launch + possibly CMS | Site pushes `pageLoad` but blueprint expects `scrollDepth` |

**Dual-stack note:** GA4 `g/collect` beacons in `observed_contract.beacons` do **not** clear Adobe interaction failures. Comparator success requires Adobe signals (`datalayer_pushes` match + `/b/ss/` where applicable).

Prerequisite check `cms_code_changes_required` aggregates site-side failures. On dual-stack sites with working `pushEvent()`, this may fire incorrectly until **event/payload alignment** (§5.7) is verified — treat as a product gap (§14).

### 5.7 Event and payload contract alignment (dynamic, instance-agnostic)

Prescriptive audit compares **expected** contracts (blueprint) to **observed** pushes. Site and blueprint must align on **event name** and **path roots** — not just “a data layer exists.”

| Interaction (audit) | Typical blueprint `datalayer_event_name` | Site must push | Path roots blueprint often expects |
|---------------------|------------------------------------------|----------------|-------------------------------------|
| Form start | `formStart` | `event: "formStart"` | `form.name`, `form.category` |
| CTA / button click | `internalcampaignClick` | `event: "internalcampaignClick"` | `internalCampaign.*` **or** nested `eventInfo.*` (shape mismatch risk) |
| Internal search | `search` | `event: "search"` | `search.*` / `searches.*` |
| Scroll depth | `scrollDepth` | `event: "scrollDepth"` | `scroll.*` |
| Hover | `hover` | `event: "hover"` | `interaction.*` |
| Page load (infra) | pageload metric event | `pageLoad` or pageload contract name | `page.*` |

**Developer actions (any project):**

1. Read `expected_contract` on failing scenario rows from audit API.
2. Compare to site `pushEvent(event, data)` calls for that interaction.
3. Either:
   - **A)** Align site event names/paths to blueprint (CMS change), or
   - **B)** Generate goals from **observed** pushes (§6.4 — not built yet), or
   - **C)** Customize industry KPI / blueprint registry for that industry's naming convention.

**Payload shape gap:** Sites using nested objects (e.g. `eventInfo: { eventLabel, placement }`) while blueprint expects flat `internalCampaign.ctatext` will show `missing_datalayer` even when `internalcampaignClick` fires. Heal deploy must use **observed path roots** when generating data elements — target enhancement in §14.

### 5.8 Phase 1 — common failure: script pasted but app not connected

| Done by developer | Connects app to Reactor? |
|-------------------|--------------------------|
| Paste Launch embed in HTML | **No** |
| Save `/deploy/configure/{projectId}` with `PR…` | **Yes** |

Both are required. `selectAdobeHealAutotagConfiguration()` only reads saved autotag schema — not the live page script URL.

---

## 6. Phase 2 — Heal new project (greenfield)

### 6.1 Definition

A **new** project where:

- Developer created a **new** Launch property in Adobe (e.g. `xera22`) and connected it in app (`PR…`)
- Website typically already has:
  - `window.adobeDataLayer` and `window.dataLayer` initialized in `<head>`
  - Optional GTM container (ignored for Adobe-only heal)
  - Launch embed script for the **same** property/environment
  - Central analytics helper (e.g. `pushEvent()`) pushing identical payloads to both layers
- Auto-Tag configure: property connected, credentials + RSIDs saved
- Define Goals **empty**; Launch property has **no** rules/data elements (extensions only)

**Goal:** From user-selected interactions (or Select All), automatically:

1. Resolve or **generate** Define Goals
2. Install extensions (if missing)
3. Create all required data elements + rules
4. Publish library

**Greenfield misconception:** Phase 2 does **not** mean “site has only a bare Launch script.” It means **Launch configuration is greenfield** while the site may already be analytics-ready. Primary gap is **empty Reactor property**, not missing `adobeDataLayer`.

### 6.2 How Phase 2 differs from Phase 1

| Dimension | Phase 1 | Phase 2 |
|-----------|---------|---------|
| Define Goals | Usually pre-saved | Empty → auto-generated at heal time |
| Launch property | Mature / partial config | Empty (Core + maybe one extension) |
| `skip_global_rule` | Often `true` | Often `false` — needs pageload rule |
| Goal priority | Saved goals first | Blueprint + industry dominate |
| Site data layer | Should match contract | Often **already pushing** — align event names/paths to blueprint |
| GTM on same page | N/A | **Ignore** for Adobe heal; do not deploy GTM tags |
| Property creation in app | Never during heal | Property created in Adobe UI; app **connects** only |

> **Important:** Auto Heal does **not** create a new Reactor property during heal today. It **reuses** `existing_property_id` from saved config. For Phase 2, the developer creates the property in Launch, connects it in `/deploy/configure/{projectId}`, then heals.

### 6.3 Goal resolution for greenfield

Current implementation (works today):

```text
ensureProjectGoalsForAdobeHeal()
  ├─ saved goals (empty on greenfield) → skip
  ├─ industry KPIs → if project.project_industry_id set + KPIs match scenarios
  ├─ blueprint from expected_contract → prescriptive audit rows
  └─ infrastructure blueprint → adobe_analytics_beacons, rsid_detection, etc.
```

**Select All** (`deployAllGoals: true`):

- Toolbar **Heal now** sets `deployAllGoals: true` (`audit-results-real.tsx` → `handleToolbarHealNow`)
- Scopes deploy to **all** goals in the resolved tree, not only row-matched metrics

### 6.4 Target: data-layer-driven goal generation (Phase 2 enhancement)

**Not fully implemented today.** Current blueprint uses **expected** contracts from prescriptive audit, not reverse-engineering from observed pushes.

**Target behavior for developers to implement:**

```mermaid
flowchart TD
  A[Selected heal rows] --> B{expected_contract present?}
  B -->|yes| C[goal_generator.generate_from_contracts]
  B -->|no| D{observed datalayer_pushes?}
  D -->|yes| E[NEW: infer TrackingContract from pushes]
  D -->|no| F[industry KPI fallback]
  C --> G[saveProjectCompleteDetails]
  E --> G
  F --> G
  G --> H[validate_heal_deploy_project_data]
  H --> I[execute_implementation]
```

**Inputs for inference (available on scenario rows today):**

| Field | Location |
|-------|----------|
| `element_metadata.observed_contract.datalayer_pushes` | Scenario API / DB |
| `expected_contract` | Prescriptive comparator output |
| `gap_code` | `missing_datalayer`, `wrong_event`, etc. |

**Proposed module:** `backend/services/goal_generator_from_observed.py`

- Input: `List[ObservedPush]` + `interaction_filter_key` + `scenario_id`
- Output: same shape as `goal_generator.generate_metric_from_contract()`
- Mark `metadata.source = "observed_datalayer"`

**Wire-in point:** `ensureProjectGoalsForAdobeHeal()` after blueprint, before infrastructure fallback.

### 6.5 Phase 2 — minimum website state

| On site | Required? | Notes |
|---------|-----------|-------|
| Launch embed (matches connected `PR…`) | Yes | Audit `adobe_launch` PASS |
| `window.adobeDataLayer` initialized | Yes | Dual-stack sites init both layers in `<head>` |
| `pushEvent()` or equivalent | Recommended | Same payload to `adobeDataLayer` (+ `dataLayer` OK for GTM) |
| GTM / `dataLayer` | Optional | Not used by Adobe heal deploy |
| Adobe Analytics beacons | No initially | Created by heal (pageload rule + extension) |
| Define Goals in app | No | Generated at heal time |
| App property connection (`PR…` saved) | **Yes** | HTML script alone is insufficient |

### 6.6 Phase 2 — recommended heal order (dual-stack / empty property)

```text
1. /deploy/configure/{projectId}  → connect PR… + RSIDs + Save
2. Confirm site: adobeDataLayer init + Launch embed (dev environment)
3. Prescriptive audit (activePlatform=adobe_launch)
4. Auto Heal Batch A: infrastructure rows (beacons, RSID, PageName)
5. Publish development library → confirm /b/ss/ beacons
6. Auto Heal Batch B: interaction rows (form, CTA, scroll…) one category at a time
7. Re-audit → verify datalayer_pushes + Adobe beacons (ignore GA4-only success)
```

### 6.7 Phase 2 — developer checklist

1. Create project + set `project_industry_id`
2. Create Launch property in Adobe UI
3. Save config: `GET/POST` flow via `AutoTagConfigureForm` → `/deploy/configure/{id}`
4. Paste **development** embed on site
5. Run **prescriptive** audit from project (`discovery_mode: prescriptive`)
6. Heal **infrastructure rows first** (beacons, RSID, PageName) — uses infrastructure blueprint
7. Heal **interaction rows** with `expected_contract`
8. If `missing_datalayer` persists with dual push: compare event names/paths (§5.7); implement observed-DL inference (§6.4) or align CMS

---

## 7. Prerequisite validation (frontend)

**File:** `frontend/lib/audit-adobe-heal-validation.ts`

| Check ID | Blocks deploy UI? | Phase 1 | Phase 2 |
|----------|-------------------|---------|---------|
| `launch_script_missing` | Yes (can Proceed) | Property script must match connected property | Same |
| `data_layer_values_missing` | Yes | Saved/industry goals | Auto-select / blueprint must succeed |
| `form_button_data_missing` | Yes | Elements found on page | Same |
| `cms_code_changes_required` | Yes | Site must expose DL pushes | May false-positive when GA4 fires but Adobe contract unmet |

**Dual-stack validation gap:** Checks do not yet distinguish “`adobeDataLayer` pushes correctly” from “`dataLayer` only / GA4 only.” See §14 P1.

**Blocker dialog:** `AuditAdobeHealBlockersDialog` — user can **Proceed with Adobe Launch deploy** even when site checks fail (Launch deploy still runs).

**Bulk heal bypass:** `deployAllGoals: true` opens confirm dialog directly without blocker modal (`audit-results-real.tsx`).

---

## 8. Key files reference

### Frontend

| File | Responsibility |
|------|----------------|
| `components/audit-results-real.tsx` | Row selection, heal UX, validation orchestration |
| `lib/audit-adobe-heal-validation.ts` | Four prerequisite checks |
| `lib/audit-heal-goals-resolver.ts` | Goal resolution + persist |
| `lib/audit-auto-heal-service.ts` | `runAuditAutoHealDeploy()` |
| `lib/audit-heal-scenario-registry.ts` | Scenario → metric matching |
| `lib/define-goals-contract.ts` | `GoalMetricSpec`, scoping, deploy-ready filters |
| `lib/adobe-launch-setup.ts` | Property id resolution, setup summary |
| `components/auto-tag-configure-form.tsx` | IMS + property + RSID save |

### Backend

| File | Responsibility |
|------|----------------|
| `autotag_main.py` | `execute_implementation()` — full Launch deploy |
| `routers/autotag_routes.py` | `trigger-implementation`, heal context assembly |
| `services/adobe_heal_plan.py` | Scoping, validation, deploy plan |
| `services/adobe_heal_metrics.py` | Metric specs from goals tree |
| `services/adobe_heal_scenario_registry.py` | Infrastructure scenario sets, matching |
| `services/goal_generator.py` | Blueprint → Define Goals metrics |
| `services/adobe_heal_contract.py` | `expected_contract` enrichment |
| `services/tracking_contract_comparator.py` | Expected vs observed DL/beacons |
| `services/audit_data_layer_hook.py` | `__healProofPushes` capture |
| `services/adobe_deploy_manifest.py` | Manifest for rollback |

---

## 9. Data models

### 9.1 Heal row (frontend → API)

```typescript
type HealScenarioRow = {
  scenario_id: string
  category?: string
  scenario_title?: string
  source_url?: string
  interaction_filter_key?: string
  gap_code?: string
  expected_contract?: Record<string, unknown>
  element_metadata?: Record<string, unknown>
  prescriptive_mode?: boolean
  status?: string
}
```

### 9.2 Goal metric (minimum for deploy)

```typescript
// From define-goals-contract.ts — metric must have:
{
  metricId: number
  metricName: string
  events: [{
    eventName: string
    datalayer_event_name: string      // required for rules
    event_trigger_type: string        // click | focus | pageload | ...
    datalayer_path?: string[]
    data_layer_path?: string[]        // dimension paths
  }]
  dimensions: [{ data_layer_path: string[] }]
}
```

### 9.3 Autotag schema (property connection)

```json
{
  "property_mode": "existing",
  "selected_existing_property": "PR1234567890",
  "client_id": "...",
  "client_secret": "...",
  "organization_id": "...",
  "company_id": "...",
  "report_suite_dev": "rsiddev",
  "report_suite_staging": "rsidstaging",
  "report_suite_prod": "rsidprod"
}
```

**Storage:** `autotag_configure.auto_tag_schema_details` (JSON), keyed by `project_id`.

### 9.4 Define Goals storage

**Storage:** `project_complete_details.project_data.goals[]`

Saved by `POST /projects/{id}/complete-details` (`mapping_routes.py`).

---

## 10. API endpoints

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/api/autotag/adobe/trigger-implementation` | Start heal deploy |
| `GET` | `/api/autotag/implementation-status/{id}` | Poll progress |
| `POST` | `/api/adobe/reactor/properties/{id}/launch-setup-summary` | Extensions / catalog preview |
| `GET` | `/api/projects/{id}/complete-details` | Load Define Goals |
| `POST` | `/api/projects/{id}/complete-details` | Save generated goals |
| `GET` | `/api/analytics-presence-audit/{auditId}/scenarios` | Heal row source data |
| `POST` | `/api/adobe/rollback` | Rollback manifest entities |

---

## 11. Implementation status vs target

| Capability | Phase 1 | Phase 2 | Notes |
|------------|---------|---------|-------|
| Reuse existing property | ✅ | ✅ | `existing_property_id` |
| Scoped DE/rule upsert | ✅ | ✅ | `reuse_existing` + manifest |
| Skip duplicate pageload rule | ✅ | ⚠️ | When property already configured |
| Auto-save industry goals | ✅ | ✅ | `ensureProjectGoalsForAdobeHeal` |
| Auto-save blueprint goals | ✅ | ✅ | From `expected_contract` |
| Infrastructure blueprint | ✅ | ✅ | Beacons, RSID, PageName |
| Prerequisite validation | ✅ | ✅ | Four checks |
| Proceed despite site blockers | ✅ | ✅ | Blocker dialog |
| Select All deploy | ✅ | ✅ | `deployAllGoals` |
| Infer goals from observed DL only | ❌ | 🎯 Target | §6.4 — needed when site event names differ from blueprint |
| Dual-stack: validate adobeDataLayer separately from GTM | ❌ | 🎯 Target | §14 — reduce false `cms_code_changes_required` |
| Payload path inference (nested vs flat) | ❌ | 🎯 Target | §5.7 — e.g. `eventInfo` vs `internalCampaign` |
| Post-heal auto verify | Partial | Partial | `audit-adobe-heal-verify.ts` |
| Adobe rollback | ✅ | ✅ | Manifest-based |

---

## 12. Error catalog (developer)

| Message | Cause | Fix |
|---------|-------|-----|
| Adobe Launch property is not configured | No `PR…` in autotag schema | Save `/deploy/configure/{id}` |
| No Define Goals are available | No saved/industry/blueprint match | Set industry; select prescriptive rows; save goals |
| No deployable KPI metrics match... | `ensureProjectGoalsForAdobeHeal` exhausted sources | Add industry KPIs or run prescriptive audit |
| No Adobe Launch tracking rules could be generated | Goals lack `datalayer_event_name` | Fix goal generator output |
| Client data layer extension not found | Package not in Launch company | Install in Adobe UI |
| cms_code_changes_required | Site missing DL pushes **or** GA4-only / wrong event shape | Verify `adobeDataLayer` pushes in `observed_contract`; align §5.7 |
| Audit PASS for Launch but FAIL for beacons | Empty Launch property | Heal infrastructure batch first (§6.6) |
| Dual push in CMS but `datalayer_pushes: []` | Probe timing or hook after push | Ensure interaction handlers fire on audit probe; check `__healProofPushes` |
| GA4 `formStart` in beacons, Adobe FAIL | Wrong platform signal | Adobe heal ignores GA4; fix Launch rules + `adobeDataLayer` |

---

## 13. Testing guide

### 13.1 Phase 1 integration test

1. Project with saved Define Goals + connected property + existing rules
2. Audit → select **one** form FAIL row
3. Assert `scoped_project_data.goals` contains only form metric
4. Assert `deploy_manifest` lists only new/updated entities
5. Assert existing unrelated rules unchanged in Reactor

**Fixtures:** `backend/tests/test_adobe_heal_contract.py`, `frontend/tests/lib/audit-adobe-heal-validation.test.ts`

### 13.2 Phase 2 integration test (dual-stack greenfield)

1. New project, empty `project_complete_details`
2. Site fixture: `adobeDataLayer` + `dataLayer` init, dual `pushEvent()`, optional GTM stub
3. Connected empty Launch property (extensions only)
4. Prescriptive audit with `expected_contract` on rows
5. Auto Heal infrastructure batch → assert `/b/ss/` beacons > 0
6. Auto Heal one interaction row → assert rules reference `adobeDataLayer` event name
7. Re-audit → `observed_contract.datalayer_pushes` non-empty for probed interactions
8. Assert GA4-only responses do **not** mark Adobe scenarios PASS

**E2E reference:** `backend/tests/test_prescriptive_phone_probe_e2e.py`

### 13.3 Manual curl

`backend/tests/manual/test_adobe_heal_trigger_curl.py` — trigger payload shape.

---

## 14. Phase implementation roadmap

### Phase 1 (harden existing)

- [ ] Ensure `skip_global_rule` logic is consistent when pageload rule partially exists
- [ ] Diff view: manifest vs pre-heal Reactor snapshot
- [ ] Auto verify all `row_keys` after publish
- [ ] Validation: treat `adobeDataLayer` pushes as distinct from GTM/GA4 signals

### Phase 2 (greenfield / dual-stack completion)

- [ ] **Observed data layer → goals** (`goal_generator_from_observed.py`)
- [ ] Wire observed inference into `ensureProjectGoalsForAdobeHeal`
- [ ] When `expected_contract` and observed pushes disagree, prefer **observed** for greenfield (`metadata.source = observed_datalayer`)
- [ ] **Payload path resolver** — map nested site shapes (e.g. `eventInfo.*`) to data element paths dynamically
- [ ] Relax `data_layer_values_missing` when `__healProofPushes` contains matching `event` for selected rows
- [ ] Relax `cms_code_changes_required` when `adobeDataLayer` pushes exist but only GA4 beacons recorded
- [ ] Persist `observed_contract` + `element_metadata` on audit save (`research1.md` §5.1)
- [ ] Document embed URL sync after first publish (dev environment)
- [ ] Optional: create property via API when `property_mode: new` (today: greenfield still uses manual property + connect)

---

## 15. Quick decision tree

```text
User clicks Auto Heal (activePlatform=adobe_launch)
│
├─ project has PR… in autotag config?
│    NO → stop: /deploy/configure/{id} (HTML script alone is not enough)
│    YES
│
├─ site has adobeDataLayer init? (dataLayer/GTM optional)
│    NO → site CMS work required
│    YES → site prerequisite largely met; continue
│
├─ goals resolvable (saved | industry | blueprint | infra)?
│    NO → stop: prescriptive audit / industry / observed-DL inference (§6.4)
│    YES → persist goals if generated
│
├─ validateAdobeHealPrerequisites
│    blockers → show dialog → user may Proceed
│    NOTE: cms_code_changes_required may fire on dual-stack sites until §14 fixes land
│
├─ execute_implementation (reuse property, reuse_existing upsert)
│
├─ publish library → poll status
│
└─ re-audit: success = adobeDataLayer pushes + /b/ss/ beacons (not GA4-only)

Phase 1: saved goals + skip_global_rule + minimal manifest delta
Phase 2: empty Launch property + dual DL site OK + infrastructure heal before interactions
```

---

## 16. Related documents

- [Adobe-Launch-Heal-Deploy-Modules.md](./Adobe-Launch-Heal-Deploy-Modules.md) — module breakdown + publish
- [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) — product requirements + dynamic response model
- [Adobe-Heal-Industry-KPI-Matching-Guide.md](./Adobe-Heal-Industry-KPI-Matching-Guide.md) — metric matching rules
- [tracking-discovery/06-Goal-Generator.md](./tracking-discovery/06-Goal-Generator.md) — blueprint goal generation
- [research1.md](./research1.md) — audit persistence gaps, validation limitations
- [Auto-Heal-Project-Goals-Not-Configured-Fix.md](./Auto-Heal-Project-Goals-Not-Configured-Fix.md) — troubleshooting goals flags

---

## 17. Appendix — Xerabank-style dual-stack reference (illustrative)

> **Not hardcoded in product.** Documents a real pattern for developer testing. Any site with the same architecture follows the same heal path.

| Site component | Example |
|----------------|---------|
| Adobe DL init | `window.adobeDataLayer = window.adobeDataLayer \|\| []` |
| GTM DL init | `window.dataLayer = window.dataLayer \|\| []` |
| Central push | `pushEvent(event, data)` → both layers |
| CTA event | `internalcampaignClick` with nested `eventInfo` |
| Form event | `formStart` with `form.name`, `form.category` |
| Search events | `searcheswithResult` / `searcheswithoutResult` (may ≠ blueprint `search`) |
| Launch embed | `launch-{id}-development.min.js` |
| Launch property in app | Must be saved as `PR…` — separate from HTML paste |

**Typical audit outcome before heal:**

| Scenario | Likely result | Root cause |
|----------|---------------|------------|
| `adobe_launch` | PASS | Script loads |
| `adobe_analytics_beacons` | FAIL | Empty property — no rules/extension |
| `form_tracking_*` | FAIL `missing_datalayer` or GA4 in beacons | Launch not listening; path/event mismatch |
| Interaction rows | FAIL | No `/b/ss/` after probe |

**Heal path:** §6.6 — infrastructure batch first, then interactions; Adobe-only (`activePlatform=adobe_launch`).

---

**Summary:** Phase 1 and Phase 2 share one deploy pipeline. Phase 1 emphasizes **reuse and scoped upsert** on a mature property. Phase 2 means **greenfield Launch configuration**, not necessarily a greenfield website — dual-stack sites with `adobeDataLayer` + GTM are supported when healing **Adobe Launch only**. The primary gaps are: **(1)** app connection to `PR…`, **(2)** empty Launch property (rules/DEs), **(3)** event/payload alignment between site pushes and blueprint contracts, **(4)** observed-DL goal inference not yet built.
