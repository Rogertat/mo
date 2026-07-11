import pytest

from core.platform.launch.trigger_types import (
    PAGELOAD_CANONICAL,
    beacon_type_for_canonical_trigger,
    beacon_type_for_trigger,
    canonicalize_trigger_type,
    is_pageload_trigger,
    normalize_goals_missing_event_trigger_types,
    validate_goals_event_trigger_types,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Pageload", PAGELOAD_CANONICAL),
        ("Page Load", PAGELOAD_CANONICAL),
        ("page-load", PAGELOAD_CANONICAL),
        ("PAGE_LOAD", PAGELOAD_CANONICAL),
        ("Click", "click"),
        ("Non-Page Load", "interaction"),
        ("non page load", "interaction"),
    ],
)
def test_canonicalize_trigger_type_accepts_explicit_aliases(raw, expected):
    assert canonicalize_trigger_type(raw) == expected


def test_canonicalize_trigger_type_rejects_missing_and_unknown():
    assert canonicalize_trigger_type(None) is None
    assert canonicalize_trigger_type("") is None
    assert canonicalize_trigger_type("   ") is None
    assert canonicalize_trigger_type("Unknown Trigger") is None


def test_beacon_type_mapping():
    assert beacon_type_for_trigger("Page Load") == "page"
    assert beacon_type_for_trigger("Click") == "link"
    assert beacon_type_for_trigger("Non-Page Load") == "link"
    assert beacon_type_for_canonical_trigger(PAGELOAD_CANONICAL) == "page"
    assert beacon_type_for_canonical_trigger("click") == "link"


def test_is_pageload_trigger():
    assert is_pageload_trigger("Page Load") is True
    assert is_pageload_trigger("Non-Page Load") is False


def test_validate_goals_event_trigger_types():
    goals = [
        {
            "goal_name": "G1",
            "kpi_categories": [
                {
                    "kpis": [
                        {
                            "kpi_name": "K1",
                            "metrics": [
                                {
                                    "metric_name": "CTA",
                                    "events": [
                                        {
                                            "event_name": "event5",
                                            "event_trigger_type": "Not A Real Trigger",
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
    error = validate_goals_event_trigger_types(goals)
    assert error is not None
    assert "event_trigger_type" in error


def test_normalize_internal_campaign_click_trigger():
    goals = [
        {
            "goal_name": "Engagement",
            "kpi_categories": [
                {
                    "kpis": [
                        {
                            "kpi_name": "CTR",
                            "metrics": [
                                {
                                    "metric_name": "Internal Campaign Click",
                                    "events": [
                                        {
                                            "event_name": "event20",
                                            "event_trigger_type": None,
                                            "datalayer_event_name": "internalcampaignClick",
                                        }
                                    ],
                                }
                            ],
                            "dimensions": [
                                {
                                    "evars": [
                                        {
                                            "data_layer_path": ["internalCampaign.category"],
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
    assert normalize_goals_missing_event_trigger_types(goals) == 1
    assert goals[0]["kpi_categories"][0]["kpis"][0]["metrics"][0]["events"][0][
        "event_trigger_type"
    ] == "Click"
    assert validate_goals_event_trigger_types(goals) is None
