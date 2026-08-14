/**
 * Shared prescriptive tracking contract helpers for heal + technical fix.
 */

import { API_CONFIG, joinApiPath } from "@/lib/api-config"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import { resolveInteractionFilterKeySync } from "@/lib/audit-interaction-filter-taxonomy"
import { asString, firstString } from "@/lib/as-string"
import {
  findMatchingGoalMetricForHeal,
  isFormTrackingScenarioId,
  type HealScenarioRow,
} from "@/lib/audit-heal-scenario-registry"
import { extractGoalMetricsFromProject, listHealReadyGoalMetrics } from "@/lib/define-goals-contract"
import { formatTechnicalFixWithDeploymentGuidance } from "@/lib/audit-interaction-utils"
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

function platformFromToken(raw: string): AuditDeployPlatform | null {
  const normalized = asString(raw)
    .trim()
    .toLowerCase()
    .replace(/^adobe_/, "")
  if (!normalized) return null
  if (normalized === "gtm") return "gtm"
  if (normalized === "aep_websdk" || normalized === "aep" || normalized === "websdk") {
    return "aep_websdk"
  }
  if (normalized === "launch" || normalized === "adobe_launch" || normalized === "adobe") {
    return "adobe_launch"
  }
  return null
}

/** Resolve deploy platform from audit type first, then prescriptive contract.platform. */
export function resolveAuditDeployPlatform(
  auditType: string,
  contract?: TrackingContract | null
): AuditDeployPlatform {
  const fromAuditType = platformFromToken(auditType)
  if (fromAuditType) return fromAuditType

  const fromContract = platformFromToken(asString(contract?.platform))
  if (fromContract) return fromContract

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
  const eventType = firstString(contract.datalayer_event_name, push.event)
  const root = asString(contract.datalayer_root)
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
  const key = asString(contract.interaction_filter_key)
  const eventName = asString(contract.datalayer_event_name)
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
      ...(contract.required_field_paths ?? []),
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
  "button_click",
  "text_link",
  "logo_home",
  "click_phone",
  "click_whatsapp",
  "click_to_top",
  "card_click",
  "image_click",
  "hero_banner",
  "popup",
  "dropdown",
  "location",
])

/** GTM auth inject keys — click on submit/toggle, not form_start focus. */
export const GTM_AUTH_FILTER_KEYS = new Set([
  "login",
  "signup",
  "password_toggle",
  "otp_verification",
  "forgot_password",
  "social_login",
])

/** GTM / Launch input field inject keys — change listener (name/id only, never value). */
export const GTM_INPUT_FILTER_KEYS = new Set([
  "text_input",
  "checkbox_selection",
  "radio_button_selection",
  "date_picker",
  "file_upload",
  "otp_input",
])

const LAUNCH_CLICK_CATEGORY: Record<string, string> = {
  button_click: "Internal Campaign",
  text_link: "Text Link",
  logo_home: "Logo / Home",
  click_phone: "Phone Click",
  click_whatsapp: "WhatsApp Click",
  click_to_top: "Back to Top",
  card_click: "Card Click",
  image_click: "Image Click",
  hero_banner: "Hero Banner",
  popup: "Pop-up",
  dropdown: "Dropdown",
  location: "Location",
}

