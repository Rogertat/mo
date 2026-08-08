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
    var origFetch = window.fetch.bind(window);
    window.fetch = function(input, init) {
      try {
        var url = (typeof input === 'string') ? input : ((input && input.url) || '');
        var body = init && init.body;
        if (url.indexOf('/ee/') !== -1 && typeof body === 'string') {
          window.__aepSendBeaconCapture.push({ url: String(url), body: body, t: Date.now() });
        }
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
  if (!navigator.sendBeacon) return true;
  var orig = navigator.sendBeacon.bind(navigator);
  navigator.sendBeacon = function(url, data) {
    var entry = { url: String(url || ""), body: "", t: Date.now() };
    window.__cdpAuditBeaconCapture.push(entry);
    if (typeof data === "string") {
      entry.body = data;
    } else if (data && typeof data.text === "function") {
      Promise.resolve(data.text()).then(function(t) { entry.body = t || ""; });
    }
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
  var origFetch = window.fetch.bind(window);
  window.fetch = function(input, init) {
    var url = (typeof input === "string") ? input : ((input && input.url) || "");
    var body = init && init.body;
    if (typeof body === "string") {
      window.__cdpAuditBeaconCapture.push({ url: String(url), body: body, t: Date.now() });
    }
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
