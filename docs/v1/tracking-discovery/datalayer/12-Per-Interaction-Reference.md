# Per-Interaction Reference (by Category and Subcategory)

**Version:** 1.0.0
**Date:** 2026-07-01
**Audience:** Implementation engineers, analytics leads, Auto Heal operators
**Scope:** Every interaction subtype the platform knows about, grouped by the
official taxonomy in `backend/data/audit_interaction_registry.json`.

> **Note:** This document is intentionally separate from
> [11-Universal-Contract-Logic.md](./11-Universal-Contract-Logic.md), which
> remains the single source of truth for the *contract schema, generation
> algorithm, trigger matrix and per-platform deploy rules*. This document
> complements it with the *per-subtype* view: classification rule, probe,
> audit gap, heal instruction and Define Goals KPI for every subtype.

---

## How to read this document

Each entry follows the same template:

| Field | Meaning |
|---|---|
| **interaction_filter_key** | The stable identifier used everywhere (audit, blueprint, contract, heal). |
| **Label** | Human-readable label shown in the UI. |
| **Category / Subcategory** | Taxonomy bucket from `audit_interaction_registry.json`. |
| **Engine gate / Probe** | Which engine or probe runs the audit (`backend/services/...`). |
| **Execution profile** | `heavy` / `medium` / `light` — drives crawler priority. |
| **Scenario ID** | The audit scenario row this contract satisfies. |
| **Classification rule** | Which DOM signal the Interaction Discovery Engine uses to surface the subtype. |
| **Audit gap → Heal instruction** | What the comparator checks and how Auto Heal resolves it. |
| **Notes / Edge cases** | Site-specific caveats. |

For the **data-layer payload, event name, trigger and beacon type** of any
subtype, see `11-Universal-Contract-Logic.md` §7 (per-subtype reference
matrix) and §6 (per-platform specification).

---

# 1. Click Interactions

*Coarse interaction: `Click`. Root namespace: `internalCampaign` (Adobe Launch)
or flat keys (GTM) or `web.webInteraction` (AEP). Discriminator:
`internalcampaignClick` (Launch) / `cta_click` (GTM) /
`web.webinteraction.linkClicks` (AEP).*

All click subtypes share the Launch Custom Event trigger `internalcampaignClick`
and the dimension mapping
`internalCampaign.ctatext → eVar1`, `internalCampaign.category → eVar2`
(`tracking_blueprint_defaults.py:12`). The `category` literal is what
distinguishes them downstream.

## 1.1 Generic button clicks

### 1.1.1 `button_click` — Button click
| Field | Value |
|---|---|
| Label | Button click |
| Engine gate | `cta_tracking` |
| Execution profile | heavy |
| Scenario ID | `button_click_tracking` |
| Classification rule | `<button>` or `role="button"` with non-empty text and no special `href`. |
| Audit gap → Heal | Missing `internalcampaignClick` push → create click rule with `category="Internal Campaign"`. |
| Notes | Catch-all bucket for `<button>` elements that don't match a more specific click subtype. |

### 1.1.2 `cta` — CTA click
| Field | Value |
|---|---|
| Label | CTA click |
| Engine gate | `cta_tracking` |
| Execution profile | heavy |
| Scenario ID | `button_click_tracking` |
| Classification rule | Element selector matches `cta` heuristic (large coloured button, placement `cta-*`, classes `btn-primary`). |
| Audit gap → Heal | Same as `button_click`. `category="Internal Campaign"`. |
| Notes | Highest-value subtype in the click family — most analytics platforms surface it as the primary CTA KPI. |

### 1.1.3 `text_link` — Text link click
| Field | Value |
|---|---|
| Label | Text link click |
| Engine gate | `cta_tracking` |
| Execution profile | heavy |
| Scenario ID | `button_click_tracking` |
| Classification rule | `<a>` whose computed style is text-only (no background, no image, font-weight normal). |
| Audit gap → Heal | Missing push → click rule with `category="Text Link"`. |
| Notes | Distinguishes inline editorial links from CTAs so reporting can split them. |

### 1.1.4 `card_click` — Card click
| Field | Value |
|---|---|
| Label | Card click |
| Engine gate | `cta_tracking` |
| Execution profile | heavy |
| Scenario ID | `button_click_tracking` |
| Classification rule | Element contains structured card markup (`[class*="card"]`, role="article" with link). |
| Audit gap → Heal | Click rule with `category="Internal Campaign"`; whole-card click target must include card title in `ctatext`. |
| Notes | P1 — listed in blueprint but not yet in default seed (`tracking_blueprint_defaults.py`). Confirm before heal. |

### 1.1.5 `image_click` — Image click
| Field | Value |
|---|---|
| Label | Image click |
| Engine gate | `image_click_probe` (`backend/services/interaction_probes/image_click_probe.py`) |
| Execution profile | light |
| Scenario ID | `image_click_tracking` |
| Classification rule | `<a>` wrapping `<img>` (or `<picture>`) with non-empty `alt`. |
| Audit gap → Heal | Missing push → click rule with `category="Internal Campaign"`, `ctatext=img.alt`. |
| Notes | Specialized probe because CTAs that are images have different DOM evidence. |

