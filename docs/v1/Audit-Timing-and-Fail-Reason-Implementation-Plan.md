# Audit Speed + Exact Fail Reasons — Implementation Plan

**Platforms:** Adobe Launch · GTM/GA4 · AEP Web SDK  
**Goal:** Reduce whole-audit wall time **without narrowing scope or skipping present interactions**, and surface **exact failure reasons** when tracking is missing.  
**Rule:** Fix only the listed impacted locations. Do not change discovery, interaction scope, candidate planning, or unrelated engines.

---

## Constraints (non-negotiable)

| Must keep | Must not change |
|---|---|
| Every **present** interaction is still probed | Do **not** narrow `interaction_scope` |
| Interactions **absent** on the page stay out of Tracking Events (discovery-driven) | Do **not** reduce planned CTA/form/search candidates |
| FAIL still means FAIL when no valid tracking | Do **not** raise settle waits as a “fix” for missing beacons |
| Exact reason on every FAIL | Do **not** rewrite shared pipeline presets / scope runners |

---

## Problem summary (from production logs)

| Issue | Symptom | Root cause area |
|---|---|---|
| Fixed post-click idle | Launch/AEP always `sleep(3)` even after beacon arrived | CTA engines |
| Pathological hangs | formAbandon / search / image_click 60–286s then FAIL | Form / search / probes |
| Opaque FAIL | Launch often only `tracking: NONE` | Miss-reason reporting |
| GTM largely OK for CTA wait | Adaptive poll already exists | Prefer reuse, not rewrite |

---

## Impacted areas map (surgical)

### Shared (touch only if phase needs it)

| Area | Path | What lives here |
|---|---|---|
| Adaptive probe capture | `backend/core/interaction/probes/beacon_capture.py` | `capture_tracking_during`, `quiesce_tracking_traffic` (already adaptive drain for AEP probes) |
| Form phases (Launch + AEP) | `backend/core/interaction/form_engine.py` | `WINDOW_SECS = 7.0`, per-phase `sleep(WINDOW_SECS)` ~L835 |
| Search action | `backend/core/interaction/probes/internal_search_probe.py` | `wait_for_timeout(2000)` after Enter ~L76; platform scoring branches |
| Hover | `backend/core/interaction/probes/hover_probe.py`, `hover_subtype_probes.py` | `hover(timeout=5000)`; attempt caps already exist |
| Prescriptive settle | `backend/core/interaction/probes/prescriptive_probe.py` | Launch/GTM settle 1.5s; AEP `AEP_SETTLE_SECONDS=4` + quiesce |

### Launch-specific

| Area | Path | Symbol / lines (approx) |
|---|---|---|
| CTA post-click wait | `backend/core/interaction/cta_engine.py` | `run_launch_cta_tracking_with_page` ~L2131–2172 (`sleep(3)`); parallel `worker` ~L1649 |
| CTA scenario FAIL text | same | `_generate_cta_scenarios` ~L3819–3830 |
| Detection log | same | `interaction_attempt(... tracking=...)` ~L2230–2235 |
| Engine entry | `backend/core/audit/engines/launch.py` | `_run_cta_tracking_analysis` → shared page CTA |

### GTM-specific

| Area | Path | Symbol / lines (approx) |
|---|---|---|
| CTA adaptive wait (**reference**) | `backend/core/audit/engines/launch.py` | GTM CTA loop ~L3604–3693 |
| CTA timing knobs | `backend/core/browser/audit_browser.py` | `CtaAuditTiming` / `get_cta_audit_timing` ~L94–108 |
| CTA FAIL scenarios | `engines/launch.py` | `gtm_cta_tracking_missing` / `_delayed_collect` / `_unknown_event` ~L3945+ |
| Form wait | `backend/core/platform/gtm/form_audit.py` | `FORM_GA4_WAIT_MS=10000`, `gtm_wait_for_ga4` ~L92–97 |
| Form scenarios | same + `engines/launch.py` `_run_gtm_form_checks` | Phase FAIL: “No GA4 {event} detected” |

### AEP-specific

