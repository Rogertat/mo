# AEP Auto-Heal — per-issue heal & rollback + library reuse (plan, 2026-07-05)

**The ask (user, in their words):** *"In my house I have 13 bulbs and I want to switch off one —
I should be able to do that, and not switch off 13 and sit in the dark."* A warning popup is a
band-aid; the real fix is per-issue ("per-bulb") control. This plan covers the TWO agreed next
work items as one architecture, because they share the same foundation:

- **A. Library reuse** — the heal must ADD to the environment's existing library instead of
  creating its own (cures occupied-env failures + the parked-library dance; prerequisite for
  deploying onto any real customer property).
- **B. Per-issue heal & rollback** — each healed issue gets its own removable piece in Adobe,
  so rolling back one row removes exactly that row's tracking and nothing else.

**Why both at once:** per-issue rollback means "remove *these specific items* from the deployed
library and rebuild". Library reuse means "add/remove *our specific items* in a library we don't
own". Same machinery (typed revision tracking + selective strip-and-rebuild — already how the
publish engine works: `build_and_publish(library_id, remove_resource_ids=…)`).

**Verified groundwork (2026-07-05, not assumptions):**
- Core click triggers are scoped by `elementSelector` — our generic rule uses
  `'a, button, [role="button"]…'` (`websdk_rules.py::default_event_settings`); that's exactly why
  one rule = 13 bulbs today. A row-specific selector in the same field = one rule per bulb.
  Payload mechanism live-proven.
- The audit does NOT yet persist a durable per-row CSS selector (generic `CTA_LOCATOR_SELECTOR`
  scan; row details carry subtype/label). → needs Phase 1.
- The rollback engine already has scenario-scoped filtering (`filter_manifest_for_rollback`),
  but the endpoint/UI never pass scenarios AND the deduped manifest tags the shared rule with
  only ONE representative scenario — both must change.

**The accepted product trade-off (user decision via the bulb argument):** today's single
blanket rule tracks clicks on *everything* (even elements the audit never listed). Per-bulb
rules track exactly the audited elements. Precision and control win over blanket coverage; a
labeled optional "catch-all clicks" fix can be added later if blanket coverage is missed.

---

## Phase 0 — Read-only investigation ✅ DONE 2026-07-05 — GO for Phase 1

**Findings (verified in code + live DB, audit 115 = the xerabank audit the heals ran from):**
1. **Adobe side confirmed:** Core click triggers scope by `elementSelector` — today's catch-all
   selector in `websdk_rules.py::default_event_settings` is exactly why one rule = all bulbs.
   A row-specific selector in the same field = a per-bulb rule. Mechanism live-proven.
2. **Pipeline exists but arrives EMPTY:** discovery computes a basic selector per element
   (`button_collector._element_snapshot`: `tag#id`, else `tag.class1.class2`) and our row
   builder already copies `inv_element["selector"]` into `element_metadata.selector`
   (`cta_tracking_engine.py` ~2654) — BUT in the real xerabank audit **every `aep_cta_*` row
   stores `selector: None, discovery_id: None`** (rows built without matched inventory items).
   Labels are stored fine.
3. **Phase 1 design sharpened:** compute the selector FROM THE LIVE ELEMENT HANDLE at
   row-build time in `cta_tracking_engine.py` (the code already runs `btn.evaluate(...)` for
   tag/role right there) — no dependency on inventory matching, no colleague code touched.
   Ladder: `#id` → `[data-*]` → `a[href="…"]` (links) → `[aria-label="…"]` → tag+classes →
   positional nth (flagged fragile). Sanitize labels for rule names (xerabank labels contain
   Unicode arrows).
4. **Concrete uniqueness test case found:** xerabank has THREE identical "Read More" links —
   a class-based selector matches all three (one switch, three bulbs again); their hrefs
   differ, so the ladder's href step disambiguates. These three links are the acceptance test
   for selector uniqueness + the double-fire guard.
5. **Phase 3 wiring note:** the heal reads per-row selectors server-side from the stored audit
   rows (`analytics_presence_scenarios.element_metadata`), not from the frontend.

*(Original Phase 0 scope, for reference below.)*
Confirm what each `aep_cta_*` audit row stores today (our engine's row details + the merged
`gap_details` structure): subtype, label/text, any element metadata. Decide the selector
strategy and the fallback ladder: stable id → data-* attributes → aria-label → href/text-anchored
→ positional (last resort, flagged fragile). Deliverable: a short findings note + go/no-go on
selector reliability per subtype. *(Colleague-owned audit code is not modified — we read only;
our AEP engine owns the rows we need.)*

