from core.platform.launch.analytics_beacon import (
    BEACON_KIND_INTERACTION,
    BEACON_KIND_PAGE_VIEW,
    TRACKING_METHOD_LINK,
    TRACKING_METHOD_PAGE,
    build_structured_beacon_record,
    check_link_tracking_in_payload,
    classify_ss_beacon,
    extract_rsid_from_ss_url,
    is_link_tracking_beacon,
    is_page_view_beacon,
    parse_ss_beacon,
)


def test_page_view_beacon_has_no_pe():
    url = "https://metrics.example.com/b/ss/rsid/1?pageName=Home&events=event1"
    parsed = parse_ss_beacon(url)
    assert parsed["pageName"] == "Home"
    assert parsed["pe"] == ""

    cls = classify_ss_beacon(url)
    assert cls["kind"] == BEACON_KIND_PAGE_VIEW
    assert cls["method"] == TRACKING_METHOD_PAGE
    assert is_page_view_beacon(url) is True
    assert is_link_tracking_beacon(url) is False


def test_custom_link_beacon_is_interaction():
    url = (
        "https://metrics.example.com/b/ss/rsid/1?"
        "pe=lnk_o&pev2=Add+To+Cart&events=event10&eVar1=Product+A"
    )
    cls = classify_ss_beacon(url)
    assert cls["kind"] == BEACON_KIND_INTERACTION
    assert cls["method"] == TRACKING_METHOD_LINK
    assert cls["link_type"] == "o"
    assert cls["interaction"] == "Add To Cart"

    has_link, label = check_link_tracking_in_payload(url)
    assert has_link is True
    assert label == "lnk_o (Custom Link)"


def test_download_and_exit_link_types():
    download = "https://metrics.example.com/b/ss/rsid/1?pe=lnk_d&pev2=PDF+Download"
    exit_link = "https://metrics.example.com/b/ss/rsid/1?pe=lnk_e&pev2=External+Link"

    assert classify_ss_beacon(download)["link_type"] == "d"
    assert classify_ss_beacon(exit_link)["link_type"] == "e"

    assert check_link_tracking_in_payload(download) == (True, "lnk_d (Download Link)")
    assert check_link_tracking_in_payload(exit_link) == (True, "lnk_e (Exit Link)")


def test_post_body_parameters_are_parsed():
    url = "https://metrics.example.com/b/ss/rsid/1"
    body = "pageName=Home&events=event5&pe=lnk_o&pev2=Signup+Click"
    cls = classify_ss_beacon(url, body)
    assert cls["kind"] == BEACON_KIND_INTERACTION
    assert cls["interaction"] == "Signup Click"


def test_scroll_link_hit_is_interaction_not_page_view():
    url = "https://x.sc.omtrdc.net/b/ss/rsid/1?ns=1&pev2=scroll%2075&pe=lnk_o"
    assert is_page_view_beacon(url) is False
    assert is_link_tracking_beacon(url) is True


def test_parse_ss_beacon_extracts_props_rsid_and_page_url():
    url = (
        "https://metrics.example.com/b/ss/site-prod,site-dev/1?"
        "pageName=Products&g=https%3A%2F%2Fexample.com%2Fproducts&"
        "c1=Header&v2=Newsletter&products=;SKU1;;;event10=1"
    )
    parsed = parse_ss_beacon(url)
    assert parsed["reportSuites"] == ["site-prod", "site-dev"]
    assert parsed["g"] == "https://example.com/products"
    assert parsed["props"]["c1"] == "Header"
    assert parsed["evars"]["v2"] == "Newsletter"
    assert parsed["products"] == ";SKU1;;;event10=1"


def test_build_structured_beacon_record_includes_classification():
    url = "https://metrics.example.com/b/ss/rsid/1?pe=lnk_o&pev2=Form+Start"
    record = build_structured_beacon_record(url)
    assert record["kind"] == BEACON_KIND_INTERACTION
    assert record["interaction"] == "Form Start"
    assert extract_rsid_from_ss_url(url) == ["rsid"]
