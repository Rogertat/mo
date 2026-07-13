# Launch Auto-Heal Package

Adobe Launch Auto-Heal logic lives under `services/launch_auto_heal/`.

## Phase 1 (done)

| New path | Former path |
|----------|-------------|
| `core/history.py` | `adobe_heal_history.py` |
| `core/impact.py` | `adobe_heal_impact.py` |
| `core/contract_bridge.py` | `adobe_heal_contract.py` |
| `core/metrics_matcher.py` | `adobe_heal_metrics.py` |
| `core/scenario_registry.py` | `adobe_heal_scenario_registry.py` |
| `core/validation_logging.py` | `adobe_heal_validation_logging.py` |
| `core/deploy_plan.py` | `adobe_heal_plan.py` |
| `core/runtime_proof.py` | `adobe_heal_runtime_proof.py` |
| `core/gap_resolver.py` | `heal_gap_resolver.py` |
| `orchestrator/interaction_heal_orchestrator.py` | `interaction_heal_orchestrator.py` |

Old import paths still work via thin shims at the former locations.

## Phase 2 (done)

- `interactions/` — config-driven profiles per coarse heal bucket
- `interactions/registry.py` — `get_profile_for_row()`
- Orchestrator resolves and logs profile per row

See `interactions/TECHNICAL.md` and `docs/spec/launch_auto_heal/interaction_registry.json`.

## Phase 3 (done)

- `deploy/` — Reactor heal operations extracted from `autotag_main.py`
  - `manifest.py` — deploy manifest helpers
  - `data_elements.py` — heal-aware data element upsert
  - `rules.py` — heal-aware rule upsert + Send Beacon verification
  - `library_publish.py` — staging/dev/prod library publish
  - `rollback.py` — manifest-driven rollback publish
  - `verification.py` — pre-publish readiness checks
  - `deploy_orchestrator.py` — heal context prep + library publish step

`AutotagService` methods delegate to `deploy/*`; `execute_implementation` uses `deploy_orchestrator`.

Spec: `docs/spec/launch_auto_heal/deploy.json`.

## Phase 4 (done)

- `core/proof_drivers/` — per-bucket Playwright interaction scripts (7 keys)
- `core/proof_evidence.py` — correlation eVar + event matching on `/b/ss/` beacons
- `core/proof_runner_bridge.py` — `ProfileProofDriver` wired into orchestrator
- `runtime_proof.py` delegates `_perform_interaction` to driver registry

Orchestrator defaults to `ProfileProofDriver` when no custom driver is injected.

Spec: `docs/spec/launch_auto_heal/runtime_proof.json`.

## Phase 5 (done)

- All imports migrated to `services.launch_auto_heal.*`
- Removed `adobe_heal_*.py`, `heal_gap_resolver.py`, `interaction_heal_orchestrator.py` shims
- Updated `docs/tracking-discovery/08-Program-Structure-and-File-Map.md`
- Per-bucket integration tests: `tests/test_launch_auto_heal_bucket_integration.py`

## Architecture plan

See `docs/Launch-Auto-Heal-Modular-Architecture-Plan.md`.