### 1.1.6 `logo_home` — Logo/Home click
| Field | Value |
|---|---|
| Label | Logo/Home click |
| Engine gate | `cta_tracking` |
| Execution profile | heavy |
| Scenario ID | `button_click_tracking` |
| Classification rule | Logo element: `a[href="/"]` or `<img class*="logo">` in `<header>`. |
| Audit gap → Heal | Click rule with `category="Logo / Home"`. |
| Notes | Heuristic; in dev/staging environments the home URL may be different. |

### 1.1.7 `hero_banner` — Hero banner click
| Field | Value |
|---|---|
| Label | Hero banner click |
| Engine gate | `cta_tracking` |
| Execution profile | heavy |
| Scenario ID | `button_click_tracking` |
| Classification rule | Element inside `[class*="hero"]` or the first above-the-fold CTA. |
| Audit gap → Heal | Click rule with `category="Hero Banner"`. |
| Notes | Often combined with `internalCampaign.title=<hero headline>`. |

### 1.1.8 `click_to_top` — Click to top
| Field | Value |
|---|---|
| Label | Click to top |
| Engine gate | `click_to_top_probe` (`backend/services/interaction_probes/click_to_top_probe.py`) |
| Execution profile | light |
| Scenario ID | `click_to_top_tracking` |
| Classification rule | Click on `a[href="#top"]`, `a[href="#"]`, or element matching `[aria-label*="top" i]`. The probe scrolls to 50% first, then attempts the click. |
| Audit gap → Heal | Missing push → click rule with `category="Back to Top"`. |
| Notes | Specialized probe because the click only becomes reachable after scroll. |

## 1.2 Communication-channel clicks

### 1.2.1 `click_phone` — Click to phone
| Field | Value |
|---|---|
| Label | Click to phone |
| Engine gate | `cta_tracking` |
| Execution profile | light |
| Scenario ID | `click_to_phone_tracking` |
| Classification rule | `link_kind: tel` (`a[href^="tel:"]`). Resolver rule in `audit_interaction_filter_mappings`. |
| Audit gap → Heal | Missing push → click rule with `category="Phone Click"`. Beacon assertion includes the `tel:` URL in `internalCampaign.slot`. |
| Notes | The probe (`phone_whatsapp_probe.py`) is light and only walks anchor hrefs; mobile sites may hide numbers behind buttons that need a secondary click. |

### 1.2.2 `click_whatsapp` — Click to WhatsApp
| Field | Value |
|---|---|
| Label | Click to WhatsApp |
| Engine gate | `cta_tracking` |
| Execution profile | light |
| Scenario ID | `click_to_whatsapp_tracking` |
| Classification rule | `link_kind: whatsapp` (`wa.me`, `whatsapp.com`, `whatsapp:` URI). |
| Audit gap → Heal | Missing push → click rule with `category="WhatsApp Click"`. |
| Notes | Mirror of `click_phone`. Region-specific — some sites use `wa.me/<number>` short URLs. |

## 1.3 Status

The default blueprint seed (`tracking_blueprint_defaults.py`) contains 10 of
the 11 click subtypes above (`card_click` is referenced as P1 but is not in
the default seed and must be added before heal). `click_phone` and
`click_whatsapp` are the most operationally important — they directly
attribute revenue-driving calls/messages and are flagged in every BFSI
audit.

---

# 2. Hover Interactions

*Coarse interaction: `Hover`. Root namespace: `hover` (Launch) / flat (GTM) /
`web.webInteraction` (AEP). Discriminator: `hover` (Launch/GTM) /
`web.webinteraction.linkClicks` with `mouseover` trigger (AEP).*

### 2.1 `hover` — Hover highlight
| Field | Value |
|---|---|
| Label | Hover highlight |
| Engine gate | `hover_probe` |
| Execution profile | light |
| Scenario ID | `hover_interaction_tracking` |
| Classification rule | Element receives a `mouseover` and the class list changes within 200 ms. |
| Audit gap → Heal | Missing push → custom-event trigger on `mouseover` with 200 ms debounce; `event=hover`, `hover.element=element.text`. |
| Notes | Rare on mobile; the probe skips hover discovery on touch-only viewports. |

### 2.2 `hover_animation` — Hover animation
| Field | Value |
|---|---|
| Label | Hover animation |
| Engine gate | `hover_probe` |
| Execution profile | light |
| Scenario ID | `hover_animation_tracking` |
| Classification rule | Element animates (`@keyframes` or CSS transition) on `mouseover`. |
| Audit gap → Heal | Same as `hover`; `ctatext` carries the animation label. |
| Notes | Differentiated only for reporting granularity. |

