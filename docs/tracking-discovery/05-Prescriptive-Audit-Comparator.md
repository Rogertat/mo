# Prescriptive Audit Comparator

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Parent:** [README](./README.md)  
**Prev:** [Tracking Contract Generator](./04-Tracking-Contract-Generator.md)  
**Next:** [Goal Generator](./06-Goal-Generator.md)

---

## 1. Feature purpose

The **Prescriptive Audit Comparator** compares:

- **Expected** — `TrackingContract` from blueprint + discovery
- **Observed** — data layer pushes + network beacons captured during probes

and produces structured **gap codes** instead of binary “any tracking fired?”

### Improvement over today

| Today | Improved |
|-------|----------|
| `tracking_count > 0` → PASS | Contract match required for PASS |
| Wrong event name can PASS | `gap_code: wrong_event` |
| Page beacon on click can PASS | `gap_code: wrong_beacon_type` |
| Missing eVar/field invisible | `gap_code: missing_field` |
| Generic FAIL recommendation | Specific fix tied to `expected_contract` |

---

## 2. Comparison dimensions

| # | Check | FAIL `gap_code` |
|---|-------|-----------------|
| 1 | Any tracking activity | `missing_tracking` |
| 2 | Data layer push present | `missing_datalayer` |
| 3 | Event name matches | `wrong_event` |
| 4 | Adobe beacon type (page vs link) | `wrong_beacon_type` |
| 5 | Required fields in payload | `missing_field` |
| 6 | Duplicate beacons | `duplicate_tracking` |
| 7 | Unclassified element | `unclassified_element` |
| 8 | No blueprint for subtype | `no_blueprint` |

---

## 3. Status resolution

```text
PASS     All checks pass for contract
WARN     Tracking fires but duplicate or optional field missing
FAIL     missing_tracking, wrong_event, wrong_beacon_type, missing_field
INFO     Inventory only (discovery_mode: inventory_only)
```

### 3.1 Improved vs legacy PASS

```text
LEGACY PASS:
  tracking_count = 1 after click → PASS

PRESCRIPTIVE PASS:
  tracking_count >= 1
  AND observed.event == expected.datalayer_event_name
  AND beacon_type matches (link → pe=lnk_o)
  AND required_field_paths all present
  → PASS
```

---

## 4. Module layout (target)

```text
backend/services/tracking_contract_comparator.py
    compare(expected: TrackingContract, observed: ObservedTracking) → ComparisonResult
    parse_observed_from_beacons(beacons: List) → ObservedTracking
    parse_observed_from_dl(pushes: List) → ObservedTracking

@dataclass
class ComparisonResult:
    status: str
    gap_code: Optional[str]
    gap_details: List[str]
    observed_contract: Dict[str, Any]
    matched: bool
```

---

## 5. Execution flow

```mermaid
sequenceDiagram
    participant Probe as phone_whatsapp_probe
    participant Cap as beacon_capture
    participant DL as data layer listener
    participant CMP as comparator
    participant Row as scenario row

    Probe->>Cap: click + capture window
    Cap-->>CMP: beacons[]
    DL-->>CMP: pushes[]
    Note over CMP: expected from TrackingContract
    CMP->>CMP: compare()
    CMP-->>Row: status, gap_code, observed_contract
```

---

## 6. Scenario row extensions

Add to `analytics_presence_scenarios` (columns or `element_metadata`):

| Field | Example |
|-------|---------|
| `discovery_id` | `sha256:abc…` |
| `expected_contract` | Full `TrackingContract` JSON |
| `observed_contract` | Parsed observed payload |
| `gap_code` | `missing_tracking` |
| `prescriptive_mode` | `true` |

### 6.1 Example FAIL row (improved)

```json
{
  "scenario_id": "click_to_phone_tracking",
  "status": "FAIL",
  "gap_code": "missing_tracking",
  "interaction_filter_key": "click_phone",
  "discovery_id": "sha256:…",
  "expected_contract": {
    "datalayer_event_name": "internalcampaignClick",
    "expected_datalayer_push": { "event": "internalcampaignClick", "internalCampaign": { … } }
  },
  "observed_contract": { "events": [], "beacons": [] },
  "recommendation": "Add adobeDataLayer.push on tel: link click per expected contract",
  "element_metadata": { "link_kind": "tel", "control_label": "Call Us" }
}
```

---

## 7. Reuse from existing code

| Existing module | Reuse for |
|-----------------|-----------|
| `adobe_analytics_beacon.classify_ss_beacon()` | Page vs link |
| `adobe_analytics_beacon.check_link_tracking_in_payload()` | Link tracking validation |
| `audit_data_layer_logging.format_data_layer_audit_log()` | Expected vs observed event names |
| `interaction_probes/beacon_capture.count_tracking_during()` | Capture window |

---

## 8. Probe integration

### 8.1 phone_whatsapp_probe (MVP)

**Today:**

```python
resolved_status = "PASS" if tracking_count > 0 else "FAIL"
```

**Improved:**

```python
if expected_contract and prescriptive_mode:
    result = compare(expected_contract, observed)
    status = result.status
    gap_code = result.gap_code
else:
    # legacy fallback
    status = "PASS" if tracking_count > 0 else "FAIL"
```

### 8.2 CTA engine (Phase 5)

Pass contract per button interaction; comparator after click window.

---

## 9. UI improvements

| UI element | Shows |
|------------|-------|
| Results table | `gap_code` badge |
| Row detail | Side-by-side expected vs observed JSON |
| Technical fix | From `expected_contract` (not generic) |
| Johari / expected | Uses contract event names |

---

## 10. discovery_mode matrix

| Mode | Comparator runs? |
|------|------------------|
| `off` | No — legacy `tracking_count` |
| `inventory_only` | No — contracts stored for display only |
| `prescriptive` | Yes — drives status |

---

## 11. Tests (required)

| Test | Expected |
|------|----------|
| No beacon, valid contract | `missing_tracking`, FAIL |
| Beacon, wrong event | `wrong_event`, FAIL |
| Beacon, page not link | `wrong_beacon_type`, FAIL |
| Correct link beacon + DL | PASS |
| DL missing ctatext | `missing_field`, WARN or FAIL |

---

## 12. Implementation checklist

- [ ] `ObservedTracking` model
- [ ] `compare()` with gap_code catalog
- [ ] Beacon + DL parsers
- [ ] Extend `build_probe_scenario()` or wrapper
- [ ] Persist `expected_contract`, `gap_code` on scenarios
- [ ] Frontend gap_code display
- [ ] Integration tests with fixture beacons

---

## 13. Related documents

- [Goal Generator](./06-Goal-Generator.md)
- [Heal & Deploy Integration](./07-Heal-Deploy-Integration.md)
