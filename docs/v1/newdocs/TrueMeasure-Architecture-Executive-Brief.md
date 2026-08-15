# TrueMeasure — Architecture Executive Brief

> **Audience:** Management / stakeholders  
> **Date:** July 10, 2026  
> **Sources:** Product understanding, technical architecture review (AS-IS), target logical architecture (TO-BE)  
> **Repository:** `Acclerator-XDR-Web-App` (TrueMeasure codebase)

---

## 1. What TrueMeasure Is

**TrueMeasure** is an analytics tag management platform that helps teams go from *"what we want to measure"* to *"it is implemented, verified, and maintainable"* — across **Adobe Launch**, **Adobe Experience Platform (AEP) Web SDK**, and **Google Tag Manager (GTM)**.

### The core product loop

```
Define what to measure  →  Detect what's on the site  →  Deploy tags
        →  Audit if it works  →  Fix what's broken  →  Validate & prove it
```

### Key capabilities

| Capability | Business value |
|------------|----------------|
| **Define Goals (XDR)** | Turn business goals into structured measurement specs (Goal → KPI → Metric → Event) |
| **Quick Scan** | Detect Adobe, AEP, GTM, GA signals already on a site |
| **Comprehensive Audit** | Automated browser testing with health scores and failure reports |
| **Auto Heal** | Push fixes into Launch, GTM, or AEP Web SDK; rollback on failure |
| **Configure & Deploy** | Connect to vendor APIs and run implementation workflows |
| **Validate (XRapper)** | Compare business requirements vs live site behavior |
| **Monitor** | Dashboards, trends, scheduling, exportable evidence |

### Who uses it

| User | Primary use |
|------|-------------|
| Analytics engineers / tagging specialists | Configure, audit, heal |
| Marketing ops / analytics leads | Define goals, review results |
| Project / delivery managers | Track readiness, trends, go-live status |
| Approvers | Govern deploy releases *(backend exists; UI partial)* |

### Value proposition

> *"From business goals to live tags — seamless, consistent, and verifiable analytics tagging."*

---

## 2. Current Architecture (AS-IS)

### 2.1 Technology stack

```
┌─────────────────────────────────────────────────────────────┐
│  FRONTEND — React 18 + TypeScript + Vite (port 3000)        │
│  Tailwind, shadcn/ui, TanStack Query, React Router          │
└────────────────────────────┬────────────────────────────────┘
                             │ REST (JWT) + WebSocket
                             ▼
┌─────────────────────────────────────────────────────────────┐
│  BACKEND — FastAPI + Python (port 8000)                     │
│  SQLModel ORM │ Playwright │ WebSocket manager              │
└──────┬──────────────┬──────────────┬────────────────────────┘
       │              │              │
       ▼              ▼              ▼
   MySQL/SQLite   Redis/Celery*   Playwright browsers
                  (*removed from
                   main audit path)
       │
       ▼
   External APIs: Adobe IMS/Reactor, AEP Platform/Edge, Google OAuth/GTM
```

### 2.2 How the three platforms are built today

There is **no unified platform contract**. Three parallel stacks share only the interaction audit layer:

