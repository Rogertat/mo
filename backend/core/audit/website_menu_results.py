"""Group audit scenario ``source_url`` values into a website-menu hierarchy.

Mirrors the "Results by website menu" report shape:
- **Home** — site root only (e.g. ``https://xerago.ai/``)
- **Loans → Personal Loan** — first path segment as section, second as leaf
- Metrics: Accurate / Mistracked / Dark Data / Unutilized (Johari labels)
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from urllib.parse import unquote, urlsplit

from core.audit.issue_counting import normalize_audit_url

# Johari-aligned labels (matches frontend/lib/scenario-status-display.ts).
_STATUS_BUCKET = {
    "PASS": "accurate",
    "WARN": "mistracked",
    "FAIL": "dark_data",
    "ORPHAN": "unutilized",
    "INFO": "not_present",
}

_HOME_PATHS = frozenset(
    {
        "",
        "/",
        "/index",
        "/index.html",
        "/index.htm",
        "/home",
        "/home.html",
        "/home.htm",
        "/default.html",
        "/default.htm",
    }
)


@dataclass
class _PageBucket:
    urls: set = field(default_factory=set)
    interactions: int = 0
    accurate: int = 0
    mistracked: int = 0
    dark_data: int = 0
    unutilized: int = 0
    not_present: int = 0
    unknown: int = 0

    def add_scenario(self, url: str, status: str) -> None:
        self.urls.add(url)
        self.interactions += 1
        bucket = _STATUS_BUCKET.get((status or "").strip().upper())
        if bucket == "accurate":
            self.accurate += 1
        elif bucket == "mistracked":
            self.mistracked += 1
        elif bucket == "dark_data":
            self.dark_data += 1
        elif bucket == "unutilized":
            self.unutilized += 1
        elif bucket == "not_present":
            self.not_present += 1
        else:
            self.unknown += 1

    def merge(self, other: "_PageBucket") -> None:
        self.urls |= other.urls
        self.interactions += other.interactions
        self.accurate += other.accurate
        self.mistracked += other.mistracked
        self.dark_data += other.dark_data
        self.unutilized += other.unutilized
        self.not_present += other.not_present
        self.unknown += other.unknown


def humanize_menu_label(segment: str) -> str:
    """``personal-loan`` / ``credit_cards`` → ``Personal Loan`` / ``Credit Cards``."""
    text = unquote(str(segment or "").strip())
    if not text:
        return "Untitled"
    text = text.replace("-", " ").replace("_", " ")
    parts: List[str] = []
    for token in text.split():
        if not token:
            continue
        # Keep short acronyms (e.g. AI, FAQ) uppercased when already upper.
        if token.isupper() and len(token) <= 4:
            parts.append(token)
        else:
            parts.append(token[:1].upper() + token[1:].lower())
    return " ".join(parts) if parts else "Untitled"


def _path_for_menu(normalized_url: str) -> str:
    parts = urlsplit(normalized_url)
    path = parts.path or "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]
    return path or "/"


def _is_home_path(path: str) -> bool:
    lowered = (path or "/").strip().lower()
    if lowered in _HOME_PATHS:
        return True
    # Single-segment soft home aliases sometimes used as landing pages.
    return lowered in {"/home-page", "/homepage", "/landing"}


def classify_url_menu_path(normalized_url: str) -> Tuple[str, ...]:
    """Return menu path keys for a URL.

    - Home root → ``("home",)``
    - ``/loans/personal-loan/...`` → ``("loans", "personal-loan")``
    - ``/loans`` → ``("loans",)``  (section leaf; no child)
    Deeper segments collapse under the second level (screenshot is 2 deep).
    """
    path = _path_for_menu(normalized_url)

    if _is_home_path(path):
        return ("home",)

    segments = [unquote(s) for s in path.split("/") if s]
    if not segments:
        return ("home",)

    # Ignore common locale / language prefixes so /en/loans/... → loans
    if len(segments) >= 2 and len(segments[0]) in (2, 5) and segments[0].replace("-", "").isalpha():
        maybe_locale = segments[0].lower().replace("_", "-")
        if len(maybe_locale) == 2 or (
            len(maybe_locale) == 5 and maybe_locale[2] == "-"
        ):
            segments = segments[1:]

    if not segments:
        return ("home",)

    section = segments[0].lower()
    if len(segments) == 1:
        return (section,)
    child = segments[1].lower()
    return (section, child)


def _metrics_dict(bucket: _PageBucket, *, include_pages: bool) -> Dict[str, Any]:
    johari = bucket.accurate + bucket.mistracked + bucket.dark_data + bucket.unutilized
    # State distribution uses Johari four (screenshot); Not Present tracked separately.
    dist_total = max(johari, 1)
    out: Dict[str, Any] = {
        "urls": len(bucket.urls),
        "interactions": bucket.interactions,
        "accurate": bucket.accurate,
        "mistracked": bucket.mistracked,
        "dark_data": bucket.dark_data,
        "unutilized": bucket.unutilized,
        "not_present": bucket.not_present,
        "unknown": bucket.unknown,
        "state_distribution": {
            "accurate": round(100.0 * bucket.accurate / dist_total, 1) if johari else 0.0,
            "mistracked": round(100.0 * bucket.mistracked / dist_total, 1) if johari else 0.0,
            "dark_data": round(100.0 * bucket.dark_data / dist_total, 1) if johari else 0.0,
            "unutilized": round(100.0 * bucket.unutilized / dist_total, 1) if johari else 0.0,
        },
    }
    if include_pages:
        out["pages"] = sorted(bucket.urls)
    return out


def _section_subtitle(label: str, children: Sequence[Dict[str, Any]]) -> str:
    if not children:
        return f"{label} pages"
    child_labels = [str(c.get("label") or "") for c in children[:3] if c.get("label")]
    if not child_labels:
        return f"{label} pages"
    joined = ", ".join(child_labels)
    if len(children) > 3:
        joined = f"{joined}, …"
    return joined


def build_website_menu_tree(
    *,
    audit_id: int,
    audit_url: str,
    scenarios: Iterable[Any],
    include_pages: bool = True,
    max_pages_per_node: Optional[int] = None,
) -> Dict[str, Any]:
    """Build nested menu JSON from scenario rows (``source_url`` + ``status``)."""
    home_url = normalize_audit_url(audit_url) if audit_url else ""
    home_host = ""
    if home_url:
        host = urlsplit(home_url).netloc.lower()
        home_host = host[4:] if host.startswith("www.") else host

    # leaf_key -> bucket  where leaf_key is ("home",) or ("loans",) or ("loans","personal-loan")
    leaves: Dict[Tuple[str, ...], _PageBucket] = defaultdict(_PageBucket)

    for scenario in scenarios or []:
        raw_url = getattr(scenario, "source_url", None) or audit_url or ""
        if isinstance(scenario, dict):
            raw_url = scenario.get("source_url") or audit_url or ""
            status = str(scenario.get("status") or "")
        else:
            status = str(getattr(scenario, "status", "") or "")
        if not raw_url:
            continue
        normalized = normalize_audit_url(str(raw_url))
        path_key = classify_url_menu_path(normalized)
        leaves[path_key].add_scenario(normalized, status)

    # Build section → children
    sections: Dict[str, Dict[str, Any]] = {}
    section_buckets: Dict[str, _PageBucket] = defaultdict(_PageBucket)

    for path_key, bucket in leaves.items():
        section = path_key[0]
        section_buckets[section].merge(bucket)

        if section not in sections:
            if section == "home":
                label = "Home"
                subtitle = home_host or humanize_menu_label(section)
            else:
                label = humanize_menu_label(section)
                subtitle = ""
            sections[section] = {
                "key": section,
                "label": label,
                "subtitle": subtitle,
                "children": [],
            }

        if len(path_key) == 1:
            # Leaf is the section itself (e.g. /loans with no child, or Home).
            # Metrics live on the section node; no child row.
            continue

        child_key = path_key[1]
        child_node = {
            "key": f"{section}/{child_key}",
            "label": humanize_menu_label(child_key),
            "subtitle": "",
            **_metrics_dict(bucket, include_pages=include_pages),
            "children": [],
        }
        if include_pages and max_pages_per_node is not None:
            pages = child_node.get("pages") or []
            child_node["pages"] = pages[: max(0, int(max_pages_per_node))]
            child_node["pages_truncated"] = max(0, len(pages) - len(child_node["pages"]))
        sections[section]["children"].append(child_node)

    # Attach aggregated metrics to each section, then sort by URL count desc.
    menu: List[Dict[str, Any]] = []
    all_bucket = _PageBucket()

    for section_key, node in sections.items():
        bucket = section_buckets[section_key]
        all_bucket.merge(bucket)
        # Children: most URLs first, then label for stable ties.
        children = sorted(
            node["children"],
            key=lambda c: (
                -int(c.get("urls") or 0),
                str(c.get("label") or "").lower(),
            ),
        )
        metrics = _metrics_dict(bucket, include_pages=include_pages and not children)
        if include_pages and children:
            # Parent keeps url/interaction totals; page lists live on children.
            metrics.pop("pages", None)
        if include_pages and max_pages_per_node is not None and "pages" in metrics:
            pages = metrics["pages"]
            metrics["pages"] = pages[: max(0, int(max_pages_per_node))]
            metrics["pages_truncated"] = max(0, len(pages) - len(metrics["pages"]))

        if section_key == "home":
            node["subtitle"] = home_host or node.get("subtitle") or "Home"
        elif children:
            node["subtitle"] = _section_subtitle(str(node["label"]), children)
        else:
            node["subtitle"] = node.get("subtitle") or f"{node['label']} pages"

        menu.append(
            {
                **node,
                **metrics,
                "children": children,
            }
        )

    # Top-level sections: most URLs first (descending), label tie-break.
    menu.sort(
        key=lambda n: (
            -int(n.get("urls") or 0),
            str(n.get("label") or "").lower(),
        )
    )

    return {
        "audit_id": audit_id,
        "audit_url": home_url or audit_url,
        "home_host": home_host,
        "totals": _metrics_dict(all_bucket, include_pages=False),
        "menu": menu,
    }


def _label_only_node(node: Dict[str, Any]) -> Dict[str, Any]:
    """Keep key/label (+ nested children labels); drop scores and pages."""
    children_raw = node.get("children") if isinstance(node.get("children"), list) else []
    children = [
        _label_only_node(child)
        for child in children_raw
        if isinstance(child, dict)
    ]
    return {
        "key": node.get("key"),
        "label": node.get("label"),
        "children": children,
    }


def build_website_menu_labels(
    *,
    audit_id: int,
    audit_url: str,
    scenarios: Iterable[Any],
) -> Dict[str, Any]:
    """Labels-only view: section/child names under the domain (no scores/URLs)."""
    tree = build_website_menu_tree(
        audit_id=audit_id,
        audit_url=audit_url,
        scenarios=scenarios,
        include_pages=False,
    )
    return {
        "audit_id": tree["audit_id"],
        "audit_url": tree["audit_url"],
        "home_host": tree["home_host"],
        "labels": [_label_only_node(node) for node in tree["menu"]],
    }


def _normalize_label_query(raw: str) -> str:
    text = unquote(str(raw or "").strip())
    text = text.replace("\\", "/").strip("/")
    return text


def _label_matches(node: Dict[str, Any], query: str) -> bool:
    """Match by menu key, display label, or trailing child segment (case-insensitive)."""
    q = _normalize_label_query(query).lower().replace("_", "-").replace(" ", "-")
    if not q:
        return False
    key = str(node.get("key") or "").strip().lower()
    label = str(node.get("label") or "").strip().lower().replace("_", "-").replace(" ", "-")
    if q == key or q == label:
        return True
    # Allow "personal-loan" to match "loans/personal-loan"
    if "/" not in q and "/" in key and key.endswith(f"/{q}"):
        return True
    # Allow humanized "Personal Loan" already normalized above
    return False


def build_website_menu_label_urls(
    *,
    audit_id: int,
    audit_url: str,
    scenarios: Iterable[Any],
    label: str,
    max_pages: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """URL list for one menu label (section or child).

    ``label`` may be a key (``loans``, ``loans/personal-loan``) or display name
    (``Loans``, ``Personal Loan``). Returns ``None`` when no matching label exists.
    """
    tree = build_website_menu_tree(
        audit_id=audit_id,
        audit_url=audit_url,
        scenarios=scenarios,
        include_pages=True,
        max_pages_per_node=None,
    )

    matched: Optional[Dict[str, Any]] = None
    parent_key: Optional[str] = None
    for section in tree["menu"]:
        if _label_matches(section, label):
            matched = section
            break
        for child in section.get("children") or []:
            if isinstance(child, dict) and _label_matches(child, label):
                matched = child
                parent_key = str(section.get("key") or "")
                break
        if matched is not None:
            break

    if matched is None:
        return None

    # Collect pages: leaf pages, or union of child pages for a parent section.
    pages: List[str] = []
    raw_pages = matched.get("pages")
    if isinstance(raw_pages, list) and raw_pages:
        pages = [str(p) for p in raw_pages]
    else:
        seen = set()
        for child in matched.get("children") or []:
            if not isinstance(child, dict):
                continue
            for page in child.get("pages") or []:
                text = str(page)
                if text not in seen:
                    seen.add(text)
                    pages.append(text)
        pages.sort()

    truncated = 0
    if max_pages is not None and max_pages >= 0 and len(pages) > max_pages:
        truncated = len(pages) - max_pages
        pages = pages[:max_pages]

    children_out: List[Dict[str, Any]] = []
    for child in matched.get("children") or []:
        if not isinstance(child, dict):
            continue
        child_pages = [str(p) for p in (child.get("pages") or [])]
        child_truncated = 0
        if max_pages is not None and max_pages >= 0 and len(child_pages) > max_pages:
            child_truncated = len(child_pages) - max_pages
            child_pages = child_pages[:max_pages]
        children_out.append(
            {
                "key": child.get("key"),
                "label": child.get("label"),
                "urls": child.get("urls"),
                "interactions": child.get("interactions"),
                "accurate": child.get("accurate"),
                "mistracked": child.get("mistracked"),
                "dark_data": child.get("dark_data"),
                "unutilized": child.get("unutilized"),
                "not_present": child.get("not_present"),
                "state_distribution": child.get("state_distribution"),
                "pages": child_pages,
                "pages_truncated": child_truncated,
            }
        )

    return {
        "audit_id": audit_id,
        "audit_url": tree["audit_url"],
        "home_host": tree["home_host"],
        "key": matched.get("key"),
        "label": matched.get("label"),
        "parent_key": parent_key,
        "subtitle": matched.get("subtitle") or "",
        "urls": matched.get("urls"),
        "interactions": matched.get("interactions"),
        "accurate": matched.get("accurate"),
        "mistracked": matched.get("mistracked"),
        "dark_data": matched.get("dark_data"),
        "unutilized": matched.get("unutilized"),
        "not_present": matched.get("not_present"),
        "unknown": matched.get("unknown"),
        "state_distribution": matched.get("state_distribution"),
        "pages": pages,
        "pages_truncated": truncated,
        "children": children_out,
    }
