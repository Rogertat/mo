/**
 * Resolves Define Goals for Adobe Auto Heal from saved complete-details or
 * industry KPI templates scoped by audit scenario rows (no name-pattern filters).
 */

import { saveProjectCompleteDetailsAction } from "@/app/actions"
import { getKpiRelationships } from "@/app/actions"
import {
  buildProjectDataFromPayload,
  countMetricsInGoalsTree,
  extractGoalMetricsFromProject,
  readDataLayerEventName,
  readDataLayerPaths,
  resolveGoalsConfiguredFromProjectData,
  resolveProjectGoalsPayload,
  scopeProjectGoalsForHeal,
} from "@/lib/define-goals-contract"
import {
  collectAllowedHealMetricIds,
  healRowsCoveredByMetrics,
  healRowsFromScenarioIds,
  ensureHealInteractionMappingsLoaded,
  healSelectionRequiresSiteDataLayerPush,
  normalizeTriggerType,
  type HealScenarioRow,
} from "@/lib/audit-heal-scenario-registry"
import {
  type GoalMetricSpec,
} from "@/lib/audit-interaction-utils"
import {
  listAdobeDeployReadyGoalMetrics,
  listHealReadyGoalMetrics,
} from "@/lib/define-goals-contract"
import { KpiApi, type Kpi, type KpiCategory } from "@/lib/api/kpi-api"
import { ProjectsApi } from "@/lib/api/projects-api"
import {
  extractContractsFromHealRows,
  generateBlueprintGoalsForUncoveredHealRows,
  generateBlueprintGoalsFromContracts,
  generateBlueprintGoalsFromSyntheticFilterKeys,
  generateErrorPageBlueprintGoalsForHeal,
  generateInfrastructureBlueprintGoalsForHeal,
  generateObservedGoalsFromHealRows,
  healRowsHaveDeployableFilterKeys,
  healRowsHaveObservedDataLayerPushes,
  healRowsHavePrescriptiveContracts,
  healRowsNeedingObservedGoals,
  healSelectionIncludesErrorPage,
} from "@/lib/tracking-contract"
import { isAutoHealDeployPlatform } from "@/lib/audit-adobe-heal-validation"
import { getLaunchInfrastructureScenarioIds } from "@/lib/heal-interaction-config"

function healSelectionIncludesInfrastructure(
  scenarioIds: string[],
  healRows: HealScenarioRow[]
): boolean {
  const infrastructure = getLaunchInfrastructureScenarioIds()
  const keys = [
    ...scenarioIds,
    ...healRows.map((row) => String(row.scenario_id || "")),
  ]
    .map((value) => String(value || "").trim().toLowerCase())
    .filter(Boolean)
  return keys.some((scenarioId) => infrastructure.has(scenarioId))
}

type RelationshipMetric = {
  metric_id: number
  metric_name: string
  kpi_id: number
  events?: Array<{
    id: number
    name: string
    event_scope?: string
    event_trigger_type?: string
    datalayer_path?: string[]
    datalayer_event_name?: string
    aep_xdm_path?: string | null
  }>
}

type RelationshipDimension = {
  dimension_id: number
  dimension_name: string
  kpi_id: number
  evars?: Array<{ id: number; name: string; datalayer_path?: string[] }>
  properties?: Array<{ id: number; name: string }>
}

function relationshipMetricToSpec(
  metric: RelationshipMetric,
  context: {
    goalName: string
    kpiCategoryName: string
    kpiName: string
    dimensions: Array<{ name: string; datalayerPaths: string[] }>
  }
): GoalMetricSpec {
  const events = Array.isArray(metric.events) ? metric.events : []
  const eventPaths = events.flatMap((event) => readDataLayerPaths(event))
  const eventName = readDataLayerEventName(metric, ...events)
  const triggerTypes = new Set<string>()
  for (const event of events) {
    const canonical = normalizeTriggerType(event.event_trigger_type)
    if (canonical) triggerTypes.add(canonical)
  }
  const hasPageloadTrigger = triggerTypes.has("pageload")

  return {
    goalName: context.goalName,
    kpiCategoryName: context.kpiCategoryName,
    kpiName: context.kpiName,
    metricId: Number(metric.metric_id || 0),
    metricName: String(metric.metric_name || "").trim(),
    eventName,
    dimensions: context.dimensions.filter((dimension) => dimension.name),
    eventPaths,
    hasPageloadTrigger,
    triggerTypes,
  }
}

