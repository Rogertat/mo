# Four-collector implementation — file change log

**Date:** 2026-08-07  
**Scope:** Event Collector + Tracking Collector gap close (Phases 0–4)  
**Plan:** [`EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md`](./EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md)  
**Soak:** [`COLLECTOR_MATRIX_SOAK.md`](./COLLECTOR_MATRIX_SOAK.md)  
**Q&A:** [`../domain/question-and-answer/event-tracking-collector-gaps-qa.md`](../domain/question-and-answer/event-tracking-collector-gaps-qa.md)

This log lists every file **created** or **updated** for the collector work so audits, reviews, and PR diffs can be traced without guessing.

---

## Phase 0 — Spec (docs only)

| Status | Path |
|--------|------|
| NEW | `docs/v2/EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md` |
| NEW | `docs/domain/question-and-answer/event-tracking-collector-gaps-qa.md` |

---

## Phase 1 — Tracking Collector

| Status | Path | What changed |
|--------|------|----------------|
| NEW | `backend/core/audit/alloy_hook.py` | `alloy` / `__alloyNS` call-site wrap → `__xdrAuditAlloyCalls` |
| NEW | `backend/core/audit/collectors/__init__.py` | Collectors package exports |
| NEW | `backend/core/audit/collectors/tracking_collector.py` | Unified Tracking mark/drain (Playwright + CDP) |
| UPDATED | `backend/core/browser/audit_browser.py` | Install alloy hook (`AUDIT_ALLOY_HOOK`) |
| UPDATED | `backend/core/audit/cdp_slice/runtime.py` | CDP DL push wrap + alloy in `install_hooks`; `drain_tracking_capture` |
| UPDATED | `backend/core/audit/cdp_slice/runner.py` | Multi-map mark/drain → `evidence_window.tracking` |
| UPDATED | `backend/core/interaction/probes/beacon_capture.py` | `CaptureResult.alloy_calls` / `tracking_capture` |
| UPDATED | `backend/core/interaction/cdp/evidence_window.py` | Optional `tracking=` on evidence window |
| UPDATED | `backend/env_defaults.py` | `env_audit_alloy_hook_enabled()` |
| UPDATED | `backend/core/audit/cdp_slice/README.md` | Tracking Collector notes |
| NEW | `backend/tests/test_alloy_hook.py` | Alloy hook script tests |
| NEW | `backend/tests/test_tracking_collector.py` | Tracking drain / CDP hook tests |
| NEW | `backend/tests/test_cdp_tracking_push_hook.py` | CDP push-wrap parity tests |

---

## Phase 2 — Event Collector

| Status | Path | What changed |
|--------|------|----------------|
| NEW | `backend/core/audit/event_hook.py` | Passive DOM event buffer → `__xdrAuditDomEvents` |
| NEW | `backend/core/audit/collectors/event_collector.py` | Event mark/drain + category expected-event map |
| UPDATED | `backend/core/audit/collectors/__init__.py` | Export EventCollector APIs |
| UPDATED | `backend/core/browser/audit_browser.py` | Install Event Collector hook (`AUDIT_EVENT_COLLECTOR`) |
| UPDATED | `backend/core/audit/cdp_slice/runtime.py` | Event hook in `install_hooks`; `drain_event_capture` |
| UPDATED | `backend/core/audit/cdp_slice/runner.py` | Multi-map → `evidence_window.events` |
| UPDATED | `backend/core/interaction/probes/beacon_capture.py` | `CaptureResult.dom_events` / `event_capture` |
| UPDATED | `backend/core/interaction/cdp/evidence_window.py` | Optional `events=` on evidence window |
| UPDATED | `backend/env_defaults.py` | `env_audit_event_collector_enabled()` |
| UPDATED | `backend/core/audit/cdp_slice/README.md` | Event Collector notes |
| NEW | `backend/tests/test_event_collector.py` | Event hook + category map tests |

---

## Phase 3 — Correlate E+T+N

