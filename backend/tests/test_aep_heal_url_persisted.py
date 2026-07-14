"""The AEP heal must persist the target page URL (WBS 5.1 — scheduled re-check).

Found live 2026-07-13: AepTriggerImplementationRequest had no ``heal_url`` field at all
(the Adobe Launch trigger always had one), so completion_details.heal_url came out empty
and EVERY scheduled re-check of an AEP heal recorded
``{"status": "unverifiable", "reason": "no target URL stored for this heal"}`` — the
re-check could fire but could never actually verify anything.

The context builder now takes the URL from the explicit field, falling back to a heal
row's source_url, then to the row key's own URL segment, so older clients still work.
"""

from controllers.autotag_controller import _build_aep_heal_context
from models.autotag_api_schemas import AepTriggerImplementationRequest

SITE = "https://xerabankaep.xerago.com/"
ROW_KEY = f"{SITE}::Interaction Tracking Audit::aep_button_click_tracking::0"


def _request(**overrides):
    payload = {
        "config_id": 61,
        "project_id": 396,
        "categories": ["Interaction Tracking Audit"],
        "scenario_ids": ["aep_button_click_tracking"],
        "row_keys": [ROW_KEY],
        **overrides,
    }
    return AepTriggerImplementationRequest(**payload)


def test_trigger_schema_accepts_heal_url():
    assert _request(heal_url=SITE).heal_url == SITE


def test_explicit_heal_url_lands_in_the_heal_context():
    ctx = _build_aep_heal_context(_request(heal_url=SITE), {}, None)
    assert ctx["url"] == SITE
    assert ctx["heal_url"] == SITE


def test_heal_url_falls_back_to_a_row_source_url():
    request = _request(
        heal_rows=[{"scenario_id": "aep_button_click_tracking", "source_url": SITE}]
    )
    ctx = _build_aep_heal_context(request, {}, None)
    assert ctx["url"] == SITE


def test_heal_url_falls_back_to_the_row_key_url_segment():
    # Oldest clients send neither heal_url nor source_url — the row key still carries it.
    ctx = _build_aep_heal_context(_request(), {}, None)
    assert ctx["url"] == SITE


def test_no_url_anywhere_leaves_the_context_url_free():
    request = _request(row_keys=["not-a-url::category::scenario::0"])
    ctx = _build_aep_heal_context(request, {}, None)
    assert "url" not in ctx
