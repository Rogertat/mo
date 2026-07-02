# Interaction-Detection Accuracy — Bug, Fix & Live-URL Verification

_Started 2026-06-30. Living document: updated each verify→fix→verify round. Driven by a request to
harden the audit's interaction detection and prove it against many live sites._

## The problem (proven on Luma)

The audit's interaction probes decide **PASS/FAIL** by counting tracking beacons during an
interaction (`beacon_capture.is_tracking_request` → `CaptureResult.tracking_count` →
`build_probe_scenario`: `PASS if tracking_count > 0`). The counter matches on the **request URL
only**. But Adobe Web SDK (alloy) sends **both** page-views and link-clicks to the **same**
`/ee/v1/interact` endpoint. So when a click navigates, the destination page's **page-view** beacon
is counted as if the click were tracked → **false PASS**.

**Evidence (https://luma.enablementadobe.com/, 2026-06-30):** with navigation blocked, 28 real link
clicks + all buttons + scroll + hover produced **0** interaction events; only `web.webPageDetails.
pageView` ever fired. Luma's Adobe Launch library contains **no** click/scroll/submit/hover rules.
Yet the count-based probe reported clicks/image-clicks as PASS (it counted navigation page-views).

## The fix (round 1)

Make the counter **event-type aware** for AEP `/ee` beacons — exclude beacons whose XDM `eventType`
is *only* a page view (`web.webpagedetails.pageView`) from the interaction count. Mirrors the
existing `count_aep_search_hits_during` precedent. Adobe Analytics (`/b/ss/`), GA4, and unparseable
AEP beacons are **never** suppressed (conservative — no new false negatives).

- `services/interaction_probes/beacon_capture.py`: add `aep_event_types()`, `beacon_is_interaction()`,
  and `CaptureResult.interaction_count`.
- `services/interaction_probes/prescriptive_probe.py`: legacy branch uses `capture.interaction_count`.

## Status

| Round | What | Result |
|---|---|---|
| 1 | Event-type-aware counting (`interaction_count`, exclude AEP page-views) | ✅ baseline held 68 failed / 1384 passed |
| 2 | Oracle harness caught a residual false-positive on Luma: alloy fires **unparseable / event-less `/ee` calls** (identity, consent, sendBeacon page-view flush) that round-1 still counted. Hardened to **positive-ID** (count only a parsed non-page-view eventType). | ✅ Luma `image_click` now FAIL, **MISMATCHES: none**; 10 unit tests pass; **baseline held 68 / 1384** |
| 3 | Fan-out oracle across 8 live URLs (AEP, AEP+AA, GA4, no-analytics, SPA, bot-blocked) | ✅ found a **reproduced GA4 false-positive** on a GA4-only store (`aep_hover_tracking` PASSed off a stray GA4 ping) |
| 4 | Generalize the counter to **all three stacks** (AA `pe=`, GA4 `en≠page_view`, query+POST body) + tests | ✅ GA4 false-positive gone; AA real-event detection preserved (wknd `image_click` still PASS); **baseline held 68 / 1389**; 15 unit tests pass |
| 5 | Adversarial code review (agent) found 3 more same-class leaks → hardened | ✅ see below; **baseline held 68 / 1393**; 19 unit tests pass; jajuma + Luma re-verified `MISMATCHES: none` |

### Round 5 — review-driven hardening (same navigation-false-pass class, other event names)
An independent review caught that the round-4 exclusion sets were too narrow:
- **GA4 `user_engagement`** fires on `visibilitychange`/`pagehide` — i.e. exactly when a probed click
  navigates — so it would re-open the false-pass. Added `user_engagement`, `session_start`,
  `first_visit` to `GA4_NON_INTERACTION_EVENTS` (kept `scroll`/named clicks — those are real).
- **GA4 batched POST bodies are CRLF-delimited**; the `en=` regex captured a trailing `\r`
  (`page_view\r` ≠ `page_view`), defeating exclusion for last-on-line events. Fixed capture+boundary
  classes to include `\r`.
- **AEP `decisioning.propositionDisplay` / `propositionFetch`** (Target/AJO offers) auto-fire on page
  load → would false-pass a click landing on a personalized page. Added to the AEP non-interaction set.

**Loop converged** — after round 5, no remaining product false-positive/negative across the tested
sites; the only residual oracle "mismatch" is a known harness artifact (see below).

## The oracle harness (verification tool)

[`backend/tools/audit_oracle.py`](../backend/tools/audit_oracle.py) (see `backend/tools/README.md`) —
for any URL(s) it runs, **independently of the code under test**:
1. **Ground truth** (payload-level, navigation blocked via `preventDefault` so clicks can't escape):
   perform each interaction, classify every beacon by reading the payload — AEP XDM `eventType`,
   Adobe Analytics `pe=` param, GA4 `en=` param — and decide "tracked" only if a **non-page-view**
   event fired.
2. **Project probes** (post-fix): runs the real `run_interaction_probes` + internal-search +
   hover-subtype probes and reads each PASS/FAIL.
3. **Mismatch flags**: `false_positive` (probe PASS, ground truth not-tracked) /
   `false_negative` (probe FAIL, ground truth tracked).

### Verified result — https://luma.enablementadobe.com/ (after rounds 1+2)
- Stack: AEP Web SDK. Ground truth: **only page-views fire** — every interaction `tracked=false`.
- Project probes: all interaction probes **FAIL** (correct). **Mismatches: none.** (Pre-fix this same
  site false-positived `image_click_tracking`.)

## Bugs found & fixed (catalog)

| # | Bug | Stack | Found by | Fix | Verified |
|---|---|---|---|---|---|
| 1 | Navigation **page-view** counted as click tracking | AEP `/ee` | Luma manual | exclude `web.webPageDetails.pageView` from `interaction_count` | Luma: `image_click` PASS→FAIL |
| 2 | **Unparseable / event-less** `/ee` calls (identity, consent, sendBeacon flush) counted | AEP `/ee` | oracle on Luma | require **positive** non-page-view eventType | Luma: MISMATCHES → none |
| 3 | Stray GA4 **page-view / background ping** during a hover window false-passes the probe | GA4 | oracle on jajuma demo | count GA4 only on a readable `en != page_view` (query+body) | jajuma: `aep_hover` PASS→FAIL, MISMATCHES → none |
| 4 | AA **page-view** (`s.t()`) would count as interaction (latent, same class) | Adobe Analytics `/b/ss/` | code review of #1–3 | count AA only when `pe=`/`pev2` present (query+body) | wknd: real AA link events still PASS (no false-neg) |

| 5 | GA4 **`user_engagement`** (fires on pagehide during navigation) counted | GA4 | code review | add to `GA4_NON_INTERACTION_EVENTS` | unit test |
| 6 | GA4 CRLF batch: `en=` regex captured trailing `\r` → `page_view` mis-scored | GA4 | code review | add `\r` to capture+boundary classes | unit test |
| 7 | AEP **`decisioning.propositionDisplay/Fetch`** (Target/AJO, page-load) counted | AEP `/ee` | code review | add to `AEP_NON_INTERACTION_EVENT_TYPES` | unit test |

All seven are the **same root cause**: PASS/FAIL counted *any* tracking request by URL, but every stack
sends page-views and auto-fired housekeeping calls to the *same* endpoints as interaction events. Fix =
**positive identification per stack** in `beacon_capture.beacon_is_interaction` (count only a beacon we
can read as a real, non-page-view, non-housekeeping event).

### Documented residual tradeoffs (reviewed, accepted)
- **AA virtual page-views as interaction tracking:** sites that track a click/route-change as an extra
  `s.t()` page view (no `pe=`) now read as not-an-interaction. Correct for navigation page-views;
  a deliberate positive-ID tradeoff for the rare virtual-pageview-as-tracking case.
- **Unreadable POST bodies (sendBeacon Blob):** if a real interaction beacon is flushed with a body
  Playwright can't return as text, it isn't counted (residual false-negative). Modern alloy/gtag use
  `fetch(keepalive)` (readable), so low likelihood.
- **Loose `/ee` path match** is inherited from `is_tracking_request` (pre-existing); low impact.

## Live-URL verification (round 4 — final)

| URL | Stack (observed) | Ground truth | Project probes | Mismatch |
|---|---|---|---|---|
| luma.enablementadobe.com | AEP | page-views only | all interaction probes FAIL ✅ | none |
| wknd.site | AEP + Adobe Analytics | link clicks tracked (AA `pe=`) | `image_click` PASS ✅ | 1 harness artifact* |
| demo.extension.jajuma.de | GA4 only | no interaction events | all FAIL ✅ (was false-PASS pre-fix) | none |
| luma-demo.scandipwa.com | none (SPA) | nothing tracked | all FAIL ✅ | none |
| enhancedecommerce.appspot.com | GA4 | no readable interaction events | all FAIL ✅ | none |
| example.com | none | nothing | all FAIL ✅ | none |
| info.cern.ch | none | nothing | all FAIL ✅ | none |
| www.adobe.com | — | unreachable (Akamai bot block) | n/a | n/a — graceful |

\* **Harness artifact, not a product bug:** the oracle maps the whole click-family to one boolean
(`link_click.tracked OR button_click.tracked`), so on wknd it asserts "dropdown tracked" from evidence
that *some other* link fired an AA beacon. The `dropdown_menu_tracking` probe correctly found 0 beacons
on the dropdown element itself. This is a limitation of the verification harness's per-family ground
truth, not of the audit. (Left as-is; documented.)

## Files changed
- `backend/services/interaction_probes/beacon_capture.py` — stack-aware `beacon_is_interaction`,
  `aep_event_types`, `_adobe_analytics_is_interaction`, `_ga4_is_interaction`, `CaptureResult.interaction_count`.
- `backend/services/interaction_probes/prescriptive_probe.py` — legacy branch uses `interaction_count`.
- `backend/tests/test_beacon_interaction_count.py` — 19 unit tests (AEP/AA/GA4 page-view, housekeeping
  and interaction beacons, CRLF batches, POST-body params).
- Verification harness: `backend/tools/audit_oracle.py` (+ `backend/tools/README.md`) — run it against
  any URL(s) to re-check interaction detection or catch a regression (exit code 1 on any mismatch).

## Test baseline
Held at **68 failed / 1393 passed / 9 skipped** after every round (was 68 / 1384 before the net new
tests). `tracking_count` is unchanged; only the new `interaction_count` drives interaction PASS/FAIL,
and only the legacy probe path was switched to it — the prescriptive contract-comparator path is untouched.

## Conclusion
The interaction detector no longer mistakes a page-view (or background ping) fired during an interaction
for interaction tracking, across **AEP, Adobe Analytics, and GA4**. Verified on 8 live sites spanning all
relevant stacks plus no-analytics controls and a bot-blocked site. Loop converged: no remaining product
false-positives/negatives; baseline unmoved.

### Possible follow-ups (not required)
- Refine the oracle's click-family ground truth to be per-element (removes the one harness artifact).
- Extend GA4 `en` parsing if a site uses a non-standard transport the body regex misses (none seen).
- Apply the same positive-ID idea to `count_tracking_during` callers that aren't interaction probes,
  if any are later found to need it (internal search already uses an AEP-aware counter).

(Live-URL verification table + further gaps appended below as rounds complete.)