| Area | Path | Symbol / lines (approx) |
|---|---|---|
| CTA post-click wait | `backend/core/interaction/cta_engine.py` | `run_cta_tracking_analysis_with_page` — `BUTTON_CLICK_WINDOW_SECS=3.0` ~L2742–2743, `sleep` ~L3257 |
| CTA miss reason (**reference**) | `backend/util/aep_xdm_utils.py` (re-export `aep_websdk/xdm_utils`) | `describe_aep_cta_miss_reason` ~L219–243 |
| CTA uses miss reason | `cta_engine.py` | ~L3275–3354 |
| Engine entry | `backend/core/audit/engines/aep.py` | `_run_cta_tracking_analysis` ~L1947–1961 |
| Forms | shared `form_engine.py` via `aep.py` `_run_form_tracking_analysis` | Same 7s × phases + abandon |

### Out of scope for this plan

- Discovery collectors / classification  
- `interaction_scope` / pipeline preset enablement  
- Candidate caps (`AUDIT_MAX_SCOPED_CTA_CLICKS`) — would skip present interactions  
- Unrelated heal / deploy / Excel export copy (except wiring new reason codes if export keys are required later)

---

## Design principles

1. **Early-exit ≠ skip.** Still attempt every planned interaction; only stop waiting once evidence exists or max wait hits.
2. **Max wait defaults match today** (Launch/AEP CTA max ≈ 3s) so accuracy stays equivalent for late/no beacons.
3. **Reuse existing patterns:**
   - Wait style → GTM CTA adaptive poll (`get_cta_audit_timing`)
   - Miss taxonomy → AEP `describe_aep_cta_miss_reason`
4. **Platform isolation:** shared helper OK; Launch / GTM / AEP scoring predicates stay separate (`/b/ss/` vs GA4 vs Edge XDM).
5. **FAIL reasons are machine + human readable** (`reason_code` + message) in scenario `details` / `evidence` / detection log.

---

## Shared helper (small, used by phases)

Introduce **one** shared wait utility (new file preferred to avoid circular imports):

**Suggested path:** `backend/core/interaction/probes/tracking_wait.py`

```text
wait_until_tracking(
    predicate: Callable[[], bool],
    *,
    max_seconds: float,
    step_seconds: float = 0.2,
    min_seconds: float = 0.0,
) -> WaitResult  # {timed_out, elapsed_s, satisfied}
```

- Polls until `predicate()` is true or `max_seconds` elapsed.
- Optional `min_seconds` for tiny settle before first check.
- **No platform imports** inside the helper — callers supply predicates.

Optional hard wrapper:

```text
async with attempt_deadline(max_seconds): ...
```

Used only around click+settle+restore / form phase / search action — not around whole page audits.

---

# Phase 0 — Baseline & contracts

**Goal:** Lock acceptance criteria before code changes.

### Work

1. Document current per-click waits:
   - Launch CTA: fixed 3s (+ restore/popup sleeps)
   - AEP CTA: fixed 3s (`BUTTON_CLICK_WINDOW_SECS`)
   - GTM CTA: adaptive (already)
2. Capture sample FAIL payloads for Launch (`tracking: NONE`), GTM (`gtm_cta_tracking_missing`), AEP (`describe_aep_cta_miss_reason`).
3. Define reason-code enum (cross-platform vocabulary; platform messages differ):

| `reason_code` | Meaning |
|---|---|
| `click_failed` | Playwright could not complete click / timeout / covered |
| `no_tracking_request` | Zero platform tracking requests in window |
| `tracking_not_interaction` | Request(s) present but not interaction proof (page-view only, wrong pe, no linkClicks, etc.) |
| `tracking_wrong_shape` | Interaction-ish call but wrong name/type/link_type |
| `navigated_before_capture` | Navigation/restore may have truncated window |
| `popup_blocked` | Overlay intercepted |
| `attempt_timeout` | Hit hard attempt deadline (fail-fast) |
| `probe_error` | Unexpected exception |

### Exit criteria

- Reason codes agreed for Launch + GTM + AEP UI/logs.
- Pytest stubs listed for each phase.
- No production code yet (or only the unused helper + unit tests).

### Impact

| Touch | Platforms |
|---|---|
| New helper + unit tests only | Shared |

---

# Phase 1 — Launch CTA adaptive wait (speed)

**Goal:** Replace fixed `asyncio.sleep(3)` after Launch CTA clicks with early-exit on first **qualifying** `/b/ss/` INTERACTION beacon; max wait remains 3s.

### Impacted locations ONLY

