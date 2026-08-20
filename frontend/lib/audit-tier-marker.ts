/** Tiny T1 / T2 / T3 / NR markers for tier-based audit results. */

export const AUDIT_TIER_MARKER_KEYS = [
  "tier_1",
  "tier_2",
  "tier_3",
  "not_applicable",
] as const

export const ISSUE_TIER_DISPLAY_KEYS = ["tier_1", "tier_2", "tier_3"] as const

export type AuditTierMarkerKey = (typeof AUDIT_TIER_MARKER_KEYS)[number]

export type IssueTierDisplayKey = (typeof ISSUE_TIER_DISPLAY_KEYS)[number]

export type IssueTierCounts = Record<IssueTierDisplayKey, number>

const ISSUE_STATUSES = new Set(["FAIL", "WARN", "ORPHAN", "FAILED"])

export type AuditTierMarker = {
  key: AuditTierMarkerKey
  label: string
  title: string
  className: string
}

export const AUDIT_TIER_MARKERS: readonly AuditTierMarker[] = [
  {
    key: "tier_1",
    label: "T1",
    title: "Tier 1 — Highly relevant",
    className: "bg-[#C62828] text-white",
  },
  {
    key: "tier_2",
    label: "T2",
    title: "Tier 2 — Relevant",
    className: "bg-[#EF6C00] text-white",
  },
  {
    key: "tier_3",
    label: "T3",
    title: "Tier 3 — Less relevant",
    className: "bg-[#1565C0] text-white",
  },
  {
    key: "not_applicable",
    label: "NR",
    title: "Non relevant",
    className: "bg-[#5F6368] text-white",
  },
]

const MARKER_BY_KEY = Object.fromEntries(
  AUDIT_TIER_MARKERS.map((marker) => [marker.key, marker])
) as Record<AuditTierMarkerKey, AuditTierMarker>

const FILTER_KEY_HINTS = [
  "button_click",
  "form_submit",
  "page_load",
  "page_view",
  "click_phone",
  "signup",
  "scroll",
  "hover",
  "video",
  "search",
  "form",
  "cta",
] as const

export type TierScopeTechnical = {
  interaction_scope_mode?: string | null
  interaction_scope_tier_keys?: string[] | null
  interaction_scope_by_tier?: Record<string, string[] | undefined> | null
}

export type TierScopeSource = {
  technical_details?: TierScopeTechnical | string | null
} | null | undefined

export type InteractionKeySource = {
  interaction_type?: string | null
  interaction_filter_key?: string | null
  final_interaction_filter_key?: string | null
  detected_interaction_filter_key?: string | null
  runtime_interaction_filter_key?: string | null
  scenario_id?: string | null
  scenario_title?: string | null
  tracking_event?: string | null
  details?: string | null
  detail?: string | null
  category?: string | null
}

function asTierKey(raw: string): AuditTierMarkerKey | null {
  const key = String(raw || "").trim().toLowerCase()
  if (key === "tier_1" || key === "tier_2" || key === "tier_3" || key === "not_applicable") {
    return key
  }
  return null
}

export function looksLikeUrl(text: string): boolean {
  const lowered = String(text || "").trim().toLowerCase()
  if (!lowered) return false
  return (
    lowered.startsWith("http://") ||
    lowered.startsWith("https://") ||
    lowered.startsWith("www.") ||
    lowered.includes("://")
  )
}

export function humanizeInteractionKey(key: string): string {
  const parts = String(key || "")
    .replace(/[_-]+/g, " ")
    .trim()
    .split(/\s+/)
    .filter(Boolean)
  if (parts.length === 0) return ""
  return parts
    .map((token) => token.slice(0, 1).toUpperCase() + token.slice(1).toLowerCase())
    .join(" ")
}

function readTechnicalDetails(audit: TierScopeSource): TierScopeTechnical {
  const raw = audit?.technical_details
  if (!raw) return {}
  if (typeof raw === "string") {
    try {
      const parsed = JSON.parse(raw)
      return parsed && typeof parsed === "object" ? (parsed as TierScopeTechnical) : {}
    } catch {
      return {}
    }
  }
  return typeof raw === "object" ? raw : {}
}

export function getInteractionScopeMode(audit: TierScopeSource): string {
  return String(readTechnicalDetails(audit).interaction_scope_mode || "")
    .trim()
    .toLowerCase()
}

export function isTierBasedAudit(audit: TierScopeSource): boolean {
  const technical = readTechnicalDetails(audit)
  const mode = String(technical.interaction_scope_mode || "").trim().toLowerCase()
  if (mode === "default") return false
  if (mode === "tier") return true
  const byTier = technical.interaction_scope_by_tier
  if (byTier && typeof byTier === "object" && Object.keys(byTier).length > 0) return true
  const tierKeys = technical.interaction_scope_tier_keys
  return Array.isArray(tierKeys) && tierKeys.some((key) => String(key || "").trim())
}

