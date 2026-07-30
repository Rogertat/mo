# CDP Pending Implementation Plan

**Purpose:** Single backlog for all CDP / scan-type work **not yet shipped** in production.  
**Source of truth for “what exists today”:** [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md)  
**Full phase spec:** [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md)  
**Frozen verification terms (Tag Scan):** [`cdp-scan-contract.md`](./cdp-scan-contract.md)

**Last updated:** 2026-07-30 (full code audit; completeness % added)

**Step-by-step checklist:** [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md) — numbered gaps (G-001…) and 30 implementation steps.

---

## 1. Executive summary

| Area | Status | Completeness | Priority |
|------|--------|--------------|----------|
| **Tag Scan verification slice (TS-0 → TS-7)** | **DONE** | 100% | — |
| **Tag Scan product (container parse + XDR map + API/UI)** | **DONE** | 98% | — |
| **Phase 0 — Baselines & GO/NO-GO** | **PARTIAL** | 55% | P0 (measured runs still empty) |
| **Phase 1 — Shared foundation (DB ledger, router flags)** | **DONE (code)** | 93% | P0 residual: durable enqueue / attempts |
| **Phase 2 — CDP runtime + shadow compare** | **PARTIAL** | 67% | P1 |
| **Phase 3 — Deep discovery (CDP BFS)** | **PARTIAL** | 65% | P1 |
| **Phase 4 — Durable Celery Deep Scan** | **PARTIAL** | 52% | P1 (default OFF) |
| **Phase 5 — Interactions / journeys** | **PARTIAL** | 78% | P1 |
| **Phase 6 — Aggregation + EV + gate** | **PARTIAL** | 74% | P1 (finish wired; engine feed-through open) |
| **Phase 7 — Deep UI + measured SLA** | **PARTIAL** | 78% | P1 (UI done; 50/200/800 measured open) |
| **Phase 8 — Page Scan product** | **DONE (code)** | 95% | — |
| **Phase 9 — Tag Scan optional extensions** | **NOT DONE** | ~6% | P3 |
| **Phase 10 — Playwright retirement** | **NOT DONE** | 0% | P4 (after parity) |
| **Documentation hygiene** | **DONE** | 100% | — |
| **Phases 0–9 overall** | — | **~77%** | — |

**Critical remaining path:** measured Phase 0 baselines → durable Deep cutover (`AUDIT_DEEP_DURABLE_ORCHESTRATION`) → engine feed-through / shadow suite → measured 50/200/800 → Phase 10 Playwright retirement.

Tag Scan verification is **out of the critical path** for Deep migration but shares contracts and ExactValidation primitives.

---

## 2. Completed work (do not re-implement)

Use this section to avoid duplicate effort.

### 2.1 Tag Scan product

- `TagScanService` — container discovery, Adobe/GTM/AEP parse, XDR mapping.
- API + UI scan type selection; results in `technical_details.tag_scan`.
- Frontend summary, badges, exports (`tag-scan-summary.tsx`, `tag-scan-results.ts`).

### 2.2 Tag Scan verification slice (TS-0 → TS-7)

| Phase | Deliverable | Location |
|-------|-------------|----------|
| TS-0 | Contract freeze | `cdp-scan-contract.md`, `verification_contract.py` |
| TS-1 | Coverage ledger | `coverage/tag_scan_ledger.py` |
| TS-2 | Completeness gate | `coverage/completeness_gate.py` |
| TS-3 | EV concurrency safety | `validate/exact_validation_result.py`, `contract_checker.py`, `orchestrator.py` |
| TS-4 | Container → EV adapter | `tag_scan/exact_validation_adapter.py` |
| TS-5 | Service wiring | `tag_scan/service.py` (`ledger → EV → gate → persist`) |
| TS-6 | Frontend + exports | `tag-scan-summary.tsx`, `audit-export-utils.ts` |
| TS-7 | Exit gate tests | `test_tag_scan_verification_exit_gate.py`, `run_tag_scan_verification_test_gate.ps1` |

