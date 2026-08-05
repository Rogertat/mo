# Tracking Blueprint Registry

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Parent:** [README](./README.md)  
**Prev:** [Interaction Discovery Engine](./02-Interaction-Discovery-Engine.md)  
**Next:** [Tracking Contract Generator](./04-Tracking-Contract-Generator.md)

---

## 1. Feature purpose

The **Tracking Blueprint Registry** is the **single source of truth** that answers:

> For interaction subtype X on platform Y, what tracking **should** exist?

It centralizes decisions currently scattered across:

- `frontend/lib/audit-interaction-utils.ts` (`buildDefaultTechnicalFixDataLayerObject`)
- Industry KPI metric definitions
- Implicit product convention (`internalcampaignClick` for all clicks)

### Improvement over today

| Today | Improved |
|-------|----------|
| Event names in frontend fallback code | DB-backed registry per subtype + platform |
| All `Click` types share one generic snippet | Subtype-specific fields and category literals |
| Heal matching searches industry KPIs only | Blueprint defines deploy contract directly |
| No admin surface for tracking semantics | CRUD API + seed bootstrap |
| Adding subtype requires code change | Add registry row + mapping |

---

## 2. Relationship to existing tables

```text
audit_interaction_filter_keys     WHAT subtypes exist + which engine runs
audit_interaction_filter_mappings HOW to classify DOM → subtype
heal_interaction_mappings         HOW scenario → coarse heal interaction
tracking_blueprint_registry       WHAT tracking contract template per subtype  ← NEW
```

**Foreign key:** `tracking_blueprint_registry.interaction_filter_key` → `audit_interaction_filter_keys.key`

---

## 3. Database schema

**Table:** `tracking_blueprint_registry`

| Column | Type | Purpose |
|--------|------|---------|
| `id` | int PK | |
| `interaction_filter_key` | varchar(32) | Subtype key |
| `platform` | varchar(32) | `adobe_launch` \| `gtm` \| `aep_websdk` |
| `coarse_interaction` | varchar(32) | `Click`, `Form`, `Page Load`, … |
| `datalayer_event_name` | varchar(128) | e.g. `internalcampaignClick` |
| `datalayer_root` | varchar(64) | e.g. `internalCampaign` |
| `event_trigger_type` | varchar(32) | `click`, `submit`, `pageload`, `scroll` |
| `beacon_type` | varchar(16) | `page` \| `link` (Adobe only) |
| `required_fields` | JSON | `["ctatext", "category"]` |
| `optional_fields` | JSON | `["slot", "title"]` |
| `field_bindings` | JSON | Field → binding expression |
| `dimension_mappings` | JSON | Deploy dimension paths |
| `scenario_id` | varchar(64) | e.g. `click_to_phone_tracking` |
| `issue_types` | JSON | `["Button / CTA"]` |
| `is_active` | bool | |
| `sort_order` | int | |
| `updated_at` | datetime | |

**Unique:** `(interaction_filter_key, platform)`

---

## 4. API shape

### 4.1 List blueprints

```http
GET /api/tracking/blueprints?platform=adobe_launch
```

```json
{
  "blueprints": [
    {
      "interaction_filter_key": "click_phone",
      "platform": "adobe_launch",
      "label": "Click to Phone",
      "coarse_interaction": "Click",
      "contract": {
        "datalayer_event_name": "internalcampaignClick",
        "datalayer_root": "internalCampaign",
        "event_trigger_type": "click",
        "beacon_type": "link",
        "required_fields": ["ctatext", "category"],
        "optional_fields": ["title", "slot"],
        "field_bindings": {
          "ctatext": "element.text",
          "category": "literal:Phone Click",
          "title": "element.text",
          "slot": "element.placement_id"
        },
        "dimension_mappings": [
          { "name": "CTA Text", "data_layer_path": "internalCampaign.ctatext" },
          { "name": "Category", "data_layer_path": "internalCampaign.category" }
        ]
      },
      "heal": {
        "scenario_id": "click_to_phone_tracking",
        "issue_types": ["Button / CTA"]
      }
    }
  ]
}
```

### 4.2 Admin replace

```http
PUT /api/tracking/blueprints
```

