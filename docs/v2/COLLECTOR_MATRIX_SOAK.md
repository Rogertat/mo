# Collector matrix soak / hardening (Phase 4)

**Date:** 2026-08-07  
**Status:** Offline soak automated; live URL soak is an operator checklist  
**Parent plan:** [`EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md`](./EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md)  
**Q&A:** [`../domain/question-and-answer/event-tracking-collector-gaps-qa.md`](../domain/question-and-answer/event-tracking-collector-gaps-qa.md)  
**ACDL observe rule:** [`ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md`](./ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md) §3.3

---

## 1. What Phase 4 hardens

| Item | Result |
|------|--------|
| Catalog-agnostic collectors | All **71** keys (70 registry + dormant `cta`) inherit Event + Tracking + Network correlation |
| Platforms | **Launch**, **AEP Web SDK**, **GTM** share the same hooks (no per-key forks) |
| CDP active slice | **67** keys — excludes `pinch_zoom`, `pull_to_refresh`, `long_press` |
| Feedback keys | Event Collector **observe-only** (empty expected DOM set; no Event miss) |
| ACDL | Audit still **does not** call `adobeDataLayer.addEventListener` |

Offline gate: `backend/tests/test_collector_matrix_soak.py`.

---

## 2. Catalog counts (SSoT)

| Source | Count | Notes |
|--------|-------|-------|
| `audit_interaction_registry.json` | 70 | Active filter keys |
| + dormant `cta` blueprint | 71 | Launch blueprints / docs “71 types” |
| CDP `active_slice_keys()` | 67 | `ACTIVE_SLICE_EXCLUDED_KEYS` gestures |
| Launch blueprints | 71 unique keys | includes `cta` |
| GTM blueprints | 68 unique keys | typically omits `cta` / `hero_banner` / `popup` |
| AEP blueprints | 67 unique keys | historically omits some feedback keys |

Collectors do **not** require a blueprint row to attach — blueprints only drive PASS/FAIL contracts.

---

## 3. CDP gesture exclusions (confirmed)

```text
ACTIVE_SLICE_EXCLUDED_KEYS = {pinch_zoom, pull_to_refresh, long_press}
```

Code: `backend/core/audit/cdp_slice/aep_catalog.py`  
Docs: `backend/core/audit/cdp_slice/README.md`

- CDP slice does **not** exercise these three.
- Playwright `gesture_probe` remains the exercise path.
- Event Collector still installs and defines gesture expected events for Playwright windows.

---

## 4. Feedback keys — observe-only Event behavior

| Key | Event expected types | Notes |
|-----|----------------------|-------|
| `loading_indicators` | (none) | Observe presence; Tracking/Network optional |
| `progress_bars` | (none) | same |
| `success_messages` | (none) | same |
| `error_messages` | (none) | same |
| `toast_notifications` | (none) | same |
| `confirmation_dialogs` | (none) | same |

`annotate_event_capture` marks `matched_expected=True` with empty miss_reason when expected set is empty — so feedback never fails on an empty DOM timeline.

---

## 5. Live soak checklist (operator)

Run one Page Scan (or CDP slice) per platform with **full interaction scope** and confirm details log shows E/T/N sections on at least one exercised click.

| Platform | Suggested canary URL | Env |
|----------|----------------------|-----|
| Adobe Launch | `https://xerabank.xerago.com/` | `AUDIT_BROWSER_ENGINE=nodriver` (optional) |
| AEP Web SDK | project AEP canary / Web SDK demo | `AUDIT_ALLOY_HOOK=1` (default) |
| GTM / GA4 | GTM-instrumented canary | `AUDIT_EVENT_COLLECTOR=1` (default) |

Per run, spot-check `_details.txt`:

1. `collectors: E=… T=… N=…` on an exercised control  
2. `--- EVENT_TIMELINE ---`  
3. `--- TRACKING_CALLS ---`  
4. `--- NETWORK_BEACONS ---`  
5. PASS/FAIL still driven by network beacon (correlation is additive)

Enable logs: `ENABLE_LOGS=true` and `INTERACTION_LOG=true`.

---

## 6. Offline soak command

```bash
cd backend
python -m pytest tests/test_collector_matrix_soak.py -q -o addopts=
```

Also recommended after collector changes:

```bash
python -m pytest tests/test_alloy_hook.py tests/test_event_collector.py tests/test_tracking_collector.py tests/test_evidence_correlate.py tests/test_collector_matrix_soak.py -q -o addopts=
```

---

## 7. Cross-links

| Doc | Role |
|-----|------|
| [EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md](./EVENT_AND_TRACKING_COLLECTOR_GAP_CLOSE_PLAN.md) | Phases 0–4 |
| [event-tracking-collector-gaps-qa.md](../domain/question-and-answer/event-tracking-collector-gaps-qa.md) | Capability table + shipped phases |
| [ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md](./ACDL-METHODS-AND-LAUNCH-HEAL-PLAN.md) | Observe-not-listen ACDL rule |
| [discovered-not-audited-controls-qa.md](../domain/question-and-answer/discovered-not-audited-controls-qa.md) | Multi-map fan-out (shared evidence window) |
| `backend/core/audit/cdp_slice/README.md` | CDP Tracking / Event / correlation notes |
