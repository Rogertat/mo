# Pending work — Index

> **Generated from codebase review vs** [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md)  
> **Date:** 2026-07-13 (Step 2 code complete — P1–P4)  
> **Overall:** Step 1 ~**100%** · Step 2 ~**98%** · Step 3 ~**85%**

Use the detailed checklists below to close remaining work. Check boxes in those files as you finish items.

---

## Documents to complete

| File | What to finish |
|------|----------------|
| **[pending-step1.md](./pending-step1.md)** | **Done** — root cleanup, Goals persistence, job queue, `core/` shims, `db/query` entities |
| **[pending-step2.md](./pending-step2.md)** | **Code done** — only staging smoke §9.2 left (operational) |
| **[pending-step3.md](./pending-step3.md)** | **Open** — 27 pytest failures, controller thinning, OpenAPI snapshot, staging smoke |
| **[pending-deferred.md](./pending-deferred.md)** | Deploy greenfield split, Celery, frontend plugins, optional post-phase work |

---

## Highest-priority checklist (quick view)

### Step 2

- [x] Remove Launch `legacy_execute` so production heal uses `LaunchHealExecutor`
- [x] Align `_build_heal_plan` / prerequisites — decided: keep executor-local
- [x] Real `IPublishService` wrappers (Launch/GTM/AEP) — no double-publish
- [ ] Staging smoke §9.2 sign-off *(needs staging credentials)*

### Step 3

- [ ] Triage/fix **27** full-suite pytest failures
- [ ] Thin fat controllers (`autotag`, `base`, `mapping`, `adobe_aep`, `validation`)
- [ ] Commit OpenAPI snapshot baseline
- [ ] Staging smoke §9.3 multi-platform heal/proof

### Deferred (not blocking Step 2/3 gates)

- [ ] Split `core/deploy/orchestrator.py` greenfield Launch/GTM/AEP
- [ ] Celery / external workers (post–Step 3 optional)
- [ ] Frontend platform plugins (§14.4)

---

## Suggested order of attack

```text
1. pending-step2.md  → staging smoke §9.2 (when credentials available)
2. pending-step3.md  → pytest failure triage
3. pending-step3.md  → controller thinning
4. pending-deferred.md → deploy greenfield split (if product asks)
```

---

## Related architecture docs

- [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md)
- [Target-Logical-Architecture.md](./Target-Logical-Architecture.md)
- [TrueMeasure-Complete-Understanding.md](./TrueMeasure-Complete-Understanding.md)
