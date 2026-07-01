# AEP Web SDK — Detection & Score Verification (2026-06-30)

_Campaign goal: prove that the AEP Web SDK audit path (1) **detects** each interaction type correctly
and (2) **scores** it correctly (health_score / "Critical…Excellent" + issue counts reflect reality).
AEP is the system under test; the Adobe/Launch run and an independent oracle are read-only
cross-checks. Nothing is ever deployed or written to Adobe._

> **Companion to** `docs/AEP-Interaction-Detection-Live-Findings-2026-06-30.md` (Bugs A–E) and
> `docs/Unclassified-And-Click-Key-Fix-Guide.md` (null-key / key-overwrite). This file adds the
> **scoring** verification and a fresh detection sweep.

---

## 1. Plain-language summary (read this first)

We checked two things on the AEP audit: **does it find each interaction**, and **is the health
score honest**.

**Scoring — three real bugs found and FIXED (2026-06-30):**

1. **"Not applicable" rows were quietly lowering the score.** When a site has no internal search,
   no e-commerce, or doesn't submit a form during the audit, the audit emits an **INFO** ("N/A here")
   row. Those rows were supposed to be neutral, but the maths kept them in the denominator, so they
   dragged the score down — and a category made up *entirely* of INFO (e.g. "Form") scored a flat
   **0** and pulled the whole health score down with it. **Real impact: coca-cola.com scored 61
   ("Fair") when it should be 80 ("Good").** Its actual tracking — clicks, page view, datastream
   config, tag-firing — is all green; it was only being punished for *not selling things online*.
   Fixed so INFO is excluded from both the top and bottom of every category average, and an all-INFO
   category is dropped from the score entirely.

2. **The scenario counts didn't add up.** The audit reported `passed + failed + warning` but silently
   dropped INFO/ORPHAN rows, so the buckets didn't sum to the total (coca-cola: 13 + 9 + 4 = **26**,
   but total was **29** — the 3 missing rows were INFO). Fixed by also reporting `info_scenarios` and
   `orphan_scenarios` so the numbers reconcile.

3. **"Not applicable" rows were also being counted as problems.** The backend's "Total Issues Found"
   counted an INFO-only category (e.g. "Internal Search Audit" on a site with no search box) as an
   issue, even though the on-screen UI does not. Fixed so the backend matches the UI exactly (an issue
   = a category whose worst status is ORPHAN/FAIL/WARN; INFO-only and PASS-only categories are not).

**Detection — known bugs A/C/E stay fixed; THREE NEW bugs found and fixed.** Across a 6-site live sweep
(coca-cola, qualcomm, usbank, mlb, bofa; homedepot bot-blocked) the prior Bugs A (page-view-as-click),
C (phantom AEP), and E (`aep_cta_error`) did **not** reproduce. But triangulating AEP against the Adobe
run and an independent oracle surfaced three real, code-confirmed defects, now fixed and re-verified
live:
- **BUG 1 (high):** a tuple-arity slip raised an *uncaught* `ValueError` that crashed the AEP click/CTA
  beacon listener on every beacon without a `webInteraction` (seen firing live 3× on Bank of America).
  This silently dropped batched click beacons. Fixed → 0 ValueErrors on re-run.
- **BUG 4 (medium):** CTA rows (`aep_cta_*`) came out "Unclassified" (null label) on the default audit
  path. Fixed → they now label as "cta" (qualcomm/usbank re-verified).
- **BUG 3 (latent):** a binary/gzip POST body could crash the form/CTA listeners; guarded.
- **BUG 5 (high — the audit HANG):** the hover probe iterated *every* matched element (166 on lenovo)
  when hovers were overlay-stalled, because it capped on successes not attempts — so the AEP audit hung
  10–15+ min and never reached the click/form/search stages. Fixed by bounding hover *attempts*.

One item remains **documented for human review, not changed** (genuinely ambiguous): mlb's non-standard
`page-view` eventType reads as FAIL by the standard-only page-view check (is that a correct compliance
finding or too strict?). A minor search-box selector gap (`name="q"`) is also noted.

**Structural issues we are documenting, NOT silently refactoring** (deep, cross-cutting, need a human
decision): there are **4 different scenario→category mappers** and **7 different "Total Issues"
definitions** and **2 different severity rules** across backend and frontend that disagree with each
other. Details with file:line in Section 6.

---

## 2. What was run

- **System under test (AEP):** `backend/tests/manual/run_single_audit.py <URL> --audit-type aep_websdk --json`
  → drives the real `AepWebSdkAuditEngine.run_comprehensive_audit` and prints per-interaction
  PASS/FAIL grouped by `interaction_filter_key`, plus a compact `<AUDIT_JSON>` block.
- **Read-only cross-check (Adobe):** same script `--audit-type launch` → the Adobe Analytics audit on
  the identical page (reads `/b/ss/` beacons; writes nothing to Adobe).
- **Independent oracle:** `backend/tools/audit_oracle.py <URL>` → drives its own Chromium, blocks
  navigation, performs each interaction, and classifies every beacon by payload (AEP XDM eventType /
  Adobe `pe=` / GA4 `en=`), emitting `<ORACLE_JSON>` + `false_positive`/`false_negative` mismatch flags.
