import { asString, firstString } from "@/lib/as-string"
import {
  collectMetricDataLayerPaths,
  listAdobeDeployReadyGoalMetrics,
  listHealReadyGoalMetrics,
  metricHasAdobeDeployContract,
  metricHasHealableDataLayerContract,
} from "@/lib/define-goals-contract"
import {
  findMatchingGoalMetricForHeal,
  healSelectionRequiresDataLayerContract,
  healSelectionRequiresSiteDataLayerPush,
  type HealScenarioRow,
} from "@/lib/audit-heal-scenario-registry"
import {
  deriveInteractionType,
  type GoalMetricSpec,
} from "@/lib/audit-interaction-utils"
import { healRowsHaveObservedDataLayerPushes } from "@/lib/tracking-contract"
import { computeHealScopeCoverage } from "@/lib/audit-heal-scope"
export type AdobeHealBlockerId =
  | "launch_script_missing"
  | "data_layer_values_missing"
  | "inject_event_not_approved"
  | "form_button_data_missing"
  | "cms_code_changes_required"

export type AdobeHealValidationCheck = {
  id: AdobeHealBlockerId
  label: string
  passed: boolean
  message: string
  urls?: string[]
}

export type AdobeHealValidationResult = {
  checks: AdobeHealValidationCheck[]
  blockers: AdobeHealValidationCheck[]
  hasBlockers: boolean
  /** Blockers that require website / CMS / markup changes */
  siteBlockers: AdobeHealValidationCheck[]
  /** Blockers addressable via Define Goals + Adobe Launch deploy */
  launchBlockers: AdobeHealValidationCheck[]
  /** Selected vs total healable failures (when counts are provided) */
  healScope?: {
    selectedCount: number
    eligibleTotal: number
    coveragePercent: number
    shouldWarnScope: boolean
    warningMessage: string | null
  }
  /**
   * Phase 4: non-blocking warnings when audit CSS addresses were not unique
   * (or used position fallback). Auto Heal can still run.
   */
  selectorWarnings?: string[]
  /**
   * Auto-selected industry/blueprint KPIs cover click inject heals but Define Goals
   * are not saved. User must confirm the contract before deploy (P2-REQ-002).
   */
  canConfirmAutoSelectedContract?: boolean
}

const SITE_BLOCKER_IDS = new Set<AdobeHealBlockerId>([
  "launch_script_missing",
  "form_button_data_missing",
  "cms_code_changes_required",
])

const LAUNCH_BLOCKER_IDS = new Set<AdobeHealBlockerId>([
  "data_layer_values_missing",
  "inject_event_not_approved",
])

function partitionHealBlockers(blockers: AdobeHealValidationCheck[]): {
  siteBlockers: AdobeHealValidationCheck[]
  launchBlockers: AdobeHealValidationCheck[]
} {
  const siteBlockers: AdobeHealValidationCheck[] = []
  const launchBlockers: AdobeHealValidationCheck[] = []
  for (const blocker of blockers) {
    if (LAUNCH_BLOCKER_IDS.has(blocker.id)) {
      launchBlockers.push(blocker)
    } else if (SITE_BLOCKER_IDS.has(blocker.id)) {
      siteBlockers.push(blocker)
    }
  }
  return { siteBlockers, launchBlockers }
}

export type AdobeHealValidationRow = HealScenarioRow & {
  details?: string
  status?: string
  evidence?: string[]
  recommendation?: string
}

type UrlGroupLike = {
  url?: string
  allCategories?: Array<{
    iterations?: Array<{
      scenario_id?: string
      status?: string
      details?: string
      ui_details?: string
      evidence?: string[]
      recommendation?: string
    }>
  }>
}

const LAUNCH_PRESENCE_SCENARIO_IDS = new Set(["adobe_launch", "aep_alloy_launch"])
const GTM_PRESENCE_SCENARIO_IDS = new Set(["gtm_tag_presence", "gtm_library_validation"])
const AEP_PRESENCE_SCENARIO_IDS = new Set([
  "aep_websdk_loaded",
  "aep_alloy_launch",
  "aep_websdk_ee_detected",
])

export type HealDeployPlatform = "adobe_launch" | "gtm" | "aep_websdk" | string

const AUTO_HEAL_DEPLOY_PLATFORMS = new Set(["adobe_launch", "gtm", "aep_websdk"])

/** GTM / Launch / AEP heal generates rules from blueprint + heal rows — no Define Goals gate. */
export function isAutoHealDeployPlatform(platform: HealDeployPlatform | undefined): boolean {
  return AUTO_HEAL_DEPLOY_PLATFORMS.has(asString(platform).toLowerCase())
}

function platformHealLabel(platform: HealDeployPlatform | undefined): string {
  const normalized = String(platform ?? "adobe_launch").trim().toLowerCase()
  if (normalized === "gtm") return "GTM"
  if (normalized === "aep_websdk") return "AEP Web SDK"
  return "Adobe Launch"
}

function skipDefineGoalsPrerequisiteCheck(
  platform: HealDeployPlatform | undefined
): AdobeHealValidationCheck {
  const label = platformHealLabel(platform)
  return {
    id: "data_layer_values_missing",
    label: "Required data layer values (Define Goals)",
    passed: true,
    message: `${label} Auto Heal will generate KPI contracts from industry templates, blueprint, or heal rows when you proceed — saved Define Goals are optional.`,
  }
}

