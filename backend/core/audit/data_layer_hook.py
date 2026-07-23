"""Playwright init script for Data Layer and Adobe Launch event capture."""

from __future__ import annotations

import json

from core.contract.data_layer_globals import NAMESPACE_DATA_LAYER, known_globals


def as_self_invoking_init_script(script: str) -> str:
    """Wrap a script so Playwright ``add_init_script`` executes it immediately.

    ``add_init_script`` evaluates the string as an expression. A bare ``() => {}``
    defines a function and discards it; an IIFE ``(() => {})()`` runs the hook body.
    """
    body = script.strip()
    if body.endswith("();") and (
        body.startswith("(() =>") or body.startswith("(function") or body.startswith("(async () =>")
    ):
        return script
    inner = body
    if inner.startswith("async () =>"):
        inner = inner[len("async () =>") :].strip()
    elif inner.startswith("() =>"):
        inner = inner[len("() =>") :].strip()
    return f"(() => {inner})();"


# Placeholders replaced from known_globals() / NAMESPACE_* when the script is finalized.
_KNOWN_GLOBALS_PLACEHOLDER = "__XDR_KNOWN_DATA_LAYER_GLOBALS__"
_GTM_DATA_LAYER_PLACEHOLDER = "__XDR_GTM_DATA_LAYER_NAMESPACE__"