### 2.3 `hover_tooltip` — Hover tooltip
| Field | Value |
|---|---|
| Label | Hover tooltip |
| Engine gate | `hover_probe` |
| Execution profile | light |
| Scenario ID | `hover_tooltip_tracking` |
| Classification rule | `[role="tooltip"]` or `[class*="tooltip"]` becomes visible after `mouseover`. |
| Audit gap → Heal | Push `event=hover`, `hover.element=<target>` then optionally `hover.tooltip=<tooltip text>`. |
| Notes | Useful for product-discovery analytics. |

### 2.4 `hover_dropdown` — Hover dropdown
| Field | Value |
|---|---|
| Label | Hover dropdown |
| Engine gate | `hover_probe` |
| Execution profile | light |
| Scenario ID | `hover_dropdown_tracking` |
| Classification rule | Dropdown menu opens on `mouseover` (vs. on click). |
| Audit gap → Heal | Push `event=hover`, `hover.element=<menu label>`. |
| Notes | Distinguishes from click-dropdown in reporting. |

### 2.5 `hover_zoom` — Hover zoom
| Field | Value |
|---|---|
| Label | Hover zoom |
| Engine gate | `hover_probe` |
| Execution profile | light |
| Scenario ID | `hover_zoom_tracking` |
| Classification rule | Image `transform: scale(...)` increases on `mouseover`. |
| Audit gap → Heal | Push `event=hover`, `hover.element=<image alt>`. |
| Notes | Common on e-commerce product grids. |

---

# 3. Scroll Interactions

*Coarse interaction: `Scroll`. Root namespace: `scroll` (Launch) / flat (GTM) /
`web.webInteraction` (AEP). Discriminator: `scrollDepth` (Launch) /
`scroll` with `percent_scrolled` (GTM) / `web.webinteraction.scroll` (AEP).
Beacon type: `s.tl()` other (`pe=o`) — **never** `lnk_o`, otherwise it
inflates page-exit metrics.*

All five scroll subtypes share the same blueprint (`tracking_blueprint_defaults.py:175`);
the probe differentiates them in the audit but the contract is identical.

### 3.1 `scroll` — Vertical scroll
| Field | Value |
|---|---|
| Label | Vertical scroll |
| Engine gate | `scroll_depth` |
| Execution profile | medium |
| Scenario ID | `scroll_depth_tracking` |
| Classification rule | `document.documentElement.scrollHeight > window.innerHeight * 1.5`. |
| Audit gap → Heal | Missing `scrollDepth` push → add Scroll Depth Launch rule at 25/50/75/90/100% firing `event=scrollDepth`, `scroll.percent=<pct>`. |
| Notes | The most common audit gap on content-heavy sites. |

### 3.2 `horizontal_scroll` — Horizontal scroll
| Field | Value |
|---|---|
| Label | Horizontal scroll |
| Engine gate | `scroll_depth` |
| Execution profile | medium |
| Scenario ID | `horizontal_scroll_tracking` |
| Classification rule | Element with `scrollWidth > clientWidth + 1` detected. Probe (`_audit_horizontal_scroll` in `scroll_subtype_probes.py:55`) tries `scrollLeft += 200`. |
| Audit gap → Heal | Same contract as `scroll`; Auto Heal reuses the vertical rule. |
| Notes | Rare on responsive sites; common on legacy tables/carousels. |

### 3.3 `infinite_scroll` — Infinite scroll
| Field | Value |
|---|---|
| Label | Infinite scroll |
| Engine gate | `scroll_depth` |
| Execution profile | medium |
| Scenario ID | `infinite_scroll_tracking` |
| Classification rule | Probe (`_audit_infinite_scroll` in `scroll_subtype_probes.py:81`) scrolls to bottom + `scrollBy(innerHeight)`; `Page height before=N, after=N+>50` means no growth → status `WARN` (Mistracked). |
| Audit gap → Heal | Same contract as `scroll`. Optionally add an IntersectionObserver rule that fires on load-more sentinel entry with `event=infiniteScroll`, `scroll.page=<page>`. |
| Notes | This is the subtype shown in the `xerabank.xerago.com/` audit you referenced — page height grew by 0 → Mistracked. |

### 3.4 `sticky_scroll` — Sticky scroll
| Field | Value |
|---|---|
| Label | Sticky scroll |
| Engine gate | `scroll_depth` |
| Execution profile | medium |
| Scenario ID | `sticky_scroll_tracking` |
| Classification rule | Probe (`_audit_sticky_scroll` in `scroll_subtype_probes.py:99`) counts `header`/`nav`/`[class*="sticky"]` candidates whose `getBoundingClientRect().top` shifts after a 600 px scroll. |
| Audit gap → Heal | Same contract as `scroll`. |
| Notes | For reporting only — engagement metric for sticky-banner CTR. |

### 3.5 `scroll_reveal_animation` — Scroll reveal animation
| Field | Value |
|---|---|
| Label | Scroll reveal animation |
| Engine gate | `scroll_depth` |
| Execution profile | medium |
| Scenario ID | `scroll_reveal_animation_tracking` |
| Classification rule | Probe (`_audit_scroll_reveal` in `scroll_subtype_probes.py:127`) looks for `[data-aos]`, `[class*="reveal"]`, `[class*="fade-in"]` and confirms class changes after `scrollIntoView`. |
| Audit gap → Heal | Same contract as `scroll`. |
| Notes | Useful for engagement-on-scroll KPIs. |

