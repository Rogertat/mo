# Phase 4 — Fix one issue / preview / rollback (WBS 4.1–4.3)

Status: all ✅, built **behind mocks** in `services/deploy_fix.py` over the existing Adobe deploy manifest (`created/updated → {rules, data_elements}`). **No live Reactor write fires** — every executor takes an injectable applier/deleter. The live rollback path is the existing `adobe_rollback_service.execute_adobe_rollback` (unchanged). Live-Reactor runs need a **designated throwaway test property** (DEFERRED).

---

## 4.1 Fix a single flagged issue (scope-to-one)
- **What to test:** target exactly ONE rule or data element from a deploy manifest; never fan out.
- **Preconditions (mock):** a manifest (e.g. from a deploy's `completion_details`). **Live (DEFERRED):** real creds + test property to actually re-apply the entity.
- **Automated:** `pytest tests/test_deploy_fix.py -k "select or scope or apply"`.
- **Steps (logic):**
  1. `select_manifest_entity(manifest, entity_type="rules", entity_id="R1")` → the one entity.
  2. By duplicate name → `FixTargetError` (ambiguous); unknown id → `FixTargetError`; no selector → `FixTargetError`.
  3. `scope_fix_to_entity(...)` → a manifest containing only that entity (other type empty).
  4. `apply_single_fix(scope, applier=...)` → applier called exactly once with the one entity.
- **Pass criteria:** exactly-one targeting; ambiguity/absence rejected; applier invoked once.
- **Live pass criteria (DEFERRED):** with a real applier on the test property, only the one rule/data element is re-created; others untouched; then delete (cleanup).
- **Status:** Mock runnable now; **live-Reactor DEFERRED**.

## 4.2 Preview before apply (dry-run diff)
- **What to test:** a read-only diff of what would change; no writes.
- **Automated:** `pytest tests/test_deploy_fix.py -k "diff or preview"`.
- **Steps:**
  1. `diff_manifests(before, after)` → `added`/`removed`/`unchanged` per entity type (by id) + `total_changes`.
  2. `build_fix_preview(scope)` → `{action:"recreate", would_delete:[…], would_recreate:[…], changes:1}` with no side effects.
- **Pass criteria:** diff correct; preview makes no writes (pure).
- **Status:** Runnable now (automated).

## 4.3 Undo / rollback
- **What to test:** plan which manifest entities a rollback would delete (globals protected), then execute deletes via an injectable deleter.
- **Preconditions (mock):** a manifest. **Live (DEFERRED):** the existing `execute_adobe_rollback` against the test property.
- **Automated:** `pytest tests/test_deploy_fix.py -k rollback`.
- **Steps (logic):**
  1. `plan_rollback(manifest)` → `{rules:[…], data_elements:[…], extensions:[]}` (reuses `filter_manifest_for_rollback` + `manifest_rollback_resource_ids`).
  2. Global entities are excluded unless `include_base=True`.
  3. `execute_mock_rollback(plan, deleter=…)` → `{deleted, errors, deleted_count}`; deleter-false / deleter-raise recorded as errors; batch continues.
- **Pass criteria:** correct ids planned; globals protected; failures isolated.
- **Live pass criteria (DEFERRED):** `execute_adobe_rollback` deletes the manifest's rules/data elements on the test property and marks the manifest rolled back; verify in Reactor.
- **Status:** Mock runnable now; **live rollback DEFERRED (existing service, needs test property)**.
