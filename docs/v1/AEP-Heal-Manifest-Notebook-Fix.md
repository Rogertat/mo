# AEP Heal "Notebook" Fix — what it is, why it exists, how to REMOVE it

**Built:** 2026-07-07 · **Author:** Claude Code session with roger.a · **Status:** in code, not yet committed at time of writing
**Progress-doc entry:** `docs/AEP-WebSDK-AutoHeal-Progress.md` → "2026-07-07 — Heal manifest is now a NOTEBOOK".

This document is deliberately SELF-CONTAINED: a future Claude Code session (or any developer)
with no other context can use §4 to remove the feature completely, or §1–3 to defend keeping it.

---

## 1. What it is (plain language)

When a user presses **"Auto Heal Now"** on an AEP audit row, the backend installs a rule (+ a
data element) into Adobe Launch, and writes a record — the **heal manifest** — into the database
(`autotag_configure.completion_details['aep_heal_manifest']`). The **Roll Back** button reads
that record to know what to delete from Adobe.

**Before this fix** the manifest was **single-slot**: every new heal REPLACED the whole record.
Healing a second issue erased the record of the first — the first heal's rule stayed live in
Adobe, but the app forgot it ever created it.

**This fix** makes the manifest **accumulate** ("notebook, not sticky note"): every heal appends
its entries; every rollback flags only its own entries as `rolled_back`. Plus a **duplicate
guard**: a fix whose rule is still active from a previous heal is skipped instead of installed a
second time.

## 2. Why it exists (the real incident, 2026-07-06 evening)

During click-heal testing on the demo-org test property (`PRfad2231…`, xerabank site), the user
healed several rows across the day without always rolling back in between. Because of the
single-slot manifest:

- **5 orphaned "AEP Heal - Click" rules + 1 shared "AEP Heal - Link Clicks XDM" data element**
  stayed live in the published library while the UI showed **"Active heal: 0"** (a lie).
- The **Roll Back button could never remove them** (no record → nothing to roll back).
- One rule ("Open search") was installed **twice** → every click sent TWO events (inflated,
  wrong analytics data). Reactor allows duplicate rule names, so nothing stopped it.
- Cleanup required a hand-written script feeding a synthetic manifest into
  `run_aep_heal_rollback` (log: `backend/logs/aep_heal_rollback/2026-07-06_23-5*…cleanup-orphaned….txt`).

On a real customer's production site this failure mode means: tracking installed that the
product cannot undo when the customer asks, wrong "active heal" reporting, and double-counted
events. **If you remove this fix, all of the above comes back.** The only alternative that also
prevents it: block every new heal until the previous one is rolled back (worse UX — real users
heal many rows).

## 3. Exactly what was changed (symbols, not line numbers)

| File | Change |
|---|---|
| `backend/services/aep_heal_setup.py` | **NEW** `merge_aep_heal_manifest(previous, fresh)` — seeds a new deploy's manifest with every previous entry (per-item `rolled_back` flags intact); unions `library_revision_rows`, `library_extension_ids`, `heal_context` lists; skips merge if `property_id` differs. **NEW** `_reactivate_manifest_entry` — clears `rolled_back` when a re-created resource collides with an old entry's id (mock ids are name-stable). |
| `backend/services/aep_heal_setup.py` → `run_aep_heal_fix` | (a) computes `previously_active_rule_names` from the (merged) manifest and **skips** any fix whose `rule_name` is in it — appended to `already_healed` with `reason: "active_from_previous_heal"`; (b) after publish, **unions** the publish's library bookkeeping into the manifest instead of replacing it; (c) calls `_reactivate_manifest_entry` after each `record_created`. |
| `backend/autotag_main.py` → heal branch of `execute_implementation` (search for "Notebook, not sticky note") | Loads the previous `aep_heal_manifest` from the config row and calls `merge_aep_heal_manifest` **before** `run_aep_heal_fix`; adds a run-log note "carried forward N active rule(s) from previous heals"; `rules_count` / `data_elements_count` now count only entries with `rolled_back` falsy. Import line gained `merge_aep_heal_manifest`. |
| `backend/tests/test_aep_heal_manifest_merge.py` | **NEW**, 8 tests: merge semantics, property-mismatch skip, accumulation across two deploys, duplicate skip, re-heal after rollback, full + per-row rollback across merged deploys. |
| `backend/tests/test_heal_gap_resolver.py::test_resolve_blocked_for_aep`, `backend/tests/test_interaction_heal_orchestrator.py::test_aep_unsupported` | Pinned `monkeypatch.setenv("AEP_HEAL_ENABLED", "false")` — **unrelated hardening, KEEP even if the feature is removed** (these tests assert the flag-OFF default and used to fail whenever a dev `.env` still had the flag ON from live testing). |

