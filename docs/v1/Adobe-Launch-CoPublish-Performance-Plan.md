# Adobe Launch Co-Publish Performance — Root Cause & Implementation Plan

**Status:** Implementation guide  
**Scope:** Auto Heal library publish (`publish_launch_library` → `prepare_launch_resources_for_library`)  
**Goal:** Reduce typical 9–10 minute heals to ~3–5 minutes without breaking Adobe Reactor co-publish integrity  
**Constraints:** Instance-agnostic (any property, company, implementation id); no regex-based routing; no silent fallbacks

---

## Executive summary

Adobe Launch Auto Heal deploy time is dominated by **step 6 — Library Build & Publish**, specifically the **co-publish preparation** phase before the actual library build. The library build itself is typically fast (seconds). The preparation phase issues dozens of **sequential** Reactor API calls to create revision snapshots and align extension dependencies.

This document explains **why** that happens, identifies **root causes and implementation gaps**, and defines **seven independent modules** to fix performance while preserving co-publish correctness across all Launch instances.

---

## Part A — Root cause analysis

### A.1 Symptom

`GtmDeployProgressDialog` shows **Adobe Launch Deploy in Progress** for 8–10+ minutes. Backend logs (`PERF Auto-Heal Time`) confirm most time is in `library_build` step preparation, not steps 0–5.

**Observed run** (`adobe_impl_27_1782108441`, 2026-06-22):

| Phase | Duration | % |
|-------|----------|---|
| Steps 0–5 (auth → environments) | ~38 s | 7% |
| Step 6 co-publish preparation | ~8 min 20 s | 93% |
| Step 6 library build (Reactor) | ~11 s | (within step 6) |

### A.2 What co-publish is

Adobe Launch publishes **revision snapshots** bundled in a **library**, then **builds** that library to an environment.

**Co-publish** means rules, data elements, and extensions are added to the **same library** with a consistent dependency graph. Rules and data elements reference extension ids; when extensions are already **upstream** (published on the environment baseline), Reactor requires an **explicit extension revision** in the library — omitting it causes build failures (`relies on a revision of the extension`, `already upstream`).

### A.3 Root causes (ordered by impact)

#### RC-1: Sequential Reactor revision API calls

Each rule/data element co-publish revision executes:

1. `GET` resource  
2. Optional dirty patch  
3. `PATCH` with `meta.action: revise`  
4. `GET` revision list → select latest revision id  

These run in a **serial `for` loop** in `prepare_launch_resources_for_library`. With N resources at ~15 s each, wall-clock time scales linearly.

**Why it occurs:** `revise_launch_resource_for_co_publish` is invoked per resource without concurrency.

**Gap:** No bounded parallel execution for independent resources.

---

#### RC-2: Unconditional second revision pass (reconcile over-trigger)

After extension scheduling, `_reconcile_co_publish_dependent_resource_revisions` re-revises rules and data elements whose extensions were “bumped.”

Extension heads are added to `bumped_extension_heads` when:

```python
revision_id != prior_revision_id or co_publish  # autotag_main.py (prior behavior)
```

Because `co_publish` is **always true** when rules or data elements exist, **every scheduled extension** is treated as bumped even when `revision_id == prior_revision_id`.

**Why it occurs:** Over-broad bump detection conflates “co-publish mode” with “extension revision changed.”

**Gap:** Reconcile runs when dependency graph did not change, duplicating ~N revision API cycles.

---

#### RC-3: Duplicate extension schedule resolution

`validate_prepared_launch_library_resources` calls `schedule_launch_extension_revision_for_library` again for **every rule component** and **every data element**, even though scheduling already ran in `prepare_launch_resources_for_library`.

**Why it occurs:** Validation re-resolves dependencies from scratch without a per-deployment cache.

**Gap:** Same extension ref resolved 5–20+ times per heal (visible in logs as repeated `Launch extension dependency schedule` lines).

---

#### RC-4: `revise_launch_resource_for_co_publish` always allocates fresh revisions

Co-publish path **never reuses** an existing revision snapshot on a clean working copy — by design for first-pass library inclusion. However, the **second reconcile pass** calls the same function again even when extension revisions did not change (due to RC-2).

