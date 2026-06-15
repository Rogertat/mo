from services.adobe_deploy_manifest import (
    filter_manifest_for_rollback,
    manifest_rollback_resource_ids,
    new_adobe_deploy_manifest,
    record_created,
    record_updated,
)


def test_record_created_tracks_rules_and_data_elements():
    manifest = new_adobe_deploy_manifest(scenario_ids=["form_tracking_1_formStart"])
    record_created(manifest, "rules", "RL123", "Form Start Rule")
    record_created(manifest, "data_elements", "DE456", "Form Name")
    assert manifest["created"]["rules"][0]["id"] == "RL123"
    assert manifest["created"]["data_elements"][0]["name"] == "Form Name"


def test_filter_manifest_excludes_global_rules_by_default():
    manifest = new_adobe_deploy_manifest()
    record_created(manifest, "rules", "RL_GLOBAL", "Global Page Load", is_global=True)
    record_created(manifest, "rules", "RL_FORM", "Form Start Rule")
    record_created(manifest, "data_elements", "DE1", "Form Name")
    record_created(manifest, "data_elements", "DE_GLOBAL", "01|Global|FormName", is_global=True)

    scoped = filter_manifest_for_rollback(manifest)
    rule_ids = [item["id"] for item in scoped["created"]["rules"]]
    data_element_ids = [item["id"] for item in scoped["created"]["data_elements"]]
    assert rule_ids == ["RL_FORM"]
    assert data_element_ids == ["DE1"]


def test_filter_manifest_can_include_global_rules():
    manifest = new_adobe_deploy_manifest()
    record_created(manifest, "rules", "RL_GLOBAL", "Global Page Load", is_global=True)
    scoped = filter_manifest_for_rollback(manifest, include_base=True)
    assert [item["id"] for item in scoped["created"]["rules"]] == ["RL_GLOBAL"]


def test_filter_manifest_excludes_global_data_elements_by_name():
    manifest = new_adobe_deploy_manifest()
    record_created(manifest, "data_elements", "DE_GLOBAL", "01|Global|FormName")
    record_created(manifest, "data_elements", "DE_FORM", "02|Form|FormName")

    scoped = filter_manifest_for_rollback(manifest)
    assert [item["id"] for item in scoped["created"]["data_elements"]] == ["DE_FORM"]


def test_record_updated_tracks_updated_entities():
    manifest = new_adobe_deploy_manifest()
    record_updated(manifest, "rules", "RL_UPDATED", "Updated Rule")
    assert manifest["updated"]["rules"][0]["id"] == "RL_UPDATED"


def test_manifest_rollback_resource_ids():
    manifest = new_adobe_deploy_manifest()
    record_created(manifest, "rules", "RL1", "Rule 1")
    record_created(manifest, "data_elements", "DE1", "Element 1")
    scoped = filter_manifest_for_rollback(manifest)
    ids = manifest_rollback_resource_ids(scoped["created"])
    assert ids == {"rules": ["RL1"], "data_elements": ["DE1"], "extensions": []}
