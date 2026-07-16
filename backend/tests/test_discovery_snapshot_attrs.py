"""Phase 3 discovery attribute normalization tests."""

from core.interaction.discovery.snapshot_attrs import (
    MAX_DATA_ATTRS,
    merge_attrs_into_element,
    normalize_element_attrs,
)


def test_normalize_element_attrs_prefers_tracking_keys():
    attrs = normalize_element_attrs(
        {
            "id": "cta-1",
            "data_attrs": {
                "data-foo": "x",
                "data-tracking": "shop",
                "data-testid": "btn-shop",
                "data-other": "y",
            },
        }
    )
    assert attrs["id"] == "cta-1"
    assert list(attrs["data_attrs"].keys())[0] == "data-testid"
    assert attrs["data_attrs"]["data-tracking"] == "shop"
    assert "data-foo" in attrs["data_attrs"]


def test_normalize_element_attrs_caps_count_and_value_length():
    bloated = {f"data-x{i}": "v" for i in range(20)}
    bloated["data-long"] = "y" * 200
    attrs = normalize_element_attrs({"data_attrs": bloated})
    assert len(attrs["data_attrs"]) <= MAX_DATA_ATTRS
    assert "data-long" not in attrs["data_attrs"]


def test_merge_attrs_into_element_drops_empty():
    merged = merge_attrs_into_element({"tag": "a", "id": "", "data_attrs": {}})
    assert merged["tag"] == "a"
    assert "id" not in merged or not merged.get("id")
    assert "data_attrs" not in merged or not merged.get("data_attrs")


def test_merge_attrs_into_element_keeps_valid():
    merged = merge_attrs_into_element(
        {
            "tag": "button",
            "id": "submit",
            "data_attrs": {"data-qa": "form-submit"},
        }
    )
    assert merged["id"] == "submit"
    assert merged["data_attrs"]["data-qa"] == "form-submit"
