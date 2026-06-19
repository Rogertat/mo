import {
  ensureAuditInteractionFiltersLoaded,
  getAuditInteractionFilters,
  type AuditInteractionFilterKeySpec,
} from "@/lib/audit-interaction-filter-config"

export type AuditInteractionFilterKey = string

export async function getActiveFilterKeys(): Promise<AuditInteractionFilterKeySpec[]> {
  await ensureAuditInteractionFiltersLoaded()
  return getAuditInteractionFilters()
    .filterKeys.filter((item) => item.is_active)
    .slice()
    .sort((a, b) => a.sort_order - b.sort_order || a.label.localeCompare(b.label))
}

export function getFilterKeyLabel(key: string): string {
  if (!areAuditInteractionFiltersReady()) return key
  const match = getAuditInteractionFilters().filterKeys.find((item) => item.key === key)
  return match?.label || key
}

export function areAuditInteractionFiltersReady(): boolean {
  try {
    getAuditInteractionFilters()
    return true
  } catch {
    return false
  }
}

export function getFilterKeyLabelSync(key: string): string {
  if (!areAuditInteractionFiltersReady()) return key
  return getFilterKeyLabel(key)
}

export function getActiveFilterKeysSync(): AuditInteractionFilterKeySpec[] {
  if (!areAuditInteractionFiltersReady()) return []
  return getAuditInteractionFilters()
    .filterKeys.filter((item) => item.is_active)
    .slice()
    .sort((a, b) => a.sort_order - b.sort_order || a.label.localeCompare(b.label))
}

export function getIssueTypesForFilterKey(key: string): readonly string[] {
  if (!areAuditInteractionFiltersReady()) return []
  return getAuditInteractionFilters().filterKeyToIssueTypes[key] || []
}
