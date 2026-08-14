# Interaction UI & log metadata samples (all filter keys)

**Updated:** 2026-08-07  
**Source of keys:** `backend/core/constants/audit_interaction_registry.json`  
**UI column:** Audit Results → **Metadata** (`enrichAuditRow` / `buildScopedInteractionMetadataSummary`)  
**Log block:** crawl `*_details.txt` → `--- METADATA ---` (`metadata_log.py`)

Platforms: **GTM**, **Adobe Launch**, **AEP Web SDK** share the same UI summary shape and the same log block shape.

---

## How to read the samples

| Surface | What you see |
|---------|--------------|
| **UI Metadata column** | One-line prose, e.g. `cta is Sign up section is Hero` |
| **UI Interaction column** | Expected event / contract name (scoped audits), not the control label |
| **Crawl log** | Multi-line `--- METADATA ---` under each interaction |

Keys without a scoped UI rule often show **Not Applicable** in the Metadata column unless structured `element_metadata` is enough for other formatters; the log block still lists key/platform/present.

**Total registry keys listed:** 70 (+ dormant `cta` alias = **71** interaction slots in product docs; CDP active ≈ 67 excluding `pinch_zoom` / `pull_to_refresh` / `long_press`)

---

## Master table — UI Metadata samples

| # | Filter key | Registry label | Category | UI Metadata column (sample) |
|---|------------|----------------|----------|-----------------------------|
| 1 | `forgot_password` | Forgot password | authentication | Not Applicable *(scoped rule)* · Element: "Forgot password" \| Section: "Hero" *(structured fallback)* |
| 2 | `login` | Login | authentication | Not Applicable *(scoped rule)* · Element: "Sign in" \| Section: "Hero" *(structured fallback)* |
| 3 | `otp_verification` | OTP verification | authentication | Not Applicable *(scoped rule)* · Element: "OTP verification" \| Section: "Hero" *(structured fallback)* |
| 4 | `password_toggle` | Password toggle | authentication | Not Applicable *(scoped rule)* · Element: "Password toggle" \| Section: "Hero" *(structured fallback)* |
| 5 | `signup` | Signup | authentication | Not Applicable *(scoped rule)* · Element: "Create account" \| Section: "Hero" *(structured fallback)* |
| 6 | `social_login` | Social login | authentication | Not Applicable *(scoped rule)* · Element: "Social login" \| Section: "Hero" *(structured fallback)* |
| 7 | `button_click` | Button click | click | cta is Sign up section is Hero |
| 8 | `card_click` | Card click | click | cta is Apply Now section is Hero |
| 9 | `click_phone` | Click to phone | click | cta is 1800-123-4567 section is Footer |
| 10 | `click_to_top` | Click to top | click | cta is Back to top section is Hero |
| 11 | `click_whatsapp` | Click to WhatsApp | click | cta is Chat on WhatsApp section is Footer |
| 12 | `image_click` | Image click | click | cta is Hero banner section is Hero |
| 13 | `logo_home` | Logo/Home click | click | cta is Brand logo section is Hero |
| 14 | `text_link` | Text link click | click | cta is Learn more section is Hero |
| 15 | `confirmation_dialogs` | Confirmation dialogs | feedback | Not Applicable *(scoped rule)* · Element: "Confirmation dialogs" \| Section: "Hero" *(structured fallback)* |
| 16 | `error_messages` | Error messages | feedback | Not Applicable *(scoped rule)* · Element: "Error messages" \| Section: "Hero" *(structured fallback)* |
| 17 | `loading_indicators` | Loading indicators | feedback | Not Applicable *(scoped rule)* · Element: "Loading indicators" \| Section: "Hero" *(structured fallback)* |
| 18 | `progress_bars` | Progress bars | feedback | Not Applicable *(scoped rule)* · Element: "Progress bars" \| Section: "Hero" *(structured fallback)* |
| 19 | `success_messages` | Success messages | feedback | Not Applicable *(scoped rule)* · Element: "Success messages" \| Section: "Hero" *(structured fallback)* |
| 20 | `toast_notifications` | Toast notifications | feedback | Not Applicable *(scoped rule)* · Element: "Toast notifications" \| Section: "Hero" *(structured fallback)* |
| 21 | `drag_and_drop` | Drag and drop | gesture | Not Applicable *(scoped rule)* · Element: "Drag and drop" \| Section: "Hero" *(structured fallback)* |
| 22 | `long_press` | Long press | gesture | Not Applicable |
| 23 | `pinch_zoom` | Pinch zoom | gesture | Not Applicable |
| 24 | `pull_to_refresh` | Pull to refresh | gesture | Not Applicable |
| 25 | `swipe` | Swipe | gesture | Not Applicable *(scoped rule)* · Element: "Swipe gallery" \| Section: "Hero" *(structured fallback)* |
| 26 | `hover` | Hover highlight | hover | Not Applicable *(scoped rule)* · Element: "Nav mega-menu" \| Section: "Hero" *(structured fallback)* |
| 27 | `hover_animation` | Hover animation | hover | Not Applicable *(scoped rule)* · Element: "Hover animation" \| Section: "Hero" *(structured fallback)* |
| 28 | `hover_dropdown` | Hover dropdown | hover | Not Applicable *(scoped rule)* · Element: "Hover dropdown" \| Section: "Hero" *(structured fallback)* |
| 29 | `hover_tooltip` | Hover tooltip | hover | Not Applicable *(scoped rule)* · Element: "Hover tooltip" \| Section: "Hero" *(structured fallback)* |
| 30 | `hover_zoom` | Hover zoom | hover | Not Applicable *(scoped rule)* · Element: "Hover zoom" \| Section: "Hero" *(structured fallback)* |
| 31 | `checkbox_selection` | Checkbox selection | input | Not Applicable *(scoped rule)* · Element: "Checkbox selection" \| Section: "Hero" *(structured fallback)* |
| 32 | `date_picker` | Date picker | input | Not Applicable *(scoped rule)* · Element: "Date picker" \| Section: "Hero" *(structured fallback)* |
| 33 | `file_upload` | File upload | input | Not Applicable *(scoped rule)* · Element: "Upload documents" \| Section: "Hero" *(structured fallback)* |
| 34 | `form` | Form | input | form is Contact Us section is Hero |
| 35 | `otp_input` | OTP input | input | Not Applicable *(scoped rule)* · Element: "OTP input" \| Section: "Hero" *(structured fallback)* |
| 36 | `radio_button_selection` | Radio button selection | input | Not Applicable *(scoped rule)* · Element: "Radio button selection" \| Section: "Hero" *(structured fallback)* |
| 37 | `search` | Search input | input | cta is Site search section is Header |
| 38 | `text_input` | Text input | input | Not Applicable *(scoped rule)* · Element: "Text input" \| Section: "Hero" *(structured fallback)* |
| 39 | `carousel_slider` | Carousel/slider | media | Not Applicable *(scoped rule)* · Element: "Carousel/slider" \| Section: "Hero" *(structured fallback)* |
| 40 | `gallery_interaction` | Gallery interaction | media | Not Applicable *(scoped rule)* · Element: "Gallery interaction" \| Section: "Hero" *(structured fallback)* |
| 41 | `hero_banner` | Hero banner interaction | media | Not Applicable *(scoped rule)* · Element: "Hero banner interaction" \| Section: "Hero" *(structured fallback)* |
| 42 | `image_zoom` | Image zoom | media | Not Applicable *(scoped rule)* · Element: "Image zoom" \| Section: "Hero" *(structured fallback)* |
| 43 | `lightbox_interaction` | Lightbox interaction | media | Not Applicable *(scoped rule)* · Element: "Lightbox interaction" \| Section: "Hero" *(structured fallback)* |
| 44 | `video_play_pause` | Video play/pause | media | Not Applicable *(scoped rule)* · Element: "Video play/pause" \| Section: "Hero" *(structured fallback)* |
| 45 | `anchor_link_navigation` | Anchor link navigation | navigation | Not Applicable *(scoped rule)* · Element: "Anchor link navigation" \| Section: "Hero" *(structured fallback)* |
| 46 | `breadcrumb_navigation` | Breadcrumb navigation | navigation | Not Applicable *(scoped rule)* · Element: "Breadcrumb navigation" \| Section: "Hero" *(structured fallback)* |
| 47 | `hamburger_menu` | Hamburger menu | navigation | Not Applicable *(scoped rule)* · Element: "Menu" \| Section: "Hero" *(structured fallback)* |
| 48 | `menu_navigation` | Menu navigation | navigation | Not Applicable *(scoped rule)* · Element: "Menu navigation" \| Section: "Hero" *(structured fallback)* |
| 49 | `pagination` | Pagination | navigation | Not Applicable *(scoped rule)* · Element: "Page 2" \| Section: "Hero" *(structured fallback)* |
| 50 | `sidebar_navigation` | Sidebar navigation | navigation | Not Applicable *(scoped rule)* · Element: "Sidebar navigation" \| Section: "Hero" *(structured fallback)* |
| 51 | `page_load` | Page Load | page_lifecycle | page is https://example.com/products |
| 52 | `alert_popup` | Alert popup | popup_overlay | cta is Cookie notice section is Hero |
| 53 | `fullscreen_overlay` | Full-screen overlay | popup_overlay | cta is Gallery view section is Hero |
| 54 | `modal_interaction` | Modal interaction | popup_overlay | cta is Close offer section is Hero |
| 55 | `popup` | Pop up interaction | popup_overlay | cta is View Profile section is Arun Mehta |
| 56 | `side_drawer` | Side drawer | popup_overlay | cta is Quick links section is Hero |
| 57 | `tooltip` | Tooltip | popup_overlay | cta is Rate info section is Hero |
| 58 | `horizontal_scroll` | Horizontal scroll | scroll | page is https://example.com/products |
| 59 | `infinite_scroll` | Infinite scroll | scroll | page is https://example.com/products |
| 60 | `parallax_scroll` | Parallax scroll | scroll | page is https://example.com/products |
| 61 | `scroll` | Vertical scroll | scroll | page is https://example.com/products |
| 62 | `scroll_reveal_animation` | Scroll reveal animation | scroll | page is https://example.com/products |
| 63 | `sticky_scroll` | Sticky scroll | scroll | page is https://example.com/products |
| 64 | `category_selection` | Category selection | selection | Not Applicable *(scoped rule)* · Element: "Category selection" \| Section: "Hero" *(structured fallback)* |
| 65 | `dropdown` | Dropdown menus | selection | cta is Select account type section is Hero |
| 66 | `filters` | Filters | selection | cta is Filter by category section is Hero |
| 67 | `location` | Location selection | selection | cta is Chennai section is Hero |
| 68 | `multi_select_dropdown` | Multi-select dropdown | selection | Not Applicable *(scoped rule)* · Element: "Multi-select dropdown" \| Section: "Hero" *(structured fallback)* |
| 69 | `sort_selection` | Sort selection | selection | Not Applicable *(scoped rule)* · Element: "Sort selection" \| Section: "Hero" *(structured fallback)* |
| 70 | `tabs` | Tabs | selection | tab is Loans section is Account Details |

