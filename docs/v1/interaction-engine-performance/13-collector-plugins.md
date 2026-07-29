# 13 — Plugin Collector Architecture

**Priority:** P2  
**Status:** Four collectors hard-coded in `discovery_engine.py`  

---

## Current state

```121:127:backend/services/interaction_discovery/discovery_engine.py
    candidates.extend(await collect_link_candidates(...))
    candidates.extend(await collect_button_candidates(...))
    candidates.extend(await collect_form_candidates(...))
    candidates.extend(await collect_search_candidates(...))
```

Adding `video_collector` or `carousel_collector` requires editing orchestrator + new file + tests.

---

## Target

```python
class InteractionCollector(Protocol):
    name: str
    async def collect(self, page, *, page_url: str, project_config) -> List[RawInteractionCandidate]: ...

COLLECTOR_REGISTRY: Dict[str, InteractionCollector] = {
    "link": LinkCollector(),
    "button": ButtonCollector(),
    "form": FormCollector(),
    "search": SearchCollector(),
}

async def discover_interactions_on_page(...):
    for collector in _collectors_for_scope(interaction_scope):
        candidates.extend(await collector.collect(page, ...))
```

Registry rows in DB could enable/disable collectors per project.

---

## Adding a new interaction type

1. Implement `VideoCollector` in `collectors/video_collector.py`
2. Register in `COLLECTOR_REGISTRY`
3. Add taxonomy + filter key in registry DB
4. Add probe/audit stage — no change to `discovery_engine.py` loop

---

## Related

- [02-single-discovery-inventory.md](./02-single-discovery-inventory.md)
- [by-interaction/discovery-collectors.md](./by-interaction/discovery-collectors.md)
