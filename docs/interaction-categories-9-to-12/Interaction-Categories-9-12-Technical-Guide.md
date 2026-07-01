# Interaction Categories 9–12 — Technical Guide (Batch 2)

**Version:** 1.0.0  
**Date:** 2026-07-01  
**Audience:** Backend, frontend, and QA engineers  
**Companion:** [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) (categories 1–4) · [interaction-categories-5-to-8/Interaction-Categories-5-8-Technical-Guide.md](./interaction-categories-5-to-8/Interaction-Categories-5-8-Technical-Guide.md) (Batch 1)

**Scope of this document.** This is **Batch 2** of the technical breakdown for interaction categories **9–12** that exist in `backend/data/audit_interaction_registry.json` but are not covered in the categories 1–4 guide. This batch covers:

| # | Category | Subtype keys | Engine gate(s) |
|---|----------|--------------|----------------|
| 9 | Media Interactions | `hero_banner`, `carousel_slider`, `video_play_pause`, `image_zoom`, `lightbox_interaction`, `gallery_interaction` | `cta_tracking` (`hero_banner`), `hero_media_probe` (rest) |
| 10 | Feedback Interactions | `loading_indicators`, `progress_bars`, `success_messages`, `error_messages`, `toast_notifications`, `confirmation_dialogs` | `feedback_probe` |
| 11 | Authentication Interactions | `login`, `signup`, `password_toggle`, `otp_verification`, `forgot_password`, `social_login` | `auth_probe` |
| 12 | Gesture Interactions | `swipe`, `drag_and_drop`, `pinch_zoom`, `pull_to_refresh`, `long_press` | `gesture_probe` |

> Note on sort order vs numbering: the registry sorts categories with `page_lifecycle` first (sort_order 0) and categories 1–4 next; the higher-numbered categories in *this* guide continue the numbering where Batch 1 left off (5–8). Internally, registry sort orders are: page_lifecycle=0, click=1, hover=2, scroll=3, input=4, selection=5, popup_overlay=6, navigation=7, gesture=8, media=9, feedback=10, authentication=11.

Batch 2 probes are **live** for categories 9–12 (except `hero_banner`, which remains on the CTA heavy sweep). Discovery collectors for these categories are still **planned** — probes fall back to DOM locator sweeps at audit time.

---

## 1. Purpose and scope of batch 2

This guide documents **how the system would discover, classify, and audit** interactions in taxonomy categories 9–12, with emphasis on the **crawling logic** at two levels:

- **Category-level crawl** — the orchestration that decides whether a category runs at all for a given audit session, and how it is scheduled relative to other categories inside the per-URL diagnosis pipeline.
- **Sub-category-level crawl** — the per-subtype DOM walk, interaction simulation, and beacon capture inside each category.
- **Technical implementation** — module layout, function signatures, scope gating, and Playwright usage for the **planned** probes that need to ship to make these categories runnable.

> The same convention used in earlier guides applies: a subtype is **Live** if its registry `engine_gate` is not `"planned"` AND a corresponding probe or engine module is wired in `audit_interaction_scope.py`. Subtypes marked **`engine_gate: "planned"`** appear in the registry, capability flags, and frontend taxonomy admin, but no probe or engine runs them today (the row emits no `scenario_results`).

---

## 2. Architecture overview (categories 9–12)

Categories 9–12 re-use the same **three-stage architecture** as categories 1–8 (URL crawl → per-URL diagnosis → prescriptive compare) and the same **five-plane model** (Configuration → Discovery → Prescription → Diagnosis → Remediation).

```text
┌─────────────────────────────────────────────────────────────────────────┐
│  STAGE 1: URL CRAWL → urls_to_process[]                                 │
│  STAGE 2: PER-URL DIAGNOSIS in Playwright                               │
│       ├─ page_load (infrastructure_audit)         ← always               │
│       ├─ interaction discovery (if discovery_mode ≠ off)               │
│       ├─ CTA engine (heavy path: button, hero_banner, popup, …)         │
│       │           ← only live engine for batch 2 (hero_banner)          │
│       ├─ form_tracking engine (engine_gate: form_tracking)             │
│       ├─ scroll_depth analyzer (engine_gate: scroll_depth)             │
│       └─ interaction_probes/runner.run_interaction_probes()            │
│            (no batch-2 probes are wired today)                          │
└─────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Live engines today (batch 2)

| Subtype | Path | Module | Status |
|---------|------|--------|--------|
| `hero_banner` | CTA heavy | `cta_tracking_engine.py` + `cta_placement.py` | **Live** |

Everything else in this batch is **planned**. Hero banner is **already covered** in the click category documents at §6.2 (placement detection inside the CTA sweep).

### 2.2 Planned probes pattern

When batch-2 probes ship, they would follow the established pattern in `interaction_probes/`:

```text
backend/services/interaction_probes/
    hero_media_probe.py         ← added later for carousel/video/image/lightbox/gallery
    gesture_probe.py            ← swipe, drag, pinch, pull-to-refresh, long-press
    feedback_probe.py           ← loading, progress, success, error, toast, confirm
    auth_probe.py               ← login, signup, password toggle, OTP, forgot, social
    runner.py                   ← extended with new GATE_* branches