---

## Per-interaction detail (UI + log)

### Category: `authentication`

#### `forgot_password` — Forgot password

| Column | Sample |
|--------|--------|
| Interaction type | Forgot password |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Forgot password" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=forgot_password category=authentication platform=aep_websdk present=yes
  label="Forgot password" tag=BUTTON
  selector=#sample-control
  href=/forgot-password
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `login` — Login

| Column | Sample |
|--------|--------|
| Interaction type | Login |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Sign in" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=login category=authentication platform=aep_websdk present=yes
  label="Sign in" tag=BUTTON
  selector=#sample-control
  href=/login
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `otp_verification` — OTP verification

| Column | Sample |
|--------|--------|
| Interaction type | OTP verification |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "OTP verification" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=otp_verification category=authentication platform=aep_websdk present=yes
  label="OTP verification" tag=BUTTON
  selector=#sample-control
  href=/otp-verification
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `password_toggle` — Password toggle

| Column | Sample |
|--------|--------|
| Interaction type | Password toggle |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Password toggle" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=password_toggle category=authentication platform=aep_websdk present=yes
  label="Password toggle" tag=BUTTON
  selector=#sample-control
  href=/password-toggle
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `signup` — Signup

| Column | Sample |
|--------|--------|
| Interaction type | Signup |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Create account" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=signup category=authentication platform=aep_websdk present=yes
  label="Create account" tag=BUTTON
  selector=#sample-control
  href=/signup
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `social_login` — Social login

