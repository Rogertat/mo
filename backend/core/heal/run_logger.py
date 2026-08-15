"""Per-run heal deploy / rollback logs for Launch, GTM, and AEP.

Folder layout (under ``logs/main/``, mirrors crawl):

* ``adobe_heal/<deploy|rollback>/`` — Adobe Launch heal
* ``gtm_heal/<deploy|rollback>/`` — GTM / GA4 heal
* ``aep_heal/<deploy|rollback>/`` — AEP Web SDK heal

Enabled only when **both** ``ENABLE_LOGS=true`` and ``INTERACTION_LOG=true``
(default for both: false). When disabled, no files are created.

Two files per run, sharing one filename stem (same pattern as crawl logs):

1. Summary — <YYYY-MM-DD_HH-MM-SS>_<platform>_<short-id>.txt
2. Detail  — <same stem>_details.txt

Every public method swallows its own errors: a logging problem must never
break a live deploy or rollback.
"""
from __future__ import annotations

import inspect
import json
import logging
import re
import threading
import time
from datetime import datetime
from models.base import utc_now
from pathlib import Path
from typing import Any, Dict, Optional

from monitoring.logging_config import (
    get_heal_logs_dir,
    is_detail_file_logging_enabled,
)

logger = logging.getLogger(__name__)

# Tests may monkeypatch this to redirect heal logs (treated as base_dir).
LOGS_ROOT: Optional[Path] = None

_RULE = "=" * 78
_ARG_LIMIT = 600
_RESULT_LIMIT = 8000

PLATFORM_LABELS = {
    "aep_websdk": "AEP Web SDK",
    "aep": "AEP Web SDK",
    "gtm": "GTM / GA4",
    "launch": "Adobe Launch / Analytics",
    "adobe_launch": "Adobe Launch / Analytics",
}

# Short banner used in the summary/detail file header (e.g. "AEP HEAL DEPLOY").
PLATFORM_HEADERS = {
    "aep_websdk": "AEP",
    "aep": "AEP",
    "gtm": "GTM",
    "launch": "ADOBE LAUNCH",
    "adobe_launch": "ADOBE LAUNCH",
}

PLATFORM_STEM = {
    "aep_websdk": "aep_websdk",
    "aep": "aep_websdk",
    "gtm": "gtm",
    "launch": "launch",
    "adobe_launch": "launch",
}


def platform_label(platform: str | None) -> str:
    key = str(platform or "launch").strip().lower()
    return PLATFORM_LABELS.get(key, key or "unknown")


def _normalize_platform(platform: str | None) -> str:
    key = str(platform or "launch").strip().lower()
    return PLATFORM_STEM.get(key, key or "launch")


def _short_correlation(correlation_id) -> str:
    cid = str(correlation_id or "").strip()
    for prefix in ("heal-", "audit_", "impl-", "rollback_"):
        if cid.startswith(prefix):
            cid = cid[len(prefix) :]
            break
    cid = re.sub(r"[^A-Za-z0-9-]", "", cid)
    return cid[:10] or "run"


def _short_property(property_id) -> str:
    pid = re.sub(r"[^A-Za-z0-9]", "", str(property_id or ""))
    return pid[:12] or "property"


def _now() -> datetime:
    return utc_now()


def _ts() -> str:
    return _now().strftime("%H:%M:%S")


def _dump(value: Any, limit: int = _RESULT_LIMIT) -> str:
    try:
        text = json.dumps(value, indent=2, default=str, ensure_ascii=False)
    except (TypeError, ValueError):
        text = repr(value)
    if len(text) > limit:
        text = text[:limit] + f"\n… (truncated at {limit} chars)"
    return text


def _condense_args(args: tuple, kwargs: Dict[str, Any]) -> str:
    parts = []
    for a in args:
        r = repr(a)
        parts.append(r if len(r) <= _ARG_LIMIT else r[:_ARG_LIMIT] + "…")
    for k, v in (kwargs or {}).items():
        r = repr(v)
        parts.append(f"{k}={r if len(r) <= _ARG_LIMIT else r[:_ARG_LIMIT] + '…'}")
    return ", ".join(parts)


