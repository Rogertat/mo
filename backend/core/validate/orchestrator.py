"""Thin facade over validation checkers + ValidateOrchestrator (Phase 3.6)."""
from __future__ import annotations

import json
from typing import Any, Dict, Optional, Union

from core.validate.common import (
    AsyncXrapper,
    LogCapture,
    TimestampFormatter,
    ValidationCancelledError,
)
from core.validate.contract_checker import (
    ContractChecker,
    CustomLogHandler,
    ExactValidationService,
    log_capture,
)
from core.validate.datalayer_checker import AsyncDataLayerService, DataLayerChecker
from core.validate.exact_validation_result import ExactValidationResult
from core.validate.sync_run import ValidateOrchestrator

__all__ = [
    "AsyncDataLayerService",
    "AsyncXrapper",
    "ContractChecker",
    "CustomLogHandler",
    "DataLayerChecker",
    "ExactValidationResult",
    "ExactValidationService",
    "LogCapture",
    "TimestampFormatter",
    "ValidateOrchestrator",
    "ValidationCancelledError",
    "log_capture",
    "run_exact_validation",
]


async def run_exact_validation(
    project_id: int,
    web_data: Union[str, Dict[str, Any]],
    *,
    total_pages: int = 1,
    scanned_pages: int = 1,
    audit_session_id: Optional[str] = None,
    write_output_files: bool = False,
    log_capture: Optional[LogCapture] = None,
) -> ExactValidationResult:
    """Run ExactValidation in an audit-scoped, concurrency-safe manner (TS-3)."""
    payload = web_data if isinstance(web_data, str) else json.dumps(web_data)
    service = ExactValidationService(
        log_capture=log_capture,
        audit_session_id=audit_session_id,
        write_output_files=write_output_files,
    )
    await service.validate_data(total_pages, scanned_pages, payload, project_id)
    if service.last_result is None:
        raise RuntimeError("ExactValidation did not produce a structured result")
    return service.last_result
