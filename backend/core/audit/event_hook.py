"""In-page Event Collector hook — passive DOM event timeline for audit evidence windows.

Records compact native browser events into ``window.__xdrAuditDomEvents`` during probes/CDP
slices. Read-only: never calls preventDefault / stopPropagation, never registers site ACDL
listeners. Complements Tracking + Network collectors (Phase 1 / existing).

Install via ``context.add_init_script`` / CDP ``add_script_to_evaluate_on_new_document``.
"""

from __future__ import annotations

from core.audit.data_layer_hook import as_self_invoking_init_script

# Globals on ``window``:
#   __xdrAuditDomEvents : Array<event records>
#   __xdrAuditDomEventSequence : number
#   __xdrEventCollectorResync : () => void
EVENT_CAPTURE_GLOBAL = "__xdrAuditDomEvents"
EVENT_SEQUENCE_GLOBAL = "__xdrAuditDomEventSequence"

_EVENT_HOOK_BODY = """
() => {
  if (window.__xdrEventHookInstalled) {
    if (typeof window.__xdrEventCollectorResync === "function") {
      window.__xdrEventCollectorResync();
    }
    return;
  }
  window.__xdrEventHookInstalled = true;
  window.__xdrAuditDomEvents = window.__xdrAuditDomEvents || [];
  window.__xdrAuditDomEventSequence = Number(window.__xdrAuditDomEventSequence || 0);

  const MAX_ENTRIES = 2000;
  const SCROLL_THROTTLE_MS = 150;
  const POINTER_THROTTLE_MS = 200;
  const MAX_TEXT = 80;
  const MAX_CLASS = 160;
  const UID_ATTRS = ["data-cdp-audit-uid", "data-audit-uid"];

  // Capture-phase types. scroll/pointermove are throttled below.
  const EVENT_TYPES = [
    "click",
    "change",
    "input",
    "submit",
    "focus",
    "blur",
    "keydown",
    "pointerenter",
    "mouseover",
    "mouseenter",
    "pointerdown",
    "pointerup",
    "touchstart",
    "touchend",
    "scroll",
    "play",
    "pause",
  ];

  let lastScrollAt = 0;
  let lastPointerMoveAt = 0;

  const clean = (value, maxLen) => {
    const text = String(value || "").replace(/\\s+/g, " ").trim();
    if (!text) return "";
    return text.length > maxLen ? text.slice(0, maxLen) : text;
  };

  const auditUidFor = (el) => {
    let cur = el;
    let depth = 0;
    while (cur && depth < 8) {
      if (cur.getAttribute) {
        for (const attr of UID_ATTRS) {
          const uid = clean(cur.getAttribute(attr) || "", 64);
          if (uid) return uid;
        }
      }
      cur = cur.parentElement || (cur.getRootNode && cur.getRootNode().host) || null;
      depth += 1;
    }
    return "";
  };

  const selectorHintFor = (el) => {
    try {
      if (!el || !el.tagName) return "";
      const tag = String(el.tagName || "").toLowerCase();
      const id = el.id ? ("#" + clean(el.id, 40)) : "";
      const cls = clean(
        typeof el.className === "string" ? el.className : el.getAttribute("class") || "",
        60
      )
        .split(" ")
        .filter(Boolean)
        .slice(0, 2)
        .map((c) => "." + c)
        .join("");
      return (tag + id + cls).slice(0, 120);
    } catch (e) {
      return "";
    }
  };

  const boundedPush = (entry) => {
    window.__xdrAuditDomEvents.push(entry);
    if (window.__xdrAuditDomEvents.length > MAX_ENTRIES) {
      window.__xdrAuditDomEvents.splice(
        0,
        window.__xdrAuditDomEvents.length - MAX_ENTRIES
      );
    }
  };

  const record = (event) => {
    try {
      if (!event || !event.type) return;
      const type = String(event.type);
      const now =
        window.performance && typeof window.performance.now === "function"
          ? window.performance.now()
          : Date.now();

      if (type === "scroll") {
        if (now - lastScrollAt < SCROLL_THROTTLE_MS) return;
        lastScrollAt = now;
      }
      if (type === "pointermove" || type === "mousemove") {
        if (now - lastPointerMoveAt < POINTER_THROTTLE_MS) return;
        lastPointerMoveAt = now;
      }

      const target = event.target;
      const el =
        target && target.nodeType === 1
          ? target
          : target && target.parentElement
            ? target.parentElement
            : null;

      const index = Number(window.__xdrAuditDomEventSequence || 0);
      window.__xdrAuditDomEventSequence = index + 1;

      const entry = {
        index: index,
        t: Date.now(),
        monotonic_ms: now,
        type: type,
        tag: el && el.tagName ? String(el.tagName).toUpperCase() : "",
        id: el ? clean(el.id || "", 64) : "",
        classes: el
          ? clean(
              typeof el.className === "string"
                ? el.className
                : el.getAttribute && el.getAttribute("class") || "",
              MAX_CLASS
            )
          : "",
        text: el ? clean(el.innerText || el.textContent || el.value || "", MAX_TEXT) : "",
        href: el && el.href ? clean(el.getAttribute("href") || el.href || "", 200) : "",
        selectorHint: selectorHintFor(el),
        targetAuditUid: auditUidFor(el),
        key: type === "keydown" ? String(event.key || "") : "",
        scrollY:
          type === "scroll"
            ? Number(
                (event.target && event.target.scrollTop) ||
                  window.scrollY ||
                  window.pageYOffset ||
                  0
              )
            : 0,
        x: typeof event.clientX === "number" ? event.clientX : 0,
        y: typeof event.clientY === "number" ? event.clientY : 0,
      };
      boundedPush(entry);
    } catch (e) {}
  };

  const attach = () => {
    try {
      if (window.__xdrEventListenersAttached) return;
      window.__xdrEventListenersAttached = true;
      const root = document;
      if (!root || !root.addEventListener) return;
      for (const type of EVENT_TYPES) {
        root.addEventListener(type, record, true);
      }
      // Window scroll (document listener may miss window-target scrolls).
      window.addEventListener("scroll", record, true);
    } catch (e) {}
  };

  window.__xdrEventCollectorResync = () => {
    window.__xdrAuditDomEvents = window.__xdrAuditDomEvents || [];
    window.__xdrAuditDomEventSequence = Number(window.__xdrAuditDomEventSequence || 0);
    attach();
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", attach, { once: true });
  }
  attach();
}
"""

EVENT_COLLECTOR_HOOK_SCRIPT = as_self_invoking_init_script(_EVENT_HOOK_BODY)

__all__ = [
    "EVENT_CAPTURE_GLOBAL",
    "EVENT_COLLECTOR_HOOK_SCRIPT",
    "EVENT_SEQUENCE_GLOBAL",
]
