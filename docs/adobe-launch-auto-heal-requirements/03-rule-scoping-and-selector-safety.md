# Phase 3 — Rule Scoping and Selector Safety

**Objective:** Ensure a Launch rule fires only for its intended interaction when event names, payload roots, selectors, or pages are shared.

## 1. Current gap

Multiple interactions can emit the same event name. A Launch rule listening only to `eventKey` can therefore fire for sibling interactions. Current custom conditions depend mainly on category/subtype availability, and broad or weak selectors can target unintended elements.

Primary references:

- `backend/core/heal/launch/core/launch_rule_scope.py`
- `backend/core/interaction/element_selector.py`
- `backend/core/platform/launch/rule_components.py`
- `backend/core/heal/launch/core/metrics_matcher.py`

## 2. Canonical interaction scope

Every rule intent **MUST** define a canonical scope:

```json
{
  "scope_version": 1,
  "event_name": "ctaClick",
  "data_layer_root": "clickInteraction",
  "discriminator": {
    "path": "clickInteraction.category",
    "operator": "equals",
    "value": "button_click"
  },
  "selector": "#buy-now",
  "selector_unique": true,
  "url_scope": {
    "origin": "https://example.com",
    "route_pattern": "/products"
  }
}
```

At least one reliable discriminator is required when an event name is shared.

## 3. Functional requirements

### P3-REQ-001 — Shared-event detection

Pre-deploy validation **MUST** group rules by:

- property ID;
- event name;
- trigger mode;
- normalized URL scope.

If a group contains more than one interaction, each listen rule **MUST** have a mutually distinguishable payload condition. Each inject rule **MUST** have a non-overlapping safe selector or an explicitly intentional family scope.

### P3-REQ-002 — Condition generation

Condition generation **MUST** use contract paths, not only hardcoded root aliases. Supported discriminators must include:

- category;
- subtype;
- interaction ID;
- component ID;
- placement;
- link type;
- other explicitly configured scalar paths.

Conditions **MUST**:

- handle missing `event.detail` safely;
- avoid throwing for primitive or malformed payloads;
- compare normalized values only when normalization is contract-approved;
- be deterministic and serializable into the manifest.

### P3-REQ-003 — Ambiguous shared events

If two interactions share an event and no stable discriminator exists, Auto Heal **MUST**:

1. block separate listen rules; or
2. produce one intentionally shared rule only when their Analytics mapping and beacon semantics are identical and the user approves the aggregation.

It **MUST NOT** silently deploy multiple unconditioned rules.

### P3-REQ-004 — Selector quality

A per-element inject rule **MUST** require:

- selector uniqueness verified at audit time;
- selector uniqueness rechecked during runtime proof;
- selector source stronger than position-only;
- selector length and syntax validation;
- no known dynamic/random identifier unless an approved stable attribute is also present.

### P3-REQ-005 — Family selectors

Broad selectors for phone, WhatsApp, or back-to-top **MUST** be:

- explicitly labeled `family_scope`;
- shown in preview with the expected match count;
- bounded by origin/page scope where possible;
- approved when the match count exceeds the configured threshold;
- tested against negative sibling elements.

Existing family selector constants may remain for compatibility, but they must not bypass preview or proof.

### P3-REQ-006 — URL and route scope

Rules intended for a subset of pages **MUST** include a supported page/route condition or be explicitly declared global. SPA route changes **MUST** be considered; initial URL alone is insufficient for client-side navigation.

### P3-REQ-007 — Selector drift

Existing-rule update preview **MUST** classify selector change as:

- exact match;
- stronger equivalent;
- weaker/broader;
- target changed;
- unverifiable.

Weaker, changed-target, or unverifiable drift **MUST** block automatic update.

### P3-REQ-008 — Physical interaction identity

Metric deduplication **MUST NOT** collapse sibling elements solely because event name and filter key match. Physical identity must include discovery ID and/or verified selector plus URL scope.

## 4. Click example with shared event

Two site pushes share `ctaClick`:

```javascript
adobeDataLayer.push({
  event: "ctaClick",
  clickInteraction: { category: "button_click", label: "Buy Now" }
});
```

```javascript
adobeDataLayer.push({
  event: "ctaClick",
  clickInteraction: { category: "text_link", label: "Learn More" }
});
```

Required rules:

- Buy rule listens to `ctaClick` and requires `clickInteraction.category == "button_click"`.
- Learn More rule listens to `ctaClick` and requires `clickInteraction.category == "text_link"`.

If category is missing from both payloads, separate rules are blocked unless another stable discriminator exists.

## 5. Acceptance criteria

1. Two shared-event click rules with distinct categories fire only their matching rule.
2. Two shared-event rules without discriminators are blocked.
3. A non-unique selector cannot authorize per-element injection.
4. A family selector preview reports match count and target URLs.
5. Selector drift from `#buy-now` to `button` blocks update.
6. Two sibling buttons with identical contracts remain separate when their physical identities differ.

## 6. Required tests

- Unit: shared-event grouping and conflict detection.
- Unit: condition source for nested, flat, missing, and malformed payloads.
- Unit: selector quality and drift classification.
- Unit: sibling metric collapse prevention.
- Browser integration: shared event with two categories.
- Browser negative test: unrelated button does not push or beacon.
- SPA integration: rule scope across route changes.
- Reactor fixture: preview broadening of an existing selector.

## 7. Exit gate

Phase 3 is complete when every shared event is either uniquely scoped, intentionally aggregated, or blocked, and every injected click target is proven safe.

