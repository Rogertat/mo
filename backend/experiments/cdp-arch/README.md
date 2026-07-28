# Nodriver CDP Architecture PoC (Pre-Phase-0)

Disposable feasibility gate from `docs/CDP_SCAN_IMPLEMENTATION_PLAN_POC.md`.

## Interactive site scan (default)

```powershell
cd E:\auto_analytics\Acclerator-XDR-Web-App\backend\experiments\cdp-arch
python cdp_main.py
```

Or:

```powershell
python interactive_scan.py
```

**Does not read `cdp_input.json`.** The terminal asks for:

1. **Site URL** — crawl starts here and follows in-domain links
2. **Platform** — `1` GTM · `2` Adobe · `3` AEP · `4` All

Per page it checks:

- `page_view`
- every discovered **button** (with metadata / heading when available)
- `scroll`

Lean report is written to `scan_report.json`:

```json
{
  "page": "...",
  "interaction": "button_click",
  "name": "Open search",
  "metadata": "Header title / aria label",
  "result": "pass",
  "payload": { "platform": "aep", "event_type": "...", "interaction_name": "..." }
}
```

Fails omit `payload`. Passes include only useful fields from the matched beacon.

## Architecture PoC (fixtures / full CDP report)

Uses `cdp_input.json` only when you call `run_cli()` explicitly:

```powershell
python -c "import asyncio; from cdp_main import run_cli; asyncio.run(run_cli())"
```

Writes the full `cdp_report.json`.

## Files

| File | Role |
|------|------|
| `interactive_scan.py` | Interactive site scan + lean report |
| `cdp_main.py` | Default: interactive prompts; `run_cli()` for architecture PoC |
| `fixture_server.py` | Local fixture HTTP server |
| `cdp_input.json` | Trusted architecture PoC input |
| `fixtures/` | Deterministic multi-page analytics fixtures |
| `scan_report.json` | Lean interactive scan output |
| `cdp_report.json` | Full architecture report |
