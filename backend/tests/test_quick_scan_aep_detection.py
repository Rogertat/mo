"""Quick-scan AEP-presence reliability (the "badge" the app shows for a pasted URL).

Fixes verified here:
  * window.__alloyNS (alloy's instance-name registry, set early even for custom instance names) now
    counts as Web SDK presence, not just window.alloy — closes false negatives where the alloy global
    attaches late / under a custom name (coca-cola, qualcomm live).
  * Edge-request matching is the strict Adobe path match, so non-Adobe '/ee'-ish traffic
    (CloudFront chunks, Glassbox, Google Ads) no longer counts as AEP — closes the panera false positive.
"""
from services.quick_scan.detection import AnalyticsDetectionState, compile_results


def _js(**overrides):
    base = {
        "hasS": False, "hasSatellite": False, "hasAppMeasurement": False,
        "hasAlloy": False, "hasAlloyNS": False, "hasUtag": False, "hasDataLayer": False,
        "hasGoogleTagManager": False, "hasGtag": False,
        "sAccount": None, "sVersion": None, "satelliteVersion": None,
        "dataLayerLength": 0, "launchRsid": None,
    }
    base.update(overrides)
    return base


def test_alloy_ns_alone_detects_websdk():
    # Custom instance name: window.alloy absent, but window.__alloyNS present -> AEP detected.
    res = compile_results(AnalyticsDetectionState(), "https://x.com", _js(hasAlloyNS=True))
    assert res["websdk_detected"] is True


def test_alloy_global_alone_detects_websdk():
    res = compile_results(AnalyticsDetectionState(), "https://x.com", _js(hasAlloy=True))
    assert res["websdk_detected"] is True


def test_launch_only_is_not_websdk():
    # Launch/_satellite alone is classic Analytics, not AEP.
    res = compile_results(AnalyticsDetectionState(), "https://x.com", _js(hasSatellite=True))
    assert res["websdk_detected"] is False


def test_strict_edge_matcher_ignores_non_adobe_phantoms():
    state = AnalyticsDetectionState()
    for phantom in (
        "https://d21y75miwcfqoq.cloudfront.net/ee17e6c0",                 # CloudFront JS chunk
        "https://report.c2101.gbqofs.io/r/reporting/ee71ecc9-aa-bb/cls",  # Glassbox
        "https://pubads.g.doubleclick.net/pagead/interaction/?ai=x",      # Google Ads
        "https://adobedc.demdex.net/ee/v1/identity/acquire",              # Adobe housekeeping
    ):
        state.process_request_url(phantom, "script")
    assert state.websdk_edge_requests == []
    # a genuine first-party Edge interact call IS counted
    state.process_request_url("https://smetrics.brand.com/ee/ind1/v1/interact?configId=x", "fetch")
    assert len(state.websdk_edge_requests) == 1


def test_phantom_edge_plus_launch_is_not_false_positive():
    # The panera case: Launch present + a CloudFront '/ee' phantom must NOT read as AEP.
    state = AnalyticsDetectionState()
    state.process_request_url("https://d21y75miwcfqoq.cloudfront.net/ee17e6c0", "script")
    res = compile_results(state, "https://x.com", _js(hasSatellite=True))
    assert res["websdk_detected"] is False


def test_launch_plus_real_edge_interact_detects_websdk():
    # Launch context + a real Adobe Edge interact call -> AEP detected (runtime proof path).
    state = AnalyticsDetectionState()
    state.process_request_url("https://smetrics.brand.com/ee/ind1/v1/interact?configId=x", "fetch")
    res = compile_results(state, "https://x.com", _js(hasSatellite=True))
    assert res["websdk_detected"] is True
