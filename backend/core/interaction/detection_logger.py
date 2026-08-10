"""Per-run interaction-detection (crawl) logs.

Folder layout (under ``logs/main/``):

* ``adobe_crawl/`` — Adobe Launch / Analytics audits
* ``gtm_crawl/`` — GTM / GA4 audits
* ``aep_crawl/`` — AEP Web SDK audits

Enabled only when **both** ``ENABLE_LOGS=true`` and ``INTERACTION_LOG=true``
(or ``1`` / ``yes``). When disabled, no files are created and all logging
calls are no-ops. Default for both flags is false.

Two files per audit run, sharing one filename stem:

1. Summary  — <YYYY-MM-DD_HH-MM-SS>_<audit_type>_<short-session>.txt
   30-line overview: when, which platform (AEP Web SDK / Adobe Launch / GTM),
   what each page did stage-by-stage, final results.

2. Detail   — <same stem>_details.txt   (created lazily on first detail event)
   The diagnosis file: every interaction attempt (which element, what action,
   outcome, duration, which tracking call fired), browser console errors and
   page errors, and what discovery/probes found vs. actually exercised —
   enough to judge from the log alone whether detection worked, missed
   something, or misbehaved.

Every public function/method here swallows its own errors: a logging
problem must never break a live audit.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.interaction.metadata_log import (
    format_metadata_log_lines,
    metadata_one_liner,
)
from monitoring.logging_config import (
    get_crawl_logs_dir,
    is_detail_file_logging_enabled,
    is_interaction_log_enabled,
)

logger = logging.getLogger(__name__)

_RULE = "=" * 78
_PAGE_RULE = "-" * 78

# Console noise control for the detail file.
_CONSOLE_MAX_LINES = 400          # hard cap per run
_CONSOLE_MAX_REPEATS = 3          # identical messages logged at most this many times

PLATFORM_LABELS = {
    "aep_websdk": "AEP Web SDK",
    "gtm": "GTM / GA4",
    "launch": "Adobe Launch / Analytics",
    "adobe_launch": "Adobe Launch / Analytics",
}


def platform_label(audit_type) -> str:
    """Friendly platform name for an audit_type key (falls back to the raw key)."""
    key = str(audit_type or "launch").strip().lower()
    return PLATFORM_LABELS.get(key, key or "unknown")


def _short_session_id(audit_session_id) -> str:
    sid = str(audit_session_id or "").strip()
    if sid.startswith("audit_"):
        sid = sid[len("audit_"):]
    sid = re.sub(r"[^A-Za-z0-9-]", "", sid)
    return sid[:8] or "run"


def _squash(text, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def _meta_dict(row: Dict[str, Any]) -> Dict[str, Any]:
    meta = row.get("element_metadata")
    return meta if isinstance(meta, dict) else {}


def _interaction_label(row: Dict[str, Any]) -> str:
    meta = _meta_dict(row)
    element = row.get("element") if isinstance(row.get("element"), dict) else {}
    return str(
        meta.get("control_label")
        or row.get("title")
        or element.get("text")
        or element.get("aria_label")
        or row.get("scenario_title")
        or row.get("interaction_filter_key")
        or "unknown"
    ).strip()


def _interaction_selector(row: Dict[str, Any]) -> str:
    meta = _meta_dict(row)
    locator = row.get("locator") if isinstance(row.get("locator"), dict) else {}
    element = row.get("element") if isinstance(row.get("element"), dict) else {}
    return str(
        meta.get("selector")
        or locator.get("selector")
        or element.get("selector")
        or ""
    ).strip()


def _filter_key(row: Dict[str, Any]) -> str:
    meta = _meta_dict(row)
    return str(
        row.get("interaction_filter_key")
        or meta.get("final_interaction_filter_key")
        or meta.get("runtime_interaction_filter_key")
        or meta.get("detected_interaction_filter_key")
        or ""
    ).strip().lower()


def _mapping_fields(row: Dict[str, Any]) -> Tuple[str, str, str]:
    """Return (discovered_or_catalog_key, final_supported_key, source)."""
    meta = _meta_dict(row)
    catalog = str(
        meta.get("detected_interaction_filter_key")
        or row.get("interaction_filter_key")
        or ""
    ).strip().lower()
    final = str(
        meta.get("final_interaction_filter_key")
        or meta.get("runtime_interaction_filter_key")
        or row.get("interaction_filter_key")
        or catalog
    ).strip().lower()
    source = str(meta.get("classification_source") or "").strip()
    if not source:
        signals = row.get("classification_signals")
        if isinstance(signals, dict):
            source = str(signals.get("rule") or "").strip()
    if not source:
        source = str(row.get("discovery_source") or "catalog").strip() or "catalog"
    return catalog or final, final or catalog, source


def _beacon_status(scenario: Dict[str, Any]) -> Tuple[str, str]:
    """Return (YES|NO|N/A, reason)."""
    window = scenario.get("evidence_window")
    if isinstance(window, dict) and window:
        matched = bool(window.get("matched"))
        reason = str(
            window.get("observed_reason")
            if matched
            else window.get("not_observed_reason")
            or ""
        ).strip()
        return ("YES" if matched else "NO"), reason
    evidence = scenario.get("evidence")
    if isinstance(evidence, list) and any(str(x or "").strip() for x in evidence):
        return "YES", "evidence_present"
    status = str(scenario.get("status") or "").upper()
    if status == "PASS":
        return "YES", "status_pass"
    if status == "INFO":
        return "N/A", "not_exercised"
    return "NO", str(scenario.get("gap_code") or scenario.get("blocked_reason") or "no_beacon")


def _outcome_bucket(scenario: Dict[str, Any]) -> Tuple[str, str]:
    """Return (MAPPED|SKIPPED|FAILED|WARNED, reason)."""
    status = str(scenario.get("status") or "").upper()
    details = _squash(scenario.get("ui_details") or scenario.get("details") or "", 220)
    gap = str(scenario.get("gap_code") or "").strip()
    blocked = str(scenario.get("blocked_reason") or "").strip()
    reason_parts = [p for p in (gap, blocked, details) if p]
    reason = " | ".join(reason_parts) if reason_parts else "n/a"
    if status == "PASS":
        return "MAPPED", reason if gap or blocked else "ok"
    if status == "INFO":
        return "SKIPPED", reason
    if status == "WARN":
        return "WARNED", reason
    if status in {"FAIL", "ERROR"}:
        return "FAILED", reason
    return status or "UNKNOWN", reason


def _platform_from_row(row: Dict[str, Any], fallback: str = "") -> str:
    meta = _meta_dict(row)
    return str(
        row.get("platform")
        or row.get("platform_id")
        or meta.get("platform")
        or meta.get("platform_id")
        or fallback
        or ""
    ).strip().lower()


def _append_metadata_block(
    lines: List[str],
    row: Dict[str, Any],
    *,
    stamp: str,
    platform: str = "",
) -> None:
    """Append a consistent METADATA block beside one interaction."""
    try:
        plat = _platform_from_row(row, platform)
        payload = dict(row)
        meta = payload.get("element_metadata")
        if isinstance(meta, dict):
            meta = dict(meta)
            if plat:
                meta.setdefault("platform", plat)
                meta.setdefault("platform_id", plat)
            payload["element_metadata"] = meta
        elif plat:
            payload["element_metadata"] = {"platform": plat, "platform_id": plat}
        lines.extend(
            format_metadata_log_lines(
                payload,
                stamp=stamp,
                indent="            ",
                platform=plat,
                include_header=True,
            )
        )
    except Exception:
        lines.append(f"[{stamp}]             --- METADATA --- (unavailable)")


def build_page_interaction_rollup_lines(
    url: Optional[str],
    *,
    inventory: Optional[list] = None,
    scenarios: Optional[list] = None,
    stamp: Optional[str] = None,
    platform: str = "",
) -> Tuple[list, list]:
    """Build (summary_lines, detail_lines) for one URL's interaction rollup."""
    ts = stamp or datetime.now().strftime("%H:%M:%S")
    inv = [i for i in (inventory or []) if isinstance(i, dict)]
    scens = [s for s in (scenarios or []) if isinstance(s, dict)]
    page = str(url or "").strip() or "?"
    plat = str(platform or "").strip().lower()

    mapped = skipped = failed = warned = 0
    for s in scens:
        bucket, _ = _outcome_bucket(s)
        if bucket == "MAPPED":
            mapped += 1
        elif bucket == "SKIPPED":
            skipped += 1
        elif bucket == "FAILED":
            failed += 1
        elif bucket == "WARNED":
            warned += 1

    beacon_yes = 0
    beacon_no = 0
    for s in scens:
        flag, _ = _beacon_status(s)
        if flag == "YES":
            beacon_yes += 1
        elif flag == "NO":
            beacon_no += 1

    header = [
        "",
        f"[{ts}] INTERACTION ROLLUP | {page}",
        f"[{ts}]   discovered={len(inv)}  ui_scenarios={len(scens)}  "
        f"mapped_ok={mapped}  skipped={skipped}  failed={failed}  warned={warned}  "
        f"beacon_yes={beacon_yes}  beacon_no={beacon_no}",
        f"[{ts}]   collectors: DOM+Event+Tracking+Network "
        f"(detail sections EVENT_TIMELINE / TRACKING_CALLS / NETWORK_BEACONS when present)",
        f"[{ts}]   metadata: canonical block beside each discovered + scored interaction "
        f"(key/category/platform/label/tag/selector/href)",
    ]
    if plat:
        header.insert(2, f"[{ts}]   platform={plat}")

    # --- discovered (detail) ---
    detail: list = list(header)
    detail.append(f"[{ts}]   --- DISCOVERED INTERACTIONS ({len(inv)}) ---")
    if not inv:
        detail.append(f"[{ts}]     (none — catalog keys may be scenario-only, e.g. page_load)")
    else:
        for idx, item in enumerate(inv, start=1):
            key = _filter_key(item)
            label = _interaction_label(item)
            selector = _interaction_selector(item)
            source = str(item.get("discovery_source") or "cdp").strip()
            line = (
                f"[{ts}]     {idx}. [{key or '?'}] \"{_squash(label, 80)}\" "
                f"source={source}"
            )
            if selector:
                line += f" selector={_squash(selector, 120)}"
            limitations = item.get("limitations") or []
            if limitations:
                line += f" limits={','.join(str(x) for x in limitations)}"
            detail.append(line)
            _append_metadata_block(detail, item, stamp=ts, platform=plat)

    # --- mapping ---
    detail.append(f"[{ts}]   --- MAPPING TO SUPPORTED INTERACTIONS ---")
    mapping_rows: list = []
    if inv:
        for item in inv:
            catalog, final, source = _mapping_fields(item)
            label = _interaction_label(item)
            if catalog and final and catalog != final:
                verdict = f"REMAPPED {catalog} -> {final}"
            elif final:
                verdict = f"MAPPED -> {final}"
            else:
                verdict = "UNMAPPED"
            mapping_rows.append((label, catalog, final, source, verdict))
            detail.append(
                f"[{ts}]     \"{_squash(label, 80)}\" "
                f"discovered_as={catalog or '?'} supported={final or '?'} "
                f"({verdict}; via {source})"
            )
    # Scenario-only keys (e.g. page_load) not in inventory
    inv_keys = {_filter_key(i) for i in inv}
    for s in scens:
        key = _filter_key(s)
        if key and key not in inv_keys:
            catalog, final, source = _mapping_fields(s)
            label = _interaction_label(s)
            verdict = "MAPPED -> " + (final or key) if final or key else "UNMAPPED"
            mapping_rows.append((label, catalog or key, final or key, source, verdict))
            detail.append(
                f"[{ts}]     \"{_squash(label, 80)}\" "
                f"discovered_as={catalog or key or '?'} supported={final or key or '?'} "
                f"({verdict}; via {source}; scenario-only)"
            )
    if not mapping_rows:
        detail.append(f"[{ts}]     (no mapping rows)")

    # --- beacon + outcome ---
    detail.append(f"[{ts}]   --- BEACON + OUTCOME (per interaction) ---")
    if not scens:
        detail.append(f"[{ts}]     (no scenarios)")
    for s in scens:
        key = _filter_key(s)
        label = _interaction_label(s)
        bucket, reason = _outcome_bucket(s)
        beacon, beacon_reason = _beacon_status(s)
        status = str(s.get("status") or "?").upper()
        detail.append(
            f"[{ts}]     [{bucket}] status={status} key={key or '?'} "
            f"\"{_squash(label, 70)}\" beacon={beacon}"
            + (f" ({_squash(beacon_reason, 120)})" if beacon_reason else "")
        )
        detail.append(f"[{ts}]             reason: {_squash(reason, 300)}")
        _append_metadata_block(detail, s, stamp=ts, platform=plat)
        try:
            from core.audit.collectors.evidence_correlate import (
                correlate_from_evidence_window,
                format_correlation_log_lines,
            )

            window = s.get("evidence_window") if isinstance(s.get("evidence_window"), dict) else {}
            corr = s.get("collector_correlation")
            if not isinstance(corr, dict) or not corr:
                corr = correlate_from_evidence_window(window, filter_key=key)
            # Only emit sections when at least one collector reported data or hints.
            layers = (corr or {}).get("layers") if isinstance(corr, dict) else {}
            has_signal = False
            if isinstance(layers, dict):
                for layer in layers.values():
                    if isinstance(layer, dict) and (
                        layer.get("present") or layer.get("matched") or layer.get("miss_reason")
                    ):
                        has_signal = True
                        break
            if has_signal or (isinstance(corr, dict) and corr.get("hints")):
                detail.extend(
                    format_correlation_log_lines(corr, stamp=ts, indent="            ")
                )
        except Exception:
            pass

    # --- UI list (both files) ---
    ui_block = [f"[{ts}]   --- UI INTERACTIONS (sent to / displayed in UI) ---"]
    if not scens:
        ui_block.append(f"[{ts}]     (none)")
    else:
        for idx, s in enumerate(scens, start=1):
            key = _filter_key(s)
            title = _squash(s.get("scenario_title") or _interaction_label(s), 100)
            status = str(s.get("status") or "?").upper()
            status_label = str(s.get("status_label") or status).strip()
            bucket, _ = _outcome_bucket(s)
            beacon, _ = _beacon_status(s)
            sid = str(s.get("scenario_id") or "").strip()
            ui_block.append(
                f"[{ts}]     {idx}. [{status_label}/{bucket}] {key or '?'} | {title} "
                f"| beacon={beacon}"
                + (f" | id={sid}" if sid else "")
            )
            try:
                ui_block.append(
                    f"[{ts}]        meta: "
                    f"{metadata_one_liner(s, platform=_platform_from_row(s, plat))}"
                )
            except Exception:
                pass
    detail.extend(ui_block)

    summary = list(header)
    summary.append(
        f"[{ts}]   outcomes: MAPPED={mapped} SKIPPED={skipped} "
        f"FAILED={failed} WARNED={warned}"
    )
    summary.extend(ui_block)
    return summary, detail


