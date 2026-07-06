# Launch Auto-Heal Package

Adobe Launch Auto-Heal logic lives under `services/launch_auto_heal/`.

## Phase 1 (current)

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

## Phase 2 (current)

- `interactions/` — config-driven profiles per coarse heal bucket
- `interactions/registry.py` — `get_profile_for_row()`
- Orchestrator resolves and logs profile per row

See `interactions/TECHNICAL.md` and `docs/spec/launch_auto_heal/interaction_registry.json`.

## Architecture plan

See `docs/Launch-Auto-Heal-Modular-Architecture-Plan.md`.