```

These would each implement the `evaluate_probe_interaction(...)` contract so they participate in the prescriptive compare path the same way `internal_search_probe.py`, `dropdown_probe.py`, and `location_probe.py` already do (see Batch 1 §10.5).

---

## 3. Category-level crawl logic (categories 9–12)

The category-level crawl answers **"does this category run for this audit session?"** in three steps:

1. **Capability layer** (`audit_diagnosis_capabilities.py`) — drops rows whose `engine_gate` is `"planned"`.
2. **Scope layer** (`audit_interaction_scope.py`) — keeps only keys the user picked.
3. **Engine layer** — only subtypes with a wired engine or probe actually run.

### 3.1 Category-level execution flow

```mermaid
flowchart TD
    REQ([Audit request: interaction_scope, audit_type, discovery_mode]) --> CAP{get_diagnosis_capabilities}
    CAP -->|supported keys| VAL{validate_interaction_scope_for_audit_type}
    VAL --> ERR([ValueError unknown or unsupported])
    VAL --> RUN{InteractionScopeRunner.engine_gates_for_scope}
    RUN --> CAT9{... media?}
    RUN --> CAT10{... feedback?}
    RUN --> CAT11{... authentication?}
    RUN --> CAT12{... gesture?}
    CAT9 -- yes --> HB{hero_banner key in scope?}
    HB -- yes --> CTAE[cta_tracking_engine heavy sweep, hero_banner branch]
    HB -- no hero_banner --> CM{carousel_slider / video / image_zoom / lightbox / gallery?}
    CM -- any --> PLANNED_M[Planned — no engine runs; capability marks unsupported]
    CAT10 -- any --> PLANNED_F[Planned — no engine runs]
    CAT11 -- any --> PLANNED_A[Planned — no engine runs]
    CAT12 -- any --> PLANNED_G[Planned — no engine runs]
    CTAE --> OUT([scenario_results])
    PLANNED_M --> OUT
    PLANNED_F --> OUT
    PLANNED_A --> OUT
    PLANNED_G --> OUT
```

### 3.2 Capability layer logic (categories 9–12)

`audit_diagnosis_capabilities.py` reads registry rows and drops any whose `engine_gate` is `"planned"`. Because every batch-2 row other than `hero_banner` is `"planned"`:

- The capabilities response includes `hero_banner` (and only `hero_banner`) for batch 2.
- `carousel_slider`, `video_play_pause`, `image_zoom`, `lightbox_interaction`, `gallery_interaction`, `loading_indicators`, `progress_bars`, `success_messages`, `error_messages`, `toast_notifications`, `confirmation_dialogs`, `login`, `signup`, `password_toggle`, `otp_verification`, `forgot_password`, `social_login`, `swipe`, `drag_and_drop`, `pinch_zoom`, `pull_to_refresh`, `long_press` are all marked **unsupported** for every platform.

This is why the per-audit pipeline **never schedules** any of these categories today — they appear in the picker and taxonomy admin, but selecting them yields no scenarios, no logs, and no heal issues.

### 3.3 Scope layer logic (categories 9–12)

`InteractionScopeRunner.engine_gates_for_scope(interaction_scope, session)` produces a set of gates:

```python
key_to_gate = _filter_key_to_gate(session)   # subtype → gate lookup; "planned" rows excluded
gates = set()
for key in interaction_scope:
    gate = key_to_gate.get(key)
    if gate:
        gates.add(gate)
return gates
```

For batch-2 categories:

- `hero_banner` → gate `cta_tracking` → falls under `full_cta_tracking_enabled(runner, audit_logger)` (see Batch 1 / categories 1–4 guide).
- All other batch-2 keys → no gate → not added to the set → no engine runs.

### 3.4 Category-level scheduling inside per-URL pipeline

Same pipeline as Batch 1 (no change to scheduling — the planned batch-2 categories are no-ops today):

```text
1. page_load                   (always — GATE_INFRASTRUCTURE)
2. discovery_mode inventory    (if not off)
3. cta_tracking heavy sweep    (GATE_CTA_TRACKING)  ← hero_banner executed here
4. form_tracking engine        (GATE_FORM_TRACKING)
5. scroll_depth analyzer       (GATE_SCROLL_DEPTH)
6. interaction_probes/runner   (interaction_probes_enabled)
7. validate, score, prescriptive compare
8. emit scenario_results for this URL
```

When future `hero_media_probe`, `gesture_probe`, `feedback_probe`, `auth_probe` ship, they would be added as branches inside `interaction_probes/runner.py`, gated by new `GATE_*` constants in `audit_interaction_scope.py`.

---

## 4. Sub-category-level crawl logic (batch 2)

### 4.1 Category 9 — Media

#### 4.1.1 Subtype inventory (registry)

| Subtype key | Label | Engine gate | Profile | Status |
|-------------|-------|-------------|---------|--------|
| `hero_banner` | Hero banner interaction | `cta_tracking` | `heavy` | **Live** |
| `carousel_slider` | Carousel/slider | `planned` | `planned` | **Planned** |
| `video_play_pause` | Video play/pause | `planned` | `planned` | **Planned** |
| `image_zoom` | Image zoom | `planned` | `planned` | **Planned** |
| `lightbox_interaction` | Lightbox interaction | `planned` | `planned` | **Planned** |
| `gallery_interaction` | Gallery interaction | `planned` | `planned` | **Planned** |

#### 4.1.2 Category-level crawl logic (media)

Live subtype `hero_banner` is **not** a separate engine — it is a **placement label** computed inside the heavy CTA sweep via `cta_placement.py`.

```text
hero_banner  ─→ CTA engine places the click + read_cta_placement() returns 'hero_banner'
              ─→ placement_filter_key mapping routes to interaction_filter_key='hero_banner'
