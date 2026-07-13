# AEP Heal Preview — "Preview first" (Implementation Plan Phase 4, WBS 10.1/10.2)

> Living doc. Built 2026-07-13. Status: **code + tests done; awaiting Roger's UI hand-test before Job 2 (the 13 missing recipes) starts.**

## What it does

Before Auto Heal touches Adobe, the admin sees exactly what it will do — every rule, data
element and extension it would create or reuse, per selected row, in plain language — with
**Confirm & Apply / Cancel**. Cancel writes nothing. Confirm runs **provably the same plan**
that was shown.

## How the guarantees are enforced

| Guarantee | Mechanism |
|---|---|
| Preview writes nothing to Adobe | `ReadOnlyTagsClient` (core/heal/aep/preview.py) delegates only `find_*` lookups and **raises** on any create/build/delete/correct/disable/restore call — structural, not just tested. The endpoint stamps no config status. |
| Plan shown == plan applied | `plan_fingerprint()` = sha256 of the plan's deploy-relevant content. The preview returns it; the trigger **recomputes the plan from the same request body through the same shared `_build_aep_heal_context` helper**, rejects with **409** on mismatch (before any consume/stamp), and threads the verified plan object into the deploy — `execute_implementation` applies that object verbatim (`heal_context["preview_plan"]`), persisted into `completion_details.heal_plan` with the fingerprint for audit. |
| Same body both times (frontend) | Preview + trigger bodies come from ONE builder (`buildAepHealRequestBody` in audit-auto-heal-service.ts); the trigger adds only `deploy_request_id` + `preview_fingerprint`. Locked by a jest parity test. |
| D4 credentials gate | The preview endpoint calls `resolve_deploy_credentials` — per-login session store only, 428 when absent; the UI routes it into the existing session-credentials dialog and re-runs the preview after save. Admin-only (403 for editor/viewer). |
| No blind zero-fix deploys via this path | `nothing_to_do` (no creates, no corrections) disables Confirm with a plain explanation. |

## Pieces

**Backend**
- `core/heal/aep/preview.py` (NEW) — `plan_fingerprint`, `ReadOnlyTagsClient`, `build_aep_heal_preview` (per-fix create / reuse_existing / skip_already_healed via the stored manifest + read-only Reactor lookups; extension / datastream / library lines; plain-language summaries rendered verbatim by the dialog).
- `controllers/autotag_controller.py` — `POST /api/autotag/aep/heal-preview`; shared `_build_aep_heal_context` used by preview AND trigger; trigger gains `preview_fingerprint` (409 on drift, threads the verified plan).
- `models/autotag_api_schemas.py` — `AepHealPreviewRequest`; `preview_fingerprint` on the trigger request.
- `core/deploy/orchestrator.py` — the AEP heal branch consumes `heal_context["preview_plan"]` verbatim when present (legacy path unchanged when absent — approvals replay unaffected).

**Frontend**
- `lib/audit-auto-heal-service.ts` — `previewAepAutoHeal()`, `AepHealPreview` types, shared body builder, `previewFingerprint` option.
- `components/audit-results-real.tsx` — the AEP admin heal-confirm dialog now fetches the preview on open (428 → credentials dialog → auto-retry), renders the plan (NEW / KEPT / ADJUST / REUSE badges + backend-written plain sentences), gates the button (now **"Confirm & Apply"**) until a preview succeeded and there is something to do, passes the fingerprint, and on a 409 refetches a fresh preview to review. Cancel resets everything; nothing is sent. Editor request path and other platforms unchanged.

## Test evidence (2026-07-13)

- `backend/tests/test_aep_heal_preview.py` — **14/14 green**: fingerprint stability; ReadOnlyTagsClient blocks all 10 mutating methods; create/reuse/skip classification; nothing_to_do (empty + all-already-healed); dataset-missing warning; endpoint 200/428/403/400 + config row byte-identical after preview (Cancel provably changes nothing); trigger 409 on stale fingerprint with nothing stamped/dispatched; trigger threads the verified plan (fingerprint + fixes equal); legacy no-fingerprint path unchanged; **execute_implementation applies the previewed plan verbatim** (persisted heal_plan fingerprint-identical, manifest rule names == previewed rule names, threading key never persisted).
- `frontend/tests/lib/aep-heal-preview.test.ts` — **5/5 green**: preview call shape (no approval/fingerprint fields); 428 as ApiError; **preview→trigger body parity**; 409 surfaced; fingerprint omitted on the legacy path.
- Full-suite gates: backend **14 failed / 2749 passed / 9 skipped** (test_database.py excluded, environmental) — all 14 failures re-run on the CLEAN committed tree (a67fb10e, changes stashed) and fail identically there: pre-existing comparator/discovery/prescriptive failures (Launch/GTM DB-drift + colleague-side set), **zero new**. Jest 9 failing suites / 24 tests = byte-identical to the pre-existing baseline (docs/aep/Rebuild-Test-Baselines-2026-07-11.md), zero new. `tsc -b` + `vite build` green.

## Live preflight (2026-07-13, read-only — flagged)

Backend restarted (venv pair killed + detached start, `/docs` 200; `/api/autotag/aep/heal-preview` present in openapi). D4 session seeded for the API call, then **cleared afterwards** so the UI hand-test starts at the 428 → credentials-dialog flow. Preview of `aep_dropdown_tracking` on config 61 / project 396:
- 200; fingerprint `9260553bd6018aae…`; property `PRe53bf76dbc984ecdb39bfabe06be58fb`.
- Headline: "This heal will add: 1 new tracking rule, 2 new data elements. Nothing changes until you confirm."
- Rule create + 2 DE creates (payload DE + Click Name helper), extension `reuse_existing` (EXb7990c0f…), datastream `will_bind=True`, publish line present.
- Property untouched: CDN development library still `rules:[]`, **0 RL ids** in the served bundle.
- Evidence: `logs/aep-interaction-tests/2026-07-13/heal-preview/preflight-preview-dropdown.json` + `preflight-cdn-check.json`.

`scripts/close_recipe_group.py` now previews before every deploy, passes the fingerprint, and asserts previewed == applied (fingerprint + manifest rule names) — each Job 2 closure cycle is a live no-drift proof (`preview.json` + `preview-applied-proof.json` per cycle).

## Out of scope (explicit)

- Preview wiring into the /approvals **Approve & Run** replay (admin already reviews the request payload there; that path stays fingerprint-less and behaves exactly as before). Natural follow-up.

## Live verification plan

1. Backend restart (between cycles only), `/docs` 200.
2. Read-only preflight of `/aep/heal-preview` on config 61 (session creds via the D4 endpoint) — property must stay at 0 enabled rules, CDN `rules:[]`.
3. Roger hand-tests the dialog in the UI (checkpoint).
4. First Job 2 closure cycle runs preview → fingerprint → deploy → previewed==deployed assertion via `scripts/close_recipe_group.py`, making every subsequent cycle a live no-drift proof.
