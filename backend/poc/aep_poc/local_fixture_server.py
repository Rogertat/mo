"""Tiny local HTTP server: fixture page + mock Adobe Edge /ee/v1/interact."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional, Tuple
from urllib.parse import urlparse

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
HTML_PATH = FIXTURES_DIR / "aep_click_page.html"
SCROLL_HTML_PATH = FIXTURES_DIR / "aep_scroll_page.html"


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            data = HTML_PATH.read_bytes()
        elif path in ("/scroll", "/scroll.html"):
            data = SCROLL_HTML_PATH.read_bytes()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        _ = self.rfile.read(length) if length else b""
        # Accept any /ee/.../vN/interact|collect so path matching mirrors production.
        if "/ee/" in path and ("/interact" in path or "/collect" in path):
            body = json.dumps({"handle": [], "requestId": "poc-local"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)


def start_fixture_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    page: str = "click",
) -> Tuple[ThreadingHTTPServer, str]:
    if not HTML_PATH.is_file():
        raise FileNotFoundError(f"Missing fixture HTML: {HTML_PATH}")
    if page == "scroll" and not SCROLL_HTML_PATH.is_file():
        raise FileNotFoundError(f"Missing scroll fixture HTML: {SCROLL_HTML_PATH}")
    server = ThreadingHTTPServer((host, port), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    path = "/scroll" if page == "scroll" else "/"
    base = f"http://{host}:{port}{path}"
    return server, base


def stop_fixture_server(server: Optional[ThreadingHTTPServer]) -> None:
    if server is None:
        return
    try:
        server.shutdown()
        server.server_close()
    except Exception:
        pass