carousel     ─→ planned (no engine today)
video/zoom/lightbox/gallery ─→ planned
```

When the user scopes to any planned media key (`carousel_slider`, `video_play_pause`, etc.), the scope layer drops the gate lookup (engine_gate is `"planned"`), and **no engine runs**. The category-level crawl ends without scheduling any media-specific work for these.

#### 4.1.3 Sub-category-level crawl: `hero_banner` (live)

**Files:** `backend/services/cta_tracking_engine.py` + `backend/services/cta_placement.py`

**Registration in mappings (registry lines 1131–1137):**

```json
{
  "mapping_kind": "placement_filter_key",
  "source_key": "hero_banner",
  "target_key": "hero_banner"
}
```

**Sub-category-level crawl flow (live path):**

```mermaid
flowchart LR
    A[CTA engine worker] --> B[Find candidate clickable]
    B --> C[read_cta_placement element → placement_id]
    C --> D{placement_id matches hero_banner pattern?}
    D -- yes --> E[interaction_filter_key = hero_banner]
    D -- no --> F{other placement?}
    F -- carousel --> G[carousel_slider]
    F -- card_listing --> H[card_click]
    F -- header_nav --> I[logo_home]
    F -- footer / sidebar / sticky_bar / body --> J[button_click or text_link]
    E --> K[Click element in dedicated Playwright worker]
    K --> L[Capture beacons or /ee payloads]
    L --> M[emit WorkerResult]
```

**Placement detection details (`cta_placement.py`):**

`CTA_PLACEMENT_JS` walks up to 12 DOM ancestors, concatenating `tag + class + id + aria-label` into a single **blob string**. It returns one of seven `placement_id` values:

- `carousel`
- `footer`
- `header_nav`
- `sidebar`
- `card_listing`
- `hero_banner`
- `sticky_bar`
- `body` (fallback)

The blob is matched against token regexes:

```js
/\b(hero|banner|jumbotron|masthead|promo|cta-section|call-to-action|above-fold|splash)\b/
→ hero_banner
```

After token match, the script falls back to **viewport-relative heuristics**:

- Top half of viewport (`rect.top < vh * 0.5`) AND inside an `<h1>`/`<h2>` section → `hero_banner`.
- Element at viewport top above 72px with `position: fixed` or `sticky` → `header_nav`.

**Audit capture:**

When the placement evaluates to `hero_banner`, the CTA engine worker:

1. Reloads the page in a dedicated Playwright Chromium worker (separate from the shared audit browser).
2. Clicks the hero CTA element.
3. Captures `/b/ss/`, `/g/collect`, or `/ee` payloads during the click window.
4. Records the placement_id and resolves `interaction_filter_key='hero_banner'` via `resolve_filter_key()`.

**Why `hero_banner` is wired into the click category already (cross-reference):**

The CTA engine runs the same worker whether the user clicks a header CTA, a footer link, or a hero CTA. The media category coverage is "free" in the heavy path — adding `hero_banner` scenarios requires no extra crawl.

#### 4.1.4 Planned media subtypes (future crawl patterns)

| Subtype | Detection idea | Audit idea |
|---------|----------------|------------|
| `carousel_slider` | `[data-swiper-slide-index]`, `.slick-slide`, `[data-slick-index]`, `[class*="slide"]`; carousel root `.swiper`, `.slick-slider`, `[class*="carousel"]` | Click next/prev button, observe slide change event, capture beacons during slide transition |
| `video_play_pause` | `<video>`, `<iframe>` with YouTube/Vimeo, `.video-player` | `page.evaluate("video.play()")` + listen to `play`/`pause` events + capture beacons |
| `image_zoom` | `[class*="zoom"]`, `.zoom-on-hover` (not hover subtype; click-triggered), `pinch-zoom` library | Click zoom button + verify transform scale + capture event |
| `lightbox_interaction` | `.lightbox`, `[data-lightbox]`, `featherlight`, `photoswipe` | Click trigger + assert overlay visible + click close + capture event |
| `gallery_interaction` | `.gallery`, `[data-gallery]`, `masonry` | Click thumbnail + assert lightbox / modal opens (overlaps `lightbox_interaction`) |

These would share the proposed `hero_media_probe.py` module under `interaction_probes/` and inherit the `evaluate_probe_interaction()` evaluator.

---

### 4.2 Category 10 — Feedback Interactions

#### 4.2.1 Subtype inventory (registry)

| Subtype key | Label | Engine gate | Profile | Status |
|-------------|-------|-------------|---------|--------|
| `loading_indicators` | Loading indicators | `planned` | `planned` | **Planned** |
| `progress_bars` | Progress bars | `planned` | `planned` | **Planned** |
| `success_messages` | Success messages | `planned` | `planned` | **Planned** |
| `error_messages` | Error messages | `planned` | `planned` | **Planned** |
| `toast_notifications` | Toast notifications | `planned` | `planned` | **Planned** |
| `confirmation_dialogs` | Confirmation dialogs | `planned` | `planned` | **Planned** |

#### 4.2.2 Category-level crawl logic (feedback)

All subtypes are planned. `InteractionScopeRunner` skips every batch-10 gate. The category-level crawl today is a **no-op** for every subtype.

```text
User selects a feedback key in scope
  → interaction_scope contains "success_messages", "toast_notifications", etc.
  → engine_gates_for_scope returns gates=set()  (no real gate)
  → capability returns supported_keys excludes them
  → no engine runs
