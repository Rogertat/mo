"""AEP interaction-detection fixes (2026-07-02 hands-free campaign).

Covers:
  1. Per-subtype CTA attribution — the AEP CTA path no longer hardcodes every row to "cta";
     the discovery inventory's classified key (button_click / text_link / logo_home / card_click /
     hero_banner / popup) wins, with a label-keyword fallback.
  2. Scoped audits emit an INFO row for every in-scope key that produced no scenario, instead of
     returning nothing at all.
  3. Edge delivery receipts — an AEP beacon whose every observed Edge response was a rejection
     (HTTP >= 400) no longer counts as a tracked interaction (probe layer + AEP CTA engine),
     honoring the non-degrading 'unreadable != failure' rule.
  4. AEP internal-search reads the OUTBOUND request XDM (events[]), not the Edge response envelope.
  5. Scroll analyzer recognises first-party CNAME Edge URLs as Web SDK.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from core.interaction.cta_engine import (
    _aep_cta_subtype_key,
    _drop_positively_rejected_aep_hits,
)
from core.interaction.probes.beacon_capture import (
    CapturedBeacon,
    CaptureResult,
    beacon_positively_rejected,
)
from core.interaction.scroll_engine import _is_websdk_scroll_url


AEP_EDGE_URL = "https://edge.adobedc.net/ee/v1/interact?configId=abc"
LINK_CLICK_BODY = json.dumps(
    {
        "events": [
            {
                "xdm": {
                    "eventType": "web.webinteraction.linkClicks",
                    "web": {"webInteraction": {"name": "Buy", "linkClicks": {"value": 1}}},
                }
            }
        ]
    }
)


# --------------------------------------------------------------------------------------------- #
# 1. Per-subtype CTA attribution
# --------------------------------------------------------------------------------------------- #

def test_subtype_key_prefers_inventory_classification():
    item = {"interaction_filter_key": "button_click"}
    assert _aep_cta_subtype_key(item, label="whatever") == "button_click"


def test_subtype_key_accepts_all_cta_family_keys():
    for key in ("cta", "button_click", "text_link", "logo_home", "card_click", "hero_banner", "popup"):
        assert _aep_cta_subtype_key({"interaction_filter_key": key}) == key


def test_subtype_key_ignores_non_cta_inventory_key_and_falls_back():
    # A non-click-family key on the item must not leak into the CTA row.
    assert _aep_cta_subtype_key({"interaction_filter_key": "scroll"}, label="Order now") == "cta"


def test_subtype_key_uses_interaction_kind_metadata():
    item = {"element_metadata": {"interaction_kind": "popup"}}
    assert _aep_cta_subtype_key(item) == "popup"


def test_subtype_key_label_fallbacks():
    assert _aep_cta_subtype_key(None, label="Hero banner CTA") == "hero_banner"
    assert _aep_cta_subtype_key(None, label="Site logo") == "logo_home"
    assert _aep_cta_subtype_key(None, label="Open modal") == "popup"
    assert _aep_cta_subtype_key(None, label="Add to cart") == "cta"


def test_subtype_key_none_item_defaults_to_cta():
    assert _aep_cta_subtype_key(None) == "cta"


def test_subtype_key_tag_based_defaults():
    # Generic clicks with no discovery signals key by element tag (the registry's click family).
    assert _aep_cta_subtype_key(None, label="Submit", tag="button") == "button_click"
    assert _aep_cta_subtype_key(None, label="Learn more", tag="a") == "text_link"
    assert _aep_cta_subtype_key(None, label="Go", tag="div", role="button") == "button_click"


def test_subtype_key_registry_resolver_uses_discovery_signals():
    # A hero-placement link keys hero_banner via the registry's placement_filter_key mapping.
    item = {"element_metadata": {"placement_id": "hero_banner"}, "element": {"tag": "a"}}
    assert _aep_cta_subtype_key(item, label="Sign in") == "hero_banner"
    # A header logo (logo_home_rule: header_nav + nav_role) keys logo_home.
    logo = {
        "element_metadata": {"placement_id": "header_nav", "nav_role": "logo_home"},
        "element": {"tag": "a"},
    }
    assert _aep_cta_subtype_key(logo, label="Intel Header Logo") == "logo_home"
    # card_listing placement keys card_click.
    card = {"element_metadata": {"placement_id": "card_listing"}, "element": {"tag": "a"}}
    assert _aep_cta_subtype_key(card, label="Read more") == "card_click"


def test_subtype_key_scoped_remap_to_in_scope_family_key():
    # button_click-scoped audit clicking a plain button -> row keyed button_click (visible).
    assert _aep_cta_subtype_key(None, tag="button", scoped_keys=["button_click"]) == "button_click"
    # cta-scoped audit -> generic clicks fold back to the cta umbrella (old behaviour preserved).
    assert _aep_cta_subtype_key(None, tag="button", scoped_keys=["cta"]) == "cta"
    assert _aep_cta_subtype_key(None, tag="a", scoped_keys=["cta"]) == "cta"
    # text_link-scoped audit -> anchors keyed text_link.
    assert _aep_cta_subtype_key(None, tag="a", scoped_keys=["text_link"]) == "text_link"


def test_subtype_key_scoped_remap_never_fakes_specific_subtypes():
    # hero_banner-scoped audit clicking a plain button: the row stays button_click (and is then
    # correctly filtered out) — scope remapping must not invent hero classifications.
    assert _aep_cta_subtype_key(None, tag="button", scoped_keys=["hero_banner"]) == "button_click"
    # A genuinely hero-classified item in a hero-scoped audit stays hero_banner.
    hero = {"interaction_filter_key": "hero_banner"}
    assert _aep_cta_subtype_key(hero, tag="a", scoped_keys=["hero_banner"]) == "hero_banner"


# --------------------------------------------------------------------------------------------- #
# 2. Scoped audits: INFO row for in-scope keys with no scenario
# --------------------------------------------------------------------------------------------- #

def _engine():
    from core.audit.engines.aep import AepWebSdkAuditEngine

    return AepWebSdkAuditEngine(db=None)


class _ScopedRunner:
    def __init__(self, keys):
        self.interaction_scope = list(keys)
        self.is_scoped = True


def test_scoped_missing_key_gets_info_row():
    engine = _engine()
    out = engine._add_scoped_no_target_rows([], _ScopedRunner(["click_whatsapp"]))
    assert len(out) == 1
    row = out[0]
    assert row["interaction_filter_key"] == "click_whatsapp"
    assert row["status"] == "INFO"
    assert row["scenario_id"] == "scoped_interaction_not_found_click_whatsapp"


def test_scoped_covered_key_gets_no_extra_row():
    engine = _engine()
    existing = [{"scenario_id": "x", "interaction_filter_key": "dropdown", "status": "PASS"}]
    out = engine._add_scoped_no_target_rows(existing, _ScopedRunner(["dropdown"]))
    assert out == existing


def test_scoped_mixed_keys_only_missing_added():
    engine = _engine()
    existing = [{"scenario_id": "x", "interaction_filter_key": "dropdown", "status": "FAIL"}]
    out = engine._add_scoped_no_target_rows(existing, _ScopedRunner(["dropdown", "location"]))
    added = [s for s in out if s.get("scenario_id", "").startswith("scoped_interaction_not_found_")]
    assert [s["interaction_filter_key"] for s in added] == ["location"]


def test_dedupe_drops_classified_search_when_probe_row_exists():
    engine = _engine()
    scenarios = [
        {
            "scenario_id": "aep_internal_search_classified",
            "interaction_filter_key": "search",
            "status": "INFO",
        },
        {
            "scenario_id": "internal_search_tracking",
            "interaction_filter_key": "search",
            "status": "FAIL",
        },
    ]
    out = engine._dedupe_aep_internal_search_scenarios(scenarios)
    assert {s["scenario_id"] for s in out} == {"internal_search_tracking"}


def test_dedupe_keeps_classified_search_when_probe_absent():
    engine = _engine()
    scenarios = [
        {
            "scenario_id": "aep_internal_search_classified",
            "interaction_filter_key": "search",
            "status": "INFO",
        },
    ]
    out = engine._dedupe_aep_internal_search_scenarios(scenarios)
    assert len(out) == 1
    assert out[0]["scenario_id"] == "aep_internal_search_classified"


def test_unscoped_run_is_unchanged():
    engine = _engine()
    scenarios = [{"scenario_id": "x", "interaction_filter_key": "cta", "status": "PASS"}]
    assert engine._add_scoped_no_target_rows(scenarios, None) == scenarios

    class _Unscoped:
        is_scoped = False
        interaction_scope = []

    assert engine._add_scoped_no_target_rows(scenarios, _Unscoped()) == scenarios


# --------------------------------------------------------------------------------------------- #
# 2b. Late Edge calls: infrastructure rows derive from the LIVE request/evidence lists
# --------------------------------------------------------------------------------------------- #

def _scenario_by_id(scenarios, scenario_id):
    return next(s for s in scenarios if s.get("scenario_id") == scenario_id)


def test_page_view_still_passes_when_late_interact_list_exists():
    # Late Edge calls still feed page-view evidence; standalone interact_ee row is omitted.
    engine = _engine()
    detection = {
        "has_interact_ee": False,
        "interact_ee_requests": ["https://edgedc.ibm.com/ee/ind1/v1/interact?configId=x"],
        "has_valid_page_view": True,
        "page_view_evidence": ["eventType=web.webpagedetails.pageViews"],
        "alloy_object_present": True,
        "js_check": {},
        "launch_scripts": ["https://assets.adobedtm.com/launch-abc.min.js"],
        "config_id": "x",
    }
    scenarios = engine._generate_aep_scenario_results(detection, None, None, None)
    ids = {s["scenario_id"] for s in scenarios}
    assert "aep_interact_ee" not in ids
    assert _scenario_by_id(scenarios, "aep_page_view")["status"] == "PASS"
    assert _scenario_by_id(scenarios, "aep_config_id")["status"] == "PASS"


def test_page_view_row_uses_live_evidence_list():
    engine = _engine()
    detection = {
        "has_valid_page_view": False,
        "page_view_evidence": ["eventType=web.webpagedetails.pageViews (late sendBeacon)"],
        "alloy_object_present": True,
        "js_check": {},
        "launch_scripts": [],
    }
    scenarios = engine._generate_aep_scenario_results(detection, None, None, None)
    row = _scenario_by_id(scenarios, "aep_page_view")
    assert row["status"] == "PASS"
    assert row.get("interaction_filter_key") == "page_load"
    observed = row.get("observed_contract") or {}
    pushes = observed.get("datalayer_pushes") or []
    assert any(
        isinstance(push, dict) and str(push.get("event") or "") == "page_view"
        for push in pushes
    )
    assert observed.get("datalayer_candidates")


def test_aep_page_view_stamps_edge_beacons_and_dl_pushes():
    engine = _engine()
    engine._audit_data_layer_pushes = [
        {"event": "pageView", "page": {"name": "Home"}},
    ]
    detection = {
        "has_valid_page_view": False,
        "page_view_evidence": [],
        "interact_ee_requests": ["https://edge.example.com/ee/v1/interact?configId=x"],
        "alloy_object_present": True,
        "js_check": {},
        "launch_scripts": [],
    }
    scenarios = engine._generate_aep_scenario_results(detection, None, None, None)
    row = _scenario_by_id(scenarios, "aep_page_view")
    observed = row.get("observed_contract") or {}
    assert any(
        "interact" in str(beacon.get("url") or "")
        for beacon in (observed.get("beacons") or [])
        if isinstance(beacon, dict)
    )
    assert any(
        isinstance(push, dict) and push.get("event") == "pageView"
        for push in (observed.get("datalayer_pushes") or [])
    )


def test_page_load_baseline_omits_interact_ee_row_when_no_requests():
    engine = _engine()
    detection = {
        "has_interact_ee": False,
        "interact_ee_requests": [],
        "alloy_object_present": False,
        "js_check": {},
        "launch_scripts": [],
    }
    scenarios = engine._generate_aep_scenario_results(detection, None, None, None)
    ids = {s["scenario_id"] for s in scenarios}
    assert "aep_interact_ee" not in ids
    assert "aep_alloy_launch" in ids
    assert "aep_page_view" in ids


# --------------------------------------------------------------------------------------------- #
# 3. Edge delivery receipts (probe layer)
# --------------------------------------------------------------------------------------------- #

def test_rejected_aep_beacon_not_counted(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "true")
    good = CapturedBeacon(url=AEP_EDGE_URL, post_data=LINK_CLICK_BODY, response_status=200)
    rejected = CapturedBeacon(url=AEP_EDGE_URL, post_data=LINK_CLICK_BODY, response_status=403)
    assert beacon_positively_rejected(good) is False
    assert beacon_positively_rejected(rejected) is True
    result = CaptureResult(beacons=[rejected])
    assert result.tracking_count == 1
    assert result.interaction_count == 0


def test_no_receipt_never_rejects(monkeypatch):
    # Fire-and-forget sendBeacon /collect: no readable receipt -> must still count.
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "true")
    beacon = CapturedBeacon(url=AEP_EDGE_URL, post_data=LINK_CLICK_BODY, response_status=None)
    assert beacon_positively_rejected(beacon) is False
    assert CaptureResult(beacons=[beacon]).interaction_count == 1


def test_rejection_scoped_to_aep_beacons(monkeypatch):
    # A 404 on an Adobe Analytics /b/ss/ call is out of scope for this AEP-side rule.
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "true")
    aa = CapturedBeacon(url="https://smetrics.example.com/b/ss/rsid/1?pe=lnk_o", response_status=404)
    assert beacon_positively_rejected(aa) is False


def test_kill_switch_restores_request_only_semantics(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "false")
    rejected = CapturedBeacon(url=AEP_EDGE_URL, post_data=LINK_CLICK_BODY, response_status=403)
    assert beacon_positively_rejected(rejected) is False
    assert CaptureResult(beacons=[rejected]).interaction_count == 1


# --------------------------------------------------------------------------------------------- #
# 3b. Edge delivery receipts (AEP CTA engine)
# --------------------------------------------------------------------------------------------- #

def test_cta_hits_dropped_only_on_positive_rejection(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "true")
    hits = [
        {"url": AEP_EDGE_URL, "ts": 1.0},
        {"url": "https://edge.adobedc.net/ee/v1/collect", "ts": 1.1},
    ]
    statuses = {AEP_EDGE_URL: 400}  # /collect has no observed receipt
    kept = _drop_positively_rejected_aep_hits(hits, statuses)
    assert [h["url"] for h in kept] == ["https://edge.adobedc.net/ee/v1/collect"]


def test_cta_hits_kept_when_flag_off(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "false")
    hits = [{"url": AEP_EDGE_URL, "ts": 1.0}]
    assert _drop_positively_rejected_aep_hits(hits, {AEP_EDGE_URL: 400}) == hits


def test_cta_hits_kept_when_any_receipt_accepted(monkeypatch):
    # Best (lowest) status wins at capture time; a 200 means not positively rejected.
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "true")
    hits = [{"url": AEP_EDGE_URL, "ts": 1.0}]
    assert _drop_positively_rejected_aep_hits(hits, {AEP_EDGE_URL: 200}) == hits


# --------------------------------------------------------------------------------------------- #
# 4. AEP internal search reads the request XDM, not the response envelope
# --------------------------------------------------------------------------------------------- #

class _FakeRequest:
    def __init__(self, method="POST", post_data=None):
        self.method = method
        self.post_data = post_data


class _FakeResponse:
    def __init__(self, url, status=200, request=None, body=b"{}"):
        self.url = url
        self.status = status
        self.request = request or _FakeRequest()
        self._body = body

    async def body(self):
        return self._body


class _FakePage:
    def __init__(self):
        self._handlers = {}

    def on(self, event, cb):
        self._handlers[event] = cb

    def remove_listener(self, event, cb):
        self._handlers.pop(event, None)

    async def emit(self, event, payload):
        cb = self._handlers.get(event)
        if cb is not None:
            await cb(payload)


SEARCH_REQUEST_BODY = json.dumps(
    {"events": [{"xdm": {"eventType": "search", "web": {"webInteraction": {"name": "site search"}}}}]}
)
EDGE_RESPONSE_ENVELOPE = json.dumps({"requestId": "r1", "handle": [{"type": "identity:result"}]}).encode()


def _run_search_count(page, response):
    from core.interaction.probes.internal_search_probe import count_aep_search_hits_during

    async def action():
        await page.emit("response", response)

    return asyncio.run(count_aep_search_hits_during(page, action, settle_seconds=0))


def test_search_counts_request_payload(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "true")
    page = _FakePage()
    response = _FakeResponse(
        AEP_EDGE_URL,
        status=200,
        request=_FakeRequest(post_data=SEARCH_REQUEST_BODY),
        body=EDGE_RESPONSE_ENVELOPE,  # the reply envelope must NOT be what we classify
    )
    assert _run_search_count(page, response) == 1


def test_search_response_envelope_alone_is_not_search(monkeypatch):
    # Regression: the old code parsed response.body() (handle/errors envelope) which can never
    # look like a search — with no readable REQUEST payload the count must be 0.
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "true")
    page = _FakePage()
    response = _FakeResponse(
        AEP_EDGE_URL, status=200, request=_FakeRequest(post_data=None), body=EDGE_RESPONSE_ENVELOPE
    )
    assert _run_search_count(page, response) == 0


def test_search_rejected_beacon_not_counted(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "true")
    page = _FakePage()
    response = _FakeResponse(
        AEP_EDGE_URL, status=403, request=_FakeRequest(post_data=SEARCH_REQUEST_BODY)
    )
    assert _run_search_count(page, response) == 0


def test_search_rejected_beacon_counted_with_kill_switch(monkeypatch):
    monkeypatch.setenv("AEP_HEAL_EDGE_VALIDATION", "false")
    page = _FakePage()
    response = _FakeResponse(
        AEP_EDGE_URL, status=403, request=_FakeRequest(post_data=SEARCH_REQUEST_BODY)
    )
    assert _run_search_count(page, response) == 1


# --------------------------------------------------------------------------------------------- #
# 5. Scroll analyzer recognises first-party CNAME Edge URLs
# --------------------------------------------------------------------------------------------- #

def test_scroll_websdk_matches_first_party_edges():
    assert _is_websdk_scroll_url("https://sanalytics.verizon.com/ee/v1/interact?configId=x") is True
    assert _is_websdk_scroll_url("https://edgedc.ibm.com/ee/ind1/v1/collect") is True


def test_scroll_websdk_still_matches_adobe_hosts():
    assert _is_websdk_scroll_url("https://edge.adobedc.net/ee/v1/interact") is True


def test_scroll_websdk_rejects_noise():
    assert _is_websdk_scroll_url("https://googleads.g.doubleclick.net/pagead/interaction/?ai=x") is False
    assert _is_websdk_scroll_url("https://cdn.example.com/ee17e6c0/chunk.js") is False
    assert _is_websdk_scroll_url("") is False


# ---------------------------------------------------------------------------
# 6. (2026-07-02 evening) Beacon-capture NameError + page-drift restore
# ---------------------------------------------------------------------------


class TestBeaconCaptureNotShadowed:
    """A function-local `from services.aep_xdm_utils import is_aep_tracking_url` inside
    `_detect_aep_websdk` shadowed the module-level import, so the handle_request/handle_response
    closures raised NameError on EVERY network request fired before that line ran (92-1,147 crashes
    per audited page; see docs/AEP-Detection-Issues-2026-07-02.md Issue 1)."""

    def test_is_aep_tracking_url_is_not_a_local_of_detect(self):
        from core.audit.engines.aep import AepWebSdkAuditEngine

        code = AepWebSdkAuditEngine._detect_aep_websdk.__code__
        bound_names = set(code.co_varnames) | set(code.co_cellvars)
        assert "is_aep_tracking_url" not in bound_names, (
            "is_aep_tracking_url is bound locally inside _detect_aep_websdk (a local import?) — "
            "this shadows the module-level import and crashes the request/response handlers with "
            "NameError for every request fired before the binding executes."
        )

    def test_module_level_import_present(self):
        import core.audit.engines.aep as engine_mod
        assert callable(getattr(engine_mod, "is_aep_tracking_url", None))


class TestAuditPageUrlsEquivalent:
    """The presence-phase nudges (best-effort clicks + internal search typing 'test'+Enter) can
    navigate the tab (vasopot -> shop.html?search=test, ibm.com -> /search?q=test). The engine now
    restores the landed page when the URL drifted; `_audit_page_urls_equivalent` decides 'drifted'.
    (docs/AEP-Detection-Issues-2026-07-02.md Issue 2)"""

    def test_same_url_is_equivalent(self):
        from core.audit.engines.aep import _audit_page_urls_equivalent

        assert _audit_page_urls_equivalent("https://a.com/x", "https://a.com/x")

    def test_trailing_slash_is_equivalent(self):
        from core.audit.engines.aep import _audit_page_urls_equivalent

        assert _audit_page_urls_equivalent("https://a.com/x/", "https://a.com/x")

    def test_fragment_is_equivalent(self):
        from core.audit.engines.aep import _audit_page_urls_equivalent

        assert _audit_page_urls_equivalent("https://a.com/x#section", "https://a.com/x")

    def test_search_query_drift_is_not_equivalent(self):
        from core.audit.engines.aep import _audit_page_urls_equivalent

        # the exact vasopot failure: '/' nudged to shop.html?search=test
        assert not _audit_page_urls_equivalent(
            "https://vasopotweb.netlify.app/shop.html?search=test",
            "https://vasopotweb.netlify.app/",
        )

    def test_path_drift_is_not_equivalent(self):
        from core.audit.engines.aep import _audit_page_urls_equivalent

        # the exact ibm failure: '/' nudged to /search?lang=en&cc=in&q=test
        assert not _audit_page_urls_equivalent(
            "https://www.ibm.com/search?lang=en&cc=in&q=test",
            "https://www.ibm.com/",
        )


def test_subtype_key_card_shaped_fallback():
    """Click Interactions → Card click (fix plan F6): an unclassified anchor inside a
    card-shaped container resolves to card_click instead of text_link, so card-scoped
    audits stop reporting 'not found on page' on real cards."""
    assert _aep_cta_subtype_key(None, label="View plan", tag="a", card_shaped=True) == "card_click"
    # explicit inventory classification still wins over the DOM card rung
    assert (
        _aep_cta_subtype_key(
            {"interaction_filter_key": "hero_banner"}, tag="a", card_shaped=True
        )
        == "hero_banner"
    )
    # without the card signal the tag fallback is unchanged
    assert _aep_cta_subtype_key(None, label="View plan", tag="a") == "text_link"


def test_subtype_key_card_shaped_scoped_remap():
    """A card_click-scoped audit keeps card-shaped elements in scope."""
    assert (
        _aep_cta_subtype_key(
            None, label="View plan", tag="a", scoped_keys=["card_click"], card_shaped=True
        )
        == "card_click"
    )
