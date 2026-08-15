#!/usr/bin/env python3
"""Convenience launcher: python run_tag_scan.py [args...]"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow running without installing a package.
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tag_scan.__main__ import main

if __name__ == "__main__":
    raise SystemExit(main())
