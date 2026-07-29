# Tag Rollback After Auto-Heal — Problem, State & Proposal

| | |
|---|---|
| **Date** | 2026-06-24 |
| **Goal** | Undo a bad Auto-Heal deploy safely — without touching customer-owned tags or guessing what "stable" means |

---

## Problem

| Issue | Detail |
|---|---|
| **Root cause** | Auto-Heal publishes tag changes to GTM or Adobe Launch, but there is no automated safety net when the fix makes things worse |
| **Symptom** | Operator must manually discover regression, then manually roll back |
| **Common pattern** | Heal deploys `AA|`-prefixed tags/rules → live traffic changes → re-audit still FAIL or score drops |
| **Result** | Broken tracking stays live until someone intervenes in the audit UI |
| **Nature** | Release management / compensating transaction — not a missing audit feature |
| **Engineering cost** | Manual rollback exists but is disconnected from validation; no pre-deploy snapshot of "last good" state |
| **Governance risk** | Full container/library revert could undo customer edits outside Auto-Heal scope |

---

## Current State

| Axis | Purpose |
|---|---|
| **Deploy manifest** | Records only `AA|`-prefixed entities created during heal (`deploy_manifest.created`) |
| **Heal history** | Per-run metadata in `autotag_configure.auto_tag_schema_details` JSON (`gtm_heal_history`, `adobe_heal_history`) |
| **Post-heal validation** | `auto_verify`, GTM validation, Adobe runtime proof — detects failure but does **not** trigger rollback |
| **Activity log** | `GTM_ROLLBACK` / `ADOBE_ROLLBACK` actions when user manually rolls back |

**What works today**

- Manual rollback via API: `POST /api/autotag/gtm/rollback`, `POST /api/autotag/adobe/rollback`
- Manual rollback via audit results UI (`audit-results-real.tsx`)
- Surgical rollback: delete/disable only manifest-tracked `AA|` heal assets, then republish
- GTM: DELETE entities → `create_version` → publish live
- Adobe: disable resources → publish rollback library to same environment → delete manifest entities

**Gaps**

| Capability | GTM | Adobe Launch |
|---|---|---|
| Pre-deploy version/library snapshot | ❌ | ❌ |
| Automated rollback after failed heal | ❌ | ❌ |
| Container/library version revert | ❌ | ❌ |
| Dedicated rollback audit tables | ❌ | ❌ |
| Rollback approval workflow | ❌ | ❌ |
| Monitoring/alert-triggered rollback | ❌ | ❌ |
| Rollback of `updated` (not just `created`) entities | ❌ | ❌ |

**Stable state today is inferred**, not captured: "state before manifest entities existed" — not an explicit platform version pointer.

---

## Proposal

| Element | Approach |
|---|---|
| **Rollback strategy** | Developer chooses **Option A** (manifest) or **Option B** (version revert) — see below |
| **Stability snapshot** | Before heal mutations, store GTM live `containerVersionId` and Adobe environment `library_id` / `build_id` |
| **Orchestration** | `RollbackOrchestrator` wraps rollback executors for manual + automated paths |
| **Auto-rollback** | Optional: if post-heal validation fails and `auto_rollback: true`, orchestrator runs the **chosen** rollback strategy |
| **Audit persistence** | New `rollback_runs` / `rollback_operations` tables + extended activity log |

**Shared foundation (both options)** — ~4 engineer-weeks

| Element | Action |
|---|---|
| Pre-heal snapshot | GTM `containerVersionId` + Adobe library/build ref before mutations |
| Orchestration | `RollbackOrchestrator` for manual + automated paths |
| Auto-rollback trigger | Optional `auto_rollback: true` on validation failure |
| Audit persistence | `rollback_runs` / `rollback_operations` tables + activity log |

**Option A — Manifest-driven rollback (surgical)**

| Element | Detail |
|---|---|
| **Mechanism** | DELETE/disable only `AA|`-prefixed entities in `deploy_manifest.created`, then republish |
| **Status** | Production-ready today — extend with orchestrator + auto-trigger |
| **Blast radius** | Low — only Auto-Heal assets touched |
| **Effort** | ~2 engineer-weeks on top of shared foundation |
| **Best when** | Heal only added new `AA|` entities; customer-owned tags must stay untouched |

**Option B — Container / library version revert**

