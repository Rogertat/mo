# CTA / Button Click — Performance

**Filter keys:** `cta`, `logo_home`, `hero_banner`, …  
**Engines:** `cta_tracking_engine.py`, `_run_gtm_cta_checks()`  

---

## Current behavior

| Audit type | Browser | DOM query |
|------------|---------|-----------|
| **Adobe Launch** | **New Chromium per worker** via `run_parallel_analysis()` | `get_comprehensive_button_info()` each worker |
| **GTM** | Reuses `self.page` | Broad locator in `_run_gtm_cta_checks` |
| **AEP Web SDK** | `run_cta_tracking_analysis_with_page(page)` | Same page |

Adobe path is the **largest performance bottleneck** in the interaction pipeline.

```1020:1027:backend/services/cta_tracking_engine.py
        results = await run_parallel_analysis(
            url,
            proxies,
            audit_session_id,
            ...
        )
```

Timeout: `CTA_ANALYSIS_TIMEOUT_SECONDS` on audit engine (wrapped in `asyncio.wait_for`).

---

## Cost drivers

1. Multiple browser launches (workers × Chromium startup)
2. Full page reload per worker iteration
3. Duplicate button discovery vs hover/GTM paths
4. Proxy rotation overhead when enabled

---

## Improvements (priority order)

| # | Improvement | Doc |
|---|-------------|-----|
| 1 | Route Launch CTA through shared browser/context | [01-browser-reuse](../01-browser-reuse.md) |
| 2 | Seed click targets from discovery inventory | [02-single-discovery-inventory](../02-single-discovery-inventory.md) |
| 3 | Per-stage timing to confirm CTA % | [09-performance-metrics](../09-performance-metrics.md) |
| 4 | Use AEP `run_cta_tracking_analysis_with_page` pattern for Launch | [01-browser-reuse](../01-browser-reuse.md) |

---

## Safe optimizations

- When web proxy disabled: **single worker** on shared context (no parallel browsers)
- Cap max CTAs (GTM already tracks `actually_clicked` vs skipped)
- Reuse GTM `_restore_original_page()` pattern for Launch shared-page mode

---

## Do not change

- Prescriptive enrichment logic
- Nav CTA gating (`include_nav_ctas` on base URL only)
- Fail-closed when zero tracking evidence
