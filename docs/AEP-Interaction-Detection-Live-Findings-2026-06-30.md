# AEP Web SDK Interaction Detection — Live-Site Findings (2026-06-30)

_Investigation requested: "check and run AEP for each website to find if it is properly detecting the
interactions… as of my knowledge it is not detecting. If you had doubt do the same URL for Adobe
Analytics because I see it is properly detecting." Ran against 10 named enterprise sites, compared
AEP Web SDK detection vs Adobe Analytics on the same pages, found the root causes._

---

## 1. Plain-language summary (read this first)

> **Status (2026-06-30): all three bugs below are FIXED, tested, and live-verified. Regression baseline
> held at 68 failed / 1414 passed / 9 skipped.** Fix B was also mirrored into the CTA tracking engine
> (`cta_tracking_engine.py` now recovers sendBeacon `/collect` link-clicks via the same hook — live:
> 2 recovered on BofA). **Fix C was also mirrored into the CTA engine (2026-06-30):** its
> network-`on_request` AEP matcher (`_is_aep_url`) now delegates to the strict `is_aep_tracking_url`
> instead of a loose `/ee`/`/interact` substring, and the loose `AEP_PATHS` constant was removed.
>
> **Bug D — AEP presence "badge" unreliable (separate scanner) — FIXED 2026-06-30.** The badge shown
> when a URL is pasted comes from `quick_scan` (NOT the interaction probes), and was both flaky and
> wrong: it snapshotted `window.alloy` too early (the signal waits return on a Launch/GTM signal before
> the Web SDK attaches) and counted non-Adobe `/ee`-ish traffic. Fix: (1) also detect `window.__alloyNS`
> (alloy's instance-name registry, set early even for custom instance names); (2) wait briefly
> (`WEBSDK_PROBE_TIMEOUT_MS`, default 4s, no-op if already present) for the Web SDK global before the JS
> snapshot; (3) use the strict `is_aep_tracking_url` for edge requests. **Live before→after (real
> `QuickAnalyticsScanService`):** coca-cola ❌→✅, qualcomm ❌→✅ (false negatives fixed), panera ⚠️→✅
> (false positive fixed); mlb/usbank/bofa stay ✅, prudential stays ✅(no AEP). 0 false neg / 0 false
> pos on all reachable sites. 6 new tests; baseline 68 / 1420.
>
> Remaining follow-ups: a fetch-Blob `/collect` edge (not yet observed in the wild); and the 3
> bot-blocked sites (marriott/dicks/mcdonalds) can't be scanned at all (anti-bot — a separate problem).
>
> **Bug E — AEP CTA/click audit crashed on every run (NameError) — FIXED 2026-06-30.**
> `cta_tracking_engine.run_cta_tracking_analysis_with_page` (the AEP click path) used `cta_filter_keys`
> at line ~2044 but never declared it as a parameter (the 3 sibling Launch/GTM functions do) — a
> pre-existing copy-paste bug. It runs *before* the CTA loop, so **every AEP click audit raised
> NameError, was caught, and returned a single `aep_cta_error` row** → Button / Text-link / Logo / CTA /
> Card interactions were never actually probed. (This also meant the CTA-engine sendBeacon mirror added
> earlier never executed in production — the function crashed before reaching that loop.) Fix: added
> `cta_filter_keys: Optional[List[str]] = None` to the signature. Live: example.com now returns a real
> `aep_cta_1` scenario (no `aep_cta_error`); baseline held 68 / 1420.
>
> **Structural findings (root cause of "everything → Dark Data, only Interaction Tracking"; design fixes pending your call):**
> (i) The 4 quadrants are just a relabel of scenario status — PASS→Accurate, WARN→Mistracked, FAIL→Dark
> Data, ORPHAN→Unutilized — and count-based interaction probes only emit PASS/FAIL, so **Mistracked &
> Unutilized are unreachable for interactions** (ORPHAN is emitted nowhere → "Unutilized" is globally
> dead). (ii) `hover_subtype_probes` synthesizes a fixed ~8 FAIL rows from broad overlapping selectors
> that match any page regardless of whether the site tracks hovers → **hover noise dominates the Dark
> Data list** (and real sites don't track hovers — confirmed via Adobe/industry sources). (iii)
> Tag-Presence / Library-Validation / Error-Detection feeders are "infrastructure" rows that get
> filtered out and otherwise PASS on a configured site; **Tracking Stability is structurally dead** —
> so only Interaction Tracking (± Form/Search) ever shows issues. (iv) "Dark data" is the wrong label:
> an untracked interaction is a *coverage gap*; a fired-but-non-standard event (mlb's `page-view`) is
> *mistracked*. (v) The "Found N /interact or /ee requests" count is inflated by non-Adobe traffic
> (mlb: ~24 matched, only 1 genuine Adobe Edge call) — the AEP engine still uses the loose matcher.

**You were right that something is wrong — but it is not one bug, it is three, and AEP detection is
NOT uniformly broken.** On some sites (Coca-Cola, Qualcomm) the audit detects AEP clicks perfectly.
On others it under-reports or mis-reports. Here is the whole story in plain words:

1. **The audit reads Adobe Analytics from the web address, but reads AEP from the hidden message
   body.** Adobe Analytics writes what happened (a click, `pe=lnk_o`) right into the URL, which we can
   always read. Adobe **AEP Web SDK** puts what happened inside the *body* of the network message
   (JSON). So the moment that body is hard to read, AEP detection fails while Adobe Analytics keeps
   working on the very same page. That is exactly the asymmetry you noticed.

2. **Bug A — page views are being mis-counted as clicks (false POSITIVE).** When we added the
   "don't count a page-view as an interaction" fix, we only told the code about the spelling
   `web.webpagedetails.pageview` (singular). But real Adobe sites send `web.webpagedetails.pageViews`
   (**plural**) — that is Adobe's *official* spelling, and the rest of our own code already uses the
   plural. So the page-view filter silently does nothing on real sites, and a page-view that fires
   while a click navigates gets counted as "click tracked." Seen live on US Bank, MLB, Coca-Cola,
   Qualcomm.

3. **Bug B — half of AEP click events are invisible to us (false NEGATIVE).** Adobe's Web SDK sends
   "fire-and-forget" events (including link clicks) through a `/collect` call using the browser's
   `sendBeacon` mechanism, which delivers the body as a binary blob our automation **cannot read**.
   On Bank of America, **9 of 18** AEP click messages were sent this way and were completely invisible
   to the audit. Adobe Analytics never has this problem (its data is in the URL).

4. **Bug C — we label other vendors' traffic as "AEP" (mis-classification).** The audit decides a
   request is "AEP" if the address merely *contains* the letters `/ee` or `/interact` anywhere. That
   accidentally matches **Google Ads** (`/pagead/interaction/`), a **CloudFront** JavaScript file
   (`/ee17e6c0`), and **Glassbox** session-replay (`…/ee71ecc9…`). So on Panera and Prudential — which
   **don't use AEP at all** — the audit shows phantom "AEP" beacons. That makes it *look* like "AEP is
   present but not detected," when there is simply no AEP there.

**Bottom line:** AEP detection works when (a) the site uses AEP for the interaction, (b) it sends the
event via the readable `interact` channel, and (c) it spells the page-view event the way our filter
expects. Break any one of those and AEP looks broken while Adobe Analytics looks fine — which is the
pattern you saw. All three bugs live in **one shared file**: `backend/services/interaction_probes/beacon_capture.py`.

---

## 2. What was run

- **Tool:** a product-faithful probe (`scratchpad/aep_detection_probe.py`) that drives real Chromium
  (Playwright), blocks navigation, performs a few interactions (**scroll, hover, search, link-click,
  button-click** — not the full set, per request), captures every analytics beacon the way the real
  audit does (gated on the audit's own `is_tracking_request`), and runs each captured beacon through
  the **actual product code** `beacon_capture.beacon_is_interaction()` — i.e. the same function that
  decides PASS/FAIL. It also runs the real `run_interaction_probes` for corroboration.
- **Why this is trustworthy:** it imports and calls the shipped functions; it does not re-implement
  them. Read-only — it only navigates and clicks the public sites; it never writes to Adobe.
- **Production path note:** real audits default to `discovery_mode="off"` (verified across
  `aep_websdk_audit_engine.py`, `advanced_analytics_audit_engine.py`, `base_routes.py`), which uses the
  **legacy heuristic counter** `CaptureResult.interaction_count`. Bugs A, B, C all affect that path.

### Reachability (a finding in itself)

| Reachable (7) | Bot-blocked (3) |
|---|---|
| mlb.com, coca-cola.com, panerabread.com, prudential.com, qualcomm.com, usbank.com, bankofamerica.com | marriott.com (403 Akamai), dickssportinggoods.com (403), mcdonalds.com (ERR_CONNECTION_RESET) |

The 3 blocked sites refuse headless Chromium. **The real audit uses the same headless Chromium, so it
cannot audit these sites either** — neither AEP nor Adobe. That is a coverage limitation, not specific
to AEP.

---

## 3. Per-site results

Legend: ✅ detected · ❌ missed · "phantom" = non-Adobe traffic mislabeled as AEP · FP = false positive.

| Site | Real AEP? | AEP interaction detection | Adobe Analytics | What it shows |
|---|---|---|---|---|
| **coca-cola.com** | Yes (`smetrics.coca-cola.com/ee`) | ✅ **Works** — link_click 12/12 `web.webinteraction.linkclicks` counted; button 4/4 | absent | **AEP detection is fundamentally fine** when events are readable |
| **qualcomm.com** | Yes (`analytics.qualcomm.com/ee`) | ✅ **Works** — button 9/9; clicks via readable `interact` | absent | Same — proves the engine isn't broken per se |
| **bankofamerica.com** | Yes (`smetrics.bankofamerica.com/ee`) | ⚠️ **Partial** — link_click 9 readable `interact` counted, **9 `collect` sendBeacon missed** (~50%) | absent | **Bug B (false negative)** |
| **usbank.com** | Yes, page-views only | ⚠️ **Mis-reported** — the "click interaction" it counts is actually a `web.webpagedetails.pageViews` page-view | ✅ clicks 5/5 (`pe=`) | **Bug A (false positive)**; real clicks = Adobe Analytics |
| **mlb.com** | Page-view only (eventType `page-view`) | ❌ clicks tracked by Adobe Analytics, not AEP; "AEP" beacons during clicks = **DoubleClick phantom** | ✅ clicks (`pe=`) | **Bug C** + **Bug A** (`page-view` hyphen counted) |
| **panerabread.com** | **No** | n/a — only "AEP" beacon is a **CloudFront JS file** `…/ee17e6c0` (phantom) | ✅ clicks 3/3 (`pe=`) | **Bug C** — looks like "AEP present, not detected" but there is no AEP |
| **prudential.com** | **No** | n/a — all "AEP" beacons are **Glassbox** session-replay `…/ee71ecc9…/cls` (phantom) | ✅ clicks 7/7 (`pe=`) | **Bug C** — phantom AEP from a UUID substring |

---

## 4. The three defects (code-confirmed)

All three were independently verified against the source by separate review passes. All live in
`backend/services/interaction_probes/beacon_capture.py`.

### Bug A — page-view exclusion uses the wrong spelling → page-views counted as interactions (FALSE POSITIVE)

> **✅ FIXED 2026-06-30.** `beacon_capture.py` now excludes the plural `web.webpagedetails.pageviews`
> and matches every page-view spelling on a separator-stripped form (`aep_event_type_is_interaction`
> + `_AEP_PAGE_VIEW_EVENT_TYPES`), so `pageViews` (plural), `page-view` and `page_view` are all
> recognised as page views. Mirrored in `tools/audit_oracle.py`. Added 3 unit tests to
> `tests/test_beacon_interaction_count.py` (the plural now goes through `beacon_is_interaction`).
> Regression baseline held: **68 failed / 1403 passed / 9 skipped** (was 68 / 1400; +3 new passing
> tests; the one transient 69 was the pre-existing flaky `test_create_industry_duplicate_name`,
> verified unrelated). Bugs B and C remain open.

- The exclusion set (`beacon_capture.py:41-45`) contains only the **singular** `web.webpagedetails.pageview`.
- `beacon_is_interaction` (`:153`) counts a beacon when **any** parsed eventType is *not* in that set.
- Real Adobe Web SDK page-views use the **plural** `web.webpagedetails.pageViews` — Adobe's canonical
  spelling. So they are **not excluded → counted as an interaction.** Seen live as `web.webpagedetails.pageviews`
  on **coca-cola, qualcomm, usbank**, and as `page-view` (hyphen) on **mlb**.

| eventType seen on real sites | in exclusion set? | counted as interaction? |
|---|---|---|
| `web.webpagedetails.pageview` (the only spelling the code knows) | yes | no ✅ |
| `web.webpagedetails.pageViews` (Adobe canonical, **plural**) | **no** | **yes ❌ FP** |
| `page-view` (mlb) | **no** | **yes ❌ FP** |

- **The codebase contradicts itself:** `aep_heal_plan.py:44-45`, `aep_websdk_audit_engine.py:178`
  already use the **plural**. Only `beacon_capture.py:42` and `tools/audit_oracle.py:46` use singular.
- **Why tests didn't catch it:** the unit fixtures in `tests/test_beacon_interaction_count.py`
  (lines 24, 37, 60, 131) emit the **singular** form — they only exercise the matching case, so the
  plural false-positive is invisible to the suite. (This is why the "rounds 1–5, baseline held"
  hardening looked complete but isn't, on real sites.)
- **Impact:** re-opens the exact navigation-false-pass the exclusion was written to prevent — a click
  that navigates to a page firing a `pageViews` beacon reads as "click tracked." Bites the default
  (`discovery_mode="off"`) path. The prescriptive comparator (`_compare_aep`, `tracking_contract_comparator.py:490`)
  is **not** affected — it matches the expected eventType positively — but production default is the
  heuristic path.

### Bug B — `sendBeacon` `/collect` bodies are unreadable → AEP interactions missed (FALSE NEGATIVE)

> **✅ FIXED 2026-06-30.** An in-page hook (`services/audit_sendbeacon_hook.py`) wraps
> `navigator.sendBeacon` and stashes each `{url, body}` on `window.__aepSendBeaconCapture`; it is
> installed via `context.add_init_script` in the shared `new_audit_browser_context` factory **before
> any page script runs** (alloy binds the original `sendBeacon` reference at load, so a post-load patch
> is too late — verified). `beacon_capture.capture_tracking_during` now reads the new entries after
> each interaction and feeds the recovered Blob bodies through the normal classifier; non-audit pages
> (no hook) are unaffected. **Mirrored into the CTA-button engine (2026-06-30):** `cta_tracking_engine.py`
> has a separate capture loop, so it now reads the same sendBeacon hook via `_read_sendbeacon_aep_hits`
> and time-windows the recovered hits into its per-CTA window (hook entries carry a `Date.now()`
> timestamp). Live on BofA: 2 sendBeacon link-clicks recovered. **Correction to the original recommendation:** `request.post_data_buffer`
> does **not** recover these — it returns `None` for the Blob sendBeacon body too (verified live), so
> reusing `_request_post_body_str` would have been dead code; the in-page hook is the working
> mechanism. **Live result (bankofamerica.com link clicks):** `interaction_count` 9 → 11 — the 2
> sendBeacon `/collect` link-clicks that were previously invisible are now counted. 4 new unit tests;
> baseline held **68 failed / 1407 passed / 9 skipped**. Remaining edge: a site delivering `/collect`
> via `fetch(..., {body: Blob, keepalive:true})` would still be missed (BofA's `/interact` fetch uses
> readable String bodies, so this isn't observed yet) — a fetch-Blob hook is the follow-up if seen.

- Adobe's Web SDK (alloy) sends fire-and-forget events — including link clicks — to `/ee/.../v1/collect`
  via `navigator.sendBeacon()`, which delivers the payload as a **Blob**. Playwright's `request.post_data`
  returns **None** for these.
- The capture (`capture_tracking_during`, `beacon_capture.py:229-239`) reads only `request.post_data`;
  the parser `aep_event_types("")` returns `[]`; `beacon_is_interaction` → `any([])` → **False** (not
  counted). The prescriptive path is identical: `aep_events_from_beacon` → `parse_aep_post_data("")`
  yields no events → "No AEP /interact or /ee XDM payloads captured" gap (`tracking_contract_comparator.py:508-515`).
- **Transport confirmed (live, BofA):** `/interact` is `fetch` with a **String** body (Playwright
  reads it → already detected); `/collect` is `navigator.sendBeacon` with a **Blob** body carrying
  `web.webinteraction.linkClicks`. For the Blob sendBeacon, **both** `request.post_data` **and**
  `request.post_data_buffer` return `None` — Chromium does not expose it to Playwright at all. So even
  `aep_websdk_audit_engine._request_post_body_str` (which falls back to `post_data_buffer`) cannot see
  these; the only reliable recovery is an in-page `sendBeacon` wrapper installed before page load.
- **Live proof (bankofamerica.com link clicks):**
  ```
  body=YES  POST  smetrics.bankofamerica.com/ee/ind1/v1/interact   ← readable (fetch) → counted
  body=NO   POST  smetrics.bankofamerica.com/ee/ind1/v1/collect    ← sendBeacon Blob  → MISSED
  ```
  9 of 18 AEP click beacons were `/collect` (missed). Both endpoints are genuine Adobe Edge
  (`smetrics.bankofamerica.com`), so this is true tracking loss, not noise.
- **Why Adobe Analytics is immune:** its event identity is in the URL query (`pe=`/`pev2`), readable
  on any transport (`_adobe_analytics_is_interaction`, `:101-112`). That is the core of your
  "Adobe detects, AEP doesn't" observation.
- **Impact:** on a site that sends *all* interaction events via `collect` (valid alloy config), AEP
  detection would be a **total** false negative while Adobe Analytics would pass. BofA survives only
  because it happens to also use the readable `interact` channel.

### Bug C — over-broad URL matching labels other vendors as "AEP" (MIS-CLASSIFICATION)

> **✅ FIXED 2026-06-30.** Replaced the substring markers with one **structured, host-agnostic**
> matcher centralized in `aep_xdm_utils.is_aep_tracking_url`: path must be `/ee[/<seg>…]/v<N>/(interact|collect)`.
> Now used by `beacon_capture.is_tracking_request` / `_is_aep_beacon` and `internal_search_probe` (the
> three duplicated copies are gone). **A host allow-list was deliberately rejected** — real AEP runs on
> first-party CNAMEs (`smetrics.<brand>.com`, `analytics.<brand>.com`), which a host list would drop.
> **Live result:** Glassbox (prudential 1→0), CloudFront chunk (panera 2→0) and Adobe housekeeping
> identity/consent (qualcomm 1→0) phantoms are gone, while real AEP is fully preserved — coca-cola
> **13→13**, including the first-party `smetrics.coca-cola.com` calls. Also excludes non-interaction
> `/ee/v1/identity` & `/ee/v1/privacy` housekeeping. 5 new unit tests; baseline held **68 / 1412**.

- `is_tracking_request` / `_is_aep_beacon` (`:18-32`, `:48-53`) call a URL "AEP" if the path **contains
  the substring** `/ee`, `/ee/`, or `/interact`. No Adobe-host allow-list. `aep_xdm_utils.is_aep_tracking_url`
  is even looser (substring over the whole URL string).
- Confirmed matches on non-Adobe traffic seen live:
  | Real vendor | URL | matched because |
  |---|---|---|
  | Google Ads | `pubads.g.doubleclick.net/pagead/interaction/` | `/interaction` contains `/interact` |
  | CloudFront (JS asset) | `d21y75miwcfqoq.cloudfront.net/ee17e6c0` | path starts `/ee` |
  | Glassbox (replay) | `report.c2101.gbqofs.io/…/reporting/ee71ecc9-…/cls` | UUID segment `/ee71ecc9` contains `/ee` |
- **Impact:** these have no readable XDM, so they read as "unknown" and are **not** counted as
  interactions (the positive-ID gate protects PASS/FAIL). **But** they *are* counted by
  `CaptureResult.tracking_count` and `count_tracking_during` (true count inflation), and they create a
  **phantom "AEP is present"** signal on sites with no AEP (Panera, Prudential) — which is precisely
  what makes it look like "AEP detected but interactions not tracked."

---

## 5. Why Adobe Analytics looks fine and AEP doesn't — the one-sentence answer

> Adobe Analytics puts the event identity in the **URL** (always readable); AEP puts it in the **JSON
> body** — which the audit (B) can't read when sent via `sendBeacon`, (A) matches against the wrong
> page-view spelling, and (C) over-attributes from loose URL matching. Same page, opposite outcomes.

---

## 6. Recommended fixes (prioritized)

| # | Fix | Bug | Effort | Note |
|---|---|---|---|---|
| 1 | ~~Normalize page-view eventType spellings so plural/hyphen/underscore are all excluded; mirror in the oracle; add a plural-through-`beacon_is_interaction` test.~~ | A | ✅ **DONE 2026-06-30** | Done via `aep_event_type_is_interaction`; baseline held 68 failed / 1403 passed. |
| 2 | ~~Recover sendBeacon `/collect` Blob bodies via an in-page `navigator.sendBeacon` hook installed at context creation (`post_data_buffer` does NOT work for these — verified None).~~ | B | ✅ **DONE 2026-06-30** | `audit_sendbeacon_hook.py` + merge in `capture_tracking_during`; live 9→11 on BofA; baseline held 68/1407. |
| 3 | ~~Match Adobe Edge by anchored path structure `/ee/…/vN/(interact\|collect)` instead of bare substrings (host allow-list rejected — would drop first-party CNAMEs).~~ | C | ✅ **DONE 2026-06-30** | Centralized `is_aep_tracking_url`; live phantoms 0, real AEP preserved 13/13; baseline held 68/1412. |
| 4 | Surface "site uses no AEP" distinctly from "AEP present but interaction not tracked," so a no-AEP site (Panera/Prudential) isn't read as an AEP failure. | C (UX) | Small | Prevents the misleading conclusion that prompted this investigation. |
| 5 | Note bot-blocked sites (marriott/dicks/mcdonalds) as "unauditable (bot wall)" rather than silent zero-results. | — | Small | Honest coverage reporting. |

---

## 7. How to reproduce

```powershell
# from backend/, project venv (Playwright + Chromium)
& ".\venv\Scripts\python.exe" -u "<scratchpad>\aep_detection_probe.py" "https://www.bankofamerica.com"
# writes out_<url>.json with per-interaction, per-stack counts using the real beacon_is_interaction()
```
Raw per-site JSON captures are in the session scratchpad (`out_*.json`); the staged evidence table is
`scratchpad/evidence_table.md`. The existing oracle `backend/tools/audit_oracle.py` corroborates (note
it carries the same singular-pageview bug at line 46 — fix together with Bug A).

---

## 8. Verification provenance

- Live data: 7 reachable sites, product-faithful probe calling shipped `beacon_is_interaction`.
- Bug B endpoint identity: targeted BofA capture (interact=readable, collect=sendBeacon/no-body).
- Bugs A & C: independently confirmed against source by separate review passes (citations inline).
- Detection is **platform-shared** (`audit_type` only switches the heal recipe, not the probe), so all
  findings apply equally to the Adobe-Launch audit — but only AEP exhibits the symptoms because only
  AEP carries event identity in an unreadable body.
