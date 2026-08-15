# 08 — Audit Pipeline Abstraction

**Priority:** P2  
**Status:** Engine-oriented methods on large audit engine classes  

---

## Current state

`AdvancedAnalyticsAuditEngine` (~6000 lines) orchestrates via private methods:

- `_run_interaction_discovery`
- `_run_cta_tracking_analysis`
- `_run_form_tracking_analysis`
- `_run_scroll_depth_analysis`
- `_run_interaction_probes`
- `_run_internal_search_probe`

Logic is correct but hard to:

- Insert metrics hooks uniformly
- Run stages in parallel
- Unit test one stage in isolation
- Add new interaction types

---

## Target pipeline

```text
StageContext(url, page, browser, scope_runner, platform, discovery_mode)
    → RenderStage          # goto, consent, dataLayer hook
    → DiscoverStage        # collectors → inventory
    → AuditStages[]        # pluggable: CTA, Hover, Phone, Scroll, Form, Search
    → CompareStage         # prescriptive comparator
    → EmitStage            # scenario rows, technical_details, metrics
```

```python
class AuditStage(Protocol):
    name: str
    async def run(self, ctx: StageContext, inventory: InteractionSessionInventory) -> StageResult: ...
```

---

## Migration strategy

1. New package `services/audit_pipeline/`
2. Wrap existing `_run_*` methods as stage implementations — no behavior change
3. Move orchestration from `run_comprehensive_audit()` to `AuditPipeline.run()`
4. Thin `AdvancedAnalyticsAuditEngine` becomes facade

---

## Benefits

- Per-stage timing ([09](./09-performance-metrics.md)) becomes decorator/middleware
- Parallel stages configured declaratively
- Platform shells (Launch/GTM/AEP) share pipeline skeleton

---

## Related

- [04-parallelize-tasks.md](./04-parallelize-tasks.md)
- [09-performance-metrics.md](./09-performance-metrics.md)
