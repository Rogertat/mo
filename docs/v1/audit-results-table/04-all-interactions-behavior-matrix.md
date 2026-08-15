# All interactions — sample rows & behavior test matrix

Source registry: `backend/core/constants/audit_interaction_registry.json`

Registry filter keys: **70**. Edge case **#71 Unclassified** covers null `interaction_filter_key`.

## Legend — Behavior test focus

| Code | Meaning |
|---|---|
| `D+H` | FAIL + healable → Select + Heal Now |
| `D` | Dark Data labeling and Technical Fix when key/contract present |
| `M` | WARN → Detail must use Current / Expected |
| `A` | PASS → Technical Fix empty; Select/Heal hidden |
| `N` | INFO Not Present → excluded from live results table |
| `Meta` | Metadata from `element_metadata` / scoped rules (not raw probe counts) |
| `U` | ORPHAN Unutilized labeling |
| `M+Fix` | Mistracked + Technical Fix available |
| `Meta+R` | Runtime classification note and/or Heal Status verifying |
| `Meta+Fix` | Page-URL metadata for scroll + scroll Technical Fix |
| `Fix` | Fallback Technical Fix without Define Goals |
| `Key` | Tracking Event from Control evidence / `control_label` (not tracking count) |
| `H+R` | Heal path then Verification passed in Heal Status |
| `R` | Heal Status shows failed / rolled back after deploy lifecycle |

## Status → Issue Type

| API status | UI Issue Type | In table? |
|---|---|---|
| `PASS` | Accurate | Yes |
| `WARN` | Mistracked | Yes |
| `FAIL` | Dark Data | Yes |
| `ORPHAN` | Unutilized | Yes |
| `INFO` | Not Present | **No** (hidden) |

## Click Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `button_click` | Button click | Shop Now | Placement: header_nav \| Section: "Hero" \| CTA: "Shop Now" | Dark Data | CTA "Shop Now" clicked; no tracking call. | Filter-key / contract snippet | ☑ | Heal Now | — | **D+H** |
| 2 | text_link | Text link click | Read more | Placement: body \| Section: "Articles" \| CTA: "Read more" | Mistracked | Current: event link_click. Expected: internalCampaign. | Snippet with expected event | ☐ | Heal Now | — | **M** |
| 3 | logo_home | Logo/Home click | Home logo | Placement: header \| CTA: "Home" | Dark Data | Logo click; no home nav beacon. | logo_home fallback fix | ☑ | Heal Now | — | **Fix** |
| 4 | click_phone | Click to phone | Call Us | Placement: header_nav \| Section: "Contact" \| CTA: "Call Us" | Accurate | tel: click tracked with expected params. | — | — | — | — | **A** |
| 5 | click_whatsapp | Click to WhatsApp | WhatsApp | — | Not Present | No WhatsApp control on page. | — | — | — | — | **N** |
| 6 | click_to_top | Click to top | Back to top | Placement: footer \| CTA: "Back to top" | Dark Data | Control clicked; 0 tracking calls. | Snippet | ☑ | Heal Now | — | **Meta** |
| 7 | card_click | Card click | Product card | Placement: grid \| Section: "Bestsellers" \| CTA: "Product card" | Unutilized | Beacon observed; no XDR/goal expectation. | Optional orphan fix | — / limited | — / limited | — | **U** |
| 8 | image_click | Image click | Matt Black | Placement: gallery \| CTA: "Matt Black" | Dark Data | Image clicked; no collect. | Snippet | ☑ | Heal Now | — | **Key** |

## Hover Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 9 | hover | Hover highlight | Nav item | Control: "Products" \| Section: "Main nav" | Mistracked | Current: hover detected as click. Expected: hover event. | Hover snippet | ☐ | Heal Now | — | **M** |
| 10 | hover_animation | Hover animation | Promo tile | Control: "Summer sale" | Dark Data | Animation hover; no tracking. | Snippet | ☑ | Heal Now | — | **D** |
| 11 | hover_tooltip | Hover tooltip | Help tip | Control: "i" icon | Accurate | Tooltip hover tracked. | — | — | — | — | **A** |
| 12 | hover_dropdown | Hover dropdown | Shop menu | Control: "Shop" \| Section: "Header" | Mistracked | Current: classified hover_dropdown. Runtime override note may append. | Click fix if overridden | ☐ | Heal Now | Verifying… | **Meta+R** |
| 13 | hover_zoom | Hover zoom | Product image | Control: "Zoom image" | Dark Data | Zoom hover; no beacon. | Snippet | ☑ | Heal Now | — | **D** |

