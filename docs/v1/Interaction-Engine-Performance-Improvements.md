# Interaction Engine — Performance & Scalability Improvements

**Version:** 1.1.0  
**Date:** 2026-06-28  
**Audience:** Backend architects and engineers  
**Related:** [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) · [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) · [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md)

> **Detailed docs:** Each improvement and interaction type has a dedicated code-backed guide in [interaction-engine-performance/](./interaction-engine-performance/README.md).

---

## 1. Executive summary

The interaction audit architecture is **well organized** for correctness and extension:

- Clear separation: orchestration · discovery · CTA engine · probes · scroll analyzer · prescriptive comparison  
- Scope gating via `InteractionScopeRunner`  
- Registry-driven taxonomy and classification  
- Platform-specific audit shells (Launch, GTM, AEP)

The largest opportunities are **performance and scalability**, not correctness.

### Priority order (recommended)

| Priority | Improvement | Impact |
|----------|-------------|--------|
| **P0** | Profile before optimizing — per-stage timing | Know where time is spent |
| **P1** | Reuse Playwright browser / contexts | Highest runtime savings |
| **P1** | Single interaction inventory — engines consume discovery | Less duplicate DOM work |
| **P2** | Parallelize independent engines | Shorter wall-clock per URL |
| **P2** | Unified `Interaction` model across pipeline | Less conversion, easier heal |
| **P3** | Classification cache · registry memory maps · browser pool · event bus · discovery graph | Incremental gains at scale |

---

## 2. Current architecture (as implemented)

Documented in [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md).  
**Code review (2026-06-28):** [interaction-engine-performance/00-code-analysis-summary.md](./interaction-engine-performance/00-code-analysis-summary.md)

```text
Per URL (AdvancedAnalyticsAuditEngine)
    │
    ├── Browser A — main audit context (page_load, discovery, probes, form, scroll audit path)
    │      comprehensive_audit_service may share ONE browser across URL batch ✓
    │
    ├── Browser B — Adobe Launch CTA ONLY (cta_tracking_engine.run_parallel_analysis)
    │      each worker: async_playwright() + chromium.launch()  ✗
    │      GTM CTA + AEP CTA reuse self.page ✓
    │
    ├── Scroll — audit path uses run_scroll_depth_analysis(page) ✓
    │      standalone ScrollDepthAnalyzer.analyze_scroll() still launches browser (CLI only)
    │
    └── Sequential order:
           infrastructure → discovery* → CTA → form → scroll → probes → search
           * discovery only when discovery_mode ≠ off (default: off)
```

### Known duplication today (verified in code)

| Issue | Where in code | Severity |
|-------|---------------|----------|
| Adobe Launch CTA spawns N browsers | `cta_tracking_engine.worker()` lines 605–624 | **High** |
| Repeated DOM queries when discovery off | CTA, `_run_gtm_cta_checks`, `hover_probe`, `phone_whatsapp_probe` | **High** |
| Sequential engines | `run_comprehensive_audit()` await chain (~1211–1270) | **Medium** |
| No per-stage timing | Missing in audit engine; only workflow-level in `audit_workflow_timing.py` | **Blocks optimization** |
| Repeated classification | `resolve_filter_key()` — dict lookups OK, no selector cache | **Low today** |
| Flat discovery list | `DiscoveredInteraction[]` — no page-region graph | **Low** |

---

## 3. Target architecture (data-flow pipeline)

Replace **engine-oriented** sequencing with an explicit **pipeline**:

```text
URL
  ↓
Rendered Page (single Playwright browser · shared context where safe)
  ↓
Discovery (collectors run once)
  ↓
Classification (cache by selector / discovery_id)
  ↓
Interaction Inventory (unified Interaction model)
  ↓
Audit Engines (CTA · hover · phone · scroll — read inventory, do not re-query DOM)
  ↓
Observed Events (beacons · dataLayer)
  ↓
Prescriptive Comparison
  ↓
Healing / reporting
```

```mermaid
flowchart TD
    URL[URL] --> PAGE[Rendered Page · shared browser]
    PAGE --> DISC[Discovery · collectors once]
    DISC --> INV[Interaction Inventory]
    INV --> PAR{Parallel audit tasks}
    PAR --> CTA[CTA audit]
    PAR --> HOVER[Hover audit]
    PAR --> PHONE[Phone / WhatsApp]
    PAR --> SCROLL[Scroll audit]
    CTA --> MERGE[Merge observed events]
    HOVER --> MERGE
    PHONE --> MERGE
    SCROLL --> MERGE
    MERGE --> COMP[Prescriptive compare]
    COMP --> OUT[Scenarios · heal · metrics]
```

---

