# AEP Auto-Heal UI — next-session handoff (4 tasks)

**Read first:** `docs/AEP-AutoHeal-UI-E2E-Progress.md` (full issue log) + memory
`aep-ui-e2e-effort` + `aep-phase6-live-reactor-gotchas`. The AEP auto-heal now works
end-to-end **through the UI** (audit → detect AEP → Connect with AEP Web SDK → Auto Heal Now →
a click fires a tracked `/ee` event with `linkClicks` + `healCorrelationId` + `_aeppsemea`).
What remains are **4 UI/observability fixes** — all found live on 2026-07-05.

**Working style for this handoff (user's instruction):** create a PLAN FILE listing the 4
fixes + approach, ask the user to approve, then implement **ONE fix at a time**; after each, let
the user verify in their running UI before moving to the next. Do NOT batch them.

---

## Environment state (as left 2026-07-05)
- Backend `:8000` is in **LIVE mode** (`backend/.env` has `TAGS_MODE=live` + `AEP_HEAL_ENABLED=1`
  — REVERT to mock + restart when all testing is done). No auto-reload — restart after backend
  changes.
- Frontend `:3000` (True Measure UI). It picked up the goals-gate fix after a restart.
- Test site: local **xerabank over HTTPS** at `https://localhost:8443` via
  `Desktop/aep-live-test/serve-https.py` (self-signed; audit browser ignores cert). Must be
  running for audits/proofs. Pages load `launch-02d543d81593-development.min.js` (env
  `EN5dfa60094fc64dd2b6165bafd1d55656`).
- Adobe (demo org): property `PRfad223143a5841d89265b36e0960a9eb` (sandboxprovision), credential
  `b514d987…` (creds checklist doc), tenant `_aeppsemea`, sandbox `xerago3`, schema
  `…/schemas/d1ecd7a9…`, dev datastream `e18ceda4-508b-48ad-b717-9695d206f467`.
- **Live heal resources currently on the property** (from the successful UI heal — leave for
  rollback testing, or clean up): library `AEP Auto-Heal heal-51d8600ed28e90b5` on `EN5dfa6009`,
  rule `RL231f6502461f4139a80c39145f397408` ("AEP Heal - Button Click sendEvent"), DE
  `DE468ca096fe0342c3889bb71b520a7824` ("AEP Heal - Link Clicks XDM"). (The baseline library was
  auto-deleted by the deploy self-heal — that's expected.) `true_measure library` on
  `EN71c9d38a…` is a COLLEAGUE's — never touch.
- Junk projects exist from early failed scans (delete during cleanup).

## How to verify a click is tracked (answer to the user's question)
Manual: open `https://localhost:8443/index.html` in Chrome → F12 DevTools → **Network** tab →
filter box type `interact` → click a button/link on the page → you'll see an `/ee/v2/interact`
request; click it → **Payload/Request** shows the XDM with `web.webInteraction.linkClicks` and
`_aeppsemea.healCorrelationId`. (Or install the "Adobe Experience Platform Debugger" extension.)
Scripted: a Playwright snippet that loads the page, `preventDefault()`s link clicks, clicks, and
captures `/ee` request bodies (see the session scratchpad checks).

---

## TASK 1 — "Detected tools" column must show AEP Web SDK when present
**Symptom:** the dashboard "Your Website List" table + the audit project's detected-tools column
show **GTM + Adobe Launch** but NOT **AEP Web SDK**, even though the quick-scan detects it.
**Confirmed:** running the quick-scan fresh returns `websdk_detected = True`
(`backend/services/quick_scan/scanner.py::QuickAnalyticsScanService.scan`, detection in
`services/quick_scan/detection.py` via `services.aep_presence.aep_websdk_present` — keys off the
`alloy`/`__alloyNS` global; it works). So detection is fine; the **storage/render of
detected_tools drops AEP**.
**Where to look:** (a) how the quick-scan result's `websdk_detected` maps into the project's
stored `detected_tools` (backend `routers/quick_scan_routes.py` + wherever the project row's
detected-tools field is written); (b) the frontend website-list/table component that renders the
"Detected tools" column (dashboard/home). Find why AEP isn't included in the persisted/rendered
tool set and add it.

## TASK 2 — Auto-Heal progress must show the REAL heal steps (not the cloud-setup list)
**Symptom:** the "AEP Web SDK Deploy in Progress" dialog shows the full FROM-SCRATCH cloud-setup
step list and sticks at 8% ("Retrieve Tenant ID") forever, even though the heal actually finished.
**Root cause:** `backend/autotag_main.py` (`execute_implementation`, ~line 7462) builds
`implementation_steps` = the full cloud list (auth, tenant_id, datatypes, fieldgroup, schema,
dataset, datastream, property, websdk_extension, xdm_data_elements, websdk_rules, library_build).
But an AEP **heal** runs `services/aep_heal_setup.py::run_aep_heal_fix`, which only does: attach
to existing extension → create XDM data element → create send-event rule → build & publish, and
reports step ids like `extension` / `library_build` via its `on_step`. The displayed list and the
reported step ids don't match → the bar can't advance.
**Fix:** when `is_heal_deploy and use_aep_websdk_flow`, use a SHORT heal step list, e.g.
`auth → find_extension → create_data_element → create_rule → build_publish`, and make
`run_aep_heal_fix` report each of those step ids (thread the `on_step` callback + the
implementation status updates the frontend polls, e.g. `implementation-status/{id}`). Remove the
cloud-only steps from the heal view. Verify the bar advances 1-by-1 to 100% on a real heal.

## TASK 3 — Deploy + rollback LOG FOLDERS (observability)
Add per-run detailed logs, mirroring `logs/interaction_detection/` (which writes a
`<ts>_<...>.txt` + `<ts>_<...>_details.txt`):
- `logs/aep_heal_deploy/` — each Auto-Heal deploy: the plan, every Adobe API call + response
  (create DE, create rule, env-assign incl. self-heal, attach, build, publish), final manifest.
- `logs/aep_heal_rollback/` — each rollback: what it removed, republish, deletes, errors.
**Where:** deploy path = `run_aep_heal_fix` (+ the `build_and_publish_websdk` Reactor calls in
`autotag_main.py`); rollback = `run_aep_heal_rollback`. Would have shown instantly that the heal
succeeded despite the stuck bar. (There's an existing `services/interaction_detection_logger.py`
pattern to copy.)

## TASK 4 — Rollback button does nothing
**Symptom:** on the results page, "Roll Back" / "Roll Back All" (with "Active heal: 1") does
nothing — no navigation, no request, no change.
**Where to look:** frontend `frontend/lib/audit-auto-heal-service.ts::rollbackAepAutoHealDeploy`
(POST `/api/autotag/aep/rollback`) and its button handler in the results component
(`frontend/components/audit-results-real.tsx` — search rollback/Roll Back). Backend
`routers/autotag_routes.py::rollback_aep_implementation` reads
`config.completion_details['aep_heal_manifest']`. **Prime suspect:** the UI heal's completion
may not have persisted `aep_heal_manifest` into `completion_details` (the deploy finished on
Adobe but the progress/persist path is tied to the broken step reporting — see TASK 2), so the
rollback has nothing to act on and no-ops. Check: after a UI heal, does the config row's
`completion_details` contain `aep_heal_manifest` (property_id + created rules/data_elements +
`library_id`)? If missing, fix the deploy to persist it; then wire the button to call rollback
and show progress/result. The rollback ENGINE is proven (`run_aep_heal_rollback` works live) — the
gap is the manifest persistence + button wiring.

---

## Notes
- The heal deploy/rollback ENGINE is solid and live-verified; all 4 tasks are UI / wiring /
  observability, not Adobe-API logic.
- Backend live-mode + the leftover heal resources: fine to keep while fixing TASK 2/4 (you'll want
  a live heal to test the progress + rollback). Clean up + revert `.env` to mock at the very end.
- Known deferred (bigger, not in these 4): the heal should ADD to the env's existing library
  instead of creating a new one (currently relies on the self-heal deleting a same-env library).
  See `aep-phase6-live-reactor-gotchas` "Fix A".
