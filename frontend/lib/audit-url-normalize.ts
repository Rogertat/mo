/**
 * Canonical URL normalization for audit results grouping.
 * Mirrors backend ComprehensiveAuditService._normalize_url / normalize_audit_url.
 */
export function normalizeAuditUrl(raw?: string): string {
  try {
    let u = String(raw ?? "").trim()
    if (!u) return "/"
    if (!u.startsWith("http://") && !u.startsWith("https://")) {
      u = `https://${u}`
    } else if (u.startsWith("http://")) {
      u = `https://${u.slice("http://".length)}`
    }
    const parsed = new URL(u)
    const host = parsed.hostname.replace(/^www\./, "").toLowerCase()
    let path = parsed.pathname || "/"
    if (path !== "/" && path.endsWith("/")) path = path.slice(0, -1)
    return `https://${host}${path}`
  } catch {
    return raw ?? "/"
  }
}

/** True when two URLs refer to the same audited page after normalization. */
export function auditUrlsEquivalent(a?: string, b?: string): boolean {
  return normalizeAuditUrl(a) === normalizeAuditUrl(b)
}

/** Pick the requested-url bucket that best matches a scenario source URL. */
export function matchScenarioUrlToRequestedBucket(
  scenarioUrl: string,
  requestedUrls: readonly string[]
): string | null {
  const normalized = normalizeAuditUrl(scenarioUrl)
  if (!normalized || normalized === "/") return null

  for (const raw of requestedUrls) {
    const candidate = normalizeAuditUrl(raw)
    if (auditUrlsEquivalent(candidate, normalized)) return candidate
  }

  try {
    const scenarioHost = new URL(normalized).hostname.replace(/^www\./, "").toLowerCase()
    for (const raw of requestedUrls) {
      const candidate = normalizeAuditUrl(raw)
      const host = new URL(candidate).hostname.replace(/^www\./, "").toLowerCase()
      if (host === scenarioHost) return candidate
    }
  } catch {
    // ignore parse errors
  }

  if (requestedUrls.length === 1) {
    return normalizeAuditUrl(requestedUrls[0])
  }

  return null
}
