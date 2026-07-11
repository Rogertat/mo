"""GTM click interaction segregation by DOM tag, URL, CSS class, and placement."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

from core.interaction.legacy_click_filter_keys import normalize_legacy_click_filter_key

GTM_CLICK_FILTER_KEYS = frozenset(
    {
        "button_click",
        "text_link",
        "logo_home",
        "click_phone",
        "click_whatsapp",
        "click_to_top",
        "card_click",
        "image_click",
    }
)

BUTTON_CLASS_TOKENS = (
    "btn",
    "button",
    "wp-block-button",
    "elementor-button",
    "button--primary",
    "cta-button",
    "cta-btn",
)

TEXT_LINK_CLASS_TOKENS = (
    "menu-link",
    "nav-link",
    "menu__link",
    "wp-block-navigation-item",
    "navigation-item",
    "site-nav",
)

LOGO_CLASS_TOKENS = (
    "logo",
    "site-logo",
    "custom-logo-link",
    "navbar-brand",
    "brand-logo",
)

PHONE_CLASS_TOKENS = ("phone", "contact-phone", "call-button", "tel-link")

WHATSAPP_CLASS_TOKENS = ("whatsapp", "wa-button", "floating-whatsapp")

SCROLL_TOP_CLASS_TOKENS = (
    "back-to-top",
    "backtotop",
    "scroll-top",
    "scrolltop",
    "to-top",
    "totop",
    "go-top",
)

CARD_CLASS_TOKENS = (
    "card",
    "team-card",
    "product-card",
    "blog-card",
    "category-card",
    "node",
    "wp-block-post",
    "listing-item",
    "grid-item",
)

IMAGE_CLASS_TOKENS = (
    "gallery-image",
    "hero-image",
    "banner-image",
    "featured-image",
)


def _field(meta: Dict[str, Any], name: str) -> str:
    return str(meta.get(name) or "").strip()


def _class_haystack(meta: Dict[str, Any]) -> str:
    parts = [
        _field(meta, "class"),
        _field(meta, "class_name"),
        _field(meta, "selector"),
        _field(meta, "aria_label"),
        _field(meta, "parent_container"),
    ]
    return " ".join(parts).lower()


def _matches(tokens: Tuple[str, ...], haystack: str) -> bool:
    if not haystack:
        return False
    return any(token in haystack for token in tokens)


def _is_whatsapp_href(href: str) -> bool:
    low = href.lower()
    return (
        "wa.me/" in low
        or "api.whatsapp.com" in low
        or "whatsapp.com/send" in low
    )


def _is_home_href(href: str) -> bool:
    low = href.lower().strip()
    if not low or low in {"#", "/"}:
        return True
    try:
        path = urlparse(low).path or "/"
        if path in {"/", ""}:
            return True
        last = path.rstrip("/").rsplit("/", 1)[-1]
        return last in {"index.html", "index.htm", "home", "home.html"}
    except Exception:
        return False


def _is_scroll_to_top(href: str, class_blob: str, parent: str) -> bool:
    low_href = href.lower()
    if low_href in {"#top", "#", "#scroll-top", "#back-to-top"}:
        return True
    if low_href.endswith("#top") or low_href.endswith("#scroll-top"):
        return True
    if _matches(SCROLL_TOP_CLASS_TOKENS, class_blob):
        return True
    return parent == "floating_widget" and _matches(SCROLL_TOP_CLASS_TOKENS, class_blob)


def _is_button_like(tag: str, role: str, input_type: str, class_blob: str) -> bool:
    if tag in {"button", "input"}:
        if tag == "input" and input_type not in {"", "button", "submit", "image"}:
            return False
        return True
    if role == "button":
        return True
    if tag == "a" and _matches(BUTTON_CLASS_TOKENS, class_blob):
        return True
    if _matches(BUTTON_CLASS_TOKENS, class_blob) and "nav-link" not in class_blob:
        return True
    return False


def _looks_click_related(meta: Dict[str, Any]) -> bool:
    tag = _field(meta, "tag").lower()
    if tag in {"button", "input", "a", "img", "article", "div"}:
        return True
    if _field(meta, "link_kind") or _field(meta, "interaction_kind"):
        return True
    if _field(meta, "nav_role"):
        return True
    placement = _field(meta, "placement_id").lower()
    return placement in {
        "header_nav",
        "footer",
        "hero_banner",
        "card_listing",
        "carousel",
        "sidebar",
        "sticky_bar",
    }


DROPDOWN_TOGGLE_CLASS_TOKENS = (
    "nav-dropdown-toggle",
    "dropdown-toggle",
    "dropdown-btn",
    "menu-toggle",
    "nav-toggle",
)

FOOTER_CLASS_TOKENS = (
    "footer",
    "site-footer",
    "page-footer",
    "footer-col",
    "footer-nav",
    "footer-link",
)


def _is_nav_dropdown_toggle(meta: Dict[str, Any], class_blob: str) -> bool:
    """True for nav menu openers (not destination CTAs)."""
    tag = _field(meta, "tag").lower()
    role = _field(meta, "role").lower()
    aria_haspopup = _field(meta, "aria_haspopup").lower() or _field(meta, "aria-haspopup").lower()
    interaction_kind = normalize_legacy_click_filter_key(_field(meta, "interaction_kind"))
    if interaction_kind in {"hover_dropdown", "dropdown"}:
        return True
    if aria_haspopup in {"true", "menu", "listbox"}:
        return True
    if _matches(DROPDOWN_TOGGLE_CLASS_TOKENS, class_blob):
        return True
    if tag == "button" and ("dropdown" in class_blob or "haspopup" in class_blob):
        return True
    if role == "button" and _matches(DROPDOWN_TOGGLE_CLASS_TOKENS, class_blob):
        return True
    return False


def _is_footer_text_link(meta: Dict[str, Any], class_blob: str, placement: str, parent: str) -> bool:
    tag = _field(meta, "tag").lower()
    if tag != "a":
        return False
    if placement == "footer" or parent == "footer":
        return True
    return _matches(FOOTER_CLASS_TOKENS, class_blob)


def classify_gtm_click_interaction(
    meta: Dict[str, Any],
) -> Tuple[Optional[str], float, Dict[str, Any]]:
    """
    Classify a click candidate into one of the eight GTM click interaction types.

    Priority follows the product segregation table (phone/WhatsApp/top/logo/image/card/link/button).
    """
    if not isinstance(meta, dict) or not _looks_click_related(meta):
        return None, 0.0, {"reason": "not_click_candidate"}

    signals: Dict[str, Any] = {"inputs": dict(meta)}
    tag = _field(meta, "tag").lower()
    href = _field(meta, "href")
    href_low = href.lower()
    class_blob = _class_haystack(meta)
    placement = _field(meta, "placement_id").lower()
    parent = _field(meta, "parent_container").lower()
    link_kind = _field(meta, "link_kind").lower()
    interaction_kind = normalize_legacy_click_filter_key(_field(meta, "interaction_kind"))
    nav_role = _field(meta, "nav_role").lower()
    role = _field(meta, "role").lower()
    input_type = _field(meta, "input_type").lower()
    has_image = bool(meta.get("has_image"))

    if link_kind == "tel" or href_low.startswith("tel:") or _matches(PHONE_CLASS_TOKENS, class_blob):
        signals["rule"] = "click_phone"
        return "click_phone", 0.98, signals

    if link_kind == "whatsapp" or _is_whatsapp_href(href_low) or _matches(WHATSAPP_CLASS_TOKENS, class_blob):
        signals["rule"] = "click_whatsapp"
        return "click_whatsapp", 0.98, signals

    if interaction_kind == "click_to_top" or link_kind == "click_to_top" or _is_scroll_to_top(
        href_low, class_blob, parent
    ):
        signals["rule"] = "click_to_top"
        return "click_to_top", 0.96, signals

    # Nav dropdown openers belong to hover/dropdown probes — never button_click CTAs.
    if _is_nav_dropdown_toggle(meta, class_blob):
        signals["rule"] = "hover_dropdown"
        return "hover_dropdown", 0.95, signals

    if (
        link_kind == "image_click"
        or interaction_kind == "image_click"
        or tag == "img"
        or (has_image and tag in {"a", "button", "input"})
        or _matches(IMAGE_CLASS_TOKENS, class_blob)
    ):
        signals["rule"] = "image_click"
        return "image_click", 0.94, signals

    if (
        nav_role == "logo_home"
        or (
            _matches(LOGO_CLASS_TOKENS, class_blob)
            and _is_home_href(href_low)
        )
        or (placement == "header_nav" and _matches(LOGO_CLASS_TOKENS, class_blob))
    ):
        signals["rule"] = "logo_home"
        return "logo_home", 0.93, signals

    # Footer destination links are text links, not buttons.
    if link_kind == "text_link" or _is_footer_text_link(meta, class_blob, placement, parent):
        signals["rule"] = "text_link_footer" if placement == "footer" or parent == "footer" else "text_link"
        return "text_link", 0.9, signals

    if (
        placement == "card_listing"
        or parent == "card"
        or tag == "article"
        or _matches(CARD_CLASS_TOKENS, class_blob)
    ):
        signals["rule"] = "card_click"
        return "card_click", 0.9, signals

    if _is_button_like(tag, role, input_type, class_blob):
        signals["rule"] = "button_click"
        return "button_click", 0.88, signals

    if tag == "a":
        if _matches(TEXT_LINK_CLASS_TOKENS, class_blob):
            signals["rule"] = "text_link"
            return "text_link", 0.86, signals
        if placement in {"header_nav", "footer", "sidebar"}:
            signals["rule"] = "text_link_nav"
            return "text_link", 0.84, signals
        signals["rule"] = "text_link_generic"
        return "text_link", 0.78, signals

    signals["rule"] = "button_click_default"
    return "button_click", 0.72, signals