function buildKpiDetailsForHeal(
  kpiId: number,
  kpis: Kpi[],
  metrics: RelationshipMetric[],
  dimensions: RelationshipDimension[],
  context: {
    goalName: string
    kpiCategoryName: string
  },
  allowedMetricIds: Set<number>,
  deployAllGoals: boolean
) {
  const kpi = kpis.find((entry) => entry.kpi_id === kpiId)
  if (!kpi) return null

  const kpiName = String(kpi.kpi_name || "")
  const kpiDimensions = dimensions
    .filter((dimension) => dimension.kpi_id === kpiId)
    .map((dimension) => ({
      name: String(dimension.dimension_name || "").trim(),
      datalayerPaths: (dimension.evars || []).flatMap((evar) => readDataLayerPaths(evar)),
    }))

  const selectedMetrics = metrics
    .filter((metric) => metric.kpi_id === kpiId)
    .filter((metric) => deployAllGoals || allowedMetricIds.has(Number(metric.metric_id || 0)))
    .map((metric) => ({
      metric_id: metric.metric_id,
      metric_name: metric.metric_name,
      events: (metric.events || []).map((event) => ({
        event_id: event.id,
        event_name: event.name,
        event_scope: event.event_scope || "Global",
        event_trigger_type: event.event_trigger_type,
        datalayer_path: event.datalayer_path || [],
        datalayer_event_name: event.datalayer_event_name,
        aep_xdm_path: event.aep_xdm_path ?? undefined,
      })),
    }))

  if (selectedMetrics.length === 0) return null

  return {
    kpi_id: kpi.kpi_id,
    kpi_name: kpi.kpi_name,
    metrics: selectedMetrics,
    dimensions: dimensions
      .filter((dimension) => dimension.kpi_id === kpiId)
      .map((dimension) => ({
        dimension_id: dimension.dimension_id,
        dimension_name: dimension.dimension_name,
        evars: (dimension.evars || []).map((evar) => ({
          evar_id: evar.id,
          evar_name: evar.name,
          data_layer_path: evar.datalayer_path || [],
        })),
        properties: (dimension.properties || []).map((property) => ({
          property_id: property.id,
          property_name: property.name,
        })),
      })),
  }
}

async function loadIndustryGoalMetricSpecs(input: {
  projectId: number
  healRows: HealScenarioRow[]
  deployAllGoals: boolean
}): Promise<GoalMetricSpec[]> {
  await ensureHealInteractionMappingsLoaded()
  const project = await ProjectsApi.getProjectById(input.projectId)
  const industryId = project.project_industry_id
  if (!industryId) {
    return []
  }

  const matchingGoals = await KpiApi.getGoals(industryId)
  if (matchingGoals.length === 0) {
    return []
  }

  const matchingGoalIds = matchingGoals.map((goal) => goal.id)
  const { categories: kpiCategories } = await KpiApi.getKpiCategoriesByGoal(matchingGoalIds)
  const visibleCategories = kpiCategories.filter((category) =>
    matchingGoalIds.includes(category.associated_goal_id)
  )
  if (visibleCategories.length === 0) {
    return []
  }

  const categoryIds = visibleCategories.map((category) => category.kpi_category_id)
  const kpis = await KpiApi.getKpisByCategory(categoryIds, matchingGoalIds)
  const visibleKpis = kpis.filter((kpi) =>
    visibleCategories.some(
      (category) =>
        category.kpi_category_id === kpi.kpi_category_id &&
        category.associated_goal_id === kpi.kpi_goal_id
    )
  )
  if (visibleKpis.length === 0) {
    return []
  }

  const kpiIds = visibleKpis.map((kpi) => kpi.kpi_id)
  const relationships = await getKpiRelationships(kpiIds)
  const metrics = (relationships.metrics || []) as RelationshipMetric[]
  const dimensions = (relationships.dimensions || []) as RelationshipDimension[]

  const allMetricSpecs: GoalMetricSpec[] = metrics.map((metric) => {
    const kpi = visibleKpis.find((entry) => entry.kpi_id === metric.kpi_id)
    const category = visibleCategories.find(
      (entry) =>
        entry.kpi_category_id === kpi?.kpi_category_id &&
        entry.associated_goal_id === kpi?.kpi_goal_id
    )
    const goal = matchingGoals.find((entry) => entry.id === category?.associated_goal_id)
    const kpiDimensions = dimensions
      .filter((dimension) => dimension.kpi_id === metric.kpi_id)
      .map((dimension) => ({
        name: String(dimension.dimension_name || "").trim(),
        datalayerPaths: (dimension.evars || []).flatMap((evar) => readDataLayerPaths(evar)),
      }))
    return relationshipMetricToSpec(metric, {
      goalName: String(goal?.name || goal?.goal_name || ""),
      kpiCategoryName: String(category?.kpi_category_name || ""),
      kpiName: String(kpi?.kpi_name || ""),
      dimensions: kpiDimensions,
    })
  })

  if (input.deployAllGoals) {
    return allMetricSpecs.filter((metric) => String(metric.eventName || "").trim())
  }

  const allowedMetricIds = collectAllowedHealMetricIds(
    allMetricSpecs,
    input.healRows,
    false
  )
  return allMetricSpecs.filter((metric) => allowedMetricIds.has(Number(metric.metricId || 0)))
}

