# CDP staging — day-by-day completion checklist

**Purpose:** Close Phase 0 / 4 / 7 / 10 **exit gates** without breaking the live audit flow.  
**Audience:** Local or staging machine (Windows).  
**Related:** `CDP_SCAN_IMPLEMENTATION_PLAN.md`, `CDP_PHASE10_CUTOVER_CHECKLIST.md`, `CDP_PLAN_CODEBASE_AUDIT_REPORT.md`, `AUDIT_SCHEDULER_CELERY_REDIS.md` (scheduled audits + Celery/Redis code guide).

> **Important:** Most Phase 1–9 **code is already present**. These days are measurement, soak, and cutover — not feature rewrites.

---

## Before Day 1 — fix your `.env` (do this first)

Your current `backend/.env` has **duplicate / conflicting** CDP lines, for example both:

- `AUDIT_DEEP_CDP_DISCOVERY=true` and later `=false`
- `AUDIT_BROWSER_ENGINE=nodriver` repeated three times

Python/`os.getenv` keeps the **last** value for a key. That makes behaviour hard to reason about.

### Action

1. Open `backend/.env`.
2. **Delete** all existing `AUDIT_*` / `CDP_*` / `REDIS_URL` CDP lines under the heal section.
3. Paste **exactly one** profile block from the day you are on (below).
4. Restart API + worker after every `.env` change.

Do **not** put DB passwords or JWT secrets into this checklist. Keep your existing `DB_*` / `SECRET_KEY` lines as they are.

---

## How to start services (every day)

| Role | How |
|------|-----|
| API | Double-click / run `run-backend.bat` (repo root) |
| Frontend | From `frontend/`: `npm run dev` (or your usual start) |
| Redis | Must be running on `REDIS_URL` (default `redis://localhost:6379/0`) before durable days |
| Audit Celery worker | `run-audit-worker.bat` — **only** when durable orch is ON (Day 4+) |

Worker health check (optional, from `backend/` with venv active):

```powershell
cd d:\WORKSPACE\Workspace\autoanlatiycs\Acclerator-XDR-Web-App\backend
.\venv1\Scripts\activate
python -m core.jobs.audit_worker_health
```

Regression smoke (any day after code/env change):

```powershell
cd d:\WORKSPACE\Workspace\autoanlatiycs\Acclerator-XDR-Web-App\backend
.\venv1\Scripts\activate
pytest tests/ -q --tb=short
python -c "from main import app"
```

---

## Env profiles (copy one block into `.env`)

### Profile A — Safe Playwright (baseline / rollback)

Use for Day 1–2 and anytime you need to restore the known-good path.

```env
# --- CDP Profile A: Playwright safe ---
AUDIT_BROWSER_ENGINE=playwright
AUDIT_DEEP_CDP_DISCOVERY=false
AUDIT_DEEP_DURABLE_ORCHESTRATION=false
AUDIT_DEEP_FRONTIER_REDIS=false
CDP_ENABLED=false
CDP_SHADOW_MODE=false
CDP_BROWSER_CANARY_PERCENT=0
REDIS_URL=redis://localhost:6379/0
```

### Profile B — CDP nodriver, in-process (no Celery durable)

Use for Day 3 CDP soak and Page/Tag CDP checks.

```env
# --- CDP Profile B: nodriver in-process ---
AUDIT_BROWSER_ENGINE=nodriver
AUDIT_DEEP_CDP_DISCOVERY=true
AUDIT_DEEP_DURABLE_ORCHESTRATION=false
AUDIT_DEEP_FRONTIER_REDIS=false
CDP_ENABLED=true
CDP_SHADOW_MODE=true
CDP_BROWSER_CANARY_PERCENT=0
REDIS_URL=redis://localhost:6379/0
```

### Profile C — CDP + durable Deep Scan (Celery)

Use for Day 4 kill/resume proof. Requires Redis + `run-audit-worker.bat`.

