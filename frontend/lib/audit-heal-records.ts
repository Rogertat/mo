import { collectHealHistoryEntries } from "@/lib/audit-deploy-connection"
import { asString, firstString } from "@/lib/as-string"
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

function firstNumber(
  ...candidates: Array<number | undefined | null>
): number | undefined {
  for (const value of candidates) {
    if (typeof value === "number") return value
  }
  return undefined
}

function categoryScoreFromMaps(
  rowValue: unknown,
  category: string,
  scores: Record<string, number> | undefined,
  fallback?: number
): number | undefined {
  if (typeof rowValue === "number") return rowValue
  if (category && scores?.[category] != null) return scores[category]
  return fallback
}

function rolledBackAtValue(
  effectiveRolledBack: boolean,
  fromBackend: boolean,
  backendAt: string | undefined,
  priorAt: string | undefined
): string | undefined {
  if (!effectiveRolledBack) return undefined
  if (fromBackend) return backendAt
  return priorAt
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
    data_layer_correlation?: boolean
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
  /**
   * History is kept for this project even when the live deploy is gone from
   * autotag JSON (capped/overwritten). Rollback stays hidden until a live impl
   * is merged back.
   */
  archived?: boolean
}

/** Durable Heal/Rollback rows from `/projects/{id}/heal-rollback-history`. */
export type DurableProjectHealHistoryItem = {
  action?: string
  status?: string
  platform?: string
  implementation_id?: string | null
  actor_email?: string | null
  actor_role?: string | null
  row_keys?: unknown[] | null
  scenario_ids?: unknown[] | null
  execution_details?: Record<string, unknown> | null
  created_at?: string | null
  config_id?: number | null
}

/** The row's OWN scenario id (Phase 4 per-row rollback): from its healed history event,
 * else parsed from the rowKey (`category::scenario::index`). */
export function getRecordScenarioId(record: AuditHealRecord | undefined): string | undefined {
  if (!record) return undefined
  const healedEvent = [...(record.history ?? [])]
    .reverse()
    .find((event) => event.action === "healed" && event.scenarioId)
  if (healedEvent?.scenarioId) return healedEvent.scenarioId
  const parts = asString(record.rowKey).split("::")
  const fromKey = parts.length >= 3 ? asString(parts[1]) : ""
  return fromKey ?? undefined
}

export const HEAL_ROLLBACK_PLATFORMS = ["gtm", "adobe_launch", "aep_websdk"] as const

export type HealRollbackPlatform = (typeof HEAL_ROLLBACK_PLATFORMS)[number]

function sortedHealHistory(record?: AuditHealRecord | null): HealStatusEvent[] {
  return [...(record?.history ?? [])].sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()
  )
}

/** Active implementation id for rollback — record field or latest healed history event. */
export function resolveHealRecordImplementationId(
  record?: AuditHealRecord | null
): string | undefined {
  if (!record) return undefined
  if (record.rolledBack || record.archived) return undefined
  const direct = asString(record.implementationId)
  if (direct) return direct

  const latest = sortedHealHistory(record)[0]
  if (latest?.action === "rolled_back") return undefined

  const healed = sortedHealHistory(record).find(
    (event) => event.action === "healed" && asString(event.implementationId)
  )
  return healed ? asString(healed.implementationId) : undefined
}

export function isHealRecordReadyForRollback(
  record?: AuditHealRecord | null,
  platform?: string
): boolean {
  if (!record || record.rolledBack || record.archived) return false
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
    const raw = sessionStorage.getItem("user") ?? localStorage.getItem("user")
    if (!raw) return {}
    const parsed = JSON.parse(raw) as { email?: string; name?: string; role?: string }
    return {
      email: asString(parsed?.email) || undefined,
      name: asString(parsed?.name) || undefined,
      role: asString(parsed?.role).toLowerCase() || undefined,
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
  if (asString(actor.role).toLowerCase() === "admin") return true
  if (asString(actor.name) === ADMIN_DISPLAY_NAME) return true
  const email = asString(actor.email).toLowerCase()
  return email.length > 0 && LEGACY_ADMIN_EMAILS.has(email)
}

export function formatActorLabel(actor?: {
  email?: string
  name?: string
  role?: string
}): string {
  if (isAdminActor(actor)) return ADMIN_DISPLAY_NAME
  return actor?.name ?? actor?.email ?? "Unknown user"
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
  const implId = asString(event.implementationId)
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
  // Optimistic client "verifying" must lose to backend PUBLISHED_UNVERIFIED
  // (proof skipped / not scheduled) so a refresh does not spin forever.
  // Active post-heal proof re-stamps verifying after merge (see markHealRecordsVerifying).
  published_unverified: 1,
  verifying: 0,
  pending: 0,
}

function pickStrongerVerificationStatus(
  existing?: HealVerificationStatus,
  incoming?: HealVerificationStatus
): HealVerificationStatus | undefined {
  if (!incoming) return existing
  if (!existing) return incoming
  const existingRank = VERIFICATION_STATUS_RANK[asString(existing)] ?? -1
  const incomingRank = VERIFICATION_STATUS_RANK[asString(incoming)] ?? -1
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
    implementationId: existing.implementationId ?? incoming.implementationId,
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
  if (next.archived) {
    next.implementationId = undefined
    return next
  }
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

  if (event.action === "recheck") {
    if (event.regressionDetected) return "Regression detected"
    if (event.verificationStatus === "verified") return "Re-check · still verified"
    return "Re-check · verification failed"
  }

  const verificationLabels: Partial<Record<string, string>> = {
    verified: "Verification passed",
    inconclusive: "Verification inconclusive",
    failed: "Verification failed",
    partial: "Verification failed",
    verifying: "Verifying…",
    pending: "Verifying…",
  }
  const mapped = verificationLabels[asString(event.verificationStatus)]
  if (mapped) return mapped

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
    const removed = (event.removedRuleNames ?? [])
      .map((name) => asString(name))
      .filter(Boolean)
    if (!removed.length) return null
    return `Removed rule${removed.length > 1 ? "s" : ""}: ${removed.join(", ")}`
  }
  const created = (event.createdRuleNames ?? [])
    .map((name) => asString(name))
    .filter(Boolean)
  if (!created.length) return null
  const deCount = Number(event.createdDataElementCount ?? 0)
  const dePlural = deCount === 1 ? "" : "s"
  const suffix =
    deCount > 0 ? ` and ${deCount} data element${dePlural}` : ""
  const rulePlural = created.length > 1 ? "s" : ""
  return `Created rule${rulePlural}: ${created.join(", ")}${suffix}`
}

export function healVerificationSummary(record?: AuditHealRecord | null): string | null {
  if (!record || record.rolledBack) return null
  if (!record.implementationId && !record.history?.length) return null
  const labelSource = buildHealStatusDisplayEvent(record)
  return labelSource ? healStatusLabel(labelSource) : null
}

/**
 * Newest healed or rolled_back event (last-in / first-out). Rechecks stay in
 * full history, not on the Heal Status cell.
 */
export function resolveLatestHealOrRollbackEvent(
  record?: AuditHealRecord | null,
  events?: HealStatusEvent[]
): HealStatusEvent | null {
  const source = events ?? record?.history ?? []
  const changes = source.filter(
    (event) => event.action === "healed" || event.action === "rolled_back"
  )
  if (!changes.length) return null
  return [...changes].sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()
  )[0]
}

