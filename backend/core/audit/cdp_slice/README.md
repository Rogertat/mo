# CDP / nodriver audit interaction slice

When `AUDIT_BROWSER_ENGINE=nodriver` (in `backend/.env`), the audit orchestrator
runs a **nodriver CDP slice** after each URL engine pass and **replaces** matching
Playwright scenario rows (same UI schema).

## Coverage

| Platform | CDP keys |
|----------|----------|
| **AEP** (`aep_websdk`) | **67** active nodriver interaction keys (same subset as Launch; excludes `pinch_zoom`, `pull_to_refresh`, `long_press`) |
| Adobe Launch | **67** catalog-driven interaction keys (same taxonomy as AEP, excluding `pinch_zoom`, `pull_to_refresh`, `long_press`) |
| GTM | **67** catalog-driven interaction keys (same active subset as AEP/Launch) |

## Enable

```env
AUDIT_BROWSER_ENGINE=nodriver
```

Optional:

```env
# Leave unset (default) to report every matching control per interaction.
# Set only when intentionally capping discovery for debugging.
# AUDIT_CDP_MAX_PER_KEY=0
AUDIT_CDP_BEACON_WAIT_SECONDS=4
# Early exit when an interaction produces no platform traffic (0 = off).
# AUDIT_CDP_BEACON_MISS_SECONDS=0.6
# Extra settle after interactions before draining delayed beacons.
# AUDIT_CDP_BEACON_GRACE_SECONDS=0.75
# SPA/page readiness after navigation (readyState + platform lib / quiet).
# AUDIT_PAGE_READINESS_MAX_S=5
# After CMP accept: re-wait (and optionally reload) for page-load beacons.
# AUDIT_CONSENT_RECOLLECT=true
# AUDIT_CONSENT_DISMISS_TIMEOUT_S=3
# Deep Scan BFS: SPA readiness before link extraction (enqueues real routes).
# AUDIT_DISCOVERY_READINESS_MAX_S=5
# Cap discovered controls per interaction key (0/unset = unlimited).
# AUDIT_CDP_MAX_PER_KEY=1
# Hard page deadline (seconds); partial results on exceed.
# AUDIT_PAGE_TOTAL_BUDGET_S=55
#
# ~1 minute Page Scan canary profile:
#   AUDIT_CDP_BEACON_WAIT_SECONDS=1
#   AUDIT_CDP_BEACON_MISS_SECONDS=0.6
#   AUDIT_CDP_BEACON_GRACE_SECONDS=0.2
#   AUDIT_CDP_MAX_PER_KEY=1
#   AUDIT_PAGE_TOTAL_BUDGET_S=55
#   AUDIT_PAGE_READINESS_MAX_S=2
AUDIT_NODRIVER_HEADLESS=true
# Max concurrent dedicated Chromium processes (one CDP WebSocket each).
# Parallel URL audits each get their own browser; default matches MAX_CONCURRENT_AUDITS.
# AUDIT_NODRIVER_MAX_BROWSERS=6
```

Restart the API after changing `.env`.

## Tracking Collector (Phase 1)

`install_hooks` also installs:
- Playwright-parity **data layer / `_satellite.track` push wrap** (`AUDIT_DATA_LAYER_HOOK_SCRIPT`)
- **`alloy(...)` call-site wrap** (`ALLOY_HOOK_SCRIPT`, gate `AUDIT_ALLOY_HOOK`, default ON)

Multi-map executions attach drain output on `evidence_window.tracking`. Network beacons remain the PASS/FAIL source of truth.

## Event Collector (Phase 2)

Passive DOM timeline (`EVENT_COLLECTOR_HOOK_SCRIPT`, gate `AUDIT_EVENT_COLLECTOR`, default ON):
- Records `click` / `change` / `scroll` (throttled) / hover / `submit` / gesture / media events into `__xdrAuditDomEvents`
- Multi-map attaches `evidence_window.events` with category expected-type match / miss_reason
- Does **not** register production ACDL `addEventListener`

## Collector correlation (Phase 3)

After each exercised control, `evidence_window.correlation` joins E+T+N:
- Details log sections: `EVENT_TIMELINE`, `TRACKING_CALLS`, `NETWORK_BEACONS`
- `ui_details` may append `collectors: E=… T=… N=…`
- Soft `collector_gap_hints` only — Network matched beacon still drives PASS/FAIL

## Matrix soak (Phase 4)

Offline CI: `tests/test_collector_matrix_soak.py` (71 keys × 3 platforms, gesture exclusions, feedback observe-only).  
Live operator checklist: `docs/v2/COLLECTOR_MATRIX_SOAK.md`.

## Consent / SPA timing (T06)

Page/Deep CDP evidence is **runtime- and SPA-aware**. Results can differ from Tag Scan
(artifact) and across site stacks (SPA vs WordPress) by design. For SPA canaries,
raise `AUDIT_PAGE_READINESS_MAX_S` / `AUDIT_CDP_BEACON_WAIT_SECONDS` and keep
`AUDIT_CONSENT_RECOLLECT=true` so `page_load` and key interactions stay stable.
See `docs/v2/THREE_SCAN_SYSTEM_COMPREHENSIVE.md` § expected runtime variance.

**Live PoD (2026-08-07):** audit `1015` / session `audit_8e5f7da7-…` (Citi AEP Page Scan) —
`page_load` PASS + NETWORK_BEACONS interact evidence; logs under
`backend/logs/main/aep_crawl/2026-08-07_15-28-42_aep_websdk_8e5f7da7*.txt`.
Full checklist: `docs/v2/audit-issues-tickets/T06_spa.md`.

## CMS / WordPress profile (T07)

CMS plugins add CMP overlays and delayed tags. Differences vs simple static HTML show up as
`consent_blocked` or `delayed_miss` evidence — not silent empty runs. Use env knobs (no
hard-coded sprawl):

```env
# CMS / WordPress canary (plugins + delayed tags):
AUDIT_CDP_BEACON_WAIT_SECONDS=6
AUDIT_CONSENT_DISMISS_TIMEOUT_S=4
AUDIT_PAGE_READINESS_MAX_S=6
AUDIT_CONSENT_RECOLLECT=true
```

Fixtures: `page_simple_static.html` (immediate beacon) vs `page_cms_like.html`
(CookieYes-like overlay + 2.5s delayed post-consent beacon).

## Modules

| Path | Role |
|------|------|
| `core/browser/nodriver_pool.py` | Dedicated nodriver Chromium per lease (isolated CDP sockets) |
| `core/audit/cdp_slice/aep_catalog.py` | Full catalog definitions, with AEP/Launch/GTM all using the 67-key active nodriver subset |
| `core/audit/cdp_slice/runtime.py` | click/hover/fill/scroll/gesture/network |
| `core/audit/cdp_slice/beacon.py` | Platform classify + AEP verdict |
| `core/audit/cdp_slice/runner.py` | Slice orchestration + merge |
| `core/audit/orchestrator.py` | Hooks after each URL |
