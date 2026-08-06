import { collectHealHistoryEntries } from "@/lib/audit-deploy-connection"
import {
  latestProofHistoryEntry,
  mapCanonicalVerificationStatus,
  resolveCompletionVerificationStatus,
} from "@/lib/heal-recheck"
import {
  computeHealthScoreDelta,
  formatCategoryScoreDeltaLine,
  formatHealthScoreDeltaLine,
} from "@/lib/audit-heal-score-delta"

export function healRecordStorageKey(url: string, rowKey: string): string {
  return `${url}::${rowKey}`
}

export const ADMIN_DISPLAY_NAME = "Admin User"

export type HealVerificationStatus =
  | "published_unverified"
  | "verifying"
  | "pending" // legacy alias for verifying / unpublished-proof wait
  | "verified"
  | "partial"
  | "failed"
  | "inconclusive"

export type HealStatusEvent = {
  action: "healed" | "rolled_back" | "recheck"
  at: string
  userEmail?: string
  userName?: string
  userRole?: string
  implementationId?: string
  verificationStatus?: HealVerificationStatus
  beforeStatus?: string
  afterStatus?: string
  scenarioId?: string
  category?: string
  beforeHealthScore?: number
  afterHealthScore?: number
  scoreDelta?: number
  beforeCategoryScore?: number
  afterCategoryScore?: number
  categoryScoreDelta?: number
  verificationAuditId?: number
  /** What this event actually did in Adobe, from the heal manifest (AEP): the rule
   * names a heal created / a rollback removed for this row, plus the data elements
   * the heal created. Lets the history read like the Preview dialog and match what
   * is visible in Adobe — the implementation id alone can't be looked up there. */
  createdRuleNames?: string[]
  createdDataElementCount?: number
  removedRuleNames?: string[]
  /** Release 6 — re-check regression marker on history events. */
  regressionDetected?: boolean
  /** Release 8 — live vs simulated AEP execution when this heal ran. */
  executionMode?: "live" | "simulated"
}

export type HealVerificationResult = {
  scenarioId: string
  url: string
  category?: string
  beforeStatus: string
  afterStatus: string
  verificationStatus: HealVerificationStatus
  beforeHealthScore?: number
  afterHealthScore?: number
  scoreDelta?: number
  beforeCategoryScore?: number
  afterCategoryScore?: number
  categoryScoreDelta?: number
  analyticsProof?: {
    data_layer_runtime?: boolean
    network_beacon?: boolean
    payload_mapping?: boolean
  }
  proofErrors?: string[]
  afterDetails?: string
  afterEvidence?: string[]
  afterRecommendation?: string
}

export type AuditHealRecord = {
  rowKey: string
  url: string
  implementationId?: string
  configId?: number
  healedAt?: string
  issueTypes: string[]
  categories: string[]
  scenarioIds?: string[]
  platform?: "gtm" | "adobe_launch" | "aep_websdk"
  rolledBack?: boolean
  rolledBackAt?: string
  verificationStatus?: HealVerificationStatus
  /** Release 6 — set when a scheduled/manual re-check detected regression. */
  regressionDetected?: boolean
  /** Release 6 — last time interaction proof passed. */
  lastVerifiedAt?: string
  category?: string
  beforeHealthScore?: number
  afterHealthScore?: number
  scoreDelta?: number
  beforeCategoryScore?: number
  afterCategoryScore?: number
  categoryScoreDelta?: number
  verificationAuditId?: number
  history?: HealStatusEvent[]
}

/** The row's OWN scenario id (Phase 4 per-row rollback): from its healed history event,
 * else parsed from the rowKey (`category::scenario::index`). */
export function getRecordScenarioId(record: AuditHealRecord | undefined): string | undefined {
  if (!record) return undefined
  const healedEvent = [...(record.history || [])]
    .reverse()
    .find((event) => event.action === "healed" && event.scenarioId)
  if (healedEvent?.scenarioId) return healedEvent.scenarioId
  const parts = String(record.rowKey || "").split("::")
  const fromKey = parts.length >= 3 ? String(parts[1] || "").trim() : ""
  return fromKey || undefined
}

export const HEAL_ROLLBACK_PLATFORMS = ["gtm", "adobe_launch", "aep_websdk"] as const

export type HealRollbackPlatform = (typeof HEAL_ROLLBACK_PLATFORMS)[number]

function sortedHealHistory(record?: AuditHealRecord | null): HealStatusEvent[] {
  return [...(record?.history || [])].sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()
  )
}

/** Active implementation id for rollback — record field or latest healed history event. */
export function resolveHealRecordImplementationId(
  record?: AuditHealRecord | null
): string | undefined {
  if (!record) return undefined
  if (record.rolledBack) return undefined
  const direct = String(record.implementationId || "").trim()
  if (direct) return direct

  const latest = sortedHealHistory(record)[0]
  if (latest?.action === "rolled_back") return undefined

  const healed = sortedHealHistory(record).find(
    (event) => event.action === "healed" && String(event.implementationId || "").trim()
  )
  return healed ? String(healed.implementationId).trim() : undefined
}

export function isHealRecordReadyForRollback(
  record?: AuditHealRecord | null,
  platform?: string
): boolean {
  if (!record || record.rolledBack) return false
  if (platform && !HEAL_ROLLBACK_PLATFORMS.includes(platform as HealRollbackPlatform)) {
    return false
  }
  const latest = sortedHealHistory(record)[0]
  if (latest?.action === "rolled_back") return false
  return Boolean(resolveHealRecordImplementationId(record))
}

const storageKey = (projectId: number) => `audit_heal_records_${projectId}`

export function getStoredActor(): { email?: string; name?: string; role?: string } {
  if (typeof window === "undefined") return {}
  try {
    const raw = sessionStorage.getItem("user") || localStorage.getItem("user")
    if (!raw) return {}
    const parsed = JSON.parse(raw) as { email?: string; name?: string; role?: string }
    return {
      email: String(parsed?.email || "").trim() || undefined,
      name: String(parsed?.name || "").trim() || undefined,
      role: String(parsed?.role || "").trim().toLowerCase() || undefined,
    }
  } catch {
    return {}
  }
}

/** Default admin login used by the app (matches backend DEFAULT_ADMIN_EMAIL). */
const LEGACY_ADMIN_EMAILS = new Set(["tkadmin@xerago.com"])

export function isAdminActor(actor?: {
  email?: string
  name?: string
  role?: string
}): boolean {
  if (!actor) return false
  if (String(actor.role || "").toLowerCase() === "admin") return true
  if (String(actor.name || "").trim() === ADMIN_DISPLAY_NAME) return true
  const email = String(actor.email || "").trim().toLowerCase()
  return email.length > 0 && LEGACY_ADMIN_EMAILS.has(email)
}

export function formatActorLabel(actor?: {
  email?: string
  name?: string
  role?: string
}): string {
  if (isAdminActor(actor)) return ADMIN_DISPLAY_NAME
  return actor?.name || actor?.email || "Unknown user"
}

function normalizeHealEvent(event: HealStatusEvent): HealStatusEvent {
  if (!isAdminActor({ email: event.userEmail, name: event.userName, role: event.userRole })) {
    return event
  }
  return {
    ...event,
    userName: ADMIN_DISPLAY_NAME,
    userRole: "admin",
    userEmail: undefined,
  }
}