**Why it occurs:** Correct for first pass; incorrect when triggered by false-positive bump detection.

---

#### RC-5: Extension co-publish bumps are required for upstream scenarios (not a bug)

When extensions are environment-upstream and dependent rules/DEs are in the library, `_schedule_extension_revision_for_co_publish` **must** bump extensions. This is **required** by Reactor and cannot be removed.

**Why it occurs:** Adobe dependency graph rules.

**Not a fix target:** Skipping upstream bumps. **Valid fix:** Bump once per extension head per deployment, cache result, reconcile only when bump actually changed revision id.

---

#### RC-6: No per-deployment revision registry

The code does not track which revision ids were created during the current `prepare_launch_resources_for_library` invocation. Each method re-fetches from Reactor independently.

**Gap:** Cannot prove “dependency unchanged” to skip redundant work.

---

### A.4 What is NOT the root cause

| Misattribution | Reality |
|----------------|---------|
| UI polling interval (3 s) | Only reflects status; does not slow backend |
| Library build polling | Typically fast (seconds) |
| Steps 0–5 | Usually under 1 minute when property is connected |
| Database | Not on critical path for Reactor calls |

---

### A.5 Risk if fixes are applied incorrectly

| Risk | Adobe error | Mitigation |
|------|-------------|------------|
| Skip reconcile when extension actually bumped | `relies on a revision of the extension` | Only reconcile when `scheduled_revision_id != prior_revision_id` |
| Skip upstream extension bump | `already upstream` | Never skip `_schedule_extension_revision_for_co_publish` for upstream + dependents |
| Reuse stale revision after bump | Build failure / wrong dependency graph | Registry tracks head → revision per deployment; reconcile refreshes affected resources only |
| Unbounded parallel Reactor calls | HTTP 429 / rate limits | Semaphore-capped `asyncio.gather` |

---

## Part B — Module architecture

Seven independent modules. Each is instance-agnostic: keyed by Reactor resource ids and per-invocation session id, never by property name, hostname, or regex.

```mermaid
flowchart TB
  subgraph deploy [Auto Heal Deploy]
    M1[Module 1: Co-Publish Session]
    M2[Module 2: Extension Bump Gating]
    M3[Module 3: Smart Reconcile]
    M4[Module 4: Extension Schedule Cache]
    M5[Module 5: Validation Dedup]
    M6[Module 6: Parallel Revision Allocation]
    M7[Module 7: No-Op Short Circuit]
  end
  M1 --> M2
  M2 --> M3
  M1 --> M4
  M4 --> M5
  M1 --> M6
  M7 --> M1
```

**Implementation file map:**

| Module | Primary file |
|--------|----------------|
| 1–5 | `backend/services/adobe_launch_copublish_session.py` |
| 6–7 | `backend/autotag_main.py` (`prepare_launch_resources_for_library`, `publish_launch_library`) |

---

## Module 1 — Co-Publish Session Registry

### Purpose

Maintain an in-memory, **per-deployment** registry of revision and schedule decisions for the duration of one `prepare_launch_resources_for_library` call.

### Functionality flow

```mermaid
sequenceDiagram
  participant Prep as prepare_launch_resources_for_library
  participant Session as LaunchCoPublishSession
  participant Reactor as Adobe Reactor API

  Prep->>Session: create(session_id)
  Prep->>Reactor: revise rule/DE
  Reactor-->>Prep: revision_id
  Prep->>Session: record_resource_revision(head_id, revision_id)
  Prep->>Session: resolve_extension_schedule(extension_ref)
  Session-->>Prep: cached or new revision_id
  Prep->>Session: bumped_extension_heads (only on real change)
```

### Operations

| Operation | Input | Output |
|-----------|-------|--------|
| `create()` | Optional deployment label | New session with unique `session_id` |
| `record_resource_revision(type, head_id, revision_id)` | Resource type, Reactor head id | Stored in registry |
| `get_resource_revision(type, head_id)` | Head id | Revision id if recorded this session |
| `record_extension_schedule(head, prior, scheduled)` | Extension head + revision ids | Updates cache; may add to `bumped_extension_heads` |
| `extension_schedule_cache_hit(ref)` | Extension ref id | Cached scheduled revision or miss |

