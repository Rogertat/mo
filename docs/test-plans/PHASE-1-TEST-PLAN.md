# Phase 1 — Deploy setup & saved settings (WBS 1.0–1.6)

Status from progress doc: all ✅. Cloud steps (1.4/1.5) run **behind MockAEPClient** today (Platform API 403 → `AEP_MODE=auto` resolves to Mock); live-AEP runs are deferred.

---

## 1.0 Audit/scan hardening
- **What to test:** the existing scan/audit + report (Excel) download still work; export helpers are characterization-locked.
- **Preconditions:** none (DB-free unit tests). Live audit needs a **test website URL** (DEFERRED — not provided).
- **Steps (automated):** 1) `pytest tests/test_audit_excel_export.py` 2) `pytest tests/test_quick_scan_*.py`.
- **Expected:** export produces a loadable `.xlsx` (Summary + Page Results); quick-scan suite green.
- **Manual (runnable now, SQLite):** 1) start app (see Appendix in REPORT). 2) open a project → run a Quick Scan against any public URL → confirm detection results render. 3) download the audit Excel.
- **Status:** Runnable now (automated + manual). Live audit-vs-tagged-page DEFERRED.

## 1.1 Persist deploy settings in DB
- **What to test:** deploy creds/config round-trip through `auto_tag_configure.auto_tag_schema_details` (JSON), read back by the resolvers, incl. the cutover datastream-id swap.
- **Preconditions:** none (in-memory SQLite).
- **Steps:** `pytest tests/test_deploy_settings_persistence.py`.
- **Expected:** settings survive save/load; `resolve_*` read every field; placeholder→real datastream swap persists.
- **Status:** Runnable now (automated).

## 1.2 Step-by-step deploy screen + mock badge
- **What to test:** the deploy step view-model + the "Mock" badge on simulated cloud steps.
- **Preconditions:** frontend deps (`npm ci` in `frontend/`; ts-jest must be present).
- **Steps:** 1) `node_modules\.bin\jest tests/lib/deploy-step-view.test.ts` 2) `tsc --noEmit -p tsconfig.json`.
- **Expected:** 15 tests green; tsc exit 0; cloud steps show a gray **Mock** badge when `result.mock` or AEP not connected.
- **Manual:** drive a deploy in SQLite mode → the cloud steps display the Mock badge.
- **Status:** Runnable now.

## 1.3 Plain error messages
- **What to test:** Adobe/HTTP errors → friendly message + next action (incl. the 403 "Api Key invalid" → "ask your Adobe System Admin…").
- **Steps:** `pytest tests/test_adobe_error_messages.py`.
- **Expected:** 21-row error→code table maps correctly.
- **Status:** Runnable now (automated).

## 1.4 Cloud setup behind mock (schema/field-group/dataset)
- **What to test:** the AEP cloud branch runs datatypes→field-group→schema→dataset via the AEP client; each step flagged `mock` today.
- **Preconditions (mock):** none. **Live (DEFERRED):** real Adobe creds + **"Adobe Experience Platform API" entitlement** on the key + a confirmed **sandbox** (`xerago3`).
- **Steps (mock):** `pytest tests/test_aep_cloud_setup.py`.
- **Expected (mock):** 5 cloud steps run→completed with `mock=true`; manifest carries the created ids.
- **Live pass criteria (DEFERRED):** with entitlement, `AEP_MODE=auto` resolves to RealAEPClient and creates a real schema/dataset in the sandbox; re-verify read-only with `GET schemaregistry/stats` first.
- **Status:** Mock runnable now; **live-AEP DEFERRED**.

## 1.5 Datastream creation + dataset binding ("data link")
- **What to test:** `POST /data/core/edge/configs` + enable AEP service + bind to the Web Event dataset; idempotent reuse.
- **Preconditions (mock):** none. **Live (DEFERRED):** AEP entitlement + sandbox; validate the **Edge Config payload shape read-only** before any live write (unvalidated — FOR MORNING REVIEW).
- **Steps (mock):** `pytest tests/test_aep_datastream.py`.
- **Expected (mock):** builders/parsers correct; idempotent reuse on 409.
- **Status:** Mock runnable now; **live-AEP DEFERRED**; payload shape unvalidated.

## 1.6 Preflight banner on deploy
- **What to test:** "AEP not connected — cloud steps simulated" banner from the 0.1 preflight (and from step `mock` flags when no preflight).
- **Steps:** 1) `pytest tests/test_adobe_preflight.py` (banner cases) 2) `jest tests/lib/aep-preflight-banner.test.ts` 3) `tsc --noEmit`.
- **Expected:** banner shows simulated state, clears when entitled.
- **Manual:** in SQLite mode the deploy screen shows the warning banner (AEP not connected).
- **Status:** Runnable now.
