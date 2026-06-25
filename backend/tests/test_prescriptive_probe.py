"""Tests for shared prescriptive probe helpers."""

from dataclasses import dataclass, field
from typing import Dict, List

from services.interaction_discovery.platform_utils import prescriptive_probe_context
from services.interaction_probes.prescriptive_probe import (
    enrich_cta_scenario_prescriptive,
    enrich_gtm_cta_scenario_prescriptive,
)
from services.tracking_contract_comparator import GAP_MISSING_TRACKING


@dataclass
class _WorkerStub:
    tracking_calls: int = 0
    link_beacons: List[Dict[str, str]] = field(default_factory=list)


def test_prescriptive_probe_context_launch():
    prescriptive, platform = prescriptive_probe_context("prescriptive", "launch")
    assert prescriptive is True
    assert platform == "adobe_launch"


def test_prescriptive_probe_context_gtm_enabled():
    prescriptive, platform = prescriptive_probe_context("prescriptive", "gtm")
    assert prescriptive is True
    assert platform == "gtm"


def test_enrich_cta_scenario_hero_banner_missing_tracking():
    scenario = {
        "scenario_id": "cta_interaction_1",
        "scenario_title": "Shop Now",
        "status": "FAIL",
        "category": "Button Click Tracking",
        "evidence": [
            'Section: "Hero banner"',
            'Placement: "homepage-hero"',
        ],
        "recommendation": "Implement button click tracking properly",
    }
    enriched = enrich_cta_scenario_prescriptive(
        scenario,
        worker_result=_WorkerStub(tracking_calls=0),
        platform="adobe_launch",
        link_beacons=[],
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["interaction_filter_key"] == "hero_banner"
    assert enriched["status"] == "FAIL"
    assert enriched["gap_code"] == GAP_MISSING_TRACKING
    assert enriched.get("expected_contract") is not None


def test_enrich_gtm_cta_scenario_missing_tracking():
    from services.tracking_contract_comparator import GAP_MISSING_TRACKING

    scenario = {
        "scenario_id": "gtm_cta_tracking_missing",
        "scenario_title": "GTM CTA tracking not configured",
        "status": "FAIL",
        "evidence": ['CTA "Shop Now" click produced no GA4 event'],
        "details": "missing",
        "recommendation": "Configure GTM",
    }
    enriched = enrich_gtm_cta_scenario_prescriptive(
        scenario,
        label="Shop Now",
        ga4_events=[],
        href="https://example.com/shop",
        platform="gtm",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["gap_code"] == GAP_MISSING_TRACKING
    assert enriched["interaction_filter_key"] == "cta"


def test_enrich_aep_cta_scenario_pass():
    from services.interaction_probes.prescriptive_probe import enrich_aep_cta_scenario_prescriptive

    post_data = (
        '{"events":[{"xdm":{"eventType":"web.webinteraction.linkClicks",'
        '"web":{"webInteraction":{"name":"Shop Now","URL":"https://example.com/shop"}}}}]}'
    )
    scenario = {
        "scenario_id": "aep_cta_1",
        "scenario_title": "AEP Button Click - Shop Now",
        "status": "PASS",
        "evidence": [],
    }
    enriched = enrich_aep_cta_scenario_prescriptive(
        scenario,
        label="Shop Now",
        aep_hits=[{"url": "https://edge.adobedc.net/ee/va6/v1/interact", "post_data": post_data}],
        platform="aep_websdk",
    )
    assert enriched["prescriptive_mode"] is True
    assert enriched["status"] == "PASS"
    assert enriched["interaction_filter_key"] == "cta"


def test_enrich_cta_scenario_defaults_to_cta_filter_key():
    scenario = {
        "scenario_id": "cta_interaction_2",
        "scenario_title": "Contact Us",
        "status": "PASS",
        "evidence": [],
    }
    enriched = enrich_cta_scenario_prescriptive(
        scenario,
        worker_result=_WorkerStub(tracking_calls=1),
        platform="adobe_launch",
        link_beacons=[
            {
                "url": (
                    "https://metrics.example.com/b/ss/rsid/1?"
                    "pe=lnk_o&pev2=Contact+Us&events=event10"
                ),
                "post_data": "",
            }
        ],
    )
    assert enriched["interaction_filter_key"] == "cta"
    assert enriched["prescriptive_mode"] is True
