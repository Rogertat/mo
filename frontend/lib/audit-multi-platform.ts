import {
  AuditApiService,
  type AuditType,
  type DiscoveryMode,
  type MultiPlatformAuditResponse,
  type AuditResponse,
  isMultiPlatformAuditResponse,
  resolveDiscoveryModeForApi,
} from "@/lib/audit-api"
import {
  toBackendAuditType,
  toBackendAuditTypes,
  type BackendAuditType,
} from "@/lib/audit-platform-ids"
import { SCAN_TYPE_DEEP, SCAN_TYPE_TAG } from "@/lib/scan-types"
import { logUiScanAccepted, logUiScanStarted } from "@/lib/ui-scan-trace"

export type { BackendAuditType }
export { toBackendAuditType } from "@/lib/audit-platform-ids"

export type PlatformAuditSession = {
  sessionId: string
  auditId?: number | null
}

export type AuditSessionMap = Partial<Record<AuditType, PlatformAuditSession>>

export const AUDIT_PLATFORM_LABELS: Record<AuditType, string> = {
  adobe_launch: "Adobe Launch",
  gtm: "GTM",
  aep_websdk: "AEP Web SDK",
}

export function backendTypeToFrontend(type: string): AuditType {
  const normalized = String(type || "").trim().toLowerCase()
  if (normalized === "launch" || normalized === "adobe_launch" || normalized === "adobe") {
    return "adobe_launch"
  }
  if (
    normalized === "gtm" ||
    normalized === "ga4" ||
    normalized === "google_tag_manager" ||
    normalized === "googletagmanager"
  ) {
    return "gtm"
  }
  return "aep_websdk"
}

export function frontendTypeToBackend(type: AuditType | string): BackendAuditType {
  return toBackendAuditType(type)
}

export function frontendTypesToBackend(types: Array<AuditType | string>): BackendAuditType[] {
  return toBackendAuditTypes(types)
}

export function dedupeAuditTypes(types: AuditType[]): AuditType[] {
  const seen = new Set<AuditType>()
  const out: AuditType[] = []
  for (const type of types) {
    if (!seen.has(type)) {
      seen.add(type)
      out.push(type)
    }
  }
  return out
}

export type AuditRunStartResult = {
  isMultiPlatform: boolean
  auditGroupId?: string
  sessions: AuditSessionMap
  platforms: AuditType[]
  primarySessionId: string
  primaryAuditId?: number | null
}

export function mapRunResponseToStartResult(
  response: AuditResponse | MultiPlatformAuditResponse,
  requestedTypes: AuditType[]
): AuditRunStartResult {
  if (isMultiPlatformAuditResponse(response)) {
    const sessions: AuditSessionMap = {}
    const platforms: AuditType[] = []
    for (const slot of response.platforms) {
      const platform = backendTypeToFrontend(slot.audit_type)
      platforms.push(platform)
      sessions[platform] = {
        sessionId: slot.audit_session_id,
        auditId: slot.audit_id ?? null,
      }
    }
    const primaryPlatform = platforms[0] ?? requestedTypes[0] ?? "adobe_launch"
    const primary = sessions[primaryPlatform]
    return {
      isMultiPlatform: true,
      auditGroupId: response.audit_group_id,
      sessions,
      platforms: platforms.length > 0 ? platforms : dedupeAuditTypes(requestedTypes),
      primarySessionId: primary?.sessionId ?? response.platforms[0]?.audit_session_id ?? "",
      primaryAuditId: primary?.auditId ?? response.platforms[0]?.audit_id ?? null,
    }
  }

  const platform = requestedTypes[0] ?? "adobe_launch"
  return {
    isMultiPlatform: false,
    sessions: {
      [platform]: {
        sessionId: response.audit_session_id,
        auditId: response.audit_id ?? null,
      },
    },
    platforms: [platform],
    primarySessionId: response.audit_session_id,
    primaryAuditId: response.audit_id ?? null,
  }
}

