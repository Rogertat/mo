# Universal Payload Catalog

**Version:** 1.0.0
**Date:** 2026-07-02
**Purpose:** Authoritative JSON-Schema-style definitions for every data-layer
payload in the 11-event taxonomy. Consumed by the contract generator at
`backend/services/tracking_contract_generator.py` and the comparator at
`backend/services/tracking_contract_comparator.py`.

---

## 1. Design rules

1. **One root namespace per family.** Form events share a `form` object;
   campaign events share `internalCampaign`; search events share either
   `searches` or `search` (see § 5 for the reason the namespace splits).
2. **Reserved top-level key.** Every payload must contain a top-level `event`
   string. This is the only reserved top-level key.
3. **All placeholder values are strings.** Even counts and durations are pushed
   as string-encoded numerics (e.g. `"12345"`) to match the literal placeholders
   in the legacy specs. The single exception is `form.completionTimeMs`, which
   is a number.
4. **No PII.** Never push direct identifiers (email, phone number, full name,
   account number). The `Form Name`, `Search Keyword`, etc. fields are
   configured by the implementation team and must be limited to categorical
   labels.
5. **Stable key casing.** Object keys are `camelCase`. Event names are
   `camelCase`. Values are whatever the implementation chooses, but the
   implementation MUST be deterministic across reloads.
6. **Required vs optional.** Each payload lists required fields. Optional fields
   are listed for forward compatibility; the comparator ignores unknown keys
   (Universal Contract §11).

---

## 2. Schema-style definitions (pseudo-JSON-Schema)

```jsonc
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "TrackingPayload",
  "type": "object",
  "required": ["event"],
  "properties": {
    "event": { "type": "string", "pattern": "^[a-z][a-zA-Z0-9]+$" },
    "form":               { "$ref": "#/definitions/Form" },
    "internalCampaign":   { "$ref": "#/definitions/InternalCampaign" },
    "searches":           { "$ref": "#/definitions/SearchesNamespace" },
    "search":             { "$ref": "#/definitions/SearchNamespace" }
  },
  "additionalProperties": false,
  "definitions": {
    "Form": {
      "type": "object",
      "required": [
        "name", "category", "applicationStatus",
        "fieldAbandonment", "validationError"
      ],
      "properties": {
        "name":              { "type": "string" },
        "category":          { "type": "string" },
        "applicationStatus": { "type": "string" },
        "fieldAbandonment":  { "type": "string" },
        "validationError":   { "type": "string" },
        "stepNumber":        { "type": "integer", "minimum": 0 },
        "stepName":          { "type": "string" },
        "completionTimeMs":  { "type": "number",  "minimum": 0 },
        "id":                { "type": "string" }
      }
    },
    "InternalCampaign": {
      "type": "object",
      "required": ["category", "title", "ctatext", "slot"],
      "properties": {
        "category": { "type": "string" },
        "title":    { "type": "string" },
        "ctatext":  { "type": "string" },
        "slot":     { "type": "string" }
      }
    },
    "SearchesNamespace": {
      "type": "object",
      "oneOf": [
        { "required": ["withResult"] },
        { "required": ["withoutResult"] }
      ],
      "properties": {
        "withResult":    { "type": "string" },
        "withoutResult": { "type": "string" }
      }
    },
    "SearchNamespace": {
      "type": "object",
      "required": ["resultClick"],
      "properties": {
        "resultClick": { "type": "string" }
      }
    }
  }
}
```

---

## 3. Form family (`form.*`)

All seven form events carry the same `form` object. Required fields are
**always** the same five keys. Optional fields extend the schema without
breaking comparators.

| Field | Type | Required | Description |
|---|---|---|---|
| `form.name` | string | ✓ | Identifier of the form (e.g. `"credit_card_application"`). |
| `form.category` | string | ✓ | High-level grouping (e.g. `"card"`, `"loan"`). |
| `form.applicationStatus` | string | ✓ | Lifecycle state at the moment of the event (e.g. `"draft"`, `"submitted"`). |
| `form.fieldAbandonment` | string | ✓ | Last touched field name; empty string when not applicable. |
| `form.validationError` | string | ✓ | Validation error label + field name, or empty string. |
| `form.stepNumber` | integer | – | 0-based step index for multi-step forms. |
| `form.stepName` | string | – | Human label of the current step. |
| `form.completionTimeMs` | number | – | Time from `formStart` to `formComplete`, milliseconds. |
| `form.id` | string | – | Discriminator when multiple forms co-exist on one page. |