export function goalsAutoSelectableFromMergedMetrics(
  metrics: GoalMetricSpec[],
  healRows: HealScenarioRow[],
  scenarioIds: string[]
): boolean {
  const readyMetrics = healSelectionRequiresSiteDataLayerPush(healRows, scenarioIds)
    ? listAdobeDeployReadyGoalMetrics(metrics)
    : listHealReadyGoalMetrics(metrics)
  return healRowsCoveredByMetrics(readyMetrics, healRows, scenarioIds)
}

function healGoalsFullyCoverSelection(
  projectData: Record<string, unknown>,
  healRows: HealScenarioRow[],
  scenarioIds: string[],
  deployAllGoals: boolean
): boolean {
  const scoped = scopeProjectGoalsForHeal(projectData, {
    deployAllGoals,
    scenarioIds,
    rows: healRows,
  })
  return goalsAutoSelectableFromMergedMetrics(
    extractGoalMetricsFromProject(scoped),
    healRows,
    scenarioIds
  )
}

function appendGoalsToProjectData(
  projectData: Record<string, unknown>,
  newGoals: unknown[]
): Record<string, unknown> {
  const normalized = newGoals.filter(Boolean)
  if (normalized.length === 0) {
    return projectData
  }
  const existing = Array.isArray(projectData.goals) ? projectData.goals : []
  return { ...projectData, goals: [...existing, ...normalized] }
}

function mergeGoalMetricSpecs(
  primary: GoalMetricSpec[],
  supplemental: GoalMetricSpec[]
): GoalMetricSpec[] {
  const mergedById = new Map<number, GoalMetricSpec>()
  for (const metric of primary) {
    if (metric.metricId !== 0) mergedById.set(metric.metricId, metric)
  }
  for (const metric of supplemental) {
    if (metric.metricId !== 0 && !mergedById.has(metric.metricId)) {
      mergedById.set(metric.metricId, metric)
    }
  }
  return Array.from(mergedById.values())
}

async function loadObservedGeneratedGoalMetricSpecs(
  healRows: HealScenarioRow[]
): Promise<GoalMetricSpec[]> {
  const rowsNeedingObserved = healRowsNeedingObservedGoals(healRows)
  if (!healRowsHaveObservedDataLayerPushes(rowsNeedingObserved)) {
    return []
  }
  const generated = await generateObservedGoalsFromHealRows(rowsNeedingObserved)
  return generated.metrics
}

async function loadBlueprintGeneratedGoalMetricSpecs(
  healRows: HealScenarioRow[]
): Promise<GoalMetricSpec[]> {
  const contracts = extractContractsFromHealRows(healRows)
  if (contracts.length === 0) {
    return []
  }
  const generated = await generateBlueprintGoalsFromContracts(contracts)
  return generated.metrics
}