function blobHasToken(blob: string, token: string): boolean {
  const escaped = token.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
  return new RegExp(`(?:^|[^a-z0-9])${escaped}(?:[^a-z0-9]|$)`).test(blob)
}

export function inferInteractionFilterKey(scenario: InteractionKeySource): string {
  const direct = [
    scenario.interaction_filter_key,
    scenario.final_interaction_filter_key,
    scenario.detected_interaction_filter_key,
    scenario.runtime_interaction_filter_key,
  ]
  for (const value of direct) {
    const cleaned = String(value || "").trim().toLowerCase()
    if (cleaned && !looksLikeUrl(cleaned)) return cleaned
  }

  const blob = [
    scenario.scenario_id,
    scenario.scenario_title,
    scenario.tracking_event,
    scenario.category,
    scenario.details,
    scenario.detail,
  ]
    .map((part) => String(part || ""))
    .join(" ")
    .toLowerCase()
    .replace(/-/g, "_")

  for (const token of FILTER_KEY_HINTS) {
    if (blobHasToken(blob, token)) {
      return token === "page_view" ? "page_load" : token
    }
  }
  if (blob.includes("after load") || blob.includes("page view")) return "page_load"
  return ""
}

export function interactionKeyForTierLookup(scenario: InteractionKeySource): string {
  return inferInteractionFilterKey(scenario)
}

export function displayInteractionTypeName(scenario: InteractionKeySource): string {
  const raw = String(scenario.interaction_type || "").trim()
  if (raw && raw !== "—" && !looksLikeUrl(raw)) return raw
  const key = inferInteractionFilterKey(scenario)
  if (key) return humanizeInteractionKey(key)
  const title = String(scenario.scenario_title || "").trim()
  if (title && !looksLikeUrl(title)) return title
  return raw && !looksLikeUrl(raw) ? raw : "—"
}

function lookupAliases(cleaned: string): string[] {
  const keys = [cleaned]
  if (cleaned === "page_view") keys.push("page_load")
  if (cleaned === "page_load") keys.push("page_view")
  return keys
}

export function interactionKeyAliases(interactionKey: string): string[] {
  const cleaned = String(interactionKey || "").trim().toLowerCase()
  if (!cleaned) return []
  return lookupAliases(cleaned)
}

export function readInteractionScopeByTier(
  audit: TierScopeSource
): Record<string, string[]> {
  const byTier = readTechnicalDetails(audit).interaction_scope_by_tier
  if (!byTier || typeof byTier !== "object") return {}
  const out: Record<string, string[]> = {}
  for (const [key, value] of Object.entries(byTier)) {
    out[key] = Array.isArray(value)
      ? value.map((item) => String(item || "").trim()).filter(Boolean)
      : []
  }
  return out
}

/** Move one interaction key into `toTier` and remove it from every other tier list. */
export function moveInteractionKeyBetweenTiers(
  byTier: Record<string, string[]>,
  interactionKey: string,
  toTier: string
): Record<string, string[]> {
  const cleaned = String(interactionKey || "").trim().toLowerCase()
  const destTier = String(toTier || "").trim().toLowerCase()
  if (!cleaned || !destTier) return { ...byTier }
  const aliases = lookupAliases(cleaned)
  const next: Record<string, string[]> = {}
  for (const [tier, keys] of Object.entries(byTier)) {
    next[tier] = (keys || []).filter(
      (key) => !aliases.includes(String(key || "").trim().toLowerCase())
    )
  }
  const dest = next[destTier] ? [...next[destTier]] : []
  const already = dest.some((key) =>
    aliases.includes(String(key || "").trim().toLowerCase())
  )
  if (!already) dest.push(cleaned)
  next[destTier] = dest
  return next
}

/** Highest-priority tier that lists this interaction (T1 > T2 > T3 > NR). */
export function resolveInteractionTierMarker(
  audit: TierScopeSource,
  interactionKey: string
): AuditTierMarker | null {
  if (!isTierBasedAudit(audit)) return null
  const cleaned = String(interactionKey || "").trim().toLowerCase()
  if (!cleaned || looksLikeUrl(cleaned)) return null
  const byTier = readTechnicalDetails(audit).interaction_scope_by_tier
  if (!byTier || typeof byTier !== "object") return null
  const aliases = lookupAliases(cleaned)

  for (const marker of AUDIT_TIER_MARKERS) {
    const keys = byTier[marker.key]
    if (!Array.isArray(keys)) continue
    if (
      keys.some((key) =>
        aliases.includes(String(key || "").trim().toLowerCase())
      )
    ) {
      return marker
    }
  }
  return null
}

