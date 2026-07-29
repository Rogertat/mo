# Form — Performance

**Filter key:** `form`  
**Engine:** `form_tracking_engine.py` → `run_form_tracking_analysis(url, page, ...)`  

---

## Current behavior

**Already optimized for browser reuse:**

```5735:5741:backend/services/advanced_analytics_audit_engine.py
            form_results = await run_form_tracking_analysis(
                url,
                self.page,
                self.audit_logger,
                prescriptive_mode=prescriptive_mode,
                platform=platform,
            )
```

- Navigates to URL only if page mismatch
- Listens for beacon requests on existing page
- Runs **after CTA** on Adobe path (before scroll)

Standalone `form_tracking_engine` `__main__` launches own browser — dev only.

---

## Cost drivers

1. Form field interaction + submit simulation
2. Sequential position in audit chain
3. Duplicate form discovery if collectors not shared

---

## Improvements

| # | Improvement | Doc |
|---|-------------|-----|
| 1 | Seed forms from `collect_form_candidates()` inventory | [02-single-discovery-inventory](../02-single-discovery-inventory.md) |
| 2 | Consider running before CTA when page has no navigation risk | [04-parallelize-tasks](../04-parallelize-tasks.md) |
| 3 | Per-stage timing | [09-performance-metrics](../09-performance-metrics.md) |

---

## Expected impact

**Low–medium** — browser reuse already in place. Inventory sharing reduces duplicate form locators.
