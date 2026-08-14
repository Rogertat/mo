# 14 — Discovery Graph (Not Flat List)

**Priority:** P3  
**Status:** `discovered_interactions[]` flat list per page  

---

## Current state

Discovery returns:

```python
List[DiscoveredInteraction]  # flat, ordered by collection
```

`element_metadata` may include `placement_id` but no hierarchical structure.

Healing and reporting lose page-region context (header vs footer vs hero).

---

## Target structure

```json
{
  "discovery_graph": {
    "regions": {
      "header_nav": {
        "interactions": ["abc123", "def456"],
        "children": {
          "logo_home": ["abc123"],
          "menu": ["def456"]
        }
      },
      "hero_banner": {
        "interactions": ["ghi789"]
      },
      "footer": {
        "interactions": ["jkl012"]
      }
    }
  },
  "discovered_interactions": [ ... flat list for API compat ... ]
}
```

Built during discovery using `cta_placement.py` region detection.

---

## Benefits

- Healing suggests fixes in context ("footer phone link missing beacon")
- UI can render page map
- Matches taxonomy `placement_id` / category keys

---

## Implementation

| File | Change |
|------|--------|
| `discovery_engine.py` | After collect, assign `region_path[]` per candidate |
| `models.py` | Add optional `region_path: List[str]` on `DiscoveredInteraction` |
| `technical_details` | Persist `discovery_graph` alongside flat list |

Backward compatible — flat list remains source for existing API.

---

## Related

- [03-shared-interaction-model.md](./03-shared-interaction-model.md)
- [tracking-discovery/02-Interaction-Discovery-Engine.md](../tracking-discovery/02-Interaction-Discovery-Engine.md)
