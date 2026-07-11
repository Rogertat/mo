"""Heal manifest seam (Step 1 stub + Step 2.1 result TypedDicts).

Re-exports existing Launch heal manifest helpers and Adobe deploy-manifest
constructors without unifying platform-specific logic (unification is Step 3.0).

TypedDicts document keys already persisted across Launch / GTM / AEP manifests
and proof/rollback returns. All fields are optional (``total=False``) so
platform-specific shapes remain valid without new required API fields.
"""

from __future__ import annotations

from typing import Any, Dict, List, TypedDict

from core.platform.launch.manifest import (  # noqa: F401
    compact_adobe_manifest_for_storage,
    filter_manifest_for_rollback,
    new_adobe_deploy_manifest,
    record_created,
    record_updated,
)
from core.heal.launch.deploy.manifest import (  # noqa: F401
    collect_deploy_run_resource_ids,
    collect_heal_publish_resource_ids,
    ensure_launch_resource_enabled_for_heal,
    heal_manifest_has_publishable_changes,
    launch_data_element_config_matches,
    launch_working_copy_is_dirty,
    manifest_created_resource_ids,
    manifest_deploy_resource_ids,
)


class HealManifestResource(TypedDict, total=False):
    """Single created/updated resource entry (Launch nested lists or target flat list)."""

    type: str
    id: str
    name: str
    scenario_id: str
    prior_state: Dict[str, Any]
    rolled_back: bool


class HealManifestPublish(TypedDict, total=False):
    environment: str
    library_id: str
    pre_snapshot: Dict[str, Any]


class HealManifestProof(TypedDict, total=False):
    status: str
    evidence: Dict[str, Any]
    reason: str


class HealManifestDict(TypedDict, total=False):
    """Union of AS-IS Adobe deploy manifest keys and architecture §13.5 target keys."""

    heal_id: str
    platform: str
    project_id: int
    audit_session_id: str
    actor_user_id: int
    timestamp: str
    property_id: str
    heal_context: Dict[str, Any]
    created: Any  # Dict[str, list] (AS-IS) or List[HealManifestResource] (target)
    updated: Any
    library_id: str
    library_ownership: str
    library_extension_ids: List[str]
    library_revision_rows: Dict[str, Any]
    publish: HealManifestPublish
    proof: HealManifestProof
    status: str  # verified | rolled_back | failed | …


class ProofResultDict(TypedDict, total=False):
    """Proof driver / proof-service return shape (Launch bridge + AEP proof_service)."""

    status: str  # ok | passed | failed | skipped | unverifiable | not_implemented | …
    reason: str
    evidence: Dict[str, Any]
    beacon_count: int
    matched_event_name: bool
    has_correlation_id: bool
    samples: List[Any]
    control_fired: bool
    proof: Dict[str, Any]
    negative_control: Dict[str, Any]


class RollbackResultDict(TypedDict, total=False):
    """Rollback return shape (Launch adobe_result + GTM persist payload)."""

    success: bool
    skipped: bool
    reason: str
    message: str
    environment: str
    auto_tag_schema_details: str
    implementation_results: Any
    status: str


class PublishResultDict(TypedDict, total=False):
    success: bool
    library_id: str
    environment: str
    message: str
    status: str


class PresenceSignalsDict(TypedDict, total=False):
    """Quick-scan / presence detector signals."""

    adobe_launch: bool
    gtm: bool
    aep_websdk: bool
    launch: bool


__all__ = [
    "HealManifestDict",
    "HealManifestProof",
    "HealManifestPublish",
    "HealManifestResource",
    "PresenceSignalsDict",
    "ProofResultDict",
    "PublishResultDict",
    "RollbackResultDict",
    "collect_deploy_run_resource_ids",
    "collect_heal_publish_resource_ids",
    "compact_adobe_manifest_for_storage",
    "ensure_launch_resource_enabled_for_heal",
    "filter_manifest_for_rollback",
    "heal_manifest_has_publishable_changes",
    "launch_data_element_config_matches",
    "launch_working_copy_is_dirty",
    "manifest_created_resource_ids",
    "manifest_deploy_resource_ids",
    "new_adobe_deploy_manifest",
    "record_created",
    "record_updated",
]
