# AEP / Deploy-Governance — Test Plans (Index)

Test plans for the full multi-phase build tracked in
[../AEP-Implementation-Progress.md](../AEP-Implementation-Progress.md). One file per phase.

| Phase | Plan | Scope | Live deps? |
|---|---|---|---|
| 0 | foundations (see note) | Preflight, AEP client mock/factory, config-driven IDs, CI gate | None — automated unit/mock, already green |
| 1 | [PHASE-1-TEST-PLAN.md](./PHASE-1-TEST-PLAN.md) | Deploy setup & saved settings (1.0–1.6) | Live-AEP for 1.4/1.5 (deferred) |
| 2 | [PHASE-2-TEST-PLAN.md](./PHASE-2-TEST-PLAN.md) | Website tracking / Web SDK (2.0–2.6) | Live-Reactor (test property) + live-AEP datastream (deferred) |
| 3 | [PHASE-3-TEST-PLAN.md](./PHASE-3-TEST-PLAN.md) | Approval & proof (3.1–3.6) | None to run now; 3.3/3.6 live audit needs a test URL (deferred) |
| 4 | [PHASE-4-TEST-PLAN.md](./PHASE-4-TEST-PLAN.md) | Fix one issue / preview / rollback (4.1–4.3) | Live-Reactor (deferred) |

## How to run the automated suite (canonical, no-hang)
From `backend/` with the venv (foreground; `--timeout-method=thread` is required on Windows):
```powershell
& ".\venv\Scripts\python.exe" -u -c "import os,sys,pytest; code=pytest.main(['tests/','--no-cov','-p','no:cacheprovider','--timeout=30','--timeout-method=thread','-ra','-q']); sys.stdout.flush(); sys.stderr.flush(); os._exit(int(code))" 2>&1 | Tee-Object pytest-run.txt
```
**Regression baseline gate:** exactly **67 failed / 1149 passed / 9 skipped** as of 2026-06-25. The 67 are pre-existing (auth/bcrypt + stale `get_db` mocks), unrelated to this work. Any change that moves the *failed* count is a regression.

## Legend
- **Runnable now** — automated (unit/mock) or manually exercisable in SQLite dev mode without Adobe creds.
- **DEFERRED (live)** — needs real Adobe creds + a designated throwaway test Launch property and/or a test website URL and/or an AEP sandbox+datastream entitlement. NEVER run against the 25 live client Launch properties.

## Phase 0 note
Foundations (0.1 preflight, 0.2 AEP client + Mock, 0.3 mode factory, 0.4 config IDs, 0.5 harness/CI) are covered by automated tests `test_adobe_preflight`, `test_aep_client`, `test_aep_mode_factory`, `test_aep_config`, `test_aep_test_harness` — all green in the suite, no live deps. Re-run via the canonical command above.