| Element | Detail |
|---|---|
| **Mechanism** | Republish pre-heal GTM `containerVersionId` or promote prior Adobe published library |
| **Status** | Not implemented — requires `GtmVersionService`, `AdobeLibraryHistoryService`, preview API |
| **Blast radius** | High — undoes **all** container/library changes since snapshot, including customer edits in GTM/Launch UI |
| **Effort** | ~4–6 engineer-weeks (on top of shared foundation) |
| **Best when** | Heal mutated pre-existing entities (`deploy_manifest.updated`) or full state restore is required |

**Future — Enterprise controls (either option)**

Approval queue for production rollbacks; scheduled regression alerts; webhook notifications.

**Verdict:** Present **Option A** and **Option B** to the team as parallel choices. Option A is lower risk and matches today's production model. Option B is appropriate when manifest scope cannot fully restore stable state and the operator accepts broader blast radius.

---

## User Story

| | |
|---|---|
| **As a** | Analytics operator who just ran Auto-Heal from audit results |
| **I want** | The system to undo a bad heal automatically (or in one click) and prove the site is back to a known-good tag state |
| **So that** | A failed heal does not leave broken tracking live on production while I investigate |

**Success criteria**

- Pre-heal stable marker captured before every heal deploy (GTM version ID, Adobe library ref)
- Manual rollback unchanged — one confirm in audit UI, progress polling, `rolled_back: true` in history
- Optional **Auto-rollback on validation failure** checkbox on heal confirm dialog
- Post-rollback re-validation runs; run status visible in rollback history
- Only `AA|`-prefixed heal assets removed by default — customer tags never touched
- Production rollback to staging/dev environment preserved (Adobe republishes to same `publish_environment`)
- Rollback runs persisted with trigger reason (`manual`, `validation_failure`, `deploy_partial_failure`)
- Idempotent: second rollback on same `implementation_id` rejected if already `rolled_back`
- If team chooses Option B: version/library revert requires explicit operator consent + preview before execution

---

## Example User Flow — Auto-Heal with failed validation (Option A)

**Scenario:** Operator heals a form-tracking FAIL on a bank site; heal publishes but form start still does not fire.

| Step | What happens |
|---|---|
| **1. Audit + heal** | Operator selects FAIL row → confirms heal → chooses Adobe **Staging** publish environment |
| **2. Pre-heal snapshot** | Backend records live GTM version or Adobe staging library ref **before** any mutations |
| **3. Deploy** | App creates/updates `AA|` rules and data elements → publishes library to staging |
| **4. Auto-verify** | `auto_verify: true` re-audits healed URL |
| **5. Validation fails** | Form start scenario still FAIL; runtime proof shows no beacon |
| **6a. Today (no auto-rollback)** | Operator notices failure → manually clicks Rollback → confirms |
| **6b. With proposal** | If `auto_rollback: true`, `RollbackOrchestrator` runs rollback using the team's chosen strategy (Option A or B) |
| **7. Rollback executes** | **Option A:** Adobe disable heal resources → publish rollback library → delete manifest entities. **Option B:** Republish pre-heal library version |
| **8. Post-rollback validate** | Re-audit or runtime proof confirms staging is back to pre-heal behavior |
| **9. History** | `rollback_runs` row: trigger=`validation_failure`, status=`completed`, linked `implementation_id` |

**What the user sees after rollback**

| Panel | Content |
|---|---|
| **Heal status** | Rolled back — validation failure triggered compensating transaction |
| **Rollback run** | Run #42 · trigger: validation_failure · platform: adobe_launch · environment: staging |
| **Entities removed** | 2 rules, 3 data elements (manifest scope only) |
| **Stable marker** | Pre-heal library `lib_abc123` recorded; rollback applied per chosen strategy |
| **Next action** | Review heal plan; re-run heal with corrected plan if needed |

**Alternative flow — if team implements Option B (version revert)**

| Step | Action |
|---|---|
| Operator opens **Rollback preview** | Sees pre-heal container version `v47` or prior Adobe library to be republished |
| Operator confirms | Explicit consent — warns that version revert affects **all** container changes since v47 |
| Platform republishes | GTM `POST versions/{pre_heal_version_id}:publish` or Adobe prior library promote |
| Audit confirms | Mandatory post-rollback re-audit before marking resolved |
