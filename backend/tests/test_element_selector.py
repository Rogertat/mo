"""Phase 1 (per-bulb addresses): the selector-capture wrapper must never break an audit.

The in-page ladder itself is DOM-validated separately (headless run, 2026-07-05: id /
data-testid / three identical "Read More" links disambiguated by href / class / positional
— all unique). These tests pin the Python wrapper's contract: normalized shape on success,
{} on every failure mode, output capped.
"""
import pytest

from core.interaction.element_selector import _MAX_SELECTOR_LEN, build_element_selector


class _Handle:
    def __init__(self, result=None, raises=None):
        self._result = result
        self._raises = raises

    async def evaluate(self, _js):
        if self._raises:
            raise self._raises
        return self._result


async def test_normalizes_a_good_result():
    handle = _Handle({"selector": "  #signup ", "source": "id", "unique": True})
    assert await build_element_selector(handle) == {
        "selector": "#signup",
        "source": "id",
        "unique": True,
    }


async def test_position_result_keeps_unique_flag_false():
    handle = _Handle({"selector": "body > div > button", "source": "position", "unique": False})
    result = await build_element_selector(handle)
    assert result["source"] == "position"
    assert result["unique"] is False


@pytest.mark.parametrize(
    "bad",
    [None, "not-a-dict", 42, [], {"selector": ""}, {"selector": None}, {}],
)
async def test_empty_or_malformed_results_become_empty_dict(bad):
    assert await build_element_selector(_Handle(bad)) == {}


async def test_evaluate_failure_is_swallowed():
    # A detached handle (element navigated away) raises — must yield {}, never propagate.
    assert await build_element_selector(_Handle(raises=RuntimeError("detached"))) == {}


async def test_selector_length_is_capped():
    long_selector = "div" + (" > div" * 200)
    result = await build_element_selector(
        _Handle({"selector": long_selector, "source": "position", "unique": True})
    )
    assert len(result["selector"]) == _MAX_SELECTOR_LEN


def test_merge_live_selector_prefers_live_over_inventory():
    from core.interaction.element_selector import merge_live_selector_into_metadata

    meta = merge_live_selector_into_metadata(
        {"control_label": "Shop"},
        selector_info={
            "selector": 'a[href="/shop"]',
            "source": "href",
            "unique": True,
        },
        inventory_item={"element": {"selector": "a.btn"}},
    )
    assert meta["selector"] == 'a[href="/shop"]'
    assert meta["selector_source"] == "href"
    assert meta["selector_unique"] is True
    assert meta["control_label"] == "Shop"


def test_merge_live_selector_falls_back_to_inventory():
    from core.interaction.element_selector import merge_live_selector_into_metadata

    meta = merge_live_selector_into_metadata(
        {},
        selector_info={},
        inventory_item={"element": {"selector": "button.cta"}},
    )
    assert meta["selector"] == "button.cta"
    assert meta["selector_source"] == "inventory"
    assert "selector_unique" not in meta


def test_merge_live_selector_preserves_scenario_unique_flag():
    from core.interaction.element_selector import merge_live_selector_into_metadata

    meta = merge_live_selector_into_metadata(
        {"selector": "a.old"},
        selector_info={
            "selector": "#cta-1",
            "source": "id",
            "unique": True,
        },
    )
    assert meta["selector"] == "#cta-1"
    assert meta["selector_unique"] is True


async def test_stamp_live_selector_on_element():
    from core.interaction.element_selector import stamp_live_selector_on_element

    stamped = await stamp_live_selector_on_element(
        _Handle({"selector": "#nav-menu", "source": "id", "unique": True}),
        {"text": "Menu", "control_label": "Menu"},
    )
    assert stamped["selector"] == "#nav-menu"
    assert stamped["selector_source"] == "id"
    assert stamped["selector_unique"] is True
    assert stamped["control_label"] == "Menu"


async def test_stamp_live_selector_preserves_base_on_failure():
    from core.interaction.element_selector import stamp_live_selector_on_element

    stamped = await stamp_live_selector_on_element(
        _Handle(raises=RuntimeError("detached")),
        {"text": "X", "selector": "button.old"},
    )
    assert stamped["text"] == "X"
    assert stamped["selector"] == "button.old"
    assert "selector_unique" not in stamped


