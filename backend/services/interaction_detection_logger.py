"""One human-readable log file per interaction-detection (audit) run.

Folder:   backend/logs/interaction_detection/   (gitignored)
Filename: <YYYY-MM-DD_HH-MM-SS>_<audit_type>_<short-session>.txt
          e.g. 2026-07-03_14-25-10_aep_websdk_323f3313.txt

The file answers, at a glance: when the run happened, which platform was
audited (AEP Web SDK / Adobe Launch / GTM), what was done on each page
(stage by stage, with interaction counts), and the final results.

One file covers the WHOLE run — every URL in the run gets its own section
inside the same file. Concurrent URLs may interleave stage lines, so every
stage line is suffixed with its page URL.

Every public function/method here swallows its own errors: a logging
problem must never break a live audit.
"""

from __future__ import annotations

import logging
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

logger = logging.getLogger(__name__)

LOGS_SUBDIR = Path("logs") / "interaction_detection"

_RULE = "=" * 78
_PAGE_RULE = "-" * 78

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


class InteractionDetectionRunLogger:
    """Appends run/page/stage events to a single per-run text file."""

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
        self.file_path: Optional[Path] = None
        try:
            root = Path(base_dir) if base_dir else LOGS_SUBDIR
            root.mkdir(parents=True, exist_ok=True)
            stamp = self.start_time.strftime("%Y-%m-%d_%H-%M-%S")
            name = f"{stamp}_{self.audit_type}_{_short_session_id(self.audit_session_id)}.txt"
            self.file_path = root / name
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

    @staticmethod
    def _stamp() -> str:
        return datetime.now().strftime("%H:%M:%S")

    # -- events ------------------------------------------------------------

    def line(self, message: str) -> None:
        """Free-form single line (cancellations, notes)."""
        try:
            self._append([f"[{self._stamp()}] {message}"])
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
        """One line per pipeline stage event (started / skipped / completed / failed)."""
        try:
            parts = [f"[{self._stamp()}]   {stage}: {str(status).upper()}"]
            if interaction_count is not None:
                parts.append(f"({interaction_count} interaction(s) found)")
            if skip_reason and str(status).lower() == "skipped":
                parts.append(f"(reason: {skip_reason})")
            if url:
                parts.append(f"| {url}")
            self._append([" ".join(parts)])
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
                self._append(
                    [f"[{self._stamp()}] {pos} result: FAIL - could not analyze ({error}) | {url}"]
                )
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
            self._append([" ".join(parts)])
        except Exception:
            pass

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
        """Write the end-of-run summary footer."""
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
        except Exception:
            pass


# -- run registry (keyed by audit_session_id) ------------------------------
# Lets deep call sites (pipeline stages, per-URL workers) find the run's file
# without threading a logger object through every signature.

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
    """Create + register the run log file. Returns None (never raises) on failure."""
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
