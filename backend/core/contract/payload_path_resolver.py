"""Resolve dot-paths from observed data layer push payloads (instance-agnostic)."""

from __future__ import annotations

from typing import Any, Dict, List, Set

# Top-level keys that are event identifiers, not data roots.
_EVENT_KEYS = frozenset({"event", "eventkey", "eventname"})


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def extract_leaf_paths(
    payload: Dict[str, Any],
    *,
    prefix: str = "",
    skip_keys: Set[str] | None = None,
) -> List[str]:
    """Return sorted dot-paths for scalar leaves in a data layer push."""
    if not isinstance(payload, dict):
        return []

    ignored = _EVENT_KEYS | {k.lower() for k in (skip_keys or set())}
    paths: List[str] = []
    seen: Set[str] = set()

    def walk(node: Any, path_prefix: str) -> None:
        if not isinstance(node, dict):
            return
        for key, value in node.items():
            key_text = str(key or "").strip()
            if not key_text:
                continue
            if not path_prefix and key_text.lower() in ignored:
                continue
            next_path = f"{path_prefix}.{key_text}" if path_prefix else key_text
            if _is_scalar(value):
                if next_path not in seen:
                    seen.add(next_path)
                    paths.append(next_path)
            elif isinstance(value, dict):
                walk(value, next_path)

    walk(payload, prefix)
    return sorted(paths)


def infer_datalayer_root(paths: List[str], push: Dict[str, Any]) -> str:
    """Pick the primary data root from paths or top-level push keys."""
    for path in paths:
        root = str(path).split(".", 1)[0].strip()
        if root and root.lower() not in _EVENT_KEYS:
            return root

    for key in push:
        key_text = str(key or "").strip()
        if not key_text or key_text.lower() in _EVENT_KEYS:
            continue
        value = push.get(key)
        if isinstance(value, dict) and value:
            return key_text
    return ""


def humanize_path_segment(segment: str) -> str:
    """Turn camelCase / snake_case path segment into a dimension label."""
    text = str(segment or "").strip()
    if not text:
        return "Field"
    normalized = text.replace("_", " ")
    chars: List[str] = []
    for index, char in enumerate(normalized):
        if char.isupper() and index > 0 and normalized[index - 1] != " ":
            chars.append(" ")
        chars.append(char)
    label = "".join(chars).strip()
    return label[:1].upper() + label[1:] if label else "Field"


def resolve_datalayer_field_path(datalayer_root: str, field_path: str) -> str:
    """Return a canonical dot-path for a contract field (avoid double root prefix)."""
    root = str(datalayer_root or "").strip()
    path = str(field_path or "").strip()
    if not path:
        return root
    if not root:
        return path
    root_lower = root.lower()
    path_lower = path.lower()
    if path_lower == root_lower:
        return path
    prefix = f"{root_lower}."
    if path_lower.startswith(prefix):
        return path
    return f"{root}.{path}"


def paths_to_dimension_mappings(paths: List[str]) -> List[Dict[str, str]]:
    """Build dimension_mappings from observed dot-paths."""
    mappings: List[Dict[str, str]] = []
    seen: Set[str] = set()
    for path in paths:
        text = str(path or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        segment = text.rsplit(".", 1)[-1]
        mappings.append(
            {
                "name": humanize_path_segment(segment),
                "data_layer_path": text,
            }
        )
    return mappings
