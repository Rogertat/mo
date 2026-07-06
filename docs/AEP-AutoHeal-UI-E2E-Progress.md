# AEP Auto-Heal — UI end-to-end (through the product), progress + issue log

**Goal:** run the AEP click-tracking auto-heal through the actual **True Measure UI** (not the
terminal script) — audit a site → it detects the AEP gap → "Connect with AEP Web SDK" →
"Auto Heal Now" → verify → rollback. This exercises the real customer path (UI → API → Adobe).

**Started 2026-07-05.** The terminal-script path (deploy→prove→rollback) is already PROVEN
(`docs/AEP-AutoHeal-Live-Test-Runbook.md`); this doc is specifically the UI path.

---

## Environment for this effort

- Backend: running locally on :8000, flipped to **`TAGS_MODE=live` + `AEP_HEAL_ENABLED=1`**
  in `backend/.env` (added 2026-07-05 — **set back to mock when done testing**).
- Frontend: `http://localhost:3000` (user runs it).
- Test site: the local **xerabank** served over **HTTPS** at `https://localhost:8443` via
  `Desktop/aep-live-test/serve-https.py` (self-signed cert; the audit browser ignores cert
  warnings). Pages carry the demo-org snippet `launch-02d543d81593-development.min.js`
  (env `EN5dfa60094fc64dd2b6165bafd1d55656`).
- Adobe target: demo-org property `PRfad223143a5841d89265b36e0960a9eb` (sandboxprovision),
  credential `b514d987…` (checklist doc), tenant `_aeppsemea`, schema `…/d1ecd7a9…`, sandbox
  `xerago3`, datastream (dev) `e18ceda4-508b-48ad-b717-9695d206f467`.

---

## Issues faced (in order) + how each was handled

