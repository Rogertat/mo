# Audit Interaction Filter — Implementation Plan

## Summary

Today, stage **5. Run audit** runs every interaction check (CTA, form, scroll, search, etc.), then stage **6. Review findings** shows **all** issue rows. A coarse post-hoc filter exists (`Click`, `Form`, `Scroll`, …) but it is single-select, applied **after** the full list renders, and does not match the 14 interaction types product wants.

**What we will do**

1. Introduce a **canonical 14-type interaction taxonomy** shared by UI and backend.
2. Add an **interaction scope step before the issue list** — user picks one or more types; only matching rows are shown (default: none listed until a scope is chosen, or “All interactions” is explicit).
3. **Classify every audit row** into exactly one filter bucket using scenario id, evidence, and DOM metadata already captured during crawl.
4. **Optionally scope the audit run** (`interaction_scope` on the start-audit API) so engines not in scope are skipped — faster runs when the user only cares about forms, for example.
5. **Extend audit engines** where detection does not exist yet (phone, WhatsApp, dropdown, location, back-to-top).

**Feasibility**

| Ready to filter from existing data | Needs new / extended detection |
| --- | --- |
| Form, Scroll, Search, Hover, CTA's, Hero banner, Pop-up (partial), Logo/Home (partial), Text link (partial) | Click to phone, Click to WhatsApp, Dropdown menus, Location interaction, Click to top |

**Primary touchpoints**

| Layer | Files |
| --- | --- |
| Taxonomy + row classifier | `frontend/lib/audit-interaction-filter-taxonomy.ts` (new), extend `frontend/lib/audit-interaction-utils.ts` |
| Results filter pipeline | `frontend/lib/audit-results-filters.ts`, `frontend/components/audit-results-filters-panel.tsx` |
| Results UI gate | `frontend/components/audit-results-real.tsx` |
| Pre-audit scope UI | `frontend/components/audit-depth-dialog.tsx`, `frontend/app/audit/page.tsx` |
| Audit start API | `backend/schemas.py` (`AnalyticsPresenceAuditRequest`), `backend/routers/base_routes.py` |
| Audit engines | `backend/services/advanced_analytics_audit_engine.py`, `cta_tracking_engine.py`, `form_tracking_engine.py`, `scroll_depth_analyzer.py`, `cta_placement.py` |

---

## 1. How We Implement the Filter

### 1.1 Functional flow

```mermaid
flowchart TD
    A[User starts audit] --> B{Interaction scope set?}
    B -->|Yes| C[Pass interaction_scope in API]
    B -->|No| D[Run full audit — current behavior]
    C --> E[Engines run only in-scope checks]
    D --> E
    E --> F[Persist scenarios + interaction_filter_key]
    F --> G[Results page loads]
    G --> H[Interaction scope picker — required before list]
    H --> I[Build table rows via buildUrlGroupTableRows]
    I --> J[classifyAuditInteraction per row]
    J --> K[filterAuditTableRows — multi-select keys]
    K --> L[Show only selected interaction issues]
```

**User experience**

- **Before listing issues:** show `AuditInteractionScopePanel` (chips / multi-select for the 14 types). Issue table stays empty until at least one type is selected (or user clicks “Show all interactions”).
- **During audit (optional phase 2):** same picker appears in `AuditDepthDialog` so the crawl only runs selected checks.
- **After audit:** scope is remembered in `sessionStorage` per project (`audit_interaction_scope_{projectId}`) and applied automatically on return.

### 1.2 Technical design

#### A. Canonical taxonomy (single source of truth)

New file `frontend/lib/audit-interaction-filter-taxonomy.ts`:

```ts
export const AUDIT_INTERACTION_FILTERS = [
  { key: "popup", label: "Pop-up interaction" },
  { key: "search", label: "Search interaction" },
  { key: "click_phone", label: "Click to phone" },
  // ... all 14 keys
] as const

export type AuditInteractionFilterKey = (typeof AUDIT_INTERACTION_FILTERS)[number]["key"]
```

Mirror constants in `backend/services/audit_interaction_taxonomy.py` for API validation and engine gating.

#### B. Row classification (replaces coarse `deriveInteractionType` for filtering)

Extend `frontend/lib/audit-interaction-utils.ts`:

- Add `classifyAuditInteraction(row: AuditRowContext): AuditInteractionFilterKey`.
- Keep `deriveInteractionType()` for backward-compatible column display; filter uses the finer classifier.
- Classification order (first match wins): scenario id → evidence patterns → placement / href / tag metadata.

