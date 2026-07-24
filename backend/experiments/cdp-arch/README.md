# Nodriver CDP Architecture PoC (Pre-Phase-0)

Disposable feasibility gate from `docs/CDP_SCAN_IMPLEMENTATION_PLAN_POC.md`.

## Run

```powershell
cd E:\auto_analytics\Acclerator-XDR-Web-App\experiments\cdp-arch
python cdp_main.py
```

This starts the local fixture server on `127.0.0.1:8765`, runs `run_cdp_poc`, and writes `cdp_report.json`.

## Files

| File | Role |
|------|------|
| `cdp_main.py` | `CdpPocRunner` + `run_cdp_poc` |
| `fixture_server.py` | Local fixture HTTP server (allowed support module) |
| `cdp_input.json` | Trusted PoC input |
| `fixtures/` | Deterministic multi-page analytics fixtures |
| `cdp_report.json` | Generated report |

## Latest smoke result (local fixtures)

- `decision`: **go**
- 10 URLs discovered/completed, frontier empty
- Adobe / GTM / AEP beacons captured
- 6/6 XDR-lite checks passed
- 1 authorized journey completed
- `contexts_created == contexts_closed`
- single Chromium launch