```

> Note: some feedback signals are **incidentally captured** by other engines. Toast notifications that appear after a CTA click are observed inside the CTA engine's `WorkerResult` and recorded via scenario evidence, but they are not emitted as separate `feedback_*` scenarios.

#### 4.2.3 Sub-category-level crawl: planned patterns

| Subtype | Detection idea | Audit idea |
|---------|----------------|------------|
| `loading_indicators` | `.spinner`, `.loader`, `[aria-busy=true]`, skeleton placeholders | Trigger an action that causes a load → wait for spinner to appear → assert it disappears within N seconds → capture beacons fired during/after |
| `progress_bars` | `<progress>`, `[role=progressbar]`, `.progress-bar` | Trigger upload or multi-step action → assert value changes → capture event |
| `success_messages` | `.alert-success`, `[role=status]`, `.toast-success` | Trigger success state (e.g., valid form submit) → wait for success message → capture event |
| `error_messages` | `.alert-error`, `.alert-danger`, `[role=alert]`, `.error-message` | Trigger error state (invalid input) → wait for error → capture event |
| `toast_notifications` | `.toast`, `.notification`, `[role=status][aria-live]` | Trigger action → wait for toast → assert auto-dismiss or persistent → capture event |
| `confirmation_dialogs` | `[role=alertdialog]`, `.confirm`, "Are you sure?" patterns | Trigger destructive action (delete/cancel) → wait for dialog → click confirm/cancel → capture event |

When shipped, these become a single `feedback_probe.py` module that walks the union of feedback selectors, attempts to trigger each UI, and emits `feedback_*_tracking` scenarios.

---

### 4.3 Category 11 — Authentication Interactions

#### 4.3.1 Subtype inventory (registry)

| Subtype key | Label | Engine gate | Profile | Status |
|-------------|-------|-------------|---------|--------|
| `login` | Login | `planned` | `planned` | **Planned** |
| `signup` | Signup | `planned` | `planned` | **Planned** |
| `password_toggle` | Password toggle | `planned` | `planned` | **Planned** |
| `otp_verification` | OTP verification | `planned` | `planned` | **Planned** |
| `forgot_password` | Forgot password | `planned` | `planned` | **Planned** |
| `social_login` | Social login | `planned` | `planned` | **Planned** |

#### 4.3.2 Category-level crawl logic (authentication)

All subtypes are planned. Today, form-shaped authentication (`login`, `signup`, `forgot_password`) is **already audited** indirectly by `form_tracking_engine.py` — when a `<form>` matches an auth shape (e.g., username + password field), `form_tracking_engine` audits it as `interaction_filter_key='form'` (because the registry's `scenario_filter_key_prefix` rule maps any `form_tracking_*` scenario ID to `form`).

This means:

- The registry has dedicated rows for `login`, `signup`, etc., but the **audit engine treats them as `form`**.
- A future `auth_probe.py` would re-classify auth-shaped forms into the `login` / `signup` keys.
- Until that probe ships, **auth shapes are detected and audited as `form` scenarios**, not as `login` scenarios.

#### 4.3.3 Sub-category-level crawl: planned patterns

| Subtype | Detection idea | Audit idea |
|---------|----------------|------------|
| `login` | `<input type="password">` + `<input type="email"|"text">` + submit | Fill credentials + submit + assert redirect + capture login event |
| `signup` | Multi-step or single-step form with name/email/password fields | Fill registration fields + submit + capture signup event |
| `password_toggle` | `[aria-label*="show password" i]`, `.password-toggle`, `<button>` next to password input | Click toggle + assert input type changes between `password` and `text` + capture event |
| `otp_verification` | `<input>` × 6 fields (one OTP digit each), or single masked `<input>` | Type sample digits + capture verification event (without bypassing real OTP) |
| `forgot_password` | "Forgot password" link/button, often in `<form>` context | Click forgot-password link + assert email-entry field appears + capture event |
| `social_login` | Buttons with `aria-label*="Continue with Google"`, Facebook/Apple icons | Click social button + assert OAuth popup appears + capture event (do not complete OAuth) |

`auth_probe.py` would also wire two new gate constants in `audit_interaction_scope.py`:

```python
GATE_AUTH_PROBE = "auth_probe"
ALL_INTERACTION_GATES.add(GATE_AUTH_PROBE)
```

And in `interaction_probes/runner.py`, the dispatch would add an `_auth_task()` block.

---

### 4.4 Category 12 — Gesture Interactions

#### 4.4.1 Subtype inventory (registry)

| Subtype key | Label | Engine gate | Profile | Status |
|-------------|-------|-------------|---------|--------|
| `swipe` | Swipe | `planned` | `planned` | **Planned** |
| `drag_and_drop` | Drag and drop | `planned` | `planned` | **Planned** |
| `pinch_zoom` | Pinch zoom | `planned` | `planned` | **Planned** |
| `pull_to_refresh` | Pull to refresh | `planned` | `planned` | **Planned** |
| `long_press` | Long press | `planned` | `planned` | **Planned** |

#### 4.4.2 Category-level crawl logic (gesture)

All subtypes are planned. The category-level crawl is a **no-op** for every subtype.

#### 4.4.3 Sub-category-level crawl: planned patterns

> **Why gestures are the hardest planned category.** Gestures require either a touch-capable device emulation or low-level `dispatchEvent` for mouse-based simulation. Playwright supports `page.touchscreen.tap()`, but `swipe`/`pinch`/`long-press`/`pull-to-refresh` typically require `page.evaluate()` to dispatch `touchstart` / `touchmove` / `touchend` events with `touches` data.

| Subtype | Detection idea | Audit idea |
|---------|----------------|------------|
| `swipe` | Carousel/gallery containers, horizontal scroll on mobile | `page.evaluate(...)` to dispatch `touchstart` → `touchmove` (Δx) → `touchend`, then capture beacons during the swipe |
| `drag_and_drop` | Items with `draggable=true`, SortableJS / react-dnd handles | `page.mouse.move()` + `mouse.down()` + `mouse.move(steps=N)` + `mouse.up()` for HTML5 DnD; or `page.evaluate(...)` dispatching `dragstart`/`drop` |
| `pinch_zoom` | Map widgets, image viewers with touch listeners | `page.evaluate(...)` dispatching two-finger `touchstart` → `touchmove` (Δdistance) → `touchend` |
| `pull_to_refresh` | Lists with negative scroll, custom pull handlers | `page.evaluate(...)` dispatching drag-down `touchmove` past threshold → `touchend`; capture refresh event |
| `long_press` | Long-press triggers (`touchstart` + `setTimeout`) | `page.evaluate(...)` dispatching `touchstart` + holding 800ms before `touchend`; capture event |

These would share a `gesture_probe.py` module and a new `GATE_GESTURE_PROBE` constant in `audit_interaction_scope.py`.

---

## 5. Sub-category-level crawl: live `hero_banner` (extended detail)

Because `hero_banner` is the only batch-2 subtype wired today, this section expands on the technical implementation details of its crawl.

### 5.1 Worker topology in `cta_tracking_engine.py`

```text
run_parallel_analysis(url, scope_runner)
    ├─ worker 1 (own Playwright Chromium)
    │    ├─ reload page
    │    ├─ find buttons + links
    │    ├─ for each visible candidate:
    │    │    ├─ read_cta_placement(element) → placement_id
    │    │    ├─ resolve_filter_key(metadata) → interaction_filter_key
    │    │    ├─ click
    │    │    └─ capture /b/ss/, /g/collect, /ee payloads during click window
    │    └─ return worker_results
    └─ worker 2 (mirror of worker 1)
