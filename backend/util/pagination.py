"""Shared list-pagination helpers for API responses."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple


DEFAULT_PAGE_SIZE = 10
MAX_PAGE_SIZE = 100


def normalize_page_params(
    page: Optional[int] = None,
    page_size: Optional[int] = None,
    *,
    default_page_size: int = DEFAULT_PAGE_SIZE,
    max_page_size: int = MAX_PAGE_SIZE,
) -> Tuple[int, int, int]:
    """Return (page, page_size, offset) with safe defaults."""
    safe_page = int(page) if page is not None else 1
    if safe_page < 1:
        safe_page = 1

    safe_size = int(page_size) if page_size is not None else default_page_size
    if safe_size < 1:
        safe_size = default_page_size
    if safe_size > max_page_size:
        safe_size = max_page_size

    offset = (safe_page - 1) * safe_size
    return safe_page, safe_size, offset


def pagination_meta(
    *,
    total_count: int,
    page: int,
    page_size: int,
) -> Dict[str, Any]:
    total = max(0, int(total_count))
    size = max(1, int(page_size))
    total_pages = max(1, (total + size - 1) // size) if total else 1
    safe_page = int(page)
    return {
        "count": total,
        "total_records": total,
        "page": safe_page,
        "page_size": size,
        "total_pages": total_pages,
        "has_next": safe_page < total_pages,
        "has_previous": safe_page > 1 and total > 0,
    }
