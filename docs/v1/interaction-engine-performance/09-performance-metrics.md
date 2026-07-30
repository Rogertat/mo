# 09 — Performance Metrics (Per-Stage Timing)

**Priority:** P0 — do before major refactors  
**Status:** Workflow-level timing exists; per-engine timing missing  

---

## Current state

`audit_workflow_timing.py` tracks coarse stages:

| Stage | Scope |
|-------|-------|
| `audit` | Entire URL audit run |
| `diagnosis` | Post-audit diagnosis |
| `auto_heal` | Heal implementation |

Persisted to `analytics_presence_audits.performance_metrics`.

**Missing:** breakdown inside audit:

```text
discovery    ? ms
cta          ? ms
form         ? ms
scroll       ? ms
hover        ? ms
phone        ? ms
search       ? ms
404          ? ms
db_persist   ? ms
```

---

## Target output

**Log line per URL:**

```text
PERF url=https://example.com/ discovery=120ms cta=4200ms form=800ms scroll=7000ms hover=180ms phone=90ms total=13200ms
```

**Persist in `technical_details.stage_timings`:**

```json
{
  "stage_timings": [
    {"stage": "discovery", "duration_ms": 120, "status": "completed", "interaction_count": 47},
    {"stage": "cta_tracking", "duration_ms": 4200, "status": "completed", "interaction_count": 12},
    {"stage": "scroll_depth", "duration_ms": 7000, "status": "completed"}
  ],
  "stage_timings_total_ms": 13200
}
```

---

## Implementation

```python
async def _timed_stage(self, name: str, coro):
    start = time.perf_counter()
    try:
        result = await coro
        status = "completed"
        return result
    except Exception:
        status = "failed"
        raise
    finally:
        self._stage_timings.append({
            "stage": name,
            "duration_ms": round((time.perf_counter() - start) * 1000, 2),
            "status": status,
        })
```

Wrap each `_run_*` call in `run_comprehensive_audit()`.

Extend `AuditWorkflowTiming` or add `AuditStageTiming` helper.

---

## Hypothetical baseline (measure to confirm)

| Stage | Typical share |
|-------|---------------|
| CTA | ~55% |
| Scroll | ~22% |
| Discovery | ~10% |
| Hover + probes | ~5% |
| DB / other | ~8% |

Update [00-code-analysis-summary.md](./00-code-analysis-summary.md) after Phase 0 measurement.

---

## Related

- [15-profile-first.md](./15-profile-first.md)
- [10-error-logging.md](./10-error-logging.md)