```

Two workers run in parallel × up to 4 iterations each (controlled by `CTA_WORKERS` / `CTA_ITERATIONS` env vars). Each worker owns its own browser context for isolation.

### 5.2 Hero banner detection (placement JS)

`CTA_PLACEMENT_JS` in `backend/services/cta_placement.py` runs in the page context and returns one of these `placement_id` strings:

```text
carousel | footer | header_nav | sidebar | card_listing | hero_banner | sticky_bar | body
```

Hero banner detection order:

1. **Carousel/slider check first** — `closest('[data-swiper-slide-index]'), …')` or `.swiper-slide` etc. → carousel (since hero banners are *inside* carousels on many sites).
2. **Footer token**: `/\\bfooter\\b/` in ancestor blob.
3. **Header/Nav token**: `/\\b(header|nav|navbar|navigation|top-?bar|topbar|site-?menu|mega-?menu)\\b/`.
4. **Sidebar token**: `/\\b(sidebar|aside|widget-column)\\b/`.
5. **Card listing token**: `/\\b(card|profile|doctor|physician|team-member|listing-item|product-card|tile|grid-item)\\b/`.
6. **Hero token** (the one we want): `/\\b(hero|banner|jumbotron|masthead|promo|cta-section|call-to-action|above-fold|splash)\\b/`.
7. **Sticky/fixed at viewport edges**.
8. **Viewport heuristic**: in upper half (top < 50% vh), in a section containing `<h1>`/`<h2>` → hero_banner; OR `< 42% vh` AND not card/sidebar/widget → hero_banner.

