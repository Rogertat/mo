# 05 — Cache Classification Results

**Priority:** P3  
**Status:** `resolve_filter_key()` called per scenario; no selector-level cache  

---

## Current behavior

`AuditInteractionFilters.resolve_filter_key()` in `audit_interaction_filter_mappings.py` performs dict lookups — fast per call, but invoked many times:

- `apply_interaction_filter_keys()` — every scenario at audit end
- `audit_interaction_taxonomy.py` — per scenario enrichment
- `audit_weighted_scoring.py` — scoring pass
- `classifier.py` — per discovery candidate

For a page with 50 CTAs + 20 links, classification logic may run 70+ times with overlapping metadata.

---

## Target

```text
cache_key = f"{page_url}|{selector}|{link_kind}|{placement_id}|{tag}"
    → hit: return cached interaction_filter_key
    → miss: resolve_filter_key() → store in LRU (per URL session)
```

Session-scoped cache on `AdvancedAnalyticsAuditEngine`:

```python
self._classification_cache: Dict[str, Optional[str]] = {}
```

---

## Implementation

| File | Change |
|------|--------|
| `classifier.py` | Wrap `classify_interaction()` with cache |
| `audit_interaction_taxonomy.py` | Check cache before `resolve_filter_key()` |
| `discovery_engine.py` | Cache at `candidates_to_discoveries()` time |

Cache invalidation: clear per URL in `run_comprehensive_audit()` start.

---

## Expected impact

Low–medium today (dict lookups are cheap). High when:

- Prefix rules grow
- DB-backed rules added per request
- Discovery inventory runs for 500+ elements

---

## Related

- [06-registry-memory-maps.md](./06-registry-memory-maps.md)
