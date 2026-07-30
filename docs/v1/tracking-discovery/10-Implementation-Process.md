# Implementation Process

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Parent:** [README](./README.md)  
**Prev:** [API & Data Model](./09-API-Data-Model.md)

---

## 1. Process overview

This document is the **execution playbook** for building the improved Tracking Discovery & Blueprint flow.

```text
Phase 0  Design sign-off
Phase 1  Blueprint registry + contract generator (no audit wire)
Phase 2  Discovery inventory
Phase 3  Prescriptive audit (MVP subtypes)
Phase 4  Goal generator + heal integration
Phase 5  Full 15-key rollout
Phase 6  GTM + AEP platforms
```

Each phase delivers **testable value** without breaking the existing flow (`discovery_mode: off` = today).

---

## 2. Phase 0 — Design sign-off

**Duration:** 1–2 days  
**Owner:** Product + tech lead

### Checklist

- [ ] Approve blueprint seed catalog ([03-Tracking-Blueprint-Registry.md](./03-Tracking-Blueprint-Registry.md))
- [ ] Confirm `discovery_mode` API contract
- [ ] Confirm unclassified element UX (no silent `cta`)
- [ ] Confirm goal generation at **heal time** (not audit time)
- [ ] Approve MVP: `click_phone`, `click_whatsapp`, Adobe Launch only

### Exit criteria