/**
 * Pick the heal history event the UI should treat as current for a row.
 * Prefer the active implementation; fall back to newest-by-time.
 */
export function resolveActiveHealStatusEvent(
  record?: AuditHealRecord | null
): HealStatusEvent | null {
  if (!record) return null
  const implId = asString(record.implementationId)
  const healedEvents = [...(record.history ?? [])].filter(
    (event) => event.action === "healed"
  )
  const forActiveImpl = implId
    ? healedEvents.filter(
        (event) => asString(event.implementationId) === implId
      )
    : []
  const latestHeal = (forActiveImpl.length ? forActiveImpl : healedEvents).sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()
  )[0]
  return latestHeal ?? null
}

/** Event used for Heal Status / Auto Heal labels — latest heal or rollback. */
export function buildHealStatusDisplayEvent(
  record?: AuditHealRecord | null
): HealStatusEvent | null {
  const latestChange = resolveLatestHealOrRollbackEvent(record)
  if (latestChange?.action === "rolled_back") return latestChange

  const latestHeal = resolveActiveHealStatusEvent(record)
  if (!latestHeal) return latestChange
  return {
    ...latestHeal,
    verificationStatus:
      pickStrongerVerificationStatus(
        latestHeal.verificationStatus,
        record?.verificationStatus
      ) ?? latestHeal.verificationStatus,
  }
}

/** True while deferred runtime proof may still be running for an Adobe heal row. */
export function isHealRecordAwaitingProof(record?: AuditHealRecord | null): boolean {
  if (!record?.implementationId || record.rolledBack) return false
  const status = asString(record.verificationStatus).toLowerCase()
  // published_unverified means publish finished without an in-flight proof job —
  // show "Published — verification pending", not an endless Verifying spinner.
  return status === "verifying" || status === "pending"
}

export function healScoreDeltaSummary(record?: AuditHealRecord | null): string | null {
  if (!record?.implementationId || record.rolledBack) return null
  const overall = formatHealthScoreDeltaLine(
    record.beforeHealthScore,
    record.afterHealthScore
  )
  const category = formatCategoryScoreDeltaLine({
    category: record.category ?? record.categories?.[0] ?? "Category",
    before: record.beforeCategoryScore,
    after: record.afterCategoryScore,
    delta: record.categoryScoreDelta,
  })
  return overall ?? category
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
          category: record.category ?? record.categories?.[0] ?? "Category",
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
  const trimmed = asString(url)
  return trimmed.startsWith("http://") || trimmed.startsWith("https://")
}

