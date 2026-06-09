import { parseAutotagSchema } from "@/lib/audit-deploy-connection"

export function healRecordStorageKey(url: string, rowKey: string): string {
  return `${url}::${rowKey}`
}

export type HealStatusEvent = {
  action: "healed" | "rolled_back"
  at: string
  userEmail?: string
  userName?: string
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

export function getStoredActor(): { email?: string; name?: string } {
  if (typeof window === "undefined") return {}
  try {
    const raw = sessionStorage.getItem("user") || localStorage.getItem("user")
    if (!raw) return {}
    const parsed = JSON.parse(raw) as { email?: string; name?: string }
    return {
      email: String(parsed?.email || "").trim() || undefined,
      name: String(parsed?.name || "").trim() || undefined,
    }
  } catch {
    return {}
  }
}

export function formatActorLabel(actor?: { email?: string; name?: string }): string {
  return actor?.name || actor?.email || "Unknown user"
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
    return parsed && typeof parsed === "object" ? parsed : {}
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

function appendHistoryEvent(
  history: HealStatusEvent[],
  event: HealStatusEvent
): HealStatusEvent[] {
  const duplicate = history.some(
    (item) =>
      item.action === event.action &&
      String(item.implementationId || "") === String(event.implementationId || "") &&
      item.at === event.at
  )
  if (duplicate) return history
  return [...history, event]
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
  const actor = getStoredActor()
  batch.rowKeys.forEach((key) => {
    const { url, rowKey } = parseStorageKey(key, batch.url)
    const prior = existing[key]
    const history = appendHistoryEvent(prior?.history || [], {
      action: "healed",
      at: healedAt,
      userEmail: actor.email,
      userName: actor.name,
      implementationId: batch.implementationId,
    })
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
  const actor = getStoredActor()
  const implId = implementationId || record.implementationId
  const history = appendHistoryEvent(record.history || [], {
    action: "rolled_back",
    at: new Date().toISOString(),
    userEmail: actor.email,
    userName: actor.name,
    implementationId: implId,
  })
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
    const healedAt =
      String(
        (item as { completed_at?: string }).completed_at || manifest.healed_at || ""
      ).trim() || new Date().toISOString()
    const configId = Number((item as { config_id?: number }).config_id || 0) || undefined
    const rolledBack = Boolean(manifest.rolled_back)
    const rolledBackAt = manifest.rolled_back_at
      ? String(manifest.rolled_back_at)
      : undefined
    const rolledBackBy =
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
      let history = [...(prior?.history || [])]
      history = appendHistoryEvent(history, {
        action: "healed",
        at: healedAt,
        userEmail: actorEmail,
        implementationId: implId,
      })
      if (rolledBack) {
        history = appendHistoryEvent(history, {
          action: "rolled_back",
          at: rolledBackAt || healedAt,
          userEmail: rolledBackBy,
          implementationId: implId,
        })
      }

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

  if (projectId) {
    writeHealRecords(projectId, merged)
  }
  return merged
}