export function markerForTierKey(key: string | null | undefined): AuditTierMarker | null {
  const normalized = asTierKey(String(key || ""))
  return normalized ? MARKER_BY_KEY[normalized] : null
}

/** Merge a live catalog mapping when the audit snapshot omitted per-tier keys. */
export function withDisplayTierScope(
  audit: TierScopeSource,
  liveByTier?: Record<string, string[]> | null
): TierScopeSource {
  const technical = readTechnicalDetails(audit)
  const mode = String(technical.interaction_scope_mode || "").trim().toLowerCase()
  if (mode === "default") return audit

  const stored = technical.interaction_scope_by_tier
  const hasStored =
    stored != null && typeof stored === "object" && Object.keys(stored).length > 0
  const byTier = hasStored
    ? stored
    : liveByTier && Object.keys(liveByTier).length > 0
      ? liveByTier
      : null
  if (!byTier) return audit

  return {
    technical_details: {
      ...technical,
      interaction_scope_mode: mode || "tier",
      interaction_scope_by_tier: byTier,
    },
  }
}

export function emptyIssueTierCounts(): IssueTierCounts {
  return { tier_1: 0, tier_2: 0, tier_3: 0 }
}

/** T1/T2/T3 lines to show on Total Issues Found. Empty filter → all three. */
export function visibleIssueTierDisplayKeys(
  selected: readonly AuditTierMarkerKey[] | null | undefined
): IssueTierDisplayKey[] {
  if (!selected || selected.length === 0) return [...ISSUE_TIER_DISPLAY_KEYS]
  return ISSUE_TIER_DISPLAY_KEYS.filter((key) => selected.includes(key))
}

export function isIssueStatus(status: string | null | undefined): boolean {
  return ISSUE_STATUSES.has(String(status ?? "").trim().toUpperCase())
}

export function interactionSourceFromAuditRow(row: {
  interactionFilterKey?: string | null
  interaction_filter_key?: string | null
  scenario_id?: string | null
  scenario_title?: string | null
}): InteractionKeySource {
  return {
    interaction_filter_key: row.interactionFilterKey ?? row.interaction_filter_key,
    scenario_id: row.scenario_id,
    scenario_title: row.scenario_title,
  }
}

export function rowMatchesTierFilters(
  row: {
    interactionFilterKey?: string | null
    interaction_filter_key?: string | null
    scenario_id?: string | null
    scenario_title?: string | null
  },
  selected: readonly AuditTierMarkerKey[] | null | undefined,
  audit: TierScopeSource
): boolean {
  if (!selected || selected.length === 0) return true
  if (!isTierBasedAudit(audit)) return true
  const marker = resolveInteractionTierMarker(
    audit,
    interactionKeyForTierLookup(interactionSourceFromAuditRow(row))
  )
  return Boolean(marker && selected.includes(marker.key))
}

export function countIssueRowsByTier(
  rows: ReadonlyArray<{
    status?: string | null
    interactionFilterKey?: string | null
    interaction_filter_key?: string | null
    scenario_id?: string | null
    scenario_title?: string | null
  }>,
  audit: TierScopeSource
): IssueTierCounts {
  const counts = emptyIssueTierCounts()
  for (const row of rows) {
    if (!isIssueStatus(row.status)) continue
    const marker = resolveInteractionTierMarker(
      audit,
      interactionKeyForTierLookup(interactionSourceFromAuditRow(row))
    )
    if (marker?.key === "tier_1" || marker?.key === "tier_2" || marker?.key === "tier_3") {
      counts[marker.key] += 1
    }
  }
  return counts
}

export function snapshotTierScopeApiFields(input: {
  mode?: string
  tierKeys?: string[]
  byTier?: Record<string, string[]>
}): {
  interaction_scope_mode?: "tier"
  interaction_scope_tier_keys?: string[]
  interaction_scope_by_tier?: Record<string, string[]>
} {
  if (String(input.mode || "").trim().toLowerCase() !== "tier") return {}
  const tierKeys = (input.tierKeys || [])
    .map((key) => String(key || "").trim())
    .filter(Boolean)
  if (tierKeys.length === 0) return {}
  const byTier: Record<string, string[]> = {}
  for (const tier of tierKeys) {
    const keys = input.byTier?.[tier] || []
    byTier[tier] = keys.map((key) => String(key || "").trim()).filter(Boolean)
  }
  return {
    interaction_scope_mode: "tier",
    interaction_scope_tier_keys: tierKeys,
    interaction_scope_by_tier: byTier,
  }
}
