from __future__ import annotations

import ast
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
MODELS_PY = BACKEND / "models.py"
MODELS_DIR = BACKEND / "models"
SCHEMAS_PY = BACKEND / "schemas.py"

MODEL_GROUPS = {
    "user.py": ["UserDB", "SignupRequestDB"],
    "activity.py": ["ActivityLogDB"],
    "integration.py": ["IntegrationSettingDB"],
    "industry.py": ["Industry", "MapGoalIndustryDB"],
    "project.py": ["ProjectDB", "ProjectCompleteDetailsDB"],
    "goal_kpi.py": [
        "KpiCategoryRequest",
        "GoalDB",
        "KpiCategoryDB",
        "KpiDB",
        "TypeDB",
        "MetricDB",
        "DimensionDB",
        "EvarDB",
        "PropertyDB",
        "EventDB",
        "MapGoalKpiDB",
        "MapGoalKpiCategoryDB",
        "MapKpiCategoryKpiDB",
        "MapKpiMetricDB",
        "MapKpiDimensionDB",
        "MapMetricEventDB",
        "MapDimensionEvarDB",
        "MapDimensionPropertyDB",
        "MapGoalKpiCategoryKpiDB",
        "KpiStructuredDetailsDB",
    ],
    "autotag.py": ["AutotagDB", "AutotagConfigureDB"],
    "deploy.py": ["DeployRequestDB", "DeployRequestRecheckDB"],
    "audit.py": ["AuditDB", "AuditScheduleDB", "AuditLogDB", "AuditSessionLogDB"],
    "analytics_presence.py": ["AnalyticsPresenceAuditDB", "AnalyticsPresenceScenarioDB"],
    "heal_interaction.py": ["HealInteractionMappingDB"],
    "audit_interaction_filter.py": ["AuditInteractionFilterKeyDB", "AuditInteractionFilterMappingDB"],
    "tracking_blueprint.py": ["TrackingBlueprintDB"],
}

BASE_HEADER = '''from sqlmodel import SQLModel, Field, Relationship, Column, JSON
from sqlalchemy import Text, UniqueConstraint
from typing import Optional, List, Dict
from datetime import datetime, timezone
import pytz

from models.base import utc_now

'''

BASE_FILE = '''from datetime import datetime, timezone
import warnings

warnings.filterwarnings("ignore", message="error reading bcrypt version")


def utc_now():
    return datetime.now(timezone.utc)
'''


def extract_classes(source: str) -> dict[str, str]:
    lines = source.splitlines(keepends=True)
    class_starts: list[tuple[str, int]] = []
    for index, line in enumerate(lines):
        match = re.match(r"^class\s+(\w+)\s*\(", line)
        if match:
            class_starts.append((match.group(1), index))
    blocks: dict[str, str] = {}
    for position, (name, start) in enumerate(class_starts):
        end = class_starts[position + 1][1] if position + 1 < len(class_starts) else len(lines)
        blocks[name] = "".join(lines[start:end]).rstrip() + "\n\n"
    return blocks


def split_models() -> None:
    source = MODELS_PY.read_text(encoding="utf-8")
    blocks = extract_classes(source)
    MODELS_DIR.mkdir(exist_ok=True)
    (MODELS_DIR / "base.py").write_text(BASE_FILE, encoding="utf-8")
    all_names: list[str] = []
    for filename, class_names in MODEL_GROUPS.items():
        content = BASE_HEADER
        for class_name in class_names:
            if class_name not in blocks:
                raise KeyError(f"{class_name} missing from models.py")
            content += blocks[class_name]
            all_names.append(class_name)
        (MODELS_DIR / filename).write_text(content, encoding="utf-8")
    init_lines = ["from models.base import utc_now\n"]
    for filename in MODEL_GROUPS:
        module = filename[:-3]
        names = MODEL_GROUPS[filename]
        init_lines.append(f"from models.{module} import {', '.join(names)}")
    init_lines.append("\n__all__ = [\n    'utc_now',\n")
    for name in all_names:
        init_lines.append(f"    '{name}',\n")
    init_lines.append("]\n")
    (MODELS_DIR / "__init__.py").write_text("".join(init_lines), encoding="utf-8")
    MODELS_PY.write_text("from models import *  # noqa: F401,F403\n", encoding="utf-8")


