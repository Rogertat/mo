/**
 * Canonical read model for Define Goals payloads saved via complete-details.
 * Instance-agnostic: resolves goals from any supported API envelope and reads
 * only explicit datalayer fields (no inferred event names).
 */

import {
  collectAllowedHealMetricIds,
  healRowsFromScenarioIds,
  normalizeTriggerType,
  type HealScenarioRow,
} from "@/lib/audit-heal-scenario-registry"
import { type GoalMetricSpec } from "@/lib/audit-interaction-utils"
import { PAGELOAD_CANONICAL } from "@/lib/adobe-trigger-types"

const GOALS_CONTAINER_KEYS = ["details", "project_data", "projectData"] as const

const EVENT_NAME_KEYS = [
  "datalayer_event_name",
  "event_datalayer_event_name",
] as const

const DATA_LAYER_PATH_KEYS = [
  "datalayer_path",
  "data_layer_path",
  "datalayer_paths",
  "data_layer_paths",
] as const

export type ResolvedProjectGoals = {
  goals: unknown[]
  /** True when a goals array was present on the payload (even if empty). */
  hasGoalsContainer: boolean
}

function asRecord(value: unknown): Record<string, unknown> | null {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null
  return value as Record<string, unknown>
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : []
}

/** Collect string paths from explicit datalayer path fields on a node. */
export function readDataLayerPaths(node: unknown): string[] {
  const record = asRecord(node)
  if (!record) return []

  const paths: string[] = []
  for (const key of DATA_LAYER_PATH_KEYS) {
    const raw = record[key]
    if (typeof raw === "string") {
      const trimmed = raw.trim()
      if (trimmed) paths.push(trimmed)
      continue
    }
    if (Array.isArray(raw)) {
      for (const entry of raw) {
        if (typeof entry === "string") {
          const trimmed = entry.trim()
          if (trimmed) paths.push(trimmed)
        }
      }
    }
  }
  return paths
}

/** Read explicit datalayer event name from metric or event nodes (no inference). */
export function readDataLayerEventName(...nodes: unknown[]): string {
  for (const node of nodes) {
    const record = asRecord(node)
    if (!record) continue
    for (const key of EVENT_NAME_KEYS) {
      const value = record[key]
      if (typeof value === "string" && value.trim()) {
        return value.trim()
      }
    }
  }
  return ""
}

/** Resolve goals[] from complete-details API envelopes across deployments. */
export function resolveProjectGoalsPayload(payload: unknown): ResolvedProjectGoals {
  const root = asRecord(payload)
  if (!root) {
    return { goals: [], hasGoalsContainer: false }
  }

  const containers: unknown[][] = []

  if (Array.isArray(root.goals)) {
    containers.push(root.goals)
  }

  for (const key of GOALS_CONTAINER_KEYS) {
    const nested = asRecord(root[key])
    if (nested && Array.isArray(nested.goals)) {
      containers.push(nested.goals)
    }
  }

  if (!containers.length) {
    return { goals: [], hasGoalsContainer: false }
  }

  const populated = containers.find((goals) => goals.length > 0)
  if (populated) {
    return { goals: populated, hasGoalsContainer: true }
  }

  return { goals: containers[0], hasGoalsContainer: true }
}

function buildDimensionSpecs(kpi: Record<string, unknown>) {
  return asArray(kpi.dimensions).map((dimension) => {
    const dim = asRecord(dimension)
    if (!dim) {
      return { name: "", datalayerPaths: [] as string[] }
    }

    const paths: string[] = []
    for (const evar of asArray(dim.evars)) {
      paths.push(...readDataLayerPaths(evar))
    }

    const name =
      typeof dim.dimension_name === "string"
        ? dim.dimension_name.trim()
        : typeof dim.name === "string"
          ? dim.name.trim()
          : ""

    return { name, datalayerPaths: paths }
  })
}

