from services.advanced_analytics_audit_engine import (
    _extract_pagenames_from_ss_beacon_url,
    _extract_rsids_from_ss_beacon_url,
)


def test_extract_rsid_from_xerabank_beacon_url():
    url = (
        "https://ageo1xxsincid7329.112.2o7.net/b/ss/ageo1xxsincid7329/1/"
        "JS-2.27.0-LGU4/s34496643527761?AQB=1&pe=lnk_e"
    )
    assert _extract_rsids_from_ss_beacon_url(url) == ["ageo1xxsincid7329"]


def test_extract_pagename_from_beacon_query():
    url = "https://example.112.2o7.net/b/ss/rsid1/1/JS-2.27.0/s123?pageName=home%3Alanding"
    assert _extract_pagenames_from_ss_beacon_url(url) == ["home:landing"]