class HealRunLogger:
    """Writes the summary + details files for one heal deploy or rollback run."""

    def __init__(
        self,
        kind: str,
        *,
        platform: str = "launch",
        property_id: str = "",
        correlation_id: str = "",
        environment: str = "",
        environment_id: str = "",
        config_id: Optional[int] = None,
        implementation_id: str = "",
        base_dir=None,
    ) -> None:
        self._lock = threading.Lock()
        self._disabled = False
        self.kind = "rollback" if str(kind).strip().lower() == "rollback" else "deploy"
        self.platform = _normalize_platform(platform)
        self.platform_name = platform_label(self.platform)
        self._header_tag = PLATFORM_HEADERS.get(self.platform, self.platform_name.upper())
        self.summary_path: Optional[Path] = None
        self.details_path: Optional[Path] = None
        if not is_detail_file_logging_enabled():
            self._disabled = True
            return
        try:
            effective_base = base_dir if base_dir is not None else LOGS_ROOT
            folder = get_heal_logs_dir(
                self.platform, kind=self.kind, base_dir=effective_base
            )
            stem = (
                f"{_now().strftime('%Y-%m-%d_%H-%M-%S')}"
                f"_{self.platform}"
                f"_{_short_correlation(correlation_id or implementation_id or property_id)}"
            )
            self.summary_path = folder / f"{stem}.txt"
            self.details_path = folder / f"{stem}_details.txt"
            header = [
                _RULE,
                f"{self._header_tag} HEAL {self.kind.upper()} — "
                f"{_now().strftime('%Y-%m-%d %H:%M:%S')}",
                _RULE,
                f"platform        : {self.platform_name} ({self.platform})",
                f"property        : {property_id or '-'}",
                f"correlation id  : {correlation_id or '-'}",
                f"environment     : {environment or '-'}  (id: {environment_id or '-'})",
                f"config id       : {config_id if config_id is not None else '-'}",
                f"implementation  : {implementation_id or '-'}",
                "",
            ]
            self._write(self.summary_path, "\n".join(header))
            self._write(
                self.details_path,
                "\n".join(header)
                + "API / client calls below: method(args) -> result/EXCEPTION (+ms)\n\n",
            )
        except Exception as exc:  # noqa: BLE001 — logging must never break a heal
            self._disabled = True
            logger.warning("HealRunLogger disabled (init failed): %s", exc)

    def _write(self, path: Path, text: str) -> None:
        with self._lock:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(text + "\n")

    def _summary(self, line: str) -> None:
        if self._disabled:
            return
        try:
            self._write(self.summary_path, f"[{_ts()}] {line}")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Heal run summary write failed: %s", exc)

    def _details(self, text: str) -> None:
        if self._disabled:
            return
        try:
            self._write(self.details_path, text)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Heal run details write failed: %s", exc)

    def log_mode(self, is_mock: bool) -> None:
        self._summary(
            f"tags client mode: {'MOCK (no Adobe writes)' if is_mock else 'LIVE Reactor'}"
        )

    def log_plan(self, heal_plan: Optional[Dict[str, Any]]) -> None:
        plan = heal_plan or {}
        fixes = list(plan.get("fixes") or [])
        if fixes:
            self._summary(
                f"heal plan: {len(fixes)} fix(es), "
                f"skipped={list(plan.get('skipped_scenarios') or [])}"
            )
            for fix in fixes:
                self._summary(
                    "  fix: "
                    f"{fix.get('scenario_id')} [{fix.get('fix_type', 'add_rule')}] "
                    f"rule='{fix.get('rule_name', '')}' de='{fix.get('data_element_name', '')}' "
                    f"trigger={fix.get('trigger', '')}"
                )
        else:
            scenarios = list(plan.get("scenario_ids") or [])
            categories = list(plan.get("categories") or [])
            self._summary(
                f"heal plan: scenarios={scenarios or '-'} categories={categories or '-'}"
            )
        self._details("HEAL PLAN\n" + _dump(plan) + "\n")

    def log_manifest(
        self, manifest: Optional[Dict[str, Any]], label: str = "manifest"
    ) -> None:
        from core.heal.manifest import as_nested_buckets

        m = manifest or {}
        created = as_nested_buckets(m, field="created", platform=self.platform)
        self._summary(
            f"{label}: rules={[x.get('id') for x in created.get('rules', [])]} "
            f"data_elements={[x.get('id') for x in created.get('data_elements', [])]} "
            f"library={m.get('library_id') or '-'} rolled_back={m.get('rolled_back', False)}"
        )
        self._details(f"{label.upper()}\n" + _dump(m) + "\n")

    def log_step(
        self, step_id: str, status: str, result: Optional[Dict[str, Any]] = None
    ) -> None:
        extra = ""
        if result:
            ids = {
                k: v
                for k, v in result.items()
                if k
                in (
                    "extension_id",
                    "data_element_id",
                    "rule_id",
                    "library_id",
                    "build_id",
                    "version_id",
                    "workspace_id",
                    "status",
                    "error",
                )
            }
            if ids:
                extra = f"  {ids}"
        self._summary(f"step {step_id}: {status}{extra}")

    def log_client_call(
        self,
        method: str,
        args: tuple,
        kwargs: Dict[str, Any],
        *,
        result: Any = None,
        error: Optional[BaseException] = None,
        duration_ms: Optional[float] = None,
    ) -> None:
        ms = f" ({duration_ms:.0f} ms)" if duration_ms is not None else ""
        if error is not None:
            self._summary(f"ADOBE CALL FAILED: {method} -> {error}")
            self._details(
                f"--- {method}({_condense_args(args, kwargs)}){ms}\nEXCEPTION: {error!r}\n"
            )
            return
        self._details(
            f"--- {method}({_condense_args(args, kwargs)}){ms}\n{_dump(result)}\n"
        )

    def log_error(self, message: str) -> None:
        self._summary(f"ERROR: {message}")
        self._details(f"ERROR: {message}\n")

    def note(self, message: str) -> None:
        """One free-form summary line."""
        self._summary(f"note: {message}")

    def finish(
        self, result: Optional[Dict[str, Any]] = None, *, success: bool = True
    ) -> None:
        r = result or {}
        self._summary(_RULE)
        if success:
            self._summary(
                f"RESULT: SUCCESS — publish={r.get('publish_status') or '-'} "
                f"library={r.get('library_id') or '-'} build={r.get('build_id') or '-'} "
                f"version={r.get('version_id') or '-'} "
                f"deleted={r.get('deleted') or '-'} errors={r.get('errors') or []}"
            )
        else:
            self._summary(f"RESULT: FAILED — {r.get('error') or 'see errors above'}")
        self._details("FINAL RESULT\n" + _dump(r) + "\n")