/** Merge saved Define Goals metrics with industry KPI templates when saved goals miss heal rows. */
export async function resolveGoalMetricsForHealValidation(input: {
  projectId: number
  savedMetrics: GoalMetricSpec[]
  rows: HealScenarioRow[]
  scenarioIds: string[]
  deployAllGoals?: boolean
  platform?: HealGoalsPlatform
}): Promise<{
  metrics: GoalMetricSpec[]
  supplementedFromIndustry: boolean
  industryAutoSelectable: boolean
  supplementedFromBlueprint: boolean
  blueprintAutoSelectable: boolean
  mergedAutoSelectable: boolean
}> {
  await ensureHealInteractionMappingsLoaded()
  const healPlatform = input.platform ?? "adobe_launch"
  const healRows =
    input.rows.length > 0 ? input.rows : healRowsFromScenarioIds(input.scenarioIds)
  const deployAllGoals = input.deployAllGoals === true
  const savedReady = listHealReadyGoalMetrics(input.savedMetrics)

  if (healRowsCoveredByMetrics(savedReady, healRows, input.scenarioIds)) {
    return {
      metrics: input.savedMetrics,
      supplementedFromIndustry: false,
      industryAutoSelectable: false,
      supplementedFromBlueprint: false,
      blueprintAutoSelectable: false,
      mergedAutoSelectable: true,
    }
  }

  let mergedMetrics = [...input.savedMetrics]
  let supplementedFromIndustry = false
  let industryAutoSelectable = false

  try {
    const industrySpecs = await loadIndustryGoalMetricSpecs({
      projectId: input.projectId,
      healRows,
      deployAllGoals,
    })
    supplementedFromIndustry = industrySpecs.length > 0
    mergedMetrics = mergeGoalMetricSpecs(input.savedMetrics, industrySpecs)
    const mergedReady = listHealReadyGoalMetrics(mergedMetrics)
    const industryReady = listHealReadyGoalMetrics(industrySpecs)
    industryAutoSelectable =
      healRowsCoveredByMetrics(mergedReady, healRows, input.scenarioIds) ||
      healRowsCoveredByMetrics(industryReady, healRows, input.scenarioIds)

    if (healRowsCoveredByMetrics(mergedReady, healRows, input.scenarioIds)) {
      return {
        metrics: mergedMetrics,
        supplementedFromIndustry,
        industryAutoSelectable,
        supplementedFromBlueprint: false,
        blueprintAutoSelectable: false,
        mergedAutoSelectable: true,
      }
    }
  } catch {
    industryAutoSelectable = false
  }

  let supplementedFromBlueprint = false
  let blueprintAutoSelectable = false

  if (
    !healRowsCoveredByMetrics(listHealReadyGoalMetrics(mergedMetrics), healRows, input.scenarioIds) &&
    healSelectionIncludesErrorPage(input.scenarioIds)
  ) {
    try {
      const errorGenerated = await generateErrorPageBlueprintGoalsForHeal(input.scenarioIds)
      if (errorGenerated.metrics.length > 0) {
        supplementedFromBlueprint = true
        mergedMetrics = mergeGoalMetricSpecs(mergedMetrics, errorGenerated.metrics)
      }
    } catch {
      // error page blueprint is best-effort during validation
    }
  }

  if (
    !healRowsCoveredByMetrics(listHealReadyGoalMetrics(mergedMetrics), healRows, input.scenarioIds) &&
    healSelectionIncludesInfrastructure(input.scenarioIds, healRows)
  ) {
    try {
      const infraGenerated = await generateInfrastructureBlueprintGoalsForHeal(input.scenarioIds)
      if (infraGenerated.metrics.length > 0) {
        supplementedFromBlueprint = true
        mergedMetrics = mergeGoalMetricSpecs(mergedMetrics, infraGenerated.metrics)
        const infraReady = listHealReadyGoalMetrics(infraGenerated.metrics)
        blueprintAutoSelectable = healRowsCoveredByMetrics(
          infraReady,
          healRows,
          input.scenarioIds
        )
        if (healRowsCoveredByMetrics(listHealReadyGoalMetrics(mergedMetrics), healRows, input.scenarioIds)) {
          return {
            metrics: mergedMetrics,
            supplementedFromIndustry,
            industryAutoSelectable,
            supplementedFromBlueprint: true,
            blueprintAutoSelectable,
            mergedAutoSelectable: goalsAutoSelectableFromMergedMetrics(
              mergedMetrics,
              healRows,
              input.scenarioIds
            ),
          }
        }
      }
    } catch {
      blueprintAutoSelectable = false
    }
  }

  if (healRowsHavePrescriptiveContracts(healRows)) {
    try {
      const blueprintSpecs = await loadBlueprintGeneratedGoalMetricSpecs(healRows)
      if (blueprintSpecs.length > 0) {
        supplementedFromBlueprint = true
        mergedMetrics = mergeGoalMetricSpecs(mergedMetrics, blueprintSpecs)
        const blueprintReady = listHealReadyGoalMetrics(blueprintSpecs)
        blueprintAutoSelectable = healRowsCoveredByMetrics(
          blueprintReady,
          healRows,
          input.scenarioIds
        )
      }
    } catch {
      blueprintAutoSelectable = false
    }
  }

  if (
    !healRowsCoveredByMetrics(listHealReadyGoalMetrics(mergedMetrics), healRows, input.scenarioIds) &&
    healRowsHaveObservedDataLayerPushes(healRowsNeedingObservedGoals(healRows))
  ) {
    try {
      const observedSpecs = await loadObservedGeneratedGoalMetricSpecs(healRows)
      if (observedSpecs.length > 0) {
        supplementedFromBlueprint = true
        mergedMetrics = mergeGoalMetricSpecs(mergedMetrics, observedSpecs)
        const observedReady = listHealReadyGoalMetrics(observedSpecs)
        blueprintAutoSelectable =
          blueprintAutoSelectable ||
          healRowsCoveredByMetrics(observedReady, healRows, input.scenarioIds)
      }
    } catch {
      // observed inference is best-effort during validation
    }
  }

  if (
    !goalsAutoSelectableFromMergedMetrics(mergedMetrics, healRows, input.scenarioIds)
  ) {
    try {
      const uncoveredGenerated = await generateBlueprintGoalsForUncoveredHealRows(
        healRows,
        mergedMetrics,
        healPlatform
      )
      if (uncoveredGenerated.metrics.length > 0) {
        supplementedFromBlueprint = true
        mergedMetrics = mergeGoalMetricSpecs(mergedMetrics, uncoveredGenerated.metrics)
      }
    } catch {
      // uncovered blueprint generation is best-effort during validation
    }
  }

  const mergedAutoSelectable = goalsAutoSelectableFromMergedMetrics(
    mergedMetrics,
    healRows,
    input.scenarioIds
  )

  return {
    metrics: mergedMetrics,
    supplementedFromIndustry,
    industryAutoSelectable: industryAutoSelectable || mergedAutoSelectable,
    supplementedFromBlueprint,
    blueprintAutoSelectable: blueprintAutoSelectable || mergedAutoSelectable,
    mergedAutoSelectable,
  }
}

