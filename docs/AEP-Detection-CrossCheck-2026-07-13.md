# AEP Detection Cross-Check — 2026-07-13

> Faithful export of what the system detected, page by page — no comparison, no
> coverage judgment (an independent inventory is being built separately). Engine:
> the real `AepWebSdkAuditEngine` driven in-process (identical engine, scope runner
> and discovery mode to the UI wizard's audit), with ALL 70 interaction types
> selected. Property state during the run: 0 enabled rules (verified before start),
> so statuses reflect auto-collection and page instrumentation only. Raw rows +
> discovery logs: `logs/aep-interaction-tests/2026-07-13/cross-check/<page>/`.

Run started 2026-07-13T06:32:40.

## Page: home

URL audited: `https://xerabankaep.xerago.com/`

| Main category | Sub-interaction | Status | Scenario row | Element / selector matched |
|---|---|---|---|---|
| Page Lifecycle Interactions | **Page Load** | FAIL | 404 Error Page Tagging | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Event Payloads (events[].xdm) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Interact Calls (active tracking) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /interact or /ee Requests | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP Config ID (datastream) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | FAIL | AEP Page View (web.webPageDetails.pageViews.value=1) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | window.alloy AND Launch (_satellite) | `(page-level)` |
| Click Interactions | **Button click** | PASS | AEP Click Tracking (web.webInteraction.linkClicks) | `(page-level)` |
| Click Interactions | **Text link click** | INFO | Text link click — not found on page | `(page-level)` |
| Click Interactions | **Logo/Home click** | INFO | Logo/Home click — not found on page | `(page-level)` |
| Click Interactions | **Click to phone** | PASS | Click to Phone Tracking | `+91 1800 123 4567` |
| Click Interactions | **Click to WhatsApp** | PASS | Click to WhatsApp Tracking | `Chat with us on WhatsApp` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Scroll to top` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Back to top` |
| Click Interactions | **Card click** | INFO | Card click — not found on page | `(page-level)` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Image link` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Xera Bank — Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `About Us` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `a.logo-link` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `img` |
| Hover Interactions | **Hover tooltip** | INFO | Hover tooltip — not found on page | `(page-level)` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Scroll Interactions | **Vertical scroll** | FAIL | AEP Scroll Depth Tracking | `Scroll depth` |
| Scroll Interactions | **Horizontal scroll** | FAIL | Horizontal Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Infinite scroll** | PASS | Infinite Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Sticky scroll** | PASS | Sticky Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Scroll reveal animation** | PASS | Scroll Reveal Animation Tracking | `(page-level)` |
| Scroll Interactions | **Parallax scroll** | PASS | Parallax Scroll Tracking | `(page-level)` |
| Input Interactions | **Text input** | INFO | Text input — not found on page | `(page-level)` |
| Input Interactions | **Search input** | INFO | AEP Internal Search Tracking | `(page-level)` |
| Input Interactions | **Search input** | FAIL | Internal Search Tracking | `Site search` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Start Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Submit Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form View - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Checkbox selection** | INFO | Checkbox selection — not found on page | `(page-level)` |
| Input Interactions | **Radio button selection** | INFO | Radio button selection — not found on page | `(page-level)` |
| Input Interactions | **Date picker** | INFO | Date picker — not found on page | `(page-level)` |
| Input Interactions | **File upload** | INFO | File upload — not found on page | `(page-level)` |
| Input Interactions | **OTP input** | INFO | OTP input — not found on page | `(page-level)` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Multi-select dropdown** | INFO | Multi-select dropdown — not found on page | `(page-level)` |
| Selection Interactions | **Tabs** | INFO | Tabs — not found on page | `(page-level)` |
| Selection Interactions | **Filters** | INFO | Filters — not found on page | `(page-level)` |
| Selection Interactions | **Sort selection** | INFO | Sort selection — not found on page | `(page-level)` |
| Selection Interactions | **Category selection** | INFO | Category selection — not found on page | `(page-level)` |
| Selection Interactions | **Location selection** | INFO | Location selection — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Pop up interaction** | INFO | Pop up interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Modal interaction** | FAIL | Modal Interaction Tracking | `× Still exploring? We can help.  Chat with our team or browse our most` |
| Popup & Overlay Interactions | **Alert popup** | INFO | Alert popup — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Tooltip** | INFO | Tooltip — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Side drawer** | INFO | Side drawer — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Full-screen overlay** | INFO | Full-screen overlay — not found on page | `(page-level)` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `Home` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `About Us` |
| Navigation Interactions | **Hamburger menu** | INFO | Hamburger menu — not found on page | `(page-level)` |
| Navigation Interactions | **Breadcrumb navigation** | INFO | Breadcrumb navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Pagination** | INFO | Pagination — not found on page | `(page-level)` |
| Navigation Interactions | **Sidebar navigation** | INFO | Sidebar navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Anchor link navigation** | INFO | Anchor link navigation — not found on page | `(page-level)` |
| Gesture Interactions | **Swipe** | FAIL | Swipe Tracking | `Smart Savings That Grow With You  Earn up to 7.5% p.a. on our premium` |
| Gesture Interactions | **Swipe** | FAIL | Swipe Tracking | `Smart Savings That Grow With You  Earn up to 7.5% p.a. on our premium` |
| Gesture Interactions | **Drag and drop** | INFO | Drag and drop — not found on page | `(page-level)` |
| Gesture Interactions | **Pinch zoom** | INFO | Pinch zoom — not found on page | `(page-level)` |
| Gesture Interactions | **Pull to refresh** | INFO | Pull to refresh — not found on page | `(page-level)` |
| Gesture Interactions | **Long press** | INFO | Long press — not found on page | `(page-level)` |
| Media Interactions | **Hero banner interaction** | INFO | Hero banner interaction — not found on page | `(page-level)` |
| Media Interactions | **Carousel/slider** | FAIL | Carousel Slider Tracking | `›` |
| Media Interactions | **Video play/pause** | INFO | Video play/pause — not found on page | `(page-level)` |
| Media Interactions | **Image zoom** | INFO | Image zoom — not found on page | `(page-level)` |
| Media Interactions | **Lightbox interaction** | INFO | Lightbox interaction — not found on page | `(page-level)` |
| Media Interactions | **Gallery interaction** | INFO | Gallery interaction — not found on page | `(page-level)` |
| Feedback Interactions | **Loading indicators** | INFO | Loading indicators — not found on page | `(page-level)` |
| Feedback Interactions | **Progress bars** | INFO | Progress bars — not found on page | `(page-level)` |
| Feedback Interactions | **Success messages** | INFO | Success messages — not found on page | `(page-level)` |
| Feedback Interactions | **Error messages** | INFO | Error messages — not found on page | `(page-level)` |
| Feedback Interactions | **Toast notifications** | INFO | Toast notifications — not found on page | `(page-level)` |
| Feedback Interactions | **Confirmation dialogs** | INFO | Confirmation dialogs — not found on page | `(page-level)` |
| Authentication Interactions | **Login** | INFO | Login — not found on page | `(page-level)` |
| Authentication Interactions | **Signup** | INFO | Signup — not found on page | `(page-level)` |
| Authentication Interactions | **Password toggle** | INFO | Password toggle — not found on page | `(page-level)` |
| Authentication Interactions | **OTP verification** | INFO | OTP verification — not found on page | `(page-level)` |
| Authentication Interactions | **Forgot password** | INFO | Forgot password — not found on page | `(page-level)` |
| Authentication Interactions | **Social login** | INFO | Social login — not found on page | `(page-level)` |

Rows produced: **94**

### Discovery-phase notes (from the engine's own logs)

- Collector candidates: link=17, button=20, image_link=1, hover_subtype=8, scroll_signal=2, form=1, search=1
- Discovery summary: total=38, classified=38, unclassified/dropped=0
- Probes that matched **no element** on this page: alert_popup, anchor_link_navigation, breadcrumb_navigation, category_selection, checkbox_selection, confirmation_dialogs, date_picker, drag_and_drop, error_messages, file_upload, filters, forgot_password, fullscreen_overlay, gallery_interaction, hamburger_menu, hover_tooltip, hover_zoom, image_zoom, lightbox_interaction, loading_indicators, login, long_press, multi_select_dropdown, otp_input, otp_verification, pagination, password_toggle, pinch_zoom, progress_bars, pull_to_refresh, radio_button_selection, side_drawer, sidebar_navigation, signup, social_login, sort_selection, success_messages, tabs, text_input, toast_notifications, tooltip, video_play_pause


## Page: about

URL audited: `https://xerabankaep.xerago.com/about.html`

| Main category | Sub-interaction | Status | Scenario row | Element / selector matched |
|---|---|---|---|---|
| Page Lifecycle Interactions | **Page Load** | FAIL | 404 Error Page Tagging | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Event Payloads (events[].xdm) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Interact Calls (active tracking) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /interact or /ee Requests | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP Config ID (datastream) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | FAIL | AEP Page View (web.webPageDetails.pageViews.value=1) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | window.alloy AND Launch (_satellite) | `(page-level)` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Help & Support ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Open search | `button[aria-label="Open search"]` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Products ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Subscribe | `button.btn.btn-primary` |
| Click Interactions | **Text link click** | PASS | AEP Button Click - +91 1800 123 4567 | `a[href="tel:+9118001234567"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - About Us | `a.active` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - About Us | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Blog | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Blog & News | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Chat on WhatsApp | `a[href="https://wa.me/911800123456?text=Hello%2C%20I%27d%20like%20to%2` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Contact | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Current Account | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home Loan | `a[href="products.html#home-loan"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Personal Loan | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Savings Account | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera BANK | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera Bank — Home | `a[aria-label="Xera Bank — Home"]` |
| Click Interactions | **Click to phone** | PASS | Click to Phone Tracking | `+91 1800 123 4567` |
| Click Interactions | **Click to WhatsApp** | PASS | Click to WhatsApp Tracking | `Chat on WhatsApp` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Back to top` |
| Click Interactions | **Card click** | FAIL | AEP Button Click - VIEW PROFILE | `div[data-leader-id="1"]` |
| Click Interactions | **Card click** | FAIL | AEP Button Click - VIEW PROFILE | `div[data-leader-id="2"]` |
| Click Interactions | **Card click** | FAIL | AEP Button Click - VIEW PROFILE | `div[data-leader-id="3"]` |
| Click Interactions | **Card click** | FAIL | AEP Button Click - VIEW PROFILE | `div[data-leader-id="4"]` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Image link` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Image link` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Image link` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Xera Bank — Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `About Us` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `a.logo-link` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `img` |
| Hover Interactions | **Hover tooltip** | INFO | Hover tooltip — not found on page | `(page-level)` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Scroll Interactions | **Vertical scroll** | FAIL | AEP Scroll Depth Tracking | `Scroll depth` |
| Scroll Interactions | **Horizontal scroll** | FAIL | Horizontal Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Infinite scroll** | PASS | Infinite Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Sticky scroll** | PASS | Sticky Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Scroll reveal animation** | PASS | Scroll Reveal Animation Tracking | `(page-level)` |
| Scroll Interactions | **Parallax scroll** | PASS | Parallax Scroll Tracking | `(page-level)` |
| Input Interactions | **Text input** | INFO | Text input — not found on page | `(page-level)` |
| Input Interactions | **Search input** | INFO | AEP Internal Search Tracking | `(page-level)` |
| Input Interactions | **Search input** | FAIL | Internal Search Tracking | `Site search` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Start Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Submit Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form View - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Checkbox selection** | INFO | Checkbox selection — not found on page | `(page-level)` |
| Input Interactions | **Radio button selection** | INFO | Radio button selection — not found on page | `(page-level)` |
| Input Interactions | **Date picker** | INFO | Date picker — not found on page | `(page-level)` |
| Input Interactions | **File upload** | INFO | File upload — not found on page | `(page-level)` |
| Input Interactions | **OTP input** | INFO | OTP input — not found on page | `(page-level)` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Multi-select dropdown** | INFO | Multi-select dropdown — not found on page | `(page-level)` |
| Selection Interactions | **Tabs** | INFO | Tabs — not found on page | `(page-level)` |
| Selection Interactions | **Filters** | INFO | Filters — not found on page | `(page-level)` |
| Selection Interactions | **Sort selection** | INFO | Sort selection — not found on page | `(page-level)` |
| Selection Interactions | **Category selection** | INFO | Category selection — not found on page | `(page-level)` |
| Selection Interactions | **Location selection** | INFO | Location selection — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Pop up interaction** | INFO | Pop up interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Modal interaction** | INFO | Modal interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Alert popup** | INFO | Alert popup — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Tooltip** | INFO | Tooltip — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Side drawer** | INFO | Side drawer — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Full-screen overlay** | INFO | Full-screen overlay — not found on page | `(page-level)` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `Home` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `About Us` |
| Navigation Interactions | **Hamburger menu** | INFO | Hamburger menu — not found on page | `(page-level)` |
| Navigation Interactions | **Breadcrumb navigation** | INFO | Breadcrumb navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Pagination** | INFO | Pagination — not found on page | `(page-level)` |
| Navigation Interactions | **Sidebar navigation** | INFO | Sidebar navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Anchor link navigation** | INFO | Anchor link navigation — not found on page | `(page-level)` |
| Gesture Interactions | **Swipe** | INFO | Swipe — not found on page | `(page-level)` |
| Gesture Interactions | **Drag and drop** | INFO | Drag and drop — not found on page | `(page-level)` |
| Gesture Interactions | **Pinch zoom** | INFO | Pinch zoom — not found on page | `(page-level)` |
| Gesture Interactions | **Pull to refresh** | INFO | Pull to refresh — not found on page | `(page-level)` |
| Gesture Interactions | **Long press** | INFO | Long press — not found on page | `(page-level)` |
| Media Interactions | **Hero banner interaction** | INFO | Hero banner interaction — not found on page | `(page-level)` |
| Media Interactions | **Carousel/slider** | INFO | Carousel/slider — not found on page | `(page-level)` |
| Media Interactions | **Video play/pause** | INFO | Video play/pause — not found on page | `(page-level)` |
| Media Interactions | **Image zoom** | INFO | Image zoom — not found on page | `(page-level)` |
| Media Interactions | **Lightbox interaction** | INFO | Lightbox interaction — not found on page | `(page-level)` |
| Media Interactions | **Gallery interaction** | INFO | Gallery interaction — not found on page | `(page-level)` |
| Feedback Interactions | **Loading indicators** | INFO | Loading indicators — not found on page | `(page-level)` |
| Feedback Interactions | **Progress bars** | INFO | Progress bars — not found on page | `(page-level)` |
| Feedback Interactions | **Success messages** | INFO | Success messages — not found on page | `(page-level)` |
| Feedback Interactions | **Error messages** | INFO | Error messages — not found on page | `(page-level)` |
| Feedback Interactions | **Toast notifications** | INFO | Toast notifications — not found on page | `(page-level)` |
| Feedback Interactions | **Confirmation dialogs** | INFO | Confirmation dialogs — not found on page | `(page-level)` |
| Authentication Interactions | **Login** | INFO | Login — not found on page | `(page-level)` |
| Authentication Interactions | **Signup** | INFO | Signup — not found on page | `(page-level)` |
| Authentication Interactions | **Password toggle** | INFO | Password toggle — not found on page | `(page-level)` |
| Authentication Interactions | **OTP verification** | INFO | OTP verification — not found on page | `(page-level)` |
| Authentication Interactions | **Forgot password** | INFO | Forgot password — not found on page | `(page-level)` |
| Authentication Interactions | **Social login** | INFO | Social login — not found on page | `(page-level)` |

Rows produced: **112**

### Discovery-phase notes (from the engine's own logs)

- Collector candidates: link=16, button=10, image_link=5, hover_subtype=8, scroll_signal=2, form=1, search=1
- Discovery summary: total=35, classified=35, unclassified/dropped=0
- Probes that matched **no element** on this page: alert_popup, anchor_link_navigation, breadcrumb_navigation, carousel_slider, category_selection, checkbox_selection, confirmation_dialogs, date_picker, drag_and_drop, error_messages, file_upload, filters, forgot_password, fullscreen_overlay, gallery_interaction, hamburger_menu, hover_tooltip, hover_zoom, image_zoom, lightbox_interaction, loading_indicators, login, long_press, modal_interaction, multi_select_dropdown, otp_input, otp_verification, pagination, password_toggle, pinch_zoom, progress_bars, pull_to_refresh, radio_button_selection, side_drawer, sidebar_navigation, signup, social_login, sort_selection, success_messages, swipe, tabs, text_input, toast_notifications, tooltip, video_play_pause


## Page: account

URL audited: `https://xerabankaep.xerago.com/account.html`

| Main category | Sub-interaction | Status | Scenario row | Element / selector matched |
|---|---|---|---|---|
| Page Lifecycle Interactions | **Page Load** | FAIL | 404 Error Page Tagging | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Event Payloads (events[].xdm) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Interact Calls (active tracking) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /interact or /ee Requests | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP Config ID (datastream) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | FAIL | AEP Page View (web.webPageDetails.pageViews.value=1) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | window.alloy AND Launch (_satellite) | `(page-level)` |
| Click Interactions | **Button click** | PASS | AEP Click Tracking (web.webInteraction.linkClicks) | `(page-level)` |
| Click Interactions | **Text link click** | INFO | Text link click — not found on page | `(page-level)` |
| Click Interactions | **Logo/Home click** | INFO | Logo/Home click — not found on page | `(page-level)` |
| Click Interactions | **Click to phone** | PASS | Click to Phone Tracking | `+91 1800 123 4567` |
| Click Interactions | **Click to WhatsApp** | PASS | Click to WhatsApp Tracking | `Chat with us on WhatsApp` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Scroll to top` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Back to top` |
| Click Interactions | **Card click** | INFO | Card click — not found on page | `(page-level)` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Image link` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Xera Bank — Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `About Us` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `a.logo-link` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `img` |
| Hover Interactions | **Hover tooltip** | INFO | Hover tooltip — not found on page | `(page-level)` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Scroll Interactions | **Vertical scroll** | FAIL | AEP Scroll Depth Tracking | `Scroll depth` |
| Scroll Interactions | **Horizontal scroll** | FAIL | Horizontal Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Infinite scroll** | PASS | Infinite Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Sticky scroll** | PASS | Sticky Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Scroll reveal animation** | PASS | Scroll Reveal Animation Tracking | `(page-level)` |
| Scroll Interactions | **Parallax scroll** | PASS | Parallax Scroll Tracking | `(page-level)` |
| Input Interactions | **Text input** | INFO | Text input — not found on page | `(page-level)` |
| Input Interactions | **Search input** | INFO | AEP Internal Search Tracking | `(page-level)` |
| Input Interactions | **Search input** | FAIL | Internal Search Tracking | `Site search` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Start Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Submit Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form View - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Checkbox selection** | INFO | Checkbox selection — not found on page | `(page-level)` |
| Input Interactions | **Radio button selection** | INFO | Radio button selection — not found on page | `(page-level)` |
| Input Interactions | **Date picker** | INFO | Date picker — not found on page | `(page-level)` |
| Input Interactions | **File upload** | INFO | File upload — not found on page | `(page-level)` |
| Input Interactions | **OTP input** | INFO | OTP input — not found on page | `(page-level)` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Multi-select dropdown** | INFO | Multi-select dropdown — not found on page | `(page-level)` |
| Selection Interactions | **Tabs** | INFO | Tabs — not found on page | `(page-level)` |
| Selection Interactions | **Filters** | INFO | Filters — not found on page | `(page-level)` |
| Selection Interactions | **Sort selection** | INFO | Sort selection — not found on page | `(page-level)` |
| Selection Interactions | **Category selection** | INFO | Category selection — not found on page | `(page-level)` |
| Selection Interactions | **Location selection** | INFO | Location selection — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Pop up interaction** | INFO | Pop up interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Modal interaction** | FAIL | Modal Interaction Tracking | `× Still exploring? We can help.  Chat with our team or browse our most` |
| Popup & Overlay Interactions | **Alert popup** | INFO | Alert popup — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Tooltip** | INFO | Tooltip — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Side drawer** | INFO | Side drawer — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Full-screen overlay** | INFO | Full-screen overlay — not found on page | `(page-level)` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `Home` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `About Us` |
| Navigation Interactions | **Hamburger menu** | INFO | Hamburger menu — not found on page | `(page-level)` |
| Navigation Interactions | **Breadcrumb navigation** | INFO | Breadcrumb navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Pagination** | INFO | Pagination — not found on page | `(page-level)` |
| Navigation Interactions | **Sidebar navigation** | INFO | Sidebar navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Anchor link navigation** | INFO | Anchor link navigation — not found on page | `(page-level)` |
| Gesture Interactions | **Swipe** | FAIL | Swipe Tracking | `Smart Savings That Grow With You  Earn up to 7.5% p.a. on our premium` |
| Gesture Interactions | **Swipe** | FAIL | Swipe Tracking | `Smart Savings That Grow With You  Earn up to 7.5% p.a. on our premium` |
| Gesture Interactions | **Drag and drop** | INFO | Drag and drop — not found on page | `(page-level)` |
| Gesture Interactions | **Pinch zoom** | INFO | Pinch zoom — not found on page | `(page-level)` |
| Gesture Interactions | **Pull to refresh** | INFO | Pull to refresh — not found on page | `(page-level)` |
| Gesture Interactions | **Long press** | INFO | Long press — not found on page | `(page-level)` |
| Media Interactions | **Hero banner interaction** | INFO | Hero banner interaction — not found on page | `(page-level)` |
| Media Interactions | **Carousel/slider** | FAIL | Carousel Slider Tracking | `›` |
| Media Interactions | **Video play/pause** | INFO | Video play/pause — not found on page | `(page-level)` |
| Media Interactions | **Image zoom** | INFO | Image zoom — not found on page | `(page-level)` |
| Media Interactions | **Lightbox interaction** | INFO | Lightbox interaction — not found on page | `(page-level)` |
| Media Interactions | **Gallery interaction** | INFO | Gallery interaction — not found on page | `(page-level)` |
| Feedback Interactions | **Loading indicators** | INFO | Loading indicators — not found on page | `(page-level)` |
| Feedback Interactions | **Progress bars** | INFO | Progress bars — not found on page | `(page-level)` |
| Feedback Interactions | **Success messages** | INFO | Success messages — not found on page | `(page-level)` |
| Feedback Interactions | **Error messages** | INFO | Error messages — not found on page | `(page-level)` |
| Feedback Interactions | **Toast notifications** | INFO | Toast notifications — not found on page | `(page-level)` |
| Feedback Interactions | **Confirmation dialogs** | INFO | Confirmation dialogs — not found on page | `(page-level)` |
| Authentication Interactions | **Login** | INFO | Login — not found on page | `(page-level)` |
| Authentication Interactions | **Signup** | INFO | Signup — not found on page | `(page-level)` |
| Authentication Interactions | **Password toggle** | INFO | Password toggle — not found on page | `(page-level)` |
| Authentication Interactions | **OTP verification** | INFO | OTP verification — not found on page | `(page-level)` |
| Authentication Interactions | **Forgot password** | INFO | Forgot password — not found on page | `(page-level)` |
| Authentication Interactions | **Social login** | INFO | Social login — not found on page | `(page-level)` |

Rows produced: **94**

### Discovery-phase notes (from the engine's own logs)

- Collector candidates: link=17, button=20, image_link=1, hover_subtype=8, scroll_signal=2, form=1, search=1
- Discovery summary: total=38, classified=38, unclassified/dropped=0
- Probes that matched **no element** on this page: alert_popup, anchor_link_navigation, breadcrumb_navigation, category_selection, checkbox_selection, confirmation_dialogs, date_picker, drag_and_drop, error_messages, file_upload, filters, forgot_password, fullscreen_overlay, gallery_interaction, hamburger_menu, hover_tooltip, hover_zoom, image_zoom, lightbox_interaction, loading_indicators, login, long_press, multi_select_dropdown, otp_input, otp_verification, pagination, password_toggle, pinch_zoom, progress_bars, pull_to_refresh, radio_button_selection, side_drawer, sidebar_navigation, signup, social_login, sort_selection, success_messages, tabs, text_input, toast_notifications, tooltip, video_play_pause


## Page: blog

URL audited: `https://xerabankaep.xerago.com/blog.html`

| Main category | Sub-interaction | Status | Scenario row | Element / selector matched |
|---|---|---|---|---|
| Page Lifecycle Interactions | **Page Load** | FAIL | 404 Error Page Tagging | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Event Payloads (events[].xdm) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Interact Calls (active tracking) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /interact or /ee Requests | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP Config ID (datastream) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | FAIL | AEP Page View (web.webPageDetails.pageViews.value=1) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | window.alloy AND Launch (_satellite) | `(page-level)` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Help & Support ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Open search | `button[aria-label="Open search"]` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Products ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Subscribe | `button.btn.btn-primary` |
| Click Interactions | **Text link click** | PASS | AEP Button Click - +91 1800 123 4567 | `a[href="tel:+9118001234567"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - About Us | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Blog | `a.active` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Blog | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Chat on WhatsApp | `a[href="https://wa.me/911800123456?text=Hello%2C%20I%27d%20like%20to%2` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Contact | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home Loan | `a[href="products.html#home-loan"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Read More → | `a[href="blog-article.html"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Read More → | `body > section:nth-of-type(2) > div:nth-of-type(1) > div:nth-of-type(1` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Savings Account | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera BANK | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera Bank — Home | `a[aria-label="Xera Bank — Home"]` |
| Click Interactions | **Click to phone** | PASS | Click to Phone Tracking | `+91 1800 123 4567` |
| Click Interactions | **Click to WhatsApp** | PASS | Click to WhatsApp Tracking | `Chat on WhatsApp` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Scroll to top` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Back to top` |
| Click Interactions | **Card click** | INFO | Card click — not found on page | `(page-level)` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Image link` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Xera Bank — Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `About Us` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `a.logo-link` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `img` |
| Hover Interactions | **Hover tooltip** | INFO | Hover tooltip — not found on page | `(page-level)` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Scroll Interactions | **Vertical scroll** | FAIL | AEP Scroll Depth Tracking | `Scroll depth` |
| Scroll Interactions | **Horizontal scroll** | FAIL | Horizontal Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Infinite scroll** | PASS | Infinite Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Sticky scroll** | PASS | Sticky Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Scroll reveal animation** | PASS | Scroll Reveal Animation Tracking | `(page-level)` |
| Scroll Interactions | **Parallax scroll** | PASS | Parallax Scroll Tracking | `(page-level)` |
| Input Interactions | **Text input** | INFO | Text input — not found on page | `(page-level)` |
| Input Interactions | **Search input** | INFO | AEP Internal Search Tracking | `(page-level)` |
| Input Interactions | **Search input** | FAIL | Internal Search Tracking | `Site search` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Start Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Submit Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form View - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Checkbox selection** | INFO | Checkbox selection — not found on page | `(page-level)` |
| Input Interactions | **Radio button selection** | INFO | Radio button selection — not found on page | `(page-level)` |
| Input Interactions | **Date picker** | INFO | Date picker — not found on page | `(page-level)` |
| Input Interactions | **File upload** | INFO | File upload — not found on page | `(page-level)` |
| Input Interactions | **OTP input** | INFO | OTP input — not found on page | `(page-level)` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Multi-select dropdown** | INFO | Multi-select dropdown — not found on page | `(page-level)` |
| Selection Interactions | **Tabs** | INFO | Tabs — not found on page | `(page-level)` |
| Selection Interactions | **Filters** | INFO | Filters — not found on page | `(page-level)` |
| Selection Interactions | **Sort selection** | INFO | Sort selection — not found on page | `(page-level)` |
| Selection Interactions | **Category selection** | INFO | Category selection — not found on page | `(page-level)` |
| Selection Interactions | **Location selection** | INFO | Location selection — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Pop up interaction** | INFO | Pop up interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Modal interaction** | INFO | Modal interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Alert popup** | INFO | Alert popup — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Tooltip** | INFO | Tooltip — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Side drawer** | INFO | Side drawer — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Full-screen overlay** | INFO | Full-screen overlay — not found on page | `(page-level)` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `Home` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `About Us` |
| Navigation Interactions | **Hamburger menu** | INFO | Hamburger menu — not found on page | `(page-level)` |
| Navigation Interactions | **Breadcrumb navigation** | INFO | Breadcrumb navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Pagination** | INFO | Pagination — not found on page | `(page-level)` |
| Navigation Interactions | **Sidebar navigation** | INFO | Sidebar navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Anchor link navigation** | INFO | Anchor link navigation — not found on page | `(page-level)` |
| Gesture Interactions | **Swipe** | INFO | Swipe — not found on page | `(page-level)` |
| Gesture Interactions | **Drag and drop** | INFO | Drag and drop — not found on page | `(page-level)` |
| Gesture Interactions | **Pinch zoom** | INFO | Pinch zoom — not found on page | `(page-level)` |
| Gesture Interactions | **Pull to refresh** | INFO | Pull to refresh — not found on page | `(page-level)` |
| Gesture Interactions | **Long press** | INFO | Long press — not found on page | `(page-level)` |
| Media Interactions | **Hero banner interaction** | INFO | Hero banner interaction — not found on page | `(page-level)` |
| Media Interactions | **Carousel/slider** | INFO | Carousel/slider — not found on page | `(page-level)` |
| Media Interactions | **Video play/pause** | INFO | Video play/pause — not found on page | `(page-level)` |
| Media Interactions | **Image zoom** | INFO | Image zoom — not found on page | `(page-level)` |
| Media Interactions | **Lightbox interaction** | INFO | Lightbox interaction — not found on page | `(page-level)` |
| Media Interactions | **Gallery interaction** | INFO | Gallery interaction — not found on page | `(page-level)` |
| Feedback Interactions | **Loading indicators** | INFO | Loading indicators — not found on page | `(page-level)` |
| Feedback Interactions | **Progress bars** | INFO | Progress bars — not found on page | `(page-level)` |
| Feedback Interactions | **Success messages** | INFO | Success messages — not found on page | `(page-level)` |
| Feedback Interactions | **Error messages** | INFO | Error messages — not found on page | `(page-level)` |
| Feedback Interactions | **Toast notifications** | INFO | Toast notifications — not found on page | `(page-level)` |
| Feedback Interactions | **Confirmation dialogs** | INFO | Confirmation dialogs — not found on page | `(page-level)` |
| Authentication Interactions | **Login** | INFO | Login — not found on page | `(page-level)` |
| Authentication Interactions | **Signup** | INFO | Signup — not found on page | `(page-level)` |
| Authentication Interactions | **Password toggle** | INFO | Password toggle — not found on page | `(page-level)` |
| Authentication Interactions | **OTP verification** | INFO | OTP verification — not found on page | `(page-level)` |
| Authentication Interactions | **Forgot password** | INFO | Forgot password — not found on page | `(page-level)` |
| Authentication Interactions | **Social login** | INFO | Social login — not found on page | `(page-level)` |

Rows produced: **107**

### Discovery-phase notes (from the engine's own logs)

- Collector candidates: link=17, button=4, image_link=1, hover_subtype=8, scroll_signal=2, form=1, search=1
- Discovery summary: total=27, classified=27, unclassified/dropped=0
- Probes that matched **no element** on this page: alert_popup, anchor_link_navigation, breadcrumb_navigation, carousel_slider, category_selection, checkbox_selection, confirmation_dialogs, date_picker, drag_and_drop, error_messages, file_upload, filters, forgot_password, fullscreen_overlay, gallery_interaction, hamburger_menu, hover_tooltip, hover_zoom, image_zoom, lightbox_interaction, loading_indicators, login, long_press, modal_interaction, multi_select_dropdown, otp_input, otp_verification, pagination, password_toggle, pinch_zoom, progress_bars, pull_to_refresh, radio_button_selection, side_drawer, sidebar_navigation, signup, social_login, sort_selection, success_messages, swipe, tabs, text_input, toast_notifications, tooltip, video_play_pause


## Page: contact

URL audited: `https://xerabankaep.xerago.com/contact.html`

| Main category | Sub-interaction | Status | Scenario row | Element / selector matched |
|---|---|---|---|---|
| Page Lifecycle Interactions | **Page Load** | FAIL | 404 Error Page Tagging | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Event Payloads (events[].xdm) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Interact Calls (active tracking) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /interact or /ee Requests | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP Config ID (datastream) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | FAIL | AEP Page View (web.webPageDetails.pageViews.value=1) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | window.alloy AND Launch (_satellite) | `(page-level)` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Help & Support ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Open search | `button[aria-label="Open search"]` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Products ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Subscribe | `#newsletterForm > button:nth-of-type(1)` |
| Click Interactions | **Text link click** | PASS | AEP Button Click - +91 1800 123 4567 | `a[aria-label="Call us at +91 1800 123 4567"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - +91 1800 123 4567 | `body > section:nth-of-type(2) > div:nth-of-type(1) > div:nth-of-type(2` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - +91 1800 123 4568 | `a[href="tel:+9118001234568"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - +91 1800 123 4569 | `a[href="tel:+9118001234569"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - About Us | `a[href="about.html"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Blog | `a[href="blog.html"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Branch Locator | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Chat on WhatsApp | `a[aria-label="Chat on WhatsApp"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Chat with us on WhatsApp | `body > section:nth-of-type(2) > div:nth-of-type(1) > div:nth-of-type(2` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Contact | `a.active` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Credit Card | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - FAQs | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Grievance Redressal | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home Loan | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Savings Account | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Savings Account page | `#faqs > div:nth-of-type(1) > div:nth-of-type(2) > p:nth-of-type(1) > a` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - View full details | `#faqs > div:nth-of-type(1) > div:nth-of-type(2) > p:nth-of-type(2) > a` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - grievance@xerabank.in | `a[href="mailto:grievance@xerabank.in"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - info@xerabank.in | `a[href="mailto:info@xerabank.in"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - support@xerabank.in | `a[href="mailto:support@xerabank.in"]` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera BANK | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera Bank — Home | `a[aria-label="Xera Bank — Home"]` |
| Click Interactions | **Click to phone** | PASS | Click to Phone Tracking | `+91 1800 123 4567` |
| Click Interactions | **Click to WhatsApp** | PASS | Click to WhatsApp Tracking | `Chat with us on WhatsApp` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Scroll to top` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Back to top` |
| Click Interactions | **Card click** | FAIL | AEP Button Click - Send Message | `#contactForm > button:nth-of-type(1)` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Image link` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Xera Bank — Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `About Us` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `a.logo-link` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `img` |
| Hover Interactions | **Hover tooltip** | FAIL | Hover Tooltip Tracking | `iframe` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Scroll Interactions | **Vertical scroll** | FAIL | AEP Scroll Depth Tracking | `Scroll depth` |
| Scroll Interactions | **Horizontal scroll** | FAIL | Horizontal Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Infinite scroll** | PASS | Infinite Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Sticky scroll** | PASS | Sticky Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Scroll reveal animation** | PASS | Scroll Reveal Animation Tracking | `(page-level)` |
| Scroll Interactions | **Parallax scroll** | PASS | Parallax Scroll Tracking | `(page-level)` |
| Input Interactions | **Text input** | FAIL | Text Input Tracking | `name` |
| Input Interactions | **Text input** | FAIL | Text Input Tracking | `message` |
| Input Interactions | **Search input** | INFO | AEP Internal Search Tracking | `(page-level)` |
| Input Interactions | **Search input** | FAIL | Internal Search Tracking | `Site search` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "branchSearchForm" | `#branchSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "contactForm" | `#contactForm` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "branchSearchForm" | `#branchSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "contactForm" | `#contactForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "branchSearchForm" | `#branchSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "contactForm" | `#contactForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Start Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "branchSearchForm" | `#branchSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "contactForm" | `#contactForm` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Submit Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form View - "branchSearchForm" | `#branchSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form View - "contactForm" | `#contactForm` |
| Input Interactions | **Form** | FAIL | AEP Form View - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Checkbox selection** | INFO | Checkbox selection — not found on page | `(page-level)` |
| Input Interactions | **Radio button selection** | INFO | Radio button selection — not found on page | `(page-level)` |
| Input Interactions | **Date picker** | INFO | Date picker — not found on page | `(page-level)` |
| Input Interactions | **File upload** | INFO | File upload — not found on page | `(page-level)` |
| Input Interactions | **OTP input** | INFO | OTP input — not found on page | `(page-level)` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Multi-select dropdown** | INFO | Multi-select dropdown — not found on page | `(page-level)` |
| Selection Interactions | **Tabs** | INFO | Tabs — not found on page | `(page-level)` |
| Selection Interactions | **Filters** | INFO | Filters — not found on page | `(page-level)` |
| Selection Interactions | **Sort selection** | INFO | Sort selection — not found on page | `(page-level)` |
| Selection Interactions | **Category selection** | INFO | Category selection — not found on page | `(page-level)` |
| Selection Interactions | **Location selection** | INFO | Location selection — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Pop up interaction** | INFO | Pop up interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Modal interaction** | INFO | Modal interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Alert popup** | INFO | Alert popup — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Tooltip** | INFO | Tooltip — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Side drawer** | INFO | Side drawer — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Full-screen overlay** | INFO | Full-screen overlay — not found on page | `(page-level)` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `Home` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `About Us` |
| Navigation Interactions | **Hamburger menu** | INFO | Hamburger menu — not found on page | `(page-level)` |
| Navigation Interactions | **Breadcrumb navigation** | INFO | Breadcrumb navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Pagination** | INFO | Pagination — not found on page | `(page-level)` |
| Navigation Interactions | **Sidebar navigation** | INFO | Sidebar navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Anchor link navigation** | INFO | Anchor link navigation — not found on page | `(page-level)` |
| Gesture Interactions | **Swipe** | INFO | Swipe — not found on page | `(page-level)` |
| Gesture Interactions | **Drag and drop** | INFO | Drag and drop — not found on page | `(page-level)` |
| Gesture Interactions | **Pinch zoom** | INFO | Pinch zoom — not found on page | `(page-level)` |
| Gesture Interactions | **Pull to refresh** | INFO | Pull to refresh — not found on page | `(page-level)` |
| Gesture Interactions | **Long press** | INFO | Long press — not found on page | `(page-level)` |
| Media Interactions | **Hero banner interaction** | FAIL | AEP Button Click - Search | `#branchSearchForm > button:nth-of-type(1)` |
| Media Interactions | **Carousel/slider** | INFO | Carousel/slider — not found on page | `(page-level)` |
| Media Interactions | **Video play/pause** | INFO | Video play/pause — not found on page | `(page-level)` |
| Media Interactions | **Image zoom** | INFO | Image zoom — not found on page | `(page-level)` |
| Media Interactions | **Lightbox interaction** | INFO | Lightbox interaction — not found on page | `(page-level)` |
| Media Interactions | **Gallery interaction** | INFO | Gallery interaction — not found on page | `(page-level)` |
| Feedback Interactions | **Loading indicators** | INFO | Loading indicators — not found on page | `(page-level)` |
| Feedback Interactions | **Progress bars** | INFO | Progress bars — not found on page | `(page-level)` |
| Feedback Interactions | **Success messages** | INFO | Success messages — not found on page | `(page-level)` |
| Feedback Interactions | **Error messages** | INFO | Error messages — not found on page | `(page-level)` |
| Feedback Interactions | **Toast notifications** | INFO | Toast notifications — not found on page | `(page-level)` |
| Feedback Interactions | **Confirmation dialogs** | INFO | Confirmation dialogs — not found on page | `(page-level)` |
| Authentication Interactions | **Login** | INFO | Login — not found on page | `(page-level)` |
| Authentication Interactions | **Signup** | INFO | Signup — not found on page | `(page-level)` |
| Authentication Interactions | **Password toggle** | INFO | Password toggle — not found on page | `(page-level)` |
| Authentication Interactions | **OTP verification** | INFO | OTP verification — not found on page | `(page-level)` |
| Authentication Interactions | **Forgot password** | INFO | Forgot password — not found on page | `(page-level)` |
| Authentication Interactions | **Social login** | INFO | Social login — not found on page | `(page-level)` |

Rows produced: **128**

### Discovery-phase notes (from the engine's own logs)

- Collector candidates: link=16, button=8, image_link=1, hover_subtype=9, scroll_signal=2, form=3, search=1
- Discovery summary: total=36, classified=36, unclassified/dropped=0
- Probes that matched **no element** on this page: alert_popup, anchor_link_navigation, breadcrumb_navigation, carousel_slider, category_selection, checkbox_selection, confirmation_dialogs, date_picker, drag_and_drop, error_messages, file_upload, filters, forgot_password, fullscreen_overlay, gallery_interaction, hamburger_menu, hover_zoom, image_zoom, lightbox_interaction, loading_indicators, login, long_press, modal_interaction, multi_select_dropdown, otp_input, otp_verification, pagination, password_toggle, pinch_zoom, progress_bars, pull_to_refresh, radio_button_selection, side_drawer, sidebar_navigation, signup, social_login, sort_selection, success_messages, swipe, tabs, toast_notifications, tooltip, video_play_pause


## Page: products

URL audited: `https://xerabankaep.xerago.com/products.html`

| Main category | Sub-interaction | Status | Scenario row | Element / selector matched |
|---|---|---|---|---|
| Page Lifecycle Interactions | **Page Load** | FAIL | 404 Error Page Tagging | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Event Payloads (events[].xdm) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Interact Calls (active tracking) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /interact or /ee Requests | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP Config ID (datastream) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | FAIL | AEP Page View (web.webPageDetails.pageViews.value=1) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | window.alloy AND Launch (_satellite) | `(page-level)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Back to top | `button[aria-label="Back to top"]` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Help & Support ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Open search | `button[aria-label="Open search"]` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Products ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Submit | `#applyForm > button:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Subscribe | `#newsletterForm > button:nth-of-type(1)` |
| Click Interactions | **Text link click** | PASS | AEP Button Click - +91 1800 123 4567 | `a[href="tel:+9118001234567"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - About Us | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Blog | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Chat on WhatsApp | `a[href="https://wa.me/911800123456?text=Hello%2C%20I%27d%20like%20to%2` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Contact | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Current Account | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home Loan | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Personal Loan | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Savings Account | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera BANK | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera Bank — Home | `Xera Bank — Home` |
| Click Interactions | **Click to phone** | PASS | Click to Phone Tracking | `+91 1800 123 4567` |
| Click Interactions | **Click to WhatsApp** | PASS | Click to WhatsApp Tracking | `Chat on WhatsApp` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Back to top` |
| Click Interactions | **Card click** | FAIL | AEP Button Click - Apply Now | `button[data-product="savings"]` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Image link` |
| Hover Interactions | **Hover highlight** | INFO | Hover highlight — not found on page | `(page-level)` |
| Hover Interactions | **Hover animation** | INFO | Hover animation — not found on page | `(page-level)` |
| Hover Interactions | **Hover tooltip** | INFO | Hover tooltip — not found on page | `(page-level)` |
| Hover Interactions | **Hover dropdown** | INFO | Hover dropdown — not found on page | `(page-level)` |
| Hover Interactions | **Hover zoom** | INFO | Hover zoom — not found on page | `(page-level)` |
| Scroll Interactions | **Vertical scroll** | FAIL | AEP Scroll Depth Tracking | `Scroll depth` |
| Scroll Interactions | **Horizontal scroll** | FAIL | Horizontal Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Infinite scroll** | PASS | Infinite Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Sticky scroll** | PASS | Sticky Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Scroll reveal animation** | PASS | Scroll Reveal Animation Tracking | `(page-level)` |
| Scroll Interactions | **Parallax scroll** | PASS | Parallax Scroll Tracking | `(page-level)` |
| Input Interactions | **Text input** | INFO | Text input — not found on page | `(page-level)` |
| Input Interactions | **Search input** | INFO | AEP Internal Search Tracking | `(page-level)` |
| Input Interactions | **Search input** | FAIL | Internal Search Tracking | `Site search` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Start Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Submit Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form View - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form View - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Checkbox selection** | INFO | Checkbox selection — not found on page | `(page-level)` |
| Input Interactions | **Radio button selection** | INFO | Radio button selection — not found on page | `(page-level)` |
| Input Interactions | **Date picker** | INFO | Date picker — not found on page | `(page-level)` |
| Input Interactions | **File upload** | INFO | File upload — not found on page | `(page-level)` |
| Input Interactions | **OTP input** | INFO | OTP input — not found on page | `(page-level)` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Multi-select dropdown** | INFO | Multi-select dropdown — not found on page | `(page-level)` |
| Selection Interactions | **Tabs** | INFO | Tabs — not found on page | `(page-level)` |
| Selection Interactions | **Filters** | INFO | Filters — not found on page | `(page-level)` |
| Selection Interactions | **Sort selection** | INFO | Sort selection — not found on page | `(page-level)` |
| Selection Interactions | **Category selection** | INFO | Category selection — not found on page | `(page-level)` |
| Selection Interactions | **Location selection** | INFO | Location selection — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Pop up interaction** | INFO | Pop up interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Modal interaction** | INFO | Modal interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Alert popup** | INFO | Alert popup — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Tooltip** | INFO | Tooltip — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Side drawer** | INFO | Side drawer — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Full-screen overlay** | INFO | Full-screen overlay — not found on page | `(page-level)` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `Home` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `About Us` |
| Navigation Interactions | **Hamburger menu** | INFO | Hamburger menu — not found on page | `(page-level)` |
| Navigation Interactions | **Breadcrumb navigation** | INFO | Breadcrumb navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Pagination** | INFO | Pagination — not found on page | `(page-level)` |
| Navigation Interactions | **Sidebar navigation** | INFO | Sidebar navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Anchor link navigation** | INFO | Anchor link navigation — not found on page | `(page-level)` |
| Gesture Interactions | **Swipe** | INFO | Swipe — not found on page | `(page-level)` |
| Gesture Interactions | **Drag and drop** | INFO | Drag and drop — not found on page | `(page-level)` |
| Gesture Interactions | **Pinch zoom** | INFO | Pinch zoom — not found on page | `(page-level)` |
| Gesture Interactions | **Pull to refresh** | INFO | Pull to refresh — not found on page | `(page-level)` |
| Gesture Interactions | **Long press** | INFO | Long press — not found on page | `(page-level)` |
| Media Interactions | **Hero banner interaction** | FAIL | AEP Button Click - × | `button[aria-label="Close"]` |
| Media Interactions | **Carousel/slider** | INFO | Carousel/slider — not found on page | `(page-level)` |
| Media Interactions | **Video play/pause** | INFO | Video play/pause — not found on page | `(page-level)` |
| Media Interactions | **Image zoom** | INFO | Image zoom — not found on page | `(page-level)` |
| Media Interactions | **Lightbox interaction** | INFO | Lightbox interaction — not found on page | `(page-level)` |
| Media Interactions | **Gallery interaction** | INFO | Gallery interaction — not found on page | `(page-level)` |
| Feedback Interactions | **Loading indicators** | INFO | Loading indicators — not found on page | `(page-level)` |
| Feedback Interactions | **Progress bars** | INFO | Progress bars — not found on page | `(page-level)` |
| Feedback Interactions | **Success messages** | INFO | Success messages — not found on page | `(page-level)` |
| Feedback Interactions | **Error messages** | INFO | Error messages — not found on page | `(page-level)` |
| Feedback Interactions | **Toast notifications** | INFO | Toast notifications — not found on page | `(page-level)` |
| Feedback Interactions | **Confirmation dialogs** | INFO | Confirmation dialogs — not found on page | `(page-level)` |
| Authentication Interactions | **Login** | INFO | Login — not found on page | `(page-level)` |
| Authentication Interactions | **Signup** | INFO | Signup — not found on page | `(page-level)` |
| Authentication Interactions | **Password toggle** | INFO | Password toggle — not found on page | `(page-level)` |
| Authentication Interactions | **OTP verification** | INFO | OTP verification — not found on page | `(page-level)` |
| Authentication Interactions | **Forgot password** | INFO | Forgot password — not found on page | `(page-level)` |
| Authentication Interactions | **Social login** | INFO | Social login — not found on page | `(page-level)` |

Rows produced: **107**

### Discovery-phase notes (from the engine's own logs)

- Collector candidates: link=16, button=20, image_link=1, hover_subtype=8, scroll_signal=1, form=2, search=1
- Discovery summary: total=35, classified=35, unclassified/dropped=0
- Probes that matched **no element** on this page: alert_popup, anchor_link_navigation, breadcrumb_navigation, carousel_slider, category_selection, checkbox_selection, click_whatsapp, confirmation_dialogs, date_picker, drag_and_drop, error_messages, file_upload, filters, forgot_password, fullscreen_overlay, gallery_interaction, hamburger_menu, hover_tooltip, hover_zoom, image_zoom, lightbox_interaction, loading_indicators, login, long_press, modal_interaction, multi_select_dropdown, otp_input, otp_verification, pagination, password_toggle, pinch_zoom, progress_bars, pull_to_refresh, radio_button_selection, side_drawer, sidebar_navigation, signup, social_login, sort_selection, success_messages, swipe, tabs, text_input, toast_notifications, tooltip, video_play_pause


## Page: services

URL audited: `https://xerabankaep.xerago.com/services.html`

| Main category | Sub-interaction | Status | Scenario row | Element / selector matched |
|---|---|---|---|---|
| Page Lifecycle Interactions | **Page Load** | FAIL | 404 Error Page Tagging | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Event Payloads (events[].xdm) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Interact Calls (active tracking) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /interact or /ee Requests | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP Config ID (datastream) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | FAIL | AEP Page View (web.webPageDetails.pageViews.value=1) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | window.alloy AND Launch (_satellite) | `(page-level)` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Help & Support ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Open search | `button[aria-label="Open search"]` |
| Click Interactions | **Button click** | PASS | AEP Button Click - Products ▾ | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Button click** | FAIL | AEP Button Click - Subscribe | `#newsletterForm > button:nth-of-type(1)` |
| Click Interactions | **Text link click** | PASS | AEP Button Click - +91 1800 123 4567 | `a[href="tel:+9118001234567"]` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - About Us | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Blog | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Chat on WhatsApp | `a[href="https://wa.me/911800123456?text=Hello%2C%20I%27d%20like%20to%2` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Contact | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Current Account | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home | `body > header:nth-of-type(1) > div:nth-of-type(1) > ul:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Home Loan | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Personal Loan | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Text link click** | FAIL | AEP Button Click - Savings Account | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera BANK | `body > footer:nth-of-type(1) > div:nth-of-type(1) > div:nth-of-type(1)` |
| Click Interactions | **Logo/Home click** | FAIL | AEP Button Click - Xera Bank — Home | `a[aria-label="Xera Bank — Home"]` |
| Click Interactions | **Click to phone** | PASS | Click to Phone Tracking | `+91 1800 123 4567` |
| Click Interactions | **Click to WhatsApp** | PASS | Click to WhatsApp Tracking | `Chat on WhatsApp` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `Back to top` |
| Click Interactions | **Card click** | FAIL | AEP Button Click - Apply Now | `button[data-product="savings"]` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Image link` |
| Hover Interactions | **Hover highlight** | INFO | Hover highlight — not found on page | `(page-level)` |
| Hover Interactions | **Hover animation** | INFO | Hover animation — not found on page | `(page-level)` |
| Hover Interactions | **Hover tooltip** | INFO | Hover tooltip — not found on page | `(page-level)` |
| Hover Interactions | **Hover dropdown** | INFO | Hover dropdown — not found on page | `(page-level)` |
| Hover Interactions | **Hover zoom** | INFO | Hover zoom — not found on page | `(page-level)` |
| Scroll Interactions | **Vertical scroll** | FAIL | AEP Scroll Depth Tracking | `Scroll depth` |
| Scroll Interactions | **Horizontal scroll** | FAIL | Horizontal Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Infinite scroll** | PASS | Infinite Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Sticky scroll** | PASS | Sticky Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Scroll reveal animation** | PASS | Scroll Reveal Animation Tracking | `(page-level)` |
| Scroll Interactions | **Parallax scroll** | PASS | Parallax Scroll Tracking | `(page-level)` |
| Input Interactions | **Text input** | INFO | Text input — not found on page | `(page-level)` |
| Input Interactions | **Search input** | INFO | AEP Internal Search Tracking | `(page-level)` |
| Input Interactions | **Search input** | FAIL | Internal Search Tracking | `Site search` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Start Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Form** | INFO | AEP Form Submit Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form View - "applyForm" | `#applyForm` |
| Input Interactions | **Form** | FAIL | AEP Form View - "newsletterForm" | `#newsletterForm` |
| Input Interactions | **Checkbox selection** | INFO | Checkbox selection — not found on page | `(page-level)` |
| Input Interactions | **Radio button selection** | INFO | Radio button selection — not found on page | `(page-level)` |
| Input Interactions | **Date picker** | INFO | Date picker — not found on page | `(page-level)` |
| Input Interactions | **File upload** | INFO | File upload — not found on page | `(page-level)` |
| Input Interactions | **OTP input** | INFO | OTP input — not found on page | `(page-level)` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Help & Support ▾` |
| Selection Interactions | **Multi-select dropdown** | INFO | Multi-select dropdown — not found on page | `(page-level)` |
| Selection Interactions | **Tabs** | INFO | Tabs — not found on page | `(page-level)` |
| Selection Interactions | **Filters** | INFO | Filters — not found on page | `(page-level)` |
| Selection Interactions | **Sort selection** | INFO | Sort selection — not found on page | `(page-level)` |
| Selection Interactions | **Category selection** | INFO | Category selection — not found on page | `(page-level)` |
| Selection Interactions | **Location selection** | INFO | Location selection — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Pop up interaction** | INFO | Pop up interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Modal interaction** | INFO | Modal interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Alert popup** | INFO | Alert popup — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Tooltip** | INFO | Tooltip — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Side drawer** | INFO | Side drawer — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Full-screen overlay** | INFO | Full-screen overlay — not found on page | `(page-level)` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `Home` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `About Us` |
| Navigation Interactions | **Hamburger menu** | INFO | Hamburger menu — not found on page | `(page-level)` |
| Navigation Interactions | **Breadcrumb navigation** | INFO | Breadcrumb navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Pagination** | INFO | Pagination — not found on page | `(page-level)` |
| Navigation Interactions | **Sidebar navigation** | INFO | Sidebar navigation — not found on page | `(page-level)` |
| Navigation Interactions | **Anchor link navigation** | INFO | Anchor link navigation — not found on page | `(page-level)` |
| Gesture Interactions | **Swipe** | INFO | Swipe — not found on page | `(page-level)` |
| Gesture Interactions | **Drag and drop** | INFO | Drag and drop — not found on page | `(page-level)` |
| Gesture Interactions | **Pinch zoom** | INFO | Pinch zoom — not found on page | `(page-level)` |
| Gesture Interactions | **Pull to refresh** | INFO | Pull to refresh — not found on page | `(page-level)` |
| Gesture Interactions | **Long press** | INFO | Long press — not found on page | `(page-level)` |
| Media Interactions | **Hero banner interaction** | INFO | Hero banner interaction — not found on page | `(page-level)` |
| Media Interactions | **Carousel/slider** | INFO | Carousel/slider — not found on page | `(page-level)` |
| Media Interactions | **Video play/pause** | INFO | Video play/pause — not found on page | `(page-level)` |
| Media Interactions | **Image zoom** | INFO | Image zoom — not found on page | `(page-level)` |
| Media Interactions | **Lightbox interaction** | INFO | Lightbox interaction — not found on page | `(page-level)` |
| Media Interactions | **Gallery interaction** | INFO | Gallery interaction — not found on page | `(page-level)` |
| Feedback Interactions | **Loading indicators** | INFO | Loading indicators — not found on page | `(page-level)` |
| Feedback Interactions | **Progress bars** | INFO | Progress bars — not found on page | `(page-level)` |
| Feedback Interactions | **Success messages** | INFO | Success messages — not found on page | `(page-level)` |
| Feedback Interactions | **Error messages** | INFO | Error messages — not found on page | `(page-level)` |
| Feedback Interactions | **Toast notifications** | INFO | Toast notifications — not found on page | `(page-level)` |
| Feedback Interactions | **Confirmation dialogs** | INFO | Confirmation dialogs — not found on page | `(page-level)` |
| Authentication Interactions | **Login** | INFO | Login — not found on page | `(page-level)` |
| Authentication Interactions | **Signup** | INFO | Signup — not found on page | `(page-level)` |
| Authentication Interactions | **Password toggle** | INFO | Password toggle — not found on page | `(page-level)` |
| Authentication Interactions | **OTP verification** | INFO | OTP verification — not found on page | `(page-level)` |
| Authentication Interactions | **Forgot password** | INFO | Forgot password — not found on page | `(page-level)` |
| Authentication Interactions | **Social login** | INFO | Social login — not found on page | `(page-level)` |

Rows produced: **105**

### Discovery-phase notes (from the engine's own logs)

- Collector candidates: link=16, button=20, image_link=1, hover_subtype=8, scroll_signal=1, form=2, search=1
- Discovery summary: total=35, classified=35, unclassified/dropped=0
- Probes that matched **no element** on this page: alert_popup, anchor_link_navigation, breadcrumb_navigation, carousel_slider, category_selection, checkbox_selection, click_whatsapp, confirmation_dialogs, date_picker, drag_and_drop, error_messages, file_upload, filters, forgot_password, fullscreen_overlay, gallery_interaction, hamburger_menu, hover_tooltip, hover_zoom, image_zoom, lightbox_interaction, loading_indicators, login, long_press, modal_interaction, multi_select_dropdown, otp_input, otp_verification, pagination, password_toggle, pinch_zoom, progress_bars, pull_to_refresh, radio_button_selection, side_drawer, sidebar_navigation, signup, social_login, sort_selection, success_messages, swipe, tabs, text_input, toast_notifications, tooltip, video_play_pause


## Page: bench-interactions

URL audited: `https://localhost:8443/interactions.html`

| Main category | Sub-interaction | Status | Scenario row | Element / selector matched |
|---|---|---|---|---|
| Page Lifecycle Interactions | **Page Load** | FAIL | 404 Error Page Tagging | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Event Payloads (events[].xdm) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /ee Interact Calls (active tracking) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP /interact or /ee Requests | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | AEP Config ID (datastream) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | FAIL | AEP Page View (web.webPageDetails.pageViews.value=1) | `(page-level)` |
| Page Lifecycle Interactions | **Page Load** | PASS | window.alloy AND Launch (_satellite) | `(page-level)` |
| Click Interactions | **Button click** | PASS | AEP Click Tracking (web.webInteraction.linkClicks) | `(page-level)` |
| Click Interactions | **Text link click** | INFO | Text link click — not found on page | `(page-level)` |
| Click Interactions | **Logo/Home click** | INFO | Logo/Home click — not found on page | `(page-level)` |
| Click Interactions | **Click to phone** | PASS | Click to Phone Tracking | `Call +91 1800 123 4567` |
| Click Interactions | **Click to WhatsApp** | PASS | Click to WhatsApp Tracking | `Chat on WhatsApp` |
| Click Interactions | **Click to top** | FAIL | Click to Top Tracking | `↑ Back to top` |
| Click Interactions | **Card click** | INFO | Card click — not found on page | `(page-level)` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Xera Bank — Home` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Show image 1` |
| Click Interactions | **Image click** | FAIL | Image Click Tracking | `Show image 2` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Xera Bank — Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Home` |
| Hover Interactions | **Hover highlight** | FAIL | Hover Interaction Tracking | `Contact` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `a.logo-link` |
| Hover Interactions | **Hover animation** | FAIL | Hover Animation Tracking | `img` |
| Hover Interactions | **Hover tooltip** | FAIL | Hover Tooltip Tracking | `button#ixPwdToggle` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `button.nav-dropdown-toggle` |
| Hover Interactions | **Hover dropdown** | FAIL | Hover Dropdown Tracking | `div.nav-dropdown` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Hover Interactions | **Hover zoom** | FAIL | Hover Zoom Tracking | `[class*="zoom"], [class*="magnify"], img, a:has(img)` |
| Scroll Interactions | **Vertical scroll** | FAIL | AEP Scroll Depth Tracking | `Scroll depth` |
| Scroll Interactions | **Horizontal scroll** | FAIL | Horizontal Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Infinite scroll** | WARN | Infinite Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Sticky scroll** | FAIL | Sticky Scroll Tracking | `(page-level)` |
| Scroll Interactions | **Scroll reveal animation** | WARN | Scroll Reveal Animation Tracking | `(page-level)` |
| Scroll Interactions | **Parallax scroll** | WARN | Parallax Scroll Tracking | `(page-level)` |
| Input Interactions | **Text input** | FAIL | Text Input Tracking | `ixTextInput` |
| Input Interactions | **Text input** | FAIL | Text Input Tracking | `OTP digit 1` |
| Input Interactions | **Search input** | INFO | AEP Internal Search Tracking | `(page-level)` |
| Input Interactions | **Search input** | FAIL | Internal Search Tracking | `Site search` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "ixLoginForm" | `#ixLoginForm` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "ixSearchForm" | `#ixSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form Abandon - "ixSignupForm" | `#ixSignupForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "ixLoginForm" | `#ixLoginForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "ixSearchForm" | `#ixSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form Field Error - "ixSignupForm" | `#ixSignupForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "ixLoginForm" | `#ixLoginForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "ixSearchForm" | `#ixSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form Start - "ixSignupForm" | `#ixSignupForm` |
| Input Interactions | **Form** | INFO | AEP Form Start Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "ixLoginForm" | `#ixLoginForm` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "ixSearchForm" | `#ixSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form Submit - "ixSignupForm" | `#ixSignupForm` |
| Input Interactions | **Form** | INFO | AEP Form Submit Tracking | `(page-level)` |
| Input Interactions | **Form** | FAIL | AEP Form View - "ixLoginForm" | `#ixLoginForm` |
| Input Interactions | **Form** | FAIL | AEP Form View - "ixSearchForm" | `#ixSearchForm` |
| Input Interactions | **Form** | FAIL | AEP Form View - "ixSignupForm" | `#ixSignupForm` |
| Input Interactions | **Checkbox selection** | FAIL | Checkbox Selection Tracking | `ixAlertPref` |
| Input Interactions | **Checkbox selection** | FAIL | Checkbox Selection Tracking | `ixAlertPref` |
| Input Interactions | **Radio button selection** | FAIL | Radio Button Selection Tracking | `ixStatementFreq` |
| Input Interactions | **Radio button selection** | FAIL | Radio Button Selection Tracking | `ixStatementFreq` |
| Input Interactions | **Date picker** | FAIL | Date Picker Tracking | `ixDatePicker` |
| Input Interactions | **File upload** | FAIL | File Upload Tracking | `ixFileUpload` |
| Input Interactions | **OTP input** | FAIL | Otp Input Tracking | `OTP digit 1` |
| Input Interactions | **OTP input** | FAIL | Otp Input Tracking | `OTP digit 2` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `☰` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Products ▾` |
| Selection Interactions | **Dropdown menus** | FAIL | Dropdown Menu Tracking | `Savings Loans Cards Deposits Insurance` |
| Selection Interactions | **Multi-select dropdown** | FAIL | Multi Select Dropdown Tracking | `Savings Loans Cards Deposits Insurance` |
| Selection Interactions | **Tabs** | FAIL | Tabs Tracking | `Accounts` |
| Selection Interactions | **Tabs** | FAIL | Tabs Tracking | `Cards` |
| Selection Interactions | **Filters** | FAIL | Filters Tracking | `All` |
| Selection Interactions | **Filters** | FAIL | Filters Tracking | `Savings` |
| Selection Interactions | **Sort selection** | FAIL | Sort Selection Tracking | `Name A–Z Name Z–A Rate high–low` |
| Selection Interactions | **Category selection** | FAIL | Category Selection Tracking | `Banking` |
| Selection Interactions | **Category selection** | FAIL | Category Selection Tracking | `Borrowing` |
| Selection Interactions | **Location selection** | FAIL | Location Interaction Tracking | `Branch / location control` |
| Popup & Overlay Interactions | **Pop up interaction** | INFO | Pop up interaction — not found on page | `(page-level)` |
| Popup & Overlay Interactions | **Modal interaction** | FAIL | Modal Interaction Tracking | `Sample modal  Static modal element for detection.  Acknowledge` |
| Popup & Overlay Interactions | **Alert popup** | FAIL | Alert Popup Tracking | `Sample alert dialog for detection. Dismiss` |
| Popup & Overlay Interactions | **Tooltip** | FAIL | Tooltip Tracking | `Rates info ⓘ` |
| Popup & Overlay Interactions | **Side drawer** | FAIL | Side Drawer Tracking | `Open side drawer` |
| Popup & Overlay Interactions | **Full-screen overlay** | FAIL | Fullscreen Overlay Tracking | `Sample full-screen overlay for detection. ✕` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `Home` |
| Navigation Interactions | **Menu navigation** | FAIL | Menu Navigation Tracking | `Contact` |
| Navigation Interactions | **Hamburger menu** | FAIL | Hamburger Menu Tracking | `Open menu` |
| Navigation Interactions | **Breadcrumb navigation** | FAIL | Breadcrumb Navigation Tracking | `Home` |
| Navigation Interactions | **Breadcrumb navigation** | FAIL | Breadcrumb Navigation Tracking | `Personal Banking` |
| Navigation Interactions | **Pagination** | FAIL | Pagination Tracking | `1` |
| Navigation Interactions | **Pagination** | FAIL | Pagination Tracking | `2` |
| Navigation Interactions | **Sidebar navigation** | FAIL | Sidebar Navigation Tracking | `Input Interactions` |
| Navigation Interactions | **Sidebar navigation** | FAIL | Sidebar Navigation Tracking | `Selection & Navigation` |
| Navigation Interactions | **Anchor link navigation** | FAIL | Anchor Link Navigation Tracking | `Home` |
| Navigation Interactions | **Anchor link navigation** | FAIL | Anchor Link Navigation Tracking | `Personal Banking` |
| Gesture Interactions | **Swipe** | FAIL | Swipe Tracking | `Slide 1 Slide 2 Slide 3 ‹ ›` |
| Gesture Interactions | **Drag and drop** | FAIL | Drag And Drop Tracking | `Cheque #1042` |
| Gesture Interactions | **Drag and drop** | FAIL | Drag And Drop Tracking | `Cheque #1043` |
| Gesture Interactions | **Pinch zoom** | FAIL | Pinch Zoom Tracking | `div gesture target` |
| Gesture Interactions | **Pinch zoom** | FAIL | Pinch Zoom Tracking | `− 100% +` |
| Gesture Interactions | **Pull to refresh** | FAIL | Pull To Refresh Tracking | `UPI payment — Grocery Mart — ₹842 Card payment — Metro Fuel — ₹2,100 N` |
| Gesture Interactions | **Pull to refresh** | FAIL | Pull To Refresh Tracking | `UPI payment — Grocery Mart — ₹842 Card payment — Metro Fuel — ₹2,100 N` |
| Gesture Interactions | **Long press** | FAIL | Long Press Tracking | `Hold to reveal balance` |
| Media Interactions | **Hero banner interaction** | INFO | Hero banner interaction — not found on page | `(page-level)` |
| Media Interactions | **Carousel/slider** | FAIL | Carousel Slider Tracking | `‹` |
| Media Interactions | **Carousel/slider** | FAIL | Carousel Slider Tracking | `›` |
| Media Interactions | **Video play/pause** | FAIL | Video Play Pause Tracking | `Promo video placeholder` |
| Media Interactions | **Image zoom** | FAIL | Image Zoom Tracking | `div media control` |
| Media Interactions | **Image zoom** | FAIL | Image Zoom Tracking | `img media control` |
| Media Interactions | **Lightbox interaction** | FAIL | Lightbox Interaction Tracking | `img media control` |
| Media Interactions | **Gallery interaction** | FAIL | Gallery Interaction Tracking | `img media control` |
| Media Interactions | **Gallery interaction** | FAIL | Gallery Interaction Tracking | `img media control` |
| Feedback Interactions | **Loading indicators** | FAIL | Loading Indicators Tracking | `Loading account data…` |
| Feedback Interactions | **Progress bars** | FAIL | Progress Bars Tracking | `progress feedback` |
| Feedback Interactions | **Success messages** | FAIL | Success Messages Tracking | `Settings saved successfully.` |
| Feedback Interactions | **Error messages** | FAIL | Error Messages Tracking | `Payment failed — insufficient balance. Try a lower amount. ✕` |
| Feedback Interactions | **Toast notifications** | FAIL | Toast Notifications Tracking | `Alerts are on for your account.` |
| Feedback Interactions | **Toast notifications** | FAIL | Toast Notifications Tracking | `Alerts are on for your account.` |
| Feedback Interactions | **Confirmation dialogs** | FAIL | Confirmation Dialogs Tracking | `Sample alert dialog for detection. Dismiss` |
| Authentication Interactions | **Login** | FAIL | Login Tracking | `Customer ID Password 👁 Log in` |
| Authentication Interactions | **Signup** | FAIL | Signup Tracking | `Full name Email Mobile Password  Create account` |
| Authentication Interactions | **Password toggle** | FAIL | Password Toggle Tracking | `👁` |
| Authentication Interactions | **OTP verification** | FAIL | Otp Verification Tracking | `OTP digit 1` |
| Authentication Interactions | **OTP verification** | FAIL | Otp Verification Tracking | `OTP digit 2` |
| Authentication Interactions | **Forgot password** | FAIL | Forgot Password Tracking | `Forgot password?` |
| Authentication Interactions | **Social login** | FAIL | Social Login Tracking | `G Continue with Google` |
| Authentication Interactions | **Social login** | FAIL | Social Login Tracking | `f Continue with Facebook` |

Rows produced: **124**

### Discovery-phase notes (from the engine's own logs)

- Collector candidates: link=17, button=20, image_link=7, hover_subtype=9, scroll_signal=5, form=3, search=1
- Discovery summary: total=58, classified=58, unclassified/dropped=0
- Probes that matched **no element** on this page: hover_zoom

