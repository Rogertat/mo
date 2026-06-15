/** Detect whether a project has a saved GTM deploy configuration (enables Auto Heal). */

export function isGtmConfigurationSaved(res: unknown): boolean {
  const latest = (res as { configurations?: Array<{ auto_tag_schema_details?: unknown }> })
    ?.configurations?.[0]
  if (!latest) return false

  let schema: Record<string, unknown> | null = null
  const raw = latest.auto_tag_schema_details
  if (typeof raw === "string") {
    try {
      schema = JSON.parse(raw) as Record<string, unknown>
    } catch {
      return false
    }
  } else if (raw && typeof raw === "object") {
    schema = raw as Record<string, unknown>
  }
  if (!schema) return false

  const hasContainer = Boolean(
    String(schema.gtm_container_id || "").trim() ||
      String(schema.gtm_container_name || "").trim()
  )
  const hasWorkspace = Boolean(
    String(schema.gtm_workspace_id || "").trim() ||
      String(schema.gtm_workspace_name || "").trim()
  )

  return !!(
    String(schema.gtm_client_id || "").trim() &&
    String(schema.gtm_refresh_token || "").trim() &&
    String(schema.gtm_measurement_id || "").trim() &&
    hasContainer &&
    hasWorkspace
  )
}

export const GTM_OAUTH_RETURN_AUDIT_URL_KEY = "gtm_oauth_return_audit_url"
export const GTM_OAUTH_RESUME_STEP2_KEY = "gtm_oauth_resume_step2"

const GTM_SESSION_KEYS = [
  "autotag_gtm_account_id",
  "autotag_gtm_container_id",
  "autotag_gtm_container_name",
  "autotag_gtm_workspace_id",
  "autotag_gtm_workspace_name",
  "autotag_gtm_client_id",
  "autotag_gtm_client_secret",
  "autotag_gtm_refresh_token",
  "autotag_gtm_measurement_id",
  "autotag_gtm_web_container_public_id",
  "autotag_gtm_server_tagging_url",
  "gtm_oauth_pending_result",
  "gtm_oauth_return_project_id",
  GTM_OAUTH_RETURN_AUDIT_URL_KEY,
  "gtm_oauth_draft_creds",
  GTM_OAUTH_RESUME_STEP2_KEY,
] as const

export const GTM_CONNECT_RESUME_PARAM = "openGtmConnect"

/** Add flag so audit page reopens the GTM connect dialog after Google OAuth redirect. */
export function appendGtmConnectResumeParam(url: string): string {
  const trimmed = String(url || "").trim()
  if (!trimmed) return "/audit?openGtmConnect=1"
  try {
    const parsed = new URL(trimmed, window.location.origin)
    parsed.searchParams.set(GTM_CONNECT_RESUME_PARAM, "1")
    return `${parsed.pathname}${parsed.search}${parsed.hash}`
  } catch {
    const join = trimmed.includes("?") ? "&" : "?"
    return `${trimmed}${join}${GTM_CONNECT_RESUME_PARAM}=1`
  }
}

export type GtmOAuthResumeStep2 = {
  project_id: number
  refresh_token: string
  client_id?: string
  client_secret?: string
  gtm_deploy_side?: "client" | "server"
}

export function saveGtmOAuthResumeStep2(data: GtmOAuthResumeStep2): void {
  try {
    sessionStorage.setItem(GTM_OAUTH_RESUME_STEP2_KEY, JSON.stringify(data))
  } catch {
    // ignore storage errors
  }
}

export function peekGtmOAuthResumeStep2(projectId: number): GtmOAuthResumeStep2 | null {
  try {
    const raw = sessionStorage.getItem(GTM_OAUTH_RESUME_STEP2_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as GtmOAuthResumeStep2
    if (Number(parsed.project_id) !== projectId) return null
    if (!String(parsed.refresh_token || "").trim()) return null
    return parsed
  } catch {
    return null
  }
}

export function clearGtmOAuthResumeStep2(): void {
  try {
    sessionStorage.removeItem(GTM_OAUTH_RESUME_STEP2_KEY)
  } catch {
    // ignore storage errors
  }
}

/** Project id from OAuth pending/resume session (when audit URL lacks projectId). */
export function peekGtmOAuthResumeProjectId(): number | null {
  try {
    const resumeRaw = sessionStorage.getItem(GTM_OAUTH_RESUME_STEP2_KEY)
    if (resumeRaw) {
      const resume = JSON.parse(resumeRaw) as { project_id?: number }
      if (typeof resume.project_id === "number" && Number.isFinite(resume.project_id)) {
        return resume.project_id
      }
    }
    const pendingRaw = sessionStorage.getItem("gtm_oauth_pending_result")
    if (pendingRaw) {
      const pending = JSON.parse(pendingRaw) as { project_id?: number }
      if (typeof pending.project_id === "number" && Number.isFinite(pending.project_id)) {
        return pending.project_id
      }
    }
  } catch {
    // ignore parse errors
  }
  return null
}

export function shouldResumeGtmConnectDialog(projectId: number): boolean {
  if (typeof window === "undefined" || !Number.isFinite(projectId)) return false
  try {
    const params = new URLSearchParams(window.location.search)
    if (params.get(GTM_CONNECT_RESUME_PARAM) === "1") return true
  } catch {
    // ignore
  }
  return (
    hasGtmOAuthPendingForProject(projectId) ||
    Boolean(peekGtmOAuthResumeStep2(projectId))
  )
}

export function hasGtmOAuthPendingForProject(projectId: number): boolean {
  try {
    const raw = sessionStorage.getItem("gtm_oauth_pending_result")
    if (!raw) return false
    const parsed = JSON.parse(raw) as { project_id?: number; refresh_token?: string }
    return (
      Number(parsed.project_id) === projectId &&
      Boolean(String(parsed.refresh_token || "").trim())
    )
  } catch {
    return false
  }
}

/** Remember audit results URL so GTM OAuth can return here after Google consent. */
export function storeGtmOAuthAuditReturnUrl(url: string): void {
  try {
    const trimmed = String(url || "").trim()
    if (trimmed) {
      sessionStorage.setItem(
        GTM_OAUTH_RETURN_AUDIT_URL_KEY,
        appendGtmConnectResumeParam(trimmed)
      )
    }
  } catch {
    // ignore storage errors
  }
}

export function consumeGtmOAuthAuditReturnUrl(): string | null {
  try {
    const raw = sessionStorage.getItem(GTM_OAUTH_RETURN_AUDIT_URL_KEY)
    sessionStorage.removeItem(GTM_OAUTH_RETURN_AUDIT_URL_KEY)
    return raw?.trim() || null
  } catch {
    return null
  }
}

export function peekGtmOAuthAuditReturnUrl(): string | null {
  try {
    const raw = sessionStorage.getItem(GTM_OAUTH_RETURN_AUDIT_URL_KEY)
    return raw?.trim() || null
  } catch {
    return null
  }
}

/** Clear GTM OAuth and configuration values from browser session storage. */
export function clearGtmSessionData(): void {
  try {
    GTM_SESSION_KEYS.forEach((key) => sessionStorage.removeItem(key))
  } catch {
    // ignore storage errors
  }
}
