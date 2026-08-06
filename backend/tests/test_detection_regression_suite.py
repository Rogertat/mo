"""Phase 7 — detection regression gate against detection_golden.json.

Hermetic (no external network): evaluates Phase 0 fixtures through the same
classification / beacon / consent / mapping helpers used by the CDP and Tag Scan
paths. Failures print a compact diff of expected vs observed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from core.audit.cdp_slice.beacon import (
    is_click_beacon,
    is_page_view_beacon,
    is_scroll_beacon,
    pick_evidence_beacon,
)
from core.audit.cdp_slice.runner import _page_load_verdict_with_consent
from core.audit.tag_scan.schemas import LaunchRuleComponent, LaunchRuleDetail
from core.audit.tag_scan.xdr_mapper import (
    TRIGGER_UNVERIFIABLE,
    _infer_rule_trigger_kinds,
    _score_rule_match,
    _trigger_matches,
)
from core.interaction.discovery.classifier import (
    classify_interaction,
    should_skip_hover_in_cta_prober,
)
from core.platform.ids import PLATFORM_AEP_WEBSDK, PLATFORM_LAUNCH
from tests.support.detection_fixtures import (
    PAGES_DIR,
    load_beacon,
    load_element,
)

GOLDEN_PATH = (
    Path(__file__).resolve().parent / "fixtures" / "expected" / "detection_golden.json"
)


def _load_golden() -> Dict[str, Any]:
    data = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert int(data.get("version") or 0) >= 1
    return data


def _diff(label: str, expected: Any, observed: Any) -> str:
    return f"{label}: expected={expected!r} observed={observed!r}"


def test_golden_file_exists_and_is_complete():
    golden = _load_golden()
    assert golden["beacons"]
    assert golden["elements"]
    assert golden["pages"]
    assert golden["mapping"]


@pytest.mark.parametrize(
    "beacon_id",
    [
        "launch_post_click",
        "launch_get_pageview",
        "launch_post_pageview",
        "aep_interact_identity",
        "aep_interact_linkclick",
    ],
)
def test_golden_beacon_kinds(beacon_id: str):
    golden = _load_golden()["beacons"][beacon_id]
    fixture = load_beacon(beacon_id)
    platform = str(golden.get("platform") or fixture.get("platform"))
    url = str(fixture.get("url") or "")
    body = str(fixture.get("body") or "")
    failures: List[str] = []
    if "is_click" in golden and is_click_beacon(platform, url, body) is not golden["is_click"]:
        failures.append(_diff("is_click", golden["is_click"], is_click_beacon(platform, url, body)))
    if "is_page_view" in golden and is_page_view_beacon(platform, url, body) is not golden["is_page_view"]:
        failures.append(
            _diff("is_page_view", golden["is_page_view"], is_page_view_beacon(platform, url, body))
        )
    if "is_scroll" in golden and is_scroll_beacon(platform, url, body) is not golden["is_scroll"]:
        failures.append(
            _diff("is_scroll", golden["is_scroll"], is_scroll_beacon(platform, url, body))
        )
    if "pick_as_click" in golden:
        item = {"url": url, "body": body, "platform": platform}
        picked = pick_evidence_beacon([item], platform, prefer="click")
        observed = picked is not None
        if observed is not bool(golden["pick_as_click"]):
            failures.append(_diff("pick_as_click", golden["pick_as_click"], observed))
    if "pick_as_any" in golden:
        item = {"url": url, "body": body, "platform": platform}
        picked = pick_evidence_beacon([item], platform, prefer="any")
        observed = picked is not None
        if observed is not bool(golden["pick_as_any"]):
            failures.append(_diff("pick_as_any", golden["pick_as_any"], observed))
    assert not failures, "beacon golden mismatch:\n" + "\n".join(failures)


@pytest.mark.parametrize(
    "element_id",
    [
        "true_hover_dropdown",
        "cta_bootstrap_dropdown_toggle",
        "logo_link",
        "search_box",
        "hamburger_menu_toggle",
    ],
)
def test_golden_element_classification(element_id: str):
    expect = _load_golden()["elements"][element_id]
    meta = load_element(element_id)
    key, conf, signals = classify_interaction(meta)
    failures: List[str] = []
    if key != expect["classification_key"]:
        failures.append(_diff("classification_key", expect["classification_key"], key))
    if conf < float(expect.get("min_confidence") or 0):
        failures.append(_diff("min_confidence", expect.get("min_confidence"), conf))
    if expect.get("signals_rule_present") and not (signals or {}).get("rule"):
        failures.append(_diff("signals.rule", "present", signals))
    if "skip_in_cta_prober" in expect:
        skip = should_skip_hover_in_cta_prober(key, signals)
        if skip is not bool(expect["skip_in_cta_prober"]):
            failures.append(_diff("skip_in_cta_prober", expect["skip_in_cta_prober"], skip))
    # Traceability: signals must always be a dict with a rule when classified.
    if not isinstance(signals, dict):
        failures.append(_diff("signals_type", "dict", type(signals).__name__))
    assert not failures, "element golden mismatch:\n" + "\n".join(failures)


def test_golden_pages_contracts():
    pages = _load_golden()["pages"]
    failures: List[str] = []

    post = (PAGES_DIR / "page_post_beacon.html").read_text(encoding="utf-8")
    for marker in pages["page_post_beacon.html"]["markers"]:
        if marker not in post:
            failures.append(_diff("page_post_beacon.marker", marker, "missing"))

    dest = (PAGES_DIR / "page_click_delayed_beacon_dest.html").read_text(encoding="utf-8")
    delayed = pages["page_click_delayed_beacon_dest.html"]
    if delayed.get("delayed_click_after_page_view") and "pe=lnk_o" not in dest:
        failures.append(_diff("delayed_click", "pe=lnk_o", "missing"))
    if str(delayed.get("delay_ms")) not in dest:
        failures.append(_diff("delay_ms", delayed.get("delay_ms"), "missing in html"))

    consent_html = (PAGES_DIR / "page_consent_gated.html").read_text(encoding="utf-8")
    consent = pages["page_consent_gated.html"]
    if consent["cmp_vendor"] == "OneTrust" and "OneTrust" not in consent_html:
        failures.append(_diff("cmp_vendor", "OneTrust", "missing"))
    status, _, blocked = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon=None,
        consent={"cmp_detected": True, "accepted": False, "vendor": "OneTrust"},
    )
    if status != consent["accept_without_beacon_status"]:
        failures.append(_diff("consent_status", consent["accept_without_beacon_status"], status))
    if blocked != consent["blocked_reason"]:
        failures.append(_diff("blocked_reason", consent["blocked_reason"], blocked))
    status_ok, _, blocked_ok = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon={"url": "https://example.com/b/ss/x", "body": "", "platform": "launch"},
        consent={"cmp_detected": True, "accepted": True, "vendor": "OneTrust"},
    )
    if status_ok != consent["accept_with_beacon_status"]:
        failures.append(
            _diff("consent_with_beacon", consent["accept_with_beacon_status"], status_ok)
        )
    if blocked_ok is not None:
        failures.append(_diff("blocked_with_beacon", None, blocked_ok))

    spa = (PAGES_DIR / "page_spa_route.html").read_text(encoding="utf-8")
    for marker in pages["page_spa_route.html"]["route_hook_markers"]:
        if marker not in spa:
            failures.append(_diff("spa_marker", marker, "missing"))

    simple = (PAGES_DIR / "page_simple_static.html").read_text(encoding="utf-8")
    for marker in pages["page_simple_static.html"]["markers"]:
        if marker not in simple:
            failures.append(_diff("simple_static.marker", marker, "missing"))

    cms = pages["page_cms_like.html"]
    cms_html = (PAGES_DIR / "page_cms_like.html").read_text(encoding="utf-8")
    if cms["cmp_vendor"] == "CookieYes" and "cookieyes" not in cms_html.lower():
        failures.append(_diff("cms_vendor", "CookieYes", "missing"))
    if cms["accept_selector"].lstrip("#") not in cms_html:
        failures.append(_diff("cms_accept", cms["accept_selector"], "missing"))
    if str(cms.get("delay_ms")) not in cms_html:
        failures.append(_diff("cms_delay_ms", cms.get("delay_ms"), "missing"))
    status_cms, _, blocked_cms = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon=None,
        consent={"cmp_detected": True, "accepted": False, "vendor": "CookieYes"},
    )
    if status_cms != cms["accept_without_beacon_status"]:
        failures.append(_diff("cms_consent_status", cms["accept_without_beacon_status"], status_cms))
    if blocked_cms != cms["blocked_reason"]:
        failures.append(_diff("cms_blocked", cms["blocked_reason"], blocked_cms))
    _, _, delayed_blocked = _page_load_verdict_with_consent(
        label="Adobe Launch",
        page_beacon=None,
        consent={"cmp_detected": True, "accepted": True, "vendor": "CookieYes"},
    )
    if delayed_blocked != cms["accepted_without_beacon_blocked_reason"]:
        failures.append(
            _diff(
                "cms_delayed_miss",
                cms["accepted_without_beacon_blocked_reason"],
                delayed_blocked,
            )
        )

    assert not failures, "page golden mismatch:\n" + "\n".join(failures)


def test_golden_delayed_click_evidence_selection():
    """Page-view first must not win click evidence (Phase 4 lock)."""
    pageview = load_beacon("launch_get_pageview")
    click = load_beacon("launch_post_click")
    bucket = [
        {
            "url": pageview["url"],
            "body": pageview.get("body") or "",
            "platform": PLATFORM_LAUNCH,
        },
        {
            "url": click["url"],
            "body": click.get("body") or "",
            "platform": PLATFORM_LAUNCH,
        },
    ]
    evidence = pick_evidence_beacon(bucket, PLATFORM_LAUNCH, prefer="click")
    assert evidence is not None
    assert is_click_beacon(
        PLATFORM_LAUNCH,
        str(evidence.get("url") or ""),
        str(evidence.get("body") or ""),
    )
    assert not is_page_view_beacon(
        PLATFORM_LAUNCH,
        str(evidence.get("url") or ""),
        str(evidence.get("body") or ""),
    )


def test_golden_mapping_contracts():
    mapping = _load_golden()["mapping"]
    failures: List[str] = []

    hover = LaunchRuleDetail(
        rule_id="RL-hover",
        name="Hover",
        events=[
            LaunchRuleComponent(
                component_type="event",
                module_path="core/src/lib/events/mouseover.js",
            )
        ],
    )
    kinds = _infer_rule_trigger_kinds(hover)
    if mapping.get("hover_module_infers_hover_kind") and "hover" not in kinds:
        failures.append(_diff("hover_kind", "hover in kinds", sorted(kinds)))

    if mapping.get("unknown_trigger_is_unverifiable"):
        state = _trigger_matches(None, {"click"}, set())
        if state != TRIGGER_UNVERIFIABLE:
            failures.append(_diff("trigger_unverifiable", TRIGGER_UNVERIFIABLE, state))

    if mapping.get("custom_code_scroll_without_tokens_not_mapped"):
        rule = LaunchRuleDetail(
            rule_id="RL-scroll",
            name="Scroll",
            has_custom_code=True,
            events=[
                LaunchRuleComponent(
                    component_type="event",
                    module_path="core/src/lib/events/custom-code.js",
                    settings_summary={"source": "function(){}"},
                    is_custom_code=True,
                )
            ],
            actions=[
                LaunchRuleComponent(
                    component_type="action",
                    module_path="adobe-analytics/src/lib/actions/sendBeacon.js",
                    is_send_beacon=True,
                )
            ],
        )
        score = _score_rule_match(
            rule,
            expected_trigger="scroll",
            search_terms={"event50"},
            datalayer_event_name="",
        )
        if score.get("mapped"):
            failures.append(_diff("scroll_custom_mapped", False, True))

    # Identity must never be preferred as click evidence (Phase 1/4 lock).
    identity = load_beacon("aep_interact_identity")
    link = load_beacon("aep_interact_linkclick")
    chosen = pick_evidence_beacon(
        [
            {
                "url": identity["url"],
                "body": identity["body"],
                "platform": PLATFORM_AEP_WEBSDK,
            },
            {
                "url": link["url"],
                "body": link["body"],
                "platform": PLATFORM_AEP_WEBSDK,
            },
        ],
        PLATFORM_AEP_WEBSDK,
        prefer="click",
    )
    if chosen is None or "linkClicks" not in str(chosen.get("body") or ""):
        failures.append(_diff("aep_click_pick", "linkClicks body", chosen))

    assert not failures, "mapping golden mismatch:\n" + "\n".join(failures)