function skipInjectApprovalPrerequisiteCheck(
  platform: HealDeployPlatform | undefined
): AdobeHealValidationCheck {
  const label = platformHealLabel(platform)
  return {
    id: "inject_event_not_approved",
    label: "Inject event approval (Define Goals)",
    passed: true,
    message: `${label} Auto Heal can inject tracking for interactions with no site data-layer push.`,
  }
}

function platformScriptPresenceConfig(platform: HealDeployPlatform | undefined): {
  scenarioIds: Set<string>
  label: string
  okMessage: string
  failMessage: string
} {
  const normalized = String(platform ?? "adobe_launch").trim().toLowerCase()
  if (normalized === "gtm") {
    return {
      scenarioIds: GTM_PRESENCE_SCENARIO_IDS,
      label: "Google Tag Manager script on website",
      okMessage: "GTM container script is detected on the audited page(s).",
      failMessage:
        "Google Tag Manager is not installed on the website (or did not load during audit). Add the GTM container snippet to your site template before tracking can fire.",
    }
  }
  if (normalized === "aep_websdk") {
    return {
      scenarioIds: AEP_PRESENCE_SCENARIO_IDS,
      label: "Adobe Experience Platform Web SDK on website",
      okMessage: "AEP Web SDK (alloy) is detected on the audited page(s).",
      failMessage:
        "AEP Web SDK is not installed on the website (or did not load during audit). Add the Web SDK / Launch embed before tracking can fire.",
    }
  }
  return {
    scenarioIds: LAUNCH_PRESENCE_SCENARIO_IDS,
    label: "Adobe Launch script on website",
    okMessage: "Adobe Launch (or alloy via Launch) is detected on the audited page(s).",
    failMessage:
      "Adobe Launch is not installed on the website (or did not load during audit). Add the Launch embed snippet to your site template before tracking can fire.",
  }
}

function checkPlatformScriptInstalled(
  urlGroups: ReadonlyArray<UrlGroupLike>,
  urls: string[],
  platform?: HealDeployPlatform
): AdobeHealValidationCheck {
  const config = platformScriptPresenceConfig(platform)
  const presenceRows = findScenarioOnUrls(urlGroups, urls, config.scenarioIds)
  const failing = presenceRows.filter((r) => r.status === "FAIL" || r.status === "WARN")

  if (failing.length === 0) {
    return {
      id: "launch_script_missing",
      label: config.label,
      passed: true,
      message: config.okMessage,
    }
  }

  const failingUrls = Array.from(new Set(failing.map((r) => r.url)))
  return {
    id: "launch_script_missing",
    label: config.label,
    passed: false,
    message: config.failMessage,
    urls: failingUrls,
  }
}

const FAMILY_SELECTOR_FILTER_KEYS = new Set([
  "click_phone",
  "click_whatsapp",
  "click_to_top",
])

export const WEAK_SELECTOR_WARNING =
  "Auto Heal can update tracking rules for this interaction, but the CSS selector could not be verified unique. Prefer a unique id or data-adobe-id / data-analytics-id / data-track attribute on the element so the rule targets only that interaction."

function readRowElementMeta(row: AdobeHealValidationRow): Record<string, unknown> {
  const record = row as Record<string, unknown>
  const meta = record.element_metadata
  if (meta && typeof meta === "object" && !Array.isArray(meta)) {
    return meta as Record<string, unknown>
  }
  const ctx = record.element_context
  if (ctx && typeof ctx === "object" && !Array.isArray(ctx)) {
    return ctx as Record<string, unknown>
  }
  return {}
}

/** Phase 4: collect non-blocking weak-selector messages for selected heal rows. */
export function collectWeakSelectorWarnings(rows: AdobeHealValidationRow[]): string[] {
  const warnings: string[] = []
  const seen = new Set<string>()
  for (const row of rows) {
    const filterKey = asString((row as Record<string, unknown>).interaction_filter_key)
      .trim()
      .toLowerCase()
    if (FAMILY_SELECTOR_FILTER_KEYS.has(filterKey)) continue
    const meta = readRowElementMeta(row)
    const unique = meta.selector_unique
    const source = asString(meta.selector_source)
      .trim()
      .toLowerCase()
    const isWeak = unique === false || source === "position"
    if (!isWeak) continue
    const selector = asString(meta.selector)
    const key = `${row.scenario_id ?? ""}|${selector}`
    if (seen.has(key)) continue
    seen.add(key)
    const label = selector ? ` (${selector})` : ""
    warnings.push(`${WEAK_SELECTOR_WARNING}${label}`)
  }
  return warnings
}

const MISSING_ON_PAGE_INTERACTION_SCENARIO_IDS = new Set(["button_tracking_summary"])

const FORM_INTERACTION_TYPES = new Set(["Form"])
const CLICK_INTERACTION_TYPES = new Set(["Click"])

function normalizeStatus(status: string | undefined): string {
  return asString(status).toUpperCase()
}

function rowHasAdobeDataLayerPushes(row: AdobeHealValidationRow): boolean {
  for (const source of observedContractSources(row)) {
    const observed = source.observed_contract
    if (!isPlainObject(observed)) continue
    const pushes = observed.datalayer_pushes
    if (Array.isArray(pushes) && pushes.length > 0) {
      return true
    }
  }
  return false
}

function observedContractSources(row: AdobeHealValidationRow): Record<string, unknown>[] {
  const record = row as Record<string, unknown>
  return [record, record.element_metadata as Record<string, unknown> | undefined].filter(
    (value): value is Record<string, unknown> => Boolean(value && typeof value === "object")
  )
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value)
}