**Test gates (green):**

```powershell
.\backend\scripts\run_tag_scan_verification_test_gate.ps1
.\frontend\scripts\run_tag_scan_verification_test_gate.ps1
```

### 2.3 Partial / complete platform pieces (reuse, extend — do not rebuild)

- `scan_types.py`, `ScanRouter`, `CDP_SCAN_TYPES_ENABLED` — routes all three scan types; still in-process by default.
- `PageScanService` — CDP-direct via `page_scan/cdp_runner.py` (not legacy orchestrator); gate + EV wired.
- `DeepScanService` — CDP BFS default ON (`AUDIT_DEEP_CDP_DISCOVERY`); durable prep opt-in (`AUDIT_DEEP_DURABLE_ORCHESTRATION` default OFF).
- `audit_celery_app.py`, `audit_tasks.py` — Celery scaffolding; `scan_page_task` **real when nodriver**; not production default cutover.
- `cdp_bfs_crawler.py`, `inventory_reconciler.py`, `inventory_cache.py`, `frontier.py` — Deep discovery stack.
- `cdp_slice` + collectors + supervisor — engine-gated via `AUDIT_BROWSER_ENGINE=nodriver|cdp`.
- `models/scan_execution.py` + `ledger_repository.py` — production page/interaction writes; attempt/retention gaps remain.
- `evaluate_deep_scan_gate` / `evaluate_page_scan_gate` — **wired** on `runtime_finish` / `RuntimeScanSession`.
- `aggregation/exact_validation_adapter.py` + `runtime_finish.py` — **production finish path** (not tests-only).
- Journeys — `journey_runner` / `journey_executor` wired on Deep/Page.

---

## 3. Pending implementation by phase

Each subsection lists **stories**, **key files**, **dependencies**, and **exit gate**. Detail and acceptance criteria live in `CDP_SCAN_IMPLEMENTATION_PLAN.md` unless noted.

---

### Phase 0 — Baseline, safety, and contract freeze

**Status:** PARTIAL (55%) — docs/ADR exist; measured runs empty  
**Depends on:** Nothing  
**Production impact:** None (measurement + ADR only)

| Story | Work | Deliverables |
|-------|------|--------------|
| E0-S1 | Reproducible Playwright baselines (1/5 URL page-like, 10/50 page audits) | `docs/benchmarks/playwright-baseline.json`, `docs/benchmarks/README.md` |
| E0-S2 | Terminology freeze for **platform-wide** scan (extend Tag Scan contract) | Update or cross-link `cdp-scan-contract.md` for Deep/Page fields |
| E0-S3 | GO/NO-GO ADR — 800-page / 40-minute feasibility | ADR in `docs/v2/`, capacity worksheet |
| E0-S4 | Safety policy (blocked interactions, domain allowlists) | Documented policy + validation hooks |

**Exit gate:**

- Baselines reviewed and stored.
- Safety policy and API compatibility approved.
- Architecture decision record is **GO** (or scoped NO-GO with revised targets).
- No production behaviour changed.

**Suggested first PR:** E0-S1 benchmark schema + instrumentation reuse (`workflow_timing.py`, `stage_timing.py`).

---

### Phase 1 — Shared scan and verification foundation

**Status:** DONE (code) — 93%; residual durable enqueue / attempt retention  
**Depends on:** Phase 0  
**Production impact:** Additive; feature-flagged

#### Done vs pending

