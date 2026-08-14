import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config"

export type InteractionProfileType = "default" | "domain"

export type InteractionDomain = {
  id?: number
  key: string
  name: string
  industry?: string | null
  description?: string | null
  is_active?: boolean
  sort_order?: number
}

export type InteractionManagementEntry = {
  id: number
  profile_type: InteractionProfileType
  profile_key: string
  domain_key?: string | null
  tier_key?: string | null
  interaction_key: string
  name: string
  category: string | null
  category_key: string | null
  is_active: boolean
  sort_order: number
  description: string | null
  updated_at: string | null
  created_at: string | null
}

export type InteractionCategoryNode = {
  category: string
  category_key: string
  interaction_count: number
  active_count: number
  interactions: InteractionManagementEntry[]
}

export type InteractionProfileOption = {
  key: string
  name: string
  description?: string
  available?: boolean
  future?: boolean
}

export type InteractionManagementCatalog = {
  profile_types: InteractionProfileOption[]
  domains: InteractionDomain[]
  tiers: { key: string; name: string }[]
  industries?: { key: string; name: string }[]
  hierarchy?: {
    description?: string
    levels?: { key: string; name: string }[]
  }
  selected: {
    profile_type: InteractionProfileType
    profile_key: string
    domain_key?: string
    tier_key?: string
    profile_label: string
  }
  interactions: InteractionManagementEntry[]
  categories?: InteractionCategoryNode[]
  total: number
}

export type InteractionEntryInput = {
  interaction_key: string
  name: string
  category?: string | null
  category_key?: string | null
  is_active?: boolean
  sort_order?: number
  description?: string | null
  profile_type?: InteractionProfileType
  profile_key?: string
  domain_key?: string
  tier_key?: string
}

export type InteractionDomainInput = {
  key: string
  name: string
  industry?: string | null
  description?: string | null
  is_active?: boolean
  sort_order?: number
}

const UNCATEGORIZED_KEY = "uncategorized"
const UNCATEGORIZED_LABEL = "Uncategorized"

export function categoryIdentity(entry: Pick<InteractionManagementEntry, "category" | "category_key">): {
  key: string
  label: string
} {
  const label = (entry.category ?? "").trim() || UNCATEGORIZED_LABEL
  let key = (entry.category_key ?? "").trim()
  if (!key) {
    key =
      label === UNCATEGORIZED_LABEL
        ? UNCATEGORIZED_KEY
        : label.toLowerCase().replace(/\s+/g, "_")
  }
  return { key, label }
}

/** Build Category → Interaction hierarchy from a flat interaction list. */
export function groupInteractionsByCategory(
  interactions: readonly InteractionManagementEntry[]
): InteractionCategoryNode[] {
  const buckets = new Map<string, InteractionCategoryNode>()
  for (const entry of interactions) {
    const { key, label } = categoryIdentity(entry)
    let bucket = buckets.get(key)
    if (!bucket) {
      bucket = {
        category: label,
        category_key: key,
        interactions: [],
        interaction_count: 0,
        active_count: 0,
      }
      buckets.set(key, bucket)
    }
    bucket.interactions.push(entry)
    bucket.interaction_count += 1
    if (entry.is_active) bucket.active_count += 1
  }

  const categories = [...buckets.values()]
  categories.sort((a, b) => {
    if (a.category_key === UNCATEGORIZED_KEY) return -1
    if (b.category_key === UNCATEGORIZED_KEY) return 1
    return a.category.localeCompare(b.category, undefined, { sensitivity: "base" })
  })
  for (const category of categories) {
    category.interactions.sort(
      (a, b) =>
        a.sort_order - b.sort_order ||
        a.name.localeCompare(b.name, undefined, { sensitivity: "base" })
    )
  }
  return categories
}

async function readError(response: Response): Promise<string> {
  const err = await response.json().catch(() => ({}))
  return (
    (err as { detail?: string })?.detail ??
    `Request failed (${response.status})`
  )
}

