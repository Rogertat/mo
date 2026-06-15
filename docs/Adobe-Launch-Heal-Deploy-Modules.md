# Adobe Launch Auto-Heal — Three Independent Modules

**Version:** 1.1.0  
**Date:** 2026-06-15  
**Scope:** `adobe_launch` only (not AEP Web SDK)  
**Parent:** [Adobe-Features-Overview.md](./Adobe-Features-Overview.md)

This document separates Adobe Launch Auto-Heal into **three independent modules**. Each module can be read, operated, and reasoned about on its own. All behavior described here is **instance-agnostic**: outputs are computed from live audit rows, project Define Goals, connected Launch property metadata, and Reactor API responses — never from fixed templates, hardcoded site assumptions, or per-customer regex rules.

---

## Design principles (all modules)

| Principle | Meaning in this product |
|-----------|-------------------------|
| **Instance-agnostic** | The same code path serves every customer property. Selection scope comes from `scenario_ids`, `row_keys`, `heal_rows`, and Define Goals contracts — not from domain names, industry names, or pattern-matched URL fragments. |
| **Structured scenario identity** | Audit scenarios are identified by `scenario_id`, `category`, `scenario_title`, and `source_url` emitted by the audit engine. Form instances use structured IDs (`form_tracking_{index}_{phase}`) parsed by prefix/split logic in `adobe_heal_scenario_registry.py`, not ad-hoc regex fixes per site. |
| **Metric contract matching** | Deployable Launch artifacts are derived from Define Goals metrics that expose `datalayer_event_name` and data-layer paths (`adobe_heal_metrics.py`, `define-goals-contract.ts`). Matching uses interaction type + scenario registry + metric spec keys — not metric-name substring heuristics tied to one instance. |
| **No silent fallback paths** | If prerequisites, scoped goals, property configuration, or Reactor publish steps cannot complete, the flow **stops with an explicit error**. The product does not substitute generic rules, alternate properties, or full-catalog deploy when scoped deploy is requested. |
| **Manifest-tracked side effects** | Every Launch entity created or updated during heal is recorded in `deploy_manifest` for rollback and auditability. |
| **Reactor relationship-driven publish** | Library resource selection uses Reactor `relationships.extension` on rules, data elements, and rule components — never hardcoded extension ids, package names, or per-property regex. |

---

## Module index

