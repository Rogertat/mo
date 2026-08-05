# Internal Search — Performance

**Filter key:** `search`  
**Engine:** `interaction_probes/internal_search_probe.py`  

---

## Current behavior

- Runs on `self.page` after scroll and interaction probes
- Gated by `internal_search_enabled(scope_runner)`
- Discovers search inputs via DOM patterns (similar to `collect_search_candidates()`)

When `discovery_mode` enabled, search collector may already inventory search boxes.

---

## Cost drivers

1. Late sequential position in audit chain
2. Duplicate search input discovery
3. Typing + submit simulation latency

---

## Improvements

| # | Improvement | Doc |
|---|-------------|-----|
| 1 | Use search entries from shared inventory | [02-single-discovery-inventory](../02-single-discovery-inventory.md) |
| 2 | Run parallel with non-mutating probes if search uses isolated context | [04-parallelize-tasks](../04-parallelize-tasks.md) |
| 3 | Collector plugin for search | [13-collector-plugins](../13-collector-plugins.md) |

---

## Expected impact

**Low** — typically one search box per page. Main benefit is pipeline consistency via inventory.
