# 11 — Smarter Scroll Analysis

**Priority:** P1 (with browser reuse)  
**Status:** Audit path reuses page; GTM forces reload; standalone CLI still launches browser  

---

## Current state

### Audit engine path (good)

```5795:5795:backend/services/advanced_analytics_audit_engine.py
            results = await run_scroll_depth_analysis(self.page, url, self.audit_logger, audit_mode=mode)
```

Uses existing page. May navigate first:

```5770:5784:backend/services/advanced_analytics_audit_engine.py
            force_fresh_scroll_navigation = self.audit_type == "gtm"
            if force_fresh_scroll_navigation or (... url mismatch ...):
                await self.page.goto(url, ...)
```

GTM always reloads before scroll because CTA/form may leave page in state that blocks one-shot scroll tags.

### Standalone CLI (legacy)

```757:760:backend/services/scroll_depth_analyzer.py
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(...)
```

Not used by audit engine — safe to deprecate for pool/reuse work.

### Scroll sequence cost

`_perform_scroll_sequence()` scrolls 5 milestones with 2s sleep each ≈ **10s minimum** wait time per URL.

---

## Improvements

| Improvement | When |
|-------------|------|
| Reuse audit page (done) | Already in audit path |
| Isolated context instead of reload | When CTA corrupts state but same browser OK |
| Reduce milestone sleeps | After profiling — adaptive wait on beacon capture |
| Skip reload if page URL unchanged and scroll baseline clean | Non-GTM audits |
| Share beacon listeners from main page | Avoid re-registering route handlers |

---

## GTM-specific

Comment in GTM branch explains reload rationale:

```925:926:backend/services/advanced_analytics_audit_engine.py
                # Snapshot initial navigation hits only — scroll analysis reloads the page
                # and would otherwise produce a second page_view on the same URL.
```

Any scroll optimization for GTM must preserve single `page_view` semantics.

---

## Related

- [01-browser-reuse.md](./01-browser-reuse.md)
- [by-interaction/scroll-depth.md](./by-interaction/scroll-depth.md)