## 4. Improvement catalog (15 items)

Each item: **current state** → **target** → **code touchpoints** → **priority**.

---

### 4.1 Browser reuse ⭐⭐⭐⭐⭐ (P1)

**Current**

```text
Audit Engine
    ├── CTA Engine      → Browser A (parallel workers)
    ├── Scroll Analyzer → Browser B (separate instance)
    └── Hover / Phone   → main engine page (Browser C context)
```

**Target**

```text
Browser (one per URL audit, or pooled across audits)
    └── Context 1 (or page pool)
           ├── Discovery
           ├── CTA (same context OR isolated context only if navigation breaks state)
           ├── Scroll (reuse page where practical)
           ├── Hover
           └── Phone
    Close browser once
```

**Why:** Each Chromium launch costs seconds (process start, GPU, network stack). Reuse is the single largest wall-clock win.

**Code touchpoints**

| File | Change |
|------|--------|
| `advanced_analytics_audit_engine.py` | Own browser lifecycle; pass `browser` / `context` to sub-modules |
| `cta_tracking_engine.py` | Accept optional shared `context`; stop spawning workers when safe |
| `scroll_depth_analyzer.py` | Accept existing `page` or `context` instead of `async_playwright()` internally |
| `quick_scan/browser_pool.py` | Reference pattern for pool (already exists) |

**Caution:** CTA engine reloads pages and may navigate away — use **separate context** within the same browser when isolation is required, not a new browser process.

---

### 4.2 Discovery runs once — shared inventory ⭐⭐⭐⭐⭐ (P1)

**Current**

```text
CTA Engine     → find buttons
Hover Probe    → find buttons again
Phone Probe    → find links again
(link_collector / button_collector only when discovery_mode ≠ off)
```

**Target**

```text
Discovery (always or when any interaction gate enabled)
    ↓
Interaction Inventory (by category/subtype)
    ↓
CTA / Hover / Phone consume inventory entries — no duplicate locators
```

**Code touchpoints**

| File | Change |
|------|--------|
| `interaction_discovery/discovery_engine.py` | Run before probes even when `discovery_mode=off` (internal inventory flag) |
| `interaction_probes/hover_probe.py` | Accept `List[DiscoveredInteraction]` filtered to hover candidates |
| `interaction_probes/phone_whatsapp_probe.py` | Filter inventory by `link_kind` tel/whatsapp |
| `cta_tracking_engine.py` | Optional: seed click targets from inventory |
| `advanced_analytics_audit_engine.py` | Orchestrate: discover → pass inventory to engines |

---

### 4.3 Shared Interaction model ⭐⭐⭐⭐⭐ (P2)

**Current:** Each engine builds its own dicts / scenario rows; conversions at prescriptive and heal boundaries.

**Target model**

```python
@dataclass
class Interaction:
    id: str                    # discovery_id or generated
    selector: str
    page_url: str
    category: str              # taxonomy_category_key
    subtype: str               # interaction_filter_key
    element: Dict[str, Any]
    element_metadata: Dict[str, Any]
    placement: Optional[str]
    expected: Optional[Dict]   # tracking contract (prescriptive)
    observed: Optional[Dict]   # beacons + dataLayer after audit
    result: Optional[str]      # PASS / FAIL / WARN
    gap_code: Optional[str]
    timing_ms: Optional[int]
```

**Pipeline:** Discovery → Audit → Prescriptive → Healing share **one** object; scenario rows are a **view** for API/UI.

**Code touchpoints:** Extend `interaction_discovery/models.py`; add `InteractionSessionInventory` holder on audit engine; map to scenario dict only at persist boundary.

---

### 4.4 Parallelize independent tasks ⭐⭐⭐⭐ (P2)

**Current (sequential):** See `advanced_analytics_audit_engine.run_comprehensive_audit()` — discovery → CTA → form → scroll → probes.

**Target**

```text
Discovery (must complete first)
    ↓
┌─────────────┬─────────────┬─────────────┐
│ CTA         │ Hover       │ Phone       │  asyncio.gather where no shared page mutation
└─────────────┴─────────────┴─────────────┘
    ↓
Scroll (may need clean page — run after or in isolated context)
    ↓
Merge scenario_results
```

**Dependencies**

| Task | Can parallelize with | Cannot parallelize with |
|------|----------------------|---------------------------|
| Hover, Phone | Each other | CTA on **same page** if clicks navigate |
| CTA workers | Already parallel internally | Main page state |
| Scroll | Probes on **separate context** | Same page after CTA navigation |
| Form | CTA | Same page if submit navigates |

**Code touchpoints:** `advanced_analytics_audit_engine.py`, `aep_websdk_audit_engine.py` — extract `_run_audit_phase_parallel()`.

