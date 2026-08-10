"""Load heal manifests for deferred proof auto-rollback (Phase 1)."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from sqlmodel import Session

from core.platform.ids import normalize_platform_id
from db.query.autotag_config_queries import find_config_by_implementation_id

logger = logging.getLogger(__name__)


def _config_for_implementation(
    db: Session,
    *,
    config_id: int,
    project_id: int,
    implementation_id: str,
) -> Any:
    from models import AutotagConfigureDB

    if config_id:
        config = db.get(AutotagConfigureDB, int(config_id))
        if config is not None:
            return config
    return find_config_by_implementation_id(
        db,
        implementation_id,
        project_id=project_id or None,
    )


def _load_launch_manifest(config: Any, implementation_id: str) -> Optional[Dict[str, Any]]:
    from core.heal.launch.core.history import (
        load_adobe_heal_history_entry,
        materialize_adobe_heal_manifest_from_completion,
    )

    manifest, _item = load_adobe_heal_history_entry(config, implementation_id)
    if isinstance(manifest, dict) and manifest:
        return dict(manifest)
    rebuilt = materialize_adobe_heal_manifest_from_completion(config, implementation_id)
    return dict(rebuilt) if isinstance(rebuilt, dict) and rebuilt else None


def _load_gtm_manifest(config: Any, implementation_id: str) -> Optional[Dict[str, Any]]:
    from core.platform.gtm.rollback import load_manifest_from_config

    manifest = load_manifest_from_config(config, implementation_id)
    return dict(manifest) if isinstance(manifest, dict) and manifest else None


def _load_aep_manifest(config: Any, implementation_id: str) -> Optional[Dict[str, Any]]:
    raw = getattr(config, "completion_details", None)
    if isinstance(raw, str):
        try:
            completion = json.loads(raw)
        except json.JSONDecodeError:
            completion = {}
    elif isinstance(raw, dict):
        completion = raw
    else:
        completion = {}
    manifest = completion.get("aep_heal_manifest")
    if isinstance(manifest, dict) and manifest:
        impl = str(manifest.get("implementation_id") or completion.get("implementation_id") or "")
        if not impl or impl == str(implementation_id):
            return dict(manifest)
    return None


def load_heal_manifest_for_implementation(
    db: Session,
    *,
    platform: str,
    config_id: int,
    implementation_id: str,
    project_id: int = 0,
) -> Optional[Dict[str, Any]]:
    """Return the durable heal manifest for ``implementation_id``, if any."""
    pid = normalize_platform_id(platform)
    impl = str(implementation_id or "").strip()
    if not impl:
        return None
    config = _config_for_implementation(
        db,
        config_id=int(config_id or 0),
        project_id=int(project_id or 0),
        implementation_id=impl,
    )
    if config is None:
        logger.warning(
            "heal manifest load: config not found (platform=%s config_id=%s impl=%s)",
            pid,
            config_id,
            impl,
        )
        return None

    if pid == "launch":
        return _load_launch_manifest(config, impl)
    if pid == "gtm":
        return _load_gtm_manifest(config, impl)
    if pid == "aep_websdk":
        return _load_aep_manifest(config, impl)

    logger.warning("heal manifest load: unsupported platform %s", pid)
    return None


__all__ = ["load_heal_manifest_for_implementation"]
