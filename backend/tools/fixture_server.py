"""Serve promoted CDP arch fixtures on localhost."""

from __future__ import annotations

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

FIXTURES_ROOT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "cdp_arch"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


def start_fixture_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    handler = functools.partial(QuietHandler, directory=str(FIXTURES_ROOT))
    server = ThreadingHTTPServer((host, port), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def stop_fixture_server(server: ThreadingHTTPServer) -> None:
    server.shutdown()
    server.server_close()


def main() -> None:
    server = start_fixture_server()
    host, port = server.server_address[:2]
    print(f"Serving {FIXTURES_ROOT} at http://{host}:{port}/")
    threading.Event().wait()


if __name__ == "__main__":
    main()
