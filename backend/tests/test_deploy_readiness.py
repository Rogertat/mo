"""Tests for per-area deploy readiness from the saved manifest (WBS 2.5)."""

from core.platform.aep_websdk.config import PLACEHOLDER_DATASTREAM_ID
from core.deploy.readiness import compute_deploy_readiness


def _mock_manifest(**overrides):
    base = {
        "flow": "aep_websdk",
        "mock": True,
        "schema_id": "sc1",
        "dataset_id": "ds1",
        "datastream_id": PLACEHOLDER_DATASTREAM_ID,
        "tags": {
            "mock": True,
            "extension_id": "EX1",
            "rule_ids": {"form": "RL1"},
            "library_id": "LB1",
        },
    }
    base.update(overrides)
    return base


def _areas(readiness):
    return {a["key"]: a for a in readiness["areas"]}


def test_full_mock_manifest_ready_but_not_live():
    readiness = compute_deploy_readiness(_mock_manifest())
    assert readiness["overall_ready"] is True
    assert readiness["all_live"] is False
    areas = _areas(readiness)
    assert areas["cloud"]["ready"] and areas["cloud"]["mock"]
    assert areas["datastream"]["mock"] is True  # placeholder datastream
    assert areas["publish"]["ready"] is True


def test_missing_schema_makes_cloud_not_ready():
    readiness = compute_deploy_readiness(_mock_manifest(schema_id=""))
    areas = _areas(readiness)
    assert areas["cloud"]["ready"] is False
    assert readiness["overall_ready"] is False


def test_missing_rules_not_ready():
    m = _mock_manifest()
    m["tags"] = dict(m["tags"], rule_ids={})
    readiness = compute_deploy_readiness(m)
    assert _areas(readiness)["tags_rules"]["ready"] is False


def test_live_manifest_is_all_live():
    live = {
        "mock": False,
        "schema_id": "sc1",
        "dataset_id": "ds1",
        "datastream_id": "realds123",  # not the placeholder
        "tags": {
            "mock": False,
            "extension_id": "EX1",
            "rule_ids": {"form": "RL1"},
            "library_id": "LB1",
        },
    }
    readiness = compute_deploy_readiness(live)
    assert readiness["overall_ready"] is True
    assert readiness["all_live"] is True
    assert all(a["mock"] is False for a in readiness["areas"])


def test_top_level_tags_fields_also_read():
    # Some manifests flatten tags fields onto the top level.
    m = {
        "mock": False,
        "schema_id": "sc1",
        "dataset_id": "ds1",
        "datastream_id": "realds",
        "extension_id": "EXtop",
        "rule_ids": {"form": "RL1"},
        "library_id": "LBtop",
    }
    readiness = compute_deploy_readiness(m)
    assert readiness["overall_ready"] is True


def test_empty_manifest_not_ready():
    readiness = compute_deploy_readiness({})
    assert readiness["overall_ready"] is False
    assert readiness["all_live"] is False
    assert compute_deploy_readiness("not-a-dict")["overall_ready"] is False
