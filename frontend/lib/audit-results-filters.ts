import { asString } from "@/lib/as-string"
import {
  enrichAuditRow,
  getMistrackedDetailDisplay,
  readGapDetails,
  type GoalMetricSpec,
} from "@/lib/audit-interaction-utils"
import {
  extractSiteTrackingSignals,
  resolveHealPossibilityLabel,
  type HealConfidence,
} from "@/lib/audit-heal-possibility"
import {
  classifyRowHealChannel,
  ENV_CLASSIFY_LABEL,
  healChannelLabel,
} from "@/lib/audit-heal-channel"
import { resolveInteractionFilterKeySync } from "@/lib/audit-interaction-filter-taxonomy"
import { applyInfrastructureVisibility } from "@/lib/audit-infrastructure-rows"
import {
  formatActorLabel,
  healRecordStorageKey,
  isHealRecordReadyForRollback,
  type AuditHealRecord,
  type HealStatusEvent,
} from "@/lib/audit-heal-records"
import { scenarioStatusDisplayLabel } from "@/lib/scenario-status-display"
import { readExpectedContract, type TrackingContract } from "@/lib/tracking-contract"
import {
  rowMatchesTierFilters,
  type AuditTierMarkerKey,
  type TierScopeSource,
} from "@/lib/audit-tier-marker"

export type DiscoveryMode = "off" | "inventory_only" | "prescriptive"

export function readPrescriptiveField<T = unknown>(
  row: Record<string, unknown>,
  field: "gap_code" | "expected_contract" | "observed_contract" | "prescriptive_mode"
): T | null {
  const topLevel = row[field]
  if (topLevel !== undefined && topLevel !== null) {
    return topLevel as T
  }
  const meta = row.element_metadata
  if (meta && typeof meta === "object" && !Array.isArray(meta)) {
    const nested = (meta as Record<string, unknown>)[field]
    if (nested !== undefined && nested !== null) {
      return nested as T
    }
  }
  return null
}

export function formatGapCodeLabel(gapCode: string): string {
  return gapCode
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ")
}

export type JohariFilter =
  | "all"
  | "open"
  | "blind"
  | "hiddenUnknown"
  | "orphan"

export type AuditResultsRowFilters = {
  healStatus: string
  healUser: string
  issueType: string
  healChannels: string[]
  interactionTypes: string[]
  tiers: AuditTierMarkerKey[]
  healFrom: string
  healTo: string
  searchText: string
}

export type AuditTableRow = {
  key: string
  iterationIndex: number
  category: string
  scenario_id?: string
  scenario_title?: string
  status: string
  details: string
  raw_details: string
  evidence: unknown[]
  recommendation: string
  interactionType: string
  interactionFilterKey: string | null
  issueTypeLabel: string
  healPossibilityLabel: string | null
  healChannelLabel: string | null
  healConfidence: HealConfidence
  interaction: string
  metadata: string
  gap_code?: string | null
  expected_contract?: TrackingContract | null
  prescriptive_mode?: boolean
  element_metadata?: Record<string, unknown> | null
  gap_details?: unknown[]
  observed_contract?: Record<string, unknown> | null
  /** Backend-stamped (AEP engine): false = no heal recipe exists, hide Auto Heal Now. */
  heal_supported?: boolean
}

export type RowHealState = "none" | "active" | "rolled_back"

export function defaultAuditResultsRowFilters(): AuditResultsRowFilters {
  return {
    healStatus: "all",
    healUser: "all",
    issueType: "all",
    healChannels: [],
    interactionTypes: [],
    tiers: [],
    healFrom: "",
    healTo: "",
    searchText: "",
  }
}

export function isRowFiltersActive(filters: AuditResultsRowFilters): boolean {
  return (
    filters.healStatus !== "all" ||
    filters.healUser !== "all" ||
    filters.issueType !== "all" ||
    filters.healChannels.length > 0 ||
    filters.interactionTypes.length > 0 ||
    (filters.tiers?.length ?? 0) > 0 ||
    Boolean(filters.healFrom) ||
    Boolean(filters.healTo) ||
    Boolean(filters.searchText.trim())
  )
}

