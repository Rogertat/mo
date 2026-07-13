"""Playwright init script for Data Layer and Adobe Launch event capture."""

from __future__ import annotations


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

  const clonePush = (payload) => {
    try {
      if (payload && typeof payload === "object") {
        window.__healProofPushes.push(JSON.parse(JSON.stringify(payload)));
      }
    } catch (e) {}
  };

  const captureExisting = (target) => {
    if (!Array.isArray(target)) return;
    for (const entry of target) {
      clonePush(entry);
    }
  };

  const hookPush = (target) => {
    if (!target || typeof target.push !== "function" || target.__healProofHooked) return;
    const original = target.push.bind(target);
    const wrapped = function (...args) {
      for (const arg of args) {
        clonePush(arg);
      }
      return original(...args);
    };
    try {
      Object.defineProperty(target, "push", {
        value: wrapped,
        configurable: true,
        writable: true,
      });
    } catch (e) {
      target.push = wrapped;
    }
    target.__healProofHooked = true;
    captureExisting(target);
  };

  const watchGlobal = (propName) => {
    try {
      if (propName === "dataLayer" && !window.dataLayer) {
        window.dataLayer = [];
      }
      let current = window[propName];
      if (current) hookPush(current);
      const descriptor = Object.getOwnPropertyDescriptor(window, propName);
      if (descriptor && !descriptor.configurable) {
        hookPush(window[propName]);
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
          hookPush(value);
        },
      });
    } catch (e) {
      hookPush(window[propName]);
    }
  };

  for (const name of ["adobeDataLayer", "dataLayer", "digitalData"]) {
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
        clonePush(payload);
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
    for (const name of ["adobeDataLayer", "dataLayer", "digitalData"]) {
      hookPush(window[name]);
    }
    hookSatelliteTrack(window._satellite);
  };
}
"""

AUDIT_DATA_LAYER_HOOK_SCRIPT = as_self_invoking_init_script(_AUDIT_DATA_LAYER_HOOK_BODY)