```
                    ┌─────────────────────────────────┐
                    │  SHARED: Interaction audit      │
                    │  (CTA, form, scroll, probes)    │
                    └──────────────┬──────────────────┘
                                   │
         ┌─────────────────────────┼─────────────────────────┐
         ▼                         ▼                         ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ Adobe Launch    │    │ GTM             │    │ AEP Web SDK     │
├─────────────────┤    ├─────────────────┤    ├─────────────────┤
│ Audit: 6.7k-line│    │ Audit: same     │    │ Audit: separate │
│ combined engine │    │ engine, GTM     │    │ 3.3k-line engine│
│                 │    │ branch          │    │                 │
│ Heal: modular   │    │ Heal: inline in │    │ Heal: Reactor-  │
│ launch_auto_    │    │ routes (~1.4k   │    │ based; orch.    │
│ heal/ (best)    │    │ lines)          │    │ not wired       │
│                 │    │                 │    │                 │
│ Rollback:       │    │ Rollback:       │    │ Rollback:       │
│ partial         │    │ partial         │    │ best effort     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

### 2.3 What works well

| Strength | Detail |
|----------|--------|
| **Domain knowledge (Adobe Launch)** | Send Beacon chains, library publish, heal module — most mature part of codebase |
| **Shared interaction audit** | CTA/form/scroll probing is correctly abstracted across platforms |
| **Tracking contracts** | Right mental model linking Define Goals → Audit → Heal → Validate |
| **GTM deploy API usage** | Correct GTM API v2 entity model for container deployment |
| **AEP audit** | Solid Edge `/interact` XDM validation |
| **Demo / pilot readiness** | Product works for internal demos and single-customer pilots at low volume |

---

## 3. Architecture Assessment

### 3.1 Executive verdict

| Dimension | Grade | Summary |
|-----------|-------|---------|
| Adobe Launch domain correctness | **B+** | Heal module is competent; rollback incomplete |
| GTM domain correctness | **B** (deploy) / **D** (heal) | Deploy correct; proof and rollback weak |
| AEP domain correctness | **B−** | Audit solid; heal fragmented, orchestrator unused |
| Cross-platform architecture | **D+** | Three parallel stacks, no plugin model |
| Audit → Heal → Publish pipeline | **C** | Shared detection; execution paths diverge |
| Enterprise readiness | **D** | **Will not ship enterprise-grade as-is** |
| Scalability | **C−** | In-process threads; no durable job queue for audits |

### 3.2 Can we ship enterprise-ready today?

| Deployment target | Ready? | What breaks first |
|-------------------|--------|-------------------|
| Internal demo / POC | **Yes** | Edge-case heal failures; orphan UI flows |
| Single customer pilot (low volume) | **Yes, with eyes open** | Concurrent audits; partial rollback |
| Multi-customer SaaS | **No** | Security, scaling, tenant isolation |
| Enterprise (governance + SLA + scale) | **No** | Security, rollback, proof loops, job queue |

### 3.3 Enterprise readiness checklist

| Requirement | Current state | Ships? |
|-------------|---------------|--------|
| Server-side RBAC on all sensitive endpoints | User CRUD, heal routes largely unguarded | ❌ |
| Deploy approval & audit trail | Backend queue exists; **no frontend** | ❌ |
| Rollback restores prior state | Only deletes `created`; **ignores `updated`** | ❌ |
| Capability flags match implementation | AEP heal routes exist; API says "not implemented" | ❌ |
| Durable job queue for audits | Celery removed from main audit path | ❌ |
| Closed-loop heal (deploy → prove → rollback) | Launch partial; GTM none; AEP orchestrator unwired | ❌ |
| Horizontal scaling | Audits in-process; WebSocket single-node | ❌ |
| Platform extensibility (add vendor #4) | ~15+ touch points per platform | ❌ |

### 3.4 Critical issues (top 6)

```
P0 — MUST FIX FOR ENTERPRISE
────────────────────────────
1. Rollback cannot restore UPDATED entities (Launch + GTM)
   → "Rollback" leaves patched rules/tags in place

2. Autotag/heal routes largely UNAUTHENTICATED
   → Unauthorized tag deployment to customer Adobe/GTM accounts

3. User CRUD without admin guard
   → Any authenticated user can escalate privileges

4. GTM publishes on compilerError=true
   → Can ship broken container versions

5. AEP capability matrix says heal unsupported; routes exist
   → UI misleads; wrong contract in tests

6. Orchestrators built but NOT wired to production
   → Documented closed-loop exists in tests only
