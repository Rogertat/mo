import { ApiClient } from '../api-config'

export type IntegrationCatalogItem = {
  id: string
  name: string
  category: string
  auth: string
  desc: string
  logoBg: string
  status: string
  badgeText?: string | null
}

export type IntegrationCatalogGroup = {
  key: string
  label: string
  items: IntegrationCatalogItem[]
}

export type IntegrationConnection = {
  integration: string
  status: string
  lastUpdated?: string | null
  meta?: unknown
  enabled?: boolean
}

export type IntegrationLog = {
  id: number
  ts: string
  integration: string
  level: string
  message: string
}

export type IntegrationActionResult = {
  ok: boolean
  message: string
  status?: string | null
  aep_provisioning?: {
    schema_id?: string
    schema_version?: string
    dataset_id?: string
    dataset_name?: string
    datastream_id?: string
    created?: boolean
    source?: string
    sandbox_name?: string
    property_id?: string
    datastream_binding?: Record<string, unknown>
  }
}

const BASE = '/configuration/integrations'

export async function fetchIntegrationCatalog(params?: {
  q?: string
  category?: string
}): Promise<IntegrationCatalogGroup[]> {
  const res = await ApiClient.get<{ groups: IntegrationCatalogGroup[] }>(
    `${BASE}/catalog`,
    params,
  )
  return res.groups ?? []
}

export async function fetchIntegrationConnections(): Promise<IntegrationConnection[]> {
  const res = await ApiClient.get<{ integrationConnections: IntegrationConnection[] }>(
    `${BASE}/connections`,
  )
  return res.integrationConnections ?? []
}

export async function fetchIntegrationLogs(
  integration?: string,
): Promise<IntegrationLog[]> {
  const res = await ApiClient.get<{ integrationLogs: IntegrationLog[] }>(
    `${BASE}/logs`,
    integration ? { integration } : undefined,
  )
  return res.integrationLogs ?? []
}

export async function fetchIntegrationCredentials(
  integration: string,
): Promise<Record<string, unknown>> {
  const res = await ApiClient.get<{ integrationCredentials: Record<string, unknown> }>(
    `${BASE}/${encodeURIComponent(integration)}/credentials`,
  )
  return res.integrationCredentials ?? {}
}

export async function connectIntegration(
  integration: string,
  credentials: Record<string, unknown>,
): Promise<IntegrationActionResult> {
  return ApiClient.post<IntegrationActionResult>(
    `${BASE}/${encodeURIComponent(integration)}/connect`,
    { credentials },
  )
}

export async function connectPostgres(url: string): Promise<IntegrationActionResult> {
  return ApiClient.post<IntegrationActionResult>(`${BASE}/postgres/connect`, { url })
}

export async function connectDrupal(input: {
  loginUrl: string
  username: string
  password: string
}): Promise<IntegrationActionResult> {
  return ApiClient.post<IntegrationActionResult>(`${BASE}/drupal/connect`, input)
}

export async function connectTrueNas(input: {
  baseUrl: string
  apiKey: string
}): Promise<IntegrationActionResult> {
  return ApiClient.post<IntegrationActionResult>(`${BASE}/truenas/connect`, input)
}

export async function connectPrometheus(input: {
  baseUrl: string
  apiKey?: string | null
}): Promise<IntegrationActionResult> {
  return ApiClient.post<IntegrationActionResult>(`${BASE}/prometheus/connect`, input)
}

export async function disconnectIntegration(
  integration: string,
): Promise<IntegrationActionResult> {
  return ApiClient.post<IntegrationActionResult>(
    `${BASE}/${encodeURIComponent(integration)}/disconnect`,
  )
}

export async function setIntegrationEnabled(
  integration: string,
  enabled: boolean,
): Promise<IntegrationActionResult> {
  return ApiClient.put<IntegrationActionResult>(
    `${BASE}/${encodeURIComponent(integration)}/enabled`,
    { enabled },
  )
}

export type PlatformConnectionStatus = {
  integration: string
  connected: boolean
  status: string
}

export type PlatformStatusResponse = {
  platforms: {
    gtm: PlatformConnectionStatus
    adobe_launch: PlatformConnectionStatus
    adobe_experience_platform: PlatformConnectionStatus
  }
}

export async function fetchPlatformIntegrationStatus(): Promise<PlatformStatusResponse> {
  return ApiClient.get<PlatformStatusResponse>(`${BASE}/platform-status`)
}

export async function ensureHealAutotagConfig(input: {
  projectId: number
  platform?: string
}): Promise<{ ok: boolean; config_id: number; project_id: number; status?: string }> {
  return ApiClient.post(`${BASE}/ensure-heal-config`, {
    project_id: input.projectId,
    platform: input.platform ?? "adobe_launch",
  })
}

/** Map deploy option / audit platform → App Integrations status key. */
export function platformStatusKeyForDeployOption(
  option: string | null | undefined,
): keyof PlatformStatusResponse["platforms"] | null {
  const value = String(option ?? "").trim().toLowerCase()
  if (value === "gtm") return "gtm"
  if (value === "websdk" || value === "aep" || value === "aep_websdk") {
    return "adobe_experience_platform"
  }
  if (value === "adobe" || value === "adobe_launch" || value === "launch") {
    return "adobe_launch"
  }
  return null
}
