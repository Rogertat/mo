"""Regression: interact_ee_requests entries are URL strings, not dict rows."""

from services.aep_websdk_audit_engine import _interact_request_url


def test_interact_request_url_from_string():
    assert _interact_request_url("https://edge.adobedc.net/ee/v1/interact") == (
        "https://edge.adobedc.net/ee/v1/interact"
    )


def test_interact_request_url_from_dict():
    assert _interact_request_url({"url": "https://example.com/ee"}) == "https://example.com/ee"


def test_interact_request_url_empty():
    assert _interact_request_url("") == ""
    assert _interact_request_url(None) == ""
