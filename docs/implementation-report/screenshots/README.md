# Screenshots — capture guide & index

**Status:** ✅ **captured 2026-06-25 (supervised, SQLite dev mode).** Files in this folder:
- `01-home-dashboard.png` — authenticated home (Audit/Diagnose landing)
- `03-settings.png` — Settings → Integrations + Activity tab
- `08-deploy-configure.png` — Deploy Configure wizard (AEP credentials → launch setup)
- `07-deploy-process-mock-badges.png` — **KEY: Deploy Process with the 1.6 preflight banner + per-cloud-step 1.2/1.4 "Mock" badges** (populated run)
- `05-deploy-process.png` — Deploy Process (auto fallback) showing the mock/simulated AEP deploy
- `06-swagger-deploy-routes.png` — Swagger "Deploy Request Queue", all 9 new routes (key)
- `bundle-sample.zip` — a real downloaded 3.4 package

See [`../REPORT.md` §8](../REPORT.md) for the screenshot index + `../api-evidence.md` for the live
API responses. The notes below record why the *unattended* run deferred capture (resolved in the
supervised run) and the procedure used.

---

## Why the unattended run deferred capture (now done supervised)

## Why no auto-capture
1. **The new Phase 3/4 work is API-only** — the deploy-request queue, re-check, bundle,
   notifications and scheduler added **no new screens**. The only new on-screen surface is the
   existing **deploy process page** showing the per-step **Mock** badge (1.2) and the
   **preflight banner** (1.6) — everything else mirrors the existing app
   (see `docs/app-walkthrough/`).
2. **The frontend (:3000) was down** and the running backend (:8000) could not be confirmed to
   be SQLite-mode; the unattended-run rules forbid prod-DB writes and faking live state.
3. Spinning up frontend + Playwright + Chromium + JWT seeding autonomously is heavy and fragile;
   the autonomous policy says to **stop cleanly rather than continue degraded**. Low payoff
   (no new screens) did not justify the risk to the rest of the deliverables.

## What to capture (supervised), and why
Start the stack in **SQLite dev mode** (Appendix in `../REPORT.md`), log in as
`tkadmin@xerago.com` / `Xera@123`, then capture full-page screenshots:

| File | Screen / state | Why |
|---|---|---|
| `01-deploy-process-mock-badge.png` | Deploy process page (`/auto-tag/process/{id}`) mid-deploy | The new **Mock** badge on simulated AEP cloud steps (1.2/1.4) |
| `02-deploy-process-preflight-banner.png` | Same page, banner visible | "AEP not connected — cloud steps simulated" (1.6) |
| `03-deploy-configure.png` | Deploy configure wizard | Settings that now persist in the DB (1.1) |
| `04-audit-results.png` | Quick scan / audit results | The credential-free scan the re-check (3.3) reuses |

The deploy-request **queue / approve / re-check / bundle** are exercised via the API
(`/api/deploy-requests/...`) — see `docs/test-plans/PHASE-3-TEST-PLAN.md` for numbered steps. If a
queue UI is added later, capture submit → pending → approve and the re-check result here.

## Capture procedure (matches the unattended-run instructions)
1. Backend: `USE_SQLITE=true; python start_backend.py` (:8000). Frontend: `npm ci; npm run dev` (:3000).
2. Install Playwright + the matching Chromium in a scratch dir **outside the repo**.
3. Seed the login JWT into the app's storage keys via an init script.
4. Navigate with `domcontentloaded`; wait until loading markers are continuously absent ~1.5s
   (max ~30s); then full-page screenshot. Make each capture non-fatal; visually verify and
   re-shoot anything blank/stuck.
5. Save PNGs here. Anything needing live Adobe shows the mock/simulated badges — do not fake it.
