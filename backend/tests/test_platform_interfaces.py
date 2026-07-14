"""Unit tests for core.platform.interfaces (Step 2.1)."""

from __future__ import annotations

import pytest

from core.heal.manifest import (
    HealManifestDict,
    PresenceSignalsDict,
    ProofResultDict,
    PublishResultDict,
    RollbackResultDict,
)
from core.platform.interfaces import (
    IAuditAdapter,
    IDeployClient,
    IHealExecutor,
    IProofDriver,
    IPublishService,
    IRollback,
    IScanDetector,
)


class _MockAuditAdapter:
    def run(self, url: str, contract, scope) -> list:
        return [{"url": url, "status": "PASS"}]


class _MockScanDetector:
    def detect(self, page) -> dict:
        return {"adobe_launch": True, "gtm": False, "aep_websdk": False}


class _MockDeployClient:
    def configure(self, credentials: dict):
        return {"configured": True, "credentials_keys": sorted(credentials.keys())}


class _MockHealExecutor:
    def execute(self, heal_rows: list, config) -> dict:
        return {
            "platform": "launch",
            "created": {"rules": [], "data_elements": []},
            "updated": {"rules": [], "data_elements": []},
            "status": "verified",
        }


class _MockPublishService:
    def publish(self, manifest: dict, environment: str) -> dict:
        return {"success": True, "environment": environment, "library_id": "LB1"}


class _MockProofDriver:
    async def verify(self, url: str, expected_contract) -> dict:
        return {"status": "ok", "evidence": {"url": url}}


class _MockRollback:
    def revert(self, manifest: dict, scope) -> dict:
        return {"success": True, "message": "rolled back"}


class _MissingHealMethod:
    pass


@pytest.mark.parametrize(
    "protocol,instance",
    [
        (IAuditAdapter, _MockAuditAdapter()),
        (IScanDetector, _MockScanDetector()),
        (IDeployClient, _MockDeployClient()),
        (IHealExecutor, _MockHealExecutor()),
        (IPublishService, _MockPublishService()),
        (IProofDriver, _MockProofDriver()),
        (IRollback, _MockRollback()),
    ],
)
def test_runtime_checkable_isinstance(protocol, instance):
    assert isinstance(instance, protocol)


def test_missing_method_is_not_protocol():
    assert not isinstance(_MissingHealMethod(), IHealExecutor)
    assert not isinstance(_MissingHealMethod(), IRollback)


def test_heal_executor_return_matches_manifest_typeddict():
    result: HealManifestDict = _MockHealExecutor().execute([], None)
    assert result["platform"] == "launch"
    assert "created" in result


def test_proof_rollback_publish_typeddicts():
    proof: ProofResultDict = {"status": "ok", "reason": "n/a"}
    rollback: RollbackResultDict = {"success": True, "skipped": False}
    publish: PublishResultDict = {"success": True, "library_id": "LB1"}
    signals: PresenceSignalsDict = {"adobe_launch": True, "gtm": False}
    assert proof["status"] == "ok"
    assert rollback["success"] is True
    assert publish["library_id"] == "LB1"
    assert signals["adobe_launch"] is True


def test_proof_driver_async_verify():
    import asyncio

    driver = _MockProofDriver()
    assert isinstance(driver, IProofDriver)
    result = asyncio.run(driver.verify("https://example.com", {"event": "cta"}))
    assert result["status"] == "ok"