## Scroll Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 14 | scroll | Vertical scroll | scroll | page is https://example.com/home | Mistracked | Current: only 25% seen. Expected: 25/50/75/100. | dataLayer scrollDepth steps | ☐ | Heal Now | Published — pending | **Meta+Fix** |
| 15 | horizontal_scroll | Horizontal scroll | scrollHorizontal | page is https://example.com/gallery | Dark Data | Horizontal scroll; no milestone events. | Snippet | ☑ | Heal Now | — | **D** |
| 16 | infinite_scroll | Infinite scroll | infiniteScroll | page is https://example.com/feed | Accurate | Load-more scroll tracked. | — | — | — | — | **A** |
| 17 | sticky_scroll | Sticky scroll | stickyScroll | page is https://example.com/article | Mistracked | Current: sticky engaged without depth. Expected: sticky + depth. | Snippet | ☐ | Heal Now | — | **M** |
| 18 | scroll_reveal_animation | Scroll reveal animation | scrollReveal | page is https://example.com/features | Dark Data | Reveal sections; no animation events. | Snippet | ☑ | Heal Now | — | **D** |
| 19 | parallax_scroll | Parallax scroll | parallaxScroll | page is https://example.com/campaign | Unutilized | Parallax beacons with no goal. | Orphan guidance | — / limited | — / limited | — | **U** |

## Input Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 20 | text_input | Text input | fieldFocus | field is Email \| form is Contact | Dark Data | Email focus; no formstart-style event. | Form/focus snippet | ☑ | Heal Now | — | **D** |
| 21 | search | Search input | search | search is "shoes" \| Section: "Header" | Mistracked | Current: search submit without term. Expected: term param. | Search snippet | ☐ | Heal Now | — | **M** |
| 22 | form | Form | formSubmit | form is Contact Us section is Get in Touch | Dark Data | Submit complete; no collect. | formSubmit snippet | ☑ | Heal Now | Verification passed | **H+R** |
| 23 | checkbox_selection | Checkbox selection | checkboxChange | control is "Subscribe" \| form is Newsletter | Accurate | Checkbox change tracked. | — | — | — | — | **A** |
| 24 | radio_button_selection | Radio button selection | radioSelect | control is "Express shipping" | Mistracked | Current: wrong event name. Expected: radioSelect. | Snippet | ☐ | Heal Now | — | **M** |
| 25 | date_picker | Date picker | dateSelect | control is "Travel date" | Dark Data | Date chosen; no event. | Snippet | ☑ | Heal Now | — | **D** |
| 26 | file_upload | File upload | fileUpload | control is "Resume upload" | Dark Data | File selected; no tracking. | Snippet | ☑ | Heal Now | — | **D** |
| 27 | otp_input | OTP input | otpEntry | control is "OTP" \| Section: "Verify" | Not Present | No OTP field on this page. | — | — | — | — | **N** |

## Selection Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 28 | dropdown | Dropdown menus | dropdownOpen | control is "Size" \| Section: "PDP" | Dark Data | Dropdown opened; 0 calls. | Snippet | ☑ | Heal Now | — | **Meta** |
| 29 | multi_select_dropdown | Multi-select dropdown | multiSelect | control is "Interests" | Mistracked | Current: only first value sent. Expected: all values. | Snippet | ☐ | Heal Now | — | **M** |
| 30 | tabs | Tabs | tabSelect | tab is "Specs" \| Section: "Product" | Accurate | Tab click tracked. | — | — | — | — | **A** |
| 31 | filters | Filters | filterApply | control is "In stock" \| Section: "PLP" | Dark Data | Filter applied; no event. | Snippet | ☑ | Heal Now | — | **D** |
| 32 | sort_selection | Sort selection | sortChange | control is "Price: Low to High" | Mistracked | Current: sort UI only. Expected: sort event. | Snippet | ☐ | Heal Now | — | **M** |
| 33 | category_selection | Category selection | categorySelect | control is "Electronics" | Dark Data | Category click; no beacon. | Snippet | ☑ | Heal Now | — | **D** |
| 34 | location | Location selection | locationSelect | control is "Chennai store" | Accurate | Location selection tracked. | — | — | — | — | **A** |

