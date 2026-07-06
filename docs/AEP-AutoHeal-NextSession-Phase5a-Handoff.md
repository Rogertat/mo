# AEP Auto-Heal — next-session handoff

**PRIORITY CHANGE (user, 2026-07-05 end-of-session): the next task is NOT Phase 5a.**
The user works heal+rollback FIRST across ALL interaction types; detection improvements
come later. Clicks are fully done (heal + per-row rollback, live-verified). Every OTHER
recipe (page view, form submit/start/error/view/abandon, internal search, scroll, hover,
dropdown, location, Tier-2 firing corrections) exists and is mock-tested but has NEVER run
live — payload shapes are best-effort ("NOT live-validated" per recipe comments), some
triggers are approximations (form-abandon worst), and per-element scoping currently applies
only to click recipes (extend it to forms/hover/dropdown where meaningful; page-view/scroll
are page-level by nature). **NEXT SESSION = live-validate heal→fire→rollback per remaining
recipe, one at a time, on xerabank — STARTING WITH FORM SUBMIT** (user decision 2026-07-05).
Phase 5a (below) is DEFERRED to the detection push — read its section for context only.

**The interaction checklist (heal+rollback):**
| # | Interaction | Status |
|---|---|---|
| 1 | Button/CTA clicks | ✅ DONE, live-proven (per-element + per-row rollback) |
| 2 | Form submit | ✅ DONE, live-proven 2026-07-05 (per-form heal: 3 scoped rules FIRST-TRY clean; Edge ACCEPTED web.webinteraction.formSubmit; bulb test: rolled back newsletterForm only — its rule alone deleted, shared DE kept, other 2 forms still fired heal-id events; user verified in DevTools) |
| 3 | Form start | ✅ DONE, live-proven 2026-07-05 night — FIRST live firing of core::events::focus: 3 per-form rules deployed clean (heal-57b34892…), scripted focus test = exactly 1 formStart heal-id event per form field click; rollback machinery unchanged (proven twice prior) |
| 4 | Form field-error | 🔨 code DONE 2026-07-05 night (change trigger + NEW custom-code condition machinery "only when field invalid" — payload verified vs live package + Adobe docs; per-form rows; suite 2024/0); live heal NEXT. **Status matrix for everything: docs/AEP-AutoHeal-Interaction-Status.md** |
| 5-6 | Form-view / form-abandon | ⏳ pending (abandon = weakest recipe, but core::events::blur EXISTS live — use it) |
| 7 | Page view | ⏳ pending + known mystery: baseline test published a page-view rule but 0 /ee fired on load (consent or DE-name resolution — E2E doc issue #4) |
| 8-12 | Internal search / scroll / hover / dropdown / location | ⏳ pending |
| 13-14 | Tier-2 duplicate/excessive-firing corrections | ⏳ pending (need live rule inventory) |

**Form-submit starter notes:** recipe `aep_form_submit_classified` (aep_heal_plan.py);
verify `event_delegate_for_trigger("submit")` + `default_event_settings("submit")`
(`{"elementSelector": "form"}`) against the live Core package delegates BEFORE deploying
(read-only GET — the hyphenated-delegate bug class). Healable rows: run the AEP audit on
`https://localhost:8443/contact.html` with the form interaction scope. Extend per-element
scoping (one rule per SPECIFIC form via the row's element selector) while there if the audit
rows carry form selectors — same pattern as clicks. Rollback machinery needs no changes
(recipe-agnostic, per-row already works). Expect live payload/trigger surprises — clicks
needed several; the deploy/rollback run logs answer everything.

**Written 2026-07-05 end-of-session. READ FIRST, with:**
- `docs/AEP-AutoHeal-PerIssue-Heal-Rollback-Plan.md` — the master plan; Phases 0–4 carry
  dated ✅ DONE + LIVE-VERIFIED sections with implementation detail; Phase 5a's design is in
  its own section there.
- Memory: `aep-heal-library-reuse-and-rollback-scope` (status), `xerabank-demo-org-test-setup`
  (environment), `aep-phase6-live-reactor-gotchas` (Adobe API landmines — still all true).
- Credentials walkthrough for the connect dialog: `docs/AEP-Connect-Form-Walkthrough.md`.

## Where the project stands (all live-verified through the product UI on 2026-07-05)
The full per-element ("per-bulb") loop is DELIVERED:
1. Audit stores a unique, page-verified CSS selector per interaction row
   (`services/element_selector.py` + capture in `cta_tracking_engine.py`).
2. Heal deploys ONE scoped rule per element (unique selector-hashed names, shared XDM DE,
   re-heal collisions skipped as already-healed) — `aep_heal_plan.py` / `aep_heal_setup.py`.
3. Deploys JOIN the environment's existing library (never delete/replace an occupant);
   manifests record exactly the relationship rows added (`build_and_publish_websdk`).
4. Rollback is per-row: `/aep/rollback` takes `scenario_ids`; strips only those rules'
   library rows (by ORIGIN lookup), deletes only those rules, keeps the shared DE until the
   last rule goes; UI clears only server-confirmed rows. Live bulb-test: rolled back 1 of 11,
   ten kept firing.
5. Per-run logs: `backend/logs/aep_heal_deploy/` + `aep_heal_rollback/` (plan, every Adobe
   call+response, selector-coverage note, scope note, RESULT line). Read these FIRST when
   anything looks wrong — they answer it.
- Backend suite baseline: **1993 passed / 0 failed** (`pytest-phase4-partial-rollback.txt`).
  GATE: 0 failed. Run with `$env:AEP_HEAL_ENABLED='0'` while `.env` is in live mode (two
  flag-tests fail otherwise; that env leak is expected). Canonical no-hang pytest command is
  in CLAUDE.md — foreground, `--timeout=30 --timeout-method=thread`, Tee-Object.
- Frontend: `npm run build` clean. Pre-existing Jest failures (import.meta.env batch + 4
  older test asserts + the colleague's vitest suite) are NOT ours — don't chase.

## Environment state (as left)
- `backend/.env`: **still `TAGS_MODE=live` + `AEP_HEAL_ENABLED=1`** (needed for 5a live
  verify; REVERT to mock + restart when the effort pauses for real).
- Demo Adobe: org `65B229AE…`, property `PRfad223143a5841d89265b36e0960a9eb`
  (sandboxprovision), dev env `EN5dfa60094fc64dd2b6165bafd1d55656`, sandbox `xerago3`,
  tenant `_aeppsemea`. Library on the env = **"AEP Auto-Heal Baseline"** (`LB8723b74d…`,
  alloy+core) — it PLAYS THE CUSTOMER'S LIBRARY; heals join it; never delete it.
- Heal state on the property when session ended: deploy `heal-1950f6d29e7398f9` (config 11,
  project 181) with **10 scoped rules still ACTIVE** + shared DE; `aep_cta_13`
  ("Open an Account") rolled back. User may Roll Back All before/at session start — check
  `logs/aep_heal_rollback/` + config 11 manifest if unsure.
- Test site: `https://localhost:8443/index.html` via `Desktop/aep-live-test/serve-https.py`
  (serves `Desktop\xerabank-Web-App\html`). WATCH OUT: a wedged instance can hold the port
  half-dead — symptom: page loads hang; fix: netstat `:8443`, kill stale PID (two listeners
  can coexist!). The colleague's 2nd Launch container was removed from all pages (backups in
  `Desktop/xerabank-Web-App/html-backup-2026-07-05/`) — do not restore it, it made alloy
  attach a coin flip.
- Frontend :3000 and backend :8000 — user runs both; NO auto-reload on either: backend
  restart + frontend restart after respective changes.

## PHASE 5a — the task (design agreed with user; also see plan doc "Phase 5a")
The alloy extension's **click auto-collection** ("the helper") is ON on this property (and
is Adobe's DEFAULT, so most clients have it). Confirmed live behavior: reliably reports only
NON-navigating clicks (dropdown toggles) — that made "Products ▾"/"Help & Support ▾" falsely
PASS the audit; navigating clicks lose the report; on healed elements it sometimes
DOUBLE-reports (its event + our rule's; its events have NO `_aeppsemea.healCorrelationId`).
Build, in this order:
1. **Audit detection (core value):** detect `clickCollectionEnabled` (read the alloy
   extension's settings JSON via Reactor — `find_websdk_extension` /
   `find_alloy_instance_name` in `services/websdk_extension.py` already parse extension
   listings) and emit an audit finding: "unreliable automatic click tracking enabled
   (double-count risk)". Read-only; works per client, nothing hardcoded.
2. **Heal-time disable, consent-gated:** heal-confirm dialog checkbox (default ON):
   "Also disable the built-in automatic link tracking (recommended — unreliable +
   double-counts healed clicks). Restored on rollback." Deploy revises the alloy extension's
   settings (`clickCollectionEnabled: false`) → new extension revision attached to the
   library (attach machinery exists; record the revision row + prior value
   `click_collection_was_enabled` on the manifest).
3. **Rollback restore:** when the manifest says we disabled it, revise back to the recorded
   prior value on FULL rollback (decide+document behavior for partial rollback: keep
   disabled while any rule remains active — that's the sensible default).
4. Tests mock-first (extension-settings revise payload, manifest fields, restore-on-full-
   rollback, consent flag threading), then live verify on the demo property: heal with
   checkbox ON → click a NON-healed navigating link → NO auto event; roll back all → helper
   restored → auto event returns on dropdown clicks.
Adobe payload note: revising extension settings = PATCH the extension resource with full
settings JSON (mind gotchas memory: revise semantics, library must carry the NEW revision).
Live-validate read-only first (GET the extension, inspect settings JSON shape) before
writing the revise payload.

## Also open (smaller, do opportunistically)
- "websdkconf is saved" raw message in the connect dialog — data-driven, not a code literal;
  needs the user's screenshot when it next appears; then trace + fix.
- Known payload-shape nuance: our rule events sometimes carry `webInteraction` WITHOUT
  `linkClicks.value=1` at capture (the audit's strict matcher may WARN on re-audit).
  Investigate the DE-resolved XDM vs the send-event action merge when convenient.
- Wrap-up when the effort pauses: revert `.env` to mock + restart; delete junk "Localhost"
  projects (user's call); Roll Back All if still deployed.

## Working style (the user's standing rules — follow them)
Plain language first (bulb analogies land well). Verify claims in code/DB/logs before
believing any doc, including this one. One phase/fix at a time; the USER verifies each step
in their running UI before you continue; ask before live/browser runs (demo property only;
`true_measure library` and anything of the colleague jotheeswaran.m = read-only). Full
backend suite after every change (gate 0 failed); frontend build after frontend changes.
Update the plan doc + memory as you land things.