function beaconEntryUrl(beacon: unknown): string {
  return firstString(
    (beacon as Record<string, unknown>)?.url,
    typeof beacon === "string" ? beacon : ""
  ).toLowerCase()
}

function applyBeaconUrlHints(
  beacons: unknown[],
  hints: { sawGa4: boolean; sawAdobeBeacon: boolean }
): void {
  for (const beacon of beacons) {
    const url = beaconEntryUrl(beacon)
    if (url.includes("google-analytics.com/g/collect")) hints.sawGa4 = true
    if (url.includes("/b/ss/")) hints.sawAdobeBeacon = true
  }
}

function scanSourceBeaconHints(
  source: Record<string, unknown>,
  hints: { sawGa4: boolean; sawAdobeBeacon: boolean }
): void {
  const observed = source.observed_contract
  if (!isPlainObject(observed)) return
  const beacons = observed.beacons
  if (!Array.isArray(beacons)) return
  applyBeaconUrlHints(beacons, hints)
}

function beaconUrlHints(rows: AdobeHealValidationRow[]): { sawGa4: boolean; sawAdobeBeacon: boolean } {
  const hints = { sawGa4: false, sawAdobeBeacon: false }
  for (const row of rows) {
    for (const source of observedContractSources(row)) {
      scanSourceBeaconHints(source, hints)
    }
  }
  return hints
}

function rowsHaveGa4OnlyBeacons(rows: AdobeHealValidationRow[]): boolean {
  const { sawGa4, sawAdobeBeacon } = beaconUrlHints(rows)
  return sawGa4 && !sawAdobeBeacon
}

function healRowsHaveAdobeDataLayerEvidence(rows: AdobeHealValidationRow[]): boolean {
  return healRowsHaveObservedDataLayerPushes(rows) || rows.some(rowHasAdobeDataLayerPushes)
}

function interactionTypeForRow(row: AdobeHealValidationRow): string {
  return deriveInteractionType(row.scenario_id, row.category, row.scenario_title)
}

function isFormOrButtonHealRow(row: AdobeHealValidationRow): boolean {
  const interactionType = interactionTypeForRow(row)
  return FORM_INTERACTION_TYPES.has(interactionType) || CLICK_INTERACTION_TYPES.has(interactionType)
}

function collectUrlsForHeal(
  healUrl: string,
  rows: AdobeHealValidationRow[],
  urlGroups: ReadonlyArray<UrlGroupLike>
): string[] {
  if (healUrl && healUrl !== "__all__") {
    return [healUrl]
  }
  const fromRows = rows
    .map((r) => asString((r as { source_url?: string }).source_url))
    .filter(Boolean)
  if (fromRows.length) return Array.from(new Set(fromRows))
  return urlGroups.map((g) => asString(g.url)).filter(Boolean)
}

function findScenarioOnUrls(
  urlGroups: ReadonlyArray<UrlGroupLike>,
  urls: string[],
  scenarioIds: Set<string>
): Array<{ url: string; scenarioId: string; status: string }> {
  const urlSet = new Set(urls.map((u) => u.trim()).filter(Boolean))
  const matches: Array<{ url: string; scenarioId: string; status: string }> = []

  urlGroups.forEach((group) => {
    const groupUrl = asString(group.url)
    if (!groupUrl || (urlSet.size > 0 && !urlSet.has(groupUrl))) {
      return
    }

    ;(group.allCategories ?? []).forEach((cat) => {
      ;(cat.iterations ?? []).forEach((iter) => {
        const scenarioId = asString(iter.scenario_id).toLowerCase()
        if (!scenarioIds.has(scenarioId)) {
          return
        }
        matches.push({
          url: groupUrl,
          scenarioId,
          status: normalizeStatus(iter.status),
        })
      })
    })
  })

  return matches
}

function listDeployReadyMetricsForHeal(
  goalMetrics: GoalMetricSpec[],
  rows: AdobeHealValidationRow[],
  scenarioIds: string[]
): GoalMetricSpec[] {
  if (healSelectionRequiresSiteDataLayerPush(rows, scenarioIds)) {
    return listAdobeDeployReadyGoalMetrics(goalMetrics)
  }
  return listHealReadyGoalMetrics(goalMetrics)
}

function metricMeetsHealContract(
  metric: GoalMetricSpec,
  rows: AdobeHealValidationRow[],
  scenarioIds: string[]
): boolean {
  if (healSelectionRequiresSiteDataLayerPush(rows, scenarioIds)) {
    return metricHasAdobeDeployContract(metric)
  }
  return metricHasHealableDataLayerContract(metric)
}

export function autoSelectedContractReadyForInject(
  goalMetrics: GoalMetricSpec[],
  goalsConfigured: boolean,
  rows: AdobeHealValidationRow[],
  scenarioIds: string[]
): boolean {
  if (goalsConfigured) return false
  const requiresSiteDataLayerPush = healSelectionRequiresSiteDataLayerPush(rows, scenarioIds)
  if (!requiresSiteDataLayerPush || healRowsHaveAdobeDataLayerEvidence(rows)) {
    return false
  }
  const deployReadyMetrics = listDeployReadyMetricsForHeal(goalMetrics, rows, scenarioIds)
  const healRows: AdobeHealValidationRow[] =
    rows.length > 0 ? rows : scenarioIds.map((scenario_id) => ({ scenario_id }))
  const mergedMetricsCoverSelection =
    healRows.length > 0 &&
    healRows.every(
      (row) => findMatchingGoalMetricForHeal(deployReadyMetrics, row) !== null
    )
  if (!mergedMetricsCoverSelection) return false
  const metricsToCheck = scopeMetricsForHealSelection(deployReadyMetrics, rows, scenarioIds)
  return (
    metricsToCheck.length > 0 &&
    metricsToCheck.every((metric) => metricHasAdobeDeployContract(metric))
  )
}