```ts
// audit-results-filters.ts — change single string to multi-select
export type AuditResultsRowFilters = {
  interactionTypes: AuditInteractionFilterKey[]  // was interactionType: string
  // ...existing heal/search filters unchanged
}

export function rowMatchesAuditResultsFilters(...) {
  if (filters.interactionTypes.length > 0) {
    const key = classifyAuditInteraction(row)
    if (!filters.interactionTypes.includes(key)) return false
  }
}
```

**References:** `buildUrlGroupTableRows` (`audit-results-filters.ts` L130–194), `rowMatchesAuditResultsFilters` (L251–308), `rowFilterMeta` memo (`audit-results-real.tsx` L3087–3123).

#### C. UI — scope before list

| Component | Change |
| --- | --- |
| `audit-results-filters-panel.tsx` | Replace single `Select` (L342–360) with multi-select chip group bound to `interactionTypes[]`. Show “Showing X of Y issues”. |
| `audit-results-real.tsx` | Gate `visibleUrlGroups` / row render on `interactionTypes.length > 0 \|\| showAllInteractions`. Persist scope to sessionStorage. |
| `audit-depth-dialog.tsx` (phase 2) | Optional collapsible “Interaction scope” section; pass selected keys to `onConfirm(depth, auditType, interactionScope)`. |
| `audit/page.tsx`, `audit/environments/page.tsx` | Include `interaction_scope` in audit start payload. |

#### D. Backend — persist filter key on each scenario (phase 2)

When engines emit scenario dicts, add:

```python
scenario_data["interaction_filter_key"] = classify_scenario_interaction(scenario_data)
```

Store on `AnalyticsPresenceScenarioDB` (new nullable column) or inside existing `evidence` JSON prefix `[filter:click_phone]`.

Classifier lives in `backend/services/audit_interaction_taxonomy.py`, porting the same rules as the frontend.

#### E. Backend — scoped audit run (phase 2)

Extend `AnalyticsPresenceAuditRequest` (`schemas.py` L1022):

```python
interaction_scope: Optional[List[str]] = Field(
    None,
    description="Subset of interaction filter keys; omit = run all checks",
)
```

Thread through `run_audit_background` → `ComprehensiveAuditService` → `AdvancedAnalyticsAuditEngine.audit_url()`:

| Scope key | Engine gate |
| --- | --- |
| `form` | `_run_form_tracking_analysis` |
| `scroll` | `_run_scroll_depth_analysis` |
| `search` | internal search attempt + search scenarios |
| `cta`, `hero_banner`, `text_link`, `click_phone`, … | CTA candidate loop — filter candidates by `classify_cta_element()` before click |
| `hover` | dedicated hover probe (new) |
| `popup` | reuse popup detection path in CTA click |

**References:** engine orchestration in `advanced_analytics_audit_engine.py` (form L875, scroll L677/L885, CTA candidate loop L2161–2326).

#### F. Auto-heal alignment

`collectIssueTypesFromHealContext` (`audit-heal-scenario-registry.ts` L243) and `AUDIT_ISSUE_TYPE_TO_METRIC_PATTERNS` (`audit-to-goal-mapping.ts` L33) map heal deploy to coarse types. Add mapping `AuditInteractionFilterKey → heal issue types` so filtered heal selection still scopes deploy correctly.

#### G. Tests

| File | Coverage |
| --- | --- |
| `frontend/tests/lib/audit-interaction-filter.test.ts` | All 14 keys × representative scenario rows |
| `frontend/tests/lib/audit-results-filters.test.ts` | Multi-select filter, empty scope gate |
| `backend/tests/test_audit_interaction_taxonomy.py` | Parity with frontend classifier |

---

## 2. Implementation Plan by Interaction Type

Each subsection: **functional** (what the user sees) → **technical** (how we detect + filter) → **code references** → **work items**.

---

### 2.1 Pop-up interaction

**Functional**  
User selects “Pop-up interaction” and sees only issues where a click opened a modal, dialog, or new tab/popup without proper tracking.

**Technical**  
- **Today:** `popup_detected` on CTA worker results (`cta_tracking_engine.py` L38, L713–774); `cta_popup_events` in audit summary (`advanced_analytics_audit_engine.py` L1004); popup-after-click flag in GTM CTA loop (L2335, L2682).
- **Classifier:** `interaction_filter_key = "popup"` when evidence contains `popup_detected: true`, `Popup events:`, or `saw_popup_after_click`.
- **Gap:** popup is a **modifier** on a CTA row, not its own scenario — classifier must inspect per-CTA evidence lines inside `button_click_tracking` aggregate rows.
- **Engine (optional):** tag each CTA sub-result in evidence as `Interaction: Pop-up`.

