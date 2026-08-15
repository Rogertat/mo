"""Unit tests for Launch Tag Scan Phase-9-aligned demo."""

from __future__ import annotations

import unittest
from pathlib import Path

from launch_tag_scan.coverage import (
    build_ledger_from_parse,
    evaluate_tag_scan_completeness,
    summarize_coverage,
)
from launch_tag_scan.evidence import correlate_evidence
from launch_tag_scan.inventory import build_interaction_inventory, inventory_counts
from launch_tag_scan.parser import parse_launch_container
from launch_tag_scan.property_metadata import extract_property_metadata
from launch_tag_scan.service import run_launch_tag_scan

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "fixtures" / "launch-ENDEMO123456-development.min.js"

MODERN_SNIPPET = r"""
window._satellite={buildInfo:{buildDate:"2026-07-27T17:12:07Z",turbineVersion:"29.1.0",minified:!0}};
var dataElements={"01|Global|PageName":{modulePath:"gcoe-adobe-client-data-layer/src/lib/dataElements/datalayerComputedState.js",settings:{path:"pageInfo.name"}},"Page Info - Title":{modulePath:"core/src/lib/dataElements/pageInfo.js",settings:{attribute:"title"}}};
var extensions={core:{displayName:"Core"},"adobe-analytics":{displayName:"Adobe Analytics"},"adobe-mcid":{displayName:"Experience Cloud ID Service"},"gcoe-adobe-client-data-layer":{displayName:"Adobe Client Data Layer"}};
var rules=[{id:"RLb3fe0c297ff34cf2943ac72f92d86312",name:"Page View Rule Using API",events:[{modulePath:"gcoe-adobe-client-data-layer/src/lib/events/datalayerPushListener.js",settings:{scope:"all",method:"specificEvent",eventKey:"pageLoad"},ruleOrder:50}],conditions:[],actions:[{modulePath:"adobe-analytics/src/lib/actions/setVariables.js",settings:{trackerProperties:{pageName:"%Page Info - Title%"}},timeout:2e3,delayNext:!0},{modulePath:"adobe-analytics/src/lib/actions/sendBeacon.js",settings:{type:"page"},timeout:2e3,delayNext:!0},{modulePath:"adobe-analytics/src/lib/actions/clearVariables.js",settings:{},timeout:2e3,delayNext:!0}]},{id:"RLe776b9b5583942658e2e2f390dafe96c",name:"01|Global|Page Load|Adobe Analytics|Page Load",events:[{modulePath:"gcoe-adobe-client-data-layer/src/lib/events/datalayerPushListener.js",settings:{scope:"all",method:"specificEvent",eventKey:"pageLoad"},ruleOrder:50}],conditions:[],actions:[{modulePath:"adobe-analytics/src/lib/actions/setVariables.js",settings:{trackerProperties:{eVars:[{name:"eVar1",type:"value",value:"%01|Global|PageName%"}],pageName:"%01|Global|PageName%"}},timeout:2e3,delayNext:!0}]}];
var org="71A2F92C57DB73627F000101@AdobeOrg";
"""


class ParserTests(unittest.TestCase):
    def test_modern_turbine_rules_and_des(self) -> None:
        result = parse_launch_container(MODERN_SNIPPET)
        self.assertGreaterEqual(len(result.rule_details), 2)
        names = {r.name for r in result.rule_details}
        self.assertIn("Page View Rule Using API", names)
        self.assertIn("01|Global|Page Load|Adobe Analytics|Page Load", names)
        de_names = {d.name for d in result.data_element_details}
        self.assertIn("Page Info - Title", de_names)
        self.assertIn("01|Global|PageName", de_names)
        # modulePath delegates recovered
        delegate_values = {d.value for d in result.delegates}
        self.assertTrue(any("datalayerPushListener" in v for v in delegate_values))
        self.assertTrue(any("sendBeacon" in v for v in delegate_values))
        # event keys surfaced
        event_values = {e.value for e in result.event_types}
        self.assertIn("pageLoad", event_values)

    def test_fixture_parse(self) -> None:
        body = FIXTURE.read_text(encoding="utf-8")
        result = parse_launch_container(body)
        self.assertGreaterEqual(len(result.rule_details), 4)
        self.assertGreaterEqual(len(result.data_element_details), 3)
        pm = result.property_metadata
        self.assertIsNotNone(pm)
        assert pm is not None
        self.assertEqual(pm.property_name, "Xerago - Web Property Demo")
        self.assertIn("xerabank.example.com", pm.domains)


class InventoryEvidenceTests(unittest.TestCase):
    def test_interaction_inventory_and_evidence(self) -> None:
        parse = parse_launch_container(MODERN_SNIPPET)
        interactions = build_interaction_inventory(parse)
        self.assertEqual(len(interactions), 2)
        self.assertTrue(all(i.subtype == "pageload" or i.subtype == "pageLoad" or i.event_key == "pageLoad" for i in interactions))
        stats = inventory_counts(interactions)
        self.assertEqual(stats["discovered"], 2)
        self.assertEqual(stats["eligible"], 2)

        evidence = correlate_evidence(parse, interactions)
        self.assertGreater(len(evidence.links), 0)
        kinds = {link.kind for link in evidence.links}
        self.assertIn("event_to_action", kinds)
        self.assertIn("action_to_data_element", kinds)
        self.assertTrue(all(i.evidence_ids for i in interactions))


class CoverageGateTests(unittest.TestCase):
    def test_complete_for_healthy_parse(self) -> None:
        parse = parse_launch_container(MODERN_SNIPPET)
        interactions = build_interaction_inventory(parse)
        evidence = correlate_evidence(parse, interactions)
        ledger = build_ledger_from_parse(parse)
        for interaction in interactions:
            from launch_tag_scan.coverage.schemas import LedgerItem

            ledger.record(
                LedgerItem(
                    item_id=interaction.interaction_id,
                    item_type="interaction",
                    label=interaction.rule_name,
                    disposition=interaction.disposition,
                    confidence=interaction.confidence,
                    evidence_ids=list(interaction.evidence_ids),
                )
            )
        stats = inventory_counts(interactions)
        coverage = summarize_coverage(
            ledger,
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

    def test_failed_without_container(self) -> None:
        parse = parse_launch_container("")
        ledger = build_ledger_from_parse(parse, container_ok=False)
        coverage = summarize_coverage(
            ledger, container_files_checked=0, container_files_failed=1
        )
        result = evaluate_tag_scan_completeness(
            container_found=False,
            parse_fatal=False,
            ledger=ledger,
            coverage=coverage,
            validation_ok=False,
        )
        self.assertEqual(result.status, "failed")


class ServiceFixtureTests(unittest.TestCase):
    def test_fixture_end_to_end(self) -> None:
        report = run_launch_tag_scan(str(FIXTURE))
        self.assertIn(report.status, {"complete", "partial"})
        self.assertGreaterEqual(len(report.interactions), 4)
        self.assertIsNotNone(report.coverage_summary)
        self.assertIsNotNone(report.completeness)
        self.assertIsNotNone(report.property_info)
        self.assertEqual(
            report.property_info.get("property_name"),
            "Xerago - Web Property Demo",
        )
        self.assertGreaterEqual(report.summary.get("rules_recovered", 0), 4)
        # custom-code scroll rule should mark unsupported/ambiguous path somewhere
        dispositions = {i["disposition"] for i in report.interactions}
        self.assertTrue(dispositions & {"discovered", "unsupported", "ambiguous"})


if __name__ == "__main__":
    unittest.main()
