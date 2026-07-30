# Tracking Contract Generator

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Parent:** [README](./README.md)  
**Prev:** [Tracking Blueprint Registry](./03-Tracking-Blueprint-Registry.md)  
**Next:** [Prescriptive Audit Comparator](./05-Prescriptive-Audit-Comparator.md)

---

## 1. Feature purpose

The **Tracking Contract Generator** merges:

- One **discovered interaction** (element context from DOM)
- One **blueprint** (template from registry)

into one **resolved tracking contract** — the filled prescription for that specific element.

### Improvement over today

| Today | Improved |
|-------|----------|
| Generic “implement tracking” recommendation | Exact `adobeDataLayer.push` payload per element |
| Fallback snippet uses coarse `Click` only | Subtype-specific fields (`Phone Click` category, etc.) |
| Deploy metadata inferred at heal time | `datalayer_event_name`, `beacon_type` known at audit time |
| No machine-readable expected state | `expected_contract` JSON on scenario rows |

---

## 2. Input / output

```mermaid
flowchart LR
    DI[DiscoveredInteraction]
    BP[Blueprint from registry]
    GEN[tracking_contract_generator]
    TC[TrackingContract]

    DI --> GEN
    BP --> GEN
    GEN --> TC
```

### 2.1 Inputs

| Input | Source |
|-------|--------|
| `discovered` | Interaction Discovery Engine |
| `blueprint` | `get_blueprint(interaction_filter_key, platform)` |
| `platform` | `audit_type` → `adobe_launch` / `gtm` / `aep_websdk` |

### 2.2 Output — `TrackingContract`

```python
@dataclass
class TrackingContract:
    discovery_id: str
    interaction_filter_key: str
    platform: str

    expected_datalayer_push: Dict[str, Any]
    datalayer_event_name: str
    datalayer_root: str
    event_trigger_type: str
    beacon_type: Optional[str]
    dimension_mappings: List[Dict[str, Any]]
    required_field_paths: List[str]

    scenario_id: str
    coarse_interaction: str
    issue_types: List[str]
```

---

## 3. Generation algorithm

```text
1. If discovered.interaction_filter_key is null → return None (unclassified)
2. Load blueprint for (key, platform)
3. If no blueprint → return None + log no_blueprint
4. For each field in blueprint.field_bindings:
     resolve binding expression against discovered.element
5. Build nested object:
     { event: datalayer_event_name, [datalayer_root]: { ...fields } }
6. Attach deploy metadata + heal bridge from blueprint
7. Return TrackingContract
```

### 3.1 Binding resolution examples

| Binding | Element | Resolved value |
|---------|---------|----------------|
| `element.text` | `{ text: "Call Us" }` | `"Call Us"` |
| `literal:Phone Click` | any | `"Phone Click"` |
| `element.placement_id` | `{ placement_id: "header_nav" }` | `"header_nav"` |

---

## 4. Example — click_phone (Adobe Launch)

**Discovered:**

```json
{
  "interaction_filter_key": "click_phone",
  "element": {
    "text": "Call Us",
    "href": "tel:+911234567890",
    "placement_id": "header_nav"
  }
}
```

**Generated `expected_datalayer_push`:**

```json
{
  "event": "internalcampaignClick",
  "internalCampaign": {
    "category": "Phone Click",
    "title": "Call Us",
    "ctatext": "Call Us",
    "slot": "header_nav"
  }
}
```

**Generated deploy metadata:**

```json
{
  "datalayer_event_name": "internalcampaignClick",
  "datalayer_root": "internalCampaign",
  "event_trigger_type": "click",
  "beacon_type": "link",
  "scenario_id": "click_to_phone_tracking",
  "coarse_interaction": "Click"
}
```

---

## 5. Site integration snippet

Generator produces code for technical fix (same structure as today’s `formatTechnicalFixWithDeploymentGuidance`):

```javascript
adobeDataLayer.push({
  "event": "internalcampaignClick",
  "internalCampaign": {
    "category": "Phone Click",
    "title": "Call Us",
    "ctatext": "Call Us",
    "slot": "header_nav"
  }
});
```

**Improvement:** Snippet is **generated from contract**, not hardcoded in `audit-interaction-utils.ts`.

---

## 6. Module layout (target)

```text
backend/services/tracking_contract_generator.py
    generate_contract(discovered, platform, session=None) → TrackingContract | None
    resolve_binding(expression, element) → Any
    build_datalayer_push(blueprint, resolved_fields) → Dict
    contract_to_snippet(contract, platform) → str

frontend/lib/tracking-contract.ts
    mirror types + snippet builder for UI
```

---

## 7. Preview API

```http
POST /api/tracking/contracts/preview
Content-Type: application/json

{
  "platform": "adobe_launch",
  "interaction_filter_key": "click_phone",
  "element": {
    "text": "Call Us",
    "href": "tel:+911234567890",
    "placement_id": "header_nav"
  }
}
```

**Response:** Full `TrackingContract` without running audit — for admin QA and Define Goals preview.

---

## 8. Error handling

| Condition | Behavior |
|-----------|----------|
| `interaction_filter_key` null | No contract; scenario gets `gap_code: unclassified_element` |
| No blueprint row | `gap_code: no_blueprint`; WARN row |
| Required binding resolves empty | Contract with placeholder `"<missing>"` + comparator `missing_field` |
| Platform not supported | Skip prescriptive path; legacy probe only |

---

## 9. Integration points

| Caller | When |
|--------|------|
| `comprehensive_audit_service` | After discovery, before probes |
| `phone_whatsapp_probe` | Receives contract for expected event |
| `tracking_contract_comparator` | Uses `expected_datalayer_push` |
| `goal_generator` | Uses deploy metadata fields |
| `audit-interaction-utils.ts` | Replace `buildDefaultTechnicalFixDataLayerObject` |

---

## 10. Tests (required)

| Test | Assertion |
|------|-----------|
| click_phone + fixture element | Correct category literal |
| cta generic | `Internal Campaign` category |
| null filter key | Returns None |
| missing blueprint | Returns None |
| GTM platform | Flat GA4-style push |

---

## 11. Implementation checklist

- [ ] `TrackingContract` dataclass
- [ ] `resolve_binding()` with literal/element paths
- [ ] `generate_contract()` orchestrator
- [ ] `contract_to_snippet()` for Adobe + GTM
- [ ] `POST /contracts/preview`
- [ ] Wire into audit service
- [ ] Frontend `tracking-contract.ts`
- [ ] Unit tests

---

## 12. Related documents

- [Prescriptive Audit Comparator](./05-Prescriptive-Audit-Comparator.md)
- [Goal Generator](./06-Goal-Generator.md)
