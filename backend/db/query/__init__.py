"""SQLModel query helpers — one module per domain (architecture §15.4).

Import from concrete modules, e.g. ``from db.query.project_queries import list_projects``.
Avoid importing this package for side effects — eager re-exports create circular imports.
"""