## Phase 1 ✅ DONE + USER-VERIFIED 2026-07-05 (audit 117: 14/14 rows with UNIQUE selectors)
Delivered: `services/element_selector.py` (ladder + in-page uniqueness check; DOM-validated
headless — three identical "Read More" links resolved to three distinct addresses, two via
positional fallback because they share an href) + pre-click capture in `cta_tracking_engine.py`
(`selector`/`selector_source`/`selector_unique` on `element_metadata`; live capture wins,
inventory is fallback). Suite 1968/0. THREE fixes were needed along the way:
1. The capture itself (this phase's feature).
2. `enrich_aep_cta_scenario_prescriptive` REPLACED element_metadata wholesale, wiping the
   selector after capture (audit 116 came back all-None) → now merges; regression test
   `test_enrich_aep_cta_scenario_preserves_element_selector`.
3. Test-site landmine: the xerabank pages loaded TWO active Launch containers (ours + the
   colleague's dev container) racing over `window._satellite` — alloy randomly never
   initialized → AEP detection was a coin flip. Colleague's container commented out on all 9
   pages (backups: `Desktop/xerabank-Web-App/html-backup-2026-07-05/`); verified 3/3
   deterministic attach + product scan `websdk_detected: True`.

*(Original Phase 1 scope below.)*

## Phase 1 — Persist per-row element selectors at audit time (our code only)
`aep_websdk_audit_engine` records, per interaction row, `element_selector` (+ existing
subtype/label) using the Phase-0 ladder. Selector is computed from the LIVE element the audit
actually exercised — the most truthful moment to capture it. Re-audit xerabank to produce rows
with selectors. Tests: selector-builder unit tests (id/data-attr/aria/text/positional cases);
suite gate 0. **User verify:** re-run the audit; row details show a sensible selector per CTA.

## Phase 2 ✅ DONE + LIVE-VERIFIED 2026-07-05 (heal 16:21 joined the baseline; rollback 16:32 surgical)
Delivered: occupant resolution via `GET /environments/{id}/library` (live-verified endpoint);
JOIN branch in `build_and_publish_websdk` (occupant never deleted/renamed/replaced; create
only on a free env); dep attach skips extensions whose ORIGIN is already in the library;
pre/post-diffed `attached_revision_rows` recorded on the manifest (`library_ownership` +
`library_revision_rows`); rollback strips surgically via `remove_revision_rows` (legacy
manifests keep strip-all). Suite 1978/0 (+10 tests, `test_aep_library_reuse.py`).
LIVE PROOF (demo env, baseline library as the "customer" occupant): deploy joined
`LB8723b74d…` with `attached_extension_ids: []`; click tracked; rollback removed exactly the
2 recorded rows; occupant + its alloy/core rows intact; served bundle still 165KB with alloy,
zero heal remnants — the site KEEPS AEP after rollback (previously it went dark).

*(Original Phase 2 scope below.)*

## Phase 2 — Library reuse (the foundation redesign)
Deploy: resolve the env's CURRENT library → add our rule/DE revisions to it → rebuild+publish.
Create a new library ONLY if the env has none. Never delete or replace a library we didn't
create (`true_measure library` class of occupants becomes a JOIN, not a 409). Manifest gains:
`library_ownership: "existing"|"created"`, the exact revision rows we attached, per resource.
Rollback: strip exactly our revision rows from that library, rebuild, then delete our resources
— the occupant's own items are untouched. Self-heal library deletion is kept ONLY for our
legacy "AEP Auto-Heal …" parked libraries (migration path), then retired. Partial-deploy
cleanup updated to the same rules.
Files: `autotag_main.build_and_publish_websdk` + `services/websdk_publish.py` (env→library
resolution, join-vs-create), `aep_heal_setup.py`, `adobe_deploy_manifest.py`.
Live test on demo property: publish a baseline library on the env (like the real-customer
case) → heal JOINS it → clicks tracked → rollback → baseline library still there, intact,
still published. Mind the known Reactor gotchas (typed relationship endpoints, revision ids,
strip-before-delete).
**Cures:** occupied-env 409, parked-library leftovers, "deleted MY library" risk.

## Connect-form UX fixes (user requests, 2026-07-05 — do alongside Phase 3)
Found while running the Phase 2 live verification (fresh project = fresh connect dialog):
1. **Required-field gating (the important one):** the Configure/Save button was clickable
   with required fields missing — the skipped Schema field produced a live deploy failure
   (`invalid-settings: schema … id, version`). Button must stay disabled (grey) until every
   required field is filled; missing fields highlighted red with a prompt on attempt.
2. **Client Secret shown masked (dots):** the customer types it by hand — a one-character
   typo is invisible. Show it plainly like the other fields (or an eye-toggle defaulting to
   visible), per user decision.
3. **Raw internal message:** the dialog footer shows "websdkconf is saved" — replace with a
   proper message ("AEP Web SDK configuration saved").
4. **Wrong default:** Property type defaults to "Create new property"; default must be
   "Use existing property" (heals attach to the property the site already loads).
5. Credentials walkthrough saved to `docs/AEP-Connect-Form-Walkthrough.md` (user request).
6. **Rollback dialog "WHAT WE WILL ROLL BACK" bullets are GTM-worded on the AEP path**
   ("Remove GTM tags, triggers, and variables…") — `getRollbackExplanationBullets` is
   platform-hardcoded; Fix 4 corrected the main sentence but missed this block. Make the
   bullets platform-aware (found live 2026-07-05 during the Phase 2 rollback).
7. **Quote element labels in issue titles** — "Issue: AEP Button Click - Read More →" reads
   like a UI link; render the label quoted: AEP Button Click - "Read More →".

## Phase 3 ✅ CODE DONE + LIVE DEPLOY VERIFIED 2026-07-05 17:33 (functional click-check pending)
Live deploy `heal-1950f6d29e7398f9`: **11 fixes → 11 scoped rules** (unique selector-hashed
names; the three "Read More" links got three DISTINCT switches), ONE shared XDM DE, joined
into the baseline library, zero errors. Every `create_websdk_rule` carried its own
`element_selector` (details log). Suite 1987/0 (+9 tests, `test_aep_per_element_heal.py`).
Delivered: plan fan-out (`build_aep_heal_plan` + `build_scoped_rule_name`; same-selector
collapse; selector-less rows grouped + reported in `grouped_scenarios`); shared-DE
create-once/adopt-by-name; rule-name collision → skipped as `already_healed` (re-heal can
never double-fire or hard-fail); `element_selector` threaded service→TagsClient; heal_rows
now carry `element_metadata` (was dropped in THREE frontend selection builders — Select All,
category checkbox, per-row checkbox — all fixed + `HealableIssueEntry` type widened); deploy
log prints `note: heal rows received N; with element selector M`. Connect-form UX batch
delivered except the "websdkconf is saved" message (needs the user's screenshot to trace).

*(Original Phase 3 scope below.)*

## Phase 3 — Per-issue deploy: one scoped rule per row ("a switch per bulb")
- For each selected row with a selector: create ONE rule with a row-scoped `elementSelector`
  and a unique name — `AEP Heal - Click: <label> [<short-hash of row>]` (unique names also end
  the "invalid-name: has already been taken" re-heal failures; re-heal of the same row becomes
  find-and-replace, not collide).
- ONE shared XDM data element per recipe type (all click rules reference the same "Link Clicks
  XDM" DE) — the manifest tags the DE with ALL scenario_ids it serves and rollback refcounts it
  (deleted only when its last referencing rule is rolled back).
- Rows WITHOUT a reliable selector fall back to today's grouped generic rule, and the manifest
  records that grouping honestly (their bulbs share a switch — the UI will say so).
- Double-fire guard: scoped selectors must not overlap (nested elements); add an explicit test
  (two nested candidates → exactly one event each) before live rollout.
- Multi-recipe batches (click + scroll + form) naturally become per-recipe resources — free
  granularity between different fix types.
Files: `aep_heal_plan.py` (fan-out per row instead of dedupe-to-one; selector + name per fix),
`aep_heal_setup.py` (shared-DE reuse), `websdk_rules.py` (row-scoped event settings).
**User verify (live):** heal N rows → N rules in Adobe → each element's click fires exactly one
event.

## Phase 4 ✅ DONE + LIVE-VERIFIED 2026-07-05 18:31 (THE bulb test passed)
User rolled back ONE of 11 healed rows ("Open an Account" / aep_cta_13) from the UI:
rollback log shows `scope: scenarios ['aep_cta_13']`, exactly one rule deleted (by-origin
library strip), shared DE untouched; DB manifest: that rule flagged, 10 active, deploy still
"completed". Scripted click test: rolled-back element fires NO heal-id event; still-healed
"About Us" fires WITH heal id. Delivered: `remove_rows_by_origin` strip (origin resolved per
library row — works retroactively on bulk-attached deploys); STRICT scenario selection in
`run_aep_heal_rollback` (the shared filter helper is permissive by Launch semantics — not
used); shared-DE refcount (deleted only with the last rule); per-item `rolled_back` flags +
manifest-level flag only when empty; endpoint `scenario_ids` (subset check, non-subset
degrades to full for legacy grouped deploys, per-selection "already rolled back" guard,
honest persistence — auto_tag_status stays "completed" while partially active); frontend
sends selected rows' scenario ids (`getRecordScenarioId`: history event, rowKey fallback),
clears only server-confirmed rows (`finalizePartialRollbackUi`), per-row dialog copy.
Suite 1993/0 (+6 tests, `test_aep_partial_rollback.py`). NOTE seen in the click test: the
rolled-back element still shows the AUTO-HELPER's event (no heal id) — Phase 5a's case.

*(Original Phase 4 scope below.)*

## Phase 4 — Per-issue rollback (the switch actually flips one bulb)
- Frontend sends the SELECTED rows' scenario_ids/row_keys with the rollback request; "Roll Back
  All" sends none (whole deploy, as today).
- `/aep/rollback` accepts them → `run_aep_heal_rollback(scenario_ids=…)` (filter already
  exists) → strips only those rules' revisions from the library, rebuilds, deletes only them;
  shared DE deleted only when orphaned.
- Manifest gets per-resource `rolled_back` state; the deploy stays "active" while any resource
  remains; config/completion_details updated accordingly; repeat-rollback of the same row → the
  friendly "already rolled back" path.
- UI: `finalizeRollbackBatchUi` clears ONLY the selected rows' heal records (today it clears
  every record of the implementation); "Active heal" counts reflect remaining rows; the confirm
  dialog lists exactly what will be removed — and for fallback-GROUPED rows it states they
  switch off together (the old warning becomes the honest edge-case message, not the solution).
Files: `audit-results-real.tsx`, `audit-auto-heal-service.ts`, `routers/autotag_routes.py`,
`aep_heal_setup.py`, `adobe_deploy_manifest.py`.
**User verify (live — THE bulb test):** heal 13 → roll back 1 → that element stops firing,
the other 12 still fire → roll back the rest → property clean.

## FORM SUBMIT (checklist item 2) — audit side ✅ DONE 2026-07-05 evening; live heal PENDING

**Session start state:** user Rolled Back All (19:04 log: 10 remaining click rules + shared DE
deleted, baseline library rebuilt intact — verified in the served bundle: alloy present, zero
heal remnants). Submit delegate pre-verified live read-only: **`core::events::submit` exists**
in the demo-org Core package v3.3.0 and its settings schema accepts `elementSelector`
(+ bubble flags, `elementProperties`; `additionalProperties: false`). BONUS finding: the live
package also exposes **`core::events::focus` and `core::events::blur`** — the code comments
claiming Core lacks them are WRONG; form-start/form-abandon (items 3/6) can use the REAL
delegates instead of the click approximations when we get there.

**Why the first form-scoped audit came back "empty" (audit 119, contact.html, 3 forms):**
the form engine RAN and discovery saw all 3 forms, but (a) NO AEP form row carried the 'form'
interaction filter key (DB mappings only cover the Launch `form_tracking_` prefix), so scoped
filtering dropped every row, leaving only the `aep_scoped_no_target_form` fallback; (b) no
form row carried an element selector (Phase 1 capture was CTA-only), so per-bulb form heal
was impossible anyway. (Side find: 4 junk "Localhost" projects, ids 182–185, point at typo URL
`index.htm` — their scans saw a 404 page, hence no AEP card in the wizard; user can delete.)

**Delivered (audit side, suite 2004/0, `tests/test_aep_form_submit_rows.py` +11):**
1. `aep_websdk_audit_engine._capture_form_addresses` — per-visible-form durable selector
   (Phase-1 `element_selector` ladder) + label, captured right after form analysis while the
   page is live; attached as `form_results["form_addresses"]` (1-based index parity with the
   form engine's rows).
2. Per-form healable rows `aep_form_submit_{i}` — status FAIL when forms exist and no
   form-submit /ee event was seen (PASS when seen — page-level evidence, per-form attribution
   impossible), `element_metadata` carries selector/source/unique/control_label +
   `interaction_kind: "form"`, and `interaction_filter_key: "form"` pre-set (taxonomy merge
   preserves it; DB mapping 209 `interaction_kind_filter_key form→form` backs it). Aggregates
   `aep_form_submit_classified` + `aep_form_start_tracking` also stamped 'form' so they
   survive scoped audits. `aep_form_submit_{i}` resolves via the ("form",) keyword to the
   `aep_form_submit_classified` recipe.
3. Heal plan: per-element fan-out widened from click-only to `_SCOPED_TRIGGER_KIND`
   ({click: "Click", submit: "Form Submit"}); `build_scoped_rule_name(label, selector, kind)`
   (default "Click" keeps existing names byte-identical); selector-less form rows still group.

**✅ LIVE-PROVEN 2026-07-05 ~20:40 — the full form loop passed in ONE session, zero Adobe
surprises (first recipe to deploy clean on the first live try):**
- Re-audit (audit 120) stored exactly the predicted rows: 3 FAIL `aep_form_submit_{1..3}` with
  unique id selectors + 'form' keys. Cross-site validation on INTEL (audit 121) matched an
  independent headless ground-truth check row-for-row (2 visible forms incl. class-selector
  fallback `form.ighf-form.ighf-searchbar__form`; hidden 3rd form correctly skipped).
- Heal deploy `heal-c2005ba0c7db4b35` (config 12): 3 scoped submit rules (unique hashed names),
  1 shared DE, joined baseline library, "heal rows received: 3; with element selector: 3",
  publish clean. **Edge ACCEPTED `web.webinteraction.formSubmit`** — the non-standard-eventType
  worry did not materialize.
- Headed proof: contact submit → exactly ONE heal-id event (plus the Phase-5a auto-helper's
  no-heal-id click event); newsletter submit → its own heal-id event. No cross-firing.
- Bulb test: per-row rollback of `aep_form_submit_3` (newsletterForm) deleted exactly that rule,
  shared DE KEPT (refcount), library rebuilt; user verified in DevTools (payload expand:
  contact submit carries `_aeppsemea.healCorrelationId`; newsletter does not). User also
  independently rediscovered the heal id inside the served bundle via DevTools global search.
- Ops note: serve-https.py on :8443 had died mid-session; restarted (background task).
  Property state after test: contactForm + branchSearchForm rules STILL ACTIVE (config 12).

## FORM START (checklist item 3) — code ✅ DONE 2026-07-05 night; live heal PENDING

Clean slate confirmed first (Roll Back All 20:49: remaining 2 submit rules + shared DE deleted
— refcount released the DE with its last rule; baseline library intact).

**Delivered (suite 2013/0, +9 tests `test_aep_form_start_rows.py`):**
1. **Real focus delegate:** `core::events::focus` (+ blur) live-verified on the demo Core
   package — same settings schema as click (elementSelector + bubble flags). The old
   "Core has no focus event" click approximation is retired: `TRIGGER_EVENT_DELEGATES["focus"]`
   → `CORE_FOCUS_EVENT_DELEGATE`; `default_event_settings("focus")` = selector-only. Blur kept
   on the click approximation until item 6's live round (comment updated).
2. **Per-form START rows** `aep_form_start_{i}` — evidence is genuinely per-form (the form
   engine's formStart sim): FAIL (no AEP hit) / WARN (duplicates) / PASS, selector metadata
   + 'form' key. The AGGREGATE `aep_form_start_tracking` row DEMOTES to INFO summary when
   addresses exist (else the UI could heal both the grouped aggregate AND the scoped rows →
   double-fire); no-addresses path keeps the legacy grouped verdict.
3. **Plan builder:** `_SCOPED_TRIGGER_KIND` + "focus": "Form Start"; NEW
   `_scoped_event_selector` — focus rules fire on the fields INSIDE the form
   (`#contactForm input, #contactForm textarea, #contactForm select`), name still hashes the
   form's own selector; keyword `("form_start","formstart")` added ahead of the generic
   ("form",) so per-form ids stop resolving to the submit recipe; **dedup key fixed to
   (recipe_id, selector)** — submit + start on the SAME form are two switches (plain
   selector dedup silently dropped the second fix).
   Documented caveat: Core focus has no once-per-form frequency — the rule fires per field
   focus; refinement deferred.

**✅ LIVE-PROVEN 2026-07-05 ~21:45 — FIRST live firing of `core::events::focus`.**
Re-audit (audit 122) emitted per-form START+SUBMIT rows (aggregate start row correctly INFO);
heal deployed 3 focus rules clean (twice — the user rolled back before the fire test, so we
re-healed: final deploy `heal-57b34892a8886d16`, config 13; rule-name hashes identical across
deploys = element identity stable). Scripted headed proof: focus on the contact form's Name
field → exactly ONE `web.webinteraction.formStart` event with the heal id; newsletter email
box → exactly ONE of its own. No helper noise (auto click-collection ignores inputs). Bulb
rollback re-test intentionally skipped (rollback is recipe-agnostic, bulb-proven twice).
UI nit noted for later: start/submit rows show identical element labels — add the phase to
the row label (e.g. contactForm — form start). Property state: 3 form-start rules ACTIVE
pending the user's final Roll Back All.

## Classifier phase-split ✅ DONE 2026-07-05 late night (prerequisite for item 4 + honesty fix)

Found while designing field-error: `_classify_ee_event` filed EVERY form event under
`form_submit` — so once form-START rules are healed (or any start-only site is audited), the
re-audit would wrongly PASS the submit rows. Fixed: formStart→form_start, formError/invalid→
form_error, formView/load/impression→form_view, formAbandon→form_abandon; generic form events
keep the historical submit bucket. This also creates the `form_error` bucket item 4's
detection needs. Suite 2015/0 (+2 tests in test_aep_form_start_rows.py). Also live-read the
Core package for item 4: `core::events::change` schema = elementSelector + bubble flags +
value/valueIsRegex; **25 condition delegates exist incl. `core::conditions::custom-code`**
(required `source`, transformed to a function(event, target)) — the honest field-error rule
gates on `!event.element.checkValidity()`.

## Phase 5a — Disable alloy's built-in click auto-collection during heal (agreed direction)
Discovered 2026-07-05 during Phase 3 verification: the property's alloy extension has click
auto-collection ON (pre-existing customer config, not ours). It reports only non-navigating
clicks reliably (dropdown toggles PASSed the audit because of it; every navigating CTA FAILed
— the report dies with the page). On healed elements it occasionally DOUBLE-reports (its
event + our rule's). Solution (user briefed, agreed as the right direction):
- Heal deploy revises the alloy extension settings → `clickCollectionEnabled: false`,
  records the prior value on the manifest (`click_collection_was_enabled`), attaches the new
  extension revision to the library (machinery exists from Phase 2).
- Rollback restores the recorded prior value.
- Heal-confirm dialog checkbox, default ON: "Also disable the built-in automatic link
  tracking (recommended — unreliable + double-counts healed clicks). Restored on rollback."
- Side effect (desirable): dropdown rows stop luck-PASSing future audits → healable too.
- User's addition (2026-07-05): the AUDIT should also DETECT "click auto-collection enabled"
  per client (Adobe default is ON, so most clients have it) and report it as a finding —
  "unreliable automatic click tracking enabled (double-counting risk)" — making the heal its
  visible cure. Per-client check, nothing hardcoded.

## Phase 5 — Hardening + docs
Full-suite gate (0 failed) after every phase; per-run logs already cover deploy/rollback (log
per-row detail lands naturally); progress docs + CLAUDE.md + memory updates; revert `.env` to
mock at the end of each live session.

---

## Risks & open questions (tracked, not hidden)
1. **Selector durability** — dynamic sites (hashed classes, re-rendered DOM) can break
   selectors between audit and heal, and between heal and the user's later visits. Ladder +
   fallback grouping is the mitigation; Phase 0 measures how often we get a stable one.
2. **Overlap double-fire** — two scoped rules matching one click (nested elements). Guarded by
   selector construction + a dedicated test; worst case both events carry the heal correlation
   id and are visible in the proof.
3. **Rule count growth** — 13 rules is trivial for Reactor; hundreds may need batching UX
   later (out of scope now).
4. **Coverage semantics** — scoped rules track audited elements only (accepted trade-off,
   noted above).
5. **Sequencing** — Phase 2 (library reuse) intentionally lands BEFORE per-issue deploy, so
   granularity is built once, on the final foundation.

## Working protocol (same as the 4-fix session)
One phase at a time → suite gate 0 + build clean → user verifies (live phases on the demo
property only, ask-first) → next phase. Backend stays `TAGS_MODE=live` during live-verify
phases; revert to mock when pausing. All live writes: demo-org sandboxprovision property ONLY.