class InteractionDetectionRunLogger:
    """Appends run/page/stage/interaction events to the per-run log files."""

    def __init__(
        self,
        audit_session_id,
        audit_type,
        *,
        project_id: Optional[int] = None,
        initial_url: Optional[str] = None,
        base_dir=None,
    ) -> None:
        self.audit_session_id = str(audit_session_id or "")
        self.audit_type = str(audit_type or "launch").strip().lower()
        self.platform = platform_label(self.audit_type)
        self.project_id = project_id
        self.start_time = datetime.now()
        self._lock = threading.Lock()
        self._disabled = False
        self._detail_disabled = False
        self._detail_started = False
        self._console_lines = 0
        self._console_capped = False
        self._console_seen: Dict[str, int] = {}
        self._stage_started: Dict[Tuple[str, str], datetime] = {}
        self.file_path: Optional[Path] = None
        self.detail_path: Optional[Path] = None
        if not is_detail_file_logging_enabled():
            self._disabled = True
            return
        try:
            root = get_crawl_logs_dir(self.audit_type, base_dir=base_dir)
            stamp = self.start_time.strftime("%Y-%m-%d_%H-%M-%S")
            stem = f"{stamp}_{self.audit_type}_{_short_session_id(self.audit_session_id)}"
            self.file_path = root / f"{stem}.txt"
            self.detail_path = root / f"{stem}_details.txt"
            header = [
                _RULE,
                "INTERACTION DETECTION RUN",
                f"Started   : {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}",
                f"Platform  : {self.platform} (audit_type={self.audit_type})",
                f"Session   : {self.audit_session_id}",
            ]
            if project_id is not None:
                header.append(f"Project   : {project_id}")
            if initial_url:
                header.append(f"Start URL : {initial_url}")
            header.append(f"Detail    : {self.detail_path.name}")
            header.append(_RULE)
            self._append(header)
        except Exception as exc:
            self._disabled = True
            logger.warning("Interaction-detection run log unavailable: %s", exc)

    # -- low-level ---------------------------------------------------------

    def _append(self, lines) -> None:
        if self._disabled or self.file_path is None:
            return
        try:
            with self._lock:
                with open(self.file_path, "a", encoding="utf-8") as fh:
                    for line in lines:
                        fh.write(f"{line}\n")
        except Exception as exc:
            self._disabled = True
            logger.warning("Interaction-detection run log write failed: %s", exc)

    def _append_detail(self, lines) -> None:
        """Append to the detail file, writing its header on first use."""
        if self._disabled or self._detail_disabled or self.detail_path is None:
            return
        try:
            with self._lock:
                with open(self.detail_path, "a", encoding="utf-8") as fh:
                    if not self._detail_started:
                        self._detail_started = True
                        for line in (
                            _RULE,
                            "INTERACTION DETAIL LOG",
                            f"Run       : {self.file_path.name if self.file_path else '?'}",
                            f"Platform  : {self.platform} (audit_type={self.audit_type})",
                            f"Session   : {self.audit_session_id}",
                            "Contents  : interaction attempts (ATTEMPT), browser console"
                            " (CONSOLE), discovery/probe coverage (DISCOVERY/PROBE),"
                            " stage timeline",
                            _RULE,
                        ):
                            fh.write(f"{line}\n")
                    for line in lines:
                        fh.write(f"{line}\n")
        except Exception as exc:
            self._detail_disabled = True
            logger.warning("Interaction-detection detail log write failed: %s", exc)

    @staticmethod
    def _stamp() -> str:
        return datetime.now().strftime("%H:%M:%S")

    # -- run/page/stage events (summary file, mirrored into detail) --------

    def line(self, message: str) -> None:
        """Free-form single line (cancellations, notes) in both files."""
        try:
            out = f"[{self._stamp()}] {message}"
            self._append([out])
            self._append_detail([out])
        except Exception:
            pass

    def detail_line(self, message: str) -> None:
        """Free-form single line in the detail file only."""
        try:
            self._append_detail([f"[{self._stamp()}] {message}"])
        except Exception:
            pass

    def url_start(
        self,
        url: str,
        *,
        url_index: Optional[int] = None,
        total_urls: Optional[int] = None,
        engine_label: Optional[str] = None,
    ) -> None:
        """Open a page section: which URL is being audited and by which engine."""
        try:
            pos = (
                f"Page {url_index}/{total_urls}: "
                if url_index and total_urls
                else "Page: "
            )
            lines = ["", _PAGE_RULE, f"[{self._stamp()}] {pos}{url}"]
            if engine_label:
                lines.append(f"[{self._stamp()}] Engine: {engine_label}")
            lines.append(_PAGE_RULE)
            self._append(lines)
            self._append_detail(lines)
        except Exception:
            pass

    def stage(
        self,
        url: Optional[str],
        stage: str,
        status: str,
        *,
        interaction_count: Optional[int] = None,
        skip_reason: Optional[str] = None,
    ) -> None:
        """One line per pipeline stage event (started / skipped / completed / failed).

        Duration is added automatically when the matching "started" event was seen.
        """
        try:
            status_l = str(status).lower()
            key = (str(url or ""), str(stage))
            duration_txt = ""
            if status_l == "started":
                self._stage_started[key] = datetime.now()
            elif status_l in ("completed", "failed"):
                t0 = self._stage_started.pop(key, None)
                if t0 is not None:
                    duration_txt = (
                        f" in {(datetime.now() - t0).total_seconds():.1f}s"
                    )
            parts = [f"[{self._stamp()}]   {stage}: {str(status).upper()}{duration_txt}"]
            if interaction_count is not None:
                parts.append(f"({interaction_count} interaction(s) found)")
            if skip_reason and status_l == "skipped":
                parts.append(f"(reason: {skip_reason})")
            if url:
                parts.append(f"| {url}")
            out = " ".join(parts)
            self._append([out])
            self._append_detail([out])
        except Exception:
            pass

    def url_result(
        self,
        url: str,
        *,
        url_index: Optional[int] = None,
        total_urls: Optional[int] = None,
        overall_status: Optional[str] = None,
        health_score: Optional[int] = None,
        passed: Optional[int] = None,
        failed: Optional[int] = None,
        warning: Optional[int] = None,
        total_scenarios: Optional[int] = None,
        error: Optional[str] = None,
    ) -> None:
        """Close a page section with its scenario results (or its failure)."""
        try:
            pos = (
                f"Page {url_index}/{total_urls}"
                if url_index and total_urls
                else "Page"
            )
            if error:
                out = f"[{self._stamp()}] {pos} result: FAIL - could not analyze ({error}) | {url}"
                self._append([out])
                self._append_detail([out])
                return
            parts = [f"[{self._stamp()}] {pos} result: {overall_status or 'UNKNOWN'}"]
            if health_score is not None:
                parts.append(f"- health {health_score}%")
            if total_scenarios is not None:
                parts.append(
                    f"| {passed or 0} PASS / {failed or 0} FAIL / {warning or 0} WARN"
                    f" ({total_scenarios} scenarios)"
                )
            parts.append(f"| {url}")
            out = " ".join(parts)
            self._append([out])
            self._append_detail([out])
        except Exception:
            pass

    # -- diagnosis events (detail file only) --------------------------------

    def interaction_attempt(
        self,
        *,
        url: Optional[str] = None,
        stage: Optional[str] = None,
        action: str = "click",
        label: Optional[str] = None,
        index: Optional[int] = None,
        outcome: str = "ok",
        duration_s: Optional[float] = None,
        selector: Optional[str] = None,
        tracking: Optional[str] = None,
        note: Optional[str] = None,
        interaction_type: Optional[str] = None,
    ) -> None:
        """Record one attempted interaction: element, action, outcome, tracking evidence.

        ``interaction_type`` is the scope/filter key (e.g. card_click, text_link,
        click_phone) so detail logs show which diagnosis subtype was exercised.
        """
        try:
            head = f"[{self._stamp()}] ATTEMPT {stage or '?'}"
            if index is not None:
                head += f" #{index}"
            itype = str(interaction_type or "").strip()
            if itype:
                head += f" [{itype}]"
            head += f" {action} \"{_squash(label, 80) or '<element>'}\" -> {str(outcome).upper()}"
            if duration_s is not None:
                head += f" in {float(duration_s):.1f}s"
            if url:
                head += f" | {url}"
            lines = [head]
            if selector:
                lines.append(f"             selector: {_squash(selector, 200)}")
            if note:
                lines.append(f"             note: {_squash(note, 300)}")
            lines.append(f"             tracking: {_squash(tracking, 300) if tracking else 'NONE'}")
            self._append_detail(lines)
        except Exception:
            pass

    def console_event(self, url: Optional[str], level: str, text) -> None:
        """Record a browser console message / page error (deduped and capped)."""
        try:
            if self._console_capped:
                return
            if self._console_lines >= _CONSOLE_MAX_LINES:
                self._console_capped = True
                self._append_detail(
                    [f"[{self._stamp()}] CONSOLE cap reached ({_CONSOLE_MAX_LINES} lines) - further messages suppressed"]
                )
                return
            text_t = _squash(text, 300)
            if not text_t:
                return
            key = f"{str(level).lower()}:{text_t}"
            seen = self._console_seen.get(key, 0) + 1
            if len(self._console_seen) < 1000:
                self._console_seen[key] = seen
            if seen > _CONSOLE_MAX_REPEATS:
                return
            suffix = (
                " (further repeats suppressed)" if seen == _CONSOLE_MAX_REPEATS else ""
            )
            self._console_lines += 1
            self._append_detail(
                [f"[{self._stamp()}] CONSOLE {str(level).upper()}: {text_t}{suffix} | {url or ''}"]
            )
        except Exception:
            pass

    def detection_event(self, payload: Dict[str, Any], *, url: Optional[str] = None) -> None:
        """Record a structured crawl event (discovery / probe coverage) in the detail file.

        Understands the interaction-crawl payload shapes emitted through the
        audit logger (scope_plan / collector_run / discovery_summary /
        probe_crawl); unknown events are logged generically.
        """
        try:
            if not isinstance(payload, dict):
                return
            event = str(payload.get("event") or "")
            page_url = url or payload.get("url") or ""
            ts = self._stamp()
            if event == "scope_plan":
                if payload.get("scoped"):
                    keys = ", ".join(str(k) for k in (payload.get("interaction_scope") or []))
                    self._append_detail(
                        [f"[{ts}] SCOPE: scoped audit - only [{keys}] | {page_url}"]
                    )
                else:
                    self._append_detail(
                        [f"[{ts}] SCOPE: full audit (all interaction types) | {page_url}"]
                    )
            elif event == "collector_run":
                self._append_detail(
                    [
                        f"[{ts}] DISCOVERY collector {payload.get('collector')}: "
                        f"{payload.get('candidate_count')} candidate(s) | {page_url}"
                    ]
                )
            elif event == "discovery_summary":
                by_subtype = payload.get("by_subtype") or []
                counts = ", ".join(
                    f"{row.get('subtype_key') or 'unclassified'}={row.get('count')}"
                    for row in by_subtype
                    if isinstance(row, dict)
                )
                self._append_detail(
                    [
                        f"[{ts}] DISCOVERY SUMMARY: total={payload.get('total')} "
                        f"classified={payload.get('classified')} "
                        f"unclassified={payload.get('unclassified')} | {page_url}",
                        f"             by subtype: {counts or 'n/a'}",
                    ]
                )
            elif event == "probe_crawl":
                lines = [
                    f"[{ts}] PROBE {payload.get('stage')}/{payload.get('subtype_key')} "
                    f"via {payload.get('method')}: matched={payload.get('matched_count')} "
                    f"probed={payload.get('probed_count')} | {page_url}"
                ]
                samples = payload.get("samples") or []
                for sample in samples[:2]:
                    if isinstance(sample, dict):
                        lines.append(
                            "             sample: "
                            f"\"{_squash(sample.get('text'), 60)}\" "
                            f"({_squash(sample.get('selector'), 120)})"
                        )
                self._append_detail(lines)
            elif event == "pipeline_stage":
                # stage() already writes the stage timeline into the detail file.
                return
            else:
                trimmed = _squash(json.dumps(payload, default=str), 400)
                self._append_detail([f"[{ts}] EVENT {event or 'unknown'}: {trimmed}"])
        except Exception:
            pass

    def page_interaction_rollup(
        self,
        url: Optional[str],
        *,
        inventory: Optional[list] = None,
        scenarios: Optional[list] = None,
    ) -> None:
        """Write per-URL discovery / mapping / beacon / UI outcome sections.

        Summary file gets the short counts + UI list. Detail file gets the full
        discovered list, mapping table, and per-interaction beacon/outcome lines.
        """
        try:
            summary_lines, detail_lines = build_page_interaction_rollup_lines(
                url,
                inventory=inventory,
                scenarios=scenarios,
                stamp=self._stamp(),
                platform=self.audit_type,
            )
            self._append(summary_lines)
            self._append_detail(detail_lines)
        except Exception:
            pass

    # -- end of run ---------------------------------------------------------

    def finalize(
        self,
        *,
        overall_status: Optional[str] = None,
        health_score: Optional[int] = None,
        total_scenarios: Optional[int] = None,
        passed: Optional[int] = None,
        failed: Optional[int] = None,
        warnings: Optional[int] = None,
        error: Optional[str] = None,
        note: Optional[str] = None,
    ) -> None:
        """Write the end-of-run summary footer (both files)."""
        try:
            end = datetime.now()
            duration = (end - self.start_time).total_seconds()
            lines = [
                "",
                _RULE,
                "RUN FAILED" if error else "RUN FINISHED",
                f"Ended     : {end.strftime('%Y-%m-%d %H:%M:%S')} (duration {duration:.1f}s)",
            ]
            if error:
                lines.append(f"Error     : {error}")
            if note:
                lines.append(f"Note      : {note}")
            if overall_status is not None:
                score = f"  |  Health score: {health_score}%" if health_score is not None else ""
                lines.append(f"Overall   : {overall_status}{score}")
            if total_scenarios is not None:
                lines.append(
                    f"Scenarios : {total_scenarios} total - "
                    f"{passed or 0} PASS / {failed or 0} FAIL / {warnings or 0} WARN"
                )
            lines.append(_RULE)
            self._append(lines)
            if self._detail_started:
                self._append_detail(lines)
        except Exception:
            pass


