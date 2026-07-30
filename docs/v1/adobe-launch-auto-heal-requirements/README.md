# Adobe Launch Auto-Heal Robustness Requirements

**Version:** 1.0.0  
**Date:** 2026-07-19  
**Status:** Proposed technical requirements  
**Scope:** Adobe Launch interaction Auto Heal, with click interactions as the primary reference case  
**Audience:** Backend, frontend, QA, platform engineering, product, and release engineering

**Related:**
- [Adobe-Auto-Heal.md](../Adobe-Auto-Heal.md)
- [Adobe-Launch-Auto-Heal-Integrity-Modules.md](../Adobe-Launch-Auto-Heal-Integrity-Modules.md)
- [Launch-Auto-Heal-Modular-Architecture-Plan.md](../Launch-Auto-Heal-Modular-Architecture-Plan.md)
- [Audit-Beacon-Parsing-Heal-Architecture-Gap-Analysis.md](../Audit-Beacon-Parsing-Heal-Architecture-Gap-Analysis.md)
- [rollback/Rollback-ProductNote.md](../rollback/Rollback-ProductNote.md)
- Machine-readable specs: [`docs/spec/launch_auto_heal/`](../spec/launch_auto_heal/)
- Deferred backlog: [APPENDIX-open-gaps.md](./APPENDIX-open-gaps.md)

## 1. Purpose

This package defines the requirements needed to make Adobe Launch Auto Heal safe, evidence-driven, idempotent, and verifiable without breaking existing properties, rule names, data elements, libraries, or deployment APIs.

The requirements address these confirmed gaps:

- observed contract provenance is not carried reliably through the full heal pipeline;
- click rules can select an injected data-layer push based on implicit metadata rather than an explicit deployment mode;
- an injected push can duplicate a push already emitted by the website;
- interactions sharing an event name can cause multiple Launch rules to fire;
- weak or broad selectors can apply a rule to unintended elements;
- generated click payloads can lose fields from the source contract;
- the CMS snippet can use `dataLayer` while Adobe Launch listens to `adobeDataLayer`;
- metric collapse can prefer blueprint or saved data over live observed evidence;
- pre-deploy validation does not express all cross-rule conflicts;
- Reactor resource updates need stronger transactional and concurrency guarantees;
- component existence is not sufficient proof that the interaction produced exactly one valid Analytics beacon.

## 2. Required design principles

1. **Observed evidence has precedence.** Live, interaction-correlated site evidence must beat blueprint, saved, or inferred values.
2. **No silent invention.** Event names, paths, selectors, report suites, and interaction identity must not be guessed.
3. **Explicit trigger mode.** Every interaction rule must declare `listen` or `inject`; rule builders must not infer this from the accidental presence of fields.
4. **Exactly-once outcome.** One user interaction must produce one intended data-layer event and one intended Analytics beacon unless the contract explicitly declares otherwise.
5. **Fail closed.** Ambiguous ownership, weak scoping, missing event names, unresolved data elements, or unprovable deployment must block publishing.
6. **Backward-compatible resource identity.** Existing property, rule, data-element, and naming conventions remain stable during rollout.
7. **Dry-run before mutation.** The system must expose the intended resource and component diff before Reactor writes.
8. **Manifest-driven rollback.** Every mutation must have sufficient prior-state data for compensating rollback.
9. **Runtime proof is mandatory.** Successful Reactor API calls are deployment evidence, not behavioral proof.
10. **Static values are structural only.** Adobe delegate descriptors, component order, and safe schema defaults may be static; customer event names and payload semantics may not be static.

## 3. Phase index

