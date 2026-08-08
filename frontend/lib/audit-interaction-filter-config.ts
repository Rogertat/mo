import type { HealInteractionMappingsApiPayload } from "@/lib/heal-interaction-config"

export type AuditInteractionFilterKeySpec = {
  key: string
  label: string
  description?: string | null
  engine_gate?: string | null
  taxonomy_category_key?: string | null
  taxonomy_category_label?: string | null
  taxonomy_category_sort_order?: number
  execution_profile?: string | null
  is_active: boolean
  sort_order: number
  heal_issue_types?: readonly string[]
}

export type AuditInteractionFiltersState = {
  filterKeys: readonly AuditInteractionFilterKeySpec[]
  scenarioFilterKey: Readonly<Record<string, string>>
  scenarioFilterKeyPrefix: Readonly<Record<string, string>>
  linkKindFilterKey: Readonly<Record<string, string>>
  placementFilterKey: Readonly<Record<string, string>>
  interactionKindFilterKey: Readonly<Record<string, string>>
  logoHomeRule: Readonly<Record<string, string>>
  defaultClickFilterKey?: string | null
  filterKeyToIssueTypes: Readonly<Record<string, readonly string[]>>
}

export type AuditInteractionFiltersApiPayload = {
  filter_keys?: readonly AuditInteractionFilterKeySpec[]
  scenario_filter_key?: Readonly<Record<string, string>>
  scenario_filter_key_prefix?: Readonly<Record<string, string>>
  link_kind_filter_key?: Readonly<Record<string, string>>
  placement_filter_key?: Readonly<Record<string, string>>
  interaction_kind_filter_key?: Readonly<Record<string, string>>
  logo_home_rule?: Readonly<Record<string, string>>
  default_click_filter_key?: string | null
  filter_key_to_issue_types?: Readonly<Record<string, readonly string[]>>
}

let activeFilters: AuditInteractionFiltersState | null = null
let loadPromise: Promise<AuditInteractionFiltersState> | null = null

const SESSION_CACHE_KEY = "audit_interaction_filters_cache_v1"
const SESSION_CACHE_TTL_MS = 10 * 60 * 1000

