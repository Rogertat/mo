# AEP Detection — Issues Found in Live Testing (2026-07-02)

_Purpose: the team is about to remove the mock codes and go live. Before that, the detection
engine was tested read-only against one controlled dummy site and real production sites. This file
documents every issue found, with evidence and fix pointers, so it can be worked down one by one.
Written 2026-07-02 (evening session). Anchor on SYMBOLS, not line numbers._

> **UPDATE (same session): Issues 1 and 2 are FIXED and re-verified live** on vasopot home+shop,
> ibm.com, and a new site (adobe.com — which surfaced new Issue 5). +7 regression tests
> (`tests/test_aep_interaction_detection_fixes.py`); full suite still exactly at the 68-failure
> baseline (`backend/pytest-after-detection-bugfixes.txt`). Re-test evidence files:
> `audit-verify-vasopot-FIXED-…`, `audit-verify-vasopot-shop-FIXED-…`, `audit-verify-ibm-FIXED-…`,
> `audit-verify-adobe-…` (all `-2026-07-02.txt`, in `backend/`). Still open: Issue 3's remaining
> checklist items, Issue 4 (perf), Issue 5 (unreachable pages get a misleading score).

**How it was tested (read-only, no Adobe writes):**

```powershell
Set-Location <repo>\backend
& ".\venv\Scripts\python.exe" -u tests\manual\run_single_audit.py "<url>" --json
```

| Run | Evidence file (in `backend/`) | Result |
|---|---|---|
| vasopotweb.netlify.app (home) | `audit-verify-vasopot-2026-07-02.txt` | health 62 WARN — 42 rows: 13 pass / 16 fail / 13 warn |
| vasopotweb.netlify.app/shop.html | `audit-verify-vasopot-shop-2026-07-02.txt` | health 62 WARN — near-identical to home (that itself is a symptom, see Issue 2) |
| www.ibm.com | `audit-verify-ibm-run2-2026-07-02.txt` | health 71 WARN — 24 rows: 10 pass / 10 fail / 4 warn |
| www.intel.com | `audit-verify-intel-run2-2026-07-02.txt` (partial) | killed at 10-min cap mid-run (see Issue 4) |

