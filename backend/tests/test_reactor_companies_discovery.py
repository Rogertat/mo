"""Unit tests for Reactor company discovery helpers."""

from core.platform.launch.configure_client import parse_reactor_companies


def test_parse_reactor_companies_normalizes_rows():
    rows = parse_reactor_companies(
        [
            {
                "id": "COabc",
                "attributes": {"name": "Xerago", "org_id": "65B229AE@AdobeOrg"},
            },
            {"id": "COdef", "attributes": {"name": "", "orgId": "65B229AE@AdobeOrg"}},
            {"attributes": {"name": "dropped"}},
        ]
    )
    assert len(rows) == 2
    by_id = {row["id"]: row for row in rows}
    assert by_id["COabc"] == {
        "id": "COabc",
        "name": "Xerago",
        "org_id": "65B229AE@AdobeOrg",
    }
    assert by_id["COdef"]["name"] == "COdef"


def test_parse_reactor_companies_tolerates_garbage():
    assert parse_reactor_companies(None) == []
    assert parse_reactor_companies("nope") == []
