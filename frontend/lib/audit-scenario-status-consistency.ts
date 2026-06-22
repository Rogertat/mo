/**
 * Detect when audit scenario PASS/WARN status contradicts details or evidence.
 * Mirrors backend/services/audit_scenario_status_consistency.py.
 */

const PASS_CONTRADICTION_RULES: Readonly<Record<string, readonly RegExp[]>> = {
  adobe_analytics_beacons: [
    /no adobe analytics beacons found/i,
    /found 0 adobe analytics beacons/i,
  ],
  rsid_detection: [/no rsid found/i],
  pagename_detection: [/no pagename found/i],
}

function textBlob(details?: string | null, evidence?: readonly string[] | null): string {
  const parts: string[] = []
  const det = String(details || "").trim()
  if (det) parts.push(det)
  for (const item of evidence || []) {
    const text = String(item || "").trim()
    if (text) parts.push(text)
  }
  return parts.join("\n")
}

export function passStatusContradictsDetails(
  scenarioId: string,
  status: string,
  details?: string | null,
  evidence?: readonly string[] | null
): boolean {
  const normalizedStatus = String(status || "").trim().toUpperCase()
  if (normalizedStatus !== "PASS" && normalizedStatus !== "WARN") {
    return false
  }

  const sid = String(scenarioId || "").trim().toLowerCase()
  const patterns = PASS_CONTRADICTION_RULES[sid]
  if (!patterns?.length) return false

  const blob = textBlob(details, evidence)
  if (!blob.trim()) return false

  return patterns.some((pattern) => pattern.test(blob))
}

export function effectiveScenarioStatus(
  scenarioId: string,
  status: string,
  details?: string | null,
  evidence?: readonly string[] | null
): string {
  const current = String(status || "").trim().toUpperCase() || "UNKNOWN"
  if (passStatusContradictsDetails(scenarioId, current, details, evidence)) {
    return "FAIL"
  }
  return current
}