class LoggingTagsClient:
    """Wraps any TagsClient; records every async call on the run logger, then delegates."""

    def __init__(self, inner: Any, run_logger: HealRunLogger) -> None:
        self._inner = inner
        self._run_logger = run_logger
        try:
            run_logger.log_mode(bool(getattr(inner, "is_mock", False)))
        except Exception:  # noqa: BLE001
            pass

    @property
    def is_mock(self) -> bool:
        return bool(getattr(self._inner, "is_mock", False))

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._inner, name)
        if not callable(attr) or not inspect.iscoroutinefunction(attr):
            return attr

        run_logger = self._run_logger

        async def _logged(*args, **kwargs):
            started = time.monotonic()
            try:
                result = await attr(*args, **kwargs)
            except BaseException as exc:
                try:
                    run_logger.log_client_call(
                        name,
                        args,
                        kwargs,
                        error=exc,
                        duration_ms=(time.monotonic() - started) * 1000.0,
                    )
                except Exception:  # noqa: BLE001
                    pass
                raise
            try:
                run_logger.log_client_call(
                    name,
                    args,
                    kwargs,
                    result=result,
                    duration_ms=(time.monotonic() - started) * 1000.0,
                )
            except Exception:  # noqa: BLE001
                pass
            return result

        return _logged


# Back-compat alias used by older AEP imports/tests.
AepHealRunLogger = HealRunLogger
