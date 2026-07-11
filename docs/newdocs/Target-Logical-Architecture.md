# Target Logical Architecture — TrueMeasure (Accelerator XDR)

> **Purpose:** How this product **should** be architected — using Adobe Launch, GTM, and AEP Web SDK capabilities correctly across every stage.  
> **Type:** Target state (TO-BE), informed by AS-IS codebase review.  
> **Audience:** Architects, tech leads, and engineers executing the backend migration.

---

## Table of Contents

1. [AS-IS vs TO-BE Comparison](#1-as-is-vs-to-be-comparison)
2. [Backend Package Layout](#2-backend-package-layout)
3. [Core Folder Structure (Detail)](#3-core-folder-structure-detail)
4. [Component Diagram](#4-component-diagram)
5. [Naming: Dropping *Service](#5-naming-dropping-service)
6. [Goals, Proof, and Validate — Existing vs Target](#6-goals-proof-and-validate--existing-vs-target)
7. [Three-Step Migration Plan](#7-three-step-migration-plan)
8. [Design Principles](#8-design-principles)
9. [System Context](#9-system-context)
10. [Layered Architecture](#10-layered-architecture)
11. [Platform Plugin Model](#11-platform-plugin-model)
12. [Canonical Product Lifecycle](#12-canonical-product-lifecycle)
13. [Flows, Platform Mapping, Data & State](#13-flows-platform-mapping-data--state)
14. [Cross-Cutting Concerns & Unification](#14-cross-cutting-concerns--unification)
15. [Design Concept → Target File Map](#15-design-concept--target-file-map)
16. [AS-IS → TO-BE File Migration Map](#16-as-is--to-be-file-migration-map)
17. [Code Style Guidelines](#17-code-style-guidelines)

---

## 1. AS-IS vs TO-BE Comparison

| Area | AS-IS (today) | TO-BE (target) |
|------|---------------|----------------|
| Platform model | 3 parallel stacks, if/else | `PlatformRegistry` + plugins under `core/platform/` |
| Audit engine | 6.7k Launch+GTM god-class + separate AEP | Shared pipeline + 3 focused adapters |
| Heal entry | 3 different route handlers | Single `HealOrchestrator` |
| Orchestrators | `InteractionHealOrchestrator`, `AepHealOrchestrator` built but not wired | Wired to production |
| GTM deploy | ~1,400 lines in routes | `core/platform/gtm/heal_executor.py` |
| Manifest | 3 different storage patterns | Unified manifest JSON (no new DB table in migration) |
| Rollback | `created` only (Launch/GTM) | `created` + `updated` + `pre_snapshot` |
| Proof | Launch partial, GTM none, AEP manual | All platforms via `IProofDriver` |
| Jobs | In-process threads | `core/jobs/` **in-memory queue** (`InMemoryJobQueue`) |
| WebSocket | Single-node | In-memory event bus in `core/realtime/` (no Redis) |
| Frontend configure | One 2,800-line form | Platform configure plugins |
| Platform IDs | 5+ vocabularies | One enum + alias map |
| Backend layout | Root clutter + `services/` mirror + `routers/` duplicate | §2 layout only |
| Class naming | `*Service` everywhere | `*Orchestrator`, `*Handler`, `*Client`; interfaces for heal/rollback/proof |
| `services/` folder | Mirror of `core/` via `module_mirror.py` | Deleted; all logic in `core/` |

---

## 2. Backend Package Layout

Target for `Acclerator-XDR-Web-App/backend/`. **Only** these subfolders (+ `middleware/`). **No business files at root** except bootstrap.

```
backend/
├── main.py
├── app.py
├── __init__.py
│
├── middleware/
│   ├── jwt_auth.py
│   ├── auth.py
│   ├── websocket_auth.py
│   ├── request_logging.py
│   ├── exceptions.py
│   ├── exception_handlers.py
│   └── decorators.py
│
├── controllers/                         # thin HTTP → core only
│   ├── base_controller.py
│   ├── autotag_controller.py
│   ├── quick_scan_controller.py
│   ├── adobe_aep_controller.py
│   ├── audit_interaction_filter_controller.py
│   ├── deploy_request_controller.py
│   ├── diagnosis_controller.py
│   ├── heal_interaction_controller.py
│   ├── mapping_controller.py
│   ├── tracking_blueprint_controller.py
│   ├── websocket_controller.py
│   └── validation_controller.py
│
├── core/                                # §3 — all domain logic
│   └── …
│
├── db/
│   ├── engine.py
│   ├── migration/
│   └── query/
│
├── models/                              # Pydantic + SQLModel per domain
│
├── monitoring/                          # logging setup only
│
└── util/                                # pure helpers
```

**Retire:** `services/`, `routers/`, `repositories/`, duplicate `migrations/`, root business `.py` files.

**Dev-only siblings:** `tests/`, `scripts/`, `tools/` — no production logic.

**Retire (no target home):**

| AS-IS folder / file | Action |
|---------------------|--------|
| `backend/services/` | Delete after `core/` absorbs logic; was `module_mirror` duplicate |
| `backend/routers/` | Merge into `controllers/` |
| `backend/repositories/` | Fold into `db/query/` |
| `backend/migrations/` | Already duplicated in `db/migration/` — keep one |
| Root: `jwt_auth.py`, `auth.py`, `database.py`, `autotag_main.py`, `validation_endpoints.py`, … | Move to target folder; leave one-line re-export shim until imports updated |

**Controller rule:** validate request (Pydantic, if already present) → single `core` call → return response. No vendor HTTP, no orchestration loops.

---

## 3. Core Folder Structure (Detail)

This is the primary migration target. Every algorithm for audit, heal, scan, rollback, and platform APIs lives here.

```
core/
├── constants/
│   ├── __init__.py
│   ├── audit_filter.py
│   ├── autotag.py
│   ├── adobe_aep.py
│   ├── deploy.py
│   ├── discovery.py
│   ├── heal.py
│   ├── messages.py
│   ├── quick_scan.py
│   └── tracking.py
│
├── platform/
│   ├── registry.py                      # PlatformRegistry
│   ├── ids.py                           # normalize adobe_launch → launch
│   ├── capabilities.py
│   ├── interfaces.py                    # Step 2: IHealExecutor, IRollback, IProofDriver, …
│   │
│   ├── launch/
│   │   ├── audit_adapter.py             # ← advanced_analytics_audit_engine (Launch)
│   │   ├── scan_detector.py
│   │   ├── deploy_client.py
│   │   ├── heal_executor.py             # ← launch_auto_heal/deploy/*
│   │   ├── publish.py                   # ← library_publish.py
│   │   ├── proof_driver.py              # ← proof_drivers/, runtime_proof.py
│   │   ├── rollback.py                  # ← adobe_rollback_service.py
│   │   ├── reactor_client.py            # ← adobe_reactor_http.py
│   │   ├── rule_components.py
│   │   ├── preflight.py                 # ← adobe_preflight.py
│   │   ├── copublish_session.py
│   │   ├── deploy_lock.py
│   │   └── manifest.py                  # ← adobe_deploy_manifest.py
│   │
│   ├── gtm/
│   │   ├── audit_adapter.py             # ← advanced_analytics_audit_engine (GTM)
│   │   ├── scan_detector.py
│   │   ├── deploy_client.py
│   │   ├── heal_executor.py             # ← autotag_main GTM deploy blocks
│   │   ├── publish.py
│   │   ├── proof_driver.py              # ← gtm_validation_service.py (partial)
│   │   ├── rollback.py                  # ← gtm_rollback_service.py
│   │   ├── api_client.py                # ← gtm_workspace_utils.py
│   │   ├── data_layer.py                # ← gtm_data_layer_service.py
│   │   ├── deploy_catalog.py
│   │   └── manifest.py
│   │
│   └── aep_websdk/
│       ├── audit_adapter.py             # ← aep_websdk_audit_engine.py
│       ├── scan_detector.py
│       ├── deploy_client.py
│       ├── heal_executor.py             # ← aep_heal_setup.py, websdk_rules.py
│       ├── publish.py                   # ← websdk_publish.py
│       ├── proof_driver.py              # ← aep_heal_proof_driver.py
│       ├── rollback.py
│       ├── aep_client.py                # ← aep_client.py, aep_cloud_setup.py
│       ├── tags_client.py               # ← tags_client.py
│       ├── datastream.py                # ← aep_datastream.py
│       └── manifest.py
│
├── quick_scan/
│   ├── __init__.py
│   ├── orchestrator.py                  # ← quick_analytics_scan_service.py
│   ├── runner.py
│   ├── scanner.py                       # QuickAnalyticsScanService → QuickScanOrchestrator
│   ├── detection.py
│   ├── browser.py
│   ├── browser_pool.py
│   ├── cache.py
│   ├── concurrency.py
│   ├── config.py
│   ├── cookies.py
│   ├── stats.py
│   ├── status_manager.py
│   └── url_utils.py
│
├── contract/                            # Goals scope + XDR / tracking contracts
│   ├── goals.py                         # interaction + platform selection (Goals stage)
│   ├── xdr.py                           # KPIs, metrics, events, project_complete_details
│   ├── generator.py                     # ← tracking_contract_generator.py
│   ├── comparator.py                      # ← tracking_contract_comparator.py
│   ├── blueprint/
│   │   ├── registry.py                  # ← tracking_blueprint_service.py
│   │   ├── catalog.py
│   │   ├── defaults.py
│   │   └── models.py                    # ← tracking_blueprint_models.py
│   └── goal_generator.py                # ← goal_generator.py, goal_generator_from_observed.py
│
├── audit/
│   ├── orchestrator.py                  # ← comprehensive_audit_service.py
│   ├── comprehensive.py                 # audit run body (if split from orchestrator)
│   ├── presence.py                      # ← analytics_presence_service.py
│   ├── scheduler.py                     # ← audit_scheduler_service.py
│   ├── crawler.py                         # ← url_crawler.py, url_crawler_cache.py
│   ├── scoring.py                         # ← audit_weighted_scoring.py
│   ├── category_validator.py              # ← comprehensive_category_validator.py
│   ├── beacon_store.py                    # ← audit_beacon_store.py
│   ├── data_layer_hook.py
│   ├── sendbeacon_hook.py
│   ├── excel_export.py
│   ├── engines/
│   │   ├── launch.py                      # ← advanced_analytics_audit_engine (Launch)
│   │   ├── gtm.py                         # ← advanced_analytics_audit_engine (GTM)
│   │   └── aep.py                         # ← aep_websdk_audit_engine.py
│   └── pipeline/                          # ← audit_pipeline/
│       ├── helpers.py
│       ├── presets.py
│       └── …
│
├── interaction/
│   ├── cta_engine.py                      # ← cta_tracking_engine.py
│   ├── form_engine.py                     # ← form_tracking_engine.py
│   ├── scroll_engine.py                   # ← scroll_depth_analyzer.py
│   ├── page404_engine.py
│   ├── element_selector.py
│   ├── discovery/                         # ← interaction_discovery/
│   ├── probes/                            # ← interaction_probes/
│   └── scroll_probes/                     # ← scroll_probes/
│
├── heal/
│   ├── orchestrator.py                    # SINGLE heal entry (Step 2 wires interfaces)
│   ├── gap_resolver.py                    # ← heal_gap_resolver.py
│   ├── interaction_config.py              # ← heal_interaction_config_service.py
│   ├── mappings.py                        # ← heal_interaction_mappings.py
│   ├── manifest.py                        # unified heal manifest builder
│   ├── score_delta.py                     # ← heal_score_delta.py
│   ├── launch/                            # ← launch_auto_heal/ (full tree)
│   │   ├── orchestrator/
│   │   │   └── interaction_heal_orchestrator.py
│   │   ├── core/
│   │   │   ├── gap_resolver.py
│   │   │   ├── deploy_plan.py
│   │   │   ├── contract_bridge.py
│   │   │   ├── proof_evidence.py
│   │   │   ├── proof_runner_bridge.py
│   │   │   ├── runtime_proof.py
│   │   │   └── proof_drivers/
│   │   ├── deploy/
│   │   │   ├── deploy_orchestrator.py
│   │   │   ├── rules.py, data_elements.py, library_publish.py, rollback.py
│   │   └── interactions/                  # per-interaction heal profiles
│   ├── gtm/
│   │   └── executor.py
│   └── aep/
│       ├── orchestrator.py                # ← aep_heal_orchestrator.py
│       ├── plan.py                        # ← aep_heal_plan.py
│       ├── setup.py
│       ├── proof_service.py
│       └── run_logger.py
│
├── proof/                                 # shared proof runtime (post-heal)
│   ├── runner.py                          # ← runtime_proof_runner.py
│   └── negative_control.py
│
├── rollback/
│   └── orchestrator.py                    # delegates to platform/*/rollback.py
│
├── deploy/
│   ├── orchestrator.py                    # ← autotag_main.py (facade)
│   ├── preflight.py
│   ├── readiness.py                       # ← deploy_readiness.py
│   ├── bundle.py
│   ├── fix.py
│   ├── recheck.py
│   ├── notifications.py
│   └── greenfield/
│       ├── launch.py
│       ├── gtm.py
│       └── aep.py
│
├── validate/                              # XRapper — separate from heal proof
│   ├── orchestrator.py                    # ← validation_endpoints + xrapper wiring
│   ├── xrapper.py                         # ← xrapper_module.py
│   ├── datalayer_checker.py               # ← core_services.AsyncDataLayerService
│   └── contract_checker.py                # ← core_services.ExactValidationService
│
├── governance/
│   ├── project.py                         # project CRUD logic from base_controller
│   ├── activity_log.py                    # ← activity_log_service.py
│   ├── deploy_request.py                  # ← deploy_request_queue.py
│   └── deploy_scheduler.py                # ← deploy_scheduler.py
│
├── browser/
│   ├── audit_browser.py                   # ← playwright_audit_browser.py
│   └── pool.py                            # ← audit_browser_pool.py
│
├── realtime/
│   └── websocket_manager.py               # ← websocket_manager.py
│
└── jobs/                                  # in-memory job queue (no Redis)
    ├── queue.py                           # InMemoryJobQueue
    ├── worker.py
    └── types.py
```

---

## 4. Component Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              FRONTEND (React)                                │
│  Dashboard │ Audit │ Configure │ Validate │ Goals/XDR │ Settings           │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │ HTTPS / WSS
┌───────────────────────────────────▼─────────────────────────────────────────┐
│  middleware/          controllers/                                           │
│  jwt_auth, auth  ──►  base, autotag, quick_scan, validation, websocket, …   │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼─────────────────────────────────────────┐
│                         core/ (domain)                                       │
│                                                                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │ quick_scan  │  │  contract   │  │   audit     │  │    interaction      │ │
│  │ orchestrator│  │ xdr, goals  │  │ orchestrator│  │ probes, CTA, form   │ │
│  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘ │
│         │                │                │                     │            │
│         └────────────────┴────────────────┴─────────────────────┘            │
│                                    │                                         │
│                    ┌───────────────▼───────────────┐                           │
│                    │     platform/registry.py     │                           │
│                    └───────────────┬───────────────┘                           │
│         ┌──────────────────────────┼──────────────────────────┐                │
│         ▼                          ▼                          ▼                │
│  ┌─────────────┐           ┌─────────────┐           ┌─────────────┐          │
│  │   launch/   │           │    gtm/     │           │ aep_websdk/ │          │
│  │ audit, heal │           │ audit, heal │           │ audit, heal │          │
│  │ proof, roll │           │ proof, roll │           │ proof, roll │          │
│  └──────┬──────┘           └──────┬──────┘           └──────┬──────┘          │
│         │                         │                         │                 │
│  ┌──────▼─────────────────────────▼─────────────────────────▼──────┐        │
│  │ heal/orchestrator ──► proof/runner ──► rollback/orchestrator     │        │
│  └───────────────────────────────────────────────────────────────────┘        │
│                                                                              │
│  deploy/orchestrator │ validate/orchestrator │ governance/ │ browser/      │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
         ┌──────────────────────────┼──────────────────────────┐
         ▼                          ▼                          ▼
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────────────┐
│  models/        │      │  db/query/      │      │  monitoring/            │
│  SQLModel +     │      │  per-domain     │      │  logging config only    │
│  Pydantic DTOs  │      │  Alchemy queries│      │                         │
└────────┬────────┘      └────────┬────────┘      └─────────────────────────┘
         │                        │
         └────────────┬───────────┘
                      ▼
              ┌───────────────┐
              │  db/engine.py │
              └───────────────┘

EXTERNAL: Adobe IMS/Reactor │ GTM API v2 │ AEP Platform/Edge │ Playwright
```

**Dependency rule:** `controllers` → `core` → (`models`, `db/query`, `util`). `core/platform/*` may call vendor APIs. Nothing in `core/` imports from `controllers/`.

---

## 5. Naming: Dropping *Service

With `services/` removed, drop the `*Service` suffix from modules and classes. Use role-based names. Step 1 keeps old class names inside moved files; Step 2 renames.

### 5.1 Orchestrators (lifecycle entrypoints)

| AS-IS class / module | Target class | Target module |
|----------------------|--------------|---------------|
| `ComprehensiveAuditService` | `AuditOrchestrator` | `core/audit/orchestrator.py` |
| `QuickAnalyticsScanService` | `QuickScanOrchestrator` | `core/quick_scan/orchestrator.py` |
| `AutotagService` | `DeployOrchestrator` | `core/deploy/orchestrator.py` |
| (conceptual) `XdrService` | `XdrManager` | `core/contract/xdr.py` |
| (conceptual) `ValidateOrchestrator` | `ValidateOrchestrator` | `core/validate/orchestrator.py` |
| `InteractionHealOrchestrator` | `LaunchHealOrchestrator` | `core/heal/launch/orchestrator/interaction_heal_orchestrator.py` |
| `AepHealOrchestrator` | `AepHealOrchestrator` | `core/heal/aep/orchestrator.py` |
| (new, Step 2) | `HealOrchestrator` | `core/heal/orchestrator.py` |

### 5.2 Handlers, clients, registries (narrow scope)

| AS-IS | Target class | Target module |
|-------|--------------|---------------|
| `AnalyticsPresenceService` | `AuditPresence` | `core/audit/presence.py` |
| `TrackingBlueprintService` | `BlueprintRegistry` | `core/contract/blueprint/registry.py` |
| `activity_log_service` | `ActivityLog` | `core/governance/activity_log.py` |
| `audit_scheduler_service` | `AuditScheduler` | `core/audit/scheduler.py` |
| `heal_interaction_config_service` | `HealInteractionConfig` | `core/heal/interaction_config.py` |
| `GtmDataLayerService` | `GtmDataLayerReader` | `core/platform/gtm/data_layer.py` |
| `GtmValidationService` | `GtmProofDriver` | `core/platform/gtm/proof_driver.py` |
| `PreflightService` (Protocol) | `IPreflightChecker` | `core/deploy/preflight.py` |
| `ExactValidationService` | `ContractChecker` | `core/validate/contract_checker.py` |
| `AsyncDataLayerService` | `DataLayerChecker` | `core/validate/datalayer_checker.py` |
| `AdobeAuthService`, `AdobePropertyService`, … | `LaunchAuthClient`, `LaunchPropertyClient`, … | `core/platform/launch/*.py` |

### 5.3 Step 2 interfaces (heal + rollback + proof)

```python
# core/platform/interfaces.py

class IHealExecutor(Protocol):
    def execute(self, heal_rows, config) -> HealManifest: ...

class IRollback(Protocol):
    def revert(self, manifest, scope) -> RollbackResult: ...

class IProofDriver(Protocol):
    async def verify(self, url, expected_contract) -> ProofResult: ...
```

| Interface | Launch concrete | GTM concrete | AEP concrete |
|-----------|-----------------|--------------|--------------|
| `IHealExecutor` | `LaunchHealExecutor` | `GtmHealExecutor` | `AepHealExecutor` |
| `IRollback` | `LaunchRollback` | `GtmRollback` | `AepRollback` |
| `IProofDriver` | `LaunchProofDriver` | `GtmProofDriver` | `AepProofDriver` |

`PlatformRegistry.get(platform_id)` returns a plugin bundle exposing these interfaces. `HealOrchestrator` calls interfaces only — no platform if/else.

---

## 6. Goals, Proof, and Validate — Existing vs Target

### 6.1 Define Goals (interactions + platforms) — **exists today**

**Goals lifecycle stage** = user chooses **which interactions** to measure and **which platforms** apply (launch, gtm, aep_websdk). It does **not** include KPIs, metrics, events, or `project_complete_details` — those belong to **XDR / tracking contract** (§6.1b).

| What | Status | AS-IS files | Target |
|------|--------|-------------|--------|
| Save interaction scope + platform selection | **Production** | `controllers/base_controller.py`, `controllers/audit_interaction_filter_controller.py` | `core/contract/goals.py` (`GoalsManager`) |
| Interaction filter registry | **Production** | `models/audit_interaction_filter.py`, `core/constants/audit_filter.py` | unchanged domain, stay in `models/` / `core/constants/` |

Goals is **not** a future stage — it is live logic, currently mixed with XDR save paths in `base_controller`.

### 6.1b XDR / tracking contract — **exists today** (separate from Goals stage)

| What | Status | AS-IS files | Target |
|------|--------|-------------|--------|
| Save KPIs/Metrics/Events | **Production** | `controllers/base_controller.py` (complete-details endpoints, `project_complete_details`) | `core/contract/xdr.py` (`XdrManager`) |
| Goal generation from observed audit | **Production** | `core/goal_generator.py`, `core/goal_generator_from_observed.py` | `core/contract/goal_generator.py` |
| Tracking contract generation | **Production** | `core/tracking_contract_generator.py` | `core/contract/generator.py` |
| Contract comparison in audit | **Production** | `core/tracking_contract_comparator.py` | `core/contract/comparator.py` |
| Blueprint templates | **Production** | `core/tracking_blueprint_{service,catalog,defaults,models}.py` | `core/contract/blueprint/` |
| DB models | **Production** | `models/goal_kpi.py`, `models/project.py`, `models/tracking_blueprint.py` | unchanged domain, stay in `models/` |

XDR bridges audit → heal → validate via tracking contracts. It is related to Goals (same project) but is a **different** product step.

### 6.2 Runtime Proof (post-heal) — **exists, partially wired**

Distinct from XRapper Validate. Proof re-visits the site after heal+publish and checks beacons/signals.

| Platform | Status | AS-IS files | Target |
|----------|--------|-------------|--------|
| **Shared runner** | **Production** (Launch path) | `core/runtime_proof_runner.py` | `core/proof/runner.py` |
| **Launch proof drivers** | **Production** (interaction heal) | `core/launch_auto_heal/core/runtime_proof.py` | `core/heal/launch/core/runtime_proof.py` |
| | | `core/launch_auto_heal/core/proof_evidence.py` | same tree |
| | | `core/launch_auto_heal/core/proof_runner_bridge.py` | same tree |
| | | `core/launch_auto_heal/core/proof_drivers/registry.py` | → `core/platform/launch/proof_driver.py` |
| | | `core/launch_auto_heal/core/proof_drivers/scripts.py` | same |
| | | `core/launch_auto_heal/orchestrator/interaction_heal_orchestrator.py` | calls proof after deploy |
| **AEP proof** | **Built, not production-wired** | `core/aep_heal_proof_driver.py` | `core/platform/aep_websdk/proof_driver.py` |
| | | `core/aep_heal_runtime_proof.py` | `core/heal/aep/` or `core/proof/` |
| | | `core/aep_heal_proof_service.py` | `core/heal/aep/proof_service.py` |
| **GTM proof** | **Minimal / absent in heal loop** | `core/gtm_validation_service.py` (validation helpers) | `core/platform/gtm/proof_driver.py` (Step 3) |

Proof stage in lifecycle diagram = **existing** `RuntimeProofRunner` + Launch proof drivers. GTM and AEP proof in the unified heal loop is **target** (Step 2 interfaces, Step 3 wiring).

### 6.3 Validate (XRapper) — **exists, separate product stage**

| What | Status | AS-IS files | Target |
|------|--------|-------------|--------|
| XRapper crawl + link extract | **Production** | `xrapper_module.py` (`xrapper` class) | `core/validate/xrapper.py` |
| Validation API routes | **Production** | `validation_endpoints.py` | `controllers/validation_controller.py` |
| Data layer async check | **Production** | `core_services.py` → `AsyncDataLayerService` | `core/validate/datalayer_checker.py` |
| Exact contract validation | **Production** | `core_services.py` → `ExactValidationService` | `core/validate/contract_checker.py` |

Validate ≠ Proof: Validate is a **user-triggered XRapper run** against XDR contracts. Proof is an **automatic post-heal check** inside the heal orchestrator.

---

## 7. Three-Step Migration Plan

### Step 1 — Move only (test after)

**Allowed changes:** copy/move code to new files, update imports and references, delete code from old location, add one-line re-export shims at old paths.

**Not allowed:** rename classes, extract interfaces, change logic, delete function bodies, schema changes.

```
1. Create target folder tree (§2, §3)
2. git mv / copy modules to new paths
3. Fix all imports (services.* → core.*, routers → controllers)
4. Leave compat shims at old import paths
5. Delete services/ only after zero imports
6. Merge routers/ into controllers/
7. Move root files → middleware/, core/, controllers/
8. Consolidate migrations/ → db/migration/, repositories/ → db/query/

Verify:
  • App starts; login works
  • Quick scan, audit start, heal (Launch), validate endpoint
  • pytest backend/tests (smoke)
  • rg "from services\.|import services" → zero
```

### Step 2 — Refactor and deduplicate (no line removal inside functions)

**Allowed:** introduce `core/platform/interfaces.py`; concrete `LaunchHealExecutor`, `GtmHealExecutor`, `AepHealExecutor`; concrete rollback and proof classes; `PlatformRegistry`; rename `*Service` → target names (§5); wire `HealOrchestrator` to `InteractionHealOrchestrator` + `AepHealOrchestrator`.

**Not allowed:** removing lines inside existing functions; changing API request/response shapes; DB schema changes.

```
1. Add IHealExecutor, IRollback, IProofDriver in core/platform/interfaces.py
2. Wrap existing Launch heal body in LaunchHealExecutor (delegate, don't rewrite)
3. Extract GTM heal from autotag_main/routes into GtmHealExecutor
4. Wrap AepHealOrchestrator as AepHealExecutor
5. HealOrchestrator.start_heal() → registry.get(platform).heal.execute()
6. Same pattern for rollback and proof
7. Rename classes per §5 (can use aliases: ComprehensiveAuditService = AuditOrchestrator)
8. Remove compat shims from Step 1

Verify: same as Step 1 + heal/rollback on each platform used in pilot
```

### Step 3 — Remove, reduce, fix (per Ninja's Understanding docs)

**Allowed:** simplify logic per [Technical Architecture Review](./Technical-Architecture-Review.md); fix rollback `updated` entities; wire unwired orchestrators; style pass (§17); remove dead code.

**Hard constraints:**
- **No breaking API changes** — same routes, same JSON shapes
- **No new DB migration** — use existing tables/columns; manifest stays JSON in existing columns until a separate schema project

```
1. Fix known gaps from Technical-Architecture-Review.md (rollback, GTM proof, RBAC)
2. Deduplicate advanced_analytics vs services fork (keep canonical)
3. Strip try/catch, comments, nested functions per §17
4. Delete unreachable code, unused imports
5. Optional: job queue — behind feature flag, no API change

Verify: full regression + API contract tests; DB schema diff = empty
```

**Compat shim pattern (Step 1 only):**

```python
from core.heal.launch.orchestrator.interaction_heal_orchestrator import InteractionHealOrchestrator

__all__ = ["InteractionHealOrchestrator"]
```

Keep shims until Step 2 completes. Prefer `git mv` to preserve history. Each step = one PR; revert if tests fail.

---

## 8. Design Principles

| # | Principle | Rationale |
|---|-----------|-----------|
| 1 | **One lifecycle, many platforms** | Same journey (define → detect → audit → heal → validate) for Adobe, GTM, AEP |
| 2 | **Platform logic behind a registry** | New vendor = one plugin module |
| 3 | **Shared interaction engine, platform-specific signals** | CTA/form/scroll shared; `/b/ss/`, `g/collect`, XDM per platform |
| 4 | **Contracts are the spine** | Tracking contracts bridge Goals → Audit → Heal → Validate |
| 5 | **Closed-loop heal** | Deploy → publish → runtime proof → score delta → rollback on failure |
| 6 | **Manifest everything mutable** | Every created/updated entity recorded for rollback |
| 7 | **Long work is a job, not a thread** | Audits and deploys in durable worker tier (future) |
| 8 | **Security on the server** | RBAC on API, not UI-only |
| 9 | **Honest capability flags** | Advertised capabilities match executed routes |

---

## 9. System Context

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           USERS & STAKEHOLDERS                              │
│  Analytics Engineers │ Marketing Ops │ Project Managers │ Approvers           │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         TRUEMEASURE WEB APP (SPA)                           │
│  React + Vite │ React Router │ TanStack Query │ Platform-aware UI           │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │ HTTPS + WSS
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         FASTAPI API LAYER                                   │
│  FastAPI │ JWT Auth │ RBAC │ Request routing │ OpenAPI                      │
│  middleware/ + controllers/ (see §2)                                          │
└───────┬─────────────────────────────┬───────────────────────────┬───────────┘
        │                             │                           │
        ▼                             ▼                           ▼
┌───────────────┐           ┌─────────────────┐         ┌───────────────────┐
│  CORE DOMAIN  │           │  JOB WORKERS    │         │  EXTERNAL APIs    │
│  core/ (§3)   │           │  (in-memory)    │         │                   │
│               │           │                 │         │  Adobe IMS        │
│  Projects     │◄─────────►│  Audit workers  │────────►│  Adobe Reactor    │
│  Goals scope  │           │  Deploy workers │         │  AEP Platform     │
│  XDR contracts│           │  Scan workers   │         │  AEP Edge         │
│  Audits       │           │  Validate wrkrs │         │  Google OAuth     │
│  Heal/Deploy  │           │  core/jobs/     │         │  GTM API v2       │
│  Governance   │           │                 │         │                   │
└───────┬───────┘           └────────┬────────┘         └───────────────────┘
        │                            │
        ▼                            ▼
┌───────────────┐           ┌─────────────────┐
│   MySQL /     │           │  In-memory      │
│   PostgreSQL  │           │  queue + events │
│  db/ + models/│           │  (core/jobs/,   │
│               │           │   core/realtime/)│
└───────────────┘           └─────────────────┘
        │
        ▼
┌───────────────┐
│  Playwright   │
│  Browser Pool │
│  core/browser/│
└───────────────┘
```

---

## 10. Layered Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ LAYER 1 — PRESENTATION (Frontend)                                         │
│                                                                             │
│  Pages: Dashboard │ Audit │ Configure │ Validate │ Settings │ Trends        │
│  Shared: AuthGuard │ PlatformPicker │ AuditWizard │ ResultsTable │ HealBar  │
│  Platform UI plugins: launch-config │ gtm-config │ aep-config (not 1 form) │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼─────────────────────────────────────────┐
│ LAYER 2 — API / APPLICATION (controllers/)                                  │
│                                                                             │
│  Thin controllers: validate input → call core → return DTO                    │
│  No business logic. No direct vendor API calls.                             │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼─────────────────────────────────────────┐
│ LAYER 3 — DOMAIN / ORCHESTRATION (core/)                                    │
│                                                                             │
│  AuditOrchestrator │ HealOrchestrator │ DeployOrchestrator               │
│  ValidateOrchestrator │ GoalsManager │ XdrManager │ PlatformRegistry       │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
        ┌───────────────────────────┼───────────────────────────┐
        │                           │                           │
┌───────▼────────┐        ┌─────────▼─────────┐       ┌────────▼────────┐
│ LAYER 4a       │        │ LAYER 4b          │       │ LAYER 4c      │
│ SHARED ENGINES │        │ PLATFORM PLUGINS  │       │ INFRA         │
│                │        │                   │       │               │
│  interaction/   │        │ platform/launch/  │       │ jobs/ (in-memory)│
│ contract/      │        │ platform/gtm/       │       │ realtime/     │
│ audit/pipeline │        │ platform/aep_websdk/│      │ browser/      │
│                │        │                   │       │ governance/   │
│                │        │ Each plugin:      │       │               │
│                │        │  IAuditAdapter    │       │               │
│                │        │  IHealExecutor    │       │               │
│                │        │  IProofDriver     │       │               │
│                │        │  IRollback        │       │               │
└────────────────┘        └───────────────────┘       └───────────────┘
                                    │
┌───────────────────────────────────▼─────────────────────────────────────────┐
│ LAYER 5 — PERSISTENCE (db/ + models/)                                       │
│                                                                             │
│  SQLModel ORM │ Projects │ Users │ Audits │ Scenarios │ Configs │ Manifests │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 11. Platform Plugin Model

Every analytics platform implements the **same contract**. Vendor APIs stay inside the plugin.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         PLATFORM REGISTRY                                   │
│                         core/platform/registry.py                           │
│                                                                             │
│  PLATFORM_IDS = { launch, gtm, aep_websdk }                                 │
│  Aliases: adobe_launch → launch, aep → aep_websdk, websdk → aep_websdk      │
└───────────────────────────────────┬─────────────────────────────────────────┘
                                    │
          ┌─────────────────────────┼─────────────────────────┐
          │                         │                         │
          ▼                         ▼                         ▼
┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐
│  launch/         │    │  gtm/            │    │  aep_websdk/     │
├──────────────────┤    ├──────────────────┤    ├──────────────────┤
│ IAuditAdapter    │    │ IAuditAdapter    │    │ IAuditAdapter    │
│  - detect AA     │    │  - detect GTM    │    │  - detect Alloy  │
│  - /b/ss/ proof  │    │  - g/collect     │    │  - /interact XDM │
├──────────────────┤    ├──────────────────┤    ├──────────────────┤
│ IDeployClient    │    │ IDeployClient    │    │ IDeployClient    │
│  - Reactor API   │    │  - GTM API v2    │    │  - AEPClient     │
│                  │    │                  │    │  - TagsClient    │
├──────────────────┤    ├──────────────────┤    ├──────────────────┤
│ IHealExecutor    │    │ IHealExecutor    │    │ IHealExecutor    │
│  - rules/DEs     │    │  - vars/triggers │    │  - WebSDK rules  │
│  - Send Beacon   │    │  - GA4 tags      │    │  - XDM DEs       │
├──────────────────┤    ├──────────────────┤    ├──────────────────┤
│ IPublishService  │    │ IPublishService  │    │ IPublishService  │
│  - library build │    │  - version+pub   │    │  - library join  │
├──────────────────┤    ├──────────────────┤    ├──────────────────┤
│ IProofDriver     │    │ IProofDriver     │    │ IProofDriver     │
│  - /b/ss/ beacon │    │  - dataLayer+GA4 │    │  - Edge interact │
├──────────────────┤    ├──────────────────┤    ├──────────────────┤
│ IRollback        │    │ IRollback        │    │ IRollback        │
│  - manifest      │    │  - manifest      │    │  - manifest      │
│  - created+updated│   │  - created+updated│  │  - revision rows │
└──────────────────┘    └──────────────────┘    └──────────────────┘
```

### Platform plugin interface (conceptual)

```
PlatformPlugin
├── id: "launch" | "gtm" | "aep_websdk"
├── aliases: string[]
├── audit:   IAuditAdapter.run(url, contract, scope) → ScenarioResult[]
├── scan:    IScanDetector.detect(page) → PresenceSignals
├── deploy:  IDeployClient.configure(credentials) → ConfigRef
├── heal:    IHealExecutor.execute(heal_rows, config) → HealManifest
├── publish: IPublishService.publish(manifest, environment) → PublishResult
├── prove:   IProofDriver.verify(url, expected_contract) → ProofResult
├── rollback: IRollback.revert(manifest, scope) → RollbackResult
└── capabilities(): { audit, heal, deploy, proof, rollback } per interaction
```

**One registry. One ID vocabulary. Frontend and backend both consume it.**

Aliases: `adobe_launch` → `launch`, `aep` → `aep_websdk`, `websdk` → `aep_websdk`.

---

## 12. Canonical Product Lifecycle

Every project follows the same stages. Platform choice affects **which plugin runs**, not **which screens exist**.

```
┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐
│  CREATE  │──►│  SCAN    │──►│  DEFINE  │──►│ CONFIGURE│──►│  AUDIT   │
│  Project │   │  Detect  │   │  Goals   │   │  Connect │   │  Diagnose│
│          │   │  tools   │   │interact. │   │  platform│   │  site    │
│          │   │          │   │+platform │   │          │   │          │
└──────────┘   └──────────┘   └──────────┘   └──────────┘   └────┬─────┘
                                                                  │
                    ┌─────────────────────────────────────────────┤
                    │                                             │
                    ▼                                             ▼
             ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐
             │  HEAL    │──►│ PROVE    │──►│ VALIDATE │──►│ MONITOR  │
             │  Fix     │   │ Runtime  │   │ XRapper  │   │ Trends   │
             │  gaps    │   │ verify   │   │ contract │   │ Schedule │
             └────┬─────┘   └──────────┘   └──────────┘   └──────────┘
                  │
                  ▼ (on failure)
             ┌──────────┐
             │ ROLLBACK │
             │  Revert  │
             └──────────┘

Governance overlay (optional): DEPLOY REQUEST → REVIEW → APPROVE → EXECUTE
```

### Stage ownership

| Stage | Primary module (target) | Platform-specific? | Exists? | §6 detail |
|-------|-------------------------|-------------------|---------|-----------|
| Create Project | `core/governance/project.py` | No | Yes | — |
| Quick Scan | `QuickScanOrchestrator` + `IScanDetector`s | Yes — each plugin detects its signals | Yes | — |
| Define Goals | `core/contract/goals.py` (`GoalsManager`) | Yes — platform picker | Yes | §6.1 |
| XDR / tracking contract | `core/contract/xdr.py` + `BlueprintRegistry` | Partial — platform field on contracts | Yes | §6.1b |
| Configure / Connect | `DeployOrchestrator` + `IDeployClient` | Yes — OAuth/credentials per vendor | Yes | §13.1 |
| Audit | `AuditOrchestrator` + shared pipeline + `IAuditAdapter` | Yes — signal validation | Yes | §13.1 |
| Heal | `HealOrchestrator` + `IHealExecutor` | Yes — tag manager mutations | Partial | Launch wired; GTM in routes |
| Publish | `IPublishService` | Yes — library vs version | Yes | §13.1 |
| Prove | `IProofDriver` via `proof/runner.py` | Yes — beacon type | Partial | §6.2 |
| Rollback | `IRollback` via `rollback/orchestrator.py` | Yes — revert strategy | Partial | created-only today |
| Validate (XRapper) | `ValidateOrchestrator` | Partial | Yes | §6.3 |
| Governance | `core/governance/deploy_request.py` | No | Yes | §13.1 |
| Trends / Schedule | `AuditScheduler` | No | Yes | — |

---

## 13. Flows, Platform Mapping, Data & State

### 13.1 Flow diagrams

#### 13.1.1 Project onboarding (Diagnose path)

```
User enters URL on Dashboard
        │
        ▼
┌───────────────────┐
│ XdrManager /      │  Create project (owner, domain, industry)
│ governance/project│
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ QuickScanOrchestrator │  Enqueue QUICK_SCAN job
│ .startScan()      │
└─────────┬─────────┘
          │
          ▼ (worker)
┌───────────────────┐
│ Playwright visit  │  DOM + network + JS globals
│ page once         │
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ All IScanDetectors│  launch: _satellite, launch-*.js
│ .detect(signals)  │  gtm: gtm.js, dataLayer
│                   │  aep: alloy, /ee/interact
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ UI: tool picker   │  User selects 1–3 platforms
│ + audit wizard    │  depth, interaction scope
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ AuditOrchestrator │  Enqueue AUDIT job(s) per platform
│ .startAudit()     │  audit_group_id links multi-platform
└───────────────────┘
```

#### 13.1.2 Define Goals → interaction + platform scope

```
User selects interaction types (filter keys) + platforms (launch, gtm, aep_websdk)
        │
        ▼
┌───────────────────┐
│ GoalsManager      │  Persist scope for project
│ .saveScope()      │  (no KPI/metric/event payloads)
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ Audit wizard      │  Uses scope for depth + platform jobs
│ Heal prerequisites│  Config + interaction/platform goals
└───────────────────┘
```

#### 13.1.2b XDR / tracking contract

```
User defines KPIs → Metrics → Events (XDR)
        │
        ▼
┌───────────────────┐
│ XdrManager        │  Build structured payload
│ .saveComplete()   │  project_complete_details
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ BlueprintRegistry │  Per platform: adobe_launch, gtm, aep_websdk
│ .getBlueprint()   │  interaction_filter_key → expected contract
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ TrackingContract  │  datalayer_event_name, expected_push,
│ (canonical shape) │  dimension_mappings, platform, scenario_id
└─────────┬─────────┘
          │
          ├──────────────────┬──────────────────┐
          ▼                  ▼                  ▼
    Audit compares     Heal generates      Validate checks
    observed vs        fix from contract   live vs contract
    expected
```

*(Former §13.1.2 single diagram split: Goals = interactions + platforms; XDR = contract spine.)*

#### 13.1.3 Audit flow (multi-platform)

```
POST /audits/run { project_id, platforms[], depth, scope }
        │
        ▼
┌───────────────────┐
│ AuditOrchestrator │
│ 1. Normalize IDs  │  adobe_launch → launch
│ 2. Crawl URLs     │  shared URLCrawler
│ 3. Create sessions│  1 DB row per platform, shared audit_group_id
│ 4. Enqueue jobs   │  1 job per platform
└─────────┬─────────┘
          │
          ▼ (per platform job)
┌───────────────────────────────────────────────────────────┐
│ AUDIT WORKER                                              │
│                                                           │
│  PlatformRegistry.get(platform_id).audit                  │
│       │                                                   │
│       ▼                                                   │
│  ┌─────────────────────────────────────────────────────┐  │
│  │ SHARED: InteractionPipeline                         │  │
│  │  page_load → form → cta → scroll → hover → search   │  │
│  │  (order from audit_pipeline/presets per platform)   │  │
│  └───────────────────────┬─────────────────────────────┘  │
│                          │                                │
│                          ▼                                │
│  ┌─────────────────────────────────────────────────────┐  │
│  │ PLATFORM: IAuditAdapter.validateSignals()           │  │
│  │                                                     │  │
│  │  launch:  adobeDataLayer + /b/ss/ beacons           │  │
│  │  gtm:     dataLayer.push + g/collect GA4 hits       │  │
│  │  aep:     alloy sendEvent + /ee/.../interact XDM    │  │
│  └───────────────────────┬─────────────────────────────┘  │
│                          │                                │
│                          ▼                                │
│  ┌─────────────────────────────────────────────────────┐  │
│  │ SHARED: ContractComparator                          │  │
│  │  gap_code: MISSING_TRACKING, WRONG_EVENT, etc.      │  │
│  │  → scenario status: PASS | WARN | FAIL              │  │
│  └───────────────────────┬─────────────────────────────┘  │
│                          │                                │
│                          ▼                                │
│  Persist scenarios (live per URL) + WebSocket progress    │
└───────────────────────────────────────────────────────────┘
          │
          ▼
┌───────────────────┐
│ Results UI        │  Health score, filters, heal selection
│ (per platform tab)│  Multi-platform: audit_group_id
└───────────────────┘
```

#### 13.1.4 Configure / Connect (per platform)

```
User opens Configure for project
        │
        ▼
┌───────────────────┐
│ PlatformPicker    │  launch | gtm | aep_websdk
└─────────┬─────────┘
          │
    ┌─────┴─────┬─────────────┐
    ▼           ▼             ▼
┌────────┐ ┌────────┐ ┌──────────────┐
│ Adobe  │ │  GTM   │ │ AEP Web SDK  │
│ Launch │ │ OAuth  │ │ IMS +        │
│ IMS    │ │ flow   │ │ property +   │
│ token  │ │        │ │ datastream   │
└───┬────┘ └───┬────┘ └──────┬───────┘
    │          │             │
    ▼          ▼             ▼
┌────────────────────────────────────────┐
│ IDeployClient.saveConfig()             │
│ → AutotagConfigureDB (encrypted secrets)│
│ → validate API access (preflight)      │
└────────────────────────────────────────┘

Platform-specific stored fields:
  launch:     property_id, report_suites, company_id, environments
  gtm:        account_id, container_id, workspace_id, refresh_token
  aep_websdk: property_id, datastream_id, schema_id, sandbox, publish_env_id
```

#### 13.1.5 Auto Heal flow (unified orchestrator)

```
User selects FAIL/WARN rows → Auto Heal
        │
        ▼
┌───────────────────┐
│ HealOrchestrator  │  SINGLE entry point for all platforms
│ .startHeal()      │
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ 1. Prerequisites  │  Config saved? Interaction/platform goals + XDR contract?
│ 2. Resolve platform│ PlatformRegistry.get(audit_type)
│ 3. Build heal plan│  gap_resolver → HealFixAction[]
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ 4. IHealExecutor  │  Platform-specific mutations
│                   │  launch: rules + DEs + Send Beacon
│                   │  gtm:    variables + triggers + GA4 tags
│                   │  aep:    WebSDK rules + XDM DEs (+ cloud bind)
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ 5. IPublishService│  launch: library build → env publish
│                   │  gtm:    create_version → publish
│                   │  aep:    library join/revise → publish
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ 6. IProofDriver   │  Re-visit URL, verify signals
│    (proof/runner) │  FAIL → auto IRollback (configurable)
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ 7. Record manifest│  created[] + updated[] + publish_metadata
│ 8. Score delta    │  health before vs after
│ 9. Activity log   │  who, what, when
└───────────────────┘
```

#### 13.1.6 Rollback flow (unified manifest model)

```
User selects healed rows → Rollback
        │
        ▼
┌───────────────────┐
│ HealOrchestrator  │
│ .rollback()       │
└─────────┬─────────┘
          │
          ▼
┌───────────────────────────────────────────────────────────┐
│ UNIFIED MANIFEST (all platforms)                          │
│                                                           │
│  heal_id, platform, project_id, timestamp, actor          │
│  created:  [{ type, id, name, scenario_id }]              │
│  updated:  [{ type, id, name, prior_state, scenario_id }] │  ◄── MUST restore
│  publish:  { version_id | library_id, environment }       │
│  pre_snapshot: { version_id | library_revision }          │  ◄── enterprise safety
└─────────┬─────────────────────────────────────────────────┘
          │
          ▼
┌───────────────────┐
│ IRollback         │
│  1. Restore updated entities to prior_state               │
│  2. Delete created entities                               │
│  3. Publish reverted state                                │
│  4. Mark heal records rolled_back                         │
└───────────────────┘
```

#### 13.1.7 Validate (XRapper)

```
User triggers Validate on project
        │
        ▼
┌───────────────────┐
│ ValidateOrchestrator │
│  Load XDR contracts │
│  Pick platform(s)   │
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ Playwright crawl  │  Same browser pool as audit
│ + platform proof  │  Reuse IProofDriver logic where applicable
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ Pass/fail report  │  Expected vs observed per requirement
│ update validate_status │
└───────────────────┘
```

#### 13.1.8 Governance overlay (deploy requests)

```
Configure complete → User submits Deploy Request (optional)
        │
        ▼
┌───────────────────┐
│ GovernanceService │
│  create_request() │  pending | approved | rejected
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ Approver reviews│  Separation of duties (not own request)
│ RBAC: reviewer  │
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│ HealOrchestrator  │  Only after approval (if governance enabled)
│ .startHeal()      │
└───────────────────┘
```

#### 13.1.9 End-to-end data flow (single diagram)

```
                         TRUEMEASURE LOGICAL ARCHITECTURE
                         ==============================

  BUSINESS LAYER                    TECHNICAL LAYER
  --------------                    ---------------

  Goals/KPIs/Events ──────────────► XDR JSON + TrackingContracts
        │                                    │
        ▼                                    ▼
  Quick Scan ─────────────────────► PresenceSignals (per platform)
        │                                    │
        ▼                                    ▼
  Comprehensive Audit ────────────► InteractionPipeline (shared)
        │                                    │
        │                            ┌───────┴───────┐
        │                            ▼               ▼
        │                      LaunchAdapter    GtmAdapter    AepAdapter
        │                      (/b/ss/)         (g/collect)   (XDM/Edge)
        │                            │               │               │
        ▼                            └───────┬───────┘               │
  Scenario Results ◄────────────────────────┘                       │
  (PASS/WARN/FAIL)                                                  │
        │                                                           │
        ▼                                                           │
  Auto Heal selection ────────────► HealOrchestrator ◄──────────────┘
        │                                    │
        │                            ┌───────┴───────┐
        │                            ▼               ▼
        │                      Deploy+Publish   Manifest record
        │                            │               │
        ▼                            ▼               ▼
  Runtime Proof ◄──────────────── IProofDriver   IRollback (if fail)
        │
        ▼
  Health score delta + Trends + Export
```

### 13.2 Per-platform capability mapping

#### Adobe Launch + Analytics

| Official capability | Product stage | Plugin component |
|--------------------|---------------|------------------|
| IMS OAuth | Configure | `IDeployClient.authenticate()` |
| Property | Configure, Deploy | `IDeployClient` |
| Extensions (Analytics, Data Layer, Plugins) | Deploy (greenfield) | `IHealExecutor` / greenfield deploy |
| Data elements | Heal | `IHealExecutor` — read data layer paths from contract |
| Rules + rule components | Heal | `IHealExecutor` — Event → Set Variables → **Send Beacon** → Clear |
| Environments | Configure, Publish | `IPublishService` — target dev/staging/prod |
| Libraries (build, submit, approve) | Heal, Publish | `IPublishService` — new library per heal batch |
| `/b/ss/` beacons | Audit, Proof | `IAuditAdapter`, `IProofDriver` |
| `adobeDataLayer.push` | Audit contract | `ContractComparator` |

#### Google Tag Manager

| Official capability | Product stage | Plugin component |
|--------------------|---------------|------------------|
| OAuth 2.0 (offline refresh) | Configure | `IDeployClient.authenticate()` |
| Accounts / containers / workspaces | Configure | `IDeployClient` |
| Variables (`v`, `ed`) | Heal | `IHealExecutor` — data layer variables from contract |
| Triggers (custom event, pageview) | Heal | `IHealExecutor` |
| Tags (`googtag`, `gaawe`, server `sgtmgaaw`) | Heal | `IHealExecutor` |
| `create_version` | Publish | `IPublishService` |
| `publish` | Publish | `IPublishService` |
| `dataLayer.push` | Audit contract | `ContractComparator` |
| GA4 `g/collect` | Audit, Proof | `IAuditAdapter`, `IProofDriver` |
| Pre-heal version snapshot | Rollback | `IRollback.pre_snapshot` |

**Product constraint (unchanged):** Heal modifies **container only** — not CMS embed of `gtm.js`.

#### AEP Web SDK

| Official capability | Product stage | Plugin component |
|--------------------|---------------|------------------|
| AEP Platform: Schema Registry | Configure (greenfield) | `AEPClient` inside `aep_websdk` plugin |
| AEP Platform: Datasets | Deploy (greenfield) | `AEPClient` |
| AEP Edge: Datastreams | Configure, Heal bind | `AEPClient` / `ensure_datastream_binding` |
| Adobe Tags: Alloy extension | Deploy, Heal | `TagsClient` |
| Adobe Tags: XDM data elements | Heal | `IHealExecutor` |
| Adobe Tags: sendEvent rules | Heal | `IHealExecutor` |
| Adobe Tags: library publish | Publish | `IPublishService` — library join/revise semantics |
| `window.alloy` / `sendEvent` | Audit | `IAuditAdapter` |
| Edge `/ee/.../interact` XDM | Audit, Proof | `IAuditAdapter`, `IProofDriver` |
| Sandboxes | Configure | `AEPClient` — preflight entitlement check |

**Honest labeling:** UI should say **"Web SDK on Adobe Tags"** for heal/deploy, and **"AEP Cloud"** only when Platform API is actually used (not mocked).

### 13.3 Domain orchestrators (replaces old "Core Services" catalog)

```
┌────────────────────┬────────────────────────────────────────────────────┐
│ Module             │ Responsibility                                     │
├────────────────────┼────────────────────────────────────────────────────┤
│ AuditOrchestrator  │ Crawl, job enqueue, multi-platform grouping        │
│ HealOrchestrator   │ Unified heal: plan → deploy → publish → prove      │
│ DeployOrchestrator │ Configure, credential validation, preflight        │
│ QuickScanOrchestrator │ Quick scan jobs, detection aggregation          │
│ ValidateOrchestrator│ XRapper runs, contract comparison                 │
│ GoalsManager       │ Interaction scope + platform selection (Goals stage) │
│ XdrManager         │ KPIs, metrics, events, complete-details, blueprint merge │
│ BlueprintRegistry  │ Templates per platform × interaction             │
│ PlatformRegistry   │ Resolve plugin by ID; capabilities matrix          │
│ AuditScheduler     │ Scheduled audits, run-now, stop                    │
│ ActivityLog        │ Audit trail for all mutations                      │
│ NotificationBus    │ In-memory events → WebSocket (core/realtime/)      │
└────────────────────┴────────────────────────────────────────────────────┘
```

### 13.4 Job types (in-memory queue)

```
JOB_TYPES
├── QUICK_SCAN          { project_id, url }
├── AUDIT               { audit_session_id, platform, urls[], scope }
├── AUDIT_GROUP         { audit_group_id, platforms[] }   # coordinator
├── HEAL                { heal_id, platform, heal_rows[], config_id }
├── ROLLBACK            { heal_id, platform, scope }
├── VALIDATE            { project_id, platform, url }
└── DEPLOY_GREENFIELD   { project_id, platform, xdr_snapshot }
```

All long-running work is enqueued on **`InMemoryJobQueue`** (`core/jobs/queue.py`) — no Redis. API returns `job_id` immediately. UI polls or WebSocket subscribes via in-process event bus (`core/realtime/`).

### 13.5 Data & state

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           CORE ENTITIES                                     │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  projects ─────┬──── project_complete_details (XDR JSON)                    │
│                ├──── autotag_configure (per-platform credentials JSON)      │
│                ├──── analytics_presence_audits (audit sessions)             │
│                │         └── analytics_presence_scenarios (per URL/row)     │
│                ├──── heal_manifests (UNIFIED — all platforms, JSON in cols) │
│                ├──── deploy_requests (governance)                            │
│                └──── audit_schedules                                           │
│                                                                             │
│  users ──────────── activity_logs                                             │
│  tracking_blueprints (templates per platform × interaction)                  │
│  heal_interaction_mappings (admin config)                                    │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘

PLATFORM ID (single enum, used everywhere):
  launch | gtm | aep_websdk

ALIASES (normalization layer only):
  adobe_launch → launch
  adobe → launch
  aep → aep_websdk
  websdk → aep_websdk
```

**Heal manifest (target JSON shape — stored in existing columns; no new migration in Steps 1–3):**

```json
{
  "heal_id": "uuid",
  "platform": "launch",
  "project_id": 123,
  "audit_session_id": "abc",
  "actor_user_id": 1,
  "timestamp": "2026-07-10T12:00:00Z",
  "created": [{ "type": "rule", "id": "RU123", "scenario_id": "cta_click_1" }],
  "updated": [{ "type": "data_element", "id": "DE456", "prior_state": {...} }],
  "publish": {
    "environment": "staging",
    "library_id": "LB789",
    "pre_snapshot": { "library_revision": "..." }
  },
  "proof": { "status": "passed", "evidence": {...} },
  "status": "verified | rolled_back | failed"
}
```

---

## 14. Cross-Cutting Concerns & Unification

### 14.1 Authentication & RBAC

```
Request → JWT validate → UserDB load → RBAC check (per endpoint)
                                              │
                    ┌─────────────────────────┼─────────────────────────┐
                    ▼                         ▼                         ▼
              admin: all                editor: own projects        viewer: domain-locked
              + approve deploy          + audit any site            + 1 project max
```

Files: `middleware/jwt_auth.py`, `middleware/auth.py`.

**Server-side enforcement on:** audit URL domain (viewer), audit depth, user CRUD, heal mappings, integration settings, deploy approve, autotag mutate.

### 14.2 Real-time progress

```
Worker ──publish──► In-memory event bus (core/realtime/) ──► WebSocket gateway ──► Browser
                           │
                    audit:{session_id}
                    heal:{heal_id}
                    job:{job_id}
```

AS-IS and target for Phases 1–3: **single API process** with in-memory pub/sub. `core/realtime/websocket_manager.py`, `controllers/websocket_controller.py`. No Redis.

### 14.3 Browser pool (workers)

```
┌─────────────────────────────────────────┐
│ BrowserPoolManager (worker process)     │
│  max_concurrent_browsers: N             │
│  acquire() → Playwright context         │
│  release()                              │
│  Used by: audit, scan, validate, proof  │
└─────────────────────────────────────────┘
```

Files: `core/browser/pool.py`, `core/quick_scan/browser_pool.py`.

### 14.4 Frontend architecture (target)

```
frontend/
├── lib/
│   ├── platform-registry.ts      ◄── single source (mirrors backend)
│   ├── api/                      ◄── thin clients per domain
│   └── contracts/                ◄── tracking contract types
├── platforms/
│   ├── launch/                   ◄── configure UI, heal labels, setup helpers
│   ├── gtm/
│   └── aep-websdk/
├── features/
│   ├── audit/                    ◄── wizard, results, heal bar (platform-agnostic)
│   ├── xdr/
│   ├── validate/
│   └── settings/
└── app/                          ◄── routes only, thin pages
```

**No 2,800-line configure form.** Each platform gets a focused configure module plugged into a shared wizard shell.

### 14.5 What stays separate vs unified

| Unify | Keep separate per platform |
|-------|---------------------------|
| Lifecycle stages | OAuth flows |
| PlatformRegistry | Vendor API clients |
| HealOrchestrator pipeline | Publish semantics |
| Manifest schema | Audit signal validation |
| Interaction pipeline | Scenario ID prefixes |
| Tracking contract shape | IProofDriver implementation |
| RBAC + activity log | Configure form fields |

---

## 15. Design Concept → Target File Map

Maps every architectural concept to a **target path**. AS-IS paths in §16. See §3 for the full `core/` tree.

### 15.1 Cross-cutting & API layer

| Concept | Target file(s) | Role |
|---------|----------------|------|
| JWT Auth | `middleware/jwt_auth.py` | Token decode, user resolution |
| RBAC | `middleware/auth.py` | Role/permission dependencies |
| WebSocket auth | `middleware/websocket_auth.py` | WS token gate |
| Request logging | `middleware/request_logging.py` | HTTP request/response middleware |
| Exception types | `middleware/exceptions.py` | Domain/HTTP exception classes |
| Exception handling | `middleware/exception_handlers.py` | FastAPI handlers registered on app |
| Cross-cutting decorators | `middleware/decorators.py` | `@instrument`, `@log_call` on orchestrator entrypoints — prefer over inline logging/try-catch |
| Thin controllers | `controllers/*_controller.py` | Route handlers only |
| Structured logging | `monitoring/structured_logging.py`, `monitoring/logging_config.py` | App-wide log setup |
| DB session | `db/engine.py` | Engine, `get_session()` |
| Activity log | `core/governance/activity_log.py` | Mutation audit trail |
| Credential vault | `core/deploy/credential_vault.py` | Encrypt OAuth/secrets in configure rows |

### 15.2 Platform registry & plugins

| Concept | Target file(s) |
|---------|----------------|
| `PlatformRegistry` | `core/platform/registry.py` |
| Platform ID normalization | `core/platform/ids.py` |
| Capabilities matrix | `core/platform/capabilities.py` |
| Step 2 interfaces | `core/platform/interfaces.py` |
| **launch** `IAuditAdapter` | `core/platform/launch/audit_adapter.py` |
| **launch** `IDeployClient` | `core/platform/launch/deploy_client.py` |
| **launch** `IHealExecutor` | `core/platform/launch/heal_executor.py` |
| **launch** `IPublishService` | `core/platform/launch/publish.py` |
| **launch** `IProofDriver` | `core/platform/launch/proof_driver.py` |
| **launch** `IRollback` | `core/platform/launch/rollback.py` |
| **launch** Reactor HTTP | `core/platform/launch/reactor_client.py` |
| **gtm** plugin (all interfaces) | `core/platform/gtm/{audit_adapter,deploy_client,heal_executor,publish,proof_driver,rollback,api_client}.py` |
| **aep_websdk** plugin | `core/platform/aep_websdk/{audit_adapter,deploy_client,heal_executor,publish,proof_driver,rollback}.py` |
| AEP Platform API client | `core/platform/aep_websdk/aep_client.py` |
| Adobe Tags client | `core/platform/aep_websdk/tags_client.py` |

### 15.3 Lifecycle stages

| Stage / flow | Orchestrator (target) | Supporting modules |
|--------------|----------------------|-------------------|
| Create Project | `controllers/base_controller.py` → `core/governance/project.py` | `models/project.py`, `db/query/project_queries.py` |
| Quick Scan | `core/quick_scan/orchestrator.py` | `core/quick_scan/{runner,scanner,detection,browser,browser_pool,cache,stats}.py` |
| Scan detectors (per platform) | `core/platform/*/scan_detector.py` | Called from `quick_scan/orchestrator.py` |
| Define Goals | `core/contract/goals.py` | `models/audit_interaction_filter.py` |
| XDR / tracking contract | `core/contract/xdr.py` | `models/goal_kpi.py`, `models/project.py` |
| Blueprint registry | `core/contract/blueprint/registry.py` | `core/contract/blueprint/{catalog,defaults}.py` |
| Tracking contract | `core/contract/generator.py`, `comparator.py` | `models/tracking_blueprint.py` |
| Configure / Connect | `core/deploy/orchestrator.py` | `controllers/autotag_controller.py`, `core/deploy/preflight.py` |
| Greenfield deploy | `core/deploy/greenfield/{launch,gtm,aep}.py` | Split from `autotag_main.py` |
| Comprehensive Audit | `core/audit/orchestrator.py` | `core/audit/comprehensive.py` |
| Shared interaction pipeline | `core/audit/pipeline/` | Presets per platform |
| Interaction probes | `core/interaction/probes/` | One file per probe type |
| Interaction discovery | `core/interaction/discovery/` | Collectors |
| CTA / form / scroll engines | `core/interaction/{cta_engine,form_engine,scroll_engine}.py` | |
| URL crawl | `core/audit/crawler.py` | `url_crawler.py`, `url_crawler_cache.py` |
| Audit scoring | `core/audit/scoring.py` | `audit_weighted_scoring.py`, `comprehensive_category_validator.py` |
| Platform audit engines | `core/audit/engines/{launch,gtm,aep}.py` | Split `advanced_analytics_audit_engine.py` |
| Audit scheduler | `core/audit/scheduler.py` | `audit_scheduler_service.py` |
| Real-time audit progress | `core/realtime/websocket_manager.py` | `controllers/websocket_controller.py` |
| Auto Heal | `core/heal/orchestrator.py` | **Single** production entry |
| Launch heal pipeline | `core/heal/launch/` | `orchestrator/interaction_heal_orchestrator.py` wired here |
| GTM heal | `core/heal/gtm/executor.py` | Extract from `autotag_main.py` + routes |
| AEP heal | `core/heal/aep/orchestrator.py` | `aep_heal_orchestrator.py` + `aep_heal_*` |
| Heal gap resolution | `core/heal/gap_resolver.py` | |
| Heal interaction config | `core/heal/interaction_config.py` | Admin mappings |
| Publish | `core/platform/*/publish.py` | Library vs GTM version |
| Runtime proof | `core/proof/runner.py` | `runtime_proof_runner.py`, platform drivers |
| Unified manifest | `core/heal/manifest.py` | JSON in existing DB columns |
| Rollback | `core/rollback/orchestrator.py` | Delegates to `core/platform/*/rollback.py` |
| Validate / XRapper | `core/validate/orchestrator.py` | `xrapper_module.py` logic |
| Governance | `core/governance/deploy_request.py` | `deploy_request_queue.py`, `deploy_scheduler.py` |
| Job queue (in-memory) | `core/jobs/{queue,worker,types}.py` | `InMemoryJobQueue`; formalizes in-process workers |

### 15.4 Data layer

| Entity / concern | Model file | Query file |
|------------------|------------|------------|
| `projects` | `models/project.py` | `db/query/project_queries.py` |
| `users` | `models/user.py` | `db/query/user_queries.py` |
| `project_complete_details` (XDR) | `models/project.py` | `db/query/project_queries.py` |
| `autotag_configure` | `models/autotag.py` | `db/query/autotag_config_queries.py` |
| `analytics_presence_audits` | `models/analytics_presence.py` | `db/query/analytics_presence_queries.py` |
| `analytics_presence_scenarios` | `models/analytics_presence.py` | `db/query/analytics_presence_queries.py` |
| `deploy_requests` | `models/deploy.py` | `db/query/deploy_request_queries.py` |
| `audit_schedules` | `models/audit.py` | `db/query/audit_queries.py` |
| `tracking_blueprints` | `models/tracking_blueprint.py` | `db/query/tracking_blueprint_queries.py` |
| `heal_interaction_mappings` | `models/heal_interaction.py` | `db/query/heal_interaction_config_queries.py` |
| `audit_interaction_filter_*` | `models/audit_interaction_filter.py` | `db/query/audit_interaction_filter_queries.py` |
| `activity_logs` | `models/activity.py` | `db/query/activity_queries.py` |
| API request/response DTOs | `models/*_schemas.py` | — |

### 15.5 Constants

| Domain | Target |
|--------|--------|
| Audit filters, taxonomy | `core/constants/audit_filter.py` |
| Heal scenarios, gap codes | `core/constants/heal.py` |
| Deploy statuses | `core/constants/deploy.py` |
| Quick scan | `core/constants/quick_scan.py` |
| Tracking / blueprint | `core/constants/tracking.py` |
| AEP / Adobe | `core/constants/adobe_aep.py` |
| Autotag configure keys | `core/constants/autotag.py` |
| User-facing messages | `core/constants/messages.py` |
| Barrel export | `core/constants/__init__.py` |

### 15.6 Browser & shared engines

| Concept | Target file |
|---------|-------------|
| Playwright audit browser | `core/browser/audit_browser.py` |
| Audit browser pool | `core/browser/pool.py` |
| Quick-scan browser pool | `core/quick_scan/browser_pool.py` |
| Beacon store / hooks | `core/audit/beacon_store.py`, `data_layer_hook.py` |
| Analytics presence helpers | `core/audit/presence.py` |

---

## 16. AS-IS → TO-BE File Migration Map

Primary moves for **failsafe** migration. Step 1: move only. After each move, leave a **compat shim** at the old import path until Step 2 completes.

### 16.1 Backend root → target

| AS-IS (root) | TO-BE |
|--------------|-------|
| `jwt_auth.py` | `middleware/jwt_auth.py` |
| `auth.py` | `middleware/auth.py` |
| `websocket_auth.py` | `middleware/websocket_auth.py` |
| `database.py` | shim → `db/engine.py` (already) |
| `validation_endpoints.py` | `controllers/validation_controller.py` |
| `websocket_manager.py` | `core/realtime/websocket_manager.py` |
| `autotag_main.py` | split → `core/deploy/orchestrator.py` + `core/platform/{launch,gtm,aep_websdk}/` |
| `xrapper_module.py` | `core/validate/xrapper.py` |
| `schemas.py` | split → `models/*_schemas.py` |
| `admin.py` | `controllers/base_controller.py` or `core/governance/admin.py` |
| `analytics_service.py` | `core/audit/presence.py` or delete if duplicate |
| `core_services.py` | `core/validate/datalayer_checker.py`, `contract_checker.py` |
| `data_layer.py` | `db/query/` or delete |
| `file_manager.py` | `util/file_manager.py` |
| `logging_config.py` | `monitoring/logging_config.py` |
| `response_logger.py` | `middleware/decorators.py` or delete |
| `env_defaults.py` | keep at root (bootstrap only) or `util/env_defaults.py` |

### 16.2 `routers/` → `controllers/`

| AS-IS router | TO-BE controller |
|--------------|------------------|
| `routers/base_routes.py` | `controllers/base_controller.py` (merge) |
| `routers/autotag_routes.py` | `controllers/autotag_controller.py` |
| `routers/quick_scan_routes.py` | `controllers/quick_scan_controller.py` |
| `routers/adobe_aep_routes.py` | `controllers/adobe_aep_controller.py` |
| `routers/audit_interaction_filter_routes.py` | `controllers/audit_interaction_filter_controller.py` |
| `routers/deploy_request_routes.py` | `controllers/deploy_request_controller.py` |
| `routers/diagnosis_routes.py` | `controllers/diagnosis_controller.py` |
| `routers/heal_interaction_routes.py` | `controllers/heal_interaction_controller.py` |
| `routers/mapping_routes.py` | `controllers/mapping_controller.py` |
| `routers/tracking_blueprint_routes.py` | `controllers/tracking_blueprint_controller.py` |
| `routers/websocket_routes.py` | `controllers/websocket_controller.py` |

### 16.3 `core/` top-level files → subfolders

| AS-IS `core/*.py` | TO-BE |
|-------------------|-------|
| `comprehensive_audit_service.py` | `core/audit/orchestrator.py` |
| `advanced_analytics_audit_engine.py` | `core/audit/engines/launch.py` (+ split GTM portions to `gtm.py`) |
| `aep_websdk_audit_engine.py` | `core/audit/engines/aep.py` |
| `adobe_*.py` (reactor, rollback, preflight, …) | `core/platform/launch/` |
| `gtm_*.py` | `core/platform/gtm/` |
| `aep_*.py`, `websdk_*.py` | `core/platform/aep_websdk/` |
| `cta_tracking_engine.py`, `form_tracking_engine.py`, `scroll_depth_analyzer.py` | `core/interaction/` |
| `tracking_contract_*.py`, `tracking_blueprint_*.py` | `core/contract/` |
| `goal_generator.py`, `goal_generator_from_observed.py` | `core/contract/goal_generator.py` |
| `deploy_*.py` (except platform-specific) | `core/deploy/` or `core/governance/` |
| `adobe_rollback_service.py`, `gtm_rollback_service.py` | `core/rollback/` → delegate to platform |
| `aep_heal_orchestrator.py` + `aep_heal_*.py` | `core/heal/aep/` |
| `launch_auto_heal/` (entire tree) | `core/heal/launch/` |
| `audit_pipeline/` | `core/audit/pipeline/` |
| `interaction_probes/` | `core/interaction/probes/` |
| `interaction_discovery/` | `core/interaction/discovery/` |
| `quick_scan/` | `core/quick_scan/` (keep) |
| `constants/` | `core/constants/` (keep) |
| `runtime_proof_runner.py` | `core/proof/runner.py` |
| `playwright_audit_browser.py`, `audit_browser_pool.py` | `core/browser/` |
| `exceptions.py`, `exception_handlers.py` | `middleware/` |
| `structured_logging.py` | `monitoring/structured_logging.py` |

### 16.4 `services/` mirror → `core/`

Every `services/<path>` has a twin under `core/<path>` today via `util/module_mirror.py`.

| Action | Detail |
|--------|--------|
| 1 | Stop new imports from `services.*` |
| 2 | Point all imports to `core.*` |
| 3 | Delete `services/` tree (Step 1 end) |
| 4 | Delete `util/module_mirror.py` |

**Do not merge diverged forks blindly.** Diff `services/advanced_analytics_audit_engine.py` vs `core/advanced_analytics_audit_engine.py` before delete; keep canonical version in `core/audit/engines/`.

### 16.5 `repositories/` → `db/query/`

| AS-IS repository | TO-BE query module |
|------------------|-------------------|
| `repositories/autotag_config_repository.py` | `db/query/autotag_config_queries.py` (exists) |
| `repositories/heal_interaction_config_repository.py` | `db/query/heal_interaction_config_queries.py` (exists) |
| `repositories/audit_interaction_filter_repository.py` | `db/query/audit_interaction_filter_queries.py` (exists) |
| `repositories/tracking_blueprint_repository.py` | `db/query/tracking_blueprint_queries.py` (exists) |

### 16.6 `migrations/` → `db/migration/`

`db/migration/` already contains copies of `migrations/*.py`. **Single source:** `db/migration/`. Remove `migrations/` after Step 1 shim period.

### 16.7 Static data

| AS-IS | TO-BE |
|-------|-------|
| `data/audit_interaction_registry.json` | `core/constants/audit_interaction_registry.json` or load via `core/contract/blueprint/registry.py` |

---

## 17. Code Style Guidelines

Apply during **Step 3** (and when touching files in Steps 1–2 only for import/move hygiene).

| Rule | Detail |
|------|--------|
| Minimal edits in Step 1 | Move only; no logic changes |
| No try-catch | Exceptions → `middleware/exception_handlers.py` |
| No comments | Do not add; remove when cleaning in Step 3 |
| No imports inside functions | Module top only |
| No prints/logs in functions | `middleware/decorators.py` on orchestrator entrypoints — prefer decorators |
| No nested functions | Lift to module level |
| Remove dead code | Step 3 only |
| No unnecessary validation | Pydantic on API boundary only |
| Controllers stay thin | Logic belongs in `core/` |

---

**Decorator opportunity:** audit start, heal start, deploy configure, rollback — wrap with `@middleware.decorators.instrument` instead of inline logging in the function body.

---

## Summary

The logically correct architecture for TrueMeasure is:

1. **One product lifecycle** — same stages for every platform  
2. **One platform registry** — plugins for Launch, GTM, AEP (and future vendors)  
3. **One shared interaction engine** — probe the page once, validate signals per platform  
4. **One heal orchestrator** — plan → deploy → publish → prove → rollback  
5. **One manifest model** — honest rollback including updated entities  
6. **One job tier** — audits and deploys as durable work, not API threads (future)  
7. **Honest platform labeling** — AEP heal is Web SDK on Tags; GTM heal is container-only  
8. **One backend package layout** — §2–§3; no `services/`; `*Service` renamed per §5  
9. **Three-step migration** — move → refactor with interfaces → fix without API/DB breakage (§7)

This is **not** "one mega-engine for all vendors." It is **one orchestration model** with **platform-specific plugins** that use each vendor's APIs the way those APIs are designed to be used.

**Proof files today:** `core/runtime_proof_runner.py`, `core/launch_auto_heal/core/proof_*`, `core/aep_heal_proof_*.py` (§6.2).  
**Goals files today:** `controllers/base_controller.py`, `controllers/audit_interaction_filter_controller.py` (§6.1).  
**XDR / contract files today:** `controllers/base_controller.py`, `core/goal_generator*.py`, `core/tracking_*` (§6.1b).

---

*Related documents:*  
- [Complete Product Understanding](./TrueMeasure-Complete-Understanding.md)  
- [Technical Architecture Review (AS-IS)](./Technical-Architecture-Review.md)  
- [Executive Brief](./TrueMeasure-Architecture-Executive-Brief.md)  
- [Implementation Plan](./Target-Logical-Architecture-Implementation-Plan.md)
