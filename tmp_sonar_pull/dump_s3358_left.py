import csv
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
root = pathlib.Path(__file__).resolve().parents[1]
done = set(
    """
frontend/components/audit-results-real.tsx
frontend/components/auto-tag-configure-form.tsx
frontend/components/aep-configure-wizard.tsx
frontend/lib/audit-heal-records.ts
frontend/app/xdr/goals/[id]/page.tsx
frontend/components/gtm-deploy-progress-dialog.tsx
frontend/components/gtm-rollback-progress-dialog.tsx
frontend/components/aep-rollback-progress-dialog.tsx
frontend/components/audit-loading.tsx
frontend/lib/define-goals-contract.ts
frontend/lib/launch-connect-options.ts
frontend/lib/page-scan-results.ts
frontend/lib/api-config.ts
frontend/components/ui/progress.tsx
frontend/lib/audit-reaudit-dialog-types.ts
frontend/lib/audit-heal-scope.ts
frontend/lib/audit-auto-heal-service.ts
frontend/e2e/audit.spec.ts
frontend/components/audit-depth-dialog.tsx
frontend/components/gtm-configure-wizard.tsx
frontend/components/launch-configure-wizard.tsx
frontend/app/audit-trends/page.tsx
frontend/lib/deep-scan-results.ts
frontend/lib/audit-interaction-utils.ts
frontend/components/identity-namespace-selector.tsx
frontend/components/configuration/integrations.tsx
frontend/components/url-list-audit-dialog.tsx
frontend/app/auto-tag/process/[id]/page.tsx
frontend/e2e/audit-multi-platform.spec.ts
frontend/components/interaction-management/interaction-management-page.tsx
frontend/components/onboarding/onboarding-stepper.tsx
frontend/components/onboarding/onboarding-wizard.tsx
frontend/lib/tag-scan-results.ts
frontend/components/launcher-choice-dialog.tsx
frontend/components/ui/aep-configure-wizard-stepper.tsx
frontend/app/schedule/page.tsx
""".strip().splitlines()
)
by_file: dict[str, list[int]] = {}
with open(root / "tmp_sonar_pull/issues_typescript_S3358.csv", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        c = row["component"]
        if c in done:
            continue
        by_file.setdefault(c, []).append(int(row["line"]))

out = root / "tmp_sonar_pull/_s3358_left.txt"
with open(out, "w", encoding="utf-8") as outf:
    for component, lines in sorted(by_file.items(), key=lambda x: -len(x[1])):
        path = root / component
        src = path.read_text(encoding="utf-8").splitlines()
        outf.write(f"\n========== {component} ({len(lines)}) ==========\n")
        for ln in sorted(set(lines)):
            start = max(0, ln - 4)
            end = min(len(src), ln + 8)
            outf.write(f"\n--- {ln} ---\n")
            for i in range(start, end):
                mark = ">>>" if i + 1 == ln else "   "
                outf.write(f"{mark}{i + 1}: {src[i]}\n")
print("wrote", out, "issues", sum(len(v) for v in by_file.values()))