**Work items**  
1. Parse popup flag in `classifyAuditInteraction`.  
2. Split aggregate CTA rows into per-CTA filterable sub-rows (or filter at evidence-line level).  
3. Add unit tests with evidence strings from `cta_tracking_engine.py` L1772–1805.

---

### 2.2 Search interaction

**Functional**  
Only internal site search tracking issues (search with/without results, result clicks).

**Technical**  
- **Today:** `SEARCH_SCENARIO_RE` → `deriveInteractionType` returns `"Search"` (`audit-interaction-utils.ts` L53, L203). AEP: `_try_internal_search`, scenario `aep_internal_search_classified` (`aep_websdk_audit_engine.py` L287, L1646). Category `Internal Search Audit` (`audit_issue_counting.py` L56–65).
- **Classifier:** `key = "search"` when `scenario_id` or title matches `/search|internal_search/i`.
- **Scope gate:** skip `_try_internal_search` when `"search" not in interaction_scope`.

**Work items**  
1. Map existing search scenarios to `search` key.  
2. Add GTM-specific search scenario ids if missing from comprehensive validator (`comprehensive_category_validator.py` L1297).  
3. Wire scope gate in AEP + Launch engines.

---

### 2.3 Click to phone

**Functional**  
Issues for `tel:` links (click-to-call) not firing analytics.

**Technical**  
- **Today:** `tel:` links are **excluded** from CTA audits (`advanced_analytics_audit_engine.py` L571, L1883; `cta_tracking_engine.py` L1295). No scenarios produced.
- **Classifier:** no rows today → filter returns empty until engine work ships.
- **Engine (new):** in CTA discovery, add `tel:` candidate bucket: locate `a[href^="tel:"]`, click, assert GA4/AEP/AA beacon. Emit `scenario_id: "click_to_phone_tracking"`.

**Work items**  
1. `classify_cta_href(href)` → `"click_phone"` for `tel:`.  
2. New probe in `advanced_analytics_audit_engine.py` CTA section (parallel to main CTA loop).  
3. Define Goals metric patterns in `audit-to-goal-mapping.ts` (e.g. `"click to call"`).  
4. Tests with mock `tel:` anchors.

---

### 2.4 Dropdown menus

**Functional**  
Issues when opening a nav/menu dropdown does not fire tracking.

**Technical**  
- **Today:** dropdown/mega-menu elements are skipped as noise (`cta_tracking_engine.py` L144 `dropdown-menu`). No positive detection.
- **Engine (new):** detect `[aria-expanded]`, `.dropdown-toggle`, `<select>`, menu buttons; simulate open + optional item click; check beacons.
- **Classifier:** `key = "dropdown"` from `scenario_id: "dropdown_menu_tracking"` or evidence `Interaction: Dropdown`.

**Work items**  
1. New `dropdown_interaction_probe` module (Playwright).  
2. Scenario generator in `advanced_analytics_audit_engine.py`.  
3. Frontend classifier + filter chip.  
4. Remove blanket skip for dropdown selectors when scope includes `dropdown`.

---

### 2.5 Logo / Home interaction

**Functional**  
Header logo or “Home” nav link clicks not tracked.

**Technical**  
- **Today:** first-page nav allows `home` text (`advanced_analytics_audit_engine.py` L2190–2200); placement `header_nav` (`cta_placement.py` L36–42). Rows land in generic `button_click_tracking` with `Placement: "Header CTA"`.
- **Classifier:** `key = "logo_home"` when `placement === "header_nav"` AND (`text` matches `/home|logo/i` OR `href` is `/` or site root).
- **No new engine** for phase 1 — filter existing CTA evidence.

**Work items**  
1. Ensure evidence always includes `Placement:` (`advanced_analytics_audit_engine.py` L2439–2442).  
2. Implement `isLogoHomeCta(evidence)` in taxonomy classifier.  
3. Tests with header placement strings from `cta_placement.py` L90–98.

---

### 2.6 Click to WhatsApp

**Functional**  
`wa.me`, `api.whatsapp.com`, or `whatsapp://` links not tracked.

**Technical**  
- **Today:** not detected; likely skipped as external link or low-score CTA.
- **Engine (new):** same pattern as click-to-phone — dedicated `whatsapp` href probe.
- **Classifier:** `href` matches `/whatsapp|wa\.me/i` → `"click_whatsapp"`.

**Work items**  
1. Href classifier shared helper in `cta_placement.py` or new `cta_link_kind.py`.  
2. Probe + scenario `click_to_whatsapp_tracking`.  
3. Metric pattern in `audit-to-goal-mapping.ts`.

