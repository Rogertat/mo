"""Compat shim — Pydantic DTOs live under ``models/*_schemas.py``.

Keep until Step 2.8. Prefer ``from models.<domain>_schemas import ...``.
Re-exports ``models`` so legacy ``from schemas import ...`` keeps working
(including symbols that domain ``__all__`` lists omit).
"""
from models import *  # noqa: F401,F403
