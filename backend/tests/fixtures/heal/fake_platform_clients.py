"""Record-only fake Adobe / GTM / AEP clients for heal rollback tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class FakeReactorClient:
    disabled_rules: List[str] = field(default_factory=list)
    restored_des: List[str] = field(default_factory=list)
    republish_calls: List[Dict[str, Any]] = field(default_factory=list)

    def disable_rule(self, rule_id: str) -> None:
        self.disabled_rules.append(str(rule_id))

    def restore_data_element(self, de_id: str) -> None:
        self.restored_des.append(str(de_id))

    def republish(self, **kwargs: Any) -> Dict[str, Any]:
        self.republish_calls.append(dict(kwargs))
        return {"library_id": "LB_RB_FAKE", "status": "ok"}


@dataclass
class FakeGtmApiClient:
    deleted_tags: List[str] = field(default_factory=list)
    republish_calls: List[Dict[str, Any]] = field(default_factory=list)

    def delete_tag(self, tag_id: str) -> None:
        self.deleted_tags.append(str(tag_id))

    def republish(self, **kwargs: Any) -> Dict[str, Any]:
        self.republish_calls.append(dict(kwargs))
        return {"version_id": "GTM_VER_RB", "status": "ok"}


@dataclass
class FakeAepTagsClient:
    disabled_rules: List[str] = field(default_factory=list)
    republish_calls: List[Dict[str, Any]] = field(default_factory=list)

    def disable_rule(self, rule_id: str) -> None:
        self.disabled_rules.append(str(rule_id))

    def republish(self, **kwargs: Any) -> Dict[str, Any]:
        self.republish_calls.append(dict(kwargs))
        return {"library_id": "LB_AEP_RB", "status": "ok"}
