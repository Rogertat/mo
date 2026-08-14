"""Tests for CTA placement labels."""

from core.interaction.cta_placement import cta_placement_display_label


def test_cta_placement_display_label_known_ids():
    assert cta_placement_display_label("hero_banner") == "Hero / Banner CTA"
    assert cta_placement_display_label("header_nav") == "Header CTA"
    assert cta_placement_display_label("card_listing") == "Card CTA"
    assert cta_placement_display_label("carousel") == "Carousel CTA"


def test_cta_placement_display_label_empty_defaults_body():
    assert cta_placement_display_label("") == "Body CTA"
    assert cta_placement_display_label("body") == "Body CTA"
