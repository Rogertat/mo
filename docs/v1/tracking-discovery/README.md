# Tracking Discovery & Blueprint — Documentation Index

**Version:** 1.0.0  
**Date:** 2026-06-25  
**Status:** Design & implementation specification (not yet built in code)  
**Audience:** Product, backend, frontend, and QA engineers

---

## What this initiative delivers

A **prescriptive analytics pipeline** that closes the greenfield gap:

> The website only gives you a button. The system decides what tracking **should** exist, audits against that contract, generates goals when missing, and deploys heal rules.

This is an **improved evolution** of the existing Diagnose → Audit → Heal flow — not a replacement. All current engines, taxonomy, and autotag deploy remain; two new layers are inserted **between crawl and diagnosis**.

---

## Document map

Read in this order for onboarding:

| # | Document | Purpose |
|---|----------|---------|
| 1 | [Overview & Improved Flow](./01-Overview-and-Improved-Flow.md) | **Start here** — current vs future flow, improvements, user journeys |
| 2 | [Interaction Discovery Engine](./02-Interaction-Discovery-Engine.md) | DOM inventory, classification, collectors |
| 3 | [Tracking Blueprint Registry](./03-Tracking-Blueprint-Registry.md) | Central prescription registry (event, DL, beacon, dimensions) |
| 4 | [Tracking Contract Generator](./04-Tracking-Contract-Generator.md) | Discovery + blueprint → filled contract per element |
| 5 | [Prescriptive Audit Comparator](./05-Prescriptive-Audit-Comparator.md) | Expected vs observed, gap codes, scenario extensions |
| 6 | [Goal Generator](./06-Goal-Generator.md) | Auto-create Define Goals when industry/saved goals fail |
| 7 | [Heal & Deploy Integration](./07-Heal-Deploy-Integration.md) | How contracts feed existing autotag + validation |
| 8 | [Program Structure & File Map](./08-Program-Structure-and-File-Map.md) | Future repo layout, module dependencies |
| 9 | [API & Data Model](./09-API-Data-Model.md) | Tables, endpoints, JSON contracts |
| 10 | [Implementation Process](./10-Implementation-Process.md) | Phases, MVP, checklists, QA, rollout |

---

## Related existing documentation

| Document | Relationship |
|----------|--------------|
| [Tracking-Discovery-Blueprint-Architecture.md](../Tracking-Discovery-Blueprint-Architecture.md) | Single-file technical drill-down (companion to this suite) |
| [Interaction-Engine-Architecture.md](../Interaction-Engine-Architecture.md) | Existing taxonomy, probes, scope gating — **extended**, not replaced |
| [crawl-flow.md](../crawl-flow.md) | URL crawl + per-interaction diagnosis flow diagrams |
| [Interaction-Categories-Technical-Guide.md](../Interaction-Categories-Technical-Guide.md) | Categories 1–4 (Page Lifecycle, Click, Hover, Scroll) — how discovery and audit work |
| [Interaction-Categories-Backend-Logic.md](../Interaction-Categories-Backend-Logic.md) | Backend Python modules and runtime logic per interaction subtype |
| [Interaction-Engine-Performance-Improvements.md](../Interaction-Engine-Performance-Improvements.md) | Performance roadmap — browser reuse, shared inventory, parallel pipeline, metrics |
| [diagnose-modular-architecture.md](../diagnose-modular-architecture.md) | Parent Diagnose workflow |
| [Adobe-Heal-Industry-KPI-Matching-Guide.md](../Adobe-Heal-Industry-KPI-Matching-Guide.md) | Heal matching — gains a third tier (blueprint-generated goals) |
| [Adobe-Launch-Send-Beacon-Auto-Heal.md](../Adobe-Launch-Send-Beacon-Auto-Heal.md) | Deploy unchanged; consumes generated contracts |
| [research1.md](../research1.md) | Original gap analysis |
| [Audit-Beacon-Parsing-Heal-Architecture-Gap-Analysis.md](../Audit-Beacon-Parsing-Heal-Architecture-Gap-Analysis.md) | **Incident + gap analysis** — Xerabank log (2026-07-06), 7-phase target vs current code, P0–P2 roadmap |

---

## Five-plane architecture (summary)

```text
PLANE 1  Configuration     Taxonomy · Blueprints · Heal mappings · Industry KPIs
PLANE 2  Discovery           URL crawl · DOM scan · classify interactions
PLANE 3  Prescription        Blueprint registry · contract generator
PLANE 4  Diagnosis            Probes · beacons · comparator · gap codes
PLANE 5  Remediation           Goal generator · autotag · site snippets
```

---

## Improved flow (one line)

```text
BEFORE:  Crawl → Audit (any beacon?) → Heal (needs goals) → Deploy
AFTER:   Crawl → Discover → Prescribe → Audit (contract match?) → Heal (goals optional) → Deploy
```

---

## MVP scope

First vertical slice: **`click_phone`** and **`click_whatsapp`** on **Adobe Launch** — see [Implementation Process § MVP](./10-Implementation-Process.md#mvp-vertical-slice).

---

## Design constraints (all documents)

- Instance-agnostic — DB/API configuration, no per-customer URL regex
- Structured `element_metadata` only — no regex on evidence text for classification
- Fail closed — unclassified elements stay `null`, no silent `cta` default
- Contract-driven heal — same fields autotag already requires (`datalayer_event_name`, `event_trigger_type`, paths)
