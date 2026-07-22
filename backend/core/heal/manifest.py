"""Unified heal manifest builder (Phase 3.0 — architecture §13.5).

``build_manifest`` produces the canonical JSON shape. ``read_manifest``
normalizes legacy nested platform shapes (Launch/GTM/AEP) into that shape.
Persistence still uses existing DB columns; no schema migration.

Platform-specific record helpers remain re-exported for mid-heal bookkeeping.
Call ``finalize_manifest_for_storage`` before writing to those columns.
"""

from __future__ import annotations

import uuid
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional, TypedDict, Union

from core.platform.ids import normalize_platform_id
from core.platform.launch.manifest import (  # noqa: F401
    compact_adobe_manifest_for_storage,
    filter_manifest_for_rollback,
    new_adobe_deploy_manifest,
    record_created,
    record_required,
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
    resolve_heal_library_publish_resource_ids,
)

ResourceLike = Mapping[str, Any]
CreatedUpdated = Union[List[Any], Mapping[str, Any], None]

# Plural bucket name (AS-IS) → singular type (architecture §13.5).
_BUCKET_TO_TYPE: Dict[str, str] = {
    "rules": "rule",
    "rule": "rule",
    "data_elements": "data_element",
    "data_element": "data_element",
    "extensions": "extension",
    "extension": "extension",
    "tags": "tag",
    "tag": "tag",
    "triggers": "trigger",
    "trigger": "trigger",
    "variables": "variable",
    "variable": "variable",
}

# Singular type → plural bucket for nested consumers (rollback, merge).
_TYPE_TO_BUCKET: Dict[str, str] = {
    "rule": "rules",
    "data_element": "data_elements",
    "extension": "extensions",
    "tag": "tags",
    "trigger": "triggers",
    "variable": "variables",
}

_CANONICAL_TOP_KEYS = (
    "heal_id",
    "platform",
    "project_id",
    "audit_session_id",
    "actor_user_id",
    "timestamp",
    "created",
    "updated",
    "publish",
    "proof",
    "status",
)

_DEFAULT_NESTED_BUCKETS: Dict[str, tuple] = {
    "launch": ("rules", "data_elements"),
    "aep_websdk": ("rules", "data_elements"),
    "gtm": ("tags", "triggers", "variables"),
}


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
    version_id: str


class HealManifestProof(TypedDict, total=False):
    status: str
    evidence: Dict[str, Any]
    reason: str


class HealManifestDict(TypedDict, total=False):
    """Architecture §13.5 heal manifest (plus optional AS-IS extras)."""

    heal_id: str
    platform: str
    project_id: int
    audit_session_id: str
    actor_user_id: int
    timestamp: str
    property_id: str
    heal_context: Dict[str, Any]
    created: Any  # List[HealManifestResource] (canonical) or Dict[str, list] (legacy)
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


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_resource_type(raw: Any) -> str:
    """Map plural/singular/alias type names to §13.5 singular form."""
    key = str(raw or "").strip().lower()
    if not key:
        return ""
    return _BUCKET_TO_TYPE.get(key, key.rstrip("s") if key.endswith("s") else key)


def flatten_resource_bucket(bucket: CreatedUpdated) -> List[Dict[str, Any]]:
    """Convert nested ``{rules: [...]}`` or flat list into canonical resource list."""
    if bucket is None:
        return []
    if isinstance(bucket, list):
        out: List[Dict[str, Any]] = []
        for item in bucket:
            if not isinstance(item, Mapping):
                continue
            entry = dict(item)
            entry_type = normalize_resource_type(entry.get("type"))
            if entry_type:
                entry["type"] = entry_type
            resource_id = str(entry.get("id") or "").strip()
            if resource_id:
                entry["id"] = resource_id
                out.append(entry)
        return out
    if not isinstance(bucket, Mapping):
        return []
    out = []
    for bucket_name, items in bucket.items():
        resource_type = normalize_resource_type(bucket_name)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, Mapping):
                continue
            entry = dict(item)
            entry["type"] = normalize_resource_type(entry.get("type")) or resource_type
            resource_id = str(entry.get("id") or "").strip()
            if not resource_id:
                continue
            entry["id"] = resource_id
            out.append(entry)
    return out