### Configurations

| Setting | Location | Default | Description |
|---------|----------|---------|-------------|
| Session scope | One `prepare_launch_resources_for_library` call | — | Isolated per heal invocation; safe for concurrent heals |
| Logging | `logger.info` on record/reuse | enabled | Proves reuse decisions in logs |

### Backend handling

- Class: `LaunchCoPublishSession` in `adobe_launch_copublish_session.py`
- Session is **not** persisted to DB (ephemeral; avoids cross-deployment contamination)
- Keys: Reactor `head_id` strings (e.g. `RL…`, `DE…`, `EX…`), not names or URLs

### Real-time usage example

```
11:38:56 INFO Launch co-publish session abc-123: recording rule head RL6c7… → revision RL7f7…
11:41:24 INFO Launch co-publish session abc-123: extension head EX25c… prior EXc73… scheduled EXc73… dependency_changed=False
11:41:24 INFO Launch co-publish session abc-123: skipping reconcile (no bumped extension heads)
```

---

## Module 2 — Extension Bump Gating

### Purpose

Only mark an extension as “bumped” when the scheduled library revision id **differs** from the prior latest revision id.

### Functionality flow

```text
resolve latest extension revision → prior_revision_id
schedule extension for library    → scheduled_revision_id

IF scheduled_revision_id != prior_revision_id:
    bumped_extension_heads.add(extension_head)
ELSE:
    log "dependency_changed=False" — do NOT add to bumped set
```

### Operations

| Before (bug) | After (fix) |
|--------------|-------------|
| `revision_id != prior_revision_id or co_publish` | `revision_id != prior_revision_id` only |

### Configurations

None — behavior is derived entirely from Reactor revision ids.

### Backend handling

- `LaunchCoPublishSession.record_extension_schedule()` encapsulates gating logic
- `prepare_launch_resources_for_library` uses `session.bumped_extension_heads` instead of local over-broad set

### Real-time usage example

**Before:** 6 rules/DEs re-revised after extensions scheduled with unchanged revision ids (~1.7 min wasted).

**After:** Reconcile skipped when all extensions show `dependency_changed=False`.

---

## Module 3 — Smart Reconcile

### Purpose

Re-revise rules and data elements **only** when an extension head they depend on appears in `bumped_extension_heads` (real revision change).

### Functionality flow

```mermaid
flowchart TD
  A[bumped_extension_heads empty?] -->|yes| B[Skip reconcile entirely]
  A -->|no| C[For each rule/DE revision in prepared]
  C --> D{Depends on bumped extension head?}
  D -->|yes| E[revise_launch_resource_for_co_publish]
  D -->|no| F[Reuse existing revision id in prepared]
  E --> G[Update session registry]
```

### Operations

| Case | Action |
|------|--------|
| No bumped heads | Return `prepared` unchanged |
| DE depends on bumped Client Data Layer head | Re-revise DE only |
| Rule component uses bumped Analytics head | Re-revise rule only |
| No dependency on bumped heads | Keep revision from first pass |

### Configurations

None.

### Backend handling

- `_reconcile_co_publish_dependent_resource_revisions` unchanged in logic; triggered only when `session.bumped_extension_heads` is non-empty
- Combined with Module 2, eliminates false-positive full reconcile

### Real-time usage example

```
Extension Analytics: prior EXc739… scheduled EXd840… dependency_changed=True
Extension Core: prior EXc629… scheduled EXc629… dependency_changed=False
Reconciling 1 rule + 5 DEs tied to Analytics only (not all 6 when Core unchanged)
```

---

## Module 4 — Extension Schedule Cache

### Purpose

Resolve each extension reference id **once** per deployment session.

### Functionality flow

```text
schedule_launch_extension_revision_for_library(extension_ref)
  → session cache miss?
      → call Reactor scheduling logic
      → store in extension_schedule_by_ref[extension_ref]
  → cache hit?
      → return stored revision id (no API call)
```

### Operations