### 5.3 filter_key resolution chain

After placement detection, the auditor calls `resolve_filter_key()` (`audit_interaction_filter_mappings.py`) with the element metadata:

```python
{
  "placement_id": "hero_banner",
  "nav_role": null,
  "link_kind": null,
  "scenario_id": "button_click_tracking",
  "interaction_kind": null,
  ...
}
```

Resolution priority (same as click category):

1. `link_kind_filter_key` — `tel`/`whatsapp`/`text_link`/`internal_campaign` (none match).
2. `interaction_kind_filter_key` — none.
3. `logo_home_rule` — only matches when `placement_id=header_nav` AND `nav_role=logo_home` (skipped).
4. **`placement_filter_key` matches** — `source_key=hero_banner, target_key=hero_banner` ✓ → `interaction_filter_key='hero_banner'`.

### 5.4 Beacon capture for hero_banner

The CTA engine attaches response listeners before the click:

```python
def on_response(response):
    url = response.url
    if is_adobe_beacon(url) or is_ga4_collect(url) or is_aep_payload(url):
        payloads.append(decode(response.body))
page.on("response", on_response)
```

Then the click happens, network responses are stored, and the worker produces a `WorkerResult` with `placement_id='hero_banner'`, `interaction_filter_key='hero_banner'`, `tracking_count`, etc.

### 5.5 Playwright role (hero_banner)

Unlike probes that use the shared audit `page`, the CTA engine **spawns its own browser**. This is intentional: hero-banner clicks often trigger **navigation** (close the page in `_close_popup_tabs`), **popups** (cookie banners, modal overlays), or **analytics redirect chains** that the shared audit page cannot isolate from the rest of the audit.

`backend/services/playwright_audit_browser.py` provides the shared browser config (stealth, viewport, user-agent) so the CTA workers inherit the same anti-bot posture.

---

## 6. Scope gating summary (batch 2)

| Engine gate | Subtype keys | Helper in `audit_interaction_scope.py` |
|-------------|--------------|----------------------------------------|
| `cta_tracking` (heavy) | `hero_banner` | `full_cta_tracking_enabled` |
| `hero_media_probe` | `carousel_slider`, `video_play_pause`, `image_zoom`, `lightbox_interaction`, `gallery_interaction` | `hero_media_probe_enabled` / `gate_enabled(..., GATE_HERO_MEDIA_PROBE)` |
| `feedback_probe` | `loading_indicators`, `progress_bars`, `success_messages`, `error_messages`, `toast_notifications`, `confirmation_dialogs` | `feedback_probe_enabled` |
| `auth_probe` | `login`, `signup`, `password_toggle`, `otp_verification`, `forgot_password`, `social_login` | `auth_probe_enabled` |
| `gesture_probe` | `swipe`, `drag_and_drop`, `pinch_zoom`, `pull_to_refresh`, `long_press` | `gesture_probe_enabled` |

---

## 7. Technical implementation details (batch 2)

### 7.1 Module layout (current)

```text
backend/services/
├── data/audit_interaction_registry.json   # source of truth (filter_keys + mappings)
├── audit_interaction_filter_defaults.py   # loads registry JSON for DB seed/sync
├── audit_interaction_scope.py             # GATE_HERO_MEDIA_PROBE, GATE_FEEDBACK_PROBE,
│                                          # GATE_AUTH_PROBE, GATE_GESTURE_PROBE
├── interaction_probes/
│   ├── hero_media_probe.py
│   ├── feedback_probe.py
│   ├── auth_probe.py
│   ├── gesture_probe.py
│   └── runner.py                          # dispatches batch-2 probe branches
├── heal_interaction_defaults.py           # scenario_issue_type rows for batch-2 *_tracking IDs
└── interaction_crawl_logging.py           # batch-2 subtype keys in interaction_probes stage
```

### 7.2 Database seeding (batch 2)

Registry rows live in `backend/data/audit_interaction_registry.json`. They are upserted into:

