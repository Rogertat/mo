import { parseAutotagSchema } from "@/lib/audit-deploy-connection"

export function healRecordStorageKey(url: string, rowKey: string): string {
  return `${url}::${rowKey}`
}

export const ADMIN_DISPLAY_NAME = "Admin User"

export type HealStatusEvent = {
  action: "healed" | "rolled_back"
  at: string
  userEmail?: string
  userName?: string
  userRole?: string
  implementationId?: string
}

export type AuditHealRecord = {
  rowKey: string
  url: string
  implementationId?: string
  configId?: number
  healedAt?: string
  issueTypes: string[]
  categories: string[]
  rolledBack?: boolean
  rolledBackAt?: string
  history?: HealStatusEvent[]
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

function mergeDuplicateHealEvents(
  existing: HealStatusEvent,
  incoming: HealStatusEvent
): HealStatusEvent {
  const existingAt = new Date(existing.at).getTime()
  const incomingAt = new Date(incoming.at).getTime()
  const merged: HealStatusEvent = {
    action: existing.action,
    implementationId: existing.implementationId || incoming.implementationId,
    at: incomingAt >= existingAt ? incoming.at : existing.at,
    userEmail: existing.userEmail || incoming.userEmail,
    userName: existing.userName || incoming.userName,
    userRole: existing.userRole || incoming.userRole,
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
  if (!record.history?.length) return record
  return {
    ...record,
    history: consolidateHealHistory(record.history),
  }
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
  return event.action === "rolled_back" ? "Rolled back" : "Auto Healed"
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

export function saveHealRecordsForBatch(
  projectId: number,
  batch: {
    rowKeys: string[]
    url: string
    implementationId: string
    configId: number
    issueTypes: string[]
    categories: string[]
  }
): void {
  if (!projectId || !batch.implementationId || batch.rowKeys.length === 0) return
  const existing = readHealRecords(projectId)
  const healedAt = new Date().toISOString()
  const actorFields = healActorEventFields()
  batch.rowKeys.forEach((key) => {
    const { url, rowKey } = parseStorageKey(key, batch.url)
    const prior = existing[key]
    const history = consolidateHealHistory([
      ...(prior?.history || []),
      {
        action: "healed",
        at: healedAt,
        ...actorFields,
        implementationId: batch.implementationId,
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
      rolledBack: false,
      history,
    }
  })
  writeHealRecords(projectId, existing)
}

/** Keep history but clear active heal so Auto Heal Now is shown again. */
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
  const history = consolidateHealHistory([
    ...(record.history || []),
    {
      action: "rolled_back",
      at: new Date().toISOString(),
      ...actorFields,
      implementationId: implId,
    },
  ])
  existing[storageKeyValue] = {
    rowKey: record.rowKey,
    url: record.url,
    issueTypes: record.issueTypes,
    categories: record.categories,
    history,
    rolledBack: true,
    rolledBackAt: new Date().toISOString(),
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

export function mergeHealRecordsFromBackend(
  projectId: number,
  autotagRes: unknown
): Record<string, AuditHealRecord> {
  const merged = { ...readHealRecords(projectId) }
  const schema = parseAutotagSchema(autotagRes)
  const backendHistory = Array.isArray(schema?.gtm_heal_history)
    ? schema.gtm_heal_history
    : []

  for (const item of backendHistory) {
    if (!item || typeof item !== "object") continue
    const implId = String((item as { implementation_id?: string }).implementation_id || "").trim()
    if (!implId) continue

    const manifest = (item as { deploy_manifest?: Record<string, unknown> }).deploy_manifest || {}
    const healCtx = (manifest.heal_context || {}) as Record<string, unknown>
    const rowKeys = [
      ...((item as { row_keys?: unknown[] }).row_keys || []),
      ...(Array.isArray(healCtx.row_keys) ? healCtx.row_keys : []),
    ]
      .map((key) => String(key || "").trim())
      .filter(Boolean)

    if (rowKeys.length === 0) continue

    const actorEmail =
      String(
        (item as { actor_email?: string }).actor_email ||
          manifest.healed_by_email ||
          ""
      ).trim() || undefined
    const actorRole = String((item as { actor_role?: string }).actor_role || "").trim() || undefined
    const healedAt =
      String(
        (item as { completed_at?: string }).completed_at || manifest.healed_at || ""
      ).trim() || new Date().toISOString()
    const configId = Number((item as { config_id?: number }).config_id || 0) || undefined
    const rolledBack = Boolean(manifest.rolled_back)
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

    for (const key of [...new Set(rowKeys)]) {
      const prior = merged[key]
      const { url, rowKey } = parseStorageKey(key, prior?.url || "")
      const healedActor = isAdminActor({ email: actorEmail, role: actorRole })
        ? { userName: ADMIN_DISPLAY_NAME, userRole: "admin" }
        : { userEmail: actorEmail, userRole: actorRole }
      const events: HealStatusEvent[] = [
        ...(prior?.history || []),
        {
          action: "healed",
          at: healedAt,
          ...healedActor,
          implementationId: implId,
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

      const hasActiveLocalHeal =
        !!prior?.implementationId && prior.rolledBack !== true

      merged[key] = {
        rowKey: prior?.rowKey || rowKey,
        url: prior?.url || url,
        issueTypes: prior?.issueTypes?.length ? prior.issueTypes : issueTypes,
        categories: prior?.categories?.length ? prior.categories : categories,
        configId: prior?.configId || configId,
        healedAt: prior?.healedAt || healedAt,
        history,
        implementationId: hasActiveLocalHeal
          ? prior?.implementationId
          : rolledBack
            ? undefined
            : implId,
        rolledBack: hasActiveLocalHeal ? prior?.rolledBack : rolledBack ? true : prior?.rolledBack,
        rolledBackAt: rolledBack ? rolledBackAt : prior?.rolledBackAt,
      }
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