### 3.6 `parallax_scroll` — Parallax scroll
| Field | Value |
|---|---|
| Label | Parallax scroll |
| Engine gate | `scroll_depth` |
| Execution profile | medium |
| Scenario ID | `parallax_scroll_tracking` |
| Classification rule | Probe (`_audit_parallax_scroll` in `scroll_subtype_probes.py:153`) detects `transform` changes after a 300 px scroll on `[class*="parallax"]` / `[data-parallax]`. |
| Audit gap → Heal | Same contract as `scroll`. |
| Notes | Heavy CPU sites — the probe time-bounds each sample to 200 ms. |

---

# 4. Input Interactions

*Coarse interaction: `Input` / `Form` / `Search`. Roots: `form`, `search`,
flat for GTM. Mixed discriminator set.*

## 4.1 Free-text input

### 4.1.1 `text_input` — Text input
| Field | Value |
|---|---|
| Label | Text input |
| Engine gate | `input_probe` |
| Execution profile | light |
| Scenario ID | `text_input_tracking` |
| Classification rule | `<input type="text">`, `<input type="email">`, `<textarea>` receiving focus. |
| Audit gap → Heal | Missing push → focus trigger; `event=formStart` (Launch), `form.name=<field name>`. |
| Notes | Default to `formStart`; if site uses custom `inputFocus`, the comparator flags it as `wrong_event`. |

## 4.2 Form interactions

### 4.2.1 `form` — Form input
| Field | Value |
|---|---|
| Label | Form input |
| Engine gate | `form_tracking` |
| Execution profile | medium |
| Scenario ID | `form_tracking` |
| Classification rule | Phase-aware: first input focus → `formStart`; submit → `formSubmit`. The classifier (`interaction_probes/form_probe.py`) splits these two phases. |
| Audit gap → Heal | Missing start → add focus trigger firing `event=formStart`. Missing submit → add submit trigger firing `event=formSubmit`. Both push `form.name=<form id>`, `form.category=<form category>`. |
| Notes | **Universal contract doc §11**: required field is `form.name`. Comparator splits `wrong_event` between `formStart` and `formSubmit`. |

### 4.2.2 `checkbox_selection` — Checkbox selection
| Field | Value |
|---|---|
| Label | Checkbox selection |
| Engine gate | `input_probe` |
| Execution profile | light |
| Scenario ID | `checkbox_selection_tracking` |
| Classification rule | `<input type="checkbox">` checked-state change. |
| Audit gap → Heal | Click rule firing `event=formStart`, `form.name=<checkbox group>`. |
| Notes | Same root (`form`) but the comparator treats the change event as a `formStart` because the user is *committing* the choice. |

### 4.2.3 `radio_button_selection` — Radio button selection
| Field | Value |
|---|---|
| Label | Radio button selection |
| Engine gate | `input_probe` |
| Execution profile | light |
| Scenario ID | `radio_button_selection_tracking` |
| Classification rule | `<input type="radio">` change event. |
| Audit gap → Heal | Click rule firing `event=formStart`, `form.name=<radio group>`, `form.value=<selected value>`. |
| Notes | Same logic as checkbox. |

### 4.2.4 `date_picker` — Date picker
| Field | Value |
|---|---|
| Label | Date picker |
| Engine gate | `input_probe` |
| Execution profile | light |
| Scenario ID | `date_picker_tracking` |
| Classification rule | `<input type="date">` or `<input>` with date-picker library attached. |
| Audit gap → Heal | Same as `form` (push on commit). |
| Notes | Custom date-picker widgets may not fire `change` automatically — probe waits 500 ms after a click. |

### 4.2.5 `file_upload` — File upload
| Field | Value |
|---|---|
| Label | File upload |
| Engine gate | `input_probe` |
| Execution profile | light |
| Scenario ID | `file_upload_tracking` |
| Classification rule | `<input type="file">` change event. |
| Audit gap → Heal | Push `event=formStart`, `form.name=<field>`, `form.fileCount=<n>`. |
| Notes | The probe cannot read file contents — only the count and total size. |

### 4.2.6 `otp_input` — OTP input
| Field | Value |
|---|---|
| Label | OTP input |
| Engine gate | `input_probe` |
| Execution profile | light |
| Scenario ID | `otp_input_tracking` |
| Classification rule | Sequence of `n` single-character inputs with `inputmode="numeric"` and `autocomplete="one-time-code"`. |
| Audit gap → Heal | Push `event=formStart` on full code entry, `form.name=<flow>`. |
| Notes | Common on BFSI flows; this subtype is what produces OTP-funnel KPIs. |

## 4.3 Search

