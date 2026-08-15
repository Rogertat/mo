from pathlib import Path
import re

# Extract helpers above Dashboard for page.tsx scan poll DNS + tool resolution
path = Path("frontend/app/page.tsx")
text = path.read_text(encoding="utf-8")

helper = r'''
function isDnsDomainErrorMessage(errorMessage: string): boolean {
  const lower = errorMessage.toLowerCase()
  return (
    lower.includes("name not resolved") ||
    lower.includes("err_name_not_resolved") ||
    (lower.includes("domain") && lower.includes("could not be found")) ||
    lower.includes("dns")
  )
}

function resolveAuditTypesFromDetectedTool(resolvedAnalyticsTool: string, isWebSdk: boolean): {
  detectedAuditType: "adobe_launch" | "aep_websdk" | "gtm"
  selectedAnalyticsType: "adobe_analytics" | "aep_websdk"
} {
  const resolvedLower = resolvedAnalyticsTool.toLowerCase()
  if (resolvedLower.includes("experience platform web sdk")) {
    return { detectedAuditType: "aep_websdk", selectedAnalyticsType: "aep_websdk" }
  }
  if (
    resolvedLower.includes("google tag manager") ||
    resolvedLower === "google analytics"
  ) {
    return { detectedAuditType: "gtm", selectedAnalyticsType: "adobe_analytics" }
  }
  return {
    detectedAuditType: isWebSdk ? "aep_websdk" : "adobe_launch",
    selectedAnalyticsType: isWebSdk ? "aep_websdk" : "adobe_analytics",
  }
}

'''

# Insert before export default function Dashboard
marker = "export default function Dashboard()"
idx = text.find(marker)
assert idx > 0
if "function isDnsDomainErrorMessage" not in text:
    text = text[:idx] + helper + text[idx:]

# Replace isDnsError inline blocks with helper calls
text = text.replace(
    """            const isDnsError = (
              errorMessage.toLowerCase().includes('name not resolved') ||
              errorMessage.toLowerCase().includes('err_name_not_resolved') ||
              errorMessage.toLowerCase().includes('domain') && errorMessage.toLowerCase().includes('could not be found') ||
              errorMessage.toLowerCase().includes('dns')
            );""",
    "            const isDnsError = isDnsDomainErrorMessage(errorMessage);",
)
text = text.replace(
    """          const isDnsError = (
            errorMessage.toLowerCase().includes('name not resolved') ||
            errorMessage.toLowerCase().includes('err_name_not_resolved') ||
            errorMessage.toLowerCase().includes('domain') && errorMessage.toLowerCase().includes('could not be found') ||
            errorMessage.toLowerCase().includes('dns')
          );""",
    "          const isDnsError = isDnsDomainErrorMessage(errorMessage);",
)

# Replace the resolvedLower block
old_resolve = """              const resolvedLower = resolvedAnalyticsTool.toLowerCase();
              if (resolvedLower.includes("experience platform web sdk")) {
                setDetectedAuditType("aep_websdk");
                setSelectedAnalyticsType("aep_websdk");
              } else if (
                resolvedLower.includes("google tag manager") ||
                resolvedLower === "google analytics"
              ) {
                setDetectedAuditType("gtm");
                setSelectedAnalyticsType("adobe_analytics");
              } else {
                setDetectedAuditType(isWebSdk ? "aep_websdk" : "adobe_launch");
                setSelectedAnalyticsType(isWebSdk ? "aep_websdk" : "adobe_analytics");
              }"""

new_resolve = """              const resolvedTypes = resolveAuditTypesFromDetectedTool(
                resolvedAnalyticsTool,
                isWebSdk
              );
              setDetectedAuditType(resolvedTypes.detectedAuditType);
              setSelectedAnalyticsType(resolvedTypes.selectedAnalyticsType);"""

if old_resolve not in text:
    raise SystemExit("resolve block not found")
text = text.replace(old_resolve, new_resolve)

path.write_text(text, encoding="utf-8")
print("page.tsx helpers OK")