export async function startAnalyticsPresenceAudit(input: {
  projectId: number
  url: string
  urls?: string[]
  auditTypes: AuditType[]
  auditDepth: string
  interactionScope?: string[]
  interactionScopeMode?: string
  interactionScopeTierKeys?: string[]
  interactionScopeByTier?: Record<string, string[]>
  showInfrastructureIssues?: boolean
  discoveryMode?: DiscoveryMode
  scanType?: string
}): Promise<AuditRunStartResult> {
  const auditTypes = dedupeAuditTypes(input.auditTypes)
  if (auditTypes.length === 0) {
    throw new Error("Select at least one platform to audit")
  }

  const backendTypes = frontendTypesToBackend(auditTypes)
  const usesEntryUrl =
    input.scanType === SCAN_TYPE_TAG || input.scanType === SCAN_TYPE_DEEP
  const basePayload = {
    project_id: input.projectId,
    url: input.url,
    ...(usesEntryUrl ? { entry_url: input.url } : {}),
    ...(input.urls && input.urls.length > 0 ? { urls: input.urls } : {}),
    enable_proxy_rotation: true,
    max_concurrent: 3,
    audit_depth: input.auditDepth,
    interaction_scope:
      input.interactionScope && input.interactionScope.length > 0
        ? input.interactionScope
        : undefined,
    interaction_scope_mode:
      input.interactionScopeMode === "tier" ? "tier" : "default",
    ...(input.interactionScopeMode === "tier"
      ? {
          interaction_scope_tier_keys: input.interactionScopeTierKeys,
          interaction_scope_by_tier: input.interactionScopeByTier,
        }
      : {}),
    show_infrastructure_issues: input.showInfrastructureIssues ?? false,
    discovery_mode: resolveDiscoveryModeForApi(input.discoveryMode),
    ...(input.scanType ? { scan_type: input.scanType } : {}),
  }

  logUiScanStarted({
    project_id: input.projectId,
    platforms: backendTypes,
    scan_type: input.scanType ?? null,
    execution_source: "UI",
  })

  let start: AuditRunStartResult
  if (backendTypes.length <= 1) {
    const response = await AuditApiService.runAnalyticsPresenceAudit({
      ...basePayload,
      audit_types: backendTypes.length ? backendTypes : frontendTypesToBackend(auditTypes),
    })
    start = mapRunResponseToStartResult(response, auditTypes)
  } else {
    const sessions: AuditSessionMap = {}
    const platforms: AuditType[] = []
    for (let i = 0; i < auditTypes.length; i++) {
      const platform = auditTypes[i]
      const backendType = backendTypes[i]
      const response = await AuditApiService.runAnalyticsPresenceAudit({
        ...basePayload,
        audit_types: [backendType],
      })
      sessions[platform] = {
        sessionId: response.audit_session_id,
        auditId: response.audit_id ?? null,
      }
      platforms.push(platform)
    }
    const primaryPlatform = platforms[0] ?? auditTypes[0] ?? "adobe_launch"
    const primary = sessions[primaryPlatform]
    start = {
      isMultiPlatform: true,
      sessions,
      platforms,
      primarySessionId: primary?.sessionId ?? "",
      primaryAuditId: primary?.auditId ?? null,
    }
  }

  logUiScanAccepted({
    project_id: input.projectId,
    platforms: backendTypes,
    scan_type: input.scanType ?? null,
    execution_source: "UI",
    audit_session_id: start.primarySessionId || null,
    audit_group_id: start.auditGroupId ?? null,
    result_id: start.primaryAuditId ?? null,
  })
  return start
}

export async function cancelAuditGroup(sessions: AuditSessionMap): Promise<void> {
  const sessionIds = Object.values(sessions)
    .map((slot) => slot?.sessionId)
    .filter((id): id is string => Boolean(id))
  await Promise.allSettled(sessionIds.map((id) => AuditApiService.cancelAudit(id)))
}

export function buildMultiPlatformAuditPageUrl(input: {
  projectId: number
  auditDepth: string
  auditTypes: AuditType[]
  start: AuditRunStartResult
  interactionScope?: string[]
}): string {
  const params = new URLSearchParams()
  params.set("fromNewTab", "true")
  params.set("projectId", String(input.projectId))
  params.set("auditDepth", input.auditDepth)
  params.set(
    "auditType",
    input.start.platforms[0] ?? input.auditTypes[0] ?? "adobe_launch"
  )

  if (input.start.isMultiPlatform) {
    params.set("activePlatform", input.start.platforms[0] ?? "adobe_launch")
    if (input.start.auditGroupId) {
      params.set("auditGroupId", input.start.auditGroupId)
    }
  }

  if (input.start.primarySessionId) {
    params.set("auditSessionId", input.start.primarySessionId)
  }
  if (input.start.primaryAuditId != null) {
    params.set("auditId", String(input.start.primaryAuditId))
  }

  if (input.interactionScope && input.interactionScope.length > 0) {
    params.set("interactionScope", input.interactionScope.join(","))
  }

  return `/audit?${params.toString()}`
}

export function buildAuditResultsPageUrl(input: {
  projectId?: number
  auditGroupId?: string | null
  activePlatform?: AuditType
  auditSessionId?: string | null
  auditId?: number | null
  auditType?: string
  skipLoading?: boolean
  interactionScope?: string[]
}): string {
  const params = new URLSearchParams()
  params.set("fromNewTab", "true")
  if (input.projectId != null) params.set("projectId", String(input.projectId))
  if (input.auditGroupId) {
    params.set("auditGroupId", input.auditGroupId)
    if (input.activePlatform) params.set("activePlatform", input.activePlatform)
  }
  if (input.auditSessionId) params.set("auditSessionId", input.auditSessionId)
  if (input.auditId != null) params.set("auditId", String(input.auditId))
  if (input.auditType) params.set("auditType", input.auditType)
  if (input.skipLoading) params.set("skipLoading", "true")
  if (input.interactionScope?.length) {
    params.set("interactionScope", input.interactionScope.join(","))
  }
  return `/audit?${params.toString()}`
}

