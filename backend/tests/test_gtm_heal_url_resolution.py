"""Release 5C — GTM heal URL resolution precedence."""

from __future__ import annotations

from core.heal.gtm.heal_url import resolve_gtm_heal_url

ROOT = "https://example.com/"
SUBPAGE = "https://example.com/products/widget"


def test_subpage_source_url_beats_scoped_project_root():
    url = resolve_gtm_heal_url(
        {
            "heal_rows": [{"source_url": SUBPAGE}],
            "row_keys": [f"{SUBPAGE}::Interaction Tracking Audit::cta_click::0"],
        },
        {"project_domain_url": ROOT},
    )
    assert url == SUBPAGE


def test_explicit_heal_url_beats_row_and_scoped():
    url = resolve_gtm_heal_url(
        {"heal_url": SUBPAGE, "heal_rows": [{"source_url": "https://example.com/other"}]},
        {"project_domain_url": ROOT},
    )
    assert url == SUBPAGE


def test_scoped_project_root_only_when_no_row_url():
    url = resolve_gtm_heal_url({}, {"project_domain_url": ROOT})
    assert url == ROOT