| Column | Sample |
|--------|--------|
| Interaction type | Social login |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Social login" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=social_login category=authentication platform=aep_websdk present=yes
  label="Social login" tag=BUTTON
  selector=#sample-control
  href=/social-login
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `click`

#### `button_click` — Button click

| Column | Sample |
|--------|--------|
| Interaction type | Button click |
| Metadata (UI) | cta is Sign up section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=button_click category=click platform=aep_websdk present=yes
  label="Sign up" tag=BUTTON
  selector=#sample-control
  href=/button-click
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `card_click` — Card click

| Column | Sample |
|--------|--------|
| Interaction type | Card click |
| Metadata (UI) | cta is Apply Now section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=card_click category=click platform=aep_websdk present=yes
  label="Apply Now" tag=BUTTON
  selector=#sample-control
  href=/card-click
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `click_phone` — Click to phone

| Column | Sample |
|--------|--------|
| Interaction type | Click to phone |
| Metadata (UI) | cta is 1800-123-4567 section is Footer |

**Crawl log sample**

```
--- METADATA ---
  key=click_phone category=click platform=aep_websdk present=yes
  label="1800-123-4567" tag=BUTTON
  selector=#sample-control
  href=/click-phone
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `click_to_top` — Click to top

| Column | Sample |
|--------|--------|
| Interaction type | Click to top |
| Metadata (UI) | cta is Back to top section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=click_to_top category=click platform=aep_websdk present=yes
  label="Back to top" tag=BUTTON
  selector=#sample-control
  href=/click-to-top
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `click_whatsapp` — Click to WhatsApp

| Column | Sample |
|--------|--------|
| Interaction type | Click to WhatsApp |
| Metadata (UI) | cta is Chat on WhatsApp section is Footer |

**Crawl log sample**

```
--- METADATA ---
  key=click_whatsapp category=click platform=aep_websdk present=yes
  label="Chat on WhatsApp" tag=BUTTON
  selector=#sample-control
  href=/click-whatsapp
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `image_click` — Image click