### 1. Audit forced HTTPS → plain-HTTP local server failed (`ERR_SSL_PROTOCOL_ERROR`)
The audit upgrades `http://` → `https://`. Our `python -m http.server` is HTTP-only, so the TLS
handshake failed. **Fix:** `serve-https.py` (self-signed cert via `cryptography`, port 8443).
Verified both the quick-scan and audit browser set `ignore_https_errors=True`
(`playwright_audit_browser.get_browser_context_options`), so the self-signed cert is accepted.
(The user's own Chrome still shows a "not private" warning — cosmetic, irrelevant to the audit.)

### 2. Audit did NOT detect AEP on the empty property — THE core UI-path issue
The audit only surfaces tools that are **actively running** on the page. xerabank had the
colleague's Adobe Analytics + GTM firing (detected), but our AEP property's published bundle was
**empty** (no alloy) — so there was no AEP to find a gap in, no "AEP Web SDK" tool card, and no
"Connect with AEP Web SDK" button (confirmed in code: the heal button shows only when the audit's
`deployPlatform === "aep_websdk"`, which requires AEP detection). **The product finds gaps in an
EXISTING AEP setup; it does not add AEP from scratch.** The terminal script sidestepped this by
feeding the recipe in directly. → **Chosen fix: Option 1 — stage a realistic baseline** (Web SDK
loading + page-views) on the property so the audit detects AEP and finds "clicks missing".

### 3. Page-load trigger delegate id was WRONG (real code bug, FIXED)
Building the baseline's page-view rule 400'd: Core package "does not provide delegate
`core::events::windowLoaded`". Live query of the Core package's event delegates
(`GET /extension_packages/{core}` → `.attributes.events[].id`) showed Core uses **hyphenated**
ids: `core::events::window-loaded`, `core::events::enters-viewport`, `dom-ready`, etc. Our
`websdk_rules.py` used camelCase (`windowLoaded`, `entersViewport`) — which only ever worked for
single-word events (click/submit/hover). **Fix (committed):** `CORE_PAGE_LOAD_EVENT_DELEGATE =
core::events::window-loaded`, `CORE_ENTERS_VIEWPORT_EVENT_DELEGATE = core::events::enters-viewport`;
tests updated. This bug would have broken live heals for page-load / scroll / form-view triggers.

### 4. Baseline published — alloy loads, but 0 page-view /ee on load (OPEN)
After the trigger fix, the baseline library ("Xerabank Site Library", alloy + core + page-view
rule with a valid `window-loaded` trigger) published to `EN5dfa6009`; the served bundle carries
alloy (170 KB, `alloy: True`, `sendEvent: True`). BUT a headless load fired **0** `/ee interact`
calls. Hypotheses: alloy default **consent** gating (queues until consent), or the page-view
sendEvent action not resolving the XDM data element by name. Does NOT block AEP *detection*
(which keys off alloy being present as a page global), but needs resolving for a clean
"page views work, clicks don't" story. **TODO: diagnose.**

### 5. Env "one library per slot" vs the heal creating a new library (KNOWN, next big step)
Each Launch environment holds ONE library. The baseline now occupies `EN5dfa6009`. When
"Auto Heal Now" runs, the heal creates a NEW library and tries to attach the same env → 409
`environment-in-use`. The self-heal (added earlier) only deletes a blocker **named
"AEP Auto-Heal …"**; the baseline is "Xerabank Site Library" (deliberately, so it's not deleted)
→ so the heal would 409 and fail. **Correct fix (NOT yet done): the heal should ADD its rule to
the EXISTING library on the env and rebuild (how real Launch works), tracking exactly the
revision ids it added so rollback removes only those** (keeping the baseline). This replaces
"create a new library each run" and also permanently cures the env-clog. See "Remaining work".

### 6. "No matching industry goals found" blocked the AEP heal (real frontend bug, FIXED)
Clicking "Auto Heal Now" through the UI threw *"No matching industry goals found for the
selected audit issues."* Root cause: `frontend/lib/audit-auto-heal-service.ts` runs an
**Adobe-Analytics goal auto-selection** (fetch industry goals → match → save) BEFORE the
platform branches, and it throws if the project has no matching industry goals. But the **AEP
branch never uses those goals** — it sends `scenario_ids`/`heal_rows` to `/aep/trigger-
implementation`, and the **backend explicitly skips goal-based deploy for AEP**
(`autotag_main.execute_implementation`: the goals/validation block is gated on
`is_heal_deploy and not use_aep_websdk_flow`). So a bare test project (no industry goals) was
blocked for no reason. **Fix:** wrap the goal auto-selection in `if (deployPlatform !==
"aep_websdk")` (hoist the `project` fetch out, since a non-AEP fallback path uses it). Frontend
`npm run build` clean. Needs a frontend reload/restart to take effect. This unblocks "Auto Heal
Now" for AEP.

### (context) Env-clog self-heal — already fixed earlier + live-verified this session
Deploy env-assign now parses an `environment-in-use` 409, and if the blocker is OURS
(`is_heal_library_name`, "AEP Auto-Heal …") deletes it + retries. Live-verified 2026-07-05
during the baseline runs (it auto-cleared a stale `LB08d9e80a…`). A non-ours occupant is never
touched.

---

### 🏆 UI END-TO-END SUCCEEDED (2026-07-05)
After the goals-gate fix, "Auto Heal Now" through the UI **deployed the click-tracking heal**:
new rule "AEP Heal - Button Click sendEvent" + DE "AEP Heal - Link Clicks XDM" in a published
library on `EN5dfa6009` (the self-heal auto-cleared the "AEP Auto-Heal Baseline" occupant). The
served bundle carries alloy + `linkClicks` + `healCorrelationId`. **Functional proof:** a click
on the page fires **1 `/ee` interact call with `linkClicks=True`, `healCorrelationId=True`,
`_aeppsemea=True`.** Full loop (audit → detect → connect → Auto Heal Now → tracked click)
works from the UI.

### 7. Display bugs surfaced (NOT fixed — cosmetic, follow-ups)
- **Progress bar stuck at 8%:** the deploy dialog shows the FULL cloud-setup step list
  (auth → tenant_id → datatypes → fieldgroup → schema → dataset → datastream → property →
  extension → data_elements → rules → library_build), but a HEAL reports different step ids
  (`extension`, `library_build`). So the bar can't advance past "Retrieve Tenant ID" even though
  the heal finished. Fix: give the AEP heal its own short step list (attach DE + rule → build/
  publish) or map heal steps to the display.
- **"Detected tools" table shows GTM + Adobe Launch, not AEP:** the project's stored
  detected_tools (from the quick-scan) doesn't surface AEP Web SDK in that column even though the
  audit detected it. Display/persistence mismatch — investigate `detected_tools` storage.
- **Observability gap (user suggestion — worth doing):** add a **deploy/heal log folder**
  (like `logs/interaction_detection/`) capturing each deploy's steps + Adobe responses. It would
  have shown instantly that the heal succeeded despite the stuck bar.

## What's DONE
- HTTPS local server for the audit (`serve-https.py`, 8443).
- Root-caused why the UI can't detect empty AEP (product finds gaps in existing AEP).
- **Fixed the Core delegate-id bug** (window-loaded / enters-viewport) + tests.
- Published a working **baseline** (alloy loads on the page) → the page now RUNS the Web SDK.
- Backend flipped to live mode for the test.

## Remaining work (the path to a UI heal)
1. **Confirm the UI now detects AEP** — user re-diagnoses `https://localhost:8443`; check the
   "Configure audit" dialog now offers an **AEP Web SDK** card (and the results page shows
   "Connect with AEP Web SDK").
2. **Heal reuses the env's existing library** (add heal rule + track its revision ids; rollback
   removes only those, keeps the baseline; never delete the baseline library). This makes
   "Auto Heal Now" succeed with the baseline present. Biggest remaining code change.
3. **(Optional) Fix baseline page-view /ee firing** (consent or DE-name resolution) for a clean
   "page views work, clicks don't" gap.
4. Full UI pass: audit → Connect AEP (credential + auto-fetched dropdowns) → Auto Heal Now →
   verify → rollback.
5. **Cleanup after testing:** remove the baseline library/rule/DE, set `.env` back to mock,
   delete the junk projects created by the early failed scans.

## Safety / state notes
- Backend is in LIVE mode during this test — revert `.env` (remove `TAGS_MODE`/`AEP_HEAL_ENABLED`)
  + restart when done.
- The baseline library is "Xerabank Site Library" (NOT "AEP Auto-Heal …") so the self-heal
  won't delete it. Current baseline ids: library `LBf96ee31c38aa46da8aa40827a9c08d98`,
  rule `RL048280f2f01b4061bcc80b9055844a4c`, DE `DEac6e7492a6ec4396a31af99215107eff`.
