"""CDP data-layer collector via Runtime.evaluate (Phase 2 / E2-S3)."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence

from core.browser.cdp_network_collector import redact_mapping
from core.contract.data_layer_globals import KNOWN_DATA_LAYER_GLOBALS

_READ_DATA_LAYERS_JS = r"""
(() => {
  const names = %NAMES%;
  const MAX_ARRAY = 100;
  const MAX_KEYS = 100;
  const MAX_STRING = 4000;
  const REDACTED_KEYS = /(?:password|passwd|secret|token|authorization|cookie|email|phone|ssn|credit.?card|account.?number)/i;

  const sanitize = (value, depth, seen) => {
    if (depth > 8) return "[TRUNCATED_DEPTH]";
    if (value === null || typeof value === "boolean" || typeof value === "number") {
      return Number.isFinite(value) || typeof value !== "number" ? value : String(value);
    }
    if (typeof value === "string") {
      return value.length > MAX_STRING ? value.slice(0, MAX_STRING) + "[TRUNCATED]" : value;
    }
    if (typeof value !== "object") return null;
    if (seen.has(value)) return "[CIRCULAR]";
    seen.add(value);
    if (Array.isArray(value)) {
      const out = value.slice(0, MAX_ARRAY).map((item) => sanitize(item, depth + 1, seen));
      seen.delete(value);
      return out;
    }
    const out = {};
    for (const key of Object.keys(value).slice(0, MAX_KEYS)) {
      out[key] = REDACTED_KEYS.test(key) ? "[REDACTED]" : sanitize(value[key], depth + 1, seen);
    }
    seen.delete(value);
    return out;
  };

  const layers = {};
  for (const name of names) {
    try {
      const raw = window[name];
      if (typeof raw === "undefined") {
        layers[name] = { present: false, value: null };
      } else {
        layers[name] = { present: true, value: sanitize(raw, 0, new WeakSet()) };
      }
    } catch (e) {
      layers[name] = { present: false, error: String(e && e.message || e) };
    }
  }
  return JSON.stringify(layers);
})()
"""


def build_read_data_layers_script(names: Sequence[str]) -> str:
    payload = json.dumps(list(names))
    return _READ_DATA_LAYERS_JS.replace("%NAMES%", payload)


class CdpDataLayerCollector:
    """Reads configured browser data-layer globals through CDP evaluate."""

    def __init__(
        self,
        *,
        page_id: str = "",
        interaction_id: str = "",
        namespaces: Optional[Sequence[str]] = None,
    ) -> None:
        self.page_id = str(page_id or "")
        self.interaction_id = str(interaction_id or "")
        self.namespaces = list(namespaces or KNOWN_DATA_LAYER_GLOBALS)
        self.snapshots: List[Dict[str, Any]] = []

    async def read(self, tab: Any) -> Dict[str, Any]:
        script = build_read_data_layers_script(self.namespaces)
        raw = await tab.evaluate(script)
        parsed: Dict[str, Any] = {}
        if isinstance(raw, str):
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, dict):
                    parsed = loaded
            except json.JSONDecodeError:
                parsed = {}
        elif isinstance(raw, dict):
            parsed = raw

        sanitized = redact_mapping(parsed) if parsed else {}
        snapshot = {
            "page_id": self.page_id,
            "interaction_id": self.interaction_id,
            "layers": sanitized,
        }
        self.snapshots.append(snapshot)
        return snapshot

    def summary(self) -> Dict[str, Any]:
        present = []
        latest = self.snapshots[-1]["layers"] if self.snapshots else {}
        if isinstance(latest, dict):
            for name, info in latest.items():
                if isinstance(info, dict) and info.get("present"):
                    present.append(name)
        return {
            "snapshot_count": len(self.snapshots),
            "present_namespaces": present,
            "page_id": self.page_id,
            "interaction_id": self.interaction_id,
        }