| Column | Sample |
|--------|--------|
| Interaction type | Image click |
| Metadata (UI) | cta is Hero banner section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=image_click category=click platform=aep_websdk present=yes
  label="Hero banner" tag=BUTTON
  selector=#sample-control
  href=/image-click
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `logo_home` — Logo/Home click

| Column | Sample |
|--------|--------|
| Interaction type | Logo/Home click |
| Metadata (UI) | cta is Brand logo section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=logo_home category=click platform=aep_websdk present=yes
  label="Brand logo" tag=BUTTON
  selector=#sample-control
  href=/logo-home
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `text_link` — Text link click

| Column | Sample |
|--------|--------|
| Interaction type | Text link click |
| Metadata (UI) | cta is Learn more section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=text_link category=click platform=aep_websdk present=yes
  label="Learn more" tag=BUTTON
  selector=#sample-control
  href=/text-link
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `feedback`

#### `confirmation_dialogs` — Confirmation dialogs

| Column | Sample |
|--------|--------|
| Interaction type | Confirmation dialogs |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Confirmation dialogs" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=confirmation_dialogs category=feedback platform=aep_websdk present=yes
  label="Confirmation dialogs" tag=BUTTON
  selector=#sample-control
  href=/confirmation-dialogs
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `error_messages` — Error messages

| Column | Sample |
|--------|--------|
| Interaction type | Error messages |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Error messages" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=error_messages category=feedback platform=aep_websdk present=yes
  label="Error messages" tag=BUTTON
  selector=#sample-control
  href=/error-messages
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `loading_indicators` — Loading indicators

| Column | Sample |
|--------|--------|
| Interaction type | Loading indicators |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Loading indicators" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=loading_indicators category=feedback platform=aep_websdk present=yes
  label="Loading indicators" tag=BUTTON
  selector=#sample-control
  href=/loading-indicators
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `progress_bars` — Progress bars

| Column | Sample |
|--------|--------|
| Interaction type | Progress bars |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Progress bars" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=progress_bars category=feedback platform=aep_websdk present=yes
  label="Progress bars" tag=BUTTON
  selector=#sample-control
  href=/progress-bars
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `success_messages` — Success messages

| Column | Sample |
|--------|--------|
| Interaction type | Success messages |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Success messages" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=success_messages category=feedback platform=aep_websdk present=yes
  label="Success messages" tag=BUTTON
  selector=#sample-control
  href=/success-messages
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `toast_notifications` — Toast notifications

| Column | Sample |
|--------|--------|
| Interaction type | Toast notifications |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Toast notifications" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=toast_notifications category=feedback platform=aep_websdk present=yes
  label="Toast notifications" tag=BUTTON
  selector=#sample-control
  href=/toast-notifications
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `gesture`

#### `drag_and_drop` — Drag and drop

| Column | Sample |
|--------|--------|
| Interaction type | Drag and drop |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Drag and drop" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=drag_and_drop category=gesture platform=aep_websdk present=yes
  label="Drag and drop" tag=BUTTON
  selector=#sample-control
  href=/drag-and-drop
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `long_press` — Long press

| Column | Sample |
|--------|--------|
| Interaction type | Long press |
| Metadata (UI) | Not Applicable |

