"""Compare expected tracking contracts against observed beacons and data layer pushes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union

from core.platform.launch.analytics_beacon import (
    BEACON_KIND_INTERACTION,
    BEACON_KIND_PAGE_VIEW,
    LINK_TYPE_CUSTOM,
    LINK_TYPE_DOWNLOAD,
    LINK_TYPE_EXIT,
)
from core.heal.launch.core.runtime_proof import resolve_data_layer_path
from core.contract.datalayer_event_matcher import filter_pushes_matching_event_key
from core.platform.aep_websdk.xdm_utils import (
    aep_events_from_beacon,
    aep_link_clicks_are_exit_only,
    has_web_interaction_link_click,
    push_is_xdm_interaction,
)
from core.platform.gtm.ga4_collect_utils import (
    ga4_events_from_beacon,
    gtm_click_proof_event_names,
    gtm_click_proofs_are_outbound_exit_only,
    is_gtm_click_interaction_filter_key,
    normalize_ga4_event_name,
)
from core.platform.gtm.form_events import (
    gtm_form_proof_event_names,
    normalize_prescriptive_form_phase,
)
from core.contract.blueprint.defaults import (
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
)
from core.contract.generator import TrackingContract

GAP_MISSING_TRACKING = "missing_tracking"
GAP_MISSING_DATALAYER = "missing_datalayer"
GAP_WRONG_EVENT = "wrong_event"
GAP_WRONG_BEACON_TYPE = "wrong_beacon_type"
GAP_EXIT_LINK = "exit_link"
GAP_MISSING_FIELD = "missing_field"
GAP_DUPLICATE_TRACKING = "duplicate_tracking"
GAP_UNCLASSIFIED_ELEMENT = "unclassified_element"
GAP_NO_BLUEPRINT = "no_blueprint"


def _normalize_ui_platform(platform: Optional[str]) -> str:
    raw = str(platform or "").strip().lower()
    if raw in {PLATFORM_GTM, "ga4", "google_tag_manager"}:
        return PLATFORM_GTM
    if raw in {PLATFORM_AEP_WEBSDK, "aep", "websdk"}:
        return PLATFORM_AEP_WEBSDK
    if raw in {PLATFORM_ADOBE_LAUNCH, "launch", "adobe", "adobe_analytics"}:
        return PLATFORM_ADOBE_LAUNCH
    return PLATFORM_GTM


def _cta_tracking_nouns(platform: Optional[str]) -> Dict[str, str]:
    """Plain-language nouns for CTA detail copy, keyed by platform."""
    norm = _normalize_ui_platform(platform)
    if norm == PLATFORM_ADOBE_LAUNCH:
        return {
            "calls": "Adobe Analytics beacons",
            "event": "Adobe Analytics event",
            "call": "Adobe Analytics call",
        }
    if norm == PLATFORM_AEP_WEBSDK:
        return {
            "calls": "AEP Edge calls",
            "event": "AEP event",
            "call": "AEP call",
        }
    return {
        "calls": "GA4 calls",
        "event": "GA4 event",
        "call": "GA4 call",
    }


def _gtm_should_flag_duplicate_tracking(expected: TrackingContract) -> bool:
    """Duplicate hits of the *same* expected interaction event → Mistracked.

    Form phases can legitimately fire once per form on the page, so they stay Accurate.
    """
    filter_key = str(expected.interaction_filter_key or "").strip().lower()
    if filter_key == "form":
        return False
    if filter_key == "page_load":
        return True
    if is_gtm_click_interaction_filter_key(filter_key):
        return True
    event_norm = normalize_ga4_event_name(str(expected.datalayer_event_name or ""))
    return event_norm in {"page_view", "pageview"}


def _gtm_same_event_duplicate_count(event_names: List[str]) -> int:
    """Return max count of any single normalized event name (0 if none)."""
    counts: Dict[str, int] = {}
    for name in event_names or []:
        key = normalize_ga4_event_name(str(name or ""))
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
    return max(counts.values()) if counts else 0


def _gtm_click_proof_same_event_hit_count(pushes: List[Dict[str, Any]]) -> int:
    """Max times any single click-proof event name appears in pushes (not distinct names)."""
    from core.platform.gtm.ga4_collect_utils import (
        ga4_event_name_from_push,
        is_ga4_click_proof_event_name,
    )

    counts: Dict[str, int] = {}
    for push in pushes or []:
        raw = ga4_event_name_from_push(push)
        norm = normalize_ga4_event_name(raw)
        if not raw or not is_ga4_click_proof_event_name(norm):
            continue
        counts[norm] = counts.get(norm, 0) + 1
    return max(counts.values()) if counts else 0

_CTA_INTERACTION_FILTER_KEYS = frozenset(
    {
        "button_click",
        "text_link",
        "logo_home",
        "click_phone",
        "click_whatsapp",
        "click_to_top",
        "card_click",
        "hero_banner",
        "image_click",
        "internal_campaign",
    }
)

_SCOPED_INTERACTION_FILTER_KEYS = frozenset(
    {
        "tabs",
        "dropdown",
        "filters",
        "location",
        "mouseover",
        "search",
        "popup",
        "modal_interaction",
        "alert_popup",
        "tooltip",
        "side_drawer",
        "fullscreen_overlay",
    }
)

_SCOPED_INTERACTION_UI: Dict[str, tuple[str, str]] = {
    "tabs": ("tab", "clicking the tab"),
    "dropdown": ("dropdown menu", "clicking the dropdown menu"),
    "filters": ("filter", "clicking the filter"),
    "location": ("location control", "clicking the location control"),
    "mouseover": ("hover target", "hovering over"),
    "search": ("search field", "using the search field"),
    "popup": ("pop up menu", "opening the pop up menu"),
    "modal_interaction": ("modal", "interacting with the modal"),
    "alert_popup": ("alert popup", "interacting with the alert popup"),
    "tooltip": ("tooltip", "clicking the tooltip"),
    "side_drawer": ("side drawer", "opening the side drawer"),
    "fullscreen_overlay": ("full-screen overlay", "opening the full-screen overlay"),
}


def is_scoped_interaction_filter_key(key: Optional[str]) -> bool:
    return str(key or "").strip().lower() in _SCOPED_INTERACTION_FILTER_KEYS


def _cta_target_phrase(label: str = "", section: str = "") -> str:
    label = (label or "").strip()
    section = (section or "").strip()
    if label and section:
        return f'"{label}" in "{section}"'
    if label:
        return f'"{label}"'
    if section:
        return f'the button in "{section}"'
    return "this button"


def _label_from_scenario_title(scenario_title: Optional[str]) -> str:
    title = str(scenario_title or "").strip()
    for prefix in ("AEP Button Click - ", "GTM Button Click - ", "Button Click - "):
        if title.lower().startswith(prefix.lower()):
            return title[len(prefix) :].strip()
    return title


def build_cta_prescriptive_ui_details(
    *,
    status: str,
    gap_code: Optional[str] = None,
    label: str = "",
    section: str = "",
    click_failed: bool = False,
    platform: str = PLATFORM_GTM,
) -> str:
    """Plain-language detail text for CTA rows in the audit results table."""
    target = _cta_target_phrase(label, section)
    nouns = _cta_tracking_nouns(platform)
    if click_failed:
        return f"Could not click {target} to test tracking."

    st = (status or "").strip().upper()
    gap = (gap_code or "").strip().lower()

    if st == "PASS":
        return f"{target.capitalize()} click is tracked."
    if gap == GAP_MISSING_TRACKING:
        return f"While clicking {target}, no {nouns['calls']} were observed."
    if gap == GAP_MISSING_DATALAYER:
        return f"While clicking {target}, no data layer event was observed."
    if gap == GAP_WRONG_EVENT:
        return f"While clicking {target}, the wrong {nouns['event']} fired."
    if gap == GAP_WRONG_BEACON_TYPE:
        return f"While clicking {target}, the wrong beacon type fired."
    if gap == GAP_EXIT_LINK:
        plat = _normalize_ui_platform(platform)
        if plat == PLATFORM_GTM:
            return (
                f"While clicking {target}, only automatic outbound/exit-style tracking "
                "fired — mistracked; expected an intentional click event "
                "(e.g. cta_click / phone_click)."
            )
        if plat == PLATFORM_AEP_WEBSDK:
            return (
                f"While clicking {target}, only webInteraction.type=exit fired — "
                "mistracked; expected intentional linkClicks with type=other."
            )
        return (
            f"While clicking {target}, only an automatic Exit Link (lnk_e) fired — "
            "mistracked; expected Custom Link (lnk_o)."
        )
    if gap == GAP_MISSING_FIELD:
        return f"While clicking {target}, the {nouns['call']} is missing required fields."
    if gap == GAP_DUPLICATE_TRACKING:
        return f"While clicking {target}, more than one {nouns['call']} was observed."
    if gap == GAP_NO_BLUEPRINT:
        return f"No tracking blueprint is configured for {target}."
    if st == "FAIL":
        return f"While clicking {target}, no {nouns['calls']} were observed."
    if st == "WARN":
        return f"While clicking {target}, tracking needs a fix."
    return f"Tracking check for {target}."


def _scoped_target_phrase(
    label: str = "",
    section: str = "",
    interaction_filter_key: str = "",
) -> str:
    key = str(interaction_filter_key or "").strip().lower()
    kind = _SCOPED_INTERACTION_UI.get(key, ("control", "clicking"))[0]
    label = (label or "").strip()
    section = (section or "").strip()
    if label and section:
        return f'"{label}" in "{section}"'
    if label:
        return f'"{label}"'
    if section:
        return f'the {kind} in "{section}"'
    return f"this {kind}"


def build_scoped_prescriptive_ui_details(
    *,
    status: str,
    gap_code: Optional[str] = None,
    label: str = "",
    section: str = "",
    interaction_filter_key: str = "",
    tracking_count: int = 0,
    click_failed: bool = False,
    platform: str = PLATFORM_GTM,
) -> str:
    """Plain-language detail text for tab/dropdown/selection probe rows."""
    key = str(interaction_filter_key or "").strip().lower()
    _, action_phrase = _SCOPED_INTERACTION_UI.get(key, ("control", "clicking"))
    target = _scoped_target_phrase(label, section, key)
    nouns = _cta_tracking_nouns(platform)

    if click_failed:
        return f"Could not perform {action_phrase} {target} to test tracking."

    st = (status or "").strip().upper()
    gap = (gap_code or "").strip().lower()
    count = max(int(tracking_count or 0), 0)
    call_word = nouns["call"] if count == 1 else nouns["calls"]

    if st == "PASS" and not gap:
        if count > 0:
            return (
                f"While {action_phrase} {target}, {count} {call_word} were observed."
            )
        return f"While {action_phrase} {target}, tracking is working."

    base = build_cta_prescriptive_ui_details(
        status=status,
        gap_code=gap_code,
        label=label,
        section=section,
        click_failed=click_failed,
        platform=platform,
    )
    if key not in _SCOPED_INTERACTION_UI:
        return base
    return base.replace("While clicking ", f"While {action_phrase} ", 1).replace(
        "Could not click ", f"Could not perform {action_phrase} ", 1
    )


def _tracking_count_from_scenario(scenario: Dict[str, Any]) -> int:
    import re

    pattern = re.compile(r"Tracking calls after interaction:\s*(\d+)", re.I)
    details = str(scenario.get("details") or "")
    match = pattern.search(details)
    if match:
        return int(match.group(1))
    for line in scenario.get("evidence") or []:
        match = pattern.search(str(line))
        if match:
            return int(match.group(1))
    observed = scenario.get("observed_contract")
    if isinstance(observed, dict):
        try:
            return int(observed.get("tracking_count") or 0)
        except (TypeError, ValueError):
            pass
    return 0


def _is_cta_prescriptive_scenario(scenario: Dict[str, Any], contract: TrackingContract) -> bool:
    sid = str(scenario.get("scenario_id") or "").lower()
    if "cta" in sid or sid.startswith("cta_interaction"):
        return True
    key = str(contract.interaction_filter_key or "").strip().lower()
    return key in _CTA_INTERACTION_FILTER_KEYS


def _is_scoped_prescriptive_scenario(
    scenario: Dict[str, Any], contract: TrackingContract
) -> bool:
    sid = str(scenario.get("scenario_id") or "").lower()
    if any(
        token in sid
        for token in (
            "tabs_tracking",
            "dropdown_menu",
            "filters_tracking",
            "popup_tracking",
            "location_tracking",
            "modal_interaction",
            "alert_popup",
            "tooltip_tracking",
            "side_drawer",
            "fullscreen_overlay",
        )
    ):
        return True
    key = str(contract.interaction_filter_key or "").strip().lower()
    return key in _SCOPED_INTERACTION_FILTER_KEYS


def _resolve_cta_ui_context(
    scenario: Dict[str, Any],
    ui_context: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    ctx = dict(ui_context or {})
    meta = scenario.get("element_metadata")
    if not isinstance(meta, dict):
        meta = {}
    label = str(ctx.get("control_label") or meta.get("control_label") or "").strip()
    if not label:
        label = _label_from_scenario_title(scenario.get("scenario_title"))
    section = str(
        ctx.get("section_heading")
        or meta.get("section_heading")
        or meta.get("nearest_heading")
        or ""
    ).strip()
    return {"control_label": label, "section_heading": section}


@dataclass
class ObservedTracking:
    beacons: List[Dict[str, Any]] = field(default_factory=list)
    datalayer_pushes: List[Dict[str, Any]] = field(default_factory=list)
    tracking_count: int = 0

    def to_api_dict(self) -> Dict[str, Any]:
        return {
            "beacons": list(self.beacons),
            "datalayer_pushes": list(self.datalayer_pushes),
            "tracking_count": self.tracking_count,
            "events": _observed_event_names(self.datalayer_pushes),
        }


@dataclass
class ComparisonResult:
    status: str
    gap_code: Optional[str]
    gap_details: List[str]
    observed_contract: Dict[str, Any]
    matched: bool

    def to_api_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "gap_code": self.gap_code,
            "gap_details": list(self.gap_details),
            "observed_contract": dict(self.observed_contract),
            "matched": self.matched,
        }


def _observed_event_names(pushes: List[Dict[str, Any]]) -> List[str]:
    observed: List[str] = []
    for push in pushes:
        if not isinstance(push, dict):
            continue
        for key in ("event", "eventKey", "eventName"):
            value = str(push.get(key) or "").strip()
            if value and value not in observed:
                observed.append(value)
    return observed


def _path_segments(path: str) -> List[str]:
    return [segment for segment in str(path or "").split(".") if segment]


def _matching_dl_pushes(
    pushes: List[Dict[str, Any]],
    event_name: str,
    *,
    platform: str = "",
    datalayer_root: str = "",
    interaction_filter_key: str = "",
    event_paths: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    expected = str(event_name or "").strip()
    if not expected:
        return list(pushes)
    platform_norm = str(platform or "").strip().lower()
    if platform_norm == PLATFORM_AEP_WEBSDK:
        expected_low = expected.lower()
        return [
            push
            for push in pushes
            if str(push.get("event") or "").strip().lower() == expected_low
        ]
    return filter_pushes_matching_event_key(
        pushes,
        expected,
        datalayer_root=datalayer_root or None,
        interaction_filter_key=interaction_filter_key or None,
        event_paths=event_paths,
    )


def _classify_beacon(url: str, post_data: str = "") -> Dict[str, Any]:
    from core.platform.launch.analytics_beacon import build_structured_beacon_record

    if "/b/ss/" not in str(url or ""):
        return {"url": url, "post_data": post_data or "", "kind": "UNKNOWN"}
    record = build_structured_beacon_record(url, post_data or None)
    row: Dict[str, Any] = {
        "url": url,
        "post_data": post_data or "",
        "raw_url": record.get("raw_url") or url,
        "kind": record.get("kind"),
        "method": record.get("method"),
        "pe": record.get("pe"),
        "link_type": record.get("link_type"),
        "events": record.get("events"),
        "interaction": record.get("interaction"),
        "pageName": record.get("pageName"),
        "reportSuite": record.get("reportSuite"),
        "g": record.get("g"),
        "eVars": record.get("eVars") or {},
        "props": record.get("props") or {},
        "products": record.get("products"),
        "campaign": record.get("campaign"),
    }
    return row


def parse_observed_from_beacons(
    beacons: List[Union[Dict[str, Any], str]],
) -> List[Dict[str, Any]]:
    parsed: List[Dict[str, Any]] = []
    for item in beacons or []:
        if isinstance(item, str):
            parsed.append(_classify_beacon(item))
            continue
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "")
        post_data = str(item.get("post_data") or "")
        row = _classify_beacon(url, post_data)
        if item.get("classification"):
            row["classification"] = item["classification"]
        parsed.append(row)
    return parsed


def parse_observed_from_dl(pushes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [dict(push) for push in pushes if isinstance(push, dict)]


def build_observed_tracking(
    *,
    beacons: Optional[List[Union[Dict[str, Any], str]]] = None,
    datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
) -> ObservedTracking:
    parsed_beacons = parse_observed_from_beacons(beacons or [])
    parsed_pushes = parse_observed_from_dl(datalayer_pushes or [])
    return ObservedTracking(
        beacons=parsed_beacons,
        datalayer_pushes=parsed_pushes,
        tracking_count=len(parsed_beacons),
    )


def _expected_beacon_kind(beacon_type: Optional[str]) -> Optional[str]:
    normalized = str(beacon_type or "").strip().lower()
    if normalized == "link":
        return BEACON_KIND_INTERACTION
    if normalized == "page":
        return BEACON_KIND_PAGE_VIEW
    return None


def _beacon_kind_counts(beacons: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for beacon in beacons:
        kind = str(beacon.get("kind") or "UNKNOWN")
        counts[kind] = counts.get(kind, 0) + 1
    return counts


def _missing_required_fields(
    pushes: List[Dict[str, Any]],
    required_paths: List[str],
    *,
    platform: str = "",
) -> List[str]:
    missing: List[str] = []
    if not required_paths:
        return missing

    platform_norm = str(platform or "").strip().lower()
    for path in required_paths:
        segments = _path_segments(path)
        if not segments:
            continue
        found = False
        for push in pushes:
            value = resolve_data_layer_path(push, segments)
            if value is not None and str(value).strip():
                found = True
                break
            if platform_norm == PLATFORM_GTM and len(segments) == 1:
                ep_key = f"ep.{segments[0]}"
                ep_val = push.get(ep_key)
                if ep_val is not None and str(ep_val).strip():
                    found = True
                    break
        if not found:
            missing.append(path)
    return missing


def _synthetic_pushes_from_beacons(
    beacons: List[Dict[str, Any]],
    *,
    platform: str,
) -> List[Dict[str, Any]]:
    platform_norm = str(platform or "").strip().lower()
    synthetic: List[Dict[str, Any]] = []
    for beacon in beacons or []:
        url = str(beacon.get("url") or "")
        post_data = str(beacon.get("post_data") or "")
        if platform_norm == PLATFORM_GTM:
            synthetic.extend(ga4_events_from_beacon(url, post_data))
        elif platform_norm == PLATFORM_AEP_WEBSDK:
            synthetic.extend(aep_events_from_beacon(url, post_data))
    return synthetic


def _prescriptive_recommendation(
    gap_code: Optional[str],
    contract: TrackingContract,
) -> str:
    event_name = contract.datalayer_event_name
    platform = str(contract.platform or "").strip().lower()
    if platform == PLATFORM_GTM:
        if gap_code == GAP_MISSING_TRACKING:
            return (
                f"Add dataLayer.push on interaction per expected contract "
                f"(event: {event_name}) and ensure GA4 tag fires"
            )
        if gap_code == GAP_MISSING_DATALAYER:
            return (
                f"Data layer push for '{event_name}' did not fire after interaction; "
                "wire GTM trigger to the expected push payload"
            )
        if gap_code == GAP_WRONG_EVENT:
            return f"GA4/data layer event must be '{event_name}' per tracking blueprint"
        if gap_code == GAP_MISSING_FIELD:
            paths = ", ".join(contract.required_field_paths or [])
            return f"Expected data layer or GA4 ep.* fields missing: {paths}"
    if platform == PLATFORM_AEP_WEBSDK:
        if gap_code == GAP_MISSING_TRACKING:
            return (
                f"Fire alloy sendEvent with eventType '{event_name}' "
                "after interaction per expected XDM contract"
            )
        if gap_code == GAP_WRONG_EVENT:
            return f"AEP eventType must be '{event_name}' per tracking blueprint"
        if gap_code == GAP_WRONG_BEACON_TYPE:
            return (
                "Interaction must send the expected AEP interaction XDM "
                "(e.g. linkClicks), not only a page view"
            )
        if gap_code == GAP_MISSING_FIELD:
            paths = ", ".join(contract.required_field_paths or [])
            return f"Expected XDM fields missing: {paths}"
        if gap_code == GAP_DUPLICATE_TRACKING:
            return "Multiple AEP XDM hits fired for one interaction; dedupe rules or double-firing handler"
    if gap_code == GAP_MISSING_TRACKING:
        return (
            f"Add adobeDataLayer.push on interaction per expected contract "
            f"(event: {event_name})"
        )
    if gap_code == GAP_MISSING_DATALAYER:
        return (
            f"Data layer push for '{event_name}' did not fire after interaction; "
            "wire Launch rule to the expected push payload"
        )
    if gap_code == GAP_WRONG_EVENT:
        return f"Data layer event must be '{event_name}' per tracking blueprint"
    if gap_code == GAP_WRONG_BEACON_TYPE:
        expected = contract.beacon_type or "link"
        return f"Interaction must send an Adobe {expected} beacon (s.tl for clicks), not a page view"
    if gap_code == GAP_EXIT_LINK:
        platform = str(contract.platform or "").strip().lower()
        if platform == PLATFORM_GTM:
            return (
                "Replace automatic outbound/exit-style GA4 tracking with an intentional "
                "click event (e.g. cta_click, phone_click) for this interaction"
            )
        if platform == PLATFORM_AEP_WEBSDK:
            return (
                "Replace automatic webInteraction.type=exit with intentional linkClicks "
                "using type=other for this interaction"
            )
        return (
            "Replace automatic exit-link (lnk_e) with intentional custom link "
            "(lnk_o) click tracking for this interaction"
        )
    if gap_code == GAP_MISSING_FIELD:
        paths = ", ".join(contract.required_field_paths or [])
        return f"Expected data layer fields missing: {paths}"
    if gap_code == GAP_DUPLICATE_TRACKING:
        return "Multiple tracking hits fired for one interaction; dedupe rules or double-firing handler"
    if gap_code == GAP_NO_BLUEPRINT:
        return "No tracking blueprint configured for this interaction subtype"
    return "Implement analytics tracking for this interaction per expected contract"


def compare(
    expected: TrackingContract,
    observed: ObservedTracking,
) -> ComparisonResult:
    """Compare expected contract against observed beacons and data layer pushes."""
    platform = str(expected.platform or "").strip().lower()
    if platform == PLATFORM_GTM:
        return _compare_gtm(expected, observed)
    if platform == PLATFORM_AEP_WEBSDK:
        return _compare_aep(expected, observed)
    return _compare_adobe_launch(expected, observed)


def _is_gtm_noise_push(push: Dict[str, Any]) -> bool:
    """True for GTM container noise that should not fail Adobe Launch contracts."""
    if not isinstance(push, dict):
        return False
    for name in _observed_event_names([push]):
        text = str(name or "").strip().lower()
        if text.startswith("gtm.") or text in {"gtm.js", "gtm.dom", "gtm.load"}:
            return True
    return False


def _adobe_meaningful_pushes(pushes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [push for push in pushes if isinstance(push, dict) and not _is_gtm_noise_push(push)]


def _beacon_link_type(beacon: Dict[str, Any]) -> str:
    link_type = str(beacon.get("link_type") or "").strip().lower()
    if link_type:
        return link_type
    pe = str(beacon.get("pe") or "").strip().lower()
    if pe.startswith("lnk_") and len(pe) >= 5:
        return pe[4]
    return ""


def _custom_or_download_link_beacons(beacons: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Heal / blueprint custom-link proof (lnk_o) and download (lnk_d) — not auto exit (lnk_e)."""
    out: List[Dict[str, Any]] = []
    for beacon in beacons or []:
        if str(beacon.get("kind") or "") != BEACON_KIND_INTERACTION:
            continue
        if _beacon_link_type(beacon) in {LINK_TYPE_CUSTOM, LINK_TYPE_DOWNLOAD}:
            out.append(beacon)
    return out


