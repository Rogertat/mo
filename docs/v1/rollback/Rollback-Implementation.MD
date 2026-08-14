# Tag Rollback After Auto-Heal — Implementation Design

> **Status:** Design only — no implementation  
> **Date:** 2026-06-24  
> **Source:** `FEAS-ROLLBACK.MD` feasibility study

---

## Executive Summary

This design extends the existing **manifest-driven rollback** foundation (GTM + Adobe Launch) with **pre-heal stability snapshots**, a unified **`RollbackOrchestrator`**, optional **automated rollback on validation failure**, and structured **rollback run persistence**.

**The problem being solved:** Auto-Heal can publish tag changes that regress live tracking. Manual rollback APIs and UI exist today, but there is no pre-deploy record of last-known-stable state, no wire from `auto_verify` / runtime proof failure to compensating rollback, and rollback history lives only in JSON blobs on `autotag_configure`.

**Core safety rule (non-negotiable):**

> **Rollback strategy is a developer/product choice between two options — not a sequential double-check. Option A (manifest) removes only `AA|`-prefixed entities. Option B (version/library revert) restores the full pre-heal container or library state. The team picks one approach per rollout; do not silently chain manifest rollback into version revert.**

```
Shared foundation              Option A — Manifest rollback          Option B — Version revert
─────────────────              ───────────────────────────          ───────────────────────────
Pre-heal snapshot         →    DELETE AA| entities + publish   OR   Republish pre_heal_version_id
GTM: live version ID           (surgical, low blast radius)          (full container restore)
Adobe: library/build ref       Disable + rollback library       OR   Promote prior published library
```

**Current platform state (pre-orchestration):**

| Capability | GTM | Adobe Launch |
|------------|-----|--------------|
| Manual rollback API + UI | ✅ | ✅ |
| Manifest-based entity rollback | ✅ | ✅ |
| Pre-deploy stability snapshot | ❌ | ❌ |
| Automated rollback after failed heal | ❌ | ❌ |
| Container/library version revert | ❌ | ❌ |
| Dedicated `rollback_runs` tables | ❌ | ❌ |

**Recommendation:** Implement shared foundation (snapshots + orchestrator + optional auto-rollback), then choose **Option A** (manifest rollback) or **Option B** (version/library revert) based on blast-radius and restore requirements. Enterprise approval and alerting can follow either option.

---

## Table of Contents