**Crawl log sample**

```
--- METADATA ---
  key=long_press category=gesture platform=aep_websdk present=no
  label="(none)" tag=-
  selector=-
  href=-
  id=- aria_label=- placement_id=-
  section=- action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `pinch_zoom` — Pinch zoom

| Column | Sample |
|--------|--------|
| Interaction type | Pinch zoom |
| Metadata (UI) | Not Applicable |

**Crawl log sample**

```
--- METADATA ---
  key=pinch_zoom category=gesture platform=aep_websdk present=no
  label="(none)" tag=-
  selector=-
  href=-
  id=- aria_label=- placement_id=-
  section=- action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `pull_to_refresh` — Pull to refresh

| Column | Sample |
|--------|--------|
| Interaction type | Pull to refresh |
| Metadata (UI) | Not Applicable |

**Crawl log sample**

```
--- METADATA ---
  key=pull_to_refresh category=gesture platform=aep_websdk present=no
  label="(none)" tag=-
  selector=-
  href=-
  id=- aria_label=- placement_id=-
  section=- action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `swipe` — Swipe

| Column | Sample |
|--------|--------|
| Interaction type | Swipe |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Swipe gallery" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=swipe category=gesture platform=aep_websdk present=yes
  label="Swipe gallery" tag=BUTTON
  selector=#sample-control
  href=/swipe
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `hover`

#### `hover` — Hover highlight

| Column | Sample |
|--------|--------|
| Interaction type | Hover highlight |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Nav mega-menu" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=hover category=hover platform=aep_websdk present=yes
  label="Nav mega-menu" tag=BUTTON
  selector=#sample-control
  href=/hover
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `hover_animation` — Hover animation

| Column | Sample |
|--------|--------|
| Interaction type | Hover animation |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Hover animation" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=hover_animation category=hover platform=aep_websdk present=yes
  label="Hover animation" tag=BUTTON
  selector=#sample-control
  href=/hover-animation
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `hover_dropdown` — Hover dropdown

| Column | Sample |
|--------|--------|
| Interaction type | Hover dropdown |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Hover dropdown" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=hover_dropdown category=hover platform=aep_websdk present=yes
  label="Hover dropdown" tag=BUTTON
  selector=#sample-control
  href=/hover-dropdown
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `hover_tooltip` — Hover tooltip

| Column | Sample |
|--------|--------|
| Interaction type | Hover tooltip |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Hover tooltip" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=hover_tooltip category=hover platform=aep_websdk present=yes
  label="Hover tooltip" tag=BUTTON
  selector=#sample-control
  href=/hover-tooltip
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `hover_zoom` — Hover zoom

| Column | Sample |
|--------|--------|
| Interaction type | Hover zoom |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Hover zoom" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=hover_zoom category=hover platform=aep_websdk present=yes
  label="Hover zoom" tag=BUTTON
  selector=#sample-control
  href=/hover-zoom
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `input`

#### `checkbox_selection` — Checkbox selection

| Column | Sample |
|--------|--------|
| Interaction type | Checkbox selection |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Checkbox selection" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=checkbox_selection category=input platform=aep_websdk present=yes
  label="Checkbox selection" tag=BUTTON
  selector=#sample-control
  href=/checkbox-selection
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `date_picker` — Date picker

| Column | Sample |
|--------|--------|
| Interaction type | Date picker |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Date picker" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=date_picker category=input platform=aep_websdk present=yes
  label="Date picker" tag=BUTTON
  selector=#sample-control
  href=/date-picker
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `file_upload` — File upload

| Column | Sample |
|--------|--------|
| Interaction type | File upload |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Upload documents" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=file_upload category=input platform=aep_websdk present=yes
  label="Upload documents" tag=BUTTON
  selector=#sample-control
  href=/file-upload
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `form` — Form

| Column | Sample |
|--------|--------|
| Interaction type | Form |
| Metadata (UI) | form is Contact Us section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=form category=input platform=aep_websdk present=yes
  label="Contact Us" tag=FORM
  selector=#sample-control
  href=/form
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `otp_input` — OTP input

| Column | Sample |
|--------|--------|
| Interaction type | OTP input |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "OTP input" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=otp_input category=input platform=aep_websdk present=yes
  label="OTP input" tag=BUTTON
  selector=#sample-control
  href=/otp-input
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `radio_button_selection` — Radio button selection

| Column | Sample |
|--------|--------|
| Interaction type | Radio button selection |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Radio button selection" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=radio_button_selection category=input platform=aep_websdk present=yes
  label="Radio button selection" tag=BUTTON
  selector=#sample-control
  href=/radio-button-selection
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `search` — Search input

| Column | Sample |
|--------|--------|
| Interaction type | Search input |
| Metadata (UI) | cta is Site search section is Header |

**Crawl log sample**

```
--- METADATA ---
  key=search category=input platform=aep_websdk present=yes
  label="Site search" tag=BUTTON
  selector=#sample-control
  href=/search
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `text_input` — Text input

