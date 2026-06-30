# Hover — Performance

**Filter key:** `hover`  
**Engine:** `interaction_probes/hover_probe.py`  
**Gate:** `GATE_HOVER_PROBE`  

---

## Current behavior

- Runs on `self.page` after CTA/form/scroll (sequential)
- **Independent DOM scan:**

```14:17:backend/services/interaction_probes/hover_probe.py
HOVER_SELECTOR = (
    "a[href]:not([href^='javascript:']), button, [role='button'], "
    "[role='link'], input[type='submit'], input[type='button']"
)
```

- Max **3** probes (`MAX_HOVER_PROBES = 3`)
- Failures logged at `logger.debug` only

Orchestrated sequentially in `interaction_probes/runner.py` after phone, dropdown, location, click-to-top.

---

## Cost drivers

1. Full `locator.count()` over broad selector set
2. Sequential execution after scroll (adds wall-clock)
3. Overlap with button collector selectors

---

## Improvements

| # | Improvement | Doc |
|---|-------------|-----|
| 1 | Consume hover candidates from shared inventory | [02-single-discovery-inventory](../02-single-discovery-inventory.md) |
| 2 | Run parallel with phone probes (read-only hover first) | [04-parallelize-tasks](../04-parallelize-tasks.md) |
| 3 | Structured failure logging | [10-error-logging](../10-error-logging.md) |

---

## Expected impact

**Low–medium** per URL (capped at 3 probes). Main win is avoiding duplicate DOM traversal and enabling parallel probe phase.
