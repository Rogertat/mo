"""AEP Web SDK Tag Scan parser — configuration evidence only."""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Set, Tuple

from core.audit.tag_scan.schemas import (
    AepConfigSignal,
    AepEventMarker,
    AepParseResult,
    DiscoveryResult,
    FetchResult,
    LaunchParseResult,
    LaunchRuleDetail,
)

PARSER_VERSION = "aep-1.0"

_AEP_PLATFORMS = frozenset({"aep_launch_hosted", "aep_standalone"})

# Launch Web SDK extension stores the datastream as edgeConfigId; standalone
# alloy("configure") uses datastreamId. Require UUID-shaped values so schema
# helper text like `datastreamId:Ar().unique().required()` is ignored.
_DATASTREAM_UUID = (
    r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}"
)
DATASTREAM_RE = re.compile(
    rf"""(?:datastreamId|edgeConfigId)["']?\s*[:=]\s*["']?({_DATASTREAM_UUID})""",
    re.IGNORECASE,
)
ORG_ID_RE = re.compile(
    r"""orgId["']?\s*[:=]\s*["']([A-Z0-9]{24}@AdobeOrg)""",
    re.IGNORECASE,
)
ORG_ID_BARE_RE = re.compile(r"\b([A-Z0-9]{24}@AdobeOrg)\b")
EDGE_DOMAIN_RE = re.compile(
    r"""edgeDomain["']?\s*[:=]\s*["']([^"']+)""",
    re.IGNORECASE,
)
ALLOY_VERSION_RE = re.compile(
    r"""alloy[/\\]([\d.]+)[/\\]alloy(?:\.min)?\.js""",
    re.IGNORECASE,
)
XDM_EVENT_TYPE_RE = re.compile(
    r"""eventType["']?\s*[:=]\s*["']([^"']+)""",
    re.IGNORECASE,
)
DATALAYER_EVENT_RE = re.compile(
    r"""eventKey["']?\s*[:=]\s*["']([^"']+)""",
    re.IGNORECASE,
)
RUNTIME_PROOF_RE = re.compile(r"/interact|/ee\b|edge\.adobedc", re.IGNORECASE)
CUSTOM_CODE_RE = re.compile(r"custom[-_]?code|function\s*\(", re.IGNORECASE)

LIMITATIONS = [
    "Configuration assessment only — recovered from deployed public artifacts.",
    "Does not prove Edge /interact or /ee requests fired on live pages.",
    "Runtime-only constructs are classified ambiguous, not mapped.",
]


