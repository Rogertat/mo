from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"

BOOTSTRAP = """from pathlib import Path
import sys

_BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from db.migration.db_targets import source_db, target_db  # noqa: E402
"""

FILES = [
    "db/migration/migrate_dev_to_test_db.py",
    "db/migration/migrate_dev_to_test_schema.py",
    "db/migration/migrate_interaction_tables_dev_to_live.py",
    "db/migration/migrate_interaction_tables_dev_to_test.py",
    "db/migration/migrate_retained_tables_dev_to_test.py",
    "db/migration/sync_dev_column_types_to_test.py",
    "db/migration/migrate_dev_to_test_full.py",
]


def ensure_bootstrap(text: str) -> str:
    if "from db.migration.db_targets import" in text:
        return text
    if "from __future__ import annotations" in text:
        return text.replace(
            "from __future__ import annotations\n",
            "from __future__ import annotations\n\n" + BOOTSTRAP + "\n",
            1,
        )
    m = re.match(r'("""[\s\S]*?"""\n)', text)
    if m:
        return m.group(1) + "\n" + BOOTSTRAP + "\n" + text[m.end() :]
    return BOOTSTRAP + "\n" + text


def replace_dicts(text: str) -> str:
    text = re.sub(
        r'(?:# Dev DB[^\n]*\n)?SOURCE_DB\s*(?::\s*dict\[str,\s*Any\])?\s*=\s*\{[^}]*"password"[^}]*\}',
        "SOURCE_DB = source_db()",
        text,
        count=1,
        flags=re.S,
    )
    text = re.sub(
        r'(?:# Test DB[^\n]*\n)?TARGET_DB\s*(?::\s*dict\[str,\s*Any\])?\s*=\s*\{[^}]*"password"[^}]*\}',
        "TARGET_DB = target_db()",
        text,
        count=1,
        flags=re.S,
    )
    text = re.sub(
        r'(?:# Dev DB[^\n]*\n)?SOURCE\s*=\s*\{[^}]*"password"[^}]*\}',
        "SOURCE = source_db()",
        text,
        count=1,
        flags=re.S,
    )
    text = re.sub(
        r'(?:# Test DB[^\n]*\n)?TARGET\s*=\s*\{[^}]*"password"[^}]*\}',
        "TARGET = target_db()",
        text,
        count=1,
        flags=re.S,
    )
    # migrate_dev_to_test_full style with os.getenv defaults containing secrets
    text = re.sub(
        r'(?:# Dev DB[^\n]*\n)?SOURCE_DB\s*(?::\s*dict\[str,\s*Any\])?\s*=\s*\{[^}]*DEV_DB_PASSWORD[^}]*\}',
        "SOURCE_DB = source_db()",
        text,
        count=1,
        flags=re.S,
    )
    text = re.sub(
        r'(?:# Test DB[^\n]*\n)?TARGET_DB\s*(?::\s*dict\[str,\s*Any\])?\s*=\s*\{[^}]*TEST_DB_PASSWORD[^}]*\}',
        "TARGET_DB = target_db()",
        text,
        count=1,
        flags=re.S,
    )
    return text


def main() -> None:
    for rel in FILES:
        path = BACKEND / rel
        text = path.read_text(encoding="utf-8")
        updated = replace_dicts(ensure_bootstrap(text))
        if "source_db()" not in updated and "target_db()" not in updated:
            print("NO REPLACE", rel)
            for i, line in enumerate(text.splitlines(), 1):
                if any(k in line for k in ("password", "SOURCE", "TARGET", "DEV_DB")) and i < 70:
                    print(f"  {i}: {line}")
            continue
        path.write_text(updated, encoding="utf-8")
        print("UPDATED", rel)

    path = BACKEND / "db/migration/run_dashboard_indexes_dev_test.py"
    text = ensure_bootstrap(path.read_text(encoding="utf-8"))
    updated = re.sub(
        r"TARGETS\s*=\s*\[[^\]]*\{[^}]*\"password\"[^}]*\}[^\]]*\{[^}]*\"password\"[^}]*\}[^\]]*\]",
        "TARGETS = [source_db(), target_db()]",
        text,
        count=1,
        flags=re.S,
    )
    if "TARGETS = [source_db()" in updated:
        path.write_text(updated, encoding="utf-8")
        print("UPDATED run_dashboard_indexes_dev_test.py")
    else:
        print("NO REPLACE run_dashboard")
        for i, line in enumerate(text.splitlines(), 1):
            if "password" in line or "TARGETS" in line:
                print(f"  {i}: {line}")


if __name__ == "__main__":
    main()
