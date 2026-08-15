import asyncio, json, re, time, urllib.parse as urlparse, os
from typing import Dict, List, Tuple, Any, Optional
from datetime import datetime
from playwright.async_api import async_playwright, Frame, Page


TARGET_EDGE = "Target/Edge"

# ==================== CONFIG ====================
HEADLESS    = True
MANUAL_MODE = False  # Set to True to pause for manual testing
COMPARE_MODE = False  # Set to True to compare manual vs automated events

WINDOW_SECS = 7.0  # Max post-action settle; early-exits when phase beacon arrives
POST_NAV_BUFFER_MS = 2000  # Increased buffer for page load
# Absolute wall per form phase (action + settle + score). Stops pathological hangs.
# Prefer form-specific env; fall back to shared AUDIT_ATTEMPT_MAX_SECS.
FORM_PHASE_ATTEMPT_MAX_SECS = float(
    os.getenv(
        "AUDIT_FORM_PHASE_ATTEMPT_MAX_SECS",
        os.getenv("AUDIT_ATTEMPT_MAX_SECS", "22"),
    )
)
FORM_PHASE_WAIT_STEP_SECS = 0.2

# ================== ADOBE NETWORK ENDPOINTS ==================
ADOBE_HOST_RE = re.compile(
    r"("
    r"omtrdc\.net|"           # Classic Adobe Analytics
    r"2o7\.net|"              # Legacy Omniture
    r"sc\.omtrdc\.net|"       # Secure collection
    r"tt\.omtrdc\.net|"       # Target tracking
    r"demdex\.net|"           # Audience Manager (Demdex)
    r"adobedtm\.com|"         # Adobe Launch / DTM
    r"adobe\.com|"            # Generic Adobe domains
    r"adobe\.io|"             # AEP & Edge APIs
    r"adobelogin\.com|"       # Identity / IMS
    r"adobe\.edge\.net|"      # Adobe Edge Network
    r"adobeid\.com|"          # Adobe Identity
    r"alloy\.io|"             # AEP Alloy SDK
    r"metrics\.adobe\.com|"   # Classic Metrics endpoints
    r"target\.adobe\.com|"    # Adobe Target Delivery
    r"experiencecloud\.adobe\.com|"  # ECID or Launch containers
    r"assets\.adobedtm\.com|" # Launch container loads
    r"api\.adobe\.com|"       # AEP APIs
    r"edge\.adobedc\.net|"    # Edge CDN tracking
    r"aemforms\.adobe\.com|"  # AEM Forms events
    r"adobeexchange\.adobe\.com|" # AEP Exchange
    r"rum\.hlx\.page|"        # Adobe Helix RUM
    r"hlx\.page"              # Adobe Helix pages
    r")",
    re.I
)

ADOBE_PATH_RE = re.compile(
    r"("
    r"/b/ss/|"                    # Adobe Analytics (AA)
    r"/ss/"                       # Sometimes shortened beacon
    r"|/collect|"                 # AEP SDK / Alloy
    r"|/interact|"                # AEP / Web SDK
    r"|/ee/|"                     # Edge endpoint
    r"|/delivery|"                # Target / Edge delivery APIs
    r"|/rest/v1/delivery|"        # Target API
    r"|/event|"                   # AEP Events
    r"|/xdm|"                     # XDM schema hits
    r"|/v1/metrics|"              # Edge Network metrics
    r"|/acquisition/"             # Adobe campaign or form tracking
    r"|/identity|"                # ECID and identity services
    r"|/activation|"              # Real-Time CDP or Target activation
    r"|/visitor|"                 # Visitor ID calls
    r"|/tags|"                    # Launch tags endpoint
    r"|/rules|"                   # Launch rule file load
    r"|/monitoring|"              # Target QA / Delivery test endpoints
    r"|/rum|"                     # Adobe RUM tracking
    r"|/helix|"                   # Adobe Helix endpoints
    r"|/adobe-launch|"            # Adobe Launch scripts
    r")",
    re.I
)
EVENT_REGEX = {
    "formView":   [r"\bform\s*(view|load|impression)\b"],
    "formStart":  [r"\bform\s*(start|begin|interaction)\b", r"\bfirst\s*interact(ion)?\b"],
    "fieldError": [r"\b(form|field)\s*error\b", r"\bvalidation\s*error\b", r"\bform\s*validation\b", r"\brequired\b"],
    "formAbandon": [r"\bform\s*abandon(ment)?\b", r"\babandon(ed)?\s*form\b"],
    "formSubmit": [r"\bform\s*(submit|complete|submitted)\b", r"\bapplication\s*submit\b"],
}

# ==================== HELPERS ====================
def _is_adobe_url(url: str) -> bool:
    host = urlparse.urlparse(url).hostname or ""
    path = urlparse.urlparse(url).path or ""
    return bool(ADOBE_HOST_RE.search(host) or ADOBE_PATH_RE.search(path))

def _extract_query(url: str):
    q = urlparse.parse_qs(urlparse.urlparse(url).query)
    return {k: (v[0] if isinstance(v, list) and len(v)==1 else v) for k, v in q.items()}

def _parse_post(body: str):
    if not body: return {}
    try: return json.loads(body)
    except (json.JSONDecodeError, ValueError): 
        try:
            q = urlparse.parse_qs(body)
            return {k: (v[0] if isinstance(v, list) else v) for k, v in q.items()}
        except Exception as e:
            # If both JSON and query string parsing fail, return empty dict
            return {}

def _platform(url: str):
    if "/b/ss/" in url: return "AA"
    if any(x in url for x in ["/collect","/interact","/ee/"]): return "AEP"
    if any(x in url for x in ["/delivery","/xdm","/event"]): return TARGET_EDGE
    if "adobedtm.com" in url: return "Launch"
    return "Adobe"


