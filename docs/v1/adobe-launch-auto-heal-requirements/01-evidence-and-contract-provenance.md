# Phase 1 — Evidence and Contract Provenance

**Objective:** Make every Auto Heal contract traceable to the exact runtime evidence, interaction, page, audit, and derivation policy that produced it.

## 1. Current gap

The audit hook captures runtime pushes and interaction probes take before/after snapshots. The resulting contract can later be preserved or merged without a durable guarantee that it came from the current audit, current URL, current element, or a live site push.

Primary references:

- `backend/core/audit/data_layer_hook.py`
- `backend/core/interaction/cta_engine.py`
- `backend/core/interaction/form_engine.py`
- `backend/core/interaction/probes/beacon_capture.py`
- `backend/core/contract/goal_generator_from_observed.py`
- `backend/core/heal/launch/core/contract_bridge.py`

## 2. Required provenance model

Every expected or observed contract used by heal **MUST** carry:

```json
{
  "schema_version": 1,
  "contract_source": "site_observed",
  "audit_session_id": "audit_...",
  "audit_id": 123,
  "scenario_id": "button_click_...",
  "row_key": "...",
  "discovery_id": "...",
  "source_url": "https://example.com/page",
  "interaction_filter_key": "button_click",
  "captured_at": "2026-07-19T12:00:00Z",
  "data_layer_namespace": "adobeDataLayer",
  "capture_window": {
    "before_count": 4,
    "after_count": 5,
    "start_monotonic_ms": 1000,
    "end_monotonic_ms": 1800
  },
  "payload_hash": "sha256:...",
  "derivation_policy_version": "launch-contract-v1"
}
```

Allowed `contract_source` values:

- `site_observed`: captured after the selected interaction;
- `define_goals`: explicitly configured project contract;
- `approved_injected`: reviewed contract approved for a missing-tracking heal;
- `blueprint_structural`: structural metadata only; never sufficient as an event-name source;
- `legacy_unverified`: pre-provenance contract retained only for compatibility and warning paths.

## 3. Functional requirements

### P1-REQ-001 — Namespace-aware capture

The capture hook **MUST** record the originating namespace for each captured entry:

- `adobeDataLayer`;
- `dataLayer`;
- `digitalData`;
- `_satellite.track`.

Entries from different namespaces **MUST NOT** become indistinguishable after capture.

### P1-REQ-002 — Per-interaction correlation

Every probe **MUST** snapshot the captured stream immediately before the action and after the observation window. Only entries added inside that window may be candidates for that interaction.

The result **MUST** retain:

- capture indices;
- timestamps;
- interaction start/end;
- navigation or popup occurrence;
- selector and discovery identity.

### P1-REQ-003 — Candidate classification

When more than one push occurs in a capture window, the system **MUST** preserve all candidates and record why one was selected:

- family match;
- event-name quality;
- structured-root score;
- recency;
- rejection reason for every discarded candidate.

The selected push **MUST NOT** replace the raw candidate list in stored evidence.

### P1-REQ-004 — Immutable payload hash

The canonical JSON representation of the selected push **MUST** be hashed. Later heal stages **MUST** verify the hash before treating the contract as site-observed.

### P1-REQ-005 — Staleness policy

A site-observed contract **MUST** be considered stale when any of these change:

- URL origin or normalized route scope;
- selector identity or discovery ID;
- audit revision selected by the user;
- project data-layer namespace;
- contract schema or derivation policy version.

Stale evidence may be displayed but **MUST NOT** silently authorize deployment.

### P1-REQ-006 — Legacy compatibility

Contracts without provenance **MUST** be classified as `legacy_unverified`. Initial rollout may permit preview, but publishing **MUST** require either:

- a fresh audit;
- explicit user confirmation with a Define Goals contract; or
- a feature-flagged compatibility exception recorded in the manifest.

### P1-REQ-007 — Persistence

Provenance **MUST** be persisted with the audit/heal record and copied into:

- scoped heal rows;
- generated metric metadata;
- deploy plan;
- deploy manifest;
- runtime proof result.

The data **MUST NOT** depend only on process memory or browser globals.

## 4. Data handling requirements

- Payload capture must remain bounded and sanitized.
- Secrets and obvious PII fields must be redacted before logs while preserving the stored evidence policy approved for the product.
- Hashing must happen after canonicalization and before log redaction if the database stores the canonical payload.
- Function values, DOM handles, and circular references must never enter the persisted contract.
- Timestamps must use UTC; interaction ordering must use a monotonic clock within a probe.

## 5. Acceptance criteria

1. A click that emits one `adobeDataLayer` push produces one `site_observed` contract with matching audit, row, selector, namespace, index range, and hash.
2. A page-load push captured before the click is retained in page evidence but excluded from the click candidates.
3. Two pushes in the click window retain both candidates and a deterministic selection explanation.
4. A contract copied from a previous audit is marked stale and cannot publish without the configured exception.
5. `_satellite.track` evidence is distinguishable from an array push.
6. Existing legacy records remain readable.

## 6. Required tests

- Unit: capture envelope and namespace tagging.
- Unit: canonical payload hashing and stable key ordering.
- Unit: stale-evidence decision matrix.
- Unit: candidate selection explanation.
- Integration: before/after click correlation with page-load noise.
- Integration: SPA interaction where the data-layer array is reassigned.
- Persistence: provenance round-trip from audit result to deploy manifest.
- Compatibility: legacy contract preview remains available but carries warning status.

## 7. Exit gate

Phase 1 is complete when no downstream rule intent can be labeled `site_observed` without verifiable provenance linked to the selected audit interaction.

