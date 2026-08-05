# Interaction Engine — Performance Improvement Docs

**Version:** 1.1.0  
**Date:** 2026-06-28  
**Audience:** Backend engineers and architects  

Code-backed performance and scalability guidance for the interaction audit pipeline (Launch, GTM, AEP).

---

## Start here

| Document | Purpose |
|----------|---------|
| [00-code-analysis-summary.md](./00-code-analysis-summary.md) | **Current state from code review** — browsers, DOM duplication, sequencing |
| [../Interaction-Engine-Performance-Improvements.md](../Interaction-Engine-Performance-Improvements.md) | Executive summary, priority matrix, implementation phases |

---

## Improvement catalog (15 items)

| # | Topic | Priority | Doc |
|---|-------|----------|-----|
| 15 | Profile before optimizing | **P0** | [15-profile-first.md](./15-profile-first.md) |
| 9 | Performance metrics (per-stage timing) | **P0** | [09-performance-metrics.md](./09-performance-metrics.md) |
| 1 | Browser reuse | **P1** | [01-browser-reuse.md](./01-browser-reuse.md) |
| 2 | Single discovery → shared inventory | **P1** | [02-single-discovery-inventory.md](./02-single-discovery-inventory.md) |
| 11 | Smarter scroll analysis | **P1** | [11-smarter-scroll.md](./11-smarter-scroll.md) |
| 4 | Parallelize independent tasks | **P2** | [04-parallelize-tasks.md](./04-parallelize-tasks.md) |
| 3 | Shared Interaction model | **P2** | [03-shared-interaction-model.md](./03-shared-interaction-model.md) |
| 8 | Audit pipeline abstraction | **P2** | [08-audit-pipeline.md](./08-audit-pipeline.md) |
| 10 | Better error logging | **P2** | [10-error-logging.md](./10-error-logging.md) |
| 13 | Plugin collector architecture | **P2** | [13-collector-plugins.md](./13-collector-plugins.md) |
| 5 | Classification cache | **P3** | [05-classification-cache.md](./05-classification-cache.md) |
| 6 | Registry memory maps | **P3** | [06-registry-memory-maps.md](./06-registry-memory-maps.md) |
| 7 | Browser resource pool | **P3** | [07-browser-resource-pool.md](./07-browser-resource-pool.md) |
| 12 | Event-based communication | **P3** | [12-event-based-communication.md](./12-event-based-communication.md) |
| 14 | Discovery graph | **P3** | [14-discovery-graph.md](./14-discovery-graph.md) |

---

## Per-interaction performance guides

How each interaction subtype behaves today and which improvements apply.

| Interaction | Doc |
|-------------|-----|
| CTA / button click | [by-interaction/cta-click.md](./by-interaction/cta-click.md) |
| Hover | [by-interaction/hover.md](./by-interaction/hover.md) |
| Phone / WhatsApp | [by-interaction/phone-whatsapp.md](./by-interaction/phone-whatsapp.md) |
| Scroll depth | [by-interaction/scroll-depth.md](./by-interaction/scroll-depth.md) |
| Form | [by-interaction/form.md](./by-interaction/form.md) |
| Internal search | [by-interaction/internal-search.md](./by-interaction/internal-search.md) |
| Discovery collectors | [by-interaction/discovery-collectors.md](./by-interaction/discovery-collectors.md) |

---

## Recommended implementation order

```text
Phase 0  →  15 Profile first  +  09 Per-stage metrics
Phase 1  →  01 Browser reuse  +  02 Shared inventory  +  11 Smarter scroll
Phase 2  →  04 Parallelize  +  03 Unified model  +  10 Error logging
Phase 3  →  05–07, 12–14  (cache, pool, events, graph, plugins)
```

---

## Related docs

- [Interaction-Categories-Backend-Logic.md](../Interaction-Categories-Backend-Logic.md)
- [Interaction-Categories-Technical-Guide.md](../Interaction-Categories-Technical-Guide.md)
- [tracking-discovery/02-Interaction-Discovery-Engine.md](../tracking-discovery/02-Interaction-Discovery-Engine.md)
- [Quick-Scan-Architecture.md](../Quick-Scan-Architecture.md) (browser pool reference)
