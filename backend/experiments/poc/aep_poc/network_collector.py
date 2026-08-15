"""CDP Network collector focused on AEP Edge calls."""

from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from aep_poc.aep_detect import classify_aep_event, is_aep_tracking_url


@dataclass
class CapturedRequest:
    request_id: str
    url: str
    method: str
    post_data: str = ""
    resource_type: str = ""
    timestamp: float = 0.0
    is_aep: bool = False
    aep_meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class AepNetworkCollector:
    """Thread-safe store of network requests, with AEP filtering helpers."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._all: List[CapturedRequest] = []
        self._by_id: Dict[str, CapturedRequest] = {}

    def clear(self) -> None:
        with self._lock:
            self._all.clear()
            self._by_id.clear()

    def on_request_will_be_sent(self, event: Any) -> None:
        try:
            request = event.request
            request_id = str(getattr(event, "request_id", "") or "")
            url = str(getattr(request, "url", "") or "")
            method = str(getattr(request, "method", "") or "GET")
            post_data = str(getattr(request, "post_data", "") or "")
            resource_type = str(getattr(event, "type_", "") or getattr(event, "type", "") or "")
            is_aep = is_aep_tracking_url(url)
            meta = classify_aep_event(post_data) if is_aep else {}
            item = CapturedRequest(
                request_id=request_id,
                url=url,
                method=method,
                post_data=post_data,
                resource_type=resource_type,
                timestamp=time.time(),
                is_aep=is_aep,
                aep_meta=meta,
            )
            with self._lock:
                self._all.append(item)
                if request_id:
                    self._by_id[request_id] = item
        except Exception:
            return

    def all_requests(self) -> List[CapturedRequest]:
        with self._lock:
            return list(self._all)

    def aep_requests(self, *, since: Optional[float] = None) -> List[CapturedRequest]:
        with self._lock:
            items = [r for r in self._all if r.is_aep]
        if since is not None:
            items = [r for r in items if r.timestamp >= since]
        return items

    def wait_for_aep(
        self,
        *,
        since: float,
        timeout_s: float = 8.0,
        require_link_clicks: bool = False,
        poll_s: float = 0.2,
    ) -> List[CapturedRequest]:
        deadline = time.time() + max(0.5, timeout_s)
        while time.time() < deadline:
            hits = self.aep_requests(since=since)
            if require_link_clicks:
                hits = [r for r in hits if r.aep_meta.get("has_link_clicks")]
            if hits:
                return hits
            time.sleep(poll_s)
        return self.aep_requests(since=since)
