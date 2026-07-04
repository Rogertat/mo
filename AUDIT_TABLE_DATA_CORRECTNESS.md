# Audit Results Table — Data Correctness Issue

**Module:** `frontend/lib/audit-interaction-utils.ts`, `frontend/components/audit-results-real.tsx`, `frontend/lib/audit-results-filters.ts`
**Backend:** `backend/routers/base_routes.py`, `backend/services/advanced_analytics_audit_engine.py`, `backend/services/interaction_probes/prescriptive_probe.py`, `backend/services/interaction_discovery/collectors/hover_subtype_collector.py`

---

## 1. Problem Statement

The audit results table (columns: INTERACTION TYPE, ERROR, METADATA, ISSUE TYPE, DETAIL, TECHNICAL FIX, SELECT, AUTO HEAL, HEAL STATUS) does **not** correctly bring the intended evidence for several row types. Three concrete symptoms are visible on screen:

1. **DETAIL column** for "GA4 events missing custom parameters" always renders the same hard-coded sentence instead of the actual missing `ep.*` parameters captured during the audit.
2. **METADATA column** for hover interactions displays `Element: "hover_animation"` (i.e., the interaction name) instead of a real element identifier.
3. **METADATA column** for page-load scenarios mixes the URL host into the DETAIL preview because the host is embedded inside the `details` string on the backend rather than stored as structured metadata.

Additional latent issues:
- Two rendering paths for INTERACTION TYPE produce inconsistent labels.
- ISSUE TYPE is purely derived from the `status` enum, with no cross-check.
- Evidence counts rely on a fragile string marker (`__METADATA_SOURCE_URL__`).

---

## 2. Root Cause Analysis

### 2.1 Hard-coded DETAIL override for GA4 scenarios

In `frontend/lib/audit-interaction-utils.ts`:

```ts
// lines 71-72
const GA4_MISSING_PARAMS_CURRENT =
  "On this page load, the GA4 collect call does not include the required custom event parameters (ep.*).";

// lines 78-84 — AUDIT_DETAIL_UI_BY_SCENARIO map
// lines 144-146 — override rule:
if (id === "ga4_events_without_parameters" && /custom event parameters|ep\.\*/i.test(det)) {
  return AUDIT_DETAIL_UI_BY_SCENARIO.ga4_events_without_parameters;
}
```

The override fires whenever the backend `details` contains the keywords "custom event parameters" or `ep.*`. Whatever the audit engine actually captured (the specific missing keys, observed measurement IDs, duplicate event names) lives in `observed_contract`, `evidence`, and `gap_details` on the scenario row, but `getMistrackedDetailDisplay()` never reads those fields for these scenario IDs.

### 2.2 Hover METADATA fallback to interaction name

Pipeline:

1. `backend/services/interaction_discovery/collectors/hover_subtype_collector.py` (lines 22-27) builds a CSS `selector` for each candidate element but only writes `control_label` to the candidate metadata (lines 81-105).
2. `backend/services/interaction_probes/prescriptive_probe.py` → `evaluate_probe_interaction` only persists `control_label` and `text` into `element_metadata`. `selector` is dropped.
3. For purely decorative animated elements (`<img>`, `<div>` with CSS animation), `text`/`aria-label`/`href` are all empty, so `_run_from_inventory` in `hover_subtype_probes.py` falls back to `f"{subtype_key} #{index + 1}"` = `"hover_animation #1"`.
4. The frontend then renders that fallback string as `Element: "hover_animation"`.

### 2.3 URL host embedded inside `details`

`backend/services/advanced_analytics_audit_engine.py` (lines 5055-5062) constructs:

```python
"details": f"[{page_label}] GA4 page_view detected on this page"
```

where `page_label` contains the host. The frontend `buildInfrastructureMetadata` (`audit-interaction-utils.ts:471-495`) only parses `pathname + search` from `source_url`, so the host appears in the rendered METADATA only because it was baked into `details`.

