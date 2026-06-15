"""Persist Adobe Launch Auto-Heal deploy history on the autotag config schema."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional


def append_adobe_heal_history(
    config: Any,
    implementation_id: str,
    heal_manifest: Dict[str, Any],
    *,
    actor_email: Optional[str] = None,
    actor_user_id: Optional[int] = None,
) -> None:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}

    history = schema.get("adobe_heal_history")
    if not isinstance(history, list):
        history = []

    history = [
        item
        for item in history
        if str((item or {}).get("implementation_id") or "") != str(implementation_id)
    ]

    heal_context = heal_manifest.get("heal_context") or {}
    history.append(
        {
            "implementation_id": str(implementation_id),
            "config_id": config.id,
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "actor_email": actor_email or heal_manifest.get("healed_by_email"),
            "actor_user_id": actor_user_id or heal_manifest.get("healed_by_user_id"),
            "row_keys": list(heal_context.get("row_keys") or []),
            "scenario_ids": list(heal_context.get("scenario_ids") or []),
            "heal_manifest": heal_manifest,
        }
    )
    schema["adobe_heal_history"] = history[-30:]
    config.auto_tag_schema_details = json.dumps(schema)


def update_adobe_heal_verification(
    config: Any,
    implementation_id: str,
    verification: Dict[str, Any],
) -> None:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}

    history = schema.get("adobe_heal_history")
    if not isinstance(history, list):
        history = []

    updated = False
    for item in history:
        if str((item or {}).get("implementation_id") or "") != str(implementation_id):
            continue
        manifest = (item or {}).get("heal_manifest")
        if not isinstance(manifest, dict):
            manifest = {}
            item["heal_manifest"] = manifest
        manifest["verification"] = verification
        manifest["verified_at"] = verification.get("verified_at")
        updated = True
        break

    if updated:
        schema["adobe_heal_history"] = history[-30:]
        config.auto_tag_schema_details = json.dumps(schema)


def load_adobe_manifest_from_config(
    config: Any,
    implementation_id: str,
) -> Optional[Dict[str, Any]]:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}

    for item in schema.get("adobe_heal_history") or []:
        if str((item or {}).get("implementation_id") or "") != str(implementation_id):
            continue
        manifest = (item or {}).get("heal_manifest")
        if isinstance(manifest, dict):
            return manifest
    return None


def mark_adobe_manifest_rolled_back(
    config: Any,
    implementation_id: str,
    *,
    rollback_result: Dict[str, Any],
    rolled_back_by_email: Optional[str] = None,
    rolled_back_by_user_id: Optional[int] = None,
) -> None:
    try:
        schema = json.loads(config.auto_tag_schema_details or "{}")
    except json.JSONDecodeError:
        schema = {}

    history = schema.get("adobe_heal_history")
    if not isinstance(history, list):
        history = []

    for item in history:
        if str((item or {}).get("implementation_id") or "") != str(implementation_id):
            continue
        manifest = (item or {}).get("heal_manifest")
        if not isinstance(manifest, dict):
            manifest = {}
            item["heal_manifest"] = manifest
        manifest["rolled_back"] = True
        manifest["rolled_back_at"] = datetime.now(timezone.utc).isoformat()
        manifest["rollback"] = rollback_result
        if rolled_back_by_email:
            manifest["rolled_back_by_email"] = rolled_back_by_email
        if rolled_back_by_user_id is not None:
            manifest["rolled_back_by_user_id"] = rolled_back_by_user_id
        break

    schema["adobe_heal_history"] = history[-30:]
    config.auto_tag_schema_details = json.dumps(schema)
