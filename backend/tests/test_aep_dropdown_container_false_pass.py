"""Selection Interactions → Dropdown menus: never probe the menu CONTAINER.

Live-found defect (interactions bench, 2026-07-12): DROPDOWN_SELECTOR matches [role='menu'],
so the probe clicked a <ul role="menu"> whose center landed on a menu-item <a>. alloy's
automatic link collection tracked that anchor, and the probe reported dropdown tracking as
PASS on a container with ZERO deployed rules — a false positive. Only the trigger (toggle
button / select / combobox) is a dropdown control.
"""

from core.interaction.probes.dropdown_probe import _CONTAINER_TAGS, DROPDOWN_SELECTOR


def test_menu_container_tags_are_skipped():
    for tag in ("ul", "ol", "menu", "nav", "dl"):
        assert tag in _CONTAINER_TAGS


def test_real_dropdown_controls_are_not_skipped():
    for tag in ("button", "select", "div", "a", "input"):
        assert tag not in _CONTAINER_TAGS


def test_selector_still_targets_triggers():
    """The selector keeps its trigger matches — only container TAGS are filtered at probe time."""
    for fragment in ("select", "[role='combobox']", "[aria-haspopup='true']",
                     ".nav-dropdown-toggle"):
        assert fragment in DROPDOWN_SELECTOR


def test_selector_does_not_match_nav_dropdown_wrappers():
    """Broad ``nav-dropdown`` class substring matched wrappers AND toggles → duplicate rows."""
    assert "[class*='nav-dropdown']" not in DROPDOWN_SELECTOR
    assert "[role='menu']" not in DROPDOWN_SELECTOR
    assert "[role='listbox']" not in DROPDOWN_SELECTOR


def test_container_roles_are_skipped():
    from core.interaction.probes.dropdown_probe import _CONTAINER_ROLES

    for role in ("menu", "listbox", "menubar"):
        assert role in _CONTAINER_ROLES
