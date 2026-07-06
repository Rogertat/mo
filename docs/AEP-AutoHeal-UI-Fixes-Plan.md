# AEP Auto-Heal UI — 4-fix plan (2026-07-05)

Plan for the 4 remaining UI/observability fixes from `docs/AEP-AutoHeal-UI-NextSession-Handoff.md`.
**Every root cause below was re-verified in code before planning** (not taken from the handoff on
faith). Two of the handoff's guesses turned out wrong — corrected below.

**Process (user's instruction):** implement ONE fix at a time, in order 1 → 2 → 3 → 4. After each
fix: backend restart (if backend changed) / frontend reload (if frontend changed), the user
verifies in the running UI, and only then does the next fix start. Full backend test suite
(canonical no-hang command) after every code change — gate is **0 failed**.

---

## What verification changed vs the handoff (read this first)

| Task | Handoff said | What the code actually shows |
|------|--------------|------------------------------|
| 1 | "storage/render of detected_tools drops AEP" (cause unknown) | Detection, mapping AND persistence all handle AEP correctly. The stored value is simply **stale**: it is written once, at diagnose/create time — and the xerabank project was created **before** the AEP baseline was published. Verified in the shared DB: projects 166/167 (`localhost:8443`) hold `project_detected_tools = "Adobe Analytics, Google Tag Manager"` — no AEP, because there was no alloy on the page when that scan ran. Nothing ever refreshes it, and the dashboard label logic reads stale sources first. |
| 2 | Correct (wrong step list + step-id mismatch) | Confirmed, plus two more missing pieces: the heal branch never threads a step callback at all, and never finalizes `implementation_results` — so even the auth-only progress can never reach "completed". The progress dialog itself is fine (it just renders whatever the backend sends) → **backend-only fix**. |
| 4 | "Prime suspect: the UI heal didn't persist `completion_details['aep_heal_manifest']`" | **Wrong — the manifest IS persisted** (`autotag_main.py`, heal branch of `execute_implementation`, writes `aep_heal_manifest` into `completion_details`; confirmed present in the code path the UI heal took). The real bugs: (a) the frontend **"Roll Back" buttons early-return for any platform that isn't `gtm`/`adobe_launch`** — for AEP the confirm dialog never opens, so nothing happens (exactly the observed "no request, no change"); (b) the backend `/aep/rollback` endpoint builds its TagsClient with **no credentials/service/token** — fine in mock, but in live mode it would crash on the first Reactor call. Two bugs, both fixable, engine untouched. |

---

## FIX 1 — "Detected Tools" column must show AEP Web SDK

**Symptom:** dashboard website list + audit project table show "GTM + Adobe Launch" (or
"Adobe Analytics, Google Tag Manager"), never AEP — even though a fresh quick-scan returns
`websdk_detected=True`.

**Verified root cause (two layers):**
1. **Stale one-shot persistence.** `project_detected_tools` (DB) and the
   `detected_audit_types_by_project` localStorage entry are written only by the home-page
   diagnose flow at project-creation time (`frontend/app/page.tsx` — scan-complete handler +
   `persistDetectedAuditTypes`). The xerabank project was created when the AEP property bundle
   was still empty → the values were correct then and are never refreshed afterwards. Verified
   directly in the shared DB (projects 166/167: `"Adobe Analytics, Google Tag Manager"`).
2. **First-hit render priority can mask fresh data.** The audit table label
   (`audit-dashboard.tsx::getDetectedToolsLabel`) resolves: `latest_audit_types` (what audits
   RAN, colleague's multi-platform work) → localStorage → `project_detected_tools` → analytics
   tool — first hit wins, so one stale source hides fresher ones. Same shape in
   `recent-projects-summary.tsx::formatDetectedToolsLabel` (minus the first source).

The derivation itself is NOT the bug: `quick-scan-detected-tools.ts::getDetectedTools` already
maps `websdk_detected`/`hasAlloy` → "Adobe Experience Platform Web SDK", and the backend
`QuickScanResponse` carries `websdk_detected`.

**Approach:**
- **(a) Refresh on every quick-scan.** Make every quick-scan completion surface persist the fresh
  tool set for the scanned project — both the DB field (`ProjectsApi.updateProject(detectedTools)`) and
  the localStorage entry (+ its `detected_audit_types_updated` event). The home-page flow already
  does this; audit the second scan surface (`smart-scan-step.tsx`, used by the create/re-scan
  wizard) and add the same persistence there. First implementation step is to confirm with the
  user WHICH button they use to re-scan, so the path they actually exercise is covered.
- **(b) Union instead of first-hit in the two label helpers.** Merge the tool sets from all
  sources (latest_audit_types + localStorage + `project_detected_tools`) so a stale source can
  never hide AEP. Display-only change; the colleague's data structures and functions stay as
  they are (we only adjust label resolution in the two frontend helpers).
- No backend changes.

**Files:** `frontend/components/smart-scan-step.tsx` (or its host form),
`frontend/components/audit-dashboard.tsx` (`getDetectedToolsLabel`),
`frontend/components/recent-projects-summary.tsx` (`formatDetectedToolsLabel`),
possibly a small shared helper in `frontend/lib/quick-scan-detected-tools.ts`.

**Tests:** frontend Jest — unit tests for the union label helper(s); re-run the frontend suite
(pre-existing `import.meta.env` failures stay as-is). Backend suite untouched but run anyway (gate 0).

**User verification:** with `https://localhost:8443` being served, re-diagnose/re-scan the
xerabank project → the "Detected Tools" column now includes **AEP Web SDK** in both tables
(frontend reload needed).

---

## FIX 2 — Auto-Heal progress dialog: real heal steps, advancing to 100%

**Symptom:** "AEP Web SDK Deploy in Progress" shows the 12-step from-scratch cloud list and
sticks at 8% forever, even when the heal succeeded.

**Verified root cause (three parts, all backend — `autotag_main.py::execute_implementation`):**
1. For `use_aep_websdk_flow` the step list is always the full 12-step cloud list — a heal shows
   steps it will never run (8% = 1 of 12 = auth done, "Retrieve Tenant ID" next).
2. The heal branch calls `run_aep_heal_fix(...)` **without the `on_step` callback**, so no step
   after auth is ever updated (the engine reports `extension`/`library_build`, but nobody listens).
3. On success the heal branch writes `completion_details` and returns — it never finalizes
   `implementation_results` (`status=completed`, `current_step=total`,
   `implementation_finalized=True`) the way the Launch path does. So the poll can never say
   "complete", regardless of the step list.

The frontend dialog (`gtm-deploy-progress-dialog.tsx`, reused for AEP) is generic — it renders
whatever steps the `implementation-status/{id}` poll returns. **No frontend change needed.**

**Approach (backend only):**
- When `use_aep_websdk_flow AND is_heal_deploy`, initialize a short 5-step heal list:
  `auth` → `extension` ("Find Web SDK Extension") → `data_element` ("Create XDM Data Element") →
  `rule` ("Create Send-Event Rule") → `library_build` ("Build & Publish Library").
  Step ids deliberately match what `run_aep_heal_fix` reports.
- In `services/aep_heal_setup.py::run_aep_heal_fix`, add the two missing step reports around the
  per-fix creations: `data_element` and `rule` (running/completed, with created ids in the
  result). `extension`/`library_build` already report. `on_step` stays optional → fully
  backward-compatible (orchestrator, script runner, existing tests unaffected except additive
  assertions).
- In the heal branch, pass an `on_step` that maps `{extension:1, data_element:2, rule:3,
  library_build:4}` + status strings onto `update_step_status` (running/completed/error).
- After a successful heal: mark any not-yet-completed steps completed and finalize
  `implementation_results` exactly like the Launch path does (status completed, current_step =
  total, finalized) in the same DB write that stores `completion_details`. On failure, the
  existing generic error path already marks the failed step — the running-step updates make that
  land on the right row.
- Covers the corner cases: multi-fix plans (steps 2/3 cycle, finalize still lands), and
  Tier-2 `correct_firing`-only plans (no DE/rule/build steps fire → finalize completes them).

**Files:** `backend/autotag_main.py` (heal branch of `execute_implementation`),
`backend/services/aep_heal_setup.py` (two added report calls).

**Tests:** extend `backend/tests/test_aep_heal_setup.py` (on_step sequence now includes
`data_element`/`rule`); add/extend a test that the heal flow initializes the 5-step list, advances
via on_step, and finalizes `implementation_results` (mock TagsClient). Full suite, gate 0.

**User verification:** backend restart (live mode stays ON), run "Auto Heal Now" on the audit
results → the dialog now lists 5 steps, ticks them off one-by-one, reaches 100% and switches to
"Deploy Complete". (This deploys a fresh live heal to the demo property — the env self-heal will
clear the parked previous heal library; expected.)

---

## FIX 3 — Per-run log folders for deploy + rollback

**Goal:** `backend/logs/aep_heal_deploy/` and `backend/logs/aep_heal_rollback/` with per-run
detail files, mirroring `logs/interaction_detection/` (summary `<stem>.txt` + `<stem>_details.txt`,
logger never throws — a logging problem must never break a heal).

**Approach:**
- New `backend/services/aep_heal_run_logger.py`:
  - `AepHealRunLogger(kind="deploy"|"rollback", property_id, correlation_id, ...)` → writes to
    `logs/aep_heal_deploy/` or `logs/aep_heal_rollback/`, filename
    `<YYYY-MM-DD_HH-MM-SS>_<property>_<short-correlation>.txt` (+ `_details.txt`).
  - Summary file: when/who/property/environment/correlation id, the heal plan (recipes/fixes),
    each step outcome, final manifest ids, publish status, errors — readable at a glance
    ("did it succeed, what did it create/delete").
  - Details file: every TagsClient call with condensed args + full JSON result (or the
    exception) + timing — captured via a thin `LoggingTagsClient` wrapper that delegates to the
    real/mock client and records each call (`find_websdk_extension`, `create_xdm_data_element`,
    `create_websdk_rule`, `build_and_publish` — whose result includes library/build ids and the
    env-assign self-heal outcome —, `delete_resources`, `restore_firing_rule`). All errors
    swallowed, same pattern as `interaction_detection_logger.py`.
- Wire it into the two UI-facing paths: the heal-deploy branch in
  `autotag_main.py::execute_implementation` and `routers/autotag_routes.py::/aep/rollback`.
  Logs are written in mock mode too (cheap, and makes tests/dev debuggable).
- Add the two folders to `.gitignore` (like `logs/interaction_detection/`) if not already covered.

**Files:** new `backend/services/aep_heal_run_logger.py`; small hook-ins in `autotag_main.py`
(heal branch) + `routers/autotag_routes.py` (rollback endpoint); `.gitignore` if needed.

**Tests:** new `backend/tests/test_aep_heal_run_logger.py` — tmp-dir logger unit tests (files
created, key lines present, never raises) + a wired mock-heal test asserting a deploy log lands.
Full suite, gate 0.

**User verification:** run a heal (or the Fix-2 verification heal) → check
`backend/logs/aep_heal_deploy/<ts>_….txt` reads like a story of the deploy; after Fix 4's
rollback, same for `backend/logs/aep_heal_rollback/`.

---

## FIX 4 — Rollback button must work

**Symptom:** "Roll Back" / "Roll Back All" (with "Active heal: 1") does nothing — no dialog, no
request.

**Verified root causes (the handoff's manifest suspicion is ruled out — the manifest IS stored):**
1. **Frontend gate (the "does nothing").** `audit-results-real.tsx::openRollbackConfirm` and
   `openBulkRollbackConfirm` early-return unless `deployPlatform` is `"gtm"` or
   `"adobe_launch"`. For AEP the confirm dialog never opens → the proceed handler (which already
   has a working `aep_websdk` branch calling `rollbackAepAutoHealDeploy` → `POST
   /api/autotag/aep/rollback`) is unreachable. The heal records are fine (implementationId +
   configId are stored at trigger time).
2. **Backend live-mode credential gap (would be the NEXT failure).**
   `routers/autotag_routes.py::rollback_aep_implementation` calls `get_tags_client()` bare — in
   live mode that builds a `RealTagsClient(None, None, None)` which crashes on the first Reactor
   call. Mock mode masked this. Fix mirrors the proven Launch-rollback pattern
   (`adobe_rollback_service`): resolve credentials from the config's stored
   `auto_tag_schema_details` via `resolve_adobe_credentials_from_storage` → `authenticate` →
   `get_tags_client(service=…, access_token=…, credentials=…)`. (Also pass the deploy's
   `environment_id` from `heal_result` for completeness — verified not strictly required, since a
   republish with a `library_id` skips environment resolution.)

The rollback ENGINE (`run_aep_heal_rollback`) is live-proven and untouched.

**Approach:**
- Frontend: include `"aep_websdk"` in both gates; sweep the surrounding rollback UI (confirm
  dialog copy, per-row button enable/visibility, filters-panel "Roll Back All") for any other
  `gtm|adobe_launch`-only conditions on the AEP path.
- Backend: credential resolution + authentication in `/aep/rollback` as above; thread
  `environment_id`. Rollback continues to run through the (new) rollback run-logger from Fix 3.

**Files:** `frontend/components/audit-results-real.tsx`;
`backend/routers/autotag_routes.py` (`rollback_aep_implementation`).

**Tests:** backend — extend the `/aep/rollback` router tests (dependency-override pattern per
CLAUDE.md): manifest path still 400s when absent, credentials resolved from storage, TagsClient
built with service/token in live mode (mocked), environment_id threaded. Frontend — reuse/adjust
any existing rollback-gate tests if present. Full suite, gate 0.

**User verification (live, uses the leftover heal from Fix 2's verification):** click
"Roll Back" → confirm dialog opens → proceed → success state; the row's heal state clears.
Cross-check in Adobe: heal rule + DE deleted, library republished (bundle back to baseline
behavior), and `backend/logs/aep_heal_rollback/` has the run log. Live writes touch ONLY the
demo-org sandboxprovision property; the colleague's `true_measure library` is never touched
(the self-heal/name-guard already enforces this).

---

## Cross-cutting

- **Order:** 1 → 2 → 3 → 4, one at a time, user verifies each in the UI before the next starts.
  (3 before 4 is deliberate: the rollback run gets a log the first time the button is exercised.)
- **Environment:** backend `:8000` stays `TAGS_MODE=live` + `AEP_HEAL_ENABLED=1` through Fixes
  2–4 (needed for the live verifications), frontend `:3000`, HTTPS test site
  `https://localhost:8443` must be up for scans/audits. Backend restart after each backend
  change; frontend reload after each frontend change.
- **After Fix 4 is verified:** revert `backend/.env` to mock (remove `TAGS_MODE`/
  `AEP_HEAL_ENABLED`) + restart; optional cleanup of junk "Localhost" projects (166/167 etc. —
  user's call) and any leftover Adobe heal resources the rollback didn't remove.
- **Test gate:** the canonical no-hang pytest command after every code change; **0 failed** or
  stop and fix. Frontend `npm run build` after frontend changes.
- **Colleague-code rule:** no changes to jotheeswaran.m's code. Fix 1 touches two shared
  frontend label helpers display-only; his data fields (`latest_audit_types`,
  `is_multi_platform`) and backend audit code are not modified.
