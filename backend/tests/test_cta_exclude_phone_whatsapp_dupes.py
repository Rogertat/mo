"""tel:/WhatsApp links must not also appear as CTA text_link rows."""

from core.interaction.cta_engine import specialized_exit_link_filter_key


def test_specialized_exit_link_filter_key_tel():
    assert specialized_exit_link_filter_key("tel:+9118001234567") == "click_phone"
    assert specialized_exit_link_filter_key("TEL:+1-800-555-1212") == "click_phone"


def test_specialized_exit_link_filter_key_whatsapp():
    assert specialized_exit_link_filter_key("https://wa.me/9118001234567") == "click_whatsapp"
    assert (
        specialized_exit_link_filter_key("https://api.whatsapp.com/send?phone=91")
        == "click_whatsapp"
    )
    assert specialized_exit_link_filter_key("whatsapp://send?phone=91") == "click_whatsapp"


def test_specialized_exit_link_filter_key_regular_links():
    assert specialized_exit_link_filter_key("https://example.com/about") == ""
    assert specialized_exit_link_filter_key("/blog-article.html") == ""
    assert specialized_exit_link_filter_key("mailto:hi@example.com") == ""
