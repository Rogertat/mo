# Interaction Heal Profiles

Config-driven profiles for the seven coarse Adobe Launch heal buckets.

## Resolution flow

```
heal row (scenario_id, category)
    → scenario_registry.derive_interaction_type()
    → coarse bucket (e.g. Click)
    → interaction_profiles.json
    → InteractionHealProfile
```

## Buckets

| Folder | Coarse bucket | Proof driver | Notes |
|--------|---------------|--------------|-------|
| `page_load/` | Page Load | `page_load` | Infrastructure + pageload metrics |
| `click/` | Click | `click` | CTA, nav, overlay, selection |
| `scroll/` | Scroll | `scroll` | All scroll subtypes |
| `search/` | Search | `search` | Internal search |
| `form/` | Form | `form` | Form phases via `form_phase_triggers` |
| `hover/` | Hover | `hover` | Hover + gesture taxonomy |
| `video/` | Video | `video` | Media interactions |

## Config

Edit `config/interaction_profiles.json` — never hardcode bucket behavior in orchestrator code.

## API

```python
from services.launch_auto_heal.interactions import get_profile_for_row

profile = get_profile_for_row({"scenario_id": "scroll_depth_tracking"})
# profile.coarse_bucket == "Scroll"
# profile.proof_driver_key == "scroll"
```

## Phase 4 — proof drivers

| proof_driver_key | Interaction script |
|------------------|-------------------|
| `page_load` | Page reload |
| `click` | Click CTA / placement selector |
| `scroll` | Scroll depth thresholds |
| `search` | Search input + submit |
| `form` | Form focus or submit (phase-aware) |
| `hover` | Mouseover target |
| `video` | Play button / video element |

All 71 filter keys inherit the driver for their coarse bucket. Subtype-specific
behavior comes from `expected_contract` and `element_context`, not per-key profiles.

Spec: `docs/spec/launch_auto_heal/runtime_proof.json`
