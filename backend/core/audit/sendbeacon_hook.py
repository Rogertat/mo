"""In-page hook that captures ``navigator.sendBeacon`` payloads for the audit.

Why this exists
---------------
Adobe Web SDK (alloy) sends fire-and-forget events — notably link clicks — to the Edge
``/ee/.../v1/collect`` endpoint via ``navigator.sendBeacon(url, <Blob>)``. Chromium does **not**
expose a Blob sendBeacon body to Playwright: both ``request.post_data`` and ``request.post_data_buffer``
return ``None`` for these requests (verified live on bankofamerica.com). So the audit's interaction
probes captured the request URL but never its XDM ``eventType`` — and a real AEP interaction delivered
this way was invisible (a false negative). Adobe Analytics is unaffected because its event identity
lives in the URL query (``pe=``), readable on any transport.

The fix: wrap ``navigator.sendBeacon`` **before any page script runs** (install via
``context.add_init_script`` — alloy binds the original reference at load, so a post-load patch is too
late) and stash each call's ``{url, body}`` on ``window.__aepSendBeaconCapture``. The interaction
capture (`services.interaction_probes.beacon_capture.capture_tracking_during`) reads the new entries
after each interaction and feeds the recovered bodies through the normal beacon classifier.

Read-only and defensive: the wrapper always calls the original ``sendBeacon`` (preserving the page's
behaviour and the boolean return), is idempotent, and swallows any error so it can never break a page.
"""

from __future__ import annotations

# Global on ``window``:
#   __aepSendBeaconCapture : Array<{url: string, body: string, t: number}>
#     (body filled async for Blob payloads; t = Date.now() ms, used for per-click time-windowing)
SENDBEACON_CAPTURE_GLOBAL = "__aepSendBeaconCapture"

# Shared JS: read sendBeacon/fetch bodies including Blob / Request / ArrayBuffer.
# Alloy page views and many sendEvent interactions POST a Blob; Chromium omits that
# from CDP post_data. Drain sites read entry.body after the microtask from data.text().
_JS_FILL_BODY = r"""
  function __aepFillBody(entry, data) {
    try {
      if (typeof data === "string") {
        entry.body = data;
      } else if (data && typeof data.text === "function") {
        Promise.resolve(data.text()).then(function(t) { entry.body = t || ""; }).catch(function() {});
      } else if (typeof ArrayBuffer !== "undefined" && data instanceof ArrayBuffer) {
        entry.body = new TextDecoder("utf-8").decode(new Uint8Array(data));
      } else if (data && data.buffer instanceof ArrayBuffer) {
        entry.body = new TextDecoder("utf-8").decode(data);
      } else if (typeof URLSearchParams !== "undefined" && data instanceof URLSearchParams) {
        entry.body = data.toString();
      }
    } catch (e) {}
  }
  function __aepLooksTracking(url) {
    var u = String(url || "").toLowerCase();
    return u.indexOf("/ee/") !== -1 || u.indexOf("/b/ss/") !== -1
      || u.indexOf("/g/collect") !== -1 || u.indexOf("/mp/collect") !== -1
      || u.indexOf("google-analytics") !== -1 || u.indexOf("googletagmanager") !== -1
      || u.indexOf("/collect") !== -1;
  }
  function __aepCaptureFetch(store, input, init) {
    var url = (typeof input === "string") ? input : ((input && input.url) || "");
    var initBody = init && init.body;
    var keepalive = !!(init && init.keepalive);
    var tracking = __aepLooksTracking(url) || keepalive;
    var entry = { url: String(url), body: "", t: Date.now(), source: keepalive ? "fetch_keepalive" : "fetch" };
    if (initBody !== undefined && initBody !== null) {
      if (typeof initBody === "string" || tracking) {
        store.push(entry);
        __aepFillBody(entry, initBody);
      }
    } else if (tracking && typeof Request !== "undefined" && input instanceof Request) {
      store.push(entry);
      try {
        input.clone().text().then(function(t) { entry.body = t || ""; }).catch(function() {});
      } catch (e) {}
    }
  }
"""