| File | Change |
|---|---|
| `backend/core/interaction/cta_engine.py` → `run_launch_cta_tracking_with_page` (~L2134) | Replace `await asyncio.sleep(3)` with `wait_until_tracking` over `interaction_calls` where `classification.kind == "INTERACTION"` and `check_link_tracking_in_payload` passes |
| Same file → parallel `worker` path (~L1649) | Same replacement if that path is still reachable |
| `backend/core/interaction/probes/tracking_wait.py` | Helper (if not added in Phase 0) |

### Do not touch

- GTM CTA loop in `engines/launch.py`
- AEP `BUTTON_CLICK_WINDOW_SECS` (Phase 2)
- Form / search / hover
- `plan_cta_clicks` / inventory resolution

### Behavior

```
click → poll every ~200ms →
  if qualifying link INTERACTION /b/ss/ → exit wait
  elif elapsed >= 3s → exit wait (same as today NONE/FAIL window)
→ restore / popup handling (unchanged) → score (unchanged predicates)
```

### Tests

- Unit: predicate satisfied at 0.3s ends wait early.
- Unit: never satisfied → waits full max (≈3s).
- Existing Launch CTA scenario tests still pass (status matrix unchanged).

### Exit criteria

- No fixed bare `sleep(3)` after Launch CTA click in the sequential path.
- Wall-clock savings when beacons arrive early; identical FAIL when none arrive within 3s.

---

# Phase 2 — AEP CTA adaptive wait (speed)

**Goal:** Same early-exit for AEP CTA fixed `BUTTON_CLICK_WINDOW_SECS` sleep.

### Impacted locations ONLY

| File | Change |
|---|---|
| `backend/core/interaction/cta_engine.py` → `run_cta_tracking_analysis_with_page` (~L3257) | Replace `await asyncio.sleep(BUTTON_CLICK_WINDOW_SECS)` with wait until first link-click XDM evidence in `captured` window (reuse existing `aep_post_data_is_link_click_evidence`) |
| Same file constants (~L2742–2743) | Keep `BUTTON_CLICK_WINDOW_SECS` as **max**; document as max, not fixed delay |

### Do not touch

- Launch CTA path (done in Phase 1)
- AEP quiesce in `beacon_capture` / prescriptive probes (already adaptive)
- Nav-restore absorb sleeps (`sleep(2.5)` after restore) — separate; optional later micro-phase only if measured

### Tests

- Early exit when link-click Edge hit appears.
- Timeout path still feeds `describe_aep_cta_miss_reason`.

### Exit criteria

- AEP CTA click loop no longer always burns full 3s when evidence already present.

---

# Phase 3 — Exact fail reasons (Launch + GTM gaps; AEP form/search)

**Goal:** Every FAIL carries `reason_code` + precise message. Do not change PASS/FAIL thresholds — only enrich explanation.

### 3A — Launch CTA miss reasons

| File | Change |
|---|---|
| New: `backend/core/platform/launch/miss_reason.py` (or under `core/interaction/`) | `describe_launch_cta_miss_reason(interaction_calls, *, click_error=None, timed_out=False) -> (reason_code, message)` |
| `cta_engine.py` detection log ~L2230–2235 | Emit code + message instead of bare `NONE` when possible |
| `cta_engine.py` `_generate_cta_scenarios` ~L3819–3830 | Put message into `details` / `evidence`; keep status logic |

**Launch classification rules (mirror AEP spirit):**

| Condition | `reason_code` | Message gist |
|---|---|---|
| Click exception / timeout | `click_failed` | Include Playwright error snippet |
| Zero `/b/ss/` in window | `no_tracking_request` | “No Adobe Analytics `/b/ss/` call in the click window.” |
| `/b/ss/` present, none INTERACTION / no pe=lnk_* | `tracking_not_interaction` | “Only page-view/non-link beacons; expected s.tl() lnk_o/lnk_d/lnk_e.” |
| INTERACTION but fail link check edge cases | `tracking_wrong_shape` | Detail pe/pev values |

### 3B — GTM CTA / form reason hardening

| File | Change |
|---|---|
| `engines/launch.py` GTM CTA FAIL branches ~L3945+ | Ensure each branch sets explicit `reason_code` on scenario (`missing` / `delayed_collect` / `unknown_event` already partially exist — standardize field name) |
| `platform/gtm/form_audit.py` `build_gtm_form_phase_scenario` | Add `reason_code=no_tracking_request` (or phase-specific) when GA4 event absent |

