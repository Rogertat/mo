from services.audit_scenario_status_consistency import (
    effective_scenario_status,
    pass_status_contradicts_details,
)


def test_beacon_pass_contradicts_no_beacon_details():
    assert pass_status_contradicts_details(
        "adobe_analytics_beacons",
        "PASS",
        details="No Adobe Analytics beacons found",
    )


def test_rsid_pass_contradicts_missing_rsid_details():
    assert pass_status_contradicts_details(
        "rsid_detection",
        "PASS",
        details="No RSID found in beacons",
    )


def test_effective_status_downgrades_contradictory_pass():
    assert (
        effective_scenario_status(
            "pagename_detection",
            "PASS",
            details="No PageName found in beacons",
        )
        == "FAIL"
    )


def test_unrelated_scenario_not_downgraded():
    assert (
        effective_scenario_status(
            "adobe_launch",
            "PASS",
            details="Adobe Launch container detected",
        )
        == "PASS"
    )
