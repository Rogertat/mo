# Program Structure & File Map

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Parent:** [README](./README.md)  
**Next:** [API & Data Model](./09-API-Data-Model.md)

---

## 1. Five-plane program structure

```text
┌─────────────────────────────────────────────────────────────────────┐
│ PLANE 1 — CONFIGURATION                                             │
│ audit_interaction_filter_* · heal_interaction_mappings              │
│ tracking_blueprint_registry (NEW)                                   │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────────┐
│ PLANE 2 — DISCOVERY (NEW)                                           │
│ interaction_discovery/                                              │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────────┐
│ PLANE 3 — PRESCRIPTION (NEW)                                        │
│ tracking_blueprint_registry · tracking_contract_generator             │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────────┐
│ PLANE 4 — DIAGNOSIS (EXTENDED)                                      │
│ engines · probes · tracking_contract_comparator                       │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────────┐
│ PLANE 5 — REMEDIATION (EXTENDED)                                    │
│ goal_generator · heal · autotag                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 2. Backend directory (future)

```text
backend/
├── main.py
│   └── + bootstrap_tracking_blueprint_registry()
├── models.py
│   └── + TrackingBlueprintDB, DiscoveredInteractionDB
│
├── routers/
│   ├── base_routes.py                    # audit run + discovery_mode
│   ├── audit_interaction_filter_routes.py
│   ├── heal_interaction_routes.py
│   ├── tracking_blueprint_routes.py      # NEW
│   ├── autotag_routes.py
│   └── diagnosis_routes.py
│
└── services/
    │
    ├── ORCHESTRATION
    │   ├── comprehensive_audit_service.py    # wires full improved pipeline
    │   └── analytics_presence_service.py
    │
    ├── DISCOVERY (NEW)
    │   └── interaction_discovery/
    │       ├── discovery_engine.py
    │       ├── classifier.py
    │       ├── models.py
    │       └── collectors/
    │           ├── link_collector.py
    │           ├── button_collector.py
    │           ├── form_collector.py
    │           ├── search_collector.py
    │           └── placement_detector.py
    │
    ├── PRESCRIPTION (NEW)
    │   ├── tracking_blueprint_registry.py
    │   ├── tracking_blueprint_defaults.py
    │   ├── tracking_blueprint_service.py
    │   ├── tracking_contract_generator.py
    │   └── tracking_contract_comparator.py
    │
    ├── REMEDIATION EXTENSION (NEW)
    │   └── goal_generator.py
    │
    ├── TAXONOMY (EXISTING)
    │   ├── audit_interaction_filter_service.py
    │   ├── audit_interaction_filter_mappings.py
    │   ├── audit_interaction_taxonomy.py
    │   └── audit_interaction_scope.py
    │
    ├── DIAGNOSIS ENGINES (EXISTING — EXTENDED)
    │   ├── url_crawler.py
    │   ├── advanced_analytics_audit_engine.py
    │   ├── aep_websdk_audit_engine.py
    │   ├── cta_tracking_engine.py
    │   ├── form_tracking_engine.py
    │   └── interaction_probes/
    │
    └── HEAL — launch_auto_heal/ (modular package)
        ├── core/
        │   ├── deploy_plan.py          # scoped goals + heal plan
        │   ├── scenario_registry.py    # scenario → coarse bucket
        │   ├── metrics_matcher.py      # row → metric spec
        │   ├── contract_bridge.py      # expected_contract → goals
        │   ├── gap_resolver.py         # gap_code → HealFixAction[]
        │   ├── runtime_proof.py        # post-deploy Playwright proof
        │   ├── proof_drivers/          # per-bucket interaction scripts
        │   ├── proof_evidence.py       # correlation eVar + beacon match
        │   ├── history.py              # heal manifest persistence
        │   ├── impact.py               # audit score impact
        │   └── validation_logging.py
        ├── orchestrator/
        │   └── interaction_heal_orchestrator.py
        ├── interactions/               # 7 coarse bucket profiles
        │   └── registry.py
        ├── deploy/                     # Reactor upsert + library publish
        │   ├── data_elements.py
        │   ├── rules.py
        │   ├── library_publish.py
        │   ├── rollback.py
        │   └── deploy_orchestrator.py
        ├── config/
        │   └── interaction_profiles.json
        └── heal_interaction_mappings.py  # DB-backed coarse mappings (legacy path)
