# Diagnose: Simultaneous Multi-Platform Audit (GTM + Adobe Launch + AEP Web SDK)

**Status:** Design proposal
**Scope:** Extend the Diagnose flow so a single user action runs GTM, Adobe Launch, and AEP Web SDK audits concurrently on the backend and renders all three results behind a tab switcher on the frontend.
**Author:** Technical architecture review of the current backend/frontend.

---

## 1. Executive Summary

Yes — the current backend architecture supports this feature **without rewriting any engine**. Both audit engines (`AdvancedAnalyticsAuditEngine` covering GTM + Adobe Launch and `AepWebSdkAuditEngine` covering AEP Web SDK) are already independently runnable, both return a structurally identical audit dict, and the orchestrator (`ComprehensiveAuditService.create_comprehensive_audit`) already encapsulates everything that is needed per platform. The constraint today is purely the **request/response contract**, which is hard-wired to a single `audit_type: str` and a single `audit_session_id`.

The minimum-viable extension is:

1. Accept `audit_types: List[str]` on `POST /api/analytics-presence-audit/run` (with the existing single `audit_type` retained for backward compatibility).
2. Fan out N parallel orchestrator calls — one per requested platform — each writing its own `AnalyticsPresenceAuditDB` row tied together by a new `audit_group_id`.
3. Return a structured multi-platform response (`MultiPlatformAuditResponse`) listing every platform's `audit_session_id` / `audit_id`.
4. Frontend: keep all session IDs in state (URL + `active-audit-session` cache) and render a Radix `<Tabs>` strip in the results page; switching tabs is just a state change, no network call.

Total new backend files: **0**. Total new endpoints: **0**. Total new tables: **0** (a `audit_group_id` column is optional — group identity can also be stored in the existing `initial_technical_details` JSON on each row). Two files change materially on the frontend (`audit/page.tsx`, `audit-api.ts`); two more get light edits (`audit-depth-dialog.tsx`, `url-list-audit-dialog.tsx`).

---

## 2. Current Architecture (Reference Map)

### 2.1 Backend entry point

- **Route:** `POST /api/analytics-presence-audit/run`
  - File: `backend/routers/base_routes.py:4107`
  - Handler: `async def run_analytics_presence_audit(request: AnalyticsPresenceAuditRequest, ...)`
  - Today this accepts a single `audit_type: str` and immediately returns `AnalyticsPresenceAuditResponse { audit_session_id, status="RUNNING", ... }` (`base_routes.py:4284`).

### 2.2 Orchestrator (already multi-platform-capable internally)

- **Class:** `ComprehensiveAuditService` — `backend/services/comprehensive_audit_service.py:236`
- **Entry method:** `create_comprehensive_audit(...)` — line 435
  - Inputs (today): `project_id`, `url`, `urls`, `audit_depth`, **`audit_type: str`** (single), `interaction_scope`, `show_infrastructure_issues`, `discovery_mode`.
  - Returns a dict with shape `{ audit_session_id, overall_status, health_score, total/passed/failed/warning_scenarios, evidence_summary, recommendations, technical_details, scenario_results }` — built at lines 1182-1194.
- Inside, `_process_url_batch` (line 1729) picks the right engine per `audit_type`:
  - `aep_websdk` → `AepWebSdkAuditEngine` (`backend/services/aep_websdk_audit_engine.py:297`)
  - `launch` / `gtm` → `AdvancedAnalyticsAuditEngine` with `audit_type=self.audit_type` (`backend/services/advanced_analytics_audit_engine.py:389`)
- Concurrency: `MAX_CONCURRENT_AUDITS = 6` URLs in parallel per single run (line 240). Each engine respects the orchestrator's `interaction_scope_runner`.

**Key insight:** because each engine returns the same dict shape and the orchestrator already wraps it, calling `create_comprehensive_audit(...)` **N times with different `audit_type` values** is itself a valid multi-platform run. No engine-side change is required.

### 2.3 Audit engines

| Platform | File | Class | Status |
|---|---|---|---|
| Adobe Launch | `backend/services/advanced_analytics_audit_engine.py` | `AdvancedAnalyticsAuditEngine` (line 389) | ✅ Reusable; `audit_type=self.audit_type` branches internally |
| GTM | `backend/services/advanced_analytics_audit_engine.py` | (re-uses above with `audit_type="gtm"`) | ✅ Reusable |
| AEP Web SDK | `backend/services/aep_websdk_audit_engine.py` | `AepWebSdkAuditEngine` (line 297) | ✅ Reusable; supports shared browser pool |