def nest_resources(
    resources: Optional[Iterable[Mapping[str, Any]]],
    *,
    platform: Optional[str] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Convert canonical flat resource list back to nested platform buckets."""
    platform_id = normalize_platform_id(platform) if platform else ""
    default_keys = _DEFAULT_NESTED_BUCKETS.get(platform_id, ("rules", "data_elements"))
    nested: Dict[str, List[Dict[str, Any]]] = {key: [] for key in default_keys}
    for item in resources or []:
        if not isinstance(item, Mapping):
            continue
        resource_type = normalize_resource_type(item.get("type"))
        bucket_name = _TYPE_TO_BUCKET.get(resource_type)
        if not bucket_name:
            continue
        entry = {k: v for k, v in dict(item).items() if k != "type"}
        nested.setdefault(bucket_name, []).append(entry)
    return nested


def as_nested_buckets(
    manifest: Optional[Mapping[str, Any]],
    *,
    field: str = "created",
    platform: Optional[str] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """Return ``created``/``updated`` as nested buckets regardless of storage shape."""
    raw = (manifest or {}).get(field)
    if isinstance(raw, Mapping):
        # Ensure expected keys exist for platform consumers.
        platform_id = normalize_platform_id(
            platform or (manifest or {}).get("platform")
        )
        defaults = _DEFAULT_NESTED_BUCKETS.get(platform_id, ("rules", "data_elements"))
        out: Dict[str, List[Dict[str, Any]]] = {key: list(raw.get(key) or []) for key in defaults}
        for key, value in raw.items():
            if key not in out and isinstance(value, list):
                out[key] = list(value)
        return out
    return nest_resources(
        flatten_resource_bucket(raw),
        platform=platform or (manifest or {}).get("platform"),
    )


def build_manifest(
    *,
    heal_id: Optional[str] = None,
    platform: str,
    created: CreatedUpdated = None,
    updated: CreatedUpdated = None,
    publish: Optional[Mapping[str, Any]] = None,
    proof: Optional[Mapping[str, Any]] = None,
    status: str = "verified",
    project_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
    actor_user_id: Optional[int] = None,
    timestamp: Optional[str] = None,
) -> Dict[str, Any]:
    """Build canonical heal manifest JSON per architecture §13.5."""
    platform_id = normalize_platform_id(platform)
    publish_obj: Dict[str, Any] = dict(publish) if isinstance(publish, Mapping) else {}
    proof_obj: Dict[str, Any] = dict(proof) if isinstance(proof, Mapping) else {}
    out: Dict[str, Any] = {
        "heal_id": str(heal_id or "").strip() or str(uuid.uuid4()),
        "platform": platform_id,
        "created": flatten_resource_bucket(created),
        "updated": flatten_resource_bucket(updated),
        "publish": publish_obj,
        "proof": proof_obj,
        "status": str(status or "").strip() or "verified",
        "timestamp": str(timestamp or "").strip() or _utc_now_iso(),
    }
    if project_id is not None:
        try:
            out["project_id"] = int(project_id)
        except (TypeError, ValueError):
            out["project_id"] = project_id
    if audit_session_id is not None and str(audit_session_id).strip():
        out["audit_session_id"] = str(audit_session_id).strip()
    if actor_user_id is not None:
        try:
            out["actor_user_id"] = int(actor_user_id)
        except (TypeError, ValueError):
            out["actor_user_id"] = actor_user_id
    return out


def read_manifest(raw: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Normalize legacy or partial manifests to the §13.5 shape.

    Missing ``updated`` becomes ``[]``. Nested Launch/GTM buckets are flattened.
    Extra platform keys are preserved alongside canonical fields.
    """
    source: Dict[str, Any] = dict(raw) if isinstance(raw, Mapping) else {}
    platform = normalize_platform_id(source.get("platform") or source.get("audit_type") or "launch")

    publish = source.get("publish")
    if not isinstance(publish, Mapping):
        publish = {}
        library_id = source.get("library_id")
        if library_id:
            publish = {"library_id": str(library_id)}
        pre_snapshot = source.get("pre_snapshot")
        if isinstance(pre_snapshot, Mapping):
            publish = dict(publish)
            publish["pre_snapshot"] = dict(pre_snapshot)

    proof = source.get("proof")
    if not isinstance(proof, Mapping):
        verification = source.get("verification")
        proof = dict(verification) if isinstance(verification, Mapping) else {}

    status = str(source.get("status") or "").strip()
    if not status:
        if source.get("rolled_back"):
            status = "rolled_back"
        elif str(source.get("deploy_status") or "").strip().lower() == "failed":
            status = "failed"
        else:
            status = "verified"

    canonical = build_manifest(
        heal_id=source.get("heal_id"),
        platform=platform,
        created=source.get("created"),
        updated=source.get("updated"),
        publish=publish,
        proof=proof,
        status=status,
        project_id=source.get("project_id"),
        audit_session_id=source.get("audit_session_id"),
        actor_user_id=source.get("actor_user_id") or source.get("healed_by_user_id"),
        timestamp=source.get("timestamp") or source.get("completed_at") or source.get("started_at"),
    )

    # Preserve AS-IS extras (heal_context, property_id, rolled_back, …).
    extras = {
        key: value
        for key, value in source.items()
        if key not in _CANONICAL_TOP_KEYS and key not in {"pre_snapshot", "verification"}
    }
    extras.update(canonical)
    return extras


def set_publish_pre_snapshot(
    manifest: Optional[Dict[str, Any]],
    *,
    library_revision: Optional[str] = None,
    library_id: Optional[str] = None,
    version_id: Optional[str] = None,
    environment: Optional[str] = None,
    extra: Optional[Mapping[str, Any]] = None,
) -> Dict[str, Any]:
    """Write enterprise safety snapshot under ``manifest.publish.pre_snapshot`` (no DB migration)."""
    out = manifest if isinstance(manifest, dict) else {}
    publish = out.setdefault("publish", {})
    if not isinstance(publish, dict):
        publish = {}
        out["publish"] = publish
    snapshot = publish.get("pre_snapshot")
    if not isinstance(snapshot, dict):
        snapshot = {}
    if library_revision:
        snapshot["library_revision"] = str(library_revision).strip()
    if library_id:
        snapshot["library_id"] = str(library_id).strip()
    if version_id:
        snapshot["version_id"] = str(version_id).strip()
    if environment:
        snapshot["environment"] = str(environment).strip()
    if isinstance(extra, Mapping):
        snapshot.update(dict(extra))
    publish["pre_snapshot"] = snapshot
    if environment and not publish.get("environment"):
        publish["environment"] = str(environment).strip()
    if library_id and not publish.get("library_id"):
        publish["library_id"] = str(library_id).strip()
    if version_id and not publish.get("version_id"):
        publish["version_id"] = str(version_id).strip()
    return out


def get_publish_pre_snapshot(manifest: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """Return ``publish.pre_snapshot`` (or legacy top-level ``pre_snapshot``)."""
    if not isinstance(manifest, Mapping):
        return {}
    publish = manifest.get("publish")
    if isinstance(publish, Mapping):
        snapshot = publish.get("pre_snapshot")
        if isinstance(snapshot, Mapping):
            return dict(snapshot)
    legacy = manifest.get("pre_snapshot")
    return dict(legacy) if isinstance(legacy, Mapping) else {}


def finalize_manifest_for_storage(
    raw: Optional[Mapping[str, Any]] = None,
    *,
    platform: Optional[str] = None,
    heal_id: Optional[str] = None,
    project_id: Optional[int] = None,
    audit_session_id: Optional[str] = None,
    actor_user_id: Optional[int] = None,
    publish: Optional[Mapping[str, Any]] = None,
    proof: Optional[Mapping[str, Any]] = None,
    status: Optional[str] = None,
    timestamp: Optional[str] = None,
) -> Dict[str, Any]:
    """Merge platform bookkeeping with canonical §13.5 keys for DB write.

    ``created`` / ``updated`` are stored as flat lists. Nested consumers should
    call ``as_nested_buckets`` (or ``read_manifest`` then nest).
    """
    source = dict(raw) if isinstance(raw, Mapping) else {}
    platform_id = normalize_platform_id(
        platform or source.get("platform") or source.get("audit_type") or "launch"
    )

    resolved_publish = publish if publish is not None else source.get("publish")
    if not isinstance(resolved_publish, Mapping):
        resolved_publish = {}
        if source.get("library_id"):
            resolved_publish = {"library_id": str(source.get("library_id"))}
        if isinstance(source.get("pre_snapshot"), Mapping):
            resolved_publish = dict(resolved_publish)
            resolved_publish["pre_snapshot"] = dict(source["pre_snapshot"])
        version_id = source.get("published_version_id") or source.get("version_id")
        if version_id:
            resolved_publish = dict(resolved_publish)
            resolved_publish.setdefault("version_id", str(version_id))

    resolved_proof = proof if proof is not None else source.get("proof")
    if not isinstance(resolved_proof, Mapping):
        verification = source.get("verification")
        resolved_proof = dict(verification) if isinstance(verification, Mapping) else {}

    resolved_status = status
    if resolved_status is None:
        if source.get("rolled_back"):
            resolved_status = "rolled_back"
        else:
            resolved_status = str(source.get("status") or "verified")

    canonical = build_manifest(
        heal_id=heal_id or source.get("heal_id"),
        platform=platform_id,
        created=source.get("created"),
        updated=source.get("updated"),
        publish=resolved_publish,
        proof=resolved_proof,
        status=resolved_status,
        project_id=project_id if project_id is not None else source.get("project_id"),
        audit_session_id=(
            audit_session_id
            if audit_session_id is not None
            else source.get("audit_session_id")
        ),
        actor_user_id=(
            actor_user_id
            if actor_user_id is not None
            else source.get("actor_user_id") or source.get("healed_by_user_id")
        ),
        timestamp=timestamp or source.get("timestamp"),
    )

    out = deepcopy(source)
    out.update(canonical)
    return out


__all__ = [
    "HealManifestDict",
    "HealManifestProof",
    "HealManifestPublish",
    "HealManifestResource",
    "PresenceSignalsDict",
    "ProofResultDict",
    "PublishResultDict",
    "RollbackResultDict",
    "as_nested_buckets",
    "build_manifest",
    "collect_deploy_run_resource_ids",
    "collect_heal_publish_resource_ids",
    "compact_adobe_manifest_for_storage",
    "ensure_launch_resource_enabled_for_heal",
    "finalize_manifest_for_storage",
    "filter_manifest_for_rollback",
    "flatten_resource_bucket",
    "get_publish_pre_snapshot",
    "heal_manifest_has_publishable_changes",
    "launch_data_element_config_matches",
    "launch_working_copy_is_dirty",
    "manifest_created_resource_ids",
    "manifest_deploy_resource_ids",
    "nest_resources",
    "new_adobe_deploy_manifest",
    "normalize_resource_type",
    "read_manifest",
    "record_created",
    "record_required",
    "record_updated",
    "resolve_heal_library_publish_resource_ids",
    "set_publish_pre_snapshot",
]
