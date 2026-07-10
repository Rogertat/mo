"""Infer and assign audit_group_id for legacy multi-platform audit rows."""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import urlparse, urlunparse

DEFAULT_LEGACY_GROUP_WINDOW_SECONDS = 120

_KNOWN_AUDIT_TYPES = frozenset({"launch", "gtm", "aep_websdk", "adobe_launch"})


def normalize_audit_url(url: Optional[str]) -> str:
    """Normalize URL for grouping (scheme/host/path; no trailing slash)."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    path = (parsed.path or "/").rstrip("/") or "/"
    host = (parsed.netloc or parsed.path.split("/")[0]).lower()
    scheme = (parsed.scheme or "https").lower()
    return urlunparse((scheme, host, path, "", "", ""))


def parse_technical_details(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def extract_audit_type_from_details(technical_details: Any) -> Optional[str]:
    details = parse_technical_details(technical_details)
    raw = str(details.get("audit_type") or "").strip().lower()
    if raw == "adobe_launch":
        return "launch"
    if raw in _KNOWN_AUDIT_TYPES:
        return raw
    return None


def parse_created_at(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    raw = str(value).strip()
    if not raw:
        return None
    normalized = raw.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


@dataclass(frozen=True)
class LegacyAuditRow:
    id: int
    project_id: int
    url: str
    created_at: Optional[datetime]
    audit_type: str
    technical_details: Dict[str, Any]
    audit_group_id: Optional[str] = None


def _cluster_key(row: LegacyAuditRow) -> Tuple[int, str]:
    return row.project_id, normalize_audit_url(row.url)


def _can_join_cluster(
    cluster: Sequence[LegacyAuditRow],
    candidate: LegacyAuditRow,
    *,
    window_seconds: int,
) -> bool:
    if candidate.audit_type in {member.audit_type for member in cluster}:
        return False
    candidate_time = candidate.created_at
    if candidate_time is None:
        return False
    for member in cluster:
        member_time = member.created_at
        if member_time is None:
            return False
        delta = abs((candidate_time - member_time).total_seconds())
        if delta <= window_seconds:
            return True
    return False


def cluster_legacy_audit_rows(
    rows: Iterable[LegacyAuditRow],
    *,
    window_seconds: int = DEFAULT_LEGACY_GROUP_WINDOW_SECONDS,
) -> List[List[LegacyAuditRow]]:
    """
    Group legacy rows that likely belong to the same multi-platform run.

    Rules:
    - same project_id and normalized url
    - created within window_seconds of at least one cluster member
    - distinct audit_type per cluster member
    - cluster size >= 2
    """
    eligible = [
        row
        for row in rows
        if not str(row.audit_group_id or "").strip() and row.audit_type and row.created_at
    ]
    grouped: Dict[Tuple[int, str], List[LegacyAuditRow]] = defaultdict(list)
    for row in eligible:
        grouped[_cluster_key(row)].append(row)

    clusters: List[List[LegacyAuditRow]] = []
    for bucket in grouped.values():
        bucket.sort(key=lambda row: row.created_at or datetime.min)
        used_ids: set[int] = set()
        for index, anchor in enumerate(bucket):
            if anchor.id in used_ids:
                continue
            cluster = [anchor]
            used_ids.add(anchor.id)
            for candidate in bucket[index + 1 :]:
                if candidate.id in used_ids:
                    continue
                if _can_join_cluster(cluster, candidate, window_seconds=window_seconds):
                    cluster.append(candidate)
                    used_ids.add(candidate.id)
            if len(cluster) >= 2:
                clusters.append(cluster)
    return clusters


def build_grouped_technical_details(
    technical_details: Dict[str, Any],
    *,
    group_id: str,
    audit_types_requested: Sequence[str],
) -> Dict[str, Any]:
    merged = dict(technical_details or {})
    merged["audit_group_id"] = group_id
    if audit_types_requested:
        merged["audit_types_requested"] = list(audit_types_requested)
    return merged


def assign_group_ids_to_clusters(
    clusters: Sequence[Sequence[LegacyAuditRow]],
) -> Dict[int, Tuple[str, Dict[str, Any]]]:
    """
    Return row_id -> (group_id, updated_technical_details) for each row in clusters.
    """
    updates: Dict[int, Tuple[str, Dict[str, Any]]] = {}
    for cluster in clusters:
        group_id = uuid.uuid4().hex
        audit_types = sorted({row.audit_type for row in cluster})
        for row in cluster:
            updates[row.id] = (
                group_id,
                build_grouped_technical_details(
                    row.technical_details,
                    group_id=group_id,
                    audit_types_requested=audit_types,
                ),
            )
    return updates


def run_legacy_audit_group_backfill(
    connection,
    *,
    window_seconds: int = DEFAULT_LEGACY_GROUP_WINDOW_SECONDS,
    dry_run: bool = False,
) -> dict[str, int]:
    """Apply legacy grouping using an existing SQLAlchemy connection."""
    from sqlalchemy import inspect, text

    inspector = inspect(connection)
    columns = {col.get("name") for col in inspector.get_columns("analytics_presence_audits")}
    if "audit_group_id" not in columns:
        return {"clusters": 0, "rows_updated": 0}

    rows = connection.execute(
        text(
            "SELECT id, project_id, url, created_date, technical_details, audit_group_id "
            "FROM analytics_presence_audits "
            "WHERE audit_group_id IS NULL OR audit_group_id = '' "
            "ORDER BY project_id, created_date, id"
        )
    ).fetchall()

    candidates: list[LegacyAuditRow] = []
    for row in rows:
        technical_details = parse_technical_details(row[4])
        audit_type = extract_audit_type_from_details(technical_details)
        if not audit_type:
            continue
        candidates.append(
            LegacyAuditRow(
                id=int(row[0]),
                project_id=int(row[1]),
                url=str(row[2] or ""),
                created_at=parse_created_at(row[3]),
                audit_type=audit_type,
                technical_details=technical_details,
                audit_group_id=str(row[5] or "").strip() or None,
            )
        )

    clusters = cluster_legacy_audit_rows(candidates, window_seconds=window_seconds)
    updates = assign_group_ids_to_clusters(clusters)

    if dry_run:
        return {"clusters": len(clusters), "rows_updated": len(updates)}

    rows_updated = 0
    for row_id, (group_id, technical_details) in updates.items():
        connection.execute(
            text(
                "UPDATE analytics_presence_audits "
                "SET audit_group_id = :group_id, technical_details = :technical_details "
                "WHERE id = :row_id"
            ),
            {
                "group_id": group_id,
                "technical_details": json.dumps(technical_details),
                "row_id": row_id,
            },
        )
        rows_updated += 1

    return {"clusters": len(clusters), "rows_updated": rows_updated}
