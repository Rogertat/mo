"""Shared surgical rollback scope across Launch / GTM / AEP (Phase 3).

Auto-rollback from proof must never infer full-property undo from empty
scenario lists. Explicit ``full_rollback=True`` is required for Option B /
include_base full undo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class RollbackScope:
    """Platform-neutral rollback targeting."""

    config_id: int
    project_id: int
    implementation_id: str
    scenario_ids: List[str] = field(default_factory=list)
    row_keys: List[str] = field(default_factory=list)
    event_names: List[str] = field(default_factory=list)
    full_rollback: bool = False
    include_base: bool = False
    db: Any = None
    rolled_back_by_email: Optional[str] = None
    rolled_back_by_user_id: Optional[int] = None
    tags_client: Any = None
    credentials_override: Any = None

    def __post_init__(self) -> None:
        self.implementation_id = str(self.implementation_id or "").strip()
        self.config_id = int(self.config_id or 0)
        self.project_id = int(self.project_id or 0)
        self.scenario_ids = [
            str(s).strip() for s in (self.scenario_ids or []) if str(s).strip()
        ]
        self.row_keys = [
            str(k).strip() for k in (self.row_keys or []) if str(k).strip()
        ]
        self.event_names = [
            str(e).strip() for e in (self.event_names or []) if str(e).strip()
        ]
        if self.full_rollback:
            self.include_base = True

    @property
    def is_surgical(self) -> bool:
        return not self.full_rollback

    @property
    def has_target_identifiers(self) -> bool:
        return bool(self.scenario_ids or self.row_keys or self.event_names)

    def validate_for_auto_rollback(self) -> Optional[str]:
        """Return a skip reason when auto-rollback cannot safely proceed."""
        if self.db is None and self.tags_client is None:
            return "missing_db_in_scope"
        if self.full_rollback:
            return None
        if not self.has_target_identifiers:
            return "empty_rollback_scope"
        return None

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "config_id": self.config_id,
            "project_id": self.project_id,
            "implementation_id": self.implementation_id,
            "scenario_ids": list(self.scenario_ids),
            "row_keys": list(self.row_keys),
            "event_names": list(self.event_names),
            "full_rollback": bool(self.full_rollback),
            "include_base": bool(self.include_base),
        }
        if self.db is not None:
            out["db"] = self.db
        if self.tags_client is not None:
            out["tags_client"] = self.tags_client
        if self.rolled_back_by_email:
            out["rolled_back_by_email"] = self.rolled_back_by_email
        if self.rolled_back_by_user_id is not None:
            out["rolled_back_by_user_id"] = self.rolled_back_by_user_id
        if self.credentials_override is not None:
            out["credentials_override"] = self.credentials_override
        return out

    @classmethod
    def from_proof_request(
        cls,
        request: Any,
        *,
        db: Any = None,
        full_rollback: bool = False,
        tags_client: Any = None,
    ) -> "RollbackScope":
        contract = getattr(request, "expected_contract", None)
        event_names: List[str] = []
        if isinstance(contract, dict):
            event_names = [
                str(e).strip()
                for e in (contract.get("event_names") or [])
                if str(e).strip()
            ]
        return cls(
            config_id=int(getattr(request, "config_id", 0) or 0),
            project_id=int(getattr(request, "project_id", 0) or 0),
            implementation_id=str(getattr(request, "implementation_id", "") or ""),
            scenario_ids=list(getattr(request, "scenario_ids", None) or []),
            row_keys=list(getattr(request, "row_keys", None) or []),
            event_names=event_names,
            full_rollback=bool(full_rollback),
            include_base=False,
            db=db,
            tags_client=tags_client,
        )


def rollback_result_indicates_success(result: Any) -> bool:
    """True only when a platform revert actually succeeded (not skipped)."""
    if not isinstance(result, dict):
        return False
    if result.get("skipped"):
        return False
    if result.get("success") is False:
        return False
    if result.get("success") is True:
        return True
    status = str(result.get("status") or "").strip().lower()
    if status in {"rolled_back", "rollback", "ok", "success", "successful"}:
        return True
    if result.get("rolled_back") is True:
        return True
    return False


__all__ = [
    "RollbackScope",
    "rollback_result_indicates_success",
]
