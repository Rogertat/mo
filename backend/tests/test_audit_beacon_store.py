from services.audit_beacon_store import (
    build_beacon_step_payload,
    merge_parsed_beacons_for_urls,
    record_parsed_ss_beacon,
)


def test_record_parsed_ss_beacon_appends_structured_row():
    store = []
    record = record_parsed_ss_beacon(
        store,
        "https://metrics.example.com/b/ss/rsid/1?pageName=Home&events=event1",
    )
    assert len(store) == 1
    assert record["pageName"] == "Home"
    assert record["kind"] == "PAGE_VIEW"


def test_merge_parsed_beacons_for_urls_backfills_missing_urls():
    store = []
    record_parsed_ss_beacon(
        store,
        "https://metrics.example.com/b/ss/rsid/1?pageName=Home",
    )
    merged = merge_parsed_beacons_for_urls(
        store,
        [
            "https://metrics.example.com/b/ss/rsid/1?pageName=Home",
            "https://metrics.example.com/b/ss/rsid/1?pe=lnk_o&pev2=CTA",
        ],
    )
    assert len(merged) == 2
    assert merged[1]["interaction"] == "CTA"


def test_build_beacon_step_payload_prefers_structured_samples():
    payload = build_beacon_step_payload(
        beacon_urls=["https://metrics.example.com/b/ss/rsid/1?pageName=Home"],
        parsed_beacons=[
            {
                "raw_url": "https://metrics.example.com/b/ss/rsid/1?pageName=Home",
                "pageName": "Home",
                "kind": "PAGE_VIEW",
            }
        ],
    )
    assert payload["parsed_beacon_count"] == 1
    assert payload["parsed_beacons"][0]["pageName"] == "Home"
