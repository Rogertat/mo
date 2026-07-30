# API & Data Model

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Parent:** [README](./README.md)  
**Prev:** [Program Structure & File Map](./08-Program-Structure-and-File-Map.md)  
**Next:** [Implementation Process](./10-Implementation-Process.md)

---

## 1. Database tables

### 1.1 New tables

#### `tracking_blueprint_registry`

| Column | Type | Notes |
|--------|------|-------|
| `id` | INT PK | |
| `interaction_filter_key` | VARCHAR(32) | FK → `audit_interaction_filter_keys.key` |
| `platform` | VARCHAR(32) | `adobe_launch`, `gtm`, `aep_websdk` |
| `coarse_interaction` | VARCHAR(32) | Heal bridge |
| `datalayer_event_name` | VARCHAR(128) | |
| `datalayer_root` | VARCHAR(64) | |
| `event_trigger_type` | VARCHAR(32) | |
| `beacon_type` | VARCHAR(16) | Nullable for GTM/AEP |
| `required_fields` | JSON | |
| `optional_fields` | JSON | |
| `field_bindings` | JSON | |
| `dimension_mappings` | JSON | |
| `scenario_id` | VARCHAR(64) | |
| `issue_types` | JSON | |
| `is_active` | BOOL | |
| `sort_order` | INT | |
| `updated_at` | DATETIME | |

**Unique:** `(interaction_filter_key, platform)`

#### `discovered_interactions` (optional Phase 2)

| Column | Type | Notes |
|--------|------|-------|
| `id` | INT PK | |
| `audit_session_id` | VARCHAR(255) | Index |
| `audit_id` | INT FK | Optional link to audit record |
| `source_url` | VARCHAR(500) | |
| `discovery_id` | VARCHAR(64) | Unique per element |
| `interaction_filter_key` | VARCHAR(32) | Nullable |
| `classification_confidence` | FLOAT | |
| `classification_signals` | JSON | |
| `element` | JSON | |
| `element_metadata` | JSON | |
| `tracking_contract` | JSON | Filled by generator |
| `created_date` | DATETIME | |

### 1.2 Extended tables

#### `analytics_presence_audits`

| Addition | Type | Notes |
|----------|------|-------|
| `technical_details.discovery_mode` | string | `off` \| `inventory_only` \| `prescriptive` |
| `technical_details.discovered_count` | int | Summary stat |

#### `analytics_presence_scenarios`

| Addition | Type | Notes |
|----------|------|-------|
| `discovery_id` | VARCHAR(64) | Nullable column **or** inside `element_metadata` |
| `expected_contract` | JSON | Full TrackingContract |
| `observed_contract` | JSON | Comparator output |
| `gap_code` | VARCHAR(32) | Nullable |

**MVP migration strategy:** Store in `element_metadata` first; promote to columns in Phase 3.

---

## 2. REST API

### 2.1 Blueprint configuration

```http
GET /api/tracking/blueprints
GET /api/tracking/blueprints?platform=adobe_launch
GET /api/tracking/blueprints/{interaction_filter_key}?platform=adobe_launch
PUT /api/tracking/blueprints
```

### 2.2 Contract preview

```http
POST /api/tracking/contracts/preview
Content-Type: application/json

{
  "platform": "adobe_launch",
  "interaction_filter_key": "click_phone",
  "element": {
    "text": "Call Us",
    "href": "tel:+911234567890",
    "placement_id": "header_nav"
  }
}
```

**Response 200:**

```json
{
  "contract": {
    "discovery_id": null,
    "interaction_filter_key": "click_phone",
    "platform": "adobe_launch",
    "expected_datalayer_push": { … },
    "datalayer_event_name": "internalcampaignClick",
    "event_trigger_type": "click",
    "beacon_type": "link",
    "scenario_id": "click_to_phone_tracking"
  }
}
```

### 2.3 Discovered interactions

