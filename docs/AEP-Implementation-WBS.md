# AEP Implementation — Work Breakdown Structure (WBS)

**Purpose:** A build plan that delivers the [AEP Implementation Plan](./AEP-Implementation-Plan.md) **without AEP access today**, and **switches on the AEP parts with minimal change** when access arrives. **Every work package has a Testing line.**

**Grounded in (verified 2026-06-24):**
- ✅ IMS token works · ✅ Adobe **Tags/Launch (Reactor)** API works (25 properties visible) · ❌ **AEP Platform API blocked** (HTTP 403 "Api Key is invalid") · ❌ sandbox unverified.
- Audit/scan engine needs **no Adobe credentials**. AEP cloud code (schema/dataset) **exists but cannot run**. **Datastream + Web SDK extension are not built.**
- **Out of scope (Phases 1–4):** CDP **Identity** namespace wiring (email/CRM — ECID is auto-handled by the Web SDK) and **Profile / Audience / Activation**. The plan's phases do not target these; confirm before scope changes.

---

## 0. Core design principle — how "build now, switch on later" actually works

Four mechanisms make the AEP parts activate **without a rewrite**:

| Mechanism | What it is | File (new unless noted) |
|---|---|---|
| **Preflight probe** | Reuse the read-only check (token → Reactor → Platform stats). Returns which APIs are entitled. | `backend/services/adobe_preflight.py` |
| **AEP client interface** | One interface, two implementations: `RealAEPClient` (httpx calls) and `MockAEPClient` (canned IDs). Deploy code calls the interface, never the API directly. | `backend/services/aep_client.py` |
| **Mode switch** | `AEP_MODE = auto \| mock \| live`. In `auto`, preflight decides. Add AEP access → next deploy goes live automatically. | env var + `get_aep_client()` factory |
| **Config-driven IDs** | Datastream ID / sandbox name live in config, not code. Mock uses placeholders; live swaps in real values. The Web SDK extension reads the ID from config. | `auto_tag_schema_details` (existing DB JSON) |

> **What "minimal change" means — precisely:** the deploy orchestrator (`backend/autotag_main.py`) calls `get_aep_client()`, so **at cutover** the only changes are a **`mock → live` flip for the AEP API calls** (via preflight / `AEP_MODE`) plus swapping the **real datastream ID** into config. That is **not zero engineering overall** — it assumes the **one-time Phase 2 path-unification refactor (2.0)** has already been done *during the build* (behind the mock). So: the architectural merge happens **once, earlier**; **cutover itself = config + entitlement**, with no orchestration rewrite at that point.

**AEP-dependency legend (used in every table):**
- 🟢 **None** — never needs AEP.
- 🟡 **Deferred-link** — built & tested now on working APIs (Reactor) or mocks; only a **value/ID** swaps in later.
- 🔴 **AEP-gated** — needs the AEP API to run for real; **built behind the mock now**, run live later.

---

## 1. Testing strategy (applies to every work package)

| Test level | What it covers | Runs without AEP? |
|---|---|---|
| **Unit** | Pure logic (goal→rule mapping, payload builders, validators) | ✅ Always |
| **Integration (mock)** | Deploy flow against `MockAEPClient` + mocked Reactor responses | ✅ Always |
| **Integration (live-Reactor)** | Real Tags/Launch calls against a **safe test property** | ✅ Yes (keys work) |
| **Integration (live-AEP)** | Real schema/dataset/datastream in a sandbox | 🔴 Only after AEP access |
| **E2E** | Scan → configure → deploy → re-check → report | Partial now, full after AEP |
| **Regression** | Existing `backend/tests/test_adobe_*`, `test_launch_*`, `test_playwright_*` stay green | ✅ Always |

**Definition of Done (every WBS item):** code + unit tests + mock-integration tests green; live test where applicable; existing regression suite still passes.

---

## 2. WBS — Phase 0: Foundations & AEP-ready scaffolding *(new — enables everything)*

