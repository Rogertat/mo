"""Platform plugin Protocols (Step 2.1) — architecture §5.3 / §11.

No concrete implementations here. Wrappers land in Phases 2.3–2.5.
Result TypedDicts live in ``core.heal.manifest`` and mirror keys already
persisted in production (no new required API fields).
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class IAuditAdapter(Protocol):
    def run(self, url: str, contract: Any, scope: Any) -> list: ...


@runtime_checkable
class IScanDetector(Protocol):
    def detect(self, page: Any) -> dict: ...


@runtime_checkable
class IDeployClient(Protocol):
    def configure(self, credentials: dict) -> Any: ...


@runtime_checkable
class IHealExecutor(Protocol):
    def execute(self, heal_rows: list, config: Any) -> dict: ...


@runtime_checkable
class IPublishService(Protocol):
    def publish(self, manifest: dict, environment: str) -> dict: ...


@runtime_checkable
class IProofDriver(Protocol):
    async def verify(self, url: str, expected_contract: Any) -> dict: ...


@runtime_checkable
class IRollback(Protocol):
    def revert(self, manifest: dict, scope: Any) -> dict: ...
