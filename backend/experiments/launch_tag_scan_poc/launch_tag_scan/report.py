"""Terminal / JSON reporting for Adobe Launch Tag Scan."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List

from .service import ScanReport

WIDTH = 72


def _line(char: str = "-") -> str:
    return char * WIDTH


def _heading(title: str) -> str:
    bar = _line("=")
    return f"\n{bar}\n  {title}\n{bar}"


def _section(title: str) -> str:
    bar = _line("-")
    return f"\n{bar}\n  {title}\n{bar}"


def _kv(key: str, value: Any, indent: int = 2) -> str:
    return f"{' ' * indent}{key:<24} {value}"


def _findings(title: str, items: List[Dict[str, Any]], *, limit: int = 40) -> str:
    lines = [_section(title)]
    if not items:
        lines.append("  (none recovered)")
        return "\n".join(lines)
    shown = items[:limit]
    for item in shown:
        conf = item.get("confidence", "?")
        value = item.get("value", "")
        notes = item.get("notes") or ""
        lines.append(f"  - [{conf:6}] {value}")
        if notes:
            lines.append(f"             note: {notes}")
    if len(items) > limit:
        lines.append(f"  ... and {len(items) - limit} more")
    return "\n".join(lines)


def _interactions(items: List[Dict[str, Any]], *, limit: int = 40) -> str:
    lines = [_section("Configured interactions (from Launch rules)")]
    if not items:
        lines.append("  (none recovered)")
        lines.append(
            "  note: Tag Scan interactions = rule events/actions in the container, "
            "not CDP page clicks."
        )
        return "\n".join(lines)
    for item in items[:limit]:
        disp = item.get("disposition", "?")
        subtype = item.get("subtype", "?")
        name = item.get("rule_name", "")
        actions = item.get("action_count", 0)
        evid = len(item.get("evidence_ids") or [])
        lines.append(
            f"  - [{disp:11}] {subtype:<16} {name}  "
            f"(actions={actions}, evidence_links={evid})"
        )
        event_key = item.get("event_key") or ""
        delegate = item.get("event_delegate") or item.get("event_module") or ""
        if event_key or delegate:
            lines.append(f"               event: {event_key or delegate}")
        refs = item.get("data_element_refs") or []
        if refs:
            lines.append(f"               DE refs: {', '.join(f'%{r}%' for r in refs[:6])}")
        if item.get("reason_code"):
            lines.append(f"               reason: {item['reason_code']}")
    if len(items) > limit:
        lines.append(f"  ... and {len(items) - limit} more")
    return "\n".join(lines)


def format_report(report: ScanReport) -> str:
    data = report.to_dict()
    lines: List[str] = [
        _heading("Adobe Launch Tag Scan POC - Configuration Assessment"),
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
            lines.append(f"  ! [{err.get('type')}] {err.get('message')}")
            if err.get("hint"):
                lines.append(f"    hint: {err['hint']}")

    if data.get("validation"):
        v = data["validation"]
        lines.append(_section("Launch validation"))
        lines.append(_kv("is_launch", v.get("is_launch")))
        lines.append(_kv("is_dtm", v.get("is_dtm")))
        lines.append(_kv("confidence", v.get("confidence")))
        for signal in v.get("signals") or []:
            lines.append(f"  - signal: {signal}")
        for warning in v.get("warnings") or []:
            lines.append(f"  - warning: {warning}")

    if data.get("environment"):
        e = data["environment"]
        lines.append(_section("Deployed environment"))
        lines.append(_kv("label", e.get("label")))
        lines.append(_kv("token", e.get("token") or "(none - default archive)"))
        lines.append(_kv("confidence", e.get("confidence")))
        lines.append(_kv("source", e.get("source")))
        if e.get("notes"):
            lines.append(_kv("notes", e.get("notes")))

    if data.get("library"):
        lib = data["library"]
        lines.append(_section("Launch library details"))
        lines.append(_kv("container_type", lib.get("container_type")))
        lines.append(_kv("archive_name", lib.get("archive_name")))
        lines.append(_kv("library_id", lib.get("library_id")))
        lines.append(_kv("url", lib.get("url")))
        lines.append(_kv("bytes", lib.get("bytes")))
        lines.append(_kv("sha256", lib.get("sha256")))
        meta = lib.get("build_metadata") or {}
        if meta:
            lines.append("  build_metadata:")
            for key, value in meta.items():
                lines.append(f"    - {key}: {value}")
        else:
            lines.append("  build_metadata:        (not recovered)")

    if data.get("property_info"):
        p = data["property_info"]
        lines.append(_section("Adobe Tags property (from deployed build)"))
        lines.append(_kv("property_name", p.get("property_name") or "(not recovered)"))
        if p.get("property_id"):
            lines.append(_kv("property_id", p.get("property_id")))
        domains = p.get("domains") or []
        if domains:
            lines.append("  domains:")
            for domain in domains:
                lines.append(f"    - {domain}")
        else:
            lines.append(_kv("domains", "(none recovered)"))
        if p.get("company_org_id"):
            lines.append(_kv("company_org_id", p.get("company_org_id")))
        lines.append(_kv("confidence", p.get("confidence") or "(n/a)"))
        if p.get("company_or_org_hint") or p.get("property_hint"):
            lines.append(
                _kv(
                    "cdn_path_hints",
                    f"company={p.get('company_or_org_hint') or '-'}  "
                    f"property={p.get('property_hint') or '-'}",
                )
            )
        lines.append(_kv("cdn_host", p.get("cdn_host") or "(n/a)"))
        if p.get("notes"):
            lines.append(f"  note: {p['notes']}")

    if data.get("containers"):
        lines.append(_section("Discovered container URLs"))
        for idx, c in enumerate(data["containers"], 1):
            lines.append(f"  [{idx}] {c.get('container_type')}  {c.get('url')}")
            lines.append(_kv("library_id", c.get("library_id"), indent=6))
            lines.append(
                _kv("env_token", c.get("environment_token") or "(default)", indent=6)
            )
            lines.append(_kv("source", c.get("source"), indent=6))

    if data.get("fetch_meta"):
        m = data["fetch_meta"]
        lines.append(_section("Fetch metadata"))
        lines.append(_kv("fetched_at", m.get("fetched_at")))
        lines.append(_kv("content_type", m.get("content_type")))
        lines.append(_kv("status_code", m.get("status_code")))
        lines.append(_kv("from_file", m.get("from_file")))

    if data.get("coverage_summary"):
        cov = data["coverage_summary"]
        lines.append(_section("Coverage summary"))
        for key in (
            "container_files_checked",
            "extensions_found",
            "rules_found",
            "data_elements_found",
            "interactions_discovered",
            "interactions_eligible",
            "interactions_ambiguous",
            "interactions_unsupported",
            "events_collected",
            "actions_collected",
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
        lines.append(_kv("links", counts.get("links", len(evidence.get("links") or []))))
        lines.append(
            _kv("known_data_elements", counts.get("known_data_elements", 0))
        )
        orphans = evidence.get("orphan_data_element_refs") or []
        lines.append(_kv("orphan_DE_refs", len(orphans)))
        for link in (evidence.get("links") or [])[:20]:
            lines.append(
                f"  - [{link.get('kind')}] {link.get('label')} "
                f"(conf={link.get('confidence')})"
            )
        if len(evidence.get("links") or []) > 20:
            lines.append(f"  ... and {len(evidence['links']) - 20} more links")

    parse = data.get("parse") or {}
    if parse:
        lines.append(_findings("Extensions", parse.get("extensions") or []))
        lines.append(
            _findings(
                "Delegates (events / conditions / actions / DEs)",
                parse.get("delegates") or [],
                limit=50,
            )
        )
        lines.append(_findings("Rules (recovered names)", parse.get("rules") or []))
        lines.append(
            _findings(
                "Data elements (recovered names)", parse.get("data_elements") or []
            )
        )
        lines.append(
            _findings(
                "Environments mentioned in build",
                parse.get("environment_names_in_build") or [],
            )
        )
        lines.append(
            _findings("Event types / keys", parse.get("event_types") or [])
        )
        lines.append(
            _findings(
                "Report suite candidates", parse.get("report_suite_candidates") or []
            )
        )
        lines.append(_findings("Org IDs", parse.get("org_ids") or []))
        lines.append(
            _findings(
                "Custom-code indicators", parse.get("custom_code_indicators") or []
            )
        )

        limitations = parse.get("limitations") or []
        if limitations:
            lines.append(_section("Parser limitations"))
            for item in limitations:
                lines.append(f"  - {item}")

    if data.get("notes"):
        lines.append(_section("Notes"))
        for note in data["notes"]:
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