| WBS | Task | AEP? | Build now (without AEP) | Switch-on later | Tests |
|---|---|---|---|---|---|
| 0.1 | **Preflight access module** | 🟢 | Wrap the verified read-only check (token, `GET /companies`, `GET schemaregistry/stats`) into `adobe_preflight.py` returning `{ims, reactor, platform, sandbox}` flags | Becomes the auto-detector for `live` mode | Unit (parse responses), mock-integration (fake 200/403), 1 live read-only run |
| 0.2 | **AEP client interface + Mock** | 🔴 | Define `AEPClient`; implement `MockAEPClient` returning canned tenant/schema/dataset/datastream IDs | Add `RealAEPClient` wrapping existing funcs + new datastream fn | Unit on mock; contract test both implementations share |
| 0.3 | **Mode switch + factory** | 🟡 | `AEP_MODE=auto\|mock\|live`, `get_aep_client()` factory; default `auto` | Adding AEP entitlement flips `auto→live` with no code edit | Unit (each mode resolves correctly), preflight-driven selection test |
| 0.4 | **Config-driven IDs** | 🟡 | Read `x_sandbox_name`, `datastream_id` from config; placeholders allowed | Real IDs replace placeholders | Unit (fallback/placeholder logic) |
| 0.5 | **Test harness + CI gate** | 🟢 | Fixtures for mocked Reactor/Platform; CI runs unit+mock on every push | Add a manual "live-AEP" CI job, off by default | Meta: CI runs the whole suite |

### Phase 0 — External prerequisites (client / Adobe-admin tasks, not code)

These block **live** tests only — **not** coding, unit, or mock work. Track with owners:

| Prereq | Owner | Blocks | Status (2026-06-24) |
|---|---|---|---|
| Add **Adobe Experience Platform API** + sandbox to the API key | Adobe System Admin | Live AEP (1.4, 1.5, 2.6) | ❌ 403 today |
| Confirm **sandbox name** (e.g. `xerago3`) | Client / Admin | Live AEP | ❌ Unconfirmed |
| Designate a **throwaway test Launch property** | Client / Admin | Live-Reactor (2.0–2.4, 4.x) | ❌ Not chosen (25 visible are client prod) |
| Provide **test website URL** (+ access / VPN notes) | Client | Audit re-check E2E (3.3) | ❌ Not provided |
| **Rotate client secret** after testing | Us / Admin | Security hygiene | ⚠️ Recommended |

---

## 3. WBS — Phase 1: Deploy setup & saved settings *(plan Phase 1 · ~11 wks)*