/** Ensures healFrom is never after healTo (e.g. stale or pasted filter state). */
export function normalizeHealDateRange(
  healFrom: string,
  healTo: string
): { healFrom: string; healTo: string } {
  if (healFrom && healTo && healFrom > healTo) {
    return { healFrom: healTo, healTo: healFrom }
  }
  return { healFrom, healTo }
}

/** Applies a From/To edit and keeps the range chronologically valid. */
export function applyHealDateRangeChange(
  current: Pick<AuditResultsRowFilters, "healFrom" | "healTo">,
  field: "healFrom" | "healTo",
  value: string
): Pick<AuditResultsRowFilters, "healFrom" | "healTo"> {
  let healFrom = field === "healFrom" ? value : current.healFrom
  let healTo = field === "healTo" ? value : current.healTo

  if (healFrom && healTo && healFrom > healTo) {
    if (field === "healFrom") {
      healTo = healFrom
    } else {
      healFrom = healTo
    }
  }

  return { healFrom, healTo }
}

function iterationMatchesJohariFilter(rawStatus: string, johariFilter: JohariFilter): boolean {
  const status = asString(rawStatus).toUpperCase()
  // Not Present (INFO): selected interaction was checked but no control exists on this page.
  // Keep those out of the audit results table entirely — Overview and Johari quadrants only
  // list interactions that were present (Accurate / Mistracked / Dark Data / Unutilized).
  if (status === "INFO") return false
  if (johariFilter === "all") return true
  if (johariFilter === "open") return status === "PASS"
  if (johariFilter === "blind") return status === "WARN"
  if (johariFilter === "hiddenUnknown") return status === "FAIL"
  if (johariFilter === "orphan") return status === "ORPHAN"
  return true
}

export function buildIssueRowKey(
  category: string,
  scenarioId: string | undefined,
  scenarioTitle: string | undefined,
  iterationIndex: number
): string {
  const cat = asString(category) || "category"
  const scenarioPart =
    asString(scenarioId) ||
    asString(scenarioTitle) ||
    "row"
  return `${cat}::${scenarioPart}::${iterationIndex}`
}