# alloy sends a NAVIGATING click's event via fetch(..., {keepalive: true}) instead of
# sendBeacon. Chromium exposes no post_data to Playwright for those either (verified live on
# xerabankaep.xerago.com 2026-07-12: /ee/ind1/v1/collect fired on nav-link clicks with
# request.post_data None), so without this wrapper the XDM eventType of every navigating
# click is invisible — same false-negative class the sendBeacon hook fixes. Entries share
# the __aepSendBeaconCapture store so every existing drain site recovers them unchanged.
FETCH_KEEPALIVE_CAPTURE_HOOK_SCRIPT = """
(() => {
  if (window.__aepFetchKeepalivePatched) return;
  window.__aepFetchKeepalivePatched = true;
  window.__aepSendBeaconCapture = window.__aepSendBeaconCapture || [];
  try {
    if (!window.fetch) return;
""" + _JS_FILL_BODY + r"""
    var origFetch = window.fetch.bind(window);
    window.fetch = function(input, init) {
      try {
        __aepCaptureFetch(window.__aepSendBeaconCapture, input, init);
      } catch (e) {}
      return origFetch(input, init);
    };
  } catch (e) {}
})();
"""

SENDBEACON_CAPTURE_HOOK_SCRIPT = """
(() => {
  if (window.__aepSendBeaconPatched) return;
  window.__aepSendBeaconPatched = true;
  window.__aepSendBeaconCapture = window.__aepSendBeaconCapture || [];
  try {
    if (!navigator.sendBeacon) return;
    var orig = navigator.sendBeacon.bind(navigator);
    navigator.sendBeacon = function(url, data) {
      try {
        var entry = { url: String(url || ""), body: "", t: Date.now() };
        window.__aepSendBeaconCapture.push(entry);
        if (typeof data === "string") {
          entry.body = data;
        } else if (data && typeof data.text === "function") {
          // Blob (alloy's /collect payload). Reads asynchronously; resolves long before the probe
          // reads the array (microtask vs the probe's settle delay).
          Promise.resolve(data.text()).then(function(t) { entry.body = t || ""; }).catch(function() {});
        } else if (data instanceof ArrayBuffer) {
          entry.body = new TextDecoder("utf-8").decode(new Uint8Array(data));
        } else if (data && data.buffer instanceof ArrayBuffer) {
          entry.body = new TextDecoder("utf-8").decode(data);
        } else if (typeof URLSearchParams !== "undefined" && data instanceof URLSearchParams) {
          entry.body = data.toString();
        }
      } catch (e) {}
      return orig(url, data);
    };
  } catch (e) {}
})();
"""

# CDP slice drain uses __cdpAuditBeaconCapture.
SENDBEACON_HOOK = r"""
(() => {
  if (window.__cdpAuditBeaconPatched) return true;
  window.__cdpAuditBeaconPatched = true;
  window.__cdpAuditBeaconCapture = window.__cdpAuditBeaconCapture || [];
""" + _JS_FILL_BODY + r"""
  if (!navigator.sendBeacon) return true;
  var orig = navigator.sendBeacon.bind(navigator);
  navigator.sendBeacon = function(url, data) {
    var entry = { url: String(url || ""), body: "", t: Date.now(), source: "sendBeacon" };
    window.__cdpAuditBeaconCapture.push(entry);
    __aepFillBody(entry, data);
    return orig(url, data);
  };
  return true;
})();
"""

FETCH_HOOK = r"""
(() => {
  if (window.__cdpAuditFetchPatched) return true;
  window.__cdpAuditFetchPatched = true;
  window.__cdpAuditBeaconCapture = window.__cdpAuditBeaconCapture || [];
  if (!window.fetch) return true;
""" + _JS_FILL_BODY + r"""
  var origFetch = window.fetch.bind(window);
  window.fetch = function(input, init) {
    try {
      __aepCaptureFetch(window.__cdpAuditBeaconCapture, input, init);
    } catch (e) {}
    return origFetch(input, init);
  };
  return true;
})();
"""

# CDP network collector drain uses __cdpCollectorBeaconCapture.
SENDBEACON_AND_FETCH_HOOK = r"""
(() => {
  if (window.__cdpCollectorBeaconPatched) return true;
  window.__cdpCollectorBeaconPatched = true;
  window.__cdpCollectorBeaconCapture = window.__cdpCollectorBeaconCapture || [];
""" + _JS_FILL_BODY + r"""
  try {
    if (navigator.sendBeacon) {
      var origBeacon = navigator.sendBeacon.bind(navigator);
      navigator.sendBeacon = function(url, data) {
        var entry = { url: String(url || ""), body: "", t: Date.now(), source: "sendBeacon" };
        window.__cdpCollectorBeaconCapture.push(entry);
        __aepFillBody(entry, data);
        return origBeacon(url, data);
      };
    }
  } catch (e) {}

  try {
    if (window.fetch) {
      var origFetch = window.fetch.bind(window);
      window.fetch = function(input, init) {
        try {
          __aepCaptureFetch(window.__cdpCollectorBeaconCapture, input, init);
        } catch (e) {}
        return origFetch(input, init);
      };
    }
  } catch (e) {}

  return true;
})();
"""