There is no shared base class — they're duck-typed. They share by convention a method signature:

```python
async def run_comprehensive_audit(self, url, audit_logger, audit_session_id=None, base_url=None) -> dict
```

### 2.4 Data model

- **Request:** `AnalyticsPresenceAuditRequest` — `backend/schemas.py:1040`
  - Today: `audit_type: str = "launch"` (single).
  - `DetectLaunchersRequest` and `DetectLaunchersResponse` exist (lines 1029 / 1033), and `POST /api/audit/detect-launchers` (line 4085) already returns `{ adobe, gtm }` for a URL — useful defaulting for the new feature.
- **Response:** `AnalyticsPresenceAuditResponse` — `backend/schemas.py:1067`
  - Today: `audit_session_id`, `status`, `message`, `audit_id`, `task_id`, `supported_interaction_keys`.
- **Persisted:** `AnalyticsPresenceAudit` (`schemas.py:1020`) + `AnalyticsPresenceScenario`.
- **TS mirrors:** `frontend/lib/audit-api.ts:9` (`AuditType`), `:20` (`AuditRequest`), `:33` (`AuditResponse`), `:86` (`AnalyticsPresenceAudit`).

### 2.5 Valid audit types

- `backend/services/audit_diagnosis_capabilities.py:9`:
  ```python
  VALID_AUDIT_TYPES = frozenset({"launch", "gtm", "aep_websdk"})
  ```
  with aliases `adobe_launch → launch`, `adobe → launch`, `aep → aep_websdk`. Reuse this normalization in the validator on the new endpoint.

### 2.6 Streaming & polling (preserved unchanged)

- `POST /api/analytics-presence-audit/run` returns `RUNNING` immediately.
- WebSocket progress: `websocket_manager.send_audit_status_update(audit_session_id, ...)` / `send_scenario_update(...)` (emitted from `comprehensive_audit_service.py` at lines 312-317, 543-549, 614-619, 712-719, 801-808, 935, 995-1003, 1416-1431, 1453-1457).
- Status polling: `GET /api/analytics-presence-audit/{audit_session_id}/status` — `base_routes.py:4897`. Polled by `useAuditStatusPolling` in `frontend/app/audit/page.tsx:986`.
- Results read: `GET /api/analytics-presence-audit/{audit_session_id}` — `base_routes.py:4670`.

### 2.7 Caching

No Redis. Results are persisted to SQL (`AnalyticsPresenceAuditDB`). For the multi-platform feature, persistence semantics are simple: **one row per platform, optionally tied by `audit_group_id`** (or by sharing a parent ID in `initial_technical_details` to avoid a migration).

### 2.8 Frontend Diagnose UI (route is `/audit`, not `/diagnose`)

- Route: `/audit` → `frontend/app/audit/page.tsx:58` (`function AuditPage`).
- State today (single-platform):
  - `chosenAuditType: AuditType` — line 94 (`'adobe_launch' | 'aep_websdk' | 'gtm'`).
  - `currentAuditId`, `currentAuditSessionId` — lines 96-100 (singular).
  - `view: "dashboard" | "checking" | "loading" | "results"` — line 70.
- Run calls: `doRunAudit` (line 579) and `doRunUrlListAudit` (line 650). Both call `AuditApiService.runAnalyticsPresenceAudit(payload)` and `navigate()` to `/audit?...`.
- Wizard: `AuditDepthDialog` (`frontend/components/audit-depth-dialog.tsx:1`) — single-platform via `<select>`.
- URL list dialog: `UrlListAuditDialog` (`frontend/components/url-list-audit-dialog.tsx:1`) — single-platform via `<select>`.
- Results component: `AuditResults` (`frontend/components/audit-results-real.tsx`, 5299 lines). Single-platform.
- Existing tabs pattern to mirror: Radix `Tabs` via `frontend/components/ui/tabs.tsx`. Already used in `frontend/app/xrapper/page.tsx:37` and `frontend/app/debug/page.tsx:6`.

---

## 3. Proposed Backend Design

### 3.1 New request shape

