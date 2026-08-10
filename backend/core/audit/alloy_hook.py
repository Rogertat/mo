"""In-page hook that records ``alloy(...)`` / ``__alloyNS`` call sites for AEP audits.

Network Collector remains the source of truth for Edge delivery (``/ee/.../interact|collect``).
This hook adds **call-site** evidence so ``alloy("sendEvent", …)`` is visible even when
Chromium hides Blob/keepalive bodies from Playwright, and so CDP can correlate API calls
with beacons.

Install via ``context.add_init_script`` / CDP ``add_script_to_evaluate_on_new_document``
**before** page scripts bind ``window.alloy``. Idempotent and read-only (always forwards
to the original function; never invents events).
"""

from __future__ import annotations

from core.audit.data_layer_hook import as_self_invoking_init_script

# Globals on ``window``:
#   __xdrAuditAlloyCalls : Array<{index, t, monotonic_ms, instance, command, eventType, ...}>
#   __xdrAuditAlloySequence : number
#   __xdrAlloyResync : () => void
ALLOY_CAPTURE_GLOBAL = "__xdrAuditAlloyCalls"
ALLOY_SEQUENCE_GLOBAL = "__xdrAuditAlloySequence"

_ALLOY_HOOK_BODY = """
() => {
  if (window.__xdrAlloyHookInstalled) {
    if (typeof window.__xdrAlloyResync === "function") {
      window.__xdrAlloyResync();
    }
    return;
  }
  window.__xdrAlloyHookInstalled = true;
  window.__xdrAuditAlloyCalls = window.__xdrAuditAlloyCalls || [];
  window.__xdrAuditAlloySequence = Number(window.__xdrAuditAlloySequence || 0);

  const MAX_CAPTURE_ENTRIES = 500;
  const MAX_OBJECT_KEYS = 80;
  const MAX_ARRAY_ITEMS = 40;
  const MAX_STRING_LENGTH = 2000;
  const REDACTED_KEYS = /(?:password|passwd|secret|token|authorization|cookie|email|phone|ssn|credit.?card|account.?number)/i;

  const sanitizeValue = (value, depth, seen) => {
    if (depth > 6) return "[TRUNCATED_DEPTH]";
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

  const recordCall = (instanceName, args) => {
    try {
      const command = String((args && args[0]) || "");
      const options =
        args && args[1] && typeof args[1] === "object" && !Array.isArray(args[1])
          ? args[1]
          : {};
      const xdm =
        options.xdm && typeof options.xdm === "object" && !Array.isArray(options.xdm)
          ? options.xdm
          : {};
      const data =
        options.data && typeof options.data === "object" && !Array.isArray(options.data)
          ? options.data
          : {};
      const cfg =
        xdm.configuration && typeof xdm.configuration === "object"
          ? xdm.configuration
          : {};
      const nextIndex = Number(window.__xdrAuditAlloySequence || 0);
      window.__xdrAuditAlloySequence = nextIndex + 1;
      const monotonicMs =
        window.performance && typeof window.performance.now === "function"
          ? window.performance.now()
          : 0;
      boundedPush(window.__xdrAuditAlloyCalls, {
        index: nextIndex,
        t: Date.now(),
        monotonic_ms: monotonicMs,
        instance: String(instanceName || "alloy"),
        command: command,
        eventType: String(xdm.eventType || ""),
        datastreamId: String(
          options.datastreamId ||
            options.edgeConfigId ||
            cfg.datastreamId ||
            cfg.edgeConfigId ||
            ""
        ),
        xdmSummary: sanitizeValue(xdm, 0, new WeakSet()),
        dataSummary: sanitizeValue(data, 0, new WeakSet()),
      });
    } catch (e) {}
  };

  const wrapAlloyFn = (fn, instanceName) => {
    if (!fn || typeof fn !== "function") return fn;
    if (fn.__xdrAlloyWrapped) return fn;
    const wrapped = function () {
      recordCall(instanceName, arguments);
      return fn.apply(this, arguments);
    };
    try {
      Object.defineProperty(wrapped, "__xdrAlloyWrapped", {
        value: true,
        configurable: false,
        writable: false,
      });
    } catch (e) {
      wrapped.__xdrAlloyWrapped = true;
    }
    try {
      if (Array.isArray(fn.q)) wrapped.q = fn.q;
    } catch (e) {}
    try {
      for (const key of Object.keys(fn)) {
        if (key === "q") continue;
        try {
          wrapped[key] = fn[key];
        } catch (e) {}
      }
    } catch (e) {}
    return wrapped;
  };

  const hookNamedInstance = (name) => {
    const prop = String(name || "").trim();
    if (!prop) return;
    try {
      let current = window[prop];
      if (typeof current === "function") {
        current = wrapAlloyFn(current, prop);
        try {
          window[prop] = current;
        } catch (e) {}
      }
      const descriptor = Object.getOwnPropertyDescriptor(window, prop);
      if (descriptor && !descriptor.configurable) {
        if (typeof window[prop] === "function") {
          try {
            window[prop] = wrapAlloyFn(window[prop], prop);
          } catch (e) {}
        }
        return;
      }
      Object.defineProperty(window, prop, {
        configurable: true,
        enumerable: true,
        get() {
          return current;
        },
        set(value) {
          current = typeof value === "function" ? wrapAlloyFn(value, prop) : value;
        },
      });
    } catch (e) {
      try {
        if (typeof window[prop] === "function") {
          window[prop] = wrapAlloyFn(window[prop], prop);
        }
      } catch (e2) {}
    }
  };

  const hookAlloyNamespaceRegistry = () => {
    try {
      let names = window.__alloyNS;
      if (Array.isArray(names)) {
        for (const name of names) hookNamedInstance(name);
      }
      const descriptor = Object.getOwnPropertyDescriptor(window, "__alloyNS");
      if (descriptor && !descriptor.configurable) return;
      Object.defineProperty(window, "__alloyNS", {
        configurable: true,
        enumerable: true,
        get() {
          return names;
        },
        set(value) {
          names = value;
          if (Array.isArray(value)) {
            for (const name of value) hookNamedInstance(name);
          }
        },
      });
    } catch (e) {}
  };

  window.__xdrAlloyResync = () => {
    hookNamedInstance("alloy");
    hookAlloyNamespaceRegistry();
    try {
      const names = window.__alloyNS;
      if (Array.isArray(names)) {
        for (const name of names) hookNamedInstance(name);
      }
    } catch (e) {}
  };

  window.__xdrAlloyResync();
}
"""

ALLOY_HOOK_SCRIPT = as_self_invoking_init_script(_ALLOY_HOOK_BODY)

__all__ = [
    "ALLOY_CAPTURE_GLOBAL",
    "ALLOY_HOOK_SCRIPT",
    "ALLOY_SEQUENCE_GLOBAL",
]
