# Phase 2 — Website tracking / Web SDK (WBS 2.0–2.6)

Status from progress doc: all ✅, built behind mocks (`TAGS_MODE=mock`, default; **no `auto`**). Tags/Launch (Reactor) works with real creds, so 2.1–2.4 are **live-testable on a designated throwaway test property** — DEFERRED until one is chosen. The 25 visible Launch properties are **live client production — never write to them**.

---

## 2.0 Path unification (Web SDK + Tags sub-flow)
- **What to test:** the Web SDK deploy path also runs a Tags sub-flow (property → alloy extension → XDM data elements → Web SDK rules → build/publish) on one deploy.
- **Preconditions (mock):** none.
- **Steps:** `pytest tests/test_tags_client.py tests/test_websdk_tags_setup.py`.
- **Expected:** unified cloud+Tags flow runs behind mocks; branch selection correct.
- **Status:** Mock runnable now; live unified E2E DEFERRED.

## 2.1 Web SDK (alloy) extension install
- **What to test:** install the alloy extension bound to the datastream id.
- **Preconditions (live):** real Adobe creds + **designated test Launch property** + `TAGS_MODE=live`.
- **Steps (mock):** `pytest tests/test_websdk_extension.py tests/test_tags_client.py`.
- **Live steps (DEFERRED):** 1) set `TAGS_MODE=live` + test property id. 2) run the deploy. 3) in the Reactor UI confirm the alloy extension exists with `edgeConfigId` = the datastream id. 4) delete it (cleanup).
- **Pass criteria:** extension present with correct settings; idempotent reuse on re-run.
- **Status:** Mock runnable now; **live-Reactor DEFERRED**.

## 2.2 Goal-driven Web SDK rules + XDM data elements
- **What to test:** alloy "send event" actions with XDM payloads + XDM data elements from goals.
- **Preconditions (live):** as 2.1. **Payload shapes are best-effort-to-spec, NOT live-validated** (FOR MORNING REVIEW).
- **Steps (mock):** `pytest tests/test_websdk_rules.py`.
- **Live steps (DEFERRED):** create rule + data element on the test property; verify the send-event action's XDM shape in Reactor; delete.
- **Status:** Mock runnable now; **live-Reactor DEFERRED + payload validation owed**.

## 2.3 Build + publish library (Web SDK)
- **What to test:** create library → build → publish to **staging** on the test property.
- **Preconditions (live):** as 2.1. The publish-to-staging transition is not live-validated (FOR MORNING REVIEW).
- **Steps (mock):** `pytest tests/test_websdk_publish.py`.
- **Live steps (DEFERRED):** build + publish to staging; confirm library status + environment.
- **Status:** Mock runnable now; **live-Reactor DEFERRED**.

## 2.4 Environments + host check
- **What to test:** validate the target stage has an environment with a host assigned, pre-publish.
- **Steps (mock):** `pytest tests/test_websdk_environments.py`.
- **Live steps (DEFERRED):** read environments on the test property; assert ready.
- **Status:** Mock runnable now; live read-only DEFERRED.

## 2.5 "Ready" status indicator
- **What to test:** per-area readiness from the saved manifest (cloud / datastream / extension / rules / publish); flips simulated→live when real ids land.
- **Steps:** 1) `pytest tests/test_deploy_readiness.py` 2) `jest tests/lib/deploy-readiness.test.ts` 3) `tsc --noEmit`.
- **Status:** Runnable now (automated).

## 2.6 End-to-end link (cloud ↔ tag)
- **What to test:** the cloud datastream id flows into the Web SDK extension `edgeConfigId`.
- **Preconditions (live):** AEP entitlement (real datastream) + test property.
- **Steps (mock):** `pytest tests/test_end_to_end_link.py`.
- **Expected (mock):** captured alloy `edgeConfigId` == cloud datastream id.
- **Status:** Mock runnable now; **live-AEP E2E DEFERRED**.
