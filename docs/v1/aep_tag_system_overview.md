# AEP Tag Auditing & Fixing — Overview

> A plain-language companion to the technical plan in [`aep_tag_system_class_382cfdf5.plan.md`](./aep_tag_system_class_382cfdf5.plan.md).

---

## What we are building

We are organizing how the app **checks** and **fixes** Adobe Experience Platform (AEP) website tracking into one clear backend “system.”

Today, the same work is spread across several places. The goal is **not** to rewrite how auditing or healing works — only to **bring the entry points together** so the rest of the app has one consistent way to:

1. **Audit** — scan a page and report what is wrong with tracking  
2. **Auto Heal** — apply automated fixes where we know how  
3. **Rollback** — undo a previous auto-heal if needed  

Think of it as giving AEP audit/heal/rollback a single front door, while keeping the proven logic underneath.

---

## Why this matters

| Today | After |
|-------|-------|
| Audit, heal, and rollback logic live in different routes and services | One system handles all three actions |
| Harder to test and reason about end-to-end | Clear contract: same inputs/outputs every time |
| Future changes touch many files | Changes stay localized behind one interface |

**Important:** User-visible behavior stays the same. Labels like **Dark Data** and **Mistracked**, heal eligibility, and rollback behavior do not change.

---

## The three capabilities

### 1. Audit — “What’s broken on this page?”

**What happens**

- User provides a URL (and project context).
- The system opens the page in a browser, simulates real user actions (clicks, forms, scroll, etc.), and watches what tracking data Adobe sends.
- It produces a list of **scenarios** — each one describes a specific interaction and whether tracking worked.

**How we classify results** (unchanged)

| Result | User-facing label | Meaning |
|--------|-------------------|---------|
| **PASS** | — | Tracking worked as expected |
| **WARN** | Mistracked | Something was tracked, but incorrectly or incompletely |
| **FAIL** | Dark Data | User action happened, but required tracking did not |
| **ORPHAN / INFO** | — | Informational or edge cases |

**Where this plugs in**

- The existing “comprehensive audit” flow for AEP Web SDK will call this new system instead of reaching deep into audit code directly.
- Results still save to the same database tables users already see in the audit UI.

---

### 2. Auto Heal — “Can we fix this automatically?”

**What happens**

- After an audit, some issues can be fixed without manual tag work.
- For eligible issues, the system builds a fix plan and pushes changes into the customer’s Adobe Tags (Reactor) setup — rules, data elements, library publish, etc.
- It records what was created or changed so rollback is possible later.

**What gets fixed (unchanged rules)**

- Only issues we have a known **recipe** for.
- Issues marked as not healable are skipped.
- Some fix types add new tracking rules; others adjust existing ones (advanced correction types may still be limited in non-test environments).

**Where this plugs in**

- The existing **Trigger Implementation** action for AEP (started from audit results) will go through this system.
- Prerequisites stay the same: Web SDK property, datastream, and publish environment must be configured first.

---

### 3. Rollback — “Undo the last auto-heal”

**What happens**

- Uses a saved record (manifest) of everything the auto-heal created or changed.
- Removes those changes from the Adobe Tags library, republishes, and cleans up created resources.
- Supports **full rollback** (everything from one heal run) or **partial rollback** (specific scenarios only).

**Where this plugs in**

- The existing **Rollback** action in audit results for AEP heals will call this system.

---

## High-level flow

```mermaid
flowchart LR
  User["User in app"] --> Audit["1. Run AEP audit"]
  Audit --> Results["See scenarios: PASS / Mistracked / Dark Data"]
  Results --> Heal["2. Auto Heal eligible issues"]
  Heal --> Deploy["Changes published to Adobe Tags"]
  Deploy --> Rollback["3. Rollback if needed"]
  Rollback --> Restore["Site tags restored to pre-heal state"]
```

---

## Work plan (non-technical)

| Step | What we will do |
|------|-----------------|
| **1. Create the new package** | Add a dedicated backend folder with a clear interface and three focused modules: audit, heal, rollback |
| **2. Wire up audit** | Connect existing audit engine and scenario handling; keep save-to-database behavior |
| **3. Wire up auto heal** | Connect existing heal planning and Adobe Tags deployment |
| **4. Wire up rollback** | Connect existing rollback logic with clear request/result shapes |
| **5. Update callers** | Point existing audit and autotag API routes at the new system (thin adapters only) |
| **6. Add tests** | Unit tests with mock Adobe Tags client so we can verify without live Adobe calls |
| **7. Verify frontend** | Confirm audit type selection, heal trigger, and rollback still hit the right AEP endpoints |

---

## What users see in the app (frontend)

Most of the UI already exists. This backend change should **not** require new screens or concepts. We only need to confirm these paths still work:

| User action | What to verify |
|-------------|----------------|
| Start an AEP audit | **AEP Web SDK** appears as an audit type where audits are started (some pages may still default to Launch only) |
| View results | Scenario table still shows PASS / Mistracked / Dark Data from saved audit data |
| Configure for heal | Web SDK property, datastream, and publish environment form is complete |
| Trigger Auto Heal | Heal runs against **AEP** endpoints, not Launch heal endpoints |
| Rollback a heal | Rollback uses the **AEP rollback** endpoint |

**No new API contract for the frontend** is planned — existing `/api/autotag/aep/*` and comprehensive audit endpoints stay as they are.

---

## Rollout approach

1. **Add the new system** alongside existing code — nothing switches yet.  
2. **Redirect existing entry points** to use the new system (audit service + autotag routes).  
3. **Tidy persistence** so audit save behavior lives in one place.  
4. **Optional later:** closed-loop heal (deploy → verify on page → auto-rollback on failure) behind a feature flag.  
5. **Long term:** treat the new interface as the public surface; direct internal imports become implementation details.

Each step should be shippable without changing what users experience day to day.

---

## Explicitly out of scope

- Rewriting how the browser simulates clicks and detects tracking gaps  
- Live deployment of advanced “correct existing rule” heal types (still test/mock limited)  
- Adobe Launch Analytics auto-heal (separate system)  
- New database tables — we keep using existing audit and heal manifest storage  

---

## Summary

We are **organizing**, not reinventing. One backend system will own AEP **audit**, **auto heal**, and **rollback**, composing today’s working pieces. The app should behave the same for users, but be easier to maintain, test, and extend.