| Column | Sample |
|--------|--------|
| Interaction type | Text input |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Text input" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=text_input category=input platform=aep_websdk present=yes
  label="Text input" tag=BUTTON
  selector=#sample-control
  href=/text-input
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `media`

#### `carousel_slider` — Carousel/slider

| Column | Sample |
|--------|--------|
| Interaction type | Carousel/slider |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Carousel/slider" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=carousel_slider category=media platform=aep_websdk present=yes
  label="Carousel/slider" tag=BUTTON
  selector=#sample-control
  href=/carousel-slider
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `gallery_interaction` — Gallery interaction

| Column | Sample |
|--------|--------|
| Interaction type | Gallery interaction |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Gallery interaction" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=gallery_interaction category=media platform=aep_websdk present=yes
  label="Gallery interaction" tag=BUTTON
  selector=#sample-control
  href=/gallery-interaction
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `hero_banner` — Hero banner interaction

| Column | Sample |
|--------|--------|
| Interaction type | Hero banner interaction |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Hero banner interaction" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=hero_banner category=media platform=aep_websdk present=yes
  label="Hero banner interaction" tag=BUTTON
  selector=#sample-control
  href=/hero-banner
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `image_zoom` — Image zoom

| Column | Sample |
|--------|--------|
| Interaction type | Image zoom |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Image zoom" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=image_zoom category=media platform=aep_websdk present=yes
  label="Image zoom" tag=BUTTON
  selector=#sample-control
  href=/image-zoom
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `lightbox_interaction` — Lightbox interaction

| Column | Sample |
|--------|--------|
| Interaction type | Lightbox interaction |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Lightbox interaction" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=lightbox_interaction category=media platform=aep_websdk present=yes
  label="Lightbox interaction" tag=BUTTON
  selector=#sample-control
  href=/lightbox-interaction
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `video_play_pause` — Video play/pause

| Column | Sample |
|--------|--------|
| Interaction type | Video play/pause |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Video play/pause" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=video_play_pause category=media platform=aep_websdk present=yes
  label="Video play/pause" tag=BUTTON
  selector=#sample-control
  href=/video-play-pause
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `navigation`

#### `anchor_link_navigation` — Anchor link navigation

| Column | Sample |
|--------|--------|
| Interaction type | Anchor link navigation |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Anchor link navigation" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=anchor_link_navigation category=navigation platform=aep_websdk present=yes
  label="Anchor link navigation" tag=BUTTON
  selector=#sample-control
  href=/anchor-link-navigation
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `breadcrumb_navigation` — Breadcrumb navigation

| Column | Sample |
|--------|--------|
| Interaction type | Breadcrumb navigation |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Breadcrumb navigation" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=breadcrumb_navigation category=navigation platform=aep_websdk present=yes
  label="Breadcrumb navigation" tag=BUTTON
  selector=#sample-control
  href=/breadcrumb-navigation
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `hamburger_menu` — Hamburger menu

| Column | Sample |
|--------|--------|
| Interaction type | Hamburger menu |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Menu" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=hamburger_menu category=navigation platform=aep_websdk present=yes
  label="Menu" tag=BUTTON
  selector=#sample-control
  href=/hamburger-menu
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `menu_navigation` — Menu navigation

| Column | Sample |
|--------|--------|
| Interaction type | Menu navigation |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Menu navigation" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=menu_navigation category=navigation platform=aep_websdk present=yes
  label="Menu navigation" tag=BUTTON
  selector=#sample-control
  href=/menu-navigation
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `pagination` — Pagination

| Column | Sample |
|--------|--------|
| Interaction type | Pagination |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Page 2" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=pagination category=navigation platform=aep_websdk present=yes
  label="Page 2" tag=BUTTON
  selector=#sample-control
  href=/pagination
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `sidebar_navigation` — Sidebar navigation

| Column | Sample |
|--------|--------|
| Interaction type | Sidebar navigation |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Sidebar navigation" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=sidebar_navigation category=navigation platform=aep_websdk present=yes
  label="Sidebar navigation" tag=BUTTON
  selector=#sample-control
  href=/sidebar-navigation
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `page_lifecycle`