```python
# backend/schemas.py — extend AnalyticsPresenceAuditRequest
class AnalyticsPresenceAuditRequest(BaseModel):
    project_id: int
    url: str
    urls: Optional[List[str]] = None
    enable_proxy_rotation: bool = False
    max_concurrent: Optional[int] = None
    audit_depth: str = "single"
    # Legacy single-platform (kept for backward compat).
    audit_type: str = "launch"
    # NEW: explicit multi-platform selection. When provided, takes precedence.
    audit_types: Optional[List[str]] = None
    interaction_scope: Optional[List[str]] = None
    show_infrastructure_issues: bool = True
    discovery_mode: str = "prescriptive"

    @field_validator("audit_types")
    @classmethod
    def _normalize(cls, v):
        if v is None:
            return v
        # Reuse normalization from audit_diagnosis_capabilities.py
        ...
        # dedupe, drop unknowns with 422
```

**Resolution rule:** `effective = audit_types or [audit_type]`. Stored on each row as `audit_type` (existing column), and the original list (if multi) is written to `initial_technical_details.audit_types_requested` for auditability.

### 3.2 New response shape

```python
# backend/schemas.py
class PlatformAuditSlot(BaseModel):
    audit_type: str                     # normalized "launch" | "gtm" | "aep_websdk"
    audit_session_id: str
    audit_id: Optional[int] = None
    status: str = "RUNNING"
    supported_interaction_keys: Optional[List[str]] = None

class MultiPlatformAuditResponse(BaseModel):
    audit_group_id: str                 # ties N platform runs together
    platforms: List[PlatformAuditSlot]
    message: str = "Multi-platform audit started"
```

**Compatibility rule:** when `audit_types` is missing / has length 1, the endpoint returns the existing `AnalyticsPresenceAuditResponse` (unchanged). This guarantees backward compatibility for every existing caller (frontend, scripts, regression tests).

### 3.3 Endpoint behavior (group ID and DB persistence)

In `run_analytics_presence_audit(...)`:

1. Resolve `effective_platforms = normalize(audit_types or [audit_type])`.
2. If length == 1 → use the existing flow verbatim (return `AnalyticsPresenceAuditResponse`).
3. Else:
   1. `audit_group_id = uuid4().hex` — propagated via WebSocket topic and stored in each row's `initial_technical_details.audit_group_id` (no migration needed).
   2. For each platform:
      - Create one `AnalyticsPresenceAuditDB` row with `audit_session_id=uuid4().hex`, `audit_type=platform`, `status="RUNNING"`, `technical_details={"initial_technical_details": {"audit_group_id": audit_group_id, "audit_types_requested": effective_platforms, ...}}`.
      - Compute `supported_interaction_keys` per platform via `get_diagnosis_capabilities(platform, session=db)`.
      - Schedule `service.create_comprehensive_audit(...)` on a dedicated thread + `ProactorEventLoop` — the same `_run_audit_in_thread` wrapper at `base_routes.py:4389`. **One thread per platform** because each thread owns its own Playwright/browser pool lease.
   3. Return `MultiPlatformAuditResponse`.

### 3.4 Concurrency strategy

Two viable strategies inside `run_audit_background(...)`. Pick based on UX priority.

| Strategy | UX | Resource cost | Code change |
|---|---|---|---|
| **Sequential per platform** | Slower (3x), simplest | Lowest; one Playwright pool at a time | Smallest; one for-loop in `run_audit_background` |
| **Parallel across platforms** | Fastest | Medium; must budget `MAX_CONCURRENT_AUDITS=6` across the **union** of platform runs | Medium; wrap in a small semaphore or pass a partition of `max_concurrent` into each fan-out |

**Recommendation:** start with sequential per platform — each platform audit is independent and only one set of `MAX_CONCURRENT_AUDITS` URLs runs at a time. Upgrade to parallel-with-budgeting if 3x slowdown is unacceptable. The orchestrator already runs URLs in parallel inside a single call, so the cost is mostly orchestration overhead and Playwright warm-up.

### 3.5 Persistence

No new table required. Two equally valid persistence models:

- **Model A (zero migration):** each platform gets its own `AnalyticsPresenceAuditDB` row (as today). They are linked only logically by `audit_group_id` stored inside `technical_details.initial_technical_details.audit_group_id`. The GET response for `/api/analytics-presence-audit/{audit_session_id}` is unchanged. The Dashboard can filter by `audit_group_id` later if desired.
- **Model B (one migration):** add `audit_group_id: Optional[str]` column to `analytics_presence_audit` (indexed). Cleaner for queries and dashboards; cheap migration.

**Recommendation:** ship Model A; add Model B as a follow-up if dashboard summaries or history-by-group become a requirement.

### 3.6 Cancel / status / progress