function healEventDedupeKey(event: HealStatusEvent): string {
  const implId = String(event.implementationId || "").trim()
  if (!implId) {
    return `${event.action}::${event.at}`
  }
  return `${event.action}::${implId}`
}

const VERIFICATION_STATUS_RANK: Record<string, number> = {
  verified: 5,
  partial: 4,
  failed: 3,
  inconclusive: 2,
  verifying: 1,
  pending: 1,
  published_unverified: 0,
}

function pickStrongerVerificationStatus(
  existing?: HealVerificationStatus,
  incoming?: HealVerificationStatus
): HealVerificationStatus | undefined {
  if (!incoming) return existing
  if (!existing) return incoming
  const existingRank = VERIFICATION_STATUS_RANK[String(existing)] ?? -1
  const incomingRank = VERIFICATION_STATUS_RANK[String(incoming)] ?? -1
  return incomingRank >= existingRank ? incoming : existing
}

function mergeDuplicateHealEvents(
  existing: HealStatusEvent,
  incoming: HealStatusEvent
): HealStatusEvent {
  const existingAt = new Date(existing.at).getTime()
  const incomingAt = new Date(incoming.at).getTime()
  const definedExisting = Object.fromEntries(
    Object.entries(existing).filter(([, value]) => value !== undefined)
  ) as Partial<HealStatusEvent>
  const merged: HealStatusEvent = {
    ...incoming,
    ...definedExisting,
    action: existing.action,
    implementationId: existing.implementationId || incoming.implementationId,
    at: incomingAt >= existingAt ? incoming.at : existing.at,
    verificationStatus: pickStrongerVerificationStatus(
      existing.verificationStatus,
      incoming.verificationStatus
    ),
  }
  return normalizeHealEvent(merged)
}

/** One healed + one rolled_back entry per implementation id. */
function consolidateHealHistory(history: HealStatusEvent[]): HealStatusEvent[] {
  const merged: HealStatusEvent[] = []
  for (const event of history) {
    const normalized = normalizeHealEvent(event)
    const key = healEventDedupeKey(normalized)
    const index = merged.findIndex((item) => healEventDedupeKey(item) === key)
    if (index < 0) {
      merged.push(normalized)
      continue
    }
    merged[index] = mergeDuplicateHealEvents(merged[index], normalized)
  }
  return merged.sort((a, b) => new Date(a.at).getTime() - new Date(b.at).getTime())
}

function normalizeHealRecord(record: AuditHealRecord): AuditHealRecord {
  const next: AuditHealRecord = record.history?.length
    ? {
        ...record,
        history: consolidateHealHistory(record.history),
      }
    : { ...record }
  const implId = resolveHealRecordImplementationId(next)
  if (implId && !next.implementationId && !next.rolledBack) {
    next.implementationId = implId
  }
  return next
}

function healActorEventFields(): Pick<HealStatusEvent, "userEmail" | "userName" | "userRole"> {
  const actor = getStoredActor()
  if (isAdminActor(actor)) {
    return { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
  }
  return {
    userEmail: actor.email,
    userName: actor.name,
    userRole: actor.role,
  }
}

export function formatHealEventTime(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return "—"
  return new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(d)
}

export function healStatusLabel(event: HealStatusEvent): string {
  if (event.action === "rolled_back") return "Rolled back"
  if (event.action === "recheck" && event.regressionDetected) return "Regression detected"
  if (event.action === "recheck" && event.verificationStatus === "verified") {
    return "Re-check · still verified"
  }
  if (event.action === "recheck" && event.verificationStatus === "failed") {
    return "Re-check · verification failed"
  }
  if (event.action === "recheck") return "Re-check · verification failed"
  if (event.verificationStatus === "verified") return "Verification passed"
  if (event.verificationStatus === "inconclusive") return "Verification inconclusive"
  if (event.verificationStatus === "failed" || event.verificationStatus === "partial") {
    return "Verification failed"
  }
  if (event.verificationStatus === "verifying" || event.verificationStatus === "pending") {
    // "pending" is only shown as Verifying when an actual proof job is in flight.
    // Callers that mean publish-without-proof should use published_unverified.
    return "Verifying…"
  }
  if (event.verificationStatus === "published_unverified") {
    if (event.executionMode === "simulated") {
      return "Published (simulated) — verification pending"
    }
    return "Published — verification pending"
  }
  // Healed event with no proof metadata: do not imply tracking was verified.
  return "Published — verification pending"
}

/** Tone for status coloring — green only for verified. */
export type HealStatusTone = "verified" | "pending" | "inconclusive" | "failed" | "rollback" | "neutral"

export function healStatusTone(event: HealStatusEvent): HealStatusTone {
  if (event.action === "rolled_back") return "rollback"
  if (event.action === "recheck" && event.regressionDetected) return "failed"
  if (event.verificationStatus === "verified") return "verified"
  if (event.verificationStatus === "inconclusive") return "inconclusive"
  if (event.verificationStatus === "failed" || event.verificationStatus === "partial") {
    return "failed"
  }
  if (
    event.verificationStatus === "verifying" ||
    event.verificationStatus === "pending" ||
    event.verificationStatus === "published_unverified" ||
    event.verificationStatus == null
  ) {
    return "pending"
  }
  return "neutral"
}

export function healStatusToneClassName(tone: HealStatusTone): string {
  switch (tone) {
    case "verified":
      return "text-emerald-700"
    case "failed":
      return "text-red-700"
    case "inconclusive":
    case "rollback":
      return "text-amber-700"
    case "pending":
      return "text-blue-700"
    default:
      return "text-gray-700"
  }
}

/**
 * What the event actually did in Adobe, in the Preview dialog's wording family:
 * "Created rule: <name> and N data element(s)" / "Removed rule: <name>". Null when
 * the event carries no manifest names (older local records) — callers keep today's
 * display in that case.
 */
export function healEventResourceSummary(event: HealStatusEvent): string | null {
  if (event.action === "rolled_back") {
    const removed = (event.removedRuleNames || [])
      .map((name) => String(name || "").trim())
      .filter(Boolean)
    if (!removed.length) return null
    return `Removed rule${removed.length > 1 ? "s" : ""}: ${removed.join(", ")}`
  }
  const created = (event.createdRuleNames || [])
    .map((name) => String(name || "").trim())
    .filter(Boolean)
  if (!created.length) return null
  const deCount = Number(event.createdDataElementCount || 0)
  const suffix =
    deCount > 0 ? ` and ${deCount} data element${deCount === 1 ? "" : "s"}` : ""
  return `Created rule${created.length > 1 ? "s" : ""}: ${created.join(", ")}${suffix}`
}

export function healVerificationSummary(record?: AuditHealRecord | null): string | null {
  if (!record?.implementationId || record.rolledBack) return null
  const labelSource = buildHealStatusDisplayEvent(record)
  return labelSource ? healStatusLabel(labelSource) : null
}

/**
 * Pick the heal history event the UI should treat as current for a row.
 * Prefer the active implementation; fall back to newest-by-time.
 */
export function resolveActiveHealStatusEvent(
  record?: AuditHealRecord | null
): HealStatusEvent | null {
  if (!record) return null
  const implId = String(record.implementationId || "").trim()
  const healedEvents = [...(record.history || [])].filter(
    (event) => event.action === "healed"
  )
  const forActiveImpl = implId
    ? healedEvents.filter(
        (event) => String(event.implementationId || "").trim() === implId
      )
    : []
  const latestHeal = (forActiveImpl.length ? forActiveImpl : healedEvents).sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()
  )[0]
  return latestHeal || null
}

