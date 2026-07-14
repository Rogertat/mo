"""Tests for bot/security block-page detection (services.block_detection)."""

from core.interaction.block_detection import BlockResult, classify_block


def test_akamai_access_denied_403():
    r = classify_block(
        status=403,
        title="Access Denied",
        body_text="You don't have permission to access ... Reference #18.abc on server",
    )
    assert r.blocked is True
    assert r.status == 403
    assert r.vendor == "Akamai"
    assert "403" in r.reason


def test_cloudflare_just_a_moment_challenge():
    r = classify_block(
        status=503,
        title="Just a moment...",
        body_text="Checking your browser before accessing. cf-ray: 123",
    )
    assert r.blocked is True
    assert r.vendor == "Cloudflare"


def test_429_rate_limited_is_block():
    r = classify_block(status=429, title="Too Many Requests", body_text="unusual traffic")
    assert r.blocked is True
    assert r.status == 429


def test_block_phrase_in_title_without_status():
    # Some walls return 200 with a block interstitial.
    r = classify_block(status=200, title="Access to this page has been denied", body_text="x" * 50)
    assert r.blocked is True
    assert "Block page detected" in r.reason


def test_small_body_with_phrase_is_block():
    r = classify_block(
        status=200,
        title="Security Check",
        body_text="Please verify you are a human to continue.",
        body_len=120,
    )
    assert r.blocked is True


def test_phrase_in_large_body_is_not_block():
    # A real page can mention "forbidden" in content; large body + 200 => not a block.
    big = "welcome to our site. " * 500 + " nothing forbidden here "
    r = classify_block(status=200, title="Marriott | Hotels", body_text=big)
    assert r.blocked is False


def test_normal_200_page_not_blocked():
    r = classify_block(
        status=200,
        title="IBM - United States",
        body_text="Explore products and services. " * 100,
    )
    assert r.blocked is False
    assert r.status == 200


def test_404_is_not_a_block():
    r = classify_block(status=404, title="Page Not Found", body_text="The page you requested was not found")
    assert r.blocked is False


def test_datadome_interstitial():
    r = classify_block(
        status=403,
        title="",
        body_text="This request seems a bit unusual, so we need to confirm ... datadome",
    )
    assert r.blocked is True
    assert r.vendor == "DataDome"


def test_incapsula_request_unsuccessful():
    r = classify_block(
        status=403,
        title="",
        body_text="Request unsuccessful. Incapsula incident ID: 123-456",
        headers_blob="set-cookie: incap_ses_1=abc",
    )
    assert r.blocked is True
    assert r.vendor == "Imperva Incapsula"


def test_vendor_from_headers_blob():
    r = classify_block(
        status=403,
        title="Access Denied",
        body_text="denied",
        headers_blob="server: cloudflare\ncf-ray: 88ff",
    )
    assert r.blocked is True
    # Cloudflare fingerprint present in headers.
    assert r.vendor == "Cloudflare"


def test_to_dict_shape():
    d = BlockResult(True, reason="r", vendor="Akamai", status=403).to_dict()
    assert d == {
        "page_blocked": True,
        "block_reason": "r",
        "block_vendor": "Akamai",
        "block_status": 403,
    }


def test_empty_signals_not_blocked():
    r = classify_block()
    assert r.blocked is False
    assert r.to_dict()["page_blocked"] is False
