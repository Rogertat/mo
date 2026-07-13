"""F2 — AEP blueprint contracts realigned with observed reality (fix plan F2).

Covers the audit-wizard rows "Authentication Interactions → Login / Signup / Password toggle /
OTP verification / Forgot password / Social login" (AEP contract becomes the click shape actually
observed live — web.webinteraction.linkClicks on the submit/toggle click) and
"Feedback Interactions → Loading indicators / Progress bars / Success messages / Error messages"
(observe-only probes lose their AEP click contract so the prescriptive probe falls back to the
legacy observed-tracking verdict). Ground truth: docs/aep-interaction-call-log/ (2026-07-12).
"""

import json

from core.contract.blueprint.catalog import extended_tracking_blueprint_rows
from core.contract.blueprint.defaults import (
    PLATFORM_ADOBE_LAUNCH,
    PLATFORM_AEP_WEBSDK,
    PLATFORM_GTM,
)
from core.contract.blueprint.models import TrackingBlueprint
from core.contract.comparator import build_observed_tracking, compare
from core.contract.generator import generate_contract_from_blueprint

AUTH_KEYS = ("login", "signup", "password_toggle", "otp_verification",
             "forgot_password", "social_login")
OBSERVE_ONLY_FEEDBACK_KEYS = ("loading_indicators", "progress_bars",
                              "success_messages", "error_messages")
CLICKING_FEEDBACK_KEYS = ("toast_notifications", "confirmation_dialogs")


class _Row:
    def __init__(self, data: dict):
        for key, value in data.items():
            setattr(self, key, value)


def _rows_by_key_platform():
    index = {}
    for row in extended_tracking_blueprint_rows():
        index.setdefault(row["interaction_filter_key"], {})[row["platform"]] = row
    return index


def test_auth_aep_rows_are_click_shaped():
    """Authentication Interactions: the AEP row expects linkClicks on a click — formStart
    never occurs in the wild (Phase-2 ground truth), so a formStart contract is unpassable."""
    index = _rows_by_key_platform()
    for key in AUTH_KEYS:
        row = index[key][PLATFORM_AEP_WEBSDK]
        assert row["datalayer_event_name"] == "web.webinteraction.linkClicks", key
        assert row["event_trigger_type"] == "click", key
        assert "name" in row["required_fields"], key


def test_auth_launch_gtm_rows_unchanged():
    """Only the AEP rows were re-shaped — Launch/GTM rows keep their own platform templates.
    Develop owns those shapes (and changes them), so this guards against AEP eventType
    LEAKAGE into the other platforms instead of pinning colleague-owned values."""
    index = _rows_by_key_platform()
    for key in AUTH_KEYS:
        launch_event = str(index[key][PLATFORM_ADOBE_LAUNCH]["datalayer_event_name"] or "")
        assert not launch_event.startswith("web.webinteraction"), key
        assert PLATFORM_GTM in index[key], key


def test_observe_only_feedback_keys_have_no_aep_row():
    """Feedback Interactions (observe-only rows): no AEP contract → prescriptive probe falls
    back to the legacy observed-tracking verdict instead of false-FAILing a click contract."""
    index = _rows_by_key_platform()
    for key in OBSERVE_ONLY_FEEDBACK_KEYS:
        assert PLATFORM_AEP_WEBSDK not in index[key], key
        assert PLATFORM_GTM in index[key], key  # other platforms untouched


def test_clicking_feedback_keys_keep_aep_row():
    """Feedback Interactions → Toast notifications / Confirmation dialogs really click,
    so they keep the click-shaped AEP contract."""
    index = _rows_by_key_platform()
    for key in CLICKING_FEEDBACK_KEYS:
        row = index[key][PLATFORM_AEP_WEBSDK]
        assert row["datalayer_event_name"] == "web.webinteraction.linkClicks", key


def test_login_contract_passes_on_captured_luma_payload():
    """Authentication Interactions → Login: the exact payload captured live on Luma
    (docs/aep-interaction-call-log/12-authentication-interactions/login.md) must PASS."""
    index = _rows_by_key_platform()
    blueprint = TrackingBlueprint.from_row(_Row(index["login"][PLATFORM_AEP_WEBSDK]))
    contract = generate_contract_from_blueprint(blueprint, {"text": "SIGN IN"})
    observed = build_observed_tracking(
        beacons=[{
            "url": "https://adobedc.demdex.net/ee/v1/interact?configId=test",
            "post_data": json.dumps({"events": [{"xdm": {
                "eventType": "web.webinteraction.linkClicks",
                "web": {"webInteraction": {"name": "SIGN IN", "region": "loginForm",
                                           "type": "other", "linkClicks": {"value": 1}}},
            }}]}),
        }]
    )
    result = compare(contract, observed)
    assert result.status == "PASS", (result.gap_code, result.gap_details)


def test_login_contract_fails_without_tracking():
    index = _rows_by_key_platform()
    blueprint = TrackingBlueprint.from_row(_Row(index["login"][PLATFORM_AEP_WEBSDK]))
    contract = generate_contract_from_blueprint(blueprint, {"text": "SIGN IN"})
    result = compare(contract, build_observed_tracking())
    assert result.status == "FAIL"