function scopeMetricsForHealSelection(
  goalMetrics: GoalMetricSpec[],
  rows: AdobeHealValidationRow[],
  scenarioIds: string[]
): GoalMetricSpec[] {
  const healRows: AdobeHealValidationRow[] =
    rows.length > 0
      ? rows
      : scenarioIds.map((scenario_id) => ({ scenario_id }))

  const matched = new Map<number, GoalMetricSpec>()
  for (const row of healRows) {
    const metric = findMatchingGoalMetricForHeal(goalMetrics, row)
    if (metric && !matched.has(metric.metricId)) {
      matched.set(metric.metricId, metric)
    }
  }

  return Array.from(matched.values())
}

const DATA_LAYER_CHECK_ID = "data_layer_values_missing"
const DATA_LAYER_CHECK_LABEL = "Required data layer values (Define Goals)"

function dataLayerCheck(passed: boolean, message: string): AdobeHealValidationCheck {
  return {
    id: DATA_LAYER_CHECK_ID,
    label: DATA_LAYER_CHECK_LABEL,
    passed,
    message,
  }
}

function checkGoalsUnavailable(
  rows: AdobeHealValidationRow[]
): AdobeHealValidationCheck {
  if (healRowsHaveAdobeDataLayerEvidence(rows)) {
    return dataLayerCheck(
      true,
      "Observed adobeDataLayer pushes were captured during audit. Auto Heal will generate goals from the site payload when you proceed."
    )
  }
  const hasErrorPageHeal = rows.some(
    (row) => asString(row.scenario_id).toLowerCase() === "page404_error_tagging"
  )
  return dataLayerCheck(
    false,
    hasErrorPageHeal
      ? "No industry Page Load metric is available for Error page heals. Add a 404 Page View KPI with page.* paths and pageload trigger in Define Goals, or configure it on the project industry template."
      : "No Define Goals are available for this project. Link the audit to a project with an industry, then open Define Goals or retry Auto Heal to auto-select KPIs for the selected scenarios."
  )
}

function checkUnconfiguredMergedCoverage(options: {
  rows: AdobeHealValidationRow[]
  requiresSiteDataLayerPush: boolean
  defineGoalsContractConfirmed: boolean
}): AdobeHealValidationCheck {
  const { rows, requiresSiteDataLayerPush, defineGoalsContractConfirmed } = options
  if (requiresSiteDataLayerPush && !healRowsHaveAdobeDataLayerEvidence(rows)) {
    if (defineGoalsContractConfirmed) {
      return dataLayerCheck(
        true,
        "Auto-selected KPI contracts are confirmed. Auto Heal will authorize inject tracking for clicks with no site data-layer event."
      )
    }
    return dataLayerCheck(
      false,
      "Selected clicks have no site data-layer event. Confirm the auto-selected KPI contracts below, or save Define Goals with a datalayer_event_name (for example clickInteraction) so Auto Heal can inject tracking."
    )
  }
  return dataLayerCheck(
    true,
    "Define Goals are not saved yet. Auto Heal will auto-select industry or blueprint KPI metrics for the selected scenarios when you proceed."
  )
}

function checkUnconfiguredAutoSelectable(options: {
  rows: AdobeHealValidationRow[]
  scenarioIds: string[]
  requiresDataLayer: boolean
  requiresSiteDataLayerPush: boolean
  defineGoalsContractConfirmed: boolean
  mergedMetricsCoverSelection: boolean
  deployReadyMetrics: GoalMetricSpec[]
}): AdobeHealValidationCheck {
  const {
    rows,
    scenarioIds,
    requiresDataLayer,
    requiresSiteDataLayerPush,
    defineGoalsContractConfirmed,
    mergedMetricsCoverSelection,
    deployReadyMetrics,
  } = options

  if (!requiresDataLayer) {
    return dataLayerCheck(
      true,
      "Define Goals are not saved yet. Auto Heal will auto-select industry KPI metrics for the selected Launch or library scenarios when you proceed."
    )
  }

  if (!requiresSiteDataLayerPush) {
    return dataLayerCheck(
      true,
      "Define Goals are not saved yet. Auto Heal will auto-select pageload KPI metrics and authorize page-load contracts from those goals when you proceed."
    )
  }

  if (!healRowsHaveAdobeDataLayerEvidence(rows)) {
    return unconfiguredInjectPathCheck(
      defineGoalsContractConfirmed && mergedMetricsCoverSelection
    )
  }

  return unconfiguredObservedPushCheck(deployReadyMetrics, rows, scenarioIds)
}

function unconfiguredInjectPathCheck(confirmedAndCovered: boolean): AdobeHealValidationCheck {
  if (confirmedAndCovered) {
    return dataLayerCheck(
      true,
      "Auto-selected KPI contracts are confirmed. Auto Heal will authorize inject tracking for interactions with no site data-layer event."
    )
  }
  return dataLayerCheck(
    false,
    "Selected interactions have no site data-layer event. Confirm the auto-selected KPI contracts below, or save Define Goals with datalayer_event_name and data layer paths."
  )
}