Same envelope as GET — instance-agnostic configuration.

---

## 5. Field binding expressions

Bindings resolve at contract generation time from `DiscoveredInteraction.element`:

| Expression | Resolves to |
|------------|-------------|
| `element.text` | Visible text or aria-label |
| `element.href` | href attribute |
| `element.nearest_heading` | Nearest h1–h6 |
| `element.placement_id` | Detected placement |
| `literal:Phone Click` | Fixed string |
| `literal:Internal Campaign` | Fixed category for generic CTA |

**No regex on evidence text.** Bindings are declarative in registry only.

---

## 6. Seed catalog — Adobe Launch (15 keys)

| `interaction_filter_key` | `datalayer_event_name` | `datalayer_root` | `event_trigger_type` | `beacon_type` | Category literal |
|--------------------------|------------------------|------------------|----------------------|---------------|------------------|
| `page_load` | `pageLoad` | `page` | `pageload` | `page` | — |
| `cta` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Internal Campaign |
| `text_link` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Text Link |
| `hero_banner` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Hero Banner |
| `logo_home` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Logo / Home |
| `click_phone` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Phone Click |
| `click_whatsapp` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | WhatsApp Click |
| `popup` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Pop-up |
| `dropdown` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Dropdown |
| `location` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Location |
| `click_to_top` | `internalcampaignClick` | `internalCampaign` | `click` | `link` | Back to Top |
| `form` | `formStart`* | `form` | `focus` | `link` | — |
| `scroll` | `scrollDepth` | `scroll` | `scroll` | `link` | — |
| `search` | `search` | `search` | `submit` | `link` | — |
| `hover` | `hover` | `hover` | `mouseover` | `link` | — |

\* Form uses phase-specific blueprints in full rollout (`formStart`, `formSubmit`, …).

### 6.1 GTM differences

| Field | GTM pattern |
|-------|-------------|
| `datalayer_event_name` | `cta_click`, `form_start`, `search` |
| `datalayer_root` | flat (`link_text`, `link_url`) |
| `beacon_type` | null (GA4 event) |

Seed from existing GTM branch in `buildDefaultTechnicalFixDataLayerObject`.

---

## 7. Code modules (target)

```text
backend/services/
    tracking_blueprint_registry.py    # load/cache, get_blueprint(key, platform)
    tracking_blueprint_defaults.py    # default_blueprint_rows() for bootstrap
    tracking_blueprint_service.py     # DB CRUD (mirror audit_interaction_filter_service)

backend/routers/
    tracking_blueprint_routes.py

frontend/lib/
    tracking-blueprint-api.ts
```

**Bootstrap:** `bootstrap_tracking_blueprint_registry()` in `main.py` (mirror heal/taxonomy bootstrap).

---

## 8. Consumption map

| Consumer | Uses blueprint for |
|----------|-------------------|
| Contract Generator | Template + field_bindings |
| Comparator | Expected event, fields, beacon_type |
| Goal Generator | `datalayer_event_name`, dimensions, trigger |
| autotag | Via generated Define Goals (unchanged builder) |
| Technical fix UI | `expected_datalayer_push` JSON |
| Admin UI | Edit semantics per instance |

---

## 9. Extending to new subtypes

To add subtype #16 (e.g. `card_click`):

1. Insert `audit_interaction_filter_keys` row
2. Add classifier/collector signal + `audit_interaction_filter_mappings`
3. Insert `tracking_blueprint_registry` rows per platform
4. Add probe or extend CTA engine verification
5. Seed tests

**No changes** to `autotag_main.py` if contract fields are complete.

---

## 10. Implementation checklist

- [ ] `TrackingBlueprintDB` model
- [ ] Migration / bootstrap seed
- [ ] `tracking_blueprint_registry.py` with in-memory cache
- [ ] `GET` / `PUT /api/tracking/blueprints`
- [ ] Seed 15 × `adobe_launch` rows
- [ ] Unit tests: get_blueprint, missing key returns null
- [ ] Deprecation plan for hardcoded frontend fallbacks

---

## 11. Related documents

- [Tracking Contract Generator](./04-Tracking-Contract-Generator.md)
- [API & Data Model](./09-API-Data-Model.md)
