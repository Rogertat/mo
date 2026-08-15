"""Detect when a site served a bot/security BLOCK page instead of its real content.

Why this exists: a block page (Akamai "Access Denied", Cloudflare "Just a moment…",
PerimeterX/DataDome CAPTCHA, Incapsula "Request unsuccessful") loads *successfully* —
it is a real HTML page, just not the site. Detection code then finds zero analytics
and the UI silently shows "no tools", which is indistinguishable from a site that
genuinely has no analytics. This module tells the two apart so we can say so.

`classify_block(...)` is a PURE function (easy to unit-test) taking already-gathered
signals. `detect_block_from_page(...)` is the async helper that gathers those signals
from a Playwright page + its navigation response.

Everything here is defensive: a detection failure must never break a scan or audit.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional


LABEL_PERIMETERX_HUMAN = "PerimeterX / HUMAN"
LABEL_IMPERVA_INCAPSULA = "Imperva Incapsula"
LABEL_A_CAPTCHA_CHALLENGE = "a CAPTCHA challenge"

logger = logging.getLogger(__name__)

# HTTP statuses that, for the MAIN document, almost always mean "you were blocked"
# rather than a normal page. (404 is excluded — that's a real 'not found', not a block.)
BLOCK_STATUS_CODES = {401, 403, 407, 429, 503}

# Title / body phrases that identify an interstitial block or challenge page.
_BLOCK_PHRASES = (
    "access denied",
    "access to this page has been denied",
    "you have been blocked",
    "you don't have permission to access",
    "just a moment",  # Cloudflare challenge
    "attention required",  # Cloudflare block
    "checking your browser",
    "please verify you are a human",
    "are you a robot",
    "verify you are human",
    "security check",
    "pardon our interruption",  # PerimeterX / HUMAN
    "request unsuccessful",  # Imperva Incapsula
    "bot detection",
    "unusual traffic",
    "this request seems a bit unusual",  # DataDome
    "ip address has been blocked",
    "our systems have detected unusual",
    "forbidden",
)

# Security-vendor fingerprints -> friendly vendor name. Matched against the page's
# combined title+body+headers blob (lowercased).
_VENDOR_FINGERPRINTS = (
    ("cloudflare", "Cloudflare"),
    ("cf-ray", "Cloudflare"),
    ("cf-browser-verification", "Cloudflare"),
    ("akamai", "Akamai"),
    ("reference #", "Akamai"),  # Akamai "Access Denied" shows "Reference #..."
    ("errors.edgesuite.net", "Akamai"),
    ("perimeterx", LABEL_PERIMETERX_HUMAN),
    ("_px", LABEL_PERIMETERX_HUMAN),
    ("px-captcha", LABEL_PERIMETERX_HUMAN),
    ("datadome", "DataDome"),
    ("incapsula", LABEL_IMPERVA_INCAPSULA),
    ("incap_ses", LABEL_IMPERVA_INCAPSULA),
    ("_incapsula_", LABEL_IMPERVA_INCAPSULA),
    ("imperva", "Imperva"),
    ("distil", "Distil Networks"),
    ("captcha", LABEL_A_CAPTCHA_CHALLENGE),
    ("recaptcha", LABEL_A_CAPTCHA_CHALLENGE),
    ("hcaptcha", LABEL_A_CAPTCHA_CHALLENGE),
)

# Below this body length, a page that also trips a block phrase is almost certainly
# an interstitial (real homepages are far larger).
_SMALL_BODY_CHARS = 1500


@dataclass
class BlockResult:
    blocked: bool
    reason: Optional[str] = None
    vendor: Optional[str] = None
    status: Optional[int] = None

    def to_dict(self) -> dict:
        return {
            "page_blocked": self.blocked,
            "block_reason": self.reason,
            "block_vendor": self.vendor,
            "block_status": self.status,
        }


def _find_vendor(blob: str) -> Optional[str]:
    for needle, name in _VENDOR_FINGERPRINTS:
        if needle in blob:
            return name
    return None


def _matched_phrase(blob: str) -> Optional[str]:
    for phrase in _BLOCK_PHRASES:
        if phrase in blob:
            return phrase
    return None


def classify_block(
    *,
    status: Optional[int] = None,
    title: str = "",
    body_text: str = "",
    headers_blob: str = "",
    body_len: Optional[int] = None,
) -> BlockResult:
    """Decide whether the gathered signals describe a bot/security block page.

    Precedence:
      1. A block HTTP status on the main document (403/429/503/401/407) -> blocked.
      2. A known block phrase in the title -> blocked (strong signal).
      3. A block phrase anywhere + a tiny body -> blocked (interstitial).
    Vendor is best-effort from fingerprints in title/body/headers.
    """
    title_l = (title or "").strip().lower()
    body_l = (body_text or "").strip().lower()
    headers_l = (headers_blob or "").strip().lower()
    blob = " ".join((title_l, body_l, headers_l))
    if body_len is None:
        body_len = len(body_l)
    vendor = _find_vendor(blob)

    # 1) HTTP status is the most reliable signal for the MAIN document.
    if status in BLOCK_STATUS_CODES:
        phrase = _matched_phrase(blob)
        reason = f"Site returned HTTP {status}"
        if vendor:
            reason += f" from {vendor}"
        reason += " — its bot protection refused automated access."
        if phrase:
            reason += f' (page said "{phrase}")'
        return BlockResult(True, reason=reason, vendor=vendor, status=status)

    # 2) Explicit block phrase in the TITLE — e.g. "Access Denied", "Just a moment...".
    title_phrase = _matched_phrase(title_l)
    if title_phrase:
        reason = f'Block page detected (title: "{title.strip()[:80]}")'
        if vendor:
            reason += f" — looks like {vendor}."
        else:
            reason += " — the site's bot protection blocked automated access."
        return BlockResult(True, reason=reason, vendor=vendor, status=status)

    # 3) Block phrase anywhere + suspiciously small page = interstitial challenge.
    body_phrase = _matched_phrase(body_l)
    if body_phrase and body_len <= _SMALL_BODY_CHARS:
        reason = (
            f'Likely block/challenge page (short page mentioning "{body_phrase}")'
        )
        if vendor:
            reason += f" — looks like {vendor}."
        return BlockResult(True, reason=reason, vendor=vendor, status=status)

    return BlockResult(False, status=status)


async def detect_block_from_page(page, response=None) -> BlockResult:
    """Gather block signals from a live Playwright page + its navigation response.

    ``response`` is the object returned by ``page.goto`` (may be None on some flows).
    Never raises — returns BlockResult(False) if anything goes wrong.
    """
    status: Optional[int] = None
    headers_blob = ""
    try:
        if response is not None:
            try:
                status = response.status
            except Exception:
                status = None
            try:
                headers = response.headers or {}
                # Security vendors leave fingerprints in response headers.
                keys = ("server", "x-cdn", "x-powered-by", "set-cookie", "cf-ray")
                headers_blob = " ".join(
                    str(headers.get(k, "")) for k in keys
                )
            except Exception:
                headers_blob = ""
    except Exception:
        status = None

    title = ""
    body_text = ""
    try:
        title = await page.title()
    except Exception:
        title = ""
    try:
        body_text = await page.evaluate(
            "() => (document.body ? document.body.innerText : '').slice(0, 4000)"
        )
    except Exception:
        body_text = ""

    try:
        return classify_block(
            status=status,
            title=title,
            body_text=body_text,
            headers_blob=headers_blob,
        )
    except Exception as exc:
        logger.debug("block classification failed: %s", exc)
        return BlockResult(False, status=status)