| # | Module | Primary responsibility | Key entry points |
|---|--------|------------------------|------------------|
| **1** | [Auto-Heal Deploy Orchestration](#module-1-auto-heal-deploy-orchestration) | Validate, scope goals, trigger background deploy, run Reactor upsert steps | `runAuditAutoHealDeploy`, `trigger_adobe_implementation`, `execute_implementation` |
| **2** | [Launch Library Build & Publish](#module-2-launch-library-build--publish) | Publish healed changes to staging via Adobe publishing flow | `publish_launch_library_to_staging`, `wait_for_launch_build` |
| **3** | [Post-Heal Verification & Outcome](#module-3-post-heal-verification--outcome-tracking) | Re-audit healed URLs, score delta, persist verification, UI update | `runAdobePostHealVerification`, `persistAdobeHealVerification` |

```mermaid
flowchart LR
  M1[Module 1<br/>Deploy Orchestration] --> M2[Module 2<br/>Library Build & Publish]
  M2 --> M3[Module 3<br/>Verification & Outcome]
```

Modules 1 and 2 run in one backend background task but are **logically independent**: Module 1 can complete rule/data-element upserts while Module 2 decides whether a staging library must be built.

---

# Module 1: Auto-Heal Deploy Orchestration

## 1.1 Purpose

Turn selected audit FAIL/WARN rows into a **scoped** Adobe Launch configuration change on the **already-connected** property. Module 1 does not create a new Launch property during heal.

## 1.2 Functionality flow

```mermaid
flowchart TB
  A[User selects FAIL/WARN rows] --> B[validateAdobeHealPrerequisites]
  B -->|blockers| C[AuditAdobeHealBlockersDialog]
  B -->|ok| D[Heal confirm dialog]
  D --> E[runAuditAutoHealDeploy]
  E --> F[ensureProjectGoalsForAdobeHeal]
  F --> G[POST /adobe/trigger-implementation]
  G --> H[Background: execute_autotag_implementation_with_db_update]
  H --> I[execute_implementation steps 0–5]
  I --> J[append_adobe_heal_history]
  J --> K[GtmDeployProgressDialog polls status]
```

### Call stack (deploy orchestration)

```
handleAutoHealProceed  (audit-results-real.tsx)
  └─ runAuditAutoHealDeploy  (audit-auto-heal-service.ts)
       ├─ ensureProjectGoalsForAdobeHeal  (audit-heal-goals-resolver.ts)
       ├─ getAutotagByProject → selectAdobeHealAutotagConfiguration
       └─ POST /adobe/trigger-implementation
            └─ background_tasks → execute_autotag_implementation_with_db_update
                 └─ execute_implementation  (autotag_main.py)
                      ├─ build_adobe_deploy_plan + validate_heal_deploy_project_data
                      ├─ Step 0: authenticate (IMS)
                      ├─ Step 1: reuse existing_property_id
                      ├─ Step 2: ensure_required_launch_extensions
                      ├─ Step 3: create_data_elements (reuse_existing, deploy_manifest)
                      ├─ Step 4: create_rules (skip_global_rule, reuse_existing, deploy_manifest)
                      ├─ Step 5: list_property_environments (or create if absent)
                      └─ → Module 2: library_build (step 6)
```

## 1.3 Operations

| Operation | Actor | Description |
|-----------|-------|-------------|
| **Prerequisite validation** | Frontend | Four dynamic checks from live audit + Define Goals (`audit-adobe-heal-validation.ts`) |
| **Goal scoping** | Frontend + backend | Keep only metrics matching selected `scenario_ids` / `heal_rows` |
| **Deploy plan build** | Backend | `build_adobe_deploy_plan()` produces scoped `actions` (data elements, rules, library intent) |
| **Trigger deploy** | Backend route | `POST /adobe/trigger-implementation` — validates property, commits `implementing` status, queues background task |
| **Reactor upsert** | `AutotagService` | Create or update scoped data elements and rules on connected property |
| **Heal history** | Backend | `append_adobe_heal_history()` stores manifest + heal context after successful deploy |
| **Progress polling** | Frontend | `GtmDeployProgressDialog` → `getImplementationStatus(implementationId)` |
| **Rollback** | Backend | `POST /adobe/rollback` → `adobe_rollback_service.py` deletes manifest-tracked entities |

## 1.4 Prerequisite checks (instance-agnostic)

Before heal proceeds, the UI evaluates checks **per healed URL** from live audit data:

| Check ID | Label | Fails when |
|----------|-------|------------|
| `launch_script_missing` | Adobe Launch script on website | `adobe_launch` (or alloy launch presence) scenario is FAIL/WARN on the healed URL |
| `data_layer_values_missing` | Required data layer values | Selected issues require a data-layer contract but Define Goals metrics lack `datalayer_event_name` or data-layer paths |
| `form_button_data_missing` | Form / button data on website | Audit found no interactable forms or CTAs where form/button heal was selected |
| `cms_code_changes_required` | CMS / application code changes | Any site-side prerequisite above failed |

Messages include **specific URLs and scenario evidence** from the audit response for that project — not a generic string shared across instances.

## 1.5 Configurations

### Frontend / project configuration

| Configuration | Storage | Required for heal |
|---------------|---------|-------------------|
| Connected Launch `property_id` | `AutotagConfigureDB.auto_tag_schema_details` | Yes — heal reuses this property |
| IMS credentials (`client_id`, `client_secret`, `api_key`, `ims_org`, `company_id`) | `auto_tag_schema_details` | Yes |
| Report suite IDs (dev / staging / prod) | `auto_tag_schema_details` | Required for Analytics rule path; empty suites → Web SDK path (rules skipped) |
| Define Goals (`goals` tree with metrics + events) | `ProjectCompleteDetailsDB.project_data` | Yes — scoped metrics drive deploy |
| Heal selection | Request payload: `scenario_ids`, `row_keys`, `heal_rows`, `issue_types`, `categories` | Yes |

### Backend `heal_context` shape

```json
{
  "issue_types": ["Form", "Button / CTA"],
  "categories": ["Form Tracking"],
  "scenario_ids": ["form_tracking_1_formStart"],
  "deploy_all_goals": false,
  "row_keys": ["https://example.com/apply::Form Tracking::form_tracking_1_formStart::0"],
  "heal_rows": [
    {
      "scenario_id": "form_tracking_1_formStart",
      "category": "Form Tracking",
      "scenario_title": "Form start not tracked"
    }
  ],
  "scoped_project_data": { "goals": [] },
  "auto_verify": true
}
```

All fields are populated from the user's selection and live project payload at request time.

### Scoped deploy plan output (`build_adobe_deploy_plan`)

| Field | Source | Use |
|-------|--------|-----|
| `scenario_ids` | Heal selection | Limits rule/DE generation |
| `form_contexts` | Parsed form scenario + matched metric spec | Per-form-instance deploy scope |
| `actions` | Goals + form contexts | Declares intended data elements, rules, library build |
| `scoped_project_data` | Filtered goals tree | Passed into `execute_implementation` as narrowed XDR config |

Metric matching uses `find_matching_metric_for_row()` (`adobe_heal_metrics.py`) with interaction type from `derive_interaction_type()` — driven by scenario registry and row metadata, not instance-specific naming rules.

## 1.6 Backend handling

### Trigger route (`autotag_routes.py` → `trigger_adobe_implementation`)

1. Load `AutotagConfigureDB` and verify `project_id` match.
2. Resolve `property_id` from saved schema; reject if not usable.
3. `verify_launch_deploy_access()` — IMS auth + property belongs to configured company.
4. Load `project_data` from `ProjectCompleteDetailsDB` (active row).
5. Build and validate heal plan; return `400` if no deployable metrics for selection.
6. Set `implementation_id`, `auto_tag_status = implementing`, commit.
7. Queue `execute_autotag_implementation_with_db_update` as background task.

### `execute_implementation` — heal-specific behavior (steps 0–5)

| Step | ID | Heal behavior |
|------|-----|---------------|
| 0 | `auth` | IMS token via saved credentials |
| 1 | `property` | **Reuse** `existing_property_id`; `get_launch_property()` validates it exists |
| 2 | `extensions` | `ensure_required_launch_extensions()` — install missing Analytics, Client Data Layer, Plugins |
| 3 | `data_elements` | Extract from scoped XDR; `reuse_existing=True`; record in `deploy_manifest` |
| 4 | `rules` | Extract from scoped XDR; `skip_global_rule=True`; `reuse_existing=True`; fail if interaction requires rules but none generated |
| 5 | `environments` | `list_property_environments()`; create only if property has none |

### Failure handling

| Failure point | Behavior |
|---------------|----------|
| Invalid scoped goals | `400` from trigger or `execute_implementation` with explicit message |
| Missing Client Data Layer extension | `500` — deploy stops |
| Missing connected property | `400` at trigger |
| Any uncaught exception | `persist_implementation_failure()` + `ADOBE_DEPLOY_FAILED` activity log |
| DB error after long Reactor call | Step status update may fail independently of Reactor success (fresh DB session per `update_step_status`) |

### Heal history and manifest (post-success wrapper)

```
execute_autotag_implementation_with_db_update
  └─ append_adobe_heal_history(config, implementation_id, heal_manifest)
       ├─ heal_context, heal_plan, library_build (from Module 2)
       ├─ created / updated rules and data_elements ids
       └─ healed_by_user_id, healed_by_email
```

## 1.7 Real-time usage examples

### Example A — Form start on one URL (typical heal)

**Context:** Audit on `https://customer.com/loan-application` reports `form_tracking_1_formStart` = FAIL. Define Goals has a Form metric with `datalayer_event_name: formStart` and paths `form.name`, `form.step`.

| Phase | What happens |
|-------|----------------|
| Select row | `row_keys` and `scenario_ids` capture exact scenario + URL |
| Validation | Launch script check passes; data-layer contract check passes if metric has event + paths |
| Scope | Only Form-related metrics for that scenario remain in `scoped_project_data` |
| Deploy | Data elements for `form.name`, `form.step`; rule with focus trigger for `formStart`; global page rule skipped |
| History | Manifest records created rule/DE ids for rollback |

### Example B — Multiple URLs, same scenario type

**Context:** User selects form start failures on three URLs in one heal batch.

| Phase | What happens |
|-------|----------------|
| Selection | `row_keys` list contains one entry per URL × scenario |
| Scope | `scenario_ids` deduplicated; `heal_rows` preserve per-row category/title |
| Deploy | Rules/DEs generated from union of scoped metrics (still not full catalog unless `deploy_all_goals: true`) |
| Verify (Module 3) | Re-audit uses URL set derived from `row_keys` |

### Example C — Blocked by site prerequisite

**Context:** User selects button tracking heal but audit evidence shows no interactable CTA on page.

| Phase | What happens |
|-------|----------------|
| Validation | `form_button_data_missing` fails with URL list from audit |
| UI | `AuditAdobeHealBlockersDialog` — user can review evidence; CMS-side fix required before Launch-only heal can succeed |
| Deploy | Does not start until user proceeds past blockers with understanding (Launch cannot invent DOM elements) |

### Example D — Rollback after heal

**Context:** Heal deploy completed; user chooses rollback from heal record UI.

```
POST /adobe/rollback
  └─ adobe_rollback_service.rollback_adobe_heal_deploy
       ├─ load manifest by implementation_id
       ├─ delete_launch_resource for each manifest.created rule / data_element
       └─ publish_launch_rollback_to_staging (Module 2 rollback path)
```

---

# Module 2: Launch Library Build & Publish

## 2.1 Purpose

After Module 1 upserts rules and data elements in Reactor, Module 2 **publishes** those changes to the **staging** environment so they take effect on the staging embed script. This module implements Adobe's required publishing sequence; it does not skip development build or submit.

## 2.2 Functionality flow

```mermaid
flowchart TB
  A[Step 6: library_build RUNNING] --> B[release_launch_environment dev + staging]
  B --> C[resolve_launch_library_resources]
  C --> D[resolve_launch_library_extension_dependencies]
  D --> E[prepare_launch_resources_for_library]
  E --> F{publishable resources?}
  F -->|no| G[skipped: no_publishable_changes]
  F -->|yes| H[create_launch_library]
  H --> I[add_resources_to_launch_library]
  I --> J[assign dev → build → wait]
  J --> K[transition submit]
  K --> L[assign staging → build → wait]
  L --> M[extract_launch_build_artifact_url]
  M --> N[update_step_status COMPLETED]
```

### Call stack (library publish)

```
execute_implementation  (is_heal_deploy)
  └─ update_step_status(..., 6, RUNNING)
  └─ publish_launch_library_to_staging(...)
       ├─ find_launch_environment_id(development | staging)
       ├─ release_launch_environment(dev)
       ├─ release_launch_environment(staging)
       │    └─ _unwind_launch_library_for_environment_release (if blocked)
       ├─ resolve_launch_library_resources(deploy_resource_ids + manifest)
       ├─ resolve_launch_library_extension_dependencies
       ├─ prepare_launch_resources_for_library
       ├─ if total_resources == 0 → return skipped
       ├─ create_launch_library(property_id, library_name)
       ├─ add_resources_to_launch_library (per resource type)
       ├─ assign_launch_library_environment → development
       ├─ create_launch_library_build → wait_for_launch_build
       ├─ transition_launch_library("submit")
       ├─ assign_launch_library_environment → staging
       ├─ create_launch_library_build → wait_for_launch_build
       └─ extract_launch_build_artifact_url
  └─ update_step_status(..., 6, COMPLETED, library_build_result)
```

## 2.3 Operations

| Operation | Description |
|-----------|-------------|
| **Environment release** | Free dev/staging slots if another non-live library occupies them |
| **Library unwind** | Move blocking libraries toward `development` via Reactor transitions (`submitted`→`reject`, `approved`→`reject`, `rejected`→`develop`) |
| **Resource resolution** | Collect rule, data element, and extension revision ids touched by this heal run |
| **Pending-change detection** | `launch_resource_has_pending_publish_changes()` — only publish resources with unpublished revisions |
| **Extension revision inclusion** | When revised rules or data elements are added to a library, **every** extension id returned by `collect_launch_resource_extension_dependency_ids()` is resolved via `resolve_launch_library_revision_id()` and added to the library — regardless of whether the extension head appears already published upstream |
| **Dev build** | Required upstream step before staging |
| **Submit transition** | Moves library into submitted state per Adobe publishing rules |
| **Staging build** | Produces staging artifact URL |
| **Skip (not failure)** | When zero publishable resources — Launch already matches healed configuration |
| **Build failure surfacing** | `wait_for_launch_build` reads `meta.status_details.errors` from Reactor |

## 2.4 Configurations

| Configuration | Where set | Module 2 impact |
|---------------|-----------|-----------------|
| Development environment | Launch property (listed or created in Module 1 step 5) | Required — dev build target |
| Staging environment | Launch property | Required — staging build target |
| Host on environment | Launch property admin (Akamai managed for app-created properties) | Build fails at Reactor if host invalid — app does not pre-validate host on heal reuse path |
| `LAUNCH_LIBRARY_BUILD_MAX_WAIT_SEC` | `autotag_main.py` constant | Build poll timeout |
| `LAUNCH_LIBRARY_UNWIND_MAX_ATTEMPTS` | `autotag_main.py` constant | Max unwind retries for blocking libraries |
| Library name | Generated at runtime | `Auto Heal {YYYYMMDDHHMMSS}` UTC |

### What Module 2 validates vs delegates to Adobe

| Check | Handled by app | Delegated to Reactor / Adobe |
|-------|----------------|------------------------------|
| Dev + staging env ids exist | Yes — hard fail if missing | — |
| Upstream dev → submit → staging sequence | Yes — enforced in code | — |
| Blocking non-live library on environment | Yes — unwind or fail | — |
| Live library on environment | Yes — `409` with library name/id | User must resolve in Launch UI |
| Host assignment / SFTP credentials | No on heal reuse | Build API returns failure details |
| Custom code syntax in rules | No pre-lint | Build compiler via `status_details.errors` |
| Extension misconfiguration flags | No UI scan | May appear in build error details |

## 2.5 Backend handling

### `wait_for_launch_build`

Polls `GET /builds/{build_id}` until `status` is `succeeded` or `failed`.

On failure:

```python
failure_details = extract_launch_build_failure_details(build_payload)
# Reads data.meta.status_details.errors[].detail | title
raise HTTPException(400, detail="Launch build {id} failed... {failure_details}")
```

### `no_publishable_changes` (success path, not error)

Returned when `total_resources == 0` after resource preparation. Step 6 completes with `skipped: true`. Frontend (`gtm-deploy-progress-dialog.tsx`) shows an informational message explaining why no new library was published.

### Environment release constraints

| Condition | Result |
|-----------|--------|
| Environment empty | Continue |
| Occupying library not live | Unwind + unassign |
| Occupying library **currently live** | `409` — manual intervention required |
| Unwind exhausts attempts | `409` with last publishing state |

### Extension revision inclusion policy (v1.1.0 fix)

Adobe Launch compiles each rule and data element revision against a **specific extension revision snapshot**. A library build fails when those resources are present but their dependent extension revisions are absent — Reactor returns errors such as:

> *Data element DE… is invalid because it relies on a revision of the extension EX…*

#### Why this happens on existing properties

Auto Heal reuses an existing Launch property (`reuse_existing=True`). Module 1 updates rules and data elements, producing **new** revision snapshots that still reference extension ids from Reactor `relationships.extension`. Those extensions may already have published revisions on the property baseline. Prior logic skipped extensions whose working copy looked clean, assuming dependents would “inherit from upstream.” Reactor does **not** apply that inheritance inside a fresh development library — the exact extension revision must be explicitly added.

#### Instance-agnostic resolution (no regex, no fallbacks)

`prepare_launch_resources_for_library()` applies one rule derived from Reactor relationships only:

```mermaid
flowchart TB
  A[Revise rules + data elements with pending changes] --> B{Any revised rules or DEs?}
  B -->|no| C[Include only extensions with pending changes from candidate set]
  B -->|yes| D[collect_launch_resource_extension_dependency_ids on revised ids]
  D --> E[For each dependency extension id]
  E --> F[resolve_launch_library_revision_id]
  F --> G[Add revision id to library extensions list]
  C --> F
```

| Input | Source | Instance-agnostic because |
|-------|--------|---------------------------|
| Rule ids | `deploy_resource_ids` + `deploy_manifest` from this heal run | Scoped to manifest-tracked entities only |
| Data element ids | Same | Same |
| Extension dependency ids | `GET /rules/{id}`, `GET /data_elements/{id}`, `GET /rules/{id}/rule_components` → `relationships.extension.data.id` | Read from live Reactor payloads per property |
| Extension revision id | `resolve_launch_library_revision_id()` — latest clean revision or newly created snapshot | Uses Reactor `dirty` + `revision_number` + revisions list |

There is **no** alternate publish path, **no** default extension substitution, and **no** URL or property-name pattern matching.

#### Backend handling (`prepare_launch_resources_for_library`)

```
prepare_launch_resources_for_library(resources)
  ├─ extension_candidate_ids ← resources.extensions + dependency scan of input rules/DEs
  ├─ Pre-revise extensions with pending changes (creates snapshots if needed)
  ├─ Revise rules/data_elements with pending changes → prepared["rules"], prepared["data_elements"]
  ├─ if prepared rules or DEs:
  │    extensions_to_include ← collect_launch_resource_extension_dependency_ids(prepared rules/DEs)
  ├─ extensions_to_include += extension candidates with pending changes
  └─ for each extension in extensions_to_include:
       prepared["extensions"].append(resolve_launch_library_revision_id(...))
```

Log line on success path:

```
Including Launch extension revision {revision_id} for '{name}' ({head_id}) in library publish.
```

#### Configuration impact

| Setting | Effect on extension inclusion |
|---------|------------------------------|
| `reuse_existing=True` (heal on connected property) | Most common trigger — updates create new rule/DE revisions while extensions may look upstream-published |
| `deploy_manifest` buckets `created` / `updated` | Limits which rule/DE ids enter resource resolution |
| Extension install in Module 1 step 2 | May create dirty extension heads; pre-revise loop snapshots them before rule/DE revision |

### Rollback publish path

`publish_launch_rollback_to_staging` follows the same dev → submit → staging sequence after disabling/deleting heal resources, used by `adobe_rollback_service.py`.

## 2.6 Real-time usage examples

### Example A — New rules published to staging

**Context:** Module 1 created one new rule and two data elements with pending revisions.

| Step | Reactor action |
|------|----------------|
| Resources | 1 rule + 2 data elements + dependent extension revisions added to library |
| Dev build | Succeeds |
| Submit | Library transitions to submitted |
| Staging build | Succeeds; `library_url` returned |
| UI | Deploy dialog shows library build step completed |

### Example B — Heal touched entities already published

**Context:** Re-run heal on same property; `reuse_existing` updates idempotent revisions but nothing pending.

| Step | Result |
|------|--------|
| Resource prep | `total_resources == 0` |
| Module 2 | `skipped: true`, reason `no_publishable_changes` |
| UI | "Nothing to build — no new changes to publish" with deploy stats hint |

### Example C — Extension revision included with dependent rules (v1.1.0)

**Context:** Heal updates six data elements and ten rules on an existing property. Extensions `gcoe-adobe-client-data-layer`, `common-analytics-plugins`, and `adobe-analytics` already have published revisions (`revision_number > 0`, `dirty: false`).

| Step | Result |
|------|--------|
| Module 1 | Rules and data elements revised with pending changes |
| `collect_launch_resource_extension_dependency_ids` | Returns `EX…` ids from Reactor relationships on revised resources |
| `prepare_launch_resources_for_library` | Adds extension revision ids to library — does **not** skip as “upstream published” |
| Dev build | Succeeds — compiler has matching extension revisions |
| Staging build | Succeeds; `library_url` returned |

**Prior failure (v1.0.0):** Extensions were skipped with log `Skipping upstream Launch extensions … revision already published`. Build failed with `relies on a revision of the extension EX…` for every dependent data element and rule component.

### Example D — Build fails due to true Reactor misconfiguration

**Context:** Extension package settings are invalid at the Reactor compiler level (not a missing revision in the library).

| Step | Result |
|------|--------|
| Staging build | `status: failed` |
| App | `extract_launch_build_failure_details` surfaces compiler errors from `meta.status_details.errors` |
| UI | `GtmDeployProgressDialog` shows error on `library_build` step |
| Module 3 | Does not run — deploy `onComplete` only fires on full success |

### Example E — Live library blocks staging environment

**Context:** Customer has a production-live library assigned to staging slot.

| Step | Result |
|------|--------|
| `release_launch_environment(staging)` | Detects `currently_live` |
| App | `409` with library name and id |
| User action | Resolve in Adobe Tags publishing UI, then retry heal |

---

# Module 3: Post-Heal Verification & Outcome Tracking

## 3.1 Purpose

Prove that the heal changed tracking outcomes on the **same URLs and scenarios** the user selected — not the whole site catalog. Module 3 runs **after** Module 1+2 report deploy completed in the progress dialog.

## 3.2 Functionality flow

```mermaid
flowchart TB
  A[GtmDeployProgressDialog onComplete] --> B[handleDeployComplete]
  B --> C[saveHealRecordsForBatch]
  C --> D[runAdobePostHealVerification]
  D --> E[runAnalyticsPresenceAudit launch]
  E --> F[waitForAuditComplete]
  F --> G[getAuditScenarios]
  G --> H[buildHealVerificationResults]
  H --> I[updateHealRecordVerification local]
  I --> J[applyAdobeHealVerificationToAuditView]
  J --> K[persistAdobeHealVerification]
  K --> L[setHealScoreDeltaBanner]
```

### Call stack (verification)

```
handleDeployComplete  (audit-results-real.tsx, deployPlatform === adobe_launch)
  └─ saveHealRecordsForBatch(projectId, { rowKeys, beforeSnapshots, implementationId, ... })
  └─ runAdobePostHealVerification  (audit-adobe-heal-verify.ts)
       ├─ urlsFromHealRowKeys(row_keys)
       ├─ AuditApiService.runAnalyticsPresenceAudit({ audit_type: launch, urls, audit_depth })
       ├─ waitForAuditComplete(sessionId)
       ├─ AuditApiService.getAuditScenarios(auditId)
       ├─ buildHealVerificationResults(beforeSnapshots vs scenarios)
       ├─ updateHealRecordVerification (localStorage heal records)
       └─ returns { rowResults, scoreDelta, verificationAuditId, afterHealthScore }
  └─ applyAdobeHealVerificationToAuditView → patch audit table UI
  └─ persistAdobeHealVerification → POST /adobe/heal-verification
       └─ update_adobe_heal_verification(config, implementation_id, verification)
```

## 3.3 Operations

| Operation | Description |
|-----------|-------------|
| **Before snapshot capture** | At heal confirm: `buildBeforeSnapshotsFromHealRows` stores per-`row_key` status |
| **Scoped re-audit** | Only URLs extracted from `row_keys`; same `audit_depth` as original audit |
| **Per-row compare** | Match `scenario_id` + `source_url` from new scenarios to before snapshot |
| **Verification status** | `PASS`, `FAIL`, `IMPROVED`, `UNCHANGED`, etc. per heal record contract |
| **Score delta** | Overall and per-category delta when audit returns health score |
| **UI patch** | Audit results table shows after-status without full page reload |
| **Backend persist** | Verification record attached to heal history on `AutotagConfigureDB` |
| **Banner** | `formatHealthScoreDeltaLine` shows before → after when available |

## 3.4 Configurations

| Configuration | Source | Role |
|---------------|--------|------|
| `row_keys` | Heal selection | Drives which URLs to re-audit |
| `beforeSnapshots` | Captured at heal start | Per-row before status |
| `audit_depth` | Original audit `technical_details.audit_depth` | `single` or `multi` — passed to verification audit |
| `primaryUrl` | Heal batch URL | Seed URL for audit API when multi-URL |
| `auto_verify` | `heal_context` on trigger | Set `true` by frontend; documents intent (verification still UI-driven after deploy) |
| Local heal records | Browser storage via `audit-heal-records.ts` | Survives refresh; holds verification before backend sync |
| Backend verification | `POST /adobe/heal-verification` | Long-term record on config schema |

### Verification result shape (per row)

| Field | Meaning |
|-------|---------|
| `storage_key` | Same key as heal `row_keys` entry |
| `scenario_id` | Audit scenario compared |
| `before_status` / `after_status` | From snapshot vs re-audit |
| `verification_status` | Derived outcome (improved / unchanged / regressed) |
| `before_health_score` / `after_health_score` | Optional per-row score context |
| `category_score_delta` | PRD category impact when available |

## 3.5 Backend handling

### `persist_adobe_heal_verification` (`autotag_routes.py`)

1. Validate `config_id` + `project_id`.
2. Build verification object with `verified_at`, `verification_audit_id`, scores, `row_results`.
3. `update_adobe_heal_verification(config, implementation_id, verification)`.
4. Commit + `ADOBE_HEAL_VERIFY` activity log.

Verification persistence is **best-effort from UI**: local heal records are updated first; backend sync failure does not erase local verification state.

### Matching logic (instance-agnostic)

`buildHealVerificationResults` and `applyAdobeHealVerificationToAuditView` match rows by:

- `scenario_id` (case-normalized)
- `source_url` when present on both sides

No URL pattern matching or site-specific scenario aliasing.

## 3.6 Real-time usage examples

### Example A — Form start heal succeeds verification

**Context:** Before heal `form_tracking_1_formStart` = FAIL on `https://customer.com/apply`. After staging library published and staging script on page.

| Phase | Outcome |
|-------|---------|
| Re-audit | Same URL, launch audit type |
| Compare | `after_status` = PASS |
| `verification_status` | IMPROVED |
| Score | Banner e.g. "Health score 58 → 71 (+13)" |
| UI | Heal status cell shows verified pass |

### Example B — Launch fixed but site data layer still missing

**Context:** Module 1 deployed rule; site never pushes `formStart` into `adobeDataLayer`.

| Phase | Outcome |
|-------|---------|
| Re-audit | Scenario still FAIL |
| `verification_status` | UNCHANGED or FAIL |
| Score delta | Zero or negative |
| User signal | Verification shows Launch deploy succeeded but site-side data layer prerequisite still failing |

### Example C — Multi-URL batch

**Context:** Three `row_keys` across two URLs.

| Phase | Outcome |
|-------|---------|
| `urlsFromHealRowKeys` | `["https://a.com/page1", "https://a.com/page2"]` |
| Audit API | `urls` array + `primaryUrl` |
| Results | One `rowResults` entry per `storage_key` |

### Example D — Verification audit timeout

**Context:** Re-audit queue slow or stuck.

| Phase | Outcome |
|-------|---------|
| `waitForAuditComplete` | Throws timeout error |
| UI | `healVerifyError` message; heal record may lack after_status until user refreshes |
| Deploy | Still considered successful — verification is a separate phase |

---

# Cross-module reference

## File map

| Concern | Frontend | Backend |
|---------|----------|---------|
| Prerequisites | `audit-adobe-heal-validation.ts` | — |
| Goal scoping | `audit-heal-goals-resolver.ts` | `adobe_heal_plan.py`, `adobe_heal_metrics.py` |
| Scenario registry | `audit-heal-scenario-registry.ts` | `adobe_heal_scenario_registry.py` |
| Deploy trigger | `audit-auto-heal-service.ts` | `autotag_routes.py` |
| Reactor execution | — | `autotag_main.py` |
| Manifest / rollback | `audit-heal-records.ts` | `adobe_deploy_manifest.py`, `adobe_rollback_service.py` |
| Verification | `audit-adobe-heal-verify.ts` | `autotag_routes.py` → `adobe_heal_history.py` |
| Progress UI | `gtm-deploy-progress-dialog.tsx` | `update_step_status`, `getImplementationStatus` |

## API endpoints (Adobe heal path)

| Method | Path | Module |
|--------|------|--------|
| `POST` | `/adobe/trigger-implementation` | 1 |
| `GET` | implementation status (autotag API) | 1 |
| `POST` | `/adobe/heal-verification` | 3 |
| `POST` | `/adobe/rollback` | 1 (uses Module 2 rollback publish) |

## Status lifecycle

```mermaid
stateDiagram-v2
  [*] --> Validating: User clicks Auto Heal
  Validating --> Blocked: Prerequisites fail
  Validating --> Deploying: User confirms
  Deploying --> Publishing: Steps 0–5 complete
  Publishing --> Deployed: Library build complete or skipped
  Publishing --> Failed: Reactor or DB error
  Deployed --> Verifying: Progress dialog onComplete
  Verifying --> Verified: Re-audit + persist OK
  Verifying --> VerifyError: Re-audit failed
  Deployed --> RolledBack: User rollback
```

---

## Review notes (documentation self-check)

| Topic | Coverage |
|-------|----------|
| Three independent modules | Yes — separate sections with own flow, ops, config, backend, examples |
| Instance-agnostic behavior | Yes — selection via `row_keys` / scenario registry / metric contracts; extension publish via Reactor `relationships.extension` only |
| No fallback paths | Yes — explicit errors and stop behavior only; no alternate deploy paths or extension substitution |
| Extension revision publish fix (v1.1.0) | Yes — Section 2.5 policy + Example C documents relationship-driven inclusion |
| Adobe upstream publish sequence | Module 2 — dev build → submit → staging build |
| Build failure diagnostics | Module 2 — `status_details.errors` only; distinguishes missing-revision (fixed) vs true compiler misconfig |
| Host validation on heal | Documented as gap — reuse path does not pre-check hosts |
| Alignment with code | Matches `autotag_main.py` `prepare_launch_resources_for_library`, `test_prepare_launch_resources_for_library_includes_extension_revisions_for_dependent_resources` as of 2026-06-15 |

**Test coverage for extension revision fix:**

| Test | Asserts |
|------|---------|
| `test_prepare_launch_resources_for_library_includes_extension_revisions_for_dependent_resources` | Revised rules/DEs cause upstream-clean extension `EX_UPSTREAM` to be included via `resolve_launch_library_revision_id` |
| `test_prepare_launch_resources_for_library_includes_extension_with_pending_changes` | Dirty extension included when rule depends on it |
| `test_resolve_launch_library_extension_dependencies_collects_rule_and_data_element_extensions` | Dependency scan reads rule components + DE relationships |

**Suggested follow-up (product, not doc):** Pre-flight host validation on existing properties and richer surfacing of full Reactor build logs in the deploy dialog would close gaps vs Adobe's manual troubleshooting checklist.
