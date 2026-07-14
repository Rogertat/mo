"""AEP client interface with Mock + Real implementations (WBS 0.2).

The deploy orchestrator talks to AEP through this single interface instead of
calling the Adobe Platform API directly, so the AEP cloud steps can be exercised
end-to-end **without AEP access**:

    * :class:`MockAEPClient`  - returns canned, deterministic IDs (no network).
    * :class:`RealAEPClient`  - delegates to the existing ``AutotagService``
      ``create_aep_*`` funcs (real ``httpx`` calls). Used only when entitled.

Return shapes are kept **drop-in compatible** with what the orchestrator already
extracts from the real funcs (``core.deploy.orchestrator.execute_implementation``):
    * datatype / fieldgroup / schema -> ``{"$id": ..., "meta:altId": ...}``
    * dataset                        -> ``{"id": ...}`` (or ``{"@id"}`` / ``{"data": [...]}``)
Mock results additionally carry ``"mock": True`` so the deploy UI can show a
"simulated" badge (WBS 1.2).

The mode switch / factory (``get_aep_client``) lives in WBS 0.3; live datastream
creation (``RealAEPClient.create_datastream``) is built in WBS 1.5.
"""

from __future__ import annotations

import hashlib
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

# Placeholder datastream ID used by the mock and by config fallback (WBS 0.4).
# Real datastream IDs are 32-char hex; this is intentionally non-hex so it can
# never be mistaken for a live Adobe Edge Config ID.
MOCK_DATASTREAM_ID = "mock-datastream-0000-0000-0000"

_NS = "https://ns.adobe.com"


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", str(text or "").strip().lower()).strip("-")
    return cleaned or "mock"


def _stable_hex(text: str, length: int = 24) -> str:
    """Deterministic pseudo-ID so repeated mock calls look idempotent."""
    return hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:length]


