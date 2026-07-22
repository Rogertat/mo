# TrueMeasure — Core Product Reliability Implementation Plan

> **Audience:** Product architects, engineering leads, frontend/backend developers, QA  
> **Repository:** `e:\TrueMeasure\Acclerator-XDR-Web-App`  
> **Purpose:** Close the confirmed core-product wiring, proof, safety, and UX gaps without breaking the existing Scan → Audit → Connect → Heal → Publish → Rollback behavior or the platform-plugin architecture.  
> **Testing:** Backend pytest · Frontend Jest · E2E Playwright  
> **Delivery rule:** Implement one release at a time. Stop after every release, run its full gate, and obtain approval before continuing.

---

## 1. Scope

This plan implements only the confirmed product gaps:

1. Automated deferred prove-after-heal for Adobe Launch, GTM, and AEP Web SDK.
2. Truthful heal states: Published/Unverified → Verifying → Verified/Failed/Inconclusive.
3. Unified manual and scheduled re-check using platform proof drivers.
4. Correct row/subpage URL persistence for proof.
5. Working Approvals / My Requests navigation.
6. Mandatory AEP preview and preview-fingerprint enforcement.
7. Safe handling and completion of AEP Tier-2 firing corrections and rollback.
8. Clear live-versus-simulated AEP datastream status.
9. Unit, integration, component, and E2E regression coverage.

### Explicitly excluded

- Adding any new platform.
- Changing the platform architecture to support a specific future vendor.
- Durable/Redis job infrastructure, HA, tenancy, secret encryption, branding, or other enterprise-readiness work.
- Full Adobe Experience Platform features such as RTCDP, Journeys, Destinations, or Identity Graph.
- Rewriting the existing audit, heal, publish, or rollback engines.

The existing plugin architecture remains unchanged: `HealOrchestrator` resolves a platform through `PlatformRegistry`, then uses the platform's heal, proof, publish, and rollback implementations.

---

## 2. Current confirmed behavior

### Working and preserved

- Scan, audit, connect, heal, publish, and rollback are wired for Launch, GTM, and AEP Web SDK.
- `IProofDriver` implementations exist for all three platforms.
- Launch and AEP expose dedicated proof endpoints.
- GTM has a proof driver capable of checking `dataLayer` and GA4 collection.
- AEP correlation IDs and negative-control proof logic already exist.
- AEP preview API and preview fingerprint generation already exist.
- Approvals APIs and the Approvals page already exist.

### Gaps this plan closes

- Normal heal triggers do not automatically run proof.
- Launch frontend explicitly sends `auto_verify: false`.
- Launch/AEP backend triggers set `skip_proof: True`; GTM supplies no proof opt-in.
- Scheduled re-check is disabled by default and usually checks platform presence, not the healed interaction.
- AEP proof may target the project root instead of the healed subpage.
- Unverified deployments can appear green and “Auto Healed.”
- Launch can remain indefinitely in “Verifying…” when the verification path is disabled.
- GTM and AEP have no normal post-heal proof UX.
- Approvals/My Requests route and sidebar entry are commented out while editor flows link to them.
- AEP preview display and preview-required checks are commented out.
- Live AEP Tier-2 correction and restoration raise `NotImplementedError`.
- AEP cloud operations can be simulated without enough warning in the main heal flow.

---

## 3. Architecture decision

### 3.1 Target closed loop

```mermaid
flowchart LR
  A[Audit failure] --> B[Preview heal]
  B --> C[Approve / confirm]
  C --> D[Heal]
  D --> E[Publish]
  E --> F[Published - unverified]
  F --> G[Deferred proof job]
  G --> H{Proof result}
  H -->|Pass| I[Verified]
  H -->|Definitive mismatch| J[Failed]
  H -->|Blocked / no evidence| K[Inconclusive]
  J --> L{Rollback policy}
  L -->|Manual review| M[Keep or roll back]
  L -->|Explicit auto rollback| N[RollbackOrchestrator]
  I --> O[Scheduled regression proof]
```

### 3.2 Why proof is deferred

Proof must not block the publish request while CDN/library/container changes propagate. The deploy finishes first, then a deferred proof task runs against the exact healed URL and expected tracking contract.