| Call site | Uses cache |
|-----------|------------|
| `prepare_launch_resources_for_library` extension loop | Yes |
| `validate_prepared_launch_library_resources` | Yes (via session) |
| `collect_launch_resource_extension_revision_ids` | Yes when session passed |

### Configurations

| Setting | Default |
|---------|---------|
| Cache key | `str(extension_ref_id).strip()` |
| Cache scope | Single `LaunchCoPublishSession` |

### Backend handling

- `LaunchCoPublishSession.resolve_extension_schedule(service, …)` wraps `schedule_launch_extension_revision_for_library`
- Empty string results are cached (extension omitted from library intentionally)

### Real-time usage example

**Before:** 12+ `Launch extension dependency schedule` log lines for 4 extensions during validation.

**After:** 4 schedule calls total; validation reads cache.

---

## Module 5 — Validation Deduplication

### Purpose

Validate extension coverage without re-invoking Reactor schedule logic.

### Functionality flow

```text
validate_prepared_launch_library_resources(prepared, session)
  FOR each rule component extension_ref:
    required = session.get_extension_schedule(extension_ref)  # cache only
    IF required AND required NOT IN prepared.extensions:
      collect issue
  IF issues: raise HTTPException 400
```

### Operations

| Check | Source |
|-------|--------|
| Scheduled extensions set | `prepared["extensions"]` |
| Required revision per ref | Session cache from Module 4 |
| No new Reactor calls | Validation is read-only against session + prepared |

### Configurations

None.

### Backend handling

- `validate_prepared_launch_library_resources` accepts optional `copublish_session`
- When session provided, uses `session.get_cached_extension_schedule()` instead of live schedule calls

### Real-time usage example

Validation phase drops from ~1.6 min to ~5 s (local set lookups only).

---

## Module 6 — Parallel Revision Allocation

### Purpose

Allocate co-publish revisions for independent rules and data elements concurrently.

### Functionality flow

```text
tasks = [co_publish_revise(type, id) for each rule/DE]
results = await gather_with_limit(tasks, max_concurrency=LAUNCH_COPUBLISH_REVISION_CONCURRENCY)
merge into prepared[rules|data_elements]
record each result in session registry
```

### Operations

| Resource | Parallelizable |
|----------|----------------|
| Rule revisions | Yes (independent heads) |
| DE revisions | Yes |
| Extension bumps | Sequential per head (dependency order preserved) |
| Reconcile re-revisions | Parallel within bumped subset |

### Configurations

| Setting | Location | Default |
|---------|----------|---------|
| `LAUNCH_COPUBLISH_REVISION_CONCURRENCY` | `adobe_launch_copublish_session.py` | `8` |

Instance-agnostic: concurrency is a global cap, not per-property.

### Backend handling

- `gather_with_concurrency_limit()` utility in session module
- Semaphore prevents Reactor rate-limit storms

### Real-time usage example

6 resources × 15 s sequential = 90 s → ~20–25 s at concurrency 8.

---

## Module 7 — No-Op Deploy Short Circuit

### Purpose

Skip library create/build when no publishable resources exist after preparation.

### Functionality flow

Already present in `publish_launch_library`:

```text
total_resources = sum(prepared resource counts)
IF total_resources == 0:
  RETURN skipped=True, reason=no_publishable_changes
```

### Operations

| Trigger | Result |
|---------|--------|
| Heal re-run with identical config | Steps 0–5 may run; step 6 returns skip |
| Only upstream resources with no pending changes | Skip before build |

### Configurations

None — uses Reactor resource counts, not heuristics.

### Backend handling

- Unchanged in `publish_launch_library`
- **Improved indirectly:** Modules 2–3 reduce unnecessary revisions so `total_resources == 0` is reached more often on repeat heals

### Real-time usage example

```
Second heal within minutes:
  library_build skipped: no_publishable_changes
  Dialog: "No New Changes to Publish"
  Total time: < 60 s
```

---

## Part C — Critical test cases

