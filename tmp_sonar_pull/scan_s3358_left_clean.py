"""Cleaner nested-ternary scan for leftover S3358 target files."""
from __future__ import annotations

import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
root = pathlib.Path(__file__).resolve().parents[1]

TARGETS = [
    "frontend/app/audit/controller/page.tsx",
    "frontend/components/recent-projects-summary.tsx",
    "frontend/lib/audit-interaction-filter-config.ts",
    "frontend/app/approvals/page.tsx",
    "frontend/app/audit/environments/page.tsx",
    "frontend/components/ui/audit-wizard-interaction-picker.tsx",
    "frontend/app/page.tsx",
    "frontend/lib/audit-adobe-heal-validation.ts",
    "frontend/components/adobe-launch-configure-section.tsx",
    "frontend/components/audit-cms-connect-dialog.tsx",
    "frontend/components/audit-dashboard.tsx",
    "frontend/components/new-login.tsx",
    "frontend/e2e/audit-deeplink.spec.ts",
    "frontend/app/settings/interactions/page.tsx",
    "frontend/components/interaction-management/interaction-form-dialog.tsx",
    "frontend/components/onboarding/steps/review-step.tsx",
    "frontend/components/tag-scan-summary.tsx",
    "frontend/app/auto-tag/page.tsx",
    "frontend/app/xdr/page.tsx",
    "frontend/app/xrapper/page.tsx",
    "frontend/e2e/approvals-flow.spec.ts",
    "frontend/components/create-project-form.tsx",
    "frontend/components/interaction-scope-picker.tsx",
    "frontend/components/ui/audit-config-wizard-footer.tsx",
    "frontend/app/audit/page.tsx",
]

STR = re.compile(
    r'("([^"\\]|\\.)*"|\'([^\'\\]|\\.)*\'|`([^`\\]|\\.)*`)',
)
COMMENT = re.compile(r"//.*?$|/\*.*?\*/", re.M | re.S)
# Nested ternary: ? ... : ... ?  (non-greedy, limited span)
NESTED = re.compile(r"\?(?:[^?]|\?(?![?.])){1,300}:(?:[^?]|\?(?![?.])){1,300}\?", re.S)


def clean(src: str) -> str:
    s = COMMENT.sub("", src)
    s = STR.sub('""', s)
    s = s.replace("??", "  ").replace("?.", "  ")
    # TypeScript optional property marker ?: -> neutralize the ?
    s = s.replace("?:", ": ")
    return s


def main() -> None:
    total = 0
    for rel in TARGETS:
        path = root / rel
        raw = path.read_text(encoding="utf-8")
        c = clean(raw)
        hits: list[tuple[int, str]] = []
        for m in NESTED.finditer(c):
            ln = c.count("\n", 0, m.start()) + 1
            orig_lines = raw.splitlines()
            snip = orig_lines[ln - 1].strip()[:120] if ln <= len(orig_lines) else ""
            hits.append((ln, snip))
        # dedupe lines
        seen: set[int] = set()
        uniq = []
        for ln, snip in hits:
            if ln in seen:
                continue
            seen.add(ln)
            uniq.append((ln, snip))
        total += len(uniq)
        print(f"{rel}: {len(uniq)}")
        for ln, snip in uniq:
            print(f"  L{ln}: {snip}")
    print(f"TOTAL_HITS={total}")


if __name__ == "__main__":
    main()
