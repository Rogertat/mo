# Phase 6 — Reactor Deployment, Compatibility, and Rollback

**Objective:** Apply approved rule intent to Adobe Reactor idempotently, preserve existing resource identity, isolate the library, and recover safely from partial failure.

## 1. Current gap

The existing implementation already reuses rules by name, compares component manifests, creates replacement components before deleting old components, records resources, and publishes a library. The remaining requirement is to make the operation explicitly transactional across all resources and safe under retries, concurrency, legacy rules, and partial publish failures.

Primary references:

- `backend/core/heal/launch/deploy/rules.py`
- `backend/core/heal/launch/deploy/data_elements.py`
- `backend/core/heal/launch/deploy/manifest.py`
- `backend/core/heal/launch/deploy/library_publish.py`
- `backend/core/heal/launch/deploy/rollback.py`
- `backend/core/platform/launch/rule_components.py`
- `backend/core/deploy/orchestrator.py`

## 2. Compatibility requirements

### P6-REQ-001 — Preserve resource naming

Existing naming formats **MUST** remain stable during this program:

- property: current configured/reused property identity;
- rule: `NN|scope|trigger|Adobe Analytics|metric`;
- data element: `NN|scope|dimension`.

Naming redesign requires a separate migration with alias lookup. It must not be bundled into robustness phases.

### P6-REQ-002 — Match by identity and verify by manifest

Exact name may locate a legacy resource, but update authorization **MUST** also compare:

- property relationship;
- component delegate types;
- event key;
- trigger mode;
- selector and condition;
- variable mappings;
- beacon settings;
- enabled state.

A same-name/different-purpose resource **MUST** block instead of being overwritten.

### P6-REQ-003 — Explicit operation classification

Every desired resource **MUST** be classified before mutation:

- `create`;
- `update`;
- `enable`;
- `unchanged`;
- `conflict`;
- `delete` only when separately approved.

Preview and final manifest must use the same classification vocabulary.

## 3. Transaction and idempotency requirements

### P6-REQ-004 — Idempotency key

Each deployment **MUST** have an idempotency key derived from:

- project/property;
- selected audit and rows;
- canonical desired manifest hash;
- target environment.

Retries with the same key **MUST NOT** create duplicate rules, data elements, libraries, or components.

### P6-REQ-005 — Concurrency control

Only one mutating Auto Heal deployment may operate on a property and target environment at a time. A lock or optimistic revision check **MUST** prevent concurrent stale writes.

### P6-REQ-006 — Prior-state capture

Before mutation, the manifest **MUST** store sufficient prior state to restore:

- resource attributes and enabled state;
- component chain and ordering;
- relationships;
- revision identifiers;
- library membership;
- relevant extension revisions.

Sensitive credentials must never be stored.

### P6-REQ-007 — Safe component replacement

For rule updates:

1. fetch and verify current revision;
2. create replacement component chain;
3. validate replacement chain;
4. switch/retain enabled state as approved;
5. delete obsolete components only after validation;
6. record final state.

If any step fails, newly created components must be removed and the prior chain retained or restored.

### P6-REQ-008 — Resource dependency order

Mutation order **MUST** respect:

1. required extensions/revisions;
2. data elements;
3. rules;
4. rule components;
5. library relationships;
6. environment;
7. build/publish action.

Rollback order must be the safe reverse dependency order.

### P6-REQ-009 — Library isolation

The heal library **MUST** contain only:

- resources created or changed by the approved manifest;
- required existing baseline resources explicitly necessary for correctness;
- required extension revisions.

Unrelated dirty property resources **MUST NOT** be attached automatically.

### P6-REQ-010 — Environment safety

Default rollout target must remain development unless an approved workflow advances it. Staging and production promotion **MUST** require:

- successful build;
- Phase 7 runtime proof in the available environment;
- explicit approval;
- environment and host consistency checks.

### P6-REQ-011 — Static Adobe identifiers

Adobe delegate descriptors and known extension package identifiers may remain constants because they are platform contracts. Customer-specific IDs, event values, selectors, report suites, and environments **MUST NOT** be hardcoded.

### P6-REQ-012 — Rollback

Automatic rollback **MUST** run when:

- component creation/validation fails;
- library relationship assembly fails;
- build fails;
- mandatory runtime proof fails within the rollback window;
- deployment is cancelled before commit.

If automated rollback is incomplete, the system must return a stable `manual_recovery_required` state with exact affected resource IDs and steps.

## 4. Manifest requirements

The final manifest **MUST** contain:

- deployment/idempotency ID;
- property and environment;
- approved preview hash;
- contract provenance references;
- desired and prior state per resource;
- created/updated/unchanged/conflict classification;
- component manifests;
- library relationships;
- Reactor response IDs and revisions;
- rollback actions and status;
- runtime proof linkage.

## 5. Acceptance criteria

1. Repeating an identical deployment creates no new resources and performs no unnecessary updates.
2. A same-name rule with a different event or component chain is reported as conflict before mutation.
3. Failure while creating replacement components leaves the old working chain intact.
4. Concurrent deploy attempts on one property cannot both mutate.
5. The library excludes unrelated dirty resources.
6. Failed build or mandatory proof invokes rollback and records the outcome.
7. Existing rule and data-element names remain unchanged.

## 6. Required tests

- Unit: operation classification and canonical manifest hashing.
- Unit: rollback plan generation.
- Integration with Reactor fixtures: create, update, enable, unchanged, conflict.
- Failure injection after each mutation step.
- Retry/idempotency integration test.
- Concurrent deploy test.
- Library relationship isolation test.
- Legacy rule compatibility fixture.
- Rollback verification restoring component order and enabled state.

## 7. Exit gate

Phase 6 is complete when repeated, concurrent, and partially failing deployments cannot duplicate or corrupt Launch resources and every mutation is recoverable or yields an explicit manual-recovery state.

