# CDP / nodriver audit interaction slice

When `AUDIT_BROWSER_ENGINE=nodriver` (in `backend/.env`), the audit orchestrator
runs a **nodriver CDP slice** after each URL engine pass and **replaces** matching
Playwright scenario rows (same UI schema).

## Coverage

| Platform | CDP keys |
|----------|----------|
| **AEP** (`aep_websdk`) | **All 70** `interaction_filter_keys` (catalog in `aep_catalog.py`) |
| Adobe Launch | `page_load`, `button_click`, `scroll` |
| GTM | `page_load`, `button_click`, `scroll` |

## Enable

```env
AUDIT_BROWSER_ENGINE=nodriver
```

Optional:

```env
AUDIT_CDP_MAX_BUTTONS=25
AUDIT_CDP_MAX_PER_KEY=3
AUDIT_CDP_BEACON_WAIT_SECONDS=4
AUDIT_NODRIVER_HEADLESS=true
```

Restart the API after changing `.env`.

## Modules

| Path | Role |
|------|------|
| `core/browser/nodriver_pool.py` | Per-loop nodriver Chromium pool |
| `core/audit/cdp_slice/aep_catalog.py` | AEP selectors + actions for all 70 keys |
| `core/audit/cdp_slice/runtime.py` | click/hover/fill/scroll/gesture/network |
| `core/audit/cdp_slice/beacon.py` | Platform classify + AEP verdict |
| `core/audit/cdp_slice/runner.py` | Slice orchestration + merge |
| `core/audit/orchestrator.py` | Hooks after each URL |