def split_schemas() -> None:
    source = SCHEMAS_PY.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imports_end = 0
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            imports_end = max(imports_end, node.end_lineno or 0)
    import_block = "\n".join(source.splitlines()[:imports_end]) + "\n\n"
    blocks = extract_classes(source)
    schema_groups = {
        "user_schemas.py": [
            "UserBase", "UserCreate", "UserLogin", "User", "UserUpdate", "UserStatusUpdate",
            "BulkDeleteUsersRequest", "TokenResponse",
        ],
        "industry_schemas.py": [
            "Platform", "IndustryCreateRequest", "IndustryResponse", "MapGoalIndustryBase",
            "MapGoalIndustryCreate", "MapGoalIndustryUpdate", "MapGoalIndustryResponse",
            "GoalIndustryMappingRequest", "Environment", "AnalyticsTool", "IndustryBase",
            "IndustryCreate", "IndustryUpdate",
        ],
        "event_schemas.py": ["EventBase", "EventCreate", "EventUpdate", "Event"],
        "project_schemas.py": ["ProjectBase", "ProjectCreate", "ProjectUpdate", "Project", "ProjectStatusUpdate"],
        "mapping_schemas.py": [
            "CategoryBase", "CategoryCreate", "CategoryUpdate", "MapGoalKpiBase", "MapGoalKpiCreate",
            "MapGoalKpiUpdate", "MapGoalKpiCategoryBase", "MapGoalKpiCategoryCreate",
            "MapGoalKpiCategoryUpdate", "MapGoalKpiCategory", "MapGoalKpi", "Category",
            "MapKpiCategoryKpiBase", "MapKpiCategoryKpiCreate", "MapKpiCategoryKpiUpdate",
            "MapKpiCategoryKpi", "MapKpiMetricBase", "MapKpiMetricCreate", "MapKpiMetricUpdate",
            "MapKpiMetric", "MapKpiDimensionBase", "MapKpiDimensionCreate", "MapKpiDimensionUpdate",
            "MapKpiDimension", "MapMetricEventBase", "MapMetricEventCreate", "MapMetricEventUpdate",
            "MapMetricEvent", "MapDimensionEvarBase", "MapDimensionEvarCreate", "MapDimensionEvarUpdate",
            "MapDimensionEvar", "MapDimensionPropertyBase", "MapDimensionPropertyCreate",
            "MapDimensionPropertyUpdate", "MapDimensionProperty", "KpiStructuredDetailsBase",
            "KpiStructuredDetailsCreate", "KpiStructuredDetails", "MapKpiCategoryKpiCreate",
            "MapKpiCategoryKpiUpdate", "MapGoalKpiCategoryKpiCreate", "MapGoalKpiCategoryKpiUpdate",
            "EventDetailsCreate", "PropertyDetailsCreate", "EvarDetailsCreate", "DimensionDetailsCreate",
            "MetricDetailsCreate", "KpiDetailsCreate", "KpiCategoryDetailsCreate", "GoalDetailsCreate",
            "ProjectCompleteDetailsCreate", "ProjectCompleteDetailsBase", "ProjectCompleteDetailsResponse",
            "ProjectCompleteDetailsGetResponse", "KpiRelationshipRequest",
        ],
        "autotag_schemas.py": [
            "AutotagBase", "AutotagCreate", "AutotagUpdate", "Autotag", "XrapperUpdateRequest",
            "AutotagCompletionResponse", "AutotagScriptResponse", "XrapperUpdateResponse", "XrapperGetResponse",
        ],
        "audit_schemas.py": ["AuditBase", "AuditCreate", "AuditUpdate", "Audit"],
    }
    all_names: list[str] = []
    for filename, class_names in schema_groups.items():
        content = import_block
        for class_name in class_names:
            if class_name not in blocks:
                continue
            content += blocks[class_name]
            all_names.append(class_name)
        (MODELS_DIR / filename).write_text(content, encoding="utf-8")
    init_path = MODELS_DIR / "__init__.py"
    init_text = init_path.read_text(encoding="utf-8")
    schema_imports = []
    for filename, class_names in schema_groups.items():
        module = filename[:-3]
        present = [name for name in class_names if name in blocks]
        if present:
            schema_imports.append(f"from models.{module} import {', '.join(present)}")
    all_schema_names = [name for names in schema_groups.values() for name in names if name in blocks]
    init_text = init_text.rstrip() + "\n\n" + "\n".join(schema_imports) + "\n"
    init_text = init_text.replace(
        "__all__ = [",
        "__all__ = [\n" + "".join(f"    '{name}',\n" for name in all_schema_names),
    )
    init_path.write_text(init_text, encoding="utf-8")
    SCHEMAS_PY.write_text("from models import *  # noqa: F401,F403\n", encoding="utf-8")


if __name__ == "__main__":
    split_models()
    split_schemas()
    print("models split complete")
