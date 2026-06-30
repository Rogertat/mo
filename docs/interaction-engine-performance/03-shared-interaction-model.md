# 03 — Shared Interaction Model

**Priority:** P2  
**Status:** `DiscoveredInteraction` exists; audit engines emit unrelated scenario dicts  

---

## Current fragmentation

**Discovery model** (`interaction_discovery/models.py`):

```python
@dataclass
class DiscoveredInteraction:
    discovery_id: str
    interaction_filter_key: Optional[str]
    element: Dict[str, Any]
    tracking_contract: Optional[Dict[str, Any]]  # prescriptive only
```

**CTA engine** returns `cta_scenarios[]` with fields like `scenario_id`, `status`, `details`, `button_text`.

**Probes** return scenario dicts via `evaluate_probe_interaction()`.

**Prescriptive** enriches scenarios inline — no round-trip through a shared object.

Conversions happen at:

- `apply_interaction_filter_keys()` — end of audit
- Excel/UI export — scenario row shape
- Heal — reads scenario rows, not discovery IDs consistently

---

## Target model

```python
@dataclass
class Interaction:
    id: str                      # discovery_id
    selector: str
    page_url: str
    category: str                # taxonomy_category_key
    subtype: str                 # interaction_filter_key
    element: Dict[str, Any]
    element_metadata: Dict[str, Any]
    placement: Optional[str]
    expected: Optional[Dict]     # tracking contract
    observed: Optional[Dict]     # beacons, dataLayer, GA4 hits
    result: Optional[str]        # PASS / FAIL / WARN / ORPHAN
    gap_code: Optional[str]
    timing_ms: Optional[int]
    audit_stage: Optional[str]   # cta | hover | scroll | ...
```

Pipeline:

```text
Discovery  → Interaction (expected filled)
Audit      → Interaction (observed filled)
Compare    → Interaction (result, gap_code)
Persist    → scenario row = Interaction.to_scenario_dict()
Heal       → Interaction.id links to discovery + contract
```

---

## Implementation approach

1. Extend `DiscoveredInteraction` → `Interaction` in `models.py`
2. Add `InteractionSessionInventory` on audit engine (dict by `id`)
3. Each engine updates inventory entries instead of appending raw dicts
4. `to_scenario_dict()` only at API/DB boundary — backward compatible

---

## Benefits

- No duplicate field mapping between discovery and probes
- Healing gets stable `discovery_id` + placement context
- Per-interaction timing attaches to one object

---

## Related

- [02-single-discovery-inventory.md](./02-single-discovery-inventory.md)
- [14-discovery-graph.md](./14-discovery-graph.md)