function unconfiguredObservedPushCheck(
  deployReadyMetrics: GoalMetricSpec[],
  rows: AdobeHealValidationRow[],
  scenarioIds: string[]
): AdobeHealValidationCheck {
  const metricsToCheck = scopeMetricsForHealSelection(deployReadyMetrics, rows, scenarioIds)
  const contractsOk =
    metricsToCheck.length > 0 &&
    metricsToCheck.every((metric) => metricMeetsHealContract(metric, rows, scenarioIds))
  if (contractsOk) {
    return dataLayerCheck(
      true,
      "Define Goals are not saved yet. Auto Heal will auto-select industry or blueprint KPI metrics for the selected scenarios when you proceed."
    )
  }
  return dataLayerCheck(
    false,
    "Interaction heals require saved Define Goals with datalayer_event_name and data layer paths. Open Define Goals and save those fields, or heal Launch/library scenarios first."
  )
}

function checkConfiguredNonDataLayer(
  deployReadyMetrics: GoalMetricSpec[],
  rows: AdobeHealValidationRow[],
  scenarioIds: string[],
  goalsAutoSelectable: boolean
): AdobeHealValidationCheck {
  const metricsToCheck = scopeMetricsForHealSelection(deployReadyMetrics, rows, scenarioIds)
  if (metricsToCheck.length === 0 && !goalsAutoSelectable) {
    return dataLayerCheck(
      false,
      "Define Goals are saved but no pageload metrics match the selected Page Load / infrastructure issues. Add a Page View metric with Pageload trigger and datalayer_event_name, or retry Auto Heal to generate blueprint Page Load goals."
    )
  }
  if (metricsToCheck.length === 0 && goalsAutoSelectable) {
    return dataLayerCheck(
      true,
      "Saved Define Goals do not include pageload metrics for the selected infrastructure issues. Auto Heal will generate blueprint Page Load goals when you proceed."
    )
  }
  return dataLayerCheck(
    true,
    "Selected issues are Launch or library configuration fixes. Saved or auto-selected Define Goals will be used without requiring site data layer pushes for this heal."
  )
}

function healRowsForSelection(
  rows: AdobeHealValidationRow[],
  scenarioIds: string[]
): AdobeHealValidationRow[] {
  if (rows.length > 0) return rows
  return scenarioIds.map((scenario_id) => ({ scenario_id }))
}

function selectionCoveredByMetrics(
  deployReadyMetrics: GoalMetricSpec[],
  rows: AdobeHealValidationRow[],
  scenarioIds: string[]
): boolean {
  const healRows = healRowsForSelection(rows, scenarioIds)
  if (healRows.length === 0) return false
  return healRows.every(
    (row) => findMatchingGoalMetricForHeal(deployReadyMetrics, row) !== null
  )
}

function checkUnconfiguredGoalsBranch(options: {
  rows: AdobeHealValidationRow[]
  scenarioIds: string[]
  requiresDataLayer: boolean
  requiresSiteDataLayerPush: boolean
  defineGoalsContractConfirmed: boolean
  mergedMetricsCoverSelection: boolean
  goalsAutoSelectable: boolean
  deployReadyMetrics: GoalMetricSpec[]
}): AdobeHealValidationCheck | null {
  const {
    rows,
    scenarioIds,
    requiresDataLayer,
    requiresSiteDataLayerPush,
    defineGoalsContractConfirmed,
    mergedMetricsCoverSelection,
    goalsAutoSelectable,
    deployReadyMetrics,
  } = options

  if (mergedMetricsCoverSelection) {
    return checkUnconfiguredMergedCoverage({
      rows,
      requiresSiteDataLayerPush,
      defineGoalsContractConfirmed,
    })
  }
  if (goalsAutoSelectable) {
    return checkUnconfiguredAutoSelectable({
      rows,
      scenarioIds,
      requiresDataLayer,
      requiresSiteDataLayerPush,
      defineGoalsContractConfirmed,
      mergedMetricsCoverSelection,
      deployReadyMetrics,
    })
  }
  return null
}

function checkDataLayerValuesDefined(
  goalMetrics: GoalMetricSpec[],
  goalsLoaded: boolean,
  goalsConfigured: boolean,
  goalsAutoSelectable: boolean,
  rows: AdobeHealValidationRow[],
  scenarioIds: string[],
  defineGoalsContractConfirmed: boolean
): AdobeHealValidationCheck {
  const requiresDataLayer = healSelectionRequiresDataLayerContract(rows, scenarioIds)
  const requiresSiteDataLayerPush = healSelectionRequiresSiteDataLayerPush(rows, scenarioIds)
  const deployReadyMetrics = listDeployReadyMetricsForHeal(goalMetrics, rows, scenarioIds)
  const mergedMetricsCoverSelection = selectionCoveredByMetrics(
    deployReadyMetrics,
    rows,
    scenarioIds
  )
  const goalsAvailable =
    goalsConfigured || goalsAutoSelectable || mergedMetricsCoverSelection

  if (!goalsLoaded) {
    return dataLayerCheck(
      false,
      "Define Goals data is still loading. Wait for the project contract to finish loading before Auto Heal."
    )
  }

  if (!goalsAvailable) {
    return checkGoalsUnavailable(rows)
  }

  if (!goalsConfigured) {
    const unconfigured = checkUnconfiguredGoalsBranch({
      rows,
      scenarioIds,
      requiresDataLayer,
      requiresSiteDataLayerPush,
      defineGoalsContractConfirmed,
      mergedMetricsCoverSelection,
      goalsAutoSelectable,
      deployReadyMetrics,
    })
    if (unconfigured) return unconfigured
  }

  if (!requiresDataLayer) {
    return checkConfiguredNonDataLayer(
      deployReadyMetrics,
      rows,
      scenarioIds,
      goalsAutoSelectable
    )
  }

  return checkConfiguredDataLayerMetrics({
    deployReadyMetrics,
    rows,
    scenarioIds,
    goalsAutoSelectable,
    requiresSiteDataLayerPush,
  })
}

