# Pending — STEP 2 (Refactor & Interfaces)

> **Source:** [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md) Phases 2.0–2.8  
> **Status snapshot:** ~**100%** complete (2026-07-13)  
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
| 2.8 Renames (F.3) | Done | Validate/GTM aliases + `LaunchHealOrchestrator` |
| 2.8 Shim removal | Done | `core/*.py` only `__init__.py`; `database.py` kept |
| 2.2 Registry audit | Done | Launch/GTM/AEP `*AuditAdapter` + orchestrator `create_engine` |
| 2.2 Publish | Done (Option B) | Publish stays inside heal; `plugin.publish` stub documented |
| 2.2 Deploy / Scan | Done | `*DeployClient` + `*ScanDetector` wired in registry |
| Launch `deploy_client` | Done | Adobe*Service extracted; controller imports |
| Proof defaults | Done | Separate endpoint / opt-in; not inline by default |

---

## Priority order

1. ~~Finish **2.8 renames + shim removal**~~ — **done**
2. ~~Wire **registry audit / publish** slots~~ — **done** (audit wired; publish Option B)
3. ~~Complete remaining **F.3 class aliases**~~ — **done**
4. ~~`deploy_client` / scan detectors in registry~~ — **done**

---

## P1 — Phase 2.8: Renames

| Old | New | Module | Status |
|-----|-----|--------|--------|
| `ComprehensiveAuditService` | `AuditOrchestrator` | `audit/orchestrator.py` | [x] |
| `QuickAnalyticsScanService` | `QuickScanOrchestrator` | `quick_scan/` | [x] |
| `AutotagService` | `DeployOrchestrator` | `deploy/orchestrator.py` | [x] |
| `AnalyticsPresenceService` | `AuditPresence` | `audit/presence.py` | [x] |
| `TrackingBlueprintRegistry` / Service | `BlueprintRegistry` | `contract/blueprint/models.py` | [x] |
| `ExactValidationService` | `ContractChecker` | `validate/contract_checker.py` | [x] |
| `AsyncDataLayerService` | `DataLayerChecker` | `validate/datalayer_checker.py` | [x] |
| `GtmDataLayerService` | `GtmDataLayerReader` | `platform/gtm/data_layer.py` | [x] |
| `GtmValidationService` | Prefer `GtmProofDriver` naming | `platform/gtm/proof_driver.py` | [x] Heal/registry uses `GtmProofDriver` |
| `InteractionHealOrchestrator` | `LaunchHealOrchestrator` | `heal/launch/...` | [x] |
| `AdobeAuthService` | `LaunchAuthClient` | `platform/launch/auth_client.py` | [x] |

### Tasks

- [x] Add aliases (`ContractChecker`, `DataLayerChecker`, `GtmDataLayerReader`)
- [x] Export new names from package `__init__.py` where applicable
- [x] Update **new** call sites to preferred names; keep old names for one release
- [x] Extend `tests/test_architecture_aliases.py`
- [x] Optional: `LaunchHealOrchestrator = InteractionHealOrchestrator`

---

## P1 — Phase 2.8: Shim removal

- [x] Root `admin` / `analytics_service` moved (Step 1)
- [x] Leftover `core/*` shims deleted
- [x] Keep `database.py` → `db.engine`
- [x] Keep `run_migration.py` delegate

---

## P1 — Phase 2.2: Registry slots

| Slot | Wired? | Notes |
|------|--------|-------|
| `heal` | Yes | Launch / GTM / AEP executors |
| `proof` | Yes | Platform proof drivers |
| `rollback` | Yes | Platform rollback executors |
| `audit` | Yes | `*AuditAdapter` + `create_engine` |
| `scan` | Yes | `LaunchScanDetector` / `GtmScanDetector` / `AepScanDetector` |
| `deploy` | Yes | `LaunchDeployClient` / `GtmDeployClient` / `AepDeployClient` |
| `publish` | Option B | Stub — publish inside heal executors |

### Tasks — Audit / Publish / Deploy / Scan

- [x] Wire `plugin.audit` adapters; orchestrator uses `create_engine`
- [x] Publish Option B documented
- [x] `IDeployClient` wired for all three platforms
- [x] `IScanDetector` wired (AEP uses shared `aep_websdk_present`)

---

## P2 — Launch deploy client extraction

- [x] `LaunchAuthClient` / `AdobeAuthService` in `platform/launch/auth_client.py`
- [x] Remaining `Adobe*Service` classes moved to `core/platform/launch/deploy_client.py`
- [x] Controller imports from new path
- [x] Registered as `plugin.deploy` (`LaunchDeployClient`)

### Acceptance

- Controller thinner by service classes only (`~1185` lines vs `~2345`)
- Same HTTP responses
- `pytest tests/test_launch_auth_client.py tests/test_launch_deploy_client.py`

---

## P2 — HealOrchestrator proof defaults

**Decision (documented 2026-07-13):** proof stays **opt-in / separate endpoint**, not inline after heal by default.

- `proof: True` in capabilities = driver **available**
- `/aep/trigger-implementation` keeps `skip_proof=True`
- Proof via `/aep/heal-runtime-proof` or `run_proof` / `auto_verify`
- Reason: post-publish propagation delay can false-FAIL and trigger bad rollbacks

### Tasks

- [x] Decide default: separate endpoint / opt-in (not inline)
- [x] Align capabilities docs with actual default behavior
- [x] Regression test: `tests/test_heal_orchestrator.py::test_proof_defaults_to_off_unless_opt_in`

---

## Step 2 complete criteria (re-check)

- [x] `PlatformRegistry` resolves all three platforms  
- [x] `HealOrchestrator` is sole heal entry from controllers  
- [x] Interfaces exist; concretes delegate  
- [x] **No compat shims left** (except `database.py`)  
- [x] Registry audit/deploy/scan real; publish Option B  
- [x] Validate / GTM rename aliases  
- [x] API contract unchanged (OpenAPI loads — 310 routes)  
- [x] Deploy client extract + proof-default decision  
- [ ] Smoke §9.2 fully signed off operationally (ops / deferred)

---

## Related docs

- [pending-step1.md](./pending-step1.md) — root cleanup, Goals, jobs  
- [pending-deferred.md](./pending-deferred.md) — deploy split, fat controllers, pytest failures  
- [pending.md](./pending.md) — overall index  