- Cancel: the existing `POST /api/analytics-presence-audit/{audit_session_id}/cancel` (`base_routes.py:5152`) is per-session. Frontend will expose per-tab cancel buttons or, more simply, a "cancel group" that iterates all N session IDs by `audit_group_id`.
- Status polling: the existing `GET .../{audit_session_id}/status` is unchanged. Frontend fans out N polling intervals in parallel (one per session ID already known from the response).
- WebSocket: today `send_audit_status_update(session_id, ...)` is per-session. To group visibility on a single connection, optionally:
  - Add `send_audit_group_status_update(audit_group_id, { platforms: {...} })` (cheap helper in `websocket_manager.py`), and let the frontend subscribe to a group channel.
  - Alternatively, the frontend can subscribe to each session's channel individually (current approach + N subscriptions).

### 3.7 Migration / DB impact

None for Model A. For Model B, a single Alembic migration:

```python
op.add_column("analytics_presence_audit", sa.Column("audit_group_id", sa.String(64), nullable=True))
op.create_index("ix_analytics_presence_audit_group", "analytics_presence_audit", ["audit_group_id"])
```

### 3.8 Backend file touch list (final)

- `backend/schemas.py:1040` — add `audit_types: Optional[List[str]]` to `AnalyticsPresenceAuditRequest`, add new `MultiPlatformAuditResponse` and `PlatformAuditSlot` models.
- `backend/routers/base_routes.py` (lines 4107-4315, 4389-4493) — branch on `len(effective_platforms) > 1`, fan out N background threads, return `MultiPlatformAuditResponse` for multi.
- `backend/services/audit_diagnosis_capabilities.py` — add a small helper `normalize_audit_types(values: List[str]) -> List[str]` exporting the existing alias logic. (No change to `VALID_AUDIT_TYPES`.)
- `backend/services/comprehensive_audit_service.py` — optional small change in `create_comprehensive_audit(...)` to write `audit_group_id` into `initial_technical_details` when present.
- Optional (`backend/migrations/...`) — add `audit_group_id` if Model B is desired.

`audit_interaction_registry.json` and `prescriptive_audit_fields.py` require **no changes**.

---

## 4. Proposed Frontend Design

### 4.1 UX flow

1. User opens `/audit`. Clicks "Diagnose".
2. New wizard step (or expanded `AuditDepthDialog`) shows **three platform checkboxes**:
   `[ ] Adobe Launch   [ ] GTM   [ ] AEP Web SDK`
   - Defaulted to those detected by `POST /api/audit/detect-launchers` (which already returns `{ adobe, gtm }`). AEP Web SDK can be auto-detected by looking for `alloy.min.js` or `satellite` library presence — extend the existing launcher detector with an `aep` field.
3. User selects (defaults checked for detected platforms), confirms depth + URL.
4. Single POST to `/api/analytics-presence-audit/run` with `audit_types: ["launch","gtm","aep_websdk"]` (only those checked).
5. Backend returns `MultiPlatformAuditResponse`. Frontend stores:
   - `auditGroupId: string`
   - `currentAuditSessions: Record<AuditType, { sessionId: string; auditId: number }>` — one per requested platform.
6. Frontend navigates to `/audit?auditGroupId=...&fromNewTab=true` and renders `view === "results"`.
7. **In `AuditResults` (results view):** a `Tabs` strip at the top with one `TabsTrigger` per platform. Each `TabsContent` mounts the existing `<AuditResults auditSessionId=...>` UI. Tabs are pure client-side state — switching is instant.

### 4.2 Component structure

```
AuditPage
├── platform selector (AuditDepthDialog + UrlListAuditDialog — checkbox group)
└── view === "results"
    └── <MultiPlatformAuditResults>                       ← NEW
        ├── <Tabs value={activePlatform} onValueChange={...}>
        │     ├── <TabsTrigger value="adobe_launch"> ... </TabsTrigger>
        │     ├── <TabsTrigger value="gtm">         ... </TabsTrigger>
        │     └── <TabsTrigger value="aep_websdk">   ... </TabsTrigger>
        └── <TabsContent value={activePlatform}>
                └── <AuditResults                            (existing)
                      auditSessionId={sessions[activePlatform].sessionId}
                      auditId={sessions[activePlatform].auditId}
                      ...all other props unchanged
                />
        </Tabs>
```

`AuditResults` does not need to know about groups. Tabs are pure UI shell.

### 4.3 State model changes

`frontend/app/audit/page.tsx`:

