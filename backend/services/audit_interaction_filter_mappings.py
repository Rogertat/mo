"""In-memory interaction filter model built from DB rows."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from services.audit_interaction_filter_defaults import (
    MAPPING_KIND_DEFAULT_CLICK_FILTER_KEY,
    MAPPING_KIND_FILTER_KEY_TO_ISSUE_TYPE,
    MAPPING_KIND_INTERACTION_KIND_FILTER_KEY,
    MAPPING_KIND_LINK_KIND_FILTER_KEY,
    MAPPING_KIND_LOGO_HOME_RULE,
    MAPPING_KIND_PLACEMENT_FILTER_KEY,
    MAPPING_KIND_SCENARIO_FILTER_KEY,
    MAPPING_KIND_SCENARIO_FILTER_KEY_PREFIX,
)
from services.legacy_click_filter_keys import normalize_legacy_click_filter_key


@dataclass
class AuditInteractionFilterKey:
    key: str
    label: str
    description: Optional[str] = None
    engine_gate: Optional[str] = None
    taxonomy_category_key: Optional[str] = None
    taxonomy_category_label: Optional[str] = None
    taxonomy_category_sort_order: int = 0
    execution_profile: Optional[str] = None
    is_active: bool = True
    sort_order: int = 0
    heal_issue_types: List[str] = field(default_factory=list)


@dataclass
class AuditInteractionFilters:
    filter_keys: List[AuditInteractionFilterKey] = field(default_factory=list)
    scenario_filter_key: Dict[str, str] = field(default_factory=dict)
    scenario_filter_key_prefix: Dict[str, str] = field(default_factory=dict)
    link_kind_filter_key: Dict[str, str] = field(default_factory=dict)
    placement_filter_key: Dict[str, str] = field(default_factory=dict)
    interaction_kind_filter_key: Dict[str, str] = field(default_factory=dict)
    logo_home_rule: Dict[str, str] = field(default_factory=dict)
    default_click_filter_key: Optional[str] = None
    filter_key_to_issue_types: Dict[str, List[str]] = field(default_factory=dict)

    def to_taxonomy_groups(self) -> List[Dict[str, Any]]:
        """Build category → interactions[] for optional API field."""
        groups: Dict[str, Dict[str, Any]] = {}
        for item in self.filter_keys:
            if not item.is_active:
                continue
            cat = item.taxonomy_category_key or "_uncategorized"
            if cat not in groups:
                groups[cat] = {
                    "category_key": cat,
                    "category_label": item.taxonomy_category_label or cat,
                    "sort_order": item.taxonomy_category_sort_order,
                    "interactions": [],
                }
            groups[cat]["interactions"].append(
                {
                    "key": item.key,
                    "label": item.label,
                    "engine_gate": item.engine_gate,
                    "execution_profile": item.execution_profile,
                    "is_active": item.is_active,
                    "sort_order": item.sort_order,
                }
            )
        return sorted(
            groups.values(),
            key=lambda group: (group["sort_order"], group["category_key"]),
        )

    def to_api_dict(self) -> Dict[str, Any]:
        return {
            "filter_keys": [
                {
                    "key": item.key,
                    "label": item.label,
                    "description": item.description,
                    "engine_gate": item.engine_gate,
                    "taxonomy_category_key": item.taxonomy_category_key,
                    "taxonomy_category_label": item.taxonomy_category_label,
                    "taxonomy_category_sort_order": item.taxonomy_category_sort_order,
                    "execution_profile": item.execution_profile,
                    "is_active": item.is_active,
                    "sort_order": item.sort_order,
                    "heal_issue_types": list(item.heal_issue_types),
                }
                for item in sorted(self.filter_keys, key=lambda row: (row.sort_order, row.key))
            ],
            "taxonomy": self.to_taxonomy_groups(),
            "scenario_filter_key": dict(sorted(self.scenario_filter_key.items())),
            "scenario_filter_key_prefix": dict(sorted(self.scenario_filter_key_prefix.items())),
            "link_kind_filter_key": dict(sorted(self.link_kind_filter_key.items())),
            "placement_filter_key": dict(sorted(self.placement_filter_key.items())),
            "interaction_kind_filter_key": dict(sorted(self.interaction_kind_filter_key.items())),
            "logo_home_rule": dict(self.logo_home_rule),
            "default_click_filter_key": self.default_click_filter_key,
            "filter_key_to_issue_types": {
                key: list(values)
                for key, values in sorted(self.filter_key_to_issue_types.items())
            },
        }

    @classmethod
    def from_rows(
        cls,
        key_rows: List[Any],
        mapping_rows: List[Any],
    ) -> "AuditInteractionFilters":
        filters = cls()
        issue_types_by_key: Dict[str, List[str]] = {}

        for row in mapping_rows:
            if not getattr(row, "is_active", True):
                continue
            kind = str(getattr(row, "mapping_kind", "") or "").strip()
            source = str(getattr(row, "source_key", "") or "").strip()
            target = str(getattr(row, "target_key", "") or "").strip()
            trigger = str(getattr(row, "canonical_trigger", "") or "").strip()
            if not kind or not source:
                continue

            if kind == MAPPING_KIND_SCENARIO_FILTER_KEY and target:
                filters.scenario_filter_key[source.lower()] = target
            elif kind == MAPPING_KIND_SCENARIO_FILTER_KEY_PREFIX and target:
                filters.scenario_filter_key_prefix[source.lower()] = target
            elif kind == MAPPING_KIND_LINK_KIND_FILTER_KEY and target:
                filters.link_kind_filter_key[source.lower()] = target
            elif kind == MAPPING_KIND_PLACEMENT_FILTER_KEY and target:
                filters.placement_filter_key[source.lower()] = target
            elif kind == MAPPING_KIND_INTERACTION_KIND_FILTER_KEY and target:
                filters.interaction_kind_filter_key[source.lower()] = target
            elif kind == MAPPING_KIND_LOGO_HOME_RULE:
                filters.logo_home_rule["requires_placement_id"] = source
                if target:
                    filters.logo_home_rule["requires_nav_role"] = target
                if trigger:
                    filters.logo_home_rule["requires_nav_role"] = trigger
            elif kind == MAPPING_KIND_DEFAULT_CLICK_FILTER_KEY and target:
                filters.default_click_filter_key = target
            elif kind == MAPPING_KIND_FILTER_KEY_TO_ISSUE_TYPE and target:
                issue_types_by_key.setdefault(source, []).append(target)

        for row in key_rows:
            if not getattr(row, "is_active", True):
                continue
            key = str(getattr(row, "key", "") or "").strip()
            if not key:
                continue
            filters.filter_keys.append(
                AuditInteractionFilterKey(
                    key=key,
                    label=str(getattr(row, "label", "") or key),
                    description=getattr(row, "description", None),
                    engine_gate=getattr(row, "engine_gate", None),
                    taxonomy_category_key=getattr(row, "taxonomy_category_key", None),
                    taxonomy_category_label=getattr(row, "taxonomy_category_label", None),
                    taxonomy_category_sort_order=int(
                        getattr(row, "taxonomy_category_sort_order", 0) or 0
                    ),
                    execution_profile=getattr(row, "execution_profile", None),
                    is_active=bool(getattr(row, "is_active", True)),
                    sort_order=int(getattr(row, "sort_order", 0) or 0),
                    heal_issue_types=list(issue_types_by_key.get(key, [])),
                )
            )

        filters.filter_key_to_issue_types = issue_types_by_key
        return filters

    @classmethod
    def from_api_dict(cls, payload: Dict[str, Any]) -> "AuditInteractionFilters":
        filters = cls()
        for item in payload.get("filter_keys") or []:
            key = str(item.get("key") or "").strip()
            if not key:
                continue
            filters.filter_keys.append(
                AuditInteractionFilterKey(
                    key=key,
                    label=str(item.get("label") or key),
                    description=item.get("description"),
                    engine_gate=item.get("engine_gate"),
                    taxonomy_category_key=item.get("taxonomy_category_key"),
                    taxonomy_category_label=item.get("taxonomy_category_label"),
                    taxonomy_category_sort_order=int(
                        item.get("taxonomy_category_sort_order") or 0
                    ),
                    execution_profile=item.get("execution_profile"),
                    is_active=bool(item.get("is_active", True)),
                    sort_order=int(item.get("sort_order") or 0),
                    heal_issue_types=[
                        str(value).strip()
                        for value in (item.get("heal_issue_types") or [])
                        if str(value).strip()
                    ],
                )
            )

        for source, target in (payload.get("scenario_filter_key") or {}).items():
            if source and target:
                filters.scenario_filter_key[str(source).lower()] = str(target)

        for source, target in (payload.get("scenario_filter_key_prefix") or {}).items():
            if source and target:
                filters.scenario_filter_key_prefix[str(source).lower()] = str(target)

        for source, target in (payload.get("link_kind_filter_key") or {}).items():
            if source and target:
                filters.link_kind_filter_key[str(source).lower()] = str(target)

        for source, target in (payload.get("placement_filter_key") or {}).items():
            if source and target:
                filters.placement_filter_key[str(source).lower()] = str(target)

        for source, target in (payload.get("interaction_kind_filter_key") or {}).items():
            if source and target:
                filters.interaction_kind_filter_key[str(source).lower()] = str(target)

        logo_rule = payload.get("logo_home_rule") or {}
        if logo_rule:
            filters.logo_home_rule = {
                "requires_placement_id": str(logo_rule.get("requires_placement_id") or ""),
                "requires_nav_role": str(logo_rule.get("requires_nav_role") or ""),
            }

        default_click = payload.get("default_click_filter_key")
        if default_click:
            filters.default_click_filter_key = str(default_click)

        for source, values in (payload.get("filter_key_to_issue_types") or {}).items():
            cleaned = [str(value).strip() for value in (values or []) if str(value).strip()]
            if source and cleaned:
                filters.filter_key_to_issue_types[str(source)] = cleaned

        return filters

    def to_seed_mapping_rows(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []

        def add(
            kind: str,
            source: str,
            *,
            target: str | None = None,
            trigger: str | None = None,
            sort_order: int = 0,
        ) -> None:
            rows.append(
                {
                    "mapping_kind": kind,
                    "source_key": source,
                    "target_key": target,
                    "canonical_trigger": trigger,
                    "is_active": True,
                    "sort_order": sort_order,
                }
            )

        for source, target in self.scenario_filter_key.items():
            add(MAPPING_KIND_SCENARIO_FILTER_KEY, source, target=target)
        for source, target in self.scenario_filter_key_prefix.items():
            add(MAPPING_KIND_SCENARIO_FILTER_KEY_PREFIX, source, target=target)
        for source, target in self.link_kind_filter_key.items():
            add(MAPPING_KIND_LINK_KIND_FILTER_KEY, source, target=target)
        for source, target in self.placement_filter_key.items():
            add(MAPPING_KIND_PLACEMENT_FILTER_KEY, source, target=target)
        for source, target in self.interaction_kind_filter_key.items():
            add(MAPPING_KIND_INTERACTION_KIND_FILTER_KEY, source, target=target)
        if self.logo_home_rule:
            add(
                MAPPING_KIND_LOGO_HOME_RULE,
                self.logo_home_rule.get("requires_placement_id", ""),
                target=self.logo_home_rule.get("requires_nav_role"),
            )
        if self.default_click_filter_key:
            add(MAPPING_KIND_DEFAULT_CLICK_FILTER_KEY, "_default", target=self.default_click_filter_key)
        for source, values in self.filter_key_to_issue_types.items():
            for index, issue_type in enumerate(values):
                add(
                    MAPPING_KIND_FILTER_KEY_TO_ISSUE_TYPE,
                    source,
                    target=issue_type,
                    sort_order=index,
                )
        return rows

    def resolve_filter_key(
        self,
        scenario_id: str,
        element_metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        meta = element_metadata or {}
        sid = str(scenario_id or "").strip().lower()

        link_kind = str(meta.get("link_kind") or "").strip().lower()
        if link_kind and link_kind in self.link_kind_filter_key:
            return normalize_legacy_click_filter_key(self.link_kind_filter_key[link_kind])

        interaction_kind = str(meta.get("interaction_kind") or "").strip().lower()
        if interaction_kind and interaction_kind in self.interaction_kind_filter_key:
            return normalize_legacy_click_filter_key(
                self.interaction_kind_filter_key[interaction_kind]
            )

        placement_id = str(meta.get("placement_id") or "").strip().lower()
        nav_role = str(meta.get("nav_role") or "").strip().lower()
        req_placement = str(self.logo_home_rule.get("requires_placement_id") or "").strip().lower()
        req_nav = str(self.logo_home_rule.get("requires_nav_role") or "").strip().lower()
        if req_placement and req_nav and placement_id == req_placement and nav_role == req_nav:
            return "logo_home"

        if placement_id and placement_id in self.placement_filter_key:
            return normalize_legacy_click_filter_key(self.placement_filter_key[placement_id])

        if sid in self.scenario_filter_key:
            return normalize_legacy_click_filter_key(self.scenario_filter_key[sid])

        for prefix, key in sorted(
            self.scenario_filter_key_prefix.items(),
            key=lambda item: len(item[0]),
            reverse=True,
        ):
            if sid.startswith(prefix):
                return normalize_legacy_click_filter_key(key)

        if self.default_click_filter_key:
            from services.audit_interaction_scope import is_click_tracking_scenario_id

            if is_click_tracking_scenario_id(sid):
                return normalize_legacy_click_filter_key(self.default_click_filter_key)

        return None

    def active_keys(self) -> List[str]:
        return [
            item.key
            for item in sorted(self.filter_keys, key=lambda row: (row.sort_order, row.key))
            if item.is_active
        ]
