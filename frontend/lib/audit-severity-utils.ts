/** Maps audit category + scenario status to export/UI severity (FAIL only). */

export type AuditSeverityLabel = "High" | "Medium" | "Low" | "NA"

export function getDarkSeverityForCategory(
  category: string | undefined,
  status: string | undefined
): AuditSeverityLabel {
  const normalizedStatus = String(status || "").toUpperCase()
  if (normalizedStatus !== "FAIL") return "NA"

  const normalizedCategory = String(category || "").trim().toLowerCase()
  if (
    normalizedCategory === "tag presence audit" ||
    normalizedCategory === "library validation" ||
    normalizedCategory === "error detection"
  ) {
    return "High"
  }

  if (
    normalizedCategory === "interaction tracking audit" ||
    normalizedCategory === "form & engagement tracking audit" ||
    normalizedCategory === "internal search audit"
  ) {
    return "Medium"
  }

  return "Low"
}
