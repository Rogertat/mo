# Phase 5 — Metric Precedence and Pre-Deploy Validation

**Objective:** Produce one deterministic rule intent from observed evidence and project goals, then block every unsafe or incomplete deployment before Reactor mutation.

## 1. Current gap

The pipeline merges saved goals, generated metrics, and observed contracts. Duplicate collapse currently assigns a higher source score to `blueprint_generated` than `observed_datalayer`, which can conflict with the intended live-evidence precedence. Validation covers missing metrics and event names but not all cross-rule, provenance, mode, scope, and payload conflicts.

Primary references:

- `backend/core/contract/goal_generator_from_observed.py`
- `backend/core/heal/launch/core/contract_bridge.py`
- `backend/core/heal/launch/core/metrics_matcher.py`
- `backend/core/heal/launch/core/deploy_plan.py`
- `backend/core/deploy/orchestrator.py`
- `backend/core/platform/launch/rule_components.py`

## 2. Required source precedence

Semantic values must use this precedence:

1. current verified `site_observed`;
2. explicitly approved project Define Goals;
3. explicitly approved injected contract;
4. saved legacy value with warning;
5. blueprint structural metadata.

Blueprint data may supply structural defaults such as trigger family, beacon family, required path definitions, and labels. It **MUST NOT** override a verified live event name or payload path.

## 3. Functional requirements

### P5-REQ-001 — Field-level merge provenance

Contract merge **MUST** be field-aware. Each final field must record its source, for example:

```json
{
  "datalayer_event_name": {
    "value": "ctaClick",
    "source": "site_observed"
  },
  "event_trigger_type": {
    "value": "click",
    "source": "blueprint_structural"
  }
}
```

A whole-object source score alone is insufficient when contracts combine sources.

### P5-REQ-002 — Observed precedence

When two metrics represent the same physical interaction and semantic event, the verified observed event name and paths **MUST** beat blueprint or stale saved values.

If values conflict and identity is uncertain, merge **MUST** stop and report the conflict rather than select by score.

### P5-REQ-003 — Stable metric identity

Metric collapse identity **MUST** include:

- project/property;
- scenario and row identity;
- discovery ID or verified selector;
- normalized URL scope;
- interaction filter key;
- event name;
- discriminator path/value.

Different sibling elements **MUST NOT** collapse solely because metric name, filter key, or event name matches.

### P5-REQ-004 — Deterministic output

Given identical scoped input, contract policies, and Reactor inventory, rule and data-element intents **MUST** be byte-for-byte stable after canonical ordering. Input list order must not change the selected metric.

### P5-REQ-005 — No empty event key

An empty or whitespace `datalayer_event_name` **MUST** block deploy intent extraction. It must never proceed to a Client Data Layer component with `eventKey: ""`.

### P5-REQ-006 — Trigger and beacon validation

Every rule **MUST** have:

- known canonical trigger;
- explicit trigger mode;
- compatible beacon type;
- valid link type for link beacons;
- event name compatible with mode;
- complete Send Beacon chain requirement.

Unknown trigger labels **MUST** block.

### P5-REQ-007 — Data-element dependency validation

Every `%DataElement%` referenced by Set Variables **MUST**:

- exist in the desired batch or property inventory;
- map to a non-empty normalized data-layer path;
- have a compatible extension;
- not conflict by name with a different path;
- be included in the library when changed.

### P5-REQ-008 — Analytics mapping validation

Before publish:

- every configured eVar/prop/event identifier must be valid;
- duplicate assignments with different sources must block;
- required dimensions must not be silently omitted;
- linkName and linkType must be present for link beacons when required;
- no control/provenance field may be mapped accidentally.

### P5-REQ-009 — Cross-rule validation

The full deploy batch **MUST** be validated for:

- duplicate rule names with different manifests;
- shared event names without discriminators;
- overlapping inject selectors;
- listen/inject conflict for the same interaction;
- multiple beacons for one interaction;
- page-load and interaction trigger mismatch;
- unrelated dirty resources entering the library.

### P5-REQ-010 — Explainable deploy preview

Preview **MUST** expose for each rule:

- selected audit row and URL;
- contract and field provenance;
- merge conflicts resolved or blocked;
- trigger mode and reason;
- event name/root/discriminator;
- selector and scope status;
- data elements and Analytics variables;
- component chain;
- new/update/unchanged classification;
- validation warnings and blockers.

### P5-REQ-011 — Validation severity

Validation outputs must use stable machine-readable codes and one of:

- `blocker`: publish prohibited;
- `warning_requires_approval`;
- `informational`.

The frontend must not infer severity from human-readable text.

## 4. Minimum blocker codes

- `CONTRACT_PROVENANCE_MISSING`
- `CONTRACT_STALE`
- `EVENT_NAME_MISSING`
- `EVENT_SOURCE_CONFLICT`
- `TRIGGER_MODE_AMBIGUOUS`
- `DUPLICATE_FIRE_RISK`
- `SHARED_EVENT_UNSCOPED`
- `SELECTOR_NOT_UNIQUE`
- `SELECTOR_OVERLAP`
- `PAYLOAD_REQUIRED_FIELD_MISSING`
- `DATALAYER_NAMESPACE_UNKNOWN`
- `DATA_ELEMENT_UNRESOLVED`
- `DATA_ELEMENT_PATH_CONFLICT`
- `ANALYTICS_MAPPING_INCOMPLETE`
- `RULE_NAME_MANIFEST_CONFLICT`
- `UNRELATED_DIRTY_RESOURCE`

## 5. Acceptance criteria

1. Observed `ctaClick` wins over stale blueprint/saved `internalcampaignClick` for the same verified click.
2. Conflicting identities block instead of selecting by source score.
3. Reordering goals produces the same intents and manifest.
4. Empty event name never reaches rule-component construction.
5. A data-element name mapped to two paths blocks.
6. Two same-event unscoped rules block as one cross-rule validation error set.
7. Preview includes machine-readable blocker codes and complete provenance.

## 6. Required tests

- Unit: field-level source precedence.
- Unit: metric identity and sibling preservation.
- Property-based: deterministic output across input permutations.
- Unit: all blocker codes.
- Integration: observed vs saved event conflict.
- Integration: unresolved data-element dependency.
- Integration: shared event and overlapping selector batch.
- API contract: preview severity and machine-readable fields.

## 7. Exit gate

Phase 5 is complete when unsafe intent cannot reach Reactor APIs and every selected value in preview can be explained by source and policy.

