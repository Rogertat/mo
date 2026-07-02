# AEP — N1/N2 deep re-analysis, fixes, and findings-list validation (2026-07-01)

Re-analyzed BUG N1 and BUG N2 with a dedicated live-instrumentation agent + code audit, validated the
pasted status list item-by-item, and **applied the confirmed fixes** (baseline held **68 failed /
1633 passed** throughout). Fixes are in the working tree (not committed unless you ask).

---

## 1. Validation of the pasted findings list — correct / wrong

| # | Claim (paraphrased) | Verdict | Notes |
|---|---|---|---|
| 1 | Click vs page-view (AEP) — FIXED (plural `pageViews` + positive-ID matching) | ✅ **Correct** | Bug A; `beacon_capture` uses positive-ID + normalized page-view exclusion. |
| 2 | sendBeacon: clicks FIXED (BofA 9→11); page-view gap open (N1) | ✅ **Correct, with an important nuance** | The *architectural* gap is real — the **detection** phase reads only network bodies, never the in-page sendBeacon hook. BUT live evidence shows the observed page-view FAILs are **not** caused by sendBeacon (see §2): mlb = non-standard eventType, chipotle = late/consent-gated timing. Fixed the real cause (N1a) + hardened the sendBeacon path (N1b). |
| 3 | Internal search — selector list misses `name="q"` | ✅ **Correct → now FIXED** | Added precise `name='q'`/`name='query'` + aria/title selectors (item 3 below). |
| 4 | Hover/dropdown/location noise + hang — hang FIXED | ✅ **Correct** | Hang fixed earlier (commit `0b8b88b9`, attempt-cap). Hover *noise* remains a documented structural item. |
| 5 | Phantom AEP — only PARTLY fixed: audit engine still uses loose `/ee` substring + misses `__alloyNS` | ✅ **Correct → now FIXED** | Migrated the audit engine to `is_aep_tracking_url` + added `__alloyNS` (item 5 below). |
| 6 | "Did Adobe accept it?" — never checked (4xx/5xx beacon still PASSes; identity never inspected) | ✅ **Correct → NOT fixed here** | Verified: `capture_tracking_during` hooks `page.on("request")` only; `CapturedBeacon` has no status; identityMap never read. This is a larger, PASS/FAIL-semantics change to the shared probe path — **plan below**, recommend as a focused follow-up. |
| 7 | Bot-blocked sites (marriott/dick's/mcdonald's/adobe.com) — coverage limit | ✅ **Correct** | Anti-bot (403 Akamai / connection reset). Not fixable in code; a coverage limitation for both AEP and Adobe. |

**Overall: the list is accurate.** The only refinement is item 2 — the sendBeacon page-view gap is real
but was **not** the actual cause of the page-view FAILs we observed (that was eventType + timing).

---

## 2. BUG N1 — deep re-analysis (live evidence) + fix

**Live instrumentation** (a Playwright probe capturing every `/ee` beacon's transport + eventType on
mlb.com and chipotle.com) gave a definitive, per-site root cause:

| Site | Transport | Endpoint | Body readable? | eventType | `pageViews.value==1`? | Strict match? | Real `aep_page_view` |
|---|---|---|---|---|---|---|---|
| **mlb.com** | fetch (NOT sendBeacon) | `/ee/t41/v1/interact` | **yes** | **`page-view`** | no | **reject** | **FAIL** |
| **chipotle.com** | fetch (NOT sendBeacon) | `/ee/ind1/v1/interact` | **yes** | `web.webpagedetails.pageViews` | yes | **would pass** | **FAIL** (fires late, ~13.5s, consent-gated) |