### 4.3.1 `search` — Search input
| Field | Value |
|---|---|
| Label | Search input |
| Engine gate | `internal_search` |
| Execution profile | medium |
| Scenario ID | `internal_search_tracking` |
| Classification rule | `<form role="search">` or `<input type="search">` submission. |
| Audit gap → Heal | Missing push → form-submit trigger firing `event=search`, `search.keyword=<term>`. |
| Notes | Comparator requires non-empty `search.keyword` (Launch) or `search_term` (GTM) — empty queries count as `missing_field`. |

---

# 5. Selection Interactions

*Coarse interaction: `Click` for legacy, but selectors are *not* CTAs and the
contract carries `category` literals that distinguish them.*

### 5.1 `dropdown` — Dropdown menus
| Field | Value |
|---|---|
| Label | Dropdown menus |
| Engine gate | `dropdown_probe` |
| Execution profile | light |
| Scenario ID | `dropdown_menu_tracking` |
| Classification rule | `<select>` or `[role="listbox"]`; probe clicks to open and asserts option visible. |
| Audit gap → Heal | Missing push → click rule firing `event=internalcampaignClick`, `category="Dropdown"`, `internalCampaign.title=<selected option>`. |
| Notes | Native `<select>` change events are platform-handled — the probe clicks rather than changes. |

### 5.2 `multi_select_dropdown` — Multi-select dropdown
| Field | Value |
|---|---|
| Label | Multi-select dropdown |
| Engine gate | `selection_probe` |
| Execution profile | light |
| Scenario ID | `multi_select_dropdown_tracking` |
| Classification rule | `[role="listbox"][aria-multiselectable="true"]`. |
| Audit gap → Heal | Click rule firing `event=internalcampaignClick`, `category="Dropdown"`, `internalCampaign.title=<comma-joined selections>`. |
| Notes | Same root as `dropdown`. |

### 5.3 `tabs` — Tabs
| Field | Value |
|---|---|
| Label | Tabs |
| Engine gate | `selection_probe` |
| Execution profile | light |
| Scenario ID | `tabs_tracking` |
| Classification rule | `[role="tab"]` activation. |
| Audit gap → Heal | Click rule firing `event=internalcampaignClick`, `category="Internal Campaign"`, `internalCampaign.title=<tab label>`. |
| Notes | Same `internalcampaignClick` discriminator as generic CTA — distinguished by `title` and placement. |

### 5.4 `filters` — Filters
| Field | Value |
|---|---|
| Label | Filters |
| Engine gate | `selection_probe` |
| Execution profile | light |
| Scenario ID | `filters_tracking` |
| Classification rule | `[class*="filter"]` or facet checkbox group. |
| Audit gap → Heal | Click rule firing `event=internalcampaignClick`, `category="Internal Campaign"`, `internalCampaign.title=<filter name>`. |
| Notes | Often appears on PLP/SERP pages. |

### 5.5 `sort_selection` — Sort selection
| Field | Value |
|---|---|
| Label | Sort selection |
| Engine gate | `selection_probe` |
| Execution profile | light |
| Scenario ID | `sort_selection_tracking` |
| Classification rule | `<select>` whose options are sort orders (`relevance`, `price`, `date`). |
| Audit gap → Heal | Click rule firing `event=internalcampaignClick`, `category="Internal Campaign"`, `internalCampaign.title=<sort option>`. |
| Notes | Same root. |

### 5.6 `category_selection` — Category selection
| Field | Value |
|---|---|
| Label | Category selection |
| Engine gate | `selection_probe` |
| Execution profile | light |
| Scenario ID | `category_selection_tracking` |
| Classification rule | Click on category tile/list-item (L1/L2 navigation). |
| Audit gap → Heal | Click rule firing `event=internalcampaignClick`, `category="Internal Campaign"`, `internalCampaign.title=<category name>`. |
| Notes | Distinguished from `text_link` by tree position and class heuristics. |

### 5.7 `location` — Location selection
| Field | Value |
|---|---|
| Label | Location selection |
| Engine gate | `location_probe` |
| Execution profile | light |
| Scenario ID | `location_interaction_tracking` |
| Classification rule | Click on a branch card / "Find us" link. |
| Audit gap → Heal | Click rule firing `event=internalcampaignClick`, `category="Location"`, `internalCampaign.title=<branch name>`. |
| Notes | Specialized for store-finder flows — BFSI heavily uses this. |

---

# 6. Popup & Overlay Interactions

*Coarse interaction: `Click` (mostly). Roots: `internalCampaign`.*

### 6.1 `popup` — Pop up interaction
| Field | Value |
|---|---|
| Label | Pop up interaction |
| Engine gate | `cta_tracking` |
| Execution profile | heavy |
| Scenario ID | `button_click_tracking` |
| Classification rule | Element that opens a modal/popup (data-attribute `data-toggle="modal"` or class `popup-*`). |
| Audit gap → Heal | Click rule firing `event=internalcampaignClick`, `category="Pop-up"`, `internalCampaign.title=<trigger label>`. |
| Notes | Report on `category="Pop-up"` to separate from generic CTAs. |