function detectFormEventName(scenarioId: string | undefined, isGtm: boolean): string {
  const id = asString(scenarioId).toLowerCase()
  if (isGtm) {
    if (id.includes("validation")) return "formValidationError"
    if (id.includes("complete")) return "formComplete"
    if (id.includes("load")) return "formLoad"
    if (id.includes("submit")) return "formSubmitted"
    return "formStart"
  }
  if (id.includes("submit")) {
    return "formSubmit"
  }
  return "formStart"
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
  const key = asString(filterKey)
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
        category: LAUNCH_CLICK_CATEGORY[key] ?? "<Internal Campaign Category>",
        title: label,
        ctatext: label,
        slot: "<Internal Campaign Slot>",
      },
    }
  }

  if (GTM_AUTH_FILTER_KEYS.has(key)) {
    if (isGtm) {
      return {
        event: key,
        form_id: "<Form Name>",
        form_name: "<Form Name>",
        link_text: label,
        link_url: href,
      }
    }
    // Launch / Adobe: Core Click inject uses clickInteraction + Authentication category.
    return {
      event: "clickInteraction",
      clickInteraction: {
        label,
        category: "Authentication",
        subtype: "Authentication",
      },
    }
  }

  if (GTM_INPUT_FILTER_KEYS.has(key)) {
    if (isGtm) {
      return {
        event: key,
        form_id: "<Field Name>",
        form_name: "<Field Name>",
        field_name: "<Field Name>",
      }
    }
    return {
      event: "fieldChange",
      form: { name: "<Field Name>", category: "Input" },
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
      const sid = asString(options.scenarioId).toLowerCase()
      const isErrorPage =
        sid.includes("404") || sid.includes("page404") || sid.includes("soft_404")
      if (isGtm) {
        if (isErrorPage) {
          return {
            event: "page_view",
            page_location: options.pageUrl ?? "<Error Page URL>",
            page_type: "error",
          }
        }
        return {
          event: "page_view",
          page_location: options.pageUrl ?? "<Page URL>",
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

  const response = await fetch(joinApiPath(API_CONFIG.BASE_URL, "/tracking/goals/generate"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ contracts, dedupe: true }),
  })

  if (!response.ok) {
    const detail = await response.text().catch(() => "")
    throw new Error(
      detail ?? `Goal generation failed (${response.status})`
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
    infrastructure.has(asString(scenarioId).toLowerCase())
  )
  if (!hasInfrastructure) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const previewResponse = await fetch(
    joinApiPath(API_CONFIG.BASE_URL, "/tracking/contracts/preview"),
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
      detail ?? `Infrastructure blueprint preview failed (${previewResponse.status})`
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

export const ERROR_PAGE_HEAL_SCENARIO_IDS = new Set([
  "page404_error_tagging",
  "gtm_error_detection",
])

export function healSelectionIncludesErrorPage(scenarioIds: string[]): boolean {
  return scenarioIds.some((scenarioId) =>
    ERROR_PAGE_HEAL_SCENARIO_IDS.has(asString(scenarioId).toLowerCase())
  )
}

/** Build error-page pageload Define Goals when industry templates omit a 404 KPI. */
export async function generateErrorPageBlueprintGoalsForHeal(
  scenarioIds: string[],
  platform: "adobe_launch" | "gtm" = "adobe_launch"
): Promise<{
  metrics: GoalMetricSpec[]
  goals: unknown[]
  metricCount: number
}> {
  if (!healSelectionIncludesErrorPage(scenarioIds)) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const isGtm = platform === "gtm"
  const previewResponse = await fetch(
    joinApiPath(API_CONFIG.BASE_URL, "/tracking/contracts/preview"),
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        interaction_filter_key: "page_load",
        platform: isGtm ? "gtm" : "adobe_launch",
        element: {},
      }),
    }
  )

  if (!previewResponse.ok) {
    const detail = await previewResponse.text().catch(() => "")
    throw new Error(detail ?? `Error page blueprint preview failed (${previewResponse.status})`)
  }

  const previewPayload = (await previewResponse.json()) as {
    contract?: TrackingContract
  }
  const contract = previewPayload.contract
  if (!contract?.datalayer_event_name) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const errorPush = buildFallbackDataLayerFromFilterKey("page_load", isGtm, {
    label: "",
    href: "",
    scenarioId: "page404_error_tagging",
  })

  const errorContract: TrackingContract = {
    ...contract,
    scenario_id: "page404_error_tagging",
    issue_types: ["Error page"],
    coarse_interaction: "Page Load",
    expected_datalayer_push:
      errorPush && typeof errorPush === "object" && !Array.isArray(errorPush)
        ? errorPush
        : contract.expected_datalayer_push,
  }

  return generateBlueprintGoalsFromContracts([errorContract])
}

/** Scenario id → tracking blueprint interaction_filter_key (extended catalog + defaults). */
const SCENARIO_BLUEPRINT_FILTER_KEY: Readonly<Record<string, string>> = {
  adobe_page_view: "page_load",
  adobe_analytics_beacons: "page_load",
  adobe_analytics_js: "page_load",
  rsid_detection: "page_load",
  pagename_detection: "page_load",
  page404_error_tagging: "page_load",
  ga4_page_view_coverage: "page_load",
  ga4_duplicate_events: "page_load",
  button_click_tracking: "button_click",
  button_tracking_summary: "button_click",
  click_to_phone_tracking: "click_phone",
  click_to_whatsapp_tracking: "click_whatsapp",
  click_to_top_tracking: "click_to_top",
  login_tracking: "login",
  signup_tracking: "signup",
  password_toggle_tracking: "password_toggle", // NOSONAR - interaction filter key, not a credential
  otp_verification_tracking: "otp_verification",
  forgot_password_tracking: "forgot_password", // NOSONAR - interaction filter key, not a credential
  social_login_tracking: "social_login",
  text_input_tracking: "text_input",
  checkbox_selection_tracking: "checkbox_selection",
  radio_button_selection_tracking: "radio_button_selection",
  date_picker_tracking: "date_picker",
  file_upload_tracking: "file_upload",
  otp_input_tracking: "otp_input",
  input_tracking: "text_input",
  dropdown_menu_tracking: "dropdown",
  image_click_tracking: "image_click",
  menu_navigation_tracking: "menu_navigation",
  hover_interaction_tracking: "hover",
  hover_animation_tracking: "hover_animation",
  hover_dropdown_tracking: "hover_dropdown",
  hover_tooltip_tracking: "hover_tooltip",
  hover_zoom_tracking: "hover_zoom",
  scroll_depth_tracking: "scroll",
  horizontal_scroll_tracking: "horizontal_scroll",
  infinite_scroll_tracking: "infinite_scroll",
  parallax_scroll_tracking: "parallax_scroll",
  scroll_reveal_animation_tracking: "scroll_reveal_animation",
  internal_search_tracking: "search",
}

function inferSyntheticEventTriggerType(filterKey: string): string {
  const key = asString(filterKey).toLowerCase()
  if (key === "page_load") return "pageload"
  if (key.includes("scroll")) return "scroll"
  if (GTM_AUTH_FILTER_KEYS.has(key) || CLICK_FILTER_KEYS.has(key)) return "click"
  if (GTM_INPUT_FILTER_KEYS.has(key)) return "change"
  if (key === "form") return "focus"
  if (key.includes("hover")) return "mouseover"
  if (key === "search") return "submit"
  return "click"
}

function rowContextForSyntheticContract(row?: HealScenarioRow): {
  label: string
  href: string
  scenarioId?: string
  pageUrl?: string
} {
  const elementContext =
    row?.element_context && typeof row.element_context === "object" && !Array.isArray(row.element_context)
      ? row.element_context
      : {}
  const label = firstString(elementContext.link_text, row?.scenario_title) || "<Label>"
  const href = firstString(elementContext.href, row?.source_url) || "<URL>"
  return {
    label,
    href,
    scenarioId: row?.scenario_id,
    pageUrl: row?.source_url,
  }
}

/** Client-side tracking contract when blueprint preview API is unavailable or stale. */
export function buildSyntheticTrackingContractFromFilterKey(
  filterKey: string,
  platform: "adobe_launch" | "gtm",
  row?: HealScenarioRow
): TrackingContract | null {
  const key = asString(filterKey)
  if (!key) return null
  const isGtm = platform === "gtm"
  const push = buildFallbackDataLayerFromFilterKey(key, isGtm, rowContextForSyntheticContract(row))
  if (!push) return null
  const eventName = asString(push.event)
  if (!eventName) return null

  const paths = Object.keys(push).filter((path) => path !== "event")
  return {
    interaction_filter_key: key,
    platform: isGtm ? "gtm" : "adobe_launch",
    datalayer_event_name: eventName,
    event_trigger_type: inferSyntheticEventTriggerType(key),
    expected_datalayer_push: push,
    required_field_paths: paths,
    dimension_mappings: paths.map((path) => ({
      name: path,
      data_layer_path: path,
    })),
    scenario_id: row?.scenario_id ?? null,
  }
}

export function resolveBlueprintFilterKeyForRow(row: HealScenarioRow): string | null {
  const fromRow = asString(row.interaction_filter_key)
  if (fromRow) return fromRow

  const scenarioId = asString(row.scenario_id).toLowerCase()
  if (!scenarioId) return null
  if (getLaunchInfrastructureScenarioIds().has(scenarioId)) return "page_load"
  if (ERROR_PAGE_HEAL_SCENARIO_IDS.has(scenarioId)) return "page_load"

  const fromRegistry = resolveInteractionFilterKeySync(
    scenarioId,
    row.element_metadata as Record<string, unknown> | undefined
  )
  if (fromRegistry) return fromRegistry

  if (SCENARIO_BLUEPRINT_FILTER_KEY[scenarioId]) {
    return SCENARIO_BLUEPRINT_FILTER_KEY[scenarioId]
  }
  if (isFormTrackingScenarioId(scenarioId)) return "form"
  if (scenarioId.includes("hover")) return "hover"
  if (scenarioId.includes("scroll")) return "scroll"

  return null
}

async function previewBlueprintContract(
  interactionFilterKey: string,
  platform: "adobe_launch" | "gtm"
): Promise<TrackingContract | null> {
  const previewResponse = await fetch(
    joinApiPath(API_CONFIG.BASE_URL, "/tracking/contracts/preview"),
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        interaction_filter_key: interactionFilterKey,
        platform: platform === "gtm" ? "gtm" : "adobe_launch",
        element: {},
      }),
    }
  )
  if (!previewResponse.ok) return null
  const previewPayload = (await previewResponse.json()) as { contract?: TrackingContract }
  const contract = previewPayload.contract
  if (!contract?.datalayer_event_name) return null
  return contract
}