def describe_form_phase_miss_reason(
    hits: List[Dict[str, Any]],
    phase: str,
) -> Tuple[str, str]:
    """Exact FAIL reason for a form phase window (Launch/AEP shared path).

    Distinguishes empty window vs Adobe calls present but wrong/unclassified event.
    Does not change PASS/FAIL thresholds — only explains the miss.
    """
    rows = [h for h in (hits or []) if isinstance(h, dict)]
    adobeish = [
        h
        for h in rows
        if str(h.get("platform") or "") in {"AEP", "AA", "Adobe", "Launch", TARGET_EDGE}
    ]
    if not adobeish:
        other = [h for h in rows if str(h.get("url") or "").strip()]
        if other:
            return (
                "tracking_not_interaction",
                f"Non-Adobe tracking observed in the {phase} window but no Adobe {phase} event.",
            )
        return (
            "no_tracking_request",
            f"No Adobe Analytics `/b/ss/` or AEP Edge request classified as {phase} in the window.",
        )

    etypes = sorted(
        {
            str(h.get("etype") or "unknown").strip() or "unknown"
            for h in adobeish
        }
    )
    platforms = sorted({str(h.get("platform") or "Adobe") for h in adobeish})
    # Phase-matched would already be PASS; remaining are wrong/unknown shape.
    meaningful = [e for e in etypes if e not in {"unknown", "tracking_request", "None", "none"}]
    if not meaningful:
        edge = "AEP" in platforms
        return (
            "tracking_not_interaction",
            (
                f"Edge (/interact|/ee) call(s) observed but none classified as {phase}."
                if edge
                else f"Adobe `/b/ss/`/Launch call(s) observed but none classified as {phase}."
            ),
        )
    return (
        "tracking_wrong_shape",
        f"Adobe tracking observed ({', '.join(platforms)}: {', '.join(meaningful[:5])}) "
        f"but expected phase '{phase}'.",
    )


def _classify_aep_event(payload: dict) -> Optional[str]:
    """Classify AEP Web SDK XDM payload by eventType.

    Returns formStart | formSubmit | fieldError | formView | formAbandon | None.
    """
    if not isinstance(payload, dict):
        return None

    def check_xdm(xdm: Any) -> Optional[str]:
        if not isinstance(xdm, dict):
            return None
        et = (xdm.get("eventType") or "").strip().lower()
        # Phase words first so formStart is not swallowed by a generic "form" submit bucket.
        if any(x in et for x in ["formstart", "form_start", "formbegin", "forminteract", "form_interact"]):
            return "formStart"
        if any(x in et for x in ["fielderror", "field_error", "validationerror", "validation_error", "formvalidation", "formerror"]):
            return "fieldError"
        if any(x in et for x in ["formabandon", "form_abandon", "abandonment"]):
            return "formAbandon"
        if any(x in et for x in ["formview", "form_view", "formload", "form_load", "formimpression"]):
            return "formView"
        if any(x in et for x in ["formcomplete", "form_complete", "formsubmit", "form_submit", "formsubmitted"]):
            return "formSubmit"

        # Healed rules also stamp web.webInteraction.name ("Form start") — use as fallback
        # when eventType is missing or nonstandard.
        web = xdm.get("web") if isinstance(xdm.get("web"), dict) else {}
        wi = web.get("webInteraction") if isinstance(web.get("webInteraction"), dict) else None
        if wi is None and isinstance(web.get("webinteraction"), dict):
            wi = web.get("webinteraction")
        name = str((wi or {}).get("name") or "").strip().lower().replace(" ", "")
        if name in ("formstart", "formbegin"):
            return "formStart"
        if name in ("formview", "formload"):
            return "formView"
        if name in ("formsubmit", "formcomplete"):
            return "formSubmit"
        if "error" in name or "invalid" in name:
            return "fieldError"
        if "abandon" in name:
            return "formAbandon"
        return None

    events = payload.get("events")
    if isinstance(events, list):
        for ev in events:
            if isinstance(ev, dict):
                r = check_xdm(ev.get("xdm"))
                if r:
                    return r
    xdm = payload.get("xdm")
    if isinstance(xdm, dict):
        return check_xdm(xdm)
    return None


def _classify_event(payload_text: str):
    t = payload_text.lower()
    
    # Check for Adobe Analytics event parameters
    if '"events"' in t or "'events'" in t:
        if any(x in t for x in ['formstart', 'form_start', 'formbegin', 'forminteract']):
            return "formStart"
        elif any(x in t for x in ['fielderror', 'field_error', 'formvalidation', 'validationerror', 'formerror']):
            return "fieldError"
        elif any(x in t for x in ['formcomplete', 'form_complete', 'formsubmit', 'form_submit', 'formsubmitted']):
            return "formSubmit"
        elif any(x in t for x in ['validation']):
            return "fieldError"
        elif 'submit' in t and 'form' in t:
            return "formSubmit"
    
    # Check for Adobe Analytics 'pe' parameter (link tracking)
    if '"pe"' in t or "'pe'" in t:
        if any(x in t for x in ['lnk_o', 'lnk_e', 'form']):
            return "formStart"
        elif any(x in t for x in ['lnk_s', 'submit']):
            return "formSubmit"
    
    # Check for Adobe Launch/DTM events
    if any(x in t for x in ['adobe_launch', 'dtm_event', 'satellite']):
        if 'form' in t and 'start' in t:
            return "formStart"
        elif 'form' in t and 'submit' in t:
            return "formSubmit"
        elif 'error' in t or 'validation' in t:
            return "fieldError"
    
    # Original regex patterns
    for k, pats in EVENT_REGEX.items():
        for p in pats:
            if re.search(p, t): return k
    
    return "unknown"

def _snippet(url: str, payload: dict):
    head = url.split("?")[0]
    try:
        return f"{head} | {json.dumps(payload)[:200]}"
    except (TypeError, ValueError) as e:
        # If payload cannot be serialized to JSON, return just the URL head
        return head