- Documentation suite reviewed (this folder)
- No open blockers in [01-Overview §19](../Tracking-Discovery-Blueprint-Architecture.md#19-open-questions)

---

## 3. Phase 1 — Registry + generator

**Duration:** 1–2 weeks  
**Owner:** Backend  
**Status:** **Implemented (2026-06-25)** — audit wire deferred to Phase 2+

### Deliverables

| Item | Path | Status |
|------|------|--------|
| DB model | `models.TrackingBlueprintDB` | Done |
| Seed defaults | `tracking_blueprint_defaults.py` | Done (15 × `adobe_launch`) |
| Registry service | `tracking_blueprint_service.py` | Done |
| In-memory models | `tracking_blueprint_models.py` | Done |
| Repository | `repositories/tracking_blueprint_repository.py` | Done |
| Generator | `tracking_contract_generator.py` | Done |
| Router | `tracking_blueprint_routes.py` | Done |
| Bootstrap | `main.py` | Done |
| Tests | `test_tracking_blueprint_registry.py`, `test_tracking_contract_generator.py` | Done (10 tests) |

### Tasks

1. Create migration / bootstrap for `tracking_blueprint_registry`
2. Seed 15 rows × `adobe_launch` (MVP: 2 rows first)
3. Implement `GET` / `PUT /api/tracking/blueprints`
4. Implement `POST /api/tracking/contracts/preview`
5. Unit tests for binding resolution

### Exit criteria

- [x] Preview API returns correct `internalcampaignClick` for `click_phone`
- [x] No audit/heal code paths changed yet
- [x] `discovery_mode` still defaults to `off` (not wired)

### QA

- Postman/curl preview for tel + whatsapp elements
- Compare output to `buildDefaultTechnicalFixDataLayerObject` — must match or improve

---

## 4. Phase 2 — Discovery inventory

**Duration:** 1–2 weeks  
**Owner:** Backend  
**Status:** **Implemented (2026-06-25)** — prescriptive comparator deferred to Phase 3  
**Status:** **Implemented (2026-06-25)** — prescriptive comparator deferred to Phase 3

### Deliverables

| Item | Path | Status |
|------|------|--------|
| Discovery package | `services/interaction_discovery/` | Done |
| Collectors | `collectors/link`, `button`, `form`, `search` | Done |
| Classifier | `classifier.py` | Done |
| Engine hooks | `engine_hooks.py` | Done |
| Audit wire | `comprehensive_audit_service.py`, audit engines | Done |
| API | `GET /api/audit/{session}/discovered-interactions` | Done |
| `discovery_mode` on audit run | `schemas.py`, `base_routes.py` | Done |
| Tests | `test_interaction_discovery.py` | Done |
| HTML fixture | `tests/fixtures/discovery/phone_link.html` | Done |

### Tasks

1. Implement collectors (link, button, placement)
2. Implement classifier (reuse mapping priority)
3. `discover_interactions(page)` orchestrator
4. Persist to `technical_details` or `discovered_interactions` table
5. Add `discovery_mode: inventory_only` to audit run
6. Unit tests per fixture HTML

### Exit criteria

- [x] Audit with `inventory_only` populates discovered list (in `technical_details`)
- [x] `tel:` → `click_phone`, generic button → `null` (unit tests)
- [x] Legacy PASS/FAIL unchanged when `discovery_mode: off` (default)

### QA

- Run audit on test page with phone link
- Verify discovered count in API response

---

## 5. Phase 3 — Prescriptive audit (MVP)

**Duration:** 2 weeks  
**Owner:** Backend + frontend  
**Status:** **Backend implemented (2026-06-25)** — phone/WhatsApp probes + comparator; UI gap badges deferred to Phase 5

### MVP vertical slice

**Scope:** `click_phone`, `click_whatsapp`, `audit_type: launch`, `discovery_mode: prescriptive`

### Deliverables

| Item | Path | Status |
|------|------|--------|
| Comparator | `tracking_contract_comparator.py` | Done |
| Probe extension | `phone_whatsapp_probe.py` | Done |
| Beacon + DL capture | `beacon_capture.capture_tracking_during()` | Done |
| Scenario fields | `expected_contract`, `gap_code`, `observed_contract` | Done |
| Engine wire | `discovery_mode: prescriptive` → probes | Done |
| Tests | `test_tracking_contract_comparator.py` | Done |
| UI | gap_code badge, contract JSON in row detail | Phase 5 |

### Tasks

1. Implement `compare(expected, observed)`
2. Wire contracts into phone/WhatsApp probes
3. Persist comparator results on scenarios
4. Frontend: display `gap_code` + expected JSON
5. Integration test: fixture page → FAIL `missing_tracking`

### Exit criteria

- [x] FAIL rows include `expected_contract` and `gap_code: missing_tracking` (phone/WhatsApp probes)
- [x] False PASS eliminated for wrong beacon type on MVP probes
- [x] `discovery_mode: prescriptive` documented in capabilities API
- [x] Frontend gap_code display (audit results table)

### QA test cases

| # | Setup | Expected |
|---|-------|----------|
| 1 | Page with tel link, no tracking | FAIL, `missing_tracking` |
| 2 | Page with tel link, correct DL + link beacon | PASS |
| 3 | Page with tel link, page beacon only | FAIL, `wrong_beacon_type` |
| 4 | Page with tel link, wrong event name | FAIL, `wrong_event` |

---

## 6. Phase 4 — Goal generator + heal

**Duration:** 2 weeks  
**Owner:** Full stack  
**Status:** **Implemented (2026-06-25)** — backend generator + API + heal resolver tier 3; E2E deploy test deferred

### Deliverables

| Item | Path | Status |
|------|------|--------|
| Generator | `goal_generator.py` | Done |
| API | `POST /api/tracking/goals/generate` | Done |
| Resolver | `audit-heal-goals-resolver.ts` | Done |
| Technical fix | `tracking-contract.ts` + `audit-interaction-utils.ts` | Done |
| Validation | Existing `validateAdobeHealPrerequisites` (via `goalsAutoSelectable`) | Done |
| E2E test | greenfield heal deploy | **Offline** (`test_prescriptive_phone_probe_e2e.py`); live Launch deploy deferred |

### Tasks

1. `generate_metrics_from_contracts()`
2. Extend heal resolver with third tier
3. Replace technical fix fallback with contract snippet
4. E2E: audit → heal → deploy (no pre-existing goals)
5. Validation logging for `blueprint_generated` source

### Exit criteria

- [x] Greenfield tel link: Auto Heal can bootstrap goals from `expected_contract` (no industry KPI)
- [x] Generated goals pass `validate_heal_deploy_project_data`
- [x] Technical fix uses exact `expected_datalayer_push` JSON when present
- [x] Saved goals still take priority (tier 1 unchanged)
- [ ] Launch rule deploy E2E on live property

### QA

- Project with no Define Goals, industry without phone metric
- Full heal → verify implementation_id returned

---

## 7. Phase 5 — Full 15-key rollout

**Duration:** 3–4 weeks  
**Owner:** Backend + interaction team  
**Status:** **Backend implemented (2026-06-25)** — all scoped probes + CTA prescriptive comparator on Adobe Launch

### Tasks

1. Seed all blueprint rows — **done** (`tracking_blueprint_defaults.py`, 15 keys)
2. Extend comparator to CTA engine, form, scroll, search — **done** (all scoped probes + form/scroll prescriptive on Launch/GTM/AEP)
3. Deprecate `buildDefaultTechnicalFixDataLayerObject` hardcoded paths — **partial** (delegates to `buildFallbackDataLayerFromFilterKey`; prescriptive rows use `expected_contract` first)
4. Admin UI for blueprint edit (optional) — deferred
5. Capabilities matrix update — **done** (`discovery_modes` in capabilities API)

### Exit criteria

- [x] All 15 `interaction_filter_key` values have `adobe_launch` blueprints
- [x] Prescriptive mode covers all scoped probe types (phone, WhatsApp, dropdown, location, click-to-top, hover, search, CTA)
- [x] Documentation updated with implementation status

---

## 8. Phase 6 — GTM + AEP

**Duration:** 2–3 weeks  
**Owner:** Platform teams  
**Status:** **Backend MVP (2026-06-25)** — GTM + AEP blueprint seeds, platform comparator, prescriptive probes enabled

### Tasks

1. GTM blueprint rows + comparator rules — **done** (15 `gtm` rows, GA4 collect + dataLayer compare)
2. AEP XDM contract mapping — **done** (15 `aep_websdk` rows, `/interact|/ee` XDM compare)
3. GTM goal generator shape — **done** (`push_target: dataLayer` in generated metric metadata)
4. AEP prescriptive audit (heal out of scope per existing gaps) — **audit only**; heal remains Launch/GTM paths
5. GTM + AEP CTA prescriptive enrichment — **done** (`enrich_gtm_cta_scenario_prescriptive`, `enrich_aep_cta_scenario_prescriptive`)
6. Form + scroll prescriptive enrichment — **done** (`enrich_form_scenario_prescriptive`, `enrich_scroll_scenario_prescriptive`)

### Exit criteria

- [x] GTM and AEP blueprint rows seeded (15 keys each)
- [x] `compare()` dispatches by `platform` (Adobe Launch / GTM / AEP)
- [x] Prescriptive mode enabled for GTM and AEP scoped probes
- [x] Unit tests for GTM/AEP comparator paths
- [x] Form and scroll scenarios include `expected_contract` in prescriptive mode

---

## 9. Rollout strategy

| Environment | `discovery_mode` default | Notes |
|-------------|--------------------------|-------|
| Dev | `prescriptive` | Full testing |
| Staging | `inventory_only` | Inventory QA |
| Production | `off` → `inventory_only` → `prescriptive` | Gradual |

### Feature flags

```text
TRACKING_DISCOVERY_ENABLED=true
TRACKING_PRESCRIPTIVE_AUDIT=false  # flip per phase
TRACKING_GOAL_GENERATOR=false
```

---

## 10. Team RACI

| Phase | Product | Backend | Frontend | QA |
|-------|---------|---------|----------|-----|
| 0 Sign-off | A | C | C | I |
| 1 Registry | C | R | I | C |
| 2 Discovery | I | R | C | R |
| 3 Comparator | I | R | R | R |
| 4 Heal | C | R | R | R |
| 5 Rollout | A | R | C | R |
| 6 GTM/AEP | C | R | C | R |

R = Responsible, A = Accountable, C = Consulted, I = Informed

---

## 11. Risk register

| Risk | Mitigation |
|------|------------|
| Breaking existing audits | `discovery_mode: off` default |
| Wrong prescription on unclassified elements | Never default to `cta`; explicit null |
| Goal pollution | Generate at heal time only |
| autotag rejects generated goals | Validate against `extract_rules` in unit tests |
| Performance (extra DOM scan) | Light collectors; run parallel with page load wait |

---

## 12. Definition of done (initiative)

- [ ] Greenfield site can audit → heal → deploy for MVP subtypes without manual Define Goals
- [ ] Every prescriptive FAIL includes `expected_contract` + `gap_code`
- [ ] Blueprint registry is single source for event/DL/beacon decisions
- [ ] Legacy flow unchanged with `discovery_mode: off`
- [ ] Documentation suite complete and linked from parent docs
- [x] E2E tests pass in CI (prescriptive phone → goals → heal validation offline)

---

## 13. Sprint-sized backlog (example)

### Sprint 1
- Phase 1 registry + preview API

### Sprint 2
- Phase 2 discovery + inventory API

### Sprint 3
- Phase 3 comparator + phone probe + UI gap codes

### Sprint 4
- Phase 4 goal generator + E2E heal

### Sprint 5+
- Phase 5–6 rollout

---

## 14. Related documents

- [Overview & Improved Flow](./01-Overview-and-Improved-Flow.md)
- [Tracking-Discovery-Blueprint-Architecture.md](../Tracking-Discovery-Blueprint-Architecture.md)