# -- run registry (keyed by audit_session_id) ------------------------------
# Lets deep call sites (pipeline stages, CTA loops, console handlers) find
# the run's files without threading a logger object through every signature.

_ACTIVE_RUNS: Dict[str, InteractionDetectionRunLogger] = {}
_REGISTRY_LOCK = threading.Lock()


def start_interaction_detection_run(
    audit_session_id,
    audit_type,
    *,
    project_id: Optional[int] = None,
    initial_url: Optional[str] = None,
    base_dir=None,
) -> Optional[InteractionDetectionRunLogger]:
    """Create + register the run log files. Returns None (never raises) on failure."""
    if not is_detail_file_logging_enabled():
        return None
    try:
        run = InteractionDetectionRunLogger(
            audit_session_id,
            audit_type,
            project_id=project_id,
            initial_url=initial_url,
            base_dir=base_dir,
        )
        with _REGISTRY_LOCK:
            _ACTIVE_RUNS[str(audit_session_id or "")] = run
        return run
    except Exception as exc:
        logger.warning("Could not start interaction-detection run log: %s", exc)
        return None


def get_interaction_detection_run(
    audit_session_id,
) -> Optional[InteractionDetectionRunLogger]:
    if not audit_session_id:
        return None
    with _REGISTRY_LOCK:
        return _ACTIVE_RUNS.get(str(audit_session_id))