---

### 2.7 Form interaction

**Functional**  
Form load, start, submit, error, abandon — all form-related tracking gaps.

**Technical**  
- **Today:** `form_tracking_engine.py` via `_run_form_tracking_analysis` (`advanced_analytics_audit_engine.py` L4954); scenarios `form_tracking_*`; `FORM_SCENARIO_RE` (`audit-interaction-utils.ts` L50, L200).
- **Classifier:** `key = "form"` — existing logic, rename bucket key only.
- **Scope gate:** skip form engine when `"form" not in scope`.

**Work items**  
1. Map all `form_tracking_*` ids in taxonomy.  
2. Wire scope gate.  
3. Confirm `scenarioToIssueTypes` returns `["Form"]` (`audit-heal-scenario-ids.ts` L238).

---

### 2.8 Text link interaction

**Functional**  
In-content text links (not primary CTAs) missing campaign / link tracking.

**Technical**  
- **Today:** falls under generic `Click` / `button_click_tracking`; internal campaign scenarios use `INTERNAL_CAMPAIGN_RE` (`audit-interaction-utils.ts` L54, L205).
- **Classifier:** `key = "text_link"` when `tag === "a"`, not `tel:`/whatsapp, not hero/header CTA placement, not button role — evidence `Target Element: <a ...>`.
- **Engine:** optionally tag CTA candidates with `link_kind: "text_link"` in `_element_facts`.

**Work items**  
1. Sub-classify CTA candidates in engine (L2170–2267).  
2. Classifier prefers `text_link` over generic `cta` when tag is anchor and placement is `body`/`card_listing`.  
3. Map to heal type `"Button / CTA"` or new `"Text link"` in `AUDIT_ISSUE_TYPE_TO_METRIC_PATTERNS`.

---

### 2.9 Hero banner interaction

**Functional**  
Clicks on hero / banner / carousel promos not tracked.

**Technical**  
- **Today:** `read_cta_placement` → `hero_banner` (`cta_placement.py` L52–84); static scenario in validators (`comprehensive_category_validator.py` L1223). Evidence: `Placement: "Hero / Banner CTA"`.
- **Classifier:** `placement === "hero_banner"` OR `carousel` with hero context → `"hero_banner"`.
- **No new engine** for phase 1.

**Work items**  
1. Classifier reads `Placement:` from evidence (`parsePlacement` in `audit-interaction-utils.ts` L248–257).  
2. Include carousel slides in hero bucket when in upper viewport.  
3. Tests using placement labels L90–98.

---

### 2.10 Hover

**Functional**  
Hover interactions (menus, cards) not tracked.

**Technical**  
- **Today:** `deriveInteractionType` returns `"Hover"` for `gtm_hover_tracking` (test `audit-interaction-utils.test.ts` L207). Limited engine coverage — `analytics_service.py` L463 has `.hover()` but not systematic audit scenario.
- **Classifier:** `scenario_id` matches `/hover/i` → `"hover"`.
- **Engine (extend):** add hover probe on top N nav/card elements; emit `gtm_hover_tracking` / `hover_tracking` scenarios.

**Work items**  
1. Map existing hover scenario ids.  
2. Add hover pass in `advanced_analytics_audit_engine.py` (scope-gated).  
3. Listen for GA4 `hover` / custom events post-hover.

---

### 2.11 Scroll

**Functional**  
Scroll depth milestones not observed in analytics payloads.

**Technical**  
- **Today:** `scroll_depth_analyzer.run_scroll_depth_analysis`; scenario `scroll_depth_tracking` (`advanced_analytics_audit_engine.py` L4679–4818); `SCROLL_SCENARIO_RE` (`audit-interaction-utils.ts` L51).
- **Classifier:** `key = "scroll"` — direct scenario id match.
- **Scope gate:** skip `_run_scroll_depth_analysis` when `"scroll" not in scope`.

**Work items**  
1. Taxonomy mapping (trivial).  
2. Scope gate in engine.  
3. Ensure scroll rows are not hidden by Johari `INFO` filter before interaction filter runs.

---

### 2.12 CTA's

**Functional**  
Primary call-to-action buttons (book, contact, apply) missing click tracking.

**Technical**  
- **Today:** main CTA loop (`advanced_analytics_audit_engine.py` L2161–2864); scenarios `button_click_tracking`, `gtm_cta_*`, `aep_button_click_tracking` (`audit-heal-scenario-ids.ts` L12–14).
- **Classifier:** `key = "cta"` when CTA scenario id AND NOT classified as phone/whatsapp/logo_home/hero/text_link/popup.
- **This is the default bucket** for scored button clicks.

