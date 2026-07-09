from __future__ import annotations

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
CORE = BACKEND / "core"
SERVICES = BACKEND / "services"


def rewrite_core_imports() -> None:
    for path in CORE.rglob("*.py"):
        if path.name in {"exceptions.py", "exception_handlers.py", "structured_logging.py", "__init__.py"}:
            if path.parent == CORE and path.name != "__init__.py":
                continue
        text = path.read_text(encoding="utf-8")
        updated = text.replace("from services.", "from core.").replace("import services.", "import core.")
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def create_service_shims() -> None:
    for path in SERVICES.rglob("*.py"):
        if path.name == "__pycache__":
            continue
        rel = path.relative_to(SERVICES)
        module = "core." + ".".join(rel.with_suffix("").parts)
        if path.name == "__init__.py":
            path.write_text(f"from {module} import *  # noqa: F401,F403\n", encoding="utf-8")
        else:
            path.write_text(f"from {module} import *  # noqa: F401,F403\n", encoding="utf-8")


if __name__ == "__main__":
    rewrite_core_imports()
    create_service_shims()
    print("core/services shims complete")
