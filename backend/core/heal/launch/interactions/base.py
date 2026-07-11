"""Interaction heal profile types for Adobe Launch Auto-Heal."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, Mapping, Optional


VALID_BEACON_TYPES = frozenset({"page", "lnk_o", "o", "link"})


@dataclass(frozen=True)
class InteractionHealProfile:
    """Config-driven heal behavior for one coarse interaction bucket."""

    coarse_bucket: str
    allowed_triggers: FrozenSet[str]
    default_beacon_type: str
    datalayer_path_roots: FrozenSet[str]
    requires_send_beacon: bool
    requires_data_layer: bool
    proof_driver_key: str
    infrastructure_only: bool = False
    proof_wait_ms: int = 500
    form_phase_triggers: Optional[Dict[str, FrozenSet[str]]] = None

    def __post_init__(self) -> None:
        if self.default_beacon_type not in VALID_BEACON_TYPES:
            raise ValueError(
                f"Invalid default_beacon_type '{self.default_beacon_type}' "
                f"for bucket '{self.coarse_bucket}'"
            )
        if not self.proof_driver_key:
            raise ValueError(f"proof_driver_key is required for bucket '{self.coarse_bucket}'")

    @classmethod
    def from_config_dict(cls, data: Mapping[str, Any]) -> InteractionHealProfile:
        """Build a profile from ``interaction_profiles.json`` entry."""
        phase_raw = data.get("form_phase_triggers")
        form_phase_triggers: Optional[Dict[str, FrozenSet[str]]] = None
        if isinstance(phase_raw, dict):
            form_phase_triggers = {
                str(phase): frozenset(str(t).lower() for t in triggers)
                for phase, triggers in phase_raw.items()
                if isinstance(triggers, list)
            }

        return cls(
            coarse_bucket=str(data["coarse_bucket"]),
            allowed_triggers=frozenset(str(t).lower() for t in (data.get("allowed_triggers") or [])),
            default_beacon_type=str(data.get("default_beacon_type") or "o"),
            datalayer_path_roots=frozenset(
                str(r).lower() for r in (data.get("datalayer_path_roots") or [])
            ),
            requires_send_beacon=bool(data.get("requires_send_beacon", True)),
            requires_data_layer=bool(data.get("requires_data_layer", False)),
            proof_driver_key=str(data.get("proof_driver_key") or ""),
            infrastructure_only=bool(data.get("infrastructure_only", False)),
            proof_wait_ms=int(data.get("proof_wait_ms") or 500),
            form_phase_triggers=form_phase_triggers,
        )

    def to_dict(self) -> Dict[str, Any]:
        """Serialize for logging and API payloads."""
        payload: Dict[str, Any] = {
            "coarse_bucket": self.coarse_bucket,
            "allowed_triggers": sorted(self.allowed_triggers),
            "default_beacon_type": self.default_beacon_type,
            "datalayer_path_roots": sorted(self.datalayer_path_roots),
            "requires_send_beacon": self.requires_send_beacon,
            "requires_data_layer": self.requires_data_layer,
            "proof_driver_key": self.proof_driver_key,
            "infrastructure_only": self.infrastructure_only,
            "proof_wait_ms": self.proof_wait_ms,
        }
        if self.form_phase_triggers:
            payload["form_phase_triggers"] = {
                phase: sorted(triggers) for phase, triggers in self.form_phase_triggers.items()
            }
        return payload


# Bucket folder keys (snake_case) mapped to config coarse_bucket labels.
BUCKET_FOLDER_TO_COARSE: Dict[str, str] = {
    "page_load": "Page Load",
    "click": "Click",
    "scroll": "Scroll",
    "search": "Search",
    "form": "Form",
    "hover": "Hover",
    "video": "Video",
}

COARSE_BUCKETS: FrozenSet[str] = frozenset(BUCKET_FOLDER_TO_COARSE.values())

__all__ = [
    "BUCKET_FOLDER_TO_COARSE",
    "COARSE_BUCKETS",
    "InteractionHealProfile",
    "VALID_BEACON_TYPES",
]