| Phase | Document | Outcome |
|---|---|---|
| 1 | [Evidence and contract provenance](./01-evidence-and-contract-provenance.md) | Every contract is traceable to one interaction and one source |
| 2 | [Trigger-mode and duplicate prevention](./02-trigger-mode-and-duplicate-prevention.md) | Listen/inject behavior is explicit and mutually exclusive |
| 3 | [Rule scoping and selector safety](./03-rule-scoping-and-selector-safety.md) | Shared events and DOM targets cannot over-fire |
| 4 | [Payload fidelity and data-layer namespace](./04-payload-fidelity-and-namespace.md) | Generated payloads preserve the approved contract and use the correct layer |
| 5 | [Metric precedence and pre-deploy validation](./05-metric-precedence-and-validation.md) | Rule intent is deterministic and conflicts block deployment |
| 6 | [Reactor deployment, compatibility, and rollback](./06-reactor-deployment-and-rollback.md) | Create/update/publish is idempotent, compatible, and reversible |
| 7 | [Runtime proof, observability, and rollout](./07-runtime-proof-and-rollout.md) | Deployed behavior is proven and released safely |

## 4. Phase dependency

```text
Phase 1: trustworthy evidence
    ↓
Phase 2: explicit listen/inject decision
    ↓
Phase 3: safe event and element scope
    ↓
Phase 4: correct payload and data-layer namespace
    ↓
Phase 5: deterministic rule intent and deploy gates
    ↓
Phase 6: safe Reactor mutation and publish
    ↓
Phase 7: runtime proof, monitoring, and progressive rollout
```

Phases 1–5 are preconditions for broad production enablement. Phase 6 must preserve existing resource identity. Phase 7 is the release gate.

## 5. Reference click interaction

The phase documents use this example:

```javascript
window.adobeDataLayer.push({
  event: "ctaClick",
  clickInteraction: {
    label: "Buy Now",
    category: "button_click",
    placement: "hero"
  }
});
```

Expected derived intent:

- interaction identity: selected audit row + discovery ID + unique selector;
- event name: `ctaClick`, sourced from observed evidence;
- root: `clickInteraction`;
- discriminator: `category=button_click`;
- trigger mode: `listen` when the site already emits the push;
- trigger mode: `inject` only when tracking is missing and an approved contract plus safe selector exists;
- Analytics chain: Set Variables → Send Beacon (`link`) → Clear Variables;
- proof: exactly one matching push and one matching `/b/ss/` beacon after the click.

## 6. Compatibility constraints

The implementation must not:

- rename existing rules or data elements as part of these phases;
- create a second rule when an exact compatible rule already exists;
- re-enable hardcoded runtime event-name fallback;
- replace a complete existing rule component chain before the replacement chain has been created and validated;
- publish unrelated dirty resources;
- silently switch existing listen rules to inject mode;
- silently switch the property data-layer namespace;
- treat successful library build as proof of successful tracking.

## 7. Definition of done

The program is complete when:

- every requirement marked **MUST** in all phase documents has an automated test;
- deploy preview reports provenance, trigger mode, selector scope, event discriminator, payload schema, resource diff, and proof plan;
- shared-event and duplicate-fire negative tests pass;
- unchanged rules produce no Reactor mutations;
- a failed component update or proof run can be rolled back from the manifest;
- production rollout meets the success and rollback thresholds defined in Phase 7.

## 8. Primary implementation references

- `backend/core/audit/data_layer_hook.py`
- `backend/core/contract/goal_generator_from_observed.py`
- `backend/core/heal/launch/core/contract_bridge.py`
- `backend/core/heal/launch/core/launch_rule_scope.py`
- `backend/core/heal/launch/core/metrics_matcher.py`
- `backend/core/heal/launch/core/deploy_plan.py`
- `backend/core/heal/launch/core/gap_resolver.py`
- `backend/core/platform/launch/rule_components.py`
- `backend/core/deploy/orchestrator.py`
- `backend/core/heal/launch/deploy/rules.py`
- `backend/core/heal/launch/deploy/manifest.py`
- `backend/core/heal/launch/deploy/library_publish.py`
- `backend/core/heal/launch/core/runtime_proof.py`

