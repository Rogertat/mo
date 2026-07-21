from core.audit.interaction_timeline import build_page_interaction_timeline
from core.interaction.tracking_evidence import attach_observed_tracking_evidence
from core.platform.launch.library_registry import build_launch_libraries_from_urls, parse_launch_library_url
from core.contract.comparator import GAP_MISSING_TRACKING


def test_parse_launch_library_url_extracts_org_and_property_hints():
    url = (
        "https://assets.adobedtm.com/4fa03d1212c6/69b3eaeeb7ce/"
        "launch-18f0ce98e9c3-development.min.js"
    )
    record = parse_launch_library_url(url)
    assert record is not None
    assert record["library_id"] == "18f0ce98e9c3"
    assert record["environment"] == "development"
    assert record["org_hint"] == "4fa03d1212c6"
    assert record["property_hint"] == "69b3eaeeb7ce"


def test_is_launch_script_url_matches_env_and_prod_builds():
    from core.platform.launch.library_registry import is_launch_script_url

    assert is_launch_script_url(
        "https://assets.adobedtm.com/4fa03d1212c6/3da93db99dec/"
        "launch-8f9cb243ca3b-development.min.js"
    )
    assert is_launch_script_url(
        "https://assets.adobedtm.com/org/prop/launch-abc123.min.js"
    )
    assert not is_launch_script_url("https://example.com/app.js")
    assert not is_launch_script_url("https://123.112.2o7.net/b/ss/123/1")


def test_build_launch_libraries_from_urls_dedupes():
    url = "https://assets.adobedtm.com/org/prop/launch-abc123.min.js"
    libraries = build_launch_libraries_from_urls([url, url])
    assert len(libraries) == 1


def test_attach_observed_tracking_evidence_merges_beacons():
    scenario = attach_observed_tracking_evidence(
        {"scenario_id": "cta_1", "status": "FAIL"},
        beacons=[
            {
                "url": "https://metrics.example.com/b/ss/rsid/1?pe=lnk_o&pev2=CTA",
                "post_data": "",
            }
        ],
    )
    observed = scenario.get("observed_contract") or {}
    assert observed.get("beacons")
    assert (scenario.get("element_metadata") or {}).get("observed_contract")


def test_attach_observed_tracking_evidence_synthesizes_page_capture():
    scenario = attach_observed_tracking_evidence(
        {"scenario_id": "adobe_page_view", "interaction_filter_key": "page_load"},
        datalayer_pushes=[
            {"event": "pageView", "pageInfo": {"name": "Home"}},
        ],
        synthesize_page_capture=True,
    )
    observed = scenario.get("observed_contract") or {}
    assert len(observed.get("datalayer_pushes") or []) == 1
    candidates = observed.get("datalayer_candidates") or []
    assert len(candidates) == 1
    assert candidates[0]["namespace"] == "dataLayer"
    assert candidates[0]["payload"]["event"] == "pageView"
    window = observed.get("capture_window") or {}
    assert window.get("before_count") == 0
    assert window.get("after_count") == 1


def test_stamp_page_load_uses_fallback_pushes_when_dl_empty():
    from core.interaction.tracking_evidence import stamp_page_load_observed_evidence

    scenario = stamp_page_load_observed_evidence(
        {"scenario_id": "ga4_page_view_coverage"},
        fallback_pushes=[{"event": "page_view", "page_location": "https://example.com/"}],
    )
    observed = scenario.get("observed_contract") or {}
    assert scenario.get("interaction_filter_key") == "page_load"
    assert (observed.get("datalayer_pushes") or [])[0]["event"] == "page_view"
    assert observed.get("datalayer_candidates")


def test_ga4_and_aep_page_view_helpers_build_pushes():
    from core.interaction.tracking_evidence import (
        aep_page_view_fallback_pushes,
        ga4_events_as_datalayer_pushes,
    )

    ga4 = ga4_events_as_datalayer_pushes(
        [
            {
                "eventName": "page_view",
                "pageUrl": "https://example.com/about",
                "measurementId": "G-ABC",
                "parameters": {"ep.page_title": "About"},
            }
        ]
    )
    assert ga4[0]["event"] == "page_view"
    assert ga4[0]["page_location"] == "https://example.com/about"
    assert ga4[0]["measurement_id"] == "G-ABC"

    aep = aep_page_view_fallback_pushes(
        page_view_valid=True,
        page_view_evidence=["eventType=web.webpagedetails.pageViews"],
    )
    assert aep[0]["event"] == "page_view"
    assert aep[0]["eventType"] == "web.webpagedetails.pageViews"


def test_build_page_interaction_timeline_orders_page_load_and_scenarios():
    timeline_doc = build_page_interaction_timeline(
        page_url="https://example.com/products",
        parsed_beacons=[
            {
                "kind": "PAGE_VIEW",
                "pageName": "Products",
                "events": "event1",
            }
        ],
        scenario_results=[
            {
                "scenario_id": "button_tracking_1",
                "category": "Button Click Tracking",
                "status": "FAIL",
                "gap_code": GAP_MISSING_TRACKING,
                "observed_contract": {"beacons": [], "datalayer_pushes": []},
            }
        ],
    )
    assert timeline_doc["page"] == "https://example.com/products"
    assert timeline_doc["step_count"] == 2
    assert timeline_doc["timeline"][0]["type"] == "page_load"
    assert timeline_doc["timeline"][1]["type"] == "cta_click"
    assert timeline_doc["timeline"][1]["gap"] == GAP_MISSING_TRACKING