export function buildUrlGroupTableRows(
  ug: { url?: string; allCategories?: unknown[] },
  johariFilter: JohariFilter,
  goalMetrics: GoalMetricSpec[],
  auditType: string
): AuditTableRow[] {
  const url = asString(ug?.url)
  const rows: AuditTableRow[] = []
  const siteSignals = extractSiteTrackingSignals(
    ug as { allCategories?: Array<{ iterations?: Record<string, unknown>[] }> }
  )

  ;((ug.allCategories ?? []) as Array<{ category?: string; iterations?: unknown[] }>).forEach(
    (cat) => {
      const catName = asString(cat?.category)
      ;((cat.iterations ?? []) as Array<Record<string, unknown>>).forEach((it, idx) => {
        const status = asString(it?.status)
        if (!iterationMatchesJohariFilter(status, johariFilter)) return

        const scenarioId = it.scenario_id as string | undefined
        const scenarioTitle = it.scenario_title as string | undefined
        const key = buildIssueRowKey(catName, scenarioId, scenarioTitle, idx)
        const issueTypeLabel = scenarioStatusDisplayLabel(status)
        const interactionFilterKey =
          it.interaction_filter_key === null || it.interaction_filter_key === undefined
            ? null
            : asString(it.interaction_filter_key) || null
        const elementMetadata =
          it.element_metadata && typeof it.element_metadata === "object"
            ? (it.element_metadata as Record<string, unknown>)
            : undefined
        const gapCode =
          (it.gap_code as string | undefined) ??
          (elementMetadata?.gap_code as string | undefined) ??
          null
        const expectedContract =
          readExpectedContract({
            expected_contract:
              (it.expected_contract as Record<string, unknown> | undefined) ||
              (elementMetadata?.expected_contract as Record<string, unknown> | undefined),
            interaction_filter_key: it.interaction_filter_key as string | undefined,
          }) ?? null
        const prescriptiveMode = Boolean(
          it.prescriptive_mode ?? elementMetadata?.prescriptive_mode ?? false
        )
        const resolvedFilterKey =
          interactionFilterKey ??
          resolveInteractionFilterKeySync(scenarioId, elementMetadata)
        const gapDetails = readGapDetails({
          gap_details: it.gap_details as unknown[] | undefined,
          element_metadata: elementMetadata,
        })
        const observedContract =
          readPrescriptiveField<Record<string, unknown>>(it, "observed_contract") ||
          (elementMetadata?.observed_contract as Record<string, unknown> | undefined) ||
          null
        const healPossibility = resolveHealPossibilityLabel({
          status,
          gap_code: gapCode,
          observed_contract: observedContract,
          siteSignals,
        })
        const healChannel =
          ENV_CLASSIFY_LABEL &&
          (status === "FAIL" || status === "WARN" || status === "ORPHAN")
            ? healChannelLabel(
                classifyRowHealChannel(
                  {
                    scenario_id: scenarioId,
                    gap_code: gapCode,
                    observed_contract: observedContract,
                    element_metadata: elementMetadata,
                    status,
                  },
                  siteSignals
                )
              )
            : null
        const enriched = enrichAuditRow(
          {
            scenario_id: scenarioId,
            scenario_title: scenarioTitle,
            category: catName,
            status,
            details: asString(it.details),
            ui_details: it.ui_details as string | undefined,
            evidence: Array.isArray(it.evidence) ? it.evidence : [],
            recommendation: asString(it.recommendation),
            source_url: url,
            interaction_filter_key: resolvedFilterKey ?? undefined,
            element_metadata: elementMetadata,
            expected_contract: expectedContract ?? undefined,
            observed_contract: observedContract ?? undefined,
            prescriptive_mode: prescriptiveMode,
            gap_code: gapCode,
            gap_details: gapDetails.length ? gapDetails : undefined,
          },
          url,
          goalMetrics,
          auditType,
          issueTypeLabel
        )

        rows.push({
          key,
          iterationIndex: idx,
          category: catName,
          scenario_id: scenarioId,
          scenario_title: scenarioTitle,
          status,
          details: getMistrackedDetailDisplay(
            scenarioId,
            it.ui_details as string | undefined,
            it.details as string | undefined,
            it.recommendation as string | undefined,
            status,
            gapDetails,
            observedContract,
            elementMetadata,
            scenarioTitle,
            Array.isArray(it.evidence) ? (it.evidence as string[]) : undefined,
            auditType
          ),
          raw_details: asString(it.details),
          evidence: Array.isArray(it.evidence) ? it.evidence : [],
          recommendation: asString(it.recommendation),
          interactionType: enriched.interactionType,
          interactionFilterKey: resolvedFilterKey,
          issueTypeLabel: enriched.issueType,
          healPossibilityLabel: healPossibility.label,
          healChannelLabel: healChannel,
          healConfidence: healPossibility.confidence,
          interaction: enriched.interaction,
          metadata: enriched.metadata,
          gap_code: gapCode,
          expected_contract: expectedContract,
          prescriptive_mode: prescriptiveMode,
          element_metadata: elementMetadata ?? null,
          gap_details: gapDetails.length ? gapDetails : undefined,
          observed_contract: observedContract,
          heal_supported:
            typeof it.heal_supported === "boolean" ? it.heal_supported : undefined,
        })
      })
    }
  )

  return rows
}

export function getRowHealRecord(
  healRecords: Record<string, AuditHealRecord>,
  url: string,
  rowKey: string
): AuditHealRecord | undefined {
  return healRecords[healRecordStorageKey(url, rowKey)]
}

export function getRowHealState(record?: AuditHealRecord): RowHealState {
  if (!record) return "none"
  if (isHealRecordReadyForRollback(record)) return "active"
  if (record.rolledBack) return "rolled_back"
  const history = record.history ?? []
  if (history.length === 0) return "none"
  const sorted = [...history].sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()
  )
  if (sorted[0]?.action === "rolled_back") return "rolled_back"
  if (sorted.some((event) => event.action === "healed")) return "rolled_back"
  return "none"
}

function eventActorKey(event: HealStatusEvent): string {
  return formatActorLabel({
    email: event.userEmail,
    name: event.userName,
    role: event.userRole,
  })
}