/** Generate blueprint Define Goals for heal rows not covered by industry or saved metrics. */
export async function generateBlueprintGoalsForUncoveredHealRows(
  healRows: HealScenarioRow[],
  existingMetrics: GoalMetricSpec[],
  platform: "adobe_launch" | "gtm" = "adobe_launch"
): Promise<{
  metrics: GoalMetricSpec[]
  goals: unknown[]
  metricCount: number
}> {
  if (healRows.length === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  await ensureAuditInteractionFiltersLoaded()
  const readyExisting = listHealReadyGoalMetrics(existingMetrics)
  const uncoveredRows = healRows.filter(
    (row) => findMatchingGoalMetricForHeal(readyExisting, row) === null
  )
  if (uncoveredRows.length === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const filterKeys = new Set<string>()
  for (const row of uncoveredRows) {
    const filterKey = resolveBlueprintFilterKeyForRow(row)
    if (filterKey) filterKeys.add(filterKey)
  }
  if (filterKeys.size === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const contracts: TrackingContract[] = []
  for (const filterKey of filterKeys) {
    try {
      const contract = await previewBlueprintContract(filterKey, platform)
      if (contract) {
        contracts.push(contract)
        continue
      }
    } catch {
      // best-effort per interaction subtype
    }
    const synthetic = buildSyntheticTrackingContractFromFilterKey(
      filterKey,
      platform,
      uncoveredRows.find((row) => resolveBlueprintFilterKeyForRow(row) === filterKey)
    )
    if (synthetic) contracts.push(synthetic)
  }

  if (contracts.length === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  return generateBlueprintGoalsFromContracts(contracts)
}

/** Generate Define Goals from filter keys without requiring blueprint preview API. */
export async function generateBlueprintGoalsFromSyntheticFilterKeys(
  healRows: HealScenarioRow[],
  platform: "adobe_launch" | "gtm" = "adobe_launch"
): Promise<{
  metrics: GoalMetricSpec[]
  goals: unknown[]
  metricCount: number
}> {
  if (healRows.length === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  await ensureAuditInteractionFiltersLoaded()
  const filterKeys = new Set<string>()
  for (const row of healRows) {
    const filterKey = resolveBlueprintFilterKeyForRow(row)
    if (filterKey) filterKeys.add(filterKey)
  }
  if (filterKeys.size === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const contracts: TrackingContract[] = []
  for (const filterKey of filterKeys) {
    const row = healRows.find((candidate) => resolveBlueprintFilterKeyForRow(candidate) === filterKey)
    const contract = buildSyntheticTrackingContractFromFilterKey(filterKey, platform, row)
    if (contract) contracts.push(contract)
  }
  if (contracts.length === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }
  return generateBlueprintGoalsFromContracts(contracts)
}

/** Attach expected_contract from filter keys when audit rows lack prescriptive contracts. */
export function enrichHealRowsWithExpectedContracts(
  rows: HealRowWithContract[],
  platform: "adobe_launch" | "gtm"
): HealRowWithContract[] {
  return rows.map((row) => {
    if (readExpectedContract(row)) return row
    const filterKey = resolveBlueprintFilterKeyForRow(row)
    if (!filterKey) return row
    const contract = buildSyntheticTrackingContractFromFilterKey(filterKey, platform, row)
    if (!contract) return row
    return {
      ...row,
      interaction_filter_key: firstString(row.interaction_filter_key, filterKey),
      expected_contract: contract,
    }
  })
}

export function healRowsHaveDeployableFilterKeys(rows: HealScenarioRow[]): boolean {
  for (const row of rows) {
    if (readExpectedContract(row)) return true
    if (resolveBlueprintFilterKeyForRow(row)) return true
  }
  return false
}

export function healRowsHavePrescriptiveContracts(rows: HealRowWithContract[]): boolean {
  return extractContractsFromHealRows(rows).length > 0
}

function readObservedContract(
  row: HealRowWithContract
): Record<string, unknown> | null {
  const record = row as Record<string, unknown>
  let raw = record.observed_contract
  if ((!raw || typeof raw !== "object" || Array.isArray(raw)) && record.element_metadata) {
    const meta = record.element_metadata
    if (meta && typeof meta === "object" && !Array.isArray(meta)) {
      raw = (meta as Record<string, unknown>).observed_contract
    }
  }
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
    return null
  }
  return raw as Record<string, unknown>
}

/** Rows that should use observed DL inference (no prescriptive expected contract). */
export function healRowsNeedingObservedGoals(rows: HealRowWithContract[]): HealRowWithContract[] {
  return rows.filter((row) => readExpectedContract(row) === null)
}

/** True when heal rows carry non-empty observed adobeDataLayer pushes. */
export function healRowsHaveObservedDataLayerPushes(rows: HealRowWithContract[]): boolean {
  for (const row of rows) {
    const observed = readObservedContract(row)
    const pushes = observed?.datalayer_pushes
    if (Array.isArray(pushes) && pushes.length > 0) {
      return true
    }
  }
  return false
}

export async function generateObservedGoalsFromHealRows(
  rows: HealRowWithContract[],
  options?: { preferObservedOverExpected?: boolean }
): Promise<{
  metrics: GoalMetricSpec[]
  goals: unknown[]
  metricCount: number
}> {
  if (rows.length === 0) {
    return { metrics: [], goals: [], metricCount: 0 }
  }

  const response = await fetch(
    joinApiPath(API_CONFIG.BASE_URL, "/tracking/goals/generate-from-observed"),
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        heal_rows: rows,
        prefer_observed_over_expected: options?.preferObservedOverExpected !== false,
        dedupe: true,
      }),
    }
  )

  if (!response.ok) {
    const detail = await response.text().catch(() => "")
    throw new Error(detail ?? `Observed goal generation failed (${response.status})`)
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
