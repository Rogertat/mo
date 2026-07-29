# Phase 4 — Payload Fidelity and Data-Layer Namespace

**Objective:** Preserve the approved contract when generating data-layer code and guarantee that every snippet and Launch component uses the property's configured namespace.

## 1. Current gap

Generated click injection currently builds a minimal payload containing event, root, label, category, and subtype. Other approved fields can be lost. Separately, the CMS/site-change snippet uses `window.dataLayer`, while Adobe Launch rules and the Client Data Layer extension commonly use `window.adobeDataLayer`.

Primary references:

- `backend/core/heal/launch/core/launch_rule_scope.py`
- `backend/core/heal/launch/core/gap_resolver.py`
- `backend/core/contract/generator.py`
- `backend/core/platform/launch/rule_components.py`
- `backend/core/deploy/orchestrator.py`

## 2. Canonical payload specification

Every deployable contract **MUST** distinguish:

- fixed literal fields;
- runtime-bound fields;
- required fields;
- optional fields;
- control-only fields;
- fields forbidden from client-side injection.

Example:

```json
{
  "namespace": "adobeDataLayer",
  "event_name": "ctaClick",
  "root": "clickInteraction",
  "fields": [
    {
      "path": "clickInteraction.label",
      "source": "element.text",
      "required": true
    },
    {
      "path": "clickInteraction.category",
      "source": "literal:button_click",
      "required": true
    },
    {
      "path": "clickInteraction.placement",
      "source": "element.placement_id",
      "required": false
    }
  ]
}
```

## 3. Functional requirements

### P4-REQ-001 — Single namespace resolver

All generated snippets, rule intents, Client Data Layer extension settings, proof hooks, and preview text **MUST** resolve the namespace through one canonical function/configuration source.

The resolver must support at least:

- `adobeDataLayer` for Adobe Client Data Layer;
- `dataLayer` where explicitly configured;
- a validated custom global name.

### P4-REQ-002 — Platform-correct snippets

Adobe Launch site-change snippets **MUST NOT** default to `window.dataLayer` when the property is configured for `adobeDataLayer`.

Snippet generation must receive platform and namespace explicitly. A missing namespace **MUST** block generated deployable code rather than guess.

### P4-REQ-003 — Payload-template preservation

Inject mode **MUST** start from the approved contract template, not from a hardcoded minimal shape. It must preserve:

- event name;
- nested root;
- required literals;
- approved optional literals;
- field paths;
- compatible scalar types.

Runtime bindings may replace only fields declared dynamic.

### P4-REQ-004 — Runtime binding safety

DOM-derived values **MUST**:

- use explicit bindings such as element text, href, ARIA label, placement, or data attribute;
- be normalized according to contract rules;
- enforce maximum length;
- avoid `innerHTML`;
- avoid executing or interpolating untrusted code;
- use safe JSON serialization for literals, keys, and values.

### P4-REQ-005 — Required-field gate

Before rule creation, every required path **MUST** resolve to:

- a fixed value;
- a runtime binding;
- or an existing data element.

Unresolved placeholders such as `<Interaction Label>` or `<Click URL>` **MUST** block publish.

### P4-REQ-006 — Type fidelity

Generated payloads **MUST** preserve configured scalar and collection types. Strings such as `"false"` must not replace booleans, and numeric values must not be emitted as strings unless the contract requires it.

### P4-REQ-007 — No event-name mutation

The event name used by:

- generated push;
- Client Data Layer `eventKey`;
- rule preview;
- runtime proof;

**MUST** be byte-for-byte identical after the documented trimming policy. The code must not humanize, lowercase, or replace the runtime event name.

### P4-REQ-008 — Schema diff in preview

Preview **MUST** show:

- source payload paths;
- generated payload paths;
- added fields;
- removed fields;
- changed types;
- runtime-bound fields;
- unresolved fields.

Removal or type change of a required field **MUST** block publish.

### P4-REQ-009 — Analytics mapping isolation

Control/provenance fields used for proof **MUST NOT** automatically become eVars, props, or events. Only Define Goals mappings may create Analytics variable assignments.

## 4. Click example

Approved contract:

```javascript
{
  event: "ctaClick",
  clickInteraction: {
    label: "<runtime element text>",
    category: "button_click",
    placement: "hero"
  }
}
```

Required generated code:

```javascript
var target = event && event.element;
var label = target
  ? String(target.textContent || target.innerText || "").replace(/\s+/g, " ").trim()
  : "";

var payload = {
  event: "ctaClick",
  clickInteraction: {
    label: label,
    category: "button_click",
    placement: "hero"
  }
};

window.adobeDataLayer = window.adobeDataLayer || [];
window.adobeDataLayer.push(payload);
```

The exact implementation may differ, but it must retain `placement`, preserve types, and use the resolved namespace.

## 5. Static values policy

Allowed static structural values:

- Adobe delegate descriptor IDs;
- component order;
- JavaScript language identifier;
- Client Data Layer method `specificEvent`;
- safe default link type after validation;
- wrapper syntax used to initialize and push to the configured namespace.

Forbidden static semantic values:

- customer event name;
- customer payload root;
- category/subtype;
- selector;
- KPI/metric name;
- eVar path;
- report suite;
- URL scope.

## 6. Acceptance criteria

1. Adobe Launch CMS snippet and injected rule use the same configured namespace.
2. A custom namespace is used consistently by preview, deploy, and proof.
3. Generated click payload preserves every required approved field.
4. An unresolved required binding blocks publish.
5. Event case is preserved from evidence through Reactor component settings.
6. Payload schema preview detects removed fields and type changes.

## 7. Required tests

- Unit: namespace resolution by platform/property.
- Unit: payload-template merge and nested path handling.
- Unit: type preservation and safe serialization.
- Unit: unresolved placeholder rejection.
- Unit: schema diff.
- Browser integration: generated payload equals expected canonical JSON.
- Integration: custom data-layer namespace.
- Regression: GTM snippet continues using `dataLayer`.

## 8. Exit gate

Phase 4 is complete when no Adobe Launch snippet can target the wrong global and generated payloads are schema-equivalent to their approved contracts except for declared runtime-bound values.

