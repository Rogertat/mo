"""Mock-integration tests for the Web SDK Tags sub-flow (WBS 2.0.b).

Also includes the composed 'full unified flow' test: AEP cloud setup (1.4/1.5)
feeding its datastream id into the Tags sub-flow — proving 2.0 path unification
end-to-end behind mocks.
"""

import asyncio

import pytest

from core.platform.aep_websdk.aep_client import MockAEPClient
from core.platform.aep_websdk.cloud_setup import run_aep_cloud_setup
from core.platform.aep_websdk.tags_client import MockTagsClient
from core.platform.aep_websdk.tags_setup import run_websdk_tags_setup

ALL_MODULES = {"form": True, "search": True, "webInteraction": True}


def _run(coro):
    return asyncio.run(coro)


def _record():
    calls = []

    async def on_step(step_id, status, result):
        calls.append((step_id, status, result))

    return calls, on_step


# --------------------------------------------------------------------------- #
# MockTagsClient sequence
# --------------------------------------------------------------------------- #
def test_full_tags_sequence_manifest():
    manifest = _run(
        run_websdk_tags_setup(
            MockTagsClient(),
            project_title="Acme",
            domain="acme.com",
            datastream_id="ds-abc",
            selected_modules=ALL_MODULES,
            environment="staging",
        )
    )
    assert manifest["flow"] == "websdk_tags"
    assert manifest["mock"] is True
    assert manifest["property_id"].startswith("PR")
    assert manifest["extension_id"].startswith("EX")
    assert manifest["datastream_id"] == "ds-abc"
    assert set(manifest["data_element_ids"]) == {"form", "search", "webInteraction"}
    assert set(manifest["rule_ids"]) == {"form", "search", "webInteraction"}
    assert manifest["library_id"].startswith("LB")
    assert manifest["publish_status"] == "succeeded"
    assert manifest["environment"] == "staging"


def test_on_step_reports_every_step():
    calls, on_step = _record()
    _run(
        run_websdk_tags_setup(
            MockTagsClient(), project_title="P", datastream_id="ds", selected_modules=ALL_MODULES, on_step=on_step
        )
    )
    sequence = [(s, st) for s, st, _ in calls]
    # The publish row is split into sub-steps (prepare -> revisions -> attach -> build);
    # MockTagsClient emits the same phase sequence the live publish reports.
    assert sequence == [
        ("property", "running"), ("property", "completed"),
        ("websdk_extension", "running"), ("websdk_extension", "completed"),
        ("xdm_data_elements", "running"), ("xdm_data_elements", "completed"),
        ("websdk_rules", "running"), ("websdk_rules", "completed"),
        ("library_prepare", "running"), ("library_prepare", "completed"),
        ("library_revisions", "running"), ("library_revisions", "completed"),
        ("library_attach", "running"), ("library_attach", "completed"),
        ("library_build", "running"), ("library_build", "completed"),
    ]
    # Sub-step transitions carry no payload; every step result that exists is mock-tagged.
    assert all(r.get("mock") is True for _, status, r in calls if status == "completed" and r)


def test_reuses_existing_property_without_creating():
    calls, on_step = _record()
    manifest = _run(
        run_websdk_tags_setup(
            MockTagsClient(property_id="PRshouldNotUse"),
            project_title="Acme",
            domain="localhost:8001",
            datastream_id="ds-abc",
            property_id="PRexisting1234567890abcdef",
            selected_modules={"form": True},
            on_step=on_step,
        )
    )
    assert manifest["property_id"] == "PRexisting1234567890abcdef"
    prop_completed = next(r for s, st, r in calls if s == "property" and st == "completed")
    assert prop_completed["reused_existing_property"] is True


def test_datastream_id_flows_into_extension_step():
    calls, on_step = _record()
    _run(
        run_websdk_tags_setup(
            MockTagsClient(), datastream_id="ds-XYZ", selected_modules={"form": True}, on_step=on_step
        )
    )
    ext_completed = next(r for s, st, r in calls if s == "websdk_extension" and st == "completed")
    assert ext_completed["datastream_id"] == "ds-XYZ"


def test_only_selected_modules_make_data_elements_and_rules():
    manifest = _run(
        run_websdk_tags_setup(
            MockTagsClient(), selected_modules={"form": True, "search": False, "webInteraction": True}
        )
    )
    assert set(manifest["data_element_ids"]) == {"form", "webInteraction"}
    assert set(manifest["rule_ids"]) == {"form", "webInteraction"}


class _LiveishTagsClient(MockTagsClient):
    """A non-mock client (mode=live) reusing canned returns, to test mock-flag accuracy."""

    mode = "live"


def test_non_mock_client_sets_mock_false():
    manifest = _run(
        run_websdk_tags_setup(_LiveishTagsClient(), selected_modules={"form": True}, datastream_id="ds")
    )
    assert manifest["mock"] is False


# --------------------------------------------------------------------------- #
# Full unified flow (2.0): cloud setup -> tags sub-flow, datastream id flows through
# --------------------------------------------------------------------------- #
def test_unified_cloud_then_tags_links_datastream():
    cloud = _run(
        run_aep_cloud_setup(
            MockAEPClient(tenant_id="_acme"),
            project_title="Acme",
            selected_modules=ALL_MODULES,
            sandbox_name="xerago3",
        )
    )
    datastream_id = cloud["datastream_id"]
    assert datastream_id  # produced by 1.5

    tags = _run(
        run_websdk_tags_setup(
            MockTagsClient(),
            project_title="Acme",
            domain="acme.com",
            datastream_id=datastream_id,
            selected_modules=cloud["selected_modules"],
        )
    )
    # The Web SDK extension is bound to the SAME datastream created in the cloud step.
    assert tags["datastream_id"] == datastream_id
    assert tags["property_id"]
    assert tags["extension_id"]
