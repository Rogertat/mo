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
