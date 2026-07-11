"""Tests for payload path resolver."""

from core.contract.payload_path_resolver import (
    extract_leaf_paths,
    humanize_path_segment,
    infer_datalayer_root,
    paths_to_dimension_mappings,
)


def test_extract_leaf_paths_form_push():
    push = {"event": "formStart", "form": {"name": "Signup", "category": "Lead"}}
    paths = extract_leaf_paths(push)
    assert paths == ["form.category", "form.name"]


def test_paths_to_dimension_mappings():
    mappings = paths_to_dimension_mappings(["form.name", "form.category"])
    assert len(mappings) == 2
    assert mappings[0]["data_layer_path"] == "form.name"
    assert mappings[0]["name"] == "Name"


def test_humanize_camel_case():
    assert humanize_path_segment("eventLabel") == "Event Label"
