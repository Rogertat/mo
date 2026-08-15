# Appendix — Open Gaps Outside the Seven-Phase Core

**Version:** 1.0.0  
**Date:** 2026-07-19  
**Status:** Deferred backlog  
**Parent:** [README.md](./README.md)

These items are real product risks, but they are not required for the Phase 1–7 exit gate. Track them as follow-on work after the core robustness package lands.

## Deferred gaps

| ID | Gap | Why deferred | Suggested owner phase later |
|---|---|---|---|
| OG-01 | Global page Send Beacon can collide with interaction rules (`resolve_global_page_beacon_exists`, `rule_requires_send_beacon`) | Interaction listen/inject safety is the higher-frequency failure mode | Extend Phase 2/5 with page-vs-link collision matrix |
| OG-02 | Proof correlation eVar / control field is not a first-class deploy gate | Phase 7 requires correlation; product may still decide whether Analytics receives a control eVar | Phase 7 policy + Define Goals mapping |
| OG-03 | Integrity Modules still Gap/Partial: RSID, host, env consistency, `%DE%` preflight | Covered conceptually by Phase 5/6 gates; existing Integrity Modules doc remains source of truth | Align Phase 5/6 exit with Integrity Modules 2/6/8/10/11 |
| OG-04 | Negative-control proof exists but auto-rollback on sibling/regression is incomplete | Phase 7 defines rollback policy; product note must remain authoritative | Phase 7 + [Rollback-ProductNote.md](../rollback/Rollback-ProductNote.md) |
| OG-05 | Older docs still cite `services/adobe_heal_*` and other stale paths | Documentation hygiene, not runtime risk | Doc cleanup pass after Phase 6 |
| OG-06 | Coarse heal buckets collapse many filter keys; subtype root/event drift after heal | Requires interaction-profile work beyond click-first robustness | Interaction profiles + Phase 3 discriminators |
| OG-07 | Multi-form index / phase identity collisions (`form_tracking_{n}_{phase}`) | Form family, not click reference path | Form-specific addendum |
| OG-08 | GTM noise / GA4-only false negatives need the same contract on backend and frontend | Cross-platform comparator work | Provenance + validation shared policy |
| OG-09 | Roles/approval gate intersects deploy but not gap-resolution docs | Org/process dependency | Product + roles plan |
| OG-10 | Library baseline / extension dirty republish of unrelated churn | Partially constrained by Phase 6 library isolation | Phase 6 hardening + Integrity Module 3/12 |

## Recommended follow-on artifacts

When these are scheduled, prefer additive specs under `docs/spec/launch_auto_heal/`:

- `inject_listen_policy.json` — decision table for trigger mode
- `metric_precedence.json` — field-level source priority
- `gaps_contract.json` — `gap_code` → allowed actions

Do not invent parallel root Markdown one-offs; extend this package or the Integrity Modules guide.