**Work items**  
1. Define exclusion rules so specialized types win over generic `cta`.  
2. Keep heal mapping to `"Button / CTA"`.

---

### 2.13 Location interaction

**Functional**  
Branch locator, store finder, map, or “near me” interactions not tracked.

**Technical**  
- **Today:** **no dedicated detection** in repo (grep shows no location-interaction scenarios).
- **Engine (new):** detect links/buttons matching `/locat|branch|store|near me|find us|atm|directions/i` in text, `href`, or `aria-label`; click; verify beacon.
- **Classifier:** `scenario_id: "location_interaction_tracking"` or text/href heuristics on CTA evidence.

**Work items**  
1. Product definition: confirm patterns (bank branch vs geo API).  
2. New probe module + scenario.  
3. Define Goals metrics for location KPIs.  
4. Classifier + filter chip.

---

### 2.14 Click to top

**Functional**  
“Back to top” / scroll-to-top control not tracked.

**Technical**  
- **Today:** **not audited**; `quick_analytics_scan_service.py` L572 only scrolls to top internally.
- **Engine (new):** detect `[href="#top"]`, `.back-to-top`, `aria-label` matching `/back to top|scroll to top/i`; click; check event.
- **Classifier:** `key = "click_to_top"`.

**Work items**  
1. DOM selector list + probe.  
2. Scenario `click_to_top_tracking`.  
3. Classifier + tests.

---

## 3. Phased Delivery

| Phase | Scope | Outcome |
| --- | --- | --- |
| **P1 — Filter UX + taxonomy** | Taxonomy file, `classifyAuditInteraction`, multi-select UI, gate list until scope chosen, sessionStorage | Users see only chosen interaction issues from **existing** audit data |
| **P2 — Backend tags + API scope** | `interaction_filter_key` on scenarios, `interaction_scope` on audit request, engine gating for form/scroll/search | Faster audits; stable filter keys in DB |
| **P3 — New probes** | Phone, WhatsApp, dropdown, location, click-to-top, systematic hover | All 14 types produce real scenarios |

**P1 files to change**

1. `frontend/lib/audit-interaction-filter-taxonomy.ts` — new  
2. `frontend/lib/audit-interaction-utils.ts` — `classifyAuditInteraction`  
3. `frontend/lib/audit-results-filters.ts` — multi-select + gate helper `isInteractionScopeBlockingDisplay`  
4. `frontend/components/audit-results-filters-panel.tsx` — chip multi-select  
5. `frontend/components/audit-results-real.tsx` — scope gate before render  
6. `frontend/tests/lib/audit-interaction-filter.test.ts` — new  

**P2 files to change**

1. `backend/schemas.py`, `backend/routers/base_routes.py`  
2. `backend/services/audit_interaction_taxonomy.py` — new  
3. `backend/services/comprehensive_audit_service.py`, `advanced_analytics_audit_engine.py`  
4. `frontend/app/audit/page.tsx`, `audit-depth-dialog.tsx`  

**P3 files to change**

1. `backend/services/interaction_probes/` — new modules per gap type  
2. `advanced_analytics_audit_engine.py` — orchestrate probes  
3. `frontend/lib/constants/audit-to-goal-mapping.ts` — heal metric patterns  

---

## 4. Risk Notes

- **Aggregate CTA rows:** one `button_click_tracking` row can contain many CTAs — filtering by interaction type may require **sub-row expansion** or line-level filtering in evidence.  
- **Classifier drift:** frontend-only rules must stay in sync with backend; share JSON rule pack or dual tests.  
- **Empty states:** phone/WhatsApp/location/top types show zero rows until P3 — UI should show “No issues for this interaction type” vs “Not yet supported” based on `supportedInteractionKeys` from API version.  
- **Johari filter interaction:** apply interaction scope **after** Johari status filter (`iterationMatchesJohariFilter` in `audit-results-filters.ts` L106) so counts stay consistent.

---

## 5. Acceptance Criteria

1. User can select one or more of the 14 interaction types **before** the issue table renders.  
2. With scope `[form, scroll]`, only form and scroll rows appear across all URLs.  
3. Filter persists when navigating away and back to the same audit session.  
4. Auto-heal “Select all” respects the active interaction scope.  
5. Classifier unit tests cover ≥2 fixture rows per type (or explicit “unsupported until P3” stub).  
6. (P2) Audit started with `interaction_scope: ["form"]` does not run scroll/CTA engines.  
7. (P3) Each net-new type produces at least one scenario on a reference fixture page.
