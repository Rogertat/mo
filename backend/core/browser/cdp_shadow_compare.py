"""Playwright vs CDP shadow comparison harness (Phase 2 / E2-S5)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set
from urllib.parse import urlparse

from core.browser.cdp_config import load_cdp_config
from env_defaults import env_cdp_shadow_mode

logger = logging.getLogger(__name__)


@dataclass
class ShadowDiff:
    field: str
    playwright: Any
    cdp: Any
    severity: str = "info"

    def as_dict(self) -> Dict[str, Any]:
        return {
            "field": self.field,
            "playwright": self.playwright,
            "cdp": self.cdp,
            "severity": self.severity,
        }


@dataclass
class ShadowCompareResult:
    matched: bool
    diffs: List[ShadowDiff] = field(default_factory=list)
    playwright_summary: Dict[str, Any] = field(default_factory=dict)
    cdp_summary: Dict[str, Any] = field(default_factory=dict)
    elapsed_delta_ms: float = 0.0

    def as_dict(self) -> Dict[str, Any]:
        return {
            "matched": self.matched,
            "diffs": [d.as_dict() for d in self.diffs],
            "playwright_summary": self.playwright_summary,
            "cdp_summary": self.cdp_summary,
            "elapsed_delta_ms": self.elapsed_delta_ms,
        }


def _normalize_url(url: str) -> str:
    try:
        parsed = urlparse(str(url or ""))
        return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/").lower()
    except Exception:
        return str(url or "").strip().lower()


def _request_urls(evidence: Dict[str, Any]) -> List[str]:
    requests = evidence.get("requests") or evidence.get("beacons") or []
    urls: List[str] = []
    if isinstance(requests, list):
        for row in requests:
            if isinstance(row, dict):
                urls.append(_normalize_url(str(row.get("url") or "")))
            elif isinstance(row, str):
                urls.append(_normalize_url(row))
    return [u for u in urls if u]


def _bodies(evidence: Dict[str, Any]) -> List[str]:
    requests = evidence.get("requests") or evidence.get("beacons") or []
    out: List[str] = []
    if not isinstance(requests, list):
        return out
    for row in requests:
        if not isinstance(row, dict):
            continue
        body = str(row.get("body") or row.get("post_data") or "").strip()
        if body:
            out.append(body[:500])
    return out


def _data_layer_keys(evidence: Dict[str, Any]) -> Set[str]:
    layers = evidence.get("data_layers") or evidence.get("data_layer") or {}
    if not isinstance(layers, dict):
        return set()
    present = set()
    for name, info in layers.items():
        if isinstance(info, dict) and info.get("present"):
            present.add(str(name))
        elif info not in (None, False, {}):
            present.add(str(name))
    return present


def _frame_ids(evidence: Dict[str, Any]) -> Set[str]:
    frames = evidence.get("frames") or []
    out: Set[str] = set()
    if isinstance(frames, list):
        for item in frames:
            if isinstance(item, dict):
                fid = str(item.get("frame_id") or item.get("id") or "").strip()
                if fid:
                    out.add(fid)
            elif item:
                out.add(str(item))
    for row in evidence.get("requests") or []:
        if isinstance(row, dict):
            fid = str(row.get("frame_id") or "").strip()
            if fid:
                out.add(fid)
    return out


def _errors(evidence: Dict[str, Any]) -> List[str]:
    errs = evidence.get("errors") or []
    if isinstance(errs, list):
        return [str(e) for e in errs]
    if errs:
        return [str(errs)]
    return []


def summarize_evidence(evidence: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    evidence = evidence if isinstance(evidence, dict) else {}
    urls = _request_urls(evidence)
    return {
        "request_count": len(urls),
        "unique_urls": sorted(set(urls)),
        "body_count": len(_bodies(evidence)),
        "data_layer_namespaces": sorted(_data_layer_keys(evidence)),
        "frame_count": len(_frame_ids(evidence)),
        "screenshot_captured": bool((evidence.get("screenshot") or {}).get("captured"))
        if isinstance(evidence.get("screenshot"), dict)
        else bool(evidence.get("screenshot")),
        "error_count": len(_errors(evidence)),
        "elapsed_ms": float(evidence.get("elapsed_ms") or 0.0),
    }


def compare_evidence(
    playwright_evidence: Optional[Dict[str, Any]],
    cdp_evidence: Optional[Dict[str, Any]],
    *,
    max_body_mismatch: int = 5,
) -> ShadowCompareResult:
    pw = summarize_evidence(playwright_evidence)
    cdp = summarize_evidence(cdp_evidence)
    diffs: List[ShadowDiff] = []

    if pw["request_count"] != cdp["request_count"]:
        diffs.append(
            ShadowDiff(
                field="request_count",
                playwright=pw["request_count"],
                cdp=cdp["request_count"],
                severity="warn",
            )
        )

    pw_urls = set(pw["unique_urls"])
    cdp_urls = set(cdp["unique_urls"])
    missing_in_cdp = sorted(pw_urls - cdp_urls)
    missing_in_pw = sorted(cdp_urls - pw_urls)
    if missing_in_cdp:
        diffs.append(
            ShadowDiff(
                field="urls_missing_in_cdp",
                playwright=missing_in_cdp,
                cdp=[],
                severity="error",
            )
        )
    if missing_in_pw:
        diffs.append(
            ShadowDiff(
                field="urls_extra_in_cdp",
                playwright=[],
                cdp=missing_in_pw,
                severity="info",
            )
        )

    pw_bodies = set(_bodies(playwright_evidence or {}))
    cdp_bodies = set(_bodies(cdp_evidence or {}))
    body_missing = sorted(pw_bodies - cdp_bodies)[:max_body_mismatch]
    if body_missing:
        diffs.append(
            ShadowDiff(
                field="request_bodies_missing_in_cdp",
                playwright=body_missing,
                cdp=[],
                severity="warn",
            )
        )

    pw_layers = set(pw["data_layer_namespaces"])
    cdp_layers = set(cdp["data_layer_namespaces"])
    if pw_layers != cdp_layers:
        diffs.append(
            ShadowDiff(
                field="data_layer_namespaces",
                playwright=sorted(pw_layers),
                cdp=sorted(cdp_layers),
                severity="warn",
            )
        )

    if pw["frame_count"] != cdp["frame_count"]:
        diffs.append(
            ShadowDiff(
                field="frame_count",
                playwright=pw["frame_count"],
                cdp=cdp["frame_count"],
                severity="info",
            )
        )

    if pw["screenshot_captured"] != cdp["screenshot_captured"]:
        diffs.append(
            ShadowDiff(
                field="screenshot_captured",
                playwright=pw["screenshot_captured"],
                cdp=cdp["screenshot_captured"],
                severity="info",
            )
        )

    if pw["error_count"] != cdp["error_count"]:
        diffs.append(
            ShadowDiff(
                field="error_count",
                playwright=pw["error_count"],
                cdp=cdp["error_count"],
                severity="warn",
            )
        )

    elapsed_delta = abs(float(pw["elapsed_ms"]) - float(cdp["elapsed_ms"]))
    matched = not any(d.severity in {"error", "warn"} for d in diffs)
    return ShadowCompareResult(
        matched=matched,
        diffs=diffs,
        playwright_summary=pw,
        cdp_summary=cdp,
        elapsed_delta_ms=elapsed_delta,
    )


def shadow_mode_enabled() -> bool:
    try:
        if env_cdp_shadow_mode():
            return True
    except Exception:
        pass
    return bool(load_cdp_config().shadow_mode)


def run_shadow_compare(
    playwright_evidence: Optional[Dict[str, Any]],
    cdp_evidence: Optional[Dict[str, Any]],
    *,
    url: str = "",
    log: bool = True,
) -> Optional[ShadowCompareResult]:
    """Compare evidence when CDP_SHADOW_MODE is on. Never mutates persisted results."""
    if not shadow_mode_enabled():
        return None
    result = compare_evidence(playwright_evidence, cdp_evidence)
    if log:
        logger.info(
            "CDP shadow compare url=%s matched=%s diffs=%s elapsed_delta_ms=%.1f",
            url,
            result.matched,
            len(result.diffs),
            result.elapsed_delta_ms,
        )
        for diff in result.diffs:
            logger.info(
                "CDP shadow diff field=%s severity=%s pw=%s cdp=%s",
                diff.field,
                diff.severity,
                diff.playwright,
                diff.cdp,
            )
    return result


def aggregate_shadow_results(results: Sequence[ShadowCompareResult]) -> Dict[str, Any]:
    total = len(results)
    matched = sum(1 for r in results if r.matched)
    return {
        "total": total,
        "matched": matched,
        "mismatched": total - matched,
        "match_rate": (matched / total) if total else 1.0,
    }