| Item | Status |
|------|--------|
| `scan_type` on request, `resolve_scan_type()` | DONE |
| Tag Scan in-memory ledger + gate | DONE (Tag only) |
| EV orchestrator + concurrency-safe checker | DONE |
| `CDP_SCAN_TYPES_ENABLED` feature flag | **DONE** (default true) |
| `journeys` request field | **DONE** — runtime via journey executor |
| `inventory_seeds` request field | **DONE** — consumed on Deep Scan CDP path |
| Persistent execution ledger DB tables | **PARTIAL** — page/interaction writes wired; attempts/retention gaps |
| `ScanRouter` durable execution | **PARTIAL** — routes all types; still in-process by default |
| Shared `CoverageLedger` for Deep/Page | **DONE** — wired via RuntimeScanSession / finish spine |
| `CompletenessGate` for Deep/Page | **DONE** — wired on `runtime_finish` |

#### Stories to implement

| Story | Work | Key files |
|-------|------|-----------|
| E1-S1 (remainder) | Feature flag `CDP_SCAN_TYPES_ENABLED`; 422 for invalid combos | `env_defaults.py`, `scan_types.py` |
| E1-S2 | SQLModel tables: `AuditScanPageDB`, `AuditScanInteractionDB`, `AuditScanJourneyDB`, `AuditScanAttemptDB` | `models/scan_execution.py`, migration |
| E1-S3 | Ledger repository + idempotent writes | `core/audit/coverage/ledger_repository.py` (new) |
| E1-S4 | Generalize completeness gate rules per scan type | Extend `completeness_gate.py` |
| E1-S5 | Scan router integration — enqueue from ledger, not orchestrator-only | `scan_router.py`, controllers |
| E1-S6 | Wire `journeys` / `inventory_seeds` validation + passthrough | `analytics_presence_schemas.py`, router |

**Exit gate:**

- Old requests unchanged without flag.
- Ledger + gate unit/integration tests pass (see Phase 1 test gate in main plan).
- No CDP production traffic yet.

**Phase 1 test gate (target):**

```powershell
cd backend
pytest tests/test_scan_types.py tests/test_scan_execution_models.py tests/test_scan_execution_queries.py tests/test_coverage_ledger.py tests/test_completeness_gate.py tests/test_scan_router.py tests/test_scan_router_routes.py tests/test_exact_validation_concurrency.py -q --tb=short -o "addopts="
```

---

### Phase 2 — CDP runtime foundation

**Status:** PARTIAL — 67% (collectors/supervisor/cdp_slice wired; Playwright still default; shadow suite thin)  
**Depends on:** Phase 1  
**Production impact:** Shadow mode first; no default cutover

| Story | Work | Key files |
|-------|------|-----------|
| E2-S1 | Nodriver dependency + `CDP_*` env config | `requirements.txt`, `core/browser/cdp_config.py`, `cdp_client.py` |
| E2-S2 | Browser supervisor (slots, RSS limits, recycle) | `cdp_browser_supervisor.py`, `cdp_session.py`, `cdp_health.py` |
| E2-S3 | CDP evidence collector (network, DOM, beacons) | `core/browser/cdp_collector.py` |
| E2-S4 | Shadow compare — Playwright vs CDP parity harness | `core/audit/shadow_compare.py`, fixtures |
| E2-S5 | Readiness waits (no `networkidle`, no unbounded sleeps) | CDP wait utilities |

**Exit gate:**

- CDP collector passes shadow tests on agreed fixture set.
- `CDP_SHADOW_MODE` can run alongside Playwright without changing user-visible results until promoted.

---

### Phase 3 — Deep Scan discovery

**Status:** PARTIAL — 65% (cdp_bfs_crawler default ON; needs nodriver; Redis frontier with durable)  
**Depends on:** Phase 2  
**Production impact:** Behind feature flag; replaces BFS in orchestrator when enabled

| Story | Work | Key files |
|-------|------|-----------|
| E3-S1 | Rendered BFS frontier (link discovery via CDP DOM) | `core/audit/deep_scan/discovery/bfs_frontier.py` |
| E3-S2 | URL normalization + dedup + domain policy | Reuse contract normalization |
| E3-S3 | Inventory reconciliation (`inventory_seeds`) | Tie to Phase 1 seeds field |
| E3-S4 | Discovery ledger writes (page states) | Phase 1 DB tables |