| Table | Batch-2 content |
|-------|-----------------|
| `audit_interaction_filter_keys` | 22 keys with `engine_gate` = `hero_media_probe` \| `feedback_probe` \| `auth_probe` \| `gesture_probe` and `execution_profile` = `light` |
| `audit_interaction_filter_mappings` | `scenario_filter_key`, `interaction_kind_filter_key`, and `filter_key_to_issue_type` rows for each batch-2 subtype |
| `heal_interaction_mappings` | `scenario_issue_type` rows (`*_tracking` → Media / Feedback / Authentication / Gesture issue types) |

**Startup (automatic):** `main.py` calls `bootstrap_audit_interaction_filters()` which runs `seed_default_audit_interaction_filters()` then `sync_audit_interaction_filters_from_registry()` — existing DB rows get `engine_gate` / `execution_profile` updates on every service start.

**Manual migration (existing DBs):**

```bash
cd backend
python migrations/sync_batch2_interaction_probes_registry.py -y
python migrations/sync_batch2_interaction_probes_registry.py -y --heal   # also seed heal mappings
```

**Tests:** `pytest tests/test_batch2_probes.py` calls `sync_registry_audit_interaction_filters()` before capability assertions.

### 7.3 Module layout (planned collectors)

Discovery collectors not yet built:

```text
backend/services/interaction_discovery/collectors/
    ├── auth_collector.py
    ├── feedback_collector.py
    └── media_collector.py
```

### 7.4 How probes integrate with the existing pipeline

Each new probe module would follow the established `evaluate_probe_interaction()` contract (Batch 1 §10.5):

```python
# backend/services/interaction_probes/hero_media_probe.py (planned)
async def run_hero_media_probe(
    page,
    *,
    audit_logger=None,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> List[Dict[str, Any]]:
    scenarios = []
    # Carousel: click next button + capture beacons
    for selector in [".swiper-button-next", ".slick-next", "[aria-label='Next']", "[data-slide='next']"]:
        loc = page.locator(selector).first
        if await loc.is_visible():
            scenarios.append(
                await evaluate_probe_interaction(
                    page,
                    lambda target=loc: target.click(timeout=3000),
                    scenario_id="carousel_slider_tracking",
                    scenario_title="Carousel Slider Tracking",
                    interaction_filter_key="carousel_slider",
                    element={"control_label": "carousel next"},
                    prescriptive_mode=prescriptive_mode,
                    platform=platform,
                    session=session,
                    interaction_kind="carousel_slider",
                    control_label="carousel next",
                )
            )
            break
    # Video: page.evaluate("el => el.play()") + listen to play event
    # ... (similar pattern)
    return scenarios
```

The corresponding dispatch in `interaction_probes/runner.py`:

```python
if gate_enabled(scope_runner, GATE_HERO_MEDIA_PROBE, audit_logger):
    try:
        scenarios.extend(await run_hero_media_probe(page, ...))
    except Exception as exc:
        ... # build_probe_failure_scenario fallback
```

### 7.5 Discovery collectors for batch 2 (planned)

To avoid the broad-selector sweep recommended for selection, batch-2 probes should be backed by discovery collectors:

```python
# backend/services/interaction_discovery/collectors/media_collector.py (planned)
async def collect_media_candidates(page, *, page_url: str):
    candidates = []
    selectors = [
        (".swiper, .slick-slider, [class*='carousel']", "carousel_slider"),
        ("video, iframe[src*='youtube'], iframe[src*='vimeo']", "video_play_pause"),
        ("[class*='zoom'], [data-zoom]", "image_zoom"),
        ("[data-lightbox], .lightbox, .photoswipe", "lightbox_interaction"),
        (".gallery, [data-gallery]", "gallery_interaction"),
    ]
    for selector, key in selectors:
        loc = page.locator(selector)
        items = await _visible_items(loc, MAX_ITEMS)
        for index, control in enumerate(items):
            element = await control.evaluate("(el, idx) => ({...})", index)
            candidates.append(RawInteractionCandidate(
                element=element,
                element_metadata={"interaction_kind": key, "control_label": key},
                discovery_source="media_collector",
            ))
    return candidates
```

`interaction_inventory` would then be passed into `run_hero_media_probe(...)` for preferred-path matching (mirrors `internal_search_probe.py`).

### 7.6 Failure modes and observability

The CTA engine owns observability for the live `hero_banner` path:

```python
audit_logger.info(f"Worker {i}: placement_id={placement_id}, interaction_filter_key={filter_key}, tracking_count={tracking_count}")
```

When batch-2 probes ship, they would reuse:

- `log_probe_crawl(...)` from `interaction_crawl_logging.py`
- `build_probe_failure_scenario(...)` from `interaction_probes/probe_common.py`
- `log_probe_failure(...)` for exception detail

### 7.7 Prescriptive mode (batch 2)

The `hero_banner` path already uses the prescriptive compare via `cta_tracking_engine`. Planned probes would use `evaluate_probe_interaction(...)` with `prescriptive_mode=True`, which delegates to `tracking_contract_generator` + `tracking_contract_comparator`.

---

## 8. API surface for batch-2 categories

