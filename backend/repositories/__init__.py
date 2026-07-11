"""Compat package — prefer ``db.query.*_queries``. Deleted after Step 1.10."""
from db.query.autotag_config_queries import (
    close_read_session,
    find_config_by_implementation_id,
    is_transient_db_error,
    persist_schema_details_fresh_session,
    persist_schema_details_on_session,
)

__all__ = [
    "close_read_session",
    "find_config_by_implementation_id",
    "is_transient_db_error",
    "persist_schema_details_fresh_session",
    "persist_schema_details_on_session",
]
