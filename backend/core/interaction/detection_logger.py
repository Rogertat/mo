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
from typing import Any, Dict, Optional, Tuple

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