```

### 3.5 Structural debt (maintainability)

| Problem | Impact |
|---------|--------|
| `autotag_main.py` (~9,000 lines) | Unmaintainable god-object |
| Launch + GTM in one 6,700-line audit class | GTM changes risk breaking Launch |
| Duplicate audit engine in `services/` | Already diverged from `core/` |
| Duplicate autotag controller + routes (~7k lines each) | Merge conflicts, confusion |
| 2,800-line frontend configure form | All platforms in one component |
| 5+ platform ID vocabularies | Alias map complexity |

---

## 4. Target Architecture (TO-BE)

### 4.1 Design principles

| # | Principle |
|---|-----------|
| 1 | **One lifecycle, many platforms** — same user journey regardless of vendor |
| 2 | **Platform logic behind a registry** — adding Tealium = one plugin, not 15 file edits |
| 3 | **Shared interaction engine, platform-specific signals** — probe once; validate beacons per vendor |
| 4 | **Contracts are the spine** — XDR bridges Define → Audit → Heal → Validate |
| 5 | **Closed-loop heal** — deploy → publish → runtime proof → rollback on failure |
| 6 | **Manifest everything mutable** — every created/updated entity recorded for rollback |
| 7 | **Long work is a job, not a thread** — audits/deploys in durable worker tier |
| 8 | **Security on the server** — RBAC enforced on API, not UI-only |

### 4.2 Target system context

```
┌──────────────────────────────────────────────────────────────┐
│  USERS: Analytics Engineers │ Marketing Ops │ PMs │ Approvers │
└────────────────────────────┬─────────────────────────────────┘
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  TRUEMEASURE WEB APP (React SPA)                             │
└────────────────────────────┬─────────────────────────────────┘
                             │ HTTPS + WSS
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  API LAYER — FastAPI │ JWT │ RBAC │ Thin controllers         │
└───────┬─────────────────────┬────────────────────┬───────────┘
        │                     │                    │
        ▼                     ▼                    ▼
┌───────────────┐   ┌─────────────────┐   ┌────────────────┐
│ CORE DOMAIN   │   │ WORKER TIER     │   │ EXTERNAL APIs  │
│ SERVICES      │◄─►│ (Job Queue)     │──►│ Adobe, AEP,    │
│               │   │ Audit/Deploy/   │   │ Google GTM     │
│ Orchestrators │   │ Scan/Validate   │   │                │
│ PlatformReg.  │   │                 │   │                │
└───────┬───────┘   └────────┬────────┘   └────────────────┘
        │                    │
        ▼                    ▼
   MySQL/PostgreSQL      Redis (queue + pub/sub)
        │
        ▼
   Playwright Browser Pool (workers)
```

### 4.3 Platform plugin model

Each vendor implements the **same contract** behind a central registry:

```
                    ┌─────────────────────────┐
                    │   PLATFORM REGISTRY     │
                    │   launch │ gtm │ aep    │
                    └───────────┬─────────────┘
                                │
          ┌─────────────────────┼─────────────────────┐
          ▼                     ▼                     ▼
   ┌─────────────┐       ┌─────────────┐       ┌─────────────┐
   │ launch/     │       │ gtm/        │       │ aep_websdk/ │
   │ AuditAdapter│       │ AuditAdapter│       │ AuditAdapter│
   │ HealExecutor│       │ HealExecutor│       │ HealExecutor│
   │ PublishSvc  │       │ PublishSvc  │       │ PublishSvc  │
   │ ProofDriver │       │ ProofDriver │       │ ProofDriver │
   │ RollbackSvc │       │ RollbackSvc │       │ RollbackSvc │
   └─────────────┘       └─────────────┘       └─────────────┘
```

### 4.4 Unified heal pipeline (target)

```
User selects failures → Auto Heal
        │
        ▼
┌───────────────────┐
│ HealOrchestrator  │  ← SINGLE entry point (all platforms)
└─────────┬─────────┘
          │
    Plan → Deploy → Publish → Prove → Record manifest
          │                        │
          │                   FAIL? → Rollback
          ▼
    Health score delta + Activity log
```

### 4.5 AS-IS vs TO-BE summary

| Area | Today (AS-IS) | Target (TO-BE) |
|------|---------------|----------------|
| Platform model | 3 parallel stacks, if/else | PlatformRegistry + plugins |
| Heal entry | 3 different route handlers | Single HealOrchestrator |
| Orchestrators | Built but not wired | Wired to production |
| GTM deploy | ~1,400 lines in routes | `platforms/gtm/` module |
| Manifest / rollback | 3 patterns; `created` only | Unified; `created` + `updated` + pre-snapshot |
| Runtime proof | Launch partial; GTM none; AEP manual | All platforms in heal loop |
| Jobs | In-process threads | Durable worker queue |
| WebSocket | Single-node | Redis pub/sub |
| Frontend configure | One 2,800-line form | Per-platform plugins |
| Enterprise RBAC | UI-only in places | Server-enforced |

---

## 5. Remediation Roadmap

**Estimated effort to enterprise-grade architecture: 4–6 months** of focused platform engineering *(assuming no major new features during remediation)*.

```
Phase 1 — Stop the Bleeding          Phase 2 — Platform Foundation
                        
