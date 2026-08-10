"""Step 2.8 — rewrite imports from compat shims to canonical modules, then delete shims.

Keeps database.py (explicit exception in the plan).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


LABEL_COMPAT_SHIM = "Compat shim"

BACKEND = Path(__file__).resolve().parent.parent
KEEP_SHIMS = {
    "database",  # plan exception
    "core.heal.gap_resolver",  # intentional shared seam until Step 3
}
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".cache", "logs"}


def module_name(path: Path) -> str:
    rel = path.relative_to(BACKEND).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def build_shim_map() -> dict[str, str]:
    shim_map: dict[str, str] = {}
    canon_re = re.compile(r"canonical module is ``([^`]+)``")
    prefer_re = re.compile(r"prefer ``([^`]+)``")
    importlib_re = re.compile(r"import_module\(['\"]([^'\"]+)['\"]\)")
    star_re = re.compile(r"^from\s+([\w.]+)\s+import\s+\*", re.M)

    candidates: list[Path] = []
    for path in (BACKEND / "core").rglob("*.py"):
        if any(p in SKIP_DIRS for p in path.parts):
            continue
        candidates.append(path)
    for name in (
        "autotag_main.py",
        "core_services.py",
        "analytics_service.py",
        "data_layer.py",
        "admin.py",
        "file_manager.py",
        "jwt_auth.py",
        "auth.py",
        "logging_config.py",
        "response_logger.py",
        "schemas.py",
        "validation_endpoints.py",
        "websocket_manager.py",
        "websocket_auth.py",
        "xrapper_module.py",
        "run_migration.py",
    ):
        p = BACKEND / name
        if p.exists():
            candidates.append(p)

    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        head = text[:800]
        if LABEL_COMPAT_SHIM not in head and "compat shim" not in head.lower():
            continue
        mod = module_name(path)
        if mod in KEEP_SHIMS:
            continue
        canon = None
        for pat in (canon_re, prefer_re, importlib_re):
            m = pat.search(head)
            if m:
                canon = m.group(1).strip()
                break
        if not canon:
            m = star_re.search(text)
            if m and m.group(1) != mod:
                canon = m.group(1)
        # schemas.py documents models/* without a single module target
        if not canon and mod == "schemas":
            canon = "models"
        if canon and canon != mod:
            shim_map[mod] = canon
    return shim_map


def compile_rewriter(shim_map: dict[str, str]):
    keys = sorted(shim_map.keys(), key=len, reverse=True)
    # Match from/import of shim module (exact or dotted child)
    alt = "|".join(re.escape(k) for k in keys)
    from_re = re.compile(rf"\bfrom\s+({alt})(\.[\w.]*)?\s+import\b")
    import_re = re.compile(rf"\bimport\s+({alt})\b")

    def repl_from(m: re.Match) -> str:
        shim = m.group(1)
        rest = m.group(2) or ""
        return f"from {shim_map[shim]}{rest} import"

    def repl_import(m: re.Match) -> str:
        return f"import {shim_map[m.group(1)]}"

    return from_re, import_re, repl_from, repl_import, keys


def iter_code_files() -> list[Path]:
    files: list[Path] = []
    for folder in (
        "core",
        "controllers",
        "tests",
        "db",
        "models",
        "middleware",
        "util",
        "monitoring",
        "scripts",
        "tools",
    ):
        root = BACKEND / folder
        if not root.exists():
            continue
        for path in root.rglob("*.py"):
            if any(p in SKIP_DIRS for p in path.parts):
                continue
            if path.name == "remove_compat_shims.py":
                continue
            files.append(path)
    for path in BACKEND.glob("*.py"):
        files.append(path)
    return files


def rewrite_text(text: str, mod: str, from_re, import_re, repl_from, repl_import) -> str:
    new = from_re.sub(repl_from, text)
    new = import_re.sub(repl_import, new)
    if mod:
        # Drop self-imports introduced by rewriting autotag_main → this module, etc.
        self_from = re.compile(
            rf"^from\s+{re.escape(mod)}\s+import\s+.+$",
            re.M,
        )
        self_import = re.compile(rf"^import\s+{re.escape(mod)}\b.*$", re.M)
        new = self_from.sub(
            f"# (removed self-import of {mod} after shim rewrite)",
            new,
        )
        new = self_import.sub(
            f"# (removed self-import of {mod} after shim rewrite)",
            new,
        )
    return new


def main() -> int:
    dry = "--dry-run" in sys.argv
    delete = "--delete" in sys.argv
    print("building shim map...", flush=True)
    shim_map = build_shim_map()
    print(f"shim_map entries: {len(shim_map)}", flush=True)
    from_re, import_re, repl_from, repl_import, keys = compile_rewriter(shim_map)

    distinctive = [
        "launch_auto_heal",
        "autotag_main",
        "interaction_probes",
        "interaction_discovery",
        "scroll_probes",
        "audit_pipeline",
        "comprehensive_audit_service",
        "analytics_presence_service",
        "quick_analytics_scan_service",
        "adobe_rollback_service",
        "gtm_rollback_service",
        "core_services",
        LABEL_COMPAT_SHIM,
        "jwt_auth",
        "websocket_manager",
    ]

    changed_files = 0
    files = iter_code_files()
    print(f"scanning {len(files)} files...", flush=True)
    shim_mods = set(shim_map)
    for path in files:
        try:
            mod = module_name(path)
        except ValueError:
            continue
        if mod in shim_mods:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if not any(n in text for n in distinctive) and not any(
            k in text for k in keys if "." not in k
        ):
            continue
        new = rewrite_text(text, mod, from_re, import_re, repl_from, repl_import)
        if new != text:
            changed_files += 1
            print(f"REWRITE {path.relative_to(BACKEND)}", flush=True)
            if not dry:
                path.write_text(new, encoding="utf-8")

    print(f"files_rewritten: {changed_files}", flush=True)

    if delete:
        deleted = 0
        for shim, canon in sorted(shim_map.items()):
            parts = shim.split(".")
            as_pkg = BACKEND.joinpath(*parts, "__init__.py")
            as_mod = BACKEND.joinpath(*parts).with_suffix(".py")
            for t in (as_pkg, as_mod):
                if not t.exists() or t.name == "database.py":
                    continue
                try:
                    t_mod = module_name(t)
                except ValueError:
                    continue
                if t_mod == canon or t_mod.startswith(canon + "."):
                    continue
                if t_mod in KEEP_SHIMS:
                    continue
                head = t.read_text(encoding="utf-8", errors="ignore")[:500]
                if LABEL_COMPAT_SHIM not in head and "compat shim" not in head.lower():
                    continue
                print(f"DELETE {t.relative_to(BACKEND)} -> {canon}", flush=True)
                if not dry:
                    t.unlink()
                    deleted += 1
                    parent = t.parent
                    while parent not in (BACKEND, BACKEND / "core") and parent.exists():
                        try:
                            if any(parent.iterdir()):
                                break
                            print(f"RMDIR {parent.relative_to(BACKEND)}", flush=True)
                            parent.rmdir()
                            parent = parent.parent
                        except OSError:
                            break
        print(f"files_deleted: {deleted}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
