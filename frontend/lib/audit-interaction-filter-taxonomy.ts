import {
  ensureAuditInteractionFiltersLoaded,
  getAuditInteractionFilters,
  areAuditInteractionFiltersLoaded,
  type AuditInteractionFilterKeySpec,
} from "@/lib/audit-interaction-filter-config"

export type AuditInteractionFilterKey = string

export type InteractionTaxonomyGroup = {
  categoryKey: string
  categoryLabel: string
  sortOrder: number
  interactions: AuditInteractionFilterKeySpec[]
}

export function groupFilterKeysByCategory(
  keys: AuditInteractionFilterKeySpec[]
): InteractionTaxonomyGroup[] {
  const map = new Map<string, InteractionTaxonomyGroup>()
  for (const item of keys) {
    const catKey = item.taxonomy_category_key?.trim() || "_uncategorized"
    if (!map.has(catKey)) {
      map.set(catKey, {
        categoryKey: catKey,
        categoryLabel: item.taxonomy_category_label?.trim() || catKey,
        sortOrder: item.taxonomy_category_sort_order ?? 0,
        interactions: [],
      })
    }
    map.get(catKey)!.interactions.push(item)
  }
  return [...map.values()]
    .sort((a, b) => a.sortOrder - b.sortOrder || a.categoryLabel.localeCompare(b.categoryLabel))
    .map((group) => ({
      ...group,
      interactions: group.interactions
        .slice()
        .sort((a, b) => a.sort_order - b.sort_order || a.label.localeCompare(b.label)),
    }))
}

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
  return areAuditInteractionFiltersLoaded()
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

/** Mirror backend resolve_filter_key using loaded API mappings (no title regex). */
export function resolveInteractionFilterKeySync(
  scenarioId?: string,
  elementMetadata?: Record<string, unknown> | null
): string | null {
  if (!areAuditInteractionFiltersReady()) return null
  const filters = getAuditInteractionFilters()
  const sid = String(scenarioId || "").trim().toLowerCase()
  const meta = elementMetadata || {}

  const linkKind = String(meta.link_kind || "").trim().toLowerCase()
  if (linkKind && filters.linkKindFilterKey[linkKind]) {
    return filters.linkKindFilterKey[linkKind]
  }

  const interactionKind = String(meta.interaction_kind || "").trim().toLowerCase()
  if (interactionKind && filters.interactionKindFilterKey[interactionKind]) {
    return filters.interactionKindFilterKey[interactionKind]
  }

  const placementId = String(meta.placement_id || "").trim().toLowerCase()
  const navRole = String(meta.nav_role || "").trim().toLowerCase()
  const reqPlacement = String(filters.logoHomeRule.requires_placement_id || "")
    .trim()
    .toLowerCase()
  const reqNav = String(filters.logoHomeRule.requires_nav_role || "").trim().toLowerCase()
  if (reqPlacement && reqNav && placementId === reqPlacement && navRole === reqNav) {
    return "logo_home"
  }

  if (placementId && filters.placementFilterKey[placementId]) {
    return filters.placementFilterKey[placementId]
  }

  if (sid && filters.scenarioFilterKey[sid]) {
    return filters.scenarioFilterKey[sid]
  }

  const prefixes = Object.entries(filters.scenarioFilterKeyPrefix).sort(
    (a, b) => b[0].length - a[0].length
  )
  for (const [prefix, key] of prefixes) {
    if (sid.startsWith(String(prefix).toLowerCase())) {
      return key
    }
  }

  const defaultClick = String(filters.defaultClickFilterKey || "").trim()
  if (defaultClick && /^(aep_cta_|gtm_cta_)/.test(sid)) {
    return defaultClick
  }

  return null
}
