"""Regression: interact/ee request URL helpers."""

from services.aep_websdk_audit_engine import (
    _interact_request_url,
    _is_ee_interact_request_url,
    count_ee_interact_requests,
)


def test_interact_request_url_from_string():
    assert _interact_request_url("https://edge.adobedc.net/ee/v1/interact") == (
        "https://edge.adobedc.net/ee/v1/interact"
    )


def test_interact_request_url_from_dict():
    assert _interact_request_url({"url": "https://example.com/ee"}) == "https://example.com/ee"


def test_interact_request_url_empty():
    assert _interact_request_url("") == ""
    assert _interact_request_url(None) == ""


def test_is_ee_interact_request_url_demdex():
    url = (
        "https://adobedc.demdex.net/ee/v1/interact?"
        "configId=fbb4bc11-5957-4086-a78a-c4376e553e7d"
    )
    assert _is_ee_interact_request_url(url) is True


def test_is_ee_interact_request_url_edge_collect_is_false():
    url = "https://edge.adobedc.net/ee/ind1/v1/collect?configId=abc"
    assert _is_ee_interact_request_url(url) is False


def test_count_ee_interact_requests_luma_like_traffic():
    urls = [
        "https://adobedc.demdex.net/ee/v1/interact?configId=x",
        "https://edge.adobedc.net/ee/ind1/v1/collect?configId=x",
        "https://edge.adobedc.net/ee/ind1/v1/collect?configId=x",
    ]
    assert count_ee_interact_requests(urls) == 1