## Popup & Overlay Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 35 | popup | Pop up interaction | popupOpen | control is "Newsletter popup" | Dark Data | Popup opened; no event. | Snippet | ☑ | Heal Now | — | **Meta** |
| 36 | modal_interaction | Modal interaction | modalOpen | control is "Quick view" | Mistracked | Current: modal open without close. Expected: open+close. | Snippet | ☐ | Heal Now | — | **M** |
| 37 | alert_popup | Alert popup | alertShow | control is "Session timeout" | Accurate | Alert shown + tracked. | — | — | — | — | **A** |
| 38 | tooltip | Tooltip | tooltipShow | control is "Fee info" | Dark Data | Tooltip shown; no tracking. | Snippet | ☑ | Heal Now | — | **D** |
| 39 | side_drawer | Side drawer | drawerOpen | control is "Cart drawer" | Mistracked | Current: open only. Expected: open+item count. | Snippet | ☐ | Heal Now | Verification failed | **R** |
| 40 | fullscreen_overlay | Full-screen overlay | overlayOpen | control is "Promo takeover" | Unutilized | Overlay beacons without goal. | — | — / limited | — / limited | — | **U** |

## Navigation Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 41 | menu_navigation | Menu navigation | menuClick | control is "About" \| Section: "Primary nav" | Dark Data | Menu item click; no nav event. | Snippet | ☑ | Heal Now | — | **D** |
| 42 | hamburger_menu | Hamburger menu | hamburgerToggle | control is "Menu" | Accurate | Hamburger open tracked. | — | — | — | — | **A** |
| 43 | breadcrumb_navigation | Breadcrumb navigation | breadcrumbClick | control is "Home > Shop" | Mistracked | Current: full path missing. Expected: crumb labels. | Snippet | ☐ | Heal Now | — | **M** |
| 44 | pagination | Pagination | pageNext | control is "Page 2" | Dark Data | Next page; no pagination event. | Snippet | ☑ | Heal Now | — | **D** |
| 45 | sidebar_navigation | Sidebar navigation | sidebarLink | control is "Docs" | Accurate | Sidebar link tracked. | — | — | — | — | **A** |
| 46 | anchor_link_navigation | Anchor link navigation | anchorJump | control is "#pricing" | Dark Data | In-page jump; no event. | Snippet | ☑ | Heal Now | — | **D** |

## Gesture Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 47 | swipe | Swipe | swipeCarousel | control is "Hero carousel" | Dark Data | Swipe detected; no gesture event. | Snippet | ☑ | Heal Now | — | **D** |
| 48 | drag_and_drop | Drag and drop | dragDrop | control is "Upload zone" | Mistracked | Current: drop without file name. Expected: file meta. | Snippet | ☐ | Heal Now | — | **M** |
| 49 | pinch_zoom | Pinch zoom | pinchZoom | control is "Map" | Not Present | No pinch-capable control. | — | — | — | — | **N** |
| 50 | pull_to_refresh | Pull to refresh | pullRefresh | page is https://example.com/m | Dark Data | Pull gesture; no refresh event. | Snippet | ☑ | Heal Now | — | **D** |
| 51 | long_press | Long press | longPress | control is "Product tile" | Accurate | Long press tracked. | — | — | — | — | **A** |

## Media Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 52 | hero_banner | Hero banner interaction | heroCta | Placement: hero \| CTA: "Shop collection" | Dark Data | Hero CTA; no beacon. | Snippet | ☑ | Heal Now | — | **D** |
| 53 | carousel_slider | Carousel/slider | carouselSlide | control is "Slide 2" | Mistracked | Current: slide change without index. Expected: slide index. | Snippet | ☐ | Heal Now | — | **M** |
| 54 | video_play_pause | Video play/pause | videoPlay | control is "Brand film" | Dark Data | Play clicked; no video event. | Video snippet | ☑ | Heal Now | — | **D** |
| 55 | image_zoom | Image zoom | imageZoom | control is "Zoom" | Accurate | Zoom tracked. | — | — | — | — | **A** |
| 56 | lightbox_interaction | Lightbox interaction | lightboxOpen | control is "Gallery image 3" | Mistracked | Current: open without image id. Expected: image id. | Snippet | ☐ | Heal Now | — | **M** |
| 57 | gallery_interaction | Gallery interaction | galleryNav | control is "Next image" | Unutilized | Gallery events with no goal. | — | — / limited | — / limited | — | **U** |

