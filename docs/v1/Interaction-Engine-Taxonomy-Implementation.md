# Interaction Engine — Taxonomy Implementation Guide

> **Purpose:** Step-by-step technical guide to implement **Category → Subtype → Engine** taxonomy and close gaps documented in [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) §13–§14.  
> **Audience:** Backend and frontend engineers.  
> **Prerequisite:** Read architecture §4 (taxonomy registry) before starting.

**Last updated:** 2026-06-23

---

## Table of contents

| Phase | Topic |
|-------|--------|
| 0 | [Overview & principles](#0-overview--principles) |
| 1 | [P0 — Fix results display fallback](#phase-1-p0--fix-results-display-fallback) |
| 2 | [P1 — Database model & migration](#phase-2-p1--database-model--migration) |
| 3 | [P1 — Seed data (15 keys)](#phase-3-p1--seed-data-15-keys) |
| 4 | [P1 — Backend wiring](#phase-4-p1--backend-wiring) |
| 5 | [P1 — Frontend wiring](#phase-5-p1--frontend-wiring) |
| 6 | [P1 — execution_profile & scope runner](#phase-6-p1--execution_profile--scope-runner) |
| 7 | [P1 — Out-of-scope filtering](#phase-7-p1--out-of-scope-filtering) |
| 8 | [P1 — Engine & platform parity](#phase-8-p1--engine--platform-parity) |
| 9 | [Testing & rollout](#phase-9--testing--rollout) |
| A | [Adding a new subtype later](#appendix-a--adding-a-new-subtype-later) |

---

## 0. Overview & principles

### What you are building

```text
Category (taxonomy_category_*)
    ↓
Subtype (key + label)          ← interaction_scope, interaction_filter_key
    ↓
Engine (engine_gate)           ← sub-engine dispatch
    ↓
Resolver (mappings table)      ← unchanged for existing 15 keys
```

### What does NOT change

| Item | Reason |
|------|--------|
| `audit_interaction_filter_mappings` rows for 15 keys | Classification already works |
| `interaction_scope` API shape | Still list of subtype keys: `["cta", "hover"]` |
| Sub-engine modules (`cta_tracking_engine.py`, probes, …) | Same engines; taxonomy is routing metadata |
| Stable `key` values (`cta`, `page_load`, …) | Avoid breaking stored audits |

### Implementation phases (recommended order)

| Order | Phase | Effort | Blocks |
|-------|-------|--------|--------|
| 1 | P0 results display | ~2h | — |
| 2 | Model + migration + backfill | ~4h | Phases 3–5 |
| 3 | Seed + backend API | ~4h | Phase 5 |
| 4 | Frontend grouped picker | ~4h | — |
| 5 | `execution_profile` + scope runner | ~6h | — |
| 6 | Out-of-scope by `interaction_filter_key` | ~4h | — |
| 7 | Engine parity (hover, search, AEP probes) | ~2–5 days | Separate track |

---

## Phase 1: P0 — Fix results display fallback

**Problem:** `enrichAuditRow()` in `frontend/lib/audit-interaction-utils.ts` calls `deriveInteractionType()` (regex) when `interaction_filter_key` is null.

**File:** `frontend/lib/audit-interaction-utils.ts`

### Change

```typescript
// Before
const interactionType = filterKey ? getFilterKeyLabelSync(filterKey) : derivedInteractionType

// After
const interactionType = filterKey ? getFilterKeyLabelSync(filterKey) : "Unclassified"
```

### Keep `deriveInteractionType` only where explicitly needed

- Heal validation paths may still use it — audit `audit-adobe-heal-validation.ts` separately.
- Do **not** use it for results table filtering or interaction-type dropdown options.

### Verify

- Row with `interaction_filter_key: null` shows **Unclassified**.
- Row with `interaction_filter_key: "text_link"` shows label from API (e.g. Text Link Click after seed update).
- `frontend/tests/lib/audit-interaction-utils.test.ts` — update expectations for null-key rows.

---

## Phase 2: P1 — Database model & migration

### 2.1 Extend SQLModel

**File:** `backend/models.py` — `AuditInteractionFilterKeyDB`

Add fields:

```python
taxonomy_category_key: Optional[str] = Field(default=None, max_length=64, index=True)
taxonomy_category_label: Optional[str] = Field(default=None, max_length=128)
taxonomy_category_sort_order: int = Field(default=0)
execution_profile: Optional[str] = Field(default=None, max_length=16)  # light | medium | heavy
```

Update docstring from `14-type taxonomy` to `interaction taxonomy with category grouping`.

### 2.2 Migration script

**New file:** `backend/migrations/add_taxonomy_columns_to_audit_interaction_filter_keys.py`

Follow pattern from `drop_detection_status_from_audit_interaction_filter_keys.py` (SQLite + MySQL).

**Columns to add:**

| Column | SQLite | MySQL |
|--------|--------|-------|
| `taxonomy_category_key` | `VARCHAR(64)` | `VARCHAR(64) NULL` |
| `taxonomy_category_label` | `VARCHAR(128)` | `VARCHAR(128) NULL` |
| `taxonomy_category_sort_order` | `INTEGER DEFAULT 0` | `INT DEFAULT 0` |
| `execution_profile` | `VARCHAR(16)` | `VARCHAR(16) NULL` |

Use `PRAGMA table_info` / `INFORMATION_SCHEMA` to skip if column already exists.

### 2.3 Backfill existing rows

In the same migration (or `backend/scripts/backfill_interaction_taxonomy.py`), run UPDATE per canonical mapping:

```python
TAXONOMY_BY_KEY = {
    "cta": ("click", "Click Interactions", 1, "heavy"),
    "text_link": ("click", "Click Interactions", 1, "heavy"),
    # ... all 15 keys — see Phase 3 table
}
```

Also update `label` to target subtype names where they differ from legacy seed.

### 2.4 Bootstrap patch for new installs

**File:** `backend/repositories/audit_interaction_filter_repository.py`

In `seed_default_audit_interaction_filters()`, pass taxonomy fields when creating `AuditInteractionFilterKeyDB` rows.

For **existing** DBs that already have keys but null taxonomy: add `backfill_taxonomy_on_existing_keys(session)` called from bootstrap or migration — update rows where `taxonomy_category_key IS NULL` without overwriting admin edits (only when null).

### Verify

```bash
cd backend
python migrations/add_taxonomy_columns_to_audit_interaction_filter_keys.py
python -c "from database import DatabaseSessionManager; from sqlmodel import select; from models import AuditInteractionFilterKeyDB; \
with DatabaseSessionManager() as s: rows = s.exec(select(AuditInteractionFilterKeyDB)).all(); \
print([(r.key, r.taxonomy_category_key) for r in rows])"
```

All 15 keys should have non-null `taxonomy_category_key`.

---

## Phase 3: P1 — Seed data (15 keys)

**File:** `backend/services/audit_interaction_filter_defaults.py`

Replace `DEFAULT_FILTER_KEYS` entries with full taxonomy. Canonical values:

| key | label | engine_gate | taxonomy_category_key | taxonomy_category_label | cat_sort | sort_order | execution_profile |
|-----|-------|-------------|----------------------|-------------------------|----------|------------|-------------------|
| `cta` | CTA Click | `cta_tracking` | `click` | Click Interactions | 1 | 0 | `heavy` |
| `text_link` | Text Link Click | `cta_tracking` | `click` | Click Interactions | 1 | 1 | `heavy` |
| `logo_home` | Logo / Home Click | `cta_tracking` | `click` | Click Interactions | 1 | 2 | `heavy` |
| `click_phone` | Click to Phone | `cta_tracking` | `click` | Click Interactions | 1 | 3 | `light` |
| `click_whatsapp` | Click to WhatsApp | `cta_tracking` | `click` | Click Interactions | 1 | 4 | `light` |
| `click_to_top` | Click to Top | `click_to_top_probe` | `click` | Click Interactions | 1 | 5 | `light` |
| `hero_banner` | Hero Banner Click | `cta_tracking` | `click` | Click Interactions | 1 | 6 | `heavy` |
| `form` | Form Interaction | `form_tracking` | `form` | Form Interactions | 2 | 0 | `medium` |
| `search` | Site Search | `internal_search` | `search` | Search Interactions | 3 | 0 | `medium` |
| `dropdown` | Dropdown Menu | `dropdown_probe` | `navigation` | Navigation Interactions | 4 | 0 | `light` |
| `page_load` | Page Load | `infrastructure_audit` | `page_lifecycle` | Page Lifecycle Interactions | 5 | 0 | `light` |
| `scroll` | Scroll Depth | `scroll_depth` | `engagement` | Engagement Interactions | 6 | 0 | `medium` |
| `hover` | Hover | `hover_probe` | `engagement` | Engagement Interactions | 6 | 1 | `light` |
| `popup` | Pop-up Open | `cta_tracking` | `overlay_modal` | Overlay & Modal Interactions | 7 | 0 | `heavy` |
| `location` | Location Click | `location_probe` | `location` | Location Interactions | 8 | 0 | `light` |

**Note:** `click_phone` / `click_whatsapp` keep `engine_gate: cta_tracking` but `execution_profile: light` so scope runner can route to probes without full CTA sweep.

**Do not change** `default_audit_interaction_filter_mapping_rows()` unless adding new subtype keys.

---

## Phase 4: P1 — Backend wiring

### 4.1 In-memory model

**File:** `backend/services/audit_interaction_filter_mappings.py`

Extend `AuditInteractionFilterKey` dataclass:

```python
taxonomy_category_key: Optional[str] = None
taxonomy_category_label: Optional[str] = None
taxonomy_category_sort_order: int = 0
execution_profile: Optional[str] = None
```

Update:

| Method | Change |
|--------|--------|
| `to_api_dict()` | Include taxonomy + `execution_profile` on each `filter_keys` item |
| `from_rows()` | Read taxonomy fields from DB rows |
| `from_api_dict()` | Parse taxonomy fields from PUT/POST payload |

Optional helper on `AuditInteractionFilters`:

```python
def to_taxonomy_groups(self) -> List[Dict[str, Any]]:
    """Build category → interactions[] for optional API field."""
    groups: Dict[str, Dict] = {}
    for item in self.filter_keys:
        if not item.is_active:
            continue
        cat = item.taxonomy_category_key or "_uncategorized"
        if cat not in groups:
            groups[cat] = {
                "category_key": cat,
                "category_label": item.taxonomy_category_label or cat,
                "sort_order": item.taxonomy_category_sort_order,
                "interactions": [],
            }
        groups[cat]["interactions"].append({...})
    return sorted(groups.values(), key=lambda g: (g["sort_order"], g["category_key"]))
```

Expose as optional `taxonomy` key in `to_api_dict()` (frontend can also group client-side).

### 4.2 Repository

**File:** `backend/repositories/audit_interaction_filter_repository.py`

Update all paths that create/update `AuditInteractionFilterKeyDB`:

- `seed_default_audit_interaction_filters`
- `replace_audit_interaction_filters`
- `create_filter_key_row`
- `update_filter_key_row` — add taxonomy fields to allowed patch list

### 4.3 API routes

**File:** `backend/routers/audit_interaction_filter_routes.py`

Extend Pydantic payloads:

```python
class FilterKeyPayload(BaseModel):
    # existing fields ...
    taxonomy_category_key: Optional[str] = None
    taxonomy_category_label: Optional[str] = None
    taxonomy_category_sort_order: int = 0
    execution_profile: Optional[str] = None
```

Include fields in GET responses for `/interaction-filters/keys` and `/interaction-filters/keys/{key}`.

### 4.4 Tests

**File:** `backend/tests/test_audit_interaction_filter_config.py`

Add tests:

- `from_rows` preserves taxonomy fields
- `to_api_dict` round-trips taxonomy
- Seed row for `popup` has `taxonomy_category_key == "overlay_modal"`

### Verify

```http
GET /api/audit/interaction-filters
```

Response `filter_keys[0]` must include `taxonomy_category_key`, `taxonomy_category_label`, `taxonomy_category_sort_order`.

---

## Phase 5: P1 — Frontend wiring

### 5.1 Types & API normalization

**File:** `frontend/lib/audit-interaction-filter-config.ts`

Extend `AuditInteractionFilterKeySpec`:

```typescript
export type AuditInteractionFilterKeySpec = {
  key: string
  label: string
  description?: string | null
  engine_gate?: string | null
  taxonomy_category_key?: string | null
  taxonomy_category_label?: string | null
  taxonomy_category_sort_order?: number
  execution_profile?: string | null
  is_active: boolean
  sort_order: number
  heal_issue_types?: readonly string[]
}
```

Update `normalizeApiPayload`, `auditInteractionFiltersStateToApiPayload`.

### 5.2 Grouping helper

**File:** `frontend/lib/audit-interaction-filter-taxonomy.ts`

```typescript
export type InteractionTaxonomyGroup = {
  categoryKey: string
  categoryLabel: string
  sortOrder: number
  interactions: AuditInteractionFilterKeySpec[]
}

export function groupFilterKeysByCategory(
  keys: AuditInteractionFilterKeySpec[]
): InteractionTaxonomyGroup[] {
  const map = new Map<string, InteractionTaxonomyGroup>()
  for (const item of keys) {
    const catKey = item.taxonomy_category_key?.trim() || "_uncategorized"
    if (!map.has(catKey)) {
      map.set(catKey, {
        categoryKey: catKey,
        categoryLabel: item.taxonomy_category_label?.trim() || catKey,
        sortOrder: item.taxonomy_category_sort_order ?? 0,
        interactions: [],
      })
    }
    map.get(catKey)!.interactions.push(item)
  }
  return [...map.values()]
    .sort((a, b) => a.sortOrder - b.sortOrder || a.categoryLabel.localeCompare(b.categoryLabel))
    .map((g) => ({
      ...g,
      interactions: g.interactions
        .slice()
        .sort((a, b) => a.sort_order - b.sort_order || a.label.localeCompare(b.label)),
    }))
}
```

### 5.3 Grouped scope picker

**File:** `frontend/components/interaction-scope-picker.tsx`

Replace flat `filterOptions.map` with:

```tsx
{groupFilterKeysByCategory(filterOptions).map((group) => (
  <div key={group.categoryKey} className="mb-3">
    <p className="text-xs font-semibold text-gray-600 mb-1.5">{group.categoryLabel}</p>
    <div className="flex flex-wrap gap-2">
      {group.interactions.map((option) => (
        // existing Button chip — onClick still toggles option.key
      ))}
    </div>
  </div>
))}
```

`onChange` still emits **subtype keys only** — never category keys.

Optional: category-level “select all in group” button.

### 5.4 Admin settings

**File:** `frontend/components/audit-interaction-filters-settings.tsx`

Add inputs per key row:

- `taxonomy_category_key`
- `taxonomy_category_label`
- `taxonomy_category_sort_order`
- `execution_profile` (select: light / medium / heavy)

### Verify

- Wizard shows 8 category sections with subtype chips underneath.
- Selecting CTA + Hover sends `interaction_scope: ["cta", "hover"]`.
- Admin save/load round-trips taxonomy fields.

---

## Phase 6: P1 — execution_profile & scope runner

**Goal:** Remove hard-coded frozensets in `audit_interaction_scope.py`.

**File:** `backend/services/audit_interaction_scope.py`

### 6.1 Replace frozensets with DB lookup

```python
def _keys_with_execution_profile(
    profile: str,
    session=None,
) -> frozenset[str]:
    filters = get_audit_interaction_filters(session)
    return frozenset(
        item.key
        for item in filters.filter_keys
        if item.is_active and (item.execution_profile or "").strip() == profile
    )

def full_cta_tracking_enabled(runner, audit_logger=None) -> bool:
    heavy_click_keys = _keys_with_execution_profile("heavy")
    return scope_includes_any_key(runner, heavy_click_keys)

def interaction_probes_enabled(runner, audit_logger=None) -> bool:
    light_keys = _keys_with_execution_profile("light")
    matched = set(runner.interaction_scope or []).intersection(light_keys)
    # ... existing probe gate logic
```

### 6.2 Remove `hover` from heavy profile until `hover_probe` exists

Set `hover` → `execution_profile: light` in seed (Phase 3). Remove `hover` from `FULL_CTA_TRACKING_KEYS` when deleting frozenset.

### 6.3 Deprecate constants

Delete or thin-wrap:

```python
# FULL_CTA_TRACKING_KEYS — remove after execution_profile wired
# INTERACTION_PROBE_KEYS — remove after execution_profile wired
```

### Verify

- `interaction_scope: ["click_phone"]` → probes only, no full CTA.
- `interaction_scope: ["cta", "text_link"]` → full CTA runs once.
- `interaction_scope: ["hover"]` → does **not** run full CTA (after hover removed from heavy).

---

## Phase 7: P1 — Out-of-scope filtering

**File:** `backend/services/audit_interaction_scope.py`

Replace `filter_out_of_scope_interaction_scenarios` implementation:

```python
def filter_out_of_scope_interaction_scenarios(
    scenarios: Sequence[Dict[str, Any]],
    runner: Optional[InteractionScopeRunner],
) -> List[Dict[str, Any]]:
    if not runner or not runner.is_scoped:
        return list(scenarios)

    allowed = set(runner.interaction_scope or [])
    filtered: List[Dict[str, Any]] = []
    for scenario in scenarios:
        key = str(scenario.get("interaction_filter_key") or "").strip()
        if not key:
            # Infrastructure / unclassified — keep or drop per product rule
            filtered.append(scenario)
            continue
        if key in allowed:
            filtered.append(scenario)
    return filtered
```

**Prerequisite:** All sub-engines must call `apply_interaction_filter_keys()` **before** this filter runs (already true for probes path; verify CTA/form/scroll).

Remove or keep `is_click_tracking_scenario_id` only for legacy tests during transition.

### Verify

- Scope `["form"]` only → no CTA scenario rows in persisted results.
- Scope `["click_phone"]` → phone probe rows kept; generic CTA rows dropped.

---

## Phase 8: P1 — Engine & platform parity

Separate track — can run in parallel after Phase 6.

| Task | File(s) | Approach |
|------|---------|----------|
| `hover_probe` | New `interaction_probes/hover_probe.py`, wire in `runner.py` | Lightweight hover + beacon check; remove hover from CTA path |
| Launch/GTM search | `advanced_analytics_audit_engine.py` | Port pattern from `aep_websdk_audit_engine._try_internal_search` |
| AEP probes | `aep_websdk_audit_engine.py` | Call `run_interaction_probes` when `interaction_probes_enabled` |
| Capabilities API | New route `GET /api/diagnosis/capabilities?audit_type=launch` | Return matrix from DB + platform flags; UI disables unsupported subtypes |

Document platform matrix updates in architecture §10 when each lands.

---

## Phase 9 — Testing & rollout

### Backend tests

| Test | File |
|------|------|
| Taxonomy seed shape | `test_audit_interaction_filter_config.py` |
| `execution_profile` gating | `test_audit_interaction_scope_emit.py` |
| Out-of-scope by filter key | Extend `test_audit_interaction_scope_emit.py` |
| API GET includes taxonomy | New route test or extend filter config test |

### Frontend tests

| Test | File |
|------|------|
| `groupFilterKeysByCategory` | New test in `audit-interaction-filter-taxonomy` or utils |
| Unclassified display | `audit-interaction-utils.test.ts` |

### Manual QA checklist

- [ ] Fresh DB bootstrap: 15 keys with taxonomy columns populated
- [ ] Existing DB migration: backfill without duplicating keys
- [ ] Wizard grouped UI; scope POST uses subtype keys only
- [ ] Audit with `["popup"]` only runs overlay-related engines (CTA gate)
- [ ] Results: classified rows show subtype label; null key shows Unclassified
- [ ] Admin PUT preserves taxonomy edits
- [ ] Multi-instance: two deployments can differ in taxonomy without code fork

### Rollout order

1. Deploy backend (migration + API) — old frontend ignores new fields
2. Deploy frontend grouped picker
3. Deploy scope runner + out-of-scope changes (may change which rows appear — communicate to QA)
4. Engine parity releases independently

---

## Appendix A — Adding a new subtype later

Example: add `card_click` under Click Interactions.

| Step | Action |
|------|--------|
| 1 | Insert row via admin API or seed patch |
| 2 | Set `taxonomy_category_key: click`, `engine_gate: cta_tracking`, `execution_profile: heavy` |
| 3 | Add resolver mapping (`placement_filter_key: card → card_click` or `scenario_filter_key`) |
| 4 | Extend CTA collector to emit `element_metadata.placement_id: card` |
| 5 | Set `is_active: true` when collector is ready |
| 6 | No taxonomy redesign — no new top-level category |

For **planned** subtypes shown greyed in UI: insert with `is_active: false`; picker skips inactive keys (already filtered by `getActiveFilterKeysSync`).

---

## Related documents

| Document | Role |
|----------|------|
| [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) | Target architecture, canonical mapping, gaps §13–§14 |
| [diagnose-modular-architecture.md](./diagnose-modular-architecture.md) | Parent Diagnose workflow |
| [filter_implementation.md](./filter_implementation.md) | Legacy filter module notes |

---

*When a phase is completed, update the Status column in architecture §4 checklist and §14 implementation status.*
