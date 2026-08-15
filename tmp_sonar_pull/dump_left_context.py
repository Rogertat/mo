"""List CSV S3358 rows for the leftover target files."""
import csv
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
root = pathlib.Path(__file__).resolve().parents[1]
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
rows = []
with open(root / "tmp_sonar_pull/issues_typescript_S3358.csv", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        if row["component"] in targets:
            rows.append((row["component"], int(row["line"])))
for c, ln in sorted(rows):
    path = root / c
    lines = path.read_text(encoding="utf-8").splitlines()
    # show ±3 lines around CSV line (or nearest if drifted)
    start = max(0, ln - 4)
    end = min(len(lines), ln + 4)
    print(f"\n===== {c}:{ln} =====")
    for i in range(start, end):
        mark = ">>" if i + 1 == ln else "  "
        print(f"{mark}{i+1}: {lines[i]}")
print(f"\nTOTAL_CSV_ROWS={len(rows)}")
