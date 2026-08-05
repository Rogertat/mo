"""Thin CDP session wrapper."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class CdpSession:
    lease_id: int
    browser: Any
    tab: Any
