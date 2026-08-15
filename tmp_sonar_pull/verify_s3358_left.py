"""Verify each leftover CSV S3358 location no longer has nested ternaries."""
import csv
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
root = pathlib.Path(__file__).resolve().parents[1]

# All files that were in the leftover set at start of this pass
targets = {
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
}

by_file: dict[str, list[int]] = {}
with open(root / "tmp_sonar_pull/issues_typescript_S3358.csv", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        c = row["component"]
        if c in targets:
            by_file.setdefault(c, []).append(int(row["line"]))

nested_re = re.compile(
    r"\?[^?;{}\n]*(?:\n[^?;{}]*){0,8}:[^?;{}\n]*(?:\n[^?;{}]*){0,8}\?"
)

leftovers = []
for component, lines in sorted(by_file.items()):
    path = root / component
    src = path.read_text(encoding="utf-8").splitlines()
    for ln in sorted(set(lines)):
        start = max(0, ln - 6)
        end = min(len(src), ln + 10)
        window = "\n".join(src[start:end])
        cleaned = window.replace("??", "  ").replace("?.", "  ")
        # strip strings roughly
        cleaned = re.sub(r'("([^"\\]|\\.)*"|\'([^\'\\]|\\.)*\'|`([^`\\]|\\.)*`)', '""', cleaned)
        if nested_re.search(cleaned) or (
            cleaned.count("?") >= 2
            and re.search(r"\?[^?]*:[^?]*\?", cleaned.replace("\n", " "))
        ):
            leftovers.append((component, ln, src[ln - 1].strip()[:120] if ln <= len(src) else "?"))

print(f"checked {sum(len(v) for v in by_file.values())} CSV locations across {len(by_file)} files")
print(f"possible leftovers: {len(leftovers)}")
for c, ln, snip in leftovers:
    print(f"  {c}:{ln} :: {snip}")
