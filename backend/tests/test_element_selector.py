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
