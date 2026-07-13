"""Config-aware Data Layer event matching for audit and heal runtime proof."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set

EVENT_FIELD_KEYS = ("event", "eventKey", "eventName")
GENERIC_EVENT_SUFFIXES = ("interaction", "event", "action", "tracking")


def _normalize_token(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").strip().lower())


def _camel_tokens(name: str) -> List[str]:
    text = str(name or "").strip()
    if not text:
        return []
    parts = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", text)
    return [part.lower() for part in parts if part]


def _first_camel_token(name: str) -> str:
    tokens = _camel_tokens(name)
    return tokens[0] if tokens else _normalize_token(name)


def _is_generic_wrapper_event(name: str) -> bool:
    norm = _normalize_token(name)
    return any(norm.endswith(suffix) for suffix in GENERIC_EVENT_SUFFIXES)


def extract_push_event_names(push: Dict[str, Any]) -> List[str]:
    names: List[str] = []
    for key in EVENT_FIELD_KEYS:
        value = str(push.get(key) or "").strip()
        if value and value not in names:
            names.append(value)
    return names


def infer_datalayer_root(
    *,
    datalayer_root: Optional[str] = None,
    interaction_filter_key: Optional[str] = None,
    event_paths: Optional[List[str]] = None,
    event_key: Optional[str] = None,
) -> str:
    """Resolve the payload root used for interaction-family matching."""
    if datalayer_root and str(datalayer_root).strip():
        return str(datalayer_root).strip()

    for path in event_paths or []:
        root = str(path).split(".", 1)[0].strip()
        if root:
            return root

    key = str(interaction_filter_key or "").strip().lower()
    if key:
        return key.split("_", 1)[0]

    if event_key:
        return _first_camel_token(event_key)
    return ""


def push_has_datalayer_root(push: Dict[str, Any], root: str) -> bool:
    key = str(root or "").strip()
    if not key:
        return True

    candidates = {key}
    if key[:1].isupper():
        candidates.add(key[0].lower() + key[1:])
    elif key:
        candidates.add(key[0].upper() + key[1:])

    for candidate in candidates:
        if candidate not in push:
            continue
        value = push.get(candidate)
        if value is None:
            continue
        if isinstance(value, dict):
            if value:
                return True
            continue
        if str(value).strip():
            return True
    return False


def _events_share_interaction_family(
    expected: str,
    observed: str,
    root: str,
    *,
    interaction_filter_key: Optional[str] = None,
) -> bool:
    exp_tokens = _camel_tokens(expected)
    obs_tokens = _camel_tokens(observed)
    if not exp_tokens or not obs_tokens:
        return False

    root_norm = _normalize_token(root)
    shared: Set[str] = set(exp_tokens) & set(obs_tokens)
    if root_norm and root_norm not in shared:
        return False

    if exp_tokens[0] == obs_tokens[0]:
        if len(exp_tokens) > 1 and len(obs_tokens) > 1 and exp_tokens[1] == obs_tokens[1]:
            return True
        if _is_generic_wrapper_event(observed) or _is_generic_wrapper_event(expected):
            return True
        if len(shared) >= 2:
            return True

    if (
        root_norm
        and root_norm in exp_tokens
        and root_norm in obs_tokens
        and interaction_filter_key
        and root_norm in _normalize_token(interaction_filter_key)
    ):
        return True

    return False


def push_matches_event_key(
    push: Dict[str, Any],
    event_key: str,
    *,
    datalayer_root: Optional[str] = None,
    interaction_filter_key: Optional[str] = None,
    event_paths: Optional[List[str]] = None,
) -> bool:
    """Match a captured push to a configured ``datalayer_event_name``.

    1. Exact / case-insensitive / normalized equality on standard event fields.
    2. Interaction-family match when the push carries the configured datalayer root
       and the observed event belongs to the same interaction family (e.g.
       ``hoverInteraction`` vs ``hoverAnimation`` when root is ``hover``).
    """
    if not isinstance(push, dict):
        return False

    expected = str(event_key or "").strip()
    if not expected:
        return False

    observed_names = extract_push_event_names(push)
    expected_norm = _normalize_token(expected)

    for observed in observed_names:
        if observed.lower() == expected.lower():
            return True
        if _normalize_token(observed) == expected_norm:
            return True

    root = infer_datalayer_root(
        datalayer_root=datalayer_root,
        interaction_filter_key=interaction_filter_key,
        event_paths=event_paths,
        event_key=expected,
    )
    if not root or not push_has_datalayer_root(push, root):
        return False

    for observed in observed_names:
        if _events_share_interaction_family(
            expected,
            observed,
            root,
            interaction_filter_key=interaction_filter_key,
        ):
            return True
    return False


def filter_pushes_matching_event_key(
    pushes: List[Dict[str, Any]],
    event_key: str,
    **match_kwargs: Any,
) -> List[Dict[str, Any]]:
    return [
        push
        for push in pushes
        if isinstance(push, dict)
        and push_matches_event_key(push, event_key, **match_kwargs)
    ]