def parse_aep_deployment(
    *,
    discovery: DiscoveryResult,
    fetch_result: FetchResult,
    launch_parse: LaunchParseResult | None = None,
) -> AepParseResult:
    """Build an AEP Web SDK assessment from discovery, fetch, and optional Launch parse."""
    warnings: List[str] = []
    artifact_urls: List[str] = []
    deployment_pattern = _resolve_deployment_pattern(discovery, launch_parse=launch_parse)

    page_signals = _merge_page_signals(discovery)
    datastream_id = str(page_signals.get("datastream_id") or "").strip()
    org_id = str(page_signals.get("org_id") or "").strip()
    edge_domain = str(page_signals.get("edge_domain") or "").strip()

    config_signals = _config_signals_from_page(page_signals)
    event_markers: List[AepEventMarker] = []
    launch_reused = False
    alloy_version_hint = ""

    if launch_parse is not None and launch_parse.parse_status != "failed":
        launch_reused = True
        if launch_parse.artifact_url:
            artifact_urls.append(launch_parse.artifact_url)
        launch_signals, launch_markers, launch_warnings = _extract_from_launch_parse(
            launch_parse
        )
        config_signals.extend(launch_signals)
        event_markers.extend(launch_markers)
        warnings.extend(launch_warnings)
        datastream_id = datastream_id or _first_signal_value(launch_signals, "datastream_id")
        org_id = org_id or _first_signal_value(launch_signals, "org_id")
        edge_domain = edge_domain or _first_signal_value(launch_signals, "edge_domain")

    # Launch-hosted Web SDK: edgeConfigId/orgId/edgeDomain live in the Launch
    # build (extension instance settings), not always as page HTML signals.
    for url, body in _launch_artifact_bodies(fetch_result):
        if url not in artifact_urls:
            artifact_urls.append(url)
        hosted_signals = _extract_config_from_js(body, source_hint="launch_build")
        config_signals.extend(hosted_signals)
        datastream_id = datastream_id or _first_signal_value(hosted_signals, "datastream_id")
        org_id = org_id or _first_signal_value(hosted_signals, "org_id")
        edge_domain = edge_domain or _first_signal_value(hosted_signals, "edge_domain")

    alloy_bodies = _alloy_artifact_bodies(fetch_result)
    for url, body in alloy_bodies:
        artifact_urls.append(url)
        version_match = ALLOY_VERSION_RE.search(url)
        if version_match:
            alloy_version_hint = version_match.group(1)
        alloy_signals, alloy_markers, alloy_warnings = _extract_from_alloy_script(
            body,
            artifact_url=url,
        )
        config_signals.extend(alloy_signals)
        event_markers.extend(alloy_markers)
        warnings.extend(alloy_warnings)
        datastream_id = datastream_id or _first_signal_value(alloy_signals, "datastream_id")
        org_id = org_id or _first_signal_value(alloy_signals, "org_id")
        edge_domain = edge_domain or _first_signal_value(alloy_signals, "edge_domain")

    if deployment_pattern == "hybrid" and launch_reused and alloy_bodies:
        event_markers = _merge_hybrid_markers(event_markers)

    config_signals = _dedupe_config_signals(config_signals)
    event_markers = _dedupe_event_markers(event_markers)

    if not _has_aep_presence(discovery, deployment_pattern, config_signals, event_markers):
        return AepParseResult(
            parser_version=PARSER_VERSION,
            deployment_pattern=deployment_pattern,
            artifact_urls=_dedupe_list(artifact_urls),
            parse_status="failed",
            warnings=_dedupe_list(warnings + ["no_aep_deployment_evidence"]),
            limitations=list(LIMITATIONS),
        )

    if deployment_pattern == "unknown" and _has_alloy_extension(launch_parse):
        deployment_pattern = "launch_hosted"

    parse_status = _resolve_parse_status(
        warnings=warnings,
        config_signals=config_signals,
        event_markers=event_markers,
        has_datastream=bool(datastream_id),
    )

    return AepParseResult(
        parser_version=PARSER_VERSION,
        deployment_pattern=deployment_pattern,
        artifact_urls=_dedupe_list(artifact_urls),
        parse_status=parse_status,
        warnings=_dedupe_list(warnings),
        datastream_id=datastream_id,
        org_id=org_id,
        edge_domain=edge_domain,
        alloy_version_hint=alloy_version_hint,
        config_signals=config_signals,
        event_markers=event_markers,
        launch_reused=launch_reused,
        limitations=list(LIMITATIONS),
        counts={
            "config_signals": len(config_signals),
            "event_markers": len(event_markers),
            "ambiguous_markers": sum(
                1 for marker in event_markers if marker.disposition != "discovered"
            ),
        },
    )


def _resolve_deployment_pattern(
    discovery: DiscoveryResult,
    *,
    launch_parse: LaunchParseResult | None = None,
) -> str:
    patterns = [
        artifact.deployment_pattern
        for artifact in discovery.artifacts
        if artifact.platform in _AEP_PLATFORMS and artifact.deployment_pattern
    ]
    if "hybrid" in patterns:
        return "hybrid"
    launch_hosted = "aep_launch_hosted" in {
        artifact.platform for artifact in discovery.artifacts
    }
    standalone = "aep_standalone" in {artifact.platform for artifact in discovery.artifacts}
    if launch_hosted and standalone:
        return "hybrid"
    if launch_hosted:
        return "launch_hosted"
    if standalone:
        return "standalone"
    if discovery.platforms_detected:
        if "aep_standalone" in discovery.platforms_detected:
            return "standalone"
        if "aep_launch_hosted" in discovery.platforms_detected:
            return "launch_hosted"
    if _has_alloy_extension(launch_parse):
        return "launch_hosted"
    return "unknown"


