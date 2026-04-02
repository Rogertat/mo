/** Maps dashboard analytics tool label to Python validate-sync validation_type. */
export function analyticsToolToValidationType(
  analyticsTool: string | undefined,
): "gtm" | "adobe" {
  const t = (analyticsTool ?? "").trim().toLowerCase()
  if (!t) {
    return "adobe"
  }
  if (t.includes("google tag manager") || t.includes("gtm")) {
    return "gtm"
  }
  return "adobe"
}
