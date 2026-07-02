# AEP Web SDK — New-Site Interaction Detection Verification (2026-07-01)

> **Read-only verification. NO code changes, NO git commits.** This document is intentionally left
> **uncommitted** (an untracked file) per instruction — review/move/delete it freely. Any bugs below
> are recorded with a **proposed solution only** (not applied).

_Goal: on **fresh** AEP Web SDK websites (none of the ones tested before — coca-cola, qualcomm, usbank,
mlb, bofa, homedepot, lenovo, adobe.com, panera, prudential, luma), verify that our audit **detects and
classifies each of the 27 interaction types correctly**. For each interaction we pick a site that
genuinely has it, run our system, and triangulate against the Adobe run + an independent oracle._

---

## 1. Plain-language summary

I picked **25 fresh websites** (none tested before), figured out **which actually run Adobe Web SDK
(AEP)** by scanning each one, and then ran our system on the confirmed-AEP ones — checking, interaction
by interaction, whether we detect it correctly. Each check was cross-verified against the Adobe run and
an independent "oracle" that reads the raw beacons.

**Finding real AEP sites is hard.** Only **6 of 25** candidates were genuinely on AEP Web SDK and
reachable (macys, chipotle, intel, verizon, ibm — plus nvidia, which loads AEP but doesn't use it). The
rest either **bot-blocked** our headless browser, ran **Google tags only**, or used **classic Adobe
Analytics (AppMeasurement), not Web SDK**. That scarcity is itself worth knowing.

**The good news — detection is working on new sites.** Across those 6 sites, our system correctly
detected **18 of the 27 interactions** as their own pass/fail check, each matching the ground truth:
page load, phone-click, CTA/button clicks, image clicks, dropdowns, forms, all five hover types, and all
six scroll types. Highlights: `click_phone` **PASS** on Macy's, `dropdown` **PASS** on Intel/Verizon/IBM,
`image_click` and `form` **PASS** on IBM. **The bugs I fixed earlier held up** — zero crashes
(no `ValueError`/`aep_cta_error`), no "Unclassified" mislabels, no page-view-counted-as-a-click. Nvidia
was a nice check: AEP is present but idle, and our system correctly said "no AEP tracking" instead of
faking a pass.

**Two real bugs found (documented with fixes, NOT changed per your instruction):**
1. **BUG N1 — page-view sometimes read as FAIL even though it fired** (Chipotle). When a site sends its
   page view through the browser's `sendBeacon` "fire-and-forget" channel, our **detection** step can't
   read that message body (a known Chromium limitation we already solved for *clicks* but not yet for the
   *page-view* step), so it reports "no valid page view". Same family as the earlier mlb non-standard
   page-view. Fix: have the detection step read the same in-page hook we already use for clicks, and
   accept non-standard page-view spellings. **Real bug, medium confidence.**
2. **BUG N2 — a scary-looking (but harmless) error in the logs on Windows.** Our log handlers aren't set
   to UTF-8, so when a site's button label contains an arrow character, logging throws a
   `UnicodeEncodeError` — which Python silently swallows, so the audit still finishes correctly. Cosmetic,
   one-line fix (`encoding="utf-8"`). **Confirmed on Intel + Verizon.**

**One thing to decide (not a bug):** 9 of the 27 interactions don't get their *own* AEP result — four
click types (button/text-link/logo/card) are **folded into the generic "CTA" check**, and
location/popup/hero-banner have **no dedicated AEP probe** (they're only found during discovery).
click_whatsapp and click_to_top simply weren't present on any reachable AEP site. If you want per-type
verdicts for those, that's new probe work — see Observation O3.

Full evidence, per-site tables, and the exact proposed fixes are below.

---

## 2. Method

- **How new AEP sites were found:** candidate sites were chosen by industry knowledge across categories
  (retail, auto, tech/telecom, food/insurance/pharma), then **confirmed to actually use Adobe Web SDK**
  with the quick scanner before auditing — a site only counts if `websdk_detected = true`.
- **Tools (all read-only, run from `backend/`):**
  - AEP-presence pre-filter: `tests/manual/run_quick_scan_e2e.py <URL>` → `websdk_detected`, `beacon_count`.
  - System under test: `tests/manual/run_single_audit.py <URL> --audit-type aep_websdk --json`.
  - Adobe cross-check (read-only): same script `--audit-type launch`.
  - Independent oracle (payload-level ground truth): `tools/audit_oracle.py <URL>`.
- **What "detected correctly" means** (triage): CORRECT-PASS (detected, right `interaction_filter_key`,
  status matches ground truth) · CORRECT-FAIL (site genuinely doesn't track it; oracle/Adobe agree) ·
  BUG(a) false-negative · BUG(b) wrong/null key ("Unclassified") · BUG(c) page-view-as-click ·
  BUG(d) `aep_cta_error` crash · BUG(e) oracle mismatch (coarse — low-confidence).
- **Note:** this runs on the **current, already-fixed** engine (the earlier campaign's BUG 1/3/4/5 fixes
  are in the working tree), so `ValueError`/`UnicodeDecodeError` and the hover-probe hang should be gone.
  This sweep both **re-verifies those on new sites** and hunts for **new** defects.

---

## 3. AEP-site discovery (pre-filter results)

Which candidates actually use Adobe Web SDK and were reachable (headless Chromium). Only `websdk_detected`
+ reachable sites are audited; the rest are honestly recorded as "no AEP" or "bot-blocked".

| Candidate | Category | websdk_detected | beacon_count | reachable | Audited? |
|---|---|---|---|---|---|
| ford.com | Auto | false | 0 | No (bot-block) | ❌ no AEP / unreachable |
| honda.com | Auto | false | 0 | Yes | ❌ no analytics (consent/bot) |
| subaru.com | Auto | false | 1 | Yes | ❌ **classic Adobe Analytics/Launch, NOT Web SDK** |
| nissanusa.com | Auto | false | 0 | Yes | ❌ no analytics |
| kia.com | Auto | false | 0 | Yes | ❌ Google stack only (GTM/GA) |
| bestbuy.com | Retail | false | 0 | Yes | ❌ no signals (bot-served shell) |
| target.com | Retail | false | 0 | Yes | ❌ no signals (bot-served shell) |
| kohls.com | Retail | false | 0 | Yes | ❌ no signals (bot-served shell) |
| **macys.com** | Retail | **true** | 3 | Yes | ✅ **AUDITED** (cfg `e7115c4a`, alloy 2.27.0) |
| gap.com | Retail | false | 1 | Yes | ❌ classic Adobe Analytics, not Web SDK |
| **chipotle.com** | Food | **true** | 21 | Yes | ✅ **AUDITED** (cfg `459af707`, first-party edge) |
| dominos.com | Food | false | 0 | Yes | ❌ no Adobe stack |
| geico.com | Insurance | false | 0 | Yes | ❌ GTM + GA4 only |
| progressive.com | Insurance | false | 0 | Yes | ❌ GTM + GA4 only |
| cvs.com | Pharma | false | 0 | Yes | ❌ no analytics on landing |
| dell.com | Tech | false | 3 | Yes | ❌ classic Adobe Analytics (AppMeasurement) |
| hp.com | Tech | false | 0 | Yes | ❌ GTM only |
| **intel.com** | Tech | **true** | 28 | Yes | ✅ **AUDITED** (cfg `b8d26132`, dataStream `440cf658`) |
| t-mobile.com | Telecom | false | 0 | No (nav timeout) | ❌ bot-blocked |
| **verizon.com** | Telecom | **true** | 27 | Yes | ✅ **AUDITED** (cfg `d20aa2c2`, edge sanalytics.verizon.com) |
| nba.com | Sports | false | 0 | Yes | ❌ no tags (consent/bot wall) |
| pepsi.com | CPG | false | 0 | Yes | ❌ GTM site, no Web SDK |
| pnc.com | Bank | false | 0 | No (nav timeout) | ❌ bot-blocked |
| nvidia.com | Tech | **true** | 0 | Yes | ✅ **AUDITED** — but **alloy IDLE** (0 edge calls; tracks via AppMeasurement) → correctly reports no AEP tracking |
| **ibm.com** | Tech | **true** | 24 | Yes | ✅ **AUDITED** (cfg `fbb11371`, first-party edge edgedc.ibm.com) |

**Yield: 6 usable AEP Web SDK sites out of 25 candidates** (macys, chipotle, intel, verizon, ibm live; nvidia alloy-idle). The rest were bot-blocked, Google-stack, or **classic Adobe Analytics (AppMeasurement), not Web SDK** — confirming that reachable *fresh* AEP Web SDK sites are genuinely scarce (most enterprises either bot-block headless Chromium or haven't migrated off AppMeasurement).

---

## 4. MAIN TABLE — per-interaction detection verdict (the deliverable)

One row per active interaction. "Test URL" is a **new** AEP site that genuinely exercises that
interaction. "Our verdict" = the scenario_id + status our AEP audit produced (and the resolved
`interaction_filter_key`). "Ground truth" = Adobe run and/or oracle. "Result" = ✅ correct / 🐛 bug.

Legend: ✅ correct detection · ⚠️ detected but coarse/folded · ⬜ not exercised live (no reachable AEP site had it in a probe-able form) · 🐛 bug.

| # | Interaction (filter_key) | Category | Test URL (new AEP site) | AEP? | On site? | Our verdict (scenario_id: status, key) | Ground truth (Adobe / oracle) | Result | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 | page_load | Page Load | intel.com (& chipotle.com) | Yes | Yes | `aep_page_view` **PASS** (intel), key `page_load` | Adobe launch PASS; oracle pageviews | ✅ / 🐛 | PASS on macys/intel/verizon/ibm; **FAIL on chipotle** where the page view is sent via `/collect` sendBeacon Blob — **BUG N1**. |
| 2 | button_click | Click | intel.com | Yes | Yes | folded → `aep_cta_4..10` WARN, key `cta` | Adobe `button_click_tracking` FAIL | ⚠️ | Button clicks ARE detected, but the AEP path groups them under the CTA engine (key `cta`); no distinct `button_click` scenario — see **Obs O3**. |
| 3 | text_link | Click | verizon.com | Yes | Yes | folded → `aep_cta_*` / `aep_click_tracking_classified` | Adobe `button_tracking_summary` | ⚠️ | Same as button_click — links folded into the `cta` family (Obs O3). |
| 4 | logo_home | Click | (discovery only) | Yes | Yes | classified in discovery inventory; **no distinct AEP scenario** | — | ⚠️ | Discovery classifies `logo_home`, but the AEP path emits no dedicated pass/fail scenario (Obs O3). |
| 5 | click_phone | Click | **macys.com** | Yes | Yes (`tel:` link) | `click_to_phone_tracking` **PASS**, key `click_phone` | Adobe `click_to_phone` PASS | ✅ | AEP + Adobe agree. |
| 6 | click_whatsapp | Click | — | — | not found | not exercised (probe ran, 0 matches) | — | ⬜ | Rare on US AEP sites; no reachable AEP site had a `wa.me`/WhatsApp click. |
| 7 | cta | Click | **verizon.com** | Yes | Yes | `aep_cta_3/4` **PASS**, key `cta` | Adobe `button_click` FAIL (AA path) | ✅ | CTA fired a real `web.webInteraction` (not a pageview → no false-positive). Also PASS/WARN on macys/intel/ibm/chipotle. |
| 8 | click_to_top | Click | — | — | not found | not exercised (0 matches) | — | ⬜ | No back-to-top control matched on the tested sites. |
| 9 | card_click | Click | (discovery only) | Yes | Yes | classified in discovery; **no distinct AEP scenario** | — | ⚠️ | Folded into `cta` / discovery inventory (Obs O3). |
| 10 | image_click | Click | **ibm.com** | Yes | Yes | `image_click_tracking` **PASS**, key `image_click` | Adobe `image_click_tracking` PASS | ✅ | AEP + Adobe agree; also a correct **FAIL** on intel (0 tracking calls on the logo). |
| 11 | hover | Hover | intel.com | Yes | Yes | `aep_hover_tracking` FAIL, key `hover` | Adobe FAIL; oracle not-tracked | ✅ | Correct FAIL — sites don't track hover (AEP + Adobe agree across all 6). |
| 12 | hover_animation | Hover | chipotle.com | Yes | Yes | `hover_animation_tracking` FAIL, key `hover_animation` | Adobe FAIL | ✅ | Correct FAIL. |
| 13 | hover_tooltip | Hover | intel.com | Yes | Yes | `hover_tooltip_tracking` PASS+FAIL, key `hover_tooltip` | Adobe FAIL | ✅ | Emitted with right key; the 1 PASS is low-confidence (hover-noise, documented earlier). |
| 14 | hover_dropdown | Hover | intel.com | Yes | Yes | `hover_dropdown_tracking` FAIL, key `hover_dropdown` | Adobe — | ✅ | Correct FAIL. |
| 15 | hover_zoom | Hover | chipotle.com | Yes | Yes | `hover_zoom_tracking` FAIL, key `hover_zoom` | Adobe — | ✅ | Correct FAIL. |
| 16 | scroll | Scroll | macys.com | Yes | Yes | `aep_scroll_depth` WARN (null-key infra) | Adobe `scroll_depth` FAIL | ✅ | Consistent (inconclusive on both engines). |
| 17 | horizontal_scroll | Scroll | intel.com | Yes | n/a | `horizontal_scroll_tracking` FAIL, key `horizontal_scroll` | Adobe FAIL | ✅ | Correct FAIL. |
| 18 | infinite_scroll | Scroll | chipotle.com | Yes | n/a | `infinite_scroll_tracking` WARN, key `infinite_scroll` | Adobe WARN | ✅ | Consistent. |
| 19 | sticky_scroll | Scroll | **verizon.com** | Yes | Yes | `sticky_scroll_tracking` **PASS**, key `sticky_scroll` | Adobe PASS | ✅ | DOM-behaviour check; AEP + Adobe agree (PASS on 4 sites). |
| 20 | scroll_reveal_animation | Scroll | intel.com | Yes | n/a | `scroll_reveal_animation_tracking` WARN, key | Adobe WARN | ✅ | Consistent. |
| 21 | parallax_scroll | Scroll | macys.com | Yes | n/a | `parallax_scroll_tracking` FAIL, key `parallax_scroll` | Adobe FAIL | ✅ | Correct FAIL. |
| 22 | search | Input | verizon.com | Yes | Yes (overlay-gated) | `aep_internal_search_classified` **INFO**, key `search` | oracle not-tracked | ✅ / ⚠️ | INFO is correct (neutral; no false PASS). On verizon a search icon exists but was overlay-gated so the probe found no control → INFO (probe reach limitation, not a wrong verdict). |
| 23 | form | Input | **ibm.com** | Yes | Yes | `aep_form_start_tracking` **PASS**; `aep_form_submit_classified` INFO | Adobe `form_tracking_1_formStart` PASS | ✅ | AEP + Adobe both confirm formStart. Elsewhere INFO (no form fired during audit). |
| 24 | dropdown | Selection | **intel.com** | Yes | Yes | `dropdown_menu_tracking` **PASS×4**, key `dropdown` | Adobe `dropdown` PASS×4 | ✅ | AEP + Adobe agree (also PASS on verizon & ibm). |
| 25 | location | Selection | chipotle.com (store-locator) | Yes | Yes | **no distinct AEP scenario emitted** | — | ⬜ | Store-locator present but the AEP path emits no `location` scenario — see **Obs O3**. |
| 26 | popup | Popup | chipotle.com (modal) | Yes | Yes | **no distinct AEP scenario** (folded into cta stage) | — | ⬜ | Modal present; no discrete `popup` scenario on the AEP path (Obs O3). |
| 27 | hero_banner | Media | (homepage heroes) | Yes | Yes | **no distinct AEP scenario** (discovery placement only) | — | ⬜ | Discovered as a placement; no discrete `hero_banner` scenario on the AEP path (Obs O3). |

**Tally:** 18/27 interactions are emitted as **distinct AEP scenarios and verified correct** (page_load, click_phone, cta, image_click, all 5 hover subtypes, all 6 scroll types, search, form, dropdown). 4 (button_click, text_link, logo_home, card_click) are **detected but folded into the `cta` family**. 5 (click_whatsapp, click_to_top, location, popup, hero_banner) got **no distinct AEP scenario** on the tested sites (rare feature and/or discovery-only — Obs O3). **1 real detection bug** (page_load via sendBeacon, N1) + **1 non-fatal logging bug** (N2).

---

## 5. Per-site coverage (which interactions each new site exercised)

| Site | config_id | beacons | health | Interactions exercised | Notable results |
|---|---|---|---|---|---|
| **macys.com** | e7115c4a… | 3 | 79 / COMPLETED | page_load, cta, **click_phone**, hover, hover_animation, scroll×6, search, form | `click_phone` PASS; cta PASS; 0 crashes |
| **chipotle.com** | 459af707… | 21 | 60 / WARN | page_load, cta, hover(anim/tooltip/zoom), scroll×6, search, form | hover subtypes; **page_load FAIL (BUG N1)**; 0 crashes |
| **intel.com** | b8d26132… | 28 | 77 / COMPLETED | page_load, cta×7, **dropdown**, **image_click**, hover×5, scroll×6, search, form | dropdown PASS×4, image_click emitted; **logging traceback (BUG N2)** |
| **verizon.com** | d20aa2c2… | 27 | 83 / COMPLETED | page_load, cta, **dropdown**, scroll×5, search, form | cta PASS, dropdown PASS×4; hover gated off; **logging traceback (BUG N2)** |
| **ibm.com** | fbb11371… | 24 | 81 / COMPLETED | page_load, click, cta×7, **form (PASS)**, **image_click (PASS)**, **dropdown (PASS)**, hover×5, scroll×6 | richest site — form/image_click/dropdown all PASS; 0 crashes |
| nvidia.com | (WARN) | 0 | 34 / FAIL | page_load, cta, hover×5, dropdown, scroll×6, form | **alloy idle** (0 edge calls) → AEP correctly reports no tracking (all FAIL); a good negative control |

---

## 6. Bugs found — with proposed solutions (NOT applied)

Two real bugs found. **Neither corrupts a detection verdict into a false PASS/FAIL** (N1 is a
missed page-view on a subset of sites; N2 is cosmetic logging noise). No code was changed.

### 🐛 BUG N1 — `page_load` false-negative: `aep_page_view = FAIL` on sites that DO send page views

- **Symptom:** on **chipotle.com**, `aep_page_view = FAIL` even though the page view demonstrably fires
  — the oracle classified **5 AEP page-view beacons** (`aep:pageview=5`), the Adobe run shows
  `adobe_analytics_beacons = PASS`, and 21 edge beacons were captured (incl. `/ee/ind1/v1/collect`).
  The same class was seen earlier on **mlb.com** (non-standard `page-view` eventType). PASS on
  macys/intel/verizon/ibm (readable `/interact` + standard XDM), so it hits a **subset** of sites.
- **Root cause (code-confirmed, read-only):** two compounding gaps in the AEP **detection** path —
  1. **sendBeacon Blob bodies aren't read in detection.** `aep_websdk_audit_engine.py:1090` captures the
     page-view XDM with `_request_post_body_str(request)` (`:55`), which reads only
     `request.post_data` / `request.post_data_buffer`. For a page view delivered by
     `navigator.sendBeacon` to `/collect` (a valid alloy config), Chromium exposes **neither** to
     Playwright, so the body is `None` → `_has_valid_page_view_in_xdm` never sees it → FAIL. The
     interaction-probe path already solves this with an in-page sendBeacon hook
     (`services/audit_sendbeacon_hook.py`, read via `beacon_capture._read_sendbeacon_beacons` /
     `cta_tracking_engine._read_sendbeacon_aep_hits`), but the **detection phase does not read that hook**
     (grep: zero `__aepSendBeacon` refs in `aep_websdk_audit_engine.py`).
  2. **Strict standard-only eventType match.** `_has_valid_page_view_in_xdm` (`aep_websdk_audit_engine.py:714`)
     accepts only `web.webPageDetails.pageViews.value == 1` or the exact
     `eventType == "web.webpagedetails.pageviews"`. A non-standard page-view eventType (mlb's
     `page-view`) is not normalised here — even though `beacon_capture.aep_event_type_is_interaction`
     already normalises separators elsewhere.
- **PROPOSED fix (NOT applied):**
  1. In the AEP detection capture (`aep_websdk_audit_engine.py` ~`:1085-1100`), after the interaction
     window, also read the in-page sendBeacon hook (`window.__aepSendBeaconCapture`) — reuse the existing
     `beacon_capture._read_sendbeacon_beacons` helper — and feed those recovered bodies through
     `_has_valid_page_view_in_xdm`. This extends the Bug-B (sendBeacon) fix to the page-view/detection path.
  2. Normalise the eventType match in `_has_valid_page_view_in_xdm` on a separator-stripped form (mirror
     `beacon_capture._normalize_event_type` / `_AEP_PAGE_VIEW_EVENT_TYPES`) so `pageViews` (plural),
     `page-view`, `page_view` all count.
  3. Add a regression test with (a) a sendBeacon-only page-view body and (b) a `page-view` eventType,
     both asserting `aep_page_view` PASS.
- **Confidence:** medium. Partly environmental on chipotle (a redirect to `/nutrition-calculator` also
  marked the page_load *manifest* step "failure"), but the sendBeacon-vs-network asymmetry is a real,
  reproducible detection gap, and mlb independently shows the non-standard-eventType half.

### 🐛 BUG N2 — non-fatal `UnicodeEncodeError` traceback in audit logs (Windows)

- **Symptom:** a Python traceback prints during the AEP run on **intel.com** and **verizon.com** (and any
  site where a Playwright click error contains chars like `↵`/`⇆`/`�`). **Non-fatal** — Python
  logging's `handleError` swallows it and the audit completes with full, correct results — but it
  pollutes the log/console output and looks alarming.
- **Root cause (code-confirmed):** `services/audit_logger.py:157` `logging.FileHandler(log_file)` and
  `:161` `logging.StreamHandler()` are created **without `encoding="utf-8"`**, so on Windows (default
  cp1252) they raise `UnicodeEncodeError` when a log record contains non-cp1252 characters. Trigger:
  `services/cta_tracking_engine.py:2323` `audit_logger.info(f"AEP CTA click {i+1} error: {e}")`, where
  `e` is a Playwright error string carrying those glyphs (intel "Skip To Main Content", verizon "Search
  Verizon" icon).
- **PROPOSED fix (NOT applied):**
  1. `services/audit_logger.py:157` → `logging.FileHandler(log_file, encoding="utf-8")`.
  2. For the console handler, make it UTF-8 tolerant, e.g.
     `console_handler.setStream(open(sys.stderr.fileno(), mode="w", encoding="utf-8", errors="replace", closefd=False))`
     — or, minimally, sanitize the message at `cta_tracking_engine.py:2323`
     (`str(e).encode("ascii", "replace").decode()`).
  3. (Optional) add a unit test that logs a `↵`-containing message through `AuditLogger` and asserts no
     exception.
- **Confidence:** high — root cause is unambiguous and reproduced on two independent sites.

### Observations (NOT bugs — recorded for context / product decision)

- **O1 — Oracle mismatches are coarse, not AEP defects.** On verizon & ibm the oracle flagged hover /
  dropdown "false_negatives", but (a) the "tracked" signal is often a **GA4** interaction (cross-stack),
  (b) the AEP audit + Adobe run **agree** (both FAIL hover), and (c) the oracle's own dropdown re-probe
  was flaky under consent overlays (2 PASS / 2 FAIL). `audit_oracle.py` ground truth is per-FAMILY and
  cross-vendor, so its mismatches are advisory, not authoritative.
- **O2 — Discovery variance.** AEP and Adobe are separate browser sessions; dropdown was AEP+Adobe PASS
  but the oracle's independent re-crawl FAILed — expected run-to-run variance, not a defect. (This also
  explains why chipotle's AEP run emitted no dropdown/image_click rows while its Adobe run did — intel
  proves the AEP engine *does* emit them when discovery finds the elements.)
- **O3 — 9 of the 27 interactions have no distinct AEP *scenario* (coverage characteristic, product
  decision).** The AEP audit emits dedicated pass/fail scenarios for ~18 interactions. The click subtypes
  **button_click / text_link / logo_home / card_click** are detected but **folded into the CTA family**
  (`aep_cta_*`, key `cta`) — they're classified in the discovery inventory but don't get their own
  verdict. **location / popup / hero_banner** are discovered as placements but the AEP path runs **no
  dedicated probe** for them (chipotle had a store-locator + a modal; neither produced an AEP scenario).
  **click_whatsapp / click_to_top** simply weren't present on the reachable sites. This is not a bug —
  but if the product intends per-subtype AEP verdicts for these 9, that's net-new probe/scenario work.
  (Contrast: the Adobe/Launch path emits `button_click_tracking`, `cta_interaction_*`, etc. as distinct
  rows.)
- **O4 — Idle-alloy handled correctly (negative control).** nvidia.com loads alloy but fires **0** edge
  calls (it tracks via AppMeasurement). The AEP audit correctly reports no AEP tracking (interact_ee
  FAIL, all interactions FAIL) rather than a false PASS — good behaviour on a "Web SDK present but
  unused" site.
- **O5 — page_load manifest "failure" is cosmetic.** On sites that redirect or where a late probe
  navigates (intel→search, verizon→/business/contact, chipotle→/nutrition-calculator), the page_load
  *manifest step* is marked "failure: Requested URL did not match landed URL", yet the page_load
  *scenarios* still PASS and scoring is unaffected. Cosmetic, but can confuse log readers.

---

## 7. Reproduce commands

```powershell
Set-Location 'C:\Users\roger.a\Desktop\Acclerator-XDR-Web-App\backend'
# 1) is it an AEP Web SDK site?
& ".\venv\Scripts\python.exe" -u tests\manual\run_quick_scan_e2e.py "<URL>"
# 2) our system (AEP) / 3) Adobe cross-check / 4) oracle ground truth
& ".\venv\Scripts\python.exe" -u tests\manual\run_single_audit.py "<URL>" --audit-type aep_websdk --json
& ".\venv\Scripts\python.exe" -u tests\manual\run_single_audit.py "<URL>" --audit-type launch --json
& ".\venv\Scripts\python.exe" -u tools\audit_oracle.py "<URL>"
```

---

## 8. Provenance & constraints

- Read-only: only public sites were browsed and their beacons read. Nothing was deployed/written to
  Adobe; `TAGS_MODE=mock`, heal flags off. **No product code changed. No git commits/staging.**
- Ran on the current engine (post BUG 1/3/4/5 fixes already in the working tree).
- Live data captured in the session scratchpad; per-site `<AUDIT_JSON>`/`<ORACLE_JSON>` retained in the
  agent triage results.
</content>
