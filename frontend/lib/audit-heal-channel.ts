/**
 * Classify whether a failed audit row is fixed via Adobe Launch deploy,
 * CMS / site data-layer work, or missing embed container script.
 */

import { healSelectionRequiresSiteDataLayerPush } from "@/lib/audit-heal-scenario-registry"
import {
  hasDlPushes,
  hasSsBeacon,
  type SiteTrackingSignals,
} from "@/lib/audit-heal-possibility"

/**
 * Hardcoded UI flag for classify labels (CMS fix / Embed fix / Launch heal).
 * true  → labels visible in audit results UI + filters
 * false → labels hidden
 */
export const ENV_CLASSIFY_LABEL = false

export type HealFixChannel = "launch" | "cms" | "embed" | "both"

export const HEAL_CHANNEL_LABELS: Record<HealFixChannel, string> = {
  launch: "Launch heal",
  cms: "CMS fix",
  embed: "Embed fix",
  both: "CMS + Launch",
}

function readObservedContract(
  row: Record<string, unknown>
): Record<string, unknown> | null {
  const top = row.observed_contract
  if (top && typeof top === "object" && !Array.isArray(top)) {
    return top as Record<string, unknown>
  }
  const meta = row.element_metadata
  if (meta && typeof meta === "object" && !Array.isArray(meta)) {
    const nested = (meta as Record<string, unknown>).observed_contract
    if (nested && typeof nested === "object" && !Array.isArray(nested)) {
      return nested as Record<string, unknown>
    }
  }
  return null
}

export function classifyRowHealChannel(
  row: {
    scenario_id?: string
    gap_code?: string | null
    observed_contract?: Record<string, unknown> | null
    element_metadata?: Record<string, unknown> | null
    status?: string
  },
  siteSignals: SiteTrackingSignals
): HealFixChannel {
  const scenarioId = String(row.scenario_id || "").trim()
  const requiresSiteDl = healSelectionRequiresSiteDataLayerPush(
    [{ scenario_id: scenarioId, category: "" }],
    scenarioId ? [scenarioId] : []
  )

  const observed = readObservedContract(row as Record<string, unknown>)
  const rowDl = hasDlPushes(observed)
  const siteDl = rowDl || siteSignals.siteDlPresent
  const tagPresent = siteSignals.tagPresent
  const beaconPresent = hasSsBeacon(observed)

  const gapCode = String(row.gap_code || "")
    .trim()
    .toLowerCase()

  // Launch/GTM container script not on the page → Embed fix.
  if (!tagPresent) {
    return "embed"
  }

  if (gapCode === "missing_datalayer" || (requiresSiteDl && !siteDl)) {
    return "cms"
  }

  if (gapCode === "missing_tracking" && siteDl && !beaconPresent) {
    return "launch"
  }

  if (requiresSiteDl && siteDl && !beaconPresent) {
    return "launch"
  }

  if (requiresSiteDl && !siteDl) {
    return "cms"
  }

  return "launch"
}

export function healChannelLabel(channel: HealFixChannel): string {
  return HEAL_CHANNEL_LABELS[channel]
}

/** UI-facing label; null when ENV_CLASSIFY_LABEL is false. */
export function resolveVisibleHealChannelLabel(
  channel: HealFixChannel | null | undefined
): string | null {
  if (!ENV_CLASSIFY_LABEL || !channel) return null
  return healChannelLabel(channel)
}