class AEPClient(ABC):
    """Interface the deploy flow uses for every AEP cloud operation.

    Implementations hold their own auth/context, so callers pass only the
    domain arguments (title, refs, ids) — not tokens or sandbox names.
    """

    mode: str = "mock"

    @property
    def is_mock(self) -> bool:
        return self.mode == "mock"

    @abstractmethod
    async def get_tenant_id(self) -> str:
        """Return the AEP tenant namespace id (e.g. ``_acme``)."""

    @abstractmethod
    async def create_datatype(self, title: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        """Create a Schema Registry datatype. Returns a dict with ``$id``/``meta:altId``."""

    @abstractmethod
    async def create_fieldgroup(
        self, tenant_id: str, datatype_refs: Dict[str, str], title: str
    ) -> Dict[str, Any]:
        """Create a tenant field group (mixin). Returns a dict with ``$id``/``meta:altId``."""

    @abstractmethod
    async def create_web_event_schema(self, title: str, fieldgroup_ref: str) -> Dict[str, Any]:
        """Create the Web Event schema. Returns a dict with ``$id``/``meta:altId``."""

    @abstractmethod
    async def create_web_event_dataset(self, name: str, schema_id: str) -> Dict[str, Any]:
        """Create the Web Event dataset. Returns a dict with ``id`` (or ``@id``/``data``)."""

    @abstractmethod
    async def create_datastream(
        self, name: str, dataset_id: str, schema_id: str
    ) -> Dict[str, Any]:
        """Create a datastream, enable the AEP service, and bind the dataset (WBS 1.5).

        Returns a dict with ``id``/``datastream_id``.
        """

    async def bind_datastream_dataset(
        self, datastream_id: str, dataset_id: str, schema_id: str = ""
    ) -> Dict[str, Any]:
        """Bind an existing property datastream's AEP service to a dataset (+ optional schema)."""
        raise NotImplementedError(
            f"{type(self).__name__} does not implement bind_datastream_dataset"
        )


class MockAEPClient(AEPClient):
    """Returns canned, deterministic IDs without touching the network."""

    mode = "mock"

    def __init__(self, tenant_id: str = "_mocktenant", datastream_id: Optional[str] = None):
        self._tenant_id = tenant_id or "_mocktenant"
        self._tenant_key = self._tenant_id.lstrip("_")
        self._datastream_id = datastream_id or MOCK_DATASTREAM_ID

    async def get_tenant_id(self) -> str:
        return self._tenant_id

    def _resource(self, kind: str, title: str) -> Dict[str, Any]:
        h = _stable_hex(f"{kind}:{title}")
        return {
            "$id": f"{_NS}/{self._tenant_key}/{kind}/{h}",
            "meta:altId": f"_{self._tenant_key}.{kind}.{h}",
            "title": title,
            "mock": True,
        }

    async def create_datatype(self, title: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        return self._resource("datatypes", title)

    async def create_fieldgroup(
        self, tenant_id: str, datatype_refs: Dict[str, str], title: str
    ) -> Dict[str, Any]:
        # Field groups live under /mixins/ in Schema Registry.
        resource = self._resource("mixins", title)
        resource["datatype_refs"] = dict(datatype_refs or {})
        return resource

    async def create_web_event_schema(self, title: str, fieldgroup_ref: str) -> Dict[str, Any]:
        resource = self._resource("schemas", title)
        resource["fieldgroup_ref"] = fieldgroup_ref
        return resource

    async def create_web_event_dataset(self, name: str, schema_id: str) -> Dict[str, Any]:
        return {
            "id": _stable_hex(f"dataset:{name}"),
            "name": name,
            "schemaId": schema_id,
            "mock": True,
        }

    async def find_web_event_dataset_id(
        self, name: str, *, schema_id: str = ""
    ) -> str:
        return _stable_hex(f"dataset:{name}")

    async def create_datastream(
        self, name: str, dataset_id: str, schema_id: str
    ) -> Dict[str, Any]:
        return {
            "id": self._datastream_id,
            "datastream_id": self._datastream_id,
            "name": name,
            "datasetId": dataset_id,
            "schemaId": schema_id,
            "aep_service_enabled": True,
            "mock": True,
        }

    async def bind_datastream_dataset(
        self, datastream_id: str, dataset_id: str, schema_id: str = ""
    ) -> Dict[str, Any]:
        from core.platform.aep_websdk.datastream import datastream_bind_result

        return datastream_bind_result(
            str(datastream_id or self._datastream_id),
            dataset_id,
            schema_id=schema_id,
            mock=True,
        )


class RealAEPClient(AEPClient):
    """Delegates to the existing ``AutotagService`` AEP funcs (real httpx calls)."""

    mode = "live"

    def __init__(self, service: Any, access_token: str, credentials: Any, sandbox_name: str):
        self._service = service
        self._token = access_token
        self._credentials = credentials
        self._sandbox = sandbox_name

    async def get_tenant_id(self) -> str:
        return await self._service.get_aep_tenant_id(self._token, self._credentials, self._sandbox)

    async def create_datatype(self, title: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        return await self._service.create_aep_datatype(
            self._token, self._credentials, self._sandbox, title, properties
        )

    async def create_fieldgroup(
        self, tenant_id: str, datatype_refs: Dict[str, str], title: str
    ) -> Dict[str, Any]:
        return await self._service.create_aep_fieldgroup(
            self._token, self._credentials, self._sandbox, tenant_id, datatype_refs, title
        )

    async def create_web_event_schema(self, title: str, fieldgroup_ref: str) -> Dict[str, Any]:
        return await self._service.create_aep_web_event_schema(
            self._token, self._credentials, self._sandbox, title, fieldgroup_ref
        )

    async def create_web_event_dataset(self, name: str, schema_id: str) -> Dict[str, Any]:
        return await self._service.create_aep_web_event_dataset(
            self._token, self._credentials, self._sandbox, name, schema_id
        )

    async def find_web_event_dataset_id(
        self, name: str, *, schema_id: str = ""
    ) -> str:
        return await self._service.find_aep_web_event_dataset_id(
            self._token,
            self._credentials,
            self._sandbox,
            name,
            schema_id=schema_id,
        )

    async def create_datastream(
        self, name: str, dataset_id: str, schema_id: str
    ) -> Dict[str, Any]:
        return await self._service.create_aep_datastream(
            self._token, self._credentials, self._sandbox, name, dataset_id, schema_id
        )

    async def bind_datastream_dataset(
        self, datastream_id: str, dataset_id: str, schema_id: str = ""
    ) -> Dict[str, Any]:
        return await self._service.bind_aep_datastream_dataset(
            self._token,
            self._credentials,
            self._sandbox,
            datastream_id,
            dataset_id,
            schema_id=schema_id,
        )


# --------------------------------------------------------------------------- #
# Mode switch + factory (WBS 0.3)
# --------------------------------------------------------------------------- #
def get_aep_client(
    *,
    mode: Optional[str] = None,
    preflight: Any = None,
    service: Any = None,
    access_token: Optional[str] = None,
    credentials: Any = None,
    sandbox_name: str = "",
    mock_tenant_id: str = "_mocktenant",
    mock_datastream_id: Optional[str] = None,
) -> AEPClient:
    """Return a Mock or Real AEP client based on ``AEP_MODE`` / a preflight result.

    Modes:
        * ``mock`` -> always :class:`MockAEPClient`.
        * ``live`` -> always :class:`RealAEPClient` (requires ``access_token``).
        * ``auto`` (default) -> :class:`RealAEPClient` when ``preflight.aep_ready``
          is True, otherwise :class:`MockAEPClient`. With no preflight result the
          safe default is the mock (never silently go live).

    ``mode=None`` reads ``env_aep_mode()``. An unknown mode resolves to ``auto``.
    """
    from env_defaults import env_aep_mode

    resolved = _normalize_mode(mode if mode is not None else env_aep_mode())
    if resolved == "auto":
        ready = bool(preflight is not None and getattr(preflight, "aep_ready", False))
        resolved = "live" if ready else "mock"

    if resolved == "live":
        return RealAEPClient(service, access_token, credentials, sandbox_name)
    return MockAEPClient(tenant_id=mock_tenant_id, datastream_id=mock_datastream_id)


async def resolve_aep_client(
    credentials: Any,
    sandbox_name: str,
    *,
    mode: Optional[str] = None,
    service: Any = None,
    access_token: Optional[str] = None,
    mock_tenant_id: str = "_mocktenant",
    mock_datastream_id: Optional[str] = None,
) -> AEPClient:
    """Async helper: in ``auto`` mode, run the read-only preflight then build the client.

    For ``mock``/``live`` no preflight is run. The orchestrator passes the
    ``access_token`` it already obtained (used only when the resolved mode is live).
    """
    resolved = _normalize_mode(mode if mode is not None else _env_mode())
    preflight = None
    if resolved == "auto":
        from core.platform.launch.preflight import run_preflight

        preflight = await run_preflight(credentials, sandbox_name, service=service)

    return get_aep_client(
        mode=resolved,
        preflight=preflight,
        service=service,
        access_token=access_token,
        credentials=credentials,
        sandbox_name=sandbox_name,
        mock_tenant_id=mock_tenant_id,
        mock_datastream_id=mock_datastream_id,
    )


def _env_mode() -> str:
    from env_defaults import env_aep_mode

    return env_aep_mode()


def _normalize_mode(mode: Optional[str]) -> str:
    value = str(mode or "").strip().lower()
    return value if value in ("auto", "mock", "live") else "auto"
