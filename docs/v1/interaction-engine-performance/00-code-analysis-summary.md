# Code Analysis Summary — Interaction Engine Performance

**Version:** 1.1.0  
**Date:** 2026-06-28  
**Source:** Static review of `backend/services/` audit pipeline  

---

## 1. Overall assessment

The architecture is **well organized for correctness**:

- Orchestration in `AdvancedAnalyticsAuditEngine` / `AepWebSdkAuditEngine`
- Scope gating via `InteractionScopeRunner`
- Discovery collectors + classifier in `interaction_discovery/`
- Probes in `interaction_probes/`
- Prescriptive comparison separated from probes

The largest gaps are **performance and observability**, not logic correctness.

---

## 2. Browser lifecycle (verified in code)

### Per-URL audit flow

```text
ComprehensiveAuditService
    └── launches ONE shared Chromium for multi-URL batches
        └── AdvancedAnalyticsAuditEngine(browser=shared)
                └── new_audit_browser_context() per URL  ✓ isolated context
```

`comprehensive_audit_service.py` already shares one browser across URLs in a batch. Each URL still gets its own stealth context — correct for isolation.

### Within a single URL audit

| Module | Browser source | Separate launch? |
|--------|----------------|------------------|
| Main audit (`_initialize_browser`) | Own or shared browser + context | Only if no shared browser passed |
| GTM CTA (`_run_gtm_cta_checks`) | `self.page` | **No** — reuses main page |
| Form (`run_form_tracking_analysis`) | `self.page` passed in | **No** |
| Scroll (`run_scroll_depth_analysis`) | `self.page` passed in | **No** (audit path) |
| Probes (hover, phone, etc.) | `self.page` | **No** |
| **Adobe Launch CTA** (`run_cta_tracking_analysis`) | `run_parallel_analysis` → `worker()` | **Yes — each worker launches Chromium** |
| Standalone scroll CLI (`ScrollDepthAnalyzer.analyze_scroll`) | Own `async_playwright()` | **Yes** (not used by audit engine) |
| Form engine `__main__` / standalone | Own browser | **Yes** (dev only) |

**Key finding:** The Adobe Launch CTA path is the main duplicate-browser offender. GTM, form, scroll (audit path), and probes already share the main page.

CTA worker launch (each of `NUM_WORKERS` workers):

```605:624:backend/services/cta_tracking_engine.py
    async with async_playwright() as p:
        launch_options = {
            'headless': True,
            'args': [
                '--ignore-certificate-errors',
                ...
            ]
        }
        ...
        browser = await p.chromium.launch(**launch_options)
        context = await browser.new_context(...)
```

Audit engine calls this via:

```5676:5683:backend/services/advanced_analytics_audit_engine.py
            cta_results = await run_cta_tracking_analysis(
                url,
                self.audit_logger,
                self.audit_session_id,
                include_nav_ctas=include_nav_ctas,
                ...
            )
```

Which always delegates to `run_parallel_analysis()` — never to `run_cta_tracking_analysis_with_page()`.

AEP Web SDK already has a page-reuse path: `run_cta_tracking_analysis_with_page()`.

---

## 3. DOM discovery duplication

### Discovery engine (runs once when enabled)

```106:127:backend/services/interaction_discovery/discovery_engine.py
async def discover_interactions_on_page(...):
    candidates.extend(await collect_link_candidates(...))
    candidates.extend(await collect_button_candidates(...))
    candidates.extend(await collect_form_candidates(...))
    candidates.extend(await collect_search_candidates(...))
```

**But** discovery is gated by `discovery_mode`:

```23:24:backend/services/interaction_discovery/engine_hooks.py
    if discovery_mode == "off":
        return []
```

Default is `"off"`. When off, engines still query the DOM independently.

### Independent DOM queries (always run when scoped)

| Engine | Selector / query | File |
|--------|------------------|------|
| Adobe CTA workers | `get_comprehensive_button_info()` per worker | `cta_tracking_engine.py` |
| GTM CTA | Broad locator: `button, a[href], [role='button'], …` | `advanced_analytics_audit_engine.py` ~2196 |
| Hover probe | `HOVER_SELECTOR` — links, buttons, roles | `hover_probe.py` |
| Phone probe | `a[href^="tel:"], a[href*="tel:"]` | `phone_whatsapp_probe.py` |
| WhatsApp probe | wa.me / whatsapp scheme selectors | `phone_whatsapp_probe.py` |
| Form engine | Form locators on passed page | `form_tracking_engine.py` |
| Internal search | Search input patterns | `internal_search_probe.py` |

Hover probe example — own DOM scan:

```40:41:backend/services/interaction_probes/hover_probe.py
    locator = page.locator(HOVER_SELECTOR)
    total = await locator.count()
```

Phone probe example:

```99:100:backend/services/interaction_probes/phone_whatsapp_probe.py
        tel_links = await _visible_link_candidates(page, 'a[href^="tel:"], a[href*="tel:"]', ...)
```

---

## 4. Sequential orchestration (verified)

Adobe Launch path in `run_comprehensive_audit()`:

```text
_initialize_browser
  → _detect_adobe_analytics
  → _run_interaction_discovery        (if discovery_mode ≠ off)
  → _run_cta_tracking_analysis        (await — separate browsers)
  → _run_form_tracking_analysis       (await — shared page)
  → _run_scroll_depth_analysis        (await — shared page, may reload)
  → _run_interaction_probes           (await — sequential probes inside runner)
  → _run_internal_search_probe        (await)
  → _run_404_tracking_analysis        (await — base URL only)
```

GTM path order: discovery → infrastructure → **form → CTA → scroll** → probes → search.

No `asyncio.gather` between CTA, hover, phone, or scroll.

---

## 5. Classification hot path

`AuditInteractionFilters.resolve_filter_key()` uses dict lookups — already O(1) for most rules:

```300:328:backend/services/audit_interaction_filter_mappings.py
        if link_kind and link_kind in self.link_kind_filter_key:
            return self.link_kind_filter_key[link_kind]
        ...
        if sid in self.scenario_filter_key:
            return self.scenario_filter_key[sid]
        for prefix, key in sorted(self.scenario_filter_key_prefix.items(), ...):
```

Called repeatedly via `apply_interaction_filter_keys()` at end of audit and per scenario during scoring — **no selector-level session cache** exists.

Prefix scan is O(n) over prefix count (small n today).

---

## 6. Timing / observability gap

`audit_workflow_timing.py` tracks **workflow-level** stages only:

- `audit` (entire URL run)
- `diagnosis`
- `auto_heal`

There is **no per-engine timing** (discovery, CTA, scroll, hover, phone) inside `AdvancedAnalyticsAuditEngine`.

---

## 7. Data model fragmentation

Discovery produces `DiscoveredInteraction`:

```9:19:backend/services/interaction_discovery/models.py
@dataclass
class DiscoveredInteraction:
    discovery_id: str
    page_url: str
    interaction_filter_key: Optional[str]
    ...
    tracking_contract: Optional[Dict[str, Any]] = None
```

Audit engines produce **scenario dicts** with different shapes per engine. No shared `Interaction` object carries `expected` / `observed` / `result` through the full pipeline.

---

## 8. Priority matrix (from code evidence)

| Rank | Issue | Evidence | Est. impact |
|------|-------|----------|-------------|
| 1 | Adobe CTA spawns N browsers | `cta_tracking_engine.worker()` | **High** — seconds per worker |
| 2 | DOM scanned 3–5× per URL | CTA + hover + phone + optional discovery | **High** — scales with element count |
| 3 | Sequential engine chain | `run_comprehensive_audit` await order | **Medium** — wall-clock |
| 4 | No per-stage metrics | Missing in audit engine | **Blocks optimization** |
| 5 | Discovery off by default | `engine_hooks.py` | Inventory unused by probes |
| 6 | GTM scroll forced reload | `_run_scroll_depth_analysis` `force_fresh_scroll_navigation` | **Medium** for GTM only |

---

## 9. What already works well

| Pattern | Where |
|---------|-------|
| Shared browser across URL batch | `comprehensive_audit_service.py` |
| Per-URL isolated context | `new_audit_browser_context()` |
| Form uses passed page | `run_form_tracking_analysis(url, page, ...)` |
| Scroll audit path uses passed page | `run_scroll_depth_analysis(page, url, ...)` |
| GTM CTA uses main page | `_run_gtm_cta_checks` |
| AEP CTA page-reuse API exists | `run_cta_tracking_analysis_with_page()` |
| Registry dict lookups | `audit_interaction_filter_mappings.py` |
| Quick Scan browser pool | `quick_scan/browser_pool.py` |

---

## 10. Next steps

1. Add per-stage timing ([09-performance-metrics.md](./09-performance-metrics.md))
2. Route Adobe Launch CTA through shared browser/context ([01-browser-reuse.md](./01-browser-reuse.md))
3. Run collectors once; feed probes from inventory ([02-single-discovery-inventory.md](./02-single-discovery-inventory.md))
4. Parallelize hover + phone after inventory is built ([04-parallelize-tasks.md](./04-parallelize-tasks.md))
