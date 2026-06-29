# Phone / WhatsApp — Performance

**Filter keys:** `click_phone`, `click_whatsapp`  
**Engine:** `interaction_probes/phone_whatsapp_probe.py`  

---

## Current behavior

- Reuses `self.page`
- **Independent DOM queries:**

```python
# Phone
'a[href^="tel:"], a[href*="tel:"]'
# WhatsApp — wa.me, whatsapp: schemes (via probe_config)
```

- Max **3** links per kind (`MAX_LINK_PROBES_PER_KIND = 3`)
- Uses `resolve_link_kind()` from `link_utils.py` — same as link collector

Link collector already finds tel/whatsapp links during discovery (when enabled).

---

## Cost drivers

1. Duplicate tel/whatsapp DOM scan vs `collect_link_candidates()`
2. Sequential with other probes in `runner.py`
3. Click may trigger dialer handlers (short timeout — 3000ms)

---

## Improvements

| # | Improvement | Doc |
|---|-------------|-----|
| 1 | Filter inventory by `link_kind` in metadata | [02-single-discovery-inventory](../02-single-discovery-inventory.md) |
| 2 | `asyncio.gather` phone + whatsapp + hover | [04-parallelize-tasks](../04-parallelize-tasks.md) |
| 3 | Link collector plugin reuse | [13-collector-plugins](../13-collector-plugins.md) |

---

## Expected impact

**Low** per URL (max 6 clicks). High value from inventory sharing when discovery runs for all links on large footers.
