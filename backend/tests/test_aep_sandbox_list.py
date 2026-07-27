"""Unit tests for AEP sandbox list parser."""

from core.platform.aep_websdk.configure_client import parse_sandbox_list


def test_parse_sandbox_list_normalizes_rows():
    rows = parse_sandbox_list(
        {
            "sandboxes": [
                {"name": "prod", "title": "Production", "state": "active", "type": "production"},
                {"name": "xerago3", "title": "", "state": "active"},
                {"title": "dropped"},
            ]
        }
    )
    assert rows[0]["name"] == "prod"
    assert rows[0]["title"] == "Production"
    assert rows[1]["title"] == "xerago3"
    assert len(rows) == 2


def test_parse_sandbox_list_tolerates_garbage():
    assert parse_sandbox_list(None) == []
    assert parse_sandbox_list({}) == []