### 6.2 `modal_interaction` — Modal interaction
| Field | Value |
|---|---|
| Label | Modal interaction |
| Engine gate | `popup_overlay_probe` |
| Execution profile | light |
| Scenario ID | `modal_interaction_tracking` |
| Classification rule | `[role="dialog"]` open / close event. |
| Audit gap → Heal | Push `event=internalcampaignClick`, `category="Pop-up"` on open and on close. |
| Notes | Both open and close should be tracked for funnel KPIs. |

### 6.3 `alert_popup` — Alert popup
| Field | Value |
|---|---|
| Label | Alert popup |
| Engine gate | `popup_overlay_probe` |
| Execution profile | light |
| Scenario ID | `alert_popup_tracking` |
| Classification rule | `[role="alert"]` becomes visible. |
| Audit gap → Heal | Push `event=internalcampaignClick`, `category="Pop-up"`, `internalCampaign.title=<alert text>`. |
| Notes | Critical for compliance — alerts must be reported. |

### 6.4 `tooltip` — Tooltip
| Field | Value |
|---|---|
| Label | Tooltip |
| Engine gate | `popup_overlay_probe` |
| Execution profile | light |
| Scenario ID | `tooltip_tracking` |
| Classification rule | `[role="tooltip"]` becomes visible. |
| Audit gap → Heal | Push `event=hover`, `hover.element=<target label>`. |
| Notes | Cross-cuts hover and popup categories; reported as hover. |

### 6.5 `side_drawer` — Side drawer
| Field | Value |
|---|---|
| Label | Side drawer |
| Engine gate | `popup_overlay_probe` |
| Execution profile | light |
| Scenario ID | `side_drawer_tracking` |
| Classification rule | `[class*="drawer"]` open event. |
| Audit gap → Heal | Push `event=internalcampaignClick`, `category="Pop-up"`, `internalCampaign.title=<drawer name>`. |
| Notes | Common on mobile navigation. |

### 6.6 `fullscreen_overlay` — Full-screen overlay
| Field | Value |
|---|---|
| Label | Full-screen overlay |
| Engine gate | `popup_overlay_probe` |
| Execution profile | light |
| Scenario ID | `fullscreen_overlay_tracking` |
| Classification rule | Overlay covering `>= 95%` viewport. |
| Audit gap → Heal | Push `event=internalcampaignClick`, `category="Pop-up"`, `internalCampaign.title=<overlay name>`. |
| Notes | Often a consent gate — be aware of consent-state before heal. |

---

# 7. Navigation Interactions

*Coarse interaction: `Click` (mostly). Roots: `internalCampaign`.*

### 7.1 `menu_navigation` — Menu navigation
| Field | Value |
|---|---|
| Label | Menu navigation |
| Engine gate | `navigation_probe` |
| Execution profile | light |
| Scenario ID | `menu_navigation_tracking` |
| Classification rule | Click on top-nav item. |
| Audit gap → Heal | Push `event=internalcampaignClick`, `category="Internal Campaign"`, `internalCampaign.title=<menu item>`. |
| Notes | Generic nav vs. `logo_home` is distinguished by element text and position. |

### 7.2 `hamburger_menu` — Hamburger menu
| Field | Value |
|---|---|
| Label | Hamburger menu |
| Engine gate | `navigation_probe` |
| Execution profile | light |
| Scenario ID | `hamburger_menu_tracking` |
| Classification rule | Click on `[aria-label*="menu" i]` or `[class*="hamburger"]`. |
| Audit gap → Heal | Push `event=internalcampaignClick`, `category="Internal Campaign"`, `internalCampaign.title="Open Menu"`. |
| Notes | Often paired with mobile-only `side_drawer`. |

### 7.3 `breadcrumb_navigation` — Breadcrumb navigation
| Field | Value |
|---|---|
| Label | Breadcrumb navigation |
| Engine gate | `navigation_probe` |
| Execution profile | light |
| Scenario ID | `breadcrumb_navigation_tracking` |
| Classification rule | Click on `[class*="breadcrumb"] a`. |
| Audit gap → Heal | Push `event=internalcampaignClick`, `category="Text Link"`, `internalCampaign.title=<crumb label>`. |
| Notes | Uses the `Text Link` category literal to distinguish from primary nav. |

---

# 8. Page Load

*Coarse interaction: `Page Load`. Root namespace: `page` (Launch) /
flat `page_location` (GTM) / `web.webPageDetails` (AEP). Discriminator:
`pageLoad` (Launch) / `page_view` (GTM) / `web.webpagedetails.pageViews` (AEP).*

### 8.1 `page_load` — Page load
| Field | Value |
|---|---|
| Label | Page load |
| Engine gate | `page_load_audit` |
| Execution profile | heavy |
| Scenario ID | `pagename_detection` (Adobe) / `gtm_tag_presence` (GTM) / `aep_page_view` (AEP) |
| Classification rule | Synthetic — produced once per audited URL. No DOM element. |
| Audit gap → Heal | **Universal contract doc §11 + Appendix A of this section below.** Required field `page.pageName`; optional `page.pageType` (must be `errorPage` on 404). |
| Notes | The only subtype where Auto Heal can fully resolve without site-code changes (Launch rule can supply data layer from page-context variables). On 404 templates the pageType must be the literal string `errorPage` (`page404_tracking_engine.py:275`). |