def _merge_page_signals(discovery: DiscoveryResult) -> Dict[str, Any]:
    merged: Dict[str, Any] = dict(discovery.signals or {})
    for artifact in discovery.artifacts:
        if artifact.platform not in _AEP_PLATFORMS:
            continue
        for key, value in (artifact.metadata or {}).items():
            if value and key not in merged:
                merged[key] = value
    return merged


def _config_signals_from_page(page_signals: Dict[str, Any]) -> List[AepConfigSignal]:
    signals: List[AepConfigSignal] = []
    if page_signals.get("datastream_id"):
        signals.append(
            AepConfigSignal(
                signal_type="datastream_id",
                value=str(page_signals["datastream_id"]),
                source_hint="page_html",
            )
        )
    if page_signals.get("org_id"):
        signals.append(
            AepConfigSignal(
                signal_type="org_id",
                value=str(page_signals["org_id"]),
                source_hint="page_html",
            )
        )
    if page_signals.get("edge_domain"):
        signals.append(
            AepConfigSignal(
                signal_type="edge_domain",
                value=str(page_signals["edge_domain"]),
                source_hint="page_html",
            )
        )
    if page_signals.get("alloy_global_marker"):
        signals.append(
            AepConfigSignal(
                signal_type="alloy_global_marker",
                value="true",
                source_hint="page_html",
            )
        )
    return signals


def _extract_from_launch_parse(
    launch_parse: LaunchParseResult,
) -> Tuple[List[AepConfigSignal], List[AepEventMarker], List[str]]:
    warnings: List[str] = []
    config_signals: List[AepConfigSignal] = []
    event_markers: List[AepEventMarker] = []

    alloy_extension = _has_alloy_extension(launch_parse)
    if alloy_extension:
        config_signals.append(
            AepConfigSignal(
                signal_type="alloy_extension_present",
                value="adobe-alloy",
                source_hint="launch.extensions",
            )
        )

    for finding in launch_parse.org_ids or []:
        value = str(finding.value or "").strip()
        if value and ORG_ID_BARE_RE.fullmatch(value):
            config_signals.append(
                AepConfigSignal(
                    signal_type="org_id",
                    value=value,
                    source_hint="launch.org_ids",
                )
            )

    for rule in launch_parse.rule_details:
        if not _rule_uses_alloy(rule):
            continue
        marker, rule_warnings = _marker_from_launch_rule(rule, launch_parse.artifact_url)
        event_markers.append(marker)
        warnings.extend(rule_warnings)
        for action in rule.actions:
            settings = action.settings_summary or {}
            for key in (
                "datastreamId",
                "datastream_id",
                "edgeConfigId",
                "edge_config_id",
                "orgId",
                "org_id",
                "edgeDomain",
            ):
                if settings.get(key):
                    signal_type = {
                        "datastreamId": "datastream_id",
                        "datastream_id": "datastream_id",
                        "edgeConfigId": "datastream_id",
                        "edge_config_id": "datastream_id",
                        "orgId": "org_id",
                        "org_id": "org_id",
                        "edgeDomain": "edge_domain",
                    }[key]
                    config_signals.append(
                        AepConfigSignal(
                            signal_type=signal_type,
                            value=str(settings[key]),
                            source_hint=f"launch_rule:{rule.rule_id}",
                        )
                    )

    # Launch-hosted AEP often publishes rules:[] and keeps XDM payloads in
    # adobe-alloy data elements (xdmObject). That is complete config evidence.
    if not event_markers:
        event_markers.extend(_markers_from_launch_data_elements(launch_parse))

    # Last resort: XDM eventType strings recovered as Launch findings.
    if not event_markers and alloy_extension:
        for index, finding in enumerate(launch_parse.event_types or []):
            value = str(finding.value or "").strip()
            if not value or "web." not in value.lower():
                continue
            event_markers.append(
                AepEventMarker(
                    marker_id=f"launch_event_type_{index + 1}",
                    name=value,
                    xdm_event_type=value,
                    source="launch_event_type",
                    artifact_url=launch_parse.artifact_url,
                    confidence="medium",
                    disposition="discovered",
                )
            )

    return config_signals, event_markers, warnings


