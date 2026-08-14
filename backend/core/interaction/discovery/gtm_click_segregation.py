"""GTM click interaction segregation by DOM tag, URL, CSS class, and placement."""

from __future__ import annotations

import re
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

# Extra known brand-mark classes that do not contain a logo_* / *-logo token.
_LOGO_ALIAS_TOKENS = frozenset({"navbar-brand"})


def class_has_token_pattern(
    class_blob: str,
    token: str,
    *,
    aliases: Optional[frozenset] = None,
) -> bool:
    """True when any CSS class matches ``token`` / ``token-*`` / ``token_*`` / ``*-token`` / ``*_token``.

    Also matches compound tokens where a ``-`` / ``_`` segment equals ``token``
    (e.g. ``custom-logo-link``, ``site-search-toggle``).
    """
    needle = str(token or "").strip().lower()
    if not needle:
        return False
    raw = str(class_blob or "").strip().lower()
    if not raw:
        return False

    alias_set = aliases or frozenset()
    tokens = [t for t in re.split(r"[\s\"'./]+", raw) if t]
    for tok in tokens:
        if tok in alias_set:
            return True
        if tok == needle:
            return True
        if tok.startswith((f"{needle}-", f"{needle}_", f"{needle}__", f"{needle}--")):
            return True
        if tok.endswith((f"-{needle}", f"_{needle}")):
            return True
        if needle in tok and any(
            part == needle for part in re.split(r"[-_]+", tok) if part
        ):
            return True
    return False


def class_has_logo_pattern(class_blob: str) -> bool:
    """True when any CSS class matches logo brand-mark patterns.

    Accepted shapes (case-insensitive):
    - exact ``logo``
    - ``logo-*`` / ``logo_*`` (and BEM ``logo__*`` / ``logo--*``)
    - ``*-logo`` / ``*_logo``
    - compound tokens where a ``-`` / ``_`` segment is exactly ``logo``
      (e.g. ``custom-logo-link``)
    """
    return class_has_token_pattern(
        class_blob,
        "logo",
        aliases=_LOGO_ALIAS_TOKENS,
    )


def class_has_search_pattern(class_blob: str) -> bool:
    """True when any CSS class matches search control patterns.

    Accepted shapes: ``search`` / ``search-*`` / ``search_*`` / ``*-search`` / ``*_search``
    (e.g. ``search-toggle``, ``site-search``, ``search_panel``).
    """
    return class_has_token_pattern(class_blob, "search")


def class_has_dropdown_pattern(class_blob: str) -> bool:
    """True when any CSS class matches dropdown control patterns.

    Accepted shapes: ``dropdown`` / ``dropdown-*`` / ``dropdown_*`` / ``*-dropdown`` /
    ``*_dropdown`` / compound tokens with a ``dropdown`` segment
    (e.g. ``nav-dropdown``, ``nav-dropdown-toggle``, ``dropdown-menu``).
    """
    return class_has_token_pattern(class_blob, "dropdown")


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


def _own_class_haystack(meta: Dict[str, Any]) -> str:
    """Element's own class fields only — used to *create* heuristic classifications."""
    parts = [
        _field(meta, "class"),
        _field(meta, "class_name"),
    ]
    return " ".join(p for p in parts if p).lower()


def _context_haystack(meta: Dict[str, Any]) -> str:
    """Selector / aria / parent context — may support confidence, never create a class."""
    parts = [
        _field(meta, "selector"),
        _field(meta, "aria_label") or _field(meta, "aria-label"),
        _field(meta, "parent_container"),
    ]
    return " ".join(p for p in parts if p).lower()


def _class_haystack(meta: Dict[str, Any]) -> str:
    """Backward-compatible full haystack (own + context). Prefer `_own_class_haystack`."""
    own = _own_class_haystack(meta)
    ctx = _context_haystack(meta)
    return f"{own} {ctx}".strip()


_CLICK_LINK_KINDS = frozenset(
    {
        "cta",
        "text_link",
        "image_click",
        "tel",
        "whatsapp",
        "click_to_top",
        "button_click",
        "card_click",
        "internal_campaign",
    }
)