**Do not rewrite** GTM adaptive CTA wait — only reason fields.

### 3C — AEP form / search miss reasons

| File | Change |
|---|---|
| `form_engine.py` FAIL attempt logging ~L926+ | Attach `describe_*` style reason (zero Edge vs wrong event) using existing AEP hit parsers if available |
| `internal_search_probe.py` FAIL path ~L357–364 | Exact: no Edge / no search signal / click-fill failed |

CTA AEP already uses `describe_aep_cta_miss_reason` — leave scoring alone; only extend where form/search still say `NONE`.

### Tests

- Table-driven unit tests per reason_code for Launch helper (like `test_aep_cta_attribution.py`).
- Snapshot/scenario field asserts for GTM FAIL scenarios.

### Exit criteria

- Launch CTA FAIL never only “No tracking call fired” without distinguishing empty window vs page-view-only.
- Detection detail logs show reason text, not only `NONE`.

---

# Phase 4 — Hard attempt caps (fail-fast hangs; same interactions)

**Goal:** Present interactions still run; pathological attempts stop at a deadline and FAIL with `attempt_timeout` + underlying cause.

### Impacted locations ONLY

| File | Change | Suggested cap |
|---|---|---|
| `form_engine.py` phase loop ~L807–835 | After action, **adaptive wait** for first matching form beacon (max `WINDOW_SECS`), mid: early-exit; OR lower effective wait only when predicate can be checked. Wrap each phase in `attempt_deadline` (e.g. 20–25s absolute) | Max settle 7s (or early-exit); absolute phase ≤ ~20–25s |
| `platform/gtm/form_audit.py` `gtm_wait_for_ga4` | Early-exit when expected GA4 event seen; keep max ≤ `FORM_GA4_WAIT_MS` | Same idea as GTM CTA |
| `internal_search_probe.py` | Reduce dead `wait_for_timeout(2000)` after Enter **only if** capture wait follows; wrap whole search attempt ≤ ~15–20s | attempt_timeout |
| Launch/AEP CTA iteration | Optional `attempt_deadline` around click+settle+restore (e.g. 15–20s) to catch overlay hell — **still one attempt per planned CTA** | attempt_timeout |

### Do not touch

- Number of form phases / forms discovered  
- Number of planned CTAs  
- Hover attempt caps (already limited) unless logs show uncapped hangs

### Exit criteria

- No single form/search attempt can burn 60–286s.
- Timed-out attempts still emit a Tracking Event row when the control was present, with `reason_code=attempt_timeout`.

---

# Phase 5 — GTM form early-exit + Launch/AEP form early-exit polish

**Goal:** Finish form speed once miss reasons + caps exist.

### Impacted locations ONLY

| Platform | File | Change |
|---|---|---|
| GTM | `form_audit.py` `gtm_wait_for_ga4` | Poll GA4 hits; exit on expected event |
| Launch + AEP | `form_engine.py` | Wait on Adobe form events / `/b/ss/` or AEP Edge evidence per phase instead of blind `sleep(WINDOW_SECS)` |

### Exit criteria

- Form phases that fire quickly complete early.
- Phases with no tracking still wait up to max then FAIL with Phase 3 reasons.

---

# Phase 6 — Validation matrix & rollout

### Status (implemented 2026-07-15)

Phase 0–5 code is landed. This phase adds:
- Rollout env flags (`AUDIT_CTA_ADAPTIVE_WAIT` default ON; shared `AUDIT_ATTEMPT_MAX_SECS`)
- Contract pytest: `backend/tests/test_audit_timing_phase6_validation.py`
- Form Phase 5 polish: early-exit also on matching adobeDataLayer/dataLayer pushes

### Per-platform checklist

| Check | Launch | GTM | AEP |
|---|---|---|---|
| CTA early-exit when beacon early | Phase 1 | Already (verify unchanged) | Phase 2 |
| CTA FAIL exact reason | Phase 3A | Phase 3B | Existing + 3C gaps |
| Form fail-fast / early-exit | Phase 4–5 | Phase 4–5 | Phase 4–5 |
| Search attempt cap + reason | Phase 4 + 3C | Phase 4 | Phase 4 + 3C |
| Scope / skip unchanged | Verify | Verify | Verify |
| Absent interactions still omitted | Verify discovery emit | Verify | Verify |

