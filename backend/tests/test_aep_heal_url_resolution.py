"""Release 5B — AEP heal URL resolution precedence."""

from __future__ import annotations

from core.heal.aep.heal_url import resolve_aep_heal_url

ROOT = "https://example.com/"
SUBPAGE = "https://example.com/products/widget"


def test_subpage_source_url_beats_project_root():
    url = resolve_aep_heal_url(
        {
            "heal_rows": [{"source_url": SUBPAGE}],
            "row_keys": [f"{SUBPAGE}::Interaction Tracking Audit::aep_button_click_tracking::0"],
        },
        {"project_domain_url": ROOT},
    )
    assert url == SUBPAGE


def test_explicit_heal_url_beats_row_and_project():
    url = resolve_aep_heal_url(
        {
            "heal_url": SUBPAGE,
            "heal_rows": [{"source_url": "https://example.com/other"}],
        },
        {"project_domain_url": ROOT},
    )
    assert url == SUBPAGE


def test_completion_heal_url_wins_over_context():
    url = resolve_aep_heal_url(
        {"heal_url": ROOT},
        {"project_domain_url": "https://ignored.example/"},
        completion={"heal_url": SUBPAGE},
    )
    assert url == SUBPAGE


def test_project_root_only_when_no_row_or_context_url():
    url = resolve_aep_heal_url({}, {"project_domain_url": ROOT})
    assert url == ROOT
