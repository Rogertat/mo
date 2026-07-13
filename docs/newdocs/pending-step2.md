# Pending — STEP 2 (Refactor & Interfaces)

> **Source:** [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md) Phases 2.0–2.8  
> **Status snapshot:** ~**85%** complete (2026-07-13)  
> **Index:** [pending.md](./pending.md)

Global rule still applies: wrap and delegate; do not rewrite function bodies inside executors; no API/DB break.

---

## What is already done (do not redo)

| Phase | Status | Evidence |
|-------|--------|----------|
| 2.0 `ids.py` | Done | `launch` / `gtm` / `aep_websdk` + aliases |
| 2.1 `interfaces.py` | Done | All 7 Protocols |
| 2.3 Launch wrappers | Done | `LaunchHealExecutor`, `LaunchProofDriver`, `LaunchRollback` |
| 2.4 GTM extract | Done | `GtmHealExecutor`, rollback, proof driver |
| 2.5 AEP wrappers | Done | `AepHealExecutor` + registry |
| 2.6 `HealOrchestrator` | Done | Controllers call `start_heal` for GTM/Adobe/AEP |
| 2.7 Rollback + proof loop | Done | `RollbackOrchestrator`; proof when `run_proof` / `auto_verify` |

---

## Priority order

1. Finish **2.8 renames + shim removal** (plan gate overstated as complete)  
2. Wire **registry audit / publish** slots (or document honest “publish inside heal”)  
3. Complete remaining **F.3 class aliases**  
4. Optional: `deploy_client` / scan detectors in registry  

---

## P1 — Phase 2.8: Renames incomplete

**Plan rename table (Appendix F.3)** — checkboxes = still TODO:

| Old | New | Module | Status |
|-----|-----|--------|--------|
| `ComprehensiveAuditService` | `AuditOrchestrator` | `audit/orchestrator.py` | [x] Alias exists |
| `QuickAnalyticsScanService` | `QuickScanOrchestrator` | `quick_scan/` | [x] Alias exists |
| `AutotagService` | `DeployOrchestrator` | `deploy/orchestrator.py` | [x] Alias exists |
| `AnalyticsPresenceService` | `AuditPresence` | `audit/presence.py` | [x] Alias exists |
| `TrackingBlueprintRegistry` / Service | `BlueprintRegistry` | `contract/blueprint/models.py` | [x] Alias exists |
| `ExactValidationService` | `ContractChecker` | `validate/contract_checker.py` | [ ] **Missing** |
| `AsyncDataLayerService` | `DataLayerChecker` | `validate/datalayer_checker.py` | [ ] **Missing** |
| `GtmDataLayerService` | `GtmDataLayerReader` | `platform/gtm/data_layer.py` | [ ] **Missing** |
| `GtmValidationService` | Prefer `GtmProofDriver` naming | `platform/gtm/proof_driver.py` | [ ] Align names / aliases |
| `InteractionHealOrchestrator` | `LaunchHealOrchestrator` (optional) | `heal/launch/...` | [ ] Optional doc alias |
| `AdobeAuthService` | `LaunchAuthClient` | `platform/launch/auth_client.py` | [x] Done (`AdobeAuthService` alias kept) |

### Tasks

- [ ] Add aliases:
  ```python
  # validate/contract_checker.py
  ContractChecker = ExactValidationService

  # validate/datalayer_checker.py
  DataLayerChecker = AsyncDataLayerService

  # platform/gtm/data_layer.py
  GtmDataLayerReader = GtmDataLayerService
  ```
- [ ] Export new names from package `__init__.py` where applicable
- [ ] Update **new** call sites to preferred names; keep old names for one release
- [ ] Extend `tests/test_architecture_aliases.py` for validate + GTM aliases
- [ ] Optional: `LaunchHealOrchestrator = InteractionHealOrchestrator`

### Acceptance

```bash
pytest tests/test_architecture_aliases.py tests/test_core_services.py -q
python -c "from main import app"
```

---

## P1 — Phase 2.8: Shim removal (plan gate NOT met)

Plan Step 2 COMPLETE CRITERIA claimed: *“No compat shims left (except `database.py` if still needed).”*  
**Reality:** many shims remain.

### Delete after imports flipped to canonical paths

**Root / entry**

- [ ] Confirm no callers need root `admin` / `analytics_service` after Step 1 moves (see [pending-step1.md](./pending-step1.md))

**`core/` leftover shims**

- [ ] `core/exceptions.py`
- [ ] `core/exception_handlers.py`
- [ ] `core/structured_logging.py`
- [ ] `core/url_protocol.py`
- [ ] `core/quick_scan_status_manager.py`

**Keep intentionally**

- [x] `database.py` → `db.engine` (allowed)
- [x] `run_migration.py` delegate (allowed)

### Procedure (from plan §2.4)

1. `rg` old import  
2. Update callers  
3. Delete shim when zero hits  
4. Full pytest  

