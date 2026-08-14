# Local Startup Runbook — xerabank + True Measure (interaction detection testing)

**Use this after any reboot / closed terminals.** Three terminals in Cursor, leave all running.

## Terminal 1 — Backend (:8000)
```powershell
cd C:\Users\roger.a\Desktop\Acclerator-XDR-Web-App\backend
.\venv\Scripts\python.exe main.py
```
Ready when it reports serving on port 8000. (Must be the venv python — system python breaks login.)

## Terminal 2 — Frontend (:3000)
```powershell
cd C:\Users\roger.a\Desktop\Acclerator-XDR-Web-App\frontend
npm run dev
```
Ready when it prints http://localhost:3000.

## Terminal 3 — Xerabank test site (:8443, HTTPS)
```powershell
cd C:\Users\roger.a\Desktop\aep-live-test
python serve-https.py
```
Serves `Desktop\xerabank-Web-App\html` at **https://localhost:8443**.
⚠️ ALWAYS this server. Do NOT use `python -m http.server 8080` or Docker on 9081 — True
Measure normalizes URLs to https:// and a plain-HTTP server fails the scan with
ERR_SSL_PROTOCOL_ERROR (learned 2026-07-06).

## Browser
1. http://localhost:3000 → log in with `DEFAULT_ADMIN_EMAIL` / `DEFAULT_ADMIN_PASSWORD` from `backend/.env`
2. Diagnose: `https://localhost:8443/index.html` (clicks/scroll/hover/dropdown/search)
   or `https://localhost:8443/contact.html` (forms, branch locator)
3. Duplicate-project message? Delete the old "Localhost" project from the dashboard, or make
   the URL unique: append `?run2` (any query string works; the site serves the same page).
4. AEP connect-dialog values (field by field): top of `docs/AEP-Connect-Form-Walkthrough.md`.

## Stopping / fixing ports
- Clean stop: click the terminal → **Ctrl+C**.
- Port stuck or pages hang:
  ```powershell
  netstat -ano | findstr :8443    # (or :8000 / :3000)
  taskkill /PID <number> /F
  ```
  then start that terminal's command again.

## Quick health check (all three at once)
```powershell
netstat -ano | findstr /C:":8000 " /C:":3000 " /C:":8443 "
```
All three listening = ready to diagnose.