export async function fetchInteractionCatalog(params: {
  profileType: InteractionProfileType
  domainKey?: string
  tierKey?: string
}): Promise<InteractionManagementCatalog> {
  const query = new URLSearchParams({
    profile_type: params.profileType,
  })
  if (params.profileType === "domain") {
    if (params.tierKey) query.set("tier_key", params.tierKey)
  }
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/interactions?${query}`,
    {
      method: "GET",
      headers: getAuthRequestHeaders(),
      credentials: "include",
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as InteractionManagementCatalog
}

export type AuditInteractionScopeMode = "default" | "tier"

export type AuditInteractionScopeResponse = {
  mode: AuditInteractionScopeMode
  tier_key: string
  tier_keys?: string[]
  by_tier?: Record<string, string[]>
  profile_label: string
  interaction_keys: string[]
  total: number
  tiers: { key: string; name: string }[]
}

export async function fetchAuditInteractionScope(params: {
  mode: AuditInteractionScopeMode
  tierKey?: string
  tierKeys?: string[]
}): Promise<AuditInteractionScopeResponse> {
  const query = new URLSearchParams({ mode: params.mode })
  if (params.mode === "tier") {
    const keys =
      Array.isArray(params.tierKeys) && params.tierKeys.length > 0
        ? params.tierKeys
        : params.tierKey
          ? [params.tierKey]
          : []
    for (const key of keys) {
      const cleaned = String(key || "").trim()
      if (cleaned) query.append("tier_keys", cleaned)
    }
    if (keys.length === 1) query.set("tier_key", keys[0])
  }
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/audit-scope?${query}`,
    {
      method: "GET",
      headers: getAuthRequestHeaders(),
      credentials: "include",
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as AuditInteractionScopeResponse
}

/** Active keys for one tier from Settings → Interaction Management (admin catalog). */
export async function fetchActiveTierInteractionKeys(
  tierKey: string
): Promise<string[]> {
  const catalog = await fetchInteractionCatalog({
    profileType: "domain",
    tierKey,
  })
  return catalog.interactions
    .filter((row) => row.is_active)
    .map((row) => String(row.interaction_key || "").trim())
    .filter(Boolean)
}

/**
 * Load Default or Tier catalogs for the audit wizard.
 * Prefers `/audit-scope`; for empty tiers, falls back to the Settings catalog
 * (same source as Interaction Management) so enabled toggles always show up.
 */
export async function loadAuditInteractionCatalog(
  mode: AuditInteractionScopeMode,
  selectedTier: string[]
): Promise<{
  keys: string[]
  tiers: { key: string; name: string }[]
  byTier: Record<string, string[]>
  tierKeys: string[]
}> {
  let scope: AuditInteractionScopeResponse | null = null
  try {
    scope = await fetchAuditInteractionScope({
      mode,
      tierKeys: mode === "tier" ? selectedTier : undefined,
    })
  } catch {
    scope = null
  }

  let byTier: Record<string, string[]> =
    scope?.by_tier && typeof scope.by_tier === "object" ? { ...scope.by_tier } : {}

  if (mode === "tier" && selectedTier.length > 0) {
    const missing = selectedTier.filter((key) => !Array.isArray(byTier[key]))
    if (missing.length > 0) {
      const loaded = await Promise.all(
        missing.map(async (tierKey) => {
          try {
            const one = await fetchAuditInteractionScope({ mode: "tier", tierKey })
            return [
              tierKey,
              Array.isArray(one.interaction_keys) ? one.interaction_keys : ([] as string[]),
            ] as const
          } catch {
            return [tierKey, [] as string[]] as const
          }
        })
      )
      byTier = { ...byTier }
      for (const [tierKey, keys] of loaded) {
        byTier[tierKey] = keys
      }
    }

    // Empty tier from audit-scope → same source as Settings UI.
    const empty = selectedTier.filter((key) => !(byTier[key] || []).length)
    if (empty.length > 0) {
      const filled = await Promise.all(
        empty.map(async (tierKey) => {
          try {
            return [tierKey, await fetchActiveTierInteractionKeys(tierKey)] as const
          } catch {
            return [tierKey, byTier[tierKey] || []] as const
          }
        })
      )
      byTier = { ...byTier }
      for (const [tierKey, keys] of filled) {
        byTier[tierKey] = keys
      }
    }
  }

  const keysFromTiers =
    mode === "tier"
      ? selectedTier.flatMap((tierKey) => byTier[tierKey] || [])
      : Array.isArray(scope?.interaction_keys)
        ? scope.interaction_keys
        : []
  const deduped: string[] = []
  const seen = new Set<string>()
  for (const key of keysFromTiers) {
    const cleaned = String(key || "").trim()
    if (!cleaned || seen.has(cleaned)) continue
    seen.add(cleaned)
    deduped.push(cleaned)
  }

  // Default mode with failed audit-scope → try Settings default catalog.
  let keys = deduped.length
    ? deduped
    : Array.isArray(scope?.interaction_keys)
      ? scope.interaction_keys
      : []
  if (mode === "default" && keys.length === 0) {
    try {
      const catalog = await fetchInteractionCatalog({ profileType: "default" })
      keys = catalog.interactions
        .filter((row) => row.is_active)
        .map((row) => String(row.interaction_key || "").trim())
        .filter(Boolean)
    } catch {
      // keep empty
    }
  }

  return {
    keys,
    tiers: Array.isArray(scope?.tiers) && scope.tiers.length ? scope.tiers : [],
    byTier,
    tierKeys: Array.isArray(scope?.tier_keys) ? scope.tier_keys : selectedTier,
  }
}

/** Flatten per-tier selections into the audit runner's interaction_scope list. */
export function flattenTierInteractionScope(
  selectedTier: string[],
  byTier: Record<string, string[]>
): string[] {
  const out: string[] = []
  const seen = new Set<string>()
  for (const tier of selectedTier) {
    for (const key of byTier[tier] || []) {
      const cleaned = String(key || "").trim()
      if (!cleaned || seen.has(cleaned)) continue
      seen.add(cleaned)
      out.push(cleaned)
    }
  }
  return out
}

export async function createInteractionDomain(
  payload: InteractionDomainInput
): Promise<InteractionDomain> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/domains`,
    {
      method: "POST",
      headers: getAuthRequestHeaders(),
      credentials: "include",
      body: JSON.stringify(payload),
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as InteractionDomain
}

export async function createInteractionEntry(
  payload: InteractionEntryInput
): Promise<InteractionManagementEntry> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/interactions`,
    {
      method: "POST",
      headers: getAuthRequestHeaders(),
      credentials: "include",
      body: JSON.stringify(payload),
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as InteractionManagementEntry
}

export async function patchInteractionEntry(
  entryId: number,
  payload: Partial<InteractionEntryInput>
): Promise<InteractionManagementEntry> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/interactions/${entryId}`,
    {
      method: "PATCH",
      headers: getAuthRequestHeaders(),
      credentials: "include",
      body: JSON.stringify(payload),
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as InteractionManagementEntry
}

export async function enableInteractionEntry(
  entryId: number
): Promise<InteractionManagementEntry> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/interactions/${entryId}/enable`,
    {
      method: "POST",
      headers: getAuthRequestHeaders(),
      credentials: "include",
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as InteractionManagementEntry
}

export async function disableInteractionEntry(
  entryId: number
): Promise<InteractionManagementEntry> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/interactions/${entryId}/disable`,
    {
      method: "POST",
      headers: getAuthRequestHeaders(),
      credentials: "include",
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as InteractionManagementEntry
}

/** Move a Tier-catalog interaction to another tier (Default catalog is untouched). */
export async function moveInteractionToTier(
  entryId: number,
  tierKey: string
): Promise<InteractionManagementEntry> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/interactions/${entryId}/move-tier`,
    {
      method: "POST",
      headers: getAuthRequestHeaders(),
      credentials: "include",
      body: JSON.stringify({ tier_key: tierKey }),
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as InteractionManagementEntry
}

/** Move every interaction in a category/family from one tier to another. */
export async function moveCategoryToTier(payload: {
  categoryKey: string
  fromTierKey: string
  tierKey: string
}): Promise<{
  category_key: string
  from_tier_key: string
  tier_key: string
  moved: number
  message?: string
}> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/interactions/move-category-tier`,
    {
      method: "POST",
      headers: getAuthRequestHeaders(),
      credentials: "include",
      body: JSON.stringify({
        category_key: payload.categoryKey,
        from_tier_key: payload.fromTierKey,
        tier_key: payload.tierKey,
      }),
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
  return (await response.json()) as {
    category_key: string
    from_tier_key: string
    tier_key: string
    moved: number
    message?: string
  }
}

export async function deleteInteractionEntry(entryId: number): Promise<void> {
  const response = await fetch(
    `${API_CONFIG.BASE_URL}/interaction-management/interactions/${entryId}`,
    {
      method: "DELETE",
      headers: getAuthRequestHeaders(),
      credentials: "include",
    }
  )
  if (!response.ok) {
    throw new Error(await readError(response))
  }
}
