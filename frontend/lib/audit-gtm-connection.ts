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
  "gtm_oauth_draft_creds",
] as const

/** Clear GTM OAuth and configuration values from browser session storage. */
export function clearGtmSessionData(): void {
  try {
    GTM_SESSION_KEYS.forEach((key) => sessionStorage.removeItem(key))
  } catch {
    // ignore storage errors
  }
}