**Exit gate:**

- Rendered BFS and inventory reconciliation tested on fixture sites.
- Discovery states are terminal and auditable in ledger.

---

### Phase 4 — Durable Deep Scan orchestration

**Status:** PARTIAL — 52% (Celery real when flag ON; scan_page_task real with nodriver; default OFF)  
**Depends on:** Phases 1, 3  
**Production impact:** New worker path; legacy orchestrator remains fallback

| Story | Work | Key files |
|-------|------|-----------|
| E4-S1 | Redis frontier + lease model | `core/audit/deep_scan/worker/frontier.py` |
| E4-S2 | Celery tasks for page processing | `tasks/deep_scan_page.py`, worker entry |
| E4-S3 | Heartbeat, retry, idempotent page completion | `scan_execution` queries |
| E4-S4 | Replace `DeepScanService` → `create_comprehensive_audit(audit_depth="all")` | `deep_scan/service.py` |
| E4-S5 | Cancel / restart-safe semantics | API + worker coordination |

**Exit gate:**

- Restart mid-scan resumes without duplicate pages or lost terminal states.
- Phase 4 integration tests pass (see main plan §Phase 4 tests).

---

### Phase 5 — Deep Scan CDP interaction and journey execution

**Status:** PARTIAL — 78% (cdp_slice + safety + evidence + journeys wired; full probe parity open)  
**Depends on:** Phases 2, 4  
**Production impact:** CDP interaction becomes default for durable Deep Scan

| Story | Work | Key files |
|-------|------|-----------|
| E5-S1 | Port CTA/form/discovery probes to CDP session | `core/interaction/*` CDP adapters |
| E5-S2 | Journey runner (bounded steps, domain checks) | `core/audit/journey_runner.py` |
| E5-S3 | Safety classifier + skip reasons in ledger | Interaction DB rows |
| E5-S4 | Parity tests vs Playwright interaction outcomes | `tests/test_cdp_interaction_parity.py` |

**Exit gate:**

- Documented parity on fixture set; every skip/failure has a ledger reason.

---

### Phase 6 — Deep Scan aggregation and verification

**Status:** PARTIAL — 74% (finish spine wired; classic engines bypassed not fed)  
**Depends on:** Phases 1, 4, 5  
**Production impact:** Trustworthy Deep Scan reports

| Story | Work | Key files |
|-------|------|-----------|
| E6-S1 | Audit aggregator — deterministic merge from ledger | `aggregation/audit_aggregator.py` |
| E6-S2 | Runtime ExactValidation adapter (CDP evidence → EV) | `aggregation/exact_validation_adapter.py` |
| E6-S3 | Preserve existing scenario/logics (Launch, GTM, AEP) | `engines/*`, `pipeline/*`, parity fixtures |
| E6-S4 | Deep Scan completeness gate + `evidence_summary` persistence | Extend gate + orchestrator completion |

**Reuse from Tag Scan:**

- `validate/orchestrator.py`, `contract_checker.py`, `exact_validation_result.py`
- Gate pattern from `completeness_gate.py` (new rules for runtime scans)

**Exit gate:**

- Complete scans expose `completeness_status` + `validation_status` independently.
- Partial scans cannot appear fully covered.
- WebSocket completion emitted once after gate.

---

### Phase 7 — Deep Scan UI and enterprise hardening

**Status:** PARTIAL — 78% (UI/progress/exports done; measured 50/200/800 open)  
**Depends on:** Phase 6  
**Production impact:** User-facing Deep Scan on CDP path