```ts
// Before
const [currentAuditId, setCurrentAuditId] = useState<number | null>(...);
const [currentAuditSessionId, setCurrentAuditSessionId] = useState<string | null>(...);

// After
const [auditGroupId, setAuditGroupId] = useState<string | null>(null);
const [currentAuditSessions, setCurrentAuditSessions] = useState<
  Partial<Record<AuditType, { sessionId: string; auditId: number }>>
>({});
const [activePlatform, setActivePlatform] = useState<AuditType>('adobe_launch');
```

URL schema (backward-compatible):

```
/audit?fromNewTab=true&projectId=...&auditGroupId=<uuid>&activePlatform=launch
```

For backward compat with any deep links still using `auditSessionId=<uuid>` (single-platform), keep a small useEffect that hydrates state from `auditSessionId` if `auditGroupId` is missing.

### 4.4 API service changes

`frontend/lib/audit-api.ts`:

```ts
export interface MultiPlatformAuditResponse {
  audit_group_id: string;
  platforms: Array<{
    audit_type: 'launch' | 'gtm' | 'aep_websdk';
    audit_session_id: string;
    audit_id?: number;
    status: string;
    supported_interaction_keys?: string[];
  }>;
  message: string;
}

// Extend the existing method; do NOT add a second endpoint URL.
async runAnalyticsPresenceAudit(payload: {
  ...,
  audit_type?: AuditType;          // legacy
  audit_types?: AuditType[];        // NEW: takes precedence when present
}): Promise<AuditResponse | MultiPlatformAuditResponse> { ... }
```

Detection of the response shape is by presence of `audit_group_id` / `platforms[]` (multi) vs. `audit_session_id` (single).

### 4.5 Polling changes

`useAuditStatusPolling` today is bound to one session ID. Extend to:

```ts
useAuditGroupStatusPolling({
  group: { sessions: currentAuditSessions },
  onPlatformComplete: (platform, result) => { ... },
  onGroupComplete: (results) => { ... },
});
```

Internally it calls `getAuditStatus(sessionId)` once per session in parallel (existing `/status` endpoint, no change) and aggregates. Each tab's `<AuditResults>` continues to receive its own live updates via its own WebSocket subscription.

### 4.6 Frontend file touch list (final)

- `frontend/lib/audit-api.ts` — add `MultiPlatformAuditResponse`, `PlatformAuditSlot`; extend `runAnalyticsPresenceAudit` to accept `audit_types?: AuditType[]`.
- `frontend/app/audit/page.tsx` — replace single audit-session state with group + map; add tab switcher shell (lines 940-949 region); extend polling hook.
- `frontend/components/audit-depth-dialog.tsx` — replace the platform `<select>` with a `<ToggleGroup>` of checkboxes (`@radix-ui/react-toggle-group` — package likely already installed; otherwise mirror the existing `components/ui/toggle-group.tsx` if present, or vendor a small `MultiSelect`).
- `frontend/components/url-list-audit-dialog.tsx` — same `<select>` → `<ToggleGroup>` change.
- `frontend/components/audit-results-real.tsx` — **no internal change** required; the new tabs shell wraps it. (Optional: expose a `headerSlot` prop so per-tab header chrome can be customized.)
- `frontend/lib/active-audit-session.ts` — extend to store the full `currentAuditSessions` map by `auditGroupId`.
- `frontend/components/ui/tabs.tsx` — already exists (Radix wrapper) and is already used in `app/xrapper/page.tsx:37` and `app/debug/page.tsx:6`. **Reuse directly.**

---

## 5. End-to-End Flow (After Implementation)

```
User opens /audit
   │
   ▼
AuditDepthDialog (multi-select platforms)
   │  audit_types = ["launch", "gtm", "aep_websdk"]   (selected subset)
   ▼
POST /api/analytics-presence-audit/run
   │  body: { ..., audit_types: [...] }
   ▼
[Router] normalizes, decides: 1 platform → legacy response; N>1 → MultiPlatformAuditResponse
   │
   │  N × (create AnalyticsPresenceAuditDB row, attach audit_group_id in JSON, schedule thread)
   │
   │  returns:  { audit_group_id, platforms: [{launch, sessionId, auditId}, {gtm,...}, {aep...}] }
   ▼
AuditPage stores group + sessions, navigates to /audit?auditGroupId=...&activePlatform=launch
   │
   ▼
MultiPlatformAuditResults (new component)
   │
   ├── Tabs strip:  [Adobe Launch] [GTM] [AEP Web SDK]
   ├── active = launch  →  <AuditResults sessionId={sessions.launch.sessionId} ... />
   │      │
   │      ├── WebSocket: subscribe to audit session channel
   │      └── Polling: getAuditStatus(sessions.launch.sessionId)
   │
   ├── (click tab)  → setActivePlatform('gtm')  → instant swap, same component, new sessionId
   │
   └── (all platforms finished)  → each tab shows ✅ badge; combined health score optionally shown in header
```

