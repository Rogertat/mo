# CDP / nodriver audit interaction slice

When `AUDIT_BROWSER_ENGINE=nodriver` (or `cdp`), the audit orchestrator runs a
**nodriver CDP slice** for every audited URL and platform (Launch/Adobe, GTM, AEP):

- `page_load`
- `button_click` (discovered controls + metadata / section heading)
- `scroll`

Those scenarios **replace** matching Playwright rows and keep the same UI schema
(`status`, `interaction_filter_key`, `element_metadata`, `evidence`, …).

All other interaction types still use Playwright until later migration phases.

## Enable

```powershell
cd backend
$env:AUDIT_BROWSER_ENGINE="nodriver"
# optional:
# $env:AUDIT_CDP_MAX_BUTTONS="25"
# $env:AUDIT_CDP_BEACON_WAIT_SECONDS="5"
# $env:AUDIT_NODRIVER_HEADLESS="true"
```

Then start the API and run an audit from the UI as usual (any of Adobe / GTM / AEP).

## Modules

| Path | Role |
|------|------|
| `core/browser/nodriver_pool.py` | Per-loop nodriver Chromium pool |
| `core/audit/cdp_slice/` | Beacon classify + page runtime + scenario merge |
| `core/audit/orchestrator.py` | Hooks slice after each engine URL run |
