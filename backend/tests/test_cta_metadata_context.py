"""CTA section heading metadata for audit UI."""

from services.cta_tracking_engine import (
    build_cta_metadata_evidence,
    merge_cta_element_metadata,
    prepend_cta_metadata_evidence,
)


def test_build_cta_metadata_evidence_includes_section_and_label():
    lines = build_cta_metadata_evidence(
        label="Shop Women's",
        section_heading="WHAT'S NEW",
        placement_label="Hero",
    )
    assert lines == [
        'Placement: "Hero"',
        'Section: "WHAT\'S NEW"',
        'CTA: "Shop Women\'s"',
    ]


def test_merge_cta_element_metadata_preserves_existing_fields():
    merged = merge_cta_element_metadata(
        {"discovery_id": "cta-1"},
        label="Sign In",
        section_heading="Header",
        placement_id="header",
    )
    assert merged["discovery_id"] == "cta-1"
    assert merged["control_label"] == "Sign In"
    assert merged["section_heading"] == "Header"
    assert merged["nearest_heading"] == "Header"
    assert merged["placement_id"] == "header"


def test_prepend_cta_metadata_evidence():
    evidence = prepend_cta_metadata_evidence(
        ["requested_url=https://example.com/"],
        label="What's New",
        section_heading="Hero Banner",
        placement_label="Hero",
    )
    assert evidence[0] == 'Placement: "Hero"'
    assert evidence[1] == 'Section: "Hero Banner"'
    assert evidence[2] == 'CTA: "What\'s New"'
    assert evidence[3] == "requested_url=https://example.com/"