### 8.2 Audit gap → Heal instruction matrix (page load)

| Gap | Heal instruction |
|---|---|
| `missing_tracking` | Create Launch rule / GTM tag / AEP event on Page Bottom / All Pages / library init that fires the page-view beacon. |
| `wrong_event` | Patch Custom Event value to `pageLoad` (Launch) / `page_view` (GTM) / `web.webpagedetails.pageViews` (AEP). |
| `missing_field` | Create data element reading from `digitalData.page.pageInfo.pageName` (Launch) / `{{Page URL}}` (GTM) / `web.webPageDetails.name` (AEP). |
| `wrong_beacon_type` | Replace `s.tl` with `s.t()` for page-view (Launch). |
| `missing_pageType` (404 only) | Add `digitalData.page.pageInfo.pageType = "errorPage"` to the 404 template. **Site-side fix required.** |

---

# 9. Cross-reference: subtype → scenario ID → blueprint row

| interaction_filter_key | scenario_id | Blueprint row (Launch) | Blueprint row (GTM) | Blueprint row (AEP) |
|---|---|---|---|---|
| `button_click` | `button_click_tracking` | default | `gtm_cta_tracking` | default |
| `text_link` | `button_click_tracking` | default | `gtm_cta_tracking` | default |
| `logo_home` | `button_click_tracking` | default | `gtm_cta_tracking` | default |
| `click_phone` | `click_to_phone_tracking` | default | default | default |
| `click_whatsapp` | `click_to_whatsapp_tracking` | default | default | default |
| `click_to_top` | `click_to_top_tracking` | default | default | default |
| `hero_banner` | `button_click_tracking` | default | `gtm_cta_tracking` | default |
| `popup` | `button_click_tracking` | default | `gtm_cta_tracking` | default |
| `dropdown` | `dropdown_menu_tracking` | default | default | default |
| `location` | `location_interaction_tracking` | default | default | default |
| `cta` | `button_click_tracking` | default | `gtm_cta_tracking` | default |
| `card_click` | `button_click_tracking` | (P1 — not seeded) | (P1 — not seeded) | (P1 — not seeded) |
| `image_click` | `image_click_tracking` | (referenced) | (referenced) | (referenced) |
| `hover` | `hover_interaction_tracking` | default | `gtm_hover_tracking` | default |
| `hover_animation` | `hover_animation_tracking` | (subset of hover) | (subset) | (subset) |
| `hover_tooltip` | `hover_tooltip_tracking` | (subset of hover) | (subset) | (subset) |
| `hover_dropdown` | `hover_dropdown_tracking` | (subset of hover) | (subset) | (subset) |
| `hover_zoom` | `hover_zoom_tracking` | (subset of hover) | (subset) | (subset) |
| `scroll` | `scroll_depth_tracking` | default | default | default |
| `horizontal_scroll` | `horizontal_scroll_tracking` | (reuses scroll) | (reuses scroll) | (reuses scroll) |
| `infinite_scroll` | `infinite_scroll_tracking` | (reuses scroll) | (reuses scroll) | (reuses scroll) |
| `sticky_scroll` | `sticky_scroll_tracking` | (reuses scroll) | (reuses scroll) | (reuses scroll) |
| `scroll_reveal_animation` | `scroll_reveal_animation_tracking` | (reuses scroll) | (reuses scroll) | (reuses scroll) |
| `parallax_scroll` | `parallax_scroll_tracking` | (reuses scroll) | (reuses scroll) | (reuses scroll) |
| `form` | `form_tracking` | default | `gtm_form_start` | default |
| `text_input` | `text_input_tracking` | (uses form root) | (uses form root) | (uses form root) |
| `checkbox_selection` | `checkbox_selection_tracking` | (uses form root) | (uses form root) | (uses form root) |
| `radio_button_selection` | `radio_button_selection_tracking` | (uses form root) | (uses form root) | (uses form root) |
| `date_picker` | `date_picker_tracking` | (uses form root) | (uses form root) | (uses form root) |
| `file_upload` | `file_upload_tracking` | (uses form root) | (uses form root) | (uses form root) |
| `otp_input` | `otp_input_tracking` | (uses form root) | (uses form root) | (uses form root) |
| `search` | `internal_search_tracking` | default | default | default |
| `multi_select_dropdown` | `multi_select_dropdown_tracking` | (reuses dropdown) | (reuses dropdown) | (reuses dropdown) |
| `tabs` | `tabs_tracking` | (uses click) | (uses click) | (uses click) |
| `filters` | `filters_tracking` | (uses click) | (uses click) | (uses click) |
| `sort_selection` | `sort_selection_tracking` | (uses click) | (uses click) | (uses click) |
| `category_selection` | `category_selection_tracking` | (uses click) | (uses click) | (uses click) |
| `modal_interaction` | `modal_interaction_tracking` | (uses popup) | (uses popup) | (uses popup) |
| `alert_popup` | `alert_popup_tracking` | (uses popup) | (uses popup) | (uses popup) |
| `tooltip` | `tooltip_tracking` | (uses hover) | (uses hover) | (uses hover) |
| `side_drawer` | `side_drawer_tracking` | (uses popup) | (uses popup) | (uses popup) |
| `fullscreen_overlay` | `fullscreen_overlay_tracking` | (uses popup) | (uses popup) | (uses popup) |
| `menu_navigation` | `menu_navigation_tracking` | (uses click) | (uses click) | (uses click) |
| `hamburger_menu` | `hamburger_menu_tracking` | (uses click) | (uses click) | (uses click) |
| `breadcrumb_navigation` | `breadcrumb_navigation_tracking` | (uses click) | (uses click) | (uses click) |
| `page_load` | `pagename_detection` / `gtm_tag_presence` / `aep_page_view` | default | default | default |