Use the existing job/scheduler abstractions. Do not add a second orchestration stack and do not introduce Redis in this plan.

### 3.3 Proof result contract

Use one canonical internal result shape for all platforms:

```json
{
  "status": "verified | failed | inconclusive",
  "platform": "launch | gtm | aep_websdk",
  "implementation_id": "string",
  "heal_url": "https://example.com/exact-page",
  "attempts": 3,
  "verified_at": "ISO-8601",
  "correlation_id": "optional-platform-correlation",
  "evidence": {},
  "errors": []
}
```

Existing platform-specific details remain inside `evidence`. Existing endpoint response fields remain valid; the canonical contract is additive.

### 3.4 Canonical lifecycle states

Use string constants, not enums:

- `DEPLOYING`
- `PUBLISHED_UNVERIFIED`
- `VERIFYING`
- `VERIFIED`
- `PROOF_FAILED`
- `PROOF_INCONCLUSIVE`
- `ROLLBACK_PENDING`
- `ROLLED_BACK`

Compatibility mapping:

- Existing `completed` after publish → `PUBLISHED_UNVERIFIED` unless proof passed.
- Existing `passed`, `PASS`, or `verified` → `VERIFIED`.
- Existing `failed`, `FAIL`, or `proof_failed` → `PROOF_FAILED`.
- Existing `skipped`, `unverifiable`, `LOW_CONFIDENCE`, timeout, bot block, or missing session → `PROOF_INCONCLUSIVE`.

No existing API field is removed. New canonical status fields are additive during rollout.

### 3.5 Rollback policy

- Default: do not auto-rollback.
- `PROOF_FAILED`: show evidence and allow admin rollback.
- `PROOF_INCONCLUSIVE`: never auto-rollback.
- Optional `rollback_on_fail=true`: allowed only for a definitive proof failure, never for inconclusive proof.

---

## 4. Delivery strategy

| Release | Goal | Risk | Depends on |
|---------|------|------|------------|
| 0 | Baseline tests and Playwright foundation | Low | None |
| 1 | Truthful statuses and immediate safety gates | Low–Moderate | Release 0 |
| 2 | Approvals/My Requests wiring | Low | Release 0 |
| 3 | AEP preview enforcement | Moderate | Releases 0–1 |
| 4 | Canonical proof contract and deferred orchestrator | Major | Releases 0–1 |
| 5 | Platform proof wiring: Launch → AEP → GTM | Major | Release 4 |
| 6 | Unified manual/scheduled re-check | Moderate | Release 5 |
| 7 | AEP Tier-2 live correction and rollback | Major | Release 3 |
| 8 | Live/simulated AEP UX and final E2E regression | Moderate | Releases 3–7 |

Every release is independently testable and deployable behind flags where noted.

---

## 5. Release 0 — Characterization tests and Playwright foundation

### Objective

Lock current API and UI behavior before changing proof or status semantics.

### Tasks

#### 0.1 Backend characterization tests

Add or extend:

- `backend/tests/test_heal_orchestrator.py`
- `backend/tests/test_deploy_recheck.py`
- `backend/tests/test_aep_heal_recheck_dispatch.py`
- `backend/tests/test_deploy_request_routes.py`

Cover:

1. Current heal response shape for all three platforms.
2. Proof remains skipped when explicitly configured.
3. Existing manifest and rollback payloads are unchanged.
4. Existing manual re-check response remains accepted.
5. Legacy completion details without proof fields still deserialize.

#### 0.2 Frontend Jest characterization tests

Add or extend:

- `frontend/tests/lib/audit-heal-records-adobe.test.ts`
- `frontend/tests/lib/audit-heal-records-aep.test.ts`
- `frontend/tests/lib/approvals-status.test.ts`
- `frontend/tests/lib/aep-heal-preview.test.ts`

Capture existing status normalization, heal history merging, approval request replay, and preview request bodies before changing them.

#### 0.3 Add Playwright test infrastructure

The repository currently has no `@playwright/test` configuration.

Add:

- `frontend/playwright.config.ts`
- `frontend/e2e/fixtures/auth.ts`
- `frontend/e2e/fixtures/vendor-api.ts`
- `frontend/e2e/smoke.spec.ts`