function eventDateInRange(
  iso: string,
  healFrom: string,
  healTo: string
): boolean {
  const eventDay = iso.slice(0, 10)
  if (healFrom && eventDay < healFrom) return false
  if (healTo && eventDay > healTo) return false
  return true
}

function historyMatchesUser(
  history: HealStatusEvent[],
  healUser: string,
  healFrom: string,
  healTo: string
): boolean {
  return history.some((event) => {
    if (healUser !== "all" && eventActorKey(event) !== healUser) return false
    if ((healFrom || healTo) && !eventDateInRange(event.at, healFrom, healTo)) return false
    return true
  })
}

function matchesHealChannelFilter(
  row: AuditTableRow,
  healChannels: string[]
): boolean {
  if (!ENV_CLASSIFY_LABEL || healChannels.length === 0) return true
  const channelLabel = row.healChannelLabel
  return Boolean(channelLabel && healChannels.includes(channelLabel))
}

function matchesHealStatusFilter(
  healStatus: string,
  healState: RowHealState,
  history: HealStatusEvent[]
): boolean {
  if (healStatus === "all") return true
  if (healStatus === "none") return healState === "none"
  if (healStatus === "active") return healState === "active"
  if (healStatus === "rolled_back") return healState === "rolled_back"
  if (healStatus === "healed") {
    return history.some((event) => event.action === "healed")
  }
  return true
}

function matchesHealHistoryFilters(
  filters: AuditResultsRowFilters,
  history: HealStatusEvent[]
): boolean {
  if (filters.healUser === "all" && !filters.healFrom && !filters.healTo) {
    return true
  }
  const { healFrom, healTo } = normalizeHealDateRange(
    filters.healFrom,
    filters.healTo
  )
  return historyMatchesUser(history, filters.healUser, healFrom, healTo)
}

function matchesAuditRowSearch(
  row: AuditTableRow,
  searchText: string
): boolean {
  const search = searchText.trim().toLowerCase()
  if (!search) return true
  const haystack = [
    row.details,
    row.raw_details,
    row.scenario_title,
    row.scenario_id,
    row.category,
    row.interaction,
    row.metadata,
    row.issueTypeLabel,
    row.healChannelLabel,
  ]
    .map((value) => asString(value).toLowerCase())
    .join(" ")
  return haystack.includes(search)
}

export function rowMatchesAuditResultsFilters(
  row: AuditTableRow,
  filters: AuditResultsRowFilters,
  healRecords: Record<string, AuditHealRecord>,
  url: string,
  tierAudit?: TierScopeSource
): boolean {
  if (filters.issueType !== "all" && row.issueTypeLabel !== filters.issueType) {
    return false
  }
  if (!matchesHealChannelFilter(row, filters.healChannels)) return false
  if (
    filters.interactionTypes.length > 0 &&
    !filters.interactionTypes.includes(row.interactionType)
  ) {
    return false
  }
  if (!rowMatchesTierFilters(row, filters.tiers ?? [], tierAudit)) return false

  const record = getRowHealRecord(healRecords, url, row.key)
  const healState = getRowHealState(record)
  const history = record?.history ?? []

  if (!matchesHealStatusFilter(filters.healStatus, healState, history)) return false
  if (!matchesHealHistoryFilters(filters, history)) return false
  if (!matchesAuditRowSearch(row, filters.searchText)) return false
  return true
}

export function filterAuditTableRows(
  rows: AuditTableRow[],
  filters: AuditResultsRowFilters,
  healRecords: Record<string, AuditHealRecord>,
  url: string,
  tierAudit?: TierScopeSource
): AuditTableRow[] {
  if (!isRowFiltersActive(filters)) return rows
  return rows.filter((row) =>
    rowMatchesAuditResultsFilters(row, filters, healRecords, url, tierAudit)
  )
}

export function collectInteractionTypes(rows: AuditTableRow[]): string[] {
  return [...new Set(rows.map((row) => row.interactionType).filter(Boolean))].sort((a, b) =>
    a.localeCompare(b)
  )
}

export function collectIssueTypes(rows: AuditTableRow[]): string[] {
  return [...new Set(rows.map((row) => row.issueTypeLabel).filter(Boolean))].sort((a, b) =>
    a.localeCompare(b)
  )
}