### Acceptance

```bash
# Zero shim re-export files under core/*.py except __init__.py (ideal)
# database.py may remain
python -c "from main import app"
pytest tests/ -q --tb=line
```

---

## P1 — Phase 2.2: Registry slots still stubs

**File:** `backend/core/platform/registry.py`

Today, for all three platforms:

| Slot | Wired? | Notes |
|------|--------|-------|
| `heal` | Yes | Launch / GTM / AEP executors |
| `proof` | Yes | Platform proof drivers |
| `rollback` | Yes | Platform rollback executors |
| `audit` | **No** | `_NotImplementedAuditAdapter` |
| `scan` | **No** | `_NotImplementedScanDetector` |
| `deploy` | **No** | `_NotImplementedDeployClient` |
| `publish` | **No** | `_NotImplementedPublishService` |

Also: `core/audit/orchestrator.py` resolves `PlatformRegistry` then still selects engines with **if/else** (fallback meant to be removed in 2.8).

### Tasks — Audit

- [ ] Wire `plugin.audit` to real adapters:
  - Launch → `core/platform/launch/audit_adapter.py` (re-exports `engines/launch`)
  - GTM → `core/platform/gtm/audit_adapter.py`
  - AEP → `core/platform/aep_websdk/audit_adapter.py`
- [ ] Implement thin `IAuditAdapter.run(...)` wrappers that call existing engine entrypoints
- [ ] Switch `AuditOrchestrator` to prefer `plugin.audit.run` (or engine class from plugin)
- [ ] Remove dead if/else fallback only when tests green

### Tasks — Publish

Choose one approach and document it:

**Option A (preferred by plan):**  
- [ ] Add `platform/launch/publish.py` and `platform/gtm/publish.py` (AEP already has `publish.py`)
- [ ] Register as `plugin.publish`
- [ ] Have `HealOrchestrator` call publish when executor did not already publish

**Option B (honest capabilities):**  
- [ ] Keep publish inside heal executors
- [ ] Document that `IPublishService` is N/A until greenfield split
- [ ] Do not claim `plugin.publish` is production-ready

### Tasks — Deploy / Scan (lower priority)

- [ ] `IDeployClient` → extract configure clients (`LaunchAuthClient` / GTM OAuth / AEP tags) into registry `deploy` slot
- [ ] `IScanDetector` → wire `quick_scan/detection.py` / `aep_websdk/scan_detector.py`

### Acceptance

```bash
pytest tests/test_platform_registry.py tests/test_multi_platform_audit_parallel.py -q
# Registry.get("launch"|"gtm"|"aep_websdk").audit is not NotImplemented
```

---

## P2 — Launch deploy client extraction

**Plan:** Appendix D — `Adobe*Service` from `adobe_aep_controller.py` → `platform/launch/deploy_client.py`

### Current state

- [x] `LaunchAuthClient` / `AdobeAuthService` in `platform/launch/auth_client.py`
- [ ] Remaining Adobe property / extension / configure services still live in fat `adobe_aep_controller.py` (~2.2k lines)

### Tasks

- [ ] Identify remaining `Adobe*Service` classes in controller
- [ ] Move to `core/platform/launch/deploy_client.py` (copy-paste, no logic rewrite)
- [ ] Controller imports from new path
- [ ] Optionally register as `plugin.deploy`

### Acceptance

- Controller thinner by service classes only
- Same HTTP responses
- `pytest tests/test_launch_auth_client.py` (+ any adobe configure tests)

---

## P2 — HealOrchestrator proof defaults (correctness note)

Not a missing file, but Step 2/3 wiring nuance:

- Capabilities claim `proof: True` for AEP/GTM
- `/aep/trigger-implementation` currently passes `skip_proof=True` / `skip_publish_proof=True`
- Proof available via `/aep/heal-runtime-proof` or when `run_proof` / `auto_verify` set

### Tasks (product decision)

- [ ] Decide default: inline proof after heal vs separate endpoint only
- [ ] Align capabilities docs / UI labeling with actual default behavior
- [ ] If inline is required: flip defaults and add regression test

---

## Step 2 complete criteria (re-check)

- [x] `PlatformRegistry` resolves all three platforms  
- [x] `HealOrchestrator` is sole heal entry from controllers  
- [x] Interfaces exist; concretes delegate  
- [ ] **No compat shims left** (except `database.py`) — **NOT MET**  
- [ ] Registry audit/publish real (or explicitly deferred with docs) — **NOT MET**  
- [ ] Validate / GTM rename aliases — **NOT MET**  
- [x] API contract unchanged (OpenAPI loads)  
- [ ] Smoke §9.2 fully signed off operationally  

---

## Related docs

- [pending-step1.md](./pending-step1.md) — root cleanup, Goals, jobs  
- [pending-deferred.md](./pending-deferred.md) — deploy split, fat controllers, pytest failures  
- [pending.md](./pending.md) — overall index  
