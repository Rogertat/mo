import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config"
import { asString } from "@/lib/as-string"

const LAUNCH_PROPERTY_PLACEHOLDER_PREFIX = "mock_property_"
const HEAL_CONNECTION_LOG = "[heal-connection]"

function logAdobeHealConnection(
  message: string,
  details?: Record<string, unknown>
): void {
  if (details) {
    console.info(HEAL_CONNECTION_LOG, "adobe_launch", message, details)
  } else {
    console.info(HEAL_CONNECTION_LOG, "adobe_launch", message)
  }
}

export type AdobeLaunchAutotagConfiguration = {
  id?: number
  auto_tag_schema_details?: unknown
}

export function normalizeLaunchPropertyId(value: unknown): string {
  return asString(value)
}

/** True when value is a Reactor property id (not an app placeholder). */
export function isUsableLaunchPropertyId(value: unknown): boolean {
  const id = normalizeLaunchPropertyId(value)
  if (!id) return false
  if (id.startsWith(LAUNCH_PROPERTY_PLACEHOLDER_PREFIX)) return false
  return id.startsWith("PR")
}

/** Read the Launch property id saved in auto_tag_schema_details. */
export function resolveConfiguredLaunchPropertyId(
  schema: Record<string, unknown> | null | undefined
): string {
  if (!schema || typeof schema !== "object") return ""
  const mode = normalizeLaunchPropertyId(schema.property_mode).toLowerCase()
  if (mode === "existing") {
    return normalizeLaunchPropertyId(
      schema.selected_existing_property || schema.property_id
    )
  }
  return normalizeLaunchPropertyId(schema.property_id)
}

function parseAutotagSchemaRecord(raw: unknown): Record<string, unknown> | null {
  if (typeof raw === "string") {
    try {
      const parsed = JSON.parse(raw) as unknown
      return parsed && typeof parsed === "object"
        ? (parsed as Record<string, unknown>)
        : null
    } catch {
      return null
    }
  }
  if (raw && typeof raw === "object") {
    return raw as Record<string, unknown>
  }
  return null
}

export type SelectAdobeHealAutotagOptions = {
  /** Reactor PR… id from App Integrations (preferred SoT after migration). */
  integrationPropertyId?: string
  /**
   * When true, any project autotag row is usable — property + IMS come from
   * App Integrations on the server. Prefer rows that already have a PR… id.
   */
  appIntegrationConnected?: boolean
}

/** Pick the newest autotag row that can run Adobe Launch Auto-Heal. */
export function selectAdobeHealAutotagConfiguration(
  configurations: ReadonlyArray<AdobeLaunchAutotagConfiguration> | null | undefined,
  options?: SelectAdobeHealAutotagOptions
): { id: number; schema: Record<string, unknown>; propertyId: string } | null {
  if (!Array.isArray(configurations) || configurations.length === 0) return null

  const integrationPropertyId = normalizeLaunchPropertyId(options?.integrationPropertyId)
  let connectedFallback: {
    id: number
    schema: Record<string, unknown>
    propertyId: string
  } | null = null

  for (const config of configurations) {
    const id = Number(config.id)
    if (!Number.isFinite(id)) continue

    const schema = parseAutotagSchemaRecord(config.auto_tag_schema_details) ?? {}
    const propertyId = resolveHealConfigPropertyId(schema, integrationPropertyId)

    if (isUsableLaunchPropertyId(propertyId)) {
      logAdobeHealConnection("selected heal config", {
        configId: id,
        propertyId: `${propertyId.slice(0, 8)}…`,
        source: options?.integrationPropertyId ? "app_integrations_or_schema" : "project_schema",
        appIntegrationConnected: Boolean(options?.appIntegrationConnected),
      })
      return { id, schema, propertyId }
    }

    // App Integrations holds the Launch property — project schema may omit PR….
    if (options?.appIntegrationConnected && !connectedFallback) {
      connectedFallback = { id, schema, propertyId: "" }
    }
  }

  logHealConfigSelectionOutcome(configurations.length, connectedFallback, options, integrationPropertyId)
  return connectedFallback
}

function resolveHealConfigPropertyId(
  schema: Record<string, unknown>,
  integrationPropertyId: string
): string {
  let propertyId = resolveConfiguredLaunchPropertyId(schema)
  if (
    !isUsableLaunchPropertyId(propertyId) &&
    isUsableLaunchPropertyId(integrationPropertyId)
  ) {
    propertyId = integrationPropertyId
  }
  return propertyId
}

