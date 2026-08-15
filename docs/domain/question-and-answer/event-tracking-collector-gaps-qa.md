# Q&A — Closing Event Collector & Tracking Collector gaps

**Updated:** 2026-08-07  
**Full plan:** [`docs/v2/EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md`](../../v2/EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md)  
**Soak / harden:** [`docs/v2/COLLECTOR_MATRIX_SOAK.md`](../../v2/COLLECTOR_MATRIX_SOAK.md)  
**File change log:** [`docs/v2/COLLECTOR_IMPLEMENTATION_FILE_LOG.md`](../../v2/COLLECTOR_IMPLEMENTATION_FILE_LOG.md)

---

## Q1. Are all four collectors present today?

| Collector | Launch | AEP | GTM |
|-----------|--------|-----|-----|
| DOM | Yes | Yes | Yes |
| Event | Present (passive DOM timeline) | Present | Present |
| Tracking | Present (DL/`_satellite` + CDP push wrap) | Present (alloy wrap + network) | Present (`dataLayer` + CDP push wrap) |
| Network | Yes | Yes | Yes |

---

## Q2. How do we close Event Collector for all 3 platforms and 71 interactions?

Add one **passive DOM event buffer** (`click`, `change`, `scroll`, hover/pointer, `submit`, …) installed on Playwright and CDP.

- Probes already open an **evidence window** per control action.
- Event Collector records native events inside that window.
- **No per-key Event Collector** — all 71 keys inherit it automatically.
- Category table only defines *which* DOM events we expect (click vs scroll vs input…).

Same hook for Launch, AEP, and GTM.

---

## Q3. How do we close Tracking Collector?

| Work item | Why |
|-----------|-----|
| Wrap `alloy(...)` / `__alloyNS` | AEP call-site proof (today network-only) |
| CDP push wrap for `adobeDataLayer` / `dataLayer` / `_satellite.track` | Match Playwright `data_layer_hook.py` |
| Unified drain API | Probes + CDP share one TrackingCapture shape |

Platform primary signals stay:

- Launch → ACDL / `_satellite` + `/b/ss/`
- AEP → alloy sendEvent + `/ee`
- GTM → dataLayer + `/g/collect`

---

## Q4. Do we register `adobeDataLayer.addEventListener`?

**No.** Audit observes pushes via our hooks only (same rule as ACDL heal plan). Avoid side effects on Launch rules.

---

## Q5. Do we need 71 × 3 separate implementations?

**No.** Collectors are catalog-agnostic. Blueprints/comparators still decide PASS/FAIL per `(interaction_filter_key, platform)`.

---

## Q6. Implementation order?

1. Tracking (alloy + CDP push wrap) — **done 2026-08-07**  
2. Event (DOM buffer) — **done 2026-08-07**  
3. Correlate E+T+N in logs/ui_details — **done 2026-08-07**  
4. Soak full interaction scope on all 3 platforms — **done 2026-08-07** (offline CI + live checklist)

See plan §7–§9 and [`COLLECTOR_MATRIX_SOAK.md`](../../v2/COLLECTOR_MATRIX_SOAK.md).

---

## Q7. What did Phase 1 ship?

| Piece | Location |
|-------|----------|
| Alloy call-site hook | `backend/core/audit/alloy_hook.py` → `__xdrAuditAlloyCalls` |
| Unified drain | `backend/core/audit/collectors/tracking_collector.py` |
| Playwright install | `audit_browser.py` (`AUDIT_ALLOY_HOOK=1` default) |
| CDP push wrap + alloy | `cdp_slice/runtime.install_hooks` (same DL script as Playwright) |
| Evidence attach | CDP multi-map → `evidence_window.tracking`; Playwright → `CaptureResult.alloy_calls` |

Network PASS/FAIL unchanged — Tracking is complementary call-site proof.

---

## Q8. What did Phase 2 ship?

| Piece | Location |
|-------|----------|
| DOM event hook | `backend/core/audit/event_hook.py` → `__xdrAuditDomEvents` |
| Unified drain + category map | `backend/core/audit/collectors/event_collector.py` |
| Playwright install | `audit_browser.py` (`AUDIT_EVENT_COLLECTOR=1` default) |
| CDP install + drain | `runtime.install_hooks` / `drain_event_capture` |
| Evidence attach | CDP → `evidence_window.events`; Playwright → `CaptureResult.dom_events` |

Miss reasons: `dom_event_missing`, `dom_event_unobservable`, `dom_event_mismatch`. Feedback keys are observe-only (no Event miss).

---

## Q9. What did Phase 3 ship?

| Piece | Location |
|-------|----------|
| E+T+N correlate | `backend/core/audit/collectors/evidence_correlate.py` |
| Evidence attach | `evidence_window.correlation` (+ `collector_correlation` on CDP rows) |
| ui_details suffix | `collectors: E=… T=… N=…` (idempotent; does not change PASS/FAIL) |
| Soft hints only | `collector_gap_hints` e.g. `tracking_without_beacon` (not heal gap_code) |
| Details log | Per interaction: `EVENT_TIMELINE` / `TRACKING_CALLS` / `NETWORK_BEACONS` |

---

## Q10. What did Phase 4 ship?

| Piece | Location |
|-------|----------|
| Offline 71×3 soak tests | `backend/tests/test_collector_matrix_soak.py` |
| Hardening + live checklist | `docs/v2/COLLECTOR_MATRIX_SOAK.md` |
| CDP gesture exclusions | Confirmed: `pinch_zoom`, `pull_to_refresh`, `long_press` (67 active) |
| Feedback observe-only | Empty Event expected set; no Event miss |
| ACDL cross-link | `ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md` §3.3 → collector plan |

**Capability (all 3 platforms):** DOM / Event / Tracking / Network = **Present**.

---

## Q11. How is interaction metadata captured and shown in logs?

| Piece | Location |
|-------|----------|
| Canonical stamp + log formatter | `backend/core/interaction/metadata_log.py` |
| CDP scenario stamp | `_finalize_cdp_element_metadata` / `_build_scenario` (every scored key, including INFO not-on-page) |
| CDP inventory stamp | `build_cdp_inventory_item` + `_append_inventory_item(..., platform_id=)` |
| Detail log display | `detection_logger.build_page_interaction_rollup_lines` — `--- METADATA ---` beside each discovered + scored interaction; compact `meta:` line under UI INTERACTIONS |

Same block shape for GTM, Adobe Launch, and AEP:

```
--- METADATA ---
  key=button_click category=click platform=aep_websdk present=yes
  label="Sign up" tag=BUTTON
  selector=#signup
  href=-
  id=- aria_label=- placement_id=-
  section=- action=click mapped_keys=- uid=- engine=nodriver_cdp
```

Does not change Network PASS/FAIL.

**Full sample catalog (all registry keys — UI + log):** [`docs/v2/INTERACTION_UI_METADATA_SAMPLES.md`](../../v2/INTERACTION_UI_METADATA_SAMPLES.md)  
**Short Q&A:** [`interaction-ui-metadata-samples-qa.md`](./interaction-ui-metadata-samples-qa.md)