def get_run_for_logger(audit_logger) -> Optional[InteractionDetectionRunLogger]:
    """Resolve the active run from an AuditLogger-like object (or None)."""
    try:
        return get_interaction_detection_run(
            getattr(audit_logger, "audit_session_id", None)
        )
    except Exception:
        return None


def log_interaction_attempt(
    audit_logger,
    *,
    url: Optional[str] = None,
    stage: Optional[str] = None,
    action: str = "click",
    label: Optional[str] = None,
    index: Optional[int] = None,
    outcome: str = "ok",
    duration_s: Optional[float] = None,
    selector: Optional[str] = None,
    tracking: Optional[str] = None,
    note: Optional[str] = None,
    interaction_type: Optional[str] = None,
) -> None:
    """Best-effort ATTEMPT line on the active interaction-detection detail log."""
    run = get_run_for_logger(audit_logger)
    if run is None:
        return
    run.interaction_attempt(
        url=url,
        stage=stage,
        action=action,
        label=label,
        index=index,
        outcome=outcome,
        duration_s=duration_s,
        selector=selector,
        tracking=tracking,
        note=note,
        interaction_type=interaction_type,
    )


def log_interaction_detail(
    audit_logger,
    *,
    url: Optional[str] = None,
    filter_key: Optional[str] = None,
    stage: Optional[str] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> None:
    """Write structured interaction meta/beacon payload to the detail log."""
    run = get_run_for_logger(audit_logger)
    if run is None:
        return
    try:
        ts = run._stamp()
        key = str(filter_key or "").strip()
        stage_label = str(stage or "detail").upper()
        head = f"[{ts}] INTERACTION {stage_label}"
        if key:
            head += f" [{key}]"
        if url:
            head += f" | {url}"
        lines = [head]
        if isinstance(payload, dict) and payload:
            try:
                encoded = json.dumps(payload, default=str, sort_keys=True)
            except Exception:
                encoded = repr(payload)
            # Keep detail lines readable; split long JSON across continuation lines.
            chunk = 900
            for i in range(0, len(encoded), chunk):
                prefix = "             " if i else "             data: "
                lines.append(f"{prefix}{encoded[i : i + chunk]}")
        run._append_detail(lines)
    except Exception:
        pass


def end_interaction_detection_run(
    audit_session_id,
    **summary,
) -> Optional[InteractionDetectionRunLogger]:
    """Finalize + unregister the run log. Safe to call when no run is registered."""
    try:
        with _REGISTRY_LOCK:
            run = _ACTIVE_RUNS.pop(str(audit_session_id or ""), None)
        if run is not None:
            run.finalize(**summary)
        return run
    except Exception as exc:
        logger.warning("Could not finalize interaction-detection run log: %s", exc)
        return None