```http
GET /api/audit/{audit_session_id}/discovered-interactions
GET /api/audit/{audit_session_id}/discovered-interactions?url={encoded_url}
```

**Response 200:**

```json
{
  "audit_session_id": "…",
  "items": [
    {
      "discovery_id": "sha256:…",
      "source_url": "https://example.com/",
      "interaction_filter_key": "click_phone",
      "classification_confidence": 0.98,
      "element": { … },
      "tracking_contract": { … }
    }
  ],
  "summary": {
    "total": 12,
    "classified": 8,
    "unclassified": 4
  }
}
```

### 2.4 Goal generation (optional)

```http
POST /api/tracking/goals/generate
Content-Type: application/json

{
  "project_id": 42,
  "contracts": [ … ]
}
```

**Response:** Goals tree compatible with `saveProjectCompleteDetailsAction`.

### 2.5 Extended audit run

```http
POST /api/analytics-presence-audit/run
```

**New request fields:**

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `discovery_mode` | string | `off` | `off` \| `inventory_only` \| `prescriptive` |
| `generate_goals_on_heal` | bool | `false` | Allow Goal Generator at heal time |

Existing fields unchanged: `interaction_scope`, `audit_type`, `url`, etc.

---

## 3. JSON schemas

### 3.1 `TrackingContract`

```json
{
  "$schema": "tracking-contract/v1",
  "discovery_id": "string",
  "interaction_filter_key": "string",
  "platform": "adobe_launch | gtm | aep_websdk",
  "expected_datalayer_push": "object",
  "datalayer_event_name": "string",
  "datalayer_root": "string",
  "event_trigger_type": "string",
  "beacon_type": "page | link | null",
  "dimension_mappings": [
    { "name": "string", "data_layer_path": "string" }
  ],
  "required_field_paths": ["string"],
  "scenario_id": "string",
  "coarse_interaction": "string",
  "issue_types": ["string"]
}
```

### 3.2 `gap_code` enum

```json
[
  "missing_tracking",
  "missing_datalayer",
  "wrong_event",
  "wrong_beacon_type",
  "missing_field",
  "duplicate_tracking",
  "unclassified_element",
  "no_blueprint"
]
```

### 3.3 `DiscoveredInteraction`

See [02-Interaction-Discovery-Engine.md](./02-Interaction-Discovery-Engine.md#4-data-contract--discoveredinteraction).

---

## 4. Platform enum mapping

| `audit_type` (API) | `platform` (blueprint) |
|--------------------|------------------------|
| `launch`, `adobe_launch` | `adobe_launch` |
| `gtm` | `gtm` |
| `aep_websdk` | `aep_websdk` |

---

## 5. Bootstrap & migration

### 5.1 Startup bootstrap (mirror existing)

```python
# main.py lifespan
bootstrap_audit_interaction_filters()
bootstrap_heal_interaction_mappings()
bootstrap_tracking_blueprint_registry()  # NEW
```

### 5.2 Seed source

`backend/services/tracking_blueprint_defaults.py` → `default_tracking_blueprint_rows()`

Idempotent insert: skip if `(interaction_filter_key, platform)` exists.

### 5.3 Migration script

Extend pattern from `migrate_interaction_tables_dev_to_live.py`:

1. `tracking_blueprint_registry`
2. Optional `discovered_interactions`
3. Optional scenario column alters

---

## 6. Caching

| Service | Pattern |
|---------|---------|
| `tracking_blueprint_registry` | In-memory cache like `audit_interaction_filter_service` |
| Invalidation | On `PUT /api/tracking/blueprints` |

---

## 7. Error responses

| HTTP | Condition |
|------|-----------|
| 404 | Blueprint not found for key + platform |
| 422 | Invalid `discovery_mode` or unknown `interaction_filter_key` in preview |
| 400 | Contract preview missing required element fields for bindings |

---

## 8. Related documents

- [Tracking Blueprint Registry](./03-Tracking-Blueprint-Registry.md)
- [Implementation Process](./10-Implementation-Process.md)