async def test_stamp_live_selector_includes_id_and_data_attrs():
    """Phase 3: live stamp also captures id / capped data_attrs."""
    from core.interaction.element_selector import stamp_live_selector_on_element

    class _AttrHandle:
        def __init__(self):
            self.calls = 0

        async def evaluate(self, _js):
            self.calls += 1
            if self.calls == 1:
                # build_element_selector
                return {"selector": "#hero-cta", "source": "id", "unique": True}
            # attrs helper
            return {
                "id": "hero-cta",
                "data_attrs": {"data-tracking": "hero"},
            }

    stamped = await stamp_live_selector_on_element(
        _AttrHandle(),
        {"control_label": "Shop"},
    )
    assert stamped["selector"] == "#hero-cta"
    assert stamped["selector_unique"] is True
    assert stamped["id"] == "hero-cta"
    assert stamped["data_attrs"]["data-tracking"] == "hero"


async def test_normalizes_landmark_result():
    handle = _Handle(
        {
            "selector": "footer a.logo-link",
            "source": "landmark",
            "unique": True,
        }
    )
    assert await build_element_selector(handle) == {
        "selector": "footer a.logo-link",
        "source": "landmark",
        "unique": True,
    }


def test_landmark_source_is_not_weak_for_heal():
    from core.heal.launch.core.launch_rule_scope import element_selector_is_weak

    assert (
        element_selector_is_weak(
            {
                "selector": "footer a.logo-link",
                "selector_source": "landmark",
                "selector_unique": True,
            }
        )
        is False
    )
    assert (
        element_selector_is_weak(
            {
                "selector": "main button.cta",
                "selector_source": "landmark",
                "selector_unique": True,
            }
        )
        is False
    )
    assert (
        element_selector_is_weak(
            {
                "selector": "body > footer > a",
                "selector_source": "position",
                "selector_unique": True,
            }
        )
        is True
    )


@pytest.mark.asyncio
async def test_landmark_ladder_disambiguates_shared_logo_and_body_cta():
    """In-page ladder: shared markup under header/footer/main becomes landmark-scoped."""
    playwright = pytest.importorskip("playwright.async_api")
    from core.interaction.element_selector import ELEMENT_SELECTOR_JS

    html = """
    <!doctype html><html><body>
      <header class="site-header" role="banner">
        <a href="index.html" class="logo-link" aria-label="Xera Bank — Home">Header</a>
        <button type="button" class="cta">Join</button>
      </header>
      <main>
        <section id="products">
          <button type="button" class="cta">Join</button>
        </section>
        <a href="index.html" class="logo-link" aria-label="Xera Bank — Home">Body logo</a>
      </main>
      <footer class="site-footer" role="contentinfo">
        <a href="index.html" class="logo-link" aria-label="Xera Bank — Home">Footer</a>
      </footer>
    </body></html>
    """
    async with playwright.async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(html)

            header_logo = await page.eval_on_selector(
                "header a.logo-link", ELEMENT_SELECTOR_JS
            )
            footer_logo = await page.eval_on_selector(
                "footer a.logo-link", ELEMENT_SELECTOR_JS
            )
            body_logo = await page.eval_on_selector(
                "main > a.logo-link", ELEMENT_SELECTOR_JS
            )
            header_btn = await page.eval_on_selector(
                "header button.cta", ELEMENT_SELECTOR_JS
            )
            main_btn = await page.eval_on_selector(
                "#products button.cta", ELEMENT_SELECTOR_JS
            )
        finally:
            await browser.close()

    assert header_logo["source"] == "landmark"
    assert header_logo["unique"] is True
    assert "header" in header_logo["selector"].lower() or "banner" in header_logo[
        "selector"
    ].lower()

    assert footer_logo["source"] == "landmark"
    assert footer_logo["unique"] is True
    assert "footer" in footer_logo["selector"].lower() or "contentinfo" in footer_logo[
        "selector"
    ].lower()

    assert body_logo["source"] == "landmark"
    assert body_logo["unique"] is True
    assert "main" in body_logo["selector"].lower()

    # Buttons also use the same ladder (not logo/button-only).
    assert header_btn["unique"] is True
    assert header_btn["source"] in {"landmark", "class"}
    assert main_btn["unique"] is True
    # Prefer section id scope when available.
    assert main_btn["source"] in {"landmark", "class"}
    if main_btn["source"] == "landmark":
        assert "#products" in main_btn["selector"] or "main" in main_btn["selector"]
