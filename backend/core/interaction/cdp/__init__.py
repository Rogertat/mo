"""CDP interaction helpers."""

from core.interaction.cdp.inventory import (
    build_cdp_inventory_id,
    build_cdp_inventory_item,
)
from core.interaction.cdp.locators import build_cdp_locator

__all__ = [
    "build_cdp_inventory_id",
    "build_cdp_inventory_item",
    "build_cdp_locator",
]
