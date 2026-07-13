"""Rewrite leftover string patch targets for deleted shims."""
from __future__ import annotations

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
SKIP = {"venv1", ".git", "__pycache__", "scripts", ".cache", "logs"}

REPLACEMENTS = [
    ("autotag_main.", "core.deploy.orchestrator."),
    ('"autotag_main"', '"core.deploy.orchestrator"'),
    ("'autotag_main'", "'core.deploy.orchestrator'"),
    ('patch("logging_config.', 'patch("monitoring.logging_config.'),
    ("patch('logging_config.", "patch('monitoring.logging_config."),
    ('"logging_config.', '"monitoring.logging_config.'),
    ("'logging_config.", "'monitoring.logging_config."),
]


def main() -> None:
    n = 0
    for path in BACKEND.rglob("*.py"):
        if any(p in SKIP for p in path.parts):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        new = text
        for old, new_s in REPLACEMENTS:
            new = new.replace(old, new_s)
        new = new.replace(
            "core.deploy.orchestrator.core.deploy.orchestrator.",
            "core.deploy.orchestrator.",
        )
        new = new.replace(
            "monitoring.logging_config.monitoring.logging_config.",
            "monitoring.logging_config.",
        )
        if new != text:
            path.write_text(new, encoding="utf-8")
            n += 1
            print(f"FIXED {path.relative_to(BACKEND)}")
    print(f"files={n}")


if __name__ == "__main__":
    main()
