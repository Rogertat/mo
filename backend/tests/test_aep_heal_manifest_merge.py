"""The heal manifest is a notebook, not a sticky note (2026-07-07).

Before this fix the manifest was single-slot: a second "Auto Heal Now" overwrote the
first deploy's record, orphaning any un-rolled-back rule — it kept firing while the UI
showed "Active heal: 0" and the Roll Back button could never remove it (observed live
2026-07-06: 5 forgotten click rules + their shared XDM data element).

Covers:
1. ``merge_aep_heal_manifest`` — previous entries (flags included) carried into the
   fresh manifest; library bookkeeping + heal_context unioned; property mismatch skips.
2. ``run_aep_heal_fix`` duplicate guard — a fix whose rule is still ACTIVE from a
   previous deploy is skipped (Reactor rule names are not unique, so the create would
   silently double-fire), while a rolled-back one re-heals.
3. Rollback across merged deploys — full rollback removes every deploy's resources;
   per-row rollback strips one deploy and leaves the other live.

All mock-only; no Adobe calls.
"""
from core.platform.launch.manifest import new_adobe_deploy_manifest
from core.heal.aep.setup import (
    merge_aep_heal_manifest,
    run_aep_heal_fix,
    run_aep_heal_rollback,
)
from core.platform.aep_websdk.tags_client import MockTagsClient

PROPERTY = "PRtest123"


def _fix(scenario_id: str, rule_name: str, de_name: str = "AEP Heal - Link Clicks XDM"):
    return {
        "scenario_id": scenario_id,
        "rule_name": rule_name,
        "data_element_name": de_name,
        "xdm_path": "web.webInteraction.linkClicks",
        "event_type": "web.webinteraction.linkClicks",
        "trigger": "click",
        "element_selector": f"#{scenario_id}",
    }


async def _deploy(client, plan_fixes, previous_manifest=None, scenario_ids=None):
    """One Auto Heal Now: fresh manifest, merged with the previous one, then applied."""
    fresh = new_adobe_deploy_manifest(
        scenario_ids=list(scenario_ids or []), property_id=PROPERTY
    )
    manifest = merge_aep_heal_manifest(previous_manifest, fresh)
    result = await run_aep_heal_fix(
        client, heal_plan={"fixes": plan_fixes}, manifest=manifest, property_id=PROPERTY
    )
    return manifest, result


# ---------------------------------------------------------------------------
# 1. merge_aep_heal_manifest
# ---------------------------------------------------------------------------

def test_merge_without_previous_returns_fresh_unchanged():
    fresh = new_adobe_deploy_manifest(scenario_ids=["s1"], property_id=PROPERTY)
    assert merge_aep_heal_manifest(None, fresh) is fresh
    assert fresh["created"]["rules"] == []


def test_merge_carries_entries_flags_library_and_context():
    previous = new_adobe_deploy_manifest(
        scenario_ids=["s1", "s2"], row_keys=["k1"], property_id=PROPERTY
    )
    previous["created"]["rules"] = [
        {"id": "RLactive", "name": "Rule A", "scenario_id": "s1", "rolled_back": False},
        {"id": "RLrolled", "name": "Rule B", "scenario_id": "s2", "rolled_back": True},
    ]
    previous["created"]["data_elements"] = [
        {"id": "DEshared", "name": "DE X", "scenario_id": "s1", "rolled_back": False},
    ]
    previous["library_id"] = "LBprev"
    previous["library_ownership"] = "existing"
    previous["library_revision_rows"] = {"rules": ["RVr1"], "data_elements": ["RVd1"]}
    previous["rolled_back"] = False

    fresh = new_adobe_deploy_manifest(
        scenario_ids=["s3"], row_keys=["k3"], property_id=PROPERTY
    )
    merged = merge_aep_heal_manifest(previous, fresh)

    # Every previous entry survives, flags intact, ready for record_created to append.
    assert [r["id"] for r in merged["created"]["rules"]] == ["RLactive", "RLrolled"]
    assert merged["created"]["rules"][1]["rolled_back"] is True
    assert [d["id"] for d in merged["created"]["data_elements"]] == ["DEshared"]
    # Library bookkeeping seeded so a full rollback can strip the OLD rows too.
    assert merged["library_id"] == "LBprev"
    assert merged["library_revision_rows"] == {"rules": ["RVr1"], "data_elements": ["RVd1"]}
    # Context is the union — the UI/history keeps seeing every covered row.
    assert merged["heal_context"]["scenario_ids"] == ["s1", "s2", "s3"]
    assert merged["heal_context"]["row_keys"] == ["k1", "k3"]
    assert merged["rolled_back"] is False


def test_merge_skips_when_property_differs():
    previous = new_adobe_deploy_manifest(property_id="PRother")
    previous["created"]["rules"] = [
        {"id": "RLother", "name": "Rule", "scenario_id": "s1", "rolled_back": False}
    ]
    fresh = new_adobe_deploy_manifest(property_id=PROPERTY)
    merged = merge_aep_heal_manifest(previous, fresh)
    assert merged["created"]["rules"] == []  # another property's undo trail is not ours


# ---------------------------------------------------------------------------
# 2. Two deploys accumulate; duplicates are skipped, re-heals allowed
# ---------------------------------------------------------------------------