def _markers_from_launch_data_elements(
    launch_parse: LaunchParseResult,
) -> List[AepEventMarker]:
    """Build AEP event markers from adobe-alloy XDM data elements."""
    markers: List[AepEventMarker] = []
    for index, data_element in enumerate(launch_parse.data_element_details or []):
        module_path = str(data_element.module_path or "").lower()
        if "adobe-alloy" not in module_path:
            continue
        if "xdmobject" not in module_path.replace("-", "").replace("_", ""):
            # Variable / identity DEs are config helpers, not event markers.
            if "xdm" not in str(data_element.name or "").lower():
                continue
        settings = data_element.settings_summary or {}
        xdm_event_type = _xdm_event_type_from_settings(settings)
        if not xdm_event_type:
            continue
        markers.append(
            AepEventMarker(
                marker_id=f"launch_de_{index + 1}",
                name=data_element.name,
                xdm_event_type=xdm_event_type,
                source="launch_data_element",
                artifact_url=launch_parse.artifact_url,
                confidence=data_element.confidence or "high",
                disposition="discovered",
                settings_summary={
                    "module_path": data_element.module_path,
                    **dict(settings),
                },
            )
        )
    return markers


def _extract_config_from_js(body: str, *, source_hint: str) -> List[AepConfigSignal]:
    """Recover datastream / org / edgeDomain assignments from JS text."""
    text = body or ""
    signals: List[AepConfigSignal] = []
    for regex, signal_type in (
        (DATASTREAM_RE, "datastream_id"),
        (ORG_ID_RE, "org_id"),
        (EDGE_DOMAIN_RE, "edge_domain"),
    ):
        match = regex.search(text)
        if match:
            value = match.group(1)
            # Ignore alloy library schema defaults like edgeDomain:Ar().domain()
            if "(" in value or value.lower() in {"required", "unique"}:
                continue
            signals.append(
                AepConfigSignal(
                    signal_type=signal_type,
                    value=value,
                    source_hint=source_hint,
                )
            )
    if not any(s.signal_type == "org_id" for s in signals):
        bare = ORG_ID_BARE_RE.search(text)
        if bare:
            signals.append(
                AepConfigSignal(
                    signal_type="org_id",
                    value=bare.group(1),
                    source_hint=source_hint,
                )
            )
    return signals


def _has_alloy_extension(launch_parse: LaunchParseResult | None) -> bool:
    if launch_parse is None:
        return False
    return any("alloy" in finding.value.lower() for finding in launch_parse.extensions)


def _launch_artifact_bodies(fetch_result: FetchResult) -> List[Tuple[str, str]]:
    bodies: List[Tuple[str, str]] = []
    for artifact in fetch_result.artifacts:
        if artifact.platform not in {"adobe_launch", "adobe_dtm"}:
            continue
        if artifact.status != "fetched" or not artifact.body:
            continue
        bodies.append((artifact.url, artifact.body))
    return bodies


