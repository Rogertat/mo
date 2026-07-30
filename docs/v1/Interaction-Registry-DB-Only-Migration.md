# Interaction Registry — Database-Only Configuration Migration

> **Purpose:** Move audit interaction taxonomy and resolver mappings to a **single source of truth: the database**. Retire `audit_interaction_registry.json` as a runtime or deploy-time authority.  
> **Audience:** Backend engineers, DevOps, QA.  
> **Related:** [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) · [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) · [Interaction-Planned-Subtypes-Implementation.md](./Interaction-Planned-Subtypes-Implementation.md)

**Last updated:** 2026-06-29  
**Status:** Design / migration plan (not yet implemented)

---

## Table of contents

| Section | Topic |
|---------|--------|
| 1 | [Executive summary](#1-executive-summary) |
| 2 | [Problem: dual authority today](#2-problem-dual-authority-today) |
| 3 | [Target architecture](#3-target-architecture) |
| 4 | [What already reads from the DB](#4-what-already-reads-from-the-db) |
| 5 | [What still depends on JSON](#5-what-still-depends-on-json) |
| 6 | [Migration phases](#6-migration-phases) |
| 7 | [Operational workflows after migration](#7-operational-workflows-after-migration) |
| 8 | [Code changes checklist](#8-code-changes-checklist) |
| 9 | [Documentation updates](#9-documentation-updates) |
| 10 | [Testing & rollout](#10-testing--rollout) |
| 11 | [Risks & rollback](#11-risks--rollback) |
| A | [Appendix — current vs target data flow](#appendix-a--current-vs-target-data-flow) |

---

## 1. Executive summary

Interaction filter keys (subtypes), taxonomy metadata (`taxonomy_category_*`, `execution_profile`, `engine_gate`), and classification mappings **already power audits from the database** at runtime via `get_audit_interaction_filters()`.

The static file `backend/data/audit_interaction_registry.json` is **not** read during audits. It exists as a **seed and sync artifact** bundled with code deploys. That creates two authorities:

| Authority | Role today | Problem |
|-----------|------------|---------|
| **Database** | Runtime reads + API edits | Correct for production |
| **JSON file** | Bootstrap, backfill, explicit sync script | Can overwrite API edits; docs call it “source of truth” |

**Goal:** Database is the **only** authority. JSON is removed (or reduced to a one-time export used only by a migration, then deleted).

---

## 2. Problem: dual authority today

### 2.1 Runtime path (already correct)

```text
Audit / discovery / scope / capabilities
    → get_audit_interaction_filters()
    → load_audit_interaction_filters(session)
    → audit_interaction_filter_keys + audit_interaction_filter_mappings
```

No JSON on this path.

### 2.2 Seed / sync path (the problem)

```text
audit_interaction_registry.json
    → audit_interaction_filter_defaults.py (load_interaction_registry_seed)
    → seed_default_audit_interaction_filters()     [startup bootstrap]
    → sync_audit_interaction_filters_from_registry() [migration script]
    → backfill_taxonomy_on_existing_keys()         [fills null taxonomy from JSON]
```

### 2.3 Concrete failure modes

| Scenario | What happens |
|----------|----------------|
| Admin changes label or `engine_gate` via API | Runtime uses DB — **works** |
| Developer edits JSON and runs `sync_audit_interaction_registry_to_db.py` | **Overwrites** DB rows with JSON values |
| New subtype added only in JSON, not deployed | Missing until bootstrap runs on startup (inserts **new keys only**, does not update existing) |
| New subtype added only via API | Works at runtime; JSON drifts; next sync script run may revert or miss mappings |
| Docs say “edit registry JSON” | Engineers skip API/DB; confusion about real source of truth |

### 2.4 Principle after migration

> **If it affects an audit, it must live in the database and be changeable through the API (or a DB migration for schema-only changes).**  
> Code deploys ship **engines and collectors**, not taxonomy rows.

---

## 3. Target architecture

```text
┌─────────────────────────────────────────────────────────────────┐
│  Management surfaces (write)                                    │
│  • REST API  GET/PUT/PATCH /api/audit/interaction-filters     │
│  • Optional: admin UI (future)                                  │
│  • One-time SQL/Python migrations for bulk env promotion only   │
└────────────────────────────┬────────────────────────────────────┘
                             │ write
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  PostgreSQL / SQLite                                            │
│  • audit_interaction_filter_keys                                │
│  • audit_interaction_filter_mappings                            │
└────────────────────────────┬────────────────────────────────────┘
                             │ read (cached)
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  Runtime consumers                                              │
│  • audit_interaction_scope.py                                   │
│  • interaction_discovery/classifier.py                          │
│  • audit_interaction_taxonomy.py                                │
│  • audit_diagnosis_capabilities.py                              │
│  • interaction_crawl_logging.py                                 │
│  • GET /api/diagnosis/capabilities, audit start validation      │
└─────────────────────────────────────────────────────────────────┘

REMOVED from diagram:
  backend/data/audit_interaction_registry.json  (no seed, no sync)
```

### 3.1 Bootstrap behavior (target)

| Event | Target behavior |
|-------|-----------------|
| **Empty DB on startup** | Fail loudly **or** run a dedicated **one-time** migration that seeds from a frozen SQL dump / migration module — **not** from a live JSON file in `data/` |
| **Existing DB on startup** | **No** taxonomy insert/update from files; only `refresh_audit_interaction_filters()` to warm cache |
| **New subtype with code release** | Ship collector/probe code + **DB migration** (or API seed script run in CI/CD) that inserts the new key and mappings |
| **Env promotion (dev → test → prod)** | Use `migrate_interaction_tables_dev_to_*` style scripts that copy **DB rows**, not JSON |

### 3.2 What code still owns (not DB)

These remain in Python because they are **executable logic**, not configuration:

| Concern | Location | Why not DB |
|---------|----------|------------|
| Collector implementations | `interaction_discovery/collectors/` | Code |
| Probe runners | `interaction_probes/` | Code |
| `engine_gate` dispatch | `cta_tracking_engine.py`, etc. | Code must exist for gate to run |
| Mapping **kinds** (enum constants) | `audit_interaction_filter_defaults.py` → rename to `audit_interaction_filter_constants.py` | Schema contract |

Mapping **rows** (source_key → target_key) stay in DB. Mapping **kinds** stay as code constants.

---

## 4. What already reads from the DB

Confirm before changing anything — these paths are **already correct** and should not regress.

| Consumer | Entry point |
|----------|-------------|
| Interaction scope & engine gates | `services/audit_interaction_scope.py` |
| Discovery classification | `services/interaction_discovery/classifier.py` |
| Scenario taxonomy enrichment | `services/audit_interaction_taxonomy.py` |
| Diagnosis capabilities | `services/audit_diagnosis_capabilities.py` |
| Crawl logging labels | `services/interaction_crawl_logging.py` |
| Weighted scoring scope filter | `services/audit_weighted_scoring.py` |
| REST API | `routers/audit_interaction_filter_routes.py` |
| Cache layer | `services/audit_interaction_filter_service.py` |

**Tables:**

- `audit_interaction_filter_keys` — subtype registry + taxonomy + `engine_gate` + `execution_profile`
- `audit_interaction_filter_mappings` — resolver rows (`scenario_filter_key`, `link_kind_filter_key`, etc.)

---

## 5. What still depends on JSON

| File | JSON usage | Action |
|------|------------|--------|
| `backend/data/audit_interaction_registry.json` | Master seed payload | **Remove** after one-time export migration |
| `backend/services/audit_interaction_filter_defaults.py` | `load_interaction_registry_seed()`, `default_filter_keys()` | **Refactor** → constants only; delete JSON loader |
| `backend/repositories/audit_interaction_filter_repository.py` | `seed_default_*`, `sync_*_from_registry`, `backfill_taxonomy_*` | **Simplify** bootstrap; remove sync-from-JSON |
| `backend/services/audit_interaction_filter_service.py` | `sync_registry_audit_interaction_filters()` | **Remove** or repurpose as DB-to-DB only |
| `backend/migrations/sync_audit_interaction_registry_to_db.py` | CLI sync JSON → DB | **Deprecate / delete** |
| `backend/migrations/add_taxonomy_columns_*.py` | `TAXONOMY_BY_KEY` from JSON | **One-time**; do not add new JSON deps |
| `backend/migrations/migrate_interaction_tables_dev_to_*.py` | Fallback seed from JSON | **Switch** to source DB export only |
| `backend/tests/test_audit_interaction_filter_config.py` | Asserts default mapping rows from JSON | **Seed test DB** via fixtures or inline rows |
| Docs (multiple) | “Source of truth: JSON” | **Update** — see §9 |

---

## 6. Migration phases

### Phase 0 — Freeze & export (no behavior change)

**Goal:** Capture current production-equivalent rows before removing JSON.

1. Run against a DB that has the full taxonomy (after normal bootstrap):

   ```bash
   # Example: export keys (adapt to your DB tooling)
   python -m migrations.export_audit_interaction_filters --out backend/migrations/seed_data/audit_interaction_filters_snapshot.py
   ```

2. Create `backend/migrations/seed_data/audit_interaction_filters_snapshot.py` containing:
   - `FILTER_KEY_ROWS: list[dict]` — all columns for `audit_interaction_filter_keys`
   - `MAPPING_ROWS: list[dict]` — all columns for `audit_interaction_filter_mappings`

3. Add a test: snapshot row count ≥ current JSON key count; every `engine_gate` in code has a DB row.

**Deliverable:** Frozen seed module checked into git **once**. Not updated on every subtype change after go-live.

---

### Phase 1 — Stop JSON from mutating DB on startup

**Goal:** Startup never reads JSON for taxonomy.

| Step | Change |
|------|--------|
| 1.1 | In `seed_default_audit_interaction_filters()`: if tables empty, call `seed_from_snapshot()` instead of `default_filter_keys()` |
| 1.2 | Remove “insert missing keys from JSON” loop on non-empty DB — new keys come from migrations only |
| 1.3 | Remove `backfill_taxonomy_on_existing_keys()` JSON dependency — run as one-time migration instead |
| 1.4 | Keep `refresh_audit_interaction_filters()` on startup |

**`main.py` after Phase 1:**

```python
filter_inserted = bootstrap_audit_interaction_filters()  # empty DB only; snapshot seed
# No silent JSON merge on every deploy
```

---

### Phase 2 — Remove sync-from-JSON path

| Step | Change |
|------|--------|
| 2.1 | Delete `sync_audit_interaction_filters_from_registry()` |
| 2.2 | Delete `sync_registry_audit_interaction_filters()` from service |
| 2.3 | Delete `migrations/sync_audit_interaction_registry_to_db.py` |
| 2.4 | Rename `audit_interaction_filter_defaults.py` → `audit_interaction_filter_constants.py`; keep only `MAPPING_KIND_*` constants |

---

### Phase 3 — Delete JSON file

| Step | Change |
|------|--------|
| 3.1 | Delete `backend/data/audit_interaction_registry.json` |
| 3.2 | Update tests to use DB fixtures or snapshot module |
| 3.3 | Grep repo for `audit_interaction_registry` — zero runtime references |

---

### Phase 4 — Env promotion & new subtype process

**New subtype checklist (replaces “edit JSON”):**

1. **Code:** collector, probe, `engine_gate` handler (if new gate).
2. **DB migration** (idempotent upsert):

   ```python
   # migrations/add_subtype_foo_bar.py
   def upgrade(session):
       upsert_filter_key(session, key="foo_bar", label="...", engine_gate="...", ...)
       upsert_mappings(session, [...])
   ```

3. **Tests:** classifier resolves to new key; scope includes key; capabilities API lists it.
4. **Docs:** Interaction-Planned-Subtypes entry marked live.
5. **No JSON edit.**

**Env promotion (dev → test → prod):**

- Prefer copying rows from source environment DB.
- Do **not** re-import from JSON.
- Existing scripts: `migrate_interaction_tables_dev_to_test.py`, `migrate_interaction_tables_dev_to_live.py` — remove JSON fallbacks in Phase 2.

---

## 7. Operational workflows after migration

### 7.1 Change a label or deactivate a subtype

Use API:

```http
PATCH /api/audit/interaction-filters/keys/{key}
Content-Type: application/json

{ "label": "Updated label", "is_active": false }
```

Or bulk replace:

```http
PUT /api/audit/interaction-filters
```

Cache invalidates via `invalidate_audit_interaction_filters_cache()` on writes.

### 7.2 Add a planned subtype (go live)

| Step | Owner | Action |
|------|-------|--------|
| 1 | Backend | Ship collector + probe + engine_gate |
| 2 | Backend | Run idempotent DB migration (upsert key + mappings) |
| 3 | Backend | Set `engine_gate` to real gate (not `"planned"`) via migration or PATCH |
| 4 | QA | Verify `GET /api/diagnosis/capabilities` and audit scope picker |

### 7.3 Fresh local / CI database

```text
create_db_and_tables()
  → bootstrap_audit_interaction_filters()   # seeds from snapshot module if empty
  → refresh_audit_interaction_filters()
```

CI should **not** depend on `data/audit_interaction_registry.json`.

### 7.4 What admins must never do post-migration

- Edit a JSON file expecting runtime changes.
- Run a “sync registry to DB” script that overwrites production API edits.

---

## 8. Code changes checklist

### 8.1 Files to modify

| File | Change |
|------|--------|
| `services/audit_interaction_filter_constants.py` | New name; mapping kind constants only |
| `repositories/audit_interaction_filter_repository.py` | Snapshot seed; remove JSON sync/backfill |
| `services/audit_interaction_filter_service.py` | Remove `sync_registry_*` |
| `main.py` | Document bootstrap = empty DB only |
| `migrations/migrate_interaction_tables_dev_to_*.py` | Remove `default_filter_keys()` imports |
| `tests/conftest.py` / filter tests | DB fixture from snapshot |

### 8.2 Files to delete

| File | When |
|------|------|
| `backend/data/audit_interaction_registry.json` | Phase 3 |
| `migrations/sync_audit_interaction_registry_to_db.py` | Phase 2 |
| JSON loader functions in defaults module | Phase 2 |

### 8.3 Files to add

| File | Purpose |
|------|---------|
| `migrations/seed_data/audit_interaction_filters_snapshot.py` | One-time canonical seed for empty DBs |
| `migrations/export_audit_interaction_filters.py` | Optional CLI to regenerate snapshot from a live DB |
| `tests/test_audit_interaction_filter_bootstrap.py` | Empty DB seeds from snapshot; existing DB untouched |

### 8.4 Suggested `bootstrap_audit_interaction_filters()` (target)

```python
def bootstrap_audit_interaction_filters() -> int:
    with DatabaseSessionManager() as session:
        inserted = 0
        if count_audit_interaction_filter_keys(session) == 0:
            inserted = seed_audit_interaction_filters_from_snapshot(session)
        refresh_audit_interaction_filters(session)
        return inserted
```

No JSON. No merge of missing keys on non-empty DB (use explicit migrations for new keys).

---

## 9. Documentation updates

After implementation, update these files to state **DB is the sole source of truth**:

| Document | Current wording to fix |
|----------|----------------------|
| `Interaction-Categories-Technical-Guide.md` | “Source of truth: audit_interaction_registry.json” |
| `Interaction-Categories-Backend-Logic.md` | “Registry data: data/audit_interaction_registry.json” |
| `Interaction-Engine-Architecture.md` | “Registry JSON + seed keys” row in §14 |
| `Interaction-Planned-Subtypes-Implementation.md` | “Registry (audit_interaction_registry.json)” checklist |
| `filter_implementation.md` | Bootstrap section — clarify snapshot migration |
| `Interaction-Engine-Taxonomy-Implementation.md` | Phase 3 seed data — point to DB migration |

**Replacement wording:**

> **Source of truth:** `audit_interaction_filter_keys` and `audit_interaction_filter_mappings` tables. Managed via `/api/audit/interaction-filters`. Empty databases are initialized from `migrations/seed_data/audit_interaction_filters_snapshot.py` (one-time seed, not runtime).

---

## 10. Testing & rollout

### 10.1 Pre-migration verification

- [ ] Export snapshot from staging; row counts match JSON (`filter_keys`, `mappings`).
- [ ] Full pytest suite green with DB fixtures.
- [ ] Manual audit with full `interaction_scope` on staging.

### 10.2 Post-migration verification

| Test | Expected |
|------|----------|
| Empty DB bootstrap | All keys/mappings from snapshot; no JSON read |
| Existing DB restart | Zero row changes; cache warms |
| PATCH key label | Audit UI/capabilities show new label |
| Add key via migration only | New subtype appears in scope picker |
| Classifier unit tests | Same keys as before migration |
| `grep audit_interaction_registry` | Only historical mentions in changelog/docs |

### 10.3 Rollout order

1. Deploy Phase 0 snapshot + export script (JSON still present).
2. Deploy Phase 1 (startup stops JSON merge) — **low risk**.
3. Deploy Phase 2–3 (remove sync + JSON) — **coordinate with ops**.
4. Update docs (§9).

---

## 11. Risks & rollback

| Risk | Mitigation |
|------|------------|
| Empty new environment gets no taxonomy | Snapshot module required in repo; bootstrap fails loud if missing |
| Lost JSON edits not in DB | Run export **before** Phase 3; compare snapshot to JSON |
| New subtype forgotten at deploy | CI check: planned subtypes in code have matching migration |
| API edits overwritten | Remove sync script; never reintroduce JSON upsert |

**Rollback:** Revert to previous release tag; JSON file restored from git history; run one-time sync script **only if** DB was corrupted — document as break-glass, not routine.

---

## Appendix A — Current vs target data flow

### Current (dual authority)

```mermaid
flowchart TB
    JSON["audit_interaction_registry.json"]
    API["REST API PUT/PATCH"]
    DB[("audit_interaction_filter_* tables")]
    RT["Runtime: audits, classifier, scope"]

    JSON -->|"bootstrap / sync / backfill"| DB
    API --> DB
    DB --> RT
```

### Target (DB only)

```mermaid
flowchart TB
    SNAP["seed_data snapshot module\n(empty DB only)"]
    MIG["Idempotent DB migrations\n(new subtypes)"]
    API["REST API"]
    DB[("audit_interaction_filter_* tables")]
    RT["Runtime: audits, classifier, scope"]

    SNAP -->|"once, if empty"| DB
    MIG --> DB
    API --> DB
    DB --> RT
```

---

## Appendix B — API reference (management)

Base path: `/api/audit/interaction-filters`

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/interaction-filters` | Full registry + resolved mapping dicts |
| PUT | `/interaction-filters` | Replace entire config |
| GET | `/interaction-filters/keys` | Active keys only |
| GET | `/interaction-filters/keys/{key}` | Single key + heal issue types |
| POST | `/interaction-filters/keys` | Create key |
| PATCH | `/interaction-filters/keys/{key}` | Update key |
| DELETE | `/interaction-filters/keys/{key}` | Deactivate key |
| POST/PATCH/DELETE | `/interaction-filters/mappings[...]` | Manage resolver rows |

Implementation: `backend/routers/audit_interaction_filter_routes.py`

---

## Appendix C — Comparison with other registries

The same dual-authority pattern exists elsewhere. This migration can be a template:

| Registry | JSON/defaults file | DB table | Target |
|----------|-------------------|----------|--------|
| Interaction filters | `audit_interaction_registry.json` | `audit_interaction_filter_*` | **This doc** |
| Heal mappings | `heal_interaction_defaults.py` | `heal_interaction_mappings` | Future: DB-only |
| Tracking blueprints | `tracking_blueprint_defaults.py` | `tracking_blueprints` | Future: DB-only |

Interaction filters are the highest priority because taxonomy changes frequently and the API already exists.

---

*End of document.*
