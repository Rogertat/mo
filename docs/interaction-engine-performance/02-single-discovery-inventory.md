# 02 — Single Discovery → Shared Inventory

**Priority:** P1  
**Status:** Discovery exists but gated; engines re-query DOM independently  

---

## Current state

Discovery runs collectors once **only when** `discovery_mode` is `inventory_only` or `prescriptive`:

```23:24:backend/services/interaction_discovery/engine_hooks.py
    if discovery_mode == "off":
        return []
```

When off (default), each engine finds elements on its own:

```text
CTA (Adobe)     → get_comprehensive_button_info() per worker
GTM CTA         → page.locator("button, a[href], …")
Hover probe     → page.locator(HOVER_SELECTOR)
Phone probe     → page.locator('a[href^="tel:"]')
WhatsApp probe  → wa.me / whatsapp selectors
Form engine     → form locators on page
```

Collectors already exist and share logic with probes:

| Collector | File | Overlaps with |
|-----------|------|---------------|
| `collect_button_candidates` | `button_collector.py` | CTA, hover |
| `collect_link_candidates` | `link_collector.py` | Phone, WhatsApp, CTA links |
| `collect_form_candidates` | `form_collector.py` | Form engine |
| `collect_search_candidates` | `search_collector.py` | Internal search probe |

---

## Target flow

```text
Page loaded
    ↓
Discovery (always when any interaction gate enabled — internal flag)
    ↓
Interaction Inventory (by interaction_filter_key)
    ↓
CTA      ← filter inventory: cta, logo_home, hero_banner, …
Hover    ← filter: hover candidates / buttons + links
Phone    ← filter: link_kind=tel
WhatsApp ← filter: link_kind=whatsapp
Form     ← filter: subtype=form
Search   ← filter: subtype=search
```

Probes receive `List[DiscoveredInteraction]` — no `page.locator()` for inventory.

---

## Recommended changes

| File | Change |
|------|--------|
| `engine_hooks.py` | Add `run_internal_inventory()` when any interaction gate enabled, even if `discovery_mode=off` |
| `advanced_analytics_audit_engine.py` | Store `self._interaction_inventory`; pass to CTA/probes |
| `hover_probe.py` | Accept optional `candidates: List[DiscoveredInteraction]` |
| `phone_whatsapp_probe.py` | Filter inventory by `link_kind` instead of DOM query |
| `cta_tracking_engine.py` | Optional seed from inventory selectors |

### Scope filtering

Reuse existing `filter_discoveries_by_scope()` in `discovery_engine.py` so scoped audits only build relevant inventory.

---

## Expected savings

- One DOM traversal per collector type vs 3–5 full scans
- Classification runs once per element in `classify_interaction()` instead of at scenario emit time only

---

## Related

- [03-shared-interaction-model.md](./03-shared-interaction-model.md)
- [by-interaction/discovery-collectors.md](./by-interaction/discovery-collectors.md)
