import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
dirs = [ROOT / "services", ROOT / "repositories"]
pattern = re.compile(
    r"^from (core(?:\.[a-zA-Z0-9_]+)+|db\.query(?:\.[a-zA-Z0-9_]+)+) import \*  # noqa: F401,F403\s*$"
)
updated = []
for base in dirs:
    for path in base.rglob("*.py"):
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        match = pattern.match(text.strip())
        if not match:
            continue
        module = match.group(1)
        new_text = (
            "from util.module_mirror import mirror_module\n\n"
            f'mirror_module(globals(), "{module}")\n'
        )
        if text != new_text:
            path.write_text(new_text, encoding="utf-8", newline="\n")
            updated.append(str(path))
print(f"Updated {len(updated)} stub files")