### 2.4 Inconsistent INTERACTION TYPE rendering

`frontend/components/audit-results-real.tsx:2535` calls `enrichAuditRow` without the resolved `interaction_filter_key`, while `frontend/lib/audit-results-filters.ts:203-205` does resolve it. Two parallel renderings of the same scenario can therefore display different `Interaction Type` strings.

### 2.5 Fragile evidence markers

`audit-interaction-utils.ts:478` counts evidence items by detecting the literal substring `__METADATA_SOURCE_URL__`. If the backend ever fails to emit, or over-uses, this marker, the evidence count displayed to the user is wrong.

---

## 3. Step-by-Step Resolution Guide

### Step 1 — Replace hard-coded DETAIL copy with live evidence

**File:** `frontend/lib/audit-interaction-utils.ts`

1. Delete `GA4_MISSING_PARAMS_CURRENT`, `GA4_MISSING_PARAMS_EXPECTED`, and the `AUDIT_DETAIL_UI_BY_SCENARIO` / `AUDIT_DETAIL_EXPECTED_BY_SCENARIO` maps (lines 71-84, 158-166).
2. Update `getMistrackedDetailDisplay()` (lines 182-201) to:
   - Read `row.observed_contract` and `row.gap_details` for `ga4_events_without_parameters`.
   - Render the actual missing `ep.*` keys (e.g., `Missing parameters: ep.event_category, ep.event_label`).
   - For `ga4_duplicate_events`, render the actual duplicate event names.
   - For `ga4_multiple_properties`, render the actual measurement IDs.
3. Confirm `scenarioStatusDisplayLabel` still maps `WARN → Mistracked` correctly after the change.

**File:** `backend/services/advanced_analytics_audit_engine.py`

4. Around lines 4870 and 5116, ensure `gap_details` is populated with structured objects:
   ```python
   "gap_details": {"missing_parameters": ["ep.event_category", "ep.event_label"]}
   ```

### Step 2 — Persist DOM selector for hover and other elements

**File:** `backend/services/interaction_probes/prescriptive_probe.py`

5. In `evaluate_probe_interaction`, when building the scenario's `element_metadata`, include the selector:
   ```python
   "element_metadata": {
     "control_label": label,
     "selector": element.get("selector"),
     "text": element.get("text"),
     "aria_label": element.get("aria_label"),
   }
   ```

**File:** `backend/services/interaction_probes/hover_subtype_probes.py`

6. In `_run_from_inventory` and `_run_from_dom`, pass `element.get("selector")` through to `evaluate_probe_interaction`.

**File:** `backend/services/interaction_discovery/collectors/hover_subtype_collector.py`

7. In the candidate builder (lines 81-105), keep candidates whose `text` is empty as long as `selector` is non-empty.
8. Do not default `control_label` to `subtype_key`; default to the selector or `""`.

**File:** `frontend/lib/audit-interaction-utils.ts`

9. Update `buildStructuredElementMetadata` (lines 449-468) to prefer real `control_label` first, then fall back to `selector`, then to `text`. Render as:
   - `Element: "Get a quote"` (preferred)
   - `Selector: .hero-cta` (fallback)
   - `Element: hover_animation #1` (last-resort, clearly marked)

### Step 3 — Decouple URL host from DETAIL

**File:** `backend/services/advanced_analytics_audit_engine.py`

10. Stop embedding `[page_label]` inside `details`. Store host in structured metadata instead:
    ```python
    "element_metadata": {"page_host": host, "page_path": path},
    "details": "GA4 page_view detected on this page"
    ```

**File:** `frontend/lib/audit-interaction-utils.ts`

11. In `buildInfrastructureMetadata` (lines 471-495), parse both host and path:
    ```ts
    const u = new URL(row.source_url);
    items.push(`Host: ${u.host}`);
    items.push(`Page: ${u.pathname}${u.search}`);
    ```

### Step 4 — Unify INTERACTION TYPE rendering