function restoreFromSessionCache(): AuditInteractionFiltersState | null {
  if (typeof window === "undefined") return null
  try {
    const raw = sessionStorage.getItem(SESSION_CACHE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as { savedAt?: number; data?: AuditInteractionFiltersState }
    if (!parsed?.data || !parsed.savedAt) return null
    if (Date.now() - parsed.savedAt > SESSION_CACHE_TTL_MS) return null
    return parsed.data
  } catch {
    return null
  }
}

function writeSessionCache(filters: AuditInteractionFiltersState): void {
  if (typeof window === "undefined") return
  try {
    sessionStorage.setItem(
      SESSION_CACHE_KEY,
      JSON.stringify({ savedAt: Date.now(), data: filters })
    )
  } catch {
    // Ignore quota / private-mode errors.
  }
}

function clearSessionCache(): void {
  if (typeof window === "undefined") return
  try {
    sessionStorage.removeItem(SESSION_CACHE_KEY)
  } catch {
    // Ignore storage errors.
  }
}

function startBackgroundRevalidate(): void {
  if (loadPromise) return
  loadPromise = fetchAuditInteractionFiltersFromApi()
    .then((fresh) => {
      writeSessionCache(fresh)
      return fresh
    })
    .finally(() => {
      loadPromise = null
    })
  void loadPromise.catch(() => {})
}

function normalizeApiPayload(payload: AuditInteractionFiltersApiPayload): AuditInteractionFiltersState {
  const normalizeKeyAlias = (key: string): string => {
    if (key === "category_selection") return "filters"
    if (key === "modal_interaction" || key === "alert_popup") return "popup"
    return key
  }

  const mergedFilterKeys = new Map<string, AuditInteractionFilterKeySpec>()
  for (const item of payload.filter_keys ?? []) {
    const rawKey = String(item.key ?? "").trim()
    const key = normalizeKeyAlias(rawKey)
    if (!key) continue
    const normalized: AuditInteractionFilterKeySpec = {
      key,
      label:
        key === "filters"
          ? "Filters / Category"
          : key === "popup"
            ? "Pop up interaction"
            : String(item.label ?? item.key ?? "").trim(),
      description: item.description ?? null,
      engine_gate: item.engine_gate ?? null,
      taxonomy_category_key: item.taxonomy_category_key ?? null,
      taxonomy_category_label: item.taxonomy_category_label ?? null,
      taxonomy_category_sort_order: Number(item.taxonomy_category_sort_order ?? 0),
      execution_profile: item.execution_profile ?? null,
      is_active: item.is_active !== false,
      sort_order: Number(item.sort_order ?? 0),
      heal_issue_types: item.heal_issue_types ?? [],
    }
    const existing = mergedFilterKeys.get(key)
    if (!existing) {
      mergedFilterKeys.set(key, normalized)
      continue
    }
    mergedFilterKeys.set(key, {
      ...existing,
      label: key === "filters" ? "Filters / Category" : key === "popup" ? "Pop up interaction" : existing.label,
      is_active: existing.is_active || normalized.is_active,
      sort_order: Math.min(existing.sort_order, normalized.sort_order),
      heal_issue_types: [...new Set([...(existing.heal_issue_types ?? []), ...(normalized.heal_issue_types ?? [])])],
    })
  }

  const scenarioFilterKey: Record<string, string> = {}
  for (const [scenarioId, target] of Object.entries(payload.scenario_filter_key ?? {})) {
    scenarioFilterKey[scenarioId] = normalizeKeyAlias(String(target ?? ""))
  }

  const scenarioFilterKeyPrefix: Record<string, string> = {}
  for (const [prefix, target] of Object.entries(payload.scenario_filter_key_prefix ?? {})) {
    scenarioFilterKeyPrefix[prefix] = normalizeKeyAlias(String(target ?? ""))
  }

  const linkKindFilterKey: Record<string, string> = {}
  for (const [kind, target] of Object.entries(payload.link_kind_filter_key ?? {})) {
    linkKindFilterKey[kind] = normalizeKeyAlias(String(target ?? ""))
  }

  const placementFilterKey: Record<string, string> = {}
  for (const [placement, target] of Object.entries(payload.placement_filter_key ?? {})) {
    placementFilterKey[placement] = normalizeKeyAlias(String(target ?? ""))
  }

  const interactionKindFilterKey: Record<string, string> = {}
  for (const [kind, target] of Object.entries(payload.interaction_kind_filter_key ?? {})) {
    interactionKindFilterKey[kind] = normalizeKeyAlias(String(target ?? ""))
  }

  const filterKeyToIssueTypes: Record<string, readonly string[]> = {}
  for (const [rawKey, values] of Object.entries(payload.filter_key_to_issue_types ?? {})) {
    const key = normalizeKeyAlias(String(rawKey ?? ""))
    if (!key) continue
    const existing = filterKeyToIssueTypes[key] ?? []
    filterKeyToIssueTypes[key] = [...new Set([...(existing ?? []), ...(values ?? [])])]
  }

  return {
    filterKeys: [...mergedFilterKeys.values()].filter((item) => Boolean(item.key)),
    scenarioFilterKey,
    scenarioFilterKeyPrefix,
    linkKindFilterKey,
    placementFilterKey,
    interactionKindFilterKey,
    logoHomeRule: { ...(payload.logo_home_rule ?? {}) },
    defaultClickFilterKey: payload.default_click_filter_key ?? null,
    filterKeyToIssueTypes,
  }
}

export function setAuditInteractionFilters(filters: AuditInteractionFiltersState): void {
  activeFilters = filters
}

export function areAuditInteractionFiltersLoaded(): boolean {
  return activeFilters !== null
}

export function getAuditInteractionFilters(): AuditInteractionFiltersState {
  if (!activeFilters) {
    throw new Error(
      "Audit interaction filters are not loaded. Call ensureAuditInteractionFiltersLoaded() before use."
    )
  }
  return activeFilters
}

async function fetchAuditInteractionFiltersFromApi(): Promise<AuditInteractionFiltersState> {
  const { API_CONFIG } = await import("@/lib/api-config")
  const response = await fetch(`${API_CONFIG.BASE_URL}/audit/interaction-filters`, {
    method: "GET",
    credentials: "include",
  })
  if (!response.ok) {
    throw new Error(`Failed to load audit interaction filters (${response.status})`)
  }
  const payload = (await response.json()) as AuditInteractionFiltersApiPayload
  const filters = normalizeApiPayload(payload)
  activeFilters = filters
  writeSessionCache(filters)
  return filters
}

export async function fetchAuditInteractionFiltersPayload(): Promise<AuditInteractionFiltersApiPayload> {
  const state = await ensureAuditInteractionFiltersLoaded()
  return auditInteractionFiltersStateToApiPayload(state)
}

export async function saveAuditInteractionFiltersPayload(
  payload: AuditInteractionFiltersApiPayload
): Promise<AuditInteractionFiltersApiPayload> {
  const { API_CONFIG, getAuthRequestHeaders } = await import("@/lib/api-config")
  const response = await fetch(`${API_CONFIG.BASE_URL}/audit/interaction-filters`, {
    method: "PUT",
    headers: getAuthRequestHeaders(),
    body: JSON.stringify(payload),
  })
  if (!response.ok) {
    const err = await response.json().catch(() => ({}))
    throw new Error(
      (err as { detail?: string })?.detail ??
        `Failed to save audit interaction filters (${response.status})`
    )
  }
  const saved = (await response.json()) as AuditInteractionFiltersApiPayload
  activeFilters = normalizeApiPayload(saved)
  writeSessionCache(activeFilters)
  loadPromise = Promise.resolve(activeFilters)
  return saved
}

export function auditInteractionFiltersStateToApiPayload(
  state: AuditInteractionFiltersState
): AuditInteractionFiltersApiPayload {
  return {
    filter_keys: state.filterKeys.map((item) => ({
      key: item.key,
      label: item.label,
      description: item.description,
      engine_gate: item.engine_gate,
      taxonomy_category_key: item.taxonomy_category_key,
      taxonomy_category_label: item.taxonomy_category_label,
      taxonomy_category_sort_order: item.taxonomy_category_sort_order ?? 0,
      execution_profile: item.execution_profile,
      is_active: item.is_active,
      sort_order: item.sort_order,
      heal_issue_types: [...(item.heal_issue_types ?? [])],
    })),
    scenario_filter_key: { ...state.scenarioFilterKey },
    scenario_filter_key_prefix: { ...state.scenarioFilterKeyPrefix },
    link_kind_filter_key: { ...state.linkKindFilterKey },
    placement_filter_key: { ...state.placementFilterKey },
    interaction_kind_filter_key: { ...state.interactionKindFilterKey },
    logo_home_rule: { ...state.logoHomeRule },
    default_click_filter_key: state.defaultClickFilterKey,
    filter_key_to_issue_types: Object.fromEntries(
      Object.entries(state.filterKeyToIssueTypes).map(([key, values]) => [key, [...values]])
    ),
  }
}

export function invalidateAuditInteractionFiltersCache(): void {
  activeFilters = null
  loadPromise = null
  clearSessionCache()
}

export async function ensureAuditInteractionFiltersLoaded(): Promise<AuditInteractionFiltersState> {
  if (activeFilters) return activeFilters

  const cached = restoreFromSessionCache()
  if (cached) {
    activeFilters = cached
    startBackgroundRevalidate()
    return cached
  }

  if (!loadPromise) {
    loadPromise = fetchAuditInteractionFiltersFromApi().finally(() => {
      loadPromise = null
    })
  }
  return loadPromise
}

/** Warm filters during app idle time (no-op if already loaded). */
export function preloadAuditInteractionFilters(): void {
  if (activeFilters || loadPromise) return
  const cached = restoreFromSessionCache()
  if (cached) {
    activeFilters = cached
    startBackgroundRevalidate()
    return
  }
  void ensureAuditInteractionFiltersLoaded().catch(() => {})
}

export type { HealInteractionMappingsApiPayload }
