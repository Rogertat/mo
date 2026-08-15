"""Fix 1 — the Edge Network 'delivery receipt' classifier (pure, no browser).

Shapes mirror what was observed live (read-only, 2026-07-01) on mlb.com / usbank.com:
a /ee/.../interact 200 whose ``handle`` carries ``identity:result`` (+ locationHint/state).
"""

from __future__ import annotations

import json

from core.platform.aep_websdk.edge_response import (
    ACCEPTED,
    REJECTED,
    UNKNOWN,
    classify_edge_response,
    identity_result_present,
    response_errors,
    summarize_edge_responses,
)

# A healthy live-shaped interact reply.
_ACCEPTED_BODY = {
    "requestId": "abc",
    "handle": [
        {"type": "identity:result", "payload": [{"id": "123", "namespace": {"code": "ECID"}}]},
        {"type": "locationHint:result", "payload": [{"scope": "EdgeNetwork"}]},
        {"type": "state:store", "payload": [{"key": "kndctr_x", "value": "y"}]},
    ],
}


def test_accepted_with_identity_from_live_shape():
    v = classify_edge_response(200, _ACCEPTED_BODY)
    assert v.verdict == ACCEPTED
    assert v.identity_confirmed is True
    assert v.accepted is True and v.rejected is False
    assert v.status == 200


def test_accepted_when_body_is_json_string_or_bytes():
    as_str = classify_edge_response(200, json.dumps(_ACCEPTED_BODY))
    as_bytes = classify_edge_response(200, json.dumps(_ACCEPTED_BODY).encode("utf-8"))
    assert as_str.verdict == ACCEPTED and as_str.identity_confirmed
    assert as_bytes.verdict == ACCEPTED and as_bytes.identity_confirmed


def test_accepted_without_identity_still_accepted_but_flag_false():
    body = {"handle": [{"type": "state:store", "payload": []}]}
    v = classify_edge_response(200, body)
    assert v.verdict == ACCEPTED
    assert v.identity_confirmed is False
    assert v.reason == "accepted_no_identity"


def test_http_error_status_is_rejected():
    for status in (400, 403, 422, 500, 503):
        v = classify_edge_response(status, None)
        assert v.verdict == REJECTED, status
        assert v.reason == f"http_{status}"


def test_error_status_wins_even_with_a_body():
    v = classify_edge_response(500, _ACCEPTED_BODY)
    assert v.verdict == REJECTED
    assert v.identity_confirmed is False


def test_edge_errors_array_is_rejected_even_on_200():
    body = {"errors": [{"code": "EXEG-0503-422", "title": "Datastream not found"}]}
    v = classify_edge_response(200, body)
    assert v.verdict == REJECTED
    assert v.reason == "edge_errors"


def test_warnings_alone_do_not_reject():
    body = {"warnings": [{"code": "x", "title": "minor"}], "handle": [
        {"type": "identity:result", "payload": []}]}
    v = classify_edge_response(200, body)
    assert v.verdict == ACCEPTED  # warnings are not errors
    assert v.identity_confirmed is True


def test_no_body_is_unknown_never_rejected():
    # sendBeacon /collect 204 (fire-and-forget) — the design rule: unreadable != failure.
    assert classify_edge_response(204, None).verdict == UNKNOWN
    assert classify_edge_response(200, "").verdict == UNKNOWN
    assert classify_edge_response(None, None).verdict == UNKNOWN


def test_unparseable_body_is_unknown():
    assert classify_edge_response(200, "<html>not json</html>").verdict == UNKNOWN


def test_identity_and_errors_helpers():
    assert identity_result_present(_ACCEPTED_BODY) is True
    assert identity_result_present({"handle": []}) is False
    assert identity_result_present(None) is False
    assert response_errors({"errors": [1]}) == [1]
    assert response_errors({"warnings": [1]}) == []
    assert response_errors(None) == []


def test_summarize_folds_multiple_responses():
    responses = [
        {"status": 200, "body": _ACCEPTED_BODY},
        {"status": 204, "body": None},
    ]
    s = summarize_edge_responses(responses)
    assert s == {"seen": True, "any_rejected": False, "any_accepted": True, "identity_confirmed": True}


def test_summarize_flags_a_rejection():
    responses = [
        {"status": 403, "body": None},
        {"status": 200, "body": {"handle": []}},
    ]
    s = summarize_edge_responses(responses)
    assert s["seen"] is True
    assert s["any_rejected"] is True
    assert s["any_accepted"] is True  # the 200 with no identity is still accepted
    assert s["identity_confirmed"] is False


def test_summarize_empty_is_all_false():
    s = summarize_edge_responses([])
    assert s == {"seen": False, "any_rejected": False, "any_accepted": False, "identity_confirmed": False}