Latency budget (sequential per platform, 3 platforms × 1 URL each, depth=10):

- Today single platform: ~9s for the audit + ~2s Playwright warm-up.
- After: ~30s for 3 platforms sequentially. With parallel-with-budgeting: ~12s.

---

## 6. Implementation Plan (Phased)

### Phase 1 — Backend minimum (no UI touch)

1. Edit `backend/schemas.py:1040` — add `audit_types`, add `MultiPlatformAuditResponse`.
2. Edit `backend/routers/base_routes.py:4107` — branch on multi, fan out, attach `audit_group_id` to each row's `technical_details`.
3. Smoke-test with curl: `POST /run` with `audit_types=["launch","gtm","aep_websdk"]` → expect `MultiPlatformAuditResponse`; with legacy `audit_type="launch"` → expect unchanged `AnalyticsPresenceAuditResponse`.

**Acceptance:** No regression in single-platform behavior. Three rows appear in `analytics_presence_audit`, all with the same `audit_group_id` stored in `technical_details.initial_technical_details.audit_group_id`.

### Phase 2 — Frontend wiring

1. Extend `frontend/lib/audit-api.ts` with multi types + service method.
2. Add `MultiPlatformAuditResults` component that wraps Radix `<Tabs>` + existing `<AuditResults>`.
3. Refactor `AuditPage` (`frontend/app/audit/page.tsx`) state model to group + map; thread it through `doRunAudit` / `doRunUrlListAudit`.

**Acceptance:** Tabs render, switching is instant, each tab shows live progress and final result. No re-fetch on tab change.

### Phase 3 — UX polish

1. Replace `<select>` in `AuditDepthDialog` and `UrlListAuditDialog` with multi-select ToggleGroup.
2. Default selected platforms to those returned by `POST /api/audit/detect-launchers` (extend with `aep` detection if needed).
3. Cancel-group button + per-tab cancel.

### Phase 4 — Optional persistence hardening

1. Alembic migration: add `audit_group_id` column to `analytics_presence_audit`, index it.
2. Backfill from `technical_details.initial_technical_details.audit_group_id` where present.
3. Optional `GET /api/analytics-presence-audit/by-group/{audit_group_id}` dashboard endpoint.

---

## 7. Risks & Mitigations

| Risk | Likelihood | Mitigation |
|---|---|---|
| Browser pool saturation (3 platforms × 6 URLs = 18 concurrent) | Medium | Phase 1 ships sequential; later swap to parallel with `MAX_CONCURRENT_AUDITS` semaphore |
| Timeouts during long fan-out | Low | Per-thread cancellation via existing `_cancellation_flags`; group-level cancel UI in Phase 3 |
| Backward-compat break for existing API consumers | Low | Phase 1 keeps legacy `audit_type` path identical; response shape decided by `len(effective_platforms) > 1` |
| WebSocket channel proliferation | Medium | Default to N parallel session channels (Phase 2); introduce `audit_group_id` WebSocket topic in Phase 4 |
| Frontend state hydration from URL | Low | Keep legacy `auditSessionId` deep-link hydration path; new path uses `auditGroupId` + `activePlatform` query params |
| AEP detection signal accuracy | Medium | Detect-launchers today returns `{adobe,gtm}`; extend with `aep` (presence of `alloy`/Web SDK initializer); do not block Phase 2 on this — let user select manually |
| Dashboard queries miss group info | Low | Phase 4 migration adds `audit_group_id` column + dashboard filter |

---

## 8. Decision Summary

- **Does the current backend support it?**  Yes for orchestration, **no** for the request/response contract.
- **What changes are required?**  
  - 2 backend files materially (`schemas.py`, `base_routes.py`).  
  - 4 frontend files (`audit-api.ts`, `audit/page.tsx`, and the two wizard dialogs).  
  - 0 engine changes.  
  - 0 new tables (Model A).  
  - Optional 1 migration later for dashboard ergonomics (Model B).
- **Latency expectation:** sequential ≈ 3× today, parallel-with-budgeting ≈ 1.2-1.5× today.
- **UX expectation:** one Diagnose run → three audit results → instant tab switching. ✅
