import { API_CONFIG, getAuthRequestHeaders } from "@/lib/api-config"

export type InteractionProfileType = "default" | "domain"

export type InteractionScanTypes = {
  page_scan: boolean
  deep_scan: boolean
  tag_scan: boolean
}

export type InteractionPlatform = "adobe_launch" | "gtm" | "aep"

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
  scan_types: InteractionScanTypes
  platforms: InteractionPlatform[]
  is_active: boolean
  sort_order: number
  description: string | null
  updated_at: string | null
  created_at: string | null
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
  selected: {
    profile_type: InteractionProfileType
    profile_key: string
    domain_key?: string
    tier_key?: string
    profile_label: string
  }
  interactions: InteractionManagementEntry[]
  total: number
}

export type InteractionEntryInput = {
  interaction_key: string
  name: string
  category?: string | null
  category_key?: string | null
  scan_types?: InteractionScanTypes
  platforms?: InteractionPlatform[]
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
    if (params.domainKey) query.set("domain_key", params.domainKey)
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

export const PLATFORM_LABELS: Record<InteractionPlatform, string> = {
  adobe_launch: "Adobe Launch",
  gtm: "GTM",
  aep: "AEP",
}

export const DEFAULT_SCAN_TYPES: InteractionScanTypes = {
  page_scan: true,
  deep_scan: true,
  tag_scan: true,
}

export const DEFAULT_PLATFORMS: InteractionPlatform[] = [
  "adobe_launch",
  "gtm",
  "aep",
]
