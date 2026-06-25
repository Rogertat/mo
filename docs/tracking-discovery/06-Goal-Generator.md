# Goal Generator

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Parent:** [README](./README.md)  
**Prev:** [Prescriptive Audit Comparator](./05-Prescriptive-Audit-Comparator.md)  
**Next:** [Heal & Deploy Integration](./07-Heal-Deploy-Integration.md)

---

## 1. Feature purpose

The **Goal Generator** creates **Define Goals metrics** from `TrackingContract` objects when:

1. Saved project goals do not cover selected heal rows, **and**
2. Industry KPI auto-select finds no match

This unblocks **Auto Heal on greenfield sites**.

### Improvement over today

| Today | Improved |
|-------|----------|
| Heal stops: “No deployable KPI metrics match…” | Auto-create metrics from audit contracts |
| User must manually configure Define Goals | Goals materialized at heal time |
| Industry KPI is only fallback source | Third tier: blueprint-generated |
| Mismatch between fallback snippet and deploy | Same contract feeds goals + deploy + snippet |

---

## 2. Goal resolution priority (improved)

```mermaid
flowchart TD
    Rows[Selected heal rows with expected_contract]
    Saved{Saved goals cover rows?}
    Industry{Industry KPIs cover rows?}
    Gen[Goal Generator]
    Validate[validateAdobeHealPrerequisites]
    Deploy[autotag deploy]

    Rows --> Saved
    Saved -->|yes| Validate
    Saved -->|no| Industry
    Industry -->|yes| Validate
    Industry -->|no| Gen
    Gen --> Validate
    Validate --> Deploy
```

| Priority | Source | When |
|----------|--------|------|
| 1 | Saved Define Goals | Always tried first |
| 2 | Industry KPI templates | `loadIndustryGoalMetricSpecs()` |
| 3 | **Blueprint-generated** | **NEW** — contracts from audit |

---

## 3. When generation runs

**Recommendation:** At **heal time**, not audit time — avoids polluting project until user commits.

```text
User clicks Auto Heal
  → resolveGoalMetricsForHealValidation()
  → if still uncovered: goal_generator.generate_from_contracts(contracts)
  → saveProjectCompleteDetailsAction()
  → proceed to validation + deploy
```

---

## 4. Generated metric shape

Minimum fields required by `validate_heal_deploy_project_data` / `extract_rules`:

| Field | Source |
|-------|--------|
| `datalayer_event_name` | `contract.datalayer_event_name` |
| `event_trigger_type` | `contract.event_trigger_type` |
| `datalayer_path` / dimension paths | `contract.dimension_mappings` |
| `metric_name` | `{subtype label} - {element.text}` or subtype default |
| `event_id` | Stable hash from `discovery_id` or subtype |
| `source` | `"blueprint_generated"` (metadata flag) |

### 4.1 Example generated metric (Adobe Launch)

```json
{
  "metric_name": "Click to Phone - Call Us",
  "datalayer_event_name": "internalcampaignClick",
  "event_trigger_type": "click",
  "datalayer_path": "internalCampaign",
  "dimensions": [
    { "name": "CTA Text", "data_layer_path": "internalCampaign.ctatext" },
    { "name": "Category", "data_layer_path": "internalCampaign.category" }
  ],
  "metadata": {
    "source": "blueprint_generated",
    "discovery_id": "sha256:…",
    "interaction_filter_key": "click_phone"
  }
}
```

---

## 5. Module layout (target)

```text
backend/services/goal_generator.py
    generate_metrics_from_contracts(contracts: List[TrackingContract]) → List[Dict]
    generate_goal_tree(metrics) → goals[]  # complete-details shape
    dedupe_metrics_by_event_and_paths(metrics) → List

frontend/lib/audit-heal-goals-resolver.ts
    extend resolveGoalMetricsForHealValidation()
    call POST /api/tracking/goals/generate or inline in heal flow
```

Optional API:

```http
POST /api/tracking/goals/generate
{ "contracts": [ …TrackingContract… ] }
```

---

## 6. Deduplication rules

When multiple rows share same subtype on a page:

| Case | Behavior |
|------|----------|
| Same `datalayer_event_name` + paths, different labels | One metric; element labels in heal row metadata |
| Different subtypes | Separate metrics |
| Same discovery_id twice | Dedupe to one metric |

---

## 7. Integration with heal validation

`validateAdobeHealPrerequisites()` must accept blueprint-generated metrics:

| Check | Adjustment |
|-------|------------|
| `datalayer_event_name` defined | Satisfied by generator |
| `healRowMatchesMetricSpec` | Match on event + trigger + path roots |
| `goals_auto_selectable` | `true` when generator fills gap |
| Data layer values defined | Use contract required fields |

---

## 8. User-visible behavior

| Before heal | After heal (improved) |
|-------------|----------------------|
| Blockers: no goals | “Goals auto-created from audit contracts (3 metrics)” |
| Define Goals empty | Project gains goals on confirm |
| Industry mismatch | No longer blocking for MVP subtypes |

**Transparency:** Heal confirm dialog lists `source: blueprint_generated` metrics.

---

## 9. Safety guards

| Guard | Reason |
|-------|--------|
| Do not overwrite existing saved goals | Priority 1 preserved |
| Require `expected_contract` on row | No generation without prescription |
| `prescriptive_mode` or explicit heal flag | Avoid surprise goal creation |
| Audit log entry | `GoalGenerator created N metrics from contracts` |

---

## 10. Tests (required)

| Test | Assertion |
|------|-----------|
| Saved goals cover row | Generator not called |
| Industry covers row | Generator not called |
| No match + contract present | Metrics created |
| Generated metric passes `extract_rules` validation | Deploy plan builds |
| Dedupe | 3 tel links → 1 or 3 per product rule |

---

## 11. Implementation checklist

- [x] `goal_generator.py`
- [x] Map contract → complete-details goals tree
- [x] Extend `audit-heal-goals-resolver.ts`
- [x] Technical fix from `expected_contract`
- [ ] Heal confirm UI messaging for `blueprint_generated`
- [ ] E2E: greenfield tel link → heal → deploy

---

## 12. Related documents

- [Heal & Deploy Integration](./07-Heal-Deploy-Integration.md)
- [Adobe-Heal-Industry-KPI-Matching-Guide.md](../Adobe-Heal-Industry-KPI-Matching-Guide.md)
