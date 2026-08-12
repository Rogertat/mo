"""Playwright-shaped page adapter over nodriver/CDP tabs.

Used by Quick Scan and post-heal runtime proof when ``AUDIT_BROWSER_ENGINE`` is
``nodriver`` / ``cdp`` / ``cdp-nodriver``. Callers keep ``page.goto`` /
``page.evaluate`` / ``page.on("request")`` style code. Heal proof never falls
back to Playwright.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional, Union

from core.browser.cdp_browser_supervisor import CdpBrowserSupervisor
from core.browser.nodriver_pool import NodriverBrowserLease, nodriver_enabled


URL_ABOUT_BLANK = "about:blank"

logger = logging.getLogger(__name__)

EventHandler = Callable[..., Any]


@dataclass
class _RequestLike:
    url: str
    resource_type: str = "other"
    method: str = "GET"
    post_data: str = ""
    headers: Dict[str, str] = field(default_factory=dict)


@dataclass
class _ResponseLike:
    url: str
    status: Optional[int] = None
    _body: Any = None

    async def body(self) -> Any:
        return self._body


class CdpLocator:
    """Minimal locator surface used by Quick Scan consent + heal proof actions."""

    def __init__(
        self,
        page: "CdpPageAdapter",
        selector: str,
        *,
        has_text: Optional[str] = None,
    ) -> None:
        self._page = page
        self._selector = selector
        self._has_text = str(has_text or "").strip() or None

    @property
    def first(self) -> "CdpLocator":
        return self

    def filter(self, *, has_text: str = "", **_kwargs: Any) -> "CdpLocator":
        return CdpLocator(self._page, self._selector, has_text=has_text)

    async def count(self) -> int:
        script = f"""
        (() => {{
          const nodes = Array.from(document.querySelectorAll({json.dumps(self._selector)}));
          const needle = {json.dumps(self._has_text or "")};
          if (!needle) return nodes.length;
          return nodes.filter((el) => (el.textContent || '').includes(needle)).length;
        }})()
        """
        try:
            return int(await self._page.evaluate(script) or 0)
        except Exception:
            return 0

    async def is_visible(self, timeout: float = 0) -> bool:
        _ = timeout
        script = f"""
        (() => {{
          const nodes = Array.from(document.querySelectorAll({json.dumps(self._selector)}));
          const needle = {json.dumps(self._has_text or "")};
          const el = needle
            ? nodes.find((n) => (n.textContent || '').includes(needle))
            : nodes[0];
          if (!el) return false;
          const style = window.getComputedStyle(el);
          if (!style || style.display === 'none' || style.visibility === 'hidden') return false;
          const rect = el.getBoundingClientRect();
          return rect.width > 0 && rect.height > 0;
        }})()
        """
        try:
            return bool(await self._page.evaluate(script))
        except Exception:
            return False

    async def click(self, timeout: float = 5000, **kwargs: Any) -> None:
        _ = timeout
        prevent_navigation = bool(kwargs.get("prevent_navigation"))
        if self._has_text:
            script = f"""
            (() => {{
              const nodes = Array.from(document.querySelectorAll({json.dumps(self._selector)}));
              const needle = {json.dumps(self._has_text)};
              const matches = nodes.filter((n) => (n.textContent || '').includes(needle));
              const visible = matches.find((el) => {{
                const r = el.getBoundingClientRect();
                const st = window.getComputedStyle(el);
                return r.width > 0 && r.height > 0 && st.display !== 'none' && st.visibility !== 'hidden';
              }});
              const el = visible || matches[0];
              if (!el) return false;
              el.scrollIntoView({{block: 'center', inline: 'nearest'}});
              if ({json.dumps(prevent_navigation)} && el.tagName === 'A') {{
                el.addEventListener('click', (evt) => {{ evt.preventDefault(); }}, {{ capture: true, once: true }});
              }}
              el.click();
              return true;
            }})()
            """
            ok = bool(await self._page.evaluate(script))
        else:
            from core.audit.cdp_slice.runtime import click_selector

            ok = await click_selector(
                self._page.tab,
                self._selector,
                prevent_navigation=prevent_navigation,
            )
        if not ok:
            raise TimeoutError(f"CDP click failed for selector: {self._selector}")

    async def fill(self, value: str, timeout: float = 5000) -> None:
        _ = timeout
        from core.audit.cdp_slice.runtime import fill_selector

        ok = await fill_selector(self._page.tab, self._selector, value)
        if not ok:
            raise TimeoutError(f"CDP fill failed for selector: {self._selector}")

    async def press(self, key: str, timeout: float = 5000) -> None:
        _ = timeout
        script = f"""
        (() => {{
          const el = document.querySelector({json.dumps(self._selector)});
          if (!el) return false;
          el.focus();
          el.dispatchEvent(new KeyboardEvent('keydown', {{ key: {json.dumps(key)}, bubbles: true }}));
          el.dispatchEvent(new KeyboardEvent('keyup', {{ key: {json.dumps(key)}, bubbles: true }}));
          if ({json.dumps(key)} === 'Enter') {{
            const form = el.closest('form');
            if (form) {{
              if (form.requestSubmit) form.requestSubmit();
              else form.submit();
            }}
          }}
          return true;
        }})()
        """
        ok = await self._page.evaluate(script)
        if not ok:
            raise TimeoutError(f"CDP press failed for selector: {self._selector}")

    async def get_attribute(self, name: str) -> Optional[str]:
        script = f"""
        (() => {{
          const el = document.querySelector({json.dumps(self._selector)});
          if (!el) return null;
          return el.getAttribute({json.dumps(name)});
        }})()
        """
        value = await self._page.evaluate(script)
        return None if value is None else str(value)

    async def evaluate(self, expression: str) -> Any:
        script = f"""
        (() => {{
          const el = document.querySelector({json.dumps(self._selector)});
          if (!el) return null;
          return ({expression})(el);
        }})()
        """
        return await self._page.evaluate(script)


class CdpMouse:
    def __init__(self, page: "CdpPageAdapter") -> None:
        self._page = page

    async def move(self, x: float, y: float) -> None:
        script = f"""
        (() => {{
          const evt = new MouseEvent('mousemove', {{
            bubbles: true, clientX: {float(x)}, clientY: {float(y)}
          }});
          document.dispatchEvent(evt);
          return true;
        }})()
        """
        try:
            await self._page.evaluate(script)
        except Exception:
            pass


def _normalize_js_for_nodriver(script: str, *, arg: Any = None) -> str:
    """Convert Playwright-style page.evaluate expressions into nodriver-callable JS.

    Playwright accepts ``() => value`` / ``(sel) => ...`` and invokes them.
    Nodriver's ``tab.evaluate`` runs the string as an expression; bare arrow
    functions are not called, so the result is ``None``.
    """
    s = str(script or "").strip()
    if not s:
        return "undefined"
    if arg is not None:
        payload = json.dumps(arg)
        return f"({s})({payload})"
    # Already an IIFE: (() => ...)() or (function(){...})()
    compact = "".join(s.split())
    if compact.startswith("(()=>") or compact.startswith("(function"):
        return s
    if s.startswith("()") or s.startswith("async ()") or s.startswith("function"):
        return f"({s})()"
    # (sel) => ... without arg should still be safe to leave; callers pass arg.
    if s.lstrip().startswith("(") and "=>" in s[:80]:
        # Zero-arg form may be written as ( ) =>
        head = s[: s.find("=>") + 2] if "=>" in s else ""
        if "()" in head.replace(" ", "") or head.replace(" ", "").startswith("()=>"):
            return f"({s})()"
    return s


def _decode_nodriver_deep_value(value: Any) -> Any:
    """Convert CDP deep-serialized values into normal Python types.

    Nodriver's ``tab.evaluate`` defaults to deep serialization. Plain JS objects
    arrive as ``[[key, value], ...]`` entry lists (not dicts). Nested object /
    array payloads may also appear as ``{"type": "object"|"array", "value": ...}``.
    """
    if isinstance(value, dict):
        type_ = value.get("type") or value.get("type_")
        if type_ == "object" and isinstance(value.get("value"), list):
            return _decode_nodriver_deep_value(value["value"])
        if type_ == "array" and isinstance(value.get("value"), list):
            return [_decode_nodriver_deep_value(item) for item in value["value"]]
        if type_ in {"string", "number", "boolean", "bigint"} and "value" in value:
            return value["value"]
        if type_ in {"undefined", "null"}:
            return None
        return {str(k): _decode_nodriver_deep_value(v) for k, v in value.items()}
    if isinstance(value, list):
        if value and all(
            isinstance(item, (list, tuple))
            and len(item) == 2
            and isinstance(item[0], str)
            for item in value
        ):
            return {
                str(key): _decode_nodriver_deep_value(item)
                for key, item in value
            }
        return [_decode_nodriver_deep_value(item) for item in value]
    return value


def _parse_evaluate_result(raw: Any) -> Any:
    """Parse adapter evaluate results (JSON string or deep-serialized value)."""
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw
    return _decode_nodriver_deep_value(raw)


def coerce_evaluate_object(value: Any) -> Dict[str, Any]:
    """Best-effort coerce an evaluate result into a dict for presence checks."""
    decoded = _parse_evaluate_result(value)
    return decoded if isinstance(decoded, dict) else {}


class CdpPageAdapter:
    """Nodriver tab with a Playwright-like API used by Quick Scan / heal proof."""

    def __init__(
        self,
        tab: Any,
        *,
        lease: Optional[NodriverBrowserLease] = None,
        supervisor: Optional[CdpBrowserSupervisor] = None,
        owns_lease: bool = False,
    ) -> None:
        self.tab = tab
        self._lease = lease
        self._supervisor = supervisor
        self._owns_lease = owns_lease
        self._request_handlers: List[EventHandler] = []
        self._response_handlers: List[EventHandler] = []
        self._network_attached = False
        self._closed = False
        self.mouse = CdpMouse(self)
        self._last_nav_status: Optional[int] = None

    @property
    def url(self) -> str:
        try:
            value = getattr(self.tab, "url", None)
            if value:
                return str(value)
        except Exception:
            pass
        return ""

    async def title(self) -> str:
        try:
            value = await self.evaluate("() => document.title || ''")
            return str(value or "")
        except Exception:
            return ""

    def on(self, event: str, handler: EventHandler) -> None:
        key = str(event or "").strip().lower()
        if key == "request":
            self._request_handlers.append(handler)
        elif key == "response":
            self._response_handlers.append(handler)

    def remove_listener(self, event: str, handler: EventHandler) -> None:
        key = str(event or "").strip().lower()
        bucket = (
            self._request_handlers
            if key == "request"
            else self._response_handlers
            if key == "response"
            else None
        )
        if bucket is None:
            return
        try:
            bucket.remove(handler)
        except ValueError:
            pass

    async def ensure_network(self) -> None:
        if self._network_attached:
            return
        from nodriver import cdp

        await self.tab.send(cdp.network.enable())

        def on_request(event: Any) -> None:
            request = getattr(event, "request", None)
            url = str(getattr(request, "url", "") or "")
            method = str(getattr(request, "method", "") or "GET")
            post_data = str(getattr(request, "post_data", "") or "")
            headers_raw = getattr(request, "headers", None) or {}
            headers: Dict[str, str] = {}
            if isinstance(headers_raw, dict):
                headers = {str(k): str(v) for k, v in headers_raw.items()}
            resource_type = str(
                getattr(event, "type", None)
                or getattr(event, "resource_type", None)
                or "other"
            ).lower()
            req = _RequestLike(
                url=url,
                resource_type=resource_type,
                method=method,
                post_data=post_data,
                headers=headers,
            )
            self._dispatch(self._request_handlers, req)

        def on_response(event: Any) -> None:
            response = getattr(event, "response", None)
            url = str(getattr(response, "url", "") or "")
            status = getattr(response, "status", None)
            try:
                status_i = int(status) if status is not None else None
            except Exception:
                status_i = None
            if url and (self.url == "" or url.rstrip("/") == str(self.url or "").rstrip("/")):
                self._last_nav_status = status_i
            resp = _ResponseLike(url=url, status=status_i, _body=None)
            self._dispatch(self._response_handlers, resp)

        self.tab.add_handler(cdp.network.RequestWillBeSent, on_request)
        try:
            self.tab.add_handler(cdp.network.ResponseReceived, on_response)
        except Exception:
            pass
        self._network_attached = True

    def _dispatch(self, handlers: List[EventHandler], payload: Any) -> None:
        for handler in list(handlers):
            try:
                result = handler(payload)
                if inspect.isawaitable(result):
                    try:
                        loop = asyncio.get_running_loop()
                        loop.create_task(result)
                    except RuntimeError:
                        pass
            except Exception as exc:
                logger.debug("CDP page event handler failed: %s", exc)

    async def add_init_script(self, script: str) -> None:
        from nodriver import cdp

        await self.tab.send(cdp.page.enable())
        await self.tab.send(
            cdp.page.add_script_to_evaluate_on_new_document(source=str(script or ""))
        )

    async def goto(
        self,
        url: str,
        *,
        wait_until: str = "domcontentloaded",
        timeout: float = 45000,
    ) -> Optional[_ResponseLike]:
        _ = wait_until
        await self.ensure_network()
        timeout_s = max(1.0, float(timeout) / 1000.0)
        try:
            await asyncio.wait_for(self.tab.get(url), timeout=timeout_s)
        except asyncio.TimeoutError as exc:
            raise TimeoutError(f"CDP navigation timeout for {url}") from exc
        await asyncio.sleep(0.2)
        return _ResponseLike(url=url, status=self._last_nav_status)

    async def reload(
        self,
        *,
        wait_until: str = "domcontentloaded",
        timeout: float = 45000,
    ) -> Optional[_ResponseLike]:
        _ = wait_until
        current = self.url or URL_ABOUT_BLANK
        return await self.goto(current, timeout=timeout)

    async def wait_for_timeout(self, timeout_ms: float) -> None:
        await asyncio.sleep(max(0.0, float(timeout_ms) / 1000.0))

    async def wait_for_load_state(self, state: str = "load", timeout: float = 5000) -> None:
        _ = state
        await asyncio.sleep(min(0.5, max(0.0, float(timeout) / 1000.0)))

    async def evaluate(self, expression: Union[str, Callable[..., Any]], arg: Any = None) -> Any:
        if callable(expression):
            raise TypeError("CdpPageAdapter.evaluate expects a JavaScript string, not a Python callable")
        script = _normalize_js_for_nodriver(str(expression or ""), arg=arg)
        # Nodriver deep-serializes plain objects as [[key, value], ...] lists.
        # JSON round-trip restores Playwright-like dict/list/primitive results so
        # quick-scan presence checks (hasAlloy, hasSatellite, …) are not discarded.
        encoded = (
            "(() => {\n"
            f"  const __xdr_v = ({script});\n"
            "  if (__xdr_v === undefined) return 'null';\n"
            "  try { return JSON.stringify(__xdr_v); }\n"
            "  catch (e) { return 'null'; }\n"
            "})()"
        )
        raw = await self.tab.evaluate(encoded)
        return _parse_evaluate_result(raw)

    async def wait_for_function(
        self,
        expression: str,
        *,
        timeout: float = 5000,
        polling: float = 200,
    ) -> Any:
        deadline = time.monotonic() + (max(0.0, float(timeout)) / 1000.0)
        last_error: Optional[Exception] = None
        while time.monotonic() < deadline:
            try:
                value = await self.evaluate(expression)
                if value:
                    return value
            except Exception as exc:
                last_error = exc
            await asyncio.sleep(max(0.05, float(polling) / 1000.0))
        raise TimeoutError(
            f"wait_for_function timed out after {timeout}ms"
            + (f": {last_error}" if last_error else "")
        )

    def locator(self, selector: str) -> CdpLocator:
        return CdpLocator(self, selector)

    async def click(self, selector: str, timeout: float = 5000) -> None:
        await self.locator(selector).click(timeout=timeout)

    async def hover(
        self,
        selector: str,
        timeout: float = 5000,
        *,
        prefer_label: str = "",
    ) -> None:
        _ = timeout
        from core.audit.cdp_slice.runtime import hover_selector

        ok = await hover_selector(self.tab, selector, prefer_label=prefer_label)
        if not ok:
            raise TimeoutError(f"CDP hover failed for selector: {selector}")

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            closer = getattr(self.tab, "close", None)
            if callable(closer):
                result = closer()
                if inspect.isawaitable(result):
                    await result
        except Exception:
            pass
        if self._owns_lease and self._supervisor is not None and self._lease is not None:
            try:
                await self._supervisor.checkin(self._lease)
            except Exception:
                pass
            self._lease = None


class CdpBrowserSession:
    """Multi-page CDP session for heal runtime_proof (one Chromium lease)."""

    def __init__(self) -> None:
        self.supervisor = CdpBrowserSupervisor()
        self.lease: Optional[NodriverBrowserLease] = None

    async def start(self) -> "CdpBrowserSession":
        self.lease = await self.supervisor.checkout()
        return self

    async def new_page(self) -> CdpPageAdapter:
        if self.lease is None:
            raise RuntimeError("CDP browser session is not started")
        tab = await self.supervisor.open_tab(self.lease, URL_ABOUT_BLANK)
        page = CdpPageAdapter(tab, lease=self.lease, supervisor=self.supervisor, owns_lease=False)
        await page.ensure_network()
        return page

    async def close(self) -> None:
        if self.lease is not None:
            await self.supervisor.checkin(self.lease)
            self.lease = None


@asynccontextmanager
async def open_cdp_page():
    """Yield a single CDP page that owns its Chromium lease (Quick Scan / AEP proof)."""
    if not nodriver_enabled():
        raise RuntimeError("open_cdp_page requires AUDIT_BROWSER_ENGINE=nodriver|cdp")
    supervisor = CdpBrowserSupervisor()
    lease = await supervisor.checkout()
    tab = await supervisor.open_tab(lease, URL_ABOUT_BLANK)
    page = CdpPageAdapter(tab, lease=lease, supervisor=supervisor, owns_lease=False)
    await page.ensure_network()
    try:
        yield page
    finally:
        try:
            await page.close()
        except Exception:
            pass
        try:
            await supervisor.checkin(lease)
        except Exception:
            pass


async def acquire_cdp_quick_scan_page() -> CdpPageAdapter:
    """Checkout a CDP page for Quick Scan (caller must ``await page.close()`` then checkin via owns)."""
    supervisor = CdpBrowserSupervisor()
    lease = await supervisor.checkout()
    tab = await supervisor.open_tab(lease, URL_ABOUT_BLANK)
    page = CdpPageAdapter(tab, lease=lease, supervisor=supervisor, owns_lease=True)
    await page.ensure_network()
    return page
