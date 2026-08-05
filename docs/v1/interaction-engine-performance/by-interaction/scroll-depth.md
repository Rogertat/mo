# Scroll Depth — Performance

**Filter key:** `scroll`  
**Engine:** `scroll_depth_analyzer.py` → `run_scroll_depth_analysis()`  

---

## Current behavior

### Audit path (production)

Uses existing Playwright page:

```5795:5795:backend/services/advanced_analytics_audit_engine.py
            results = await run_scroll_depth_analysis(self.page, url, self.audit_logger, audit_mode=mode)
```

**GTM:** always `goto()` reload before scroll (`force_fresh_scroll_navigation = True`).

**Scroll sequence:** 5 milestones (25%, 50%, 75%, 90%, 100%) with **~2s sleep each** ≈ 10s+ fixed wait.

### Standalone CLI

`ScrollDepthAnalyzer.analyze_scroll()` launches its own browser — not used in audits.

---

## Cost drivers

1. Fixed 10s+ scroll milestone waits
2. GTM page reload after CTA/form
3. Network route interception re-registered on page
4. `networkidle` waits on navigation

---

## Improvements

| # | Improvement | Doc |
|---|-------------|-----|
| 1 | Already reuses page in audit — keep | [11-smarter-scroll](../11-smarter-scroll.md) |
| 2 | Adaptive wait until scroll beacon captured vs fixed sleep | [11-smarter-scroll](../11-smarter-scroll.md) |
| 3 | Isolated context instead of full reload (GTM — careful with page_view) | [01-browser-reuse](../01-browser-reuse.md) |
| 4 | Run scroll in parallel on separate context while probes run | [04-parallelize-tasks](../04-parallelize-tasks.md) |

---

## Expected impact

**High** — often second-largest stage (~22% hypothetical). Milestone sleep reduction is lowest-risk win after profiling.

---

## Platform notes

| Mode | Pass criteria |
|------|---------------|
| Adobe Launch | `/b/ss/` scroll beacons |
| AEP Web SDK | Edge interact scroll events |
| GTM | GA4 scroll milestones |
