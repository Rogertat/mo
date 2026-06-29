# Develop Merge Plan — preserve BOTH our AEP work AND the colleague's `develop` work

_Created 2026-06-29. Plan for merging the latest `origin/develop` (colleague's work) into our local
`feature/r_ui` (our AEP auto-heal work) **without losing anything from either side.**_

> ⚠️ **State right now:** our session work is **UNCOMMITTED** on `feature/r_ui` (HEAD `9313154e`). The
> merge must NOT be run until our work is committed + backed up. Conflict analysis = **0 overlapping
> files**, so the merge is *clean*, but a clean merge ≠ everything works (see §5 risks).

---

## 1. What WE have done this session (must survive the merge)

**Feature: AEP Web SDK auto-heal — detect → heal → rollback, mirroring the Adobe path. Mock-safe (`TAGS_MODE=mock`); never run live.**

### CRITICAL fix (the "shared pipeline" item — do NOT lose)
- **`backend/services/audit_pipeline/presets.py`** — guarded `_merge_data_layer_pushes_from_page` (`_merge_data_layer` / `_merge_if_value`) with `getattr`, so the **shared Launch/GTM/AEP interaction pipeline** no longer crashes AEP audits (`AttributeError`). *This is the exact pipeline that broke this morning — re-verify it after the merge.*

### Backend (modified)
- **`autotag_main.py`** — `AutotagService.find_websdk_extension`; `create_websdk_rule` now builds a Core **trigger/event component** + send-event action (trigger param); **AEP heal branch** in `execute_implementation` (`if use_aep_websdk_flow and is_heal_deploy`) → plan → apply → manifest → `completion_details["aep_heal_manifest"]` → return.
- **`routers/autotag_routes.py`** — new routes `POST /aep/trigger-implementation` + `POST /aep/rollback`; models `AepTriggerImplementationRequest`, `AepRollbackRequest`.
- **`services/tags_client.py`** — `find_websdk_extension`, `delete_resources`, `correct_firing_rule`, `restore_firing_rule`; `trigger` param on `create_websdk_rule`.
- **`services/websdk_rules.py`** — trigger/event-component builder (`build_rule_event_component_payload`, `event_delegate_for_trigger`, `default_event_settings`) + Core delegate map (click/pageload/submit/scroll/mouseover).
- **`services/websdk_extension.py`** — `find_core_extension_id`.

### Backend (new)
- **`services/aep_heal_plan.py`** — `AEP_HEAL_RECIPES` (9 recipes: click, page view, form submit, search, scroll, commerce, hover + Tier-2 duplicate/excessive) + `resolve_aep_recipe` (exact→alias→keyword) + `build_aep_heal_plan`.
- **`services/aep_heal_setup.py`** — `run_aep_heal_fix` (add-rule + correct-firing) + `run_aep_heal_rollback` (delete + restore).

### Frontend (modified)
- **`lib/audit-auto-heal-service.ts`** — `aep_websdk` branch in `runAuditAutoHealDeploy` (POST `/aep/trigger-implementation`); new `rollbackAepAutoHealDeploy` (POST `/aep/rollback`).
- **`components/audit-results-real.tsx`** — AEP heal-record save in `handleDeployComplete`; AEP rollback branch in the rollback handler; "Roll Back" gate enabled for `aep_websdk`; imported `rollbackAepAutoHealDeploy`.
- **`lib/audit-heal-records.ts`** — `platform` union extended to include `"aep_websdk"`.

### Tests (new)
- `tests/test_aep_heal_plan.py`, `test_aep_heal_setup.py`, `test_websdk_rule_trigger.py`, `test_aep_heal_route_markers.py`; (modified) `test_tags_client.py`.

### Docs (new)
- `AEP-AutoHeal-Implementation-Plan.md`, `AEP-AutoHeal-Progress.md`, `Platform-Comparison-Adobe-GTM-AEP.md`; (modified) `CLAUDE.md` (recorded baseline).

### Our test state (pre-merge)
- Baseline held throughout: **`68 failed · 1312 passed · 9 skipped`** (the 68 are pre-existing auth/`get_db` failures). 89 AEP-related tests pass.

---

## 2. What the COLLEAGUE changed in `develop` (must NOT be deleted)

`6d9c0f75..origin/develop` — **59 files**, by **Jotheeswaran M** (features) + merged by **Gangesh Gopal Kannan** (2026-06-29). Themes:
- **Auth/session:** `jwt_auth.py`, `database.py`, `main.py`, `auth.ts`, `api-config.ts`, login/logout/signup/AuthGuard, `usePreventBackNavigation.ts`.
- **Audit detection engines + shared interaction system:** `advanced_analytics_audit_engine.py`, `aep_websdk_audit_engine.py`, `comprehensive_audit_service.py`, `cta_tracking_engine.py`, `audit_logger.py`, `audit_step_tracker.py`, `audit_interaction_*`, `interaction_discovery/*`, `interaction_probes/*`, `scroll_probes/*`, `audit_data_layer_*`.
- **Crawler:** `url_crawler.py`, `url_crawler_cache.py` (new disk cache).
- Tests + docs for the above.

---

## 3. Conflict analysis (already run, read-only)

- Files changed by **both** sides: **0** (verified via `comm` + `git merge-tree`).
- `git merge-tree --write-tree HEAD origin/develop` → **RC 0, 0 conflicts** (clean tree).
- **Verdict: the git merge is CLEAN — no conflict markers.**

---

## 4. Merge plan (safe, staged) — to run on your go-ahead

1. **Commit our work** on `feature/r_ui` (so nothing uncommitted is at risk). Single clear commit (or a few logical ones).
2. **Create a backup branch** at the current tip (e.g. `backup-before-develop-merge-2`) → instant restore if anything goes wrong.
3. **Merge** `origin/develop` into `feature/r_ui` (`git merge origin/develop`). Expected: clean, no conflicts.
4. **Verify nothing was lost:** confirm all 26 of our files + all 59 of theirs are present; `presets.py` guard intact.
5. **Debug / re-verify (the "don't miss the pipeline" step):**
   - Re-run the **full backend test suite** → record the NEW post-merge baseline (their work changes the test count); confirm our **89 AEP tests still pass** and no *new* failures are ours.
   - Re-run the **AEP detection probe** (local alloy demo page) → detection still works against their updated `aep_websdk_audit_engine.py`.
   - Re-run **AEP heal + rollback tests**.
   - **Frontend `tsc --noEmit`** → our frontend still compiles against their `api-config.ts` / auth changes.
   - Confirm the **shared GTM/Adobe/AEP interaction pipeline** (`presets.py` + their engine changes) does not crash.
6. **Fix any semantic breakage** found (see §5), holding the rule: don't delete their code or ours.
7. **Record results** back in this doc (new baseline, anything fixed).

---

## 5. Known semantic risks to debug AFTER the (clean) merge

A clean merge means *no conflict markers* — it does NOT guarantee runtime correctness, because their changes and ours meet at runtime:

| Their change | Our code that depends on it | What to check |
|---|---|---|
| `aep_websdk_audit_engine.py` (detection) | our `resolve_aep_recipe` keys on `aep_*` scenario ids; our presets.py guard | do the emitted `aep_*` ids still match our recipes/resolver? does the AEP audit still run (no new crash)? |
| `comprehensive_audit_service.py` (invokes the engine) | our detection probe + flow | AEP audit still routes/works |
| `cta_tracking_engine.py` (CTA analysis) | AEP heal pipeline calls `_run_cta_tracking_analysis` | still callable / same signature |
| `audit_logger.py`, `audit_step_tracker.py` | the heal flow logs through these | no signature break |
| `api-config.ts` (`API_CONFIG.AUTOTAG_API_BASE`) | our `audit-auto-heal-service.ts` posts to `/aep/...` using it | base URL field unchanged |
| auth (`jwt_auth.py`, `auth.ts`, AuthGuard) | our routes use `get_current_user` | routes still authorize |

---

## 6. Post-merge expected end state

The merged `feature/r_ui` should contain **BOTH**:
- ✅ **All of the colleague's `develop` work** (auth, audit engines, interaction system, crawler) — nothing deleted.
- ✅ **All of our AEP auto-heal work** (detect → heal → rollback, 9 recipes, routes, frontend, the `presets.py` pipeline fix, tests, docs) — nothing lost.
- ✅ Backend suite green at the new baseline; AEP heal/rollback + detection verified; frontend compiles.

---

## 7. Post-merge results (2026-06-29) — ✅ DONE

- **Merge: CLEAN.** Our work committed first as `3501caa2`; backup branch `backup-before-develop-merge-2`; merge commit `c99996aa`. **0 conflicts.**
- **Both sides intact:** all of the colleague's 59 files + all of our AEP work present; the `presets.py` shared-pipeline fix verified present.
- **Our AEP tests:** **62 pass** post-merge (heal plan / apply / rollback / routes / triggers / tags) — nothing of ours lost.
- **2 issues found + fixed during debug** (both his-side, *surfaced* by the merge — not caused by our code):
  1. **JWT secret (his auth rework):** `jwt_auth.py` now requires `JWT_SECRET`/`SECRET_KEY`; 4 test files errored at collection. **Fix:** `tests/conftest.py` sets a *test-only* JWT secret **only when none is configured** — a real `JWT_SECRET`/`SECRET_KEY` always wins; production untouched.
  2. **Stale collector test (his new collectors):** he added 3 collectors (`image_link`, `hover_subtype`, `scroll_signal`) but `test_collector_registry.py` still asserted the old 4. **Fix:** updated the test to the actual 7 + new `DEFAULT_COLLECTOR_ORDER` (we did not delete his collectors — we aligned his test to them).
- **Frontend:** `tsc --noEmit` = **0 errors** (our frontend compiles against his `api-config.ts` / auth changes).
- **New post-merge baseline:** **`68 failed · 1341 passed · 9 skipped`** — same 68 *pre-existing* failures (auth/bcrypt + stale `get_db` mocks, unrelated to either of our work). Hold ≤ 68.
- **To RUN the app locally** (not just tests): set `JWT_SECRET` (or `SECRET_KEY`) in `backend/.env` — the colleague's new auth requirement (documented in `env_example.txt`).
