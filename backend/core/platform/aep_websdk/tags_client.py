"""Tags/Launch (Reactor) client for the unified Web SDK deploy (WBS 2.0).

The Web SDK deploy path runs a Tags sub-flow — Web SDK (alloy) extension + XDM
rules/data elements + build/publish — through this interface.

Production always uses :class:`RealTagsClient` (live Reactor writes). :class:`MockTagsClient`
is retained for unit tests only. Use a designated throwaway test property — the 25
visible Launch properties are live client production; never deploy to them.
"""

from __future__ import annotations

import copy
import hashlib
from abc import ABC, abstractmethod
from typing import Any, Awaitable, Callable, Dict, List, Optional

WEBSDK_EXTENSION_NAME = "Adobe Experience Platform Web SDK"


def _stable_hex(text: str, length: int = 22) -> str:
    return hashlib.sha1(str(text).encode("utf-8")).hexdigest()[:length]


class TagsClient(ABC):
    """Interface the unified Web SDK deploy uses for every Tags/Launch operation."""

    mode: str = "mock"

    @property
    def is_mock(self) -> bool:
        return self.mode == "mock"

    @abstractmethod
    async def ensure_property(self, name: str, domain: str) -> Dict[str, Any]:
        """Create or reuse a Launch property. Returns ``{property_id, ...}``."""

    @abstractmethod
    async def install_websdk_extension(self, property_id: str, datastream_id: str) -> Dict[str, Any]:
        """Install the Web SDK (alloy) extension, configured with the datastream id (WBS 2.1)."""

    @abstractmethod
    async def find_websdk_extension(self, property_id: str) -> Dict[str, Any]:
        """Find the existing alloy extension on a property (heal attaches to it, no reinstall)."""

    @abstractmethod
    async def find_xdm_data_element(self, property_id: str, name: str) -> Dict[str, Any]:
        """Find an existing alloy XDM data element by exact name (for library publish attach)."""

    @abstractmethod
    async def create_xdm_data_element(
        self, property_id: str, name: str, xdm_path: str, event_type: str = "",
        correlation_id: str = "", tenant: str = "",
        web_interaction_type: str = "", web_interaction_name: str = "",
        schema_id: str = "", schema_version: str = "1.0", sandbox_name: str = "",
        xdm_value: Any = None,
    ) -> Dict[str, Any]:
        """Create an XDM data element (WBS 2.2). Returns ``{data_element_id, ...}``.
        ``xdm_value`` (optional) places a literal at ``xdm_path`` instead of the ``%event%``
        token — required for XDM measures (linkClicks must be ``{"value": 1}``, live-found
        2026-07-12).

        ``event_type`` (optional) stamps the XDM root ``eventType`` field for AEP classification.
        ``web_interaction_type``/``web_interaction_name`` (optional) stamp the standard
        ``web.webInteraction.type``/``name`` fields to keep non-click interactions (e.g. hover)
        distinct from clicks in reporting. ``correlation_id``/``tenant`` (optional) stamp
        ``_{tenant}.healCorrelationId`` so a runtime proof can confirm this healed rule fired
        (default ``""`` adds nothing). ``schema_id``/``schema_version``/``sandbox_name`` bind the
        data element to a real XDM schema — REQUIRED live (Reactor 409s an empty schema block,
        live-verified 2026-07-04); pass the sandbox's Web Events schema id.
        """

    @abstractmethod
    async def create_click_name_data_element(self, property_id: str) -> Dict[str, Any]:
        """Create the shared click-name resolver data element (Core custom-code).

        Click recipes reference it as %AEP Heal - Click Name% because %this.@cleanText%
        resolves empty for image-wrapped controls (live-found 2026-07-12)."""

    @abstractmethod
    async def update_click_name_data_element(
        self, property_id: str, data_element_id: str
    ) -> Dict[str, Any]:
        """Refresh the shared click-name resolver source (Button | section metadata)."""

    @abstractmethod
    async def create_scroll_percent_data_element(self, property_id: str) -> Dict[str, Any]:
        """Create the scroll-milestone percent data element (Core custom-code).

        Scroll recipes reference it as %AEP Heal - Scroll Percent% so each sendEvent
        carries web.webInteraction.name like ``25%`` / ``50%`` / ``75%`` / ``100%``."""

    @abstractmethod
    async def create_search_term_data_element(self, property_id: str) -> Dict[str, Any]:
        """Create the internal-search term data element (Core custom-code).

        Search recipes reference it as %AEP Heal - Search Term% so each sendEvent
        carries web.webInteraction.name = the visitor's typed query."""

    @abstractmethod
    async def create_websdk_rule(
        self, property_id: str, name: str, data_element_refs: Optional[List[str]] = None,
        trigger: str = "click", element_selector: str = "", condition_source: str = "",
    ) -> Dict[str, Any]:
        """Create a Web SDK 'send event' rule with an XDM payload + a trigger (WBS 2.2 / B1).

        ``element_selector`` (Phase 3) scopes a click trigger to ONE element — the per-bulb
        switch; empty keeps the recipe's default (grouped) trigger settings.
        ``condition_source`` (item 4) installs a custom-code condition ("doorman") gating the
        action — e.g. field-error rules send only when the field is actually invalid.
        """

    @abstractmethod
    async def build_and_publish(
        self,
        property_id: str,
        environment: str = "staging",
        *,
        environment_id: str = "",
        resource_ids: Optional[Dict[str, List[str]]] = None,
        library_id: str = "",
        remove_resource_ids: Optional[Dict[str, List[str]]] = None,
        remove_revision_rows: Optional[Dict[str, List[str]]] = None,
        remove_rows_by_origin: Optional[Dict[str, List[str]]] = None,
        library_name: str = "",
        on_phase: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        """Build + publish the library so Web SDK rules and data elements go live (WBS 2.3).

        ``on_phase`` (optional) is awaited as the publish enters each internal phase —
        ``prepare_library`` -> ``revisions`` -> ``attach`` -> ``build`` — so callers can
        surface sub-step progress for this multi-minute operation.

        ``remove_rows_by_origin`` (Phase 4) strips only the library rows whose ORIGIN
        resource id matches — the per-row rollback: one rule leaves the library, every
        other row survives.

        ``resource_ids`` (``{"rules": [...], "data_elements": [...]}``) attaches the created
        resources to the library — a Reactor build only ships what the library carries (+ the
        published upstream baseline). ``environment_id`` pins the exact environment the site's
        snippet loads (stage-name resolution refuses to guess between several same-stage envs).

        Phase 2 (library reuse): a deploy JOINS the library already occupying the environment
        (never deletes/replaces it) and reports ``library_ownership`` + the exact relationship
        rows it added (``attached_revision_rows``). Rollback republish passes ``library_id`` +
        ``remove_revision_rows`` (surgical — occupant content untouched); legacy manifests
        without recorded rows fall back to ``remove_resource_ids`` (strip-everything, only
        safe on pipeline-created libraries).
        """

    @abstractmethod
    async def disable_resources_for_rollback(
        self, property_id: str, resource_ids: Dict[str, List[str]]
    ) -> Dict[str, Any]:
        """Disable heal rules/data elements before rollback publish (mirrors Launch heal rollback).

        Returns ``{"disabled": {"rules": [...], "data_elements": [...]}, "errors": [...]}``.
        """

    @abstractmethod
    async def delete_resources(self, property_id: str, resource_ids: Dict[str, List[str]]) -> Dict[str, Any]:
        """Delete created rules / data elements for rollback (C1).

        ``resource_ids`` is ``{"rules": [...], "data_elements": [...]}`` (from the deploy
        manifest). Returns ``{"deleted": {...}, "errors": [...]}``.
        """

    @abstractmethod
    async def correct_firing_rule(self, property_id: str, rule_name: str, correction: str) -> Dict[str, Any]:
        """Tier-2: correct an existing rule's firing (``dedupe`` / ``throttle``). Returns the
        updated rule (recorded in the manifest's ``updated`` bucket)."""

    @abstractmethod
    async def restore_firing_rule(
        self, property_id: str, rule_id: str, *, prior_state: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Restore a firing correction — rollback of a Tier-2 fix."""


class MockTagsClient(TagsClient):
    """Returns canned, deterministic Tags IDs without touching Reactor."""

    mode = "mock"

    def __init__(self, property_id: Optional[str] = None):
        self._property_id = property_id
        self._tier2_prior_by_rule: Dict[str, Dict[str, Any]] = {}

    async def ensure_property(self, name: str, domain: str) -> Dict[str, Any]:
        property_id = self._property_id or f"PR{_stable_hex(f'prop:{name}')}"
        return {"property_id": property_id, "name": name, "domain": domain, "mock": True}

    async def install_websdk_extension(self, property_id: str, datastream_id: str) -> Dict[str, Any]:
        return {
            "extension_id": f"EX{_stable_hex(f'alloy:{property_id}')}",
            "property_id": property_id,
            "datastream_id": datastream_id,
            "name": WEBSDK_EXTENSION_NAME,
            "mock": True,
        }

    async def find_websdk_extension(self, property_id: str) -> Dict[str, Any]:
        # Deterministic: same id the mock install would return, so heal "finds" it.
        return {
            "extension_id": f"EX{_stable_hex(f'alloy:{property_id}')}",
            "property_id": property_id,
            "name": WEBSDK_EXTENSION_NAME,
            "reused": True,
            "mock": True,
        }

    async def find_xdm_data_element(self, property_id: str, name: str) -> Dict[str, Any]:
        name = str(name or "").strip()
        if not name:
            return {}
        return {
            "data_element_id": f"DE{_stable_hex(f'de:{property_id}:{name}')}",
            "name": name,
            "mock": True,
        }

    async def create_xdm_data_element(
        self, property_id: str, name: str, xdm_path: str, event_type: str = "",
        correlation_id: str = "", tenant: str = "",
        web_interaction_type: str = "", web_interaction_name: str = "",
        schema_id: str = "", schema_version: str = "1.0", sandbox_name: str = "",
        xdm_value: Any = None,
    ) -> Dict[str, Any]:
        return {
            "data_element_id": f"DE{_stable_hex(f'de:{property_id}:{name}')}",
            "name": name,
            "xdm_path": xdm_path,
            "event_type": event_type,
            "web_interaction_type": web_interaction_type,
            "correlation_id": correlation_id,
            "schema_id": schema_id,
            "sandbox_name": sandbox_name,
            "xdm_value": xdm_value,
            "mock": True,
        }

    async def create_click_name_data_element(self, property_id: str) -> Dict[str, Any]:
        from core.platform.aep_websdk.rules import CLICK_NAME_DATA_ELEMENT

        return {
            "data_element_id": f"DE{_stable_hex(f'de:{property_id}:{CLICK_NAME_DATA_ELEMENT}')}",
            "name": CLICK_NAME_DATA_ELEMENT,
            "mock": True,
        }

    async def update_click_name_data_element(
        self, property_id: str, data_element_id: str
    ) -> Dict[str, Any]:
        from core.platform.aep_websdk.rules import CLICK_NAME_DATA_ELEMENT

        return {
            "data_element_id": str(data_element_id or "")
            or f"DE{_stable_hex(f'de:{property_id}:{CLICK_NAME_DATA_ELEMENT}')}",
            "name": CLICK_NAME_DATA_ELEMENT,
            "updated": True,
            "mock": True,
        }

    async def create_scroll_percent_data_element(self, property_id: str) -> Dict[str, Any]:
        from core.platform.aep_websdk.rules import SCROLL_PERCENT_DATA_ELEMENT

        return {
            "data_element_id": f"DE{_stable_hex(f'de:{property_id}:{SCROLL_PERCENT_DATA_ELEMENT}')}",
            "name": SCROLL_PERCENT_DATA_ELEMENT,
            "mock": True,
        }

    async def create_search_term_data_element(self, property_id: str) -> Dict[str, Any]:
        from core.platform.aep_websdk.rules import SEARCH_TERM_DATA_ELEMENT

        return {
            "data_element_id": f"DE{_stable_hex(f'de:{property_id}:{SEARCH_TERM_DATA_ELEMENT}')}",
            "name": SEARCH_TERM_DATA_ELEMENT,
            "mock": True,
        }

    async def create_websdk_rule(
        self, property_id: str, name: str, data_element_refs: Optional[List[str]] = None,
        trigger: str = "click", element_selector: str = "", condition_source: str = "",
    ) -> Dict[str, Any]:
        return {
            "rule_id": f"RL{_stable_hex(f'rule:{property_id}:{name}')}",
            "event_component_id": f"EC{_stable_hex(f'evt:{property_id}:{name}:{trigger}')}",
            "condition_component_id": (
                f"CC{_stable_hex(f'cond:{property_id}:{name}')}" if str(condition_source or "").strip() else ""
            ),
            "name": name,
            "trigger": trigger,
            "element_selector": element_selector,
            "condition_source": condition_source,
            "data_element_refs": list(data_element_refs or []),
            "mock": True,
        }

    async def build_and_publish(
        self,
        property_id: str,
        environment: str = "staging",
        *,
        environment_id: str = "",
        resource_ids: Optional[Dict[str, List[str]]] = None,
        library_id: str = "",
        remove_resource_ids: Optional[Dict[str, List[str]]] = None,
        remove_revision_rows: Optional[Dict[str, List[str]]] = None,
        remove_rows_by_origin: Optional[Dict[str, List[str]]] = None,
        library_name: str = "",
        on_phase: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        # Emit the same phase sequence the live publish reports, so progress sub-steps
        # can be exercised end-to-end in mock mode.
        if on_phase is not None:
            for phase in ("prepare_library", "revisions", "attach", "build"):
                await on_phase(phase)
        # Deterministic fake revision rows per attached resource — lets the manifest /
        # surgical-rollback pipeline (Phase 2) run end-to-end in mock mode.
        attached_revision_rows = {
            rtype: [f"RV{_stable_hex(f'rev:{rtype}:{rid}')}" for rid in ids]
            for rtype, ids in (resource_ids or {}).items()
            if ids
        }
        return {
            "library_id": library_id or f"LB{_stable_hex(f'lib:{property_id}')}",
            "build_id": f"BLD{_stable_hex(f'build:{property_id}:{environment}', 20)}",
            "status": "succeeded",
            "environment": environment,
            "environment_id": environment_id,
            "resource_ids": {k: list(v) for k, v in (resource_ids or {}).items()},
            "removed_resource_ids": {k: list(v) for k, v in (remove_resource_ids or {}).items()},
            "removed_revision_rows": {k: list(v) for k, v in (remove_revision_rows or {}).items()},
            "removed_rows_by_origin": {k: list(v) for k, v in (remove_rows_by_origin or {}).items()},
            "attached_extension_ids": list((resource_ids or {}).get("extensions") or []),
            "attached_revision_rows": attached_revision_rows,
            "library_ownership": "existing" if library_id else "created",
            "mock": True,
        }

    async def disable_resources_for_rollback(
        self, property_id: str, resource_ids: Dict[str, List[str]]
    ) -> Dict[str, Any]:
        return {
            "disabled": {
                "rules": [str(x) for x in (resource_ids or {}).get("rules") or []],
                "data_elements": [str(x) for x in (resource_ids or {}).get("data_elements") or []],
            },
            "errors": [],
            "mock": True,
        }

    async def delete_resources(self, property_id: str, resource_ids: Dict[str, List[str]]) -> Dict[str, Any]:
        return {
            "deleted": {
                "rules": list((resource_ids or {}).get("rules") or []),
                "data_elements": list((resource_ids or {}).get("data_elements") or []),
            },
            "errors": [],
            "mock": True,
        }

    async def correct_firing_rule(self, property_id: str, rule_name: str, correction: str) -> Dict[str, Any]:
        rule_id = f"RL{_stable_hex(f'fix:{property_id}:{rule_name}')}"
        prior_state = {
            "attributes": {"name": rule_name, "enabled": True},
            "components": [
                {
                    "id": f"RC{_stable_hex(f'pre:{rule_id}:a')}",
                    "attributes": {
                        "name": f"{rule_name} - sendEvent A",
                        "delegate_descriptor_id": "adobe-alloy::actions::send-event",
                        "order": 50,
                    },
                },
                {
                    "id": f"RC{_stable_hex(f'pre:{rule_id}:b')}",
                    "attributes": {
                        "name": f"{rule_name} - sendEvent B",
                        "delegate_descriptor_id": "adobe-alloy::actions::send-event",
                        "order": 51,
                    },
                },
            ],
            "correction": correction,
        }
        self._tier2_prior_by_rule[rule_id] = copy.deepcopy(prior_state)
        return {
            "rule_id": rule_id,
            "rule_name": rule_name,
            "correction": correction,
            "applied": True,
            "prior_state": prior_state,
            "mock": True,
        }

    async def restore_firing_rule(
        self, property_id: str, rule_id: str, *, prior_state: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        del property_id
        snapshot = prior_state if isinstance(prior_state, dict) else self._tier2_prior_by_rule.get(rule_id)
        if snapshot:
            self._tier2_prior_by_rule[rule_id] = copy.deepcopy(snapshot)
        return {
            "rule_id": rule_id,
            "restored": True,
            "verified": bool(snapshot),
            "mock": True,
        }


class RealTagsClient(TagsClient):
    """Delegates to AutotagService Reactor funcs. Live writes need a test property."""

    mode = "live"

    def __init__(self, service: Any, access_token: str, credentials: Any):
        self._service = service
        self._token = access_token
        self._credentials = credentials
        # Captured from install_websdk_extension; data elements/rules need the alloy extension id.
        self._extension_id = ""

    async def ensure_property(self, name: str, domain: str) -> Dict[str, Any]:
        result = await self._service.create_property(self._token, self._credentials, name, domain)
        property_id = str(((result or {}).get("data") or {}).get("id") or "")
        return {"property_id": property_id, "name": name, "domain": domain}

    async def install_websdk_extension(self, property_id: str, datastream_id: str) -> Dict[str, Any]:
        result = await self._service.install_websdk_extension(
            self._token, self._credentials, property_id, datastream_id
        )
        self._extension_id = str((result or {}).get("extension_id") or "")
        return result

    async def find_websdk_extension(self, property_id: str) -> Dict[str, Any]:
        result = await self._service.find_websdk_extension(self._token, self._credentials, property_id)
        # Data elements / rules need the alloy extension id; capture it from the lookup.
        self._extension_id = str((result or {}).get("extension_id") or "")
        return result

    async def find_xdm_data_element(self, property_id: str, name: str) -> Dict[str, Any]:
        return await self._service.find_xdm_data_element_by_name(
            self._token, self._credentials, property_id, name
        )

    async def create_xdm_data_element(
        self, property_id: str, name: str, xdm_path: str, event_type: str = "",
        correlation_id: str = "", tenant: str = "",
        web_interaction_type: str = "", web_interaction_name: str = "",
        schema_id: str = "", schema_version: str = "1.0", sandbox_name: str = "",
        xdm_value: Any = None,
    ) -> Dict[str, Any]:
        return await self._service.create_xdm_data_element(
            self._token, self._credentials, property_id, self._extension_id, name, xdm_path,
            event_type, correlation_id, tenant, web_interaction_type, web_interaction_name,
            schema_id=schema_id, schema_version=schema_version, sandbox_name=sandbox_name,
            xdm_value=xdm_value,
        )

    async def create_click_name_data_element(self, property_id: str) -> Dict[str, Any]:
        from core.platform.aep_websdk.rules import (
            CLICK_NAME_DATA_ELEMENT,
            click_name_resolver_source,
        )

        return await self._service.create_custom_code_data_element(
            self._token, self._credentials, property_id,
            CLICK_NAME_DATA_ELEMENT, click_name_resolver_source(),
        )

    async def update_click_name_data_element(
        self, property_id: str, data_element_id: str
    ) -> Dict[str, Any]:
        from core.platform.aep_websdk.rules import (
            CLICK_NAME_DATA_ELEMENT,
            click_name_resolver_source,
        )

        return await self._service.update_custom_code_data_element(
            self._token,
            self._credentials,
            data_element_id,
            click_name_resolver_source(),
            name=CLICK_NAME_DATA_ELEMENT,
        )

    async def create_scroll_percent_data_element(self, property_id: str) -> Dict[str, Any]:
        from core.platform.aep_websdk.rules import (
            SCROLL_PERCENT_DATA_ELEMENT,
            scroll_percent_resolver_source,
        )

        return await self._service.create_custom_code_data_element(
            self._token, self._credentials, property_id,
            SCROLL_PERCENT_DATA_ELEMENT, scroll_percent_resolver_source(),
        )

    async def create_search_term_data_element(self, property_id: str) -> Dict[str, Any]:
        from core.platform.aep_websdk.rules import (
            SEARCH_TERM_DATA_ELEMENT,
            search_term_resolver_source,
        )

        return await self._service.create_custom_code_data_element(
            self._token, self._credentials, property_id,
            SEARCH_TERM_DATA_ELEMENT, search_term_resolver_source(),
        )

    async def create_websdk_rule(
        self, property_id: str, name: str, data_element_refs: Optional[List[str]] = None,
        trigger: str = "click", element_selector: str = "", condition_source: str = "",
    ) -> Dict[str, Any]:
        return await self._service.create_websdk_rule(
            self._token, self._credentials, property_id, self._extension_id, name, data_element_refs, trigger,
            element_selector=element_selector,
            condition_source=condition_source,
        )

    async def build_and_publish(
        self,
        property_id: str,
        environment: str = "staging",
        *,
        environment_id: str = "",
        resource_ids: Optional[Dict[str, List[str]]] = None,
        library_id: str = "",
        remove_resource_ids: Optional[Dict[str, List[str]]] = None,
        remove_revision_rows: Optional[Dict[str, List[str]]] = None,
        remove_rows_by_origin: Optional[Dict[str, List[str]]] = None,
        library_name: str = "",
        on_phase: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        return await self._service.build_and_publish_websdk(
            self._token, self._credentials, property_id, environment,
            library_name=library_name or None,
            environment_id=environment_id,
            resource_ids=resource_ids,
            library_id=library_id,
            remove_resource_ids=remove_resource_ids,
            remove_revision_rows=remove_revision_rows,
            remove_rows_by_origin=remove_rows_by_origin,
            on_phase=on_phase,
        )

    async def disable_resources_for_rollback(
        self, property_id: str, resource_ids: Dict[str, List[str]]
    ) -> Dict[str, Any]:
        disabled: Dict[str, List[str]] = {"rules": [], "data_elements": []}
        errors: List[str] = []
        for resource_type in ("rules", "data_elements"):
            for rid in (resource_ids or {}).get(resource_type) or []:
                try:
                    revised_id = await self._service.disable_launch_resource_for_rollback(
                        self._token, self._credentials, resource_type, str(rid)
                    )
                    disabled[resource_type].append(str(revised_id or rid))
                except Exception as exc:  # noqa: BLE001 — best-effort; strip/delete still run
                    errors.append(f"{resource_type} {rid}: disable failed: {exc}")
        return {"disabled": disabled, "errors": errors, "mock": False}

    async def delete_resources(self, property_id: str, resource_ids: Dict[str, List[str]]) -> Dict[str, Any]:
        deleted: Dict[str, List[str]] = {"rules": [], "data_elements": []}
        errors: List[str] = []
        for resource_type in ("rules", "data_elements"):
            for rid in (resource_ids or {}).get(resource_type) or []:
                ok = await self._service.delete_launch_resource(
                    self._token, self._credentials, resource_type, str(rid)
                )
                if ok:
                    deleted[resource_type].append(str(rid))
                else:
                    errors.append(f"{resource_type} {rid}: delete failed")
        return {"deleted": deleted, "errors": errors}

    async def correct_firing_rule(self, property_id: str, rule_name: str, correction: str) -> Dict[str, Any]:
        from core.heal.aep.tier2_correction import Tier2CorrectionError, correct_aep_firing_rule
        from core.heal.aep.tier2_policy import aep_tier2_correction_available

        if not aep_tier2_correction_available(tags_client=self):
            raise NotImplementedError(
                "Live AEP Tier-2 firing correction is disabled — enable AEP_LIVE_CORRECTION_ENABLED "
                "after Release 7B ships, or use a simulated Tags client in tests."
            )
        try:
            return await correct_aep_firing_rule(
                self._service,
                self._token,
                self._credentials,
                property_id,
                rule_name,
                correction,
            )
        except Tier2CorrectionError as exc:
            raise ValueError(str(exc)) from exc

    async def restore_firing_rule(
        self, property_id: str, rule_id: str, *, prior_state: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        from core.heal.aep.tier2_correction import (
            Tier2CorrectionError,
            restore_aep_firing_rule_from_prior_state,
        )

        try:
            return await restore_aep_firing_rule_from_prior_state(
                self._service,
                self._token,
                self._credentials,
                property_id,
                rule_id,
                prior_state,
            )
        except Tier2CorrectionError as exc:
            raise ValueError(str(exc)) from exc


# --------------------------------------------------------------------------- #
# Factory
# --------------------------------------------------------------------------- #
def get_tags_client(
    *,
    mode: Optional[str] = None,
    service: Any = None,
    access_token: Optional[str] = None,
    credentials: Any = None,
    mock_property_id: Optional[str] = None,
) -> TagsClient:
    """Return the live Reactor Tags client.

    ``mode`` and ``mock_property_id`` are accepted for backward compatibility but ignored
    in production — always ``RealTagsClient``. Instantiate ``MockTagsClient`` directly in
    unit tests when simulation is needed.
    """
    del mode, mock_property_id
    return RealTagsClient(service, access_token, credentials)
