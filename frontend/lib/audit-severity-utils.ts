/** Maps audit category + scenario status to export/UI severity (FAIL/WARN only). */

export type AuditSeverityLabel = "High" | "Medium" | "Low" | "NA"

export function getDarkSeverityForCategory(
  category: string | undefined,
  status: string | undefined
): AuditSeverityLabel {
  const normalizedStatus = String(status || "").toUpperCase()
  if (normalizedStatus !== "FAIL" && normalizedStatus !== "WARN" && normalizedStatus !== "ORPHAN") return "NA"

  const normalizedCategory = String(category || "").trim().toLowerCase()
  if (
    normalizedCategory === "tag presence audit" ||
    normalizedCategory === "library validation" ||
    normalizedCategory === "interaction tracking audit"
  ) {
    return "High"
  }

  if (
    normalizedCategory === "error detection" ||
    normalizedCategory === "form & engagement tracking audit" ||
    normalizedCategory === "internal search audit" ||
    normalizedCategory === "tag firing behavior" ||
    normalizedCategory === "tracking stability audit"
  ) {
    return "Medium"
  }

  return "Low"
}
