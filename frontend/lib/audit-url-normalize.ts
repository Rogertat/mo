/**
 * Canonical URL normalization for audit results grouping.
 * Mirrors backend ComprehensiveAuditService._normalize_url / normalize_audit_url.
 */

const LOCALHOST_HOSTS = new Set(["localhost", "127.0.0.1", "::1", "0.0.0.0"])

function extractHostname(value: string): string {
  const raw = String(value ?? "").trim().toLowerCase()
  if (!raw) return ""
  try {
    if (raw.includes("://")) {
      return new URL(raw).hostname.toLowerCase()
    }
  } catch {
    // fall through to bare host parsing
  }
  return raw.split("/")[0]?.split(":")[0]?.split("@").pop() ?? ""
}

export function isLocalhostHost(value?: string): boolean {
  const host = extractHostname(String(value ?? ""))
  if (!host) return false
  if (LOCALHOST_HOSTS.has(host)) return true
  return host.startsWith("127.")
}

/** Add http(s):// when missing; localhost dev servers use http. */
export function ensureScanUrl(raw: string): string {
  const value = raw.trim()
  if (!value) return value
  if (value.startsWith("http://") || value.startsWith("https://")) return value
  return `${isLocalhostHost(value) ? "http" : "https"}://${value}`
}

export type ScanUrlValidation =
  | { ok: true; url: string }
  | { ok: false; error: string }

/**
 * Client-side gate for Diagnose / Quick Scan: reject empty and clearly invalid hosts
 * before creating a project or calling the scan API.
 */
export function validateScanUrlInput(raw: string): ScanUrlValidation {
  const trimmed = String(raw ?? "").trim()
  if (!trimmed) {
    return { ok: false, error: "Please enter a domain URL" }
  }
  if (/\s/.test(trimmed)) {
    return {
      ok: false,
      error: "URL cannot contain spaces. Enter a valid domain like example.com.",
    }
  }

  const withScheme = ensureScanUrl(trimmed)
  let parsed: URL
  try {
    parsed = new URL(withScheme)
  } catch {
    return {
      ok: false,
      error: "Please enter a valid domain URL (e.g. example.com)",
    }
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    return { ok: false, error: "URL must use http or https" }
  }

  const host = parsed.hostname.toLowerCase()
  if (!host) {
    return {
      ok: false,
      error: "Please enter a valid domain URL (e.g. example.com)",
    }
  }

  if (isLocalhostHost(host)) {
    return { ok: true, url: withScheme }
  }

  const isIpv4 = /^\d{1,3}(\.\d{1,3}){3}$/.test(host)
  if (isIpv4) {
    return { ok: true, url: withScheme }
  }

  if (
    !host.includes(".") ||
    host.startsWith(".") ||
    host.endsWith(".") ||
    host.includes("..") ||
    !/^[a-z0-9.-]+$/i.test(host)
  ) {
    return {
      ok: false,
      error: "Please enter a valid domain URL (e.g. example.com)",
    }
  }

  return { ok: true, url: withScheme }
}

export function normalizeAuditUrl(raw?: string): string {
  try {
    let u = String(raw ?? "").trim()
    if (!u) return "/"
    const localhost = isLocalhostHost(u)
    if (!u.startsWith("http://") && !u.startsWith("https://")) {
      u = `${localhost ? "http" : "https"}://${u}`
    } else if (u.startsWith("http://") && !localhost) {
      u = `https://${u.slice("http://".length)}`
    }
    const parsed = new URL(u)
    const scheme = isLocalhostHost(parsed.hostname) ? "http" : "https"
    const host = parsed.hostname.replace(/^www\./, "").toLowerCase()
    let path = parsed.pathname || "/"
    if (path !== "/" && path.endsWith("/")) path = path.slice(0, -1)
    const port = parsed.port ? `:${parsed.port}` : ""
    return `${scheme}://${host}${port}${path}`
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
