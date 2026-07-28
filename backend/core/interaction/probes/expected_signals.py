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

Verdict policy for a constrained key: PASS when the expected signal is present; WARN (never a
silent PASS) when some other interaction XDM fired — the interaction IS tracked, just not in the
expected shape — or when only page-view / non-interaction Edge traffic arrived (Mistracked:
data came, wrongly); FAIL when nothing fired at all (Dark Data).
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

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
        # Readable non-interaction XDM (e.g. pageView only) → Mistracked.
        # Unreadable / empty bodies stay None so callers keep the legacy path.
        pushes = _pushes(capture)
        observed_types = sorted(
            {
                str(push.get("event") or "").strip()
                for push in pushes
                if str(push.get("event") or "").strip()
            }
        )
        if observed_types:
            return (
                "WARN",
                "AEP Edge traffic observed but not interaction-shaped for this control"
                f" (observed eventType(s): {', '.join(observed_types[:5])})"
                f"; expected {signal}",
            )
        return None  # nothing tracked at all — legacy FAIL already says exactly that

    pushes = _pushes(capture)
    if _matches(signal, pushes):
        if signal == SIGNAL_LINK_CLICK:
            # Attribute the beacon to the element we actually clicked. A beacon does not always
            # leave the browser inside the window of the interaction that caused it (alloy queues
            # the first events behind its identity round trip), so an earlier probe's link-click
            # can surface in this probe's window and false-PASS an untracked control — live-observed
            # on the interactions bench 2026-07-12, where a hamburger button "passed" on the beacon
            # of a menu anchor clicked by the previous probe.
            names = _link_click_names(pushes)
            control = _normalize_text(control_label)
            if control:
                if not names:
                    return (
                        "FAIL",
                        "Link-click XDM was captured but has no webInteraction.name — "
                        "cannot attribute tracking to this control",
                    )
                if not any(
                    _name_relates_to_control(
                        n,
                        control_label,
                        interaction_filter_key=interaction_filter_key,
                    )
                    for n in names
                ):
                    return (
                        "FAIL",
                        "Link-click XDM was captured but it names another element "
                        f"({', '.join(sorted(set(names))[:3])}) — no tracking attributable to this "
                        "control's interaction",
                    )
            if aep_link_clicks_are_exit_only(pushes):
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
    return (
        "WARN",
        "AEP interaction tracking fired but not in the expected shape for this interaction "
        f"(expected {signal}"
        + (f"; observed eventType(s): {', '.join(observed[:5])}" if observed else "")
        + ")",
    )
