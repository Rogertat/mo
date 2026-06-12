# Adobe Analytics Platform Features — Overview

**Version:** 1.3.0  
**Date:** 2026-06-11  
**Status:** Active  

This document is the entry point for Adobe-related features in Accelerator XDR.

**Adobe Auto-Heal goal:** Detect tracking issues on pages → deploy Adobe fixes → verify on the same pages → improve health score. The implementation differs from GTM (Launch rules vs GTM tags), but the **outcome** is the same.

> **Priority:** **Adobe Launch first.** Close the detect → plan → fix → verify → score loop for `adobe_launch` before AEP Web SDK Auto-Heal. See [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md).

> **Dynamic responses:** All heal outputs (validation, plan, deploy, verify, score, messaging) must be **runtime-computed** from audit rows, URLs, form index/phase, and Define Goals — never static canned answers. See [Adobe-Auto-Heal.md §1.1](./Adobe-Auto-Heal.md#11-dynamic-vs-static-response-model).

---

## Module Index

| Module | Status | Purpose | Detailed doc |
|--------|--------|---------|--------------|
| **0. Adobe Launch Priority** | **Active** | Launch-first roadmap, gaps, and manual workflow | [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md) |
| **1. Adobe Analytics Diagnostics** | **Production** | Detect issues on live pages (Phase 1 of outcome loop) | [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md) |
| **2. Adobe Auto-Heal** | **Partial (Launch)** | Plan, fix, verify, and score improvement (Phases 2–5) | [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) |

---

## The Outcome Loop

```mermaid
flowchart LR
  A[1. Detect] --> B[2. Plan]
  B --> C[3. Fix]
  C --> D[4. Verify]
  D --> E[5. Score improves]
```

| Phase | Module | Status |
|-------|--------|--------|
| 1. Detect | Diagnostics | **Live** |
| 2. Plan | Auto-Heal | Partial — goal mapping yes; **dynamic** per-`scenario_id` plan not built |
| 3. Fix | Auto-Heal | Partial — deploy runs; **static** full XDR today, **dynamic** scoped target |
| 4. Verify | Auto-Heal | Manual re-audit; target = dynamic re-check per `row_keys` |
| 5. Score | Diagnostics + heal record | Manual compare; target = dynamic delta per healed scenarios |

See [Adobe-Auto-Heal.md §2–7](./Adobe-Auto-Heal.md) for full phase documentation.

---

## Audit Types Supported

| UI label | Frontend `AuditType` | Backend `audit_type` | Engine |
|----------|---------------------|----------------------|--------|
| Adobe Launch | `adobe_launch` | `launch` | `AdvancedAnalyticsAuditEngine` |
| AEP Web SDK | `aep_websdk` | `aep_websdk` | `AepWebSdkAuditEngine` |

**Implementation priority:** Launch (`adobe_launch`) — diagnostics live, Auto-Heal partial. AEP Web SDK diagnostics live; Auto-Heal deferred until Launch loop is closed. See [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md).

GTM audits are documented in [GTM-Features-Overview.md](./GTM-Features-Overview.md).

---

## High-Level Architecture

```mermaid
flowchart TB
  subgraph Diagnostics["1. Detect (live)"]
    D1[Audit Page] --> D2[ComprehensiveAuditService]
    D2 --> D3{audit_type}
    D3 -->|launch| D4[AdvancedAnalyticsAuditEngine]
    D3 -->|aep_websdk| D5[AepWebSdkAuditEngine]
    D4 --> D6[Scenarios + health score]
    D5 --> D6
  end

  subgraph AutoHeal["2–5. Plan / Fix / Verify / Score (partial)"]
    H1[Audit Results FAIL/WARN] --> H2[Plan from goals + scenario_ids]
    H2 --> H3[autotag_main → Reactor / AEP APIs]
    H3 --> H4[Re-audit same URLs]
    H4 --> H5[Health score delta]
  end

  D6 --> H1
```

---

## End-to-End User Journey

### Today

| Step | Action | Outcome |
|------|--------|---------|
| 1 | Run Adobe audit | FAIL/WARN scenarios + health score |
| 2 | Review Audit Results | Identify issues |
| 3 | (Optional) Connect Adobe | Saved in `AutotagConfigureDB` |
| 4 | Auto Heal Now | Full deploy may start; no auto verify |
| 5 | Manually re-run audit | User confirms if fixed |

### Target

| Step | Action | Outcome |
|------|--------|---------|
| 1 | Run Adobe audit | Baseline score + failing scenarios |
| 2 | Select issues → Auto Heal | Scoped deploy to existing property |
| 3 | Auto verify | Re-audit healed URLs |
| 4 | UI updates | **Healed ✓ Verified**, score 52 → 71 |
| 5 | (Optional) Rollback | Revert Launch changes if verify fails |

---

## Adobe vs GTM (same outcome)

| | GTM | Adobe |
|---|-----|-------|
| Detect | GA4 hits + GTM presence | `/b/ss/` or alloy XDM |
| Fix | GTM tags/triggers publish | Launch rules/library publish |
| Verify | Re-audit scenarios | Same engine, same URLs |
| Score | PRD weighted | Same PRD weighted |

---

## Key Source Files

### Frontend

| File | Role |
|------|------|
| `frontend/app/audit/page.tsx` | Audit type selection |
| `frontend/components/audit-results-real.tsx` | Results, heal selection, connect |
| `frontend/lib/audit-auto-heal-service.ts` | Heal orchestration |
| `frontend/lib/audit-deploy-connection.ts` | Adobe config saved checks |
| `frontend/lib/constants/audit-to-goal-mapping.ts` | Category → goal mapping |

### Backend

| File | Role |
|------|------|
| `backend/services/advanced_analytics_audit_engine.py` | Launch diagnostics |
| `backend/services/aep_websdk_audit_engine.py` | AEP Web SDK diagnostics |
| `backend/autotag_main.py` | Launch / AEP deploy engine |
| `backend/routers/autotag_routes.py` | Configure, dynamic-implementations |

---

## Capability Matrix

| Capability | Diagnostics | Auto-Heal today | Auto-Heal target |
|------------|-------------|-----------------|------------------|
| Read live pages | Yes | — | — |
| Identify issues (scenarios) | Yes | Uses audit output | Same |
| Map to XDR goals | — | Yes | Yes |
| Scoped fix by scenario | — | No | Yes |
| Adobe API deploy | — | Full XDR | Scoped rules/elements |
| Auto re-audit verify | — | No | Yes |
| Health score delta | Yes (per audit) | No | Yes (on heal record) |
| Heal status in UI | — | No (GTM only) | Yes |
| Site prerequisite validation (Launch) | — | **Yes** (4 dynamic checks + popup) | Yes |
| Dynamic form heal (all phases / indices) | — | Detect dynamic IDs; heal not scoped yet | Yes |
| Rollback | — | No | Optional |

---

## Related Documentation

- [Adobe-Launch-Website-Integration.md](./Adobe-Launch-Website-Integration.md) — **Complete guide**: website embed, Launch ↔ Analytics flow, three modules, GTM comparison
- [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md) — **Launch-first** roadmap, gaps, manual workflow
- [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) — Full outcome loop (detect → plan → fix → verify → score)
- [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md) — Phase 1 detail
- [GTM-Features-Overview.md](./GTM-Features-Overview.md) — GTM equivalent
- [TAD-Updated.md](./TAD-Updated.md) — Platform architecture