#### `page_load` — Page Load

| Column | Sample |
|--------|--------|
| Interaction type | Page Load |
| Metadata (UI) | page is https://example.com/products |

**Crawl log sample**

```
--- METADATA ---
  key=page_load category=page_lifecycle platform=aep_websdk present=yes
  label="Page Load" tag=BODY
  selector=body
  href=/page-load
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `popup_overlay`

#### `alert_popup` — Alert popup

| Column | Sample |
|--------|--------|
| Interaction type | Alert popup |
| Metadata (UI) | cta is Cookie notice section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=alert_popup category=popup_overlay platform=aep_websdk present=yes
  label="Cookie notice" tag=BUTTON
  selector=#sample-control
  href=/alert-popup
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `fullscreen_overlay` — Full-screen overlay

| Column | Sample |
|--------|--------|
| Interaction type | Full-screen overlay |
| Metadata (UI) | cta is Gallery view section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=fullscreen_overlay category=popup_overlay platform=aep_websdk present=yes
  label="Gallery view" tag=BUTTON
  selector=#sample-control
  href=/fullscreen-overlay
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `modal_interaction` — Modal interaction

| Column | Sample |
|--------|--------|
| Interaction type | Modal interaction |
| Metadata (UI) | cta is Close offer section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=modal_interaction category=popup_overlay platform=aep_websdk present=yes
  label="Close offer" tag=BUTTON
  selector=#sample-control
  href=/modal-interaction
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `popup` — Pop up interaction

| Column | Sample |
|--------|--------|
| Interaction type | Pop up interaction |
| Metadata (UI) | cta is View Profile section is Arun Mehta |

**Crawl log sample**

```
--- METADATA ---
  key=popup category=popup_overlay platform=aep_websdk present=yes
  label="View Profile" tag=BUTTON
  selector=#sample-control
  href=/popup
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `side_drawer` — Side drawer

| Column | Sample |
|--------|--------|
| Interaction type | Side drawer |
| Metadata (UI) | cta is Quick links section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=side_drawer category=popup_overlay platform=aep_websdk present=yes
  label="Quick links" tag=BUTTON
  selector=#sample-control
  href=/side-drawer
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `tooltip` — Tooltip

| Column | Sample |
|--------|--------|
| Interaction type | Tooltip |
| Metadata (UI) | cta is Rate info section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=tooltip category=popup_overlay platform=aep_websdk present=yes
  label="Rate info" tag=BUTTON
  selector=#sample-control
  href=/tooltip
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `scroll`

#### `horizontal_scroll` — Horizontal scroll

| Column | Sample |
|--------|--------|
| Interaction type | Horizontal scroll |
| Metadata (UI) | page is https://example.com/products |

**Crawl log sample**

```
--- METADATA ---
  key=horizontal_scroll category=scroll platform=aep_websdk present=yes
  label="Horizontal scroll" tag=BODY
  selector=body
  href=/horizontal-scroll
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `infinite_scroll` — Infinite scroll

| Column | Sample |
|--------|--------|
| Interaction type | Infinite scroll |
| Metadata (UI) | page is https://example.com/products |

**Crawl log sample**

```
--- METADATA ---
  key=infinite_scroll category=scroll platform=aep_websdk present=yes
  label="Infinite scroll" tag=BODY
  selector=body
  href=/infinite-scroll
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `parallax_scroll` — Parallax scroll

| Column | Sample |
|--------|--------|
| Interaction type | Parallax scroll |
| Metadata (UI) | page is https://example.com/products |

**Crawl log sample**

```
--- METADATA ---
  key=parallax_scroll category=scroll platform=aep_websdk present=yes
  label="Parallax scroll" tag=BODY
  selector=body
  href=/parallax-scroll
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `scroll` — Vertical scroll

| Column | Sample |
|--------|--------|
| Interaction type | Vertical scroll |
| Metadata (UI) | page is https://example.com/products |

**Crawl log sample**

```
--- METADATA ---
  key=scroll category=scroll platform=aep_websdk present=yes
  label="Vertical scroll" tag=BODY
  selector=body
  href=/scroll
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `scroll_reveal_animation` — Scroll reveal animation

| Column | Sample |
|--------|--------|
| Interaction type | Scroll reveal animation |
| Metadata (UI) | page is https://example.com/products |

**Crawl log sample**