```env
# --- CDP Profile C: nodriver + durable ---
AUDIT_BROWSER_ENGINE=nodriver
AUDIT_DEEP_CDP_DISCOVERY=true
AUDIT_DEEP_DURABLE_ORCHESTRATION=true
AUDIT_DEEP_FRONTIER_REDIS=true
CDP_ENABLED=true
CDP_SHADOW_MODE=true
CDP_BROWSER_CANARY_PERCENT=0
REDIS_URL=redis://localhost:6379/0
```

### Profile D — Canary ramp (Phase 10)

Only after Days 1–7 gates pass. Start at `0`, then raise.

```env
# --- CDP Profile D: canary (adjust percent) ---
AUDIT_BROWSER_ENGINE=nodriver
AUDIT_DEEP_CDP_DISCOVERY=true
AUDIT_DEEP_DURABLE_ORCHESTRATION=true
AUDIT_DEEP_FRONTIER_REDIS=true
CDP_ENABLED=true
CDP_SHADOW_MODE=false
CDP_BROWSER_CANARY_PERCENT=10
REDIS_URL=redis://localhost:6379/0
```

> Note: Until cutover wiring fully consumes `CDP_BROWSER_CANARY_PERCENT`, treat **project allow-list + Profile B/C on staging** as the practical canary. Still keep the percent documented for Phase 10-S2.

---

## Day 0 — Inventory and rollback drill (½ day)

**Goal:** Know how to get back to Playwright in under 5 minutes.

- [ ] Clean `.env` → **Profile A**
- [ ] Start API (`run-backend.bat`) + frontend
- [ ] Run one small Page Scan (1–5 URLs) on an internal project — must succeed
- [ ] Switch to **Profile B**, restart API, run same Page Scan — note differences
- [ ] Switch back to **Profile A**, restart, confirm Playwright path still works
- [ ] Write down: project id(s) used for soak (internal only)

**Pass:** You can flip A ↔ B without code changes.  
**Fail / stop:** If Profile A breaks, fix that before any CDP work.

---

## Day 1 — Phase 0 Playwright baselines (measured)

**Env:** Profile A  
**Services:** API + frontend only (no audit worker required)

### Steps

1. Check baseline status:

```powershell
cd d:\WORKSPACE\Workspace\autoanlatiycs\Acclerator-XDR-Web-App\backend
.\venv1\Scripts\activate
python scripts/capture_playwright_baseline.py --status
```

2. Run real audits (UI) for each workload you care about, e.g.:
   - Page-like 1 URL
   - Page-like 5 URLs
   - Deep (small site) if available

3. Export / save each audit result JSON (from API response or DB export — whatever you already use). **No credentials in the file.**

4. Append measured runs (**do not use `--synthetic` for gate sign-off**):

```powershell
python scripts/capture_playwright_baseline.py --workload page-like-1 --from-audit-json path\to\audit1.json --test-site "internal-fixture"
python scripts/capture_playwright_baseline.py --workload page-like-5 --from-audit-json path\to\audit5.json --test-site "internal-fixture"
```

5. Repeat until each critical workload has **≥3** measured runs.

6. Re-check:

```powershell
python scripts/capture_playwright_baseline.py --status
```

**Pass:** Status shows complete / enough measured runs; `docs/benchmarks/playwright-baseline.json` is not empty/`pending_capture` only.  
**Do not:** Use `--synthetic` and call Phase 0 done.

---

## Day 2 — Code regression gate (Phases 1–3, 5–6, 8–9)

**Env:** Profile A (prove nothing broke the default path)

```powershell
cd d:\WORKSPACE\Workspace\autoanlatiycs\Acclerator-XDR-Web-App\backend
.\venv1\Scripts\activate
pytest tests/ -q --tb=short
python -c "from main import app"
```

Optional frontend:

```powershell
cd d:\WORKSPACE\Workspace\autoanlatiycs\Acclerator-XDR-Web-App\frontend
npm test -- --runInBand
npm run build
```

UI smoke (Profile A):