/** Event used for Heal Status / Auto Heal labels (active impl + stronger record status). */
export function buildHealStatusDisplayEvent(
  record?: AuditHealRecord | null
): HealStatusEvent | null {
  const latestHeal = resolveActiveHealStatusEvent(record)
  if (!latestHeal) return null
  return {
    ...latestHeal,
    verificationStatus:
      pickStrongerVerificationStatus(
        latestHeal.verificationStatus,
        record?.verificationStatus
      ) || latestHeal.verificationStatus,
  }
}

/** True while deferred runtime proof may still be running for an Adobe heal row. */
export function isHealRecordAwaitingProof(record?: AuditHealRecord | null): boolean {
  if (!record?.implementationId || record.rolledBack) return false
  const status = String(record.verificationStatus || "").toLowerCase()
  return (
    status === "verifying" ||
    status === "pending" ||
    status === "published_unverified"
  )
}

export function healScoreDeltaSummary(record?: AuditHealRecord | null): string | null {
  if (!record?.implementationId || record.rolledBack) return null
  const overall = formatHealthScoreDeltaLine(
    record.beforeHealthScore,
    record.afterHealthScore
  )
  const category = formatCategoryScoreDeltaLine({
    category: record.category || record.categories?.[0] || "Category",
    before: record.beforeCategoryScore,
    after: record.afterCategoryScore,
    delta: record.categoryScoreDelta,
  })
  return overall || category
}

export function healScoreDeltaDetail(
  record?: Partial<AuditHealRecord> | null
): {
  overall: string | null
  category: string | null
} {
  return {
    overall: formatHealthScoreDeltaLine(
      record?.beforeHealthScore,
      record?.afterHealthScore
    ),
    category: record
      ? formatCategoryScoreDeltaLine({
          category: record.category || record.categories?.[0] || "Category",
          before: record.beforeCategoryScore,
          after: record.afterCategoryScore,
          delta: record.categoryScoreDelta,
        })
      : null,
  }
}

export function readHealRecords(projectId: number): Record<string, AuditHealRecord> {
  if (typeof window === "undefined" || !projectId) return {}
  try {
    const raw = localStorage.getItem(storageKey(projectId))
    const parsed = raw ? JSON.parse(raw) : {}
    if (!parsed || typeof parsed !== "object") return {}
    const records = parsed as Record<string, AuditHealRecord>
    Object.keys(records).forEach((key) => {
      records[key] = normalizeHealRecord(records[key])
    })
    return records
  } catch {
    return {}
  }
}

export function writeHealRecords(
  projectId: number,
  records: Record<string, AuditHealRecord>
): void {
  if (typeof window === "undefined" || !projectId) return
  try {
    localStorage.setItem(storageKey(projectId), JSON.stringify(records))
  } catch {
    // ignore quota errors
  }
}

function parseStorageKey(storageKeyValue: string, fallbackUrl: string): { url: string; rowKey: string } {
  if (storageKeyValue.includes("::")) {
    const [url, ...rest] = storageKeyValue.split("::")
    return { url, rowKey: rest.join("::") }
  }
  return { url: fallbackUrl, rowKey: storageKeyValue }
}

export function parseHealStorageKey(storageKeyValue: string): { url: string; rowKey: string } {
  return parseStorageKey(storageKeyValue, "")
}

function isNavigableHealUrl(url: string): boolean {
  const trimmed = String(url || "").trim()
  return trimmed.startsWith("http://") || trimmed.startsWith("https://")
}

/** Resolve page URL for a heal row from row fields, storage keys, or heal URL. */
export function resolveHealRowSourceUrl(
  row: { source_url?: string; storage_key?: string; row_key?: string; scenario_id?: string },
  rowKeys: string[] = [],
  healUrl?: string
): string {
  const direct = String(row.source_url || "").trim()
  if (isNavigableHealUrl(direct)) return direct

  const storageKey = String(row.storage_key || row.row_key || "").trim()
  if (storageKey.includes("::")) {
    const { url } = parseHealStorageKey(storageKey)
    if (isNavigableHealUrl(url)) return url
  }

  const scenarioId = String(row.scenario_id || "").trim().toLowerCase()
  for (const key of rowKeys) {
    if (scenarioId && key.toLowerCase().includes(scenarioId)) {
      const { url } = parseHealStorageKey(key)
      if (isNavigableHealUrl(url)) return url
    }
  }
  for (const key of rowKeys) {
    const { url } = parseHealStorageKey(key)
    if (isNavigableHealUrl(url)) return url
  }

  const fallback = String(healUrl || "").trim()
  return isNavigableHealUrl(fallback) ? fallback : ""
}

export function enrichHealRowsWithSourceUrls<T extends { source_url?: string }>(
  rows: T[],
  rowKeys: string[] = [],
  healUrl?: string
): Array<T & { source_url?: string }> {
  return rows.map((row) => {
    const source_url = resolveHealRowSourceUrl(row, rowKeys, healUrl) || row.source_url
    return source_url ? { ...row, source_url } : row
  })
}

export function saveHealRecordsForBatch(
  projectId: number,
  batch: {
    rowKeys: string[]
    url: string
    implementationId: string
    configId: number
    issueTypes: string[]
    categories: string[]
    scenarioIds?: string[]
    platform?: "gtm" | "adobe_launch" | "aep_websdk"
    beforeSnapshots?: Record<
      string,
      { scenarioId: string; status: string; url: string; category?: string }
    >
    beforeHealthScore?: number
  }
): void {
  if (!projectId || !batch.implementationId || batch.rowKeys.length === 0) return
  const existing = readHealRecords(projectId)
  const healedAt = new Date().toISOString()
  const actorFields = healActorEventFields()
  const initialVerificationStatus: HealVerificationStatus =
    batch.platform === "adobe_launch" ||
    batch.platform === "aep_websdk" ||
    batch.platform === "gtm"
      ? "verifying"
      : "published_unverified"
  batch.rowKeys.forEach((key) => {
    const { url, rowKey } = parseStorageKey(key, batch.url)
    const prior = existing[key]
    const snapshot = batch.beforeSnapshots?.[key]
    const history = consolidateHealHistory([
      ...(prior?.history || []),
      {
        action: "healed",
        at: healedAt,
        ...actorFields,
        implementationId: batch.implementationId,
        verificationStatus: initialVerificationStatus,
        beforeStatus: snapshot?.status,
        afterStatus: undefined,
        scenarioId: snapshot?.scenarioId,
        beforeHealthScore: batch.beforeHealthScore,
      },
    ])
    existing[key] = {
      rowKey,
      url,
      implementationId: batch.implementationId,
      configId: batch.configId,
      healedAt,
      issueTypes: batch.issueTypes,
      categories: batch.categories,
      scenarioIds: batch.scenarioIds,
      platform: batch.platform,
      rolledBack: false,
      verificationStatus: initialVerificationStatus,
      beforeHealthScore: batch.beforeHealthScore,
      history,
    }
  })
  writeHealRecords(projectId, existing)
}

