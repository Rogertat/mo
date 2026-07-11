"""Tests for data layer path normalization used during Adobe deploy."""

from core.platform.gtm.deploy_catalog import _normalize_datalayer_path


def test_page_name_dimension_defaults_to_page_info_name():
    assert _normalize_datalayer_path(None, dimension_name="Page Name") == "pageInfo.name"


def test_page_name_dimension_maps_legacy_page_pagename():
    assert (
        _normalize_datalayer_path("page.pageName", dimension_name="Page Name")
        == "pageInfo.name"
    )
