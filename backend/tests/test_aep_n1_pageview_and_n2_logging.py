"""Regressions for BUG N1 (page-view detection) and BUG N2 (audit-logger encoding), 2026-07-01.

N1a — `_has_valid_page_view_in_xdm` now normalises the eventType (separator-stripped) so the plural
`web.webpagedetails.pageViews` (Adobe canonical), the singular `pageView`, and custom `page-view` /
`page_view` spellings (e.g. mlb.com) all count as a valid page view — not just the exact lowercase
plural. (The sendBeacon-recovery half of N1 needs a live browser and is covered by the live sweep.)

N2 — the audit logger's handlers now write UTF-8, so a log record containing non-cp1252 characters
(the ↵ / ⇆ glyphs Playwright puts in click-error strings) no longer raises UnicodeEncodeError on
Windows.
"""

import logging

from services.aep_websdk_audit_engine import AepWebSdkAuditEngine


def _pv_payload(event_type=None, value=None):
    xdm = {}
    if event_type is not None:
        xdm["eventType"] = event_type
    if value is not None:
        xdm.setdefault("web", {}).setdefault("webPageDetails", {})["pageViews"] = {"value": value}
    return {"events": [{"xdm": xdm}]}


# --- N1a: page-view eventType normalisation ---------------------------------------------------

def test_pageview_plural_standard_still_passes():
    found, _ = AepWebSdkAuditEngine._has_valid_page_view_in_xdm(
        _pv_payload("web.webpagedetails.pageViews")
    )
    assert found is True


def test_pageview_hyphen_and_underscore_now_pass():
    # mlb.com uses a custom `page-view` eventType; previously read FAIL.
    for et in ("page-view", "page_view", "PageView", "web.webpagedetails.pageView"):
        found, _ = AepWebSdkAuditEngine._has_valid_page_view_in_xdm(_pv_payload(et))
        assert found is True, f"expected {et!r} to count as a page view"


def test_pageviews_value_one_without_eventtype_passes():
    found, _ = AepWebSdkAuditEngine._has_valid_page_view_in_xdm(_pv_payload(value=1))
    assert found is True


def test_click_eventtype_is_not_a_pageview():
    # Regression guard: a real interaction must NOT be mistaken for a page view.
    for et in ("web.webinteraction.linkClicks", "commerce.productViews", "decisioning.propositionDisplay"):
        found, _ = AepWebSdkAuditEngine._has_valid_page_view_in_xdm(_pv_payload(et))
        assert found is False, f"{et!r} should not count as a page view"


def test_empty_or_malformed_payload_is_false():
    assert AepWebSdkAuditEngine._has_valid_page_view_in_xdm({})[0] is False
    assert AepWebSdkAuditEngine._has_valid_page_view_in_xdm({"events": []})[0] is False
    assert AepWebSdkAuditEngine._has_valid_page_view_in_xdm({"events": [{}]})[0] is False


# --- N2: audit-logger UTF-8 handlers ----------------------------------------------------------

def test_audit_logger_file_handler_is_utf8_and_writes_unicode():
    from services.audit_logger import AuditLogger

    lg = AuditLogger(audit_session_id="n2-utf8-test")
    file_handlers = [h for h in lg.logger.handlers if isinstance(h, logging.FileHandler)]
    assert file_handlers, "expected a FileHandler on the audit logger"
    fh = file_handlers[0]
    assert (fh.encoding or "").lower() == "utf-8", "file handler must be utf-8 (BUG N2)"

    msg = "AEP CTA click error: Locator.hover timeout ↵ ⇆"
    lg.info(msg)  # would raise UnicodeEncodeError under the cp1252 default on Windows
    for h in lg.logger.handlers:
        try:
            h.flush()
        except Exception:
            pass
    with open(fh.baseFilename, encoding="utf-8") as f:
        content = f.read()
    assert "↵" in content and "⇆" in content, "utf-8 file write should preserve the glyphs"
