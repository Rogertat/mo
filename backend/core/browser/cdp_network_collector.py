"""CDP network / beacon evidence collector (Phase 2 / E2-S3)."""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from core.audit.cdp_slice.beacon import classify_platform

_REDACT_KEY_RE = re.compile(
    r"(?:password|passwd|secret|token|authorization|cookie|email|phone|ssn|"
    r"credit.?card|account.?number|api[_-]?key|access[_-]?key)",
    re.IGNORECASE,
)

SENDBEACON_AND_FETCH_HOOK = r"""
(() => {
  if (window.__cdpCollectorBeaconPatched) return true;
  window.__cdpCollectorBeaconPatched = true;
  window.__cdpCollectorBeaconCapture = window.__cdpCollectorBeaconCapture || [];

  function pushEntry(url, body, source) {
    try {
      window.__cdpCollectorBeaconCapture.push({
        url: String(url || ""),
        body: typeof body === "string" ? body : "",
        t: Date.now(),
        source: source || "hook"
      });
    } catch (e) {}
  }

  try {
    if (navigator.sendBeacon) {
      var origBeacon = navigator.sendBeacon.bind(navigator);
      navigator.sendBeacon = function(url, data) {
        var entry = { url: String(url || ""), body: "", t: Date.now(), source: "sendBeacon" };
        window.__cdpCollectorBeaconCapture.push(entry);
        try {
          if (typeof data === "string") {
            entry.body = data;
          } else if (data && typeof data.text === "function") {
            Promise.resolve(data.text()).then(function(t) { entry.body = t || ""; }).catch(function() {});
          } else if (data instanceof ArrayBuffer) {
            entry.body = new TextDecoder("utf-8").decode(new Uint8Array(data));
          } else if (data && data.buffer instanceof ArrayBuffer) {
            entry.body = new TextDecoder("utf-8").decode(data);
          } else if (typeof URLSearchParams !== "undefined" && data instanceof URLSearchParams) {
            entry.body = data.toString();
          }
        } catch (e) {}
        return origBeacon(url, data);
      };
    }
  } catch (e) {}

  try {
    if (window.fetch) {
      var origFetch = window.fetch.bind(window);
      window.fetch = function(input, init) {
        try {
          var url = (typeof input === "string") ? input : ((input && input.url) || "");
          var body = init && init.body;
          var keepalive = !!(init && init.keepalive);
          if (typeof body === "string" && (keepalive || String(url).indexOf("/ee/") !== -1 || String(url).indexOf("/b/ss/") !== -1 || String(url).indexOf("collect") !== -1)) {
            pushEntry(url, body, keepalive ? "fetch_keepalive" : "fetch");
          }
        } catch (e) {}
        return origFetch(input, init);
      };
    }
  } catch (e) {}

  return true;
})();
"""


def redact_sensitive_value(key: str, value: Any) -> Any:
    if _REDACT_KEY_RE.search(str(key or "")):
        return "[REDACTED]"
    return value