const HEAL_CHANNEL_LABEL_ORDER = [
  "Launch heal",
  "CMS fix",
  "Embed fix",
  "CMS + Launch",
]

export function orderHealChannelLabels(labels: Iterable<string>): string[] {
  if (!ENV_CLASSIFY_LABEL) return []
  const present = new Set(labels)
  return HEAL_CHANNEL_LABEL_ORDER.filter((label) => present.has(label))
}

export function collectHealChannels(rows: AuditTableRow[]): string[] {
  if (!ENV_CLASSIFY_LABEL) return []
  return orderHealChannelLabels(
    rows.map((row) => row.healChannelLabel).filter(Boolean) as string[]
  )
}

export function collectHealUsers(healRecords: Record<string, AuditHealRecord>): string[] {
  const users = new Set<string>()
  Object.values(healRecords).forEach((record) => {
    ;(record.history ?? []).forEach((event) => {
      const label = eventActorKey(event)
      if (label && label !== "Unknown user") users.add(label)
    })
  })
  return [...users].sort((a, b) => a.localeCompare(b))
}

export function isHealableAuditStatus(rawStatus: string): boolean {
  const u = asString(rawStatus).toUpperCase()
  return u === "FAIL" || u === "WARN"
}

export type HealableIssueEntry = {
  url: string
  key: string
  row: {
    key: string
    category: string
    scenario_id?: string
    scenario_title?: string
    source_url?: string
    details?: string
    status?: string
    evidence?: string[]
    recommendation?: string
    expected_contract?: Record<string, unknown> | null
    observed_contract?: Record<string, unknown> | null
    interaction_filter_key?: string | null
    gap_code?: string | null
    prescriptive_mode?: boolean
    element_metadata?: Record<string, unknown>
  }
}

export function applyInteractionScopeVisibility(
  rows: AuditTableRow[],
  interactionScope: readonly string[] | undefined
): AuditTableRow[] {
  if (!interactionScope?.length) return rows
  const allowed = new Set(
    interactionScope.map((key) => asString(key)).filter(Boolean)
  )
  if (!allowed.size) return rows
  return rows.filter((row) => {
    const key = asString(row.interactionFilterKey)
    return Boolean(key) && allowed.has(key)
  })
}

export function applyAuditRowVisibility(
  rows: AuditTableRow[],
  options: {
    showInfrastructureIssues?: boolean
    interactionScope?: readonly string[]
  }
): AuditTableRow[] {
  const { showInfrastructureIssues = false, interactionScope } = options
  return applyInteractionScopeVisibility(
    applyInfrastructureVisibility(rows, showInfrastructureIssues),
    interactionScope
  )
}

/** Healable rows (FAIL/WARN) after Johari gate, infrastructure toggle, and active row filters.
 * Also keeps PASS/Accurate rows that still have an active heal deploy (rollback-ready).
 */
export function healableRowsInFilterScope(
  ug: { url?: string; allCategories?: unknown[] },
  johariFilter: JohariFilter,
  rowFilters: AuditResultsRowFilters,
  healRecords: Record<string, AuditHealRecord>,
  goalMetrics: GoalMetricSpec[],
  auditType: string,
  showInfrastructureIssues = false,
  interactionScope?: readonly string[],
  deployPlatform?: string,
  tierAudit?: TierScopeSource
): AuditTableRow[] {
  const url = asString(ug?.url)
  const allRows = applyAuditRowVisibility(
    buildUrlGroupTableRows(ug, johariFilter, goalMetrics, auditType),
    { showInfrastructureIssues, interactionScope }
  )
  const filteredRows = filterAuditTableRows(allRows, rowFilters, healRecords, url, tierAudit)
  return filteredRows.filter((row) => {
    if (isHealableAuditStatus(row.status)) return true
    const record = healRecords[healRecordStorageKey(url, row.key)]
    // Adobe post-heal verification flips FAIL → PASS (Accurate). Keep those rows
    // selectable for rollback until the heal is rolled back.
    if (isHealRecordReadyForRollback(record, deployPlatform)) return true
    // After rollback, PASS/Accurate rows must stay visible so Auto Heal returns.
    if (
      record?.rolledBack &&
      (record.history ?? []).some((event) => event.action === "healed")
    ) {
      return true
    }
    return false
  })
}

