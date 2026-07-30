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
AUDIT_NODRIVER_HEADLESS=true
# Max concurrent dedicated Chromium processes (one CDP WebSocket each).
# Parallel URL audits each get their own browser; default matches MAX_CONCURRENT_AUDITS.
# AUDIT_NODRIVER_MAX_BROWSERS=6
```

Restart the API after changing `.env`.

## Modules

| Path | Role |
|------|------|
| `core/browser/nodriver_pool.py` | Dedicated nodriver Chromium per lease (isolated CDP sockets) |
| `core/audit/cdp_slice/aep_catalog.py` | Full catalog definitions, with AEP/Launch/GTM all using the 67-key active nodriver subset |
| `core/audit/cdp_slice/runtime.py` | click/hover/fill/scroll/gesture/network |
| `core/audit/cdp_slice/beacon.py` | Platform classify + AEP verdict |
| `core/audit/cdp_slice/runner.py` | Slice orchestration + merge |
| `core/audit/orchestrator.py` | Hooks after each URL |
