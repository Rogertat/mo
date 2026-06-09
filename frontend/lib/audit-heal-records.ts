export function healRecordStorageKey(url: string, rowKey: string): string {
  return `${url}::${rowKey}`
}

export type AuditHealRecord = {
  rowKey: string
  url: string
  implementationId: string
  configId: number
  healedAt: string
  issueTypes: string[]
  categories: string[]
  rolledBack?: boolean
  rolledBackAt?: string
}

const storageKey = (projectId: number) => `audit_heal_records_${projectId}`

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
  batch.rowKeys.forEach((storageKey) => {
    const rowKey = storageKey.includes("::")
      ? storageKey.split("::").slice(1).join("::")
      : storageKey
    const url = storageKey.includes("::")
      ? storageKey.split("::")[0]
      : batch.url
    existing[storageKey] = {
      rowKey,
      url,
      implementationId: batch.implementationId,
      configId: batch.configId,
      healedAt,
      issueTypes: batch.issueTypes,
      categories: batch.categories,
      rolledBack: false,
    }
  })
  writeHealRecords(projectId, existing)
}

export function markHealRecordRolledBack(projectId: number, rowKey: string): void {
  const existing = readHealRecords(projectId)
  const record = existing[rowKey]
  if (!record) return
  existing[rowKey] = {
    ...record,
    rolledBack: true,
    rolledBackAt: new Date().toISOString(),
  }
  writeHealRecords(projectId, existing)
}

/** Remove heal record so the row shows Auto Heal Now again. */
export function clearHealRecord(projectId: number, storageKey: string): void {
  const existing = readHealRecords(projectId)
  if (!existing[storageKey]) return
  delete existing[storageKey]
  writeHealRecords(projectId, existing)
}

export function isAlreadyRolledBackMessage(message: string): boolean {
  return /already rolled back/i.test(message)
}