### 3.1 Examples

```jsonc
// formLoad
{ "event": "formLoad", "form": { "name": "credit_card_application", "category": "card", "applicationStatus": "draft", "fieldAbandonment": "", "validationError": "" } }

// formStart
{ "event": "formStart", "form": { "name": "credit_card_application", "category": "card", "applicationStatus": "draft", "fieldAbandonment": "", "validationError": "" } }

// formStepsComplete (multi-step)
{ "event": "formStepsComplete", "form": { "name": "credit_card_application", "category": "card", "applicationStatus": "draft", "fieldAbandonment": "", "validationError": "", "stepNumber": 2, "stepName": "Address" } }

// formCompletionTime
{ "event": "formCompletionTime", "form": { "name": "credit_card_application", "category": "card", "applicationStatus": "submitted", "fieldAbandonment": "", "validationError": "", "completionTimeMs": 42310 } }

// formValidationError
{ "event": "formValidationError", "form": { "name": "credit_card_application", "category": "card", "applicationStatus": "draft", "fieldAbandonment": "email", "validationError": "Invalid Email with email" } }

// formAbandonment (transport = link)
{ "event": "formAbandonment", "form": { "name": "credit_card_application", "category": "card", "applicationStatus": "draft", "fieldAbandonment": "phone_number", "validationError": "" } }
```

---

## 4. Internal campaign family (`internalCampaign.*`)

| Field | Type | Required | Description |
|---|---|---|---|
| `internalCampaign.category` | string | ✓ | Marketing category (e.g. `"promo"`, `"banner"`). |
| `internalCampaign.title` | string | ✓ | Banner / card title. |
| `internalCampaign.ctatext` | string | ✓ | CTA label displayed to the user. |
| `internalCampaign.slot` | string | ✓ | DOM position (`"hero"`, `"sidebar"`, `"footer"`). |

### 4.1 Example

```jsonc
{ "event": "internalcampaignClick", "internalCampaign": { "category": "promo", "title": "0% APR Balance Transfer", "ctatext": "Apply Now", "slot": "hero" } }
```

---

## 5. Search family (`searches.*` / `search.*`)

The search family has **two top-level namespaces** because the legacy specs
chose them this way and both are loaded in production today. Do not collapse
them in v1.

| Event | Namespace | Required field |
|---|---|---|
| `searcheswithResult` | `searches` | `searches.withResult` |
| `searcheswithoutResult` | `searches` | `searches.withoutResult` |
| `searchresultClick` | `search` | `search.resultClick` |

### 5.1 Examples

```jsonc
{ "event": "searcheswithResult",    "searches": { "withResult":    "balance transfer" } }
{ "event": "searcheswithoutResult", "searches": { "withoutResult": "asdfgh qwerty" } }
{ "event": "searchresultClick",    "search":   { "resultClick":    "rewards card" } }
```

---

## 6. Compatibility & forward-extensibility

- **Adding a new event:** register an `interaction_filter_key` in
  `03-Tracking-Blueprint-Registry.md`, add the event name to `event`
  whitelist, and create a new payload schema in § 2 above.
- **Adding a new optional field to an existing event:** append it under the
  appropriate namespace (`form.*`, `internalCampaign.*`, …). Mark optional.
  Comparator ignores unknown keys.
- **Renaming an existing field:** treat as a breaking change; bump major
  version; coordinate with GTM and Launch deploy windows.
- **Removing a field:** deprecate first (push empty string) for one release
  before removal.

---

## 7. Validation

The contract generator should run all `expected_datalayer_push` payloads
through the schema in § 2 before serialisation. Failures are logged at
`logging.ERROR` and surface in `/api/tracking/contracts/preview`
(`backend/routers/adobe_aep_routes.py`) as a `validation_errors` array.