def _extract_from_alloy_script(
    body: str,
    *,
    artifact_url: str,
) -> Tuple[List[AepConfigSignal], List[AepEventMarker], List[str]]:
    warnings: List[str] = []
    config_signals: List[AepConfigSignal] = _extract_config_from_js(
        body, source_hint="alloy_script"
    )
    event_markers: List[AepEventMarker] = []
    text = body or ""

    if RUNTIME_PROOF_RE.search(text) and not DATASTREAM_RE.search(text):
        warnings.append("runtime_endpoint_reference_without_full_config")
        config_signals.append(
            AepConfigSignal(
                signal_type="runtime_endpoint_reference",
                value="detected",
                source_hint="alloy_script",
                disposition="ambiguous",
            )
        )

    xdm_types = _dedupe_list(XDM_EVENT_TYPE_RE.findall(text))
    datalayer_events = _dedupe_list(DATALAYER_EVENT_RE.findall(text))
    send_event_blocks = re.findall(
        r"""alloy\s*\(\s*["']sendEvent["']\s*,\s*(\{[^}]+\})""",
        text,
        re.I,
    )
    send_event_count = len(send_event_blocks) or len(
        re.findall(r"""alloy\s*\(\s*["']sendEvent["']""", text, re.I)
    )

    if send_event_count == 0 and CUSTOM_CODE_RE.search(text):
        warnings.append("alloy_custom_code_without_recoverable_sendevent")

    for index, xdm_type in enumerate(xdm_types):
        disposition = "discovered"
        if CUSTOM_CODE_RE.search(text) and "web.web" not in xdm_type:
            disposition = "ambiguous"
        event_markers.append(
            AepEventMarker(
                marker_id=f"alloy_xdm_{index + 1}",
                name=xdm_type,
                xdm_event_type=xdm_type,
                source="alloy_script",
                artifact_url=artifact_url,
                disposition=disposition,
            )
        )

    for index, event_name in enumerate(datalayer_events):
        event_markers.append(
            AepEventMarker(
                marker_id=f"alloy_dl_{index + 1}",
                name=event_name,
                datalayer_event_name=event_name,
                source="alloy_script",
                artifact_url=artifact_url,
            )
        )

    opaque_blocks = [
        block for block in send_event_blocks if not XDM_EVENT_TYPE_RE.search(block)
    ]
    for index, _block in enumerate(opaque_blocks):
        event_markers.append(
            AepEventMarker(
                marker_id=f"alloy_sendevent_opaque_{index + 1}",
                name="sendEvent",
                source="alloy_script",
                artifact_url=artifact_url,
                disposition="ambiguous",
                has_custom_code=True,
            )
        )
        warnings.append("opaque_sendevent_without_xdm_event_type")

    return config_signals, event_markers, warnings


def _launch_rule_event_trigger(rule: LaunchRuleDetail) -> str:
    """Infer Launch rule trigger from event settings or component leaf."""
    if not rule.events:
        return ""
    event = rule.events[0]
    settings = event.settings_summary if isinstance(event.settings_summary, dict) else {}
    for key in ("eventKey", "method", "type"):
        value = settings.get(key)
        if value:
            return str(value).strip()
    return str(event.leaf or "").strip()


def _marker_from_launch_rule(
    rule: LaunchRuleDetail,
    artifact_url: str,
) -> Tuple[AepEventMarker, List[str]]:
    warnings: List[str] = []
    xdm_event_type = ""
    datalayer_event_name = ""
    event_type = ""
    has_custom_code = rule.has_custom_code
    disposition = "discovered"

    for action in rule.actions:
        settings = action.settings_summary or {}
        xdm_event_type = xdm_event_type or _xdm_event_type_from_settings(settings)
        if settings.get("type") == "other" and not xdm_event_type:
            disposition = "ambiguous"
            warnings.append(f"launch_alloy_action_opaque:{rule.rule_id}")

    for event in rule.events:
        event_key = str((event.settings_summary or {}).get("eventKey") or "").strip()
        if event_key:
            datalayer_event_name = event_key

    event_type = _launch_rule_event_trigger(rule)

    if has_custom_code and not xdm_event_type:
        disposition = "ambiguous"
        warnings.append(f"launch_alloy_custom_code:{rule.rule_id}")

    return (
        AepEventMarker(
            marker_id=rule.rule_id,
            name=rule.name,
            event_type=event_type,
            xdm_event_type=xdm_event_type,
            datalayer_event_name=datalayer_event_name,
            source="launch_rule",
            rule_id=rule.rule_id,
            artifact_url=artifact_url,
            disposition=disposition,
            has_custom_code=has_custom_code,
            settings_summary={
                "action_count": len(rule.actions),
                "event_count": len(rule.events),
            },
        ),
        warnings,
    )


