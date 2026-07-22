"""Compat shim — scroll depth analysis moved to core.interaction.scroll_engine (Step 1.9.3)."""

from core.interaction.scroll_engine import run_scroll_depth_analysis

__all__ = ["run_scroll_depth_analysis"]