/** Flatten saved Define Goals into heal-ready metric specs. */
export function extractGoalMetricsFromProject(projectData: unknown): GoalMetricSpec[] {
  const { goals } = resolveProjectGoalsPayload(projectData)
  const out: GoalMetricSpec[] = []

  for (const goal of goals) {
    const goalRecord = asRecord(goal)
    if (!goalRecord) continue

    const goalName =
      typeof goalRecord.goal_name === "string"
        ? goalRecord.goal_name
        : typeof goalRecord.name === "string"
          ? goalRecord.name
          : ""

    for (const category of asArray(goalRecord.kpi_categories)) {
      const categoryRecord = asRecord(category)
      if (!categoryRecord) continue

      const kpiCategoryName =
        typeof categoryRecord.kpi_category_name === "string"
          ? categoryRecord.kpi_category_name
          : typeof categoryRecord.name === "string"
            ? categoryRecord.name
            : ""

      for (const kpi of asArray(categoryRecord.kpis)) {
        const kpiRecord = asRecord(kpi)
        if (!kpiRecord) continue

        const kpiName =
          typeof kpiRecord.kpi_name === "string"
            ? kpiRecord.kpi_name
            : typeof kpiRecord.name === "string"
              ? kpiRecord.name
              : ""

        const dimensionSpecs = buildDimensionSpecs(kpiRecord)

        for (const metric of asArray(kpiRecord.metrics)) {
          const metricRecord = asRecord(metric)
          if (!metricRecord) continue

          const metricName =
            typeof metricRecord.metric_name === "string"
              ? metricRecord.metric_name.trim()
              : typeof metricRecord.name === "string"
                ? metricRecord.name.trim()
                : ""

          const events = asArray(metricRecord.events)
          const eventPaths = events.flatMap((event) => readDataLayerPaths(event))
          const eventName = readDataLayerEventName(metricRecord, ...events)

          if (!eventName) continue

          const { triggerTypes, hasPageloadTrigger } = readMetricTriggerTypes(events)

          out.push({
            goalName,
            kpiCategoryName,
            kpiName,
            metricId: Number(metricRecord.metric_id ?? 0),
            metricName,
            eventName,
            dimensions: dimensionSpecs.filter((dimension) => dimension.name),
            eventPaths,
            hasPageloadTrigger,
            triggerTypes,
          })
        }
      }
    }
  }

  return out
}

/** True when saved Define Goals include at least one metric with datalayer_event_name. */
export function resolveGoalsConfiguredFromProjectData(projectData: unknown): boolean {
  return extractGoalMetricsFromProject(projectData).length > 0
}

export function collectMetricDataLayerPaths(metric: GoalMetricSpec): string[] {
  const paths = [
    ...metric.eventPaths,
    ...metric.dimensions.flatMap((dimension) => dimension.datalayerPaths),
  ]
  return paths
    .map((path) => String(path || "").trim())
    .filter(Boolean)
}

/** First segment of each data layer path (e.g. internalCampaign from internalCampaign.ctatext). */
export function collectMetricDataLayerPathRoots(metric: GoalMetricSpec): Set<string> {
  const roots = new Set<string>()
  for (const path of collectMetricDataLayerPaths(metric)) {
    const root = path.split(".")[0]?.trim().toLowerCase()
    if (root) roots.add(root)
  }
  return roots
}

export function metricHasHealableDataLayerContract(metric: GoalMetricSpec): boolean {
  return Boolean(String(metric.eventName || "").trim()) && collectMetricDataLayerPaths(metric).length > 0
}

/** Metrics that can deploy Adobe Launch rules without a site data layer push. */
export function metricHasAdobeDeployContract(metric: GoalMetricSpec): boolean {
  return Boolean(String(metric.eventName || "").trim())
}

export function listHealReadyGoalMetrics(metrics: GoalMetricSpec[]): GoalMetricSpec[] {
  return metrics.filter(metricHasHealableDataLayerContract)
}

export function listAdobeDeployReadyGoalMetrics(metrics: GoalMetricSpec[]): GoalMetricSpec[] {
  return metrics.filter(metricHasAdobeDeployContract)
}

/** Normalize complete-details API payload into the project_data shape used by deploy. */
export function buildProjectDataFromPayload(payload: unknown): Record<string, unknown> {
  const root = asRecord(payload)
  if (!root) return { goals: [] }

  const nestedDetails = asRecord(root.details)
  if (nestedDetails) {
    return { ...nestedDetails }
  }

  const nestedProjectData = asRecord(root.project_data) || asRecord(root.projectData)
  if (nestedProjectData) {
    return { ...nestedProjectData }
  }

  if (Array.isArray(root.goals)) {
    return { goals: root.goals }
  }

  return { ...root }
}

function readMetricTriggerTypes(events: unknown[]): {
  triggerTypes: Set<string>
  hasPageloadTrigger: boolean
} {
  const triggerTypes = new Set<string>()
  for (const event of events) {
    const eventRecord = asRecord(event)
    if (!eventRecord) continue
    const canonical = normalizeTriggerType(eventRecord.event_trigger_type)
    if (canonical) triggerTypes.add(canonical)
  }
  return {
    triggerTypes,
    hasPageloadTrigger: triggerTypes.has(PAGELOAD_CANONICAL),
  }
}

function metricRecordToSpec(
  metricRecord: Record<string, unknown>,
  context: {
    goalName: string
    kpiCategoryName: string
    kpiName: string
    dimensionSpecs: Array<{ name: string; datalayerPaths: string[] }>
  }
): GoalMetricSpec | null {
  const metricName =
    typeof metricRecord.metric_name === "string"
      ? metricRecord.metric_name.trim()
      : typeof metricRecord.name === "string"
        ? metricRecord.name.trim()
        : ""
  if (!metricName) return null

  const events = asArray(metricRecord.events)
  const eventPaths = events.flatMap((event) => readDataLayerPaths(event))
  const eventName = readDataLayerEventName(metricRecord, ...events)
  const { triggerTypes, hasPageloadTrigger } = readMetricTriggerTypes(events)

  return {
    goalName: context.goalName,
    kpiCategoryName: context.kpiCategoryName,
    kpiName: context.kpiName,
    metricId: Number(metricRecord.metric_id ?? 0),
    metricName,
    eventName,
    dimensions: context.dimensionSpecs.filter((dimension) => dimension.name),
    eventPaths,
    hasPageloadTrigger,
    triggerTypes,
  }
}

