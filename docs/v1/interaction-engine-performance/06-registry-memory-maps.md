# 06 — Registry Lookups as Memory Maps

**Priority:** P3  
**Status:** Mostly implemented — verify hot paths  

---

## Current implementation

`AuditInteractionFilters` loads registry/DB into dicts at construction:

| Map | Lookup key | Method |
|-----|------------|--------|
| `link_kind_filter_key` | `tel`, `whatsapp`, … | O(1) |
| `interaction_kind_filter_key` | `hover`, … | O(1) |
| `placement_filter_key` | `hero_banner`, … | O(1) |
| `scenario_filter_key` | exact `scenario_id` | O(1) |
| `scenario_filter_key_prefix` | prefix match | O(n) prefixes |

```318:327:backend/services/audit_interaction_filter_mappings.py
        if sid in self.scenario_filter_key:
            return self.scenario_filter_key[sid]
        for prefix, key in sorted(
            self.scenario_filter_key_prefix.items(),
            key=lambda item: len(item[0]),
            reverse=True,
        ):
            if sid.startswith(prefix):
                return key
```

Prefix loop is O(number of prefixes) — typically < 20.

---

## Verify / improve

1. **Audit hot paths** — grep for loops over `filter_keys` list on request path; replace with dict.
2. **Build trie for prefixes** — only if prefix count exceeds ~50.
3. **Session singleton** — ensure one `AuditInteractionFilters` instance per audit, not per scenario.
4. **Precompute** `Dict[scenario_id, filter_key]` at audit start from registry snapshot.

---

## Not needed yet

Full selector-pattern → filter_key map unless classification cache ([05](./05-classification-cache.md)) shows repeated expensive resolution.

---

## Related

- [05-classification-cache.md](./05-classification-cache.md)
- `backend/tests/test_audit_interaction_filter_config.py`
