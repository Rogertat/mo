import { asString, firstString } from "@/lib/as-string"
/**
 * Heal possibility subtitles for audit table rows (DL / Tag / Beacon matrix).
 * DL contract is not editable in this version — only wiring recovery is shown.
 */

export type HealConfidence = "full" | "partial" | "none"

export type HealPossibilityResult = {
  label: string | null
  confidence: HealConfidence
}

export type SiteTrackingSignals = {
  tagPresent: boolean
  siteDlPresent: boolean
}

export type RowTrackingSignals = {
  dlPresent: boolean
  tagPresent: boolean
  beaconPresent: boolean
}

/** Two-word heal-possibility pills shown under the Johari issue-type badge. */
export const HEAL_POSSIBILITY_LABELS = {
  healMistracked: "Heal Mistracked",
  healDark: "Heal Dark",
  partialMistracked: "Partial Mistracked",
  partialDark: "Partial Dark",
} as const

const LAUNCH_TAG_SCENARIO_IDS = new Set(["adobe_launch", "aep_alloy_launch"])
const GTM_TAG_SCENARIO_IDS = new Set(["gtm_tag_presence"])
const SITE_DL_SCENARIO_IDS = new Set(["adobe_analytics_js"])
const SITE_BEACON_SCENARIO_IDS = new Set(["adobe_analytics_beacons", "adobe_page_view"])

type UrlGroupIteration = Record<string, unknown>

type UrlGroupLike = {
  allCategories?: Array<{
    iterations?: UrlGroupIteration[]
  }>
}

function normalizeStatus(status: unknown): string {
  return asString(status)
    .trim()
    .toUpperCase()
}

function readObservedContract(iteration: UrlGroupIteration): Record<string, unknown> | null {
  const top = iteration.observed_contract
  if (top && typeof top === "object" && !Array.isArray(top)) {
    return top as Record<string, unknown>
  }
  const meta = iteration.element_metadata
  if (meta && typeof meta === "object" && !Array.isArray(meta)) {
    const nested = (meta as Record<string, unknown>).observed_contract
    if (nested && typeof nested === "object" && !Array.isArray(nested)) {
      return nested as Record<string, unknown>
    }
  }
  return null
}

export function hasDlPushes(observed?: Record<string, unknown> | null): boolean {
  if (!observed) return false
  const pushes = observed.datalayer_pushes
  if (Array.isArray(pushes) && pushes.length > 0) return true
  const events = observed.events
  return Array.isArray(events) && events.length > 0
}

export function hasSsBeacon(observed?: Record<string, unknown> | null): boolean {
  if (!observed) return false
  const beacons = observed.beacons
  if (!Array.isArray(beacons)) return false
  return beacons.some((item) => {
    if (!item || typeof item !== "object") return false
    const row = item as Record<string, unknown>
    const url = asString(row.url)
    if (url.includes("/b/ss/")) return true
    const kind = asString(row.kind)
    return kind === "INTERACTION" || kind === "PAGE_VIEW"
  })
}

function iterationScenarioId(iteration: UrlGroupIteration): string {
  return asString(iteration.scenario_id)
    .trim()
    .toLowerCase()
}

function flattenUrlGroupIterations(urlGroup: UrlGroupLike): UrlGroupIteration[] {
  const rows: UrlGroupIteration[] = []
  for (const cat of urlGroup.allCategories ?? []) {
    for (const iteration of cat.iterations ?? []) {
      if (iteration && typeof iteration === "object") {
        rows.push(iteration)
      }
    }
  }
  return rows
}

function scenarioPassed(iterations: UrlGroupIteration[], scenarioIds: Set<string>): boolean {
  return iterations.some((iteration) => {
    if (!scenarioIds.has(iterationScenarioId(iteration))) return false
    return normalizeStatus(iteration.status) === "PASS"
  })
}

function detailsMentionDataLayerFound(iteration: UrlGroupIteration): boolean {
  const details = firstString(iteration.details, iteration.ui_details)
  return /data layer event found/i.test(details)
}