export function updateHealRecordVerification(
  projectId: number,
  results: Record<string, HealVerificationResult>,
  options?: {
    beforeHealthScore?: number
    verificationAuditId?: number
  }
): void {
  if (!projectId || !Object.keys(results).length) return
  const existing = readHealRecords(projectId)
  const overallDelta = computeHealthScoreDelta(
    options?.beforeHealthScore,
    Object.values(results).find((result) => result.afterHealthScore != null)
      ?.afterHealthScore
  )

  Object.entries(results).forEach(([storageKey, result]) => {
    const record = existing[storageKey]
    if (!record) return
    const rowDelta = computeHealthScoreDelta(
      options?.beforeHealthScore ?? record.beforeHealthScore,
      result.afterHealthScore
    )
    const history = consolidateHealHistory(
      (record.history || []).map((event) => {
        if (
          event.action !== "healed" ||
          String(event.implementationId || "") !== String(record.implementationId || "")
        ) {
          return event
        }
        return {
          ...event,
          verificationStatus: result.verificationStatus,
          beforeStatus: result.beforeStatus,
          afterStatus: result.afterStatus,
          scenarioId: result.scenarioId,
          category: result.category ?? event.category ?? record.category,
          beforeHealthScore:
            options?.beforeHealthScore ?? event.beforeHealthScore ?? record.beforeHealthScore,
          afterHealthScore: result.afterHealthScore,
          scoreDelta: rowDelta.delta ?? overallDelta.delta,
          beforeCategoryScore: result.beforeCategoryScore,
          afterCategoryScore: result.afterCategoryScore,
          categoryScoreDelta: result.categoryScoreDelta,
          verificationAuditId: options?.verificationAuditId,
        }
      })
    )
    existing[storageKey] = {
      ...record,
      category: result.category ?? record.category,
      verificationStatus: result.verificationStatus,
      beforeHealthScore: options?.beforeHealthScore ?? record.beforeHealthScore,
      afterHealthScore: result.afterHealthScore,
      scoreDelta: rowDelta.delta ?? overallDelta.delta,
      beforeCategoryScore: result.beforeCategoryScore,
      afterCategoryScore: result.afterCategoryScore,
      categoryScoreDelta: result.categoryScoreDelta,
      verificationAuditId: options?.verificationAuditId,
      history,
    }
  })
  writeHealRecords(projectId, existing)
}

/** Keep history but clear active heal so Auto Heal Now is shown again. */
/**
 * Keep a just-applied local rollback when the backend still reports the same
 * heal as active (common until the next refetch). Clear it when backend heal
 * activity is newer than the local rollback (re-heal / corrected server state).
 */
export function shouldPreserveOptimisticRollback(
  prior: AuditHealRecord | undefined,
  backendRolledBack: boolean,
  backendHealedAt?: string
): boolean {
  if (backendRolledBack || !prior?.rolledBack) return false
  const localRolledAt = Date.parse(String(prior.rolledBackAt || ""))
  if (!Number.isFinite(localRolledAt)) return true
  const backendAt = Date.parse(String(backendHealedAt || ""))
  if (!Number.isFinite(backendAt)) return true
  return localRolledAt >= backendAt
}

export function recordHealRollback(
  projectId: number,
  storageKeyValue: string,
  implementationId?: string
): void {
  const existing = readHealRecords(projectId)
  const record = existing[storageKeyValue]
  if (!record) return
  const actorFields = healActorEventFields()
  const implId = implementationId || record.implementationId
  const rolledBackAt = new Date().toISOString()
  const history = consolidateHealHistory([
    ...(record.history || []),
    {
      action: "rolled_back",
      at: rolledBackAt,
      ...actorFields,
      implementationId: implId,
    },
  ])
  // Keep platform/config/scenario fields so status cells and later merges stay coherent.
  existing[storageKeyValue] = {
    ...record,
    history,
    rolledBack: true,
    rolledBackAt,
    implementationId: undefined,
  }
  writeHealRecords(projectId, existing)
}

export function markHealRecordRolledBack(projectId: number, rowKey: string): void {
  recordHealRollback(projectId, rowKey)
}

/** @deprecated Use recordHealRollback to preserve history. */
export function clearHealRecord(projectId: number, storageKeyValue: string): void {
  recordHealRollback(projectId, storageKeyValue)
}

export function isAlreadyRolledBackMessage(message: string): boolean {
  return /already rolled back/i.test(message)
}

export function isImplementationNotFoundMessage(message: string): boolean {
  return /implementation[\s'"]+[^'"]*[\s'"]+was not found/i.test(message) ||
    /implementation not found/i.test(message)
}

function isBackendHealDeployRollbackReady(item: Record<string, unknown>): boolean {
  const manifest =
    (item.deploy_manifest as Record<string, unknown> | undefined) ||
    (item.heal_manifest as Record<string, unknown> | undefined) ||
    {}
  const deployStatus = String(manifest.deploy_status || "").trim().toLowerCase()
  const completedAt = String(item.completed_at || "").trim()
  if (deployStatus === "running" || deployStatus === "failed") return false
  if (deployStatus === "completed") return true
  return Boolean(completedAt)
}

export function collectBackendRollbackReadyImplementationIds(
  autotagRes: unknown,
  historyKey: "gtm_heal_history" | "adobe_heal_history"
): Set<string> {
  const ids = new Set<string>()
  for (const item of collectHealHistoryEntries(autotagRes, historyKey)) {
    if (!item || typeof item !== "object") continue
    const record = item as Record<string, unknown>
    if (!isBackendHealDeployRollbackReady(record)) continue
    const implementationId = String(record.implementation_id || "").trim()
    if (implementationId) ids.add(implementationId)
  }
  return ids
}

/** Any heal deploy the backend knows about — including in-flight runs not rollback-ready yet. */
export function collectBackendHealImplementationIds(
  autotagRes: unknown,
  historyKey: "gtm_heal_history" | "adobe_heal_history"
): Set<string> {
  const ids = new Set<string>()
  for (const item of collectHealHistoryEntries(autotagRes, historyKey)) {
    if (!item || typeof item !== "object") continue
    const record = item as Record<string, unknown>
    const implementationId = String(record.implementation_id || "").trim()
    if (implementationId) ids.add(implementationId)
  }
  // Config / completion ids can land before adobe_heal_history is rewritten —
  // keep in-flight local heals from being pruned on that race.
  const response = (autotagRes || {}) as { configurations?: unknown[] }
  const configurations = Array.isArray(response.configurations)
    ? (response.configurations as Array<Record<string, unknown>>)
    : []
  for (const config of configurations) {
    const configImpl = String(config.implementation_id || "").trim()
    if (configImpl) ids.add(configImpl)
    const completion =
      config.completion_details && typeof config.completion_details === "object"
        ? (config.completion_details as Record<string, unknown>)
        : null
    if (!completion) continue
    const completionImpl = String(completion.implementation_id || "").trim()
    if (completionImpl) ids.add(completionImpl)
    const proof =
      completion.proof && typeof completion.proof === "object"
        ? (completion.proof as Record<string, unknown>)
        : null
    const proofImpl = String(proof?.implementation_id || "").trim()
    if (proofImpl) ids.add(proofImpl)
  }
  return ids
}

