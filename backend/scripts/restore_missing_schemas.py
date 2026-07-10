from __future__ import annotations

import re
import subprocess
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
MODELS = BACKEND / "models"

GROUPS = {
    "audit_schemas.py": [
        "AuditScheduleBase",
        "AuditScheduleCreate",
        "AuditScheduleUpdate",
        "AuditSchedule",
        "AuditLogBase",
        "AuditLogCreate",
        "AuditLogUpdate",
        "AuditLog",
    ],
    "analytics_presence_schemas.py": [
        "AnalyticsPresenceScenarioBase",
        "AnalyticsPresenceScenarioCreate",
        "AnalyticsPresenceScenarioUpdate",
        "AnalyticsPresenceScenario",
        "AnalyticsPresenceAuditBase",
        "AnalyticsPresenceAuditCreate",
        "AnalyticsPresenceAuditUpdate",
        "AnalyticsPresenceAudit",
        "DetectLaunchersRequest",
        "DetectLaunchersResponse",
        "AnalyticsPresenceAuditRequest",
        "PlatformAuditSlot",
        "MultiPlatformAuditResponse",
        "AuditGroupLookupResponse",
        "AnalyticsPresenceAuditResponse",
        "AnalyticsPresenceAuditSummary",
    ],
    "quick_scan_schemas.py": [
        "QuickAnalyticsScanRequest",
        "QuickAnalyticsScanStartResponse",
        "QuickAnalyticsScanStatusResponse",
        "QuickScanTimingBreakdown",
        "QuickScanDurationStatsResponse",
        "QuickAnalyticsScanResponse",
        "CtaTrackingResults",
        "CtaTrackingScenario",
        "CtaTrackingAnalysis",
    ],
}

HEADER = """from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field, ValidationError, EmailStr, field_validator
from datetime import datetime

from services.interaction_discovery.discovery_engine import DEFAULT_DISCOVERY_MODE

"""


def extract_classes(source: str) -> dict[str, str]:
    lines = source.splitlines(keepends=True)
    starts: list[tuple[str, int]] = []
    for index, line in enumerate(lines):
        match = re.match(r"^class\s+(\w+)\s*\(", line)
        if match:
            starts.append((match.group(1), index))
    blocks: dict[str, str] = {}
    for position, (name, start) in enumerate(starts):
        end = starts[position + 1][1] if position + 1 < len(starts) else len(lines)
        blocks[name] = "".join(lines[start:end]).rstrip() + "\n\n"
    return blocks


def main() -> None:
    source = subprocess.check_output(
        ["git", "show", "HEAD:backend/schemas.py"],
        cwd=BACKEND.parent,
        text=True,
        encoding="utf-8",
    )
    blocks = extract_classes(source)
    new_exports: list[tuple[str, list[str]]] = []
    for filename, class_names in GROUPS.items():
        path = MODELS / filename
        if path.exists():
            content = path.read_text(encoding="utf-8")
        else:
            content = HEADER
        for class_name in class_names:
            if class_name in content:
                continue
            if class_name not in blocks:
                raise KeyError(class_name)
            content += blocks[class_name]
        path.write_text(content, encoding="utf-8")
        new_exports.append((filename[:-3], class_names))
    init_path = MODELS / "__init__.py"
    init_text = init_path.read_text(encoding="utf-8")
    for module, class_names in new_exports:
        import_stmt = f"from models.{module} import {', '.join(class_names)}"
        if import_stmt not in init_text:
            init_text = init_text.rstrip() + f"\n{import_stmt}\n"
        for name in class_names:
            token = f'    "{name}",\n'
            if token not in init_text:
                init_text = init_text.replace("]\n", f"{token}]\n", 1)
    init_path.write_text(init_text, encoding="utf-8")
    print("restored missing schemas")


if __name__ == "__main__":
    main()