async function buildIndustryGoalDetails(input: {
  projectId: number
  healRows: HealScenarioRow[]
  deployAllGoals: boolean
}) {
  await ensureHealInteractionMappingsLoaded()
  const project = await ProjectsApi.getProjectById(input.projectId)
  const industryId = project.project_industry_id
  if (!industryId) {
    throw new Error("Project industry is required to auto-select goals for Auto Heal.")
  }

  const matchingGoals = await KpiApi.getGoals(industryId)
  if (matchingGoals.length === 0) {
    throw new Error("No industry goals found for this project's industry.")
  }

  const matchingGoalIds = matchingGoals.map((goal) => goal.id)
  const { categories: kpiCategories } = await KpiApi.getKpiCategoriesByGoal(matchingGoalIds)
  const visibleCategories = kpiCategories.filter((category) =>
    matchingGoalIds.includes(category.associated_goal_id)
  )
  if (visibleCategories.length === 0) {
    throw new Error("No KPI categories found for the mapped goals.")
  }

  const categoryIds = visibleCategories.map((category) => category.kpi_category_id)
  const kpis = await KpiApi.getKpisByCategory(categoryIds, matchingGoalIds)
  const visibleKpis = kpis.filter((kpi) =>
    visibleCategories.some(
      (category) =>
        category.kpi_category_id === kpi.kpi_category_id &&
        category.associated_goal_id === kpi.kpi_goal_id
    )
  )
  if (visibleKpis.length === 0) {
    throw new Error("No KPIs found for the mapped goals.")
  }

  const kpiIds = visibleKpis.map((kpi) => kpi.kpi_id)
  const relationships = await getKpiRelationships(kpiIds)
  const metrics = (relationships.metrics || []) as RelationshipMetric[]
  const dimensions = (relationships.dimensions || []) as RelationshipDimension[]

  const allMetricSpecs: GoalMetricSpec[] = metrics.map((metric) => {
    const kpi = visibleKpis.find((entry) => entry.kpi_id === metric.kpi_id)
    const category = visibleCategories.find(
      (entry) =>
        entry.kpi_category_id === kpi?.kpi_category_id &&
        entry.associated_goal_id === kpi?.kpi_goal_id
    )
    const goal = matchingGoals.find((entry) => entry.id === category?.associated_goal_id)
    const kpiDimensions = dimensions
      .filter((dimension) => dimension.kpi_id === metric.kpi_id)
      .map((dimension) => ({
        name: String(dimension.dimension_name || "").trim(),
        datalayerPaths: (dimension.evars || []).flatMap((evar) => readDataLayerPaths(evar)),
      }))
    return relationshipMetricToSpec(metric, {
      goalName: String(goal?.name || goal?.goal_name || ""),
      kpiCategoryName: String(category?.kpi_category_name || ""),
      kpiName: String(kpi?.kpi_name || ""),
      dimensions: kpiDimensions,
    })
  })
  const allowedMetricIds = collectAllowedHealMetricIds(
    allMetricSpecs,
    input.healRows,
    input.deployAllGoals === true
  )

  const groupedByGoal: Record<number, Record<number, number[]>> = {}
  visibleKpis.forEach((kpi) => {
    const category = visibleCategories.find(
      (entry) =>
        entry.kpi_category_id === kpi.kpi_category_id &&
        entry.associated_goal_id === kpi.kpi_goal_id
    )
    if (!category) return
    const goalId = category.associated_goal_id
    const categoryId = category.kpi_category_id
    if (!groupedByGoal[goalId]) groupedByGoal[goalId] = {}
    if (!groupedByGoal[goalId][categoryId]) groupedByGoal[goalId][categoryId] = []
    groupedByGoal[goalId][categoryId].push(kpi.kpi_id)
  })

  return Object.entries(groupedByGoal)
    .map(([goalIdStr, categories]) => {
      const goalId = Number.parseInt(goalIdStr, 10)
      const goal = matchingGoals.find((entry) => entry.id === goalId)
      if (!goal) return null

      const kpi_categories = Object.entries(categories)
        .map(([categoryIdStr, kpiIdsForCategory]) => {
          const categoryId = Number.parseInt(categoryIdStr, 10)
          const category = visibleCategories.find(
            (entry) =>
              entry.kpi_category_id === categoryId && entry.associated_goal_id === goalId
          ) as KpiCategory | undefined
          if (!category) return null

          const kpisForCategory = kpiIdsForCategory
            .map((kpiId) =>
              buildKpiDetailsForHeal(
                kpiId,
                visibleKpis,
                metrics,
                dimensions,
                {
                  goalName: goal.name || goal.goal_name,
                  kpiCategoryName: category.kpi_category_name,
                },
                allowedMetricIds,
                input.deployAllGoals === true
              )
            )
            .filter(Boolean)

          if (kpisForCategory.length === 0) return null

          return {
            kpi_category_id: category.kpi_category_id,
            kpi_category_name: category.kpi_category_name,
            kpis: kpisForCategory,
          }
        })
        .filter(Boolean)

      if (kpi_categories.length === 0) return null

      return {
        goal_id: goal.id,
        goal_name: goal.name || goal.goal_name,
        kpi_categories,
      }
    })
    .filter(Boolean)
}

