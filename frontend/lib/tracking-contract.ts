/**
 * Shared prescriptive tracking contract helpers for heal + technical fix.
 */

import { API_CONFIG } from "@/lib/api-config"
import { extractGoalMetricsFromProject } from "@/lib/define-goals-contract"
import { formatTechnicalFixWithDeploymentGuidance } from "@/lib/audit-interaction-utils"
import type { HealScenarioRow } from "@/lib/audit-heal-scenario-registry"
import { getLaunchInfrastructureScenarioIds } from "@/lib/heal-interaction-config"
import type { GoalMetricSpec } from "@/lib/audit-interaction-utils"

export type TrackingContract = {
  discovery_id?: string | null
  interaction_filter_key: string
  platform?: string
  expected_datalayer_push?: Record<string, unknown>
  datalayer_event_name: string
  datalayer_root?: string
  event_trigger_type?: string
  beacon_type?: string | null
  dimension_mappings?: Array<{ name?: string; data_layer_path?: string }>
  required_field_paths?: string[]
  scenario_id?: string | null
  coarse_interaction?: string | null
  issue_types?: string[]
}

export type HealRowWithContract = HealScenarioRow & {
  expected_contract?: TrackingContract | Record<string, unknown> | null
  prescriptive_mode?: boolean
}

export type AuditDeployPlatform = "gtm" | "adobe_launch" | "aep_websdk"

/** Resolve deploy platform from audit type and/or prescriptive contract.platform. */
export function resolveAuditDeployPlatform(
  auditType: string,
  contract?: TrackingContract | null
): AuditDeployPlatform {
  const fromContract = String(contract?.platform || "").trim().toLowerCase()
  if (fromContract === "gtm") return "gtm"
  if (fromContract === "aep_websdk" || fromContract === "aep") return "aep_websdk"
  if (fromContract === "adobe_launch" || fromContract === "launch") return "adobe_launch"

  const normalized = String(auditType || "")
    .trim()
    .toLowerCase()
    .replace(/^adobe_/, "")
  if (normalized === "gtm") return "gtm"
  if (normalized === "aep_websdk" || normalized === "aep") return "aep_websdk"
  return "adobe_launch"
}

function normalizeDeployPlatform(platformOrIsGtm: AuditDeployPlatform | boolean): AuditDeployPlatform {
  if (typeof platformOrIsGtm === "boolean") {
    return platformOrIsGtm ? "gtm" : "adobe_launch"
  }
  return platformOrIsGtm
}

function setNestedXdmField(
  target: Record<string, unknown>,
  pathParts: string[],
  value: unknown
): void {
  let current: Record<string, unknown> = target
  for (let i = 0; i < pathParts.length - 1; i++) {
    const key = pathParts[i]
    const next = current[key]
    if (!next || typeof next !== "object" || Array.isArray(next)) {
      current[key] = {}
    }
    current = current[key] as Record<string, unknown>
  }
  current[pathParts[pathParts.length - 1]] = value
}

/** Convert blueprint expected_datalayer_push to AEP Web SDK XDM (eventType + nested paths). */
export function contractPushToAepXdm(contract: TrackingContract): Record<string, unknown> {
  const push =
    contract.expected_datalayer_push &&
    typeof contract.expected_datalayer_push === "object" &&
    !Array.isArray(contract.expected_datalayer_push)
      ? { ...contract.expected_datalayer_push }
      : {}
  const eventType = String(contract.datalayer_event_name || push.event || "").trim()
  const root = String(contract.datalayer_root || "").trim()
  const xdm: Record<string, unknown> = {}
  if (eventType) {
    xdm.eventType = eventType
  }

  if (root) {
    const rootValue = push[root]
    if (rootValue !== undefined) {
      if (root.includes(".")) {
        setNestedXdmField(xdm, root.split("."), rootValue)
      } else {
        xdm[root] = rootValue
      }
    }
  }

  for (const [key, value] of Object.entries(push)) {
    if (key === "event" || key === root) continue
    if (!root) {
      xdm[key] = value
    }
  }

  return xdm
}

