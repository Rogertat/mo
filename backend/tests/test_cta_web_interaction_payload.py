"""Regression for the AEP CTA/click false-negative crash (found live on qualcomm.com, 2026-06-30).

`_has_web_interaction_in_payload` must NEVER raise on an AEP beacon that lacks a
`web.webInteraction` (page views, an empty webInteraction, multi-event batches). Its inner
`check_xdm` helper previously returned a 3-tuple `(None, None, None)` in its not-found branches but
a 2-tuple `(name, url)` in the found branch, while the caller unpacks `n, u = check_xdm(...)`. So
every beacon without a name/url-bearing webInteraction raised an UNCAUGHT
`ValueError: too many values to unpack (expected 2)` — and the `except` only caught
json/Type/Key errors. That ValueError propagated into the AEP `on_request` / sendBeacon listeners
(`cta_tracking_engine.py`, gated on `_is_aep_url`), aborting them, so genuine click / CTA / dropdown
beacons were never counted -> intermittent false-negative FAILs (qualcomm `dropdown_menu_tracking`
FAIL while the Adobe run and the oracle both showed it tracked).
"""

import pytest

from services.cta_tracking_engine import _has_web_interaction_in_payload as has_wi


def test_no_web_interaction_returns_false_without_raising():
    # Page-view-only beacon — the most common payload; previously raised ValueError.
    body = '{"events":[{"xdm":{"eventType":"web.webpagedetails.pageViews"}}]}'
    assert has_wi(body) == (False, None, None)


def test_empty_web_interaction_returns_false_without_raising():
    # webInteraction present but carries neither name nor URL (e.g. only linkClicks value).
    body = '{"events":[{"xdm":{"web":{"webInteraction":{"linkClicks":{"value":1}}}}}]}'
    assert has_wi(body) == (False, None, None)


def test_web_interaction_with_name_and_url_is_detected():
    body = '{"events":[{"xdm":{"web":{"webInteraction":{"name":"Menu","URL":"https://x/y"}}}}]}'
    assert has_wi(body) == (True, "Menu", "https://x/y")


def test_click_after_pageview_in_same_batch_is_found_not_dropped():
    # The exact false-negative shape: a non-click event precedes the click in the SAME batch. The
    # old code crashed on the first (page-view) event before it could ever reach the click event.
    body = (
        '{"events":['
        '{"xdm":{"eventType":"web.webpagedetails.pageViews"}},'
        '{"xdm":{"web":{"webInteraction":{"name":"Buy"}}}}]}'
    )
    assert has_wi(body) == (True, "Buy", None)


def test_top_level_xdm_without_web_interaction_does_not_raise():
    body = '{"xdm":{"eventType":"web.webpagedetails.pageViews"}}'
    assert has_wi(body) == (False, None, None)


@pytest.mark.parametrize("body", ["", "not json", "[]", "{}", '{"events":[]}'])
def test_malformed_or_empty_inputs_are_safe(body):
    assert has_wi(body) == (False, None, None)