/** Resolve page URL for a heal row from row fields, storage keys, or heal URL. */
export function resolveHealRowSourceUrl(
  row: { source_url?: string; storage_key?: string; row_key?: string; scenario_id?: string },
  rowKeys: string[] = [],
  healUrl?: string
): string {
  const direct = asString(row.source_url)
  if (isNavigableHealUrl(direct)) return direct

  const storageKey = firstString(row.storage_key, row.row_key)
  if (storageKey.includes("::")) {
    const { url } = parseHealStorageKey(storageKey)
    if (isNavigableHealUrl(url)) return url
  }

  const scenarioId = asString(row.scenario_id).toLowerCase()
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

  const fallback = asString(healUrl)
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
  // GTM / Launch / AEP all start as verifying while post-heal runtime proof runs.
  const initialVerificationStatus: HealVerificationStatus =
    batch.platform === "aep_websdk" ||
    batch.platform === "adobe_launch" ||
    batch.platform === "gtm"
      ? "verifying"
      : "published_unverified"
  batch.rowKeys.forEach((key) => {
    const { url, rowKey } = parseStorageKey(key, batch.url)
    const prior = existing[key]
    const snapshot = batch.beforeSnapshots?.[key]
    const history = consolidateHealHistory([
      ...(prior?.history ?? []),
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
      archived: false,
      verificationStatus: initialVerificationStatus,
      beforeHealthScore: batch.beforeHealthScore,
      history,
    }
  })
  writeHealRecords(projectId, existing)
}

/** Re-apply verifying after a backend merge that flattened to PUBLISHED_UNVERIFIED. */
export function markHealRecordsVerifying(projectId: number, rowKeys: string[]): void {
  if (!projectId || !rowKeys.length) return
  const existing = readHealRecords(projectId)
  let changed = false
  for (const key of rowKeys) {
    const record = existing[key]
    if (!record || record.rolledBack) continue
    if (record.verificationStatus === "verifying") continue
    // Only lift publish-without-proof / empty — never clobber a finished proof.
    const status = String(record.verificationStatus ?? "").toLowerCase()
    if (status && status !== "published_unverified" && status !== "pending") continue
    existing[key] = { ...record, verificationStatus: "verifying" }
    changed = true
  }
  if (changed) writeHealRecords(projectId, existing)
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
      (record.history ?? []).map((event) => {
        if (
          event.action !== "healed" ||
          asString(event.implementationId) !== asString(record.implementationId)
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
/** Rollback saves often bump completed_at seconds before manifest.rolled_back lands. */
const ROLLBACK_BACKEND_SAVE_WINDOW_MS = 30_000

function resolveRolledBackImplementationId(prior: AuditHealRecord): string {
  const direct = asString(prior.implementationId)
  if (direct) return direct
  for (const event of sortedHealHistory(prior)) {
    if (event.action === "rolled_back" || event.action === "healed") {
      const implId = asString(event.implementationId)
      if (implId) return implId
    }
  }
  return ""
}

/**
 * Keep a just-applied local rollback when the backend still reports the same
 * heal as active (common until the next refetch). Clear it when backend heal
 * activity is newer than the local rollback (re-heal / corrected server state).
 */
export function shouldPreserveOptimisticRollback(
  prior: AuditHealRecord | undefined,
  backendRolledBack: boolean,
  backendHealedAt?: string,
  backendImplId?: string
): boolean {
  if (backendRolledBack || !prior?.rolledBack) return false

  const localImplId = resolveRolledBackImplementationId(prior)
  const backendImpl = asString(backendImplId)
  // Genuine re-heal: backend is tracking a different deploy for this row.
  if (backendImpl && localImplId && backendImpl !== localImplId) {
    return false
  }

  const localRolledAt = Date.parse(asString(prior.rolledBackAt))
  if (!Number.isFinite(localRolledAt)) return true
  const backendAt = Date.parse(asString(backendHealedAt))
  if (!Number.isFinite(backendAt)) return true
  if (backendAt <= localRolledAt) return true

  // Same deploy with a slightly newer timestamp is usually the rollback save
  // finishing (completed_at bump) before manifest.rolled_back is persisted.
  if (
    backendImpl &&
    localImplId &&
    backendImpl === localImplId &&
    backendAt - localRolledAt <= ROLLBACK_BACKEND_SAVE_WINDOW_MS
  ) {
    return true
  }

  return false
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
  const implId = implementationId ?? record.implementationId
  const rolledBackAt = new Date().toISOString()
  const history = consolidateHealHistory([
    ...(record.history ?? []),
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
  const lower = message.toLowerCase()
  if (lower.includes("implementation not found")) return true
  return /implementation[\s'"]{1,10}[^'"]{0,200}[\s'"]{1,10}was not found/i.test(message)
}

function isBackendHealDeployRollbackReady(item: Record<string, unknown>): boolean {
  const manifest =
    (item.deploy_manifest as Record<string, unknown> | undefined) ??
    (item.heal_manifest as Record<string, unknown> | undefined) ??
    {}
  const deployStatus = asString(manifest.deploy_status).toLowerCase()
  const completedAt = asString(item.completed_at)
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
    const implementationId = asString(record.implementation_id)
    if (implementationId) ids.add(implementationId)
  }
  return ids
}

function collectImplIdsFromConfigurations(
  ids: Set<string>,
  configurations: Array<Record<string, unknown>>
): void {
  for (const config of configurations) {
    const configImpl = asString(config.implementation_id)
    if (configImpl) ids.add(configImpl)
    const completion =
      config.completion_details && typeof config.completion_details === "object"
        ? (config.completion_details as Record<string, unknown>)
        : null
    if (!completion) continue
    const completionImpl = asString(completion.implementation_id)
    if (completionImpl) ids.add(completionImpl)
    const proof =
      completion.proof && typeof completion.proof === "object"
        ? (completion.proof as Record<string, unknown>)
        : null
    const proofImpl = asString(proof?.implementation_id)
    if (proofImpl) ids.add(proofImpl)
  }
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
    const implementationId = asString(record.implementation_id)
    if (implementationId) ids.add(implementationId)
  }
  // Config / completion ids can land before adobe_heal_history is rewritten —
  // keep in-flight local heals from being pruned on that race.
  const response = (autotagRes ?? {}) as { configurations?: unknown[] }
  const configurations = Array.isArray(response.configurations)
    ? (response.configurations as Array<Record<string, unknown>>)
    : []
  collectImplIdsFromConfigurations(ids, configurations)
  return ids
}

function archiveOrphanLocalHealRecords(
  records: Record<string, AuditHealRecord>,
  backendImplementationIds: Set<string>
): Record<string, AuditHealRecord> {
  const next = { ...records }
  for (const key of Object.keys(next)) {
    const record = next[key]
    if (!record || record.rolledBack) continue
    if (isHealRecordAwaitingProof(record)) continue
    const implId =
      asString(record.implementationId) ||
      (record.archived ? "" : resolveHealRecordImplementationId(record))
    if (!implId) continue
    if (backendImplementationIds.has(implId)) {
      if (record.archived) {
        next[key] = normalizeHealRecord({ ...record, archived: false, implementationId: implId })
      }
      continue
    }
    next[key] = normalizeHealRecord({
      ...record,
      archived: true,
      implementationId: undefined,
    })
  }
  return next
}

function preferExistingMixedRowStatus(options: {
  record: AuditHealRecord
  mapped: HealVerificationStatus | undefined
  completion: Record<string, unknown>
}): boolean {
  const mixedRowStatuses = new Set(["inconclusive", "partial"])
  const existingStatus = asString(options.record.verificationStatus).toLowerCase()
  const completionImplId = firstString(
    options.completion.implementation_id,
    options.completion.proof && typeof options.completion.proof === "object"
      ? (options.completion.proof as Record<string, unknown>).implementation_id
      : undefined
  )
  const recordImplId = asString(options.record.implementationId)
  const sameImplementation =
    !completionImplId || !recordImplId || completionImplId === recordImplId
  return (
    sameImplementation &&
    options.mapped === "verified" &&
    mixedRowStatuses.has(existingStatus)
  )
}

function applyCompletionProofState(
  record: AuditHealRecord,
  completion: Record<string, unknown> | undefined
): AuditHealRecord {
  if (!completion || typeof completion !== "object") return record
  const mapped = resolveCompletionVerificationStatus(completion)
  const lastVerifiedAt = asString(completion.last_verified_at) || undefined
  const regressionDetected = Boolean(completion.regression_detected)
  const latestHistory = latestProofHistoryEntry(completion)
  const historyEvents: HealStatusEvent[] = [...(record.history ?? [])]
  if (latestHistory?.completed_at && latestHistory.source?.includes("recheck")) {
    historyEvents.push({
      action: "recheck",
      at: asString(latestHistory.completed_at),
      verificationStatus: mapCanonicalVerificationStatus(latestHistory.verification_status),
      regressionDetected: Boolean(latestHistory.regression_detected),
    })
  }

  // Prefer per-row inconclusive/partial over impl-wide VERIFIED so multi-row
  // heals can show mixed outcomes. Do NOT prefer a leftover "failed" from an
  // earlier heal on the same storage key — that blocked UI from showing
  // deferred proof VERIFIED after a successful re-heal.
  const preferRowStatus = preferExistingMixedRowStatus({ record, mapped, completion })
  const mixedRowStatuses = new Set(["inconclusive", "partial"])

  const effectiveStatus = preferRowStatus
    ? (record.verificationStatus as HealVerificationStatus)
    : pickStrongerVerificationStatus(mapped, record.verificationStatus) ??
      mapped ??
      record.verificationStatus

  if (effectiveStatus) {
    syncHealedEventsWithProofStatus(historyEvents, {
      implementationId: asString(record.implementationId),
      effectiveStatus,
      preferRowStatus,
      mixedRowStatuses,
      lastVerifiedAt,
    })
  }
  return normalizeHealRecord({
    ...record,
    verificationStatus: effectiveStatus ?? record.verificationStatus,
    lastVerifiedAt: lastVerifiedAt ?? record.lastVerifiedAt,
    regressionDetected: regressionDetected || record.regressionDetected,
    history: historyEvents.length ? historyEvents : record.history,
  })
}

function syncHealedEventsWithProofStatus(
  historyEvents: HealStatusEvent[],
  options: {
    implementationId: string
    effectiveStatus: HealVerificationStatus
    preferRowStatus: boolean
    mixedRowStatuses: Set<string>
    lastVerifiedAt?: string
  }
): void {
  const {
    implementationId,
    effectiveStatus,
    preferRowStatus,
    mixedRowStatuses,
    lastVerifiedAt,
  } = options
  for (let index = 0; index < historyEvents.length; index += 1) {
    const event = historyEvents[index]
    if (
      event.action !== "healed" ||
      asString(event.implementationId) !== implementationId
    ) {
      continue
    }
    const beforeStatus = asString(event.beforeStatus)
    const eventAlreadyMixed = mixedRowStatuses.has(
      asString(event.verificationStatus).toLowerCase()
    )
    const nextStatus =
      preferRowStatus && eventAlreadyMixed
        ? event.verificationStatus
        : effectiveStatus
    historyEvents[index] = {
      ...event,
      verificationStatus: nextStatus,
      at: lastVerifiedAt ?? event.at,
      afterStatus:
        event.afterStatus ??
        (nextStatus === "verified" && beforeStatus ? "PASS" : undefined),
    }
  }
}

function applyCompletionProofForImpl(
  records: Record<string, AuditHealRecord>,
  implId: string,
  completion: Record<string, unknown>
): void {
  for (const key of Object.keys(records)) {
    const record = records[key]
    if (!record || asString(record.implementationId) !== implId) continue
    records[key] = applyCompletionProofState(record, completion)
  }
}

function applyCompletionProofToAdobeRecords(
  records: Record<string, AuditHealRecord>,
  autotagRes: unknown
): Record<string, AuditHealRecord> {
  const response = (autotagRes ?? {}) as { configurations?: unknown[] }
  const configurations = Array.isArray(response.configurations)
    ? (response.configurations as Array<Record<string, unknown>>)
    : []
  if (!configurations.length) return records

  const next = { ...records }
  for (const config of configurations) {
    const completion = config.completion_details
    if (!completion || typeof completion !== "object") continue
    const implId = firstString(
      config.implementation_id,
      (completion as Record<string, unknown>).implementation_id
    )
    if (!implId) continue
    applyCompletionProofForImpl(next, implId, completion as Record<string, unknown>)
  }
  return next
}



function sortHealHistoryChronologically(entries: unknown[]): unknown[] {
  return entries.slice().sort((left, right) => {
    const leftAt = Date.parse(
      asString((left as { completed_at?: string })?.completed_at)
    )
    const rightAt = Date.parse(
      asString((right as { completed_at?: string })?.completed_at)
    )
    const leftTs = Number.isFinite(leftAt) ? leftAt : 0
    const rightTs = Number.isFinite(rightAt) ? rightAt : 0
    return leftTs - rightTs
  })
}

type HistoryItemMergeContext = {
  implId: string
  platform: "gtm" | "adobe_launch" | "aep_websdk"
  healedAt: string
  configId: number
  actorEmail?: string
  actorRole?: string
  rolledBackByEmail?: string
  rolledBackAt?: string
  manifestRolledBack: boolean
  issueTypes: string[]
  categories: string[]
  scenarioIds: string[]
  activeLaunchScenarios: Set<string>
  rolledBackLaunchScenarios: Set<string>
  verification: Record<string, unknown>
  verificationBeforeCategoryScores?: Record<string, number>
  verificationAfterCategoryScores?: Record<string, number>
  rowResultByKey: Map<string, Record<string, unknown>>
  backendRollbackReadyIds: Set<string>
}

function readStringList(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.map((item) => asString(item))
}

function collectLaunchRulesFromManifest(
  manifest: Record<string, unknown>
): Array<Record<string, unknown>> {
  return ["created", "updated"].flatMap((field) => {
    const bucket = manifest[field]
    if (Array.isArray(bucket)) {
      return (bucket as Array<Record<string, unknown>>).filter((item) =>
        ["rule", "rules"].includes(asString(item.type).toLowerCase())
      )
    }
    const nested = bucket as Record<string, unknown> | undefined
    return Array.isArray(nested?.rules)
      ? (nested.rules as Array<Record<string, unknown>>)
      : []
  })
}

function buildLaunchScenarioSets(
  platform: string,
  launchRules: Array<Record<string, unknown>>
): { active: Set<string>; rolledBack: Set<string> } {
  const active = new Set<string>()
  const rolledBack = new Set<string>()
  if (platform !== "adobe_launch") return { active, rolledBack }
  for (const rule of launchRules) {
    const scenarioId = asString(rule.scenario_id)
    if (!scenarioId) continue
    if (rule.rolled_back) rolledBack.add(scenarioId)
    else active.add(scenarioId)
  }
  return { active, rolledBack }
}

function buildRowResultByKey(
  verification: Record<string, unknown>
): Map<string, Record<string, unknown>> {
  const rowResults = Array.isArray(verification.row_results)
    ? (verification.row_results as Array<Record<string, unknown>>)
    : []
  const rowResultByKey = new Map<string, Record<string, unknown>>()
  for (const row of rowResults) {
    const storageKey = firstString(row.storage_key, row.row_key)
    if (storageKey) rowResultByKey.set(storageKey, row)
  }
  return rowResultByKey
}

function categoryScoresFromVerification(
  verification: Record<string, unknown>,
  field: string
): Record<string, number> | undefined {
  const value = verification[field]
  if (value && typeof value === "object") {
    return value as Record<string, number>
  }
  return undefined
}

function numberField(value: unknown): number | undefined {
  return typeof value === "number" ? value : undefined
}

function resolveHistoryRowScenarioId(
  key: string,
  rowResult?: Record<string, unknown>
): string {
  const fromResult = asString(rowResult?.scenario_id)
  if (fromResult) return fromResult
  const keyParts = key.split("::")
  return keyParts.length >= 3 ? keyParts[keyParts.length - 2].trim() : ""
}

function isHistoryRowRolledBack(
  ctx: HistoryItemMergeContext,
  rowScenarioId: string
): boolean {
  if (ctx.manifestRolledBack) return true
  return (
    ctx.platform === "adobe_launch" &&
    !!rowScenarioId &&
    ctx.rolledBackLaunchScenarios.has(rowScenarioId) &&
    !ctx.activeLaunchScenarios.has(rowScenarioId)
  )
}

function buildHistoryHealedEvent(
  ctx: HistoryItemMergeContext,
  rowResult: Record<string, unknown> | undefined,
  rowCategory: string,
  healedActor: { userName?: string; userEmail?: string; userRole?: string }
): HealStatusEvent {
  const rowVerificationStatus =
    mapCanonicalVerificationStatus(asString(rowResult?.verification_status)) ?? undefined
  const rowBeforeStatus = rowResult?.before_status
    ? asString(rowResult.before_status)
    : undefined
  let rowAfterStatus: string | undefined
  if (rowResult?.after_status) {
    rowAfterStatus = asString(rowResult.after_status)
  } else if (rowVerificationStatus === "verified" && rowBeforeStatus) {
    rowAfterStatus = "PASS"
  }
  return {
    action: "healed",
    at: ctx.healedAt,
    ...healedActor,
    implementationId: ctx.implId,
    verificationStatus: rowVerificationStatus,
    beforeStatus: rowBeforeStatus,
    afterStatus: rowAfterStatus,
    scenarioId: rowResult?.scenario_id ? asString(rowResult.scenario_id) : undefined,
    category: rowResult?.category ? asString(rowResult.category) : undefined,
    beforeHealthScore: numberField(ctx.verification.before_health_score),
    afterHealthScore: firstNumber(
      numberField(ctx.verification.after_health_score),
      numberField(rowResult?.after_health_score)
    ),
    scoreDelta: firstNumber(
      numberField(ctx.verification.score_delta),
      numberField(rowResult?.score_delta)
    ),
    beforeCategoryScore: categoryScoreFromMaps(
      rowResult?.before_category_score,
      rowCategory,
      ctx.verificationBeforeCategoryScores
    ),
    afterCategoryScore: categoryScoreFromMaps(
      rowResult?.after_category_score,
      rowCategory,
      ctx.verificationAfterCategoryScores
    ),
    categoryScoreDelta: numberField(rowResult?.category_score_delta),
    verificationAuditId: numberField(ctx.verification.verification_audit_id),
  }
}

function preferList<T>(prior: T[] | undefined, fallback: T[]): T[] {
  return prior?.length ? prior : fallback
}

function buildHistoryMergedRecord(options: {
  prior?: AuditHealRecord
  url: string
  rowKey: string
  history: HealStatusEvent[]
  ctx: HistoryItemMergeContext
  rowResult?: Record<string, unknown>
  rowCategory: string
  rolledBack: boolean
  preserveLocalActiveHeal: boolean
  backendImplMatchesLocal: boolean
}): AuditHealRecord {
  const {
    prior,
    url,
    rowKey,
    history,
    ctx,
    rowResult,
    rowCategory,
    rolledBack,
    preserveLocalActiveHeal,
    backendImplMatchesLocal,
  } = options
  const rowMappedStatus = mapCanonicalVerificationStatus(
    asString(rowResult?.verification_status)
  )
  const inheritedPriorStatus = backendImplMatchesLocal
    ? prior?.verificationStatus
    : undefined
  const effectiveRolledBack =
    Boolean(rolledBack) ||
    shouldPreserveOptimisticRollback(
      prior,
      Boolean(rolledBack),
      ctx.healedAt,
      ctx.implId
    )

  let implementationId: string | undefined
  if (preserveLocalActiveHeal) implementationId = prior?.implementationId
  else if (!effectiveRolledBack) implementationId = ctx.implId ?? prior?.implementationId

  return {
    rowKey: prior?.rowKey ?? rowKey,
    url: prior?.url ?? url,
    issueTypes: preferList(prior?.issueTypes, ctx.issueTypes),
    categories: preferList(prior?.categories, ctx.categories),
    scenarioIds: preferList(prior?.scenarioIds, ctx.scenarioIds),
    platform: prior?.platform ?? ctx.platform,
    configId: ctx.configId || prior?.configId,
    healedAt: preserveLocalActiveHeal
      ? prior?.healedAt ?? ctx.healedAt
      : ctx.healedAt || prior?.healedAt,
    history,
    category: rowResult?.category ? asString(rowResult.category) : prior?.category,
    verificationStatus: rowMappedStatus ?? inheritedPriorStatus,
    beforeHealthScore:
      numberField(ctx.verification.before_health_score) ?? prior?.beforeHealthScore,
    afterHealthScore:
      numberField(ctx.verification.after_health_score) ?? prior?.afterHealthScore,
    scoreDelta: numberField(ctx.verification.score_delta) ?? prior?.scoreDelta,
    beforeCategoryScore: categoryScoreFromMaps(
      rowResult?.before_category_score,
      rowCategory,
      ctx.verificationBeforeCategoryScores,
      prior?.beforeCategoryScore
    ),
    afterCategoryScore: categoryScoreFromMaps(
      rowResult?.after_category_score,
      rowCategory,
      ctx.verificationAfterCategoryScores,
      prior?.afterCategoryScore
    ),
    categoryScoreDelta:
      numberField(rowResult?.category_score_delta) ?? prior?.categoryScoreDelta,
    verificationAuditId:
      numberField(ctx.verification.verification_audit_id) ?? prior?.verificationAuditId,
    implementationId,
    archived: false,
    rolledBack: effectiveRolledBack,
    rolledBackAt: rolledBackAtValue(
      effectiveRolledBack,
      rolledBack,
      ctx.rolledBackAt,
      prior?.rolledBackAt
    ),
  }
}

function appendHistoryRollbackEvent(
  events: HealStatusEvent[],
  ctx: HistoryItemMergeContext
): void {
  events.push({
    action: "rolled_back",
    at: ctx.rolledBackAt ?? ctx.healedAt,
    ...healActorFields(ctx.rolledBackByEmail),
    implementationId: ctx.implId,
  })
}

function shouldPreserveLocalInFlightHeal(
  prior: AuditHealRecord | undefined,
  ctx: HistoryItemMergeContext
): boolean {
  const localImplId = asString(prior?.implementationId)
  return (
    !!localImplId &&
    localImplId !== ctx.implId &&
    prior?.rolledBack !== true &&
    isHealRecordAwaitingProof(prior)
  )
}

function mergeOneHistoryRowKey(
  merged: Record<string, AuditHealRecord>,
  key: string,
  ctx: HistoryItemMergeContext
): void {
  const prior = merged[key]
  const { url, rowKey } = parseStorageKey(key, prior?.url ?? "")
  const rowResult = ctx.rowResultByKey.get(key)
  const rowScenarioId = resolveHistoryRowScenarioId(key, rowResult)
  const rolledBack = isHistoryRowRolledBack(ctx, rowScenarioId)
  const healedActor = isAdminActor({ email: ctx.actorEmail, role: ctx.actorRole })
    ? { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
    : { userEmail: ctx.actorEmail, userRole: ctx.actorRole }
  const rowCategory = rowResult?.category ? asString(rowResult.category) : ""

  const events: HealStatusEvent[] = [
    ...(prior?.history ?? []),
    buildHistoryHealedEvent(ctx, rowResult, rowCategory, healedActor),
  ]
  if (rolledBack) {
    appendHistoryRollbackEvent(events, ctx)
  }
  const history = consolidateHealHistory(events)

  if (shouldPreserveLocalInFlightHeal(prior, ctx) && prior) {
    merged[key] = normalizeHealRecord({
      ...prior,
      history,
      configId: ctx.configId || prior.configId,
      issueTypes: preferList(prior.issueTypes, ctx.issueTypes),
      categories: preferList(prior.categories, ctx.categories),
      scenarioIds: preferList(prior.scenarioIds, ctx.scenarioIds),
    })
    return
  }

  const localImplId = asString(prior?.implementationId)
  const backendImplMatchesLocal = !localImplId || localImplId === ctx.implId
  const preserveLocalActiveHeal =
    !!localImplId &&
    prior?.rolledBack !== true &&
    !rolledBack &&
    backendImplMatchesLocal &&
    ctx.backendRollbackReadyIds.has(localImplId)

  merged[key] = buildHistoryMergedRecord({
    prior,
    url,
    rowKey,
    history,
    ctx,
    rowResult,
    rowCategory,
    rolledBack,
    preserveLocalActiveHeal,
    backendImplMatchesLocal,
  })
}

function buildHistoryItemMergeContext(
  historyItem: Record<string, unknown>,
  platform: "gtm" | "adobe_launch" | "aep_websdk",
  backendRollbackReadyIds: Set<string>
): { rowKeys: string[]; ctx: HistoryItemMergeContext } | null {
  const implId = asString(historyItem.implementation_id)
  if (!implId) return null

  const manifest =
    (historyItem.deploy_manifest as Record<string, unknown> | undefined) ||
    (historyItem.heal_manifest as Record<string, unknown> | undefined) ||
    {}
  const healCtx = (manifest.heal_context ?? {}) as Record<string, unknown>
  const rowKeys = [
    ...((historyItem.row_keys as unknown[] | undefined) ?? []),
    ...(Array.isArray(healCtx.row_keys) ? healCtx.row_keys : []),
  ]
    .map((key) => asString(key))
    .filter(Boolean)
  if (rowKeys.length === 0) return null

  const launchRules = collectLaunchRulesFromManifest(manifest)
  const { active, rolledBack } = buildLaunchScenarioSets(platform, launchRules)
  const verification = (manifest.verification ?? {}) as Record<string, unknown>
  let scenarioIds = readStringList(healCtx.scenario_ids)
  if (!scenarioIds.length) {
    scenarioIds = readStringList(historyItem.scenario_ids)
  }

  return {
    rowKeys,
    ctx: {
      implId,
      platform,
      healedAt:
        firstString(historyItem.completed_at, manifest.healed_at) ||
        new Date().toISOString(),
      configId: Number(historyItem.config_id ?? 0),
      actorEmail:
        firstString(historyItem.actor_email, manifest.healed_by_email) || undefined,
      actorRole: asString(historyItem.actor_role) || undefined,
      rolledBackByEmail: asString(manifest.rolled_back_by_email) || undefined,
      rolledBackAt: manifest.rolled_back_at
        ? asString(manifest.rolled_back_at)
        : undefined,
      manifestRolledBack: Boolean(manifest.rolled_back),
      issueTypes: readStringList(healCtx.issue_types),
      categories: readStringList(healCtx.categories),
      scenarioIds,
      activeLaunchScenarios: active,
      rolledBackLaunchScenarios: rolledBack,
      verification,
      verificationBeforeCategoryScores: categoryScoresFromVerification(
        verification,
        "before_category_scores"
      ),
      verificationAfterCategoryScores: categoryScoresFromVerification(
        verification,
        "after_category_scores"
      ),
      rowResultByKey: buildRowResultByKey(verification),
      backendRollbackReadyIds,
    },
  }
}

function applyBackendHistoryItems(
  merged: Record<string, AuditHealRecord>,
  backendHistory: unknown[],
  platform: "gtm" | "adobe_launch" | "aep_websdk",
  backendRollbackReadyIds: Set<string>
): void {
  for (const item of backendHistory) {
    if (!item || typeof item !== "object") continue
    const historyItem = item as Record<string, unknown>
    if (!isBackendHealDeployRollbackReady(historyItem)) continue
    const built = buildHistoryItemMergeContext(
      historyItem,
      platform,
      backendRollbackReadyIds
    )
    if (!built) continue
    for (const key of [...new Set(built.rowKeys)]) {
      mergeOneHistoryRowKey(merged, key, built.ctx)
    }
  }
}

function mapDurableHistoryPlatform(
  platform: string
): "gtm" | "adobe_launch" | "aep_websdk" | undefined {
  const value = asString(platform).toLowerCase()
  if (value === "gtm") return "gtm"
  if (value === "adobe_launch" || value === "adobe") return "adobe_launch"
  if (value === "aep_websdk" || value === "aep") return "aep_websdk"
  return undefined
}

function durableHistoryVerificationStatus(
  item: DurableProjectHealHistoryItem
): HealVerificationStatus | undefined {
  const details = item.execution_details ?? {}
  const verification =
    details.verification && typeof details.verification === "object"
      ? (details.verification as Record<string, unknown>)
      : {}
  return (
    mapCanonicalVerificationStatus(asString(verification.status)) ??
    mapCanonicalVerificationStatus(asString(details.status)) ??
    mapCanonicalVerificationStatus(asString(item.status))
  )
}

function durableHistoryToEvent(
  item: DurableProjectHealHistoryItem
): HealStatusEvent | null {
  const action = asString(item.action).toLowerCase()
  if (action === "heal_started") return null
  const at = asString(item.created_at)
  if (!at) return null
  const actor = healActorFields(asString(item.actor_email) || undefined)
  const implementationId = asString(item.implementation_id) || undefined
  if (action === "rollback") {
    return { action: "rolled_back", at, implementationId, ...actor }
  }
  if (action === "recheck") {
    return {
      action: "recheck",
      at,
      implementationId,
      verificationStatus: durableHistoryVerificationStatus(item),
      ...actor,
    }
  }
  if (action === "heal" || action === "heal_failed") {
    return {
      action: "healed",
      at,
      implementationId,
      verificationStatus:
        action === "heal_failed"
          ? "failed"
          : durableHistoryVerificationStatus(item),
      ...actor,
    }
  }
  return null
}

function applyDurableProjectHealHistory(
  merged: Record<string, AuditHealRecord>,
  items: DurableProjectHealHistoryItem[]
): Record<string, AuditHealRecord> {
  const ordered = [...items].sort((left, right) => {
    const leftTs = Date.parse(asString(left.created_at)) || 0
    const rightTs = Date.parse(asString(right.created_at)) || 0
    return leftTs - rightTs
  })
  const next = { ...merged }
  for (const item of ordered) {
    const event = durableHistoryToEvent(item)
    if (!event) continue
    const rowKeys = readStringList(item.row_keys).filter(Boolean)
    if (!rowKeys.length) continue
    const platform = mapDurableHistoryPlatform(asString(item.platform))
    for (const key of rowKeys) {
      const prior = next[key]
      const { url, rowKey } = parseStorageKey(key, prior?.url ?? "")
      const history = consolidateHealHistory([...(prior?.history ?? []), event])
      const latest = history[history.length - 1]
      const rolledBack = latest?.action === "rolled_back" || Boolean(prior?.rolledBack)
      const createdFromHistoryOnly = !prior
      next[key] = normalizeHealRecord({
        rowKey: prior?.rowKey || rowKey,
        url: prior?.url || url,
        issueTypes: prior?.issueTypes ?? [],
        categories: prior?.categories ?? [],
        scenarioIds: preferList(prior?.scenarioIds, readStringList(item.scenario_ids)),
        platform: prior?.platform ?? platform,
        configId: prior?.configId || Number(item.config_id || 0) || undefined,
        healedAt: prior?.healedAt ?? (event.action === "healed" ? event.at : undefined),
        history,
        verificationStatus: prior?.verificationStatus ?? event.verificationStatus,
        implementationId:
          prior?.archived || createdFromHistoryOnly ? undefined : prior?.implementationId,
        archived: Boolean(prior?.archived || createdFromHistoryOnly),
        rolledBack,
        rolledBackAt:
          event.action === "rolled_back" ? event.at : prior?.rolledBackAt,
        category: prior?.category,
        beforeHealthScore: prior?.beforeHealthScore,
        afterHealthScore: prior?.afterHealthScore,
        scoreDelta: prior?.scoreDelta,
        beforeCategoryScore: prior?.beforeCategoryScore,
        afterCategoryScore: prior?.afterCategoryScore,
        categoryScoreDelta: prior?.categoryScoreDelta,
        verificationAuditId: prior?.verificationAuditId,
      })
    }
  }
  return next
}

/** Restore Heal Status history from the project-scoped DB table (no TTL). */
export function mergeDurableProjectHealHistory(
  projectId: number,
  items: DurableProjectHealHistoryItem[],
  baseRecords?: Record<string, AuditHealRecord>
): Record<string, AuditHealRecord> {
  const merged = applyDurableProjectHealHistory(
    { ...(baseRecords ?? readHealRecords(projectId)) },
    items
  )
  if (projectId) writeHealRecords(projectId, merged)
  return merged
}

export function mergeHealRecordsFromBackend(
  projectId: number,
  autotagRes: unknown,
  options?: {
    historyKey?: "gtm_heal_history" | "adobe_heal_history"
    platform?: "gtm" | "adobe_launch" | "aep_websdk"
    projectHistory?: DurableProjectHealHistoryItem[]
  }
): Record<string, AuditHealRecord> {
  const historyKey = options?.historyKey ?? "gtm_heal_history"
  const platform = options?.platform ?? (historyKey === "adobe_heal_history" ? "adobe_launch" : "gtm")
  const merged = { ...readHealRecords(projectId) }
  const backendHistory = sortHealHistoryChronologically(
    collectHealHistoryEntries(autotagRes, historyKey)
  )
  const backendRollbackReadyIds = collectBackendRollbackReadyImplementationIds(
    autotagRes,
    historyKey
  )
  const backendHealImplementationIds = collectBackendHealImplementationIds(
    autotagRes,
    historyKey
  )

  applyBackendHistoryItems(
    merged,
    backendHistory,
    platform,
    backendRollbackReadyIds
  )

  Object.keys(merged).forEach((key) => {
    merged[key] = normalizeHealRecord(merged[key])
  })

  const archived = archiveOrphanLocalHealRecords(merged, backendHealImplementationIds)
  // GTM (and any caller using this path) can pick up completion_details.proof
  // written by /gtm/heal-runtime-proof or deferred proof jobs.
  const withProof =
    platform === "gtm"
      ? applyCompletionProofToAdobeRecords(archived, autotagRes)
      : archived
  const withProjectHistory = options?.projectHistory?.length
    ? applyDurableProjectHealHistory(withProof, options.projectHistory)
    : withProof

  if (projectId) {
    writeHealRecords(projectId, withProjectHistory)
  }
  return withProjectHistory
}

export function mergeAdobeHealRecordsFromBackend(
  projectId: number,
  autotagRes: unknown,
  projectHistory?: DurableProjectHealHistoryItem[]
): Record<string, AuditHealRecord> {
  const merged = mergeHealRecordsFromBackend(projectId, autotagRes, {
    historyKey: "adobe_heal_history",
    platform: "adobe_launch",
    projectHistory,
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
 * - AEP local records whose live deploy left the current manifest are archived
 *   (history stays; rollback hides) instead of being deleted.
 */

function parseAepCreatedBuckets(manifest: Record<string, unknown>): {
  rules: Array<Record<string, unknown>>
  dataElements: Array<Record<string, unknown>>
} {
  const rawCreated = manifest.created
  if (Array.isArray(rawCreated)) {
    const rules: Array<Record<string, unknown>> = []
    const dataElements: Array<Record<string, unknown>> = []
    for (const item of rawCreated as Array<Record<string, unknown>>) {
      if (!item || typeof item !== "object") continue
      const kind = asString(item.type).toLowerCase()
      if (kind === "rule" || kind === "rules") rules.push(item)
      else if (kind === "data_element" || kind === "data_elements") dataElements.push(item)
    }
    return { rules, dataElements }
  }
  const created = (rawCreated ?? {}) as Record<string, unknown>
  return {
    rules: Array.isArray(created.rules)
      ? (created.rules as Array<Record<string, unknown>>)
      : [],
    dataElements: Array.isArray(created.data_elements)
      ? (created.data_elements as Array<Record<string, unknown>>)
      : [],
  }
}

function buildAepScenarioSets(rules: Array<Record<string, unknown>>): {
  active: Set<string>
  rolledBack: Set<string>
} {
  const active = new Set<string>()
  const rolledBack = new Set<string>()
  for (const rule of rules) {
    const scenarioId = asString(rule?.scenario_id)
    if (!scenarioId) continue
    if (rule?.rolled_back) rolledBack.add(scenarioId)
    else active.add(scenarioId)
  }
  return { active, rolledBack }
}

function parseAepExecutionMode(
  manifest: Record<string, unknown>,
  completion: Record<string, unknown>
): "simulated" | "live" | undefined {
  const raw = firstString(manifest.execution_mode, completion.execution_mode).toLowerCase()
  if (raw === "simulated") return "simulated"
  if (raw === "live") return "live"
  return undefined
}

function preserveAepVerificationStatus(
  completion: Record<string, unknown>,
  prior?: AuditHealRecord
): HealVerificationStatus | undefined {
  const completionVerification = mapCanonicalVerificationStatus(
    asString(completion.verification_status)
  )
  if (completionVerification) return completionVerification
  const priorStatus = asString(prior?.verificationStatus)
  const keepPrior = [
    "verifying",
    "pending",
    "published_unverified",
    "verified",
    "failed",
    "inconclusive",
    "partial",
  ].includes(priorStatus)
  return keepPrior ? prior?.verificationStatus : undefined
}

function buildAepRowMergeContext(
  config: Record<string, unknown>,
  manifest: Record<string, unknown>,
  backendImplementationIds: Set<string>
): AepRowMergeContext | null {
  const completion = (config.completion_details ?? {}) as Record<string, unknown>
  const { rules, dataElements } = parseAepCreatedBuckets(manifest)
  const healCtx = (manifest.heal_context ?? {}) as Record<string, unknown>
  const rowKeys = (Array.isArray(healCtx.row_keys) ? healCtx.row_keys : [])
    .map((key) => asString(key))
    .filter(Boolean)
  if (rules.length === 0 || rowKeys.length === 0) return null

  const implId = firstString(manifest.implementation_id, config.implementation_id)
  if (implId) backendImplementationIds.add(implId)

  const rollbackResult = (completion.aep_rollback_result ?? {}) as Record<string, unknown>
  const { active, rolledBack } = buildAepScenarioSets(rules)
  return {
    implId: implId || undefined,
    healedByEmail: asString(manifest.healed_by_email) || undefined,
    healedAt:
      firstString(completion.implementation_completed_at, manifest.healed_at) ||
      new Date().toISOString(),
    rolledBackAt:
      firstString(rollbackResult.completed_at, manifest.rolled_back_at) || undefined,
    rolledBackByEmail:
      firstString(rollbackResult.rolled_back_by_email, manifest.rolled_back_by_email) ||
      undefined,
    issueTypes: readStringList(healCtx.issue_types),
    categories: readStringList(healCtx.categories),
    executionMode: parseAepExecutionMode(manifest, completion),
    rules,
    dataElements,
    activeScenarios: active,
    rolledBackScenarios: rolledBack,
    backendImplementationIds,
    configId: Number(config.id) || 0,
    completion,
    rowKeys,
  }
}

type AepRowMergeContext = {
  implId?: string
  healedByEmail?: string
  healedAt: string
  rolledBackAt?: string
  rolledBackByEmail?: string
  issueTypes: string[]
  categories: string[]
  executionMode?: "simulated" | "live"
  rules: Array<Record<string, unknown>>
  dataElements: Array<Record<string, unknown>>
  activeScenarios: Set<string>
  rolledBackScenarios: Set<string>
  backendImplementationIds: Set<string>
  configId: number
  completion: Record<string, unknown>
  rowKeys: string[]
}

function healActorFields(email?: string): {
  userName?: string
  userRole?: string
  userEmail?: string
} {
  if (isAdminActor({ email })) {
    return { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
  }
  return { userEmail: email }
}

function filterPriorAepHistory(
  prior: AuditHealRecord | undefined
): HealStatusEvent[] {
  return [...(prior?.history ?? [])]
}

function collectAepScenarioArtifacts(
  ctx: AepRowMergeContext,
  scenarioSegment: string
): {
  createdRuleNames: string[]
  removedRuleNames: string[]
  createdDataElementCount: number
} {
  const scenarioRules = ctx.rules.filter(
    (rule) => asString(rule?.scenario_id) === scenarioSegment
  )
  return {
    createdRuleNames: scenarioRules
      .map((rule) => asString(rule?.name))
      .filter(Boolean),
    removedRuleNames: scenarioRules
      .filter((rule) => !!rule?.rolled_back)
      .map((rule) => asString(rule?.name))
      .filter(Boolean),
    createdDataElementCount: ctx.dataElements.filter(
      (de) => asString(de?.scenario_id) === scenarioSegment
    ).length,
  }
}

function buildAepRowHistoryEvents(options: {
  priorHistory: HealStatusEvent[]
  ctx: AepRowMergeContext
  scenarioSegment: string
  isRolledBack: boolean
  preservedVerification: HealVerificationStatus | undefined
  artifacts: ReturnType<typeof collectAepScenarioArtifacts>
}): HealStatusEvent[] {
  const { priorHistory, ctx, scenarioSegment, isRolledBack, preservedVerification, artifacts } =
    options
  const events: HealStatusEvent[] = [
    ...priorHistory,
    {
      action: "healed",
      at: ctx.healedAt,
      ...healActorFields(ctx.healedByEmail),
      implementationId: ctx.implId ?? undefined,
      scenarioId: scenarioSegment || undefined,
      createdRuleNames: artifacts.createdRuleNames.length
        ? artifacts.createdRuleNames
        : undefined,
      createdDataElementCount: artifacts.createdDataElementCount || undefined,
      executionMode: ctx.executionMode,
      verificationStatus: preservedVerification,
    },
  ]
  if (!isRolledBack) return events
  events.push({
    action: "rolled_back",
    at: ctx.rolledBackAt ?? ctx.healedAt,
    ...healActorFields(ctx.rolledBackByEmail),
    implementationId: ctx.implId ?? undefined,
    removedRuleNames: artifacts.removedRuleNames.length
      ? artifacts.removedRuleNames
      : undefined,
  })
  return events
}

function buildAepMergedRowRecord(options: {
  prior?: AuditHealRecord
  url: string
  rowKey: string
  scenarioSegment: string
  ctx: AepRowMergeContext
  events: HealStatusEvent[]
  preservedVerification: HealVerificationStatus | undefined
  isRolledBack: boolean
}): AuditHealRecord {
  const {
    prior,
    url,
    rowKey,
    scenarioSegment,
    ctx,
    events,
    preservedVerification,
    isRolledBack,
  } = options
  const effectiveRolledBack =
    Boolean(isRolledBack) ||
    shouldPreserveOptimisticRollback(
      prior,
      Boolean(isRolledBack),
      ctx.healedAt,
      ctx.implId ?? undefined
    )

  let record: AuditHealRecord = {
    rowKey: prior?.rowKey ?? rowKey,
    url: prior?.url ?? url,
    issueTypes: preferList(prior?.issueTypes, ctx.issueTypes),
    categories: preferList(prior?.categories, ctx.categories),
    scenarioIds: scenarioSegment ? [scenarioSegment] : prior?.scenarioIds ?? [],
    platform: "aep_websdk",
    configId: ctx.configId || prior?.configId,
    healedAt: prior?.healedAt ?? ctx.healedAt,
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
    implementationId: effectiveRolledBack ? undefined : ctx.implId ?? prior?.implementationId,
    archived: false,
    rolledBack: effectiveRolledBack,
    rolledBackAt: rolledBackAtValue(
      effectiveRolledBack,
      isRolledBack,
      ctx.rolledBackAt,
      prior?.rolledBackAt
    ),
  }
  if (!effectiveRolledBack) {
    record = applyCompletionProofState(record, ctx.completion)
  }
  return record
}

function mergeOneAepRowKey(
  merged: Record<string, AuditHealRecord>,
  key: string,
  ctx: AepRowMergeContext
): void {
  const parts = key.split("::")
  const scenarioSegment = parts.length >= 3 ? parts[parts.length - 2].trim() : ""
  const isActive = !!scenarioSegment && ctx.activeScenarios.has(scenarioSegment)
  const isRolledBack =
    !isActive && !!scenarioSegment && ctx.rolledBackScenarios.has(scenarioSegment)
  if (!isActive && !isRolledBack) return

  const prior = merged[key]
  const { url, rowKey } = parseStorageKey(key, prior?.url ?? "")
  const artifacts = collectAepScenarioArtifacts(ctx, scenarioSegment)
  const preservedVerification = preserveAepVerificationStatus(ctx.completion, prior)
  const events = buildAepRowHistoryEvents({
    priorHistory: filterPriorAepHistory(prior),
    ctx,
    scenarioSegment,
    isRolledBack,
    preservedVerification,
    artifacts,
  })

  merged[key] = buildAepMergedRowRecord({
    prior,
    url,
    rowKey,
    scenarioSegment,
    ctx,
    events,
    preservedVerification,
    isRolledBack,
  })
}

function applyAepConfigManifest(
  merged: Record<string, AuditHealRecord>,
  config: Record<string, unknown>,
  backendImplementationIds: Set<string>
): void {
  const completion = (config.completion_details ?? {}) as Record<string, unknown>
  const manifest = completion.aep_heal_manifest as Record<string, unknown> | undefined
  if (!manifest || typeof manifest !== "object") return

  const ctx = buildAepRowMergeContext(config, manifest, backendImplementationIds)
  if (!ctx) return

  for (const key of [...new Set(ctx.rowKeys)]) {
    mergeOneAepRowKey(merged, key, ctx)
  }
}

function archiveStaleAepLocalRecords(
  merged: Record<string, AuditHealRecord>,
  backendImplementationIds: Set<string>
): void {
  for (const key of Object.keys(merged)) {
    const record = merged[key]
    const localImplId = asString(record?.implementationId)
    if (!localImplId || record.rolledBack) continue
    if (isHealRecordAwaitingProof(record)) continue
    const isAepRecord =
      record.platform === "aep_websdk" || localImplId.startsWith("aep_impl_")
    if (isAepRecord && !backendImplementationIds.has(localImplId)) {
      merged[key] = normalizeHealRecord({
        ...record,
        archived: true,
        implementationId: undefined,
      })
    }
  }
}

export function mergeAepHealRecordsFromBackend(
  projectId: number,
  autotagRes: unknown,
  projectHistory?: DurableProjectHealHistoryItem[]
): Record<string, AuditHealRecord> {
  const merged = { ...readHealRecords(projectId) }
  const response = (autotagRes ?? {}) as { configurations?: unknown[] }
  const configurations = Array.isArray(response.configurations)
    ? (response.configurations as Array<Record<string, unknown>>)
    : []
  const ordered = [...configurations].sort(
    (a, b) => Number(a?.id) - Number(b?.id)
  )
  const backendImplementationIds = new Set<string>()

  for (const config of ordered) {
    applyAepConfigManifest(merged, config, backendImplementationIds)
  }

  archiveStaleAepLocalRecords(merged, backendImplementationIds)

  Object.keys(merged).forEach((key) => {
    merged[key] = normalizeHealRecord(merged[key])
  })

  const withProjectHistory = projectHistory?.length
    ? applyDurableProjectHealHistory(merged, projectHistory)
    : merged

  if (projectId) {
    writeHealRecords(projectId, withProjectHistory)
  }
  return withProjectHistory
}