export function readExpectedContract(
  row: HealRowWithContract | Record<string, unknown>
): TrackingContract | null {
  const record = row as Record<string, unknown>
  let raw = record.expected_contract
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    const meta = record.element_metadata
    if (meta && typeof meta === "object" && !Array.isArray(meta)) {
      raw = (meta as Record<string, unknown>).expected_contract
    }
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return null
  }
  const contract = raw as TrackingContract
  const key = String(contract.interaction_filter_key || "").trim()
  const eventName = String(contract.datalayer_event_name || "").trim()
  if (!key || !eventName) {
    return null
  }
  return contract
}

export function extractContractsFromHealRows(
  rows: HealRowWithContract[]
): TrackingContract[] {
  const contracts: TrackingContract[] = []
  const seen = new Set<string>()
  for (const row of rows) {
    const contract = readExpectedContract(row)
    if (!contract) continue
    const dedupeKey = [
      contract.interaction_filter_key,
      contract.datalayer_event_name,
      ...(contract.required_field_paths || []),
    ].join("|")
    if (seen.has(dedupeKey)) continue
    seen.add(dedupeKey)
    contracts.push(contract)
  }
  return contracts
}

export function contractToSnippet(
  contract: TrackingContract,
  platformOrIsGtm: AuditDeployPlatform | boolean
): string {
  const platform = normalizeDeployPlatform(platformOrIsGtm)
  if (platform === "aep_websdk") {
    const xdm = contractPushToAepXdm(contract)
    const jsonString = JSON.stringify({ xdm }, null, 2)
    return `alloy("sendEvent", ${jsonString});`
  }

  const pushFn = platform === "gtm" ? "dataLayer.push" : "adobeDataLayer.push"
  const payload =
    contract.expected_datalayer_push &&
    typeof contract.expected_datalayer_push === "object" &&
    Object.keys(contract.expected_datalayer_push).length > 0
      ? contract.expected_datalayer_push
      : { event: contract.datalayer_event_name }
  const jsonString = JSON.stringify(payload, null, 2)
  return `${pushFn}(${jsonString});`
}

export function contractToTechnicalFix(
  contract: TrackingContract,
  platformOrIsGtm: AuditDeployPlatform | boolean
): string {
  const platform = normalizeDeployPlatform(platformOrIsGtm)
  return formatTechnicalFixWithDeploymentGuidance(
    contractToSnippet(contract, platform),
    platform
  )
}

/** Click subtype keys aligned with tracking blueprint seeds. */
const CLICK_FILTER_KEYS = new Set([
  "cta",
  "text_link",
  "logo_home",
  "click_phone",
  "click_whatsapp",
  "click_to_top",
  "hero_banner",
  "popup",
  "dropdown",
  "location",
])

const LAUNCH_CLICK_CATEGORY: Record<string, string> = {
  cta: "Internal Campaign",
  text_link: "Text Link",
  logo_home: "Logo / Home",
  click_phone: "Phone Click",
  click_whatsapp: "WhatsApp Click",
  click_to_top: "Back to Top",
  hero_banner: "Hero Banner",
  popup: "Pop-up",
  dropdown: "Dropdown",
  location: "Location",
}

function detectFormEventName(scenarioId: string | undefined, isGtm: boolean): string {
  const id = String(scenarioId || "").toLowerCase()
  if (id.includes("submit")) {
    return isGtm ? "form_submit" : "formSubmit"
  }
  return isGtm ? "form_start" : "formStart"
}

/**
 * Blueprint-aligned data layer object for a known interaction_filter_key.
 * Used when expected_contract is absent but the row has a resolved filter key.
 */