─────────────────────────            ─────────────────────────
• Security hardening                 • PLATFORM_REGISTRY (BE + FE)
• Fix rollback for updated entities    • Split Launch/GTM audit engines
• Fix GTM compilerError handling     • Extract GTM deploy from routes
• Fix capability matrix (AEP)        • Wire heal orchestrators
• Consolidate duplicate autotag      • Unified manifest schema
  routes/controller                    • Single platform ID enum
• Delete audit engine fork

Phase 3 — Enterprise Hardening       Phase 4 — Extensibility
                         
─────────────────────────            ─────────────────────────
• Durable job queue (audit/deploy)   • Platform #4 via registry
• GTM + AEP runtime proof in loop    • Delete god-files
• Deploy governance UI               • Define Goals UI consolidation
• GTM version-snapshot rollback
• Browser worker pool
• WebSocket multi-instance
```

### Phase outcomes

| Phase | Outcome | Unlocks |
|-------|---------|---------|
| **1** | Security + correctness baseline | Safe pilot expansion |
| **2** | Modular platform architecture | Team velocity; easier maintenance |
| **3** | Enterprise operations | Multi-tenant SaaS; SLA-capable |
| **4** | Proven extensibility | New vendor onboarding in ~1 week |

---

## 6. Recommendations & Decision Points

### Three key takeaways

1. **TrueMeasure is a capable MVP with real Adobe/GTM domain knowledge** — especially Adobe Launch heal — but it was built to ship three platforms fast, not as a long-term platform architecture.

2. **Enterprise customers will hit structural walls** — security gaps, incomplete rollback, missing proof loops, scaling limits — not just UI bugs. Cosmetic fixes alone will not suffice.

3. **The fix is consolidation, not more features** — one platform registry, one heal pipeline, one manifest model, wired orchestrators, and a job queue. Until then, position this as **pilot architecture**, not enterprise architecture.

### Deployment recommendation (today)

| Use case | Recommendation |
|----------|----------------|
| Sales demos, internal POC | **Proceed** — product demonstrates value |
| Single-customer pilot (controlled volume) | **Proceed with documented limitations** |
| Multi-customer SaaS launch | **Do not proceed** without Phase 1–3 |
| Enterprise RFP / compliance-heavy deal | **Do not proceed** without full remediation |

### Investment decision

| Option | Trade-off |
|--------|-----------|
| **A. Continue feature development on current architecture** | Faster short-term demos; compounding debt; enterprise blockers remain |
| **B. Pause features; execute 4–6 month remediation** | Slower near-term roadmap; unlocks enterprise, scale, and vendor #4 |
| **C. Hybrid — Phase 1 immediately + parallel limited features** | Balanced; stops security/correctness bleeding while planning Phase 2 |

**Recommended:** **Option C** — execute Phase 1 (security + rollback + consolidation) immediately; commit to Phase 2 before any enterprise sales commitments.

---

## Appendix: Product lifecycle (reference)

```
┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐
│  CREATE  │──►│  SCAN    │──►│  DEFINE  │──►│ CONFIGURE│──►│  AUDIT   │
│  Project │   │  Detect  │   │  Goals   │   │  Connect │   │  Diagnose│
└──────────┘   └──────────┘   └──────────┘   └──────────┘   └────┬─────┘
                                                                  │
                    ┌─────────────────────────────────────────────┤
                    ▼                                             ▼
             ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────────┐
             │  HEAL    │──►│ PROVE    │──►│ VALIDATE │──►│ MONITOR  │
             │  Fix     │   │ Runtime  │   │ XRapper  │   │ Trends   │
             └────┬─────┘   └──────────┘   └──────────┘   └──────────┘
                  │ (on failure)
                  ▼
             ┌──────────┐
             │ ROLLBACK │
             └──────────┘

Governance overlay: DEPLOY REQUEST → REVIEW → APPROVE → EXECUTE
```

---

*This brief synthesizes: [TrueMeasure-Complete-Understanding.md](./TrueMeasure-Complete-Understanding.md), [Technical-Architecture-Review.md](./Technical-Architecture-Review.md), and [Target-Logical-Architecture.md](./Target-Logical-Architecture.md).*