def redact_mapping(payload: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in payload.items():
        if isinstance(value, dict):
            out[key] = redact_mapping(value)
        elif isinstance(value, list):
            out[key] = [
                redact_mapping(item) if isinstance(item, dict) else redact_sensitive_value(key, item)
                for item in value[:100]
            ]
        else:
            out[key] = redact_sensitive_value(key, value)
    return out


def redact_url(url: str) -> str:
    try:
        parsed = urlparse(str(url or ""))
        pairs = []
        for key, value in parse_qsl(parsed.query, keep_blank_values=True):
            pairs.append((key, "[REDACTED]" if _REDACT_KEY_RE.search(key) else value))
        return urlunparse(parsed._replace(query=urlencode(pairs, doseq=True)))
    except Exception:
        return str(url or "")


def redact_body(body: str) -> str:
    text = str(body or "")
    if not text:
        return ""
    # Best-effort query-string style redaction for Adobe AA bodies.
    if "=" in text and "&" in text and not text.lstrip().startswith(("{", "[")):
        try:
            pairs = []
            for key, value in parse_qsl(text, keep_blank_values=True):
                pairs.append((key, "[REDACTED]" if _REDACT_KEY_RE.search(key) else value))
            return urlencode(pairs, doseq=True)
        except Exception:
            return text[:4000]
    return text[:4000]


def _headers_dict(headers: Any) -> Dict[str, str]:
    if headers is None:
        return {}
    if isinstance(headers, dict):
        return {str(k): str(v) for k, v in headers.items()}
    out: Dict[str, str] = {}
    try:
        for item in headers:
            name = getattr(item, "name", None)
            value = getattr(item, "value", None)
            if name is None and isinstance(item, (list, tuple)) and len(item) >= 2:
                name, value = item[0], item[1]
            if name is not None:
                out[str(name)] = str(value or "")
    except Exception:
        pass
    return redact_mapping(out)  # type: ignore[arg-type]


class CdpNetworkCollector:
    """Captures Network.requestWillBeSent + in-page beacon/fetch hooks."""

    def __init__(
        self,
        *,
        page_id: str = "",
        interaction_id: str = "",
        bucket: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        self.page_id = str(page_id or "")
        self.interaction_id = str(interaction_id or "")
        self.requests: List[Dict[str, Any]] = bucket if bucket is not None else []
        self._attached = False

    def _stamp(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        entry["page_id"] = self.page_id
        entry["interaction_id"] = self.interaction_id
        return entry

    def record_request(
        self,
        *,
        url: str,
        method: str = "GET",
        headers: Optional[Dict[str, str]] = None,
        post_data: str = "",
        initiator: Any = None,
        frame_id: str = "",
        redirect_status: Any = None,
        timing: Any = None,
        source: str = "cdp",
        request_id: str = "",
    ) -> Dict[str, Any]:
        platform = classify_platform(url)
        entry = self._stamp(
            {
                "url": redact_url(url),
                "method": str(method or "GET").upper(),
                "headers": headers or {},
                "body": redact_body(post_data),
                "post_data": redact_body(post_data),
                "initiator": str(initiator or ""),
                "frame_id": str(frame_id or ""),
                "redirect_status": redirect_status,
                "timing": timing,
                "platform": platform,
                "source": source,
                "request_id": str(request_id or ""),
                "t": time.time(),
                "ts_ms": int(time.time() * 1000),
            }
        )
        self.requests.append(entry)
        return entry

    async def install_hooks(self, tab: Any) -> None:
        from nodriver import cdp

        await tab.send(
            cdp.page.add_script_to_evaluate_on_new_document(source=SENDBEACON_AND_FETCH_HOOK)
        )
        await tab.evaluate(SENDBEACON_AND_FETCH_HOOK)

    async def attach(self, tab: Any) -> None:
        from nodriver import cdp

        await tab.send(cdp.network.enable())

        def on_request(event: Any) -> None:
            request = getattr(event, "request", None)
            url = str(getattr(request, "url", "") or "")
            method = str(getattr(request, "method", "") or "GET")
            body = str(getattr(request, "post_data", "") or "")
            headers = _headers_dict(getattr(request, "headers", None))
            initiator = getattr(event, "initiator", None)
            initiator_type = getattr(initiator, "type", initiator) if initiator is not None else ""
            frame_id = str(getattr(event, "frame_id", "") or "")
            redirect = getattr(event, "redirect_response", None)
            redirect_status = getattr(redirect, "status", None) if redirect is not None else None
            request_id = str(getattr(event, "request_id", "") or "")
            self.record_request(
                url=url,
                method=method,
                headers=headers,
                post_data=body,
                initiator=initiator_type,
                frame_id=frame_id,
                redirect_status=redirect_status,
                source="cdp",
                request_id=request_id,
            )

        tab.add_handler(cdp.network.RequestWillBeSent, on_request)
        self._attached = True

    async def drain_hooks(self, tab: Any) -> int:
        import json

        raw = await tab.evaluate("JSON.stringify(window.__cdpCollectorBeaconCapture || [])")
        if not isinstance(raw, str):
            # Fall back to legacy cdp_slice capture global used by runtime hooks.
            raw = await tab.evaluate("JSON.stringify(window.__cdpAuditBeaconCapture || [])")
        if not isinstance(raw, str):
            return 0
        try:
            items = json.loads(raw)
        except json.JSONDecodeError:
            return 0
        if not isinstance(items, list):
            return 0
        added = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            url = str(item.get("url") or "")
            body = str(item.get("body") or "")
            platform = classify_platform(url)
            if not platform and not url:
                continue
            self.record_request(
                url=url,
                method="POST",
                post_data=body,
                source=str(item.get("source") or "hook"),
            )
            added += 1
        await tab.evaluate(
            "window.__cdpCollectorBeaconCapture = []; "
            "window.__cdpAuditBeaconCapture = []; true;"
        )
        return added

    def qualifying_beacons(self) -> List[Dict[str, Any]]:
        return [row for row in self.requests if row.get("platform")]

    def summary(self) -> Dict[str, Any]:
        beacons = self.qualifying_beacons()
        by_platform: Dict[str, int] = {}
        for row in beacons:
            key = str(row.get("platform") or "unknown")
            by_platform[key] = by_platform.get(key, 0) + 1
        return {
            "request_count": len(self.requests),
            "beacon_count": len(beacons),
            "by_platform": by_platform,
            "page_id": self.page_id,
            "interaction_id": self.interaction_id,
        }