---

### 4.5 Cache classification results ⭐⭐⭐⭐ (P3)

**Current:** `resolve_filter_key(scenario_id, element_metadata)` called repeatedly for similar elements.

**Target**

```text
cache_key = hash(selector + page_url + link_kind + placement_id)
    → hit: reuse interaction_filter_key
    → miss: resolve_filter_key() · store
```

**Code touchpoints:** `audit_interaction_filter_mappings.py` or wrapper in `classifier.py`; LRU per URL session.

---

### 4.6 Registry lookups as memory maps ⭐⭐⭐⭐ (P3)

**Current:** `AuditInteractionFilters` already loads DB/registry into dicts (`scenario_filter_key`, `link_kind_filter_key`, …).

**Verify / improve**

- Ensure **no linear scan** of `filter_keys` list on hot paths  
- Build `Dict[scenario_id, filter_key]` once at session start (already mostly done)  
- Add `Dict[selector_pattern, filter_key]` only if needed for cache layer

**Code touchpoints:** `audit_interaction_filter_service.py`, `audit_interaction_filter_mappings.py`.

---

### 4.7 Browser resource pool ⭐⭐⭐⭐ (P3)

**Current:** Each audit URL batch may launch multiple browsers; no cross-audit pool in comprehensive audit path.

**Target:** Reuse `quick_scan/browser_pool.py` pattern for comprehensive audit — pool of N Chromium instances, checkout/checkin context.

**Code touchpoints:** `comprehensive_audit_service._process_url_batch()`, new `audit/browser_pool.py` or extend `quick_scan/browser_pool.py`.

**When:** Multiple concurrent audits or multi-URL batches at scale.

---

### 4.8 Audit pipeline abstraction ⭐⭐⭐⭐ (P2)

**Current:** Engine-oriented methods on `AdvancedAnalyticsAuditEngine` (large class).

**Target:** Explicit pipeline stages with typed inputs/outputs:

```text
StageContext(url, page, scope_runner, discovery_mode, platform)
    → RenderStage
    → DiscoverStage
    → AuditStage(s)  # pluggable
    → CompareStage
    → EmitStage
```

**Benefit:** Easier testing, parallel stages, metrics hooks per stage.

**Code touchpoints:** New `services/audit_pipeline/` package; thin wrapper on existing engines initially.

---

### 4.9 Performance metrics ⭐⭐⭐⭐ (P0 — do first)

**Current:** Audit logs steps but no standardized per-stage timing summary.

**Target:** Every major stage emits:

```json
{
  "stage": "cta_tracking",
  "duration_ms": 4200,
  "url": "https://example.com/",
  "interaction_count": 12,
  "status": "completed"
}
```

Persist in `technical_details.stage_timings[]` and audit log; surface in UI for ops.

**Example breakdown (hypothetical — measure first)**

| Stage | Typical share |
|-------|----------------|
| CTA | ~55% |
| Scroll | ~22% |
| Discovery | ~10% |
| Hover | ~5% |
| DB / other | ~8% |

**Code touchpoints:** `audit_workflow_timing.py` (extend), each `_run_*` method, `AuditLogger`.

---

### 4.10 Better error logging ⭐⭐⭐⭐ (P2)

**Current:** Probe failures often log generic warnings; scenario row may only show `FAIL`.

**Target**

```text
Hover FAILED
  selector: #nav-a
  reason: Element detached from DOM
  retry: 2
  duration_ms: 420
  stack: (debug only)
```

**Code touchpoints:** `interaction_probes/probe_common.py`, `hover_probe.py`, `audit_logger.py` — structured failure payload on scenario row `details` / `element_metadata`.

---

### 4.11 Smarter scroll analysis ⭐⭐⭐ (P1 — with browser reuse)

**Current:** `scroll_depth_analyzer.py` opens its own browser and reloads the URL.

**Target**

- Reuse audit `page` when scroll can run on a **fresh context** in the same browser  
- Or pass session beacon state from main page to avoid full reload when milestones already captured  
- Keep isolated browser only when CTA navigation corrupts scroll baseline

**Code touchpoints:** `scroll_depth_analyzer.run_scroll_depth_analysis()` — add `page=` / `context=` parameter.

---

### 4.12 Event-based communication ⭐⭐⭐ (P3)

**Current:** Direct calls: probe → `evaluate_probe_interaction` → comparator inline.

**Target (optional at scale)**

```text
CTACompleted → event bus → ComparatorSubscriber → Reporter → HealingSubscriber
```

**When:** Multiple subscribers (metrics, heal, export) without coupling engines.