export async function canAutoSelectGoalsForHeal(input: {
  projectId: number
  auditCategories: string[]
  scenarioIds: string[]
  rows: HealScenarioRow[]
  deployAllGoals?: boolean
  platform?: HealGoalsPlatform
}): Promise<boolean> {
  const healRows =
    input.rows.length > 0 ? input.rows : healRowsFromScenarioIds(input.scenarioIds)

  try {
    const resolved = await resolveGoalMetricsForHealValidation({
      projectId: input.projectId,
      savedMetrics: [],
      rows: healRows,
      scenarioIds: input.scenarioIds,
      deployAllGoals: input.deployAllGoals === true,
      platform: input.platform,
    })
    return resolved.mergedAutoSelectable
  } catch {
    return false
  }
}

export type HealGoalsPlatform = "adobe_launch" | "gtm"

export async function ensureProjectGoalsForAdobeHeal(input: {
  projectId: number
  auditCategories: string[]
  scenarioIds: string[]
  rows: HealScenarioRow[]
  deployAllGoals?: boolean
  platform?: HealGoalsPlatform
}): Promise<Record<string, unknown>> {
  return ensureProjectGoalsForHeal({ ...input, platform: input.platform ?? "adobe_launch" })
}

export async function ensureProjectGoalsForGtmHeal(input: {
  projectId: number
  auditCategories: string[]
  scenarioIds: string[]
  rows: HealScenarioRow[]
  deployAllGoals?: boolean
}): Promise<Record<string, unknown>> {
  return ensureProjectGoalsForHeal({ ...input, platform: "gtm" })
}