function logHealConfigSelectionOutcome(
  configCount: number,
  connectedFallback: { id: number } | null,
  options: SelectAdobeHealAutotagOptions | undefined,
  integrationPropertyId: string
): void {
  if (connectedFallback) {
    logAdobeHealConnection("selected heal config via App Integrations fallback", {
      configId: connectedFallback.id,
      propertyId: null,
      appIntegrationConnected: true,
    })
    return
  }
  logAdobeHealConnection("no healable autotag configuration", {
    configCount,
    appIntegrationConnected: Boolean(options?.appIntegrationConnected),
    hasIntegrationPropertyId: isUsableLaunchPropertyId(integrationPropertyId),
  })
}

export function adobeLaunchCredentialsComplete(
  schema: Record<string, unknown>
): boolean {
  return !!(
    normalizeLaunchPropertyId(schema.client_id) &&
    normalizeLaunchPropertyId(schema.client_secret) &&
    normalizeLaunchPropertyId(schema.organization_id) &&
    normalizeLaunchPropertyId(schema.company_id) &&
    normalizeLaunchPropertyId(schema.report_suite_dev) &&
    normalizeLaunchPropertyId(schema.report_suite_staging) &&
    normalizeLaunchPropertyId(schema.report_suite_prod)
  )
}

export type AdobeLaunchExtensionStatus = {
  id: string
  label: string
  purpose: string
  installed: boolean
}

export type AdobeLaunchEnvironmentRow = {
  environment_id: string
  stage: string
  name: string
  library_url: string
  embed_script: string
}

export type AdobeLaunchDeployCatalogItem = {
  name?: string
  path?: string
  evar_name?: string
  dimension?: string
  metric_name?: string
  event_key?: string
  trigger_type?: string
  beacon_type?: string
}

export type AdobeLaunchSetupSummary = {
  property_id: string
  extensions: AdobeLaunchExtensionStatus[]
  extensions_installed_count: number
  extensions_required_count: number
  environments: AdobeLaunchEnvironmentRow[]
  analytics_integration: {
    report_suite_dev: string
    report_suite_staging: string
    report_suite_prod: string
    environment_mapping: Array<{ stage: string; report_suite: string }>
  }
  deploy_catalog: {
    data_elements: AdobeLaunchDeployCatalogItem[]
    rules: AdobeLaunchDeployCatalogItem[]
    data_element_count: number
    rule_count: number
    source: string
  }
}

export type FetchLaunchSetupSummaryInput = {
  propertyId: string
  accessToken: string
  apiKey: string
  imsOrg: string
  projectId: number
  reportSuiteDev?: string
  reportSuiteStaging?: string
  reportSuiteProd?: string
}

export async function fetchLaunchSetupSummary(
  input: FetchLaunchSetupSummaryInput
): Promise<AdobeLaunchSetupSummary> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/adobe/reactor/properties/${encodeURIComponent(input.propertyId)}/launch-setup-summary`,
    {
      method: "POST",
      headers: getAuthRequestHeaders(),
      body: JSON.stringify({
        access_token: input.accessToken,
        api_key: input.apiKey,
        ims_org: input.imsOrg,
        project_id: input.projectId,
        report_suite_dev: input.reportSuiteDev ?? "",
        report_suite_staging: input.reportSuiteStaging ?? "",
        report_suite_prod: input.reportSuiteProd ?? "",
      }),
    }
  )
  const data = (await response.json().catch(() => ({}))) as AdobeLaunchSetupSummary & {
    detail?: string
  }
  if (!response.ok) {
    throw new Error(
      typeof data.detail === "string" ? data.detail : `Launch setup summary failed (${response.status})`
    )
  }
  return data
}

export const ADOBE_LAUNCH_EMBED_ENVIRONMENTS = [
  { value: "development", label: "Development" },
  { value: "staging", label: "Staging" },
  { value: "production", label: "Production" },
] as const

export type AdobeLaunchEmbedEnvironment =
  (typeof ADOBE_LAUNCH_EMBED_ENVIRONMENTS)[number]["value"]

export function launchPublishEnvironmentLabel(
  value: string | undefined | null
): string {
  const normalized = asString(value) || "staging"
  const match = ADOBE_LAUNCH_EMBED_ENVIRONMENTS.find(
    (option) => option.value === normalized
  )
  return match?.label ?? "Staging"
}
