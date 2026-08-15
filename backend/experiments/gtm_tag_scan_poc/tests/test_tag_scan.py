"""Unit tests for GTM Tag Scan Phase-9-aligned demo."""

from __future__ import annotations

import unittest
from pathlib import Path

from gtm_tag_scan.container_metadata import extract_container_metadata
from gtm_tag_scan.coverage import (
    build_ledger_from_parse,
    evaluate_tag_scan_completeness,
    summarize_coverage,
)
from gtm_tag_scan.discovery import discover_containers_in_html, parse_gtm_url
from gtm_tag_scan.evidence import correlate_evidence
from gtm_tag_scan.inventory import build_interaction_inventory, inventory_counts
from gtm_tag_scan.parser import parse_gtm_container
from gtm_tag_scan.service import run_gtm_tag_scan

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "fixtures" / "gtm-GENDEMO123456.min.js"
SAMPLE_PAGE = ROOT / "fixtures" / "sample_page.html"


class DiscoveryTests(unittest.TestCase):
    def test_parse_gtm_url(self) -> None:
        ref = parse_gtm_url(
            "https://www.googletagmanager.com/gtm.js?id=GTM-ABC123"
        )
        assert ref is not None
        self.assertEqual(ref.container_id, "GTM-ABC123")
        self.assertEqual(
            ref.url,
            "https://www.googletagmanager.com/gtm.js?id=GTM-ABC123",
        )

    def test_discover_from_html(self) -> None:
        html = SAMPLE_PAGE.read_text(encoding="utf-8")
        refs = discover_containers_in_html(html, base_url="https://demo.example.com/")
        self.assertGreaterEqual(len(refs), 1)
        self.assertEqual(refs[0].container_id, "GTM-GENDEMO123456")
        self.assertIn("GTM-GENDEMO123456", refs[0].url)

    def test_discover_dynamic_embed_without_noscript(self) -> None:
        html = """
        <script>(function(w,d,s,l,i){w[l]=w[l]||[];w[l].push({'gtm.start':
        new Date().getTime(),event:'gtm.js'});var f=d.getElementsByTagName(s)[0],
        j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
        'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
        })(window,document,'script','dataLayer','GTM-MZ98B6J5');</script>
        """
        refs = discover_containers_in_html(html, base_url="https://xerabank.xerago.com/")
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].container_id, "GTM-MZ98B6J5")
        self.assertEqual(
            refs[0].url,
            "https://www.googletagmanager.com/gtm.js?id=GTM-MZ98B6J5",
        )


class ParserTests(unittest.TestCase):
    def test_fixture_parse(self) -> None:
        body = FIXTURE.read_text(encoding="utf-8")
        result = parse_gtm_container(body, url=str(FIXTURE))
        self.assertGreaterEqual(len(result.tags), 5)
        self.assertGreaterEqual(len(result.macros), 4)
        self.assertGreaterEqual(len(result.predicates), 6)
        self.assertGreaterEqual(len(result.firing_rules), 6)
        cm = result.container_metadata
        self.assertIsNotNone(cm)
        assert cm is not None
        self.assertEqual(cm.container_id, "GTM-GENDEMO123456")
        self.assertIn("G-DEMO123456", cm.measurement_ids)
        event_names = {e.value for e in result.event_names}
        self.assertIn("cta_click", event_names)
        self.assertIn("form_submit", event_names)

    def test_custom_html_marked_unsupported(self) -> None:
        result = parse_gtm_container(FIXTURE.read_text(encoding="utf-8"))
        html_tags = [t for t in result.tags if t.function == "__html"]
        self.assertEqual(len(html_tags), 1)
        self.assertEqual(html_tags[0].disposition, "unsupported")


class InventoryEvidenceTests(unittest.TestCase):
    def test_interaction_inventory_and_evidence(self) -> None:
        parse = parse_gtm_container(FIXTURE.read_text(encoding="utf-8"))
        interactions = build_interaction_inventory(parse)
        self.assertGreaterEqual(len(interactions), 6)
        stats = inventory_counts(interactions)
        self.assertGreaterEqual(stats["eligible"], 5)

        evidence = correlate_evidence(parse, interactions)
        self.assertGreater(len(evidence.links), 0)
        kinds = {link.kind for link in evidence.links}
        self.assertIn("rule_to_tag", kinds)
        self.assertTrue(all(i.evidence_ids for i in interactions if i.tag_indices))


class CoverageGateTests(unittest.TestCase):
    def test_complete_for_healthy_parse(self) -> None:
        parse = parse_gtm_container(FIXTURE.read_text(encoding="utf-8"))
        interactions = build_interaction_inventory(parse)
        evidence = correlate_evidence(parse, interactions)
        ledger = build_ledger_from_parse(parse)
        stats = inventory_counts(interactions)
        coverage = summarize_coverage(
            ledger,
            interactions_discovered=stats["discovered"],
            interactions_eligible=stats["eligible"],
            interactions_skipped=stats["skipped"],
            interactions_ambiguous=stats["ambiguous"],
            interactions_unsupported=stats["unsupported"],
            evidence_links=len(evidence.links),
            events_collected=len(parse.event_names),
            tag_types_found=len(parse.tag_types),
        )
        result = evaluate_tag_scan_completeness(
            container_found=True,
            parse_fatal=False,
            ledger=ledger,
            coverage=coverage,
            validation_ok=True,
        )
        self.assertIn(result.status, {"complete", "partial"})

    def test_failed_without_container(self) -> None:
        parse = parse_gtm_container("")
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
        report = run_gtm_tag_scan(str(FIXTURE))
        self.assertIn(report.status, {"complete", "partial"})
        self.assertGreaterEqual(len(report.interactions), 6)
        self.assertIsNotNone(report.coverage_summary)
        self.assertIsNotNone(report.completeness)
        self.assertIsNotNone(report.container_info)
        self.assertEqual(
            report.container_info.get("container_id"),
            "GTM-GENDEMO123456",
        )
        self.assertGreaterEqual(report.summary.get("tags_recovered", 0), 5)


class MetadataTests(unittest.TestCase):
    def test_measurement_id_recovery(self) -> None:
        meta = extract_container_metadata(
            FIXTURE.read_text(encoding="utf-8"),
            url="https://www.googletagmanager.com/gtm.js?id=GTM-GENDEMO123456",
        )
        self.assertEqual(meta.container_id, "GTM-GENDEMO123456")
        self.assertIn("G-DEMO123456", meta.measurement_ids)


if __name__ == "__main__":
    unittest.main()