function pruneOrphanLocalHealRecords(
  records: Record<string, AuditHealRecord>,
  backendImplementationIds: Set<string>
): Record<string, AuditHealRecord> {
  const next = { ...records }
  for (const key of Object.keys(next)) {
    const record = next[key]
    const implId = resolveHealRecordImplementationId(record)
    if (!implId || record.rolledBack) continue
    // Always keep in-flight heals. by-project often returns before history /
    // completion carries the new implementation_id; pruning here removed
    // Rollback immediately after Auto Heal completed.
    if (isHealRecordAwaitingProof(record)) {
      continue
    }
    if (!backendImplementationIds.has(implId)) {
      delete next[key]
    }
  }
  return next
}

function applyCompletionProofState(
  record: AuditHealRecord,
  completion: Record<string, unknown> | undefined
): AuditHealRecord {
  if (!completion || typeof completion !== "object") return record
  const mapped = resolveCompletionVerificationStatus(completion)
  const lastVerifiedAt = String(completion.last_verified_at || "").trim() || undefined
  const regressionDetected = Boolean(completion.regression_detected)
  const latestHistory = latestProofHistoryEntry(completion)
  const historyEvents: HealStatusEvent[] = [...(record.history || [])]
  if (latestHistory?.completed_at && latestHistory.source?.includes("recheck")) {
    historyEvents.push({
      action: "recheck",
      at: String(latestHistory.completed_at),
      verificationStatus: mapCanonicalVerificationStatus(latestHistory.verification_status),
      regressionDetected: Boolean(latestHistory.regression_detected),
    })
  }

  // Prefer per-row inconclusive/partial over impl-wide VERIFIED so multi-row
  // heals can show mixed outcomes. Do NOT prefer a leftover "failed" from an
  // earlier heal on the same storage key — that blocked UI from showing
  // deferred proof VERIFIED after a successful re-heal.
  const mixedRowStatuses = new Set(["inconclusive", "partial"])
  const existingStatus = String(record.verificationStatus || "").toLowerCase()
  const completionImplId = String(
    completion.implementation_id ||
      (completion.proof && typeof completion.proof === "object"
        ? (completion.proof as Record<string, unknown>).implementation_id
        : "") ||
      ""
  ).trim()
  const recordImplId = String(record.implementationId || "").trim()
  const sameImplementation =
    !completionImplId || !recordImplId || completionImplId === recordImplId
  const preferRowStatus =
    sameImplementation &&
    mapped === "verified" &&
    mixedRowStatuses.has(existingStatus)

  const effectiveStatus = preferRowStatus
    ? (record.verificationStatus as HealVerificationStatus)
    : pickStrongerVerificationStatus(mapped, record.verificationStatus) ||
      mapped ||
      record.verificationStatus

  if (effectiveStatus) {
    for (let index = 0; index < historyEvents.length; index += 1) {
      const event = historyEvents[index]
      if (
        event.action === "healed" &&
        String(event.implementationId || "") === String(record.implementationId || "")
      ) {
        const beforeStatus = String(event.beforeStatus || "").trim()
        const eventAlreadyMixed = mixedRowStatuses.has(
          String(event.verificationStatus || "").toLowerCase()
        )
        const nextStatus =
          preferRowStatus && eventAlreadyMixed
            ? event.verificationStatus
            : effectiveStatus
        historyEvents[index] = {
          ...event,
          verificationStatus: nextStatus,
          at: lastVerifiedAt || event.at,
          afterStatus:
            event.afterStatus ||
            (nextStatus === "verified" && beforeStatus ? "PASS" : undefined),
        }
      }
    }
  }
  return normalizeHealRecord({
    ...record,
    verificationStatus: effectiveStatus || record.verificationStatus,
    lastVerifiedAt: lastVerifiedAt || record.lastVerifiedAt,
    regressionDetected: regressionDetected || record.regressionDetected,
    history: historyEvents.length ? historyEvents : record.history,
  })
}

function applyCompletionProofToAdobeRecords(
  records: Record<string, AuditHealRecord>,
  autotagRes: unknown
): Record<string, AuditHealRecord> {
  const response = (autotagRes || {}) as { configurations?: unknown[] }
  const configurations = Array.isArray(response.configurations)
    ? (response.configurations as Array<Record<string, unknown>>)
    : []
  if (!configurations.length) return records

  const next = { ...records }
  for (const config of configurations) {
    const completion = config.completion_details
    if (!completion || typeof completion !== "object") continue
    const implId = String(
      config.implementation_id || (completion as Record<string, unknown>).implementation_id || ""
    ).trim()
    if (!implId) continue
    for (const key of Object.keys(next)) {
      const record = next[key]
      if (!record || String(record.implementationId || "") !== implId) continue
      next[key] = applyCompletionProofState(record, completion as Record<string, unknown>)
    }
  }
  return next
}