### Suggested pytest / manual

| Suite | Focus |
|---|---|
| Unit | `tracking_wait`, miss-reason helpers, `test_audit_timing_phase6_validation` |
| Existing | Launch/AEP/GTM CTA scenario tests — statuses unchanged |
| Manual | XeraBank 1-page + 6-page Launch: wall clock ↓; FAIL reasons richer; interaction counts unchanged |

### Rollout

1. Feature flags / env:
   - `AUDIT_CTA_ADAPTIVE_WAIT=1` (default on; set `0` for fixed-sleep rollback)
   - `AUDIT_ATTEMPT_MAX_SECS=20` (shared fallback wall)
   - Optional: `AUDIT_CTA_ATTEMPT_MAX_SECS`, `AUDIT_SEARCH_ATTEMPT_MAX_SECS`, `AUDIT_FORM_PHASE_ATTEMPT_MAX_SECS`
2. Ship Launch Phase 1+3A first (highest pain on current logs).
3. Then AEP Phase 2.
4. Then shared form/search Phase 4–5.
5. GTM form early-exit last (CTA already adaptive).

---

## Phase dependency graph

```text
Phase 0  Baseline + shared wait helper
   │
   ├─► Phase 1  Launch CTA adaptive wait
   │      │
   │      └─► Phase 3A  Launch miss reasons
   │
   ├─► Phase 2  AEP CTA adaptive wait
   │      │
   │      └─► Phase 3C  AEP form/search reasons
   │
   ├─► Phase 3B  GTM reason field standardization
   │
   └─► Phase 4  Hard attempt caps (all platforms, shared files)
          │
          └─► Phase 5  Form early-exit polish
                 │
                 └─► Phase 6  Validation / rollout
```

---

## File touch summary (by platform)

### Launch

| Phase | Files |
|---|---|
| 1 | `cta_engine.py` (`run_launch_cta_tracking_with_page`, optional `worker`) |
| 3A | new Launch miss-reason helper; `cta_engine.py` scenario + detection log |
| 4–5 | `form_engine.py`, `internal_search_probe.py` (shared) |

### GTM

| Phase | Files |
|---|---|
| 3B | `engines/launch.py` (GTM CTA FAIL branches), `platform/gtm/form_audit.py` |
| 4–5 | `form_audit.py` `gtm_wait_for_ga4`; shared search probe |
| — | **Do not change** CTA adaptive wait unless bugs found |

### AEP

| Phase | Files |
|---|---|
| 2 | `cta_engine.py` (`run_cta_tracking_analysis_with_page`) |
| 3C | `form_engine.py`, `internal_search_probe.py` (reason enrichment) |
| 4–5 | same shared form/search files |
| — | Keep `describe_aep_cta_miss_reason` as CTA reference |

### Shared helper

| Phase | Files |
|---|---|
| 0–1 | `core/interaction/probes/tracking_wait.py` (+ unit tests) |

---

## Explicit non-goals

- Narrowing or smart-sampling interaction scope  
- Skipping “already tested” elements if that would omit Tracking Event detail (reuse evidence only if the same event row still appears with full details)  
- Changing heal recipes / deploy  
- Parallelism / browser-pool tuning (ops follow-up; not required for these code phases)

---

## Success metrics

| Metric | Target |
|---|---|
| Present interaction count probed | Unchanged vs baseline run |
| Launch/AEP CTA wait when beacon ≤0.5s | ≪ 3s wall per click |
| Max single form/search attempt | ≤ configured cap (~15–25s) |
| FAIL rows with empty/vague reason | → 0 for CTA (Launch + AEP + GTM) |
| PASS/FAIL verdicts on golden fixtures | Unchanged |

---

## Recommended implementation order (summary)

1. **Phase 0** — contracts + `tracking_wait` helper  
2. **Phase 1** — Launch CTA early-exit *(biggest Launch speed win)*  
3. **Phase 3A** — Launch exact fail reasons *(product requirement)*  
4. **Phase 2** — AEP CTA early-exit  
5. **Phase 4** — form/search attempt caps *(stops 5-minute hangs)*  
6. **Phase 3B/3C** — GTM + AEP form/search reason polish  
7. **Phase 5–6** — form early-exit + validation

---

*Document generated from timing analysis of Launch crawl logs (2026-07-15) and current backend call paths for Launch / GTM / AEP.*