def _xdm_event_type_from_settings(settings: Dict[str, Any]) -> str:
    xdm = settings.get("xdm")
    if isinstance(xdm, dict):
        value = xdm.get("eventType") or xdm.get("Type")
        if value:
            return str(value)
    for key in ("eventType", "Type", "type"):
        value = str(settings.get(key) or "").strip()
        if value and value.lower() not in {"other", "web"} and "." in value:
            return value
    blob = json.dumps(settings, sort_keys=True, default=str)
    match = XDM_EVENT_TYPE_RE.search(blob)
    return match.group(1) if match else ""


def _rule_uses_alloy(rule: LaunchRuleDetail) -> bool:
    for component in (*rule.events, *rule.conditions, *rule.actions):
        path = str(component.module_path or "").lower()
        if "adobe-alloy" in path or "alloy" in path:
            return True
        if component.extension and "alloy" in component.extension.lower():
            return True
    return rule.has_custom_code and any(
        "sendevent" in str(action.module_path or "").lower()
        or "send-event" in str(action.module_path or "").lower()
        for action in rule.actions
    )


def _alloy_artifact_bodies(fetch_result: FetchResult) -> List[Tuple[str, str]]:
    bodies: List[Tuple[str, str]] = []
    for artifact in fetch_result.artifacts:
        if artifact.platform != "aep_standalone":
            continue
        if artifact.status != "fetched" or not artifact.body:
            continue
        bodies.append((artifact.url, artifact.body))
    return bodies


def _merge_hybrid_markers(markers: List[AepEventMarker]) -> List[AepEventMarker]:
    merged: Dict[str, AepEventMarker] = {}
    for marker in markers:
        key = marker.xdm_event_type or marker.datalayer_event_name or marker.name or marker.marker_id
        existing = merged.get(key)
        if existing is None:
            merged[key] = marker
            continue
        merged[key] = existing.model_copy(
            update={
                "source": "hybrid_merge",
                "confidence": "medium" if existing.source != marker.source else existing.confidence,
            }
        )
    return list(merged.values())


def _has_aep_presence(
    discovery: DiscoveryResult,
    deployment_pattern: str,
    config_signals: List[AepConfigSignal],
    event_markers: List[AepEventMarker],
) -> bool:
    if deployment_pattern != "unknown":
        return True
    if config_signals or event_markers:
        return True
    return bool({artifact.platform for artifact in discovery.artifacts} & _AEP_PLATFORMS)


def _resolve_parse_status(
    *,
    warnings: List[str],
    config_signals: List[AepConfigSignal],
    event_markers: List[AepEventMarker],
    has_datastream: bool,
) -> str:
    if not config_signals and not event_markers:
        return "failed"
    if any(signal.disposition != "discovered" for signal in config_signals):
        return "partial"
    if any(marker.disposition != "discovered" for marker in event_markers):
        return "partial"
    if warnings:
        return "partial"
    if not has_datastream and not event_markers:
        return "partial"
    return "complete"


def _first_signal_value(signals: List[AepConfigSignal], signal_type: str) -> str:
    for signal in signals:
        if signal.signal_type == signal_type:
            return signal.value
    return ""


def _dedupe_config_signals(signals: List[AepConfigSignal]) -> List[AepConfigSignal]:
    seen: Set[Tuple[str, str]] = set()
    ordered: List[AepConfigSignal] = []
    for signal in signals:
        key = (signal.signal_type, signal.value)
        if key in seen:
            continue
        seen.add(key)
        ordered.append(signal)
    return ordered


def _dedupe_event_markers(markers: List[AepEventMarker]) -> List[AepEventMarker]:
    seen: Set[str] = set()
    ordered: List[AepEventMarker] = []
    for marker in markers:
        key = marker.marker_id or marker.name or marker.xdm_event_type
        if key in seen:
            continue
        seen.add(key)
        ordered.append(marker)
    return ordered


def _dedupe_list(values: List[str]) -> List[str]:
    seen: Set[str] = set()
    ordered: List[str] = []
    for value in values:
        if not value or value in seen:
            continue
        seen.add(value)
        ordered.append(value)
    return ordered