export function mergeHealRecordsFromBackend(
  projectId: number,
  autotagRes: unknown,
  options?: { historyKey?: "gtm_heal_history" | "adobe_heal_history"; platform?: "gtm" | "adobe_launch" | "aep_websdk" }
): Record<string, AuditHealRecord> {
  const historyKey = options?.historyKey || "gtm_heal_history"
  const platform = options?.platform || (historyKey === "adobe_heal_history" ? "adobe_launch" : "gtm")
  const merged = { ...readHealRecords(projectId) }
  const backendHistory = collectHealHistoryEntries(autotagRes, historyKey)
    .slice()
    .sort((left, right) => {
      const leftAt = Date.parse(
        String((left as { completed_at?: string })?.completed_at || "")
      )
      const rightAt = Date.parse(
        String((right as { completed_at?: string })?.completed_at || "")
      )
      const leftTs = Number.isFinite(leftAt) ? leftAt : 0
      const rightTs = Number.isFinite(rightAt) ? rightAt : 0
      return leftTs - rightTs
    })
  const backendRollbackReadyIds = collectBackendRollbackReadyImplementationIds(
    autotagRes,
    historyKey
  )
  const backendHealImplementationIds = collectBackendHealImplementationIds(
    autotagRes,
    historyKey
  )

  for (const item of backendHistory) {
    if (!item || typeof item !== "object") continue
    const historyItem = item as Record<string, unknown>
    if (!isBackendHealDeployRollbackReady(historyItem)) continue
    const implId = String(historyItem.implementation_id || "").trim()
    if (!implId) continue

    const manifest =
      (historyItem.deploy_manifest as Record<string, unknown> | undefined) ||
      (historyItem.heal_manifest as Record<string, unknown> | undefined) ||
      {}
    const healCtx = (manifest.heal_context || {}) as Record<string, unknown>
    const rowKeys = [
      ...((historyItem.row_keys as unknown[] | undefined) || []),
      ...(Array.isArray(healCtx.row_keys) ? healCtx.row_keys : []),
    ]
      .map((key) => String(key || "").trim())
      .filter(Boolean)

    if (rowKeys.length === 0) continue

    const actorEmail =
      String(
        historyItem.actor_email ||
          manifest.healed_by_email ||
          ""
      ).trim() || undefined
    const actorRole = String(historyItem.actor_role || "").trim() || undefined
    const healedAt =
      String(historyItem.completed_at || manifest.healed_at || "").trim() ||
      new Date().toISOString()
    const configId = Number(historyItem.config_id || 0) || undefined
    const manifestRolledBack = Boolean(manifest.rolled_back)
    const rolledBackAt = manifest.rolled_back_at
      ? String(manifest.rolled_back_at)
      : undefined
    const rolledBackByEmail =
      String(manifest.rolled_back_by_email || "").trim() || undefined
    const issueTypes = Array.isArray(healCtx.issue_types)
      ? healCtx.issue_types.map((value) => String(value))
      : []
    const categories = Array.isArray(healCtx.categories)
      ? healCtx.categories.map((value) => String(value))
      : []
    const scenarioIds = Array.isArray(healCtx.scenario_ids)
      ? healCtx.scenario_ids.map((value) => String(value))
      : Array.isArray(historyItem.scenario_ids)
        ? (historyItem.scenario_ids as unknown[]).map((value) => String(value))
        : []
    const launchRules = ["created", "updated"].flatMap((field) => {
      const bucket = manifest[field]
      if (Array.isArray(bucket)) {
        return (bucket as Array<Record<string, unknown>>).filter((item) =>
          ["rule", "rules"].includes(String(item.type || "").toLowerCase())
        )
      }
      const nested = bucket as Record<string, unknown> | undefined
      return Array.isArray(nested?.rules)
        ? (nested.rules as Array<Record<string, unknown>>)
        : []
    })
    const activeLaunchScenarios = new Set<string>()
    const rolledBackLaunchScenarios = new Set<string>()
    if (platform === "adobe_launch") {
      launchRules.forEach((rule) => {
        const scenarioId = String(rule.scenario_id || "").trim()
        if (!scenarioId) return
        if (rule.rolled_back) rolledBackLaunchScenarios.add(scenarioId)
        else activeLaunchScenarios.add(scenarioId)
      })
    }
    const verification = (manifest.verification || {}) as Record<string, unknown>
    const verificationBeforeCategoryScores =
      verification.before_category_scores &&
      typeof verification.before_category_scores === "object"
        ? (verification.before_category_scores as Record<string, number>)
        : undefined
    const verificationAfterCategoryScores =
      verification.after_category_scores &&
      typeof verification.after_category_scores === "object"
        ? (verification.after_category_scores as Record<string, number>)
        : undefined
    const rowResults = Array.isArray(verification.row_results)
      ? (verification.row_results as Array<Record<string, unknown>>)
      : []
    const rowResultByKey = new Map<string, Record<string, unknown>>()
    rowResults.forEach((row) => {
      const storageKey = String(row.storage_key || row.row_key || "").trim()
      if (storageKey) rowResultByKey.set(storageKey, row)
    })

    for (const key of [...new Set(rowKeys)]) {
      const prior = merged[key]
      const { url, rowKey } = parseStorageKey(key, prior?.url || "")
      const rowResult = rowResultByKey.get(key)
      const keyParts = key.split("::")
      const rowScenarioId =
        String(rowResult?.scenario_id || "").trim() ||
        (keyParts.length >= 3 ? keyParts[keyParts.length - 2].trim() : "")
      const rolledBack =
        manifestRolledBack ||
        (platform === "adobe_launch" &&
          !!rowScenarioId &&
          rolledBackLaunchScenarios.has(rowScenarioId) &&
          !activeLaunchScenarios.has(rowScenarioId))
      const healedActor = isAdminActor({ email: actorEmail, role: actorRole })
        ? { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
        : { userEmail: actorEmail, userRole: actorRole }
      const rowCategory = rowResult?.category ? String(rowResult.category) : ""
      const rowVerificationStatus =
        mapCanonicalVerificationStatus(String(rowResult?.verification_status || "")) || undefined
      const rowBeforeStatus = rowResult?.before_status
        ? String(rowResult.before_status)
        : undefined
      const rowAfterStatus = rowResult?.after_status
        ? String(rowResult.after_status)
        : rowVerificationStatus === "verified" && rowBeforeStatus
          ? "PASS"
          : undefined
      const events: HealStatusEvent[] = [
        ...(prior?.history || []),
        {
          action: "healed",
          at: healedAt,
          ...healedActor,
          implementationId: implId,
          verificationStatus: rowVerificationStatus,
          beforeStatus: rowBeforeStatus,
          afterStatus: rowAfterStatus,
          scenarioId: rowResult?.scenario_id ? String(rowResult.scenario_id) : undefined,
          category: rowResult?.category ? String(rowResult.category) : undefined,
          beforeHealthScore:
            typeof verification.before_health_score === "number"
              ? verification.before_health_score
              : undefined,
          afterHealthScore:
            typeof verification.after_health_score === "number"
              ? verification.after_health_score
              : typeof rowResult?.after_health_score === "number"
                ? (rowResult.after_health_score as number)
                : undefined,
          scoreDelta:
            typeof verification.score_delta === "number"
              ? verification.score_delta
              : typeof rowResult?.score_delta === "number"
                ? (rowResult.score_delta as number)
                : undefined,
          beforeCategoryScore:
            typeof rowResult?.before_category_score === "number"
              ? (rowResult.before_category_score as number)
              : rowCategory && verificationBeforeCategoryScores?.[rowCategory] != null
                ? verificationBeforeCategoryScores[rowCategory]
                : undefined,
          afterCategoryScore:
            typeof rowResult?.after_category_score === "number"
              ? (rowResult.after_category_score as number)
              : rowCategory && verificationAfterCategoryScores?.[rowCategory] != null
                ? verificationAfterCategoryScores[rowCategory]
                : undefined,
          categoryScoreDelta:
            typeof rowResult?.category_score_delta === "number"
              ? (rowResult.category_score_delta as number)
              : undefined,
          verificationAuditId:
            typeof verification.verification_audit_id === "number"
              ? verification.verification_audit_id
              : undefined,
        },
      ]
      if (rolledBack) {
        const rollbackActor = isAdminActor({ email: rolledBackByEmail })
          ? { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
          : { userEmail: rolledBackByEmail }
        events.push({
          action: "rolled_back",
          at: rolledBackAt || healedAt,
          ...rollbackActor,
          implementationId: implId,
        })
      }
      const history = consolidateHealHistory(events)

      const localImplId = String(prior?.implementationId || "").trim()
      const backendImplMatchesLocal = !localImplId || localImplId === implId
      const preserveLocalActiveHeal =
        !!localImplId &&
        prior?.rolledBack !== true &&
        !rolledBack &&
        backendImplMatchesLocal &&
        backendRollbackReadyIds.has(localImplId)

      // Early by-project polls can arrive before the newest history row is
      // committed. Do not let an older history item (including rolled-back
      // scenarios) replace a local in-flight heal for a different implementation.
      const preserveLocalInFlightHeal =
        !!localImplId &&
        localImplId !== implId &&
        prior?.rolledBack !== true &&
        isHealRecordAwaitingProof(prior)

      if (preserveLocalInFlightHeal && prior) {
        merged[key] = normalizeHealRecord({
          ...prior,
          history,
          configId: configId || prior.configId,
          issueTypes: prior.issueTypes?.length ? prior.issueTypes : issueTypes,
          categories: prior.categories?.length ? prior.categories : categories,
          scenarioIds: prior.scenarioIds?.length ? prior.scenarioIds : scenarioIds,
        })
        continue
      }

      // Never carry a previous implementation's verificationStatus onto a new
      // heal of the same storage key (stale "failed" blocked VERIFIED in the UI).
      const rowMappedStatus = mapCanonicalVerificationStatus(
        String(rowResult?.verification_status || "")
      )
      const inheritedPriorStatus =
        backendImplMatchesLocal ? prior?.verificationStatus : undefined

      const effectiveRolledBack =
        Boolean(rolledBack) ||
        shouldPreserveOptimisticRollback(prior, Boolean(rolledBack), healedAt)

      merged[key] = {
        rowKey: prior?.rowKey || rowKey,
        url: prior?.url || url,
        issueTypes: prior?.issueTypes?.length ? prior.issueTypes : issueTypes,
        categories: prior?.categories?.length ? prior.categories : categories,
        scenarioIds: prior?.scenarioIds?.length ? prior.scenarioIds : scenarioIds,
        platform: prior?.platform || platform,
        configId: configId || prior?.configId,
        healedAt: preserveLocalActiveHeal
          ? prior?.healedAt || healedAt
          : healedAt || prior?.healedAt,
        history,
        category: rowResult?.category
          ? String(rowResult.category)
          : prior?.category,
        verificationStatus: rowMappedStatus || inheritedPriorStatus,
        beforeHealthScore:
          typeof verification.before_health_score === "number"
            ? verification.before_health_score
            : prior?.beforeHealthScore,
        afterHealthScore:
          typeof verification.after_health_score === "number"
            ? verification.after_health_score
            : prior?.afterHealthScore,
        scoreDelta:
          typeof verification.score_delta === "number"
            ? verification.score_delta
            : prior?.scoreDelta,
        beforeCategoryScore:
          typeof rowResult?.before_category_score === "number"
            ? (rowResult.before_category_score as number)
            : rowCategory && verificationBeforeCategoryScores?.[rowCategory] != null
              ? verificationBeforeCategoryScores[rowCategory]
              : prior?.beforeCategoryScore,
        afterCategoryScore:
          typeof rowResult?.after_category_score === "number"
            ? (rowResult.after_category_score as number)
            : rowCategory && verificationAfterCategoryScores?.[rowCategory] != null
              ? verificationAfterCategoryScores[rowCategory]
              : prior?.afterCategoryScore,
        categoryScoreDelta:
          typeof rowResult?.category_score_delta === "number"
            ? (rowResult.category_score_delta as number)
            : prior?.categoryScoreDelta,
        verificationAuditId:
          typeof verification.verification_audit_id === "number"
            ? verification.verification_audit_id
            : prior?.verificationAuditId,
        implementationId: preserveLocalActiveHeal
          ? prior?.implementationId
          : effectiveRolledBack
            ? undefined
            : implId || prior?.implementationId,
        // Prefer backend rolled_back; keep optimistic local rollback only while
        // backend heal timestamps are still older than the local rollback.
        rolledBack: effectiveRolledBack,
        rolledBackAt: effectiveRolledBack
          ? rolledBack
            ? rolledBackAt
            : prior?.rolledBackAt
          : undefined,
      }
    }
  }

  Object.keys(merged).forEach((key) => {
    merged[key] = normalizeHealRecord(merged[key])
  })

  const pruned = pruneOrphanLocalHealRecords(merged, backendHealImplementationIds)
  // GTM (and any caller using this path) can pick up completion_details.proof
  // written by /gtm/heal-runtime-proof or deferred proof jobs.
  const withProof =
    platform === "gtm"
      ? applyCompletionProofToAdobeRecords(pruned, autotagRes)
      : pruned

  if (projectId) {
    writeHealRecords(projectId, withProof)
  }
  return withProof
}

export function mergeAdobeHealRecordsFromBackend(
  projectId: number,
  autotagRes: unknown
): Record<string, AuditHealRecord> {
  const merged = mergeHealRecordsFromBackend(projectId, autotagRes, {
    historyKey: "adobe_heal_history",
    platform: "adobe_launch",
  })
  return applyCompletionProofToAdobeRecords(merged, autotagRes)
}

/**
 * Merge AEP Web SDK heal state from the backend (cross-browser truth).
 *
 * AEP heals live in ``completion_details.aep_heal_manifest`` on the config row
 * (per-rule ``scenario_id`` + ``rolled_back`` flags accumulated across
 * deploys), not in the schema heal histories the GTM/Adobe merge reads. This
 * is what lets an editor's or viewer's browser show healed / rolled-back chips
 * for heals an admin ran elsewhere.
 *
 * Correctness notes (each fixes a verified gap):
 * - configs iterate oldest → newest so the NEWEST manifest wins per row key;
 * - a row binds to a rule by STRICT equality on the storage key's scenario
 *   segment (never substring matching over the whole key);
 * - actor identity comes from ``healed_by_email`` / the rollback result, so
 *   other browsers never show "Unknown user";
 * - stale AEP-only local records whose implementation no backend manifest
 *   carries are pruned (their rollback buttons would burn approvals).
 */
export function mergeAepHealRecordsFromBackend(
  projectId: number,
  autotagRes: unknown
): Record<string, AuditHealRecord> {
  const merged = { ...readHealRecords(projectId) }
  const response = (autotagRes || {}) as { configurations?: unknown[] }
  const configurations = Array.isArray(response.configurations)
    ? (response.configurations as Array<Record<string, unknown>>)
    : []
  const ordered = [...configurations].sort(
    (a, b) => (Number(a?.id) || 0) - (Number(b?.id) || 0)
  )
  const backendImplementationIds = new Set<string>()

  for (const config of ordered) {
    const completion = (config.completion_details || {}) as Record<string, unknown>
    const manifest = completion.aep_heal_manifest as Record<string, unknown> | undefined
    if (!manifest || typeof manifest !== "object") continue
    // The backend's canonical manifest (develop step3 refactor, §13.5) stores ``created``
    // as a FLAT LIST whose entries carry type: "rule" | "data_element"; older manifests
    // used nested {rules: [...], data_elements: [...]}. Accept both — mirroring the
    // backend's as_nested_buckets — or every AEP heal record silently vanishes from the UI.
    const rawCreated = manifest.created
    let rules: Array<Record<string, unknown>> = []
    let dataElements: Array<Record<string, unknown>> = []
    if (Array.isArray(rawCreated)) {
      for (const item of rawCreated as Array<Record<string, unknown>>) {
        if (!item || typeof item !== "object") continue
        const kind = String(item.type || "").toLowerCase()
        if (kind === "rule" || kind === "rules") rules.push(item)
        else if (kind === "data_element" || kind === "data_elements") dataElements.push(item)
      }
    } else {
      const created = (rawCreated || {}) as Record<string, unknown>
      rules = Array.isArray(created.rules)
        ? (created.rules as Array<Record<string, unknown>>)
        : []
      dataElements = Array.isArray(created.data_elements)
        ? (created.data_elements as Array<Record<string, unknown>>)
        : []
    }
    const healCtx = (manifest.heal_context || {}) as Record<string, unknown>
    const rowKeys = (Array.isArray(healCtx.row_keys) ? healCtx.row_keys : [])
      .map((key) => String(key || "").trim())
      .filter(Boolean)
    if (rules.length === 0 || rowKeys.length === 0) continue

    // The manifest's own id is authoritative — the config's latest stamp can
    // belong to a killed run that never deployed (live 2026-07-12).
    const implId = String(
      manifest.implementation_id || config.implementation_id || ""
    ).trim()
    if (implId) backendImplementationIds.add(implId)

    const healedByEmail = String(manifest.healed_by_email || "").trim() || undefined
    const healedAt =
      String(
        completion.implementation_completed_at || manifest.healed_at || ""
      ).trim() || new Date().toISOString()
    const rollbackResult = (completion.aep_rollback_result || {}) as Record<string, unknown>
    const rolledBackAt =
      String(rollbackResult.completed_at || manifest.rolled_back_at || "").trim() ||
      undefined
    const rolledBackByEmail =
      String(
        rollbackResult.rolled_back_by_email || manifest.rolled_back_by_email || ""
      ).trim() || undefined

    const activeScenarios = new Set<string>()
    const rolledBackScenarios = new Set<string>()
    for (const rule of rules) {
      const scenarioId = String(rule?.scenario_id || "").trim()
      if (!scenarioId) continue
      if (rule?.rolled_back) rolledBackScenarios.add(scenarioId)
      else activeScenarios.add(scenarioId)
    }

    const issueTypes = Array.isArray(healCtx.issue_types)
      ? healCtx.issue_types.map((value) => String(value))
      : []
    const categories = Array.isArray(healCtx.categories)
      ? healCtx.categories.map((value) => String(value))
      : []

    const executionModeRaw = String(
      manifest.execution_mode || completion.execution_mode || ""
    ).trim()
    const executionMode =
      executionModeRaw.toLowerCase() === "simulated"
        ? ("simulated" as const)
        : executionModeRaw.toLowerCase() === "live"
          ? ("live" as const)
          : undefined

    for (const key of [...new Set(rowKeys)]) {
      // Storage keys are "<url>::<category>::<scenario>::<index>" — bind the
      // row to its rule via the scenario SEGMENT, compared strictly.
      const parts = key.split("::")
      const scenarioSegment = parts.length >= 3 ? parts[parts.length - 2].trim() : ""
      const isActive = !!scenarioSegment && activeScenarios.has(scenarioSegment)
      const isRolledBack =
        !isActive && !!scenarioSegment && rolledBackScenarios.has(scenarioSegment)
      if (!isActive && !isRolledBack) continue

      const prior = merged[key]
      const { url, rowKey } = parseStorageKey(key, prior?.url || "")
      const healedActor = isAdminActor({ email: healedByEmail })
        ? { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
        : { userEmail: healedByEmail }
      // Drop stale AEP events whose deploy no backend manifest carries —
      // earlier merges could mint them off a killed run's config stamp.
      const priorHistory = (prior?.history || []).filter((event) => {
        const eventImpl = String(event.implementationId || "")
        if (!eventImpl.startsWith("aep_impl_")) return true
        return eventImpl === implId || backendImplementationIds.has(eventImpl)
      })
      // Manifest names for THIS row's scenario — the history reads like the Preview
      // dialog ("Created rule: …") and matches what is visible in Adobe.
      const scenarioRules = rules.filter(
        (rule) => String(rule?.scenario_id || "").trim() === scenarioSegment
      )
      const createdRuleNames = scenarioRules
        .map((rule) => String(rule?.name || "").trim())
        .filter(Boolean)
      const removedRuleNames = scenarioRules
        .filter((rule) => !!rule?.rolled_back)
        .map((rule) => String(rule?.name || "").trim())
        .filter(Boolean)
      const createdDataElementCount = dataElements.filter(
        (de) => String(de?.scenario_id || "").trim() === scenarioSegment
      ).length

      const completionVerification = mapCanonicalVerificationStatus(
        String(completion.verification_status || "")
      )
      const preservedVerification =
        completionVerification ||
        (prior?.verificationStatus &&
        ["verifying", "pending", "published_unverified", "verified", "failed", "inconclusive", "partial"].includes(
          String(prior.verificationStatus)
        )
          ? prior.verificationStatus
          : undefined)

      const events: HealStatusEvent[] = [
        ...priorHistory,
        {
          action: "healed",
          at: healedAt,
          ...healedActor,
          implementationId: implId || undefined,
          scenarioId: scenarioSegment || undefined,
          createdRuleNames: createdRuleNames.length ? createdRuleNames : undefined,
          createdDataElementCount: createdDataElementCount || undefined,
          executionMode,
          verificationStatus: preservedVerification,
        },
      ]
      if (isRolledBack) {
        const rollbackActor = isAdminActor({ email: rolledBackByEmail })
          ? { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
          : { userEmail: rolledBackByEmail }
        events.push({
          action: "rolled_back",
          at: rolledBackAt || healedAt,
          ...rollbackActor,
          implementationId: implId || undefined,
          removedRuleNames: removedRuleNames.length ? removedRuleNames : undefined,
        })
      }

      const effectiveRolledBack =
        Boolean(isRolledBack) ||
        shouldPreserveOptimisticRollback(prior, Boolean(isRolledBack), healedAt)

      merged[key] = {
        rowKey: prior?.rowKey || rowKey,
        url: prior?.url || url,
        issueTypes: prior?.issueTypes?.length ? prior.issueTypes : issueTypes,
        categories: prior?.categories?.length ? prior.categories : categories,
        scenarioIds: scenarioSegment ? [scenarioSegment] : prior?.scenarioIds || [],
        platform: "aep_websdk",
        configId: Number(config.id) || prior?.configId,
        healedAt: prior?.healedAt || healedAt,
        history: consolidateHealHistory(events),
        category: prior?.category,
        verificationStatus: preservedVerification,
        beforeHealthScore: prior?.beforeHealthScore,
        afterHealthScore: prior?.afterHealthScore,
        scoreDelta: prior?.scoreDelta,
        beforeCategoryScore: prior?.beforeCategoryScore,
        afterCategoryScore: prior?.afterCategoryScore,
        categoryScoreDelta: prior?.categoryScoreDelta,
        verificationAuditId: prior?.verificationAuditId,
        implementationId: effectiveRolledBack ? undefined : implId || prior?.implementationId,
        rolledBack: effectiveRolledBack,
        rolledBackAt: effectiveRolledBack
          ? isRolledBack
            ? rolledBackAt
            : prior?.rolledBackAt
          : undefined,
      }
      if (!effectiveRolledBack) {
        merged[key] = applyCompletionProofState(merged[key], completion)
      }
    }
  }

  // Prune stale AEP-only local records: an implementation no backend manifest
  // carries cannot be rolled back — offering the button just burns approvals.
  // Keep verifying/pending locals: the first post-heal by-project often arrives
  // before aep_heal_manifest is rewritten.
  for (const key of Object.keys(merged)) {
    const record = merged[key]
    const localImplId = String(record?.implementationId || "").trim()
    if (!localImplId || record.rolledBack) continue
    if (isHealRecordAwaitingProof(record)) continue
    const isAepRecord =
      record.platform === "aep_websdk" || localImplId.startsWith("aep_impl_")
    if (isAepRecord && !backendImplementationIds.has(localImplId)) {
      delete merged[key]
    }
  }

  Object.keys(merged).forEach((key) => {
    merged[key] = normalizeHealRecord(merged[key])
  })

  if (projectId) {
    writeHealRecords(projectId, merged)
  }
  return merged
}
