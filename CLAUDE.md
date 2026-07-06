# CLAUDE.md

Project context for Claude Code. Auto-loaded each session.

---

## ▶ CURRENT TASK (set 2026-06-29) — Build AEP Web SDK Auto-Heal

**Goal:** make **AEP (Adobe Experience Platform Web SDK) auto-heal** work the same way the mature **Adobe Analytics / Launch auto-heal** already works — detect an AEP issue on a site, then **deploy the fix into Adobe (Launch `sendEvent` rules / XDM data elements / the alloy extension) and publish it**; a few fixes also touch the AEP Platform side (datastream / schema).

**START HERE → read [`docs/AEP-WebSDK-AutoHeal-Plan.md`](docs/AEP-WebSDK-AutoHeal-Plan.md)** (the authoritative build plan, set 2026-06-30; supersedes `AEP-AutoHeal-Gap.md` + `AEP-AutoHeal-Implementation-Plan.md`) and its companion [`docs/AEP-WebSDK-AutoHeal-Progress.md`](docs/AEP-WebSDK-AutoHeal-Progress.md). Then explore the code (symbols in the AEP section below) and build **behind mocks first**.

**Where it stands (re-mapped 2026-06-30 — much further along than the 2026-06-29 notes implied):**
- **Detection of AEP issues = DONE.** The audit scores ~25 `aep_*` signals (`backend/services/aep_websdk_audit_engine.py`).
- **Deploy of fixes = SUBSTANTIALLY DONE behind mocks.** There are **11 data-driven heal recipes** (`backend/services/aep_heal_plan.py`, NOT just `aep_button_click_tracking`) + a recipe-agnostic apply/publish/rollback pipeline (`aep_heal_setup.py`) + Reactor `TagsClient` + Platform `AEPClient`. Live writes are coded but **never run live** (Platform 403; no throwaway test property).
- **Closed loop = being built (mock-first, behind flags).**
  - **Phase 1 DONE 2026-06-30:** runtime-proof engine `backend/services/aep_heal_runtime_proof.py` (+16 tests) — the verification AEP lacked, mirroring `runtime_proof_runner` with an AEP **tenant XDM correlation field**.
  - **Phase 2 DONE 2026-06-30:** AEP now routes through the colleague's generic resolver behind **`AEP_HEAL_ENABLED`** (env flag, **default OFF** — `env_defaults.env_aep_heal_enabled`). Bridge `aep_heal_plan.aep_fix_action_payload` (filter_key/gap → recipe) + two surgical edits to `heal_gap_resolver.py` (flag-gated `_raise_if_blocked`; real `_action_aep_rule`). +14 tests. Flag-off preserves all existing AEP tests.
  - **Phase 3 DONE 2026-06-30:** closed-loop coordinator `backend/services/aep_heal_orchestrator.py` (`AepHealOrchestrator`) — deploy→prove→score→rollback→log, reusing `run_aep_heal_fix`/`AepHealRuntimeProof`/`compute_score_delta`/`run_aep_heal_rollback`. Dedicated (not the generic orchestrator, whose proof rows are Launch-shaped). +10 tests, all behind mocks. Rollback handled directly by the coordinator (resolver's sync registry intentionally unused for AEP).
  - **Phase 4 DONE 2026-06-30:** (a) heal correlation id stamped into the deployed XDM as `xdm._{tenant}.healCorrelationId` — threaded `build_xdm_data_element_payload` → `create_xdm_data_element` (incl. `AutotagService`) → `run_aep_heal_fix` → `AepHealOrchestrator.execute`, all backward-compatible (optional, `""`-default); (b) real Playwright driver `backend/services/aep_heal_proof_driver.py` (`build_aep_proof_driver` + `verify_aep_heal`), unit-tested with a fake page (no browser). +14 tests.
  - **Phase 5 DONE 2026-06-30:** read-only **`POST /aep/heal-runtime-proof`** endpoint + scheduled-recheck wiring. Shared `backend/services/aep_heal_proof_service.py` (`run_aep_heal_proof_for_config`, read-only, no Reactor writes); `deploy_scheduler` gains a dark `AEP_HEAL_RECHECK_ENABLED` branch (separate from the master recheck flag); the deploy now mints + persists `correlation_id` + `heal_url` in `completion_details`. +8 tests, all mock-only.
  - **🏆 Phase 6 DONE 2026-07-04 (night): FIRST LIVE deploy→prove→rollback = HEALED, one clean pass** (demo org, sandboxprovision `PRfad2231…`, dev env `EN5dfa6009…`, xerabank served locally; `backend/live-heal-test-2026-07-04-FINAL.txt`). Working credential = Suhail's kit (`b514d987…`, Reactor+Platform; checklist doc); tenant `_aeppsemea` (now `env_aep_tenant()` default); schema binding threaded (Reactor REQUIRES schema{id,version} on xdm-object DEs). **5 live-found Reactor behaviors fixed** incl. per-type library relationships endpoints + rollback strip-by-revision-rows — see progress doc 2026-07-04 entries. Follow-ups: partial-deploy rollback on deploy failure; Edge receipts not captured (edge_validation was OFF); full audit-driven heal (this run used the reference recipe directly).
- **Test baseline now 68 failed / 1844 passed / 9 skipped** (hold ≤ 68; same 68 pre-existing failures, verified test-by-test — `backend/pytest-postmerge-develop-2026-07-04.txt`). Set after the 2026-07-04 develop merge. Local `develop` branch tracks origin (fast-forwarded 2026-07-04). NOT pushed yet. All previously un-run migrations are now confirmed applied on the shared team DB (10.100.21.222/acc_xdr) — `add_audit_group_id_column.py`, `sync_subtype_gap_fix_seed.py`, `sync_batch2_interaction_probes_registry.py` all ran idempotently with 0 new rows.
- **The template to copy** is the colleague's **generic Dynamic-Fix heal framework** (`heal_gap_resolver`, `interaction_heal_orchestrator`, `runtime_proof_runner`) — integrate into it, don't fork (plan §1.1).
- **2026-07-02 interaction-detection fix campaign (hands-free) — DONE.** User-reported "detection didn't work properly" root-caused and fixed on the AEP side: (1) per-subtype CTA attribution (`_aep_cta_subtype_key` — rows no longer hardcoded `cta`; live-verified `button_click`/`hero_banner` keys on ibm.com); (2) scoped CTA keys passed through (parity with Launch); (3) scoped audits emit INFO rows instead of coming back empty; (4) **`AEP_UNIFIED_PRESENCE` + `AEP_HEAL_EDGE_VALIDATION` now DEFAULT ON** (env kill switches kept); (5) AEP search probe read the Edge RESPONSE envelope instead of the request XDM (could never PASS live) — fixed; (6) scroll analyzer now recognises first-party CNAME edges; (7) `aep_interact_ee`/`aep_page_view` rows derive from live request lists (late-Edge-call staleness). Tests: `backend/tests/test_aep_interaction_detection_fixes.py` (31). Full write-ups: `docs/AEP-WebSDK-AutoHeal-Progress.md` (2026-07-02 entry) + **`docs/AEP-AutoHeal-How-It-Works.md`** (the plain-language Auto-Heal explainer the user asked for — credentials, flow, gaps).

**Recent repo state (don't re-discover):**
- **Merged `origin/develop` again on 2026-07-04** (15 commits, jotheeswaran.m: `audit_group_id` multi-platform audits + migrations, heal-possibility feature in audit results, audit-table data-correctness fixes incl. structured `gap_details`). Two conflicts, both resolved keeping his side as base: (1) `prescriptive_probe.py` — his new `_attach_element_metadata` wrapper kept everywhere, our AEP no-blueprint legacy fallback re-applied on top and its return now also wrapped with his helper; (2) `audit-wizard-tool-picker.tsx` — took his `CATALOG.filter(tool.auditType)` default verbatim (equivalent to ours: `aep_websdk` has an auditType, so the AEP card still shows). Backup branch: `backup-before-develop-merge-2026-07-04`. Verified post-merge: backend app imports, frontend `npm run build` clean, baseline identical. KNOWN ISSUE (his side, do not fix): `frontend/tests/lib/audit-heal-possibility.test.ts` imports from `vitest` but the repo's runner is Jest — that suite cannot run (flagged to him by email). Our 2026-07-03 work (blocked-page detection + nudge guards + CTA block suspicion) is committed as `7d1550a7`.
- **Merged `origin/develop` into `feature/r_ui` on 2026-06-29** — branch now contains ALL of the colleague's work. Backup branch: `backup-before-develop-merge` (use `git reset --hard` to it only as a last resort).
- **Merged `origin/develop` again on 2026-07-02** (11 commits, jotheeswaran.m: interaction probes batch 2, audit dialogs, GTM/GA4 normalization, project rollback). One conflict (`audit_logger.py` — both sides fixed the same Windows Unicode bug; kept develop's `SafeUnicodeStreamHandler`). Develop's new filter-cache tests leaked a cta-only cache into the suite — fixed with cache-invalidate fixtures in the 3 test files (`test_audit_interaction_filter_service_cache.py`, `test_audit_interaction_scope_emit.py`, `test_audit_interaction_taxonomy.py`). NOT pushed yet. Note: develop added `backend/migrations/sync_batch2_interaction_probes_registry.py` + `backend/scripts/seed_banking_auto_heal_prerequisites.py` — not run locally.
- **Deploy/Configure UI entry points were intentionally removed** (the per-row "rocket" button + the "Deploy Requests" page/sidebar item). The deploy/configure **screen + route still exist**, and the **backend deploy-request routes are kept**. AEP/heal is reached via **Audit → results → "Connect with AEP Web SDK" → "Auto Heal Now"** (`audit-results-real.tsx`, `lib/audit-deploy-connection.ts`).

---

## Project basics
- **Backend:** FastAPI (`backend/`). Run: `python main.py` (or `python start_backend.py`). **No auto-reload — restart after backend changes.**
- **Frontend:** Vite + React 18 + React Router (`frontend/`); tests via Jest + ts-jest in `frontend/tests/`. (Earlier docs said "Next.js 16" — stale; the `app/` dir is not Next routing.)
- **DB:** MySQL via PyMySQL; config in `backend/.env` (no Adobe creds there).
- **Adobe integration:** mostly in `backend/autotag_main.py` (raw httpx to Adobe IMS / Reactor / Platform).

---

## Running the test suite (LEARNED THE HARD WAY — do not deviate)
- **ALWAYS foreground.** NEVER background a pytest run — auto-backgrounding caused multi-hour false "hangs" this project.
- **ALWAYS pass `--timeout=30 --timeout-method=thread`.** On Windows the `thread` method is REQUIRED: the default signal method can't fire (no SIGALRM), so without it the timeout silently never triggers and the run is unbounded.
- **Stream + capture with `Tee-Object`.** NEVER pipe through `Select-Object -Last N` (buffers all stdout; blinds you until exit).
- **Root cause of the "hangs":** the suite finishes but leaked non-daemon threads (quick-scan/audit) keep the python process alive — it lingers, holds the output-file lock, and the next run collides. Fix in use: an `os._exit`-after-`pytest.main` wrapper so runs exit cleanly. Keep using it.
- Run from `backend/` with the explicit venv path (cwd resets to repo root after shell kills): `Set-Location <repo>\backend` then `& ".\venv\Scripts\python.exe" -u -m pytest ...`.
- **Canonical (no-hang) command:**
  ```powershell
  & ".\venv\Scripts\python.exe" -u -c "import os,sys,pytest; code=pytest.main(['tests/','--no-cov','-p','no:cacheprovider','--timeout=30','--timeout-method=thread','-ra','-q']); sys.stdout.flush(); sys.stderr.flush(); os._exit(int(code))" 2>&1 | Tee-Object pytest-run.txt
  ```

## Regression baseline (the gate)
- ✅ **GREEN BASELINE (2026-07-06): `0 failed / 2039 passed / 10 skipped`** (`backend/pytest-overnight-final.txt`). Grew from the overnight AEP interaction run (items 4-14: form field-error/view/abandon + page-view/scroll/dropdown/location live-proven; new custom-code condition "doorman" + custom-code event + page-view library-loaded fix). **Hold 0 — any failure is now a real regression, investigate before proceeding.**
- Prior green: `0 / 1942 / 10` (2026-07-05, `pytest-after-register-fix.txt`). The 68 long-standing failures were REPAIRED 2026-07-05 (test-only fixes: `app.dependency_overrides` for the now-required `get_current_user`/`get_db`; salted-bcrypt hash asserts → `verify_password`; re-pointed stale mock targets; faked new Reactor/network calls; re-pinned thresholds).
- Prior baselines (all superseded by the green one): `68 / 1844 / 9` (2026-07-04, `pytest-postmerge-develop-2026-07-04.txt`); `68 / 1797 / 9` (2026-07-03); `68 / 1543 / 9` (2026-06-30); `68 / 1275 / 9` (2026-06-29); pre-merge `67 / 995`.
- **REAL BUG found + FIXED 2026-07-05:** `POST /api/register` used to 500 on an empty-string password (unhandled `ValueError` from the hasher; `UserCreate.password` had no validator). Fixed with a `field_validator` on `UserCreate.password` (blank → 422; valid passwords unchanged) — covers register + admin-create. Regression test `test_register_blank_password_is_rejected_not_500`. See memory `register-empty-password-500-bug`.
- Two old router/integration tests were silently WRITING to the live shared MySQL (their `patch('...get_db')` never intercepted FastAPI DI). Now isolated via `app.dependency_overrides` — use that pattern for any new router test; never `patch()` a `Depends()`.
- After every change the **failed count must stay 0**. If it grows, STOP — you introduced a regression.
- Frontend has a separate pre-existing batch of failures (`import.meta.env` not parsed by ts-jest/CommonJS) — also re-measure post-merge.

## Live-call safety (CRITICAL — client production)
- The **25 visible Adobe Launch (Reactor) properties are LIVE CLIENT PRODUCTION** (banks/enterprises). NEVER deploy/write to them.
- Live Reactor writes require BOTH a **designated throwaway test property** AND explicit **`TAGS_MODE=live`**. `TAGS_MODE` defaults to `mock` and has **NO `auto`** — a deliberate code-level guard in `backend/services/tags_client.py`; do not add `auto` or change the default.
- AEP Platform API returns **403** (key not entitled); **`AEP_MODE=auto` resolves to `MockAEPClient`**. No live AEP write APIs until entitlement + sandbox confirmed.

---

## AEP implementation — handoff (start here; no re-discovery needed)

> **Anchor on the symbols below, not line numbers — line numbers drift during implementation.**

### Verified facts (live read-only test, 2026-06-24)
- **Adobe IMS token: WORKS.** OAuth Server-to-Server (`grant_type=client_credentials` → `/ims/token/v3`). Symbol: `authenticate` in `backend/autotag_main.py`.
- **Adobe Tags / Reactor API: WORKS.** `GET https://reactor.adobe.io/companies` → 200; company `COb1810b6d6b6e44b396ec27f59817a292`; **25 Launch properties visible — they are LIVE CLIENT sites (banks/enterprises). NEVER deploy/test against them. Use a throwaway test property.**
- **AEP Platform API: 403 "Api Key is invalid" (403003) → key NOT entitled** to "Adobe Experience Platform API". So schema/dataset/datastream cannot run for real yet. **Sandbox `xerago3` is unverifiable** until entitlement is added.
- **Deploy path branches on `_is_aep_websdk_flow`** (`backend/autotag_main.py`):
  - Report suites **empty** → **AEP Web SDK branch = CLOUD ONLY** (auth → tenant id → datatypes → field group → schema → dataset). It **does NOT touch Tags and does NOT create a datastream.**
  - Report suites **filled** → **Analytics/Launch branch = full Tags deploy** (extensions, data elements, rules, build, publish).
- **Credentials** are entered in the deploy UI and stored in DB JSON column `auto_tag_schema_details` (NOT `.env`). Read via `resolve_adobe_credentials_from_storage`. Sandbox default `xerago3` in `backend/env_defaults.py`.
- **All main-org credentials are ALREADY ON FILE — never ask the user/team for them again.** Values (client id/secret, scope, org id, company id, report suites) are recorded in `docs/AEP-Implementation-Credentials-Checklist.md` (top table). Only open credential asks: a **demo-org** (`65B229AE…@AdobeOrg`) API credential for the sandboxprovision test property, and the Platform API entitlement.
- **Rollback/heal service:** `backend/services/adobe_rollback_service.py` (rolls back rules/data elements). Heal logic: `backend/services/adobe_heal_*.py`.

### Key symbols (all in `backend/autotag_main.py` unless noted)
`_is_aep_websdk_flow` · `authenticate` · `resolve_adobe_credentials_from_storage` · `_platform_headers` · `_reactor_request_headers` · `list_reactor_companies` · `get_aep_tenant_id` · `create_aep_datatype` · `create_aep_fieldgroup` · `create_aep_web_event_schema` · `create_aep_web_event_dataset` · rollback in `services/adobe_rollback_service.py`.

### Not built yet (the gaps to implement)
- **Datastream** creation (`POST /data/core/edge/configs`) **+ AEP-service enable + bind to the Web Event dataset**.
- **Web SDK (alloy) extension** install on Tags (Reactor call — testable live now with a placeholder datastream ID).
- **Goal-driven Web SDK rules + XDM data elements** (distinct from today's Analytics `/b/ss/` rules).
- **Path unification**: extend the `_is_aep_websdk_flow` (cloud-only) branch to also run the Tags sub-flow — one-time refactor.

### Architecture: mock → live (build everything now, flip later)
- Build AEP behind an **`AEPClient` interface** with `MockAEPClient` (canned IDs) + `RealAEPClient` (real httpx).
- Select via `get_aep_client()` factory reading **`AEP_MODE` = auto | mock | live** (default `auto`).
- `auto` uses a **preflight probe** (`backend/services/adobe_preflight.py`, to build) = the read-only token→Reactor→Platform-stats check.
- **UI mock/real indicators are WBS items 1.2 (per-step "mock" badge) and 1.6 (preflight banner "AEP not connected — cloud steps simulated").**
- **Cutover = config + entitlement** (flip `mock→live` + swap real datastream ID), *provided* the one-time path-unification refactor was already done during the build. Not zero engineering overall.

### Source of truth (docs)
- **Build against this (authoritative, 2026-06-30): `docs/AEP-WebSDK-AutoHeal-Plan.md`** + live status in **`docs/AEP-WebSDK-AutoHeal-Progress.md`**. These supersede the heal-specific `AEP-AutoHeal-Gap.md` / `AEP-AutoHeal-Implementation-Plan.md`.
- Older cloud-deploy/setup WBS (still useful for Tier-3 infra context): `docs/AEP-Implementation-WBS.md`; summary/exec `docs/AEP-Build-Now-Strategy.md`; product narrative `docs/AEP-Implementation-Plan.md`; credentials/access `docs/AEP-Implementation-Credentials-Checklist.md`.

### Out of scope (Phases 1–4)
CDP **Identity** namespace wiring (ECID is auto-handled by the Web SDK), **Profile**, **Audience**, **Activation**.

### The one unblocker for live AEP
Adobe **System Admin** adds "**Adobe Experience Platform API**" to the key's Developer Console project **+ grants the product profile access to the sandbox**. Then `AEP_MODE=auto` flips mock→live. Re-verify with the read-only token + `GET /companies` + `GET schemaregistry/stats` checks (no resources created). Note: the client secret has been used in testing — **rotate it** and keep secrets out of git.

---

## Deferred / owed work (not done — needs the user's input)
- **Live-Reactor tests for WBS 2.1–2.4** and **live-AEP E2E for 1.4 / 1.5 / 2.6**: coded + mock-tested, **NEVER run live**. Blocked on a designated throwaway test property.
- Three payload shapes are best-effort-to-spec, **NOT live-validated** — validate read-only before any live write: (1) 2.2 alloy data-element/send-event field shapes; (2) 2.3 publish-to-staging transition; (3) 1.5 datastream Edge Config payload.
- **Local `node_modules` can be incomplete:** frontend `ts-jest` (declared in `package.json`) was missing locally and restored via `npm install --no-save` — run `npm ci` on a fresh clone. (`pytest-timeout` IS tracked in `backend/requirements.txt`.)

## Doc conventions
- One **dated entry per WBS item** in `docs/AEP-Implementation-Progress.md`, with the **summary table at the top kept in sync**.
- **Anchor on SYMBOLS, not line numbers** — `autotag_main.py` line numbers have drifted badly this project.
