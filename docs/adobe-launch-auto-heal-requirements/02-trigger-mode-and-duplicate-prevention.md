# Phase 2 — Trigger Mode and Duplicate Prevention

**Objective:** Make Adobe Launch rule behavior explicit and guarantee that Auto Heal does not create a second data-layer event or Analytics beacon for an interaction already tracked by the site.

## 1. Current gap

The rule-component builder currently chooses Core Click injection when a non-page-load rule contains both `element_selector` and `heal_datalayer_push_source`. This is an implicit mode decision. Those fields can coexist with a contract derived from an observed site push, creating a duplicate-fire risk.

Primary references:

- `backend/core/heal/launch/core/launch_rule_scope.py`
- `backend/core/platform/launch/rule_components.py`
- `backend/core/heal/launch/core/contract_bridge.py`
- `backend/core/deploy/orchestrator.py`

## 2. Explicit trigger modes

Every rule intent **MUST** contain:

```json
{
  "trigger_mode": "listen",
  "trigger_mode_reason": "site_observed_push",
  "contract_source": "site_observed"
}
```

Allowed modes:

- `listen`: Launch listens for a data-layer event already emitted by the site;
- `inject`: Launch uses a DOM event and custom code to emit an approved push;
- `blocked`: requirements are insufficient or ambiguous.

The component builder **MUST NOT** infer mode from selector or source-code presence after migration.

## 3. Decision matrix

| Runtime evidence | Gap code | Approved event contract | Safe selector | Required mode |
|---|---|---|---|---|
| Matching site push exists | any | yes/no | any | `listen` |
| No matching site push | `missing_tracking` | yes | unique or approved family selector | `inject` |
| No matching site push | `missing_tracking` | no | any | `blocked` |
| Ambiguous/unrelated pushes | any | any | any | `blocked` |
| Matching site push exists and injection requested | any | any | any | `blocked` unless explicit migration override |
| Weak selector | `missing_tracking` | yes | no | `blocked` |

## 4. Functional requirements

### P2-REQ-001 — Site evidence forces listen mode

If the selected interaction has a verified `site_observed` contract, mode **MUST** be `listen`. The deploy plan **MUST NOT** stamp or execute injected push code.

### P2-REQ-002 — Injection prerequisites

Mode `inject` **MUST** require all of:

- gap code is `missing_tracking`;
- no matching site push was observed in a valid capture window;
- event name is explicitly approved from Define Goals or user-reviewed contract;
- data-layer namespace is known;
- payload root and required fields are known;
- selector is unique or is an explicitly approved family selector;
- duplicate-risk preflight passes.

Blueprint event-name fallback alone **MUST NOT** satisfy approval.

### P2-REQ-003 — One event source per rule

A rule **MUST** contain exactly one event-source strategy:

- listen: Client Data Layer `specificEvent`;
- inject: Core Click event followed by Custom Code push.

It **MUST NOT** contain both.

### P2-REQ-004 — Duplicate-risk preflight

Before permitting inject mode, preview validation **MUST** inspect:

- observed pushes from the selected audit;
- existing Launch rules listening to the same event;
- existing Core Click/custom-code rules with overlapping selector;
- existing site event handlers where detectable;
- other heal intents in the same deployment batch.

Any unresolved potential duplicate **MUST** block publish or require an explicit high-risk override.

### P2-REQ-005 — Idempotency marker

Injected pushes **SHOULD** include a non-Analytics control marker, such as an internal correlation ID, when compatible with the customer contract. The Launch condition/proof layer must use it for correlation and must not map it to an Analytics variable unless configured.

The implementation **MUST NOT** mutate customer payload semantics solely to add a marker when the contract prohibits additional fields.

### P2-REQ-006 — Mode persistence

Trigger mode, reason, and decision inputs **MUST** be persisted in:

- metric metadata;
- extracted rule intent;
- deploy preview;
- manifest;
- post-deploy proof.

### P2-REQ-007 — Existing-rule migration

Existing rules with no explicit mode **MUST** be classified during preview:

- Client Data Layer event component → inferred legacy `listen`;
- Core Click + Push data layer action → inferred legacy `inject`;
- mixed or unrecognized chain → `blocked`.

Classification **MUST NOT** mutate the rule until the user deploys an approved change.

## 5. Click example

Observed site push:

```javascript
adobeDataLayer.push({
  event: "ctaClick",
  clickInteraction: {
    label: "Buy Now",
    category: "button_click"
  }
});
```

Required result:

```json
{
  "trigger_mode": "listen",
  "event_datalayer_name": "ctaClick",
  "element_selector": "#buy-now",
  "heal_datalayer_push_source": null
}
```

If no push exists and the approved missing-tracking contract permits injection:

```json
{
  "trigger_mode": "inject",
  "event_datalayer_name": "ctaClick",
  "element_selector": "#buy-now",
  "contract_source": "approved_injected"
}
```

## 6. Acceptance criteria

1. A click with an observed push creates a listen rule and no Push data layer action.
2. A missing-tracking click with an approved contract and unique selector creates one inject rule.
3. A missing-tracking click without an approved event name is blocked.
4. A rule intent containing observed evidence and requested injection is blocked.
5. Re-running the same heal produces no additional push action or duplicate rule.
6. Existing legacy listen/inject rules are classified correctly without mutation during preview.

## 7. Required tests

- Unit: full trigger-mode decision matrix.
- Unit: component builder rejects missing or contradictory mode.
- Unit: observed contract suppresses push-source stamping.
- Integration: one click produces one push in listen mode.
- Integration: one click produces one injected push when the site produces none.
- Negative integration: site push plus attempted injection is blocked.
- Reactor fixture: classify legacy listen, inject, mixed, and unknown chains.

## 8. Exit gate

Phase 2 is complete when the component chain cannot enter inject mode through implicit field presence and automated proof confirms no duplicate event for the reference click.

