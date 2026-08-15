import csv
from pathlib import Path

rows = list(csv.DictReader(open("tmp_sonar_pull/issues_typescript_S3776.csv", encoding="utf-8")))
priority = [
    "frontend/components/audit-results-real.tsx",
    "frontend/components/auto-tag-configure-form.tsx",
    "frontend/app/xdr/goals/[id]/page.tsx",
    "frontend/components/audit-dashboard.tsx",
    "frontend/components/new-login.tsx",
    "frontend/app/approvals/page.tsx",
    "frontend/app/page.tsx",
    "frontend/lib/audit-adobe-heal-validation.ts",
    "frontend/lib/audit-interaction-filter-config.ts",
    "frontend/components/adobe-launch-configure-section.tsx",
    "frontend/app/audit/environments/page.tsx",
    "frontend/e2e/audit.spec.ts",
]
for r in rows:
    if r["component"] in priority:
        msg = r["message"]
        cc = msg.split("from ")[1].split(" ")[0] if "from " in msg else "?"
        print(f"{r['component']}:{r['line']} CC={cc}")