- [ ] Deep Scan starts and completes or partials cleanly
- [ ] Page Scan (≤5 URLs)
- [ ] Tag Scan (explicit selection)

**Pass:** Tests green; all three scan types work under Playwright.  
**Do not:** Refactor orchestrators “to finish” these phases — code is already there.

---

## Day 3 — CDP nodriver soak (in-process)

**Env:** Profile B  
**Services:** API + frontend (no durable worker yet)

- [ ] Restart API after `.env` change
- [ ] Page Scan (5 URLs) on fixture / internal site
- [ ] Small Deep Scan (keep page count modest)
- [ ] Tag Scan still works (Tag Scan is not browser-heavy; confirm UI/API)
- [ ] Check logs under `backend/logs/main/` for browser crashes / timeouts
- [ ] Confirm `completeness_status` is never falsely `complete` while work is still open

**Pass:** Scans finish with acceptable success / completeness; no worker required.  
**Fail:** Revert to Profile A immediately; capture failing audit session ids.

---

## Day 4 — Phase 4 durable orchestration proof

**Env:** Profile C  
**Services:** Redis + API + **`run-audit-worker.bat`** + frontend

### Start order

1. Redis up  
2. API (`run-backend.bat`)  
3. Worker (`run-audit-worker.bat`) — wait until Celery is listening  
4. Frontend  

### Kill / resume drill

1. Start a Deep Scan (enough pages that it runs >2 minutes).
2. Note audit / session id from UI or logs.
3. Stop the worker window (Ctrl+C) mid-scan.
4. Confirm scan does **not** silently vanish (stuck / recoverable state OK).
5. Start `run-audit-worker.bat` again.
6. Confirm pages resume / leases recover / scan reaches terminal state (`COMPLETED` / `PARTIAL` / `FAILED`).
7. Spot-check DLQ / failed page reasons if any pages died.

Optional health:

```powershell
python -m core.jobs.audit_worker_health
```

**Pass:** Kill + restart recovers without re-creating the audit from scratch by hand.  
**Fail:** Set `AUDIT_DEEP_DURABLE_ORCHESTRATION=false` (Profile B or A); do not raise canary.

**Do not:** Enable durable in shared production until this drill passes twice.

---

## Day 5 — Phase 7 measured Deep benchmarks (50 / 200 / 800)

**Env:** Profile C if Day 4 passed; otherwise Profile B  
**Services:** Same as Day 4 if durable ON

### For each workload size

1. Run Deep Scan against an approved fixture / internal site sized for ~50, then ~200, then ~800 (or as close as your fixture allows).
2. Save audit JSON (no secrets).
3. Append measured run:

```powershell
cd d:\WORKSPACE\Workspace\autoanlatiycs\Acclerator-XDR-Web-App\backend
.\venv1\Scripts\activate
python scripts/capture_cdp_deep_benchmark.py --status
python scripts/capture_cdp_deep_benchmark.py --workload cdp-deep-scan-50 --from-audit-json path\to\audit50.json
python scripts/capture_cdp_deep_benchmark.py --workload cdp-deep-scan-200 --from-audit-json path\to\audit200.json
python scripts/capture_cdp_deep_benchmark.py --workload cdp-deep-scan-800 --from-audit-json path\to\audit800.json
```

4. Open `docs/benchmarks/cdp-deep-scan-*.json` and confirm:
   - `capture_mode` / runs are **measured**, not only `synthetic_fixture`
   - `runs` array is non-empty

**Pass:** All three JSON files have measured runs; UI still shows coverage/progress.  
**Do not:** Hand-edit SLA numbers to look green.

---

## Day 6 — Phase 8 + 9 acceptance sign-off

**Env:** Profile B or C (same as successful Day 5)

Checklist:

- [ ] Page Scan: exactly up to 5 URLs; results + ExactValidation path where expected
- [ ] Tag Scan: Adobe and/or GTM fixture; summary UI readable
- [ ] Frontend still builds; no reliance on removing `@playwright/test`
- [ ] Record: project ids, audit ids, date, engine (`nodriver`), durable on/off