def _exit_link_beacons(beacons: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for beacon in beacons or []:
        if str(beacon.get("kind") or "") != BEACON_KIND_INTERACTION:
            continue
        if _beacon_link_type(beacon) == LINK_TYPE_EXIT:
            out.append(beacon)
    return out


def _compare_adobe_launch(
    expected: TrackingContract,
    observed: ObservedTracking,
) -> ComparisonResult:
    """Adobe Launch: compare DL pushes and /b/ss/ link vs page beacons."""
    gap_details: List[str] = []
    beacons = list(observed.beacons or [])
    pushes = list(observed.datalayer_pushes or [])
    adobe_pushes = _adobe_meaningful_pushes(pushes)
    event_name = str(expected.datalayer_event_name or "").strip()
    event_paths = [
        str(path).strip()
        for path in (expected.required_field_paths or [])
        if str(path).strip()
    ]
    matching_pushes = _matching_dl_pushes(
        adobe_pushes,
        event_name,
        platform=expected.platform,
        datalayer_root=str(expected.datalayer_root or ""),
        interaction_filter_key=str(expected.interaction_filter_key or ""),
        event_paths=event_paths,
    )
    custom_link_beacons = _custom_or_download_link_beacons(beacons)
    exit_link_beacons = _exit_link_beacons(beacons)
    has_beacon_activity = bool(beacons)
    has_dl_activity = bool(adobe_pushes)
    has_any_activity = has_beacon_activity or has_dl_activity or bool(pushes)

    observed_contract = observed.to_api_dict()

    if not has_any_activity:
        return ComparisonResult(
            status="FAIL",
            gap_code=GAP_MISSING_TRACKING,
            gap_details=["No analytics beacons or data layer pushes captured after interaction"],
            observed_contract=observed_contract,
            matched=False,
        )

    expected_kind = _expected_beacon_kind(expected.beacon_type)
    if expected_kind and has_beacon_activity:
        interaction_beacons = [
            b for b in beacons if b.get("kind") == BEACON_KIND_INTERACTION
        ]
        page_beacons = [b for b in beacons if b.get("kind") == BEACON_KIND_PAGE_VIEW]

        if expected_kind == BEACON_KIND_INTERACTION and not interaction_beacons:
            if page_beacons:
                # Destination page-view after a navigating click is Dark Data for the click,
                # not Mistracked — the button itself was not tracked.
                gap_details.append("Only page view beacon(s) observed; expected link tracking (s.tl)")
                return ComparisonResult(
                    status="FAIL",
                    gap_code=GAP_WRONG_BEACON_TYPE,
                    gap_details=gap_details,
                    observed_contract=observed_contract,
                    matched=False,
                )

    # Heal proof: custom/download link beacon is enough even when GTM polluted
    # dataLayer, the adobeDataLayer push was missed, or site DL fields are incomplete.
    if expected_kind == BEACON_KIND_INTERACTION and custom_link_beacons:
        return ComparisonResult(
            status="PASS",
            gap_code=None,
            gap_details=[],
            observed_contract=observed_contract,
            matched=True,
        )

    # Automatic AA exit-link only (pe=lnk_e) → Mistracked (WARN), never Accurate (PASS).
    # Exit links are tracking noise, not intentional CTA / custom-link proof.
    if (
        expected_kind == BEACON_KIND_INTERACTION
        and exit_link_beacons
        and not custom_link_beacons
    ):
        gap_details.append(
            "Only automatic exit-link beacon(s) (pe=lnk_e) observed; "
            "expected custom link tracking (pe=lnk_o)"
            + (f" or data layer event '{event_name}'" if event_name else "")
        )
        return ComparisonResult(
            status="WARN",
            gap_code=GAP_EXIT_LINK,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=False,
        )

    if event_name:
        if not matching_pushes:
            if has_dl_activity:
                observed_events = _observed_event_names(adobe_pushes)
                gap_details.append(
                    f"Expected data layer event '{event_name}'"
                    + (f"; observed: {', '.join(observed_events[:5])}" if observed_events else "")
                )
                # Unrelated DL events (e.g. pageLoad after redirect) ≠ mistracked click tagging.
                return ComparisonResult(
                    status="FAIL",
                    gap_code=GAP_WRONG_EVENT,
                    gap_details=gap_details,
                    observed_contract=observed_contract,
                    matched=False,
                )
            if has_beacon_activity and not has_dl_activity:
                gap_details.append(f"No data layer push for '{event_name}' after interaction")
                return ComparisonResult(
                    status="FAIL",
                    gap_code=GAP_MISSING_DATALAYER,
                    gap_details=gap_details,
                    observed_contract=observed_contract,
                    matched=False,
                )

    missing_fields = _missing_required_fields(
        matching_pushes,
        expected.required_field_paths or [],
        platform=expected.platform,
    )
    if missing_fields:
        gap_details.append(f"Missing required data layer fields: {', '.join(missing_fields)}")
        return ComparisonResult(
            status="FAIL",
            gap_code=GAP_MISSING_FIELD,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=False,
        )

    if expected_kind == BEACON_KIND_INTERACTION:
        interaction_beacons = [
            b for b in beacons if b.get("kind") == BEACON_KIND_INTERACTION
        ]
        if not interaction_beacons:
            gap_details.append("Expected Adobe link tracking beacon (s.tl) was not captured")
            return ComparisonResult(
                status="FAIL",
                gap_code=GAP_WRONG_BEACON_TYPE if beacons else GAP_MISSING_TRACKING,
                gap_details=gap_details,
                observed_contract=observed_contract,
                matched=False,
            )

    # Do not treat AA auto exit-link (lnk_e) alongside heal custom link (lnk_o) as a duplicate.
    duplicate_hits = max(len(custom_link_beacons), len(matching_pushes))
    if duplicate_hits > 1:
        gap_details.append("Multiple matching tracking hits observed for single interaction")
        return ComparisonResult(
            status="WARN",
            gap_code=GAP_DUPLICATE_TRACKING,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=True,
        )

    return ComparisonResult(
        status="PASS",
        gap_code=None,
        gap_details=[],
        observed_contract=observed_contract,
        matched=True,
    )


def _compare_gtm(
    expected: TrackingContract,
    observed: ObservedTracking,
) -> ComparisonResult:
    """GTM/GA4: compare dataLayer pushes and GA4 collect hits (no Adobe beacon rules)."""
    gap_details: List[str] = []
    beacons = list(observed.beacons or [])
    pushes = list(observed.datalayer_pushes or [])
    synthetic = _synthetic_pushes_from_beacons(beacons, platform=PLATFORM_GTM)
    merged_pushes = pushes + synthetic
    event_name = str(expected.datalayer_event_name or "").strip()
    event_paths = [
        str(path).strip()
        for path in (expected.required_field_paths or [])
        if str(path).strip()
    ]
    matching_pushes = _matching_dl_pushes(
        merged_pushes,
        event_name,
        platform=PLATFORM_GTM,
        datalayer_root=str(expected.datalayer_root or ""),
        interaction_filter_key=str(expected.interaction_filter_key or ""),
        event_paths=event_paths,
    )
    has_ga4_activity = bool(synthetic)
    has_dl_activity = bool(pushes)
    has_any_activity = has_dl_activity or has_ga4_activity

    observed_contract = observed.to_api_dict()
    if synthetic:
        observed_contract = dict(observed_contract)
        observed_contract["ga4_events"] = synthetic

    if not has_any_activity:
        return ComparisonResult(
            status="FAIL",
            gap_code=GAP_MISSING_TRACKING,
            gap_details=["No data layer pushes or GA4 collect hits captured after interaction"],
            observed_contract=observed_contract,
            matched=False,
        )

    if event_name and not matching_pushes:
        observed_events = _observed_event_names(merged_pushes)
        filter_key = str(expected.interaction_filter_key or "").strip().lower()
        if is_gtm_click_interaction_filter_key(filter_key):
            click_proofs = gtm_click_proof_event_names(merged_pushes)
            if click_proofs:
                if gtm_click_proofs_are_outbound_exit_only(merged_pushes):
                    gap_details.append(
                        "Only automatic outbound/exit-style GA4 tracking observed "
                        f"({', '.join(click_proofs[:5])}); expected intentional click event"
                    )
                    return ComparisonResult(
                        status="WARN",
                        gap_code=GAP_EXIT_LINK,
                        gap_details=gap_details,
                        observed_contract=observed_contract,
                        matched=False,
                    )
                expected_norm = normalize_ga4_event_name(event_name)
                observed_norm = normalize_ga4_event_name(click_proofs[0])
                if expected_norm and observed_norm != expected_norm:
                    gap_details.append(
                        f"GA4 click event observed via g/collect: {click_proofs[0]}"
                    )
                return ComparisonResult(
                    status="PASS",
                    gap_code=None,
                    gap_details=gap_details,
                    observed_contract=observed_contract,
                    matched=True,
                )
        if filter_key == "form":
            phase_key = normalize_prescriptive_form_phase(event_name)
            form_proofs = gtm_form_proof_event_names(merged_pushes, phase_key)
            if form_proofs:
                expected_norm = normalize_ga4_event_name(event_name)
                observed_norm = normalize_ga4_event_name(form_proofs[0])
                if expected_norm and observed_norm != expected_norm:
                    gap_details.append(
                        f"GA4 form event observed via g/collect: {form_proofs[0]}"
                    )
                return ComparisonResult(
                    status="PASS",
                    gap_code=None,
                    gap_details=gap_details,
                    observed_contract=observed_contract,
                    matched=True,
                )
        gap_details.append(
            f"Expected GA4/data layer event '{event_name}'"
            + (f"; observed: {', '.join(observed_events[:5])}" if observed_events else "")
        )
        # Incidental page_view / unrelated events after navigation → Dark Data, not Mistracked.
        return ComparisonResult(
            status="FAIL",
            gap_code=GAP_WRONG_EVENT if has_any_activity else GAP_MISSING_TRACKING,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=False,
        )

    filter_key = str(expected.interaction_filter_key or "").strip().lower()
    if is_gtm_click_interaction_filter_key(filter_key):
        click_proofs = gtm_click_proof_event_names(merged_pushes)
        if click_proofs and gtm_click_proofs_are_outbound_exit_only(merged_pushes):
            gap_details.append(
                "Only automatic outbound/exit-style GA4 tracking observed "
                f"({', '.join(click_proofs[:5])}); expected intentional click event"
            )
            return ComparisonResult(
                status="WARN",
                gap_code=GAP_EXIT_LINK,
                gap_details=gap_details,
                observed_contract=observed_contract,
                matched=False,
            )
        # Duplicate = same specific interaction event fired more than once (not mixed proofs).
        matching_dup = len(matching_pushes) if event_name and matching_pushes else 0
        same_event_dups = max(
            matching_dup,
            _gtm_click_proof_same_event_hit_count(merged_pushes),
        )
        if same_event_dups > 1 and _gtm_should_flag_duplicate_tracking(expected):
            gap_details.append(
                "Multiple matching GA4/data layer hits observed for single interaction"
                + (
                    f": {', '.join(click_proofs[:5])}"
                    if click_proofs
                    else ""
                )
            )
            return ComparisonResult(
                status="WARN",
                gap_code=GAP_DUPLICATE_TRACKING,
                gap_details=gap_details,
                observed_contract=observed_contract,
                matched=True,
            )
        if len(matching_pushes) > 1 or len(click_proofs) > 1:
            if len(click_proofs) > 1:
                gap_details.append(
                    "Multiple GA4 click events observed for single interaction: "
                    + ", ".join(click_proofs[:5])
                )
            return ComparisonResult(
                status="PASS",
                gap_code=None,
                gap_details=gap_details,
                observed_contract=observed_contract,
                matched=True,
            )
        # Empty blueprint event + g/collect-only proof (mirrors Adobe lnk_o).
        # Do not skip field checks when a site dataLayer push is present.
        if not event_name and click_proofs and not has_dl_activity:
            return ComparisonResult(
                status="PASS",
                gap_code=None,
                gap_details=gap_details,
                observed_contract=observed_contract,
                matched=True,
            )

    missing_fields = _missing_required_fields(
        matching_pushes,
        expected.required_field_paths or [],
        platform=PLATFORM_GTM,
    )
    if missing_fields:
        gap_details.append(f"Missing required data layer or GA4 fields: {', '.join(missing_fields)}")
        return ComparisonResult(
            status="FAIL",
            gap_code=GAP_MISSING_FIELD,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=False,
        )

    if (
        event_name
        and len(matching_pushes) > 1
        and _gtm_should_flag_duplicate_tracking(expected)
    ):
        gap_details.append("Multiple matching GA4/data layer hits observed for single interaction")
        return ComparisonResult(
            status="WARN",
            gap_code=GAP_DUPLICATE_TRACKING,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=True,
        )

    return ComparisonResult(
        status="PASS",
        gap_code=None,
        gap_details=[],
        observed_contract=observed_contract,
        matched=True,
    )


def _compare_aep(
    expected: TrackingContract,
    observed: ObservedTracking,
) -> ComparisonResult:
    """AEP Web SDK: compare XDM eventType and fields from /interact|/ee payloads."""
    gap_details: List[str] = []
    beacons = list(observed.beacons or [])
    pushes = list(observed.datalayer_pushes or [])
    synthetic = _synthetic_pushes_from_beacons(beacons, platform=PLATFORM_AEP_WEBSDK)
    merged_pushes = pushes + synthetic
    link_click_pushes = [
        push for push in merged_pushes if has_web_interaction_link_click([push])
    ]
    # Activity = ANY interaction XDM push (page views / decisioning excluded), not only link
    # clicks: a formStart or scroll contract must be able to see its own payload as activity,
    # otherwise perfectly-tracking sites FAIL missing_tracking (Phase-2 ground truth 2026-07-12).
    # Link-click pushes keep their dedicated role in the linkClicks event-match special case below.
    interaction_pushes = [push for push in merged_pushes if push_is_xdm_interaction(push)]
    event_name = str(expected.datalayer_event_name or "").strip()
    matching_pushes = _matching_dl_pushes(merged_pushes, event_name, platform=PLATFORM_AEP_WEBSDK)
    has_xdm_activity = bool(interaction_pushes)
    observed_contract = observed.to_api_dict()
    if synthetic:
        observed_contract = dict(observed_contract)
        observed_contract["xdm_events"] = synthetic

    if not has_xdm_activity:
        # Page-view / non-interaction Edge traffic after a navigating click is Dark Data
        # for the interaction (button was not tagged), not Mistracked.
        return ComparisonResult(
            status="FAIL",
            gap_code=GAP_MISSING_TRACKING,
            gap_details=["No AEP /interact or /ee XDM payloads captured after interaction"],
            observed_contract=observed_contract,
            matched=False,
        )

    if event_name and not matching_pushes:
        if (
            event_name.lower() == "web.webinteraction.linkclicks"
            and link_click_pushes
        ):
            matching_pushes = list(link_click_pushes)
        else:
            observed_events = _observed_event_names(merged_pushes)
            gap_details.append(
                f"Expected AEP eventType '{event_name}'"
                + (f"; observed: {', '.join(observed_events[:5])}" if observed_events else "")
            )
            # Unrelated interaction XDM (e.g. scroll after redirect) → Dark Data.
            return ComparisonResult(
                status="FAIL",
                gap_code=GAP_WRONG_EVENT,
                gap_details=gap_details,
                observed_contract=observed_contract,
                matched=False,
            )

    missing_fields = _missing_required_fields(
        matching_pushes,
        expected.required_field_paths or [],
        platform=PLATFORM_AEP_WEBSDK,
    )
    if missing_fields:
        gap_details.append(f"Missing required XDM fields: {', '.join(missing_fields)}")
        return ComparisonResult(
            status="FAIL",
            gap_code=GAP_MISSING_FIELD,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=False,
        )

    # Automatic Alloy exit link (webInteraction.type=exit) only → Mis-Track.
    # Intentional CTA rules stamp type=other (blueprint / heal).
    if aep_link_clicks_are_exit_only(merged_pushes):
        gap_details.append(
            "Only automatic exit-link XDM observed (webInteraction.type=exit); "
            "expected intentional linkClicks with type=other"
        )
        return ComparisonResult(
            status="WARN",
            gap_code=GAP_EXIT_LINK,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=False,
        )

    # Duplicate matching interaction hits for one action → Mistracked.
    hits_for_dup = matching_pushes if matching_pushes else link_click_pushes
    if len(hits_for_dup) > 1:
        gap_details.append("Multiple matching AEP XDM hits observed for single interaction")
        return ComparisonResult(
            status="WARN",
            gap_code=GAP_DUPLICATE_TRACKING,
            gap_details=gap_details,
            observed_contract=observed_contract,
            matched=True,
        )

    return ComparisonResult(
        status="PASS",
        gap_code=None,
        gap_details=[],
        observed_contract=observed_contract,
        matched=True,
    )


def apply_comparison_to_scenario(
    scenario: Dict[str, Any],
    *,
    expected: TrackingContract,
    result: ComparisonResult,
    prescriptive_mode: bool = True,
    ui_context: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Merge comparator output onto a probe scenario row."""
    scenario["status"] = result.status
    scenario["prescriptive_mode"] = prescriptive_mode
    scenario["expected_contract"] = expected.to_api_dict()
    scenario["observed_contract"] = result.observed_contract
    scenario["gap_code"] = result.gap_code
    scenario["interaction_filter_key"] = expected.interaction_filter_key
    if expected.discovery_id:
        scenario["discovery_id"] = expected.discovery_id
    if result.gap_details:
        scenario["gap_details"] = list(result.gap_details)
    scenario["recommendation"] = (
        "Interaction tracking matches expected contract"
        if result.status == "PASS"
        else _prescriptive_recommendation(result.gap_code, expected)
    )
    prior_details = str(scenario.get("details") or "").strip()
    generic_prescriptive = prior_details.startswith("Prescriptive audit:")
    joined = "\n".join(result.gap_details) if result.gap_details else ""
    if result.gap_details:
        if not prior_details or generic_prescriptive:
            scenario["details"] = joined
    elif not prior_details or generic_prescriptive:
        scenario["details"] = (
            f"Prescriptive audit: {result.status}"
            + (f" ({result.gap_code})" if result.gap_code else "")
        )
    if prescriptive_mode and _is_cta_prescriptive_scenario(scenario, expected):
        ctx = _resolve_cta_ui_context(scenario, ui_context)
        scenario["ui_details"] = build_cta_prescriptive_ui_details(
            status=result.status,
            gap_code=result.gap_code,
            label=ctx.get("control_label", ""),
            section=ctx.get("section_heading", ""),
            platform=str(getattr(expected, "platform", "") or PLATFORM_GTM),
        )
    elif prescriptive_mode and _is_scoped_prescriptive_scenario(scenario, expected):
        ctx = _resolve_cta_ui_context(scenario, ui_context)
        scenario["ui_details"] = build_scoped_prescriptive_ui_details(
            status=result.status,
            gap_code=result.gap_code,
            label=ctx.get("control_label", ""),
            section=ctx.get("section_heading", ""),
            interaction_filter_key=str(expected.interaction_filter_key or ""),
            tracking_count=_tracking_count_from_scenario(scenario),
            platform=str(getattr(expected, "platform", "") or PLATFORM_GTM),
        )
    elif joined:
        scenario["ui_details"] = joined
    return scenario
