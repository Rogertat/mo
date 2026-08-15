"""Pretty terminal reporting for Tag Scan POC results."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List

from .service import ScanReport

WIDTH = 72


def _line(char: str | None = None) -> str:
    if char is None:
        char = "-"
    if char in {"\u2500", "\u2014"}:
        char = "-"
    return char * WIDTH


def _heading(title: str) -> str:
    return f"\n{_line('=')}\n  {title}\n{_line('=')}"


def _section(title: str) -> str:
    return f"\n{_line('-')}\n  {title}\n{_line('-')}"


def _kv(key: str, value: Any, indent: int = 2) -> str:
    return f"{' ' * indent}{key:<24} {value}"


def _findings_block(title: str, items: List[Dict[str, Any]], *, limit: int = 40) -> str:
    lines = [_section(title)]
    if not items:
        lines.append("  (none)")
        return "\n".join(lines)
    for item in items[:limit]:
        conf = item.get("confidence", "?")
        value = item.get("value", "")
        kind = item.get("kind", "")
        notes = item.get("notes") or ""
        lines.append(f"  - [{conf:6}] {value}")
        if kind and kind not in value:
            lines.append(f"             kind: {kind}")
        if notes:
            lines.append(f"             note: {notes}")
    if len(items) > limit:
        lines.append(f"  ... and {len(items) - limit} more")
    return "\n".join(lines)


def _interactions(items: List[Dict[str, Any]], *, limit: int = 40) -> str:
    lines = [_section("Configured interactions (AEP/Launch)")]
    if not items:
        lines.append("  (none recovered)")
        return "\n".join(lines)
    for item in items[:limit]:
        disp = item.get("disposition", "?")
        subtype = item.get("subtype", "?")
        itype = item.get("interaction_type", "")
        name = item.get("rule_name") or itype
        evid = len(item.get("evidence_ids") or [])
        eligible = item.get("eligible")
        lines.append(
            f"  - [{disp:11}] {subtype:<16} {name}  "
            f"(type={itype}, eligible={eligible}, evidence={evid})"
        )
        if item.get("event_type"):
            lines.append(f"               eventType: {item['event_type']}")
        if item.get("event_key") or item.get("event_delegate"):
            lines.append(
                f"               event: {item.get('event_key') or item.get('event_delegate')}"
            )
        refs = item.get("data_element_refs") or []
        if refs:
            lines.append(
                f"               DE refs: {', '.join(f'%{r}%' for r in refs[:6])}"
            )
        if item.get("reason_code"):
            lines.append(f"               reason: {item['reason_code']}")
    if len(items) > limit:
        lines.append(f"  ... and {len(items) - limit} more")
    return "\n".join(lines)


def format_report(report: ScanReport) -> str:
    data = report.to_dict()
    lines: List[str] = [
        _heading("TrueMeasure Tag Scan POC - AEP/Launch Configuration Assessment"),
        _kv("Status", data.get("status")),
        _kv("Scan type", data.get("scan_type", "tag_scan")),
        _kv("Mode", data.get("mode")),
        _kv("Entry", data.get("entry")),
        "",
        f"  {data.get('disclaimer')}",
    ]

    if data.get("completeness"):
        c = data["completeness"]
        lines.append(_section("Completeness gate"))
        lines.append(_kv("status", c.get("status")))
        lines.append(_kv("user_message", c.get("user_message")))
        for code in c.get("reason_codes") or []:
            lines.append(f"  - reason: {code}")
        for detail in c.get("technical_details") or []:
            lines.append(f"  - detail: {detail}")

    if data.get("errors"):
        lines.append(_section("Errors"))
        for err in data["errors"]:
            lines.append(f"  ! {err}")

    prop = data.get("property_info") or {}
    if prop:
        lines.append(_section("Adobe Tags property (from deployed build)"))
        lines.append(_kv("property_name", prop.get("property_name") or "(not recovered)"))
        if prop.get("property_id"):
            lines.append(_kv("property_id", prop.get("property_id")))
        domains = prop.get("domains") or []
        if domains:
            lines.append("  domains:")
            for domain in domains:
                lines.append(f"    - {domain}")
        else:
            lines.append(_kv("domains", "(none recovered)"))
        if prop.get("company_org_id"):
            lines.append(_kv("company_org_id", prop.get("company_org_id")))
        lines.append(_kv("confidence", prop.get("confidence")))
        if prop.get("cdn_company_hint") or prop.get("cdn_property_hint"):
            lines.append(
                _kv(
                    "cdn_path_hints",
                    f"company={prop.get('cdn_company_hint') or '-'}  "
                    f"property={prop.get('cdn_property_hint') or '-'}",
                )
            )
        if prop.get("notes"):
            lines.append(f"  note: {prop['notes']}")

    lines.append(_section("Discovered containers"))
    containers = data.get("containers") or []
    if not containers:
        lines.append("  (none)")
    for idx, c in enumerate(containers, 1):
        lines.append(f"  [{idx}] {c.get('container_type')}  {c.get('url')}")
        lines.append(_kv("library_id", c.get("library_id") or "(unknown)", indent=6))
        lines.append(_kv("environment", c.get("environment") or "(default)", indent=6))
        lines.append(_kv("source", c.get("source"), indent=6))

    meta = data.get("fetch_meta") or {}
    if meta:
        lines.append(_section("Fetched primary artifact"))
        lines.append(_kv("url", meta.get("url")))
        lines.append(_kv("bytes", meta.get("bytes_length")))
        lines.append(_kv("sha256", meta.get("sha256")))
        lines.append(_kv("fetched_at", meta.get("fetched_at")))
        lines.append(_kv("from_file", meta.get("from_file")))

    if data.get("coverage_summary"):
        cov = data["coverage_summary"]
        lines.append(_section("Coverage summary"))
        for key in (
            "platform_guess",
            "container_files_checked",
            "extensions_found",
            "rules_found",
            "data_elements_found",
            "datastream_ids_found",
            "interactions_discovered",
            "interactions_eligible",
            "interactions_ambiguous",
            "interactions_unsupported",
            "xdm_event_types_found",
            "click_collection_enabled",
            "evidence_links",
            "xdr_items_mapped",
            "xdr_items_missing",
        ):
            if key in cov:
                lines.append(_kv(key, cov.get(key)))

    summary = data.get("summary") or {}
    if summary:
        lines.append(_section("Summary"))
        for key, value in summary.items():
            lines.append(_kv(key, value))

    lines.append(_interactions(data.get("interactions") or []))

    evidence = data.get("evidence") or {}
    if evidence:
        lines.append(_section("Evidence correlation (config-side)"))
        counts = evidence.get("counts") or {}
        lines.append(_kv("links", counts.get("links", 0)))
        lines.append(_kv("known_data_elements", counts.get("known_data_elements", 0)))
        lines.append(
            _kv("orphan_DE_refs", counts.get("orphan_data_element_refs", 0))
        )
        for link in (evidence.get("links") or [])[:20]:
            lines.append(
                f"  - [{link.get('kind')}] {link.get('label')} "
                f"(conf={link.get('confidence')})"
            )
        if len(evidence.get("links") or []) > 20:
            lines.append(f"  ... and {len(evidence['links']) - 20} more links")

    parse = data.get("parse") or {}
    if parse:
        lines.append(_section("Platform signals"))
        lines.append(_kv("parser_version", parse.get("parser_version")))
        lines.append(_kv("platform_guess", parse.get("platform_guess")))
        lines.append(_kv("has_satellite", parse.get("has_satellite_markers")))
        lines.append(_kv("has_alloy", parse.get("has_alloy_markers")))
        alloy = parse.get("alloy_config") or {}
        if alloy:
            lines.append(_section("Alloy / AEP Web SDK config"))
            for key in (
                "instance_name",
                "edge_config_id",
                "staging_edge_config_id",
                "development_edge_config_id",
                "edge_domain",
                "click_collection_enabled",
            ):
                if alloy.get(key) not in (None, ""):
                    lines.append(_kv(key, alloy.get(key)))

        lines.append(_findings_block("Extensions", parse.get("extensions") or []))
        lines.append(
            _findings_block(
                "Datastream / edgeConfig IDs", parse.get("datastream_ids") or []
            )
        )
        lines.append(_findings_block("Org IDs", parse.get("org_ids") or []))
        lines.append(
            _findings_block("Alloy instance names", parse.get("instance_names") or [])
        )
        lines.append(
            _findings_block(
                "Delegates (actions / DEs / triggers)", parse.get("delegates") or [], limit=50
            )
        )
        lines.append(_findings_block("Rules", parse.get("rules") or []))
        lines.append(
            _findings_block("Data elements", parse.get("data_elements") or [])
        )
        lines.append(
            _findings_block("XDM eventType literals", parse.get("event_types") or [])
        )
        lines.append(
            _findings_block(
                "Custom-code indicators (ambiguous/unsupported)",
                parse.get("custom_code_indicators") or [],
            )
        )
        lines.append(
            _findings_block("Split file references", parse.get("split_file_refs") or [])
        )

        limitations = parse.get("limitations") or []
        if limitations:
            lines.append(_section("Parser limitations"))
            for item in limitations:
                lines.append(f"  - {item}")

    notes = data.get("notes") or []
    if notes:
        lines.append(_section("Notes"))
        for note in notes:
            lines.append(f"  - {note}")

    lines.append(f"\n{_line('=')}\n")
    return "\n".join(lines)


def format_json(report: ScanReport) -> str:
    return json.dumps(report.to_dict(), indent=2, ensure_ascii=True)


def print_report(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
        sys.stdout.buffer.write((text + "\n").encode(encoding, errors="replace"))
