# Phase 7 — Runtime Proof, Observability, and Rollout

**Objective:** Prove that the deployed interaction behaves correctly at runtime and release the changes progressively with measurable rollback criteria.

## 1. Current gap

Reactor resource creation and component-chain inspection prove configuration, not behavior. Auto Heal must also demonstrate that the selected interaction emits the expected event, fires only the intended rule, maps the expected Analytics values, and produces exactly one valid beacon.

Primary references:

- `backend/core/heal/launch/core/runtime_proof.py`
- `backend/core/audit/data_layer_hook.py`
- `backend/core/audit/sendbeacon_hook.py`
- `backend/core/interaction/probes/beacon_capture.py`
- `backend/core/heal/launch/core/send_beacon_preview.py`
- `backend/core/heal/launch/deploy/manifest.py`
- `backend/core/heal/launch/deploy/rollback.py`

## 2. Proof model

Every proof run **MUST** correlate this chain:

```text
selected audit row
  → target element and URL
  → user interaction
  → expected data-layer event
  → intended Launch rule
  → Set Variables values
  → one matching Analytics beacon
  → post-heal scenario result
```

Configuration inspection alone must be labeled `configuration_verified`, never `runtime_verified`.

## 3. Functional requirements

### P7-REQ-001 — Pre-action baseline

Before the interaction, proof **MUST** capture:

- data-layer push count and relevant existing entries;
- Analytics beacon count;
- current URL/route;
- selector match count;
- page readiness and Launch availability.

### P7-REQ-002 — Interaction execution

Proof **MUST** execute the same interaction family used during audit and record:

- selector and element metadata;
- action timestamp;
- navigation, popup, or route change;
- timeout/retry decisions;
- whether the element was obscured, detached, or replaced.

### P7-REQ-003 — Push proof

For listen mode:

- exactly one new matching site event must occur unless the contract explicitly allows multiple phases;
- payload must satisfy event, root, discriminator, and required-path checks;
- no injected-control signature may appear.

For inject mode:

- exactly one new matching injected event must occur;
- correlation to the deployed rule must be established;
- the generated payload must match the approved schema.

### P7-REQ-004 — Beacon proof

Proof **MUST** identify the corresponding Adobe Analytics request and validate:

- report suite;
- page vs link beacon type;
- link name/type where applicable;
- configured event(s);
- configured eVar/prop values;
- URL and timing correlation;
- absence of a second matching beacon within the duplicate-detection window.

### P7-REQ-005 — Negative sibling proof

For shared events or broad selectors, proof **MUST** exercise at least one negative sibling target when available and confirm that the healed rule does not emit its event/beacon.

### P7-REQ-006 — Proof status

Stable statuses:

- `configuration_verified`;
- `runtime_verified`;
- `runtime_failed`;
- `runtime_inconclusive`;
- `rolled_back`;
- `manual_recovery_required`.

Timeout, navigation loss, consent blocking, authentication, or unavailable environment must yield `runtime_inconclusive`, not a false pass.

### P7-REQ-007 — Evidence retention

Proof evidence **MUST** include:

- deployment and manifest IDs;
- contract provenance/hash;
- trigger mode;
- before/after push envelopes;
- matched and rejected event candidates;
- matched beacon summary;
- duplicate counts;
- sanitized console/network errors;
- final scenario status.

### P7-REQ-008 — Automatic rollback policy

Within the configured rollback window:

- duplicate event or duplicate beacon → automatic rollback;
- wrong report suite → automatic rollback;
- wrong sibling rule firing → automatic rollback;
- required field/mapping missing → automatic rollback;
- inconclusive proof → stop promotion and require review; do not automatically claim success.

### P7-REQ-009 — Operational metrics

The service **MUST** publish metrics for:

- preview blockers by code;
- listen vs inject deployment count;
- unchanged/update/create counts;
- duplicate-risk blocks;
- Reactor failures by operation;
- build duration/failure;
- proof success/failure/inconclusive;
- duplicate push/beacon rate;
- rollback success/failure;
- post-heal audit improvement/regression.

Metrics must be segmented by environment and interaction family without exposing customer payload values.

## 4. Rollout requirements

### Stage 0 — Documentation and shadow decisions

- Compute provenance, mode, scope, and validation results without changing deploy behavior.
- Compare old and new rule intents.
- Record discrepancies.

Exit: no unexplained intent differences in the agreed fixture corpus.

### Stage 1 — Preview-only gates

- Expose new blockers/warnings in preview.
- Keep publish disabled for new inject behavior.
- Validate legacy rule classification.

Exit: blocker false-positive rate is below the agreed threshold.

### Stage 2 — Listen mode in development

- Enable verified listen-mode deployments for internal/test projects.
- Require runtime proof.

Exit: zero duplicate beacons and acceptable proof success rate across the reference suite.

### Stage 3 — Inject mode in development

- Enable only for `missing_tracking`, approved contract, and safe selector.
- Require negative sibling proof.

Exit: zero double-fire regressions and successful rollback drills.

### Stage 4 — Staging/canary

- Enable for a limited project cohort.
- Require explicit promotion approval.
- Monitor post-heal audit regression.

Exit: success and rollback thresholds met for the agreed observation period.

### Stage 5 — General availability

- Remove temporary compatibility exceptions only after legacy migration.
- Keep kill switches and rollback support.

## 5. Feature flags and kill switches

At minimum:

- provenance enforcement;
- explicit trigger-mode enforcement;
- shared-event blocking;
- payload schema enforcement;
- inject-mode enablement;
- mandatory runtime proof;
- proof-triggered rollback;
- legacy contract compatibility.

Flags must be evaluated server-side and captured in the manifest.

## 6. Acceptance criteria

- No increase in duplicate Analytics beacon rate.
- No creation of duplicate Launch rules/data elements on retry.
- No publish with unknown event name, namespace, trigger mode, or selector status.
- Runtime proof passes for the reference click scenarios.
- Post-heal re-audit does not regress unrelated scenarios.
- Rollback drill restores prior behavior and resources.
- Operational dashboards and alerts distinguish blocker, deploy, proof, and rollback failures.

## 7. Required tests

- Unit tests from Phases 1–6.
- End-to-end listen click: site push → rule → one beacon.
- End-to-end inject click: no site push → injected push → one beacon.
- End-to-end shared event with positive and negative sibling.
- Duplicate-fire regression.
- Weak selector rejection.
- SPA route/navigation click.
- Consent-delayed Launch initialization.
- Existing-rule update and no-op redeploy.
- Reactor partial-failure rollback.
- Post-publish proof failure rollback.
- Legacy compatibility and feature-flag matrix.

## 8. Exit gate

Phase 7 is complete when production promotion depends on correlated runtime proof, regressions trigger controlled rollback, and operational telemetry can identify where the audit-to-heal chain failed.

