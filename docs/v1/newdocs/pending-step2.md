# Pending — STEP 2 (Refactor & Interfaces)

> **Source:** [Target-Logical-Architecture-Implementation-Plan.md](./Target-Logical-Architecture-Implementation-Plan.md) Phases 2.0–2.8  
> **Status snapshot:** ~**98%** complete (updated 2026-07-13 — P1–P4 code done)  
> **Index:** [pending.md](./pending.md)

Global rule still applies: wrap and delegate; do not rewrite function bodies inside executors; no API/DB break.

---

## Still open (do these)

### Priority order

1. ~~Remove Launch `legacy_execute` bypass~~ **Done**
2. ~~Tighten `_build_heal_plan` / prerequisites~~ **Decided** — keep executor-local
3. ~~Extract real `IPublishService`~~ **Done** — wrappers registered; no double-publish
4. ~~`PreflightService` → `IPreflightChecker` alias~~ **Done**
5. Staging smoke §9.2 (operational — needs credentials / staging env)

---

## P1 — Phase 2.6: Launch must use plugin heal

**Evidence (resolved):** Launch trigger passes `implementation_request`; `LaunchHealExecutor._execute_production` calls `execute_implementation` + Launch post-heal DB/manifest/activity.

### Tasks

- [x] Capture Launch heal response snapshot (status codes + JSON keys) before change
- [x] Remove `legacy_execute` from Launch `start_heal` kwargs
- [x] Pass the same heal rows / config into `HealOrchestrator` so `plugin.heal.execute` → `LaunchHealExecutor` runs
- [x] Keep HTTP contract identical (`status: started`, same message/keys)
- [x] Extend `tests/test_heal_orchestrator.py` / Launch wrapper tests
- [ ] Smoke: Launch heal on staging with credentials

### Acceptance

- [x] `PlatformRegistry.get("launch").heal` is the live Launch heal path
- [x] No `legacy_execute` in production Launch route config
- [x] Same API shapes; targeted pytest green

---

## P2 — Phase 2.6: Heal plan / prerequisites fidelity

### Decision (2026-07-13)

**Keep executor-local gap resolution** and route-level Goals checks. Documented on `HealOrchestrator` module docstring.

### Tasks

- [x] Decide + document intentional executor-local gap resolution
- [x] Prerequisites stay on heal trigger routes
- [x] Do not change API response shapes

---

## P3 — Phase 2.2 / 2.6: `plugin.publish`

**Done (2026-07-13):** Real `IPublishService` wrappers registered for Launch / GTM / AEP.

| Platform | Class | Module | Delegates to |
|----------|-------|--------|--------------|
| Launch | `LaunchPublishService` | `core/platform/launch/publish.py` | `publish_launch_library` |
| GTM | `GtmPublishService` | `core/platform/gtm/publish.py` | `publish_workspace_version` / `republish_container_version` |
| AEP | `AepPublishService` | `core/platform/aep_websdk/publish.py` | `tags_client.build_and_publish` |

**No double-publish:** Production heals still publish inside executors. `HealOrchestrator` defaults `skip_publish=True`. Opt-in (`skip_publish=False`) merges `publish_context` and short-circuits when manifest/heal already shows published. Wrappers are idempotent (`already_published` / `skipped` when context missing).

### Tasks

- [x] Extract Launch/GTM/AEP publish into `platform/*/publish.py` implementing `IPublishService`
- [x] Register real publish services in `PlatformRegistry`
- [x] Orchestrator step 5 safe without double-publish (default skip + already-published guard)
- [x] Keep manifest `publish` / `pre_snapshot` behavior from Step 3.1 (`set_publish_pre_snapshot` in wrappers)

### Acceptance

- [x] `plugin.publish` is not a stub for platforms that claim publish capability
- [x] No double-publish; heal + rollback / publish tests green

---

## P4 — Phase 2.8 leftovers (low)

| Item | Status | Task |
|------|--------|------|
| `PreflightService` → `IPreflightChecker` | Done | [x] Alias in `core/deploy/preflight.py` |
| `GtmValidationService` → `GtmProofDriver` | Separate by design | [x] |
| `database.py` shim | Allowed | [x] Keep |
| `run_migration.py` delegate | Allowed | [x] Keep |
| Smoke §9.2 operational sign-off | Open | [ ] Staging heal Launch/GTM/AEP + rollback spot-check |

---

## Already done (do not redo)

| Phase | Status | Evidence |
|-------|--------|----------|
| 2.0 `ids.py` | Done | `launch` / `gtm` / `aep_websdk` + aliases |
| 2.1 `interfaces.py` | Done | All 7 Protocols |
| 2.2 Registry | Done | audit / heal / proof / rollback / deploy / scan / **publish** wired |
| 2.3 Launch wrappers | Done | Production path via plugin (P1) |
| 2.4 GTM extract | Done | `GtmHealExecutor` |
| 2.5 AEP wrappers | Done | `AepHealExecutor` |
| 2.6 Heal orchestrator | Done | Launch plugin path + publish wrappers |
| 2.7 Rollback + proof loop | Done | Opt-in proof |
| 2.8 Core renames | Done | F.3 aliases including `IPreflightChecker` |

---

## Step 2 complete criteria (re-check)

- [x] `PlatformRegistry` resolves all three platforms
- [x] `HealOrchestrator` is sole heal entry **and** Launch uses `plugin.heal` (not `legacy_execute`)
- [x] Interfaces exist; concretes delegate
- [x] No compat shims left (except `database.py`)
- [x] Registry audit/deploy/scan/**publish** real
- [x] Validate / GTM rename aliases
- [ ] Smoke §9.2 fully signed off operationally *(code complete; needs staging credentials)*

---

## Related docs

- [pending-step3.md](./pending-step3.md) — Step 3 residuals  
- [pending-step1.md](./pending-step1.md) — Step 1 (complete)  
- [pending-deferred.md](./pending-deferred.md) — post-epic / optional  
- [pending.md](./pending.md) — overall index  
