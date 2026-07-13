# Pending — Deferred / Post–Step 3 backlog

> **Source:** [pending.md](./pending.md), [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md)  
> **Scope:** Work **outside** the completed Step 3 epic (3.0–3.7), plus residual hardening  
> **Index:** [pending.md](./pending.md)

These items are real debt. Do them after Step 1–2 residuals, or in parallel if they do not conflict.

---

## Priority order

1. Fix the **27 unrelated pytest failures** (CI confidence)  
2. **Controller thinning** beyond Phase 3.6 hotspots  
3. **Deploy orchestrator greenfield split**  
4. Product wiring already listed in Step 1–2 docs (Goals, jobs) — track there  

---

## D1 — Unrelated pytest failures (Phase 3.7 leftover)

**Observation (2026-07-13):** Full suite **2796 passed**, 10 skipped, **27 failed**.  
Step 3–specific suites: **100 passed**. Failures are pre-existing / env drift.

### Tasks

- [ ] Capture failing node ids into a tracked list (do not commit `.pytest_cache`)
- [ ] Triage categories:
  - [ ] DB connection-string mock vs live credentials
  - [ ] Interaction classify rule mismatches
  - [ ] Contract gap codes
  - [ ] Heal metric match
- [ ] Fix or quarantine with clear skip reason + owner
- [ ] Re-run `pytest tests/ -q` until green (or documented known skips only)

### Acceptance

- Full `pytest tests/` green **or** only intentional skips with tickets
- No regressions in Step 3 suites

---

## D2 — Fat controllers (beyond Phase 3.6)

Architecture §2 / §17: **Pydantic → single core call → DTO**. Phase 3.6 only thinned hotspots.

| Controller | Approx. lines | Task |
|------------|---------------|------|
| `autotag_controller.py` | ~5.3k | [ ] Extract remaining deploy/configure/OAuth helpers into `core/deploy/` / `core/platform/*` |
| `base_controller.py` | ~4.9k | [ ] Extract audit start/results helpers into `core/audit/` / `core/governance/` |
| `mapping_controller.py` | ~3.1k | [ ] Keep HTTP thin; push XDR/mapping logic to `core/contract/xdr.py` |
| `adobe_aep_controller.py` | ~2.2k | [ ] Finish service extraction (`deploy_client`); thin configure/extension routes |
| `validation_controller.py` | ~1.2k | [ ] Route through `ValidateOrchestrator` only |

### Style pass (architecture §17) on touched files

- [ ] Prefer `@middleware.decorators.instrument` / `@log_call` over inline logging
- [ ] No new nested functions in core
- [ ] No imports inside functions (except documented lazy cycles)
- [ ] Controllers ideally &lt; ~30 lines of business logic per handler

### Acceptance

- Same routes / JSON shapes
- Targeted pytest per controller domain green
- Measurable line-count reduction without behavior change

---

## D3 — Deploy orchestrator / greenfield split

**File:** `backend/core/deploy/orchestrator.py` (~9k lines, still `AutotagService` + alias `DeployOrchestrator`)

**Plan TO-BE (8.8):**

```text
core/deploy/
  orchestrator.py          # thin facade
  greenfield/
    launch.py
    gtm.py
    aep.py
  bundle.py / fix.py / readiness.py / ...
```

### Tasks

- [ ] Inventory public entrypoints used by controllers
- [ ] Split greenfield Launch / GTM / AEP paths into `core/deploy/greenfield/`
- [ ] Keep `DeployOrchestrator` / `AutotagService` as facade (aliases)
- [ ] Do **not** change HTTP contracts
- [ ] Wire `plugin.deploy` / `plugin.publish` if still stubs (see [pending-step2.md](./pending-step2.md))

### Acceptance

- Facade methods delegate; no duplicate business logic in controllers
- Deploy/heal smoke on staging for Launch + GTM (+ AEP if env ready)
- pytest deploy/autotag suites green

---

## D4 — Items tracked primarily in Step 1–2 docs

Keep a single source of truth; listed here so deferred board is complete:

| Item | Track in |
|------|----------|
| Root cleanup (`admin.py`, `analytics_service.py`, …) | [pending-step1.md](./pending-step1.md) |
| `GoalsManager.save_platform_selection` persistence | [pending-step1.md](./pending-step1.md) |
| Wire `InMemoryJobQueue` to routes | [pending-step1.md](./pending-step1.md) |
| Registry audit/publish stubs | [pending-step2.md](./pending-step2.md) |
| Validate / GTM class renames + shim deletion | [pending-step2.md](./pending-step2.md) |

---

## D5 — Optional / post–Phases 1–3 (architecture appendix)

Only if product asks — **not** required to close Steps 1–2:

- [ ] Celery / external worker tier (plan: post–Step 3 optional)
- [ ] New `heal_manifests` DB table (**do not add** while Phases 1–3 constraints apply; JSON in existing columns is correct)
- [ ] Frontend platform plugins (§14.4) — separate frontend plan
- [ ] OpenAPI committed snapshot baseline for future diffs
- [ ] Staging smoke §9.3 multi-platform heal/proof spot-check checklist sign-off

---

## Suggested execution waves

| Wave | Focus | Docs |
|------|-------|------|
| **A** | Step 1 root + Goals persistence | pending-step1 |
| **B** | Step 2.8 renames + shim removal | pending-step2 |
| **C** | Registry audit/publish wiring | pending-step2 |
| **D** | Pytest failure triage | this file D1 |
| **E** | Controller thinning | this file D2 |
| **F** | Deploy greenfield split | this file D3 |

---

## Related docs

- [pending.md](./pending.md) — overall status index  
- [pending-step1.md](./pending-step1.md)  
- [pending-step2.md](./pending-step2.md)  
- [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md)  