# flake8: noqa: E501
_AUDIT_DATA_LAYER_HOOK_BODY = """
() => {
  if (window.__healProofHookInstalled) {
    if (typeof window.__healProofResyncLayers === "function") {
      window.__healProofResyncLayers();
    }
    return;
  }
  window.__healProofHookInstalled = true;
  window.__healProofPushes = window.__healProofPushes || [];
  window.__healProofCaptureEntries = window.__healProofCaptureEntries || [];
  try {
    const restored = JSON.parse(
      window.sessionStorage.getItem("__healProofCaptureBufferV1") || "null"
    );
    if (restored && Array.isArray(restored.entries)) {
      window.__healProofCaptureEntries = restored.entries;
      window.__healProofPushes = restored.entries
        .map((entry) => entry && entry.payload)
        .filter((payload) => payload && typeof payload === "object");
      window.__healProofCaptureSequence = Number(restored.sequence || 0);
    }
  } catch (e) {}
  const MAX_CAPTURE_ENTRIES = 500;
  const MAX_ARRAY_ITEMS = 100;
  const MAX_OBJECT_KEYS = 100;
  const MAX_STRING_LENGTH = 4000;
  const REDACTED_KEYS = /(?:password|passwd|secret|token|authorization|cookie|email|phone|ssn|credit.?card|account.?number)/i;

  const sanitizeValue = (value, depth, seen) => {
    if (depth > 8) return "[TRUNCATED_DEPTH]";
    if (value === null || typeof value === "boolean" || typeof value === "number") {
      return Number.isFinite(value) || typeof value !== "number" ? value : String(value);
    }
    if (typeof value === "string") {
      return value.length > MAX_STRING_LENGTH
        ? value.slice(0, MAX_STRING_LENGTH) + "[TRUNCATED]"
        : value;
    }
    if (typeof value !== "object") return undefined;
    if (seen.has(value)) return "[CIRCULAR]";
    seen.add(value);
    if (Array.isArray(value)) {
      const result = value
        .slice(0, MAX_ARRAY_ITEMS)
        .map((item) => sanitizeValue(item, depth + 1, seen));
      seen.delete(value);
      return result;
    }
    const result = {};
    for (const key of Object.keys(value).slice(0, MAX_OBJECT_KEYS)) {
      result[key] = REDACTED_KEYS.test(key)
        ? "[REDACTED]"
        : sanitizeValue(value[key], depth + 1, seen);
    }
    seen.delete(value);
    return result;
  };

  const boundedPush = (target, value) => {
    target.push(value);
    if (target.length > MAX_CAPTURE_ENTRIES) {
      target.splice(0, target.length - MAX_CAPTURE_ENTRIES);
    }
  };

  const clonePush = (payload, namespace, captureKind) => {
    try {
      if (payload && typeof payload === "object") {
        const cloned = sanitizeValue(payload, 0, new WeakSet());
        if (!cloned || typeof cloned !== "object") return;
        const capturedAt = new Date().toISOString();
        const monotonicMs =
          window.performance && typeof window.performance.now === "function"
            ? window.performance.now()
            : 0;
        const nextIndex = Number(window.__healProofCaptureSequence || 0);
        window.__healProofCaptureSequence = nextIndex + 1;
        boundedPush(window.__healProofPushes, cloned);
        boundedPush(window.__healProofCaptureEntries, {
          index: nextIndex,
          namespace,
          capture_kind: captureKind || "push",
          captured_at: capturedAt,
          monotonic_ms: monotonicMs,
          payload: cloned,
        });
        try {
          window.sessionStorage.setItem(
            "__healProofCaptureBufferV1",
            JSON.stringify({
              sequence: window.__healProofCaptureSequence,
              entries: window.__healProofCaptureEntries,
            })
          );
        } catch (e) {}
      }
    } catch (e) {}
  };

  const captureExisting = (target, namespace, captureKind) => {
    if (!Array.isArray(target)) return;
    for (const entry of target) {
      clonePush(entry, namespace, captureKind || "existing");
    }
  };

  const objectSnapshotHashes = {};

  const captureObjectSnapshot = (target, namespace, captureKind) => {
    if (!target || typeof target !== "object" || Array.isArray(target)) return;
    try {
      const sanitized = sanitizeValue(target, 0, new WeakSet());
      const fingerprint = JSON.stringify(sanitized);
      if (objectSnapshotHashes[namespace] === fingerprint) return;
      objectSnapshotHashes[namespace] = fingerprint;
      clonePush(target, namespace, captureKind || "snapshot");
    } catch (e) {}
  };

  const hookPush = (target, namespace, captureKind) => {
    if (!target || typeof target.push !== "function") return;
    // Launch/GTM can replace an array's push function after this init script runs.
    // Mark the wrapper itself (rather than only the array) so resync can detect and
    // re-wrap a replacement without recursively wrapping our own function.
    if (target.push.__healProofPushWrapper) return;
    const original = target.push.bind(target);
    const wrapped = function (...args) {
      for (const arg of args) {
        clonePush(arg, namespace, "push");
      }
      return original(...args);
    };
    try {
      Object.defineProperty(wrapped, "__healProofPushWrapper", {
        value: true,
        configurable: false,
        writable: false,
      });
    } catch (e) {
      wrapped.__healProofPushWrapper = true;
    }
    try {
      Object.defineProperty(target, "push", {
        value: wrapped,
        configurable: true,
        writable: true,
      });
    } catch (e) {
      target.push = wrapped;
    }
    // Retained as diagnostic/backward-compatible state only. It must not gate
    // future resyncs because another library may replace target.push in place.
    target.__healProofHooked = true;
    captureExisting(target, namespace, captureKind);
  };

  const hookNamespace = (target, namespace, captureKind) => {
    if (Array.isArray(target)) {
      hookPush(target, namespace, captureKind);
    } else {
      captureObjectSnapshot(target, namespace, captureKind);
    }
  };

  const watchGlobal = (propName) => {
    try {
      if (propName === __XDR_GTM_DATA_LAYER_NAMESPACE__ && !window[__XDR_GTM_DATA_LAYER_NAMESPACE__]) {
        window[__XDR_GTM_DATA_LAYER_NAMESPACE__] = [];
      }
      let current = window[propName];
      if (current) hookNamespace(current, propName, "existing");
      const descriptor = Object.getOwnPropertyDescriptor(window, propName);
      if (descriptor && !descriptor.configurable) {
        hookNamespace(window[propName], propName, "existing");
        return;
      }
      Object.defineProperty(window, propName, {
        configurable: true,
        enumerable: true,
        get() {
          return current;
        },
        set(value) {
          current = value;
          hookNamespace(value, propName, "assignment");
        },
      });
    } catch (e) {
      hookNamespace(window[propName], propName, "existing");
    }
  };

  for (const name of __XDR_KNOWN_DATA_LAYER_GLOBALS__) {
    watchGlobal(name);
  }

  const hookSatelliteTrack = (satellite) => {
    if (!satellite || satellite.__healProofTrackHooked) return;
    const original = satellite.track;
    if (typeof original !== "function") return;
    satellite.track = function (name, data) {
      try {
        const payload = { event: name, eventName: name };
        if (data && typeof data === "object") {
          Object.assign(payload, data);
        }
        clonePush(payload, "_satellite.track", "track");
      } catch (e) {}
      return original.apply(this, arguments);
    };
    satellite.__healProofTrackHooked = true;
  };

  const watchSatellite = () => {
    try {
      let current = window._satellite;
      if (current) hookSatelliteTrack(current);
      Object.defineProperty(window, "_satellite", {
        configurable: true,
        get() {
          return current;
        },
        set(value) {
          current = value;
          hookSatelliteTrack(value);
        },
      });
    } catch (e) {
      hookSatelliteTrack(window._satellite);
    }
  };

  watchSatellite();

  window.__healProofResyncLayers = () => {
    for (const name of __XDR_KNOWN_DATA_LAYER_GLOBALS__) {
      hookNamespace(window[name], name, "snapshot");
    }
    hookSatelliteTrack(window._satellite);
  };
}
"""

AUDIT_DATA_LAYER_HOOK_SCRIPT = as_self_invoking_init_script(
    _AUDIT_DATA_LAYER_HOOK_BODY.replace(
        _KNOWN_GLOBALS_PLACEHOLDER,
        json.dumps(list(known_globals())),
    ).replace(
        _GTM_DATA_LAYER_PLACEHOLDER,
        json.dumps(NAMESPACE_DATA_LAYER),
    )
)
