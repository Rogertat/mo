# 15 — Profile Before Optimizing

**Priority:** P0 — mandatory first step  
**Status:** No production baseline for per-engine time share  

---

## Rule

**Instrument first. Optimize what metrics prove is slow.**

Do not parallelize browsers or merge discovery until baseline numbers exist.

---

## Steps

### 1. Add instrumentation ([09-performance-metrics.md](./09-performance-metrics.md))

Wrap every `_run_*` stage with timing. Persist to `technical_details.stage_timings`.

### 2. Run representative sample

| Site type | Why |
|-----------|-----|
| Static marketing | Low DOM count baseline |
| React/Next SPA | Client-rendered DOM cost |
| E-commerce | Many CTAs |
| Banking/consent-heavy | Overlay delays |
| GTM + GA4 | Scroll reload path |

Minimum **10 URLs** across **3 project types** (Launch, GTM, AEP).

### 3. Build histogram

Example output to record in [00-code-analysis-summary.md](./00-code-analysis-summary.md):

```text
Discovery     10%
CTA           55%
Scroll        22%
Hover         5%
Phone         2%
Form          3%
DB / other    3%
```

### 4. Prioritize implementation

| If top contributor is… | Implement first |
|------------------------|-----------------|
| CTA (>40%) | [01-browser-reuse](./01-browser-reuse.md), shared page CTA |
| Scroll (>25%) | [11-smarter-scroll](./11-smarter-scroll.md), reduce sleeps |
| Discovery (>15%) | [02-single-discovery-inventory](./02-single-discovery-inventory.md) |
| Probes (>10%) | [04-parallelize](./04-parallelize-tasks.md) |

---

## Existing tooling

- `audit_workflow_timing.py` — workflow total only
- `tests/manual/print_audit_322_duration.py` — manual duration script
- Audit session logs — step markers but not timed

---

## Success criteria

- Every production audit includes `stage_timings[]`
- Team has written baseline doc with measured percentages
- P1 work targets proven bottleneck

---

## Related

- [09-performance-metrics.md](./09-performance-metrics.md)
- [00-code-analysis-summary.md](./00-code-analysis-summary.md)