Update `frontend/package.json`:

- Add `@playwright/test` as a dev dependency.
- Add `test:e2e` and `test:e2e:ui` scripts.

E2E tests must mock Adobe/Google HTTP boundaries. Live vendor smoke tests remain a separate opt-in suite and must never run in normal CI.

### Release 0 acceptance criteria

- Existing backend tests pass unchanged.
- Existing Jest suite passes unchanged.
- Playwright opens the app, signs in with a test fixture, and reaches audit results.
- No production code behavior changes.

### Gate

```powershell
cd e:\TrueMeasure\Acclerator-XDR-Web-App\backend
pytest tests/test_heal_orchestrator.py tests/test_deploy_recheck.py tests/test_aep_heal_recheck_dispatch.py tests/test_deploy_request_routes.py -q

cd ..\frontend
npm test -- --runInBand
npm run build
npm run test:e2e -- smoke.spec.ts
```

Stop and review before Release 1.

---

## 6. Release 1 — Truthful heal status and immediate safety

> **Status:** implemented — reviewed; Release 2 started.

### Objective

Stop presenting a successful publish as proof that runtime tracking is working.

### Backend tasks

1. Add canonical status normalization as a pure utility under `backend/core/heal/`.
2. After publish without proof, return/persist `PUBLISHED_UNVERIFIED`.
3. Preserve legacy `status` values where callers depend on them; add `verification_status`.
4. Map proof `skipped`/`unverifiable` to `PROOF_INCONCLUSIVE`, not success.
5. Do not change rollback eligibility based only on the new display status.

### Frontend tasks

Update:

- `frontend/lib/audit-heal-records.ts`
- `frontend/components/audit-heal-status-cell.tsx`
- `frontend/components/gtm-deploy-progress-dialog.tsx`
- `frontend/components/audit-results-real.tsx`

Required UX:

- Green only for `VERIFIED`.
- Blue/neutral for `PUBLISHED_UNVERIFIED` and `VERIFYING`.
- Amber for `PROOF_INCONCLUSIVE`.
- Red for `PROOF_FAILED`.
- Replace generic “Auto Healed” with “Published — verification pending” when no proof exists.
- Never leave Launch at “Verifying…” unless an actual proof job exists.
- Keep “Deploy completed” separate from “Tracking verified.”

### Unit tests

- Status mapping for every legacy and canonical value.
- Unknown status never renders green.
- `unverifiable` renders Inconclusive.
- Publish success without proof renders Published/Unverified.
- Rollback history labels remain unchanged.

### E2E test

Mock a successful publish with no proof and assert:

1. UI does not show “Verified.”
2. UI shows “Published — verification pending.”
3. Rollback remains available.

### Release 1 acceptance criteria

- No unverified row appears green or verified.
- Existing heal and rollback actions still work.
- API compatibility tests remain green.

Stop and review before Release 2.

---

## 7. Release 2 — Approvals / My Requests wiring

> **Status:** implemented — reviewed; Release 3 started.

### Objective

Complete the editor → admin → deploy flow already implemented in APIs and page code.

### Tasks

1. Re-enable `/approvals` in `frontend/src/App.tsx`.
2. Re-enable role-aware Approvals/My Requests entry in `frontend/components/app-sidebar.tsx`.
3. Keep existing role behavior:
   - Editor: view/cancel own pending requests.
   - Admin: approve, reject, and run approved requests.
   - Viewer: no deploy-request actions.
4. Ensure the audit-results messages link directly to `/approvals`.
5. Preserve existing polling/refresh behavior and pending badge.
6. Do not change backend approval semantics or request payloads.

### Unit/component tests

- Route resolves for Admin and Editor.
- Correct sidebar label by role.
- Viewer does not see the item.
- Editor sees only permitted actions.
- Admin Approve & Run replays the saved platform request.
- Cancelled request cannot be run.

### Integration tests

Extend `backend/tests/test_deploy_request_routes.py`:

1. Editor submits heal request.
2. Admin approves.
3. Admin runs.
4. Request transitions through expected statuses.
5. Rollback request follows the same gate.

### Playwright E2E

`editor submits → admin opens Approvals → approves → runs → deploy progress starts`.

