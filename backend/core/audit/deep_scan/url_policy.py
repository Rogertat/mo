"""Deep Scan URL normalization and eligibility policy (Phase 3 / E3-S1).

Deterministic URL identity so the same page is not audited repeatedly.
Additive and pure — does not change the live crawler until callers opt in.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, Iterable, Optional, Set
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

DEFAULT_TRACKING_PARAMS: FrozenSet[str] = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "utm_id",
        "gclid",
        "fbclid",
        "msclkid",
        "mc_cid",
        "mc_eid",
        "_ga",
        "_gl",
        "yclid",
    }
)

# Common pagination query keys stripped for dedupe (does not affect allowlist keep-set).
DEFAULT_PAGINATION_PARAMS: FrozenSet[str] = frozenset({"page", "p", "offset"})

# ISO-ish language/locale path prefixes commonly used for localized sites.
DEFAULT_LOCALE_PREFIXES: FrozenSet[str] = frozenset(
    {
        "en",
        "en-us",
        "en-gb",
        "fr",
        "fr-fr",
        "fr-ca",
        "de",
        "de-de",
        "es",
        "es-es",
        "es-mx",
        "it",
        "pt",
        "pt-br",
        "nl",
        "ja",
        "ko",
        "zh",
        "zh-cn",
        "zh-tw",
        "ar",
        "hi",
        "ru",
    }
)


@dataclass(frozen=True)
class UrlPolicy:
    """Same-domain crawl policy with tracking-param and size limits."""

    same_domain_only: bool = True
    strip_www: bool = True
    remove_fragments: bool = True
    tracking_params: FrozenSet[str] = DEFAULT_TRACKING_PARAMS
    query_allowlist: Optional[FrozenSet[str]] = None
    pagination_params: FrozenSet[str] = DEFAULT_PAGINATION_PARAMS
    strip_pagination_params: bool = True
    strip_locale_prefixes: bool = False
    locale_prefixes: FrozenSet[str] = DEFAULT_LOCALE_PREFIXES
    max_url_length: int = 2048
    max_path_segments: int = 32
    allowed_schemes: FrozenSet[str] = frozenset({"http", "https"})

    def normalize_host(self, host: str) -> str:
        host = (host or "").strip().lower()
        if self.strip_www and host.startswith("www."):
            return host[4:]
        return host

    def _strip_locale_path(self, path: str) -> str:
        """Remove a leading locale segment when configured (e.g. /en/about → /about)."""
        if not self.strip_locale_prefixes:
            return path
        segments = [s for s in (path or "/").split("/") if s]
        if not segments:
            return path or "/"
        first = segments[0].lower()
        if first not in self.locale_prefixes:
            return path or "/"
        rest = segments[1:]
        if not rest:
            return "/"
        return "/" + "/".join(rest)

    def normalize(self, url: str) -> str:
        """Return a canonical URL identity string (empty if invalid)."""
        raw = str(url or "").strip()
        if not raw:
            return ""
        if "://" not in raw:
            raw = f"https://{raw}"

        parsed = urlparse(raw)
        scheme = (parsed.scheme or "https").lower()
        if scheme not in self.allowed_schemes:
            return ""

        host = self.normalize_host(parsed.hostname or "")
        if not host:
            return ""

        # Drop default ports.
        netloc = host
        if parsed.port and not (
            (scheme == "http" and parsed.port == 80)
            or (scheme == "https" and parsed.port == 443)
        ):
            netloc = f"{host}:{parsed.port}"

        path = parsed.path or "/"
        if path != "/" and path.endswith("/"):
            path = path.rstrip("/")

        path = self._strip_locale_path(path)
        if path != "/" and path.endswith("/"):
            path = path.rstrip("/")

        segments = [s for s in path.split("/") if s]
        if len(segments) > self.max_path_segments:
            return ""

        query_pairs = parse_qsl(parsed.query, keep_blank_values=True)
        cleaned_pairs = []
        for key, value in query_pairs:
            lower = key.lower()
            if lower in self.tracking_params:
                continue
            if self.strip_pagination_params and lower in self.pagination_params:
                continue
            if self.query_allowlist is not None and lower not in self.query_allowlist:
                continue
            cleaned_pairs.append((key, value))
        query = urlencode(cleaned_pairs, doseq=True)

        fragment = "" if self.remove_fragments else (parsed.fragment or "")
        normalized = urlunparse((scheme, netloc, path or "/", "", query, fragment))
        if len(normalized) > self.max_url_length:
            return ""
        return normalized

    def is_same_domain(self, candidate: str, entry: str) -> bool:
        cand = urlparse(self.normalize(candidate) or candidate)
        base = urlparse(self.normalize(entry) or entry)
        return self.normalize_host(cand.hostname or "") == self.normalize_host(
            base.hostname or ""
        )

    def is_eligible(self, candidate: str, *, entry_url: str) -> bool:
        normalized = self.normalize(candidate)
        if not normalized:
            return False
        if self.same_domain_only and not self.is_same_domain(normalized, entry_url):
            return False
        # Soft-exclude common non-content paths.
        path = (urlparse(normalized).path or "").lower()
        blocked_suffixes = (
            ".pdf",
            ".zip",
            ".jpg",
            ".jpeg",
            ".png",
            ".gif",
            ".svg",
            ".css",
            ".js",
            ".map",
            ".ico",
            ".xml",
            ".json",
        )
        if any(path.endswith(sfx) for sfx in blocked_suffixes):
            return False
        return True

    def filter_urls(
        self,
        urls: Iterable[str],
        *,
        entry_url: str,
        limit: Optional[int] = None,
    ) -> list[str]:
        """Normalize, dedupe, and filter URLs; preserve first-seen order."""
        seen: Set[str] = set()
        out: list[str] = []
        for raw in urls:
            if not self.is_eligible(raw, entry_url=entry_url):
                continue
            normalized = self.normalize(raw)
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            out.append(normalized)
            if limit is not None and len(out) >= limit:
                break
        return out


DEFAULT_URL_POLICY = UrlPolicy()