**File:** `frontend/components/audit-results-real.tsx`

12. At line 2535, pass the resolved `interaction_filter_key` to `enrichAuditRow`, matching the call site in `audit-results-filters.ts:203-205`.

13. Extract a single helper `resolveInteractionLabel(scenario, taxonomy)` used by both call sites to guarantee identical output.

### Step 5 — Harden ISSUE TYPE derivation

**File:** `frontend/lib/audit-interaction-utils.ts`

14. Audit `scenarioStatusDisplayLabel` (referenced at line 4782 of `audit-results-real.tsx`) to confirm mapping table:
    ```
    WARN    -> Mistracked
    FAIL    -> Dark Data
    ORPHAN  -> Unutilized
    PASS    -> Accurate
    ```

**File:** `backend/services/advanced_analytics_audit_engine.py`

15. Confirm scenario `status` is set correctly for each scenario type before the row is committed.

### Step 6 — Replace fragile evidence markers

**File:** `backend/services/analytics_service.py` and routers

16. Return a structured `evidence` array (objects with `kind`, `value`, `source_url`) instead of a string that embeds `__METADATA_SOURCE_URL__`.

**File:** `frontend/lib/audit-interaction-utils.ts`

17. Update the evidence counter (line 478) to read the structured array directly:
    ```ts
    const evidenceCount = row.evidence?.filter(e => e.kind !== "source_url").length ?? 0;
    ```

### Step 7 — Verification

18. Re-run a test audit on `xerabank.xerago.com` and confirm in the UI:
    - DETAIL shows actual missing `ep.*` keys for the GA4 row.
    - METADATA shows `Selector: .some-class` or `Element: <real text>` for hover rows.
    - METADATA shows `Host: xerabank.xerago.com | Page: /` cleanly for page-load rows.
    - INTERACTION TYPE is identical in both render branches.

19. Add unit tests in `frontend/__tests__/audit-interaction-utils.spec.ts` covering:
    - Empty-text hover fallback path.
    - GA4 missing-params rendering with real `gap_details`.
    - Page-load host + path parsing.

20. Manually verify against the live DB:
    ```sql
    SELECT id, scenario_title, status, details, gap_details
    FROM analytics_presence_scenarios
    WHERE audit_id = <test_audit_id>
    ORDER BY id;
    ```
    Confirm `gap_details` JSON contains `missing_parameters` and `element_metadata` contains `selector`.

---

## 4. Acceptance Criteria

| Column | Expected Behavior After Fix |
|---|---|
| INTERACTION TYPE | Consistent label across all render paths; placeholder shown when taxonomy not yet loaded |
| ERROR | Parsed from `interaction_filter_key` via `parseInteractionLabel`; falls back gracefully |
| METADATA | Hover rows show `Selector: <css>` or `Element: <real text>`; page-load rows show `Host:` + `Page:` separately |
| ISSUE TYPE | Derived from `status`; verified against engine assignment |
| DETAIL | Renders actual captured evidence (missing param names, duplicate event names, multiple measurement IDs) |
| TECHNICAL FIX | Continues to render recommendation from backend |
| SELECT | Multi-select checkbox; no change |
| AUTO HEAL | Calls existing heal endpoint; no change |
| HEAL STATUS | Reflects current heal status; no change |

---

## 5. Risk and Rollback

- **Risk:** Changing the DETAIL rendering removes user-facing copy that may be referenced in screenshots or training docs.
  - **Mitigation:** Keep the old hard-coded strings under a feature flag `USE_HARDCODED_DETAIL` for one release.
- **Risk:** Persisting `selector` increases `element_metadata` payload size.
  - **Mitigation:** Truncate selector to 256 chars before storage.
- **Rollback:** Revert commits in `frontend/lib/audit-interaction-utils.ts` and `backend/services/advanced_analytics_audit_engine.py`. Frontend-only changes can be rolled back independently of backend schema if `gap_details` columns are kept backward-compatible.