## Feedback Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 58 | loading_indicators | Loading indicators | loadingShow | control is "Checkout spinner" | Accurate | Loading state observed/tracked. | — | — | — | — | **A** |
| 59 | progress_bars | Progress bars | progressUpdate | control is "Profile 60%" | Dark Data | Progress changed; no event. | Snippet | ☑ | Heal Now | — | **D** |
| 60 | success_messages | Success messages | successToast | control is "Order placed" | Mistracked | Current: success UI only. Expected: conversion event. | Snippet | ☐ | Heal Now | — | **M** |
| 61 | error_messages | Error messages | formError | control is "Invalid email" | Dark Data | Error shown; no field_error event. | Snippet | ☑ | Heal Now | — | **D** |
| 62 | toast_notifications | Toast notifications | toastShow | control is "Item added" | Accurate | Toast tracked. | — | — | — | — | **A** |
| 63 | confirmation_dialogs | Confirmation dialogs | confirmYes | control is "Delete item?" | Mistracked | Current: confirm open only. Expected: yes/no outcome. | Snippet | ☐ | Heal Now | Rolled back | **R** |

## Authentication Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 64 | login | Login | loginSubmit | form is Login \| Section: "Auth" | Dark Data | Login submit; no auth event. | Auth/login snippet | ☑ | Heal Now | — | **D+H** |
| 65 | signup | Signup | signupSubmit | form is Signup | Mistracked | Current: signup without method. Expected: method param. | Snippet | ☐ | Heal Now | — | **M** |
| 66 | password_toggle | Password toggle | passwordToggle | control is "Show password" | Accurate | Toggle tracked (if in scope). | — | — | — | — | **A** |
| 67 | otp_verification | OTP verification | otpVerify | control is "Verify OTP" | Dark Data | OTP verify; no event. | Snippet | ☑ | Heal Now | — | **D** |
| 68 | forgot_password | Forgot password | forgotPassword | control is "Forgot password?" | Dark Data | Link click; no event. | Snippet | ☑ | Heal Now | — | **D** |
| 69 | social_login | Social login | googleLogin | control is "Continue with Google" | Not Present | No social login on page. | — | — | — | — | **N** |

## Page Lifecycle Interactions

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 70 | page_load | Page Load | page_view | page is https://example.com/home | Accurate | Page view detected. | — | — | — | — | **A** |

## Edge case

| # | Key | Interaction Type | Tracking Event | Metadata | Issue Type | Detail | Technical Fix | Select | Auto Heal | Heal Status | Behavior test |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 71 | *(null)* | Unclassified | Issue / scenario title | Weak / Not Applicable | Dark Data | Finding with null filter key. | Often empty (no key/contract) | — | Hidden if `heal_supported=false` | — | **Key** |

## Per-row assertion template

```text
GIVEN scenario with interaction_filter_key = <key>
  AND status = <PASS|WARN|FAIL|ORPHAN|INFO>
WHEN results table builds the row
THEN Interaction Type = registry label (or Unclassified if null)
 AND Tracking Event = control/event (not probe counts / HTML)
 AND Metadata = CTA/form/tab context OR page URL (scroll/page_load)
 AND Issue Type = Johari label
 AND Detail = plain / Current+Expected for WARN
 AND Technical Fix = only for FAIL|WARN|ORPHAN when contract or key exists
 AND Select/Auto Heal = only healable FAIL|WARN (not INFO, not Tag Scan)
 AND Heal Status = from heal records only after deploy/verify
```

## Related docs

- [README](./README.md)
- [Table flow & columns](./01-table-flow-and-columns.md)
- [Column behavior tests](./02-column-behavior-test-cases.md)
- [Sample tables](./03-sample-tables.md)
- Implementation guide: [../audit-results-71-interaction-types-implementation.md](../audit-results-71-interaction-types-implementation.md)