**Code touchpoints:** Future `audit_events.py`; not required until heal/metrics/plugins multiply.

---

### 4.13 Plugin collector architecture ⭐⭐⭐⭐ (P2)

**Current**

```text
link_collector · button_collector · form_collector · search_collector
(hard-coded in discovery_engine.py)
```

**Target**

```python
class InteractionCollector(Protocol):
    async def collect(self, page, page_url) -> List[RawInteractionCandidate]: ...

registry.register("video", VideoCollector())
```

Adding `video_collector` or `carousel_collector` = one file + registry row.

**Code touchpoints:** `interaction_discovery/collectors/__init__.py`, `discovery_engine.py`.

---

### 4.14 Discovery graph (not flat list) ⭐⭐⭐⭐ (P3)

**Current:** `discovered_interactions[]` — flat list per page.

**Target**

```text
Page
├── header_nav
│     ├── logo_home
│     └── menu links
├── hero_banner
│     └── cta
└── footer
      └── click_phone
```

**Benefit:** Healing and reporting get placement context; matches taxonomy categories.

**Code touchpoints:** Extend `DiscoveredInteraction` with `region_path[]` or nested JSON in `technical_details.discovery_graph`.

---

### 4.15 Profile before optimizing ⭐⭐⭐⭐⭐ (P0)

**Rule:** Instrument first; optimize what metrics prove is slow.

**Steps**

1. Add §4.9 stage timings to production audits  
2. Run 10 representative sites (static, SPA, ecommerce, banking)  
3. Build histogram: discovery / CTA / scroll / probes / DB  
4. Implement P1 items targeting top contributor  

**Do not** parallelize or merge browsers until baseline numbers exist.

---

## 5. Implementation phases

### Phase 0 — Measure (1 week)

- [ ] Per-stage `duration_ms` in `technical_details`  
- [ ] Summary log line per URL: `discovery=120ms cta=4200ms scroll=7000ms total=13s`  
- [ ] Baseline report on 5–10 URLs  

**Docs:** Update this file with measured percentages.

### Phase 1 — Browser + inventory (2–3 weeks)

- [ ] Single browser per URL; contexts for isolation  
- [ ] Scroll analyzer accepts shared browser/context  
- [ ] CTA engine optional shared context mode  
- [ ] Run collectors once; pass inventory to probes  

### Phase 2 — Parallel + model (2 weeks)

- [ ] `asyncio.gather` for hover + phone (+ CTA workers unchanged)  
- [ ] Introduce `Interaction` dataclass; scenario row as export view  
- [ ] Classification cache per URL session  

### Phase 3 — Platform scale (ongoing)

- [ ] Browser pool for concurrent audits  
- [ ] Collector plugin registry  
- [ ] Discovery graph  
- [ ] Optional event bus for heal/metrics  

---

## 6. What not to change

These design choices should **stay** during performance work:

| Keep | Reason |
|------|--------|
| `InteractionScopeRunner` / engine gates | Correct gating; performance work respects scope |
| Registry-driven taxonomy | No hard-coded interaction lists in engines |
| Fail-closed discovery classifier | No silent `cta` default |
| Prescriptive comparator separation | Blueprint logic stays out of probes |
| Platform shells (Launch / GTM / AEP) | Correct beacon semantics per platform |

---

## 7. Cross-reference to existing docs

| Topic | Document |
|-------|----------|
| **Per-improvement guides (15)** | [interaction-engine-performance/](./interaction-engine-performance/README.md) |
| **Per-interaction performance** | [interaction-engine-performance/by-interaction/](./interaction-engine-performance/by-interaction/cta-click.md) |
| Code analysis summary | [interaction-engine-performance/00-code-analysis-summary.md](./interaction-engine-performance/00-code-analysis-summary.md) |
| Current backend logic per subtype | [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) |
| Playwright crawl + diagnosis | [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) |
| Taxonomy & engine gates | [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) |
| Discovery spec | [tracking-discovery/02-Interaction-Discovery-Engine.md](./tracking-discovery/02-Interaction-Discovery-Engine.md) |
| Quick Scan browser pool pattern | [Quick-Scan-Architecture.md](./Quick-Scan-Architecture.md) |

---

## 8. Assessment (overall)

| Dimension | Rating | Notes |
|-----------|--------|-------|
| Correctness / separation | Strong | Orchestration, discovery, probes, prescriptive layers are clear |
| Extensibility | Good | Registry + scope gates scale to new subtypes |
| Performance | Opportunity | Multiple browsers, duplicate DOM, sequential await chain |
| Observability | Opportunity | Add stage timings and structured probe errors |
| Next focus | **P0 profile → P1 browser reuse + shared inventory** | Largest ROI without behavior change |
