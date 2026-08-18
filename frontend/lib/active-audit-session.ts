/**

 * Persists in-progress analytics presence audit across route changes.

 * Navigating away unmounts AuditPage and sidebar often opens /audit without query params;

 * sessionStorage keeps the session until completion or explicit cancel.

 */



import type { AuditType } from "@/lib/audit-api"

import type { AuditSessionMap } from "@/lib/audit-multi-platform"



const STORAGE_KEY = "xelera:active_analytics_presence_audit"



export type StoredPlatformSession = {

  sessionId: string

  auditId?: number | null

}



export interface ActiveAuditSessionPayload {

  auditSessionId: string

  auditId?: number | null

  projectId?: number | null

  auditDepth: string

  /** Matches URL auditType: adobe_launch | gtm | aep_websdk | launch */

  auditType: string

  auditGroupId?: string

  sessions?: Partial<Record<AuditType, StoredPlatformSession>>

  activePlatform?: AuditType

  interactionScope?: string[]

  showInfrastructureIssues?: boolean

}



export function saveActiveAuditSession(payload: ActiveAuditSessionPayload): void {

  if (typeof window === "undefined") return

  try {

    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(payload))

  } catch {

    /* ignore quota / private mode */

  }

}



export function readActiveAuditSession(): ActiveAuditSessionPayload | null {

  if (typeof window === "undefined") return null

  try {

    const raw = window.sessionStorage.getItem(STORAGE_KEY)

    if (!raw) return null

    const data = JSON.parse(raw) as ActiveAuditSessionPayload

    if (!data?.auditSessionId || typeof data.auditSessionId !== "string") {

      return null

    }

    return {

      auditSessionId: data.auditSessionId,

      auditId: data.auditId ?? null,

      projectId: data.projectId ?? null,

      auditDepth: data.auditDepth ?? "single",

      auditType: data.auditType ?? "adobe_launch",

      auditGroupId: data.auditGroupId,

      sessions: data.sessions,

      activePlatform: data.activePlatform,

      interactionScope: Array.isArray(data.interactionScope)

        ? data.interactionScope.map((v) => String(v || "").trim()).filter(Boolean)

        : undefined,

      showInfrastructureIssues:
        data.showInfrastructureIssues === undefined ? false : Boolean(data.showInfrastructureIssues),

    }

  } catch {

    return null

  }

}



export function clearActiveAuditSession(): void {

  if (typeof window === "undefined") return

  try {

    window.sessionStorage.removeItem(STORAGE_KEY)

  } catch {

    /* ignore */

  }

}



export function buildAuditPageSearchParams(p: ActiveAuditSessionPayload): string {

  const params = new URLSearchParams()

  params.set("fromNewTab", "true")

  if (p.projectId != null) params.set("projectId", String(p.projectId))

  if (p.auditId != null) params.set("auditId", String(p.auditId))

  params.set("auditSessionId", p.auditSessionId)

  params.set("auditDepth", p.auditDepth)

  params.set("auditType", p.auditType)

  if (p.auditGroupId) params.set("auditGroupId", p.auditGroupId)

  if (p.activePlatform) params.set("activePlatform", p.activePlatform)

  if (p.interactionScope?.length) {

    params.set("interactionScope", p.interactionScope.join(","))

  }

  if (p.showInfrastructureIssues === false) {

    params.set("showInfrastructureIssues", "false")

  }

  return params.toString()

}



export function sessionsToStoredPayload(

  sessions: AuditSessionMap

): Partial<Record<AuditType, StoredPlatformSession>> {

  const stored: Partial<Record<AuditType, StoredPlatformSession>> = {}

  for (const [platform, session] of Object.entries(sessions) as Array<

    [AuditType, { sessionId: string; auditId?: number | null } | undefined]

  >) {

    if (!session?.sessionId) continue

    stored[platform] = {

      sessionId: session.sessionId,

      auditId: session.auditId ?? null,

    }

  }

  return stored

}



export function countStoredPlatformSessions(

  sessions?: Partial<Record<AuditType, StoredPlatformSession>>

): number {

  if (!sessions) return 0

  return Object.values(sessions).filter((session) => Boolean(session?.sessionId)).length

}



/** Keep sessionStorage when a run spans multiple platforms (legacy /run_audit loop). */

export function shouldRetainActiveAuditSession(

  payload: ActiveAuditSessionPayload | null | undefined

): boolean {

  if (!payload) return false

  if (payload.auditGroupId) return true

  return countStoredPlatformSessions(payload.sessions) > 1

}