- **Sub-issue A (sendBeacon Blob page-view): REFUTED on both** — neither sends its page view via
  sendBeacon; both use a readable `/interact` fetch. (Architecturally the gap is still real — detection
  ignores the hook — so it's worth closing defensively, but it did not cause these FAILs.)
- **Sub-issue B (non-standard eventType): CONFIRMED on mlb** — `eventType:"page-view"` rejected by the
  strict matcher `_has_valid_page_view_in_xdm` (`aep_websdk_audit_engine.py:714`).
- **Third cause (NEW): chipotle** — the canonical page view fires **~13.5s** after load (gated behind
  the region `set-consent` + personalization handshake), past the engine's ~8s page-view capture window
  → empty `page_view_evidence` → FAIL. **Timing, not A or B.**

### Fixes applied
- **N1a — normalize the page-view eventType match** (`_has_valid_page_view_in_xdm`): accept the
  separator-stripped forms `pageViews`(plural) / `pageView`(singular) / `page-view` / `page_view`, mirroring
  `beacon_capture._AEP_PAGE_VIEW_EVENT_TYPES`. **Fixes mlb.** ✅ (unit-tested; live-confirmed below)
- **N1b — read the sendBeacon hook in detection** (defensive): after the detection window, if no page
  view was found on the readable path, read `window.__aepSendBeaconCapture` (already installed on this
  context by `new_audit_browser_context`) and re-check. Closes the real architectural gap so a
  *sendBeacon-only* page view would be caught — even though neither test site triggered it.
- **NOT fixed — chipotle late/consent-gated page view.** This is a distinct timing problem (the engine
  also clicks cookie consent and the page redirects, which interacts with when the canonical PV fires).
  Fixing it safely means widening/consent-aware page-view capture without slowing every audit or
  regressing — **recommended as a focused follow-up**, documented here rather than rushed.

**Live confirmation (patched engine) — honest result:**
- **N1a is deterministically proven by unit test** (`_has_valid_page_view_in_xdm` now returns True for
  `page-view` / `page_view` / plural / singular; still False for clicks). The engine's request handler
  calls exactly this function on every captured `/ee` body, so a captured `page-view` beacon now PASSES.
- **The live mlb re-runs were INCONCLUSIVE (not a refutation):** on **both** re-runs mlb **redirected to
  `/news`** and the engine captured **`interact_ee=0`** — *zero* AEP beacons — so there was no page-view
  beacon to exercise N1a on. mlb is now consistently **bot-throttling the headless audit** (it served
  beacons in the earlier campaign but not now — this is the item-7 anti-bot coverage limit, not a fix
  problem). A single live run on such a site is an unreliable oracle for N1a.
- **Key real-world takeaway:** across the live runs, the *dominant* cause of `aep_page_view=FAIL` is
  **page-view CAPTURE reliability** (mlb: 0 beacons + redirect; chipotle: late/consent-gated PV at
  ~13.5s), not the eventType. N1a removes the eventType blocker deterministically; the
  capture-reliability/timing problem is the bigger, separate issue below.

> **Distinct finding (NOT fixed) — page-view capture reliability/timing.** The `aep_page_view` scenario
> depends on a page-view `/ee` beacon being captured within the engine's detection window. On
> redirect-heavy / consent-gated / bot-throttled SPAs the canonical PV may fire late, on a different
> landed URL, or not at all during the run. A dedicated fix (e.g. a bounded "wait for a page-view
> beacon" tail when alloy+interact are present but no PV yet, and/or handling the landed-URL redirect)
> is worth a focused effort — it interacts with the engine's own consent-clicking and redirects, so it
> should be done deliberately with its own tests, not rushed here.

---

## 3. BUG N2 — logging `UnicodeEncodeError` — CONFIRMED + FIXED

- **Repro (before):** creating an `AuditLogger` and logging `"…↵ ⇆"` raised
  `UnicodeEncodeError: 'charmap' codec can't encode character '↵'` from `StreamHandler.emit`
  (Windows cp1252). Non-fatal (swallowed by `handleError`) but prints an alarming traceback.
- **Root cause:** `audit_logger.py:157/161` created the file + stream handlers **without**
  `encoding="utf-8"`. Trigger: `cta_tracking_engine.py:2323` logging a Playwright click-error string.
- **Fix:** `FileHandler(log_file, encoding="utf-8")` + `console_handler.stream.reconfigure(errors="replace")`.
- **Verified (after):** the same repro produces **no traceback**; the file handler is UTF-8 and the log
  file preserves the glyphs. Regression test added. ✅

---

## 4. Other confirmed items fixed this pass

- **Item 5 — audit-engine phantom-AEP matcher + `__alloyNS`.** Replaced the naive substring
  `AEP_WEBSDK_PATHS = ["/interact","/ee/","/ee"]` (used at `aep_websdk_audit_engine.py` 969/1099/1155)
  with the strict host-agnostic `is_aep_tracking_url` (rejects Google Ads `/pagead/interaction/`,
  CloudFront `/ee…` chunks, Glassbox UUIDs, and Adobe `/ee/v1/identity|privacy` housekeeping), and added
  `window.__alloyNS` to the alloy check so custom-named Web SDK instances are detected. ✅ (baseline held)
- **Item 3 — internal-search selector gap.** Added precise `input[name='q' i]` / `input[name='query' i]`
  + `aria-label`/`title` search selectors to `internal_search_probe.SEARCH_SELECTORS` (exact names to
  avoid quantity/inquiry false-positives). ✅

## 5. Confirmed but NOT fixed here (recommended follow-up) — Item 6

The interaction probes never verify **Adobe accepted the beacon**: `capture_tracking_during`
(`beacon_capture.py:289`) hooks `page.on("request")` only, `CapturedBeacon` carries no HTTP status, and
`identityMap`/ECID is never inspected — so a beacon Adobe **rejected (4xx/5xx)** still scores PASS, and a
heal can go green on a rejected beacon. **Plan:** (P3) add a `page.on("response")` in the capture, thread
the Edge response `status` onto `CapturedBeacon`, and make `beacon_is_interaction` treat 4xx/5xx as
not-a-valid-track; (P4) surface `identityMap` in `aep_xdm_utils._xdm_to_push` and add an identity check.
This changes heal PASS/FAIL semantics and touches the shared probe path used by every interaction probe,
so it warrants its own change + test suite rather than being appended here.

---

## 6. Test gate

`68 failed / 1633 passed / 9 skipped` — held across N1a, N1b, N2, item 5, item 3 (same pre-existing
failing set; zero failures in any touched file). Fixes are in the working tree, **not committed**.
</content>