/** Rows selectable for heal across all URL groups, respecting Johari + row filters. */
export function collectHealableIssueEntries(
  urlGroups: ReadonlyArray<{ url?: string; allCategories?: unknown[] }>,
  johariFilter: JohariFilter,
  rowFilters: AuditResultsRowFilters,
  healRecords: Record<string, AuditHealRecord>,
  goalMetrics: GoalMetricSpec[],
  auditType: string,
  showInfrastructureIssues = false,
  interactionScope?: readonly string[],
  deployPlatform?: string,
  tierAudit?: TierScopeSource
): ReadonlyArray<HealableIssueEntry> {
  const entries: HealableIssueEntry[] = []

  urlGroups.forEach((ug) => {
    const url = asString(ug?.url)
    if (!url) return
    healableRowsInFilterScope(
      ug,
      johariFilter,
      rowFilters,
      healRecords,
      goalMetrics,
      auditType,
      showInfrastructureIssues,
      interactionScope,
      deployPlatform,
      tierAudit
    ).forEach((row) => {
      entries.push({
        url,
        key: row.key,
        row: {
          key: row.key,
          category: row.category,
          scenario_id: row.scenario_id,
          scenario_title: row.scenario_title,
          source_url: url,
          details: row.details,
          status: row.status,
          evidence: row.evidence as string[],
          recommendation: row.recommendation,
          expected_contract: row.expected_contract ?? null,
          observed_contract: row.observed_contract ?? null,
          interaction_filter_key: row.interactionFilterKey ?? null,
          gap_code: row.gap_code ?? null,
          prescriptive_mode: row.prescriptive_mode,
          // Phase 3: the element's address must ride into the heal request — dropping it
          // here silently degraded every Select-All heal to one grouped rule.
          element_metadata: row.element_metadata ?? undefined,
        },
      })
    })
  })

  return entries
}

export function summarizeHealStates(
  rows: AuditTableRow[],
  healRecords: Record<string, AuditHealRecord>,
  url: string
): { none: number; active: number; rolledBack: number; healed: number } {
  let none = 0
  let active = 0
  let rolledBack = 0
  let healed = 0

  rows.forEach((row) => {
    const record = getRowHealRecord(healRecords, url, row.key)
    const state = getRowHealState(record)
    if (state === "none") none += 1
    if (state === "active") active += 1
    if (state === "rolled_back") rolledBack += 1
    if ((record?.history ?? []).some((event) => event.action === "healed")) healed += 1
  })

  return { none, active, rolledBack, healed }
}

export type JohariCountBucket = {
  total: number
  open: number
  blind: number
  hiddenUnknown: number
  orphan: number
}

/** Johari quadrant counts using the same scope/infrastructure visibility as the results table. */
export function computeJohariCountsFromUrlGroups(
  urlGroups: ReadonlyArray<{ url?: string; allCategories?: unknown[] }>,
  options: {
    goalMetrics: GoalMetricSpec[]
    auditType: string
    showInfrastructureIssues?: boolean
    interactionScope?: readonly string[]
  }
): JohariCountBucket {
  const {
    goalMetrics,
    auditType,
    showInfrastructureIssues = false,
    interactionScope,
  } = options

  const counts: JohariCountBucket = {
    total: 0,
    open: 0,
    blind: 0,
    hiddenUnknown: 0,
    orphan: 0,
  }

  urlGroups.forEach((ug) => {
    const rows = applyAuditRowVisibility(
      buildUrlGroupTableRows(ug, "all", goalMetrics, auditType),
      { showInfrastructureIssues, interactionScope }
    )
    rows.forEach((row) => {
      const status = asString(row.status).toUpperCase()
      if (status === "PASS") counts.open += 1
      else if (status === "WARN") counts.blind += 1
      else if (status === "FAIL") counts.hiddenUnknown += 1
      else if (status === "ORPHAN") counts.orphan += 1
    })
    counts.total += rows.length
  })

  return counts
}
