"""In-page hooks for sendBeacon / fetch-keepalive body recovery (AEP alloy pattern)."""

from __future__ import annotations

# Same global as backend sendbeacon_hook — drain via Runtime.evaluate in the POC.
SENDBEACON_HOOK = r"""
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
          Promise.resolve(data.text()).then(function(t) { entry.body = t || ""; }).catch(function() {});
        }
      } catch (e) {}
      return orig(url, data);
    };
  } catch (e) {}
})();
"""

FETCH_KEEPALIVE_HOOK = r"""
(() => {
  if (window.__aepFetchKeepalivePatched) return;
  window.__aepFetchKeepalivePatched = true;
  window.__aepSendBeaconCapture = window.__aepSendBeaconCapture || [];
  try {
    if (!window.fetch) return;
    var origFetch = window.fetch.bind(window);
    window.fetch = function(input, init) {
      try {
        var url = (typeof input === "string") ? input : ((input && input.url) || "");
        var body = init && init.body;
        if (url.indexOf("/ee/") !== -1 && typeof body === "string") {
          window.__aepSendBeaconCapture.push({ url: String(url), body: body, t: Date.now() });
        }
      } catch (e) {}
      return origFetch(input, init);
    };
  } catch (e) {}
})();
"""
