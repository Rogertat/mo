"""Element scoping and datalayer-push conditions for Adobe Launch heal rules."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from core.contract.generator import TrackingContract

# Suggested heal UI copy when audit could not prove CSS uniqueness (Phase 4).
# Prefer #id or dedicated data-* (data-adobe-id / data-analytics-id / data-track)
# on the interacting element — never shared parents or generic class selectors.
WEAK_SELECTOR_WARNING = (
    "Auto Heal can update Launch rules for this interaction, but the CSS selector "
    "could not be verified unique. Prefer a unique id or data-adobe-id / "
    "data-analytics-id / data-track attribute on the element so the Launch rule "
    "targets only that interaction."
)

# Phone / WhatsApp / back-to-top / auth / input always use family CSS patterns (not one audit stamp).
_AUTH_FAMILY_FILTER_KEYS = frozenset(
    {
        "login",
        "signup",
        "password_toggle",
        "otp_verification",
        "forgot_password",
        "social_login",
    }
)
_INPUT_FAMILY_FILTER_KEYS = frozenset(
    {
        "text_input",
        "checkbox_selection",
        "radio_button_selection",
        "date_picker",
        "file_upload",
        "otp_input",
    }
)
# Selection: tabs/filters click; sort / multi-select change (AEP-aligned CSS).
_SELECTION_CLICK_FAMILY_FILTER_KEYS = frozenset(
    {"tabs", "filters", "category_selection"}
)
_SELECTION_CHANGE_FAMILY_FILTER_KEYS = frozenset(
    {"sort_selection", "multi_select_dropdown"}
)
_SELECTION_FAMILY_FILTER_KEYS = (
    _SELECTION_CLICK_FAMILY_FILTER_KEYS | _SELECTION_CHANGE_FAMILY_FILTER_KEYS
)
# Navigation: all Core Click inject (AEP menuclick / breadcrumbclick / …).
_NAVIGATION_FAMILY_FILTER_KEYS = frozenset(
    {
        "menu_navigation",
        "hamburger_menu",
        "breadcrumb_navigation",
        "pagination",
        "sidebar_navigation",
        "anchor_link_navigation",
    }
)
# Popup & Overlay: click inject (tooltip / drawer); fullscreen uses overlay CSS click scope.
_POPUP_FAMILY_FILTER_KEYS = frozenset(
    {"tooltip", "side_drawer", "fullscreen_overlay"}
)
# Media: carousel / zoom / lightbox / gallery click; video click-scopes play controls.
_MEDIA_FAMILY_FILTER_KEYS = frozenset(
    {
        "carousel_slider",
        "video_play_pause",
        "image_zoom",
        "lightbox_interaction",
        "gallery_interaction",
    }
)
# Feedback: toast/status impressions + confirmation click; family CSS in _FEEDBACK_*.
_FEEDBACK_FAMILY_FILTER_KEYS = frozenset(
    {
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
        "toast_notifications",
        "confirmation_dialogs",
    }
)
# Gesture: Core custom-code events (same as AEP) — swipe/drag/pinch, not click.
_GESTURE_FAMILY_FILTER_KEYS = frozenset(
    {
        "swipe",
        "drag_and_drop",
        "pinch_zoom",
        "pull_to_refresh",
        "long_press",
    }
)
# Hover: Core Hover (mouseover) inject — tooltip / dropdown / zoom / animation.
_HOVER_FAMILY_FILTER_KEYS = frozenset(
    {
        "hover",
        "hover_tooltip",
        "hover_dropdown",
        "hover_zoom",
        "hover_animation",
    }
)
_FAMILY_FILTER_KEYS = frozenset(
    {"click_phone", "click_whatsapp", "click_to_top"}
) | _AUTH_FAMILY_FILTER_KEYS | _INPUT_FAMILY_FILTER_KEYS | _SELECTION_FAMILY_FILTER_KEYS | _NAVIGATION_FAMILY_FILTER_KEYS | _POPUP_FAMILY_FILTER_KEYS | _MEDIA_FAMILY_FILTER_KEYS | _FEEDBACK_FAMILY_FILTER_KEYS | _GESTURE_FAMILY_FILTER_KEYS | _HOVER_FAMILY_FILTER_KEYS

# Launch/AEP-aligned auth selectors (valid CSS only — no Playwright :has-text()).
_AUTH_FAMILY_SELECTORS: Dict[str, str] = {
    "login": (
        'form[id*="login" i] [type="submit"], form[class*="login" i] [type="submit"], '
        'form[action*="login" i] [type="submit"], form[name*="login" i] [type="submit"], '
        'button[id*="login" i]'
    ),
    "signup": (
        'form[id*="signup" i] [type="submit"], form[class*="signup" i] [type="submit"], '
        'form[id*="register" i] [type="submit"], form[class*="register" i] [type="submit"], '
        'form[action*="register" i] [type="submit"], button[id*="signup" i]'
    ),
    "forgot_password": (
        'a[id*="forgot" i], a[class*="forgot" i], a[href*="forgot" i], '
        'button[id*="forgot" i], form[id*="forgot" i] [type="submit"], '
        'a[href*="reset-password" i]'
    ),
    "social_login": (
        '[data-provider], button[class*="social" i], a[class*="social" i], '
        'a[href*="oauth" i], a[href*="/auth/" i]'
    ),
    "password_toggle": (
        'button[aria-label*="password" i], [class*="password-toggle" i], '
        '[class*="show-password" i], [class*="hide-password" i]'
    ),
    "otp_verification": (
        'button[id*="verify" i], button[class*="verify" i], button[id*="otp" i], '
        '[class*="otp" i] button, form[id*="otp" i] [type="submit"]'
    ),
}

# Input Interactions — AEP / input_probe aligned (pairwise disjoint where possible).
_INPUT_FAMILY_SELECTORS: Dict[str, str] = {
    "text_input": (
        'input[type="text"]:not([role="searchbox"])'
        ':not([name*="otp" i]):not([id*="otp" i])'
        ':not([inputmode="numeric"][maxlength="1"]), '
        "textarea"
    ),
    "checkbox_selection": 'input[type="checkbox"]',
    "radio_button_selection": 'input[type="radio"]',
    "date_picker": (
        'input[type="date"], input[type="datetime-local"], '
        '.datepicker, [class*="datepicker" i]'
    ),
    "file_upload": 'input[type="file"]',
    "otp_input": (
        'input[autocomplete="one-time-code"], '
        'input[inputmode="numeric"][maxlength="1"], '
        'input[name*="otp" i], input[id*="otp" i], '
        'input[aria-label*="otp" i]'
    ),
}

# Selection — aligned with AEP Core Click/Change selectors (tabclick, filterselect, …).
_SELECTION_FAMILY_SELECTORS: Dict[str, str] = {
    "dropdown": (
        'select, [role="combobox"], [aria-haspopup], [aria-expanded], '
        ".nav-dropdown-toggle, [class*='dropdown-toggle' i]"
    ),
    "tabs": '[role="tab"]',
    "filters": (
        '[data-filter], [class*="filter" i] button[aria-pressed], '
        '[class*="filter" i] input[type="checkbox"], '
        '[aria-label*="filter" i] button'
    ),
    "category_selection": (
        '[data-filter], [class*="filter" i] button[aria-pressed], '
        '[class*="filter" i] input[type="checkbox"], '
        '[aria-label*="filter" i] button'
    ),
    "sort_selection": (
        'select[id*="sort" i], select[name*="sort" i], '
        'select[class*="sort" i], [data-sort]'
    ),
    "multi_select_dropdown": "select[multiple]",
}

# Navigation — aligned with AEP Core Click selectors (menuclick, breadcrumbclick, …).
_NAVIGATION_FAMILY_SELECTORS: Dict[str, str] = {
    "hamburger_menu": (
        "[aria-label*='menu' i], [aria-label*='toggle' i], "
        ".hamburger, .hamburger-menu, button[class*='hamburger' i], "
        "[class*='hamburger' i], [data-menu-toggle], "
        "button[class*='menu-toggle' i], .navbar-toggler, "
        "button[aria-expanded][aria-controls], "
        "button[aria-label*='menu' i][aria-expanded]"
    ),
    "menu_navigation": (
        "nav:not([role='banner']) a[href], "
        "[role='navigation']:not([aria-label*='breadcrumb' i]) a[href]"
    ),
    "breadcrumb_navigation": (
        "[aria-label='breadcrumb'] a[href], .breadcrumb a[href], "
        "ol.breadcrumb a[href], nav[aria-label*='breadcrumb' i] a[href]"
    ),
    "pagination": (
        "a[aria-label*='next' i], a[aria-label*='previous' i], "
        "[role='navigation'][aria-label*='pagin' i] a[href], "
        ".pagination a[href], .page-link, button[aria-label='Next'], "
        "button[aria-label='Previous']"
    ),
    "sidebar_navigation": (
        "aside a[href], [role='complementary'] a[href], "
        ".sidebar-nav a[href], .sidebar a[href]"
    ),
    "anchor_link_navigation": "a[href^='#']",
}

# Popup & Overlay — aligned with AEP tooltipclick / drawerclick / overlayimpression CSS.
_POPUP_FAMILY_SELECTORS: Dict[str, str] = {
    "tooltip": (
        '[data-tooltip], [data-bs-toggle="tooltip"], '
        '[role="tooltip"], [class*="tooltip-trigger" i]'
    ),
    "side_drawer": (
        '[data-drawer], button[class*="drawer" i], '
        '[aria-controls][aria-expanded][class*="drawer" i], '
        'button[aria-label*="drawer" i]'
    ),
    # Impression is the AEP product; Launch/GTM inject scopes clicks on overlay surfaces.
    "fullscreen_overlay": (
        '[class*="overlay" i], [class*="takeover" i], '
        '[class*="interstitial" i], [class*="fullscreen" i]'
    ),
}

# Media — aligned with AEP carouselclick / mediaplay / imagezoom / lightbox / gallery.
_MEDIA_FAMILY_SELECTORS: Dict[str, str] = {
    "carousel_slider": (
        '[class*="carousel" i] button, [class*="slider" i] button, '
        ".slick-arrow, .slick-dots button, "
        ".swiper-button-next, .swiper-button-prev, "
        '[class*="carousel" i] [class*="dot" i]'
    ),
    # AEP uses Core media-play; Launch/GTM inject scopes click-to-play controls + video.
    "video_play_pause": (
        "video, button[aria-label*='play' i], button[aria-label*='pause' i], "
        ".vjs-big-play-button, .vjs-play-control, [class*='play-button' i]"
    ),
    "image_zoom": (
        '.zoom-trigger, [data-zoom], button[aria-label*="zoom" i], '
        '[class*="zoom" i]:not([class*="zoom-on-hover" i])'
    ),
    "lightbox_interaction": (
        '[data-lightbox], .lightbox, a[rel="lightbox"], '
        '[class*="photoswipe" i], [class*="featherlight" i]'
    ),
    "gallery_interaction": (
        "[data-gallery] a, [data-gallery] img, [data-gallery] button, "
        '.gallery a, .gallery img, [class*="masonry" i] a'
    ),
}

# Feedback — toast / status surfaces are IMPRESSIONS (enters-viewport); confirm stays click.
# Selectors align with feedback_probe + AEP catalog (include ``.notification``).
_FEEDBACK_FAMILY_SELECTORS: Dict[str, str] = {
    "toast_notifications": (
        '.toast, .notification, [class*="toast" i], [class*="snackbar" i], '
        '[class*="notification" i], [role="status"][aria-live]'
    ),
    "confirmation_dialogs": (
        'dialog button, [role="dialog"] button, '
        '[role="alertdialog"] button, [aria-modal="true"] button, '
        '.modal button, [class*="modal" i] button'
    ),
    "loading_indicators": (
        '.spinner, .loading, [class*="spinner" i], [aria-busy="true"]'
    ),
    "progress_bars": (
        'progress, [role="progressbar"], .progress-bar, '
        '[class*="progress-bar" i]'
    ),
    "error_messages": (
        '[role="alert"], .error-message, .alert-danger, .alert-error, '
        ".message-error, .form-error"
    ),
    "success_messages": (
        '[role="status"], .success, .alert-success, .success-message, '
        ".message-success"
    ),
}

# Toast / loading / progress / success / error fire when the surface APPEARS
# (Core enters-viewport), not when the visitor clicks it. Confirmation dialogs
# remain click-scoped (Dismiss / OK / Cancel).
_FEEDBACK_IMPRESSION_FILTER_KEYS = frozenset(
    {
        "toast_notifications",
        "loading_indicators",
        "progress_bars",
        "success_messages",
        "error_messages",
    }
)

# Gesture — AEP gesture_probe / rules.py selectors (custom-code swipe/drag, not click).
_GESTURE_FAMILY_SELECTORS: Dict[str, str] = {
    "swipe": (
        ".swiper, .slick-slider, [class*='carousel'], "
        "[class*='gallery'][class*='swipe'], [data-swipe]"
    ),
    "drag_and_drop": (
        "[draggable='true'], [class*='sortable'] [class*='handle'], "
        "[class*='drag-handle'], [data-draggable]"
    ),
    "pinch_zoom": (
        "[class*='pinch'], [class*='map'] canvas, .leaflet-container, "
        "[class*='image-viewer'], [data-pinch-zoom]"
    ),
    "pull_to_refresh": (
        "[class*='pull-to-refresh'], [data-pull-refresh], "
        "[class*='ptr'], main[class*='scroll']"
    ),
    "long_press": (
        "[data-long-press], [class*='long-press'], "
        "[class*='context-menu'], [oncontextmenu]"
    ),
}

# Hover — aligned with AEP mouseover / hover recipe selectors.
_HOVER_FAMILY_SELECTORS: Dict[str, str] = {
    "hover": (
        'a, button, [role="button"], img, [aria-haspopup], '
        '[data-hover], [data-tooltip], [class*="dropdown" i], [class*="hover" i]'
    ),
    "hover_tooltip": (
        '[data-tooltip], [data-bs-toggle="tooltip"], [data-hover], '
        '[aria-describedby], [class*="tooltip-trigger" i], [title]'
    ),
    "hover_dropdown": (
        '[aria-haspopup], [aria-expanded], .nav-dropdown-toggle, '
        '[class*="dropdown-toggle" i], [class*="dropdown" i] > a, '
        '[class*="dropdown" i] > button'
    ),
    "hover_zoom": (
        # Explicit zoom markers PLUS common card/gallery image surfaces. Sites like
        # Xera Bank zoom via ``.blog-card:hover .blog-card-image img { transform: scale() }``
        # with no zoom class on the <img> — the old marker-only selector never matched.
        '[data-zoom], [class*="zoom-on-hover" i], [class*="hover-zoom" i], '
        'img[class*="zoom" i], .zoomable, '
        '.blog-card img, .blog-card-image img, [class*="blog-card"] img, '
        '.gallery-item img, [class*="gallery"] img, '
        'article img, figure img, [class*="card"] img'
    ),
    "hover_animation": (
        '[data-hover], [class*="hover" i], [class*="animate-on-hover" i], '
        '[class*="hover-effect" i]'
    ),
}


def is_family_scoped_filter_key(interaction_filter_key: str) -> bool:
    """True when heal intentionally uses a multi-element family CSS pattern."""
    return str(interaction_filter_key or "").strip().lower() in _FAMILY_FILTER_KEYS


def element_selector_is_weak(element: Optional[Dict[str, Any]] = None) -> bool:
    """True when the audit stamped a non-unique or position-fallback CSS address.

    ``selector_source="landmark"`` (e.g. ``footer a.logo-link``) is intentionally
    not weak: it is uniqueness-verified and stable enough for inject heal.
    An HTML ``id`` is unique in the document, so id-backed scopes are never weak.
    """
    element = element or {}
    if element_id_selector(element):
        return False
    if element.get("selector_unique") is False:
        return True
    source = str(element.get("selector_source") or "").strip().lower()
    return source == "position"


_AUDIT_STAMP_ATTR = "data-cdp-audit-btn"
_DYNAMIC_CLASS_TOKENS = frozenset(
    {
        "visible",
        "animate-on-scroll",
        "active",
        "show",
        "hidden",
        "open",
        "closed",
        "collapsed",
        "expanded",
    }
)

_PLACEMENT_TOKENS = frozenset(
    {
        "header_nav",
        "footer",
        "body",
        "hero_banner",
        "card_listing",
        "sidebar",
        "sticky_bar",
        "carousel",
        "header",
        "nav",
        "main",
    }
)


def _looks_like_css_selector(value: str) -> bool:
    text = str(value or "").strip()
    if not text or text.lower() in _PLACEMENT_TOKENS:
        return False
    return any(ch in text for ch in ".#[:> ") or text.lower().startswith(
        ("a[", "button", "input", "div", "span", "li")
    )


def is_audit_stamp_selector(selector: str) -> bool:
    """True when selector targets a temporary CDP audit stamp (not live DOM)."""
    text = str(selector or "").strip().lower()
    return _AUDIT_STAMP_ATTR in text


def _css_attr_value(value: str) -> str:
    return str(value or "").replace("\\", "\\\\").replace('"', '\\"')


def _is_safe_css_id(value: str) -> bool:
    """True when ``value`` can be used unescaped as a CSS ``#id`` selector."""
    text = str(value or "").strip()
    if not text or any(ch.isspace() for ch in text):
        return False
    # Keep to common HTML id / CSS ident shapes used on production sites.
    first = text[0]
    if not (first.isalpha() or first in {"_", "-"}):
        return False
    return all(ch.isalnum() or ch in {"_", "-", ":"} for ch in text)


