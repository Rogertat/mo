"""AEP Edge URL classification (Bug C: a loose '/ee'/'/interact' substring match tagged non-Adobe
traffic as AEP).

The classifier must accept real Adobe Edge interact/collect calls — including on first-party CNAME
domains (smetrics.<brand>.com / analytics.<brand>.com) — and reject Google Ads, CloudFront chunks,
Glassbox session-replay, and Adobe housekeeping (identity/consent), all of which a naive substring
match wrongly classified. Verified against URLs observed live across mlb/coca-cola/qualcomm/usbank/
bankofamerica/panera/prudential (2026-06-30).
"""
from core.platform.aep_websdk.xdm_utils import is_aep_tracking_url
from core.interaction_probes.beacon_capture import _is_aep_beacon, is_tracking_request

REAL_AEP = [
    "https://adobedc.demdex.net/ee/v1/interact?configId=abc",
    "https://adobedc.demdex.net/ee/t41/v1/interact?configId=abc",
    "https://smetrics.coca-cola.com/ee/ind1/v1/interact?configId=x",   # first-party CNAME
    "https://analytics.qualcomm.com/ee/ind1/v1/interact",              # first-party CNAME
    "https://smetrics.bankofamerica.com/ee/ind1/v1/collect",          # sendBeacon /collect
    "https://edge.adobedc.net/ee/va6/v1/interact",
    "https://example.com/ee/v201/interact",                            # versioned, no region segment
]

NOISE = [
    "https://pubads.g.doubleclick.net/pagead/interaction/?ai=Bw1xv",   # Google Ads (matched /interact)
    "https://d21y75miwcfqoq.cloudfront.net/ee17e6c0",                  # CloudFront JS chunk (matched /ee)
    "https://report.c2101.gbqofs.io/r7by5p1g/reporting/ee71ecc9-f866-dc99-8d7e-a97b090d5838/cls",  # Glassbox
    "https://adobedc.demdex.net/ee/v1/identity/acquire?configId=x",    # Adobe housekeeping (not interact)
    "https://smetrics.usbank.com/ee/ind1/v1/identity/acquire",         # housekeeping on first-party CNAME
    "https://adobedc.demdex.net/ee/v1/privacy/set-consent",            # consent (not interaction data)
    "https://cdn.example.com/app.js",                                  # unrelated asset
]


def test_is_aep_tracking_url_accepts_real_edge_calls():
    for u in REAL_AEP:
        assert is_aep_tracking_url(u) is True, u


def test_is_aep_tracking_url_rejects_noise_and_housekeeping():
    for u in NOISE:
        assert is_aep_tracking_url(u) is False, u


def test_is_tracking_request_aligns_with_aep_classifier():
    for u in REAL_AEP:
        assert is_tracking_request(u) is True, u
    for u in NOISE:
        # none of the noise URLs are /b/ss/ or GA4, so they must not be captured at all
        assert is_tracking_request(u) is False, u


def test_is_aep_beacon_matches_classifier():
    for u in REAL_AEP:
        assert _is_aep_beacon(u) is True, u
    for u in NOISE:
        assert _is_aep_beacon(u) is False, u


def test_other_stacks_unaffected():
    # Adobe Analytics and GA4 are still captured, and are NOT misread as AEP.
    aa = "https://example.com/b/ss/rsid/1/JS-2.0/s12345?pe=lnk_o"
    ga4 = "https://www.google-analytics.com/g/collect?v=2&en=click"
    assert is_tracking_request(aa) is True
    assert is_tracking_request(ga4) is True
    assert is_aep_tracking_url(aa) is False
    assert is_aep_tracking_url(ga4) is False
