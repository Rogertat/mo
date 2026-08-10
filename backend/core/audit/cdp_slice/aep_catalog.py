"""AEP CDP interaction catalog.

Selectors are Chromium-safe (no Playwright :has-text). Actions drive nodriver CDP.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from core.constants.discovery import SITE_CTA_BUTTON_SELECTOR, SITE_CTA_LINK_SELECTOR



LABEL_CLICK_INTERACTIONS = "Click Interactions"
LABEL_MEDIA_INTERACTIONS = "Media Interactions"
LABEL_POPUP_OVERLAY_INTERACTIONS = "Popup & Overlay Interactions"
LABEL_HOVER_INTERACTIONS = "Hover Interactions"
LABEL_SCROLL_INTERACTIONS = "Scroll Interactions"
LABEL_INPUT_INTERACTIONS = "Input Interactions"
LABEL_SELECTION_INTERACTIONS = "Selection Interactions"
LABEL_NAVIGATION_INTERACTIONS = "Navigation Interactions"
LABEL_FEEDBACK_INTERACTIONS = "Feedback Interactions"
LABEL_AUTHENTICATION_INTERACTIONS = "Authentication Interactions"
LABEL_GESTURE_INTERACTIONS = "Gesture Interactions"

@dataclass(frozen=True)
class AepInteractionSpec:
    key: str
    label: str
    category: str
    action: str  # click | hover | fill | fill_submit | scroll | scroll_h | observe | gesture_* | video | form
    selector: str


# action kinds handled by the AEP CDP runner
# Specific click/nav keys are listed before button_click so they claim first.
# Runner also re-orders via _CLAIM_PRIORITY_KEYS / _BROAD_CLAIM_LAST_KEYS.
# Catalog is shared by AEP / Launch / GTM active slices (see launch_slice_keys).
AEP_INTERACTION_SPECS: List[AepInteractionSpec] = [
    # --- click / CTA (specific before broad button_click) ---
    AepInteractionSpec(
        "click_to_top",
        "Click to top",
        LABEL_CLICK_INTERACTIONS,
        "click_to_top",
        "a[href='#top'], a[href='#page-top'], a[href='#scroll-top'], a[href='#back-to-top'], "
        "a[href='#scrolltop'], .back-to-top, button.back-to-top, .backToTop, .scroll-to-top, "
        ".scroll-top, .scrollTop, .go-top, .gototop, [class*='back-to-top' i], "
        "[class*='backtotop' i], [class*='scroll-to-top' i], [class*='scroll-top' i], "
        "[class*='scrolltop' i], [id*='back-to-top' i], [id*='backToTop' i], "
        "[id*='scroll-top' i], [id*='scrollTop' i], "
        "[aria-label*='Back to top' i], [aria-label*='Scroll to top' i], "
        "[aria-label*='to top' i], [title*='Back to top' i], [title*='Scroll to top' i]",
    ),
    AepInteractionSpec(
        "logo_home",
        "Logo/Home click",
        LABEL_CLICK_INTERACTIONS,
        "click",
        "a.logo, .logo a, .navbar-brand, header a.navbar-brand, header a[href='/'], "
        "header a[href$='index.html'], header a[href$='/home'], header a[href='./'], "
        "a[aria-label*='home' i], a[aria-label*='logo' i], a[title*='home' i], "
        "header a:has(img[alt*='logo' i]), .navbar-brand:has(img)",
    ),
    AepInteractionSpec(
        "click_phone",
        "Click to phone",
        LABEL_CLICK_INTERACTIONS,
        "click",
        "a[href^='tel:'], a[href^='Tel:'], button[onclick*='tel:' i]",
    ),
    AepInteractionSpec(
        "click_whatsapp",
        "Click to WhatsApp",
        LABEL_CLICK_INTERACTIONS,
        "click",
        "a[href*='wa.me'], a[href*='whatsapp'], a[aria-label*='whatsapp' i], "
        "[class*='whatsapp' i] a, [class*='whatsapp' i] button",
    ),
    AepInteractionSpec(
        "hero_banner",
        "Hero banner",
        LABEL_MEDIA_INTERACTIONS,
        "click",
        ".hero a, .hero button, [class*='hero'] a, [class*='banner'] a, .hero-cta, .banner-cta, "
        "[class*='hero'] [role='button'], section.hero a, .jumbotron a",
    ),
    AepInteractionSpec(
        "card_click",
        "Card click",
        LABEL_CLICK_INTERACTIONS,
        "click",
        ".team-card, [data-leader-id], .card a, a.card, [class*='card'] a[href]",
    ),
    AepInteractionSpec(
        "image_click",
        "Image click",
        LABEL_CLICK_INTERACTIONS,
        "click",
        "a:has(img), figure a, .image-link, img[onclick], a[href] img",
    ),
    AepInteractionSpec(
        "text_link",
        "Text link click",
        LABEL_CLICK_INTERACTIONS,
        "click",
        "main a[href]:not([href^='tel:']):not([href*='wa.me']):not([href^='javascript:']), "
        "article a[href]:not([href^='tel:']):not([href*='wa.me']), "
        "section a[href]:not([href^='tel:']):not([href*='wa.me']):not([href^='#']), "
        "footer a[href]:not([href^='tel:']):not([href*='wa.me']):not([href^='javascript:']), "
        # UOB DTM + Kauvery WP text/CTA links (sites without reliable landmark-only coverage)
        f"{SITE_CTA_LINK_SELECTOR}",
    ),
    AepInteractionSpec(
        "button_click",
        "Button click",
        LABEL_CLICK_INTERACTIONS,
        "click",
        "button:not([disabled]), input[type='button']:not([disabled]), input[type='submit']:not([disabled]), "
        "a[role='button'], [role='button'], a.btn, a.button, a.btn-primary, .btn:not(div):not(section), "
        # Citi AEM + UOB DTM + Kauvery WP CTAs — shared AEP/Launch/GTM
        f"{SITE_CTA_BUTTON_SELECTOR}",
    ),
    AepInteractionSpec(
        "popup",
        "Popup",
        LABEL_POPUP_OVERLAY_INTERACTIONS,
        "click",
        "[data-modal], [data-popup], [data-bs-toggle='modal'], [data-toggle='modal'], "
        "button[aria-haspopup='dialog'], [data-target*='modal' i], [href*='#modal' i], "
        "button[class*='modal' i], a[class*='popup' i]",
    ),
    # --- hover ---
    AepInteractionSpec(
        "hover",
        "Hover",
        LABEL_HOVER_INTERACTIONS,
        "hover",
        "a[href]:not([href^='javascript:']), button, [role='button'], [role='link']",
    ),
    AepInteractionSpec(
        "hover_tooltip",
        "Hover tooltip",
        LABEL_HOVER_INTERACTIONS,
        "hover",
        "[aria-describedby], [data-tooltip], [data-bs-toggle='tooltip'], [title]",
    ),
    AepInteractionSpec(
        "hover_dropdown",
        "Hover dropdown",
        LABEL_HOVER_INTERACTIONS,
        "hover",
        "[aria-haspopup='true'], .dropdown-toggle, [data-hover], .dropdown > a, .dropdown > button",
    ),
    AepInteractionSpec(
        "hover_animation",
        "Hover animation",
        LABEL_HOVER_INTERACTIONS,
        "hover",
        "a, button, [role='button'], [class*='animate'], [class*='transition']",
    ),
    AepInteractionSpec(
        "hover_zoom",
        "Hover zoom",
        LABEL_HOVER_INTERACTIONS,
        "hover",
        "[class*='zoom'], [class*='magnify'], img",
    ),
    # --- scroll ---
    AepInteractionSpec("scroll", "Scroll", LABEL_SCROLL_INTERACTIONS, "scroll", "body"),
    AepInteractionSpec(
        "horizontal_scroll",
        "Horizontal scroll",
        LABEL_SCROLL_INTERACTIONS,
        "scroll_h",
        "#product-scroll, [data-horizontal-scroll], [class*='horizontal-scroll'], "
        ".scroll-x, [style*='overflow-x']",
    ),
    AepInteractionSpec(
        "infinite_scroll",
        "Infinite scroll",
        LABEL_SCROLL_INTERACTIONS,
        "scroll",
        "body",
    ),
    AepInteractionSpec(
        "sticky_scroll",
        "Sticky scroll",
        LABEL_SCROLL_INTERACTIONS,
        "scroll",
        "body",
    ),
    AepInteractionSpec(
        "scroll_reveal_animation",
        "Scroll reveal animation",
        LABEL_SCROLL_INTERACTIONS,
        "scroll",
        ".animate-on-scroll, [class*='reveal'], [data-aos]",
    ),
    AepInteractionSpec(
        "parallax_scroll",
        "Parallax scroll",
        LABEL_SCROLL_INTERACTIONS,
        "scroll",
        "[class*='parallax'], [data-parallax]",
    ),
    # --- form / search / input ---
    AepInteractionSpec(
        "form",
        "Form",
        LABEL_INPUT_INTERACTIONS,
        "form",
        "form:not([role='search'])",
    ),
    AepInteractionSpec(
        "search",
        "Search",
        LABEL_INPUT_INTERACTIONS,
        "fill_submit",
        "input[type='search'], [role='searchbox'], input[name*='search' i], "
        "input[placeholder*='search' i], form[role='search'] input",
    ),
    AepInteractionSpec(
        "text_input",
        "Text input",
        LABEL_INPUT_INTERACTIONS,
        "fill",
        "input[type='text']:not([role='searchbox']), input:not([type]):not([role='searchbox']), textarea",
    ),
    AepInteractionSpec(
        "checkbox_selection",
        "Checkbox selection",
        LABEL_INPUT_INTERACTIONS,
        "click",
        "input[type='checkbox'], [role='checkbox']",
    ),
    AepInteractionSpec(
        "radio_button_selection",
        "Radio button selection",
        LABEL_INPUT_INTERACTIONS,
        "click",
        "input[type='radio'], [role='radio']",
    ),
    AepInteractionSpec(
        "date_picker",
        "Date picker",
        LABEL_INPUT_INTERACTIONS,
        "fill",
        "input[type='date'], input[type='datetime-local'], .datepicker, [class*='datepicker']",
    ),
    AepInteractionSpec(
        "file_upload",
        "File upload",
        LABEL_INPUT_INTERACTIONS,
        "file",
        "input[type='file']",
    ),
    AepInteractionSpec(
        "otp_input",
        "OTP input",
        LABEL_INPUT_INTERACTIONS,
        "fill",
        "input[autocomplete='one-time-code'], input[inputmode='numeric'][maxlength='1'], "
        "input[name*='otp' i], input[id*='otp' i], input[aria-label*='otp' i]",
    ),
    # --- selection ---
    AepInteractionSpec(
        "dropdown",
        "Dropdown",
        LABEL_SELECTION_INTERACTIONS,
        "click",
        "[aria-haspopup='listbox'], [aria-expanded], .dropdown-toggle, select, "
        "button[aria-haspopup='true']",
    ),
    AepInteractionSpec(
        "multi_select_dropdown",
        "Multi-select dropdown",
        LABEL_SELECTION_INTERACTIONS,
        "click",
        "[aria-multiselectable='true'], select[multiple], [class*='multiselect'], [class*='multi-select']",
    ),
    AepInteractionSpec(
        "tabs",
        "Tabs",
        LABEL_SELECTION_INTERACTIONS,
        "click",
        "[role='tab'], .tab, .nav-tabs a, .nav-tabs button, [class*='tab-item'], "
        "[class*='tab-link'], [data-tab], [data-bs-toggle='tab'], [data-toggle='tab']",
    ),
    AepInteractionSpec(
        "filters",
        "Filters",
        LABEL_SELECTION_INTERACTIONS,
        "click",
        "[data-filter], button[aria-label*='filter' i], .filter, [class*='facet' i], "
        "button[class*='filter' i], a[class*='filter' i], [aria-pressed], "
        "[class*='filter-chip'], [class*='filter-pill']",
    ),
    AepInteractionSpec(
        "sort_selection",
        "Sort selection",
        LABEL_SELECTION_INTERACTIONS,
        "click",
        "select[aria-label*='sort' i], [class*='sort'] select, button[aria-label*='sort' i]",
    ),
    AepInteractionSpec(
        "category_selection",
        "Category selection",
        LABEL_SELECTION_INTERACTIONS,
        "click",
        "[class*='category'] a, [class*='category'] button, .category-pill, [data-category]",
    ),
    AepInteractionSpec(
        "location",
        "Location",
        LABEL_SELECTION_INTERACTIONS,
        "click",
        "[aria-label*='location' i], [aria-label*='branch' i], [class*='location'] button, "
        "[class*='branch'] a, select[name*='location' i]",
    ),
    # --- popup overlay ---
    AepInteractionSpec(
        "modal_interaction",
        "Modal interaction",
        LABEL_POPUP_OVERLAY_INTERACTIONS,
        "click",
        "[role='dialog'] button, [aria-modal='true'] button, .modal.show button, .modal-open button",
    ),
    AepInteractionSpec(
        "alert_popup",
        "Alert popup",
        LABEL_POPUP_OVERLAY_INTERACTIONS,
        "click",
        "[role='alertdialog'] button, .alert-dialog button",
    ),
    AepInteractionSpec(
        "tooltip",
        "Tooltip",
        LABEL_POPUP_OVERLAY_INTERACTIONS,
        "hover",
        "[role='tooltip'], [data-tooltip], [data-bs-toggle='tooltip']",
    ),
    AepInteractionSpec(
        "side_drawer",
        "Side drawer",
        LABEL_POPUP_OVERLAY_INTERACTIONS,
        "click",
        "[class*='drawer'] button, [class*='offcanvas'] button, [class*='side-panel'] button, "
        "button[aria-controls*='drawer' i]",
    ),
    AepInteractionSpec(
        "fullscreen_overlay",
        "Fullscreen overlay",
        LABEL_POPUP_OVERLAY_INTERACTIONS,
        "click",
        ".overlay button, [class*='fullscreen-overlay'] button, [class*='modal-backdrop']",
    ),
    # --- navigation ---
    AepInteractionSpec(
        "menu_navigation",
        "Menu navigation",
        LABEL_NAVIGATION_INTERACTIONS,
        "click_nav",
        "nav:not([aria-label*='breadcrumb' i]) a[href], [role='navigation']:not([aria-label*='breadcrumb' i]) a[href]",
    ),
    AepInteractionSpec(
        "hamburger_menu",
        "Hamburger menu",
        LABEL_NAVIGATION_INTERACTIONS,
        "click",
        "[aria-label*='menu' i], .hamburger, .hamburger-menu, [class*='hamburger'], "
        "button[aria-expanded][aria-controls]",
    ),
    AepInteractionSpec(
        "breadcrumb_navigation",
        "Breadcrumb navigation",
        LABEL_NAVIGATION_INTERACTIONS,
        "click_nav",
        "[aria-label='breadcrumb'] a[href], .breadcrumb a[href], ol.breadcrumb a[href], "
        "nav[aria-label*='breadcrumb' i] a[href]",
    ),
    AepInteractionSpec(
        "pagination",
        "Pagination",
        LABEL_NAVIGATION_INTERACTIONS,
        "click_nav",
        "a[aria-label*='next' i], a[aria-label*='previous' i], .pagination a[href], .page-link",
    ),
    AepInteractionSpec(
        "sidebar_navigation",
        "Sidebar navigation",
        LABEL_NAVIGATION_INTERACTIONS,
        "click_nav",
        "aside a[href], [role='complementary'] a[href], .sidebar-nav a[href], .sidebar a[href]",
    ),
    AepInteractionSpec(
        "anchor_link_navigation",
        "Anchor link navigation",
        LABEL_NAVIGATION_INTERACTIONS,
        "click",
        "a[href^='#']:not([href='#']):not([href='#top']):not([href='#page-top'])",
    ),
    # --- media ---
    AepInteractionSpec(
        "carousel_slider",
        "Carousel / slider",
        LABEL_MEDIA_INTERACTIONS,
        "click",
        ".swiper-button-next, .slick-next, [class*='carousel'] button[aria-label*='next' i], "
        "[class*='slider'] button[aria-label*='next' i], [class*='carousel'] button[class*='arrow' i]",
    ),
    AepInteractionSpec(
        "video_play_pause",
        "Video play/pause",
        LABEL_MEDIA_INTERACTIONS,
        "video",
        "video, .video-player, [class*='video-player']",
    ),
    AepInteractionSpec(
        "image_zoom",
        "Image zoom",
        LABEL_MEDIA_INTERACTIONS,
        "click",
        "[data-zoom], button[aria-label*='zoom' i], .zoom-trigger, [class*='zoom']:not([class*='zoom-on-hover'])",
    ),
    AepInteractionSpec(
        "lightbox_interaction",
        "Lightbox interaction",
        LABEL_MEDIA_INTERACTIONS,
        "click",
        "[data-lightbox], .lightbox, [class*='photoswipe'], a[rel='lightbox']",
    ),
    AepInteractionSpec(
        "gallery_interaction",
        "Gallery interaction",
        LABEL_MEDIA_INTERACTIONS,
        "click",
        ".gallery a, .gallery img, [data-gallery] a, [data-gallery] img",
    ),
    # --- feedback ---
    AepInteractionSpec(
        "loading_indicators",
        "Loading indicators",
        LABEL_FEEDBACK_INTERACTIONS,
        "observe",
        ".spinner, .loader, [aria-busy='true'], [class*='skeleton'], [class*='loading']",
    ),
    AepInteractionSpec(
        "progress_bars",
        "Progress bars",
        LABEL_FEEDBACK_INTERACTIONS,
        "observe",
        "progress, [role='progressbar'], .progress-bar, [class*='progress-bar']",
    ),
    AepInteractionSpec(
        "success_messages",
        "Success messages",
        LABEL_FEEDBACK_INTERACTIONS,
        "observe",
        ".alert-success, .toast-success, [class*='success-message'], [class*='alert'][class*='success']",
    ),
    AepInteractionSpec(
        "error_messages",
        "Error messages",
        LABEL_FEEDBACK_INTERACTIONS,
        "observe",
        ".alert-error, .alert-danger, [role='alert'], .error-message, [class*='error-message']",
    ),
    AepInteractionSpec(
        "toast_notifications",
        "Toast notifications",
        LABEL_FEEDBACK_INTERACTIONS,
        "click",
        ".toast button, .notification button, [class*='toast'] button, [class*='snackbar'] button, "
        ".toast, .notification, [class*='toast']",
    ),
    AepInteractionSpec(
        "confirmation_dialogs",
        "Confirmation dialogs",
        LABEL_FEEDBACK_INTERACTIONS,
        "click",
        "[role='alertdialog'] button, .confirm-dialog button, [class*='confirm-modal'] button",
    ),
    # --- auth ---
    AepInteractionSpec(
        "login",
        "Login",
        LABEL_AUTHENTICATION_INTERACTIONS,
        "form",
        "form:has(input[type='password'])",
    ),
    AepInteractionSpec(
        "signup",
        "Signup",
        LABEL_AUTHENTICATION_INTERACTIONS,
        "form",
        "form[id*='regist' i]:has(input[type='password']), form[class*='regist' i]:has(input[type='password']), "
        "form[id*='signup' i]:has(input[type='password'])",
    ),
    AepInteractionSpec(
        "password_toggle",
        "Password toggle",
        LABEL_AUTHENTICATION_INTERACTIONS,
        "click",
        "button[aria-label*='password' i], [class*='password-toggle'], [class*='show-password']",
    ),
    AepInteractionSpec(
        "otp_verification",
        "OTP verification",
        LABEL_AUTHENTICATION_INTERACTIONS,
        "fill",
        "input[autocomplete='one-time-code'], input[inputmode='numeric'][maxlength='1'], "
        "input[name*='otp' i], [class*='otp'] input",
    ),
    AepInteractionSpec(
        "forgot_password",
        "Forgot password",
        LABEL_AUTHENTICATION_INTERACTIONS,
        "click",
        "a[href*='forgot' i], a[href*='reset' i][href*='password' i], "
        "a[aria-label*='forgot' i], button[aria-label*='forgot' i]",
    ),
    AepInteractionSpec(
        "social_login",
        "Social login",
        LABEL_AUTHENTICATION_INTERACTIONS,
        "click",
        "button[aria-label*='Google' i], button[aria-label*='Facebook' i], button[aria-label*='Apple' i], "
        "[class*='social-login'] button, a[href*='oauth'], a[href*='accounts.google']",
    ),
    # --- gestures ---
    AepInteractionSpec(
        "swipe",
        "Swipe",
        LABEL_GESTURE_INTERACTIONS,
        "gesture_swipe",
        ".swiper, .slick-slider, [class*='carousel'], [data-swipe]",
    ),
    AepInteractionSpec(
        "drag_and_drop",
        "Drag and drop",
        LABEL_GESTURE_INTERACTIONS,
        "gesture_drag",
        "[draggable='true'], [class*='drag-handle'], [data-draggable]",
    ),
    AepInteractionSpec(
        "pinch_zoom",
        "Pinch zoom",
        LABEL_GESTURE_INTERACTIONS,
        "gesture_pinch",
        "[class*='pinch'], .leaflet-container, [class*='image-viewer'], [data-pinch-zoom]",
    ),
    AepInteractionSpec(
        "pull_to_refresh",
        "Pull to refresh",
        LABEL_GESTURE_INTERACTIONS,
        "gesture_pull",
        "[class*='pull-to-refresh'], [data-pull-refresh], [class*='ptr']",
    ),
    AepInteractionSpec(
        "long_press",
        "Long press",
        LABEL_GESTURE_INTERACTIONS,
        "gesture_longpress",
        "[data-long-press], [class*='long-press'], [class*='context-menu']",
    ),
    # --- page lifecycle (special-cased in runner, listed for key completeness) ---
    AepInteractionSpec("page_load", "Page load", "Page Lifecycle", "page_load", "body"),
]


ACTIVE_SLICE_EXCLUDED_KEYS = frozenset({"pinch_zoom", "pull_to_refresh", "long_press"})


def active_slice_keys() -> List[str]:
    return [spec.key for spec in AEP_INTERACTION_SPECS if spec.key not in ACTIVE_SLICE_EXCLUDED_KEYS]


def active_specs_for_keys(keys: List[str] | None) -> List[AepInteractionSpec]:
    specs = [spec for spec in AEP_INTERACTION_SPECS if spec.key not in ACTIVE_SLICE_EXCLUDED_KEYS]
    if not keys:
        return specs
    wanted = {str(k).strip().lower() for k in keys if str(k).strip()}
    return [spec for spec in specs if spec.key in wanted]


def aep_slice_keys() -> List[str]:
    return active_slice_keys()


def aep_specs_by_key() -> Dict[str, AepInteractionSpec]:
    return {spec.key: spec for spec in AEP_INTERACTION_SPECS}


def aep_specs_for_keys(keys: List[str] | None) -> List[AepInteractionSpec]:
    return active_specs_for_keys(keys)


LAUNCH_EXCLUDED_KEYS = ACTIVE_SLICE_EXCLUDED_KEYS


def launch_slice_keys() -> List[str]:
    return active_slice_keys()


def launch_specs_for_keys(keys: List[str] | None) -> List[AepInteractionSpec]:
    return active_specs_for_keys(keys)