| # | Scenario | Expected |
|---|----------|----------|
| T1 | New rule only, no DE, no extension change | 1 rule revision; 0 reconcile if no extension bump |
| T2 | New DE, existing upstream extension | 1 DE revision; extension bump only if upstream + co-publish |
| T3 | Rule + DE same extension | Single extension schedule; no duplicate bumps |
| T4 | 3 rules → same Analytics extension | 1 extension check; cache hits on validation |
| T5 | Rule → Analytics, DE → Core + ACDL | Each extension head scheduled once |
| T6 | Extension bumped this session | Reuse cached schedule; no second bump API |
| T7 | Re-run heal, no changes | `skipped=True`; no library build |
| T8 | Upstream extension + new rule revision | Library builds; no `already upstream` error |
| T9 | Publish to development / staging / production | Same session logic; environment from `publish_environment` |
| T10 | Two concurrent `implementation_id`s | Independent sessions; no shared cache |

**Existing tests to keep green:** `backend/tests/test_adobe_launch_library.py` (especially `test_prepare_launch_resources_for_library_bumps_environment_upstream_extensions_required_by_rules`).

---

## Part D — Implementation order

| Priority | Module | Est. savings | Risk |
|----------|--------|--------------|------|
| 1 | Module 2 — Bump gating | 1.5–2 min | Low |
| 2 | Module 4 — Schedule cache | 1–2 min | Low |
| 3 | Module 5 — Validation dedup | (included in 4) | Low |
| 4 | Module 1 — Session registry | Enables 2–5 | Low |
| 5 | Module 3 — Smart reconcile | (enabled by 2) | Medium |
| 6 | Module 6 — Parallel revisions | 2–4 min | Medium |
| 7 | Module 7 — No-op short circuit | Already exists | Low |

**Target:** 9–10 min → 3–5 min for typical 1 rule + 5 DE development publish.

---

## Part E — Logging contract

Every reuse/skip decision logs structured context (no regex parsing required):

```text
Launch co-publish [{session_id}] rule head={head_id} revision={revision_id} action=recorded
Launch co-publish [{session_id}] extension head={head_id} prior={prior} scheduled={scheduled} dependency_changed={bool}
Launch co-publish [{session_id}] reconcile skipped reason=no_bumped_extension_heads
Launch co-publish [{session_id}] extension ref={ref} action=cache_hit revision={id}
Launch co-publish [{session_id}] parallel revise complete count={n} concurrency={c}
```

---

## Part F — Review checklist

- [x] Root cause identified before fixes (Part A)
- [x] `or co_publish` bump bug documented (RC-2)
- [x] Upstream bump requirement preserved (RC-5 — not removed)
- [x] Instance-agnostic keys (Reactor ids + session id only)
- [x] No regex-based instance routing
- [x] No fallback paths (fail with HTTPException on validation issues)
- [x] Modules independently describable
- [x] Test cases cover Adobe failure modes
- [x] Concurrent heal isolation via per-call session

---

## Part G — Implementation status

| Module | File | Status |
|--------|------|--------|
| 1–5 Session, bump gating, cache, validation dedup | `backend/services/adobe_launch_copublish_session.py` | Implemented |
| 6 Parallel revision allocation | `backend/autotag_main.py` → `prepare_launch_resources_for_library` | Implemented |
| 2–3 Bump gating + smart reconcile | `backend/autotag_main.py` | Implemented |
| 7 No-op short circuit | `backend/autotag_main.py` → `publish_launch_library` | Pre-existing |

**Key code change (RC-2 fix):** extension bump detection uses `scheduled_revision_id != prior_revision_id` only — the `or co_publish` condition was removed.

**Tests:** `backend/tests/test_adobe_launch_copublish_session.py`

**Additional fix:** co-publish extension candidate refs are only scheduled when they have pending publish changes and are not already collected from rule/DE dependencies — prevents unrelated extensions in `resources.extensions` from being added to the library.

---

## Related documentation

- [Deployment-and-Publish-Flow.md](./Deployment-and-Publish-Flow.md) — Module 2 heal publish flow
- [Adobe-Launch-Heal-Deploy-Modules.md](./Adobe-Launch-Heal-Deploy-Modules.md) — Extension revision inclusion rationale
- [Adobe-Launch-Auto-Heal-Integrity-Modules.md](./Adobe-Launch-Auto-Heal-Integrity-Modules.md) — Upstream skip semantics
