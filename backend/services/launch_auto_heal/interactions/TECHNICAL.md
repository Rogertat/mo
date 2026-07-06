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

Spec: `docs/spec/launch_auto_heal/interaction_registry.json`
