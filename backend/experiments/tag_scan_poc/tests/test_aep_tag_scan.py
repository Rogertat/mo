"""Unit tests for AEP/Launch Tag Scan Phase-9-aligned demo."""

from __future__ import annotations

import unittest
from pathlib import Path

from tag_scan.adobe_parser import parse_adobe_container
from tag_scan.property_metadata import extract_property_metadata
from tag_scan.coverage import (
    build_ledger_from_parse,
    evaluate_tag_scan_completeness,
    summarize_coverage,
)
from tag_scan.evidence import correlate_evidence
from tag_scan.inventory import build_interaction_inventory, inventory_counts
from tag_scan.service import run_tag_scan

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "fixtures" / "launch-EN9f3a2c1b-production.min.js"

AEP_EMPTY_RULES = r"""
window._satellite={buildInfo:{turbineVersion:"29.1.0"}};
var dataElements={"AEP Heal - Filter XDM":{modulePath:"adobe-alloy/dist/lib/dataElements/xdmObject/index.js",settings:{data:{web:{webInteraction:{name:"%Click%",linkClicks:{value:1}}},eventType:"web.webinteraction.linkClicks"}}},"Click":{modulePath:"core/src/lib/dataElements/custom-code.js",settings:{source:function(){return "x"}}}};
var extensions={"adobe-alloy":{displayName:"Adobe Experience Platform Web SDK",settings:{instances:[{name:"alloy",edgeConfigId:"84b5df58-50e8-4519-aec9-f875b2a0d6e5",clickCollectionEnabled:!1}]}}};
var rules=[];
var org="71A2F92C57DB73627F000101@AdobeOrg";
"""


class ParserTests(unittest.TestCase):
    def test_fixture_recovers_property_name_and_domains(self) -> None:
        body = FIXTURE.read_text(encoding="utf-8")
        pm = extract_property_metadata(body)
        self.assertEqual(pm.property_name, "Xerago - Web Property 4")
        self.assertIn("xerabank.example.com", pm.domains)
        self.assertIn("demo.xerago.com", pm.domains)
        self.assertEqual(pm.company_org_id, "ABCD1234EFGH5678IJKL9012@AdobeOrg")
        self.assertEqual(pm.confidence, "high")

    def test_fixture_recovers_aep_rules_and_xdm(self) -> None:
        body = FIXTURE.read_text(encoding="utf-8")
        result = parse_adobe_container(body)
        self.assertEqual(result.platform_guess, "aep_websdk")
        self.assertTrue(result.has_alloy_markers)
        self.assertGreaterEqual(len(result.rule_details), 3)
        self.assertTrue(any(d.is_xdm for d in result.data_element_details))
        self.assertTrue(result.datastream_ids)
        ets = {e.value for e in result.event_types}
        self.assertIn("web.webinteraction.linkClicks", ets)
        self.assertIsNotNone(result.alloy_config)
        self.assertTrue(result.alloy_config.click_collection_enabled)

    def test_empty_rules_still_recovers_alloy_and_xdm(self) -> None:
        result = parse_adobe_container(AEP_EMPTY_RULES)
        self.assertEqual(result.platform_guess, "aep_websdk")
        self.assertEqual(result.rule_details, [])
        self.assertTrue(result.datastream_ids)
        self.assertFalse(result.alloy_config.click_collection_enabled)
        self.assertTrue(any("linkClicks" in e.value for e in result.event_types))


class InventoryEvidenceTests(unittest.TestCase):
    def test_inventory_includes_alloy_and_xdm(self) -> None:
        parse = parse_adobe_container(AEP_EMPTY_RULES)
        interactions = build_interaction_inventory(parse)
        types = {i.interaction_type for i in interactions}
        self.assertIn("alloy_auto_collection", types)
        self.assertIn("configured_xdm_template", types)
        click = next(i for i in interactions if i.interaction_id == "alloy:click_collection")
        self.assertFalse(click.eligible)
        self.assertEqual(click.reason_code, "click_collection_disabled")
        evidence = correlate_evidence(parse, interactions)
        self.assertGreater(len(evidence.links), 0)
        kinds = {link.kind for link in evidence.links}
        self.assertIn("interaction_to_event_type", kinds)
        self.assertIn("interaction_to_datastream", kinds)

    def test_fixture_rule_interactions(self) -> None:
        parse = parse_adobe_container(FIXTURE.read_text(encoding="utf-8"))
        interactions = build_interaction_inventory(parse)
        self.assertGreaterEqual(len(interactions), 4)
        stats = inventory_counts(interactions)
        self.assertGreaterEqual(stats["eligible"], 3)


class CoverageGateTests(unittest.TestCase):
    def test_complete_for_aep_empty_rules(self) -> None:
        parse = parse_adobe_container(AEP_EMPTY_RULES)
        interactions = build_interaction_inventory(parse)
        evidence = correlate_evidence(parse, interactions)
        ledger = build_ledger_from_parse(parse)
        for interaction in interactions:
            from tag_scan.coverage.schemas import LedgerItem

            ledger.record(
                LedgerItem(
                    item_id=interaction.interaction_id,
                    item_type="interaction",
                    label=interaction.subtype,
                    disposition=interaction.disposition,
                    confidence=interaction.confidence,
                    evidence_ids=list(interaction.evidence_ids),
                )
            )
        stats = inventory_counts(interactions)
        coverage = summarize_coverage(
            ledger,
            parse,
            interactions_discovered=stats["discovered"],
            interactions_eligible=stats["eligible"],
            interactions_skipped=stats["skipped"],
            interactions_ambiguous=stats["ambiguous"],
            interactions_unsupported=stats["unsupported"],
            evidence_links=len(evidence.links),
        )
        result = evaluate_tag_scan_completeness(
            container_found=True,
            parse_fatal=False,
            ledger=ledger,
            coverage=coverage,
            validation_ok=True,
        )
        self.assertEqual(result.status, "complete")


class ServiceTests(unittest.TestCase):
    def test_fixture_end_to_end(self) -> None:
        report = run_tag_scan(str(FIXTURE), follow_splits=False)
        self.assertIn(report.status, {"complete", "partial"})
        self.assertTrue(report.summary.get("has_aep_websdk_signals"))
        self.assertGreaterEqual(len(report.interactions), 4)
        self.assertIsNotNone(report.coverage_summary)
        self.assertIsNotNone(report.completeness)
        self.assertIsNotNone(report.property_info)
        self.assertEqual(
            report.property_info.get("property_name"),
            "Xerago - Web Property 4",
        )
        self.assertGreaterEqual(len(report.property_info.get("domains") or []), 1)


if __name__ == "__main__":
    unittest.main()