| WBS | Task | AEP? | Build now (without AEP) | Switch-on later | Tests |
|---|---|---|---|---|---|
| 1.0 | **Audit/scan hardening** | 🟢 | Regression-proof the existing scan + full audit + report download (no rebuild); fix UX rough edges. (Build-Now order #1 — reconciles the two docs) | — | Regression suite green; live audit on a test URL |
| 1.1 | **Persist deploy settings in DB** | 🟢 | Replace browser-only storage; save creds/config to `auto_tag_schema_details` (already the pattern) | — | Unit (schema), integration (save/load round-trip) |
| 1.2 | **Step-by-step deploy screen** | 🟢 | Generic step renderer driven by backend step list (auth → cloud → data link → tags → publish) | Step list already adapts via `_is_aep_websdk_flow`; cloud steps show "mock" badge until live | UI unit, mock-integration (drive all step states) |
| 1.3 | **Plain error messages** | 🟢 | Map Adobe/HTTP errors (incl. 403 "Api Key invalid") to user text + next action | Same mapping surfaces real AEP errors later | Unit (error→message table), mock 4xx/5xx cases |
| 1.4 | **Cloud setup behind mock** (data model) | 🔴 | Run schema/field-group/dataset via `MockAEPClient`; show "simulated" results | Preflight `live` runs the existing real funcs (`autotag_main.py:1351-1610`) | Mock-integration now; live-AEP integration later |
| 1.5 | **Datastream creation + dataset binding ("data link")** | 🔴 | **Build the missing module**: `POST /data/core/edge/configs`, then **enable the AEP service on the datastream and bind it to the Web Event dataset** — the substantive part, not just create; idempotent; mock it now | Switch flips to real calls; **real datastream ID + dataset binding** saved to config | Unit (config + binding payload), mock-integration; live-AEP later |
| 1.6 | **Preflight banner on deploy** | 🟡 | Show "AEP not connected — cloud steps simulated" when 0.1 reports no platform | Banner disappears automatically when entitled | Unit (state→banner), mock both states |

---

## 4. WBS — Phase 2: Tracking on the website *(plan Phase 2 · ~13 wks)*

> Tags/Launch (Reactor) **works today** → most of this is testable **live now** on a safe test property. Only the **datastream ID** the Web SDK references is deferred.

| WBS | Task | AEP? | Build now (without AEP) | Switch-on later | Tests |
|---|---|---|---|---|---|
| 2.0 | **Path unification (architecture)** | 🔴 | **One-time refactor:** today `_is_aep_websdk_flow` (`autotag_main.py:6946-6957`) runs **cloud-only** steps and **never touches Tags**. Extend the Web SDK path to also run a **Tags sub-flow** (alloy extension + XDM rules + build/publish). Build & test behind the mock now | Same unified path runs live — **no further restructure at cutover** | Unit (branch selection), mock-integration (full unified flow); live-AEP E2E later. **Prereq for 2.1–2.3, 2.6** |
| 2.1 | **Web SDK (alloy) extension install** | 🟡 | Build the install via Reactor (works now) using a **placeholder datastream ID** on a test property | Replace placeholder with real datastream ID from 1.5 | Unit (extension payload), **live-Reactor** install on test property |
| 2.2 | **Goal-driven Web SDK rules + XDM data elements** | 🟡 | **New rule/action type** (not a thin extension): build alloy **"send event" actions with XDM payloads** + **XDM data elements** from goals — distinct from today's Analytics `/b/ss/` beacon rules (`gcoe-adobe-client-data-layer`) | Rules / XDM reference the live datastream/config | Unit (goal→XDM rule mapping), live-Reactor rule + data-element create/delete |
| 2.3 | **Build + publish library** | 🟢 | Already built & working via Reactor — extend to Web SDK resources | — | Live-Reactor build+publish to **staging** on test property |
| 2.4 | **Environments + host check** | 🟢 | Reuse existing env/host creation (Akamai); validate presence pre-publish | — | Unit (validation), live-Reactor on test property |
| 2.5 | **"Ready" status indicator** | 🟢 | Show per-step readiness (cloud/datastream/tag) from saved manifest | Cloud/datastream flip to ✅ when live | Unit, mock-integration |
| 2.6 | **End-to-end link (cloud ↔ tag)** | 🔴 | Wire datastream ID → Web SDK extension config in the deploy flow (mocked) | Real datastream ID flows end to end | Mock-integration now; live-AEP E2E later |

---

## 5. WBS — Phase 3: Approval & proof *(plan Phase 3 · ~11 wks · no AEP)*

| WBS | Task | AEP? | Build now (without AEP) | Switch-on later | Tests |
|---|---|---|---|---|---|
| 3.1 | **Deploy request queue** | 🟢 | New tables/routes/UI: submit → pending → approved/rejected | Governs AEP deploys too, unchanged | Unit (state machine), integration (submit/approve/reject) |
| 3.2 | **Permission checks** | 🟢 | Extend current role lock into real reviewer/approver roles | — | Unit (role matrix), integration (allowed/denied) |
| 3.3 | **Re-check after deploy** | 🟢 | Reuse the credential-free audit to validate post-deploy | Detects real Web SDK beacons after live deploy | Live audit vs a tagged test page |
| 3.4 | **Download package** | 🟢 | Bundle audit results + deploy log into one file | Includes AEP deploy log when live | Unit (bundle), integration (download) |
| 3.5 | **Approval notifications** | 🟢 | Email via existing SMTP config (`env_defaults.py`) | — | Unit (template), integration (mock SMTP) |
| 3.6 | **Scheduled re-check** | 🟢 | Automated/scheduled re-runs of the audit **tied to deploy approval** (closes the plan gap "scheduled re-check tied to deploy approval") — via Celery/Redis (already deps) | Re-validates live Web SDK on schedule | Unit (scheduler logic), integration (trigger fires an audit run) |

---

## 6. WBS — Phase 4: Fix one issue at a time *(plan Phase 4 · ~9 wks)*

| WBS | Task | AEP? | Build now (without AEP) | Switch-on later | Tests |
|---|---|---|---|---|---|
| 4.1 | **Fix a single flagged issue** | 🟡 | Reuse existing heal/manifest infra to target one rule/data element | Same flow targets AEP-side fixes when live | Unit (scope-to-one), live-Reactor on test property |
| 4.2 | **Preview before apply** | 🟢 | Dry-run diff of what would change | Preview covers AEP changes too | Unit (diff), mock-integration |
| 4.3 | **Undo / rollback** | 🟢 | Reuse existing `adobe_rollback_service.py` (rules/data elements) | Extend rollback to datastream/schema when live | Live-Reactor rollback on test property |

---

## 7. "When AEP arrives" — cutover checklist (proof of minimal change)

| Step | Action | Code change? |
|---|---|---|
| 1 | Admin adds **AEP API + sandbox** to the key | None (Adobe side) |
| 2 | Re-run **0.1 preflight** (read-only) → confirms `platform=true` | None |
| 3 | `AEP_MODE=auto` detects entitlement → uses `RealAEPClient` | **None** (config/auto) |
| 4 | First live deploy creates schema/dataset/**datastream**; real datastream ID saved to config | None |
| 5 | Web SDK extension (2.1) picks up real datastream ID from config | **None** (value swap) |
| 6 | Run live-AEP integration + E2E tests | Tests only |

**Going live = (a) an Adobe admin change + (b) a `mock → live` flip for the AEP API calls + (c) swapping the real datastream ID into config.** No deploy-logic rewrite *at cutover* — **because the one-time Phase 2 path-unification refactor (2.0) was already completed during the build** (behind the mock), not deferred to this step. Cutover is config + entitlement; the architectural merge is earlier, build-time work.

---

## 8. Suggested sequencing

```
Phase 0  ──► Phase 1 (1.0–1.3, 1.6)  ──► Phase 3 (3.1–3.6)        [all shippable with NO AEP]
   │                                          
   └──► Phase 2: 2.0 refactor ──► 2.1–2.4 live on test property   ──► Phase 4 (4.1–4.3)
   │
   └──► Build-behind-mock: 0.2, 1.4, 1.5, 2.0, 2.6  ──► [BLOCKED on live AEP] ──► live-AEP tests + cutover (§7)
```
The 🔴 AEP-gated items (0.2, 1.4, 1.5, 2.0, 2.6) are built **in parallel against mocks** and only their **live tests** wait for access — they never block shipping the rest.

**Hard dependencies:** 2.0 (path unification) is a prerequisite for 2.1–2.3 and 2.6; **2.6 must follow 1.5 and 2.1**.

**Schedule note:** this WBS intentionally **re-sequences** the plan's strict linear P1→P2→P3→P4 (~44 wks: 11+13+11+9). Here Phase 3 runs **in parallel** with Phase 2, and 🔴 items proceed behind mocks — so the plan's 44-week figure is the *narrative* timeline, not the WBS critical path. The critical path to "no-AEP shippable" is **Phase 0 → Phase 1 (no-AEP) → Phase 3**; live-AEP cutover is then gated only by Adobe entitlement, not by remaining build work.

---

## 9. Risk register (brief)

| Risk | Mitigation in this WBS |
|---|---|
| AEP access never granted / org lacks AEP product | All 🟢/🟡 work still ships; 🔴 stays in mock with clear UI banner (1.6) |
| Testing hits a **live client property** (25 visible: banks/enterprises) | All live tests pinned to a **throwaway test property**; never client IDs |
| Datastream payload differs from Adobe's real API | Build to Adobe Edge Config spec; validate with one read-only live call before enabling writes |
| Client secret exposure (now in docs/temp) | Rotate after testing; keep secrets out of git |
| Web SDK deploy is **cloud-only** today (paths mutually exclusive) | One-time **path-unification refactor (2.0)** built behind the mock during Phase 2; verified by mock-integration before any live run |
| Mixed IMS v2/v3 in code | Standardize on v3 (already used by `autotag_main.py`) during Phase 0 |

---

## 10. Traceability to the plan

| Plan phase | This WBS | AEP needed to **build**? | AEP needed to **run live**? |
|---|---|---|---|
| Phase 1 — Deploy setup | §3 (+0) | No (mock for cloud) | Yes for 1.4/1.5 |
| Phase 2 — Website tracking | §4 (+2.0 refactor) | No (one-time path-unification refactor + live Reactor + mock link) | Only the datastream link |
| Phase 3 — Approval & proof | §5 | No | No |
| Phase 4 — Fix one issue | §6 | No | No (Reactor-side) |