function listMetricSpecsFromGoals(goals: unknown[]): GoalMetricSpec[] {
  const specs: GoalMetricSpec[] = []

  for (const goal of goals) {
    const goalRecord = asRecord(goal)
    if (!goalRecord) continue

    const goalName =
      typeof goalRecord.goal_name === "string"
        ? goalRecord.goal_name
        : typeof goalRecord.name === "string"
          ? goalRecord.name
          : ""

    for (const category of asArray(goalRecord.kpi_categories)) {
      const categoryRecord = asRecord(category)
      if (!categoryRecord) continue

      const kpiCategoryName =
        typeof categoryRecord.kpi_category_name === "string"
          ? categoryRecord.kpi_category_name
          : typeof categoryRecord.name === "string"
            ? categoryRecord.name
            : ""

      for (const kpi of asArray(categoryRecord.kpis)) {
        const kpiRecord = asRecord(kpi)
        if (!kpiRecord) continue

        const kpiName =
          typeof kpiRecord.kpi_name === "string"
            ? kpiRecord.kpi_name
            : typeof kpiRecord.name === "string"
              ? kpiRecord.name
              : ""

        const dimensionSpecs = buildDimensionSpecs(kpiRecord)

        for (const metric of asArray(kpiRecord.metrics)) {
          const metricRecord = asRecord(metric)
          if (!metricRecord) continue
          const spec = metricRecordToSpec(metricRecord, {
            goalName,
            kpiCategoryName,
            kpiName,
            dimensionSpecs,
          })
          if (spec) specs.push(spec)
        }
      }
    }
  }

  return specs
}

export function countMetricsInGoalsTree(goals: unknown[]): number {
  let count = 0
  for (const goal of goals) {
    const goalRecord = asRecord(goal)
    if (!goalRecord) continue
    for (const category of asArray(goalRecord.kpi_categories)) {
      const categoryRecord = asRecord(category)
      if (!categoryRecord) continue
      for (const kpi of asArray(categoryRecord.kpis)) {
        const kpiRecord = asRecord(kpi)
        if (!kpiRecord) continue
        count += asArray(kpiRecord.metrics).length
      }
    }
  }
  return count
}

export type HealGoalsScopeContext = {
  deployAllGoals?: boolean
  rows?: HealScenarioRow[]
  scenarioIds?: string[]
}

/**
 * Scope saved Define Goals to metrics that match the heal selection.
 * Uses audit row / scenario_id matching (healRowMatchesMetricSpec), not name patterns.
 */
export function scopeProjectGoalsForHeal(
  projectData: Record<string, unknown>,
  context: HealGoalsScopeContext
): Record<string, unknown> {
  const deployAllGoals = context.deployAllGoals === true
  if (deployAllGoals) {
    return { ...projectData }
  }

  const goals = asArray(projectData.goals)
  if (!goals.length) {
    return { ...projectData, goals: [] }
  }

  const healRows =
    context.rows && context.rows.length > 0
      ? context.rows
      : healRowsFromScenarioIds(context.scenarioIds || [])

  if (healRows.length === 0) {
    return { ...projectData }
  }

  const metricSpecs = listMetricSpecsFromGoals(goals)
  const allowedMetricIds = collectAllowedHealMetricIds(
    metricSpecs,
    healRows,
    deployAllGoals
  )

  if (allowedMetricIds.size === 0) {
    return { ...projectData, goals: [] }
  }

  const scopedGoals = goals
    .map((goal) => {
      const goalRecord = asRecord(goal)
      if (!goalRecord) return null

      const kpiCategories = asArray(goalRecord.kpi_categories)
        .map((category) => {
          const categoryRecord = asRecord(category)
          if (!categoryRecord) return null

          const kpis = asArray(categoryRecord.kpis)
            .map((kpi) => {
              const kpiRecord = asRecord(kpi)
              if (!kpiRecord) return null

              const metrics = asArray(kpiRecord.metrics).filter((metric) => {
                const metricRecord = asRecord(metric)
                if (!metricRecord) return false
                const metricId = Number(metricRecord.metric_id ?? 0)
                return allowedMetricIds.has(metricId)
              })

              if (metrics.length === 0) return null
              return { ...kpiRecord, metrics }
            })
            .filter(Boolean)

          if (kpis.length === 0) return null
          return { ...categoryRecord, kpis }
        })
        .filter(Boolean)

      if (kpiCategories.length === 0) return null
      return { ...goalRecord, kpi_categories: kpiCategories }
    })
    .filter(Boolean)

  return { ...projectData, goals: scopedGoals }
}