```
--- METADATA ---
  key=scroll_reveal_animation category=scroll platform=aep_websdk present=yes
  label="Scroll reveal animation" tag=BODY
  selector=body
  href=/scroll-reveal-animation
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `sticky_scroll` — Sticky scroll

| Column | Sample |
|--------|--------|
| Interaction type | Sticky scroll |
| Metadata (UI) | page is https://example.com/products |

**Crawl log sample**

```
--- METADATA ---
  key=sticky_scroll category=scroll platform=aep_websdk present=yes
  label="Sticky scroll" tag=BODY
  selector=body
  href=/sticky-scroll
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

### Category: `selection`

#### `category_selection` — Category selection

| Column | Sample |
|--------|--------|
| Interaction type | Category selection |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Category selection" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=category_selection category=selection platform=aep_websdk present=yes
  label="Category selection" tag=BUTTON
  selector=#sample-control
  href=/category-selection
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `dropdown` — Dropdown menus

| Column | Sample |
|--------|--------|
| Interaction type | Dropdown menus |
| Metadata (UI) | cta is Select account type section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=dropdown category=selection platform=aep_websdk present=yes
  label="Select account type" tag=BUTTON
  selector=#sample-control
  href=/dropdown
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `filters` — Filters

| Column | Sample |
|--------|--------|
| Interaction type | Filters |
| Metadata (UI) | cta is Filter by category section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=filters category=selection platform=aep_websdk present=yes
  label="Filter by category" tag=BUTTON
  selector=#sample-control
  href=/filters
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `location` — Location selection

| Column | Sample |
|--------|--------|
| Interaction type | Location selection |
| Metadata (UI) | cta is Chennai section is Hero |

**Crawl log sample**

```
--- METADATA ---
  key=location category=selection platform=aep_websdk present=yes
  label="Chennai" tag=BUTTON
  selector=#sample-control
  href=/location
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `multi_select_dropdown` — Multi-select dropdown

| Column | Sample |
|--------|--------|
| Interaction type | Multi-select dropdown |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Multi-select dropdown" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=multi_select_dropdown category=selection platform=aep_websdk present=yes
  label="Multi-select dropdown" tag=BUTTON
  selector=#sample-control
  href=/multi-select-dropdown
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `sort_selection` — Sort selection

| Column | Sample |
|--------|--------|
| Interaction type | Sort selection |
| Metadata (UI) | Not Applicable *(scoped rule)* · Element: "Sort selection" | Section: "Hero" *(structured fallback)* |

**Crawl log sample**

```
--- METADATA ---
  key=sort_selection category=selection platform=aep_websdk present=yes
  label="Sort selection" tag=BUTTON
  selector=#sample-control
  href=/sort-selection
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

#### `tabs` — Tabs

| Column | Sample |
|--------|--------|
| Interaction type | Tabs |
| Metadata (UI) | tab is Loans section is Account Details |

**Crawl log sample**

```
--- METADATA ---
  key=tabs category=selection platform=aep_websdk present=yes
  label="Loans" tag=BUTTON
  selector=#sample-control
  href=/tabs
  id=- aria_label=- placement_id=-
  section=Hero action=- mapped_keys=- uid=- engine=nodriver_cdp
```

---

## UI table mock (one page)

How a few rows look together in Audit Results:

| Interaction type | Interaction | Metadata | Issue type |
|------------------|-------------|----------|------------|
| Button click | `web.webinteraction.linkClicks` | `cta is Sign up section is Hero` | Accurate / PASS |
| Card click | `web.webinteraction.linkClicks` | `cta is Apply Now section is Hero` | Dark Data / FAIL |
| Tabs | `tabInteraction` | `tab is Loans section is Account Details` | Accurate / PASS |
| Form | `formSubmit` | `form is Contact Us section is Hero` | Accurate / PASS |
| Search | `internalSearch` | `cta is Site search section is Header` | Accurate / PASS |
| Page load | `pageView` | `page is https://example.com/products` | Accurate / PASS |
| Scroll | `scroll` | `page is https://example.com/products` | Accurate / PASS |
| Hamburger menu | *(expected contract)* | `Not Applicable` *(if no scoped control meta)* | N/A / INFO |

---

## Related

- Q&A: [`docs/domain/question-and-answer/event-tracking-collector-gaps-qa.md`](../domain/question-and-answer/event-tracking-collector-gaps-qa.md) (Q11)
- Log formatter: `backend/core/interaction/metadata_log.py`
- UI enricher: `frontend/lib/audit-interaction-utils.ts` → `enrichAuditRow`

