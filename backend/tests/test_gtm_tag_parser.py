"""Unit tests for GTM Tag Scan parser."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.audit.tag_scan.gtm_parser import parse_gtm_container

FIXTURE = (
    Path(__file__).resolve().parent / "fixtures" / "tag_scan" / "gtm-GTM-DEMO123.js"
)
GTM_URL = "https://www.googletagmanager.com/gtm.js?id=GTM-DEMO123"

DRIFT_SNIPPET = """
(function(){window.google_tag_manager=window.google_tag_manager||{};})();
"""


class TestGtmParser:
    def test_fixture_recovers_tags_triggers_and_variables(self):
        body = FIXTURE.read_text(encoding="utf-8")
        result = parse_gtm_container(body, artifact_url=GTM_URL)
        assert result.container_id == "GTM-DEMO123"
        assert len(result.tag_details) == 3
        assert len(result.trigger_details) == 2
        assert len(result.variable_details) == 2
        assert result.parse_status in {"complete", "partial"}
        assert result.counts["tags"] == 3

    def test_page_load_tag_is_recovered(self):
        body = FIXTURE.read_text(encoding="utf-8")
        result = parse_gtm_container(body, artifact_url=GTM_URL)
        page_tags = [tag for tag in result.tag_details if tag.is_page_view]
        assert page_tags
        assert page_tags[0].event_name == "pageLoad"

    def test_opaque_html_tag_is_ambiguous(self):
        body = FIXTURE.read_text(encoding="utf-8")
        result = parse_gtm_container(body, artifact_url=GTM_URL)
        opaque = next(tag for tag in result.tag_details if tag.function == "__html")
        assert opaque.disposition == "ambiguous"
        assert opaque.has_custom_code is True

    def test_empty_body_is_failed(self):
        result = parse_gtm_container("")
        assert result.parse_status == "failed"
        assert "empty_gtm_container_body" in result.warnings

    def test_format_drift_is_partial_not_success(self):
        result = parse_gtm_container(DRIFT_SNIPPET, artifact_url=GTM_URL)
        assert result.parse_status in {"partial", "failed"}
        assert result.parse_status != "complete"
        assert any("drift" in warning for warning in result.warnings)

    def test_limitations_state_configuration_only(self):
        result = parse_gtm_container(FIXTURE.read_text(encoding="utf-8"), artifact_url=GTM_URL)
        joined = " ".join(result.limitations).lower()
        assert "configuration assessment" in joined
        assert "runtime" in joined
