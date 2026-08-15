/** Backend audit_type ids accepted by Manual Diagnose / schedules. */
export type BackendAuditType = "launch" | "gtm" | "aep_websdk"

export type FrontendAuditType = "adobe_launch" | "gtm" | "aep_websdk"

/**
 * Normalize any UI/API alias to the backend platform id.
 * GTM must stay `gtm` (never Launch) when the user selected GTM.
 */
export function toBackendAuditType(
  type: unknown,
  fallback: BackendAuditType = "launch"
): BackendAuditType {
  const raw = String(type ?? "")
    .trim()
    .toLowerCase()
    .replace(/[\s-]+/g, "_")
  if (!raw) return fallback
  if (
    raw === "gtm" ||
    raw === "ga4" ||
    raw === "google_tag_manager" ||
    raw === "googletagmanager" ||
    raw.includes("google_tag_manager")
  ) {
    return "gtm"
  }
  if (
    raw === "aep_websdk" ||
    raw === "aep" ||
    raw === "websdk" ||
    raw === "web_sdk"
  ) {
    return "aep_websdk"
  }
  if (raw.includes("aep") && !raw.includes("adobe_launch")) {
    return "aep_websdk"
  }
  if (
    raw === "launch" ||
    raw === "adobe_launch" ||
    raw === "adobe" ||
    raw === "adobe_analytics" ||
    raw.includes("launch")
  ) {
    return "launch"
  }
  return fallback
}

export function toBackendAuditTypes(types: unknown[]): BackendAuditType[] {
  const seen = new Set<BackendAuditType>()
  const out: BackendAuditType[] = []
  for (const type of types) {
    const backend = toBackendAuditType(type)
    if (!seen.has(backend)) {
      seen.add(backend)
      out.push(backend)
    }
  }
  return out
}

/** Ensure run payloads carry canonical backend platform ids in audit_types. */
export function normalizeAuditRequestPlatforms<
  T extends { audit_type?: string; audit_types?: string[] }
>(request: T): T {
  const next = { ...request }
  if (Array.isArray(next.audit_types) && next.audit_types.length > 0) {
    next.audit_types = toBackendAuditTypes(next.audit_types)
    next.audit_type = next.audit_type
      ? toBackendAuditType(next.audit_type)
      : next.audit_types[0]
  } else if (next.audit_type != null && String(next.audit_type).trim() !== "") {
    const normalized = toBackendAuditType(next.audit_type)
    next.audit_type = normalized
    next.audit_types = [normalized]
  }
  return next
}
