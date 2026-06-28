"""Tags/Launch (Reactor) client for the unified Web SDK deploy (WBS 2.0).

The Web SDK deploy path runs a Tags sub-flow — Web SDK (alloy) extension + XDM
rules/data elements + build/publish — through this interface, so it can be
exercised end-to-end **without firing live Reactor writes**.

Selection defaults to :class:`MockTagsClient` via ``TAGS_MODE=mock``. Live requires
an explicit opt-in (``TAGS_MODE=live``) **and** a designated throwaway test
property — the 25 visible Launch properties are live client production; never
deploy to them. There is intentionally **no ``auto``** for Tags: Reactor being
entitled is not sufficient justification to write to a property.

Concrete real operations are filled in by later WBS items:
  ``install_websdk_extension`` -> 2.1 · ``create_xdm_data_element``/``create_websdk_rule`` -> 2.2 · ``build_and_publish`` -> 2.3
"""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

WEBSDK_EXTENSION_NAME = "Adobe Experience Platform Web SDK"


def _stable_hex(text: str, length: int = 22) -> str:
    return hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:length]


class TagsClient(ABC):
    """Interface the unified Web SDK deploy uses for every Tags/Launch operation."""

    mode: str = "mock"

    @property
    def is_mock(self) -> bool:
        return self.mode == "mock"

    @abstractmethod
    async def ensure_property(self, name: str, domain: str) -> Dict[str, Any]:
        """Create or reuse a Launch property. Returns ``{property_id, ...}``."""

    @abstractmethod
    async def install_websdk_extension(self, property_id: str, datastream_id: str) -> Dict[str, Any]:
        """Install the Web SDK (alloy) extension, configured with the datastream id (WBS 2.1)."""

    @abstractmethod
    async def create_xdm_data_element(self, property_id: str, name: str, xdm_path: str) -> Dict[str, Any]:
        """Create an XDM data element (WBS 2.2). Returns ``{data_element_id, ...}``."""

    @abstractmethod
    async def create_websdk_rule(
        self, property_id: str, name: str, data_element_refs: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Create a Web SDK 'send event' rule with an XDM payload (WBS 2.2)."""

    @abstractmethod
    async def build_and_publish(self, property_id: str, environment: str = "staging") -> Dict[str, Any]:
        """Build + publish the library so the Web SDK rules go live (WBS 2.3)."""


class MockTagsClient(TagsClient):
    """Returns canned, deterministic Tags IDs without touching Reactor."""

    mode = "mock"

    def __init__(self, property_id: Optional[str] = None):
        self._property_id = property_id

    async def ensure_property(self, name: str, domain: str) -> Dict[str, Any]:
        property_id = self._property_id or f"PR{_stable_hex(f'prop:{name}')}"
        return {"property_id": property_id, "name": name, "domain": domain, "mock": True}

    async def install_websdk_extension(self, property_id: str, datastream_id: str) -> Dict[str, Any]:
        return {
            "extension_id": f"EX{_stable_hex(f'alloy:{property_id}')}",
            "property_id": property_id,
            "datastream_id": datastream_id,
            "name": WEBSDK_EXTENSION_NAME,
            "mock": True,
        }

    async def create_xdm_data_element(self, property_id: str, name: str, xdm_path: str) -> Dict[str, Any]:
        return {
            "data_element_id": f"DE{_stable_hex(f'de:{property_id}:{name}')}",
            "name": name,
            "xdm_path": xdm_path,
            "mock": True,
        }

    async def create_websdk_rule(
        self, property_id: str, name: str, data_element_refs: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        return {
            "rule_id": f"RL{_stable_hex(f'rule:{property_id}:{name}')}",
            "name": name,
            "data_element_refs": list(data_element_refs or []),
            "mock": True,
        }

    async def build_and_publish(self, property_id: str, environment: str = "staging") -> Dict[str, Any]:
        return {
            "library_id": f"LB{_stable_hex(f'lib:{property_id}')}",
            "build_id": f"BLD{_stable_hex(f'build:{property_id}:{environment}', 20)}",
            "status": "succeeded",
            "environment": environment,
            "mock": True,
        }


class RealTagsClient(TagsClient):
    """Delegates to AutotagService Reactor funcs. Live writes need a test property."""

    mode = "live"

    def __init__(self, service: Any, access_token: str, credentials: Any):
        self._service = service
        self._token = access_token
        self._credentials = credentials
        # Captured from install_websdk_extension; data elements/rules need the alloy extension id.
        self._extension_id = ""

    async def ensure_property(self, name: str, domain: str) -> Dict[str, Any]:
        result = await self._service.create_property(self._token, self._credentials, name, domain)
        property_id = str(((result or {}).get("data") or {}).get("id") or "")
        return {"property_id": property_id, "name": name, "domain": domain}

    async def install_websdk_extension(self, property_id: str, datastream_id: str) -> Dict[str, Any]:
        result = await self._service.install_websdk_extension(
            self._token, self._credentials, property_id, datastream_id
        )
        self._extension_id = str((result or {}).get("extension_id") or "")
        return result

    async def create_xdm_data_element(self, property_id: str, name: str, xdm_path: str) -> Dict[str, Any]:
        return await self._service.create_xdm_data_element(
            self._token, self._credentials, property_id, self._extension_id, name, xdm_path
        )

    async def create_websdk_rule(
        self, property_id: str, name: str, data_element_refs: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        return await self._service.create_websdk_rule(
            self._token, self._credentials, property_id, self._extension_id, name, data_element_refs
        )

    async def build_and_publish(self, property_id: str, environment: str = "staging") -> Dict[str, Any]:
        return await self._service.build_and_publish_websdk(
            self._token, self._credentials, property_id, environment
        )


# --------------------------------------------------------------------------- #
# Mode switch + factory
# --------------------------------------------------------------------------- #
def _normalize_mode(mode: Optional[str]) -> str:
    value = str(mode or "").strip().lower()
    return value if value in ("mock", "live") else "mock"


def get_tags_client(
    *,
    mode: Optional[str] = None,
    service: Any = None,
    access_token: Optional[str] = None,
    credentials: Any = None,
    mock_property_id: Optional[str] = None,
) -> TagsClient:
    """Return a Mock or Real Tags client. Defaults to mock; ``live`` is explicit only.

    ``mode=None`` reads ``env_tags_mode()`` (default ``mock``). Any unknown value
    resolves to ``mock`` so a typo can never trigger a live Reactor write.
    """
    from env_defaults import env_tags_mode

    resolved = _normalize_mode(mode if mode is not None else env_tags_mode())
    if resolved == "live":
        return RealTagsClient(service, access_token, credentials)
    return MockTagsClient(property_id=mock_property_id)
