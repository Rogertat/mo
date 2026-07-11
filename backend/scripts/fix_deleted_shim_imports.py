"""Second-pass: rewrite remaining imports that still point at deleted shims."""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
LOG = BACKEND.parent / "shim_removal_log.txt"
SKIP = {".git", "__pycache__", ".venv", "venv", ".cache", "logs"}

EXTRA = {
    "core.adobe_trigger_types": "core.platform.launch.trigger_types",
    "core.audit_interaction_filter_service": "core.audit.interaction_filter_service",
    "core.audit_interaction_filter_defaults": "core.audit.interaction_filter_defaults",
    "core.audit_diagnosis_capabilities": "core.audit.diagnosis_capabilities",
    "core.playwright_audit_browser": "core.browser.audit_browser",
    "core.audit_browser_pool": "core.browser.pool",
    "core.advanced_analytics_audit_engine": "core.audit.engines.launch",
    "core.aep_websdk_audit_engine": "core.audit.engines.aep",
}


def load_map() -> dict[str, str]:
    shim_map: dict[str, str] = dict(EXTRA)
    if LOG.exists():
        raw = LOG.read_bytes()
        if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
            text = raw.decode("utf-16")
        else:
            text = raw.decode("utf-8", errors="ignore")
        for line in text.splitlines():
            m = re.match(r"DELETE (.+) -> (.+)$", line.strip())
            if not m:
                continue
            path_s, canon = m.group(1).strip(), m.group(2).strip()
            p = Path(path_s)
            parts = list(p.parts)
            if parts[-1] == "__init__.py":
                parts = parts[:-1]
            else:
                parts[-1] = Path(parts[-1]).stem
            mod = ".".join(parts)
            shim_map[mod] = canon
    return shim_map


def module_exists(mod: str) -> bool:
    parts = mod.split(".")
    return (BACKEND.joinpath(*parts).with_suffix(".py").exists()) or (
        BACKEND.joinpath(*parts, "__init__.py").exists()
    )


def main() -> None:
    shim_map = load_map()
    keys = sorted(shim_map, key=len, reverse=True)
    alt = "|".join(re.escape(k) for k in keys)
    from_pat = re.compile(rf"\bfrom\s+({alt})(\.[\w.]*)?\s+import\b")
    # Do not match 'import' inside 'from X import Y'
    import_pat = re.compile(rf"(?<!from )\bimport\s+({alt})\b")

    def repl_from(m: re.Match) -> str:
        return f"from {shim_map[m.group(1)]}{m.group(2) or ''} import"

    def repl_import(m: re.Match) -> str:
        return f"import {shim_map[m.group(1)]}"

    changed = 0
    still_missing: dict[str, list[str]] = {}
    from_re = re.compile(r"^\s*from\s+([\w.]+)\s+import\b", re.M)

    for path in BACKEND.rglob("*.py"):
        if any(p in SKIP for p in path.parts):
            continue
        if path.name in {"remove_compat_shims.py", "fix_deleted_shim_imports.py"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        new = from_pat.sub(repl_from, text)
        new = import_pat.sub(repl_import, new)
        if new != text:
            path.write_text(new, encoding="utf-8")
            changed += 1
            print(f"REWRITE {path.relative_to(BACKEND)}")
        # report remaining missing core.* imports
        for mod in from_re.findall(new):
            if not mod.startswith("core."):
                continue
            if module_exists(mod):
                continue
            still_missing.setdefault(mod, []).append(str(path.relative_to(BACKEND)))

    print(f"changed={changed}")
    print(f"still_missing={len(still_missing)}")
    for mod in sorted(still_missing)[:50]:
        print(f"  MISSING {mod} <- {still_missing[mod][:3]}")


if __name__ == "__main__":
    main()