def element_id_selector(element: Optional[Dict[str, Any]] = None) -> str:
    """Return ``#id`` when element metadata carries a safe HTML id."""
    element = element or {}
    element_id = str(element.get("id") or "").strip()
    if element_id and _is_safe_css_id(element_id):
        return f"#{element_id}"
    return ""


def _stable_class_tokens(element: Dict[str, Any]) -> List[str]:
    raw = str(element.get("class_name") or element.get("class") or "").strip()
    if not raw:
        return []
    tokens: List[str] = []
    for part in raw.split():
        token = str(part or "").strip()
        if not token or token in _DYNAMIC_CLASS_TOKENS:
            continue
        if token not in tokens:
            tokens.append(token)
        if len(tokens) >= 3:
            break
    return tokens


def resolve_production_selectors_from_element(
    element: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """
    Build CSS selectors that exist on the live site from audit ``element_metadata``.

    Used when the stored selector is an audit-only ``data-cdp-audit-btn`` stamp.
    """
    element = element or {}
    # Prefer HTML id exclusively — it is unique in the document and avoids weak
    # aria-label/title fallbacks (observed: contact forms blocked as selector_not_approved
    # while ``id="contactForm"`` was present on the row).
    id_sel = element_id_selector(element)
    if id_sel:
        return [id_sel]

    selectors: List[str] = []
    tag = str(element.get("tag") or element.get("tag_name") or "a").strip().lower()
    if not tag:
        tag = "a"

    href = str(element.get("href") or "").strip()
    if tag == "a" and href and href not in {"#", "#top"}:
        href_sel = f'a[href="{_css_attr_value(href)}"]'
        if href_sel not in selectors:
            selectors.append(href_sel)

    for label_key in ("aria_label", "title", "control_label", "text"):
        label = str(element.get(label_key) or "").strip()
        if not label or len(label) > 120:
            continue
        for attr in ("aria-label", "title"):
            attr_sel = f'{tag}[{attr}="{_css_attr_value(label)}"]'
            if attr_sel not in selectors:
                selectors.append(attr_sel)
        break

    classes = _stable_class_tokens(element)
    if classes:
        class_sel = tag + "." + ".".join(classes)
        if class_sel not in selectors:
            selectors.append(class_sel)
        parent = str(element.get("parent_container") or "").strip().lower()
        placement = str(element.get("placement_id") or "").strip().lower()
        landmark = parent
        if not landmark or landmark in {"body", "div", "span"}:
            landmark = placement if placement not in _PLACEMENT_TOKENS else ""
        if landmark and classes:
            scoped = f"{landmark} {tag}.{classes[0]}"
            if scoped not in selectors:
                selectors.append(scoped)

    stored = str(element.get("selector") or "").strip()
    if (
        stored
        and _looks_like_css_selector(stored)
        and not is_audit_stamp_selector(stored)
    ):
        if stored not in selectors:
            selectors.insert(0, stored)

    return selectors


def should_stamp_scoped_element_selector(
    interaction_filter_key: str,
    element: Optional[Dict[str, Any]] = None,
) -> bool:
    """
    Whether to stamp ``element_selector`` onto a heal metric for Core Click scope.

    Family keys always stamp. Per-element keys skip when uniqueness is explicitly
    false (Phase 4) so Launch does not deploy a broad-firing CSS condition. Missing
    uniqueness (legacy rows) still stamps for backward compatibility.
    """
    if is_family_scoped_filter_key(interaction_filter_key):
        return True
    element = element or {}
    if element.get("selector_unique") is False:
        return False
    return True


def resolve_element_selector_for_heal(
    interaction_filter_key: str,
    element: Optional[Dict[str, Any]] = None,
) -> str:
    """Return a CSS selector that scopes click heals to the audited element."""
    element = element or {}
    key = str(interaction_filter_key or "").strip().lower()

    # Phone / WhatsApp / back-to-top always use href/class family selectors so the
    # Launch rule covers every matching link, not one accidental placement token.
    if key == "click_phone":
        return 'a[href^="tel:"]'
    if key == "click_whatsapp":
        # Prefer a single primary selector — Core Click is more reliable with one pattern.
        return 'a[href*="wa.me"], a[href*="api.whatsapp.com"], a[href*="whatsapp.com"], a[href*="whatsapp"]'
    if key == "click_to_top":
        return (
            'a[href="#"], a[href="#top"], .scroll-to-top, .back-to-top, '
            'button.scroll-top, [aria-label*="top" i], [title*="top" i]'
        )

    auth_selector = _AUTH_FAMILY_SELECTORS.get(key)
    if auth_selector:
        return auth_selector

    input_selector = _INPUT_FAMILY_SELECTORS.get(key)
    if input_selector:
        return input_selector

    selection_selector = _SELECTION_FAMILY_SELECTORS.get(key)
    if selection_selector:
        return selection_selector

    navigation_selector = _NAVIGATION_FAMILY_SELECTORS.get(key)
    if navigation_selector:
        return navigation_selector

    popup_selector = _POPUP_FAMILY_SELECTORS.get(key)
    if popup_selector:
        return popup_selector

    media_selector = _MEDIA_FAMILY_SELECTORS.get(key)
    if media_selector:
        return media_selector

    feedback_selector = _FEEDBACK_FAMILY_SELECTORS.get(key)
    if feedback_selector:
        return feedback_selector

    gesture_selector = _GESTURE_FAMILY_SELECTORS.get(key)
    if gesture_selector:
        return gesture_selector

    hover_selector = _HOVER_FAMILY_SELECTORS.get(key)
    if hover_selector:
        return hover_selector

    # Stable HTML id wins over weak aria-label/title production fallbacks and over
    # selector_unique=False stamps that would otherwise block inject entirely.
    id_sel = element_id_selector(element)
    if id_sel:
        return id_sel

    if not should_stamp_scoped_element_selector(key, element):
        return ""

    selector = str(element.get("selector") or "").strip()
    if selector and _looks_like_css_selector(selector):
        if not is_audit_stamp_selector(selector):
            return selector
        production = resolve_production_selectors_from_element(element)
        if production:
            return ", ".join(production)
        return ""

    production = resolve_production_selectors_from_element(element)
    if production:
        return ", ".join(production)

    # Legacy callers sometimes stuffed a CSS selector into placement_id.
    placement = str(element.get("placement_id") or "").strip()
    if placement and _looks_like_css_selector(placement):
        return placement
    return ""


def _site_category_fields_from_expected(
    contract: TrackingContract,
) -> tuple[str, str]:
    """Return ``(category, subtype)`` from the crawled expected push, if any."""
    root = str(contract.datalayer_root or "").strip()
    expected = contract.expected_datalayer_push or {}
    if not isinstance(expected, dict):
        return "", ""
    payload: Any = None
    if root:
        nested = expected.get(root)
        if isinstance(nested, dict):
            payload = nested
    if not isinstance(payload, dict):
        payload = expected
    category = str(payload.get("category") or "").strip()
    subtype = str(payload.get("subtype") or "").strip()
    return category, subtype


def _expected_category_literals(contract: TrackingContract) -> List[str]:
    """Literals used to gate listen-mode rules (site first, map as fallback).

    Prefer the website's crawled ``category`` / ``subtype`` so Launch conditions
    match live pushes (e.g. ``Dropdown`` / ``Dropdown menus``). Fall back to
    ``SITE_CLICK_CATEGORY_BY_FILTER_KEY`` only when the expected push has neither.
    """
    category, subtype = _site_category_fields_from_expected(contract)
    literals: List[str] = []
    seen: set[str] = set()
    for value in (category, subtype):
        key = value.lower()
        if value and key not in seen:
            literals.append(value)
            seen.add(key)
    if literals:
        return literals

    filter_key = str(contract.interaction_filter_key or "").strip().lower()
    if filter_key:
        from core.contract.blueprint.defaults import site_click_category_literal

        mapped = site_click_category_literal(filter_key)
        if mapped:
            return [mapped]
    return []


def _expected_category_literal(contract: TrackingContract) -> str:
    """Primary subtype/category literal for listen scope and inject push payloads."""
    literals = _expected_category_literals(contract)
    return literals[0] if literals else ""


def _nested_root_js_expr(datalayer_root: str = "") -> str:
    """
    JS expression that resolves the nested payload object from a dataLayer push.

    Prefers the contract ``datalayer_root`` (e.g. ``scroll``, ``clickInteraction``),
    then legacy click/campaign shapes, then the event object itself for flat pushes.
    """
    root = str(datalayer_root or "").strip()
    preferred = f"data[{json.dumps(root)}] || " if root else ""
    return (
        f"({preferred}data.clickInteraction || data.internalCampaign || data)"
    )


def _subtype_from_event_js(
    allowed_literals: List[str],
    datalayer_root: str = "",
) -> str:
    """JS that matches when live category or subtype equals any site/map literal."""
    root_expr = _nested_root_js_expr(datalayer_root)
    allowed = [str(v).strip().lower() for v in allowed_literals if str(v).strip()]
    if not allowed:
        return "return false;"
    allowed_json = json.dumps(allowed)
    return (
        "var data = event && (event.detail || event);\n"
        "if (!data) return false;\n"
        f"var root = {root_expr};\n"
        "var category = String(\n"
        "  (root && root.category) || data.category || ''\n"
        ").toLowerCase();\n"
        "var subtype = String(\n"
        "  (root && root.subtype) || data.subtype || ''\n"
        ").toLowerCase();\n"
        f"var allowed = {allowed_json};\n"
        "return allowed.indexOf(category) >= 0 || allowed.indexOf(subtype) >= 0;"
    )


def build_datalayer_push_condition_source(
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Custom-code condition body for gcoe datalayer-push rules.

    Filters dataLayer pushes (clickInteraction, scroll, internalCampaign, etc.)
    so only the heal row's subtype/category passes — prevents every rule sharing
    the same eventKey from firing together.
    """
    allowed = _expected_category_literals(contract)
    filter_key = str(contract.interaction_filter_key or "").strip().lower()
    datalayer_root = str(contract.datalayer_root or "").strip()
    element = element or {}

    if allowed:
        return _subtype_from_event_js(allowed, datalayer_root)

    href = str(element.get("href") or "").strip().lower()
    root_expr = _nested_root_js_expr(datalayer_root or "clickInteraction")
    if filter_key == "click_phone" or href.startswith("tel:"):
        return (
            "var data = event && (event.detail || event);\n"
            "if (!data) return false;\n"
            f"var root = {root_expr};\n"
            "var subtype = String(\n"
            "  (root && (root.category || root.subtype)) ||\n"
            "  data.category || data.subtype || ''\n"
            ").toLowerCase();\n"
            "if (subtype === 'click to phone' || subtype === 'phone click') "
            "return true;\n"
            "var target = event && event.element;\n"
            "if (target && target.tagName === 'A') {\n"
            "  var h = String(target.getAttribute('href') || '').toLowerCase();\n"
            "  if (h.indexOf('tel:') === 0) return true;\n"
            "}\n"
            "return false;"
        )

    if filter_key == "click_whatsapp":
        return (
            "var data = event && (event.detail || event);\n"
            "if (!data) return false;\n"
            f"var root = {root_expr};\n"
            "var subtype = String(\n"
            "  (root && (root.category || root.subtype)) ||\n"
            "  data.category || data.subtype || ''\n"
            ").toLowerCase();\n"
            "if (subtype === 'click to whatsapp' || subtype === 'whatsapp click') "
            "return true;\n"
            "var target = event && event.element;\n"
            "if (target && target.tagName === 'A') {\n"
            "  var h = String(target.getAttribute('href') || '').toLowerCase();\n"
            "  if (h.indexOf('wa.me') >= 0 || h.indexOf('whatsapp') >= 0) return true;\n"
            "}\n"
            "return false;"
        )

    return ""


# P2-REQ-005: non-Analytics control marker for injected pushes. Never mapped to
# an Analytics variable; used only for correlation in proof/duplicate checks.
HEAL_CORRELATION_FIELD = "healCorrelationId"


def contract_prohibits_extra_payload_fields(contract: TrackingContract) -> bool:
    """True when the customer contract forbids adding control fields to pushes."""
    provenance = contract.provenance if isinstance(contract.provenance, dict) else {}
    return provenance.get("prohibit_extra_payload_fields") is True


def build_heal_click_push_source(
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
) -> str:
    """
    JavaScript for a Core Custom Code action that pushes the site-aligned
    data-layer clickInteraction payload when the audited element is clicked.

    label is resolved from the clicked element at runtime; category/subtype
    prefer the crawled site push, then the filter-key map as fallback.
    """
    raw_event = str(contract.datalayer_event_name or "").strip()
    root = str(contract.datalayer_root or "").strip() or "clickInteraction"
    category = _expected_category_literal(contract)
    if not raw_event or not category:
        return ""

    provenance = contract.provenance if isinstance(contract.provenance, dict) else {}
    from core.contract.data_layer_globals import inject_push_js, resolve_namespace

    namespace = resolve_namespace(
        observed=provenance.get("data_layer_namespace"),
        platform=getattr(contract, "platform", None),
    )

    event_name = json.dumps(raw_event)
    root_json = json.dumps(root)
    category_json = json.dumps(category)
    correlation_line = ""
    if not contract_prohibits_extra_payload_fields(contract):
        correlation_line = (
            f"payload.{HEAL_CORRELATION_FIELD} = 'xdrh-' + "
            "Date.now().toString(36) + '-' + "
            "Math.random().toString(36).slice(2, 8);\n"
        )
    return (
        "var el = event && event.element;\n"
        "var text = '';\n"
        "if (el) {\n"
        "  text = String(el.textContent || el.innerText || '')\n"
        "    .replace(/\\s+/g, ' ').trim();\n"
        "}\n"
        f"var payload = {{ event: {event_name}, {root_json}: "
        f"{{ label: text, category: {category_json}, subtype: {category_json} }} }};\n"
        f"{correlation_line}"
        f"{inject_push_js('payload', namespace=namespace)}"
    )


def build_heal_form_push_source(contract: TrackingContract) -> str:
    """
    JavaScript for Core Custom Code that pushes form/fieldChange on focus/change.

    Field **name/id only** — never typed values, OTP digits, or filenames (PII).
    """
    raw_event = str(contract.datalayer_event_name or "").strip()
    root = str(contract.datalayer_root or "").strip() or "form"
    if not raw_event:
        return ""

    provenance = contract.provenance if isinstance(contract.provenance, dict) else {}
    from core.contract.data_layer_globals import inject_push_js, resolve_namespace

    namespace = resolve_namespace(
        observed=provenance.get("data_layer_namespace"),
        platform=getattr(contract, "platform", None),
    )

    filter_key = str(contract.interaction_filter_key or "").strip().lower()
    category = "Input" if filter_key in _INPUT_FAMILY_FILTER_KEYS else "Form"
    event_name = json.dumps(raw_event)
    root_json = json.dumps(root)
    category_json = json.dumps(category)
    correlation_line = ""
    if not contract_prohibits_extra_payload_fields(contract):
        correlation_line = (
            f"payload.{HEAL_CORRELATION_FIELD} = 'xdrh-' + "
            "Date.now().toString(36) + '-' + "
            "Math.random().toString(36).slice(2, 8);\n"
        )
    return (
        "var el = event && event.element;\n"
        "var name = '';\n"
        "if (el) {\n"
        "  name = String(\n"
        "    el.getAttribute('name') || el.id || el.getAttribute('aria-label') || ''\n"
        "  ).trim();\n"
        "}\n"
        "if (!name) name = 'field';\n"
        f"var payload = {{ event: {event_name}, {root_json}: "
        f"{{ name: name, category: {category_json} }} }};\n"
        f"{correlation_line}"
        f"{inject_push_js('payload', namespace=namespace)}"
    )


def build_heal_scroll_push_source(contract: TrackingContract) -> str:
    """
    JavaScript for a Core Custom Code *action* that pushes scrollDepth when a
    Core custom-code *event* fires ``trigger({ scrollPercent })`` at depth milestones.

    Reads ``event.scrollPercent`` (or ``window.__aepHealScrollPercent``) so the
    payload matches Define Goals ``scroll.percent``.
    """
    raw_event = str(contract.datalayer_event_name or "").strip()
    root = str(contract.datalayer_root or "").strip() or "scroll"
    if not raw_event:
        return ""

    provenance = contract.provenance if isinstance(contract.provenance, dict) else {}
    from core.contract.data_layer_globals import inject_push_js, resolve_namespace

    namespace = resolve_namespace(
        observed=provenance.get("data_layer_namespace"),
        platform=getattr(contract, "platform", None),
    )

    event_name = json.dumps(raw_event)
    root_json = json.dumps(root)
    correlation_line = ""
    if not contract_prohibits_extra_payload_fields(contract):
        correlation_line = (
            f"payload.{HEAL_CORRELATION_FIELD} = 'xdrh-' + "
            "Date.now().toString(36) + '-' + "
            "Math.random().toString(36).slice(2, 8);\n"
        )
    return (
        "var ev = typeof event !== 'undefined' ? event : null;\n"
        "var pct = '';\n"
        "if (ev && ev.scrollPercent != null && String(ev.scrollPercent).trim()) {\n"
        "  pct = String(ev.scrollPercent).trim();\n"
        "} else if (typeof window !== 'undefined' && window.__aepHealScrollPercent) {\n"
        "  pct = String(window.__aepHealScrollPercent).trim();\n"
        "}\n"
        "if (!pct) return;\n"
        f"var payload = {{ event: {event_name}, {root_json}: {{ percent: pct }} }};\n"
        f"{correlation_line}"
        f"{inject_push_js('payload', namespace=namespace)}"
    )


def is_hover_interaction(interaction_filter_key: str = "", trigger_type: str = "") -> bool:
    """True for hover-family heals (Core Hover / mouseover inject)."""
    key = str(interaction_filter_key or "").strip().lower()
    if key in _HOVER_FAMILY_FILTER_KEYS or key.startswith("hover"):
        return True
    from core.platform.launch.trigger_types import canonicalize_trigger_type

    return canonicalize_trigger_type(trigger_type) == "hover"


def is_feedback_impression_interaction(
    interaction_filter_key: str = "",
    trigger_type: str = "",
) -> bool:
    """True for toast/status feedback heals that use Core enters-viewport."""
    key = str(interaction_filter_key or "").strip().lower()
    if key in _FEEDBACK_IMPRESSION_FILTER_KEYS:
        return True
    from core.platform.launch.trigger_types import canonicalize_trigger_type

    return canonicalize_trigger_type(trigger_type) in {"viewport", "enters-viewport", "impression"}


def is_gesture_interaction(
    interaction_filter_key: str = "",
    trigger_type: str = "",
) -> bool:
    """True for swipe/drag/pinch heals that use Core custom-code (not click)."""
    key = str(interaction_filter_key or "").strip().lower()
    if key in _GESTURE_FAMILY_FILTER_KEYS:
        return True
    from core.platform.launch.trigger_types import canonicalize_trigger_type

    canonical = canonicalize_trigger_type(trigger_type)
    return canonical in {"gesture", "swipe"} or str(trigger_type or "").strip().lower().startswith(
        "gesture"
    )


def build_heal_hover_push_source(contract: TrackingContract) -> str:
    """
    JavaScript for Core Custom Code that pushes the hover payload on mouseover.

    Matches Launch hover contracts (``hover.element``) — not clickInteraction.
    """
    raw_event = str(contract.datalayer_event_name or "").strip()
    root = str(contract.datalayer_root or "").strip() or "hover"
    if not raw_event:
        return ""

    provenance = contract.provenance if isinstance(contract.provenance, dict) else {}
    from core.contract.data_layer_globals import inject_push_js, resolve_namespace

    namespace = resolve_namespace(
        observed=provenance.get("data_layer_namespace"),
        platform=getattr(contract, "platform", None),
    )

    event_name = json.dumps(raw_event)
    root_json = json.dumps(root)
    category = _expected_category_literal(contract) or "Hover"
    category_json = json.dumps(category)
    correlation_line = ""
    if not contract_prohibits_extra_payload_fields(contract):
        correlation_line = (
            f"payload.{HEAL_CORRELATION_FIELD} = 'xdrh-' + "
            "Date.now().toString(36) + '-' + "
            "Math.random().toString(36).slice(2, 8);\n"
        )
    # Prefer the contract's hover.element shape; keep category for listen/report parity.
    return (
        "var el = event && event.element;\n"
        "var text = '';\n"
        "if (el) {\n"
        "  text = String(\n"
        "    el.getAttribute('aria-label') || el.getAttribute('title') ||\n"
        "    el.textContent || el.innerText || el.alt || ''\n"
        "  ).replace(/\\s+/g, ' ').trim();\n"
        "}\n"
        "if (!text) text = 'hover';\n"
        f"var payload = {{ event: {event_name}, {root_json}: "
        f"{{ element: text, category: {category_json} }} }};\n"
        f"{correlation_line}"
        f"{inject_push_js('payload', namespace=namespace)}"
    )


def build_heal_gesture_push_source(contract: TrackingContract) -> str:
    """JavaScript for Core Custom Code that pushes a gesture payload (no click element)."""
    raw_event = str(contract.datalayer_event_name or "").strip()
    root = str(contract.datalayer_root or "").strip() or "gesture"
    if not raw_event:
        return ""

    provenance = contract.provenance if isinstance(contract.provenance, dict) else {}
    from core.contract.data_layer_globals import inject_push_js, resolve_namespace

    namespace = resolve_namespace(
        observed=provenance.get("data_layer_namespace"),
        platform=getattr(contract, "platform", None),
    )

    filter_key = str(contract.interaction_filter_key or "").strip().lower() or "swipe"
    label = filter_key.replace("_", " ").strip() or "swipe"
    event_name = json.dumps(raw_event)
    root_json = json.dumps(root)
    category = _expected_category_literal(contract) or "Gesture"
    category_json = json.dumps(category)
    label_json = json.dumps(label)
    correlation_line = ""
    if not contract_prohibits_extra_payload_fields(contract):
        correlation_line = (
            f"payload.{HEAL_CORRELATION_FIELD} = 'xdrh-' + "
            "Date.now().toString(36) + '-' + "
            "Math.random().toString(36).slice(2, 8);\n"
        )
    return (
        f"var payload = {{ event: {event_name}, {root_json}: "
        f"{{ label: {label_json}, category: {category_json}, subtype: {category_json} }} }};\n"
        f"{correlation_line}"
        f"{inject_push_js('payload', namespace=namespace)}"
    )


def stamp_heal_rule_scope_on_metric(
    metric: Dict[str, Any],
    contract: TrackingContract,
    element: Optional[Dict[str, Any]] = None,
    heal_row: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Attach explicit trigger decision and scoped component metadata to a metric."""
    result = dict(metric)
    meta = dict(result.get("metadata") or {}) if isinstance(result.get("metadata"), dict) else {}
    element = element or {}
    heal_row = heal_row or {}
    filter_key = str(contract.interaction_filter_key or "").strip().lower()
    selector = resolve_element_selector_for_heal(filter_key, element)
    condition = build_datalayer_push_condition_source(contract, element)
    from core.heal.launch.core.trigger_mode import (
        decide_trigger_mode,
        is_scroll_interaction,
    )

    decision = decide_trigger_mode(heal_row, contract, element)
    meta.update(decision)
    if filter_key:
        meta["interaction_filter_key"] = filter_key

    if element.get("selector_unique") is not None:
        meta["selector_unique"] = bool(element.get("selector_unique"))
    source = str(element.get("selector_source") or "").strip()
    if source:
        meta["selector_source"] = source

    weak = element_selector_is_weak(element) and not is_family_scoped_filter_key(filter_key)
    if weak:
        meta["heal_selector_weak"] = True
        meta["heal_selector_warning"] = WEAK_SELECTOR_WARNING
        # Keep the candidate CSS for preview UI even when we skip Core Click scoping.
        candidate = str(element.get("selector") or "").strip()
        if candidate and _looks_like_css_selector(candidate):
            meta["heal_selector_candidate"] = candidate

    scroll_interaction = is_scroll_interaction(filter_key, contract)
    hover_interaction = is_hover_interaction(
        filter_key, str(contract.event_trigger_type or "")
    )
    gesture_interaction = is_gesture_interaction(
        filter_key, str(contract.event_trigger_type or "")
    )
    form_like = (
        filter_key in _INPUT_FAMILY_FILTER_KEYS
        or filter_key in _SELECTION_CHANGE_FAMILY_FILTER_KEYS
        or str(contract.datalayer_root or "").strip().lower() == "form"
        or str(contract.event_trigger_type or "").strip().lower()
        in {"focus", "change", "blur", "submit"}
    )
    if selector and not scroll_interaction:
        meta["element_selector"] = selector
    elif "element_selector" in meta and (
        scroll_interaction
        or not should_stamp_scoped_element_selector(filter_key, element)
    ):
        meta.pop("element_selector", None)

    if condition and decision["trigger_mode"] != "inject":
        # Listen rules use the CDL condition filter. Blocked preview rows keep the
        # candidate so the UI can show what a listen rule would gate on.
        meta["heal_condition_source"] = condition
    else:
        meta.pop("heal_condition_source", None)
    if scroll_interaction:
        push_source = build_heal_scroll_push_source(contract)
    elif gesture_interaction:
        push_source = build_heal_gesture_push_source(contract)
    elif hover_interaction:
        push_source = build_heal_hover_push_source(contract)
    elif form_like and filter_key not in (
        _AUTH_FAMILY_FILTER_KEYS
        | _SELECTION_CLICK_FAMILY_FILTER_KEYS
        | _NAVIGATION_FAMILY_FILTER_KEYS
        | _POPUP_FAMILY_FILTER_KEYS
        | _MEDIA_FAMILY_FILTER_KEYS
        | _FEEDBACK_FAMILY_FILTER_KEYS
        | _GESTURE_FAMILY_FILTER_KEYS
        | _HOVER_FAMILY_FILTER_KEYS
    ):
        push_source = build_heal_form_push_source(contract)
    else:
        push_source = build_heal_click_push_source(contract, element)
    if decision["trigger_mode"] == "inject" and push_source and (
        scroll_interaction or selector
    ):
        meta["heal_datalayer_push_source"] = push_source
    else:
        meta.pop("heal_datalayer_push_source", None)
    if meta:
        result["metadata"] = meta
    return result


def collect_heal_selector_warnings(
    heal_rows: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Build Phase 4 preview warnings for weak / non-unique CSS addresses."""
    warnings: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for row in heal_rows or []:
        if not isinstance(row, dict):
            continue
        from core.heal.launch.core.contract_bridge import element_context_from_heal_row

        element = element_context_from_heal_row(row)
        filter_key = str(row.get("interaction_filter_key") or "").strip().lower()
        if is_family_scoped_filter_key(filter_key):
            continue
        if not element_selector_is_weak(element):
            continue
        scenario_id = str(row.get("scenario_id") or "").strip()
        selector = str(element.get("selector") or "").strip()
        dedupe = f"{scenario_id}|{selector}"
        if dedupe in seen:
            continue
        seen.add(dedupe)
        warnings.append(
            {
                "code": "selector_not_unique",
                "scenario_id": scenario_id or None,
                "selector": selector or None,
                "selector_source": element.get("selector_source"),
                "selector_unique": element.get("selector_unique"),
                "message": WEAK_SELECTOR_WARNING,
            }
        )
    return warnings


def rule_deploy_action_summary(rule_name: str) -> Dict[str, str]:
    """Plain-language create-or-update preview for Launch heal (reuse_existing path)."""
    name = str(rule_name or "").strip() or "this rule"
    return {
        "deploy_action": "create_or_update",
        "summary": (
            f'Will update existing rule “{name}” if one already exists on the property; '
            "otherwise create it."
        ),
    }


__all__ = [
    "HEAL_CORRELATION_FIELD",
    "WEAK_SELECTOR_WARNING",
    "build_datalayer_push_condition_source",
    "build_heal_click_push_source",
    "build_heal_form_push_source",
    "build_heal_hover_push_source",
    "build_heal_scroll_push_source",
    "contract_prohibits_extra_payload_fields",
    "collect_heal_selector_warnings",
    "element_id_selector",
    "element_selector_is_weak",
    "is_audit_stamp_selector",
    "is_family_scoped_filter_key",
    "build_heal_gesture_push_source",
    "is_feedback_impression_interaction",
    "is_gesture_interaction",
    "is_hover_interaction",
    "resolve_element_selector_for_heal",
    "resolve_production_selectors_from_element",
    "rule_deploy_action_summary",
    "should_stamp_scoped_element_selector",
    "stamp_heal_rule_scope_on_metric",
]