1. [Current Architecture](#1-current-architecture)
2. [Rollback Model](#2-rollback-model)
3. [Platform Comparison](#3-platform-comparison)
4. [Proposed Architecture](#4-proposed-architecture)
5. [Schema Design](#5-schema-design)
6. [API Design](#6-api-design)
7. [Automation & Triggers](#7-automation--triggers)
8. [Migration Plan](#8-migration-plan)
9. [Risks](#9-risks)
10. [Final Recommendation](#10-final-recommendation)

---

## 1. Current Architecture

### 1.1 Repository map

```
Acclerator-XDR-Web-App/
├── backend/
│   ├── routers/autotag_routes.py       # GTM + Adobe deploy, heal, rollback APIs
│   ├── autotag_main.py                 # Adobe Reactor: publish_launch_library, publish_launch_rollback
│   ├── services/
│   │   ├── gtm_rollback_service.py     # execute_gtm_rollback()
│   │   ├── adobe_rollback_service.py   # execute_adobe_rollback()
│   │   ├── gtm_deploy_manifest.py      # new_deploy_manifest(), filter_manifest_for_rollback()
│   │   ├── adobe_deploy_manifest.py
│   │   ├── gtm_workspace_utils.py      # publish_workspace_version()
│   │   ├── adobe_heal_history.py
│   │   └── adobe_launch_integrity.py   # normalize_launch_publish_environment()
│   └── models.py                       # AutotagConfigureDB, ActivityLogDB
├── frontend/
│   ├── components/audit-results-real.tsx
│   ├── lib/audit-auto-heal-service.ts
│   └── components/gtm-rollback-progress-dialog.tsx
└── docs/Deployment-and-Publish-Flow.md # Module 4 — Rollback
```

### 1.2 High-level flow (today)

```mermaid
flowchart TB
  subgraph UI [Frontend]
    Audit[audit-results-real.tsx]
    HealSvc[audit-auto-heal-service.ts]
    RollbackDlg[gtm-rollback-progress-dialog.tsx]
  end

  subgraph API [FastAPI /api/autotag]
    TriggerGTM[POST /gtm/trigger-implementation]
    TriggerAdobe[POST /adobe/trigger-implementation]
    RollbackGTM[POST /gtm/rollback]
    RollbackAdobe[POST /adobe/rollback]
    Status[GET /implementation-status/:id]
  end

  subgraph Engines [Background workers]
    GTMDeploy[_execute_gtm_implementation_with_db_update]
    AdobeDeploy[execute_implementation]
    GTMRb[execute_gtm_rollback]
    AdobeRb[execute_adobe_rollback]
  end

  subgraph External [Tag platforms]
    GTMAPI[tagmanager.googleapis.com/v2]
    Reactor[reactor.adobe.io]
  end

  subgraph State [(autotag_configure)]
    Manifest[deploy_manifest in heal history JSON]
    ImplResults[implementation_results / logs]
  end

  Audit --> HealSvc
  HealSvc --> TriggerGTM & TriggerAdobe
  HealSvc --> RollbackGTM & RollbackAdobe
  TriggerGTM --> GTMDeploy --> GTMAPI
  TriggerAdobe --> AdobeDeploy --> Reactor
  RollbackGTM --> GTMRb --> GTMAPI
  RollbackAdobe --> AdobeRb --> Reactor
  GTMDeploy & AdobeDeploy --> Manifest
  Status --> ImplResults
```

### 1.3 Service responsibilities

| Concern | Primary modules |
|---------|-----------------|
| Tag deployment | `autotag_routes.py`, `autotag_main.py` |
| Configuration | `AutotagConfigureDB.auto_tag_schema_details` JSON |
| Release management | GTM: `create_version` + `publish`; Adobe: `publish_launch_library()` |
| Rollback execution | `gtm_rollback_service.py`, `adobe_rollback_service.py` |
| Post-heal validation | `validate-gtm`, `adobe/heal/runtime-proof`, `auto_verify` |
| Audit logging | `activity_log_service.py` → `activity_logs`; heal history in schema JSON |

Planned `AutoHealRunDB` / `AutoHealOperationDB` (`Autoheal/Auto-Heal-Implementation-Plan.md`) **do not exist in code**.

---

## 2. Rollback Model

### 2.1 Manifest-driven surgical rollback (production today)

Both platforms remove only entities in `deploy_manifest.created`, then republish.

| Platform | Steps | Stable-state identifier today |
|----------|-------|------------------------------|
| **GTM** | Load manifest → DELETE tags/triggers/variables → `create_version` → `publish` | New `published_version_id` after deletion — **not** prior container version |
| **Adobe** | Validate preconditions → `publish_launch_rollback()` → DELETE manifest rules/DEs | New `library_build` on same `publish_environment` |

**Gap:** Neither flow captures `pre_heal_container_version_id` (GTM) or `pre_heal_library_id` (Adobe) at deploy start.

### 2.2 GTM deploy and rollback detail

**Deploy** (`_execute_gtm_implementation_with_db_update`):

1. Resolve/create editable workspace
2. Upsert `AA|DLV|`, `AA|TRG|`, `AA|TAG|` entities
3. `POST {workspace}:create_version` → `containerVersionId`
4. `POST {version}:publish` via `_gtm_request_publish_container_version()`
5. Store `published_version_id`, `post_publish_workspace_id` in manifest

**Rollback** (`execute_gtm_rollback`):

1. Load manifest from `gtm_heal_history`
2. `filter_manifest_for_rollback()` — scope by `event_names`, optional `include_base`
3. DELETE manifest `created` entities
4. `publish_workspace_version()` with label `Auto Analytics GTM Rollback {timestamp}`
5. Mark `rolled_back: true`

**Not implemented:** GTM version listing or republish of prior `containerVersionId`.

### 2.3 Adobe deploy and rollback detail

**Heal deploy** (`execute_implementation` with `heal_context`):

1. IMS authenticate
2. Create/update rules and data elements
3. `library_build`: dirty resources → create library → build → assign environment → transition
4. Default publish target: **staging** (`DEFAULT_LAUNCH_PUBLISH_ENVIRONMENT`)

**Rollback** (`execute_adobe_rollback`):

1. Validate `deploy_status`, `rolled_back`, eligibility
2. `publish_launch_rollback()` — disable resources, build rollback library, publish to same `publish_environment`
3. `delete_launch_resource()` for manifest rules and data elements
4. `mark_adobe_manifest_rolled_back()`

**Constraint:** Adobe blocks hard deletes until upstream revisions are superseded in a published library — rollback publishes **before** delete.

### 2.4 Known limitations (both platforms)

| Limitation | Impact |
|------------|--------|
| `deploy_manifest.updated` not reverted | Heal updates to pre-existing entities persist after rollback |
| No pre-deploy snapshot | Cannot answer "what was live before heal?" programmatically |
| DB out of sync risk | `GtmRollbackDbSaveError` — platform may rollback while app state stale |
| Concurrent heal + rollback | Needs optimistic lock on `implementation_id` |
| Adobe multi-worker token cache | `AdobeAuthService.token_storage` in-memory only |

---

## 3. Platform Comparison

### 3.1 Rollback strategy options (developer choice)

| Approach | GTM | Adobe | Fit |
|----------|-----|-------|-----|
| **Option A — Manifest delete** | DELETE `AA|` entities + publish | Disable + rollback library + delete | ✅ Production today; low blast radius |
| **Option B — Republish prior version/library** | Full container revert to `pre_heal_version_id` | Promote prior published library | ❌ Not implemented; high blast radius |
| **Not recommended — Hybrid chain** | Manifest first, then version if insufficient | Same | ❌ Sequential double-check — use one option, not both in series |

### 3.2 API integration readiness

**GTM Tag Manager API v2** — base: `https://tagmanager.googleapis.com/tagmanager/v2/`

| Operation | Endpoint | In codebase? | Effort |
|-----------|----------|--------------|--------|
| Workspace entity CRUD | workspace paths | ✅ | — |
| Create + publish version | `:create_version`, `:publish` | ✅ | — |
| List version headers | `.../version_headers` | ❌ | Low |
| Get version | `.../versions/{vid}` | ❌ | Low |
| Publish previous version | `.../versions/{vid}:publish` | Partial | Medium |

OAuth scopes already sufficient: `tagmanager.edit.containerversions`, `tagmanager.edit.containers`, `tagmanager.publish`.

**Adobe Reactor API** — base: `https://reactor.adobe.io/`

| Operation | In codebase? | Effort |
|-----------|--------------|--------|
| Create + build + publish library | ✅ `publish_launch_library` | — |
| Disable + rollback library | ✅ `publish_launch_rollback` | — |
| List libraries with publish metadata | Partial | Medium |
| Promote prior published library | ❌ | Medium–High |

### 3.3 "Last known stable" definition

| Platform | Recommended marker | Captured today? |
|----------|------------------|-----------------|
| **GTM** | Live `containerVersionId` before workspace mutations | ❌ → add `pre_heal_version_id` |
| **GTM (heal history inference)** | Last successful heal in `gtm_heal_history` | Partial |
| **Adobe** | Active `library_id` + `build_id` for target stage before heal | Partial — post-deploy only today |
| **Adobe (Option B)** | Prior published library from Reactor list | ❌ Requires `AdobeLibraryHistoryService` |

---

## 4. Proposed Architecture

### 4.1 Architecture tiers evaluated

> **Note:** These are **orchestration architecture** tiers (how much infrastructure to build). Rollback **strategy** options (manifest vs version revert) are in [§3.1](#31-rollback-strategy-options-developer-choice) and [§8.3–8.4](#83-option-a--manifest-rollback-weeks-56-if-chosen).

#### Tier 1 — Minimal (wire validation to existing rollback)

```mermaid
sequenceDiagram
  participant Heal as Auto-Heal Deploy
  participant Val as validate-gtm / runtime-proof
  participant Orch as heal_completion_hook
  participant Rb as execute_*_rollback

  Heal->>Heal: deploy + publish
  Heal->>Val: auto_verify (if enabled)
  Val-->>Orch: FAIL
  Orch->>Rb: execute_gtm_rollback / execute_adobe_rollback
  Rb-->>Orch: completed
```

| Pros | Cons |
|------|------|
| ~150–300 lines; reuses existing services | No structured run history; flaky validation risk |
| 1–2 week timeline | No pre-heal snapshot for forensics |

**Verdict:** Acceptable spike only — not production-grade automation.

#### Tier 2 — Recommended (orchestrator + snapshots + persistence)

```mermaid
flowchart TB
  subgraph Trigger [Rollback triggers]
    Manual[Manual UI / API]
    ValFail[Post-heal validation failure]
    DeployFail[Deploy step failure after partial publish]
  end

  subgraph Orch [backend/services/rollback/]
    RO[RollbackOrchestrator]
    Det[ProblemDetector]
    Snap[StabilitySnapshotService]
  end

  subgraph Exec [Existing executors]
    GTM[execute_gtm_rollback]
    Adobe[execute_adobe_rollback]
  end

  subgraph Store [Persistence]
    Runs[(rollback_runs)]
    Ops[(rollback_operations)]
    Activity[(activity_logs)]
    HealHist[heal history JSON]
  end

  Manual --> RO
  ValFail --> Det --> RO
  DeployFail --> Det --> RO
  RO --> Snap
  RO --> GTM & Adobe
  RO --> Runs & Ops
  RO --> Activity
  GTM & Adobe --> HealHist
```

| Aspect | Details |
|--------|---------|
| New modules | `orchestrator.py`, `problem_detector.py`, `stability_snapshot.py`, `policy.py` |
| DB | `rollback_runs`, `rollback_operations` |
| Security | Role gate for auto-rollback; idempotency on `implementation_id` |
| Timeline | 4–6 weeks (shared foundation) |

**Verdict: Adopt** as the base for either rollback strategy option.

#### Tier 3 — Enterprise

Triggers: scheduled audit regression, approval queue, webhooks, notifications.

**Verdict:** Future enhancement — after orchestrator is proven with chosen rollback strategy.

### 4.2 New classes and functions

| Symbol | Location | Responsibility |
|--------|----------|----------------|
| `RollbackOrchestrator` | `backend/services/rollback/orchestrator.py` | Unified manual + automated entry |
| `ProblemDetector` | `backend/services/rollback/problem_detector.py` | Classify heal/validation/deploy failures |
| `StabilitySnapshotService` | `backend/services/rollback/stability_snapshot.py` | Capture GTM version + Adobe library refs |
| `GtmVersionService` | `backend/services/gtm_version_service.py` | List/get/republish container versions (**Option B**) |
| `AdobeLibraryHistoryService` | `backend/services/adobe_library_history.py` | Library publish metadata (**Option B**) |
| `evaluate_post_heal_rollback()` | `backend/services/rollback/policy.py` | auto vs recommend vs block |

### 4.3 Files to modify

| File | Change |
|------|--------|
| `backend/routers/autotag_routes.py` | Pre-heal snapshot; heal completion hook; `auto_rollback` on heal models; rollback routes |
| `backend/services/gtm_deploy_manifest.py` | `pre_heal_version_id`, `pre_heal_snapshot_at` |
| `backend/services/adobe_heal_history.py` | `pre_heal_library_ref`, `rollback_trigger`, `rollback_run_id` |
| `backend/services/gtm_rollback_service.py` | Option A path (existing); Option B version-revert path if chosen |
| `backend/services/adobe_rollback_service.py` | Idempotency guard |
| `backend/autotag_main.py` | Pre-heal library ref at deploy start |
| `backend/models.py` | `RollbackRunDB`, `RollbackOperationDB` |
| `frontend/lib/audit-auto-heal-service.ts` | `autoRollback` option; poll rollback run |
| `frontend/components/audit-results-real.tsx` | Auto-rollback checkbox; status badge |
| `frontend/components/gtm-rollback-progress-dialog.tsx` | Poll real status (not simulated) |

---

## 5. Schema Design

### 5.1 Manifest extensions (JSON — no migration required for MVP fields)

**GTM** (`gtm_deploy_manifest.py`):

| Field | Type | Purpose |
|-------|------|---------|
| `pre_heal_version_id` | string | Live GTM `containerVersionId` before mutations |
| `pre_heal_snapshot_at` | ISO datetime | When snapshot was taken |
| `published_version_id` | string | Post-deploy version (existing) |
| `post_publish_workspace_id` | string | Post-publish workspace (existing) |

**Adobe** (`adobe_heal_history` entry):

| Field | Type | Purpose |
|-------|------|---------|
| `pre_heal_library_ref` | object | `{library_id, build_id, environment_stage}` |
| `rollback_trigger` | enum | `manual`, `validation_failure`, `deploy_partial_failure` |
| `rollback_run_id` | int | FK to `rollback_runs` |

### 5.2 New tables (recommended approach)

#### `rollback_runs`

| Column | Type | Purpose |
|--------|------|---------|
| `id` | INT PK | Surrogate key |
| `implementation_id` | VARCHAR | Links to heal deploy run |
| `config_id` | INT FK | `autotag_configure` |
| `project_id` | INT FK | Project scope |
| `platform` | ENUM | `gtm`, `adobe_launch` |
| `trigger` | ENUM | `manual`, `validation_failure`, `deploy_partial_failure`, `scheduled_regression` |
| `status` | ENUM | `pending`, `running`, `completed`, `failed`, `skipped` |
| `pre_stable_ref` | JSON | GTM version ID or Adobe library ref |
| `strategy` | ENUM | `manifest`, `version_revert`, `library_revert` |
| `publish_environment` | VARCHAR NULL | Adobe: `development`, `staging`, `production` |
| `actor_user_id` | INT NULL | Initiating user |
| `error_message` | TEXT NULL | Failure detail |
| `created_at`, `completed_at` | TIMESTAMP | Run lifecycle |

#### `rollback_operations`

| Column | Type | Purpose |
|--------|------|---------|
| `id` | INT PK | Surrogate key |
| `run_id` | INT FK | Parent run |
| `step` | VARCHAR | e.g. `load_manifest`, `delete_entities`, `publish`, `post_validate` |
| `status` | ENUM | `pending`, `running`, `completed`, `failed` |
| `result` | JSON | Step output (entity counts, version IDs) |
| `started_at`, `completed_at` | TIMESTAMP | Step timing |

### 5.3 Activity log extensions

Existing actions: `GTM_ROLLBACK`, `ADOBE_ROLLBACK`.

Add: `ROLLBACK_AUTO_TRIGGERED`, `ROLLBACK_COMPLETED`, `ROLLBACK_FAILED`, `ROLLBACK_RECOMMENDED`.

---

## 6. API Design

### 6.1 Existing endpoints (unchanged)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/autotag/gtm/rollback` | Manual GTM rollback |
| POST | `/api/autotag/adobe/rollback` | Manual Adobe rollback |

Request shape: `implementation_id`, `config_id`, `project_id`, optional `event_names`, `include_base`.

### 6.2 New endpoints (recommended)

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/api/autotag/rollback/preview` | Dry-run: manifest scope, entities to delete, publish target |
| POST | `/api/autotag/rollback/auto` | Automated rollback (validation failure hook) |
| GET | `/api/autotag/rollback/runs/{run_id}` | Run status + operations |
| GET | `/api/autotag/rollback/runs?project_id=` | Rollback history |
| POST | `/api/autotag/rollback/approve/{request_id}` | Enterprise: approve pending production rollback |

### 6.3 Heal request extension

```json
{
  "heal_context": {
    "scenario_ids": ["form_tracking_1_formStart"],
    "publish_environment": "staging",
    "auto_verify": true,
    "auto_rollback": true
  }
}
```

---

## 7. Automation & Triggers

### 7.1 Problem detection signals

| Signal | Source | Suitable for auto-rollback? |
|--------|--------|----------------------------|
| Deploy `status: failed` | `implementation_results` | Partial — only if publish already occurred |
| GTM validation issues | `POST /api/validation/validate-gtm` | ✅ Primary (GTM) |
| Runtime beacon proof failure | `adobe_heal_runtime_proof.py` | ✅ Primary (Adobe) |
| Health score regression | `POST /adobe/heal-impact` | ✅ Secondary confirm |
| Audit scenario still FAIL | Re-audit (`auto_verify`) | ✅ Best end-to-end signal |

### 7.2 Proposed validation gate

```
post_heal_validate
  → if FAIL and auto_rollback_enabled
    → RollbackOrchestrator (strategy = team's chosen option: manifest OR version_revert)
      → post_rollback_validate
        → if PASS: mark resolved
        → else: needs_review + log ROLLBACK_FAILED
```

### 7.3 Hook points

| Event | Hook location |
|-------|---------------|
| Pre-heal snapshot | `_execute_gtm_implementation_with_db_update()` before mutations; `execute_implementation()` Adobe heal branch before rule creation |
| Post-heal auto-rollback | `execute_autotag_implementation_with_db_update()` completion handler |
| Deploy partial failure | Exception handler in `autotag_routes.py` (~line 2505) |

### 7.4 Sequence — automated rollback

```mermaid
sequenceDiagram
  participant Heal as Heal deploy complete
  participant Val as GtmValidationService / runtime-proof
  participant Det as ProblemDetector
  participant Orch as RollbackOrchestrator
  participant Rb as execute_*_rollback
  participant Audit as activity_logs + rollback_runs

  Heal->>Val: auto_verify target URL
  Val-->>Det: validation_failed {issues, implementation_id}
  Det->>Orch: evaluate(auto_rollback_policy)
  alt auto_rollback enabled
    Orch->>Audit: insert rollback_run (trigger=validation_failure)
    Orch->>Rb: execute rollback
    Rb-->>Orch: completed
    Orch->>Val: post_rollback_validate
    Orch->>Audit: update run status
  else manual only
    Orch->>Audit: log rollback_recommended
  end
```

---

## 8. Migration Plan

### 8.1 Guiding principles

1. **Orchestrate before reinventing** — wrap existing `execute_gtm_rollback` / `execute_adobe_rollback`.
2. **Pick one rollback strategy** — Option A (manifest) or Option B (version/library revert); do not chain them as a sequential fallback.
3. **Opt-in auto-rollback** — `auto_rollback: true` per heal; circuit breaker on flaky validation.
4. **Idempotent runs** — max one auto-rollback per `implementation_id`; reject if `rolled_back`.
5. **Same publish environment** — Adobe rollback must target heal's `publish_environment`.

### 8.2 Shared foundation (Weeks 1–4) — required for either option

| Week | Deliverable |
|------|-------------|
| 1 | Pre-heal snapshots in GTM deploy + Adobe heal paths; unit tests with mocked HTTP |
| 2 | `RollbackOrchestrator` + `rollback_runs` migration; activity log extensions |
| 3 | `ProblemDetector` + auto-rollback hook; `auto_rollback` on heal API + UI checkbox |
| 4 | `GET /rollback/runs` API; fix `gtm-rollback-progress-dialog.tsx` polling; `test_gtm_rollback_service.py` |

### 8.3 Option A — Manifest rollback (Weeks 5–6, if chosen)

| Deliverable | Component |
|-------------|-----------|
| Orchestrator wiring | Route auto/manual triggers to existing `execute_gtm_rollback` / `execute_adobe_rollback` |
| Policy | `strategy=manifest` as default orchestrator path |
| Post-rollback validate | Re-audit / runtime proof after manifest rollback completes |
| Tests | `test_rollback_orchestrator.py` — trigger matrix, idempotency |

**Effort:** ~2 engineer-weeks on top of foundation (mostly wiring; executors exist).

### 8.4 Option B — Version/library revert (Weeks 5–8, if chosen)

| Deliverable | Component |
|-------------|-----------|
| `GtmVersionService` | `list_versions`, `get_version`, `republish_version` |
| `AdobeLibraryHistoryService` | List libraries with publish metadata |
| `POST /rollback/preview` | Dry-run: pre-heal version/library to republish, blast-radius warning |
| Orchestrator wiring | `strategy=version_revert` or `library_revert` path in `RollbackOrchestrator` |
| Operator consent | Preview + explicit confirm before version/library republish |
| Integration script | `test_gtm_version_rollback_curl.py` |

**Effort:** ~4–6 engineer-weeks on top of foundation.

### 8.5 Future — Enterprise controls (either option)

| Deliverable | Description |
|-------------|-------------|
| Approval workflow | `rollback_requests` table; manager approves production rollbacks |
| Scheduled regression | Audit scheduler compares post-heal scores → `ProblemDetector` |
| Notifications | Webhook/email on rollback proposed/completed/failed |
| Admin UI | Rollback run history across projects |

### 8.6 Tests to add

| File | Coverage |
|------|----------|
| `backend/tests/test_gtm_rollback_service.py` | **Missing today** — mirror Adobe tests |
| `backend/tests/test_rollback_orchestrator.py` | Trigger matrix, idempotency |
| `backend/tests/test_gtm_version_service.py` | Version list/publish mocks (**Option B only**) |

---

## 9. Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| Auto-rollback on flaky validation | High | Opt-in per project; N consecutive failures; cooldown |
| GTM version revert affects customer tags | High | Option B only; requires preview + explicit operator consent before republish |
| Adobe library build fails mid-rollback | Medium | Retry with `wait_for_launch_build`; surface `library_publish_error` |
| DB out of sync after platform rollback | Medium | Reconciliation job for `GtmRollbackDbSaveError` |
| Concurrent heal + rollback | High | Lock on `implementation_id`; reject if `deploy_status=running` |
| Credentials expired during auto-rollback | Medium | Pre-flight token refresh; notify on failure |
| Adobe multi-worker token cache | Medium | Redis or DB-backed token store |
| `updated` entities not restored | Medium | Document limitation; Option A does not revert `deploy_manifest.updated`; choose Option B if full restore needed |
| Production rollback blast radius | High | Enterprise approval workflow for `production` environment (either option) |

---

## 10. Final Recommendation

### 10.1 Summary of decisions

| Question | Decision |
|----------|----------|
| Rollback strategy | **Developer choice:** Option A (manifest) **or** Option B (version/library revert) — not sequential |
| Option A — manifest | DELETE only `AA|`-scoped entities in `deploy_manifest.created` |
| Option B — version revert | Republish pre-heal GTM version or Adobe library; higher blast radius |
| Pre-heal snapshot | **Required** for both options — GTM `containerVersionId`, Adobe library/build ref |
| Auto-rollback trigger | **Opt-in** on `auto_verify` / runtime proof failure |
| Persistence | **`rollback_runs` + `rollback_operations`** tables |
| Adobe environment lock-in | **Same `publish_environment`** as heal |
| Why present as options? | Manifest rollback is production-proven and low risk; version revert restores full state but affects customer edits |

### 10.2 Effort summary

| Approach | Effort | Calendar (1–2 devs) |
|----------|--------|---------------------|
| Minimal (validation hook only) | Low–Medium | 1–2 weeks |
| Foundation + Option A | Medium | 4–6 weeks |
| Foundation + Option B | Medium–High | 6–10 weeks |
| Either option + Enterprise controls | High | +2–4 weeks |

### 10.3 MVP scope (smallest safe rollout — Foundation + Option A)

1. Pre-heal stability snapshots on every heal deploy
2. `RollbackOrchestrator` wrapping existing executors with `strategy=manifest`
3. Optional `auto_rollback` on heal request + UI checkbox
4. `rollback_runs` table + extended activity log
5. GTM rollback unit tests + real progress polling in UI

**Estimated effort:** ~4 engineer-weeks for foundation; ~2 additional weeks for Option A wiring.

### 10.4 Choosing between options

| Criterion | Option A — Manifest | Option B — Version revert |
|-----------|---------------------|---------------------------|
| Blast radius | Low — only `AA|` heal assets | High — all changes since snapshot |
| `updated` entity restore | No — pre-existing entity edits persist | Yes — full container/library state |
| Implementation status | Production-ready executors exist | New `GtmVersionService` + library history needed |
| Customer tag safety | Preserves deliberate `AA|` isolation | May undo customer GTM/Launch UI edits |
| Recommended when | Default for most heal scenarios | Heal updated pre-existing entities or full restore required |

The team should **pick one strategy** at implementation time. Do not implement manifest rollback as a first pass with automatic fallback to version revert — that adds complexity without a clear operator decision point.

---

## Appendix A — Code locations (quick reference)

```
Manual rollback API
  backend/routers/autotag_routes.py          POST /adobe/rollback, /gtm/rollback

GTM rollback engine
  backend/services/gtm_rollback_service.py   execute_gtm_rollback()

Adobe rollback engine
  backend/services/adobe_rollback_service.py execute_adobe_rollback()
  backend/autotag_main.py                    publish_launch_rollback()

Deploy manifests
  backend/services/gtm_deploy_manifest.py
  backend/services/adobe_deploy_manifest.py

Frontend rollback
  frontend/lib/audit-auto-heal-service.ts
  frontend/components/audit-results-real.tsx
  frontend/components/gtm-rollback-progress-dialog.tsx

Post-heal validation
  backend/validation_endpoints.py            POST /api/validation/validate-gtm
  backend/routers/autotag_routes.py          POST /adobe/heal/runtime-proof
```

## Appendix B — GTM version snapshot flow (Option B)

```mermaid
sequenceDiagram
  participant Deploy as GTM deploy engine
  participant Ver as gtm_version_service
  participant GTM as GTM API
  participant DB as deploy_manifest

  Deploy->>Ver: capture_pre_heal_snapshot()
  Ver->>GTM: GET version_headers (live)
  Ver->>DB: pre_heal_version_id
  Deploy->>GTM: mutate workspace + publish
  Note over Deploy: On rollback (Option B)
  Deploy->>Ver: republish_version(pre_heal_version_id)
  Ver->>GTM: POST versions/{vid}:publish
```