| Story | Work | Key files |
|-------|------|-----------|
| E7-S1 | Progress UI from ledger (pages attempted/complete/skipped) | `audit-dashboard.tsx`, new deep-scan hooks |
| E7-S2 | Completeness / validation badges (parity with Tag Scan UX) | Reuse `tag-scan-results` patterns |
| E7-S3 | Cancel, retry, partial download with warning | API + UI |
| E7-S4 | 50 / 200 / 800-page acceptance runs + documentation | `docs/benchmarks/cdp-deep-scan-*.json` |

**Exit gate:**

- 800-page target measured (or revised per Phase 0 ADR).
- Restart/cancel/retry tests pass.
- Controlled canary enabled.

---

### Phase 8 — Page Scan product

**Status:** DONE (code) — 95% (CDP-direct; no BFS; gate + EV; UI/E2E)  
**Depends on:** Deep Scan Phases 2, 5, 6, 7  
**Production impact:** Dedicated 1–5 URL CDP path

| Story | Work | Key files |
|-------|------|-----------|
| E8-S1 | Replace `PageScanService` orchestrator delegation with CDP page tasks; skip BFS/Redis | `page_scan/service.py`, `audit_tasks.py` |
| E8-S2 | Optional single bounded journey | Journey runner reuse |
| E8-S3 | Page Scan completeness rules (all input URLs terminal) | Gate extension |
| E8-S4 | UI — URL editor (≤5), per-page coverage, scope disclaimer | Frontend selector + dialog |

**Exit gate:**

- 0 and 6 URLs rejected; 5 URLs run without BFS.
- One failed URL → partial status, not false “complete.”
- No Deep Scan regression.
- Playwright E2E for Page Scan flow.

---

### Phase 9 — Tag Scan extensions (optional)

**Status:** Core + verification DONE; extensions NOT DONE  
**Depends on:** None for public-file mode

| Item | Priority | Notes |
|------|----------|-------|
| E2E Playwright Tag Scan UI flow | P2 | Unit/component tests exist; no full E2E |
| Golden fixtures (corrupt container, oversized file) | P3 | Parser regression |
| Authenticated Reactor / GTM API adapters | P3 | Same mapper + coverage schema |
| Tag Scan → Deep Scan config/runtime compare | P3 | “configured but not observed” reports |
| TS-4 v2 — field-level eVar/prop vs container | P3 | v1 validates mapping outcomes only |

**Exit gate (extensions):** Optional; must not change Deep/Page behaviour or overclaim runtime proof for Tag Scan.

---

### Phase 10 — Full migration and Playwright retirement

**Status:** NOT DONE  
**Depends on:** Phases 7, 8, Tag Scan stable  
**Production impact:** Removes Playwright from backend after soak

| Story | Work |
|-------|------|
| E10-S1 | Inventory and migrate all production Playwright imports (orchestrator, engines, validate, interaction, heal, quick_scan) |
| E10-S2 | Feature-flag cutover: internal → 10% → 50% → 100% with monitoring |
| E10-S3 | Remove Playwright deps, pool, obsolete `audit_depth` UI (API deprecation window) |

**Exit gate:**

- Shadow + production parity signed off.
- No Playwright in backend requirements.
- Support runbook for rollback during soak.

---

## 4. Cross-cutting backlog

Items that span multiple phases.

| ID | Item | Phases | Notes |
|----|------|--------|-------|
| X-1 | Fix stale docs | — | **DONE** (Step 1, 2026-07-30) — status doc §3.7 scaffold inventory, plan progress tracker synced |
| X-2 | Update plan Phase status table | — | **DONE** (Step 1, 2026-07-30) — `CDP_SCAN_IMPLEMENTATION_PLAN.md` §1 progress tracker |
| X-3 | Runtime ExactValidation on **presence audit** path | 6 | Today EV runs on Tag Scan adapter + XRapper/validate tooling, not full orchestrator |
| X-4 | `ScanRouter` cutover flag | 1, 4, 8 | Single flag to route Deep/Page away from `AuditOrchestrator` |
| X-5 | Shared `coverage_summary` shape in exports | 6, 7, 8 | Align CSV/XLSX with Tag Scan export block |
| X-6 | WebSocket progress from ledger | 4, 7 | Replace stage-only progress where misleading |

