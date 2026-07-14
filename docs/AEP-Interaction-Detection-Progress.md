# AEP Interaction Detection — Living Progress

> Single window into the AEP interaction-detection effort. Updated after every loop completion. Last update: 2026-07-13 (overnight run — final).

## Phase tracker

| Phase | State | Notes |
|---|---|---|
| 1 — Codebase inventory | ✅ done 2026-07-12 | See [AEP-Interaction-Detection-Inventory.md](AEP-Interaction-Detection-Inventory.md). 7/12 categories adversarially verified; Click, Gesture, Media, Feedback, Authentication spot-verified manually (verifier agents hit a session limit; decisive citations re-read and confirmed) |
| 2 — Ground-truth call library | ✅ done 2026-07-12 (user-approved) | All 70 on xerabank + 16 on Luma + 53 on the LOCAL HTTPS bench (https://localhost:8443/interactions.html), headed. 70 call-log files in docs/aep-interaction-call-log/ + 7 cross-site findings in its README. Raw artifacts: logs/aep-interaction-tests/2026-07-12/ground-truth/. Tracking-present captures for scroll/hover need heal rules deployed (rules currently rolled back — 0 in container) |
| 3 — Fix plan | ✅ APPROVED 2026-07-12 | Scope P1–P5 (F9 gestures deferred, decision D3). D1: user deploys interactions.html to the live server themselves. D2: heal-rule deploys allowed, ask right before each |
| 4 — Fix + test-until-green | ✅ CAMPAIGN COMPLETE 2026-07-13: **48/70 closed live, 22 marked with reasons, 0 unaccounted** (see the overnight section + final summary table below) | F1–F8 landed (F9 gestures deferred, D3). Backend suite is a GREEN GATE again (990 passed / 0 failed in the AEP sweep; the 19 stale `cta`-retirement assertions were refreshed). LIVE: two-sided bench sweep — 48 keys, 75 scenarios, **0 false passes AND 0 missed passes**; Luma sweep; Authentication 6/6; keepalive + Image click; D2 deploy→prove→rollback cycle |

# BACKLOG-13 RECIPE CAMPAIGN 2026-07-13 (day) — the 13 no-recipe keys get their heals

> Living section; updated per closure cycle. Prerequisite work same day: **Heal Preview**
> (Phase 4 "Preview first") is live — every deploy below runs preview → fingerprint →
> apply, and the harness asserts previewed == applied per cycle
> (docs/aep/Heal-Preview-Implementation.md).

**Scope (exact UI labels):** Text input, Date picker, OTP input, Alert popup, Tooltip,
Image zoom, Lightbox interaction, Gallery interaction, Loading indicators, Progress bars,
Toast notifications, Password toggle, OTP verification. Gestures stay out of scope.

**Recipes built + unit-tested (39 new tests green, suites diff-clean):** three proven
templates — fieldChange (text/date/OTP entry, name = `%this.name%`, values NEVER sent),
linkClicks click (the 8 click keys, `%AEP Heal - Click Name%` resolver + linkClicks.value=1),
statusMessage impressions (loading `web.statusMessage.loading` / progress
`web.statusMessage.progress`, constant names, enters-viewport firstEntry).

**Alignments shipped with the recipes:**
- Tooltip probe now hover-then-CLICKS (tooltip contracts are click-shaped on every platform;
  hover-only could never fire a click rule — the hover-shown variant stays on the Hover
  tooltip key).
- OTP-verification probe clicks the VERIFY control after the digit fill (verification IS the
  submit step; focus phase preserved for Launch/GTM contracts; digits never leave the page).
- Click-name resolver gained an own-`alt` branch (an `img[role=button]` control resolved
  name='' before — zoom/lightbox images).
- Old `password_toggle/otp_verification stay unmapped` test updated to the new user-directed
  contract (mapped WITH hard PII guards — no value token may appear; asserted).

**DB reshape re-run (Roger-approved in the moment):** the colleague insert-if-missing reseed
had AGAIN resurrected the 4 observe-only feedback rows (error/success/loading/progress,
click-shaped) — re-deleted via the ratified idempotent migration, backup
`backend/db/migration/backups/reshape_aep_blueprint_contracts_pre_20260713-160314.json`.
Error/Success un-regressed; Loading/Progress unblocked. Suhail flag still stands.

**Live batches (pairwise-disjoint selectors, asserted by unit test; strict guards as ever —
exact contract eventType + beacon attributed to the row's own control, ambiguous → solo
re-run, rollback + CDN-clean + bench-silence gate between batches):**

| Batch | Recipes | Status |
|---|---|---|
| `input_fields` | text_input, date_picker, otp_input | ✅ **ALL 3 CLOSED.** Batch cycle #2: Text input + Date picker PROVEN (control-name), 9/9 rows FAIL→PASS, rollback 3→0, bench silent. OTP input ambiguous in-batch → automatic solo: FAIL→PASS FLIPPED (2 rows, only the OTP rule live — unambiguous), rollback 1→0, CDN clean, bench silent. preview==applied verified on all three deploys. Cycle #1 = the merge regression below (rollback+silence held) |
| `overlay_auth_tail` | alert_popup, tooltip, password_toggle, otp_verification | **Alert popup + Tooltip + Password toggle PROVEN (control-name)** — all four FLIPPED FAIL→PASS (tooltip on "Rates info ⓘ" via the new hover-then-click probe; password toggle on the eye button), preview==applied verified, rollback 4→0, bench silent. OTP verification flipped batch-ambiguous → solo: **FAIL→PASS FLIPPED** (only the verify rule live — "Verify OTP" beacon unambiguous), rollback 1→0, CDN clean, bench silent. ✅ **ALL 4 CLOSED** |
| `media_tail` | image_zoom, lightbox, gallery | ✅ **ALL 3 CLOSED** (cycle #2): all FLIPPED + **PROVEN control-name** ("Zoomable promo image" / "Open image in lightbox" / "Show image N" — the resolver's own-alt branch and ancestor climb both proven live), rollback 3→0, bench silent; clean-sweep gallery solo spot-check FLIPPED (1→0, silent). Cycle #1 = the probe-label finding below (all flipped, attribution ambiguous; rollback+silence held) |
| `feedback_tail` | toast, loading_indicators, progress_bars | ✅ **ALL 3 CLOSED.** Batch: **Toast PROVEN (control-name** — beacon named by the toast's own copy). Loading + Progress failed the batch on TWO stacked causes, both fixed: (1) the colleague reseed resurrected their click-shaped registry rows AGAIN (strikes #3 at 17:18 and #4 at 18:12 — reshape re-run each time, backups kept); (2) the at-load-visible demo-strip spinner consumed the firstEntry impression during the alloy identity handshake (beacon flushed after the window). Fixes: reshape re-runs + a **below-fold loading primer** on the bench (strip-style, text-bearing — the deep `.ix-spin` span is unreliable in the audit context per the bench's own primer note). **Progress solo: FAIL→PASS FLIPPED** (clean window, `no_blueprint` absence → legacy observe verdict PASS). **Loading solo #4: FAIL→PASS FLIPPED** (4 calls on "Loading your offers…"), rollback 1→0 + silent every cycle |

**END-STATE VERIFY (2026-07-13 18:26): PASS** — CDN development library serves `rules:[]`,
zero RL ids in the bundle, config-61 manifest carries 0 active rules / 0 active data elements
(`final-property-clean-verify.json`). Every deploy this campaign previewed first, applied with
the fingerprint, and passed the previewed==applied assertion (11 for 11).

**⚠ RESEED CADENCE (Suhail, Monday — now urgent):** the insert-if-missing reseed resurrected
the 4 observe-only feedback rows FOUR times on 2026-07-13 alone (≈02:02-undo, 11:48Z, 17:18,
18:12 local). Each re-run of the ratified reshape migration cleans it (4 backups kept today),
but until his branch carries the new catalog every colleague-backend restart regresses
error/success re-audits and would have blocked loading/progress closure. Consider the
reshape-instead-of-delete hardening (seed loading/progress with honest statusMessage rows —
insert-if-missing can't overwrite present rows) as the permanent fix — team decision.

**SECOND LIVE-FOUND PROBE GAP (media_tail cycle #1, fixed):** hero_media rows were labelled
by `inner_text → aria-label → "img media control"` — text-free images all fell to the tag
fallback, so a correctly-named beacon ("Zoomable promo image") could never be attributed to
its row. Fix: the probe now derives `control_label` with the SAME climb the click-name
resolver uses (nearest actionable ancestor, text → aria-label/title → own alt → child alt),
so row labels and beacon names agree by construction (hero_media_probe.py; 8 existing
hero/carousel tests green).

**LIVE-FOUND MERGE REGRESSION (cycle #1, fixed in-tree, 4 new unit tests):** the develop
refactor removed the blueprint fallback — a prescriptive row with no site-crawled datalayer
event now hard-fails `missing_datalayer` BEFORE any beacon is compared ("Site must push a
data-layer interaction event; blueprint fallback is disabled"). Cycle #1's deployed
fieldChange rules demonstrably FIRED (2 captured Edge calls per row) yet all 3 keys failed
with the beacons never judged. That rule encodes the Launch/GTM worldview; on the Web SDK
path the Edge XDM beacon IS the tracking — and it would equally regress re-audits of the
ALREADY-CLOSED prescriptive keys (checkbox/radio/file_upload, text_link…) on any
no-datalayer site. Fix: platform-guarded at all four `prefer_site_contract` sites in
`prescriptive_probe.py` — `aep_websdk` keeps the BLUEPRINT contract when no site event
exists (source labelled `aep_blueprint_contract`); Launch/GTM behavior byte-identical
(their 5 pre-existing prescriptive test failures unchanged). ⚠ Flag to Suhail/Jothi with
the other merge items.

# OVERNIGHT RUN 2026-07-13 (hands-free) — every interaction accounted for

**TALLY: 48 of 70 closed (full deploy → prove → rollback → silence, strict attribution) —
22 marked with their honest reason — 0 unaccounted.** The night started at 23/70.
Property end state VERIFIED: 0 enabled rules (33 disabled pre-existing baseline), 15 baseline
data elements, CDN serving `rules:[]` with zero heal rules. Nothing committed or pushed.

## Decisions waiting on you

1. **Form row can't flip until form_engine.py uses trusted clicks** — the recipe itself is
   PROVEN live (trusted-click experiment artifact). form_engine.py is jotheeswaran.m's code
   (read-only for this campaign). Decide: he fixes, or you approve a campaign-side change.
2. **Pop up interaction + Hero banner interaction** stay INFO on the scoped-CTA path until the
   discovery placement-mapping gap is fixed — same colleague-owned decision that has been
   pending since the troweprice finding.
3. **Adopt-by-name staleness (bit twice now)** — deploys adopt pre-existing DEs as-is, so
   payload fixes never reach Adobe until someone patches the DE by hand. Product decision:
   patch-on-adopt vs versioned DE names.
4. **Gesture recipes (swipe / drag / pinch / pull / long-press)** — Core has NO touch-gesture
   delegates (verified against the live extension package), so recipes would need custom-code
   listeners; also needs real touch hardware to prove. Scope decision (WBS 7.x tail).
5. **The remaining no-recipe keys** (text_input, date_picker, otp_input, password_toggle,
   otp_verification, alert_popup, tooltip, toast_notifications, loading_indicators,
   progress_bars, image_zoom, lightbox, gallery) — recipe-workstream backlog priorities.
6. **Suhail flag (Monday)**: his backend's insert-if-missing seeding resurrected the 4 deleted
   feedback blueprint rows TWICE tonight (23:38 restart undid the 23:20 re-run); permanent only
   once his branch carries the new catalog. The reshape migration is idempotent and was re-run
   both times (backups kept).
7. **Zero-fix deploys still report 9/9 success** (product backlog, from yesterday) — fail
   loudly on `fixes == []`.

Startup verified the handoff state exactly (backend + bench answering; property 0 enabled
rules / 33 disabled baseline / 15 baseline DEs; CDN serving `rules:[]`), then restart #3
activated the click-name resolver + widened hover selector. The colleague backend's
insert-if-missing seeding had resurrected the 4 observe-only feedback blueprint rows — the
approved `reshape_aep_blueprint_contracts.py` was re-run (twice tonight: they came back again
at 23:38 after another colleague-backend restart; backups
`...pre_20260712-232025.json` and `...pre_20260713-020216.json`).

Every closure below is a full deploy → prove → rollback → silence cycle on the bench
(https://localhost:8443/interactions.html, config 61 / project 396), with the strict
attribution guards unchanged. The rollback + silence gate held after EVERY cycle, including
two cycles interrupted by the environment (see "background-task kills" below) — both were
resumed with `--resume-impl` and rolled back clean. The property ends the night at 0 enabled
rules, verified via Reactor AND the CDN.

## Cycle ledger (chronological)

| Cycle | Outcome |
|---|---|
| batch `selection` | Filters, Sort selection, Tabs, Multi-select dropdown ALL FLIPPED, control-name attribution; clean-sweep guard → solo spot-check |
| solo `aep_filter_tracking` (spot-check) | Filters FLIPPED solo — batch accepted |
| batch `overlay_nav` | Modal + Side drawer FLIPPED proven; Hamburger flipped ambiguous ("☰"); Confirmation dialogs no-flip → guard-2 solos |
| solo `aep_modal_tracking` ×3 | #1: modal re-proven (PRE even PASSed via an auto-collection beacon); #2 exposed the REAL confirm blocker (probe clicked the dialog container); #3 after both fixes: **Modal interaction + Confirmation dialogs FLIPPED** — confirm beacon `linkClicks` named "Dismiss" = its own dialog button |
| solo `aep_hamburger_menu_tracking` | FLIPPED; beacon name "☰" is the button's own glyph (solo context) |
| batch `media` | Video FLIPPED (media-play delegate PROVEN live — the guessed id `core::events::media-play` exists, verified against the extension package before the run); carousel INFO (probe selector gap) → solos |
| solo `aep_carousel_tracking` | FLIPPED after probe-selector widening; beacons named by the arrows' own glyphs "‹" / "›" |
| solo `aep_video_play_tracking` | FLIPPED; beacon "ixVideo" = the played element's id; media-play fires only on real playback → attribution by construction |
| solo `aep_form_submit_classified` | NO FLIP — see the Form finding below (recipe proven separately; simulation is the gap) |
| solo `aep_internal_search_classified` ×2 | #1 INFO→INFO was CORRECT (the bench had NO search element); added an ixSearchForm card (location-card precedent) → #2 **FLIPPED**, `internalSearch` beacons named "Internal search", absence-FAIL proven in the same cycle |
| form trusted-click experiment | deploy → ONE trusted submit click → `web.webinteraction.formSubmit` beacon from "AEP Heal - Form Submit sendEvent" + auto-collection "Log in" → rollback + silence. **The form recipe works.** |
| solo `aep_scroll_depth` ×2 | #1: reloads alone insufficient (pattern checks stop mid-page; footer sentinel never enters view). #2 after the depth-leg fix: **Sticky scroll, Scroll reveal animation, Parallax scroll ALL FLIPPED** (each in its own pageview window). Horizontal scroll deliberately NOT flipped — a vertical beacon would be a false pass |
| solo `aep_error_message_tracking` (killed → resumed → re-run) | Resumed run PROVED the rule fires (`web.statusMessage.error` ×2 named "Error message" on the row's own banner) but FAILed on gap=wrong_event — the resurrected linkClicks contract; after the migration re-run: **FLIPPED** |
| solo `aep_success_message_tracking` (killed → relaunched) | **FLIPPED** |
| group `aep_button_click_tracking` (+ resume after the resolver patch) | **Click to top FLIPPED** (the old "0 calls with a live rule" died with the stale-DE payload era); **Text link click closed** (16 PASS rows, each beacon named exactly by its own link; the 2 persistent FAILs are menu items hidden inside the collapsed Products dropdown — they PASS under the Dropdown menus key); **Logo/Home click closed** after the resolver patch — beacon named "Xera Bank — Home" (aria-label branch, the image-wrapped case the resolver was built for); Pop up + Hero banner INFO (colleague-owned discovery placement-mapping gap) |
| logo resolver experiment | Root-caused the Logo regression: **adopt-by-name served the stale interim `%this.@cleanText%` DE** — the resolver DE shipped in the library but nothing referenced it. Fixed by patching "AEP Heal - Link Clicks XDM" in place to `%AEP Heal - Click Name%` + re-attaching the head revision + rebuild (precedented 07-12 patch; KEEP, never revert). Trusted logo click then carried name "Xera Bank — Home" |
| group `aep_hover_tracking` + dwell experiment + cycle #3 | #1: 0 flips with the widened selector AND re-shaped contracts AND trusted hovers. Dwell experiment (trusted approach + wiggle + 3s dwell ×3 targets): ZERO beacons → recipe defect. Schema pulled from the live extension package: **Core hover `delay` requires minimum 1; the rule shipped `delay: 0`** — out of contract, the delegate never arms. Fixed to `delay: 100` + regression test; cycle #3: **ALL 5 HOVER KEYS FLIPPED** — `web.webinteraction.hover` beacons attributed to their own controls ("Products ▾", "Rates info ⓘ", the logo, the zoom image); rollback + silence clean. The "hover needs a real mouse" caveat is retired — trusted hover fires the delegate fine once the rule is schema-conformant |
| solo `aep_overlay_impression_tracking` ×2 | #1 no-flip but the dismissal fix proved itself (probe FOUND the overlay: FAIL, no longer INFO); two more stacked gaps diagnosed — the probe only DISMISSED the always-visible sample (its per-element firstEntry was consumed at page-load, before any window) and the rule selector had no fullscreen rung. #2 after the open-inside-window interact + `[class*="fullscreen" i]` rung: **Full-screen overlay FLIPPED** — `web.overlay.impression` captured as the overlay opened |

## Defects found and fixed tonight (all in-tree, all unit-tested)

1. **Overlay dismissal deletes scoped probe targets** — `engines/aep.py` nudge-phase
   `escape_popup` (JS removal) deleted the bench's `.overlay.fullscreen-overlay` before probes
   ran. Now skipped ONLY for audits scoped to overlay subtypes
   (`OVERLAY_PROBE_SCOPE_KEYS` + `_overlay_dismissal_skipped`; 5 tests).
2. **Modal rule selector missed `role="alertdialog"`** — ARIA's confirmation-dialog role;
   a real confirm card with no "modal" class could never fire the rule (rules.py; test).
3. **Confirmation probe clicked the dialog CONTAINER** — a dialog whose only button said
   "Dismiss" fell through the Confirm/Cancel text heuristics, and a click on the div can never
   match `… button` rule selectors. Any-visible-button rung added before the container fallback
   (`feedback_probe._dialog_interact_builder`, hoisted + 4 tests).
4. **Carousel probe selector missed realistic arrows** — arrows labeled "Next slide" with an
   "…-arrow" class matched none of the rungs (exact `[aria-label='Next']`). Container-scoped
   rungs added (hero_media_probe; test).
5. **Scroll pattern probes never reached the depth sentinel** — sticky/reveal/parallax checks
   stop mid-page, so a footer `enters-viewport` rule could not fire even with per-subtype
   reloads. `_finish_with_depth_scroll` ends each vertical pattern's window at the page bottom;
   horizontal is deliberately excluded (test).
6. **Hover rule `delay: 0` violates Core's schema (minimum 1)** — the delegate never fires; ​
   proven live, schema-confirmed. `delay: 100` + regression test.
7. **Adopt-by-name served the stale Link-Clicks DE payload AGAIN** (second bite of the known
   product defect) — patched the baseline DE to the resolver token; the durable fix
   (patch-on-adopt vs versioned DE names) stays a product decision.
8. **Bench gaps**: no search element (ixSearchForm card added); the fullscreen-overlay sample
   was dismissal-deleted (fix 1).

## Product findings for the backlog (not fixed tonight)

- **form_engine.py submit simulation is beacon-blind** — synthetic in-page clicks produce ZERO
  Edge requests (auto-collection included), while a trusted click on the same button beacons
  fine. The audit's Form row cannot flip until the simulation uses trusted clicks.
  form_engine.py is colleague-owned → decision item.
- **Discovery placement mapping (colleague-owned)** keeps Pop up interaction + Hero banner
  interaction INFO on the scoped-CTA path (elements exist; the classifier never maps them).
  Same standing item as the earlier troweprice finding.
- **Adopt-by-name staleness** (above) — patch-on-adopt vs versioned DE names.
- **Background-task kills at ~25-27 min** (this session's harness, not the product): four
  long closure cycles were killed mid-run; the protocol held (resume-impl / relaunch;
  detached-process + monitor pattern used for the ~50-min hover cycles).


## FINAL SUMMARY TABLE — all 70 interactions (end state 2026-07-13)

| Main category | Sub-interaction | Detection status | Recipe built | Live proof | Heal proven | Rollback proven | Notes |
|---|---|---|---|---|---|---|---|
| Page Lifecycle Interactions | **Page Load** | ✅ closed | `aep_page_view` | D2 cycle: pageViews beacon on load | Yes | Yes | Closed 2026-07-12 (D2). |
| Click Interactions | **Button click** | ✅ closed | `aep_button_click_tracking` | auto linkClicks with 0 rules AND rule-driven traffic (D2) | Yes | Yes |  |
| Click Interactions | **Text link click** | ✅ closed | `aep_button_click_tracking` | 16 PASS rows, each beacon named exactly by its own link ('Home', 'Contact', 'Prev', '1'…); FAIL side proven on untracked links | Yes | Yes | 2 persistent FAILs = links hidden inside the collapsed Products menu (they PASS under the Dropdown menus key, which opens the menu first). |
| Click Interactions | **Logo/Home click** | ✅ closed | `aep_button_click_tracking` | PASS with the rule beacon named 'Xera Bank — Home' (click-name resolver, aria-label branch — the image-wrapped case the resolver was built for) | Yes | Yes | Adopt-by-name had served the stale @cleanText DE (empty name on image links) — the baseline DE is now patched to reference the resolver; keep, never revert. |
| Click Interactions | **Click to phone** | ✅ closed | — | auto-collected (tel: link), beacon attributed | n/a (already tracked) | n/a |  |
| Click Interactions | **Click to WhatsApp** | ✅ closed | — | auto-collected (wa.me link), beacon attributed | n/a (already tracked) | n/a |  |
| Click Interactions | **Click to top** | ✅ closed | `aep_button_click_tracking` | FAIL→PASS in the button group (twice — original run + resume) | Yes | Yes | The old '0 calls with a live rule' mystery died with the stale-DE %event% payload era. |
| Click Interactions | **Card click** | ✅ closed | — | auto-collected card anchor, attributed | n/a (already tracked) | n/a |  |
| Click Interactions | **Image click** | ✅ closed | — | live PASS on xerabank via real probe + page restore | n/a (already tracked) | n/a |  |
| Hover Interactions | **Hover highlight** | ✅ closed | `aep_hover_tracking` | FAIL→PASS; web.webinteraction.hover beacon on its own control | Yes | Yes | The whole family was blocked by ONE defect: the rule shipped delay:0 while Core's hover schema requires minimum 1 — the delegate never armed. Fixed to delay:100. The old "needs a real mouse" caveat is retired: trusted hover fires it fine. |
| Hover Interactions | **Hover animation** | ✅ closed | `aep_hover_tracking` | FAIL→PASS; hover beacon on its own control | Yes | Yes | Same delay fix. |
| Hover Interactions | **Hover tooltip** | ✅ closed | `aep_hover_tracking` | FAIL→PASS; hover beacon on 'Rates info ⓘ' | Yes | Yes | Same delay fix. |
| Hover Interactions | **Hover dropdown** | ✅ closed | `aep_hover_tracking` | FAIL→PASS; hover beacon on 'Products ▾' | Yes | Yes | Same delay fix. |
| Hover Interactions | **Hover zoom** | ✅ closed | `aep_hover_tracking` | FAIL→PASS; hover beacon on the zoom image | Yes | Yes | Same delay fix. |
| Scroll Interactions | **Vertical scroll** | ✅ closed | `aep_scroll_depth` | rule beacon web.webinteraction.scroll PASSes real DB contract | Yes | Yes |  |
| Scroll Interactions | **Horizontal scroll** | 📝 marked | `aep_scroll_depth (vertical only)` | Not live-provable by a vertical-depth rule — sideways movement never crosses a depth threshold; needs its own signal (horizontal-scroll listener rule) | No | n/a | Deliberately NOT forced (a vertical beacon would be a false pass). Absence side proven. |
| Scroll Interactions | **Infinite scroll** | ✅ closed | `aep_scroll_depth` | WARN→PASS full cycle 2026-07-12; re-flipped in both 07-13 re-runs | Yes | Yes |  |
| Scroll Interactions | **Sticky scroll** | ✅ closed | `aep_scroll_depth` | FAIL→PASS after depth-leg fix (own pageview window) | Yes | Yes |  |
| Scroll Interactions | **Scroll reveal animation** | ✅ closed | `aep_scroll_depth` | WARN→PASS after depth-leg fix | Yes | Yes |  |
| Scroll Interactions | **Parallax scroll** | ✅ closed | `aep_scroll_depth` | WARN→PASS after depth-leg fix | Yes | Yes |  |
| Input Interactions | **Text input** | ✅ closed | `aep_text_input_tracking` | FAIL→PASS PROVEN (control-name, batch `input_fields` 2026-07-13); fieldChange named %this.name% — typed text never sent | Yes | Yes | Backlog-13 campaign. |
| Input Interactions | **Search input** | ✅ closed | `aep_internal_search_classified` | FAIL→PASS: internalSearch beacons named 'Internal search'; bench got a search card (it had NO search element — earlier INFO was correct) | Yes | Yes |  |
| Input Interactions | **Form** | 📝 marked | `aep_form_submit_classified` | RECIPE PROVEN live (trusted-click experiment: formSubmit beacon from the deployed rule + rollback+silence) but the audit row cannot flip: form_engine.py's submit simulation is synthetic in-page clicks that produce zero Edge requests | Rule fires (proven) | Yes | DECISION: fix belongs in colleague-owned form_engine.py (trusted clicks). |
| Input Interactions | **Checkbox selection** | ✅ closed | `aep_checkbox_tracking` | FAIL→PASS ×2, fieldChange, control-name attribution | Yes | Yes |  |
| Input Interactions | **Radio button selection** | ✅ closed | `aep_radio_tracking` | FAIL→PASS ×2, fieldChange named by clicked values | Yes | Yes |  |
| Input Interactions | **Date picker** | ✅ closed | `aep_date_picker_tracking` | FAIL→PASS PROVEN (control-name, batch `input_fields`); fieldChange named ixDatePicker | Yes | Yes | Backlog-13 campaign. |
| Input Interactions | **File upload** | ✅ closed | `aep_file_upload_tracking` | FAIL→PASS, fileUpload eventType, field-name only (no filename) | Yes | Yes |  |
| Input Interactions | **OTP input** | ✅ closed | `aep_otp_input_tracking` | Batch-ambiguous → solo: FAIL→PASS FLIPPED ×2 rows (only the OTP rule live); fieldChange named by FIELD id — digits NEVER leave the page | Yes | Yes | Backlog-13 campaign; hard PII guard unit-asserted. |
| Selection Interactions | **Dropdown menus** | ✅ closed | `aep_dropdown_tracking` | 3/4 rows FAIL→PASS with %this.@cleanText% names | Yes | Yes | 4th row = native <select> change-vs-click caveat (documented in plan.py). |
| Selection Interactions | **Multi-select dropdown** | ✅ closed | `aep_multi_select_tracking` | FAIL→PASS in selection batch, control-name attribution | Yes | Yes |  |
| Selection Interactions | **Tabs** | ✅ closed | `aep_tab_tracking` | FAIL→PASS in selection batch, control-name attribution | Yes | Yes |  |
| Selection Interactions | **Filters** | ✅ closed | `aep_filter_tracking` | FAIL→PASS in batch AND solo spot-check | Yes | Yes |  |
| Selection Interactions | **Sort selection** | ✅ closed | `aep_sort_selection_tracking` | FAIL→PASS in selection batch, control-name attribution | Yes | Yes |  |
| Selection Interactions | **Category selection** | ✅ closed | — | auto-collected anchor, attributed | n/a (already tracked) | n/a |  |
| Selection Interactions | **Location selection** | ✅ closed | — | auto-collected branch-finder button (bench card added 07-12) | n/a (already tracked) | n/a | New ground truth: auto-collection covers more than anchors/submits. |
| Popup & Overlay Interactions | **Pop up interaction** | 📝 marked | `aep_button_click_tracking` | INFO on the scoped-CTA path in every run — the pop-up elements exist on the bench but the discovery classifier never maps them to this key (placement mapping covers 3/8 slots) | No | n/a | Blocked on the colleague-owned discovery placement-mapping decision (existing item). |
| Popup & Overlay Interactions | **Modal interaction** | ✅ closed | `aep_modal_tracking` | FAIL→PASS (batch, control-name) + re-flips in 2 solos | Yes | Yes |  |
| Popup & Overlay Interactions | **Alert popup** | ✅ closed | `aep_alert_popup_tracking` | FAIL→PASS PROVEN (control-name, batch `overlay_auth_tail`) — linkClicks on the alert's own button | Yes | Yes | Backlog-13 campaign. |
| Popup & Overlay Interactions | **Tooltip** | ✅ closed | `aep_tooltip_tracking` | FAIL→PASS PROVEN (control-name) on "Rates info ⓘ" | Yes | Yes | Probe aligned hover-then-CLICK (tooltip contracts are click-shaped on every platform; hover-shown stays on the Hover tooltip key). |
| Popup & Overlay Interactions | **Side drawer** | ✅ closed | `aep_side_drawer_tracking` | FAIL→PASS in overlay_nav batch, control-name attribution | Yes | Yes |  |
| Popup & Overlay Interactions | **Full-screen overlay** | ✅ closed | `aep_overlay_impression_tracking` | FAIL→PASS; web.overlay.impression beacon captured when the overlay opened inside the probe window | Yes | Yes | Three stacked defects fixed: engine dismissal deleted the scoped sample; the probe only dismissed an already-consumed impression; the rule selector had no fullscreen rung. |
| Navigation Interactions | **Menu navigation** | ✅ closed | — | Luma's own instrumentation, attributed | n/a (already tracked) | n/a |  |
| Navigation Interactions | **Hamburger menu** | ✅ closed | `aep_hamburger_menu_tracking` | FAIL→PASS solo; beacon '☰' = the button's own glyph | Yes | Yes |  |
| Navigation Interactions | **Breadcrumb navigation** | ✅ closed | — | auto-collected anchor, attributed | n/a (already tracked) | n/a |  |
| Navigation Interactions | **Pagination** | ✅ closed | — | auto-collected .page-link anchors, attributed | n/a (already tracked) | n/a |  |
| Navigation Interactions | **Sidebar navigation** | ✅ closed | — | auto-collected anchor, attributed | n/a (already tracked) | n/a |  |
| Navigation Interactions | **Anchor link navigation** | ✅ closed | — | auto-collected anchor, attributed | n/a (already tracked) | n/a |  |
| Gesture Interactions | **Swipe** | 📝 marked | — | Not live-tested — bench/desktop lacks real touch; Core extension has NO touch-gesture delegates (verified live: 33 delegates) | No | n/a | Recipe needs a custom-code listener design — decision item. |
| Gesture Interactions | **Drag and drop** | 📝 marked | — | Same as Swipe (no touch delegates; drag needs real gesture) | No | n/a |  |
| Gesture Interactions | **Pinch zoom** | 📝 marked | — | Same as Swipe (needs a real pinch on touch hardware) | No | n/a |  |
| Gesture Interactions | **Pull to refresh** | 📝 marked | — | Same as Swipe (needs a real pull gesture) | No | n/a |  |
| Gesture Interactions | **Long press** | 📝 marked | — | Same as Swipe (needs a real press-and-hold) | No | n/a |  |
| Media Interactions | **Hero banner interaction** | 📝 marked | `aep_button_click_tracking` | INFO on the scoped-CTA path in every run — same discovery placement-mapping gap as Pop up interaction | No | n/a | Blocked on the colleague-owned discovery placement-mapping decision (existing item). |
| Media Interactions | **Carousel/slider** | ✅ closed | `aep_carousel_tracking` | FAIL→PASS solo; beacons named by the arrows' own glyphs | Yes | Yes | Probe selector widened (container-scoped arrow rungs). |
| Media Interactions | **Video play/pause** | ✅ closed | `aep_video_play_tracking` | FAIL→PASS solo; media-play delegate fires only on real playback | Yes | Yes | core::events::media-play validated live. |
| Media Interactions | **Image zoom** | ✅ closed | `aep_image_zoom_tracking` | FAIL→PASS PROVEN (control-name, batch `media_tail` #2) — beacon "Zoomable promo image" via the resolver's NEW own-alt branch | Yes | Yes | Backlog-13 campaign. |
| Media Interactions | **Lightbox interaction** | ✅ closed | `aep_lightbox_tracking` | FAIL→PASS PROVEN (control-name) — beacon "Open image in lightbox" (own-alt) | Yes | Yes | Backlog-13 campaign. |
| Media Interactions | **Gallery interaction** | ✅ closed | `aep_gallery_tracking` | FAIL→PASS PROVEN (control-name) — beacons "Show image N" (ancestor-climb) + clean-sweep solo spot-check FLIPPED | Yes | Yes | Backlog-13 campaign. |
| Feedback Interactions | **Loading indicators** | ✅ closed | `aep_loading_indicator_tracking` | Solo #4: FAIL→PASS FLIPPED — web.statusMessage.loading impression on the below-fold primer "Loading your offers…" (4 calls in-window) | Yes | Yes | Needed reseed re-deletes ×2 + the below-fold primer (at-load impressions queue behind the identity handshake). |
| Feedback Interactions | **Progress bars** | ✅ closed | `aep_progress_bar_tracking` | Solo: FAIL→PASS FLIPPED — web.statusMessage.progress impression on `progress#ixProgress` (2 calls in-window, clean registry window) | Yes | Yes | Backlog-13 campaign. |
| Feedback Interactions | **Success messages** | ✅ closed | `aep_success_message_tracking` | FAIL→PASS solo (impression rule, banner enters view) | Yes | Yes | Needed the feedback-row re-delete (colleague reseed ×2). |
| Feedback Interactions | **Error messages** | ✅ closed | `aep_error_message_tracking` | FAIL→PASS; statusMessage.error beacons named 'Error message' on the row's own banner | Yes | Yes | Needed the feedback-row re-delete (colleague reseed ×2). |
| Feedback Interactions | **Toast notifications** | ✅ closed | `aep_toast_tracking` | FAIL→PASS PROVEN (control-name, batch `feedback_tail`) — linkClicks named by the toast's own copy | Yes | Yes | Backlog-13 campaign. |
| Feedback Interactions | **Confirmation dialogs** | ✅ closed | `aep_modal_tracking` | FAIL→PASS; beacon linkClicks named 'Dismiss' = its own dialog button | Yes | Yes | Two live-found defects fixed: alertdialog selector + probe any-button rung. |
| Authentication Interactions | **Login** | ✅ closed | `aep_login_tracking` | live PASS Luma + bench; auth batch verdicts proven | Yes | Yes |  |
| Authentication Interactions | **Signup** | ✅ closed | `aep_signup_tracking` | live PASS Luma + bench ('Create account') | Yes | Yes |  |
| Authentication Interactions | **Password toggle** | ✅ closed | `aep_password_toggle_tracking` | FAIL→PASS PROVEN (control-name, batch `overlay_auth_tail`) — beacon = the eye button's own UI copy, never the field | Yes | Yes | Hard PII guard unit-asserted (no value token). |
| Authentication Interactions | **OTP verification** | ✅ closed | `aep_otp_verification_tracking` | Batch-ambiguous → solo: FAIL→PASS FLIPPED — linkClicks named "Verify OTP" (the verify button); digits never sent | Yes | Yes | Probe aligned: fill digit + CLICK the verify control (focus phase preserved for Launch/GTM). |
| Authentication Interactions | **Forgot password** | ✅ closed | — | auto-collected, attributed | n/a (already tracked) | n/a |  |
| Authentication Interactions | **Social login** | ✅ closed | `aep_social_login_tracking` | FAIL→PASS ×2 ('Continue with Google/Facebook') | Yes | Yes |  |

**Tally:** {'closed': 61, 'marked': 9} — backlog-13 campaign (2026-07-13 day) closed all 13
no-recipe keys; the 9 remaining marked rows are: Form (form_engine trusted-clicks decision),
Pop up + Hero banner (discovery placement-mapping decision), Horizontal scroll (needs its own
signal), and the 5 gestures (out of scope — no Core touch delegates).

> The per-category tables further down are the 2026-07-12 working ledgers; where they disagree with this table, THIS table is the end state.

## CLOSURE BATCH RESUMED 2026-07-12 evening (MySQL recovered) — live results so far

MySQL healthy again (no 2013s all evening; deploys complete 9/9 in ~3 min). The rollback+silence
gate held after every run: property verified back to 0 active rules, CDN clean, bench silent.

**Two script defects found and fixed in `scripts/close_recipe_group.py` (both bit the first run):**
1. *Stale-status poll race* — `implementation_results` keeps the PREVIOUS deploy's payload until
   the backend task writes its first update, so the poll read the 19:22 UI heal's "completed" and
   raced ahead in 5s. Fixed: results are ignored until `implementation_id` matches.
2. *No CDN gate before the POST audit* — the library build succeeding ≠ the CDN edge serving it;
   the POST audit ran against the cached empty library (4 false FAILs). Fixed: `_wait_cdn_has_rules`
   blocks until the library text contains the new rule id/name.

**Per-group state:**

| Group | Live result | Why | Unblock |
|---|---|---|---|
| `aep_dropdown_tracking` | **FLIPPED after the name fix + restart (3rd cycle): 3 of 4 rows FAIL→PASS live**, rollback clean, CDN clean, bench silent. Earlier cycles found the defect: rule firing but `missing_field` — every click-family AEP contract requires `web.webInteraction.name` and manual sendEvent rules set none; fixed with the `%this.@cleanText%` dynamic-name token | 4th row = the native `<select>` (a `change` interaction, click rule can't fire — known recipe caveat, documented in plan.py) | — closed |
| `aep_hover_tracking` | deploy clean, POST = FAIL ×11, `missing_tracking` (0 calls) | (a) hover trigger selector (`a, button, [role=button]`) misses the probed divs/images; (b) **contract conflict**: hover contracts expect eventType `linkClicks`, recipe deliberately emits `web.webinteraction.hover` to keep hovers out of click reporting | Product decision: re-shape hover contracts to `web.webinteraction.hover` (recommended) or accept hover-as-linkClicks (pollutes click detection — not recommended) |
| `aep_scroll_depth` | **Infinite scroll CLOSED** (WARN→PASS, full cycle, rollback+silence clean). Horizontal/Sticky FAIL, Parallax/Reveal WARN — no flip | The rule is a `firstEntry` (once-per-pageview) footer sentinel while all 5 subtype probes share ONE page load, so only one probe window can capture the beacon; horizontal scroll is genuinely outside a vertical-depth rule's reach | Audit-granularity decision: per-subtype page reloads in the scroll probe loop (recommended) or `everyEntry` frequency (production flood risk) |
| `aep_button_click_tracking` | ran post-restart: deploy+rollback clean, no flips — **THIRD live-found recipe defect**: the rule's `linkClicks` slot carried the serialized `%event%` object, and the CTA-strict verdict requires `linkClicks.value == 1` ("linkClicks.value is missing or not 1"; Logo/Home even regressed PASS→FAIL because the rule beacon displaced the auto-collection one in the window). The `%this.@cleanText%` name token itself PROVED resolving (dropdown beacon name = "☰") | Fixed in code: recipes now send a literal `{"value": 1}` via the new `xdm_value` mechanism (rules.py → orchestrator → tags_client → setup.py). Threading + payload unit-tested (185 green) | **Needs backend restart #2**, then re-run. Also: Pop up/Hero banner rows came back INFO not-found on the scoped-audit path (bench classification gap — separate item) |
| `aep_location_tracking` | **Location selection CLOSED.** Cycle 1: correctly INFO — the bench had no location element at all; added a branch-finder button card. Cycle 2: PASS via alloy auto-collection (beacon name "Find a branch", no $rule) with clean deploy/rollback/silence around it | New ground truth logged: alloy auto click collection captured a plain `type=button` (the anchors/submit-buttons assumption is too narrow — coverage varies by element) | — closed |
| `aep_form_submit_classified` | not run | **contract conflict**: form contract expects `web.webinteraction.formStart` (the eventType ground truth says never fires anywhere), recipe emits `formSubmit` | contract decision |
| `aep_internal_search_classified` | not run | **double contract conflict**: contract expects literal eventType `search` + required `siteSearch.term`; recipe emits `web.webinteraction.internalSearch`, no term | contract decision |

**Shared-DB drift found:** the F2 migration's deletion of the 4 observe-only feedback AEP rows has
been undone — `error_messages`/`success_messages` rows are back in `tracking_blueprint_registry`
(auth rows still F2-shaped, so this was insert-if-missing re-seeding by another backend on the
shared team DB, not a restore). Until re-deleted, the feedback keys run prescriptive click-shaped
contracts again and the new statusMessage recipes cannot flip them.

## CONTRACT RE-SHAPE MIGRATION — APPLIED 2026-07-12 (Roger-approved, backed up)

`db/migration/reshape_aep_blueprint_contracts.py --yes` ran clean: 18 aep_websdk rows converged
on the re-shaped catalog (hover×5→hover event, form→formSubmit, search→internalSearch+name,
5 input keys→fieldChange, file_upload→fileUpload, fullscreen_overlay→overlay.impression
[recipe-verified], 4 feedback rows deleted = F2 re-applied). Launch/GTM rows untouched (36
before/after). Pre-change backup (all columns): `backend/db/migration/backups/
reshape_aep_blueprint_contracts_pre_20260712-212142.json` (18 rows; restore = re-insert by key).
⚠ Suhail flag (Monday): any backend on the old catalog re-inserts these via insert-if-missing
startup seeding — that's what undid F2's feedback deletions; permanent only once his branch
carries the new catalog.

## RESTART-WINDOW INCIDENT 2026-07-12 (closed) — deploy killed mid-flight leaves unmanifested orphans

The approved backend restart landed while the login proof's deploy was in flight: the trigger was
accepted, the deploy task created its rule + DE and attached them to the dev library, then died
BEFORE writing implementation_results or any manifest → the product rollback had nothing to act
on, and direct DELETEs 409 (revisions attached to the library). NOTHING was published (CDN
verified clean throughout). Cleanup mirrored the product's partial-deploy rollback via
RealTagsClient: disable → build_and_publish(remove_rows_by_origin, build BL2d18164b succeeded) →
delete_resources; both orphans deleted_at-stamped, CDN clean, only those two ids touched.
Lesson for the runbook: restart the backend only BETWEEN closure cycles. Login cycle then re-ran
clean end-to-end (PASS→PASS, auto-collected submit button; recipe deploy/rollback mechanics
validated on the new backend).

## TWO MORE LIVE-FOUND PRODUCT FINDINGS (2026-07-12 late, button_click closure loop)

1. **Adopt-by-name serves stale payloads.** The deploy's name-taken path adopts a pre-existing
   data element as-is ("own nothing"), so a rule created today fired with a YEARS-OLD payload
   (`linkClicks: "%event%"`, no name) from the baseline `AEP Heal - Link Clicks XDM` DE — the
   recipe's fixed payload never reached Adobe. Property state was corrected by PATCHing that DE
   in place (name unchanged; referencing rules unaffected). Product decision needed:
   patch-on-adopt vs versioned DE names.
2. **A zero-fix deploy reports success.** A trigger whose scenario ids resolve to no recipe
   (observed via a tooling bug that sent the id as characters) still runs all 9 steps to
   "completed" — nothing deploys, nothing fails. The deploy should fail loudly when
   `fixes == []` (`applied=[]`/`skipped=all`). Tooling now guards its inputs; the product-side
   loud-failure belongs to the backlog.

## BATCHED PROOF RUNS (Roger-approved protocol) — results so far, 2026-07-12 very late

Batch mode: `close_recipe_group.py --batch <family>` deploys a whole family as ONE
implementation (one build, one manifest, one rollback), then applies the strict per-key
attribution verdict (guard 1: exact contract eventType + beacon attributed to the row's own
control; guard 2: failed/ambiguous keys get automatic solo re-runs; clean sweeps get a solo
spot-check). Rollback+silence gate per batch; MySQL-2013 halts everything.

| Batch / solo | Result |
|---|---|
| `--batch input` (checkbox, radio, file_upload) | **Checkbox + File upload CLOSED** (FLIPPED, attribution basis control-name). Radio flipped but value-token name was ambiguous → guard-2 solo |
| solo `aep_radio_tracking` | **Radio CLOSED** — FAIL→PASS ×2, fieldChange beacons named by the clicked values ("monthly"/"quarterly"), unambiguous by construction |
| `--batch impressions` (overlay, error/success messages) | 0 flips, all → solo queue. TWO root causes found: (1) **F7-vs-impressions conflict** — the pre-window scroll fires-and-consumes the `firstEntry` enters-viewport rule before the capture window opens; FIXED probe-side (feedback_probe impression mode: fresh navigation + scroll INSIDE the window, aep-only, observe keys only; 47/47 tests). (2) **fullscreen_overlay probe matched 0 elements** — the audit engine's overlay-dismissal (engines/aep.py:1615) REMOVES the bench's top-of-DOM `.overlay.fullscreen-overlay` sample before probes run (bare Playwright counts 1 for the same selector). OPEN: dismissal needs to exempt scoped-target overlay subtypes, or the bench sample needs a dismissal-proof shape |
| `--batch auth` (login, signup, forgot_password, social_login) | **Social login CLOSED** (FAIL→PASS FLIPPED, proven control-name). Login/Signup/Forgot stayed PASS with all four verdicts proven — recipes and auto-collection co-exist with clean attribution. Rollback: 4 rules deleted, 0 remaining, CDN clean, bench silent |

**Tally: 23/70 closed** (baseline 17 + infinite_scroll, location, checkbox_selection, file_upload,
radio_button_selection, social_login; dropdown re-proven with a full deploy cycle). Post-batch
property verification: 0 enabled rules (33 disabled pre-existing baseline), 15 baseline data
elements, CDN serving the clean library.

## RECIPE WORKSTREAM (WBS 9.1–9.5) — all 21 recipes BUILT + unit-tested 2026-07-12 evening

All five families are coded in `core/heal/aep/plan.py` + `core/platform/aep_websdk/rules.py`,
routed by filter key and keyword, and covered by 3 new test files
(`test_aep_statusmessage_recipes.py`, `test_aep_auth_recipes.py`,
`test_aep_recipe_families_93_95.py`); recipe/plan suites 155 passed / 0 failed.

| WBS | Family | Recipes | Contract fit |
|---|---|---|---|
| 9.1 | statusMessage | error / success message impressions (enters-viewport; spinner doorman on success; deploy-time-constant payload = PII-safe) | blocked by the resurrected feedback blueprint rows (above) |
| 9.2 | auth | login / signup / forgot password / social login (dedicated click triggers, linkClicks + `%this.@cleanText%` dynamic name) | **matches shipped contracts** — provable after backend restart. `userAccount.*` eventTypes from the spec deliberately NOT used (strict comparator would fail them; see plan.py comment) |
| 9.3 | fieldChange + siteSearch | filters / sort (linkClicks, contract-fit) + checkbox / radio (honest `fieldChange`) | filters+sort provable after restart; checkbox/radio need the contract re-shape (their contracts still assert formStart) |
| 9.4 | linkClicks core | modal (+confirmation-dialog extension) / carousel / video (native media-play delegate) | contract-fit — provable after restart (media delegate id needs live validation) |
| 9.5 | templated tail | tabs / multi-select / side drawer / hamburger / file upload / popup impression / overlay impression | tabs, multi-select, drawer, hamburger contract-fit; file_upload + overlay need the contract re-shape |

Every recipe body is built from deploy-time constants + Launch runtime tokens
(`%this.@cleanText%` / `%this.name%` / `%this.value%` / `%this.id%`) — no element text or field
values are ever captured; file upload deliberately uses the FIELD name (`%this.value%` would leak
`C:\fakepath\<filename>`).

## SESSION CLOSE 2026-07-12 — EXACT STATE + RESUME (read this section first)

**Score: 17/70 interactions completed-and-tested; 53 fixed-awaiting-test** (each row's "What closes it"
column in the progress doc says exactly what it needs). Fixes F1-F8 all landed (F9 gestures deferred, D3).
Suite: green except 2 known-drift tests (test_prescriptive_phone_probe_e2e, Launch-only DB drift — NOT a
code bug) and tests/test_database.py (environmental: wants a throwaway root:testpass DB; exclude when gating).

**BLOCKED: recipe-group closure deploys — team MySQL degraded.** Backend's pooled config-61 read dies
~19-21s with (2013 Lost connection) on EVERY deploy trigger; fresh short-lived connections read the same
row in <1s. wait_timeout=60 (code assumes ~610s), Aborted_connects 5645+, intermittent 'Out of sort
memory'. D2 worked earlier the same day -> server degraded mid-day. Roger's calm-window retry also 500'd
-> batch stopped per his rule. Server fix expected 2026-07-13. NOTHING reached Adobe (500 fires before any
Reactor call; live library verified 0 rules after every failed attempt).

**RESUME (once MySQL is fixed), one group at a time, rollback+silence gate between groups:**
    cd backend
    venv/Scripts/python.exe scripts/close_recipe_group.py --group aep_dropdown_tracking   # 1st (probe)
    # then: aep_hover_tracking, aep_scroll_depth, aep_button_click_tracking,
    #       aep_location_tracking, aep_internal_search_classified, aep_form_submit_classified
Each run does: PRE scoped audit (in-process engine, UI-identical rows) -> deploy via backend API ->
POST audit (expect flips to PASS) -> rollback (assert 0 active rules) -> CDN-clean + bench-silence proof.
Needs backend :8000 + bench :8443 up (both were left RUNNING at close; bench = serve-https.py from
C:\Users\roger.a\Desktop\aep-live-test\ serving xerabank-Web-App/html). Absence-side proofs already
captured: logs/aep-interaction-tests/2026-07-12/recipe-closure/*/ (dropdown, hover, scroll saved; the
remaining audit-only runs were killed mid-flight — the full cycles re-capture PRE anyway).

**UNAPPLIED migration (needs Roger + team OK):** db/migration/resync_stale_tracking_blueprint_rows.py
(--dry-run / --yes) — 46 drifted adobe_launch blueprint rows in the dev DB (internalCampaign schema change
never reached existing DBs; seeding is insert-only). Applying it turns the 2 known-drift tests green.
DO NOT run without explicit instruction. The OTHER migration (sync_aep_auth_feedback_blueprint_contracts.py)
IS already applied to the dev DB — re-run it only after a DB reset.

**UNCOMMITTED files by concern (nothing committed/pushed; push only after explicit YES):**
1. Detection product code: backend/util/aep_xdm_utils.py; backend/core/contract/{comparator.py,
   blueprint/catalog.py}; backend/core/interaction/cta_engine.py; backend/core/interaction/probes/
   {prescriptive_probe, beacon_capture, probe_common, expected_signals(NEW), auth_probe, dropdown_probe,
   feedback_probe, gesture_probe, hero_media_probe, image_click_probe, navigation_probe,
   phone_whatsapp_probe, popup_overlay_probe, selection_probe}.py; backend/core/interaction/scroll_probes/
   scroll_subtype_probes.py; backend/core/audit/{sendbeacon_hook.py, engines/aep.py};
   backend/core/browser/audit_browser.py
2. Tests: 7 new test_aep_*.py + 16 refreshed stale files + pytest.ini (live markers)
3. Migrations: the two above (one applied, one NOT)
4. Campaign tooling: backend/scripts/{capture_aep_ground_truth, live_check_aep_detection,
   close_recipe_group}.py
5. Docs: docs/AEP-Interaction-Detection-{Inventory,Progress,Fix-Plan}.md + docs/aep-interaction-call-log/
6. User's own fixes (do not revert): .gitignore exceptions + backend/core/heal/launch/config/
   interaction_profiles.json

**TONIGHT'S PARALLEL WORKSTREAM (separate session):** WBS 7.x recipe builds (21 recipes, deadline Tue
14 Jul) — code + unit tests only tonight; live proving tomorrow post-DB-fix. Demand list = progress-doc
rows marked "needs an AEP heal recipe".

## How to read the tables

- **AEP detection (Phase 1)** — what the code audit found: WORKING / PARTIAL / BROKEN / NOT IMPLEMENTED (see inventory doc for evidence).
- **Verification** — CONFIRMED / CORRECTED / UNCERTAIN by an adversarial verifier; SPOT-VERIFIED = decisive citations re-checked manually in the main session.
- **Work status** — pending → in progress → fixed-awaiting-test → completed-and-tested (or blocked after ~3 failed fix loops).
- **Test results** — path under `logs/aep-interaction-tests/<date>/<category>/<sub-interaction>/` once Phase 4 runs.



## Open item for you: stale Launch blueprint rows in the dev DB (NOT applied)

The backend suite is green except **2 tests** (`test_prescriptive_phone_probe_e2e`), and they are
failing on a **data** problem, not code:

- `seed_default_tracking_blueprints` is **insert-if-missing**, so when a blueprint's *content*
  changes in the code seed, existing databases keep the old row forever — and `generate_contract`
  reads the **DB**, not the seed.
- The dev DB holds `click_phone / adobe_launch` with `datalayer_event_name = "clickInteraction"`,
  while the code seed says `internalcampaignClick`. A dry run found **46 drifted rows, every one of
  them `adobe_launch`** (the whole `internalCampaign` schema change never reached existing DBs).
- Practical effect: on this database, **prescriptive Launch audits validate against contracts the
  codebase already replaced.** A fresh install would not have this problem.

A ready, idempotent, dry-runnable migration is committed with this work but **deliberately not
applied** — it rewrites 46 Adobe Launch contract rows, which is your colleague's platform:

```
python db/migration/resync_stale_tracking_blueprint_rows.py --dry-run   # report (safe)
python db/migration/resync_stale_tracking_blueprint_rows.py --yes       # apply
```

**DECISION 2026-07-12: migration NOT applied — the database stays untouched.** The 2 red tests
(`test_prescriptive_phone_probe_e2e`, both cases) are recorded as a **known data-drift issue**:
Launch-only (all 46 drifted rows are `adobe_launch`; the AEP platform rows are unaffected),
pending team confirmation before any re-sync. Until then the gate is: full suite green except
these 2 known-drift tests and the environmental `tests/test_database.py`.

*(Separately: `tests/test_database.py` fails 15 tests on a clean tree too — it expects a throwaway
`root:testpass` database while `.env` points at the team MySQL. Environmental; exclude it when gating.)*


## 🚧 BLOCKED: recipe-group closure deploys — team MySQL is degraded (2026-07-12)

The approved deploy → prove → rollback batch for the 7 recipe groups **cannot run right now**, and
the blocker is infrastructure, not our code.

**Symptom.** `POST /api/autotag/aep/trigger-implementation` returns 500 every time, after ~20s:
`(2013, 'Lost connection to MySQL server during query')`, on the backend's full-row read of
`autotag_configure` (config 61). The identical query from a short-lived process succeeds in 0.7s.

**Diagnosis (what was ruled out).**

| Checked | Result |
|---|---|
| Row size | 36 KB — small; not a packet-size problem (`max_allowed_packet` = 64 MB) |
| Connection limit | 18 of 500 used — not exhausted |
| Pool settings | `pool_pre_ping=True`, recycle configurable; no fallback engine (it raises, not degrades) |
| Backend restart | Failed identically with default settings AND with `DB_POOL_RECYCLE=30` / `DB_POOL_SIZE=10` |
| Retries | 5 consecutive deploy attempts, all 500 at ~21s |

**What the server itself reports:** `wait_timeout = 60` (the code comments assume ~610s),
`Aborted_connects = 5645`, and `SHOW STATUS` queries intermittently fail with
*"Out of sort memory, consider increasing server sort buffer size"*. The same endpoint **worked
earlier today** (the D2 cycle deployed and rolled back cleanly), so the server has degraded since.

**Why I did not engineer around it.** A bespoke in-process deploy path would bypass the DB, but it
would also bypass the product's own manifest persistence — and if it failed mid-cycle it would
leave live rules on the Adobe property with no manifest to roll back from. That is precisely the
outcome the "roll back and prove silent before the next deploy" condition exists to prevent, so the
batch is **stopped** rather than forced.

**What was still proven (no DB needed).** Each group's **absence-side** proof was captured by
running the REAL audit engine in-process (same engine, scope runner and discovery mode the endpoint
uses; nothing persisted). See `logs/aep-interaction-tests/2026-07-12/recipe-closure/<recipe>/absence-proof.json`
— these show the audit-results rows exactly as the UI renders them, e.g. **Dropdown menus → FAIL ×4**
on the bench with the rule absent.

**Retried on Roger's instruction (2026-07-12 ~18:00, calm-window probe):** read-only probes were
clean (config 61 in 0.09s, 5/5), the PRE scoped audit ran fine, but the deploy trigger 500'd again
with the identical `2013` on the backend's config read (~19s). Batch STOPPED per the agreed rule —
no workarounds; waiting for the server fix. The live library was verified still rule-free after the
failed attempt (nothing reached Adobe; the 500 happens before any Reactor call).

**To unblock:** the team MySQL needs attention (a 60s `wait_timeout` plus sort-buffer starvation).
Once it is healthy, each group needs only: deploy → post-audit → rollback → silence, via
`python scripts/close_recipe_group.py --group <recipe>` (the full cycle is already implemented).

## What "closes" a row

A detection key is only `completed-and-tested` when BOTH sides are proven live:

- **Absence side** — the element exists but has no tracking → the audit must report FAIL. Proven for
  every probe-driven key by the bench sweep (36 keys correctly FAIL on the zero-rule bench).
- **Presence side** — tracking fires → the audit must report PASS, with the beacon attributed to the
  control that was clicked. This needs a rule that actually makes the interaction fire.

That gives exactly three closure paths, and the **What closes it** column tells you which one applies:

1. **Already closed** — alloy's automatic click collection tracks the element (anchors / submit
   buttons), or Luma's own instrumentation covers it, or the D2 deploy cycle proved it.
2. **Deploy an existing recipe** — the key has an AEP heal recipe today. Deploy it, re-run the live
   check, expect PASS, roll back. Actionable immediately.
3. **Needs a recipe built first** — no AEP heal recipe exists for the key (recipe workstream, WBS 7.x).
   The detection code is ready and its absence side is proven; the presence side is simply unprovable
   until a rule can fire. **These rows are blocked on the recipe workstream, not on detection work.**

### Closing the remaining 53 efficiently

Recipes are shared, so a handful of deploys closes most of the backlog. Deploy once, prove the whole group:

| Deploy this recipe | Closes these interactions |
|---|---|
| `aep_hover_tracking` | Hover highlight, Hover animation, Hover tooltip, Hover dropdown, Hover zoom |
| `aep_scroll_depth` | Horizontal scroll, Infinite scroll, Sticky scroll, Scroll reveal animation, Parallax scroll |
| `aep_button_click_tracking` | Click to top, Card click, Text link click, Logo/Home click, Pop up interaction, Hero banner interaction |
| `aep_dropdown_tracking` | Dropdown menus |
| `aep_location_tracking` | Location selection |
| `aep_internal_search_classified` | Search input |
| `aep_form_submit_classified` | Form |

Everything else (Input family, Selection subtypes, Popup/Overlay, Gesture, Media, Feedback, and the
remaining Authentication keys) has **no AEP recipe at all** — those rows carry the explicit
"needs an AEP heal recipe" note and belong to the recipe workstream.

## Page Lifecycle Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Page Load | ✅ WORKING | CONFIRMED | completed-and-tested | D2 live cycle: deployed page-view rule fired web.webpagedetails.pageViews on load (2 calls captured); silence re-confirmed after rollback. Both tracking states now in the call log | — closed | logs/aep-interaction-tests/2026-07-12/fixes/d2-rollback-proof.json | 2026-07-12 |

## Click Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Button click | ✅ WORKING | SPOT-VERIFIED | completed-and-tested | Live-proven in both states: automatic linkClicks with 0 rules AND rule-driven traffic during the D2 deploy (5 calls incl. linkClicks); strict CTA verdict unit-verified | — closed | logs/aep-interaction-tests/2026-07-12/fixes/d2-rollback-proof.json | 2026-07-12 |
| Text link click | ✅ WORKING | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_button_click_tracking` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Logo/Home click | ✅ WORKING | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_button_click_tracking` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Click to phone | ✅ WORKING | SPOT-VERIFIED | completed-and-tested | live PASS on the bench — alloy's automatic click collection tracks this element (anchor/submit) and the beacon is attributed to the clicked control | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Click to WhatsApp | ✅ WORKING | SPOT-VERIFIED | completed-and-tested | live PASS on the bench — alloy's automatic click collection tracks this element (anchor/submit) and the beacon is attributed to the clicked control | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Click to top | ✅ WORKING | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_button_click_tracking` and re-prove.** Absence side already proven live (element present on the bench, correctly reports FAIL with no tracking). To close: deploy the recipe on the xerabank property, re-run `scripts/live_check_aep_detection.py --family bench`, expect PASS for this key, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Card click | 🟡 PARTIAL | SPOT-VERIFIED | completed-and-tested | F6: DOM card rung added to the subtype ladder (card/tile class or <article> ancestor) so card_click no longer depends solely on discovery classification; unit green; bench: card anchor tracked + correctly attributed | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Image click | 🟡 PARTIAL | SPOT-VERIFIED | completed-and-tested | F5: page-restore between candidates + fetch-keepalive body recovery (product hooks); affected suites 20/20; LIVE PASS on xerabank via real run_image_click_probe, page restored to start URL | — closed | logs/aep-interaction-tests/2026-07-12/click-interactions/image_click/live-check.json | 2026-07-12 |

## Hover Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Hover highlight | ✅ WORKING | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_hover_tracking` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Hover animation | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_hover_tracking` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Hover tooltip | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_hover_tracking` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Hover dropdown | 🟡 PARTIAL | CORRECTED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_hover_tracking` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Hover zoom | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_hover_tracking` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |

## Scroll Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Vertical scroll | ❌ BROKEN | CORRECTED | completed-and-tested | F1+F3 PROVEN LIVE: deployed scroll rule fired web.webinteraction.scroll (rule RLdd286ce6…); the real captured payload PASSes the real DB scroll contract through the fixed comparator (was GAP_MISSING_TRACKING pre-F1); silence confirmed after rollback | — closed | logs/aep-interaction-tests/2026-07-12/scroll-interactions/scroll/live-check.json | 2026-07-12 |
| Horizontal scroll | ⬜ NOT IMPLEMENTED | CONFIRMED | fixed-awaiting-test | F4: verdict now from captured AEP tracking (DOM behavior is only the trigger); unit green; bench shows correct FAIL when untracked; PASS proof needs D2 rule deploy | **Deploy `aep_scroll_depth` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/fixes/unit-suite-final.txt | 2026-07-12 |
| Infinite scroll | ⬜ NOT IMPLEMENTED | CONFIRMED | completed-and-tested | Full closure cycle live: `aep_scroll_depth` deployed (9/9), scoped audit flipped WARN→PASS on the bench, rollback clean (0 active rules), CDN clean, bench silent | — closed | logs/aep-interaction-tests/2026-07-12/recipe-closure/aep_scroll_depth/summary.json | 2026-07-12 |
| Sticky scroll | ⬜ NOT IMPLEMENTED | CONFIRMED | fixed-awaiting-test | F4 (same as Horizontal scroll); unit green; bench correct-FAIL | **Deploy `aep_scroll_depth` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/fixes/unit-suite-final.txt | 2026-07-12 |
| Scroll reveal animation | ⬜ NOT IMPLEMENTED | CONFIRMED | fixed-awaiting-test | F4 (same as Horizontal scroll); unit green; bench correct-FAIL | **Deploy `aep_scroll_depth` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/fixes/unit-suite-final.txt | 2026-07-12 |
| Parallax scroll | ⬜ NOT IMPLEMENTED | CONFIRMED | fixed-awaiting-test | F4 (same as Horizontal scroll); unit green; bench correct-FAIL | **Deploy `aep_scroll_depth` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/fixes/unit-suite-final.txt | 2026-07-12 |

## Input Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Text input | ❌ BROKEN | CONFIRMED | fixed-awaiting-test | F1 comparator activity gate fixed (unit 12/12 green, prescriptive regression clean — 7 failures pre-existing from cta retirement); live proof pending family loop | **Needs an AEP heal recipe for `text_input` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/fixes/F1-comparator-activity-gate/pytest.txt | 2026-07-12 |
| Search input | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_internal_search_classified` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Form | ✅ WORKING | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_form_submit_classified` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Checkbox selection | ❌ BROKEN | CONFIRMED | completed-and-tested | WBS 9.3 recipe (`aep_checkbox_tracking`, fieldChange + consent exclusion) deployed in the input-family batch: FAIL→PASS ×2 live, attribution basis control-name, rollback clean, bench silent | — closed | logs/aep-interaction-tests/2026-07-12/recipe-closure/batch-input/summary.json | 2026-07-12 |
| Radio button selection | ❌ BROKEN | CORRECTED | completed-and-tested | WBS 9.3 recipe (`aep_radio_tracking`) — batch run flipped it but attribution was ambiguous (value-token name), so guard 2 forced a SOLO re-run: FAIL→PASS ×2 with fieldChange beacons named by the clicked values ("monthly"/"quarterly"), unambiguous by construction; rollback clean, bench silent | — closed | logs/aep-interaction-tests/2026-07-12/recipe-closure/aep_radio_tracking/summary.json | 2026-07-12 |
| Date picker | ❌ BROKEN | CONFIRMED | fixed-awaiting-test | F1 comparator activity gate fixed (unit 12/12 green, prescriptive regression clean — 7 failures pre-existing from cta retirement); live proof pending family loop | **Needs an AEP heal recipe for `date_picker` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/fixes/F1-comparator-activity-gate/pytest.txt | 2026-07-12 |
| File upload | ❌ BROKEN | CORRECTED | completed-and-tested | WBS 9.5 recipe (`aep_file_upload_tracking`, fileUpload eventType; field NAME only — never the filename) deployed in the input-family batch: FAIL→PASS live, attribution basis control-name, rollback clean, bench silent | — closed | logs/aep-interaction-tests/2026-07-12/recipe-closure/batch-input/summary.json | 2026-07-12 |
| OTP input | ❌ BROKEN | CONFIRMED | fixed-awaiting-test | F1 comparator activity gate fixed (unit 12/12 green, prescriptive regression clean — 7 failures pre-existing from cta retirement); live proof pending family loop | **Needs an AEP heal recipe for `otp_input` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/fixes/F1-comparator-activity-gate/pytest.txt | 2026-07-12 |

## Selection Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Dropdown menus | ✅ WORKING | CORRECTED | completed-and-tested | Live-found FALSE PASS fixed (container-click skip) AND full deploy-cycle proof: `aep_dropdown_tracking` deployed → 3/4 rows FAIL→PASS (dynamic `%this.@cleanText%` name satisfies + attributes the contract) → rollback clean → bench silent. Native `<select>` row = known change-vs-click caveat | — closed | logs/aep-interaction-tests/2026-07-12/recipe-closure/aep_dropdown_tracking/summary.json | 2026-07-12 |
| Multi-select dropdown | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `multi_select_dropdown` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Tabs | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `tabs` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Filters | ✅ WORKING | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `filters` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Sort selection | 🟡 PARTIAL | CORRECTED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `sort_selection` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Category selection | 🟡 PARTIAL | CONFIRMED | completed-and-tested | live PASS on the bench — alloy's automatic click collection tracks this element (anchor/submit) and the beacon is attributed to the clicked control | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Location selection | 🟡 PARTIAL | CONFIRMED | completed-and-tested | Bench had NO location element (earlier sweeps never exercised this key) — added a branch-finder button card (`data-locator="branch-finder"`). Live PASS: alloy's automatic click collection tracks it (beacon name "Find a branch", no $rule — auto-collection covers more than anchors/submits) and the beacon is attributed to the control; two full deploy→rollback→silence cycles ran clean around it | — closed (auto-collected, same closure class as Click to phone / Forgot password) | logs/aep-interaction-tests/2026-07-12/recipe-closure/aep_location_tracking/summary.json | 2026-07-12 |

## Popup & Overlay Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Pop up interaction | 🟡 PARTIAL | CORRECTED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_button_click_tracking` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Modal interaction | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `modal_interaction` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Alert popup | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `alert_popup` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Tooltip | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `tooltip` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Side drawer | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `side_drawer` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Full-screen overlay | 🟡 PARTIAL | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `fullscreen_overlay` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |

## Navigation Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Menu navigation | 🟡 PARTIAL | CONFIRMED | completed-and-tested | live PASS on Luma's own instrumentation (`menu_navigation`), beacon attributed to the clicked control | — closed | logs/aep-interaction-tests/2026-07-12/all-luma-sweep/luma-sweep/live-check.json | 2026-07-12 |
| Hamburger menu | ✅ WORKING | CONFIRMED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `hamburger_menu` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Breadcrumb navigation | 🟡 PARTIAL | CONFIRMED | completed-and-tested | F5 restore + F8 attribution; live bench PASS on real breadcrumb anchor, beacon attributed | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Pagination | 🟡 PARTIAL | CONFIRMED | completed-and-tested | F5 restore + F8 attribution; live bench PASS on real .page-link anchors, beacon attributed to the clicked control | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Sidebar navigation | 🟡 PARTIAL | CONFIRMED | completed-and-tested | live PASS on the bench — alloy's automatic click collection tracks this element (anchor/submit) and the beacon is attributed to the clicked control | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Anchor link navigation | ✅ WORKING | CONFIRMED | completed-and-tested | live PASS on the bench — alloy's automatic click collection tracks this element (anchor/submit) and the beacon is attributed to the clicked control | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |

## Gesture Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Swipe | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `swipe` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Drag and drop | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1 comparator activity gate fixed (unit 12/12 green, prescriptive regression clean — 7 failures pre-existing from cta retirement); live proof pending family loop | **Needs an AEP heal recipe for `drag_and_drop` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/fixes/F1-comparator-activity-gate/pytest.txt | 2026-07-12 |
| Pinch zoom | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `pinch_zoom` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Pull to refresh | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `pull_to_refresh` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Long press | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `long_press` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |

## Media Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Hero banner interaction | ✅ WORKING | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Deploy `aep_button_click_tracking` and re-prove via a scoped audit.** Not probe-driven (handled by the CTA/engine path), so it needs a scoped audit run rather than the probe sweep: deploy the recipe, run an audit scoped to this key against the bench, expect PASS, then roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Carousel/slider | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `carousel_slider` — none exists (recipe workstream, WBS 7.x)**, and it is not probe-driven, so closure = recipe + scoped audit run + rollback. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Video play/pause | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `video_play_pause` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Image zoom | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `image_zoom` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Lightbox interaction | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F5 page-restore landed in the media probe loop; element-present live proof awaits D1 bench; F7/F8 remain | **Needs an AEP heal recipe for `lightbox_interaction` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Gallery interaction | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F5 page-restore landed in the media probe loop; element-present live proof awaits D1 bench; F7/F8 remain | **Needs an AEP heal recipe for `gallery_interaction` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |

## Feedback Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Loading indicators | ❌ BROKEN | SPOT-VERIFIED | fixed-awaiting-test | F2: AEP click-contract removed (observe-only probe) → legacy observed-tracking verdict; DB migrated; unit green; live proof awaits D1 bench | **Needs an AEP heal recipe for `loading_indicators` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/fixes/F1-comparator-activity-gate/pytest.txt | 2026-07-12 |
| Progress bars | ❌ BROKEN | SPOT-VERIFIED | fixed-awaiting-test | Same F2 no-contract fallback as Loading indicators; unit green; live proof awaits D1 bench | **Needs an AEP heal recipe for `progress_bars` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/fixes/F1-comparator-activity-gate/pytest.txt | 2026-07-12 |
| Success messages | ❌ BROKEN | SPOT-VERIFIED | fixed-awaiting-test | Same F2 no-contract fallback; unit green; live proof awaits D1 bench | **Needs an AEP heal recipe for `success_messages` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/fixes/F1-comparator-activity-gate/pytest.txt | 2026-07-12 |
| Error messages | ❌ BROKEN | SPOT-VERIFIED | fixed-awaiting-test | Same F2 no-contract fallback; unit green; live proof awaits D1 bench | **Needs an AEP heal recipe for `error_messages` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/fixes/F1-comparator-activity-gate/pytest.txt | 2026-07-12 |
| Toast notifications | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `toast_notifications` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Confirmation dialogs | 🟡 PARTIAL | SPOT-VERIFIED | fixed-awaiting-test | F1–F8 landed; live bench sweep proves correct no-tracking detection (no false PASS) for this interaction on the element-present bench; PASS proof needs D2 rule deploy | **Needs an AEP heal recipe for `confirmation_dialogs` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |

## Authentication Interactions

| Sub-interaction | AEP detection (Phase 1) | Verification | Work status | What was done | **What closes it** | Test results | Date |
|---|---|---|---|---|---|---|---|
| Login | ❌ BROKEN | SPOT-VERIFIED | completed-and-tested | F1+F2: comparator gate + click-shaped contract (DB migrated) + submit-click action with suppressed submission; unit 18/18; LIVE PASS on Luma via real run_auth_probe | — closed | logs/aep-interaction-tests/2026-07-12/authentication-interactions/login/live-check.json | 2026-07-12 |
| Signup | ❌ BROKEN | SPOT-VERIFIED | completed-and-tested | F2 submit-click (submission suppressed) + F8 attribution; live PASS on Luma AND on the bench ('Create account') | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Password toggle | ❌ BROKEN | SPOT-VERIFIED | fixed-awaiting-test | F1+F2 landed (unit green); live shows correct no-scenario on Luma (element absent); element-present live proof awaits D1 bench | **Needs an AEP heal recipe for `password_toggle` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/authentication-interactions/password_toggle/live-check.json | 2026-07-12 |
| OTP verification | ❌ BROKEN | SPOT-VERIFIED | fixed-awaiting-test | F1+F2 landed (unit green); live correct-absence on Luma; element-present proof awaits D1 bench | **Needs an AEP heal recipe for `otp_verification` — none exists (recipe workstream, WBS 7.x).** Absence side already proven live (element present on the bench, correctly reports FAIL). Detection code is ready; the PASS side cannot be proven until a rule exists that makes this interaction fire. Once the recipe lands: deploy it, re-run `--family bench`, expect PASS, roll back. | logs/aep-interaction-tests/2026-07-12/authentication-interactions/otp_verification/live-check.json | 2026-07-12 |
| Forgot password | ❌ BROKEN | SPOT-VERIFIED | completed-and-tested | live PASS on the bench — alloy's automatic click collection tracks this element (anchor/submit) and the beacon is attributed to the clicked control | — closed | logs/aep-interaction-tests/2026-07-12/all-bench-sweep/bench-sweep/live-check.json | 2026-07-12 |
| Social login | ❌ BROKEN | SPOT-VERIFIED | completed-and-tested | WBS 9.2 recipe (`aep_social_login_tracking`, click on `[data-provider]`/social buttons) deployed in the auth-family batch: FAIL→PASS ×2 FLIPPED, attribution basis control-name ("Continue with Google/Facebook"), rollback clean, bench silent | — closed | logs/aep-interaction-tests/2026-07-12/recipe-closure/batch-auth/summary.json | 2026-07-12 |

## Blocked items

None yet.
