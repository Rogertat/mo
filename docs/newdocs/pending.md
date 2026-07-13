# Pending work — Index

> **Generated from codebase review vs** [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md)  
> **Date:** 2026-07-13  
> **Overall:** Step 1 ~**100%** · Step 2 ~**100%** · Step 3 planned stories ~**100%** (with known debt)

Use the detailed checklists below to close remaining work. Check boxes in those files as you finish items.

---

## Documents to complete

| File | What to finish |
|------|----------------|
| **[pending-step1.md](./pending-step1.md)** | **Done** — root cleanup, Goals persistence, job queue, `core/` shims, `db/query` entities |
| **[pending-step2.md](./pending-step2.md)** | **Done** — renames, shims, registry audit/deploy/scan, publish Option B, deploy_client, proof defaults |
| **[pending-deferred.md](./pending-deferred.md)** | 27 pytest failures, fat controller thinning, deploy greenfield split, optional post-phase work |

---

## Highest-priority checklist (quick view)

### Step 1

- [x] Move/merge root `admin.py`, `analytics_service.py`, `data_layer.py`
- [x] Implement real `GoalsManager.save_platform_selection` (persists to `project_analytics_tool`)
- [x] Wire `InMemoryJobQueue` to at least one production route (GTM heal)
- [x] Delete leftover `core/*` re-export shims after import flip
- [x] Extract `db/query/{project,user,deploy_request,audit,activity}_queries.py`

### Step 2

- [x] Add aliases: `ContractChecker`, `DataLayerChecker`, `GtmDataLayerReader`
- [x] Meet shim-removal gate (only `database.py` allowed long-term)
- [x] Wire registry `audit` (publish Option B — inside heal)
- [x] Finish Launch `deploy_client` extraction from `adobe_aep_controller.py`
- [x] Wire registry `deploy` / `scan` slots
- [x] Proof defaults: opt-in / separate endpoint (not inline)

### Deferred

- [ ] Triage/fix **27** unrelated pytest failures
- [ ] Thin fat controllers (`autotag`, `base`, `mapping`, `adobe_aep`)
- [ ] Split `core/deploy/orchestrator.py` greenfield Launch/GTM/AEP

---

## STEP 3 — Done (reference)

Planned phases **3.0–3.7** are complete for the Step 3 epic. Evidence:

| Phase | Status | Evidence |
|-------|--------|----------|
| **3.0** Unified manifest | **Done** | `core/heal/manifest.py` — `created` / `updated` / `publish` / `proof` |
| **3.1** Rollback `updated` + `pre_snapshot` | **Done** | Launch/GTM restore; `test_rollback_updated_entities.py` |
| **3.2** GTM proof in heal loop | **Done** | `GtmProofDriver`; `gtm.proof = True` |
| **3.3** AEP production wiring | **Done** | `/aep/trigger-implementation` → `HealOrchestrator` → `AepHealExecutor` |
| **3.4** RBAC server enforcement | **Done** | `middleware/rbac.py`; `test_rbac_phase34.py` |
| **3.5** Deduplicate audit engines | **Done** | `engines/launch.py` + `gtm.py` + `aep.py` |
| **3.6** Controller thinning + style | **Done*** | Hotspots only — more thinning in [pending-deferred.md](./pending-deferred.md) |
| **3.7** Full regression + doc sync | **Done*** | 2796 passed / **27 failed** (unrelated) — see deferred |

\*Epic marked done; residual hardening tracked as deferred.

### Phase 3.7 verification snapshot

| Check | Result |
|-------|--------|
| Full `pytest tests/` | **2796 passed**, 10 skipped, **27 failed** |
| Step 3 suites | **100 passed** |
| App import smoke | `from main import app` OK — **308 routes** |
| OpenAPI | **243 paths / 298 operations** |
| `db/migration/` | No Step 3 schema changes |

---

## Suggested order of attack

```text
1. pending-step1.md  → root cleanup + Goals persistence
2. pending-step2.md  → renames + shim removal
3. pending-step2.md  → registry audit/publish
4. pending-deferred.md → pytest failures
5. pending-deferred.md → controller thinning + deploy split
```

---

## Related architecture docs

- [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md)
- [Target-Logical-Architecture.md](./Target-Logical-Architecture.md)
- [TrueMeasure-Complete-Understanding.md](./TrueMeasure-Complete-Understanding.md)