async function ensureProjectGoalsForHeal(input: {
  projectId: number
  auditCategories: string[]
  scenarioIds: string[]
  rows: HealScenarioRow[]
  deployAllGoals?: boolean
  platform: HealGoalsPlatform
}): Promise<Record<string, unknown>> {
  await ensureHealInteractionMappingsLoaded()
  const healPlatform = input.platform
  const healRows =
    input.rows.length > 0 ? input.rows : healRowsFromScenarioIds(input.scenarioIds)
  const deployAllGoals = input.deployAllGoals === true

  const completeDetails = await ProjectsApi.getProjectCompleteDetails(input.projectId)
  let projectData = buildProjectDataFromPayload(completeDetails)
  const initialGoalsSnapshot = JSON.stringify(projectData.goals ?? [])

  const scopeCurrent = () =>
    scopeProjectGoalsForHeal(projectData, {
      deployAllGoals,
      scenarioIds: input.scenarioIds,
      rows: healRows,
    })

  const isFullyCovered = () =>
    healGoalsFullyCoverSelection(
      projectData,
      healRows,
      input.scenarioIds,
      deployAllGoals
    )

  if (isFullyCovered()) {
    return scopeCurrent()
  }

  const scopedGoals = scopeCurrent().goals
  const scopedMetricCount = countMetricsInGoalsTree(
    Array.isArray(scopedGoals) ? scopedGoals : []
  )
  const hadSavedMetrics = scopedMetricCount > 0

  const appendGoals = (newGoals: unknown[]) => {
    projectData = appendGoalsToProjectData(projectData, newGoals)
  }

  if (!hadSavedMetrics) {
    try {
      const goalDetails = await buildIndustryGoalDetails({
        projectId: input.projectId,
        healRows,
        deployAllGoals,
      })
      appendGoals(goalDetails.filter(Boolean) as unknown[])
    } catch {
      // continue to blueprint supplements
    }
  }

  const rowsNeedingObserved = healRowsNeedingObservedGoals(healRows)
  if (
    !isFullyCovered() &&
    healRowsHaveObservedDataLayerPushes(rowsNeedingObserved)
  ) {
    try {
      const generated = await generateObservedGoalsFromHealRows(rowsNeedingObserved)
      appendGoals(generated.goals)
    } catch {
      // best-effort
    }
  }

  if (!isFullyCovered()) {
    const contracts = extractContractsFromHealRows(healRows)
    if (contracts.length > 0) {
      try {
        const generated = await generateBlueprintGoalsFromContracts(contracts)
        appendGoals(generated.goals)
      } catch {
        // best-effort
      }
    }
  }

  if (
    !isFullyCovered() &&
    healSelectionIncludesInfrastructure(input.scenarioIds, healRows)
  ) {
    try {
      const generated = await generateInfrastructureBlueprintGoalsForHeal(
        input.scenarioIds,
        healPlatform
      )
      appendGoals(generated.goals)
    } catch {
      // best-effort
    }
  }

  if (!isFullyCovered() && healSelectionIncludesErrorPage(input.scenarioIds)) {
    try {
      const generated = await generateErrorPageBlueprintGoalsForHeal(
        input.scenarioIds,
        healPlatform
      )
      appendGoals(generated.goals)
    } catch {
      // best-effort
    }
  }

  if (!isFullyCovered()) {
    try {
      const generated = await generateBlueprintGoalsForUncoveredHealRows(
        healRows,
        extractGoalMetricsFromProject(scopeCurrent()),
        healPlatform
      )
      appendGoals(generated.goals)
    } catch {
      // best-effort
    }
  }

  if (!isFullyCovered()) {
    try {
      const generated = await generateBlueprintGoalsFromSyntheticFilterKeys(healRows, healPlatform)
      appendGoals(generated.goals)
    } catch {
      // best-effort
    }
  }

  if (!isFullyCovered()) {
    if (isAutoHealDeployPlatform(healPlatform) && healRowsHaveDeployableFilterKeys(healRows)) {
      return scopeCurrent()
    }
    throw new Error(
      "No deployable KPI metrics match the selected audit scenarios. Map additional KPIs in Define Goals, run a prescriptive audit, or broaden the heal selection."
    )
  }

  const goalsChanged = JSON.stringify(projectData.goals ?? []) !== initialGoalsSnapshot
  if (goalsChanged) {
    const project = await ProjectsApi.getProjectById(input.projectId)
    const saveResult = await saveProjectCompleteDetailsAction(input.projectId, {
      project_title: project.title || project.project_name || `Project ${input.projectId}`,
      goals: projectData.goals,
    })
    if (!saveResult.success) {
      throw new Error(
        saveResult.message || "Failed to save merged Define Goals for Auto Heal."
      )
    }
  }

  return scopeCurrent()
}