function checkConfiguredDataLayerMetrics(options: {
  deployReadyMetrics: GoalMetricSpec[]
  rows: AdobeHealValidationRow[]
  scenarioIds: string[]
  goalsAutoSelectable: boolean
  requiresSiteDataLayerPush: boolean
}): AdobeHealValidationCheck {
  const {
    deployReadyMetrics,
    rows,
    scenarioIds,
    goalsAutoSelectable,
    requiresSiteDataLayerPush,
  } = options

  if (deployReadyMetrics.length === 0) {
    return dataLayerCheck(
      false,
      emptyDeployReadyMetricsMessage(requiresSiteDataLayerPush)
    )
  }

  const metricsToCheck = scopeMetricsForHealSelection(deployReadyMetrics, rows, scenarioIds)
  if (metricsToCheck.length === 0) {
    return emptyScopedMetricsCheck(goalsAutoSelectable)
  }

  const missingContract = metricsToCheck.filter(
    (metric) => !metricMeetsHealContract(metric, rows, scenarioIds)
  )
  if (missingContract.length > 0) {
    return incompleteContractCheck(missingContract, requiresSiteDataLayerPush)
  }

  if (requiresSiteDataLayerPush) {
    return dataLayerCheck(
      true,
      "Adobe Launch metrics are configured. Auto Heal will deploy tracking rules on the Adobe side; site data layer pushes are optional for verification."
    )
  }

  return checkMissingDataLayerPaths(metricsToCheck)
}

function emptyDeployReadyMetricsMessage(requiresSiteDataLayerPush: boolean): string {
  if (requiresSiteDataLayerPush) {
    return "Define Goals are saved but no metrics include a datalayer_event_name for the selected Adobe Launch fixes. Complete Define Goals for the interaction KPIs you want to heal."
  }
  return "Define Goals are saved but no metrics include both a datalayer_event_name and at least one data layer path. Complete those fields for interaction KPIs you want to heal."
}

function emptyScopedMetricsCheck(goalsAutoSelectable: boolean): AdobeHealValidationCheck {
  if (goalsAutoSelectable) {
    return dataLayerCheck(
      true,
      "Saved Define Goals do not include metrics for the selected scenarios. Auto Heal will use industry KPI templates (for example Internal Campaign Click) when you proceed."
    )
  }
  return dataLayerCheck(
    false,
    "No heal-ready Define Goals metrics match the selected audit rows. Add or update metrics in Define Goals for these scenarios, including datalayer_event_name and data layer paths."
  )
}

function incompleteContractCheck(
  missingContract: GoalMetricSpec[],
  requiresSiteDataLayerPush: boolean
): AdobeHealValidationCheck {
  const sample = missingContract
    .slice(0, 3)
    .map((metric) => metric.metricName)
    .join(", ")
  const moreSuffix = missingContract.length > 3 ? ", …" : ""
  if (requiresSiteDataLayerPush) {
    return dataLayerCheck(
      false,
      `Define Goals metrics are incomplete for Adobe Launch fixes: ${sample}${moreSuffix}. Each selected metric needs a datalayer_event_name. Site data layer pushes are optional.`
    )
  }
  return dataLayerCheck(
    false,
    `Required data layer values are incomplete in Define Goals for: ${sample}${moreSuffix}. Each heal metric needs datalayer_event_name and at least one data layer path.`
  )
}

function checkMissingDataLayerPaths(
  metricsToCheck: GoalMetricSpec[]
): AdobeHealValidationCheck {
  const missingPaths = metricsToCheck.filter(
    (metric) => collectMetricDataLayerPaths(metric).length === 0
  )
  if (missingPaths.length === 0) {
    return dataLayerCheck(
      true,
      "Define Goals includes data layer event names and paths for the selected audit rows."
    )
  }
  const sample = missingPaths
    .slice(0, 3)
    .map((metric) => metric.metricName)
    .join(", ")
  const moreSuffix = missingPaths.length > 3 ? ", …" : ""
  return dataLayerCheck(
    false,
    `Data layer paths are missing in Define Goals for: ${sample}${moreSuffix}. Add data_layer_path values on metric events or dimension eVars.`
  )
}

