## Executive summary

**Step 3 (fix, harden, wire, thin) is complete** for the planned phases **3.0–3.7** (2026-07-13). Steps 1–2 remain largely in place from earlier work; residual product gaps outside the Step 3 epic (fat deploy orchestrator, Goals stub, job queue not wired) are deferred.

**Overall:** Step 1 ~**75%**, Step 2 ~**85%**, Step 3 ~**100%** of planned stories.

---

## STEP 3 — Fix, reduce, harden (Phases 3.0–3.7) — DONE

| Phase | Status | Evidence |
|-------|--------|----------|
| **3.0** Unified manifest | **Done** | `core/heal/manifest.py` (`build_manifest`, `finalize_manifest_for_storage`); keys `created` / `updated` / `publish` / `proof` |
| **3.1** Rollback `updated` + `pre_snapshot` | **Done** | Launch/GTM prior state + restore; `test_rollback_updated_entities.py` |
| **3.2** GTM proof in heal loop | **Done** | `GtmProofDriver`; capabilities `gtm.proof = True`; fail + rollback_on_fail |
| **3.3** AEP production wiring | **Done** | `/aep/trigger-implementation` → `HealOrchestrator` → `AepHealExecutor`; capabilities heal/proof/rollback True |
| **3.4** RBAC server enforcement | **Done** | Viewer URL lock, admin JWT on `/api/adobe/**`, `middleware/rbac.py`; `test_rbac_phase34.py` |
| **3.5** Deduplicate audit engines | **Done** | `engines/gtm.py` + Launch/GTM/AEP adapters; orchestrator platform pick |
| **3.6** Controller thinning + style | **Done** | `@instrument`/`@log_call`; `LaunchAuthClient`; send-beacon preview extracted |
| **3.7** Full regression + doc sync | **Done** | See verification below |

### Phase 3.7 verification

| Check | Result |
|-------|--------|
| Full `pytest tests/` | **2796 passed**, 10 skipped, **27 failed** |
| Step 3 suites | **100 passed** (manifest, rollback, GTM proof, RBAC, engine split, instrument, auth client, registry/wrappers) |
| App import smoke | `from main import app` OK — **308 routes** |
| OpenAPI | **243 paths / 298 operations** (inventory at verify time; no prior committed snapshot in repo) |
| `db/migration/` | **No Step 3 working-tree changes** (constraint held) |
| 27 failures | Pre-existing / env: DB connection-string mock vs live creds; interaction classify rule; contract gap codes; heal metric match — **reproduce without Step 3 launch.py edits** |

### Still deferred (out of Step 3 epic)

- Thinning `core/deploy/orchestrator.py` / greenfield split
- Wiring `InMemoryJobQueue` to routes
- `GoalsManager.save_platform_selection` persistence
- Aligning remaining fat controller bodies beyond hotspots touched in 3.6
- Fixing the 27 unrelated pytest failures (separate backlog)

---

## Earlier steps (unchanged snapshot)

See git history / architecture plan for Step 1–2 detail. Notable residual: root cleanup (`admin.py`, `analytics_service.py`), validate class renames (2.8), registry audit/deploy stubs.
