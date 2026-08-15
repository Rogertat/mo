# 01 — Browser Reuse

**Priority:** P1 · Highest runtime impact  
**Status:** Partial — GTM/form/scroll/probes reuse page; Adobe Launch CTA does not  

---

## Current state (from code)

```text
Per URL audit
    ├── Main engine     → browser + context (shared across batch optional)
    ├── GTM CTA         → self.page                    ✓
    ├── Form            → self.page                    ✓
    ├── Scroll (audit)  → self.page                    ✓
    ├── Probes          → self.page                    ✓
    └── Adobe Launch CTA → run_parallel_analysis()
                              └── worker × N → NEW Chromium each  ✗
```

Adobe Launch CTA integration:

```5676:5683:backend/services/advanced_analytics_audit_engine.py
            cta_results = await run_cta_tracking_analysis(
                url,
                self.audit_logger,
                self.audit_session_id,
                include_nav_ctas=include_nav_ctas,
                ...
            )
```

Each worker in `cta_tracking_engine.py` runs `async with async_playwright()` and launches its own Chromium (lines 605–624).

Standalone scroll CLI (`ScrollDepthAnalyzer.analyze_scroll`) also launches a browser (lines 757–760) — **not used** by the audit engine, which calls `run_scroll_depth_analysis(page, ...)`.

---

## Target architecture

```text
Browser (one process per URL audit, or pooled across audits)
    └── Context A — main page (discovery, probes, form)
    └── Context B — CTA isolation (navigation/popup safe)
    └── Context C — scroll (optional; only if CTA corrupts scroll state)
Close browser once
```

Use **contexts**, not new browser processes, when isolation is needed.

---

## Recommended changes

| File | Change |
|------|--------|
| `cta_tracking_engine.py` | Add `run_cta_tracking_analysis_with_context(browser, context, ...)`; workers reuse browser, create context only if needed |
| `advanced_analytics_audit_engine.py` | Pass `self.browser` / `self.context` to CTA; prefer `run_cta_tracking_analysis_with_page` pattern from AEP |
| `scroll_depth_analyzer.py` | Deprecate standalone `analyze_scroll()` browser launch; document audit path only |
| `comprehensive_audit_service.py` | Already shares browser — ensure CTA receives it |

### AEP precedent

`run_cta_tracking_analysis_with_page()` (line 1289) clicks buttons on an existing page and listens for Edge `/interact` — no extra browser. Adobe Launch should follow the same pattern where click isolation allows.

---

## Caution

- CTA clicks may navigate away or open popups — GTM already handles restore via `_restore_original_page()`.
- Parallel CTA workers exist for proxy rotation — when proxies disabled, a **single shared context** is sufficient.
- Do not share one page between concurrent click engines — use separate contexts within one browser.

---

## Success criteria

- One Chromium process per URL audit (or pool checkout)
- CTA no longer calls `async_playwright().start()` inside workers when audit engine provides browser
- Measurable reduction in URL audit wall-clock (target: 30–50% when CTA scoped)

---

## Related

- [07-browser-resource-pool.md](./07-browser-resource-pool.md)
- [by-interaction/cta-click.md](./by-interaction/cta-click.md)