/** Site-level Adobe Launch / GTM tag presence for a URL group. */
export function extractSiteTrackingSignals(urlGroup: UrlGroupLike): SiteTrackingSignals {
  const iterations = flattenUrlGroupIterations(urlGroup)
  const hasLaunchOrGtmTagRow = iterations.some((iteration) => {
    const id = iterationScenarioId(iteration)
    return LAUNCH_TAG_SCENARIO_IDS.has(id) || GTM_TAG_SCENARIO_IDS.has(id)
  })
  const tagPassed =
    scenarioPassed(iterations, LAUNCH_TAG_SCENARIO_IDS) ||
    scenarioPassed(iterations, GTM_TAG_SCENARIO_IDS)
  // AA beacons prove a container loaded even when adobe_launch was scoped out or mis-matched.
  const beaconProof =
    scenarioPassed(iterations, SITE_BEACON_SCENARIO_IDS) ||
    iterations.some((iteration) => hasSsBeacon(readObservedContract(iteration)))

  // Only treat the embed as missing when a tag scenario explicitly failed.
  // Interaction-only audits filter out adobe_launch — absence must not mean Embed fix.
  const tagPresent = tagPassed || beaconProof || !hasLaunchOrGtmTagRow

  let siteDlPresent = iterations.some((iteration) => {
    if (hasDlPushes(readObservedContract(iteration))) return true
    return detailsMentionDataLayerFound(iteration)
  })

  if (!siteDlPresent) {
    siteDlPresent =
      scenarioPassed(iterations, SITE_DL_SCENARIO_IDS) ||
      scenarioPassed(iterations, SITE_BEACON_SCENARIO_IDS)
  }

  return { tagPresent, siteDlPresent }
}

export function resolveRowTrackingSignals(
  observedContract: Record<string, unknown> | null | undefined,
  siteSignals: SiteTrackingSignals
): RowTrackingSignals {
  const interactionDl = hasDlPushes(observedContract)
  const beaconPresent = hasSsBeacon(observedContract)
  return {
    dlPresent: interactionDl || siteSignals.siteDlPresent,
    tagPresent: siteSignals.tagPresent,
    beaconPresent,
  }
}

function labelForMissingTracking(signals: RowTrackingSignals): HealPossibilityResult {
  if (signals.dlPresent && signals.tagPresent && !signals.beaconPresent) {
    return { label: HEAL_POSSIBILITY_LABELS.healMistracked, confidence: "full" }
  }
  if (!signals.tagPresent) {
    if (signals.dlPresent) {
      return { label: HEAL_POSSIBILITY_LABELS.healDark, confidence: "full" }
    }
    return { label: HEAL_POSSIBILITY_LABELS.partialDark, confidence: "partial" }
  }
  return { label: HEAL_POSSIBILITY_LABELS.partialMistracked, confidence: "partial" }
}

function labelForMissingDatalayer(signals: RowTrackingSignals): HealPossibilityResult {
  if (signals.tagPresent) {
    return { label: HEAL_POSSIBILITY_LABELS.partialMistracked, confidence: "partial" }
  }
  return { label: HEAL_POSSIBILITY_LABELS.partialDark, confidence: "partial" }
}

/**
 * Resolve heal-possibility subtitle shown under the Johari issue-type badge.
 * Returns null for healthy / non-healable rows (no second pill).
 */
export function resolveHealPossibilityLabel(input: {
  status?: string
  gap_code?: string | null
  observed_contract?: Record<string, unknown> | null
  siteSignals: SiteTrackingSignals
}): HealPossibilityResult {
  const status = normalizeStatus(input.status)
  const gapCode = asString(input.gap_code)
    .trim()
    .toLowerCase()

  if (status === "PASS" || status === "INFO") {
    return { label: null, confidence: "none" }
  }

  if (
    gapCode === "no_blueprint" ||
    gapCode === "unclassified_element" ||
    gapCode === "interaction_not_on_page"
  ) {
    return { label: null, confidence: "none" }
  }

  const signals = resolveRowTrackingSignals(input.observed_contract, input.siteSignals)

  if (gapCode === "missing_tracking") {
    return labelForMissingTracking(signals)
  }

  if (gapCode === "missing_datalayer") {
    return labelForMissingDatalayer(signals)
  }

  if (!gapCode) {
    if (status === "WARN") {
      return { label: HEAL_POSSIBILITY_LABELS.partialMistracked, confidence: "partial" }
    }
    if (status === "FAIL" || status === "ORPHAN") {
      return { label: HEAL_POSSIBILITY_LABELS.partialDark, confidence: "partial" }
    }
    return { label: null, confidence: "none" }
  }

  return { label: null, confidence: "none" }
}