**Pass:** You can honestly tick Phase 8/9 preconditions in `CDP_PHASE10_CUTOVER_CHECKLIST.md`.

---

## Day 7 — Phase 10 canary prep (still no Playwright deletion)

**Env:** Start Profile D with `CDP_BROWSER_CANARY_PERCENT=0`, then raise only on staging.

| Step | `CDP_BROWSER_CANARY_PERCENT` | Hold until |
|------|------------------------------|------------|
| 0 | `0` | Day 1–6 all passed |
| 1 | Staging / allow-listed projects only | ≥1 soak window green |
| 2 | `10` | Success, completeness, parity, crashes OK |
| 3 | `50` | Support / incident rate OK |
| 4 | `100` | Full soak; schedule E10-S3 |

### Monitor each step

- Scan success / failure
- Completeness distribution
- Evidence / beacon parity vs Day 1 baselines
- Page duration p50/p95
- Worker / browser crashes
- Support noise

### Instant rollback

```env
CDP_BROWSER_CANARY_PERCENT=0
AUDIT_BROWSER_ENGINE=playwright
AUDIT_DEEP_DURABLE_ORCHESTRATION=false
```

Restart API (+ stop worker if durable off). Capture failing audit session ids.

**Pass:** Canary at agreed percent with no rollback for the soak window.  
**Do not:** Remove Playwright from `requirements.txt` or delete pools yet.

---

## Day 8+ — Phase 10-S3 retirement (explicit sign-off only)

Only after Day 7 at 100% + agreed soak + written sign-off:

1. Inventory remaining backend Playwright production imports (orchestrator, engines, validate, quick-scan, interaction, heal proof).
2. Migrate leftovers behind the CDP path (E10-S1 leftovers).
3. Remove backend Playwright imports / obsolete pool / backend requirement.
4. Retire `audit_depth` UI; keep API deprecation window if needed.
5. Remove fallback flags after rollback window.
6. **Keep** frontend `@playwright/test`.
7. Final gates from the plan:

```powershell
# backend
pytest tests/ -q --tb=short
python -c "from main import app"

# frontend
npm test -- --runInBand
npm run build
npm run test:e2e
```

**Pass:** No backend production Playwright import; three scan types green; rollback procedure exercised once more.

---

## One-page “what do I run today?”

| Day | `.env` profile | Bat / processes | Main command / action |
|-----|----------------|-----------------|------------------------|
| 0 | A then B then A | `run-backend.bat` + frontend | Rollback drill |
| 1 | A | API + frontend | `capture_playwright_baseline.py` measured ×3 |
| 2 | A | API | `pytest` + UI smoke Deep/Page/Tag |
| 3 | B | API + frontend | CDP soak scans |
| 4 | C | Redis + API + **`run-audit-worker.bat`** | Kill worker mid Deep Scan → resume |
| 5 | C (or B) | Same as 4 if C | `capture_cdp_deep_benchmark.py` 50/200/800 |
| 6 | B/C | Same | Page + Tag acceptance notes |
| 7 | D | Same | Canary 0→10→50→100 |
| 8+ | D @ 100 after soak | Same | Remove backend Playwright **only with sign-off** |

---

## Hard stops (never skip)

1. Do not set production engine to nodriver globally before Day 5–6 pass.  
2. Do not enable durable orch without Redis + worker + kill/resume proof.  
3. Do not delete Playwright until Day 7 soak + sign-off.  
4. Do not invent baseline/benchmark numbers.  
5. If unsure, apply **Profile A**, restart, and re-test.

---

## Sign-off log (fill as you go)

| Day | Date | Profile | Pass? | Notes / audit ids |
|-----|------|---------|-------|-------------------|
| 0 | | A/B | | |
| 1 | | A | | |
| 2 | | A | | |
| 3 | | B | | |
| 4 | | C | | |
| 5 | | | | |
| 6 | | | | |
| 7 | | D | | |
| 8 | | | | Sign-off by: ____ |