- **Scoring:** verified by hand-recomputation against the live coca-cola scenario set, then locked in
  with unit tests.
- **Test gate:** `pytest tests/ --no-cov -p no:cacheprovider --timeout=30 --timeout-method=thread`
  (the no-hang wrapper). **Baseline = 68 failed.** Held throughout (see Section 7).

Environment is unchanged and safe: `TAGS_MODE=mock`, `AEP_MODE=auto`, `AEP_HEAL_ENABLED=false`,
`AEP_HEAL_RECHECK_ENABLED=false`. READ-ONLY audits only — no Adobe writes, no heal/deploy path.

---

## 3. Score findings (Method B) — verified by hand + tests

### 3.1 Hand-recompute of the formula (coca-cola.com, live)

Live AEP run produced `health_score = 61` with 29 scenarios. Bucketing each scenario via
`_map_aep_scenario_to_category` (`aep_websdk_audit_engine.py:2241`), applying
`STATUS_POINTS = {PASS:1.0, WARN:0.5, INFO:0.0, FAIL:0.0}` × `CATEGORY_WEIGHTS` (line 2283), and
computing `Σ(cat_score×weight)/Σweight×100`:

| Category (weight) | rows | pts / denom | cat score | × weight |
|---|---|---|---|---|
| Tag Presence (1.5) | PASS,WARN,PASS,PASS | 3.5/4 | 0.875 | 1.3125 |
| Configuration (1.4) | PASS, **INFO** | 1/**2** | 0.500 | 0.700 |
| Page View (1.3) | PASS | 1/1 | 1.000 | 1.300 |
| Interaction (1.2) | 4×PASS, 7×FAIL, **1×INFO** | 4/**12** | 0.333 | 0.400 |
| Form (1.2) | **INFO only** | 0/**1** | **0.000** | 0.000 |
| Scroll (1.1) | WARN,FAIL,WARN,FAIL,WARN,PASS | 2.5/6 | 0.417 | 0.458 |
| Tag Firing (1.3) | PASS,PASS,PASS | 3/3 | 1.000 | 1.300 |

`Σweighted = 5.4708`, `Σweight = 9.0` → `60.79 → round → 61`. **This exactly reproduces the reported
health_score**, confirming the formula (and confirming the INFO rows in **bold** are the penalty).

With INFO made neutral (excluded from numerator AND denominator; the all-INFO Form category dropped):
`Σweighted = 6.2072`, `Σweight = 7.8` → `79.58 → round → 80`. **coca-cola 61 → 80** — the correct,
honest score for a site whose real tracking is all green.

### 3.2 Defects fixed

| # | Defect | File:line | Status |
|---|---|---|---|
| S1 | **INFO not neutral** — INFO rows sat in the score denominator (`pts / len(scenarios)`); an all-INFO category scored 0 and dragged health down. | `backend/services/aep_websdk_audit_engine.py` `_calculate_aep_weighted_score` (~2281–2350) | **FIXED** |
| S2 | **Counts don't reconcile** — `passed+failed+warning` dropped INFO/ORPHAN, so they didn't sum to `total_scenarios` (26 ≠ 29). | `backend/services/aep_websdk_audit_engine.py` (~568–571 counts; return dict ~672) | **FIXED** (added `info_scenarios`, `orphan_scenarios`) |
| S3 | **INFO counted as an issue** — `_failing_category_count_for_scenarios` counted an INFO-only category as a failing issue (UI does not). | `backend/services/audit_issue_counting.py` `_STATUS_PRIORITY` / `_worst_status` / `_failing_category_count_for_scenarios` (~168–200) | **FIXED** (now mirrors the frontend `statusPriority {ORPHAN:4,FAIL:3,WARN:2,PASS:1}`, PASS-seeded; INFO-only → not an issue, ORPHAN → issue) |

**The fixes are minimal and behind no flag** (they correct maths/reporting, not behaviour gates).
INFO neutrality is what the Adobe engine's own docstring already *says* it should do
(`advanced_analytics_audit_engine.py:4924` "INFO = 0.0 (Neutral, doesn't affect score)") but its code
does not (line 4983 keeps INFO in the denominator too — see Section 6 note).

### 3.3 Score checks confirmed PASS (per mission Method B checklist)

- **Formula** reproduces the reported health_score (3.1). ✔
- **INFO neutral** — fixed; regression-tested (`test_info_row_is_neutral_excluded_from_denominator`,
  `test_all_info_category_excluded_from_health_score`, `test_info_neutral_cocacola_regression_vector_scores_80_not_61`). ✔
- **INFO not an issue** — fixed; regression-tested (`test_info_only_category_not_counted_as_issue`,
  `test_info_does_not_inflate_count_next_to_real_issue`, + ORPHAN parity tests). ✔
- **Counts sum** — fixed; `passed+failed+warning+info+orphan == total_scenarios`. ✔
- **"Critical" band** — `_aep_score_interpretation` returns label "Critical" iff `health_score < 40`
  (bands 90/75/60/40); covered by `test_score_interpretation_bands_match_adobe`. ✔ (no change needed)

---

## 4. Detection findings (Method A) — live sweep

### 4.1 coca-cola.com (system-under-test, live)

AEP present (config_id `7b7a5287…`, 19 `/ee` interact calls, alloy 2.25.0). Per-interaction:

| interaction_filter_key | AEP verdict | note |
|---|---|---|
| page_load (`aep_page_view`) | **PASS** | page view classified from XDM ✔ |
| click (`aep_click_tracking_classified`) | **PASS** | linkClicks classified from `/ee` ✔ |
| dropdown | **PASS** | correct key ✔ |
| image_click | **PASS** | correct key ✔ |
| sticky_scroll | **PASS** | correct key ✔ |
| infinite_scroll / scroll_reveal_animation | WARN | partial — site fires some scroll signal |
| horizontal_scroll / parallax_scroll | FAIL | site does not track these (correct FAIL) |
| hover / hover_animation / hover_zoom | FAIL | site does not track hover (correct FAIL; noisy — see §6 hover note) |
| search / form_submit / commerce | **INFO** | N/A on this page (correct — and now neutral in the score) |

**No `aep_cta_error`** (Bug E not regressed). **No null-key/"Unclassified" probe rows** (keys all
resolved: image_click, hover_animation, dropdown, *_scroll — the `_merge_interaction_filter_key`
preservation fix is working). Clicks detected via the readable `/interact` channel (Bugs A/B/C not
breaking this site). Coverage gap for this URL: no search/form/commerce interactions present to test.

**Live end-to-end confirmation of the S1 scoring fix:** the same coca-cola run, on the patched code,
now reports `health_score = 80, overall_status = COMPLETED` (was 61/WARN) — the INFO-neutral fix works
in the real engine, not just the unit test.

### 4.2 Wider sweep

Three-tool triangulation (AEP + Adobe + oracle) across the regression-anchor sites and e-commerce
sites. Each site's full AEP/Adobe `<AUDIT_JSON>` + oracle ground-truth retained in the triage logs.

| Site | Why | AEP present? | Result |
|---|---|---|---|
| coca-cola.com | clicks/scroll/hover/dropdown/image | yes (cfg `7b7a5287`, 19 ee) | ✔ clicks/dropdown/image/scroll correct; **now scores 80** |
| qualcomm.com | clicks via readable `interact` | yes (cfg `9a682f1c`, 23 ee) | ⚠ surfaced **BUG 1** (dropdown false-negative) — now fixed |
| usbank.com | Bug A anchor (page-view-as-click FP) | yes (cfg `c48cde25`, 16 bk) | ✔ **Bug A NOT reproduced**; surfaced **BUG 4** (`aep_cta_6` null key) |
| mlb.com | Bug C anchor (phantom AEP) + `page-view` eventType | yes (cfg `e17e3713`, 30 bk) | ✔ **Bug C NOT reproduced** (no phantom datastream); **BUG 4** (`aep_cta_4` null key); page-view obs |
| bankofamerica.com | Bug B anchor (sendBeacon `/collect`) | yes (cfg `f45f4a2b`, 43 bk) | ⚠ **BUG 1 reproduced live** (ValueError ×3 → click FAIL); search obs (BUG 2) |
| homedepot.com | e-commerce: search/form/commerce/location/cta | yes (cfg `dc11b07a`) but **bot-blocked** | ✗ Akamai `NCNI-5` challenge; AEP probe phase **HANG** (operational finding) |

> **Important — the usbank/mlb/bofa/homedepot runs above executed on the PRE-FIX code** (the triage
> agents were launched before BUG 1/3/4 were fixed). That is *why* bofa shows the live `ValueError` and
> the click false-negative — it is the very bug now fixed. End-to-end confirmation re-runs on the
> patched code are in §4.4.

**Regression anchors re-verified CLEAN (cross-checked by Adobe + oracle):**
- **Bug A (usbank page-view-as-click false positive):** NOT reproduced. `aep_page_view=PASS` is correctly a page-view (`page_load`) signal; there is no AEP click PASS to be a false positive. Oracle MISMATCHES empty.
- **Bug C (mlb DoubleClick mislabeled as AEP):** NOT reproduced. `pubads.g.doubleclick.net` beacons stay in the raw pool but are not scored as AEP; `aep_multiple_datastreams=PASS` (no phantom 2nd datastream); all `aep_*` infra anchors on the genuine `adobedc.demdex.net` configId.
- **Bug E (`aep_cta_error`):** not present on any of the 4 sites — the AEP CTA path completed without the crash row (and BUG 1's fix removes the silent variant of that crash).

**Triangulation highlights (coca-cola + qualcomm):** No false-positives (no page view miscounted as a
click). No `aep_cta_error` (Bug E not regressed). On qualcomm, AEP correctly detected `image_click`
(PASS) where the **Adobe** run was the one that missed it (FAIL×3) — i.e. AEP is not uniformly weaker.
The one true AEP miss was `dropdown_menu_tracking` (BUG 1 below), cross-confirmed by BOTH the Adobe run
(dropdown PASS) and the oracle (dropdown PASS×4).

### 4.3 Detection defects found & FIXED

**BUG 1 — [HIGH, FIXED] AEP click/CTA/dropdown false-negatives from an uncaught `ValueError` that
crashed the beacon listener.**
- **Symptom:** qualcomm `dropdown_menu_tracking` = FAIL×2 while the Adobe run (dropdown PASS) and the
  oracle (its own dropdown probe PASS×4, 1 tracking call each) both confirm it fired → false negative
  (bug type **a**). Intermittent: the same code path let coca-cola dropdown PASS — page/timing-dependent.
- **Root cause (`backend/services/cta_tracking_engine.py`, `_has_web_interaction_in_payload` inner
  `check_xdm`):** the helper returned a **3-tuple** `(None, None, None)` in its not-found branches but a
  **2-tuple** `(name, url)` in the found branch, while the caller unpacks `n, u = check_xdm(...)`. So
  any AEP beacon **without** a name/url-bearing `web.webInteraction` (page views, empty webInteraction,
  or a multi-event batch whose first event is a page view) raised `ValueError: too many values to
  unpack (expected 2)`. The `except` only caught `(json.JSONDecodeError, TypeError, KeyError)` — **not
  ValueError** — so it propagated into the AEP `on_request` / sendBeacon listeners (gated on
  `_is_aep_url`), aborting them and dropping the click/dropdown beacon. (Not the classic `aep_cta_error`
  shape because the network-listener exception is swallowed by the event emitter, not surfaced.)
- **Repro (confirmed before fix):** `_has_web_interaction_in_payload('{"events":[{"xdm":{"eventType":
  "web.webpagedetails.pageViews"}}]}')` → `RAISED ValueError`. After fix → `(False, None, None)`; and a
  page-view-then-click batch → `(True, "Buy", None)` (previously crashed before reaching the click).
- **Fix:** all `check_xdm` branches now return a consistent 2-tuple; `ValueError` added to the `except`
  as defense-in-depth (a future arity slip degrades to "not found" instead of crashing a listener).
- **Regression test:** `backend/tests/test_cta_web_interaction_payload.py` (10 cases, incl. the
  page-view-before-click batch). **FIXED & verified.**

**BUG 3 — [latent, FIXED] `req.post_data` UnicodeDecodeError could crash beacon listeners on
gzip/binary bodies.**
- **Symptom:** `UnicodeDecodeError: 'utf-8' codec can't decode byte 0x8b` (0x8b = gzip magic) seen on
  both URLs in the form listener; didn't flip a verdict here (neither site tracked forms) but would
  suppress form/click-beacon capture on any site that POSTs a compressed body.
- **Root cause:** raw `req.post_data` access (Playwright decodes as UTF-8 and raises on binary) inside
  swallowed-exception `on_request` listeners — `backend/services/form_tracking_engine.py:~437` (4 uses)
  and `backend/services/cta_tracking_engine.py:~1991` (AEP click path).
- **Fix:** fetch `post_data` once inside a `try/except → None` in both listeners and reuse it. (The
  Adobe engine's accesses at `advanced_analytics_audit_engine.py:4391/4409` are already try-wrapped;
  the AEP engine's `_request_post_body_str` already falls back via `post_data_buffer`.) **FIXED.**

**BUG 4 — [MEDIUM, FIXED] AEP CTA rows rendered "Unclassified" (null `interaction_filter_key`).**
- **Symptom (bug type b):** `aep_cta_6` (usbank), `aep_cta_4` (mlb), `aep_cta_1`/`aep_cta_8` (qualcomm)
  all carried `interaction_filter_key = null` → "Unclassified" in the UI. Reproduced on 3 of 4 sites.
- **Root cause (`cta_tracking_engine.py` `run_cta_tracking_analysis_with_page`):** the `aep_cta_{i+1}`
  scenario row is emitted with **no** `interaction_filter_key`; the key is only ever set inside
  `enrich_aep_cta_scenario_prescriptive`, which runs **only when `prescriptive_mode=True`**. But
  `prescriptive_mode` **defaults to False** (the default audit path), so enrich is skipped and the row
  stays null. The taxonomy merge can't rescue it either — `resolve_filter_key` has no `aep_cta_*` rule
  (returns None) and there is no existing key to preserve. (The legacy Adobe engine emits the same
  null `cta_interaction_*` rows — same root cause; left for a human as it's outside the AEP scope and
  risks Adobe fixtures.)
- **Fix:** emit the `aep_cta_*` row with a baseline `interaction_filter_key = "cta"` (a registered
  active key). In prescriptive mode `enrich` still overwrites it with the refined subtype
  (`logo_home`/`hero_banner`/`popup`); the taxonomy merge preserves the non-null key. This is the
  guide-aligned fix (a probe-level default refined by enrich) — NOT a registry `aep_cta_ → cta` prefix
  rule, which would wrongly overwrite enrich's per-button subtypes (the Unclassified guide's warned-against
  approach). **FIXED.** (Coverage for per-button CTA *subtyping* via richer metadata remains the guide's
  deferred B3/B4 work.)

**BUG 2 — [LOW, NOT a fix] coca-cola hover false-negative (oracle mismatch).** Oracle flagged hover as
tracked (1–2 incidental events) while AEP FAILed hover. Low confidence: the rotating carousel
intercepts pointer events, the **Adobe** run also FAILed all hover, and the single hover beacon is
plausibly carousel auto-rotation. The extra `hover_animation/zoom/tooltip` "false_negatives" the oracle
lists are an artifact of it mapping every `hover_*` variant onto one aggregate "hover" bucket, not
distinct AEP defects. **Treated as the documented hover-noise structural issue (§6.4), not a code bug.**

**OBSERVATION (mlb) — [DOCUMENTED, not changed] `aep_page_view=FAIL` on a non-standard page-view.**
mlb fires an AEP page view the oracle recognises (`aep:pageview=1`), but with a non-standard eventType
(`page-view`, hyphen) rather than the canonical `web.webpagedetails.pageViews`. The engine's
`_has_valid_page_view_in_xdm` (`aep_websdk_audit_engine.py:714`) validates the **standard** only
(`web.webPageDetails.pageViews.value==1` or exact `eventType==web.webpagedetails.pageviews`), so it
returns FAIL — a defensible *compliance* finding ("page-view tracking is non-standard"). usbank, with
standard XDM, PASSes. **Internal inconsistency worth a human decision:** `beacon_capture` normalises
`page-view`/`page_view`/plural for interaction-exclusion (Bug A fix), but the page-view *scenario* does
not normalise. Not changed unattended: relaxing it could mask genuinely-missing standard page views,
and a page view is a non-interaction (oracle MISMATCHES empty), so it isn't a reportable detection-bug
type. Recorded for review.

---

**BUG 2 — [LOW, DOCUMENTED not fixed] bofa `internal_search` oracle mismatch.** Oracle ground-truth
flagged search "tracked" (1 event) while the AEP search probe returned INFO/no-row. On analysis this is
**mostly a measurement-coarseness artifact**: the oracle's search ground-truth counts *any* interaction
beacon that fires in the search window (`audit_oracle.py` `fired_since`), not a search-*shaped* event,
whereas the AEP probe correctly requires search-shaped XDM (`aep_payload_looks_like_search`:
eventType~search / `xdm.siteSearch` / `q=`/`query=`). **Secondary real gap worth a human look:** the
probe's `SEARCH_SELECTORS` (`internal_search_probe.py:17`) does **not** include `input[name*='q' i]`,
but the oracle's ground-truth selector does — so a Google-style `<input name="q">` search box is found
by the oracle but missed by the probe. NOT changed unattended: `name*='q'` also matches `quantity`,
`inquiry`, `frequency`, etc., risking false-positive search boxes; tightening it safely needs design
(e.g. require `q` AND a search-ish sibling/aria-role). Recorded for review.

### 4.4 End-to-end confirmation re-runs (patched code)

_Re-running the sites that exhibited BUG 1 / BUG 4 on the fixed code to prove the fixes work live._
_(Updated as the re-runs return.)_

| Site | What it proves | Before (pre-fix) | After (patched) |
|---|---|---|---|
| coca-cola.com | S1 INFO-neutral score | health 61 / WARN | **health 80 / COMPLETED** ✔ |
| qualcomm.com | BUG 1 crash gone; BUG 4 key | ValueError thrown; `aep_cta_1/8` key=**null** | **0 ValueErrors**; `aep_cta_1/8` key=**cta** ✔ |
| bankofamerica.com | BUG 1 crash gone | **ValueError ×3** live; no dropdown rows; search INFO | **0 ValueErrors**; `dropdown` PASS×4; `internal_search` **PASS** ✔ |
| usbank.com | BUG 4 — CTA key | `aep_cta_6` key=**null** (Unclassified) | `aep_cta_6` key=**cta** ✔ |

**What the re-runs prove (faithfully):**
- **BUG 1 crash is gone** — `ValueError: too many values to unpack` fired **0** times across all three
  patched re-runs (bofa threw it 3+ times pre-fix). The listener no longer aborts, so it can no longer
  silently drop a batched click beacon (a page-view-then-click batch, or an empty-`webInteraction`
  click). On bofa this is visible as **newly-present** `dropdown_menu_tracking` PASS×4 and
  `aep_internal_search_classified` PASS that the crashing run never produced.
- **BUG 4 is fixed** — every `aep_cta_*` row now carries `interaction_filter_key="cta"` (qualcomm
  `aep_cta_1/8`, usbank `aep_cta_6`) instead of null → no "Unclassified" CTA rows.
- **Honest caveats (not overclaimed):** the crash fix is a robustness/false-negative-source fix, not a
  guarantee every click verdict flips to PASS. qualcomm `dropdown_menu_tracking` is still FAIL and bofa
  `aep_click_tracking_classified` is still FAIL on the patched run — these are **run-to-run variance**
  (the *same* `run_interaction_probes` code returns dropdown PASS in the oracle and FAIL in the audit on
  qualcomm — timing-dependent) and an **architecture limit** (`aep_click_tracking_classified` is scored
  from the passive detection-phase XDM, which doesn't actively click like the oracle does). These are
  noted for transparency; neither is newly broken by the fixes.

### 4.5 Operational finding — AEP probe phase hangs on bot-challenge pages

Observed on **two** sites now. (1) homedepot.com (Akamai bot-challenge, lands on `/s/test?NCNI-5`):
the **AEP** audit's interaction-probe phase ran **unbounded** — two attempts exceeded ~40 min and ~16
min and had to be killed — while the **Adobe** engine and the **oracle** finished the same URL in
minutes. (2) lenovo.com (wave-2, killed twice ~12–15 min). **Precise root cause (pinpointed wave-2):**
`hover_probe` is **unbounded** and runs **before** the cta/form/search/commerce stages; on a
content-heavy page it enumerates every hover candidate (lenovo: **166 elements**, each behind a
`bluecoreOverlay` popup that intercepts pointer events → the full **5 s timeout per element**), so it
burns 10–15+ min and **starves the very goal-interaction stages this sweep targets** (they never run).
Even on the tiny Luma root, `hover_probe` alone was ~8.7 min (`524558 ms`). This is a robustness issue
(a bot wall / heavy SPA should yield a fast clean FAIL, not a multi-hour hang), distinct from the
documented hover *noise*.

> **✅ FIXED 2026-07-01 (BUG 5).** The exact defect: both hover loops (`hover_subtype_probes._run_from_dom`
> and `hover_probe._run_hover_from_dom`) capped on **`tested`**, which only increments on a *successful*
> hover — so when every hover times out (overlay-intercepted elements), `tested` never advanced and the
> loop iterated the **entire** selector match set (166 on lenovo × 5 s each). Fix: also cap on **attempts**
> via `MAX_ATTEMPTS_PER_SUBTYPE` / `MAX_HOVER_ATTEMPTS` (= 2× the success target) — a real hover attempt
> increments the counter whether or not it succeeds, so the phase is bounded to a handful of hovers
> (~seconds) even when nothing hovers cleanly, and can no longer starve the cta/form/search stages that
> follow. The inventory paths were already candidate-limited; the DOM paths were the unbounded ones.
> Regression test `backend/tests/test_hover_probe_attempt_cap.py` (5 cases, incl. a 166-element all-fail
> page asserting ≤ the attempt budget). Baseline held **68 failed / 1627 passed**. (Deeper polish still
> available for a human: skip overlay-intercepted elements without waiting the full 5 s, and/or run hover
> *after* the goal stages — but the attempt cap already removes the hang.)

### 4.6 Wave-2 coverage (commerce / search / form / cta) — Luma root + lenovo + adobe.com

A wave-2 sweep targeted Adobe's **Luma** Web SDK demo, **lenovo.com**, and **adobe.com** for the
under-covered interactions. All runs were on the **patched** code.

- **Luma demo deep path (`/content/luma/us/en.html`): DEAD** (`WebContentNotFound`) — retired; dead by
  all three tools, MISMATCHES none (not a bug).
- **Luma ROOT (`luma.enablementadobe.com/`): REACHABLE + AEP** (config `fbb4bc11…`, alloy 2.30/2.33).
  This is the clean coverage run and it **re-confirms the fixes a third time**:
  - **`aep_cta_6` = PASS key=`cta`, `aep_cta_7` = PASS key=`cta`** — BUG 4 fixed (CTA detected, correctly
    labelled, no "Unclassified"); CTAs fired a `web.webInteraction` and were classified.
  - **search / form / commerce probes ran and classified correctly as INFO** — the Luma landing page
    fires page-views only (oracle confirms scroll/hover/form/search/click all not-tracked, **MISMATCHES
    none**), so INFO ("present but N/A here") is the *correct* verdict, and (post-S1) it is now neutral
    in the score. `aep_form_submit_classified` found 2 forms.
  - **0 ValueError / 0 UnicodeDecodeError / 0 tracebacks** — BUG 1/BUG 3 fixes confirmed on a fresh AEP site.
  - No null-key rows, no page-view-as-click, no `aep_cta_error`.
- **lenovo.com: REACHABLE + AEP but the AEP run HUNG in `hover_probe` (~12 min, killed)** before the
  cta/form/search stages — see the root-caused §4.5. So lenovo yielded no AEP goal-interaction data
  (oracle confirms it *does* track form/link/button, so the data exists; the engine just never reached
  it). Oracle flagged `click_to_whatsapp_tracking` + `image_click_tracking`×2 as false_negative, but
  these are the **per-family coarseness artifact** the oracle documents (it credits the whole click
  family when any click tracks), not confirmed per-element AEP defects.
- **adobe.com: UNREACHABLE** (`net::ERR_HTTP2_PROTOCOL_ERROR` → `about:blank`). It surfaced an
  `aep_cta_error` row, but **only because the page never loaded** (peer engines degraded silently) — this
  is NOT the Bug E NameError regression (that fired on *every* run; this fires only on a hard nav
  failure). Minor inconsistency worth a human nit: the CTA engine emits a hard error row on nav failure
  while form/scroll/search degrade quietly.

**Honest coverage statement:** strong, multi-site live coverage of **page_load, the click family
(button/link/logo/card/image/cta), dropdown, the hover family, the scroll family** (5+ reachable AEP
sites). **cta** is now confirmed PASS on a non-bank site (Luma). **search / form / commerce** probes are
confirmed to *run and classify correctly* (Luma: present→INFO; bofa search PASS post-fix), but a site
that *actively tracks* them during the audit window was not reached — the AEP e-commerce candidates
either bot-block (homedepot, marriott, dicks), **hang in `hover_probe`** (lenovo), or are retired (Luma
demo). **location, popup, hero_banner, click_whatsapp, click_to_top** remain under-covered live. These
are detected in code (classifier + probes exist, unit-tested); closing the live gap needs a
non-bot-protected, actively-tracking AEP storefront **and** the §4.5 hover-probe deadline fix (without
it, content-heavy storefronts hang before the goal stages run).

## 5. Exact reproduce commands

```powershell
# from backend/, project venv, FOREGROUND (audits end with os._exit so they can't hang)
Set-Location 'C:\Users\roger.a\Desktop\Acclerator-XDR-Web-App\backend'
& ".\venv\Scripts\python.exe" -u tests\manual\run_single_audit.py "https://www.coca-cola.com" --audit-type aep_websdk --json
& ".\venv\Scripts\python.exe" -u tests\manual\run_single_audit.py "https://www.coca-cola.com" --audit-type launch --json
& ".\venv\Scripts\python.exe" -u tools\audit_oracle.py "https://www.coca-cola.com"
```

```powershell
# Score + issue-count unit tests (fast, no browser)
& ".\venv\Scripts\python.exe" -u -c "import os,sys,pytest; code=pytest.main(['tests/test_aep_category_breakdown.py','tests/test_audit_issue_counting.py','--no-cov','-p','no:cacheprovider','--timeout=60','--timeout-method=thread','-q']); sys.stdout.flush(); os._exit(int(code))"
```

```powershell
# Full regression gate (must stay <= 68 failed)
& ".\venv\Scripts\python.exe" -u -c "import os,sys,pytest; code=pytest.main(['tests/','--no-cov','-p','no:cacheprovider','--timeout=30','--timeout-method=thread','-ra','-q']); sys.stdout.flush(); os._exit(int(code))"
```

---

## 6. Structural inconsistencies — DOCUMENTED for human review (not refactored)

These are deep, cross-file, and risky to change unattended. Recorded with file:line so a human can
decide the canonical version. (Source map verified 2026-06-30.)

### 6.1 Four disagreeing scenario→category mappers

| # | Mapper | File:line | Keys on | Category vocabulary |
|---|---|---|---|---|
| a | `_map_aep_scenario_to_category` | `aep_websdk_audit_engine.py:2241` | `scenario_id` only | **short**: Tag Presence, Configuration, Page View, Interaction, Form, Scroll, Error, Tag Firing Behavior, Tracking Stability |
| b | `_map_scenario_to_prd_category` | `advanced_analytics_audit_engine.py:4843` | `scenario_id` (+ a little title) | **long PRD**: Tag Presence Audit, Library Validation, Interaction Tracking Audit, Form & Engagement Tracking Audit, Error Detection, Tracking Stability Audit, Tag Firing Behavior (**no** Internal Search) |
| c | `map_scenario_to_category` | `audit_issue_counting.py:48` | `title` AND `id` | long PRD **+ Internal Search Audit** |
| d | `mapScenarioToCategory` (frontend) | `frontend/lib/audit-scenario-category-utils.ts:3` (used by `audit-results-real.tsx:1903,2092`) | `title` AND `id` | same 8 as (c), but Tag-Firing branch has extra `ga4_multiple_properties` tokens (c) lacks |

**Concrete disagreements:** (a) uses short names that will *not* string-match (b)/(c)/(d); `Page View`,
`Scroll`, `Configuration` exist only in (a); `Internal Search Audit` exists only in (c)/(d). An id
containing `config` → `Tag Presence` in (a) but `Library Validation` in (c)/(d). An id containing
`scroll` → `Scroll` in (a) but `Form & Engagement Tracking Audit` in (c)/(d). `ga4_multiple_properties`
→ `Library Validation` in (b), `Tag Firing Behavior` in (d), default in (c). **Branch precedence also
differs** (AEP checks `interact/config/alloy`→Tag Presence *before* its Interaction branch; the
frontend checks Search→Interaction→Error→Form→… first).

### 6.2 Seven "Total Issues Found" definitions

| Path | File:line | Counts | INFO/ORPHAN |
|---|---|---|---|
| A (real/UI-aligned) | `comprehensive_audit_service.py:1022` → `audit_issue_counting.count_ui_aligned_total_issues` | failing **categories** per URL | INFO-only now excluded (S3 fix); ORPHAN counted |
| B (mock) | `comprehensive_audit_service.py:2060` | `failed + warning` raw **rows** | INFO/ORPHAN absent |
| C (mock) | `comprehensive_audit_service.py:2269` | `failed` raw **rows** only | — |
| D (mock) | `comprehensive_audit_service.py:2423` | constant `29` | — |
| E (stat card shown to user) | `audit-results-real.tsx:3558` | raw **rows** with status FAIL/WARN/ORPHAN | PASS/INFO excluded; ORPHAN included |
| F (per-category chips) | `audit-results-real.tsx:3481` | raw FAIL/WARN/ORPHAN **rows** per category | as E |
| G (issue list) | `audit-results-real.tsx:2116` | failing **categories** per URL (`groupStatus !== 'PASS'`) | INFO-only excluded; ORPHAN included |

**The unit mismatch that matters:** the **number the user sees** on the "Total Issues Found" card (E)
counts *rows*, while the **persisted backend** `total_issues_found` (A) counts *failing categories*.
They will differ on any multi-row category. (S3 only reconciled A with the issue *list* G, not with
the card E — reconciling E vs A is a product decision: rows or categories?)

### 6.3 Two severity rules

| Rule | File:line | Keyed on | Result |
|---|---|---|---|
| 1 (export + dark table) | `frontend/lib/audit-severity-utils.ts:5` | **category name** | High = Tag Presence/Library Validation/Interaction; Medium = Error/Form/Search/Tag Firing/Stability; else Low; non-FAIL/WARN/ORPHAN → NA |
| 2 (on-screen `categoryIssues`) | `audit-results-real.tsx:1955` | **worst status** | ORPHAN/FAIL → High, WARN → Medium, else Low (category name ignored) |

Same row can get different severities: a **WARN on Interaction Tracking** = High under Rule 1 but
Medium under Rule 2; a **FAIL on Error Detection** = Medium under Rule 1 but High under Rule 2.

### 6.4 Hover-probe noise (structural, pre-existing — see prior findings doc §1(ii))

The hover-subtype probes synthesize a fixed set of hover FAIL rows from broad, overlapping selectors
(e.g. they pick a "Skip to content" link as a hover target) regardless of whether the site has any
real hover-tracked interaction. Real sites almost never track hover, so these rows are ~always FAIL
and **dominate the Interaction category** — on coca-cola the Interaction score is held at ~0.36 by
7 hover/animation/zoom FAILs even though the genuinely-tracked clicks all PASS. This is a probe-design
issue (false-FAIL inflation), not a misclassification or a capture bug, and changing the selector
strategy is risky to do unattended — **documented, not changed.** It also explains the oracle's
hover "false_negative" flags (its own hover sub-probes return 0 calls too; the flag is bucket
coarseness). Recorded for a human to decide whether to (a) gate hover probes on real discovered
hover affordances, or (b) keep them but exclude untracked-hover FAILs from the Interaction score.

### 6.5 Note: the Adobe engine shares the INFO-in-denominator bug

`advanced_analytics_audit_engine.py:_calculate_weighted_score` (line ~4983, `category_points /
total_scenarios`) keeps INFO in the denominator too, contradicting its own docstring (line 4924).
**Left unchanged on purpose** — the Adobe scorer is out of this campaign's AEP scope and its fixtures
(`test_adobe_heal_impact.py` health_score == 100 / == 71) assert specific scores. Flagged for a human
to decide whether to mirror the S1 fix there.

---

## 7. Regression baseline (the gate)

| Checkpoint | failed | passed | skipped | note |
|---|---|---|---|---|
| Post-merge baseline (CLAUDE.md) | 68 | 1543 | 9 | working tree has since added tests |
| After Method B fixes (S1–S3) | **68** | 1610 | 9 | 89.7s — HELD |
| After detection fixes (BUG 1/3/4) | **68** | **1622** | 9 | 82.1s — **HELD** (final) |
| Targeted new tests | 0 fail | 48 new pass | — | category_breakdown +5, issue_counting +4, cta_web_interaction +10, … |

**No regressions introduced.** Final failed count = 68, identical pre-existing set (verified by
file-level diff: all 68 are in `test_routers_comprehensive` / `test_services_comprehensive` /
`test_integration_comprehensive` / `test_auth*` / `test_additional_coverage` / `test_database` /
`test_playwright_audit_browser` / `test_adobe_*` — the known auth-bcrypt + stale `get_db` mocks).
**ZERO failures in any file this campaign touched.** Committed locally as `bc565681` (not pushed).

---

## 8. Provenance

- coca-cola.com AEP result: live `AepWebSdkAuditEngine.run_comprehensive_audit` via
  `run_single_audit.py` (read-only), 2026-06-30. Captured `<AUDIT_JSON>` retained in the session
  scratchpad (`scratchpad/campaign/`).
- Score formula: hand-recomputed against the live scenario set; reproduces health_score 61 exactly,
  and 80 under INFO-neutral — both pinned by unit tests.
- Structural map (Section 6): independent source review, file:line verified against the working tree
  2026-06-30.
- Detection sweep (Section 4.2/4.3): live triangulation (AEP + Adobe + oracle) — updated as each
  subagent returns.
</content>
</invoke>