async def _snapshot_heal_proof_pushes(page: Page) -> List[Dict[str, Any]]:
    """Read adobeDataLayer/dataLayer pushes captured by the audit hook."""
    try:
        await page.evaluate(
            "() => { if (typeof window.__healProofResyncLayers === 'function') "
            "window.__healProofResyncLayers(); }"
        )
    except Exception:
        pass
    try:
        pushes = await page.evaluate(
            "() => Array.isArray(window.__healProofPushes) "
            "? window.__healProofPushes.map((p) => p) : []"
        )
        if isinstance(pushes, list):
            return [dict(item) for item in pushes if isinstance(item, dict)]
    except Exception:
        pass
    return []


async def _snapshot_heal_proof_capture_state(page: Page) -> Dict[str, Any]:
    try:
        value = await page.evaluate(
            """() => {
              if (typeof window.__healProofResyncLayers === "function") {
                window.__healProofResyncLayers();
              }
              return {
                sequence: Number(window.__healProofCaptureSequence || 0),
                monotonic_ms:
                  window.performance && typeof window.performance.now === "function"
                    ? window.performance.now()
                    : 0,
                entries: Array.isArray(window.__healProofCaptureEntries)
                  ? window.__healProofCaptureEntries.map((entry) => entry)
                  : [],
              };
            }"""
        )
        return dict(value) if isinstance(value, dict) else {}
    except Exception:
        return {}


def _capture_entry_delta(
    before: Dict[str, Any],
    after: Dict[str, Any],
) -> List[Dict[str, Any]]:
    start = int(before.get("sequence") or 0)
    end = int(after.get("sequence") or 0)
    entries = after.get("entries") if isinstance(after.get("entries"), list) else []
    return [
        dict(entry)
        for entry in entries
        if isinstance(entry, dict)
        and start <= int(entry.get("index", -1)) < end
        and entry.get("capture_kind") != "existing"
        and isinstance(entry.get("payload"), dict)
    ]


