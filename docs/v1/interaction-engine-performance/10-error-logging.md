# 10 — Better Error Logging

**Priority:** P2  
**Status:** Probe failures often log generic warnings; scenario rows may only show FAIL  

---

## Current state

Hover probe on failure:

```85:87:backend/services/interaction_probes/hover_probe.py
        except Exception as exc:
            logger.debug("Hover probe failed: %s", exc)
            continue
```

- Uses `logger.debug` — often invisible in production audit logs
- No structured payload on scenario row
- No selector, retry count, or duration

Phone/WhatsApp probes similar pattern in `runner.py` — `audit_logger.warning(f"Phone/WhatsApp probes failed: {exc}")`.

---

## Target failure record

```json
{
  "status": "FAIL",
  "scenario_id": "hover_interaction_tracking",
  "element_metadata": {
    "selector": "#nav-a",
    "control_label": "Products"
  },
  "probe_diagnostics": {
    "reason": "Element detached from DOM",
    "retry_count": 2,
    "duration_ms": 420,
    "stage": "hover"
  }
}
```

**Log line:**

```text
PROBE FAILED stage=hover selector=#nav-a reason=detached retry=2 duration_ms=420
```

---

## Implementation

| File | Change |
|------|--------|
| `interaction_probes/probe_common.py` | New `ProbeFailure` dataclass + `log_probe_failure()` |
| `hover_probe.py`, `phone_whatsapp_probe.py` | Catch, structure, append WARN scenario with diagnostics |
| `audit_logger.py` | `log_probe_failure()` at INFO for audit trail |

Use `audit_logger.info/warning` — not `logger.debug` — for probe failures users need to see.

---

## Related

- [09-performance-metrics.md](./09-performance-metrics.md)
