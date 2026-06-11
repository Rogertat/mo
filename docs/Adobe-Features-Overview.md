# Adobe Analytics Platform Features — Overview

**Version:** 1.0.0  
**Date:** 2026-06-11  
**Status:** Active  

This document is the entry point for Adobe-related features in Accelerator XDR. Adobe is exposed in the product as **Diagnostics** (audit) today; **Auto-Heal** (automated remediation via Adobe Launch or AEP Web SDK) has partial backend/frontend code but is not at parity with GTM Auto-Heal.

---

## Module Index

| Module | Status | Purpose | Detailed doc |
|--------|--------|---------|--------------|
| **1. Adobe Analytics Diagnostics** | **Production** | Playwright audit of Adobe Launch / AppMeasurement / AEP Web SDK | [Adobe-Analytics-Diagnostics.md](./Adobe-Analytics-Diagnostics.md) |
| **2. Adobe Auto-Heal** | **Partial / design** | Map audit issues → XDR goals → deploy Adobe tags | [Adobe-Auto-Heal.md](./Adobe-Auto-Heal.md) |

---

## Audit Types Supported

| UI label | Frontend `AuditType` | Backend `audit_type` | Engine |
|----------|---------------------|----------------------|--------|
| Adobe Launch | `adobe_launch` | `launch` | `AdvancedAnalyticsAuditEngine` |
| AEP Web SDK | `aep_websdk` | `aep_websdk` | `AepWebSdkAuditEngine` |

GTM audits use a separate engine and are documented in [GTM-Features-Overview.md](./GTM-Features-Overview.md).

---

## High-Level Architecture

```mermaid
flowchart TB
  subgraph Diagnostics["1. Adobe Analytics Diagnostics (live)"]
    D1[Audit Page UI] --> D2[ComprehensiveAuditService]
    D2 --> D3{audit_type}
    D3 -->|launch| D4[AdvancedAnalyticsAuditEngine]
    D3 -->|aep_websdk| D5[AepWebSdkAuditEngine]
    D4 --> D6[Playwright: beacons, Launch, CTA, forms, scroll]
    D5 --> D6
    D6 --> D7[Scenario results in DB]
  end

  subgraph AutoHeal["2. Adobe Auto-Heal (partial)"]
    H1[Audit Results: FAIL/WARN rows] --> H2[runAuditAutoHealDeploy]
    H2 --> H3[Map categories → goals → KPIs]
    H3 --> H4[saveProjectCompleteDetails]
    H4 --> H5[triggerDynamicImplementation / trigger-implementation]
    H5 --> H6[autotag_main.execute_implementation]
    H6 --> H7[Adobe Reactor API / AEP Schema API]
  end

  D7 --> H1
```

---

## End-to-End User Journey (Today)

| Step | Module | User action | System outcome |
|------|--------|-------------|----------------|
| 1 | Diagnostics | Run Adobe Launch or AEP Web SDK audit | FAIL/WARN/PASS scenario rows |
| 2 | Diagnostics | Review Audit Results, export Excel | Weighted health score, category breakdown |
| 3 | Auto-Heal | Connect Adobe Launch / AEP (optional) | Config saved in `AutotagConfigureDB` |
| 4 | Auto-Heal | Select issues → Auto Heal Now | **Partial:** deploy may start but heal records/rollback not wired like GTM |
| 5 | Diagnostics | Re-run audit | Verify fixes manually |

---

## Key Source Files

### Frontend

| File | Role |
|------|------|
| `frontend/app/audit/page.tsx` | Audit type selection (`adobe_launch`, `aep_websdk`) |
| `frontend/components/audit-results-real.tsx` | Results UI, heal selection, connect deploy |
| `frontend/components/auto-tag-configure-form.tsx` | Adobe IMS credentials and property setup |
| `frontend/lib/audit-auto-heal-service.ts` | Auto-Heal orchestration (Adobe path uses `triggerDynamicImplementation`) |
| `frontend/lib/audit-deploy-connection.ts` | `isAdobeLaunchConfigurationSaved`, `isAepWebSdkConfigurationSaved` |
| `frontend/lib/audit-deploy-credentials.ts` | Build credentials + XDR config for deploy |
| `frontend/lib/constants/audit-to-goal-mapping.ts` | Shared category → goal mapping (also used by GTM heal) |

### Backend

| File | Role |
|------|------|
| `backend/services/comprehensive_audit_service.py` | Audit orchestration, engine routing, live persist |
| `backend/services/advanced_analytics_audit_engine.py` | Adobe Launch / AppMeasurement diagnostics |
| `backend/services/aep_websdk_audit_engine.py` | AEP Web SDK (`alloy`) diagnostics |
| `backend/services/form_tracking_engine.py` | Form beacon analysis (Adobe + AEP) |
| `backend/services/cta_tracking_engine.py` | CTA click analysis |
| `backend/services/scroll_depth_analyzer.py` | Scroll depth (Adobe AA + Web SDK modes) |
| `backend/services/page404_tracking_engine.py` | 404 page tagging |
| `backend/autotag_main.py` | Adobe Launch / AEP implementation engine |
| `backend/routers/autotag_routes.py` | Configure, `dynamic-implementations`, `trigger-implementation` |

---

## Diagnostics vs Auto-Heal

| Capability | Adobe Diagnostics | Adobe Auto-Heal (current) | Adobe Auto-Heal (target — see design doc) |
|------------|--------------------|-----------------------------|-------------------------------------------|
| Read live site | Yes | — | — |
| Adobe API writes | No | Partial (full property deploy) | Scoped rule/element deploy |
| Issue → goal mapping | — | Yes (shared with GTM) | Yes |
| Heal records in UI | — | No (GTM only) | Yes |
| Rollback | — | No | Yes (manifest-based) |
| Progress polling | Live audit stream | Yes (`implementation-status`) | Yes |

---

## Related Documentation

- [GTM-Features-Overview.md](./GTM-Features-Overview.md) — GTM audit + GTM Auto-Heal (reference implementation)
- [TAD-Updated.md](./TAD-Updated.md) — Platform architecture §3.4–3.5
- [../md-files/Adobe-Autotag.md](../md-files/Adobe-Autotag.md) — Auto-Tag product concept
- [../md-files/Adobe-Autotag-Technical-Architecture.md](../md-files/Adobe-Autotag-Technical-Architecture.md) — Adobe Launch integration architecture
