# 04 — Parallelize Independent Tasks

**Priority:** P2  
**Status:** Fully sequential await chain in `run_comprehensive_audit()`  

---

## Current sequencing

**Adobe Launch** (`advanced_analytics_audit_engine.py` ~1211–1270):

```text
discovery → CTA → form → scroll → probes → search → 404
```

**GTM** (~934–1006):

```text
discovery → infrastructure → form → CTA → scroll → probes → search
```

Each step `await`s the previous. Probes inside `run_interaction_probes()` are also sequential (phone → dropdown → location → click-to-top → hover).

---

## Target

```text
Discovery (must finish first)
    ↓
┌─────────────┬─────────────┬─────────────┐
│ Hover       │ Phone       │ WhatsApp    │  asyncio.gather — separate contexts OR read-only hover
└─────────────┴─────────────┴─────────────┘
    ↓
CTA (may navigate — needs isolated context or runs after non-mutating probes)
    ↓
Form (same page — after CTA restore or before CTA)
    ↓
Scroll (reloads page for GTM — run last or isolated context)
    ↓
Merge scenario_results
```

---

## Dependency matrix

| Task | Safe to parallelize with | Blocked by |
|------|--------------------------|------------|
| Hover | Phone, WhatsApp (if no shared click) | Same page concurrent hover+click |
| Phone | WhatsApp | — |
| CTA | — (mutates page) | Concurrent use of same page |
| Scroll | Probes on **different context** | Same page after CTA navigation |
| Form | — | Page state after CTA |

### Recommended first parallelization

After shared inventory exists:

```python
hover_task = run_hover_probe(page, candidates=inventory.hover)
phone_task = run_phone_whatsapp_probes(page, candidates=inventory.tel_whatsapp)
probe_results = await asyncio.gather(hover_task, phone_task)
```

Only if probes use inventory locators and phone clicks are serialized within its probe.

---

## Code touchpoints

| File | Change |
|------|--------|
| `advanced_analytics_audit_engine.py` | Extract `_run_audit_phase_parallel()` |
| `aep_websdk_audit_engine.py` | Same pattern |
| `interaction_probes/runner.py` | Optional `asyncio.gather` for phone + hover when safe |

---

## Caution

- GTM forces fresh navigation before scroll (`force_fresh_scroll_navigation = True`) — scroll should stay after CTA/form.
- Do not parallelize CTA with anything on the same Playwright page.

---

## Related

- [01-browser-reuse.md](./01-browser-reuse.md)
- [02-single-discovery-inventory.md](./02-single-discovery-inventory.md)