export function buildFallbackDataLayerFromFilterKey(
  filterKey: string,
  isGtm: boolean,
  options: {
    label: string
    href: string
    scenarioId?: string
    pageUrl?: string
  }
): Record<string, unknown> | null {
  const key = String(filterKey || "").trim()
  if (!key) return null
  const label = options.label
  const href = options.href

  if (CLICK_FILTER_KEYS.has(key)) {
    if (isGtm) {
      return { event: "cta_click", link_text: label, link_url: href }
    }
    return {
      event: "internalcampaignClick",
      internalCampaign: {
        category: LAUNCH_CLICK_CATEGORY[key] || "<Internal Campaign Category>",
        title: label,
        ctatext: label,
        slot: "<Internal Campaign Slot>",
      },
    }
  }

  switch (key) {
    case "form": {
      const formEvent = detectFormEventName(options.scenarioId, isGtm)
      if (isGtm) {
        return { event: formEvent, form_id: "<Form Name>", form_name: "<Form Name>" }
      }
      return {
        event: formEvent,
        form: { name: "<Form Name>", category: "<Form Category>" },
      }
    }
    case "scroll":
      if (isGtm) {
        return { event: "scroll", percent_scrolled: "<Scroll Percent>" }
      }
      return { event: "scrollDepth", scroll: { percent: "<Scroll Percent>" } }
    case "search":
      if (isGtm) {
        return { event: "search", search_term: "<Search Keyword>" }
      }
      return { event: "search", search: { keyword: "<Search Keyword>" } }
    case "hover":
      if (isGtm) {
        return { event: "hover", link_text: label, link_url: href }
      }
      return {
        event: "hover",
        internalCampaign: { title: label, ctatext: label },
      }
    case "page_load": {
      const sid = String(options.scenarioId || "").toLowerCase()
      const isErrorPage =
        sid.includes("404") || sid.includes("page404") || sid.includes("soft_404")
      if (isGtm) {
        if (isErrorPage) {
          return {
            event: "page_view",
            page_location: options.pageUrl || "<Error Page URL>",
            page_type: "error",
          }
        }
        return {
          event: "page_view",
          page_location: options.pageUrl || "<Page URL>",
          page_title: "<Page Title>",
        }
      }
      if (isErrorPage) {
        return {
          event: "pageLoad",
          page: { pageName: "<Error Page Name>", pageType: "errorPage" },
        }
      }
      return {
        event: "pageLoad",
        page: { pageName: "<Page Name>", pageType: "<Page Type>" },
      }
    }
    default:
      return null
  }
}

export async function generateBlueprintGoalsFromContracts(
  contracts: TrackingContract[]
): Promise<{
  metrics: GoalMetricSpec[]
  goals: unknown[]
  metricCount: number
}> {
  if (contracts.length === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const response = await fetch(`${API_CONFIG.BASE_URL}/api/tracking/goals/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ contracts, dedupe: true }),
  })

  if (!response.ok) {
    const detail = await response.text().catch(() => "")
    throw new Error(
      detail || `Goal generation failed (${response.status})`
    )
  }

  const payload = (await response.json()) as {
    goals?: unknown[]
    metric_count?: number
  }
  const goals = Array.isArray(payload.goals) ? payload.goals : []
  const metrics = extractGoalMetricsFromProject({ goals })
  return {
    metrics,
    goals,
    metricCount: Number(payload.metric_count ?? metrics.length),
  }
}

/** Build pageload Define Goals from the tracking blueprint for Launch infrastructure heals. */
export async function generateInfrastructureBlueprintGoalsForHeal(
  scenarioIds: string[],
  platform: "adobe_launch" | "gtm" = "adobe_launch"
): Promise<{
  metrics: GoalMetricSpec[]
  goals: unknown[]
  metricCount: number
}> {
  const infrastructure = getLaunchInfrastructureScenarioIds()
  const hasInfrastructure = scenarioIds.some((scenarioId) =>
    infrastructure.has(String(scenarioId || "").trim().toLowerCase())
  )
  if (!hasInfrastructure) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const previewResponse = await fetch(
    `${API_CONFIG.BASE_URL}/api/tracking/contracts/preview`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        interaction_filter_key: "page_load",
        platform: platform === "gtm" ? "gtm" : "adobe_launch",
        element: {},
      }),
    }
  )

  if (!previewResponse.ok) {
    const detail = await previewResponse.text().catch(() => "")
    throw new Error(
      detail || `Infrastructure blueprint preview failed (${previewResponse.status})`
    )
  }

  const previewPayload = (await previewResponse.json()) as {
    contract?: TrackingContract
  }
  const contract = previewPayload.contract
  if (!contract?.datalayer_event_name) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  return generateBlueprintGoalsFromContracts([contract])
}

export function healRowsHavePrescriptiveContracts(rows: HealRowWithContract[]): boolean {
  return extractContractsFromHealRows(rows).length > 0
}