def has_click_evidence(meta: Dict[str, Any]) -> bool:
    """True when the element looks like a click/CTA target rather than a pure hover opener."""
    link_kind = _field(meta, "link_kind").lower()
    if link_kind in _CLICK_LINK_KINDS:
        return True
    href = _field(meta, "href")
    if href and href not in {"#", ""}:
        # Hash-only anchors used by nav menus are not strong click evidence by themselves
        # when paired with an explicit hover interaction_kind (handled by callers).
        if not href.startswith("#"):
            return True
    tag = _field(meta, "tag").lower()
    if tag in {"a", "button"} and bool(meta.get("has_click_handler")):
        return True
    return False


def has_positive_hover_signal(meta: Dict[str, Any]) -> bool:
    """Discovery-typed hover only — aria-haspopup alone is not enough on CTAs."""
    interaction_kind = normalize_legacy_click_filter_key(_field(meta, "interaction_kind"))
    return interaction_kind in {"hover_dropdown", "dropdown"}


def _matches(tokens: Tuple[str, ...], haystack: str) -> bool:
    """Word-boundary / whole-token match — no bare substring (`nav-toggle` ⊄ `…-nav-toggle-…`)."""
    if not haystack:
        return False
    parts = [t for t in re.split(r"[\s\"'./]+", haystack.lower()) if t]
    for token in tokens:
        needle = str(token or "").strip().lower()
        if not needle:
            continue
        for part in parts:
            if part == needle:
                return True
    return False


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


def _is_scroll_to_top(
    href: str,
    class_blob: str,
    parent: str,
    *,
    aria_label: str = "",
    text: str = "",
    title: str = "",
) -> bool:
    low_href = href.lower()
    if low_href in {"#top", "#", "#scroll-top", "#back-to-top", "#page-top"}:
        return True
    if low_href.endswith("#top") or low_href.endswith("#scroll-top"):
        return True
    if _matches(SCROLL_TOP_CLASS_TOKENS, class_blob):
        return True
    label_blob = f"{aria_label} {text} {title}".lower()
    if any(
        token in label_blob
        for token in ("back to top", "scroll to top", "to top of page", "return to top")
    ):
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
    """True for nav menu openers (not destination CTAs).

    Click-evidence elements require a positive hover signal; class / aria-haspopup
    heuristics alone must not flip CTAs to hover_dropdown.
    """
    if has_positive_hover_signal(meta):
        return True
    if has_click_evidence(meta):
        return False

    tag = _field(meta, "tag").lower()
    role = _field(meta, "role").lower()
    aria_haspopup = _field(meta, "aria_haspopup").lower() or _field(meta, "aria-haspopup").lower()
    # Own-class only for creating a hover classification from tokens.
    own = class_blob or _own_class_haystack(meta)
    if class_has_dropdown_pattern(own) or _matches(DROPDOWN_TOGGLE_CLASS_TOKENS, own):
        return True
    if tag == "button" and class_has_dropdown_pattern(own):
        return True
    if role == "button" and (
        class_has_dropdown_pattern(own) or _matches(DROPDOWN_TOGGLE_CLASS_TOKENS, own)
    ):
        return True
    # aria-haspopup may tip a non-CTA control toward hover — never a click-evidence CTA.
    if aria_haspopup in {"true", "menu", "listbox"}:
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
    own_class = _own_class_haystack(meta)
    class_blob = own_class  # class-token heuristics use own class only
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
        href_low,
        class_blob,
        parent,
        aria_label=_field(meta, "aria_label") or _field(meta, "aria-label"),
        text=_field(meta, "text") or _field(meta, "control_label"),
        title=_field(meta, "title"),
    ):
        signals["rule"] = "click_to_top"
        return "click_to_top", 0.96, signals

    # Nav dropdown openers belong to hover/dropdown probes — never button_click CTAs.
    if _is_nav_dropdown_toggle(meta, class_blob):
        signals["rule"] = "hover_dropdown"
        if has_positive_hover_signal(meta):
            signals["positive_hover_signal"] = True
        return "hover_dropdown", 0.95, signals

    if link_kind in {"cta", "button_click"}:
        signals["rule"] = "link_kind_cta"
        return "button_click", 0.92, signals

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
        or class_has_logo_pattern(class_blob)
        or _matches(LOGO_CLASS_TOKENS, class_blob)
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
