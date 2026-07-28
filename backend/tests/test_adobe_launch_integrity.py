from core.platform.launch.integrity import (
    dedupe_launch_prepared_resources,
    extract_launch_analytics_report_suite_accounts,
    launch_publish_prerequisite_stages,
    normalize_launch_publish_environment,
    validate_configured_report_suites_on_launch_property,
    validate_launch_environment_host_consistency,
    validate_launch_extension_inventory_consistency,
    validate_launch_host_health,
    validate_report_suites_required_for_analytics_heal,
)


def test_normalize_launch_publish_environment_defaults_invalid_values():
    assert normalize_launch_publish_environment(None) == "staging"
    assert normalize_launch_publish_environment("PRODUCTION") == "production"
    assert normalize_launch_publish_environment("invalid") == "staging"


def test_launch_publish_prerequisite_stages():
    assert launch_publish_prerequisite_stages("development") == ("development",)
    assert launch_publish_prerequisite_stages("staging") == ("development", "staging")
    assert launch_publish_prerequisite_stages("production") == (
        "development",
        "staging",
        "production",
    )


def test_validate_report_suites_required_blocks_empty_analytics_heal():
    message = validate_report_suites_required_for_analytics_heal("", "", "")
    assert message is not None
    assert "report suite" in message.lower()


def test_validate_report_suites_required_blocks_partial_configuration():
    message = validate_report_suites_required_for_analytics_heal("dev-suite", "", "prod-suite")
    assert message is not None
    assert "Staging" in message


def test_validate_report_suites_required_passes_when_all_configured():
    assert (
        validate_report_suites_required_for_analytics_heal(
            "dev-suite",
            "staging-suite",
            "prod-suite",
        )
        is None
    )


def test_dedupe_launch_prepared_resources_preserves_first_seen_order():
    prepared = {
        "rules": ["RL1", "RL1", "RL2"],
        "data_elements": ["DE1", "DE1"],
        "extensions": ["EX1", "EX2", "EX1"],
    }
    deduped = dedupe_launch_prepared_resources(prepared)
    assert deduped == {
        "rules": ["RL1", "RL2"],
        "data_elements": ["DE1"],
        "extensions": ["EX1", "EX2"],
    }


def test_validate_launch_host_health_rejects_unavailable_status():
    payload = {
        "data": {
            "id": "HOST1",
            "attributes": {"name": "Akamai Host", "type_of": "akamai", "status": "unavailable"},
        }
    }
    message = validate_launch_host_health(
        payload,
        environment_name="Staging",
        stage="staging",
    )
    assert message is not None
    assert "unavailable" in message.lower()


def test_validate_launch_extension_inventory_detects_version_drift():
    rows = [
        {
            "data": {
                "attributes": {
                    "display_name": "Adobe Analytics",
                    "version": "1.9.3",
                    "delegate_descriptor_id": "adobe-analytics::extension",
                }
            }
        },
        {
            "data": {
                "attributes": {
                    "display_name": "Adobe Analytics",
                    "version": "1.8.0",
                    "delegate_descriptor_id": "adobe-analytics::extension",
                }
            }
        },
    ]
    message = validate_launch_extension_inventory_consistency(rows)
    assert message is not None
    assert "Adobe Analytics" in message


def test_validate_launch_environment_host_consistency_detects_drift():
    environments = [
        {
            "data": {
                "id": "EN_DEV",
                "attributes": {"stage": "development", "name": "Development"},
                "relationships": {"host": {"data": {"id": "HOST_DEV"}}},
            }
        },
        {
            "data": {
                "id": "EN_STG",
                "attributes": {"stage": "staging", "name": "Staging"},
                "relationships": {"host": {"data": {"id": "HOST_STG"}}},
            }
        },
        {
            "data": {
                "id": "EN_PROD",
                "attributes": {"stage": "production", "name": "Production"},
                "relationships": {"host": {"data": {"id": "HOST_PROD"}}},
            }
        },
    ]
    message = validate_launch_environment_host_consistency(environments)
    assert message is not None
    assert "host assignments differ" in message


def _analytics_extension_row(accounts: dict) -> dict:
    import json

    return {
        "data": {
            "id": "EX_ANALYTICS",
            "attributes": {
                "delegate_descriptor_id": "adobe-analytics::extensionConfiguration::config",
                "settings": json.dumps(
                    {
                        "libraryCode": {
                            "type": "managed",
                            "accounts": accounts,
                        }
                    }
                ),
            },
        }
    }


def test_extract_launch_analytics_report_suite_accounts_reads_extension_settings():
    rows = [
        _analytics_extension_row(
            {
                "development": ["dev-rsid"],
                "staging": ["staging-rsid"],
                "production": ["prod-rsid"],
            }
        )
    ]
    accounts = extract_launch_analytics_report_suite_accounts(rows)
    assert accounts["development"] == {"dev-rsid"}
    assert accounts["staging"] == {"staging-rsid"}
    assert accounts["production"] == {"prod-rsid"}


def test_validate_configured_report_suites_on_launch_property_passes_when_aligned():
    accounts = extract_launch_analytics_report_suite_accounts(
        [
            _analytics_extension_row(
                {
                    "development": ["dev-rsid"],
                    "staging": ["staging-rsid"],
                    "production": ["prod-rsid"],
                }
            )
        ]
    )
    assert (
        validate_configured_report_suites_on_launch_property(
            "dev-rsid",
            "staging-rsid",
            "prod-rsid",
            accounts,
            analytics_extension_present=True,
        )
        is None
    )


def test_validate_configured_report_suites_blocks_empty_accounts_when_extension_present():
    message = validate_configured_report_suites_on_launch_property(
        "dev-rsid",
        "staging-rsid",
        "prod-rsid",
        {"development": set(), "staging": set(), "production": set()},
        analytics_extension_present=True,
    )
    assert message is not None
    assert "no report suite" in message.lower()


def test_validate_configured_report_suites_allows_empty_accounts_before_extension_install():
    assert (
        validate_configured_report_suites_on_launch_property(
            "dev-rsid",
            "staging-rsid",
            "prod-rsid",
            {},
            analytics_extension_present=False,
        )
        is None
    )


def test_validate_configured_report_suites_on_launch_property_flags_mismatch():
    accounts = extract_launch_analytics_report_suite_accounts(
        [
            _analytics_extension_row(
                {
                    "development": ["dev-rsid"],
                    "staging": ["staging-rsid"],
                    "production": ["prod-rsid"],
                }
            )
        ]
    )
    message = validate_configured_report_suites_on_launch_property(
        "dev-rsid",
        "wrong-staging-rsid",
        "prod-rsid",
        accounts,
    )
    assert message is not None
    assert "staging (wrong-staging-rsid)" in message
