"""Tests for Adobe Tags property metadata extraction."""

from __future__ import annotations

import unittest

from tag_scan.property_metadata import extract_property_metadata

LIVE_SNIPPET = r"""
company:{orgId:"65B229AE5ED637A00A495E96@AdobeOrg",dynamicCdnEnabled:!1},
property:{name:"Xerago - Web Property 4",settings:{domains:["xerabankaep.xerago.com"],undefinedVarsReturnEmpty:!1}},
"""


class PropertyMetadataTests(unittest.TestCase):
    def test_live_style_property_block(self) -> None:
        pm = extract_property_metadata(LIVE_SNIPPET)
        self.assertEqual(pm.property_name, "Xerago - Web Property 4")
        self.assertEqual(pm.domains, ["xerabankaep.xerago.com"])
        self.assertEqual(pm.company_org_id, "65B229AE5ED637A00A495E96@AdobeOrg")
        self.assertEqual(pm.confidence, "high")


if __name__ == "__main__":
    unittest.main()