```

---

## 3. Frontend directory (future)

```text
frontend/
├── app/
│   ├── audit/
│   └── xdr/goals/[id]/
│
├── components/
│   ├── audit-results-real.tsx              # + gap_code, contract display
│   └── discovered-interactions-panel.tsx   # NEW
│
└── lib/
    ├── tracking-contract.ts                # NEW
    ├── tracking-blueprint-api.ts           # NEW
    ├── discovered-interactions-api.ts      # NEW
    ├── audit-heal-goals-resolver.ts        # + goal generator
    ├── audit-interaction-utils.ts          # contract-driven snippets
    ├── audit-adobe-heal-validation.ts
    └── audit-auto-heal-service.ts
```

---

## 4. Module dependency graph

```mermaid
flowchart BT
    subgraph config [Configuration]
        TAX[audit_interaction_filter_*]
        HEAL_MAP[heal_interaction_mappings]
        BP[tracking_blueprint_registry]
    end

    subgraph discovery [Discovery]
        IDE[interaction_discovery]
    end

    subgraph prescription [Prescription]
        TCG[tracking_contract_generator]
    end

    subgraph diagnosis [Diagnosis]
        ENG[audit engines]
        CMP[tracking_contract_comparator]
    end

    subgraph remediation [Remediation]
        GG[goal_generator]
        LAH[launch_auto_heal]
        AT[autotag]
    end

    TAX --> IDE
    TAX --> BP
    IDE --> TCG
    BP --> TCG
    TCG --> ENG
    TCG --> CMP
    ENG --> CMP
    TCG --> GG
    HEAL_MAP --> GG
    GG --> LAH
    LAH --> AT
```

---

## 5. Runtime call chain (per URL)

```text
ComprehensiveAuditService._process_url_batch()
  │
  ├─ crawl_page()                          [existing]
  │
  ├─ discover_interactions(page)           [NEW]
  │
  ├─ for each discovered:
  │     generate_contract(discovered, platform)  [NEW]
  │
  ├─ InteractionScopeRunner.run engines    [existing]
  │     └─ probes receive expected_contract [extended]
  │
  ├─ compare(contract, observed)           [NEW]
  │
  ├─ apply_interaction_filter_keys()       [existing]
  │
  └─ persist scenarios + discoveries       [extended]
```

---

## 6. Files to extend (minimal touch)

| File | Change |
|------|--------|
| `comprehensive_audit_service.py` | Insert discovery + contract phases |
| `phone_whatsapp_probe.py` | Contract-aware comparator |
| `comprehensive_category_validator.py` | Persist `expected_contract` |
| `audit-heal-goals-resolver.ts` | Goal Generator tier |
| `audit-interaction-utils.ts` | Deprecate hardcoded fallbacks |
| `models.py` | New tables |

---

## 7. Files unchanged (initial phases)

| File | Reason |
|------|--------|
| `audit_interaction_taxonomy.py` | Post-emit resolver unchanged |
| `heal_interaction_defaults.py` | Coarse mappings remain |
| `cta_tracking_engine.py` | Phase 5 comparator wire |

**Migrated (2026-07):** `adobe_heal_*.py` shims removed — import `services.launch_auto_heal.*` directly.

---

## 8. Test layout (future)

```text
backend/tests/
    test_interaction_discovery.py
    test_tracking_blueprint_registry.py
    test_tracking_contract_generator.py
    test_tracking_contract_comparator.py
    test_goal_generator.py
    test_launch_auto_heal_interaction_profiles.py
    test_launch_auto_heal_proof_drivers.py
    test_launch_auto_heal_bucket_integration.py
    test_interaction_heal_orchestrator.py
    test_prescriptive_phone_probe_e2e.py
    fixtures/discovery/
        phone_link.html
        whatsapp_link.html
        generic_button.html
        hero_cta.html
```

---

## 9. Documentation layout

```text
docs/tracking-discovery/
    README.md
    01-Overview-and-Improved-Flow.md
    02-Interaction-Discovery-Engine.md
    03-Tracking-Blueprint-Registry.md
    04-Tracking-Contract-Generator.md
    05-Prescriptive-Audit-Comparator.md
    06-Goal-Generator.md
    07-Heal-Deploy-Integration.md
    08-Program-Structure-and-File-Map.md   ← this document
    09-API-Data-Model.md
    10-Implementation-Process.md
```

---

## 10. Related documents

- [API & Data Model](./09-API-Data-Model.md)
- [Implementation Process](./10-Implementation-Process.md)