Use mocked vendor APIs and two authenticated browser contexts.

### Release 2 acceptance criteria

- No message points to an unreachable My Requests page.
- The full approval flow is reachable without manually calling APIs.
- Direct admin deployment behavior remains unchanged.

Stop and review before Release 3.

---

## 8. Release 3 — Mandatory AEP preview and fingerprint enforcement

> **Status:** implemented — reviewed; Release 4 started.

### Objective

Restore the existing preview-then-apply safety model without breaking old API clients immediately.

### Frontend tasks

In `frontend/components/audit-results-real.tsx`:

1. Re-enable preview fetch when the AEP confirmation dialog opens.
2. Re-enable the preview panel.
3. Disable Confirm & Apply while preview is loading, missing, failed, or `nothing_to_do`.
4. Send `preview_fingerprint` on every direct AEP apply.
5. On stale-fingerprint conflict, refresh preview and require another confirmation.
6. Show skipped/unhealable scenarios before apply.
7. Keep Cancel side-effect free.

### Backend tasks

In `backend/controllers/autotag_controller.py`:

1. Add a temporary compatibility mode:
   - Stage A: missing fingerprint logs/warns but remains accepted for old clients.
   - Stage B: direct AEP apply requires fingerprint.
2. Always reject a supplied stale or mismatched fingerprint.
3. Approval replay must regenerate or validate its plan immediately before apply.
4. Never trust a frontend-only plan.

### Unit tests

- Preview request includes selected rows, URL, schema, environment, and issue types.
- Confirm disabled until preview succeeds.
- `nothing_to_do` cannot deploy.
- Missing fingerprint behavior under compatibility/enforcement flags.
- Stale fingerprint returns conflict and writes nothing.
- Preview equals applied plan.

### Playwright E2E

1. Open AEP heal.
2. Observe preview.
3. Cancel and verify no mutation request.
4. Reopen, confirm, and assert fingerprint included.
5. Simulate stale plan and verify forced refresh.

### Release 3 acceptance criteria

- AEP cannot be directly applied through the normal UI without a reviewed current preview.
- Existing API clients have a documented transition window.
- Launch/GTM behavior is unchanged.

Stop and review before Release 4.

---

## 9. Release 4 — Canonical deferred proof orchestration

> **Status:** implemented — awaiting review approval before Release 5.

### Objective

Provide one platform-neutral mechanism for scheduling, running, and persisting proof.

### Backend design

Add focused modules under `backend/core/proof/`:

- `contracts.py` — canonical request/result models and status normalization.
- `orchestrator.py` — resolve platform plugin and run proof.
- `scheduler.py` — defer proof using the existing job abstraction.
- `persistence.py` — update existing completion/manifest JSON and verification records.

Do not place vendor logic in these modules.

### Proof request must contain

- `implementation_id`
- `config_id`
- `project_id`
- canonical platform id
- exact `heal_url`
- healed row keys/scenario IDs
- expected contracts/heal plan
- correlation ID when supported
- publish environment and published artifact ID/version
- attempt policy
- optional consent/session profile reference

### Orchestrator behavior

1. Validate required proof context.
2. Persist `VERIFYING`.
3. Resolve `PlatformRegistry.get(platform).proof`.
4. Wait/poll until the published artifact is available.
5. Run targeted interaction proof with retries.
6. Normalize platform result.
7. Persist proof evidence.
8. Update row/history status.
9. Invoke rollback only when explicitly configured and proof definitively failed.

### Compatibility

- Keep `/adobe/heal/runtime-proof` and `/aep/heal-runtime-proof`.
- Route them internally through the canonical proof service where possible.
- Do not remove existing response fields.
- Add a generic internal/manual proof endpoint only if required by the UI; avoid three new duplicate orchestration paths.

### Unit tests

- Platform registry resolution.
- Retry/backoff behavior.
- Publish-readiness timeout.
- PASS/FAIL/LOW_CONFIDENCE/unverifiable normalization.
- Inconclusive never auto-rolls back.
- Definitive failure rolls back only when policy is enabled.
- Exact URL and expected contract reach the driver unchanged.
- Duplicate proof request is idempotent.

### Integration tests

