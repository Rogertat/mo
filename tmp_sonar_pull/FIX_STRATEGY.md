# Fix strategy by rule

## typescript:S3358 (nested ternary)
- Replace nested `a ? b : c ? d : e` with if/else, early returns, or lookup maps / helper functions.
- Prefer readable control flow over clever one-liners.

## python:S1192 (duplicated strings)
- Extract repeated string literals (same string 3+ times in a file) into module-level constants.
- Prefer existing constants modules if present; do not invent large shared frameworks.
- Keep user-facing / unique strings inline.

## typescript:S3776 (cognitive complexity)
- Extract nested branches into named helpers; use early returns; flatten deep conditionals.
- Do not change behavior; keep diffs focused on structure.

## typescript:S6606 (prefer ??)
- Replace `x || default` with `x ?? default` only when falsy empty-string/0/false should be preserved.
- Do NOT blindly replace every || — only where Sonar flagged, and where || was used for nullish coalescing.