export async function loadProjectGoalsState(
  projectId: number,
  options?: {
    auditCategories?: string[]
    scenarioIds?: string[]
    rows?: HealScenarioRow[]
    deployAllGoals?: boolean
  }
): Promise<{
  goalsConfigured: boolean
  goalsAutoSelectable: boolean
  goalMetrics: GoalMetricSpec[]
  goalMetricsPayload: unknown
}> {
  const res = await ProjectsApi.getProjectCompleteDetails(projectId)
  const goalMetrics = extractGoalMetricsFromProject(res)
  const goalsConfigured = resolveGoalsConfiguredFromProjectData(res)

  let goalsAutoSelectable = false
  const scenarioIds = options?.scenarioIds || []
  const rows = options?.rows || []
  const auditCategories = options?.auditCategories || []
  const deployAllGoals = options?.deployAllGoals === true

  if (!goalsConfigured) {
    if (scenarioIds.length > 0 || rows.length > 0) {
      try {
        goalsAutoSelectable = await canAutoSelectGoalsForHeal({
          projectId,
          auditCategories,
          scenarioIds,
          rows,
          deployAllGoals,
        })
      } catch {
        goalsAutoSelectable = false
      }
    }
  } else if (scenarioIds.length > 0 || rows.length > 0) {
    try {
      const healedMetrics = listHealReadyGoalMetrics(goalMetrics)
      const healRows = rows.length > 0 ? rows : healRowsFromScenarioIds(scenarioIds)
      goalsAutoSelectable = healRowsCoveredByMetrics(healedMetrics, healRows, scenarioIds)
      if (!goalsAutoSelectable) {
        goalsAutoSelectable = await canAutoSelectGoalsForHeal({
          projectId,
          auditCategories,
          scenarioIds,
          rows,
          deployAllGoals,
        })
      }
    } catch {
      goalsAutoSelectable = false
    }
  }

  return {
    goalsConfigured,
    goalsAutoSelectable,
    goalMetrics,
    goalMetricsPayload: res,
  }
}