---

## 5. Recommended execution order

```mermaid
flowchart TD
  P0[Phase 0 Baselines ADR]
  P1[Phase 1 DB ledger router flags]
  P2[Phase 2 CDP runtime shadow]
  P3[Phase 3 BFS discovery]
  P4[Phase 4 Celery durability]
  P5[Phase 5 CDP interaction]
  P6[Phase 6 Aggregate EV gate]
  P7[Phase 7 Deep UI hardening]
  P8[Phase 8 Page Scan]
  P9opt[Phase 9 Tag extensions optional]
  P10[Phase 10 PW retirement]
  DOC[Doc hygiene X-1 X-2 DONE]

  DOC --> P0
  P0 --> P1
  P1 --> P2
  P2 --> P3
  P3 --> P4
  P4 --> P5
  P5 --> P6
  P6 --> P7
  P7 --> P8
  P8 --> P10
  P9opt -.-> P6
```

**Parallelizable after Phase 1:**

- Phase 0 doc/benchmark work alongside Phase 1 migrations (no browser change).
- Tag Scan optional items (Phase 9 extensions) anytime after TS-7.
- Frontend badge patterns from Tag Scan can be drafted early for Phase 7.

**Do not start until prerequisites met:**

- Phase 8 before Phase 7 complete (reuses CDP page execution stack).
- Phase 10 before Phase 7 + 8 exit gates and shadow parity sign-off.

---

## 6. Definition of done (platform)

The CDP program is **complete** when all of the following hold:

1. **Deep Scan** uses CDP rendered-BFS + durable workers, not `audit_depth="all"` orchestrator wrapper.
2. **Page Scan** uses dedicated ≤5 URL CDP path via `ScanRouter`, not legacy orchestrator.
3. **Every scan type** persists a **coverage ledger** and runs a **completeness gate** before marking complete.
4. **Deep/Page** run **runtime ExactValidation** with audit-scoped, concurrency-safe output.
5. **Shadow compare** documents parity before default cutover.
6. **Playwright** removed from backend production path after monitored soak.
7. **Docs** reflect actual wiring (status doc, plan phase table, contract).

---

## 7. Handoff prompts (Cursor)

Use when implementing a single story from the main plan:

```text
Implement only Phase <N> Story <ID> from docs/v2/CDP_SCAN_IMPLEMENTATION_PLAN.md.
Follow docs/v2/cdp-scan-contract.md for verification terms.
Do not change unrelated scan paths. Add tests and stop after the story test gate.
```

For Tag Scan verification regressions:

```text
Run backend and frontend tag scan verification test gates.
Fix only regressions; do not expand scope.
```

---

## 8. References

| Document | Role |
|----------|------|
| [`CDP_GAP_REGISTER_AND_STEP_BY_STEP.md`](./CDP_GAP_REGISTER_AND_STEP_BY_STEP.md) | **All gaps + 30-step implementation order** |
| [`CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md`](./CDP_ARCHITECTURE_BEFORE_AFTER_AND_IMPLEMENTATION_STATUS.md) | As-built vs target |
| [`CDP_SCAN_IMPLEMENTATION_PLAN.md`](./CDP_SCAN_IMPLEMENTATION_PLAN.md) | Full story specs, file lists, test gates |
| [`cdp-scan-contract.md`](./cdp-scan-contract.md) | Verification vocabulary |
| `backend/scripts/run_tag_scan_verification_test_gate.ps1` | Tag Scan verification CI |
| `frontend/scripts/run_tag_scan_verification_test_gate.ps1` | Tag Scan frontend CI |

---

*This document tracks **pending** work only. Completed Tag Scan verification is summarized in §2; do not duplicate TS-0–TS-7 implementation detail here.*