def _datalayer_push_delta(
    before: List[Dict[str, Any]],
    after: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if not after:
        return []
    start = len(before or [])
    if start <= 0:
        return list(after)
    return list(after[start:])


def _is_synthetic_form_trigger_push(push: Dict[str, Any]) -> bool:
    """Ignore pushes invented by ``_trigger_adobe_events`` (_satellite.track)."""
    if not isinstance(push, dict):
        return False
    return "formSelector" in push and "formId" in push


def _phase_datalayer_pushes(
    pushes: List[Dict[str, Any]],
    phase: str,
) -> List[Dict[str, Any]]:
    from core.platform.gtm.form_events import (
        GTM_FORM_PHASE_COMPLETE,
        GTM_FORM_PHASE_LOAD,
        GTM_FORM_PHASE_START,
        GTM_FORM_PHASE_VALIDATION,
        filter_form_phase_pushes,
    )

    real = [p for p in (pushes or []) if not _is_synthetic_form_trigger_push(p)]
    # Map AEP simulation phase names onto GTM phase keys for adobeDataLayer matching.
    aep_to_gtm = {
        "formView": GTM_FORM_PHASE_LOAD,
        "formStart": GTM_FORM_PHASE_START,
        "fieldError": GTM_FORM_PHASE_VALIDATION,
        "formSubmit": GTM_FORM_PHASE_COMPLETE,
    }
    gtm_phase = aep_to_gtm.get(phase)
    if gtm_phase:
        return filter_form_phase_pushes(real, gtm_phase)
    if phase == "formAbandon":
        matched: List[Dict[str, Any]] = []
        for push in real:
            if not isinstance(push, dict):
                continue
            event_name = str(push.get("event") or push.get("eventName") or "").strip().lower()
            if "abandon" in event_name.replace(" ", "").replace("_", ""):
                matched.append(dict(push))
        return matched
    return filter_form_phase_pushes(real, phase)


async def _visible_forms(frame: Frame):
    return await frame.evaluate("""
        () => Array.from(document.querySelectorAll('form'))
        .filter(f => !!(f.offsetWidth || f.offsetHeight))
        .map((f,i)=>({
            selector: f.id ? `#${f.id}` : `form:nth-of-type(${i+1})`
        }))
    """)

async def _simulate_start(frame: Frame, sel: str):
    """Engage a form field the way formStart is expected to fire.

    Healed AEP form-start rules use Launch Core ``focus`` (cursor into a field).
    Programmatic ``el.focus()`` / synthetic ``dispatchEvent('focus')`` do not fire
    that delegate — a real Playwright click into the field does.
    """
    field_css = (
        f"{sel} input:not([type='hidden']):not([type='submit']):not([type='button']), "
        f"{sel} textarea, {sel} select"
    )
    try:
        field = frame.locator(field_css).first
        if await field.count() > 0:
            try:
                await field.scroll_into_view_if_needed(timeout=3000)
            except Exception:
                pass
            # Blur first so a field already focused (CTA/nudge) still re-fires Core focus.
            try:
                await field.evaluate("el => { try { el.blur(); } catch (e) {} }")
                await asyncio.sleep(0.15)
            except Exception:
                pass
            try:
                await field.click(timeout=5000)
            except Exception:
                # Covered / sticky overlays — force still yields a trusted focus.
                await field.click(timeout=5000, force=True)
            await asyncio.sleep(0.5)
            return
    except Exception:
        pass

    # Fallback for frames/selectors Playwright cannot click (may miss Core focus heals).
    await frame.evaluate("""
        sel=>{
          const f=document.querySelector(sel); if(!f) return;
          const el=f.querySelector(
            'input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select'
          );
          if(!el) return;
          try { el.focus({preventScroll:false}); } catch (e) { try { el.focus(); } catch (e2) {} }
          el.dispatchEvent(new FocusEvent('focus', {bubbles: true}));
          el.dispatchEvent(new FocusEvent('focusin', {bubbles: true}));
          f.dispatchEvent(new Event('formstart', {bubbles: true}));
          f.dispatchEvent(new Event('forminteract', {bubbles: true}));
        }
    """, sel)

async def _simulate_error(frame: Frame, sel: str):
    """Clear required fields and attempt an incomplete submit (validation-error phase)."""
    await frame.evaluate("""
        sel=>{
          const f=document.querySelector(sel); if(!f) return;

          const clearField = (el) => {
            el.focus();
            if (el.type === 'checkbox' || el.type === 'radio') {
              try { el.checked = false; } catch (e) {}
            } else {
              el.value = '';
            }
            el.dispatchEvent(new Event('input', {bubbles: true}));
            el.dispatchEvent(new Event('change', {bubbles: true}));
            el.dispatchEvent(new Event('blur', {bubbles: true}));
            el.dispatchEvent(new Event('invalid', {bubbles: true}));
          };

          const requiredEls = f.querySelectorAll(
            'input[required],textarea[required],select[required]'
          );
          if (requiredEls.length === 0) {
            const inputs = f.querySelectorAll(
              'input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select'
            );
            inputs.forEach(clearField);
          } else {
            requiredEls.forEach(clearField);
          }

          f.dispatchEvent(new Event('fielderror', {bubbles: true}));
          f.dispatchEvent(new Event('validationerror', {bubbles: true}));
          f.dispatchEvent(new Event('formerror', {bubbles: true}));

          // Incomplete submit — mirrors GTM formValidationError probe
          const submitBtn = f.querySelector(
            "button[type='submit'], input[type='submit'], button:not([type])"
          );
          try {
            if (submitBtn) submitBtn.click();
            else if (typeof f.requestSubmit === 'function') f.requestSubmit();
            else f.dispatchEvent(new Event('submit', {bubbles: true, cancelable: true}));
          } catch (e) {}
        }
    """, sel)

async def _simulate_view(frame: Frame, sel: str):
    """Bring the form into view and fire load/view-style DOM events (form load / form view)."""
    await frame.evaluate("""
        sel=>{
          const f=document.querySelector(sel); if(!f) return;
          try { f.scrollIntoView({block:'center', inline:'nearest'}); } catch (e) {}
          f.dispatchEvent(new Event('formview', {bubbles: true}));
          f.dispatchEvent(new Event('formload', {bubbles: true}));
          f.dispatchEvent(new CustomEvent('form-view', {bubbles: true}));
          // IntersectionObserver-backed Launch rules often need a paint after scroll.
          try {
            window.dispatchEvent(new Event('scroll'));
          } catch (e2) {}
        }
    """, sel)


async def _simulate_abandon(frame: Frame, sel: str):
    """Type into the form then signal page leave without submitting (form abandonment)."""
    await frame.evaluate("""
        sel=>{
          const f=document.querySelector(sel); if(!f) return;
          const el=f.querySelector('input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select');
          if (el) {
            el.focus();
            el.dispatchEvent(new Event('focus', {bubbles: true}));
            el.value = (el.value || '') + 'abandon-test';
            el.dispatchEvent(new Event('input', {bubbles: true}));
            el.dispatchEvent(new Event('change', {bubbles: true}));
          }
          f.dispatchEvent(new Event('formabandon', {bubbles: true}));
          f.dispatchEvent(new Event('formabandonment', {bubbles: true}));
          try {
            window.dispatchEvent(new Event('pagehide'));
            window.dispatchEvent(new Event('beforeunload'));
          } catch (e) {}
        }
    """, sel)


async def _trigger_adobe_events(frame: Frame, sel: str, event_type: str):
    """Manually trigger Adobe events if they're not firing automatically"""
    await frame.evaluate(f"""
        () => {{
            const sel = '{sel}';
            const eventType = '{event_type}';
            const f = document.querySelector(sel);
            if (!f) return;
            
            // Try to trigger Adobe Launch events manually
            if (typeof _satellite !== 'undefined') {{
                try {{
                    _satellite.track(eventType, {{
                        formSelector: sel,
                        formId: f.id || 'unknown',
                        timestamp: new Date().toISOString()
                    }});
                }} catch(e) {{
                    // Silent fail
                }}
            }}
            
            // Try to trigger Adobe Analytics events
            if (typeof s !== 'undefined') {{
                try {{
                    s.events = eventType;
                    s.t();
                }} catch(e) {{
                    // Silent fail
                }}
            }}
            
            // Try to trigger Adobe Target events
            if (typeof adobe !== 'undefined' && adobe.target) {{
                try {{
                    adobe.target.trackEvent({{
                        mbox: eventType,
                        params: {{
                            formSelector: sel,
                            formId: f.id || 'unknown'
                        }}
                    }});
                }} catch(e) {{
                    // Silent fail
                }}
            }}
        }}
    """)

async def _simulate_submit(frame: Frame, sel: str):
    await frame.evaluate("""
        sel=>{
          const f=document.querySelector(sel); if(!f) return;
          
          // Store original form action and method
          const originalAction = f.action;
          const originalMethod = f.method;
          
          // Temporarily redirect form to prevent actual submission
          f.action = 'javascript:void(0);';
          f.method = 'post';
          
          // Fill out form fields realistically
          const inputs = f.querySelectorAll('input:not([type="hidden"]):not([type="submit"]):not([type="button"]),textarea,select');
          inputs.forEach((input, index) => {
            // Simulate realistic user input with delays
            setTimeout(() => {
              if(input.type === 'email') input.value = 'test@example.com';
              else if(input.type === 'tel') input.value = '1234567890';
              else if(input.type === 'text' || input.tagName === 'TEXTAREA') {
                if(!input.value) input.value = 'test value';
              }
              else if(input.type === 'number') input.value = '123';
              else if(input.type === 'date') input.value = '2024-01-01';
              
              // Trigger input events
              input.dispatchEvent(new Event('focus', {bubbles: true}));
              input.dispatchEvent(new Event('input', {bubbles: true}));
              input.dispatchEvent(new Event('change', {bubbles: true}));
              input.dispatchEvent(new Event('blur', {bubbles: true}));
            }, index * 50); // Stagger inputs to be more realistic
          });
          
          // Wait for inputs to be filled, then trigger submission
          setTimeout(() => {
            // Trigger form-level events that Adobe might be listening for
            f.dispatchEvent(new Event('formsubmit', {bubbles: true}));
            f.dispatchEvent(new Event('formsubmitstart', {bubbles: true}));
            f.dispatchEvent(new Event('formsubmitinit', {bubbles: true}));
            
            // Try multiple submission methods
            const submitMethods = [
              // Method 1: Click submit button
              () => {
                const submitBtn = f.querySelector('button[type="submit"],input[type="submit"],button:not([type]),.submit-btn,[data-submit],[data-action="submit"]');
                if(submitBtn) {
                  submitBtn.click();
                  return true;
                }
                return false;
              },
              
              // Method 2: Dispatch submit event with proper form data
              () => {
                try {
                  f.submit();
                  return true;
                } catch(e) {
                  return false;
                }
              },
              
              // Method 3: Dispatch submit event directly
              () => {
                const submitEvent = new Event('submit', {bubbles: true, cancelable: true});
                f.dispatchEvent(submitEvent);
                return true;
              },
              
              // Method 4: Trigger via Enter key on form
              () => {
                const enterEvent = new KeyboardEvent('keydown', {key: 'Enter', bubbles: true});
                f.dispatchEvent(enterEvent);
                return true;
              }
            ];
            
            // Try each submission method
            submitMethods.forEach((method, index) => {
              setTimeout(() => {
                try {
                  method();
                } catch(e) {
                  // Silent fail
                }
              }, index * 200);
            });
            
            // Restore original form properties after a delay
            setTimeout(() => {
              f.action = originalAction;
              f.method = originalMethod;
            }, 2000);
            
          }, 500); // Wait for input filling to complete
        }
    """, sel)

# ==================== INTEGRATION FUNCTION ====================
async def run_form_tracking_analysis(
    url: str,
    page: Page,
    audit_logger: Optional[Any] = None,
    *,
    prescriptive_mode: bool = False,
    platform: str = "adobe_launch",
    session=None,
) -> Dict[str, Any]:
    """
    Integration function for form tracking analysis
    Returns structured data compatible with audit engine
    
    Args:
        url: URL to analyze
        page: Playwright Page object (already initialized)
        audit_logger: Optional logger instance
        
    Returns:
        Dict containing form tracking results
    """
    if audit_logger:
        audit_logger.info(f"Starting form tracking analysis for {url}")
    
    beacons = []
    all_requests = []
    
    async def on_request(req):
        # Playwright's req.post_data decodes the POST body as UTF-8 and raises UnicodeDecodeError
        # on binary/gzip bodies (0x8b is the gzip magic byte). Fetch it ONCE, defensively, so a
        # compressed POST body can't crash this (swallowed-exception) listener and silently drop
        # a form beacon on sites that POST compressed payloads.
        try:
            post_data = req.post_data
        except Exception:
            post_data = None
        # Capture ALL requests, not just Adobe ones, for debugging
        request_data = {
            "ts": time.time(),
            "method": req.method,
            "url": req.url,
            "headers": dict(req.headers),
            "post_data": post_data
        }
        all_requests.append(request_data)
        
        # Check if it's an Adobe request
        is_adobe = _is_adobe_url(req.url)
        if is_adobe:
            payload = _extract_query(req.url) if req.method == "GET" else _parse_post(post_data)
            platform = _platform(req.url)
            # AEP Web SDK: parse XDM eventType for form events
            if platform == "AEP" and isinstance(payload, dict):
                event_type = _classify_aep_event(payload) or _classify_event(json.dumps(payload))
            else:
                event_type = _classify_event(json.dumps(payload))
            
            beacon_data = {
                "ts": time.time(),
                "platform": _platform(req.url),
                "etype": event_type,
                "snippet": _snippet(req.url, payload),
                "method": req.method,
                "url": req.url,
                "post_data": post_data or "",
            }
            
            beacons.append(beacon_data)
        else:
            # Also capture these as potential tracking events
            if any(x in req.url.lower() for x in ['analytics', 'tracking', 'beacon', 'pixel', 'gtm', 'google', 'collect', 'event', 'track']):
                tracking_data = {
                    "ts": time.time(),
                    "platform": "Other Tracking",
                    "etype": "tracking_request",
                    "snippet": f"{req.method} {req.url}",
                    "method": req.method,
                    "url": req.url,
                    "post_data": post_data or "",
                }
                beacons.append(tracking_data)
        
        return request_data

    # Note: Assuming page is already loaded and navigated to the target URL
    # The caller should handle navigation
    page.on("request", on_request)
    
    # Comprehensive Adobe Launch/DTM detection
    adobe_status = await page.main_frame.evaluate("""
        () => {
            const status = {
                adobeLaunch: typeof _satellite !== 'undefined',
                adobeAnalytics: typeof s !== 'undefined',
                adobeDTM: typeof _satellite !== 'undefined' && _satellite.pageBottom,
                adobeTarget: typeof adobe !== 'undefined' && adobe.target,
                adobeAlloy: typeof alloy !== 'undefined',
                adobeExperiencePlatform: typeof _satellite !== 'undefined' && _satellite.getVisitorId,
                adobeRUM: typeof window.hlx !== 'undefined' && window.hlx.rum
            };
            return status;
        }
    """)
    
    # Check if Adobe Launch is properly loaded
    if not adobe_status['adobeLaunch']:
        # Try to force Adobe Launch initialization
        await page.main_frame.evaluate("""
            () => {
                try {
                    const launchScript = document.querySelector('script[src*="adobedtm.com"]');
                    if (launchScript && typeof window._satellite === 'undefined') {
                        const newScript = document.createElement('script');
                        newScript.src = launchScript.src;
                        newScript.async = true;
                        document.head.appendChild(newScript);
                        setTimeout(() => {
                            if (typeof _satellite !== 'undefined') {
                                _satellite.pageBottom();
                            }
                        }, 2000);
                    }
                } catch(e) {}
            }
        """)
        await asyncio.sleep(3)

    forms = await _visible_forms(page.main_frame)
    
    if audit_logger:
        audit_logger.info(f"Found {len(forms)} visible forms on the page")
    
    if len(forms) == 0:
        try:
            page.off("request", on_request)
        except Exception:
            pass
        if audit_logger:
            audit_logger.info("No visible forms detected; skipping form tracking checks")
        return {
            "form_scenarios": [],
            "scenario_results": [],
            "total_scenarios": 0,
            "passed_scenarios": 0,
            "failed_scenarios": 0,
            "forms_found": 0,
            "tracking_beacons_captured": 0,
        }
    
    # Per-form lifecycle against /ee:
    # formView (load/seen) → formStart (type) → fieldError (empty submit) →
    # formAbandon (leave without submit) → formSubmit (filled submit).
    scenario_results = []
    form_tracking_scenarios = []

    _PHASE_RECOMMENDATIONS = {
        "formView": (
            "Configure AEP Web SDK to fire formView/formLoad when the form is present "
            "or enters the viewport."
        ),
        "formStart": (
            "Configure AEP Web SDK to fire formStart on first field interaction "
            "(focus/input/change)."
        ),
        "fieldError": (
            "Configure AEP Web SDK to fire formError / formValidation when "
            "required fields fail validation on submit."
        ),
        "formAbandon": (
            "Configure AEP Web SDK to fire formAbandon when a visitor starts the form "
            "and leaves without submitting."
        ),
        "formSubmit": (
            "Configure AEP Web SDK to fire formSubmit / formComplete after a "
            "successful form submission."
        ),
    }
    _PHASE_TITLES = {
        "formView": "Form Load / View",
        "formStart": "Form Start",
        "fieldError": "Form Validation Error",
        "formAbandon": "Form Abandonment",
        "formSubmit": "Form Submit",
    }

    def _append_form_scenario(
        scenario: Dict[str, Any],
        *,
        form_index: int,
        phase: str,
        hits: List[Dict[str, Any]],
        datalayer_pushes: Optional[List[Dict[str, Any]]] = None,
        form_address: Optional[Dict[str, Any]] = None,
    ) -> None:
        addr = form_address if isinstance(form_address, dict) else {}
        if addr.get("selector"):
            meta = dict(scenario.get("element_metadata") or {})
            meta["selector"] = addr.get("selector")
            if addr.get("selector_source"):
                meta["selector_source"] = addr.get("selector_source")
            if addr.get("selector_unique") is not None:
                meta["selector_unique"] = addr.get("selector_unique")
            meta["form_index"] = form_index
            meta["phase"] = phase
            scenario["element_metadata"] = meta
        if prescriptive_mode:
            from core.interaction.probes.prescriptive_probe import enrich_form_scenario_prescriptive

            scenario = enrich_form_scenario_prescriptive(
                scenario,
                form_index=form_index,
                phase=phase,
                hits=hits,
                datalayer_pushes=datalayer_pushes,
                platform=platform,
                session=session,
            )
        elif hits or datalayer_pushes:
            from core.interaction.tracking_evidence import attach_observed_tracking_evidence

            beacon_rows = [
                {"url": str(hit.get("url") or ""), "post_data": str(hit.get("post_data") or "")}
                for hit in hits
                if str(hit.get("url") or "").strip()
            ]
            scenario = attach_observed_tracking_evidence(
                scenario,
                beacons=beacon_rows,
                datalayer_pushes=list(datalayer_pushes or []),
            )
        form_tracking_scenarios.append(scenario)

    # Ensure adobeDataLayer/dataLayer push hook is active for this page.
    try:
        await page.evaluate(
            "() => { if (typeof window.__healProofResyncLayers === 'function') "
            "window.__healProofResyncLayers(); }"
        )
    except Exception:
        pass
    
    for i, f in enumerate(forms, 1):
        sel = f["selector"]
        form_address: Dict[str, Any] = {"selector": sel, "selector_source": "inventory"}
        try:
            from core.interaction.element_selector import stamp_live_selector_on_element

            form_loc = page.locator(sel).first
            if await form_loc.count() > 0:
                stamped = await stamp_live_selector_on_element(
                    form_loc, {"tag": "form", "control_label": f"Form {i}"}
                )
                if stamped.get("selector"):
                    form_address = {
                        "selector": stamped.get("selector"),
                        "selector_source": stamped.get("selector_source") or "",
                        "selector_unique": stamped.get("selector_unique"),
                    }
        except Exception:
            pass

        for phase, action_fn in [
            ("formView", _simulate_view),
            ("formStart", _simulate_start),
            ("fieldError", _simulate_error),
            ("formAbandon", _simulate_abandon),
            ("formSubmit", _simulate_submit),
        ]:
            attempt_started = time.time()
            attempt_outcome = "failed"
            attempt_tracking = None
            attempt_note = None
            phase_title = _PHASE_TITLES.get(phase, phase.replace("_", " ").title())
            fail_recommendation = _PHASE_RECOMMENDATIONS.get(
                phase, "Add event tracking for form interactions"
            )
            try:
                from core.interaction.probes.tracking_wait import (
                    AttemptDeadlineExceeded,
                    attempt_deadline,
                    wait_until_tracking,
                )

                async with attempt_deadline(FORM_PHASE_ATTEMPT_MAX_SECS):
                    t0 = time.time()
                    route_before = page.url
                    pushes_before = await _snapshot_heal_proof_pushes(page)
                    capture_before = await _snapshot_heal_proof_capture_state(page)

                    # Execute the action (site adobeDataLayer.push should fire here)
                    await action_fn(page.main_frame, sel)

                    # Optional AA/Launch nudge — synthetic _satellite.track pushes are filtered out
                    await _trigger_adobe_events(page.main_frame, sel, phase)

                    async def _phase_evidence_seen() -> bool:
                        for b in beacons:
                            if (
                                isinstance(b, dict)
                                and float(b.get("ts") or 0) >= t0
                                and b.get("etype") == phase
                            ):
                                return True
                        # Phase 5 polish: also early-exit when adobeDataLayer/dataLayer
                        # already has a matching phase push (common Launch path).
                        try:
                            pushes_now = await _snapshot_heal_proof_pushes(page)
                            phase_now = _phase_datalayer_pushes(
                                _datalayer_push_delta(pushes_before, pushes_now),
                                phase,
                            )
                            if phase_now:
                                return True
                        except Exception:
                            pass
                        return False

                    await wait_until_tracking(
                        _phase_evidence_seen,
                        max_seconds=WINDOW_SECS,
                        step_seconds=FORM_PHASE_WAIT_STEP_SECS,
                    )
                    t1 = time.time()

                    pushes_after = await _snapshot_heal_proof_pushes(page)
                    capture_after = await _snapshot_heal_proof_capture_state(page)
                    phase_candidates = _capture_entry_delta(
                        capture_before,
                        capture_after,
                    )
                    phase_pushes = _phase_datalayer_pushes(
                        [
                            dict(candidate["payload"])
                            for candidate in phase_candidates
                            if isinstance(candidate.get("payload"), dict)
                        ]
                        or _datalayer_push_delta(pushes_before, pushes_after),
                        phase,
                    )

                    # Check for captured network beacons
                    hits = [b for b in beacons if t0 <= b["ts"] <= t1]
                    # Attach site data-layer pushes so prescriptive enrich can score Adobe forms
                    for push in phase_pushes:
                        event_name = str(push.get("event") or push.get("eventName") or "").strip()
                        hits.append(
                            {
                                "ts": t1,
                                "platform": "DataLayer",
                                "etype": phase,
                                "snippet": event_name or phase,
                                "method": "push",
                                "url": "",
                                "post_data": "",
                                "datalayer_push": push,
                                "event": event_name,
                                "datalayer_candidates": [
                                    candidate
                                    for candidate in phase_candidates
                                    if candidate.get("payload") == push
                                ],
                                "capture_window": {
                                    "before_count": int(
                                        capture_before.get("sequence") or 0
                                    ),
                                    "after_count": int(
                                        capture_after.get("sequence") or 0
                                    ),
                                    "start_monotonic_ms": float(
                                        capture_before.get("monotonic_ms") or 0
                                    ),
                                    "end_monotonic_ms": float(
                                        capture_after.get("monotonic_ms") or 0
                                    ),
                                    "route_before": route_before,
                                    "route_after": page.url,
                                },
                            }
                        )
                    found = False
                    # Prefer Edge/AEP beacons — AEP form rows require platform=="AEP".
                    # DataLayer-only matches were counting as PASS here but then FAIL in aep.py.
                    matched_hit = None
                    for prefer in ("AEP", "AA", "Adobe", "Launch", TARGET_EDGE, "DataLayer"):
                        for h in hits:
                            if h.get("etype") == phase and h.get("platform") == prefer:
                                matched_hit = h
                                break
                        if matched_hit is not None:
                            break
                    if matched_hit is None:
                        for h in hits:
                            if h.get("etype") == phase:
                                matched_hit = h
                                break

                    if matched_hit is not None:
                        h = matched_hit
                        found = True
                        attempt_outcome = "ok"
                        if h.get("platform") == "DataLayer":
                            attempt_tracking = (
                                f"1+ DataLayer push(es), phase={phase}"
                                + (f", event={h.get('event')}" if h.get("event") else "")
                            )
                            evidence = [f"adobeDataLayer event={h.get('event') or phase}"]
                            details = (
                                f"Form {i} tracked {phase} via adobeDataLayer "
                                f"event '{h.get('event') or phase}'"
                            )
                        else:
                            attempt_tracking = (
                                f"1+ {h['platform']} call(s), phase={phase}"
                            )
                            evidence = [((h.get("url") or "")[:100] + "...") if h.get("url") else phase]
                            details = (
                                f"Form {i} successfully tracked {phase} event via {h['platform']}"
                            )
                        result = {
                            "form": i,
                            "phase": phase,
                            "status": "PASS",
                            "platform": h["platform"]
                        }
                        scenario_results.append(result)
                        _append_form_scenario(
                            {
                                "scenario_id": f"form_tracking_{i}_{phase}",
                                "scenario_title": f"Form {i} - {phase_title}",
                                "status": "PASS",
                                "evidence": evidence,
                                "details": details,
                                "recommendation": "Form tracking is working correctly",
                                "interaction_filter_key": "form",
                            },
                            form_index=i,
                            phase=phase,
                            hits=hits,
                            datalayer_pushes=phase_pushes,
                            form_address=form_address,
                        )

                    if not found:
                        attempt_outcome = "failed"
                        reason_code, miss_msg = describe_form_phase_miss_reason(hits, phase)
                        attempt_tracking = f"{reason_code}: {miss_msg}"
                        result = {
                            "form": i,
                            "phase": phase,
                            "status": "FAIL",
                            "platform": "-"
                        }
                        scenario_results.append(result)
                        _append_form_scenario(
                            {
                                "scenario_id": f"form_tracking_{i}_{phase}",
                                "scenario_title": f"Form {i} - {phase_title}",
                                "status": "FAIL",
                                "evidence": [
                                    f"reason_code={reason_code}",
                                    f"miss_reason={miss_msg}",
                                ],
                                "details": miss_msg,
                                "recommendation": fail_recommendation,
                                "interaction_filter_key": "form",
                                "reason_code": reason_code,
                                "miss_reason": miss_msg,
                            },
                            form_index=i,
                            phase=phase,
                            hits=hits,
                            datalayer_pushes=phase_pushes,
                            form_address=form_address,
                        )
            except AttemptDeadlineExceeded as e:
                attempt_outcome = "failed"
                attempt_note = f"attempt_timeout: phase exceeded {FORM_PHASE_ATTEMPT_MAX_SECS}s"
                attempt_tracking = "attempt_timeout"
                if audit_logger:
                    audit_logger.warning(
                        "Form %s %s hit attempt deadline (%.1fs): %s",
                        i,
                        phase,
                        FORM_PHASE_ATTEMPT_MAX_SECS,
                        e,
                    )
                result = {
                    "form": i,
                    "phase": phase,
                    "status": "FAIL",
                    "platform": "-",
                }
                scenario_results.append(result)
                _append_form_scenario(
                    {
                        "scenario_id": f"form_tracking_{i}_{phase}",
                        "scenario_title": f"Form {i} - {phase_title}",
                        "status": "FAIL",
                        "evidence": [f"reason_code=attempt_timeout"],
                        "details": (
                            f"Form {i} {phase} timed out after "
                            f"{FORM_PHASE_ATTEMPT_MAX_SECS:.0f}s (attempt_timeout)"
                        ),
                        "recommendation": fail_recommendation,
                        "interaction_filter_key": "form",
                        "reason_code": "attempt_timeout",
                    },
                    form_index=i,
                    phase=phase,
                    hits=[],
                    form_address=form_address,
                )
            except Exception as e:
                # CRITICAL: Always add FAIL scenario if exception occurs
                # This ensures failures are always reported in the issue list
                attempt_outcome = "failed"
                attempt_note = str(e)
                if audit_logger:
                    audit_logger.warning(f"Exception during form {i} {phase} tracking: {str(e)}")
                
                # Add FAIL scenario even when exception occurs
                result = {
                    "form": i,
                    "phase": phase,
                    "status": "FAIL",
                    "platform": "-"
                }
                scenario_results.append(result)
                _append_form_scenario(
                    {
                        "scenario_id": f"form_tracking_{i}_{phase}",
                        "scenario_title": f"Form {i} - {phase_title}",
                        "status": "FAIL",
                        "evidence": [f"Exception occurred: {str(e)[:100]}"],
                        "details": f"Form {i} {phase} tracking failed with exception: {str(e)}",
                        "recommendation": fail_recommendation,
                        "interaction_filter_key": "form",
                        "reason_code": "probe_error",
                    },
                    form_index=i,
                    phase=phase,
                    hits=[],
                    form_address=form_address,
                )
            finally:
                try:
                    from core.interaction.detection_logger import log_interaction_attempt

                    log_interaction_attempt(
                        audit_logger,
                        url=url,
                        stage="form_tracking",
                        action=phase,
                        label=f"Form {i}",
                        index=i,
                        outcome=attempt_outcome,
                        duration_s=max(0.0, time.time() - attempt_started),
                        selector=sel,
                        tracking=attempt_tracking,
                        note=attempt_note,
                        interaction_type="form",
                    )
                except Exception:
                    pass
    
    if audit_logger:
        passed = len([r for r in scenario_results if r['status'] == 'PASS'])
        total = len(scenario_results)
        audit_logger.info(f"Form tracking analysis completed: {passed}/{total} scenarios passed")
    
    return {
        "form_scenarios": form_tracking_scenarios,
        "scenario_results": scenario_results,
        "total_scenarios": len(scenario_results),
        "passed_scenarios": len([r for r in scenario_results if r['status'] == 'PASS']),
        "failed_scenarios": len([r for r in scenario_results if r['status'] == 'FAIL']),
        "forms_found": len(forms),
        "tracking_beacons_captured": len([b for b in beacons if b["etype"] != "unknown"])
    }


# ==================== STANDALONE MAIN ====================
async def audit():
    print("Process started: Form event tracking audit")
    print(f"Target URL: {START_URL}\n")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=HEADLESS)
        context = await browser.new_context()
        page = await context.new_page()

        # Ensure URL has protocol
        url = START_URL
        if not url.startswith(('http://', 'https://')):
            url = f"https://{url}"

        await page.goto(url, wait_until="load")
        await asyncio.sleep(POST_NAV_BUFFER_MS / 1000)
        
        # Run form tracking analysis
        results = await run_form_tracking_analysis(url, page)
        
        await context.close()
        await browser.close()

    print("Process completed: All scenarios tested\n")
    
    # Summary output
    print("\n" + "="*60)
    print("SCENARIO RESULTS SUMMARY")
    print("="*60)
    print(f"{'Form':<6} {'Phase':<12} {'Status':<8} {'Platform':<10}")
    print("-"*60)
    
    for result in results['scenario_results']:
        print(f"Form {result['form']:<3} {result['phase']:<12} {result['status']:<8} {result['platform']:<10}")
    
    passed = len([r for r in results['scenario_results'] if r['status'] == 'PASS'])
    total = len(results['scenario_results'])
    
    print("-"*60)
    print(f"Total Scenarios: {total} | Passed: {passed} | Failed: {total - passed}")
    print("="*60)

# ==================== RUN ====================
if __name__ == "__main__":
    import sys, io
    if hasattr(sys.stdout, "buffer"):
        try:
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
        except Exception:
            pass
    asyncio.run(audit())