function checkInjectEventApproved(
  goalsConfigured: boolean,
  goalsLoaded: boolean,
  goalMetrics: GoalMetricSpec[],
  rows: AdobeHealValidationRow[],
  scenarioIds: string[],
  defineGoalsContractConfirmed: boolean
): AdobeHealValidationCheck {
  const requiresSiteDataLayerPush = healSelectionRequiresSiteDataLayerPush(rows, scenarioIds)
  const hasSitePush = healRowsHaveAdobeDataLayerEvidence(rows)

  if (!requiresSiteDataLayerPush || hasSitePush) {
    return {
      id: "inject_event_not_approved",
      label: "Inject event approval (Define Goals)",
      passed: true,
      message: hasSitePush
        ? "Site data-layer pushes were observed; Auto Heal can listen without inject approval."
        : "Selected issues do not require inject event approval.",
    }
  }

  if (!goalsLoaded) {
    return {
      id: "inject_event_not_approved",
      label: "Inject event approval (Define Goals)",
      passed: false,
      message:
        "Define Goals are still loading. Wait for the project contract before Auto Heal can approve inject.",
    }
  }

  if (!goalsConfigured) {
    if (
      defineGoalsContractConfirmed &&
      autoSelectedContractReadyForInject(goalMetrics, goalsConfigured, rows, scenarioIds)
    ) {
      return {
        id: "inject_event_not_approved",
        label: "Inject event approval (Define Goals)",
        passed: true,
        message:
          "Auto-selected KPI contracts are confirmed. Auto Heal can approve inject for interactions that have no site data-layer push.",
      }
    }
    return {
      id: "inject_event_not_approved",
      label: "Inject event approval (Define Goals)",
      passed: false,
      message:
        "Inject blocked: selected clicks have no site data-layer event. Confirm the auto-selected KPI contracts below, or save Define Goals with a datalayer_event_name (for example clickInteraction) so Auto Heal can inject tracking.",
    }
  }

  return {
    id: "inject_event_not_approved",
    label: "Inject event approval (Define Goals)",
    passed: true,
    message:
      "Define Goals are saved. Auto Heal can approve inject for interactions that have no site data-layer push.",
  }
}

function detailsIndicateZeroInteractionAttempts(row: AdobeHealValidationRow): boolean {
  const blob = [row.details, row.recommendation, ...(row.evidence ?? [])]
    .filter(Boolean)
    .join(" ")
    .toLowerCase()

  if (!blob) return false

  // CTA engine: clicks were attempted but no tracking fired — Launch heal can still help.
  if (/\b([1-9]\d*)\s+attempts?\b/.test(blob)) return false

  if (/\b0\s+attempts?\b/.test(blob)) return true
  if (/no button click interactions could be executed/.test(blob)) return true
  if (/produced zero iterations/.test(blob)) return true

  return false
}

function rowIndicatesMissingOnPageElements(row: AdobeHealValidationRow): boolean {
  const scenarioId = asString(row.scenario_id)
  if (!MISSING_ON_PAGE_INTERACTION_SCENARIO_IDS.has(scenarioId)) {
    return false
  }
  const status = normalizeStatus(row.status)
  if (status !== "FAIL" && status !== "WARN" && status !== "ORPHAN") {
    return false
  }
  // Only block when audit confirms no clickable elements were found (0 attempts),
  // not when buttons were clicked but tracking did not fire.
  return detailsIndicateZeroInteractionAttempts(row)
}

function checkFormButtonDataOnPage(rows: AdobeHealValidationRow[]): AdobeHealValidationCheck {
  const candidateRows = rows.filter(isFormOrButtonHealRow)

  if (candidateRows.length === 0) {
    return {
      id: "form_button_data_missing",
      label: "Form / button data on website",
      passed: true,
      message: "No form or button heal selection requires on-page element checks.",
    }
  }

  const missingRows = candidateRows.filter(rowIndicatesMissingOnPageElements)

  if (missingRows.length === 0) {
    return {
      id: "form_button_data_missing",
      label: "Form / button data on website",
      passed: true,
      message: "Forms or buttons were found on the page during audit (tracking may still be misconfigured).",
    }
  }

  return {
    id: "form_button_data_missing",
    label: "Form / button data on website",
    passed: false,
    message:
      "The website does not expose the required form or button elements (or they were blocked during audit). Ensure forms/CTAs exist in the page HTML and are not hidden behind consent overlays.",
    urls: undefined,
  }
}

function checkCmsCodeChangesRequired(
  launchCheck: AdobeHealValidationCheck,
  dataLayerCheck: AdobeHealValidationCheck,
  injectApprovalCheck: AdobeHealValidationCheck,
  formButtonCheck: AdobeHealValidationCheck,
  rows: AdobeHealValidationRow[],
  scenarioIds: string[],
  launchInjectPathReady: boolean
): AdobeHealValidationCheck {
  const siteSideReasons: string[] = []
  const requiresSiteDataLayerPush = healSelectionRequiresSiteDataLayerPush(rows, scenarioIds)
  const hasAdobeDlEvidence = healRowsHaveAdobeDataLayerEvidence(rows)
  const ga4OnlyBeacons = rowsHaveGa4OnlyBeacons(rows)

  if (!launchCheck.passed) {
    siteSideReasons.push("install the Adobe Launch embed snippet")
  }
  if (
    !dataLayerCheck.passed &&
    requiresSiteDataLayerPush &&
    !hasAdobeDlEvidence &&
    !launchInjectPathReady
  ) {
    siteSideReasons.push("define and push required data layer values from site code")
  }
  if (!formButtonCheck.passed) {
    siteSideReasons.push("expose form/button markup on the page")
  }

  if (siteSideReasons.length === 0) {
    return {
      id: "cms_code_changes_required",
      label: "CMS / application code changes",
      passed: true,
      message: hasAdobeDlEvidence && ga4OnlyBeacons
        ? "adobeDataLayer pushes were observed during audit. GA4 beacons alone do not satisfy Adobe heal — Auto Heal will deploy Launch rules for the observed payload."
        : "No site-side CMS or application code changes are required before Adobe Launch deploy.",
    }
  }

  const uniqueReasons = Array.from(new Set(siteSideReasons))
  return {
    id: "cms_code_changes_required",
    label: "CMS / application code changes",
    passed: false,
    message: `This issue requires CMS or application code changes: ${uniqueReasons.join(
      "; "
    )}. Auto Heal can update Adobe Launch rules, but the website must be updated for fixes to take effect.`,
    urls: launchCheck.urls,
  }
}

