# GTM Platform Features — Overview

**Version:** 1.0.0  
**Date:** 2026-06-11  
**Status:** Active  

This document is the entry point for the three independent GTM-related feature modules in Accelerator XDR. Each module has its own detailed technical document.

---

## Module Index

| Module | Purpose | Detailed doc |
|--------|---------|--------------|
| **1. GTM Analytics Audit** | Diagnose tracking gaps on live pages (read-only) | [GTM-Analytics-Audit.md](./GTM-Analytics-Audit.md) |
| **2. Google GTM Integration & Deployment** | OAuth, configure, and publish tags via GTM API | [Google-GTM-Integration-Deployment.md](./Google-GTM-Integration-Deployment.md) |
| **3. Auto-Heal** | Map audit issues → XDR goals → trigger GTM deploy | [Auto-Heal.md](./Auto-Heal.md) |

---

## High-Level Architecture

```mermaid
flowchart TB
  subgraph Audit["1. GTM Analytics Audit"]
    A1[Audit Page UI] --> A2[ComprehensiveAuditService]
    A2 --> A3[AdvancedAnalyticsAuditEngine audit_type=gtm]
    A3 --> A4[Playwright: GA4 hits + interactions]
    A4 --> A5[Scenario results in DB]
  end

  subgraph GTM["2. Google GTM Integration"]
    G1[AutoTagConfigureForm] --> G2[OAuth + /gtm/configure]
    G2 --> G3[(AutotagConfigureDB)]
    G3 --> G4[/gtm/trigger-implementation]
    G4 --> G5[GTM API v2: vars/triggers/tags/publish]
  end

  subgraph Heal["3. Auto-Heal"]
    H1[Audit Results: select FAIL/WARN rows] --> H2[runAuditAutoHealDeploy]
    H2 --> H3[Map categories → industry goals → KPIs]
    H3 --> H4[Save ProjectCompleteDetails]
    H4 --> G4
    G5 --> H5[GtmDeployProgressDialog polls status]
    H5 --> H6[Heal records + optional rollback]
  end

  A5 --> H1
  G2 --> H1
```

---

## End-to-End User Journey

| Step | Module | User action | System outcome |
|------|--------|-------------|----------------|
| 1 | Audit | Run GTM audit on a project URL | Scenario rows with FAIL/WARN/PASS |
| 2 | GTM | Connect GTM (once per project) | OAuth + container config saved |
| 3 | Auto-Heal | Select issues → Fix Now | Scoped goals saved + deploy triggered |
| 4 | GTM | (automatic) | Tags, triggers, variables published in GTM |
| 5 | Audit | Re-run audit | Verify previously failed scenarios pass |
| 6 | Auto-Heal | Rollback (optional) | GTM entities removed; heal cleared |

---

## Key Source Files

### Frontend

| File | Role |
|------|------|
| `frontend/app/audit/page.tsx` | Audit type selection and run |
| `frontend/components/audit-results-real.tsx` | Results UI, heal selection, connect GTM |
| `frontend/components/auto-tag-configure-form.tsx` | GTM OAuth and configuration wizard |
| `frontend/components/gtm-deploy-progress-dialog.tsx` | Deploy progress polling |
| `frontend/lib/audit-auto-heal-service.ts` | Auto-Heal orchestration |
| `frontend/lib/audit-gtm-connection.ts` | GTM OAuth session and saved-config checks |
| `frontend/lib/constants/audit-to-goal-mapping.ts` | Category → goal and issue → metric maps |
| `frontend/lib/gtm-audit-playbook.ts` | Business impact and recommendation copy |

### Backend

| File | Role |
|------|------|
| `backend/services/comprehensive_audit_service.py` | Audit orchestration and live persist |
| `backend/services/advanced_analytics_audit_engine.py` | GTM/GA4 Playwright audit engine |
| `backend/services/gtm_validation_service.py` | Post-crawl GTM/GA4 validation |
| `backend/services/gtm_data_layer_service.py` | In-page dataLayer and GTM probes |
| `backend/routers/autotag_routes.py` | GTM OAuth, configure, deploy, rollback APIs |
| `backend/services/gtm_deploy_catalog.py` | Build event definitions from XDR goals |
| `backend/services/gtm_deploy_manifest.py` | Track entities for rollback |
| `backend/services/gtm_rollback_service.py` | Rollback GTM Auto-Heal deploys |
| `backend/services/gtm_workspace_utils.py` | Workspace resolve/create/publish helpers |

---

## Important Constraint

**Auto-Heal deploys GTM container tags.** The website must already load GTM and push matching `dataLayer` events. Auto-Heal does not modify the site CMS or inject the GTM snippet into page templates.

---

## Related Documentation

- [TAD-Updated.md](./TAD-Updated.md) — Platform technical architecture (§3.4 Deployment Integrations)
- [PRD-updated.md](./PRD-updated.md) — Product requirements
- [Adobe-Features-Overview.md](./Adobe-Features-Overview.md) — Adobe Diagnostics + Auto-Heal (parallel doc set)
- [Adobe-Launch-Priority.md](./Adobe-Launch-Priority.md) — Adobe Launch-first roadmap (high priority)
- [../md-files/Adobe-Autotag.md](../md-files/Adobe-Autotag.md) — Auto-Tag product concept (Adobe + GTM)
