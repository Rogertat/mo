"""Fast unit checks for AEP URL detection (no browser)."""

from aep_poc.aep_detect import classify_aep_event, is_aep_tracking_url


def test_aep_edge_paths():
    assert is_aep_tracking_url("https://edge.adobedc.net/ee/v1/interact?configId=x")
    assert is_aep_tracking_url("https://analytics.example.com/ee/ind1/v1/interact")
    assert is_aep_tracking_url("http://127.0.0.1:8765/ee/v1/interact?configId=poc")
    assert is_aep_tracking_url("https://x/ee/v1/collect")
    assert not is_aep_tracking_url("https://google.com/pagead/interaction/")
    assert not is_aep_tracking_url("https://cdn.example.com/ee17e6c0.js")


def test_classify_link_clicks():
    body = (
        '{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks",'
        '"web":{"webInteraction":{"name":"POC","linkClicks":{"value":1}}}}}]}'
    )
    meta = classify_aep_event(body)
    assert meta["has_link_clicks"] is True
    assert "linkClicks" in meta["event_type"]
    assert meta["web_interaction_name"] == "POC"


def test_classify_scroll():
    from aep_poc.aep_detect import is_aep_scroll_evidence

    body = (
        '{"events":[{"xdm":{"eventType":"web.webinteraction.scroll",'
        '"web":{"webInteraction":{"name":"25","type":"other"}}}}]}'
    )
    meta = classify_aep_event(body)
    assert meta["is_scroll"] is True
    assert is_aep_scroll_evidence(
        {"url": "https://x/ee/v1/interact", "post_data": body, "aep_meta": meta, "is_aep": True}
    )


if __name__ == "__main__":
    test_aep_edge_paths()
    test_classify_link_clicks()
    test_classify_scroll()
    print("aep_detect unit checks PASS")