> Rows marked **(reuses X)** or **(uses X)** share the blueprint row of X —
> the discovery engine uses a different scenario ID and probe, but the
> contract generator returns the same `TrackingContract` shape.

---

# 10. Coverage matrix — what the audit actually checks per subtype

| Subtype | Beacons observed | Fields asserted | Beacon type asserted |
|---|---|---|---|
| Click family (`button_click`, `cta`, `text_link`, `logo_home`, `hero_banner`, `popup`, `dropdown`, `location`, `click_phone`, `click_whatsapp`, `click_to_top`) | Adobe `/b/ss/...` with `events=event10` (where `event10=internalcampaignClick`), or GA4 `collect` with `en=cta_click`, or Edge `/ee` with `eventType=web.webinteraction.linkClicks` | `internalCampaign.ctatext`, `internalCampaign.category` | `pe=lnk_o` (Launch) / GA4 event (GTM) / XDM link-click (AEP) |
| Hover family | Same as click family | `hover.element` (Launch) / `link_text` (GTM) / `web.webInteraction.name` (AEP) | same as click family |
| Scroll family | same as above | `scroll.percent` (Launch) / `percent_scrolled` (GTM) / `web.webInteraction.name` (AEP) | **`pe=o` (other) — never `lnk_o`** |
| Form (start) | same as above | `form.name` (Launch) / `form_id` (GTM) / `web.webInteraction.name` (AEP) | `pe=lnk_o` (Launch) / GA4 event (GTM) |
| Form (submit) | same as above | `form.name` (Launch) / `form_id` (GTM) / `web.webInteraction.name` (AEP) | same as start |
| Search | same as above | `search.keyword` (Launch) / `search_term` (GTM) / `siteSearch.term` (AEP) | `pe=lnk_o` (Launch) / GA4 event (GTM) |
| Page load | `s.t()` (Launch) / `page_view` (GTM) / `web.webpagedetails.pageViews` (AEP) | `page.pageName` (+ `page.pageType='errorPage'` on 404) | page-view (no `pe` for Launch) |

---

# 11. Source-of-truth file map

| Concern | File |
|---|---|
| Taxonomy of all subtypes | `backend/data/audit_interaction_registry.json` |
| Blueprint defaults (Launch, GTM, AEP) | `backend/services/tracking_blueprint_defaults.py` |
| Contract generator | `backend/services/tracking_contract_generator.py` |
| Contract comparator | `backend/services/tracking_contract_comparator.py` |
| Heal gap resolver | `backend/services/heal_gap_resolver.py` |
| Goal generator (Define Goals) | `backend/services/goal_generator.py` |
| CTA / phone-whatsapp / image / dropdown / location / click-to-top / hover / form / popup / selection / scroll / navigation / page-load probes | `backend/services/interaction_probes/*.py` and `backend/services/scroll_probes/scroll_subtype_probes.py` |
| 404 / page-load special-case | `backend/services/page404_tracking_engine.py` |
| Discovery collectors | `backend/services/interaction_discovery/collectors/*.py` |
| Frontend mirror | `frontend/lib/tracking-contract.ts`, `frontend/lib/audit-interaction-utils.ts` |
| Heal prerequisite dialog | `frontend/lib/audit-adobe-heal-validation.ts` |
| **Universal contract (schema / algorithm / platform deploy)** | **`docs/tracking-discovery/11-Universal-Contract-Logic.md`** (unchanged) |
| **This document (per-subtype reference)** | **`docs/tracking-discovery/12-Per-Interaction-Reference.md`** |

---

## Appendix A — How to use this document with `11-Universal-Contract-Logic.md`

1. **You are implementing a tag firing.** Open
   `11-Universal-Contract-Logic.md` §6.1–6.3 for the platform you target and
   §7 for the per-subtype event/trigger/beacon matrix.
2. **You are debugging an audit row that is Mistracked.** Open §1–8 of this
   document to find the subtype, identify the probe, and read the audit gap
   → heal instruction for that subtype.
3. **You are adding a new subtype.** Open §13 of
   `11-Universal-Contract-Logic.md` for the 6-step checklist, then add an
   entry to this document under the appropriate category.