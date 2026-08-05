# Discovery Collectors — Performance

**Package:** `backend/services/interaction_discovery/`  
**Orchestrator:** `discovery_engine.py`  

---

## Current behavior

Four hard-coded collectors run sequentially:

```121:127:backend/services/interaction_discovery/discovery_engine.py
    candidates.extend(await collect_link_candidates(...))
    candidates.extend(await collect_button_candidates(...))
    candidates.extend(await collect_form_candidates(...))
    candidates.extend(await collect_search_candidates(...))
```

Then `classify_interaction()` per candidate → `DiscoveredInteraction`.

**Gated by** `discovery_mode`:

| Mode | Behavior |
|------|----------|
| `off` | Skipped — engines query DOM themselves |
| `inventory_only` | Collect + classify, no prescriptive contracts required |
| `prescriptive` | Collect + classify + `generate_contract()` |

---

## Cost drivers

1. Four sequential `page.evaluate` / locator passes
2. Classification per candidate (DB/registry lookups)
3. Contract generation in prescriptive mode
4. **Unused by probes when mode=off** — wasted opportunity

---

## Improvements

| # | Improvement | Doc |
|---|-------------|-----|
| 1 | Internal inventory even when `discovery_mode=off` | [02-single-discovery-inventory](../02-single-discovery-inventory.md) |
| 2 | Parallel collector execution (`asyncio.gather`) | [04-parallelize-tasks](../04-parallelize-tasks.md) |
| 3 | Plugin registry for new collectors | [13-collector-plugins](../13-collector-plugins.md) |
| 4 | Classification cache | [05-classification-cache](../05-classification-cache.md) |
| 5 | Region graph for placement | [14-discovery-graph](../14-discovery-graph.md) |

---

## Collector overlap map

| Collector | Feeds |
|-----------|-------|
| `link_collector` | Phone, WhatsApp, CTA links |
| `button_collector` | CTA, hover |
| `form_collector` | Form engine |
| `search_collector` | Internal search probe |

One discovery pass replaces **4+ independent probe queries**.

---

## Expected impact

**Medium** when enabled. **Critical** as foundation for [02-single-discovery-inventory](../02-single-discovery-inventory.md) — run once, consume everywhere.
