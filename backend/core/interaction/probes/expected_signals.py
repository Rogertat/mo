"""Per-interaction expected AEP signal — the legacy-path subtype discriminator (fix plan F8).

Without this, the legacy (non-prescriptive) probe verdict counted ANY non-page-view eventType
inside the capture window as a PASS (beacon_capture.CaptureResult.interaction_count), with no
per-subtype assertion: a site scroll beacon landing in a carousel click's window PASSed the
carousel, and a click tracked with the wrong XDM shape PASSed too.

The expected signal per key comes from the Phase-2 ground-truth call log
(docs/aep-interaction-call-log/, captured 2026-07-12 on xerabankaep.xerago.com + Luma):

* Every click-shaped interaction observed live — buttons, links, tel:/wa.me exits,
  card/image anchors, form submit buttons, toast/dialog buttons — fires
  ``web.webinteraction.linkClicks`` with ``webInteraction.linkClicks.value = 1``.
  When Alloy auto-collects those as ``webInteraction.type=exit`` only, treat as
  Mis-Track (WARN), not Accurate — intentional CTAs use ``type=other``.
* Search (Luma) resolves to the results page-view rather than a search-specific eventType, so a
  site-search XDM (``siteSearch`` / an eventType containing "search") OR any interaction XDM is
  acceptable — the search probe keeps its own dedicated payload check.
* Scroll rules deploy ``web.webinteraction.scroll``.
* Keys whose real-world XDM shape we have NOT observed (hover subtypes, gesture subtypes, media
  playback, feedback observation) stay unconstrained: any interaction XDM counts, exactly as
  before. Guessing a shape for them would trade a false-PASS for a false-FAIL.

Verdict policy for a constrained key: PASS when the expected signal is present; WARN for
mis-tagged variants (e.g. exit-only linkClicks) and for generic catch-all identity
(e.g. webInteraction.name=adobeEvent on every CTA — Option C finding); FAIL (Dark Data)
when the expected interaction signal is missing — including when only destination
page-view or auto-scroll XDM arrives after a navigating click.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from core.interaction.probes.beacon_capture import CaptureResult
from util.aep_xdm_utils import (
    aep_link_clicks_are_exit_only,
    has_web_interaction_link_click,
    parse_aep_post_data,
    push_is_xdm_interaction,
)

# Probe config / inventory often labels the same control "Scroll to top" while alloy
# names it after aria-label "Back to top" (and vice versa). Treat the family as one control.
_CLICK_TO_TOP_LABEL_RE = re.compile(
    r"^(?:(?:scroll|back|return|go)\s+)?(?:to\s+)?top"
    r"(?:\s+of\s+(?:the\s+)?(?:page|site))?$",
    re.IGNORECASE,
)

# Catch-all / placeholder names sites often put on every CTA across AEP / Launch / GTM.
# Tracking fired, but CTA-level identity is missing — report as a finding (WARN), not Dark Data.
_GENERIC_INTERACTION_NAMES = frozenset(
    {
        "adobeevent",
        "adobe event",
        "adobe_event",
        "linkclick",
        "link click",
        "link_click",
        "click",
        "cta",
        "cta click",
        "cta_click",
        "button",
        "button click",
        "button_click",
        "interaction",
        "custom event",
        "customevent",
        "custom_event",
        "event",
        "track",
        "tracking",
        "select_content",
        "select content",
        "lnk_o",
        "lnk_e",
        "general link",
        "custom link",
        "customlink",
        "exit link",
        "download link",
        "scroll percentage",
        "scroll percent",
        "scroll%",
        "percentage scrolled",
    }
)

SIGNAL_LINK_CLICK = "link_click"
SIGNAL_SCROLL = "scroll"
SIGNAL_SEARCH = "search"

# key -> expected signal. Keys absent from this map are unconstrained (legacy any-interaction).
EXPECTED_AEP_SIGNALS: Dict[str, str] = {
    # Click Interactions — all observed live as linkClicks (incl. exit links)
    "button_click": SIGNAL_LINK_CLICK,
    "text_link": SIGNAL_LINK_CLICK,
    "logo_home": SIGNAL_LINK_CLICK,
    "click_phone": SIGNAL_LINK_CLICK,
    "click_whatsapp": SIGNAL_LINK_CLICK,
    "click_to_top": SIGNAL_LINK_CLICK,
    "card_click": SIGNAL_LINK_CLICK,
    "image_click": SIGNAL_LINK_CLICK,
    # Selection Interactions — tab/chip/category/sort controls are clicks
    "dropdown": SIGNAL_LINK_CLICK,
    "multi_select_dropdown": SIGNAL_LINK_CLICK,
    "tabs": SIGNAL_LINK_CLICK,
    "filters": SIGNAL_LINK_CLICK,
    "sort_selection": SIGNAL_LINK_CLICK,
    "category_selection": SIGNAL_LINK_CLICK,
    "location": SIGNAL_LINK_CLICK,
    # Popup & Overlay Interactions — opened/closed by clicking a control
    "popup": SIGNAL_LINK_CLICK,
    "modal_interaction": SIGNAL_LINK_CLICK,
    "alert_popup": SIGNAL_LINK_CLICK,
    "side_drawer": SIGNAL_LINK_CLICK,
    "fullscreen_overlay": SIGNAL_LINK_CLICK,
    # Navigation Interactions — links and toggles
    "menu_navigation": SIGNAL_LINK_CLICK,
    "hamburger_menu": SIGNAL_LINK_CLICK,
    "breadcrumb_navigation": SIGNAL_LINK_CLICK,
    "pagination": SIGNAL_LINK_CLICK,
    "sidebar_navigation": SIGNAL_LINK_CLICK,
    "anchor_link_navigation": SIGNAL_LINK_CLICK,
    # Media Interactions — carousel/lightbox/gallery/zoom are clicks (video playback is not)
    "carousel_slider": SIGNAL_LINK_CLICK,
    "image_zoom": SIGNAL_LINK_CLICK,
    "lightbox_interaction": SIGNAL_LINK_CLICK,
    "gallery_interaction": SIGNAL_LINK_CLICK,
    "hero_banner": SIGNAL_LINK_CLICK,
    # Feedback Interactions — the two that really click
    "toast_notifications": SIGNAL_LINK_CLICK,
    "confirmation_dialogs": SIGNAL_LINK_CLICK,
    # Authentication Interactions — submit/toggle clicks (Luma login: linkClicks 'SIGN IN')
    "login": SIGNAL_LINK_CLICK,
    "signup": SIGNAL_LINK_CLICK,
    "password_toggle": SIGNAL_LINK_CLICK,
    "forgot_password": SIGNAL_LINK_CLICK,
    "social_login": SIGNAL_LINK_CLICK,
    # Scroll Interactions — vertical + subtypes require web.webinteraction.scroll
    "scroll": SIGNAL_SCROLL,
    "horizontal_scroll": SIGNAL_SCROLL,
    "infinite_scroll": SIGNAL_SCROLL,
    "sticky_scroll": SIGNAL_SCROLL,
    "scroll_reveal_animation": SIGNAL_SCROLL,
    "parallax_scroll": SIGNAL_SCROLL,
    # Input Interactions
    "search": SIGNAL_SEARCH,
}


def expected_signal_for(interaction_filter_key: str) -> Optional[str]:
    return EXPECTED_AEP_SIGNALS.get(str(interaction_filter_key or "").strip().lower())


def _pushes(capture: CaptureResult) -> List[dict]:
    pushes: List[dict] = []
    for beacon in capture.beacons or []:
        pushes.extend(parse_aep_post_data(getattr(beacon, "post_data", "") or ""))
    return pushes


def _matches(signal: str, pushes: List[dict]) -> bool:
    if signal == SIGNAL_LINK_CLICK:
        return has_web_interaction_link_click(pushes)
    if signal == SIGNAL_SCROLL:
        return any(
            str(push.get("event") or "").lower() == "web.webinteraction.scroll" for push in pushes
        )
    if signal == SIGNAL_SEARCH:
        return any(
            "search" in str(push.get("event") or "").lower() or "siteSearch" in push
            for push in pushes
        )
    return False


def _normalize_text(value: str) -> str:
    return " ".join(str(value or "").split()).strip().lower()


def is_generic_interaction_name(name: str) -> bool:
    """True when webInteraction.name is a catch-all placeholder (e.g. adobeEvent)."""
    normalized = _normalize_text(name)
    if not normalized:
        return False
    compact = normalized.replace("-", " ").replace("_", " ")
    compact = " ".join(compact.split())
    if compact in _GENERIC_INTERACTION_NAMES:
        return True
    # also accept compacted form without spaces (adobeevent already in set)
    return compact.replace(" ", "") in {
        n.replace(" ", "") for n in _GENERIC_INTERACTION_NAMES
    }


def _link_click_names(pushes: List[dict]) -> List[str]:
    names: List[str] = []
    for push in pushes:
        web = push.get("web")
        if not isinstance(web, dict):
            continue
        web_interaction = web.get("webInteraction")
        if isinstance(web_interaction, dict):
            name = str(web_interaction.get("name") or "").strip()
            if name:
                names.append(name)
    return names


def _is_click_to_top_label(value: str) -> bool:
    return bool(_CLICK_TO_TOP_LABEL_RE.match(_normalize_text(value)))


def _name_relates_to_control(
    name: str,
    control_label: str,
    *,
    interaction_filter_key: str = "",
) -> bool:
    """True when a captured link-click's ``webInteraction.name`` plausibly IS this control.

    alloy names a link click after the element's text/aria-label, so the two normally coincide;
    container-based probes (a form) carry the container's text, which CONTAINS the submit button's
    name. Substring in either direction covers both without demanding an exact match.

    For ``click_to_top``, also equate synonym labels (Scroll to top ↔ Back to top).
    """
    beacon = _normalize_text(name)
    control = _normalize_text(control_label)
    if not control:
        return True  # probe didn't supply a label — can't attribute further
    if not beacon:
        # Named control + anonymous linkClicks is how leftover beacons false-PASS click-to-top
        # / CTA probes when the site never tracked that control.
        return False
    if beacon in control or control in beacon:
        return True
    key = str(interaction_filter_key or "").strip().lower()
    if key == "click_to_top" and _is_click_to_top_label(beacon) and _is_click_to_top_label(control):
        return True
    return False


def identity_finding_for_names(
    names: List[str],
    control_label: str,
    *,
    interaction_filter_key: str = "",
    platform_label: str = "Tracking",
    require_name: bool = True,
) -> Optional[tuple]:
    """Option C identity check for any interaction (click, scroll, search, hover, …).

    Returns:
      None — identity OK, no control label, or name not required and absent
      (WARN, detail) — generic catch-all name finding
      (FAIL, detail) — wrong/missing attributable name
    """
    control = _normalize_text(control_label)
    if not control:
        return None
    cleaned = [str(n).strip() for n in (names or []) if str(n).strip()]
    if not cleaned:
        if not require_name:
            return None
        return (
            "FAIL",
            f"{platform_label} interaction beacon captured but has no interaction name — "
            "cannot attribute tracking to this control",
        )
    if any(
        _name_relates_to_control(
            n,
            control_label,
            interaction_filter_key=interaction_filter_key,
        )
        for n in cleaned
    ):
        return None
    unique_names = sorted(set(cleaned))
    shown = ", ".join(unique_names[:3])
    if all(is_generic_interaction_name(n) for n in unique_names):
        label = control_label.strip()
        return (
            "WARN",
            "Finding: interaction tracking fired, but the interaction name is a generic "
            f"placeholder ({shown}) instead of this control"
            f"{f' ({label})' if label else ''}. "
            "Per-interaction reporting is not possible while every action shares the "
            "same name — map AEP webInteraction.name, Launch pev2 / link name, or "
            "GTM event/link_text to the element label or id.",
        )
    return (
        "FAIL",
        f"{platform_label} interaction beacon names another element ({shown}) — "
        "no tracking attributable to this control's interaction",
    )


def interaction_identity_names_from_beacon(
    platform: str,
    url: str,
    body: str = "",
) -> List[str]:
    """Extract candidate identity strings from any platform interaction beacon."""
    from core.audit.cdp_slice.beacon import extract_payload_summary
    from core.platform.ids import (
        PLATFORM_AEP_WEBSDK,
        PLATFORM_GTM,
        PLATFORM_LAUNCH,
        normalize_platform_id,
    )

    platform_id = normalize_platform_id(platform)
    summary = extract_payload_summary(platform_id, url, body)
    names: List[str] = []

    def _add(value: Any) -> None:
        text = str(value or "").strip()
        if text and text not in names:
            names.append(text)

    if platform_id == PLATFORM_AEP_WEBSDK:
        _add(summary.get("interaction_name"))
        # eventType can be a weak generic when name is absent (still useful as signal)
        et = str(summary.get("event_type") or "").strip()
        if et and "linkclick" in et.lower().replace(".", "").replace("_", ""):
            pass  # prefer interaction_name only for clicks
    elif platform_id == PLATFORM_LAUNCH:
        _add(summary.get("link_name"))  # pev2 — clicks, custom links, some scroll labels
        events = str(summary.get("events") or "").strip()
        if events:
            for part in events.replace("|", ",").split(","):
                token = part.strip()
                if token and not token.lower().startswith("event") and not token.isdigit():
                    _add(token)
    elif platform_id == PLATFORM_GTM:
        for key in (
            "link_text",
            "button_text",
            "cta_text",
            "event_label",
            "param_n",
            "link_id",
            "event",
        ):
            _add(summary.get(key))
    return names


# Backward-compatible alias
click_identity_names_from_beacon = interaction_identity_names_from_beacon


def _interaction_names_from_pushes(pushes: List[dict]) -> List[str]:
    """Any webInteraction.name on XDM pushes (click, scroll, custom, …)."""
    return _link_click_names(pushes)


def aep_signal_verdict(
    interaction_filter_key: str,
    capture: CaptureResult,
    control_label: str = "",
) -> Optional[tuple]:
    """Return ``(status, detail)`` for a constrained key, or ``None`` to keep the legacy verdict.

    ``None`` means "this key has no observed expected shape" — the caller keeps the existing
    any-interaction-XDM behavior unchanged.
    """
    signal = expected_signal_for(interaction_filter_key)
    if not signal:
        return None
    if capture.interaction_count <= 0:
        if signal == SIGNAL_SEARCH:
            return (
                "FAIL",
                "No AEP interaction tracking captured after search — "
                "cannot mark Accurate",
            )
        return None  # nothing interaction-shaped — legacy FAIL (Dark Data)

    pushes = _pushes(capture)
    if _matches(signal, pushes):
        names = _interaction_names_from_pushes(pushes)
        # Clicks must carry a control-attributable name; scroll/search may omit name
        # but still WARN when a generic placeholder is present.
        finding = identity_finding_for_names(
            names,
            control_label,
            interaction_filter_key=interaction_filter_key,
            platform_label="AEP",
            require_name=(signal == SIGNAL_LINK_CLICK),
        )
        if finding is not None:
            return finding
        if signal == SIGNAL_LINK_CLICK and aep_link_clicks_are_exit_only(pushes):
            return (
                "WARN",
                "Exit-link XDM only (webInteraction.type=exit) — mistracked; "
                "expected intentional linkClicks with type=other",
            )
        return ("PASS", f"Captured the expected AEP signal for this interaction ({signal})")

    observed = sorted(
        {
            str(push.get("event") or "").strip()
            for push in pushes
            if push_is_xdm_interaction(push) and push.get("event")
        }
    )
    if not pushes:
        # Interaction beacons were seen but no body was readable (fire-and-forget without a
        # recoverable payload): can't disprove the expected shape — keep the legacy PASS.
        return None
    # Other interaction XDM (e.g. scroll after redirect) without the expected signal → Dark Data.
    return (
        "FAIL",
        "No expected AEP signal for this interaction "
        f"(expected {signal}"
        + (f"; observed eventType(s): {', '.join(observed[:5])}" if observed else "")
        + ")",
    )
