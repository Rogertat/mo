# 12 — Event-Based Communication

**Priority:** P3 — optional until multiple subscribers  
**Status:** Direct calls: probe → `evaluate_probe_interaction` → comparator inline  

---

## Current coupling

```text
CTA engine
    → _generate_cta_scenarios()
        → enrich_*_prescriptive() inline
            → scenario dict returned to audit engine
                → apply_interaction_filter_keys()
                    → persist
```

Healing, metrics, and export all read final scenario list — no hook points mid-pipeline.

---

## Target (future)

```text
AuditStage completes
    → publish(AuditEvent(stage="cta", interactions=[...]))
        → ComparatorSubscriber
        → MetricsSubscriber
        → HealingQueueSubscriber
        → ExportSubscriber
```

Lightweight in-process bus first — no Redis required until multi-process.

---

## When to implement

- Healing runs async from audit completion
- Multiple platforms need same compare logic
- Third-party plugins (custom collectors, exporters)

**Not required** for Phase 1 browser/inventory work.

---

## Sketch

```python
# services/audit_events.py
@dataclass
class AuditEvent:
    type: str  # stage_completed | interaction_observed
    audit_session_id: str
    payload: Dict[str, Any]

class AuditEventBus:
    async def publish(self, event: AuditEvent) -> None: ...
    def subscribe(self, event_type: str, handler: Callable) -> None: ...
```

---

## Related

- [08-audit-pipeline.md](./08-audit-pipeline.md)