Fake all three platform plugins and assert:

`heal → publish → PUBLISHED_UNVERIFIED → VERIFYING → normalized result → persisted evidence`.

### Release 4 acceptance criteria

- One shared proof orchestration path exists.
- Vendor-specific evidence remains isolated in plugins.
- Existing heal/publish response contracts remain valid.
- Proof can be enabled per platform/project without enabling all customers.

Stop and review before Release 5.

---

## 10. Release 5 — Wire platform proof drivers

> **Status:** 5A (Launch) + 5B (AEP) + 5C (GTM) implemented — awaiting review before Release 6.

Implement and release one platform at a time.

### 5A. Adobe Launch

#### Tasks

1. Reuse existing Launch runtime proof; do not default to a full re-audit.
2. Enable deferred proof behind a new project/environment flag.
3. Stop frontend from hardcoding `auto_verify: false`; derive it from policy.
4. Verify:
   - interaction performed,
   - expected `/b/ss/` beacon,
   - required event/eVar mapping,
   - correlation where available.
5. Persist evidence and score delta.

#### Tests

- Existing `test_adobe_heal_runtime_proof.py`.
- Existing Launch proof-driver tests.
- New trigger-to-deferred-proof integration test.
- Jest test for Launch status transition.
- Playwright Launch mocked heal → verified flow.

### 5B. AEP Web SDK

#### Tasks

1. Persist row `source_url` / selected `heal_url` before project root fallback.
2. Run existing AEP proof with the persisted heal plan and correlation ID.
3. Verify:
   - expected Edge event type,
   - correlation field,
   - required XDM values,
   - negative control,
   - readable Edge rejection handling.
4. Expose evidence in normal heal history.

#### Tests

- Exact subpage URL precedence.
- Missing URL/correlation → Inconclusive.
- Two matching correlated attempts → Verified.
- Event without correlation → Inconclusive.
- Edge rejection cannot produce Verified.
- Negative-control bleed → Failed.
- Playwright AEP mocked Edge request flow.

### 5C. GTM

#### Tasks

1. Invoke the existing `GtmProofDriver` from deferred proof orchestration.
2. Use expected events from healed rows/contracts.
3. Verify both `dataLayer` and GA4 `g/collect` where required.
4. Return Inconclusive for consent/auth/bot blocks instead of false failure.
5. Add first-class proof result UX; avoid making XRapper Validate the hidden heal proof mechanism.

#### Tests

- Existing `test_gtm_proof_driver.py`.
- Missing expected event → Failed.
- GTM/GA4 absent → Failed only when page execution was valid.
- Consent blocked → Inconclusive.
- Expected event in `dataLayer`/`g/collect` → Verified.
- Playwright GTM mocked heal → verified flow.

### Release 5 acceptance criteria

- All three normal heal paths can transition to Verified without manual site inspection.
- A platform can be disabled independently with a kill switch.
- Manual proof remains available.
- No platform-specific branching is added to the shared proof orchestrator.

Stop and review before Release 6.

---

## 11. Release 6 — Unified manual and scheduled re-check

> **Status:** implemented — awaiting review before Release 7.

### Objective

Make re-check mean “prove the healed interaction still works,” not merely “the platform script exists.”

### Tasks

1. Refactor manual and scheduled re-check to call the canonical proof orchestrator when heal proof context exists.
2. Preserve presence-only scan as a fallback for legacy deploys without row contracts.
3. Store scheduled proof results in the same proof history exposed to the UI.
4. Use exact `heal_url`; project root is fallback only.
5. Display last verified time and regression state.
6. Keep scheduling flags as kill switches during rollout.

### Unit/integration tests

- Legacy request without proof context uses presence fallback.
- Modern request uses platform proof driver.
- Manual and scheduled calls produce the same normalized result shape.
- AEP scheduled proof no longer uses a separate invisible persistence path.
- Regression from Verified to Failed is recorded without deleting earlier evidence.
- Repeated re-check is idempotent.

### Playwright E2E

1. Heal becomes Verified.
2. Mock tracking removal.
3. Trigger re-check.
4. UI shows regression detected and offers rollback/manual review.

### Release 6 acceptance criteria

