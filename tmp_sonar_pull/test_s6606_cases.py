import sys
sys.path.insert(0, "tmp_sonar_pull")
from fix_s6606 import replace_ors

cases = [
    (".map((key) => labelByKey.get(key) || key)", True),
    ("industries.find((industry) => industry.name.toLowerCase() === 'other') || industries[0]", True),
    ("return httpPrefix?.[1]?.trim() || text", True),
    ("if (!healImplementationId || !allRequests?.length) return true;", True),
    ("const port = import.meta.env.VITE_API_PORT || import.meta.env.VITE_BACKEND_PORT || '8000'", False),
    ("event.action !== 'healed' ||", True),
    ("if (backendRolledBack || !prior?.rolledBack) return false", True),
    ("issueTypes: record.issueTypes || [],", False),
]
for line, chains in cases:
    out, n = replace_ors(line, allow_chains=chains)
    print(n, "chains", chains)
    print("  IN ", line)
    print("  OUT", out)
    print("---")
