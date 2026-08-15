"""API tests for Send Beacon preview endpoint."""

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from middleware.jwt_auth import create_access_token
from main import app
from models import UserDB


@pytest.fixture
def api_client():
    from database import get_db
    from middleware.jwt_auth import get_current_user

    test_user = UserDB(id=1, email="preview@test.com", name="Preview User", role="admin")

    def _override_user():
        return test_user

    def _override_db():
        yield Mock()

    app.dependency_overrides[get_current_user] = _override_user
    app.dependency_overrides[get_db] = _override_db
    with TestClient(app, base_url="http://testserver") as client:
        yield client
    app.dependency_overrides.clear()


def test_send_beacon_preview_returns_full_component_chain(api_client: TestClient):
    token = create_access_token(sub="1")
    payload = {
        "project_data": {
            "goals": [
                {
                    "goal_name": "Conversion",
                    "kpi_categories": [
                        {
                            "kpi_category_name": "CTA",
                            "kpis": [
                                {
                                    "kpi_name": "CTA KPI",
                                    "metrics": [
                                        {
                                            "metric_name": "CTA Click",
                                            "events": [
                                                {
                                                    "event_name": "event5",
                                                    "event_id": "event5",
                                                    "datalayer_event_name": "ctaClick",
                                                    "event_trigger_type": "Click",
                                                }
                                            ],
                                        }
                                    ],
                                    "dimensions": [
                                        {
                                            "dimension_name": "Button Label",
                                            "evars": [
                                                {
                                                    "evar_name": "eVar10",
                                                    "data_layer_path": ["cta", "label"],
                                                }
                                            ],
                                        }
                                    ],
                                }
                            ],
                        }
                    ],
                }
            ]
        },
        "scenario_ids": ["button_tracking_summary"],
        "issue_types": ["Button / CTA"],
        "deploy_all_goals": True,
    }
    response = api_client.post(
        "/api/autotag/adobe/heal/send-beacon-preview",
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ready"] is True
    assert data["send_beacon_plan"]["send_beacon_actions_planned"] == 1
    rule = data["rules"][0]
    delegate_ids = [c["delegate_descriptor_id"] for c in rule["components"]]
    assert "adobe-analytics::actions::send-beacon" in delegate_ids
    send_beacon = next(
        c
        for c in rule["components"]
        if c["delegate_descriptor_id"] == "adobe-analytics::actions::send-beacon"
    )
    assert send_beacon["settings"] == {
        "type": "link",
        "linkName": "CTA Click",
        "linkType": "o",
    }