- Launch, GTM, and AEP re-check use equivalent semantics.
- Presence-only fallback is visibly labelled.
- Scheduled results are visible in the product.

Stop and review before Release 7.

---

## 12. Release 7 — AEP Tier-2 firing correction and rollback

> **Status:** Release 7 (7A gate, 7B live correction, 7C restoration, Tier-2 count-based proof hook) implemented — awaiting review before Release 8.

### Objective

Prevent the product from offering a live fix that ends in `NotImplementedError`, then complete the capability safely.

### 7A. Immediate fail-safe gate

Before implementing live correction:

1. Mark Tier-2 `correct_firing` as unavailable for real clients.
2. Preview must display “manual fix required” rather than “will adjust.”
3. Confirm must not enqueue unsupported actions.
4. Mock/test mode may retain simulated behavior with a visible Simulated label.

This gate ships before 7B.

### 7B. Implement live correction

In `backend/core/platform/aep_websdk/tags_client.py` and AEP heal modules:

1. Read live rule inventory.
2. Identify the exact misfiring rule and component revision.
3. Capture a complete pre-snapshot.
4. Apply the smallest correction; do not recreate unrelated rules.
5. Attach corrected revisions to the intended library.
6. Publish through the existing AEP publish path.
7. Record updated IDs/revisions in manifest.
8. Proof must target the corrected event.

### 7C. Implement restoration

1. Restore pre-snapshot revision/configuration.
2. Republish through existing rollback orchestration.
3. Prove the erroneous event no longer fires.
4. Preserve audit history.

### Unit tests

- Deterministic rule selection.
- Ambiguous match returns safe failure.
- No matching rule returns manual-fix result.
- Pre-snapshot includes every changed component.
- Correction changes only targeted settings.
- Restore exactly reconstructs prior settings.
- Partial vendor failure leaves recoverable manifest evidence.

### Integration tests

Mock Reactor:

`inventory → preview → correction → publish → proof → rollback → republish → negative proof`.

### Playwright E2E

Use mocked Reactor and Edge:

1. Audit reports duplicate/wrong firing.
2. Preview identifies adjustment.
3. Apply corrects it.
4. Proof passes.
5. Rollback restores original behavior.

### Release 7 acceptance criteria

- Production cannot reach `NotImplementedError`.
- Unsupported/ambiguous cases fail safely before writes.
- Every live correction is reversible and proven.

Stop and review before Release 8.

---

## 13. Release 8 — Live/simulated AEP UX and final regression

> **Status:** Release 8 (live/simulated AEP UX) implemented — awaiting review (scheduled regression E2E still pending).

### Objective

Ensure users cannot confuse mock/simulated cloud setup with live customer configuration.

### Tasks

1. Carry `mode: live | simulated` through connect, preview, apply, progress, and history.
2. For real customer projects:
   - require strict live datastream/schema binding, or
   - stop before apply with an actionable error.
3. Show Simulated prominently in the main confirmation dialog, not only the process page.
4. Never use a mock ID as if it were a live datastream ID.
5. Keep mock mode available for tests and demos.
6. Complete cross-platform accessibility and status-copy review.

### Unit/component tests

- Strict live blocks mock fallback.
- Demo mode permits mock and labels every affected step.
- Preview accurately reports datastream bind mode.
- History retains live/simulated mode.
- No green Verified state can be produced from simulated vendor proof in a live project.

### Final Playwright suites

- Launch: audit → heal → publish → verify → rollback.
- GTM: audit → heal → publish → verify → rollback.
- AEP: preview → heal → publish → verify → rollback.
- Editor/Admin approval journey.
- Failed proof journey.
- Inconclusive proof journey.
- Scheduled regression journey.
- Simulated AEP journey.

### Release 8 acceptance criteria

- Product status and wording match actual evidence.
- All three platforms use one closed-loop lifecycle.
- Mock/live behavior is impossible to confuse.
- Full unit, integration, build, and E2E gates pass.

---

## 14. Test matrix

