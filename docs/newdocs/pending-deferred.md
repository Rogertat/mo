# Pending — Deferred / Post–Step 3 backlog

> **Source:** [pending.md](./pending.md), [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md)  
> **Scope:** Work **outside** active Step 2/3 checklists (greenfield split, optional post-phase)  
> **Index:** [pending.md](./pending.md)

Step 2 residuals → [pending-step2.md](./pending-step2.md).  
Step 3 residuals (pytest, controller thinning, OpenAPI) → [pending-step3.md](./pending-step3.md).

These items are real debt. Do them after Step 2–3 residuals, or in parallel if they do not conflict.

---

## Priority order

1. Step 2 Launch plugin path — [pending-step2.md](./pending-step2.md)  
2. Step 3 pytest + thinning — [pending-step3.md](./pending-step3.md)  
3. **Deploy orchestrator greenfield split** (this file D3)  
4. Optional post-phase items (this file D5)  

---

## D1 — Unrelated pytest failures (moved)

Tracked in **[pending-step3.md](./pending-step3.md) P1**. Keep this file for optional/post-epic only.

---

## D2 — Fat controllers (moved)

Tracked in **[pending-step3.md](./pending-step3.md) P2**.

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

## D4 — Items tracked in Step 2–3 docs

| Item | Track in |
|------|----------|
| Launch `legacy_execute` → `LaunchHealExecutor` | [pending-step2.md](./pending-step2.md) — **Done** |
| Publish Option B / `IPublishService` | [pending-step2.md](./pending-step2.md) — **Done** (wrappers registered; executor-inline publish + skip_publish default) |
| 27 pytest failures | [pending-step3.md](./pending-step3.md) |
| Controller thinning | [pending-step3.md](./pending-step3.md) |
| OpenAPI snapshot + staging smoke | [pending-step3.md](./pending-step3.md) |

---

## D5 — Optional / post–Phases 1–3 (architecture appendix)

Only if product asks — **not** required to close Steps 2–3:

- [ ] Celery / external worker tier (plan: post–Step 3 optional)
- [ ] New `heal_manifests` DB table (**do not add** while Phases 1–3 constraints apply; JSON in existing columns is correct)
- [ ] Frontend platform plugins (§14.4) — separate frontend plan
- [ ] OpenAPI committed snapshot baseline — also listed in [pending-step3.md](./pending-step3.md) P1
- [ ] Staging smoke §9.3 multi-platform heal/proof spot-check — also listed in [pending-step3.md](./pending-step3.md) P4

---

## Suggested execution waves

| Wave | Focus | Docs |
|------|-------|------|
| **A** | Launch plugin heal path | pending-step2 |
| **B** | Pytest failure triage | pending-step3 |
| **C** | Controller thinning | pending-step3 |
| **D** | Deploy greenfield split | this file D3 |

---

## Related docs

- [pending.md](./pending.md) — overall status index  
- [pending-step1.md](./pending-step1.md)  
- [pending-step2.md](./pending-step2.md)  
- [pending-step3.md](./pending-step3.md)  
- [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md)  