| Endpoint | Effect today | Effect when batch-2 probes ship |
|----------|--------------|-------------------------------|
| `GET /api/audit/interaction-filters` | Lists all batch-2 taxonomy rows with `engine_gate: planned` visible | Same, but rows show blueprint defaults when defined |
| `GET /api/audit/diagnosis-capabilities` | Drops planned rows | Exposes planned subtype keys per platform |
| `POST /api/audit/...` with `interaction_scope` containing batch-2 keys | No-op (no gate selected) | Schedules the new probe |
| `GET /api/audit/{session}/discovered-interactions` | No batch-2 candidates today | Includes media/auth/feedback/gesture candidates |
| `POST /api/tracking/contracts/preview` | Returns `no_blueprint` for batch-2 keys | Returns blueprints once tracked in `tracking_blueprint_service` |

---

## 9. Implementation status (batch 2)

### Category 9 — Media

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `hero_banner` | Live (CTA placement detector) | Live (CTA heavy sweep) | Live |
| `carousel_slider` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |
| `video_play_pause` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |
| `image_zoom` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |
| `lightbox_interaction` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |
| `gallery_interaction` | Probe-time (dom_locator) | Live (`hero_media_probe`) | Live |

### Category 10 — Feedback

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `loading_indicators` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `progress_bars` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `success_messages` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `error_messages` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `toast_notifications` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |
| `confirmation_dialogs` | Probe-time (dom_locator) | Live (`feedback_probe`) | Live |

### Category 11 — Authentication

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `login` | Probe-time (`auth_probe` DOM sweep) | Live (`auth_probe`); also `form` when scoped | Live |
| `signup` | Probe-time (`auth_probe` DOM sweep) | Live (`auth_probe`); also `form` when scoped | Live |
| `password_toggle` | Probe-time (dom_locator) | Live (`auth_probe`) | Live |
| `otp_verification` | Probe-time (dom_locator) | Live (`auth_probe`) | Live |
| `forgot_password` | Probe-time (dom_locator) | Live (`auth_probe`) | Live |
| `social_login` | Probe-time (dom_locator) | Live (`auth_probe`) | Live |

> `login` / `signup` may still emit `form` scenario rows when `form_tracking` runs in the same audit.

### Category 12 — Gesture

| Subtype | Discovery | Audit | Prescriptive |
|---------|-----------|-------|--------------|
| `swipe` | Probe-time (touch dispatch) | Live (`gesture_probe`) | Live |
| `drag_and_drop` | Probe-time (dom_locator) | Live (`gesture_probe`) | Live |
| `pinch_zoom` | Probe-time (touch dispatch) | Live (`gesture_probe`) | Live |
| `pull_to_refresh` | Probe-time (touch dispatch) | Live (`gesture_probe`) | Live |
| `long_press` | Probe-time (touch dispatch) | Live (`gesture_probe`) | Live |

> **Remaining follow-ups:** discovery collectors, inventory-first probe paths, touch-capable browser context for gestures.

---

## 10. Performance & scalability notes (batch 2)

| Concern | Recommendation |
|---------|----------------|
| Hero banner runs inside the heavy CTA sweep → extra cost per session | Acceptable today; once media probes ship, isolate `hero_banner` from CTA heavy sweep to opt out per-platform |
| Gesture probes require touch events that may not simulate well on desktop UA | Set `hasTouch: true` + `isMobile: true` viewport in the touch-only browser launched from `gesture_probe.py` |
| Auth probes will redo what `form_tracking_engine` already captures | Use shared interaction inventory; `auth_probe` simply re-classifies rather than re-runs the form pass |
| Feedback probes poll for transient UI (toast auto-dismiss) | Add per-probe timeout + observer pattern via Playwright `expect(...)` |
| Media probes need richer DOM contracts | Add `media_collector.py` that emits `interaction_kind` directly, mirroring the `hover_subtype_collector.py` pattern |

See top-5 priorities in [Interaction-Engine-Performance-Improvements.md](./Interaction-Engine-Performance-Improvements.md).

---

## 11. Related documentation

| Document | Content |
|----------|---------|
| [Interaction-Categories-Technical-Guide.md](./Interaction-Categories-Technical-Guide.md) | Categories 1–4 (companion) |
| [interaction-categories-5-to-8/](./interaction-categories-5-to-8/) | Batch 1 — Input / Selection / Popup & Overlay / Navigation |
| [Interaction-Categories-Backend-Logic.md](./Interaction-Categories-Backend-Logic.md) | Backend program logic for live engines |
| [Interaction-Engine-Architecture.md](./Interaction-Engine-Architecture.md) | Taxonomy, engine gates, scaling |
| [Interaction-Planned-Subtypes-Implementation.md](./Interaction-Planned-Subtypes-Implementation.md) | Wave plan for all planned subtypes (incl. batch 2) |
| [crawl-flow.md](./crawl-flow.md) | Full URL crawl walkthrough |
| [filter_implementation.md](./filter_implementation.md) | Scope gating, filter key wiring |
