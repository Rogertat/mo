"""Phase 4 — fix-one / preview / rollback, behind mocks (WBS 4.1-4.3).

All pure logic over the existing Adobe deploy manifest, with injectable
applier/deleter mocks — NO live Reactor writes.
"""

import pytest

from services.deploy_fix import (
    FixTargetError,
    apply_single_fix,
    build_fix_preview,
    diff_manifests,
    execute_mock_rollback,
    plan_rollback,
    scope_fix_to_entity,
    select_manifest_entity,
)


def _manifest():
    return {
        "property_id": "PR1",
        "created": {
            "rules": [{"id": "R1", "name": "Rule One"}, {"id": "R2", "name": "Rule Two"}],
            "data_elements": [{"id": "D1", "name": "DE One"}],
        },
        "updated": {"rules": [], "data_elements": []},
    }


# =========================================================================== #
# 4.1 — scope to one
# =========================================================================== #
def test_select_by_id():
    assert select_manifest_entity(_manifest(), entity_type="rules", entity_id="R2")["name"] == "Rule Two"


def test_select_by_name():
    assert select_manifest_entity(_manifest(), entity_type="data_elements", entity_name="DE One")["id"] == "D1"


def test_select_not_found_raises():
    with pytest.raises(FixTargetError):
        select_manifest_entity(_manifest(), entity_type="rules", entity_id="NOPE")


def test_select_ambiguous_raises():
    m = _manifest()
    m["created"]["rules"].append({"id": "R3", "name": "Rule Two"})  # duplicate name
    with pytest.raises(FixTargetError):
        select_manifest_entity(m, entity_type="rules", entity_name="Rule Two")


def test_select_requires_a_selector():
    with pytest.raises(FixTargetError):
        select_manifest_entity(_manifest(), entity_type="rules")


def test_select_unknown_entity_type():
    with pytest.raises(FixTargetError):
        select_manifest_entity(_manifest(), entity_type="extensions", entity_id="x")


def test_scope_isolates_single_entity():
    scope = scope_fix_to_entity(_manifest(), entity_type="rules", entity_id="R1")
    created = scope["scoped_manifest"]["created"]
    assert [r["id"] for r in created["rules"]] == ["R1"]  # only the one
    assert created["data_elements"] == []
    assert scope["scoped_manifest"]["property_id"] == "PR1"  # context preserved


def test_apply_single_fix_calls_applier_once():
    scope = scope_fix_to_entity(_manifest(), entity_type="rules", entity_id="R1")
    calls = []

    def applier(entity_type, entity):
        calls.append((entity_type, entity["id"]))
        return True

    res = apply_single_fix(scope, applier=applier)
    assert res["applied"] is True
    assert calls == [("rules", "R1")]  # targeted exactly one


def test_apply_single_fix_handles_false_and_errors():
    scope = scope_fix_to_entity(_manifest(), entity_type="rules", entity_id="R1")
    assert apply_single_fix(scope, applier=lambda t, e: False)["applied"] is False

    def boom(t, e):
        raise RuntimeError("reactor down")

    res = apply_single_fix(scope, applier=boom)
    assert res["applied"] is False and "reactor down" in res["error"]


# =========================================================================== #
# 4.2 — preview / diff
# =========================================================================== #
def test_diff_added_removed_unchanged():
    before = _manifest()
    after = {
        "created": {
            "rules": [{"id": "R2", "name": "Rule Two"}, {"id": "R3", "name": "Rule Three"}],
            "data_elements": [{"id": "D1", "name": "DE One"}],
        }
    }
    diff = diff_manifests(before, after)
    assert [r["id"] for r in diff["added"]["rules"]] == ["R3"]
    assert [r["id"] for r in diff["removed"]["rules"]] == ["R1"]
    assert {r["id"] for r in diff["unchanged"]["rules"]} == {"R2"}
    assert diff["total_changes"] == 2  # +R3, -R1


def test_diff_no_changes():
    m = _manifest()
    assert diff_manifests(m, m)["total_changes"] == 0


def test_build_fix_preview_is_readonly_summary():
    scope = scope_fix_to_entity(_manifest(), entity_type="data_elements", entity_id="D1")
    preview = build_fix_preview(scope)
    assert preview["action"] == "recreate"
    assert preview["entity_type"] == "data_elements"
    assert preview["would_delete"] == [{"id": "D1", "name": "DE One"}]
    assert preview["changes"] == 1


# =========================================================================== #
# 4.3 — rollback plan + mock execute
# =========================================================================== #
def test_plan_rollback_collects_ids():
    plan = plan_rollback(_manifest())
    assert set(plan["rules"]) == {"R1", "R2"}
    assert plan["data_elements"] == ["D1"]


def test_plan_rollback_excludes_global_by_default():
    m = _manifest()
    m["created"]["rules"].append({"id": "RG", "name": "Global Rule", "is_global": True})
    plan = plan_rollback(m)
    assert "RG" not in plan["rules"]  # globals protected unless include_base
    assert "RG" in plan_rollback(m, include_base=True)["rules"]


def test_execute_mock_rollback_deletes_all():
    plan = plan_rollback(_manifest())
    deleted_calls = []
    out = execute_mock_rollback(plan, deleter=lambda rt, rid: deleted_calls.append((rt, rid)) or True)
    assert out["deleted_count"] == 3
    assert set(out["deleted"]["rules"]) == {"R1", "R2"}
    assert out["errors"] == []
    assert len(deleted_calls) == 3


def test_execute_mock_rollback_records_failures():
    plan = plan_rollback(_manifest())

    def deleter(rt, rid):
        if rid == "R2":
            return False
        if rid == "D1":
            raise RuntimeError("network")
        return True

    out = execute_mock_rollback(plan, deleter=deleter)
    assert out["deleted"]["rules"] == ["R1"]
    assert any("R2" in e for e in out["errors"])
    assert any("network" in e for e in out["errors"])
