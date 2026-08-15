"""Terminal / JSON reporting for GTM Tag Scan."""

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
    for item in items[:limit]:
        conf = item.get("confidence", "?")
        value = item.get("value", item.get("label", ""))
        notes = item.get("notes") or ""
        lines.append(f"  - [{conf:6}] {value}")
        if notes:
            lines.append(f"             note: {notes}")
    if len(items) > limit:
        lines.append(f"  ... and {len(items) - limit} more")
    return "\n".join(lines)


def _interactions(items: List[Dict[str, Any]], *, limit: int = 40) -> str:
    lines = [_section("Configured interactions (from GTM firing rules)")]
    if not items:
        lines.append("  (none recovered)")
        lines.append(
            "  note: Tag Scan interactions = trigger/tag wiring in gtm.js, "
            "not CDP page clicks."
        )
        return "\n".join(lines)
    for item in items[:limit]:
        disp = item.get("disposition", "?")
        subtype = item.get("subtype", "?")
        trigger = item.get("trigger_event", "")
        tags = item.get("tag_labels") or []
        evid = len(item.get("evidence_ids") or [])
        lines.append(
            f"  - [{disp:11}] {subtype:<20} trigger={trigger or '(builtin)'}  "
            f"tags={len(tags)}, evidence_links={evid}"
        )
        if tags:
            lines.append(f"               fires: {', '.join(tags[:4])}")
        if item.get("reason_code"):
            lines.append(f"               reason: {item['reason_code']}")
    if len(items) > limit:
        lines.append(f"  ... and {len(items) - limit} more")
    return "\n".join(lines)


def format_report(report: ScanReport) -> str:
    data = report.to_dict()
    lines: List[str] = [
        _heading("Google Tag Manager Tag Scan POC - Configuration Assessment"),
        _kv("Status", data.get("status")),
        _kv("Platform", data.get("platform", "gtm")),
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

    if data.get("errors"):
        lines.append(_section("Errors"))
        for err in data["errors"]:
            lines.append(f"  ! [{err.get('type')}] {err.get('message')}")
            if err.get("hint"):
                lines.append(f"    hint: {err['hint']}")

    if data.get("validation"):
        v = data["validation"]
        lines.append(_section("GTM validation"))
        lines.append(_kv("is_gtm", v.get("is_gtm")))
        lines.append(_kv("confidence", v.get("confidence")))
        for signal in v.get("signals") or []:
            lines.append(f"  - signal: {signal}")
        for warning in v.get("warnings") or []:
            lines.append(f"  - warning: {warning}")

    if data.get("container_info"):
        info = data["container_info"]
        lines.append(_section("GTM container (from deployed gtm.js)"))
        lines.append(_kv("container_id", info.get("container_id") or "(not recovered)"))
        lines.append(_kv("container_version", info.get("container_version") or "(n/a)"))
        mids = info.get("measurement_ids") or []
        if mids:
            lines.append("  measurement_ids:")
            for mid in mids:
                lines.append(f"    - {mid}")
        else:
            lines.append(_kv("measurement_ids", "(none recovered)"))
        lines.append(_kv("data_layer_name", info.get("data_layer_name")))
        lines.append(_kv("confidence", info.get("confidence")))
        if info.get("notes"):
            lines.append(f"  note: {info['notes']}")

    if data.get("containers"):
        lines.append(_section("Discovered container URLs"))
        for idx, c in enumerate(data["containers"], 1):
            lines.append(f"  [{idx}] {c.get('container_id')}  {c.get('url')}")
            lines.append(_kv("source", c.get("source"), indent=6))

    if data.get("fetch_meta"):
        m = data["fetch_meta"]
        lines.append(_section("Fetch metadata"))
        lines.append(_kv("fetched_at", m.get("fetched_at")))
        lines.append(_kv("bytes", m.get("bytes_length")))
        lines.append(_kv("sha256", m.get("sha256")))

    if data.get("coverage_summary"):
        cov = data["coverage_summary"]
        lines.append(_section("Coverage summary"))
        for key in (
            "container_files_checked",
            "macros_found",
            "tags_found",
            "predicates_found",
            "firing_rules_found",
            "tag_types_found",
            "interactions_discovered",
            "interactions_eligible",
            "interactions_ambiguous",
            "interactions_unsupported",
            "events_collected",
            "evidence_links",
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

    parse = data.get("parse") or {}
    if parse:
        lines.append(_findings("Tag types", parse.get("tag_types") or []))
        lines.append(_findings("Event names", parse.get("event_names") or []))
        tags = parse.get("tags") or []
        if tags:
            lines.append(_section("Tags (recovered)"))
            for tag in tags[:25]:
                lines.append(
                    f"  - [{tag.get('disposition', '?'):11}] "
                    f"{tag.get('label', '')} (id={tag.get('tag_id')})"
                )
            if len(tags) > 25:
                lines.append(f"  ... and {len(tags) - 25} more")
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
