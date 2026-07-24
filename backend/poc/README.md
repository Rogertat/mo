# AEP POC — nodriver vs Playwright

Isolated proofs that **nodriver + CDP** and **Playwright** can do the audit-critical AEP checks:

**page load / click / scroll → capture Edge `/ee/.../vN/interact|collect` → PASS/FAIL + duration**

This does **not** change production audits.

## Setup

```powershell
cd E:\auto_analytics\Acclerator-XDR-Web-App\backend\poc
python -m pip install -r requirements.txt
python -m playwright install chromium
```

## Button scan — nodriver

```powershell
cd E:\auto_analytics\Acclerator-XDR-Web-App\backend\poc
python -m aep_poc.run_aep_buttons_check --url https://xerabankaep.xerago.com/about.html
python -m aep_poc.run_aep_buttons_check --url https://xerabankaep.xerago.com/about.html --max 20 --headless
```

Report: `backend/poc/out/aep_buttons_poc_report_latest.json`  
Fields: `engine`, `duration`, `duration_seconds`, per-button PASS/FAIL

## Button scan — Playwright

Same discovery + click + AEP wait logic, Playwright Chromium instead of nodriver:

```powershell
cd E:\auto_analytics\Acclerator-XDR-Web-App\backend\poc
python -m playwright_poc.run_aep_buttons_check --url https://xerabankaep.xerago.com/about.html
python -m playwright_poc.run_aep_buttons_check --url https://xerabankaep.xerago.com/about.html --max 20 --headless
```

Report: `backend/poc/out/pw_aep_buttons_poc_report_latest.json`

## Compare timing + quality

Run both on the same URL (same `--max` / `--wait`), then:

```powershell
python -m playwright_poc.compare_button_reports
```

Prints discovered/passed/failed, durations, PASS overlap, and which engine was faster.

## Click POC (nodriver)

```powershell
python -m aep_poc.run_aep_check
python -m aep_poc.run_aep_check --url https://xerabankaep.xerago.com/about.html --click-selector "div.team-grid > div:nth-child(1)"
```

## Scroll POC (nodriver)

```powershell
python -m aep_poc.run_aep_scroll_check
python -m aep_poc.run_aep_scroll_check --url https://xerabankaep.xerago.com/about.html --any-aep
```

Reports: `backend/poc/out/aep_scroll_poc_report_latest.json`

## Checks

| Package | Script | Engine | Report |
|---------|--------|--------|--------|
| `aep_poc` | `run_aep_buttons_check` | nodriver+cdp | `aep_buttons_poc_report_*.json` |
| `playwright_poc` | `run_aep_buttons_check` | playwright | `pw_aep_buttons_poc_report_*.json` |
| `playwright_poc` | `compare_button_reports` | — | console compare |
| `aep_poc` | `run_aep_check` | nodriver+cdp | `aep_poc_report_*.json` |
| `aep_poc` | `run_aep_scroll_check` | nodriver+cdp | `aep_scroll_poc_report_*.json` |
