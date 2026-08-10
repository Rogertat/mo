"""Detection fixture helpers for Tag Diagnostics Phase 0+.

Loads beacon/element JSON corpora and serves HTML pages via a local HTTP server
so CDP / browser tests can hit self-contained fixture pages without the network.
"""

from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Iterator, List
from urllib.request import urlopen

FIXTURES_ROOT = Path(__file__).resolve().parent.parent / "fixtures"
BEACONS_DIR = FIXTURES_ROOT / "beacons"
ELEMENTS_DIR = FIXTURES_ROOT / "elements"
PAGES_DIR = FIXTURES_ROOT / "pages"
CDP_ARCH_DIR = FIXTURES_ROOT / "cdp_arch"

EXPECTED_DIR = FIXTURES_ROOT / "expected"

REQUIRED_CDP_ARCH_FILES = (
    "index.html",
    "a.html",
    "b.html",
    "c.html",
    "spa.html",
    "journey.html",
    "journey-results.html",
    "js-link.html",
    "no-beacon.html",
    "popup.html",
)

REQUIRED_BEACON_FILES = (
    "launch_get_pageview.json",
    "launch_get_click.json",
    "launch_post_click.json",
    "launch_post_pageview.json",
    "gtm_collect_page_view.json",
    "gtm_collect_click.json",
    "gtm_first_party_collect.json",
    "aep_interact_pageview.json",
    "aep_interact_linkclick.json",
    "aep_interact_identity.json",
)

REQUIRED_ELEMENT_FILES = (
    "cta_bootstrap_dropdown_toggle.json",
    "cta_inside_dropdown_container.json",
    "button_aria_haspopup.json",
    "hamburger_menu_toggle.json",
    "true_hover_dropdown.json",
    "search_box.json",
    "logo_link.json",
    "cms_wp_menu_cta.json",
)

REQUIRED_PAGE_FILES = (
    "page_post_beacon.html",
    "page_click_delayed_beacon.html",
    "page_click_delayed_beacon_dest.html",
    "page_spa_route.html",
    "page_consent_gated.html",
    "page_consent_gated_iframe.html",
    "page_simple_static.html",
    "page_cms_like.html",
)


def load_json_fixture(path: Path) -> Dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Fixture must be a JSON object: {path}")
    return data


def load_beacon(name: str) -> Dict[str, Any]:
    """Load a beacon fixture by file stem or filename."""
    filename = name if name.endswith(".json") else f"{name}.json"
    return load_json_fixture(BEACONS_DIR / filename)


def load_element(name: str) -> Dict[str, Any]:
    filename = name if name.endswith(".json") else f"{name}.json"
    return load_json_fixture(ELEMENTS_DIR / filename)


def list_beacon_fixtures() -> List[Path]:
    return sorted(BEACONS_DIR.glob("*.json"))


def list_element_fixtures() -> List[Path]:
    return sorted(ELEMENTS_DIR.glob("*.json"))


def list_page_fixtures() -> List[Path]:
    return sorted(PAGES_DIR.glob("*.html"))


class _FixtureRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, directory: str | None = None, **kwargs):
        super().__init__(*args, directory=directory, **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A003 — stdlib signature
        # Keep pytest output quiet.
        return


@contextmanager
def start_fixture_server(directory: Path | None = None) -> Iterator[str]:
    """Serve ``directory`` (default: pages/) on an ephemeral localhost port.

    Yields the base URL, e.g. ``http://127.0.0.1:54321``.
    """
    root = Path(directory or PAGES_DIR).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Fixture pages directory missing: {root}")

    class _Handler(_FixtureRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(root), **kwargs)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    host, port = server.server_address[:2]
    base_url = f"http://{host}:{port}"

    thread = threading.Thread(target=server.serve_forever, name="detection-fixture-server", daemon=True)
    thread.start()
    try:
        yield base_url
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def fetch_fixture_page(base_url: str, page_name: str) -> str:
    """GET an HTML page from the fixture server; return response body text."""
    url = f"{base_url.rstrip('/')}/{page_name.lstrip('/')}"
    with urlopen(url, timeout=5) as resp:  # noqa: S310 — local fixture server only
        return resp.read().decode("utf-8", errors="replace")