export function mapGroupLookupToSessions(
  group: import("@/lib/audit-api").AuditGroupLookupResponse
): { sessions: AuditSessionMap; platforms: AuditType[] } {
  const sessions: AuditSessionMap = {}
  const platforms: AuditType[] = []
  for (const slot of group.platforms || []) {
    const platform = backendTypeToFrontend(slot.audit_type)
    if (!slot.audit_session_id) continue
    platforms.push(platform)
    sessions[platform] = {
      sessionId: slot.audit_session_id,
      auditId: slot.audit_id ?? null,
    }
  }
  return { sessions, platforms }
}

export function mapStoredSessionsToAuditSessionMap(
  stored?: Partial<Record<AuditType, { sessionId: string; auditId?: number | null }>>
): AuditSessionMap {
  if (!stored) return {}
  const sessions: AuditSessionMap = {}
  for (const [platform, session] of Object.entries(stored) as Array<
    [AuditType, { sessionId: string; auditId?: number | null } | undefined]
  >) {
    if (!session?.sessionId) continue
    sessions[platform] = {
      sessionId: session.sessionId,
      auditId: session.auditId ?? null,
    }
  }
  return sessions
}

const LEGACY_SIBLING_WINDOW_MS = 30 * 60 * 1000

function normalizeAuditUrl(url: string | null | undefined): string {
  const raw = String(url || "").trim().toLowerCase()
  if (!raw) return ""
  try {
    const parsed = new URL(raw.startsWith("http") ? raw : `https://${raw}`)
    const path = parsed.pathname.replace(/\/$/, "")
    return `${parsed.origin}${path}` || parsed.origin
  } catch {
    return raw.replace(/\/$/, "")
  }
}

function auditPlatformFromRow(audit: import("@/lib/audit-api").AnalyticsPresenceAudit): AuditType {
  const td = audit.technical_details || {}
  return backendTypeToFrontend(String(td.audit_type || ""))
}

/** Pair GTM + Launch audits from the same legacy wizard run (no audit_group_id). */
export function findLegacySiblingSessions(
  audits: import("@/lib/audit-api").AnalyticsPresenceAudit[],
  anchor: { auditId?: number | null; auditSessionId?: string | null }
): { sessions: AuditSessionMap; platforms: AuditType[] } {
  const empty = { sessions: {} as AuditSessionMap, platforms: [] as AuditType[] }
  if (!audits.length) return empty

  const anchorAudit =
    audits.find((row) => anchor.auditId != null && row.id === anchor.auditId) ??
    audits.find(
      (row) => anchor.auditSessionId && row.audit_session_id === anchor.auditSessionId
    )
  if (!anchorAudit?.audit_session_id || anchorAudit.id == null) return empty

  const groupId = anchorAudit.audit_group_id || anchorAudit.technical_details?.audit_group_id
  if (groupId) {
    const sessions: AuditSessionMap = {}
    const platforms: AuditType[] = []
    for (const row of audits) {
      const rowGroup = row.audit_group_id || row.technical_details?.audit_group_id
      if (rowGroup !== groupId || !row.audit_session_id || row.id == null) continue
      const platform = auditPlatformFromRow(row)
      if (sessions[platform]) continue
      platforms.push(platform)
      sessions[platform] = { sessionId: row.audit_session_id, auditId: row.id }
    }
    return platforms.length > 1 ? { sessions, platforms: dedupeAuditTypes(platforms) } : empty
  }

  const anchorUrl = normalizeAuditUrl(anchorAudit.url)
  const anchorTime = Date.parse(anchorAudit.created_date || "")
  if (!anchorUrl || Number.isNaN(anchorTime)) return empty

  const sessions: AuditSessionMap = {}
  const platforms: AuditType[] = []

  for (const row of audits) {
    if (!row.audit_session_id || row.id == null) continue
    if (normalizeAuditUrl(row.url) !== anchorUrl) continue
    const rowTime = Date.parse(row.created_date || "")
    if (Number.isNaN(rowTime) || Math.abs(rowTime - anchorTime) > LEGACY_SIBLING_WINDOW_MS) {
      continue
    }
    const platform = auditPlatformFromRow(row)
    if (sessions[platform]) continue
    platforms.push(platform)
    sessions[platform] = { sessionId: row.audit_session_id, auditId: row.id }
  }

  return platforms.length > 1 ? { sessions, platforms: dedupeAuditTypes(platforms) } : empty
}