async def test_second_deploy_keeps_first_deploys_entries():
    client = MockTagsClient(property_id=PROPERTY)
    m1, r1 = await _deploy(client, [_fix("s1", "AEP Heal - Click: One [aaa]")],
                           scenario_ids=["s1"])
    assert len(r1["applied"]) == 1

    m2, r2 = await _deploy(client, [_fix("s2", "AEP Heal - Click: Two [bbb]")],
                           previous_manifest=m1, scenario_ids=["s2"])

    assert len(r2["applied"]) == 1
    # Deploy #1's rule is STILL on the manifest next to deploy #2's.
    names = [r["name"] for r in m2["created"]["rules"]]
    assert names == ["AEP Heal - Click: One [aaa]", "AEP Heal - Click: Two [bbb]"]
    # The shared data element keeps its single owning entry (no duplicate).
    assert len(m2["created"]["data_elements"]) == 1
    # Library revision rows are the UNION of both publishes — a later full rollback
    # must strip deploy #1's library rows too.
    assert set(m1["library_revision_rows"]["rules"]) < set(m2["library_revision_rows"]["rules"])
    assert len(m2["library_revision_rows"]["rules"]) == 2


async def test_duplicate_fix_is_skipped_while_previous_heal_is_active():
    client = MockTagsClient(property_id=PROPERTY)
    fix = _fix("s1", "AEP Heal - Click: One [aaa]")
    m1, _ = await _deploy(client, [fix], scenario_ids=["s1"])

    m2, r2 = await _deploy(client, [dict(fix)], previous_manifest=m1, scenario_ids=["s1"])

    # Nothing deployed, nothing published — the rule is already live from deploy #1
    # (a second copy would double-fire: Reactor rule names are not unique).
    assert r2["applied"] == []
    assert r2["publish_status"] is None
    assert r2["already_healed"] == [{
        "scenario_id": "s1",
        "rule_name": "AEP Heal - Click: One [aaa]",
        "reason": "active_from_previous_heal",
    }]
    assert len(m2["created"]["rules"]) == 1


async def test_rolled_back_heal_can_be_healed_again():
    client = MockTagsClient(property_id=PROPERTY)
    fix = _fix("s1", "AEP Heal - Click: One [aaa]")
    m1, _ = await _deploy(client, [fix], scenario_ids=["s1"])
    await run_aep_heal_rollback(client, manifest=m1, property_id=PROPERTY)
    assert m1["rolled_back"] is True

    m2, r2 = await _deploy(client, [dict(fix)], previous_manifest=m1, scenario_ids=["s1"])

    assert len(r2["applied"]) == 1  # not blocked: the previous heal is rolled back
    # Mock ids are name-stable, so the re-created rule collides with the rolled-back
    # entry's id — the entry must come back ACTIVE (else the live rule would be
    # invisible to rollback, the exact orphan bug again).
    active = [r for r in m2["created"]["rules"] if not r.get("rolled_back")]
    assert [r["name"] for r in active] == ["AEP Heal - Click: One [aaa]"]
    assert m2["rolled_back"] is False


# ---------------------------------------------------------------------------
# 3. Rollback across merged deploys
# ---------------------------------------------------------------------------

async def test_full_rollback_removes_every_deploys_resources():
    client = MockTagsClient(property_id=PROPERTY)
    m1, r1 = await _deploy(client, [_fix("s1", "AEP Heal - Click: One [aaa]")],
                           scenario_ids=["s1"])
    m2, r2 = await _deploy(client, [_fix("s2", "AEP Heal - Click: Two [bbb]")],
                           previous_manifest=m1, scenario_ids=["s2"])

    captured = {}
    orig = client.build_and_publish

    async def spy(property_id, environment="staging", **kw):
        captured.update(kw)
        return await orig(property_id, environment, **kw)

    client.build_and_publish = spy
    result = await run_aep_heal_rollback(client, manifest=m2, property_id=PROPERTY)

    deleted_rules = set(result["deleted"]["rules"])
    assert deleted_rules == {
        r1["applied"][0]["rule_id"], r2["applied"][0]["rule_id"],
    }
    assert result["deleted"]["data_elements"] == [r1["applied"][0]["data_element_id"]]
    # The republish strips BOTH deploys' library rows (the union the manifest carried).
    assert len(captured["remove_revision_rows"]["rules"]) == 2
    assert m2["rolled_back"] is True


async def test_per_row_rollback_leaves_the_other_deploy_live():
    client = MockTagsClient(property_id=PROPERTY)
    m1, r1 = await _deploy(client, [_fix("s1", "AEP Heal - Click: One [aaa]")],
                           scenario_ids=["s1"])
    m2, r2 = await _deploy(client, [_fix("s2", "AEP Heal - Click: Two [bbb]")],
                           previous_manifest=m1, scenario_ids=["s2"])

    result = await run_aep_heal_rollback(
        client, manifest=m2, property_id=PROPERTY, scenario_ids=["s1"]
    )

    assert result["partial"] is True
    assert result["deleted"]["rules"] == [r1["applied"][0]["rule_id"]]
    assert result["deleted"]["data_elements"] == []  # deploy #2's rule still uses it
    by_sid = {r["scenario_id"]: r for r in m2["created"]["rules"]}
    assert by_sid["s1"]["rolled_back"] is True
    assert by_sid["s2"].get("rolled_back") is not True
    assert m2["rolled_back"] is False  # something is still live
