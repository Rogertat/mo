from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
ROUTER_MAP = {
    "adobe_aep_routes.py": "adobe_aep_schemas.py",
    "autotag_routes.py": "autotag_api_schemas.py",
    "audit_interaction_filter_routes.py": "audit_interaction_filter_api_schemas.py",
    "tracking_blueprint_routes.py": "tracking_blueprint_api_schemas.py",
    "deploy_request_routes.py": "deploy_api_schemas.py",
    "heal_interaction_routes.py": "heal_interaction_api_schemas.py",
}

SCHEMA_HEADER = """from __future__ import annotations

from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, validator, field_validator

"""


def _is_basemodel_class(node: ast.ClassDef, tree: ast.Module) -> bool:
    for base in node.bases:
        if isinstance(base, ast.Name) and base.id == "BaseModel":
            return True
        if isinstance(base, ast.Attribute) and base.attr == "BaseModel":
            return True
    return False


def extract_router_models() -> None:
    for router_file, schema_file in ROUTER_MAP.items():
        router_path = BACKEND / "routers" / router_file
        source = router_path.read_text(encoding="utf-8")
        lines = source.splitlines(keepends=True)
        tree = ast.parse(source)
        class_nodes = [node for node in tree.body if isinstance(node, ast.ClassDef) and _is_basemodel_class(node, tree)]
        if not class_nodes:
            continue
        blocks = []
        class_names = []
        for node in class_nodes:
            start = node.lineno - 1
            end = node.end_lineno
            blocks.append("".join(lines[start:end]).rstrip() + "\n\n")
            class_names.append(node.name)
        schema_path = BACKEND / "models" / schema_file
        schema_path.write_text(SCHEMA_HEADER + "".join(blocks), encoding="utf-8")
        remove_lines = set()
        for node in class_nodes:
            for line_no in range(node.lineno, (node.end_lineno or node.lineno) + 1):
                remove_lines.add(line_no)
        new_lines = [line for index, line in enumerate(lines, start=1) if index not in remove_lines]
        module = schema_file[:-3]
        import_line = f"from models.{module} import {', '.join(class_names)}\n"
        insert_at = 0
        for index, line in enumerate(new_lines):
            if line.startswith("router = "):
                insert_at = index
                break
        if import_line not in "".join(new_lines):
            new_lines.insert(insert_at, import_line)
        router_path.write_text("".join(new_lines), encoding="utf-8")
        init_path = BACKEND / "models" / "__init__.py"
        init_text = init_path.read_text(encoding="utf-8")
        import_stmt = f"from models.{module} import {', '.join(class_names)}"
        if import_stmt not in init_text:
            init_text = init_text.replace(
                "from models.audit_schemas import AuditBase, AuditCreate, AuditUpdate, Audit\n",
                f"from models.audit_schemas import AuditBase, AuditCreate, AuditUpdate, Audit\n{import_stmt}\n",
            )
            init_text = init_text.replace(
                '    "Audit",\n]',
                '    "Audit",\n' + "".join(f'    "{name}",\n' for name in class_names) + "]",
            )
            init_path.write_text(init_text, encoding="utf-8")
        print(f"extracted {len(class_names)} models from {router_file}")


if __name__ == "__main__":
    extract_router_models()