| Capability | Backend unit | Backend integration | Frontend Jest | Playwright |
|------------|--------------|---------------------|---------------|------------|
| Canonical statuses | Required | Required | Required | Required |
| Approvals routing | Existing API tests | Editor→Admin replay | Required | Required |
| AEP preview | Preview/fingerprint | Preview→apply | Required | Required |
| Deferred proof orchestration | Required | Fake plugin lifecycle | Status UI | Required |
| Launch proof | Existing + extensions | Trigger→driver | Required | Required |
| GTM proof | Existing + extensions | Trigger→driver | Required | Required |
| AEP proof | Existing + extensions | Trigger→driver | Required | Required |
| Scheduled/manual re-check | Required | Unified path | History UI | Required |
| Tier-2 correction | Required | Mock Reactor lifecycle | Preview/status | Required |
| Live/simulated state | Required | Strict-live path | Required | Required |

### Test policy

- No new or changed pure function without a unit test.
- No controller/orchestrator wiring change without an integration test.
- No user-visible state change without a Jest component/library test.
- Every critical user flow must have a Playwright test.
- Vendor APIs are mocked in CI.
- Live Adobe/Google smoke tests use designated non-production properties/containers and run only when explicitly invoked.

---

## 15. Backward-compatibility controls

1. Do not remove or rename existing routes.
2. Add canonical status fields before changing legacy status meanings.
3. Accept legacy records without proof metadata.
4. Keep platform-specific proof endpoints while routing logic internally through shared orchestration.
5. Roll out mandatory AEP fingerprint in warning mode before enforcement.
6. Keep per-platform proof kill switches.
7. Keep presence-only re-check for legacy records, clearly labelled.
8. Do not modify manifest keys used by rollback; add proof metadata alongside them.
9. Do not make proof failure equivalent to deploy failure.
10. Do not auto-rollback unless explicitly configured.

---

## 16. Feature flags and rollout

Recommended flags:

- `HEAL_PROOF_ENABLED`
- `LAUNCH_HEAL_PROOF_ENABLED`
- `GTM_HEAL_PROOF_ENABLED`
- `AEP_HEAL_PROOF_ENABLED`
- `AEP_HEAL_PREVIEW_REQUIRED`
- `AEP_LIVE_CORRECTION_ENABLED`
- `HEAL_PROOF_ROLLBACK_ON_FAIL`
- `HEAL_RECHECK_PROOF_ENABLED` (Release 6 master switch for interaction proof during re-check)

Rollout:

1. Local/mock.
2. Automated test environment.
3. Designated Launch development property.
4. Designated GTM workspace/container.
5. Designated AEP Tags property/datastream.
6. One supervised pilot per platform.
7. Default-on proof after false-positive/false-negative review.

Each flag needs:

- default value,
- owner,
- enablement criteria,
- kill procedure,
- removal date after stable rollout.

---

## 17. Definition of done

The implementation is complete only when:

1. A normal Auto Heal never appears Verified without runtime evidence.
2. Launch, GTM, and AEP can automatically prove the healed interaction.
3. Failed and Inconclusive are distinct.
4. Exact healed URLs are used.
5. Scheduled/manual re-check reuse the same proof semantics.
6. Editors and admins can complete the approval journey in the UI.
7. AEP direct apply requires a current reviewed preview.
8. Production cannot invoke an unimplemented Tier-2 correction.
9. Live and simulated AEP operations are unmistakable.
10. Rollback behavior and existing API contracts remain intact.
11. Backend pytest, frontend Jest, production build, and Playwright E2E suites pass.
12. Live smoke evidence exists for each enabled platform using non-production vendor resources.

---

## 18. Implementation checkpoints

For every release:

1. **Propose** exact files and behavior changes.
2. **Approve** scope before editing.
3. **Write failing tests first.**
4. **Implement the minimum change.**
5. **Run targeted tests.**
6. **Run broader regression tests.**
7. **Review** API/UI behavior and evidence.
8. Mark the release `[COMPLETE]`.
9. Stop and request approval for the next release.

Do not combine releases in one implementation session.

---

## 19. First implementation task

Start with **Release 0 only**.

Deliverables:

1. Characterization tests for current heal/proof/re-check contracts.
2. Playwright installation and smoke configuration.
3. One smoke test reaching audit results with mocked APIs.
4. No production behavior changes.

After Release 0 passes, stop. Release 1 must not begin without review and approval.