export function validateAdobeHealPrerequisites(input: {
  healUrl: string
  rows: AdobeHealValidationRow[]
  scenarioIds?: string[]
  urlGroups: ReadonlyArray<UrlGroupLike>
  goalMetrics: GoalMetricSpec[]
  goalsLoaded: boolean
  goalsConfigured?: boolean
  goalsAutoSelectable?: boolean
  defineGoalsContractConfirmed?: boolean
  healScopeSelectedCount?: number
  healScopeEligibleTotal?: number
  /** Platform for script-presence labeling (Launch / GTM / AEP). */
  deployPlatform?: HealDeployPlatform
}): AdobeHealValidationResult {
  const urls = collectUrlsForHeal(input.healUrl, input.rows, input.urlGroups)
  const scenarioIds = input.scenarioIds ?? []
  const goalsConfigured = input.goalsConfigured === true
  const goalsAutoSelectable = input.goalsAutoSelectable === true
  const defineGoalsContractConfirmed = input.defineGoalsContractConfirmed === true
  const canConfirmAutoSelectedContract =
    !defineGoalsContractConfirmed &&
    autoSelectedContractReadyForInject(
      input.goalMetrics,
      goalsConfigured,
      input.rows,
      scenarioIds
    )

  const launchCheck = checkPlatformScriptInstalled(
    input.urlGroups,
    urls,
    input.deployPlatform
  )
  const skipDefineGoalsGate = isAutoHealDeployPlatform(input.deployPlatform)
  const dataLayerCheck = skipDefineGoalsGate
    ? skipDefineGoalsPrerequisiteCheck(input.deployPlatform)
    : checkDataLayerValuesDefined(
        input.goalMetrics,
        input.goalsLoaded,
        goalsConfigured,
        goalsAutoSelectable,
        input.rows,
        scenarioIds,
        defineGoalsContractConfirmed
      )
  const injectApprovalCheck = skipDefineGoalsGate
    ? skipInjectApprovalPrerequisiteCheck(input.deployPlatform)
    : checkInjectEventApproved(
        goalsConfigured,
        input.goalsLoaded,
        input.goalMetrics,
        input.rows,
        scenarioIds,
        defineGoalsContractConfirmed
      )
  const formButtonCheck = checkFormButtonDataOnPage(input.rows)
  const launchInjectPathReady =
    skipDefineGoalsGate ||
    injectApprovalCheck.passed ||
    canConfirmAutoSelectedContract
  const cmsCheck = checkCmsCodeChangesRequired(
    launchCheck,
    dataLayerCheck,
    injectApprovalCheck,
    formButtonCheck,
    input.rows,
    scenarioIds,
    launchInjectPathReady
  )

  const checks = [launchCheck, dataLayerCheck, injectApprovalCheck, formButtonCheck, cmsCheck]
  const blockers = checks.filter((check) => !check.passed)
  const { siteBlockers, launchBlockers } = partitionHealBlockers(blockers)

  return {
    checks,
    blockers,
    hasBlockers: blockers.length > 0,
    siteBlockers,
    launchBlockers,
    healScope: buildHealScopeResult(
      input.healScopeSelectedCount,
      input.healScopeEligibleTotal
    ),
    selectorWarnings: collectWeakSelectorWarnings(input.rows),
    canConfirmAutoSelectedContract,
  }
}

function buildHealScopeResult(
  selectedCount: number | undefined,
  eligibleTotal: number | undefined
): AdobeHealValidationResult["healScope"] {
  if (typeof selectedCount !== "number") return undefined
  if (typeof eligibleTotal !== "number") return undefined
  if (eligibleTotal <= 0) return undefined
  const healScope = computeHealScopeCoverage(selectedCount, eligibleTotal)
  return {
    selectedCount: healScope.selectedCount,
    eligibleTotal: healScope.eligibleTotal,
    coveragePercent: healScope.coveragePercent,
    shouldWarnScope: healScope.shouldWarnScope,
    warningMessage: healScope.warningMessage,
  }
}

/** True when Adobe Launch prerequisite checks that gate deploy are satisfied. */
export function adobeHealLaunchPrerequisitesMet(
  validation: AdobeHealValidationResult | null | undefined
): boolean {
  if (!validation) return false
  if (validation.launchBlockers.length === 0) return true
  return validation.launchBlockers.every((blocker) => blocker.passed)
}

export function resolveAdobeDefineGoalsContractConfirmed(input: {
  deployPlatform: string
  goalsConfigured: boolean
  pendingHealConfirmed?: boolean
  validation: AdobeHealValidationResult | null | undefined
}): boolean {
  const platform = asString(input.deployPlatform).toLowerCase()
  if (!AUTO_HEAL_DEPLOY_PLATFORMS.has(platform)) return false
  if (input.pendingHealConfirmed === true) return true
  if (input.goalsConfigured) return true
  // Blueprint / heal-row goal generation runs at deploy time — no manual gate.
  return isAutoHealDeployPlatform(platform)
}