Ground truth for vasopot (the user's own dummy site with deliberate issues): **W** wishlist button
sends no click event; **ADD TO CART** fires `linkClicks` with empty fields; **HOME** fires twice
per click; plus relative hrefs and JS-nav links.

---

## Issue 1 — ✅ FIXED: network beacon capture is crashing on every site (shadowed import)

> **FIXED 2026-07-02 (same session):** removed the function-local re-import inside the sendBeacon
> fallback block of `_detect_aep_websdk` (module-level import already covers it) and left a NOTE
> comment so it doesn't come back. Regression test:
> `TestBeaconCaptureNotShadowed` asserts the name is not bound locally in
> `_detect_aep_websdk.__code__`. Re-verified live: **0 NameErrors** on vasopot home (was 92),
> vasopot shop (was 68), ibm.com (was 1,147), adobe.com. Knock-on wins on vasopot:
> `aep_config_id` WARN→PASS, all four page_load rows PASS, new infra rows
> (`aep_ee_interact_active`, `aep_ee_events_present`, `aep_multiple_datastreams`) now emit.

**What happens:** the Playwright request/response handlers that capture Adobe Edge beacons crash
with `NameError: cannot access free variable 'is_aep_tracking_url'` on **every network request**
during the early page lifecycle. Counted per run: vasopot home **92**, vasopot shop **68**,
ibm.com **1,147**, intel.com **453 (partial run)**. This is on every site, every run.

**Root cause (a Python scoping gotcha):** in `services/aep_websdk_audit_engine.py`,
`_detect_aep_websdk` defines the closures `handle_request` / `handle_response` and attaches them
with `self.page.on(...)`. Much later in the **same function**, the sendBeacon page-view fallback
block does a **local** `from services.aep_xdm_utils import is_aep_tracking_url`. A local import
makes the name a local variable of `_detect_aep_websdk` for the *whole* function body, shadowing
the module-level import at the top of the file — so every handler invocation that fires **before**
that fallback line executes reads an unbound local and raises `NameError`. (And the fallback is
gated on `if not page_view_evidence:` — which is always true precisely *because* the handlers are
dead — a self-sustaining failure.)

**Why nobody noticed:** detection partially self-heals through the in-page `sendBeacon` capture
hook (`services/audit_sendbeacon_hook`), so `aep_page_view` / `aep_interact_ee` still PASS. But the
primary network-level capture path is dead for the whole page-load window, which silently degrades
everything that reads request/response lists (Edge-receipt validation, request-derived rows, the
beacon-capture audit step — see Issue 3).

**Fix:** delete the redundant local import inside the fallback block — the module-level
`from services.aep_xdm_utils import is_aep_tracking_url` (top of file) already covers it.
One-line fix. Grep the file for any other local re-imports of the same name while there.

**Regression guard to add:** a test that attaches `handle_request` via a real
`_detect_aep_websdk` call (or refactors handlers to module level) and asserts no `NameError` when a
request event fires before the page-view check runs.

---

## Issue 2 — ✅ FIXED: the audit contaminates its own page — early search probe navigates away, then every later stage audits the wrong page

> **FIXED 2026-07-02 (same session), via fix direction 1:** `_detect_aep_websdk` now captures
> `landed_url` right after the initial navigation settles, and after the nudge block
> (`_try_click_interactions` + `try_internal_search`) restores the page when it drifted
> (`_audit_page_urls_equivalent` — new module-level helper; fragment/trailing-slash tolerant,
> query changes like `?search=test` count as drift). A 2 s flush wait runs before the restore so
> the nudges' beacons are still captured. Duplicate detection is safe: its window is 1 s.
> Regression tests: `TestAuditPageUrlsEquivalent` (covers the exact vasopot and ibm drift URLs).
> Re-verified live: vasopot home logged
> `interaction nudges navigated to …shop.html?search=test; restoring …/` and produced
> **card_click rows for the first time (W button = FAIL)**, `aep_duplicate_events` false-PASS →
> **WARN (duplicates now seen)**, 42→53 rows; ibm.com restored to `https://www.ibm.com/in-en` and
> CTA coverage went **1 → 11 rows** (24→45 total); vasopot home and shop now produce properly
> different reports and both end on the requested page.

**What happens:** during presence detection (inside `_detect_aep_websdk`, before the interaction
pipeline runs), the engine "encourages" `/ee` events by calling `_try_click_interactions(page)` and
then `try_internal_search(page)` (`services/interaction_probes/internal_search_probe.py`), which
types **"test"** into the site search and presses **Enter**. On any site whose search is a GET
form / URL navigation — which is most sites — this **navigates the tab**. The engine never returns
to the original URL, so discovery, CTA tracking, form tracking, scroll, hover, and probes all run
against the **search results page**, not the page the user asked to audit.

**Evidence:**

- **vasopot (home run):** page_load step recorded `Requested URL did not match landed URL`,
  `final_url = https://vasopotweb.netlify.app/shop.html?search=test`. The discovery summary for the
  *homepage* audit contains elements that only exist on shop.html (`input#shop-search`,
  `button#shop-reset`, the sidebar filters). Searching "test" matches zero products, so the product
  grid rendered **empty**.
- **ibm.com:** `final_url = https://www.ibm.com/search?lang=en&cc=in&q=test`. The entire CTA stage
  produced **one** CTA row (`hero_banner`, WARN) for the IBM **homepage** — because it was actually
  looking at IBM's search results page.
- **Independent render check:** a plain headless-Chromium load of both vasopot pages (script:
  scratchpad `check_vasopot_render.py`) renders **8 product cards, 8 W buttons, 8 ADD TO CART
  buttons (20 buttons total)** on each page. The audit's button collector found **3**.

**Consequence on the dummy site:** the audit **completely missed all three deliberate headline
issues** (W → no click event; ADD TO CART → missing fields; HOME → duplicate fire), because the
product cards never existed on the page state it audited. The per-page reports for home and shop
came back near-identical — both were actually auditing `shop.html?search=test`.

**Fix direction (pick one):**
1. After the presence-detection interaction block, navigate back:
   `await self.page.goto(original_url)` (+ settle wait) before the interaction pipeline starts. Simplest.
2. Run the presence-phase search nudge in a **separate page/tab** of the same context.
3. Drop the early search nudge entirely — the pipeline already has a proper `internal_search`
   stage that deliberately runs **last** (see the PERF stage order) precisely because search
   navigates. The early nudge duplicates it destructively.

Note `_try_click_interactions` runs in the same early block and can navigate too (vasopot's
JS-nav links are a deliberate trap for exactly this) — whatever fix is chosen must cover both.

**Regression guard to add:** after `_detect_aep_websdk`'s interaction block, assert
`page.url` equals (or was restored to) the requested URL before the pipeline stages run; plus a
fixture page whose search form navigates.

---

## Issue 3 — false/contradictory results to re-verify after Issues 1–2 are fixed (PARTIALLY RESOLVED)

These were believed to be *consequences* of Issues 1–2. Post-fix re-test outcomes:

- ✅ **`aep_duplicate_events` false PASS on vasopot** — RESOLVED: now **WARN** (duplicates
  detected) with capture healthy. Was a consequence of Issue 1.
- ✅ **beacon_capture step "No AEP requests captured"** — RESOLVED: capture is healthy; page_load
  rows all PASS on vasopot post-fix.
- ❓ **`internal_search_tracking` FAIL on ibm.com** — still FAIL post-fix. Needs its own look:
  either IBM's search event shape isn't matched, or it's a true finding. No longer explainable by
  Issues 1–2.
- ⚠️ **Blanket CTA WARNs — still open.** Post-fix vasopot still returns WARN for most
  logo/text-link/hero rows (expected FAILs for the deliberate missing-field/duplicate traps come
  back WARN). This is the known-open Ctrl+click / JS-nav-link verification strategy. Also note the
  per-page CTA cap (12) means the shop page's 8 product cards weren't all probed (no card_click
  rows on shop; home run got them). Needs its own pass.
- **`aep_form_start_tracking` FAIL on vasopot** — unchanged post-fix; treat as a plausible true
  positive (site doesn't track form starts) unless the friend's site says otherwise.

---

## Issue 4 — runtime/performance observations (not blockers, worth knowing)

- **intel.com did not finish within 10 minutes** and was killed at the cap. Real enterprise pages
  can push the audit past acceptable interactive wait times.
- **vasopot's CTA stage took 178 s for 12 CTAs (~15 s per click)** vs ibm's 51 s — the
  click-verification path appears to pay a long navigation-recovery penalty per JS-nav/relative-href
  link. Same neighborhood as the Ctrl+click open item in Issue 3.
- Full stage timings are in the PERF log line of each evidence file.

---

## Issue 5 — NEW (found on adobe.com): an unreachable / bot-blocked page gets a real-looking failing score instead of "cannot audit"

**What happens:** adobe.com refuses automated browsers (`net::ERR_HTTP2_PROTOCOL_ERROR` on
navigation; final page state `about:blank`). The audit still scored the blank page: **health 34
(FAIL), 7 rows**, including `aep_page_view: FAIL`, `aep_interact_ee: FAIL` and an
`aep_cta_error: FAIL` row (the CTA path crashed on the blank page — the runner's "Bug E" loud
flag). Evidence: `backend/audit-verify-adobe-2026-07-02.txt`.

**Why it matters for go-live:** a user (or the auto-heal flow) can't distinguish "this site's
tracking is broken" from "we never saw the site". Findings from a page that never loaded must not
feed a heal plan.

**Fix direction:** when the initial `goto` fails / lands on `about:blank`, short-circuit to a
distinct "site unreachable / bot-blocked — audit not performed" result (the runner already prints
that hint when `scenario_results` is empty; the engine should produce that state itself instead of
scoring). Separately, the CTA path should skip (not crash → `aep_cta_error`) on a blank page.

---

## Issue 6 — NEW (user's truist.com run): audit-type mismatch is not surfaced — a Web SDK site audited down the Launch/Analytics path yields misleading reasons and fixes

**What happened:** the user ran a single-page, click-scope audit of `https://truist.com/` with
`audit_type=launch`. Result: 7/7 findings "Dark Data", diagnostic score 0/100, gaps like
`missing_datalayer`, and Technical Fix steps recommending `adobeDataLayer.push(...)` + "Publish the
Launch library / AppMeasurement build".

**Independently verified reality (headless click-through, 2026-07-02):** truist.com is a **pure AEP
Web SDK site**: `alloy` + `_satellite` present, `s`/`AppMeasurement` **undefined**,
`adobeDataLayer` **does not exist at all**, and all Adobe traffic goes to the first-party CNAME
**`edge.truist.com/ee/ind1/v1/(interact|collect)`** (12+ Edge calls on load — which the *audit's own
detection log even printed*: "Adobe Analytics beacons (/b/ss/): 0 · Adobe WebSDK calls (Edge): 12").
Clicking the same elements the audit clicked: phone link → one Edge `collect` beacon; product cards
→ navigation + destination-page Edge calls (`decisioning.propositionTrigger` / `3pt_data_send`);
**no readable dedicated click event** (no `web.webinteraction.linkClicks`) was observed.

**So:** the *substance* of the verdict ("no dedicated click tracking") is plausibly right, but:
1. The audit measured a Web SDK site with Analytics-path yardsticks (`/b/ss/` beacons, an
   adobeDataLayer that cannot exist there) — right verdict for partially wrong reasons, and the
   `collect`-beacon activity around clicks was never evaluated.
2. The recommended fixes (data-layer snippet + AppMeasurement build) **do not apply to this site's
   stack** — the correct remedy on a Web SDK site is a Launch rule with a Web SDK `sendEvent`
   action (exactly what the AEP heal recipes deploy).

**Fix direction:** the quick scan / detection phase already knows the stack (0 AA beacons, 12 Edge
calls). When `audit_type=launch` but detection sees Web-SDK-only traffic, either (a) auto-route to
the `aep_websdk` engine, or at minimum (b) badge the results: "This site uses AEP Web SDK — re-run
with the AEP audit type; Launch/Analytics findings and fixes may not apply." The same guard in
reverse (AEP audit on an AppMeasurement-only site) is cheap to add at the same time.

---

## Remaining work (updated after the fixes)

1. ✅ ~~Issue 1~~ — fixed + regression-tested; capture path healthy on all 4 test pages.
2. ✅ ~~Issue 2~~ — fixed + regression-tested; drift detected and restored on vasopot + ibm.
3. **Issue 3 leftovers:** CTA WARN-vs-FAIL verification strategy (Ctrl+click / JS-nav links) and
   the per-page CTA cap skipping product cards; ibm `internal_search_tracking` FAIL needs a look.
4. **Issue 5:** unreachable/bot-blocked pages must return "cannot audit", not a score; CTA path
   must not crash on a blank page.
5. **Issue 4:** perf — intel.com exceeded 10 min; ~15 s navigation-recovery per JS-nav click.
6. Re-baseline note: with the fixes, vasopot home = health 71 / 53 rows, shop = 71 / 50 rows,
   ibm = 71 / 45 rows. Use these as the new comparison points for future detection changes —
   **prefer real production sites for validation; vasopot is an irregular stress-test site, not a
   benchmark.**

_All testing was read-only; no Adobe API writes were made. Runs used the modified working tree on
`feature/r_ui` as of 2026-07-02 evening (post interaction-detection-fix campaign, unpushed)._