| Status | Path | What changed |
|--------|------|----------------|
| NEW | `backend/core/audit/collectors/evidence_correlate.py` | Join E+T+N; soft hints; log section formatters |
| UPDATED | `backend/core/audit/collectors/__init__.py` | Export correlate helpers |
| UPDATED | `backend/core/interaction/cdp/evidence_window.py` | Auto-attach `correlation` |
| UPDATED | `backend/core/audit/cdp_slice/runner.py` | `collector_correlation`, `collector_gap_hints`, ui_details suffix |
| UPDATED | `backend/core/interaction/detection_logger.py` | Details log: `EVENT_TIMELINE` / `TRACKING_CALLS` / `NETWORK_BEACONS` |
| UPDATED | `backend/core/interaction/probes/beacon_capture.py` | `CaptureResult.correlation` |
| UPDATED | `backend/core/audit/cdp_slice/README.md` | Correlation notes |
| NEW | `backend/tests/test_evidence_correlate.py` | Correlation + rollup section tests |

---

## Phase 4 — Soak / harden 71 × 3

| Status | Path | What changed |
|--------|------|----------------|
| NEW | `backend/tests/test_collector_matrix_soak.py` | Offline 71×3 matrix, gestures, feedback observe-only |
| NEW | `docs/v2/COLLECTOR_MATRIX_SOAK.md` | Hardening + live operator checklist |
| UPDATED | `docs/v2/EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md` | Phases 1–4 marked done |
| UPDATED | `docs/domain/question-and-answer/event-tracking-collector-gaps-qa.md` | Capability table + Q6–Q10 |
| UPDATED | `docs/v2/ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md` | §3.3 cross-link to collector plan |
| UPDATED | `backend/core/audit/cdp_slice/README.md` | Matrix soak pointer |
| NEW | `docs/v2/COLLECTOR_IMPLEMENTATION_FILE_LOG.md` | This file |

---

## Runtime logging (application / crawl)

When audits run with logging enabled, expect:

| Surface | Messages |
|---------|----------|
| Playwright context | `Installed alloy call-site capture hook…`, `Installed Event Collector DOM hook…` (`audit_browser.py`) |
| CDP `install_hooks` | `CDP collector hooks installed tracking=N event=M` (`runtime.py`) |
| CDP multi-map drain | debug: tracking/event drain counts (`runner.py`) |
| Interaction detail log | Per interaction: `collectors: E=… T=… N=…` plus `EVENT_TIMELINE` / `TRACKING_CALLS` / `NETWORK_BEACONS` (`detection_logger.py`) |

Enable crawl detail files with `ENABLE_LOGS=true` and `INTERACTION_LOG=true`.

---

## Not part of this collector work (ignore in PR if unrelated)

These may appear dirty in the same workspace but are **outside** Phases 0–4:

- `backend/tests/test_cdp_claim_order_and_handoff.py`
- `backend/tests/test_cdp_click_to_top_discovery.py`
- `frontend/components/audit-results-real.tsx`
- crawl log artifacts under `backend/logs/`
- pytest cache / `__pycache__`

---

## Quick verification

```bash
cd backend
python -m pytest tests/test_alloy_hook.py tests/test_tracking_collector.py tests/test_cdp_tracking_push_hook.py tests/test_event_collector.py tests/test_evidence_correlate.py tests/test_collector_matrix_soak.py tests/test_interaction_metadata_log.py -q -o addopts=
```

---

## Metadata log consistency (follow-on)

| Status | Path | What changed |
|--------|------|----------------|
| NEW | `backend/core/interaction/metadata_log.py` | Canonical stamp + `--- METADATA ---` formatter (all platforms) |
| NEW | `backend/tests/test_interaction_metadata_log.py` | Formatter + rollup coverage |
| UPDATED | `backend/core/interaction/detection_logger.py` | Metadata block beside each interaction; platform in rollup |
| UPDATED | `backend/core/audit/cdp_slice/runner.py` | Stamp filter_key/category/platform/present on every scenario + inventory |
| UPDATED | `backend/core/interaction/cdp/inventory.py` | Canonical fields on discovered items |
| UPDATED | `docs/domain/question-and-answer/event-tracking-collector-gaps-qa.md` | Q11 metadata logging |
| NEW | `docs/v2/INTERACTION_UI_METADATA_SAMPLES.md` | All registry keys: UI Metadata column + log block samples |
| NEW | `docs/domain/question-and-answer/interaction-ui-metadata-samples-qa.md` | Short Q&A + common UI samples |