**Not changed:** `run_aep_heal_rollback`, the `/aep/rollback` route, the frontend, the DB schema
(manifest is a JSON blob — no migration in either direction). The rollback side already handled
multi-entry manifests (Phase-4 per-row rollback), which is why accumulation "just works" there.

## 4. HOW TO REMOVE IT (step-by-step, mechanical)

> Removal makes the manifest single-slot again: re-check §2 first, then proceed.

1. **`backend/services/aep_heal_setup.py`**
   - Delete the whole functions `merge_aep_heal_manifest` and `_reactivate_manifest_entry`.
   - In `run_aep_heal_fix`: delete the `previously_active_rule_names = {…}` block (and its
     `.discard("")` line) above the fix loop, and inside the loop delete the guard block that
     starts `if str(fix.get("rule_name") or "").strip() in previously_active_rule_names:` and
     ends at its `continue`.
   - Delete the two `_reactivate_manifest_entry(…)` call lines (one after each
     `record_created` for data_elements and rules).
   - Restore the library bookkeeping after `build_and_publish` to the pre-fix original:
     ```python
     manifest["library_id"] = str(publish.get("library_id") or "")
     manifest["library_ownership"] = str(publish.get("library_ownership") or "")
     manifest["library_extension_ids"] = list(publish.get("attached_extension_ids") or [])
     manifest["library_revision_rows"] = {
         k: [str(x) for x in v]
         for k, v in (publish.get("attached_revision_rows") or {}).items()
         if v
     }
     ```
     (delete the `merged_extension_ids` / `merged_revision_rows` union code it replaced).
2. **`backend/autotag_main.py`** (heal branch of `execute_implementation`)
   - Import line: change `from services.aep_heal_setup import merge_aep_heal_manifest, run_aep_heal_fix`
     back to `from services.aep_heal_setup import run_aep_heal_fix`.
   - Delete the block starting at the comment `# Notebook, not sticky note:` through
     `aep_manifest = merge_aep_heal_manifest(previous_heal_manifest, aep_manifest)`.
   - Delete the `carried_active_rules = […]` block (including its `if carried_active_rules:`
     run-logger note) just after `heal_run_logger.log_plan(aep_heal_plan)`.
   - Restore the counts to the pre-fix original (replacing the `_created_bucket` active-only
     counting):
     ```python
     config.rules_count = len(aep_manifest.get("created", {}).get("rules") or [])
     config.data_elements_count = len(
         aep_manifest.get("created", {}).get("data_elements") or []
     )
     ```
3. **Delete** `backend/tests/test_aep_heal_manifest_merge.py` (all 8 tests are feature-specific).
4. **KEEP** the `AEP_HEAL_ENABLED` pins in `test_heal_gap_resolver.py` /
   `test_interaction_heal_orchestrator.py` (see §3 — unrelated to this feature).
5. **Data:** nothing to migrate. Already-accumulated manifests in
   `completion_details['aep_heal_manifest']` remain valid; the next heal simply overwrites them
   again. If un-rolled-back heals exist at removal time, ROLL THEM BACK FIRST via the UI —
   after removal they become unremovable through the product (that's the bug returning).
6. **Verify:** from `backend/`, run the canonical suite command in `CLAUDE.md`. Expect
   **0 failed** and 8 fewer passed tests than the current baseline (2064 → 2056 at time of
   writing). Restart the backend (`.\venv\Scripts\python.exe main.py` — no auto-reload).
7. **Docs:** in `docs/AEP-WebSDK-AutoHeal-Progress.md`, do NOT delete the 2026-07-07 entry —
   append a dated "REMOVED on <date> because <reason>" note under it. Update the memory file
   `aep-heal-manifest-overwrite-orphans.md` if present.
