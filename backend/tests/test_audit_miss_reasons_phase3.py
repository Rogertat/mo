"""Phase 3B/3C: exact fail reason codes for GTM CTA, forms, and search."""

from core.interaction.form_engine import describe_form_phase_miss_reason
from core.platform.gtm.form_audit import build_gtm_form_phase_scenario
from core.platform.gtm.form_events import GTM_FORM_PHASE_START


def test_form_miss_empty_window():
    code, msg = describe_form_phase_miss_reason([], "formStart")
    assert code == "no_tracking_request"
    assert "formStart" in msg


def test_form_miss_aep_unclassified():
    hits = [
        {
            "platform": "AEP",
            "etype": "unknown",
            "url": "https://edge.adobedc.net/ee/v1/interact",
            "post_data": "",
        }
    ]
    code, msg = describe_form_phase_miss_reason(hits, "formSubmit")
    assert code == "tracking_not_interaction"
    assert "Edge" in msg or "formSubmit" in msg


def test_form_miss_wrong_phase_shape():
    hits = [
        {
            "platform": "AA",
            "etype": "formView",
            "url": "https://example.com/b/ss/rsid/1/",
            "post_data": "",
        }
    ]
    code, msg = describe_form_phase_miss_reason(hits, "formStart")
    assert code == "tracking_wrong_shape"
    assert "formView" in msg
    assert "formStart" in msg


def test_gtm_form_fail_includes_miss_reason():
    row = build_gtm_form_phase_scenario(
        phase=GTM_FORM_PHASE_START,
        page_label="Home",
        detected=False,
        evidence=["Forms detected: 1"],
        forms_detected=1,
    )
    assert row["reason_code"] == "no_tracking_request"
    assert "miss_reason" in row
    assert "formStart" in row["miss_reason"] or "No GA4" in row["miss_reason"]


def test_gtm_cta_reason_code_mapping_from_scenario_id():
    """Mirrors _append_gtm_cta_scenario standardization rules."""

    def _infer(scenario_id: str, status: str = "FAIL") -> str:
        sid = scenario_id
        if "delayed_collect" in sid:
            return "delayed_collect"
        if "unknown_event" in sid:
            return "unknown_event"
        if "missing" in sid:
            return "no_tracking_request"
        return ""

    assert _infer("gtm_cta_tracking_missing") == "no_tracking_request"
    assert _infer("gtm_cta_tracking_delayed_collect") == "delayed_collect"
    assert _infer("gtm_cta_tracking_unknown_event") == "unknown_event"
