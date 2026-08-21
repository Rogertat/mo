"use client"

import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react"
import {
  AlertCircle,
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  ArrowUpDown,
  Calendar,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  FileText,
  Filter,
  LayoutGrid,
  Loader2,
  RotateCcw,
  Search,
  ThumbsUp,
  AlertTriangle,
  EyeOff,
} from "lucide-react"
import { ProjectPagination } from "@/components/project-pagination"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { AuditPlatformIcon } from "@/components/ui/audit-platform-icon"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
import { normalizeAuditUrl } from "@/lib/audit-url-normalize"
import {
  AuditApiService,
  type AnalyticsPresenceAudit,
  type WebsiteMenuLabelNode,
  type WebsiteMenuLabelUrls,
  type WebsiteMenuPageResult,
  type WebsiteMenuResults,
  type WebsiteMenuUrlScenario,
} from "@/lib/audit-api"
import {
  dedupeWebsiteMenuScenarios,
  fetchMergedWebsiteMenuLabelUrls,
  mergeWebsiteMenuLabelUrls,
  mergeWebsiteMenuPageResults,
  scenarioDedupeKey,
  scenarioPlatformLabel,
  scenarioPlatformKey,
  type PlatformAuditSource,
} from "@/lib/merge-website-menu-results"
import {
  buildHealStatusDisplayEvent,
  healRecordStorageKey,
  isHealRecordReadyForRollback,
  type AuditHealRecord,
} from "@/lib/audit-heal-records"
import {
  AuditHealHistoryProvider,
  AuditHealStatusCell,
} from "@/components/audit-heal-status-cell"
import type { DeployProgressSnapshot } from "@/components/gtm-deploy-progress-dialog"
import type { RollbackProgressSnapshot } from "@/components/aep-rollback-progress-dialog"
import { useRegionalTime } from "@/context/regional-time-context"
import { absentIfBlank, fallbackText, firstString } from "@/lib/as-string"
import {
  enrichAuditRow,
  getMistrackedDetailDisplay,
  type AuditRowContext,
} from "@/lib/audit-interaction-utils"
import {
  formatAuditElapsedLabel,
  resolveAuditElapsedSeconds,
} from "@/lib/format-audit-duration"
import {
  AUDIT_TIER_MARKER_KEYS,
  AUDIT_TIER_MARKERS,
  displayInteractionTypeName,
  emptyIssueTierCounts,
  getInteractionScopeMode,
  interactionKeyAliases,
  interactionKeyForTierLookup,
  isTierBasedAudit,
  markerForTierKey,
  moveInteractionKeyBetweenTiers,
  readInteractionScopeByTier,
  resolveInteractionTierMarker,
  withDisplayTierScope,
  type AuditTierMarkerKey,
  type IssueTierCounts,
  type IssueTierDisplayKey,
  type TierScopeSource,
} from "@/lib/audit-tier-marker"
import {
  InteractionTierMarker,
  InteractionTierSwitcher,
  IssueTierCountLines,
} from "@/components/interaction-tier-marker"
import {
  fetchInteractionCatalog,
  loadAuditInteractionCatalog,
  moveInteractionToTier,
} from "@/lib/interaction-management"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import { getFilterKeyLabelSync } from "@/lib/audit-interaction-filter-taxonomy"
import { getStoredUserRole, isAdminRole } from "@/lib/user-roles"
import { toast } from "@/components/ui/use-toast"
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"

const RESULT_TABLE_PAGE_SIZE_OPTIONS = [10, 25, 50, 100] as const
const DEFAULT_RESULT_TABLE_PAGE_SIZE = 10

function useTablePagination<T>(items: readonly T[], resetKey: string) {
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(DEFAULT_RESULT_TABLE_PAGE_SIZE)

  useEffect(() => {
    setCurrentPage(1)
  }, [resetKey])

  const totalCount = items.length
  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize) || 1)
  const pageSafe = Math.min(Math.max(1, currentPage), totalPages)
  const start = (pageSafe - 1) * pageSize

  const onPageSizeChange = useCallback((size: number) => {
    setPageSize(size)
    setCurrentPage(1)
  }, [])

  return {
    currentPage: pageSafe,
    pageSize,
    totalCount,
    totalPages,
    pageItems: items.slice(start, start + pageSize),
    onPageChange: setCurrentPage,
    onPageSizeChange,
  }
}

function ResultTablePagination({
  currentPage,
  totalPages,
  totalCount,
  pageSize,
  onPageChange,
  onPageSizeChange,
  className,
}: Readonly<{
  currentPage: number
  totalPages: number
  totalCount: number
  pageSize: number
  onPageChange: (page: number) => void
  onPageSizeChange: (pageSize: number) => void
  className?: string
}>) {
  if (totalCount <= 0) return null
  return (
    <div className={cn("px-1 py-2", className)}>
      <ProjectPagination
        currentPage={currentPage}
        totalPages={totalPages}
        totalCount={totalCount}
        pageSize={pageSize}
        pageSizeOptions={RESULT_TABLE_PAGE_SIZE_OPTIONS}
        onPageChange={onPageChange}
        onPageSizeChange={onPageSizeChange}
      />
    </div>
  )
}

type PagesPanelState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; data: WebsiteMenuLabelUrls }

function markInlinePagesPanelReady(
  key: string,
  data: WebsiteMenuLabelUrls
): (current: Record<string, PagesPanelState>) => Record<string, PagesPanelState> {
  return (current) => {
    if (current[key]?.status !== "loading") return current
    return { ...current, [key]: { status: "ready", data } }
  }
}

function markInlinePagesPanelError(
  key: string,
  message: string
): (current: Record<string, PagesPanelState>) => Record<string, PagesPanelState> {
  return (current) => {
    if (current[key]?.status !== "loading") return current
    return { ...current, [key]: { status: "error", message } }
  }
}

export type WebsiteMenuHealActions = {
  readonly healRecords?: Record<string, AuditHealRecord>
  readonly deployConfigured?: boolean
  readonly isEditorUser?: boolean
  readonly isViewerUser?: boolean
  readonly hasProject?: boolean
  readonly connectDisabledTitle?: string
  readonly deployPlatform?: string
  /** True while a heal deploy/request is starting or polling in the background. */
  readonly healRunning?: boolean
  readonly activeHealRowKeys?: readonly string[]
  readonly deploySnapshot?: DeployProgressSnapshot | null
  readonly onOpenDeployProgress?: () => void
  readonly rollingBackRowKey?: string | null
  readonly activeRollbackRowKeys?: readonly string[]
  readonly rollbackSnapshot?: RollbackProgressSnapshot | null
  readonly onOpenRollbackProgress?: () => void
  readonly onRequestHeal?: (args: {
    url: string
    categories: string[]
    rows: Array<{
      category?: string
      scenario_id?: string
      scenario_title?: string
      interaction_type?: string
      details?: string
      status?: string
      evidence?: string[]
      recommendation?: string
      interaction_filter_key?: string | null
      element_metadata?: Record<string, unknown> | null
      expected_contract?: Record<string, unknown> | null
      observed_contract?: Record<string, unknown> | null
      gap_code?: string | null
      source_url?: string
    }>
    rowKeys: string[]
  }) => void
  readonly onRequestRollback?: (
    storageKey: string,
    rowContext?: { scenario_title?: string; details?: string }
  ) => void
  readonly onRequestBulkRollback?: (storageKeys: string[]) => void
}

const ROLLBACK_BUTTON_CLASS =
  "h-7 max-w-full border-amber-200 px-2 text-[11px] font-medium text-amber-800 hover:bg-amber-50 hover:text-amber-900 disabled:opacity-50"

function menuRollbackProgressUi(opts: {
  failed: boolean
  done: boolean
  progress: number
}): { label: string; borderClass: string; fillClass: string } {
  if (opts.failed) {
    return {
      label: "Failed",
      borderClass: "border-red-500 text-red-700",
      fillClass: "bg-red-100",
    }
  }
  if (opts.done) {
    return {
      label: "Done",
      borderClass: "border-emerald-600 text-emerald-700",
      fillClass: "bg-emerald-100",
    }
  }
  return {
    label: `${opts.progress}%`,
    borderClass: "border-amber-600 text-amber-800",
    fillClass: "bg-amber-100",
  }
}

function menuDeployProgressUi(opts: {
  failed: boolean
  cancelled: boolean
  done: boolean
  progress: number
  hasSnapshot: boolean
}): { label: string; borderClass: string; fillClass: string } {
  if (opts.failed) {
    return {
      label: "Failed",
      borderClass: "border-red-500 text-red-700",
      fillClass: "bg-red-100",
    }
  }
  if (opts.cancelled) {
    return {
      label: "Cancelled",
      borderClass: "border-slate-400 text-slate-700",
      fillClass: "bg-slate-100",
    }
  }
  if (opts.done) {
    return {
      label: "Done",
      borderClass: "border-emerald-600 text-emerald-700",
      fillClass: "bg-emerald-100",
    }
  }
  return {
    label:
      opts.hasSnapshot && opts.progress > 0
        ? `${opts.progress}%`
        : "Background running",
    borderClass: "border-green-600 text-green-700",
    fillClass: "bg-green-100",
  }
}

const AUTO_HEAL_BUTTON_CLASS =
  "h-7 max-w-full border-green-600 px-2 text-[11px] font-medium text-green-600 hover:bg-green-50 hover:text-green-700 disabled:opacity-50"

const PAGE_TOOLBAR_ROW_CLASS = "relative flex h-9 w-full items-stretch gap-2 sm:w-auto"

const PAGE_TOOLBAR_CONTROL_CLASS =
  "box-border h-full min-h-0 max-h-full py-0 text-[13px] leading-none rounded-md"

const BULK_HEAL_BUTTON_CLASS =
  "h-8 border-green-600 px-3 text-xs font-semibold text-green-700 hover:bg-green-50 hover:text-green-800 disabled:opacity-50"

const BULK_ROLLBACK_BUTTON_CLASS =
  "h-8 border-amber-600 px-3 text-xs font-semibold text-amber-800 hover:bg-amber-50 hover:text-amber-900 disabled:opacity-50"

const MENU_TABLE_HEAD_CLASS =
  "overflow-hidden px-2.5 py-2 text-left text-[11px] font-bold text-black text-ellipsis whitespace-nowrap"

const MENU_TABLE_CELL_CLASS = "min-w-0 px-2.5 py-1.5 text-center text-[11px]"

type MenuSortColumn =
  | "menu_item"
  | "urls"
  | "interactions"
  | "accurate"
  | "mistracked"
  | "dark_data"
  | "unutilized"

type ScenarioSortColumn =
  | "interaction_type"
  | "issue_type"
  | "metadata"
  | "detail"
  | "technical_fix"

type SortDirection = "asc" | "desc"

function compareText(a: string, b: string): number {
  return a.localeCompare(b, undefined, { sensitivity: "base", numeric: true })
}

function compareSortValues(
  av: string | number,
  bv: string | number,
  direction: SortDirection
): number {
  const cmp =
    typeof av === "number" && typeof bv === "number"
      ? av - bv
      : compareText(String(av), String(bv))
  return direction === "asc" ? cmp : -cmp
}

function menuNodeSortValue(
  node: WebsiteMenuLabelNode,
  column: MenuSortColumn
): string | number {
  if (column === "menu_item") return String(node.label ?? "")
  if (column === "urls") return Number(node.urls) || 0
  if (column === "interactions") return Number(node.interactions) || 0
  if (column === "accurate") return Number(node.accurate) || 0
  if (column === "mistracked") return Number(node.mistracked) || 0
  if (column === "dark_data") return Number(node.dark_data) || 0
  return Number(node.unutilized) || 0
}

function sortMenuNodes(
  nodes: WebsiteMenuLabelNode[],
  column: MenuSortColumn,
  direction: SortDirection
): WebsiteMenuLabelNode[] {
  const sorted = [...nodes].sort((a, b) =>
    compareSortValues(menuNodeSortValue(a, column), menuNodeSortValue(b, column), direction)
  )
  return sorted.map((node) => ({
    ...node,
    children: node.children?.length
      ? sortMenuNodes(node.children, column, direction)
      : node.children,
  }))
}

type MenuIssueStateFilter = "accurate" | "mistracked" | "dark_data" | "unutilized"

const MENU_ISSUE_STATE_FILTERS: ReadonlyArray<{
  value: MenuIssueStateFilter
  label: string
}> = [
  { value: "accurate", label: "Accurate" },
  { value: "mistracked", label: "Mistracked" },
  { value: "dark_data", label: "Dark Data" },
  { value: "unutilized", label: "Unutilized" },
]

function menuNodeHasIssueState(
  node: WebsiteMenuLabelNode,
  state: MenuIssueStateFilter
): boolean {
  if (state === "accurate") return (Number(node.accurate) || 0) > 0
  if (state === "mistracked") return (Number(node.mistracked) || 0) > 0
  if (state === "dark_data") return (Number(node.dark_data) || 0) > 0
  return (Number(node.unutilized) || 0) > 0
}

function menuNodeMatchesSearch(node: WebsiteMenuLabelNode, query: string): boolean {
  if (!query) return true
  const label = String(node.label ?? "").toLowerCase()
  const subtitle = String(node.subtitle ?? "").toLowerCase()
  return label.includes(query) || subtitle.includes(query)
}

function menuNodeMatchesStates(
  node: WebsiteMenuLabelNode,
  states: readonly MenuIssueStateFilter[]
): boolean {
  if (states.length === 0) return true
  return states.some((state) => menuNodeHasIssueState(node, state))
}

function filterMenuNodesByState(
  nodes: WebsiteMenuLabelNode[],
  states: readonly MenuIssueStateFilter[]
): WebsiteMenuLabelNode[] {
  if (states.length === 0) return nodes
  return nodes.flatMap((node) => {
    const children = filterMenuNodesByState(node.children ?? [], states)
    if (menuNodeMatchesStates(node, states) || children.length > 0) {
      return [{ ...node, children }]
    }
    return []
  })
}

function filterMenuNodes(
  nodes: WebsiteMenuLabelNode[],
  searchQuery: string,
  states: readonly MenuIssueStateFilter[]
): WebsiteMenuLabelNode[] {
  const query = searchQuery.trim().toLowerCase()
  if (!query && states.length === 0) return nodes

  return nodes.flatMap((node) => {
    const selfSearch = menuNodeMatchesSearch(node, query)
    const selfState = menuNodeMatchesStates(node, states)
    const filteredChildren = filterMenuNodes(node.children ?? [], searchQuery, states)

    if (selfSearch && selfState) {
      const children =
        filteredChildren.length > 0
          ? filteredChildren
          : filterMenuNodesByState(node.children ?? [], states)
      return [{ ...node, children }]
    }
    if (filteredChildren.length > 0) {
      return [{ ...node, children: filteredChildren }]
    }
    return []
  })
}

function collectExpandableKeys(nodes: WebsiteMenuLabelNode[]): string[] {
  const keys: string[] = []
  for (const node of nodes) {
    if (node.children?.length) {
      keys.push(node.key)
      keys.push(...collectExpandableKeys(node.children))
    }
  }
  return keys
}

function scenarioTypeLabel(scenario: WebsiteMenuUrlScenario): string {
  const key = interactionKeyForTierLookup(scenario)
  if (key) {
    const catalog = getFilterKeyLabelSync(key)
    if (catalog && catalog !== key) return catalog
  }
  return displayInteractionTypeName(scenario)
}

function scenarioSortValue(
  scenario: WebsiteMenuUrlScenario,
  column: ScenarioSortColumn,
  display?: { metadata: string; detail: string; technicalFix: string }
): string {
  if (column === "interaction_type") return scenarioTypeLabel(scenario)
  if (column === "issue_type") return String(scenario.issue_type ?? "")
  if (column === "technical_fix") {
    return display?.technicalFix
      ? display.technicalFix
      : String(
          scenario.technical_fix
            ? scenario.technical_fix
            : scenario.recommendation ?? ""
        )
  }
  if (column === "detail") {
    return display?.detail
      ? display.detail
      : String(scenario.details ? scenario.details : scenario.detail ?? "")
  }
  return display?.metadata ? display.metadata : String(scenario.metadata ?? "")
}

function SortableTh({
  label,
  column,
  activeColumn,
  direction,
  onSort,
  className,
  align = "left",
}: Readonly<{
  label: string
  column: string
  activeColumn: string | null
  direction: SortDirection
  onSort: (column: string) => void
  className?: string
  align?: "left" | "center"
}>) {
  const active = activeColumn === column
  return (
    <th className={cn(MENU_TABLE_HEAD_CLASS, align === "center" && "text-center", className)}>
      <button
        type="button"
        className={cn(
          "inline-flex max-w-full items-center gap-1 overflow-hidden text-ellipsis text-[13px] font-bold text-black",
          align === "center" && "w-full justify-center"
        )}
        onClick={() => onSort(column)}
        title={`Sort by ${label}`}
      >
        {label}
        {!active && <ArrowUpDown className="ml-1 h-3.5 w-3.5 shrink-0 text-gray-400" />}
        {active && direction === "asc" && (
          <ArrowUp className="ml-1 h-3.5 w-3.5 shrink-0 text-black" />
        )}
        {active && direction === "desc" && (
          <ArrowDown className="ml-1 h-3.5 w-3.5 shrink-0 text-black" />
        )}
      </button>
    </th>
  )
}

function scenarioRowKey(
  scenario: WebsiteMenuUrlScenario,
  pageUrl: string
): string {
  const platform =
    scenario.element_metadata && typeof scenario.element_metadata === "object"
      ? String(scenario.element_metadata.analytics_platform ?? "").trim()
      : ""
  const prefix = platform ? `${platform}::` : ""
  return `${prefix}${scenarioDedupeKey(scenario, pageUrl)}`
}

function resolveScenarioDisplayType(
  scenario: WebsiteMenuUrlScenario,
  auditType: string,
  deployPlatform: string | undefined,
  showPlatformColumn: boolean
): string {
  if (!showPlatformColumn) {
    return firstString(auditType, deployPlatform)
  }
  const meta =
    scenario.element_metadata && typeof scenario.element_metadata === "object"
      ? scenario.element_metadata
      : {}
  return String(meta.analytics_platform ?? auditType ?? deployPlatform ?? "")
}

function scenarioCategory(scenario: WebsiteMenuUrlScenario): string {
  return firstString(
    scenario.interaction_filter_key,
    interactionKeyForTierLookup(scenario),
    scenarioTypeLabel(scenario),
    scenario.issue_type,
    "issue"
  )
}

function scenarioInteractionLabel(scenario: WebsiteMenuUrlScenario): string {
  return (
    scenarioTypeLabel(scenario) ||
    String(scenario.scenario_title ?? "").trim() ||
    String(scenario.tracking_event ?? "").trim()
  )
}

function healRowFromScenario(scenario: WebsiteMenuUrlScenario, pageUrl: string) {
  const category = scenarioCategory(scenario)
  const interactionLabel = scenarioInteractionLabel(scenario)
  return {
    category,
    scenario_id: scenario.scenario_id,
    scenario_title: firstString(interactionLabel, scenario.tracking_event),
    interaction_type: absentIfBlank(scenarioTypeLabel(scenario)),
    details: absentIfBlank(
      firstString(scenario.detail, scenario.details, scenario.issue_type)
    ),
    status: scenario.status,
    evidence: scenario.evidence,
    recommendation: absentIfBlank(String(scenario.recommendation ?? "")),
    interaction_filter_key: scenario.interaction_filter_key ?? null,
    gap_code: scenario.gap_code ?? null,
    expected_contract: scenario.expected_contract ?? null,
    observed_contract: scenario.observed_contract ?? null,
    element_metadata: scenario.element_metadata ?? null,
    source_url: pageUrl,
  }
}

function scoreChipClass(score: number | null, overallStatus?: string | null): {
  label: string
  bg: string
  text: string
} {
  const status = String(overallStatus ?? "").toUpperCase()
  if (status === "CANCELLED" || status === "CANCELED") {
    return { label: "Cancelled", bg: "bg-[#EF6C00]", text: "text-white" }
  }
  if (status === "FAILED" || status === "ERROR") {
    return { label: "Failed", bg: "bg-[#C62828]", text: "text-white" }
  }
  if (score == null || !Number.isFinite(score)) {
    return { label: fallbackText(status, "—"), bg: "bg-[#4B5563]", text: "text-white" }
  }
  if (score >= 90) return { label: "Excellent", bg: "bg-[#198754]", text: "text-white" }
  if (score >= 75) return { label: "Good", bg: "bg-[#2E7D32]", text: "text-white" }
  if (score >= 60) return { label: "Fair", bg: "bg-[#EF6C00]", text: "text-white" }
  if (score >= 40) return { label: "Poor", bg: "bg-[#E65100]", text: "text-white" }
  return { label: "Critical", bg: "bg-[#C62828]", text: "text-white" }
}

function getArcPath(startAngle: number, endAngle: number): string {
  const start = ((startAngle - 180) * Math.PI) / 180
  const end = ((endAngle - 180) * Math.PI) / 180
  const x1 = 120 + 90 * Math.cos(start)
  const y1 = 110 + 90 * Math.sin(start)
  const x2 = 120 + 90 * Math.cos(end)
  const y2 = 110 + 90 * Math.sin(end)
  const large = endAngle - startAngle > 180 ? 1 : 0
  return `M ${x1} ${y1} A 90 90 0 ${large} 1 ${x2} ${y2}`
}

function healthScoreStrokeColor(score: number): string {
  if (score >= 75) return "#198754"
  if (score >= 60) return "#EF6C00"
  return "#C62828"
}

function formatCount(value: number | null | undefined): string {
  const n = Number(value ?? 0)
  if (!Number.isFinite(n)) return "0"
  return n.toLocaleString("en-US")
}

const TREE_COL_PX = 20

const TREE_LINE_COLOR = "#CBD5E1"

const TREE_DOTTED_VERTICAL = `repeating-linear-gradient(
  to bottom,
  ${TREE_LINE_COLOR} 0,
  ${TREE_LINE_COLOR} 2px,
  transparent 2px,
  transparent 5px
)`
const TREE_DOTTED_HORIZONTAL = `repeating-linear-gradient(
  to right,
  ${TREE_LINE_COLOR} 0,
  ${TREE_LINE_COLOR} 2px,
  transparent 2px,
  transparent 5px
)`

/** Indent guides in one coordinate space so elbows meet the vertical cleanly. */
function MenuTreeLines({
  depth,
  isLast,
  continueFlags,
}: Readonly<{
  depth: number
  isLast: boolean
  continueFlags: boolean[]
}>) {
  if (depth <= 0) return null

  return (
    <div
      className="pointer-events-none absolute inset-y-0 left-0 overflow-visible"
      style={{ width: depth * TREE_COL_PX }}
      aria-hidden
    >
      {Array.from({ length: depth }).map((_, level) => {
        const isElbow = level === depth - 1
        const showGuide = isElbow || Boolean(continueFlags[level])
        if (!showGuide) return null

        const x = level * TREE_COL_PX + TREE_COL_PX / 2 - 0.5

        return (
          <div key={`tree-${level}`}>
            <div
              className="absolute w-px"
              style={{
                left: x,
                top: 0,
                height: isElbow && isLast ? "50%" : "100%",
                backgroundImage: TREE_DOTTED_VERTICAL,
              }}
            />
            {isElbow ? (
              <div
                className="absolute h-px"
                style={{
                  left: x,
                  top: "50%",
                  // Reach into the chevron column so the branch meets the label area
                  width: TREE_COL_PX / 2 + 12,
                  backgroundImage: TREE_DOTTED_HORIZONTAL,
                }}
              />
            ) : null}
          </div>
        )
      })}
    </div>
  )
}

function pageTitleFromUrl(url: string): string {
  try {
    const parsed = new URL(url)
    const parts = parsed.pathname.split("/").filter(Boolean)
    const last = parts[parts.length - 1]
    if (!last) return fallbackText(parsed.hostname, "Home")
    return last
      .replace(/[-_]+/g, " ")
      .replace(/\.[a-z0-9]+$/i, "")
      .split(" ")
      .filter(Boolean)
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(" ")
  } catch {
    const raw = String(url).split("/").filter(Boolean).pop() ?? url
    return raw.replace(/[-_]+/g, " ")
  }
}

function pagePathFromUrl(url: string): string {
  try {
    const parsed = new URL(url)
    return fallbackText(parsed.pathname, "/")
  } catch {
    return url
  }
}

function issueTypeTextClass(issueType: string | null | undefined): string {
  const t = String(issueType ?? "").toLowerCase()
  if (t.includes("accurate") || t.includes("observed")) return "text-[#198754]"
  if (t.includes("mistrack") || t.includes("dark")) return "text-[#C62828]"
  if (t.includes("unutil")) return "text-[#3B82F6]"
  return "text-[#202124]"
}

function toTitleCaseStatus(status: string | null | undefined): string {
  const raw = String(status ?? "").trim()
  if (!raw) return "—"
  return raw
    .toLowerCase()
    .split(/[\s_]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ")
}

function scenarioAuditRowContext(
  scenario: WebsiteMenuUrlScenario,
  pageUrl: string
): AuditRowContext {
  return {
    scenario_id: scenario.scenario_id,
    scenario_title: scenario.scenario_title,
    category: scenario.category ?? undefined,
    status: scenario.status,
    details: scenario.details ? scenario.details : scenario.detail ? scenario.detail : undefined,
    ui_details: scenario.ui_details ? scenario.ui_details : undefined,
    evidence: scenario.evidence,
    recommendation: scenario.recommendation
      ? scenario.recommendation
      : scenario.technical_fix
        ? scenario.technical_fix
        : undefined,
    source_url: scenario.source_url ? scenario.source_url : pageUrl,
    interaction_filter_key: scenario.interaction_filter_key,
    element_metadata: scenario.element_metadata,
    expected_contract: scenario.expected_contract,
    observed_contract: scenario.observed_contract,
    prescriptive_mode: Boolean(scenario.prescriptive_mode),
    gap_code: scenario.gap_code,
    gap_details: scenario.gap_details ?? undefined,
  }
}

function nonemptyDetailText(value: unknown): string {
  const text = String(value ?? "").trim()
  if (!text || text === "—" || text === "-" || /^not applicable$/i.test(text)) {
    return ""
  }
  return text
}

function isRawBeaconText(text: string): boolean {
  const lowered = text.trim().toLowerCase()
  return lowered.startsWith("http://") || lowered.startsWith("https://")
}

function isAccurateStatus(status: unknown): boolean {
  return ["PASS", "PASSED", "SUCCESS"].includes(String(status ?? "").trim().toUpperCase())
}

function readableDetailText(value: unknown, accurate: boolean): string {
  const text = nonemptyDetailText(value)
  if (!text) return ""
  if (accurate && isRawBeaconText(text)) return ""
  return text
}

function controlLabelFromScenario(scenario: WebsiteMenuUrlScenario): string {
  const meta = scenario.element_metadata
  if (meta && typeof meta === "object") {
    for (const key of [
      "control_label",
      "interaction_label",
      "display_label",
      "cta_label",
      "label",
    ] as const) {
      const value = nonemptyDetailText(meta[key])
      if (value) return value
    }
  }
  return nonemptyDetailText(scenario.interaction_type)
}

function platformBeaconLabel(
  scenario: WebsiteMenuUrlScenario,
  auditType: string
): string {
  const type = String(auditType ?? "").toLowerCase()
  if (type.includes("aep") || type.includes("websdk")) return "AEP"
  if (type.includes("launch") || type.includes("adobe")) return "Adobe Analytics"
  if (type === "gtm" || type.includes("gtm")) return "GTM/GA4"

  const blob = [scenario.scenario_id, scenario.scenario_title, scenario.category]
    .map((part) => String(part ?? ""))
    .join(" ")
    .toLowerCase()
  if (blob.includes("aep") || blob.includes("websdk")) return "AEP"
  if (blob.includes("launch") || blob.includes("adobe")) return "Adobe Analytics"
  return "GTM/GA4"
}

function websiteMenuDetailFallback(
  scenario: WebsiteMenuUrlScenario,
  auditType: string
): string {
  const status = String(scenario.status ?? "").trim().toUpperCase()
  const filterKey = String(scenario.interaction_filter_key ?? "")
    .trim()
    .toLowerCase()
  const scenarioId = String(scenario.scenario_id ?? "").trim().toLowerCase()
  const blob = `${filterKey} ${scenarioId} ${scenario.interaction_type ?? ""}`.toLowerCase()
  const isPageLoad =
    filterKey === "page_load" ||
    filterKey === "page_view" ||
    blob.includes("page_load") ||
    blob.includes("page_view")
  const label = controlLabelFromScenario(scenario)
  const beacon = platformBeaconLabel(scenario, auditType)
  const usableLabel = label && label !== "—" ? label : ""

  if (isPageLoad) {
    if (status === "FAIL" || status === "FAILED") {
      return `No ${beacon} page view beacon observed after load.`
    }
    if (status === "PASS" || status === "PASSED" || status === "SUCCESS") {
      return `${beacon} page view beacon observed.`
    }
    if (status === "WARN") {
      return `${beacon} page view was observed, but the payload is incomplete.`
    }
  }

  if (status === "FAIL" || status === "FAILED") {
    if (usableLabel) return `No ${beacon} beacon observed after '${usableLabel}'.`
    return `No ${beacon} beacon observed after this interaction.`
  }
  if (status === "PASS" || status === "PASSED" || status === "SUCCESS") {
    if (usableLabel) return `${beacon} beacon observed after '${usableLabel}'.`
    return `${beacon} beacon observed after this interaction.`
  }
  if (status === "WARN" && usableLabel) {
    return `${beacon} tracking after '${usableLabel}' does not match the expected event.`
  }
  return ""
}

function evidenceDetailText(evidence: unknown): string {
  if (!Array.isArray(evidence)) return ""
  for (const item of evidence) {
    const text = nonemptyDetailText(item)
    if (!text) continue
    if (text.startsWith("__METADATA_") || text.startsWith("{") || text.startsWith("[")) {
      continue
    }
    return text
  }
  return ""
}

function isTagScanScenario(scenario: WebsiteMenuUrlScenario): boolean {
  const meta = scenario.element_metadata
  return Boolean(meta && typeof meta === "object" && meta.tag_scan === true)
}

function scenarioDisplayFields(
  scenario: WebsiteMenuUrlScenario,
  pageUrl: string,
  auditType: string
): { metadata: string; detail: string; technicalFix: string; technicalFixAvailable: boolean } {
  const ctx = scenarioAuditRowContext(scenario, pageUrl)
  const enriched = enrichAuditRow(
    ctx,
    pageUrl,
    [],
    auditType,
    String(scenario.issue_type ?? "")
  )
  if (isTagScanScenario(scenario)) {
    return {
      metadata: enriched.metadata,
      detail: "",
      technicalFix: enriched.technicalFix,
      technicalFixAvailable: enriched.technicalFixAvailable,
    }
  }
  const accurate = isAccurateStatus(scenario.status)
  const rawDetail = readableDetailText(
    scenario.ui_details
      ? scenario.ui_details
      : scenario.details
        ? scenario.details
        : scenario.detail,
    accurate
  )
  const formattedDetail = readableDetailText(
    getMistrackedDetailDisplay(
      scenario.scenario_id ? scenario.scenario_id : scenario.interaction_filter_key,
      scenario.ui_details ? scenario.ui_details : undefined,
      scenario.details ? scenario.details : scenario.detail ? scenario.detail : undefined,
      scenario.recommendation ? scenario.recommendation : undefined,
      scenario.status,
      scenario.gap_details ?? undefined,
      scenario.observed_contract,
      scenario.element_metadata,
      scenario.scenario_title,
      scenario.evidence,
      auditType
    ),
    accurate
  )
  const detail =
    formattedDetail ||
    rawDetail ||
    (accurate ? "" : evidenceDetailText(scenario.evidence)) ||
    websiteMenuDetailFallback(scenario, auditType) ||
    "—"
  return {
    metadata: enriched.metadata,
    detail,
    technicalFix: enriched.technicalFix,
    technicalFixAvailable: enriched.technicalFixAvailable,
  }
}

function ClampedCell({
  value,
  empty = "—",
}: Readonly<{ value: string; empty?: string }>) {
  const text = String(value ?? "").trim()
  if (!text || text === "—" || /^not applicable$/i.test(text)) {
    return <span className="text-[#9AA0A6]">{text || empty}</span>
  }
  return (
    <TooltipProvider delayDuration={200}>
      <Tooltip>
        <TooltipTrigger asChild>
          <div className="line-clamp-6 min-w-0 w-full cursor-help whitespace-pre-wrap break-words text-center text-[11px] leading-snug text-[#374151]">
            {text}
          </div>
        </TooltipTrigger>
        <TooltipContent
          side="top"
          collisionPadding={16}
          className="z-[80] max-w-2xl p-3 text-xs bg-gray-900 text-white"
        >
          <p className="whitespace-pre-wrap">{text}</p>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  )
}

function isNotPresentScenario(
  scenario: Pick<WebsiteMenuUrlScenario, "status" | "issue_type">
): boolean {
  const status = String(scenario.status ?? "").trim().toUpperCase()
  const issueType = String(scenario.issue_type ?? "").trim().toLowerCase()
  return status === "INFO" || issueType === "not present"
}

function shouldShowScenarioTechnicalFix(scenario: WebsiteMenuUrlScenario): boolean {
  const status = String(scenario.status ?? "").toUpperCase()
  if (status === "PASS" || status === "PASSED" || status === "SUCCESS") return false
  if (isNotPresentScenario(scenario)) return false
  const issue = String(scenario.issue_type ?? "").toLowerCase()
  if (issue.includes("accurate")) return false
  return true
}

/** True when the Technical Fix column would show real fix text (not "—"). */
function scenarioHasHealableTechnicalFix(
  scenario: WebsiteMenuUrlScenario,
  pageUrl: string,
  displayType: string
): boolean {
  if (!shouldShowScenarioTechnicalFix(scenario)) return false
  const display = scenarioDisplayFields(scenario, pageUrl, displayType)
  return Boolean(display.technicalFixAvailable && String(display.technicalFix || "").trim())
}

type PendingInteractionTierMove = {
  interactionKey: string
  interactionLabel: string
  fromTierKey: AuditTierMarkerKey
  toTierKey: IssueTierDisplayKey
}

async function findDomainTierCatalogEntry(
  interactionKey: string,
  fromTierKey: string
) {
  const aliases = interactionKeyAliases(interactionKey)
  const searchOrder = [fromTierKey, "tier_1", "tier_2", "tier_3", "not_applicable"]
  const seen = new Set<string>()
  for (const tierKey of searchOrder) {
    const cleaned = String(tierKey || "").trim().toLowerCase()
    if (!cleaned || seen.has(cleaned)) continue
    seen.add(cleaned)
    const catalog = await fetchInteractionCatalog({
      profileType: "domain",
      tierKey: cleaned,
    })
    const entry = catalog.interactions.find((row) =>
      aliases.includes(String(row.interaction_key || "").trim().toLowerCase())
    )
    if (entry) return entry
  }
  return null
}

type ScenarioTableEntry = {
  scenario: WebsiteMenuUrlScenario
  index: number
  rowKey: string
}

function isHealableScenarioStatus(status: string): boolean {
  const u = status.toUpperCase()
  return u === "FAIL" || u === "WARN" || u === "FAILED"
}

function healBlockedTitle(
  healRunning: boolean,
  hasProject: boolean,
  deployConfigured: boolean,
  isEditorUser: boolean,
  connectTitle: string
): string | undefined {
  if (healRunning) return "Auto Heal is already running in the background"
  if (!hasProject) return "Link this audit to a project before using Auto Heal"
  if (!deployConfigured && !isEditorUser) return connectTitle
  return undefined
}

function rollbackBlockedTitle(
  rollbackRunning: boolean,
  hasProject: boolean,
  deployConfigured: boolean,
  isEditorUser: boolean,
  connectTitle: string
): string | undefined {
  if (rollbackRunning) return "A rollback is already running in the background"
  if (!hasProject) return "Link this audit to a project before using Rollback"
  if (!deployConfigured && !isEditorUser) return connectTitle
  return undefined
}

function scenarioMatchesTableFilters(
  scenario: WebsiteMenuUrlScenario,
  opts: {
    query: string
    issueTypeFilters: string[]
    statusFilters: string[]
    interactionTypeFilters: string[]
    tierFilters: AuditTierMarkerKey[]
    showTierMarkers: boolean
    mergedAudit: TierScopeSource
    pageUrl: string
    displayType: string
  }
): boolean {
  if (isNotPresentScenario(scenario)) return false
  if (opts.issueTypeFilters.length > 0) {
    const issueType = String(scenario.issue_type ?? "").trim()
    if (!opts.issueTypeFilters.includes(issueType)) return false
  }
  if (opts.statusFilters.length > 0) {
    const status = String(scenario.status ?? "").trim()
    if (!opts.statusFilters.includes(status)) return false
  }
  if (opts.interactionTypeFilters.length > 0) {
    const interactionType = scenarioTypeLabel(scenario)
    if (!opts.interactionTypeFilters.includes(interactionType)) return false
  }
  if (opts.showTierMarkers && opts.tierFilters.length > 0) {
    const marker = resolveInteractionTierMarker(
      opts.mergedAudit,
      interactionKeyForTierLookup(scenario)
    )
    if (!marker || !opts.tierFilters.includes(marker.key)) return false
  }
  if (!opts.query) return true
  const display = scenarioDisplayFields(scenario, opts.pageUrl, opts.displayType)
  const haystack = [
    scenarioTypeLabel(scenario),
    scenario.interaction_type,
    scenario.tracking_event,
    scenario.scenario_title,
    scenario.issue_type,
    scenario.status,
    display.metadata,
    display.detail,
    display.technicalFix,
    scenario.metadata,
    scenario.details,
    scenario.detail,
    scenario.technical_fix,
    scenario.recommendation,
  ]
    .map((value) => String(value ?? "").toLowerCase())
    .join(" ")
  return haystack.includes(opts.query)
}

function pinTotalsRow(
  rows: WebsiteMenuLabelNode[],
  totalsKey: string | undefined,
  sortFn?: (rest: WebsiteMenuLabelNode[]) => WebsiteMenuLabelNode[]
): WebsiteMenuLabelNode[] {
  if (!totalsKey) return sortFn ? sortFn(rows) : rows
  const totalsRow = rows.find((row) => row.key === totalsKey) ?? null
  const rest = rows.filter((row) => row.key !== totalsKey)
  const nextRest = sortFn ? sortFn(rest) : rest
  return totalsRow ? [{ ...totalsRow, children: [] }, ...nextRest] : nextRest
}

function useLiveInteractionScopeByTier(
  audit: AnalyticsPresenceAudit | null | undefined
): Record<string, string[]> | null {
  const [liveByTier, setLiveByTier] = useState<Record<string, string[]> | null>(null)

  useEffect(() => {
    if (getInteractionScopeMode(audit) === "default") {
      setLiveByTier(null)
      return
    }
    const technical = audit?.technical_details
    const stored =
      technical && typeof technical === "object"
        ? technical.interaction_scope_by_tier
        : null
    const hasStored =
      stored != null && typeof stored === "object" && Object.keys(stored).length > 0
    if (hasStored) {
      setLiveByTier(null)
      return
    }
    const selected = (
      technical &&
      typeof technical === "object" &&
      Array.isArray(technical.interaction_scope_tier_keys) &&
      technical.interaction_scope_tier_keys.length > 0
        ? technical.interaction_scope_tier_keys
        : [...AUDIT_TIER_MARKER_KEYS]
    )
      .map((key) => String(key ?? "").trim())
      .filter(Boolean)
    let cancelled = false
    void loadAuditInteractionCatalog("tier", selected)
      .then((loaded) => {
        if (!cancelled) setLiveByTier(loaded.byTier)
      })
      .catch(() => {
        if (!cancelled) setLiveByTier(null)
      })
    return () => {
      cancelled = true
    }
  }, [audit])

  return liveByTier
}

function MenuProgressFillButton({
  progress,
  failed,
  cancelled = false,
  done,
  onClick,
  title,
  kind,
  hasSnapshot = true,
}: Readonly<{
  progress: number
  failed: boolean
  cancelled?: boolean
  done: boolean
  onClick?: () => void
  title: string
  kind: "deploy" | "rollback"
  hasSnapshot?: boolean
}>) {
  const ui =
    kind === "rollback"
      ? menuRollbackProgressUi({ failed, done, progress })
      : menuDeployProgressUi({ failed, cancelled, done, progress, hasSnapshot })
  const finished = failed || cancelled || done
  const showSpinner =
    kind === "rollback" ? !failed && !done : !failed && !cancelled && !done
  return (
    <button
      type="button"
      onClick={onClick}
      title={title}
      className={cn(
        "relative mx-auto h-7 w-full max-w-[7.75rem] overflow-hidden rounded-md border text-xs font-medium tabular-nums transition-colors",
        ui.borderClass
      )}
    >
      <span
        aria-hidden
        className={cn(
          "absolute inset-y-0 left-0 transition-[width] duration-300",
          ui.fillClass
        )}
        style={{
          width: `${Math.min(100, Math.max(progress, finished ? 100 : 8))}%`,
        }}
      />
      <span className="relative z-10 inline-flex items-center gap-1.5">
        {showSpinner ? (
          <Loader2
            className={cn(
              "h-3 w-3 animate-spin",
              kind === "rollback" ? "text-amber-700" : undefined
            )}
          />
        ) : null}
        {ui.label}
      </span>
    </button>
  )
}

function rollbackNowTitle(opts: {
  rollbackRunning: boolean
  isSelected: boolean
  hasProject: boolean
  deployConfigured: boolean
  isEditorUser: boolean
  connectTitle: string
}): string {
  if (opts.rollbackRunning) return "A rollback is already running in the background"
  if (!opts.isSelected) return "Select this issue first to enable Rollback"
  if (!opts.hasProject) return "Link this audit to a project before using Rollback"
  if (!opts.deployConfigured) return opts.connectTitle
  if (opts.isEditorUser) {
    return "Ask an admin to remove what Auto Heal created for this issue"
  }
  return "Roll back Auto Heal for this issue"
}

function healNowTitle(opts: {
  healBusy: boolean
  isSelected: boolean
  hasProject: boolean
  deployConfigured: boolean
  isEditorUser: boolean
  connectTitle: string
}): string {
  if (opts.healBusy) return "Auto Heal is already running in the background"
  if (!opts.isSelected) return "Select this issue first to enable Auto Heal"
  if (!opts.hasProject) return "Link this audit to a project before using Auto Heal"
  if (!opts.deployConfigured) return opts.connectTitle
  return opts.isEditorUser ? "File an Auto Heal request" : "Auto Heal this issue"
}

function MenuScenarioAutoHealCell({
  showHeal,
  showRollback,
  isSelected,
  storageKey,
  scenario,
  index,
  rowKey,
  rowHealBusy,
  deploySnapshot,
  isRowRollbackInProgress,
  rollbackSnapshot,
  deployConfigured,
  isEditorUser,
  hasProject,
  healRunning,
  rollbackRunning,
  rollingBackRowKey,
  connectTitle,
  onOpenDeployProgress,
  onOpenRollbackProgress,
  onRequestRollback,
  onRequestHeal,
}: Readonly<{
  showHeal: boolean
  showRollback: boolean
  isSelected: boolean
  storageKey: string
  scenario: WebsiteMenuUrlScenario
  index: number
  rowKey: string
  rowHealBusy: boolean
  deploySnapshot: DeployProgressSnapshot | null
  isRowRollbackInProgress: boolean
  rollbackSnapshot: RollbackProgressSnapshot | null
  deployConfigured: boolean
  isEditorUser: boolean
  hasProject: boolean
  healRunning: boolean
  rollbackRunning: boolean
  rollingBackRowKey: string | null
  connectTitle: string
  onOpenDeployProgress?: () => void
  onOpenRollbackProgress?: () => void
  onRequestRollback?: WebsiteMenuHealActions["onRequestRollback"]
  onRequestHeal: (entry: ScenarioTableEntry) => void
}>) {
  if (
    rowHealBusy &&
    !(deploySnapshot?.done || deploySnapshot?.failed || deploySnapshot?.cancelled)
  ) {
    return (
      <MenuProgressFillButton
        kind="deploy"
        progress={Math.round(deploySnapshot?.progress ?? 0)}
        failed={Boolean(deploySnapshot?.failed)}
        cancelled={Boolean(deploySnapshot?.cancelled)}
        done={Boolean(deploySnapshot?.done)}
        hasSnapshot={Boolean(deploySnapshot)}
        onClick={onOpenDeployProgress}
        title="Click to view deployment details"
      />
    )
  }
  if (isRowRollbackInProgress && !rollbackSnapshot?.done) {
    return (
      <MenuProgressFillButton
        kind="rollback"
        progress={Math.round(rollbackSnapshot?.progress ?? 0)}
        failed={Boolean(rollbackSnapshot?.failed)}
        done={Boolean(rollbackSnapshot?.done)}
        onClick={onOpenRollbackProgress}
        title="Click to view rollback details"
      />
    )
  }
  if (showRollback) {
    const blocked =
      rollbackRunning ||
      (!deployConfigured && !isEditorUser) ||
      !isSelected
    return (
      <Button
        type="button"
        size="sm"
        variant="outline"
        className={cn(
          ROLLBACK_BUTTON_CLASS,
          "mx-auto whitespace-nowrap",
          blocked ? "cursor-not-allowed opacity-50" : ""
        )}
        disabled={
          rollbackRunning ||
          !isSelected ||
          (!deployConfigured && !isEditorUser) ||
          (deployConfigured && !hasProject)
        }
        title={rollbackNowTitle({
          rollbackRunning,
          isSelected,
          hasProject,
          deployConfigured,
          isEditorUser,
          connectTitle,
        })}
        onClick={() => {
          if (rollbackRunning || !isSelected) return
          if (!deployConfigured && !isEditorUser) return
          onRequestRollback?.(storageKey, {
            scenario_title: firstString(
              scenario.scenario_title,
              scenario.tracking_event
            ),
            details: absentIfBlank(
              firstString(scenario.detail, scenario.details, scenario.issue_type)
            ),
          })
        }}
      >
        {rollingBackRowKey === storageKey
          ? isEditorUser
            ? "Requesting…"
            : "Rolling back…"
          : isEditorUser
            ? "Request Rollback"
            : "Rollback"}
      </Button>
    )
  }
  if (showHeal) {
    const blocked =
      healRunning ||
      rowHealBusy ||
      (!deployConfigured && !isEditorUser) ||
      !isSelected
    return (
      <Button
        type="button"
        size="sm"
        variant="outline"
        className={cn(
          AUTO_HEAL_BUTTON_CLASS,
          "mx-auto whitespace-nowrap",
          blocked ? "cursor-not-allowed opacity-50" : ""
        )}
        disabled={
          healRunning ||
          rowHealBusy ||
          !isSelected ||
          (!deployConfigured && !isEditorUser) ||
          (deployConfigured && !hasProject)
        }
        title={healNowTitle({
          healBusy: healRunning || rowHealBusy,
          isSelected,
          hasProject,
          deployConfigured,
          isEditorUser,
          connectTitle,
        })}
        onClick={() => {
          if (healRunning || rowHealBusy || !isSelected) return
          if (!deployConfigured && !isEditorUser) return
          onRequestHeal({ scenario, index, rowKey })
        }}
      >
        {isEditorUser ? "Request Heal" : "Heal Now"}
      </Button>
    )
  }
  return <span className="text-[#9AA0A6]">—</span>
}

function MenuScenarioTableRow({
  scenario,
  index,
  rowKey,
  pageUrl,
  isSelected,
  displayType,
  showPlatformColumn,
  platformKey,
  platformLabel,
  mergedAudit,
  showTierMarkers,
  healRecord,
  storageKey,
  showHeal,
  showRollback,
  rowHealBusy,
  isRowRollbackInProgress,
  rowRollbackBusy,
  rollbackSnapshot,
  deploySnapshot,
  deployConfigured,
  isEditorUser,
  hasProject,
  healRunning,
  rollbackRunning,
  rollingBackRowKey,
  connectTitle,
  onToggleSelected,
  onOpenDeployProgress,
  onOpenRollbackProgress,
  onRequestRollback,
  onRequestHeal,
  canChangeInteractionTier,
  onSelectInteractionTier,
}: Readonly<{
  scenario: WebsiteMenuUrlScenario
  index: number
  rowKey: string
  pageUrl: string
  isSelected: boolean
  displayType: string
  showPlatformColumn: boolean
  platformKey: string
  platformLabel: string
  mergedAudit: TierScopeSource
  showTierMarkers: boolean
  healRecord: AuditHealRecord | undefined
  storageKey: string
  showHeal: boolean
  showRollback: boolean
  rowHealBusy: boolean
  isRowRollbackInProgress: boolean
  rowRollbackBusy: boolean
  rollbackSnapshot: RollbackProgressSnapshot | null
  deploySnapshot: DeployProgressSnapshot | null
  deployConfigured: boolean
  isEditorUser: boolean
  hasProject: boolean
  healRunning: boolean
  rollbackRunning: boolean
  rollingBackRowKey: string | null
  connectTitle: string
  onToggleSelected: (rowKey: string, checked: boolean) => void
  onOpenDeployProgress?: () => void
  onOpenRollbackProgress?: () => void
  onRequestRollback?: WebsiteMenuHealActions["onRequestRollback"]
  onRequestHeal: (entry: ScenarioTableEntry) => void
  canChangeInteractionTier: boolean
  onSelectInteractionTier: (
    scenario: WebsiteMenuUrlScenario,
    toTier: IssueTierDisplayKey
  ) => void
}>) {
  const display = scenarioDisplayFields(scenario, pageUrl, displayType)
  const tierMarker = showTierMarkers
    ? resolveInteractionTierMarker(mergedAudit, interactionKeyForTierLookup(scenario))
    : null
  const selectDisabledTitle = rowHealBusy
    ? "This issue is currently being healed"
    : rowRollbackBusy
      ? "This issue is currently being rolled back"
      : undefined

  return (
    <tr
      className="border-b border-[#E5E7EB] bg-white last:border-b-0 hover:bg-[#F9FAFB]"
    >
      <td className="min-w-0 px-2.5 py-1.5 text-center">
        {showHeal || showRollback ? (
          <input
            type="checkbox"
            className="mx-auto h-4 w-4 cursor-pointer rounded border-gray-300 text-green-600 focus:ring-green-500 disabled:cursor-not-allowed disabled:opacity-40"
            aria-label="Select issue"
            checked={isSelected}
            disabled={rowHealBusy || rowRollbackBusy}
            title={selectDisabledTitle}
            onChange={(event) => onToggleSelected(rowKey, event.target.checked)}
            onClick={(event) => event.stopPropagation()}
          />
        ) : (
          <span className="text-[#9AA0A6]">—</span>
        )}
      </td>
      {showPlatformColumn ? (
        <td className={cn(MENU_TABLE_CELL_CLASS, "text-center")}>
          {platformKey ? (
            <AuditPlatformIcon
              platform={platformKey}
              size="sm"
              title={platformLabel || undefined}
              className="mx-auto"
            />
          ) : (
            <span className="text-[#9AA0A6]">—</span>
          )}
        </td>
      ) : null}
      <td className={cn(MENU_TABLE_CELL_CLASS, "break-words text-[#202124]")}>
        <span className="inline-flex w-full max-w-full flex-col items-center justify-center gap-1">
          <span className="min-w-0 break-words">
            {fallbackText(scenarioTypeLabel(scenario), "—")}
          </span>
          {showTierMarkers ? (
            <InteractionTierSwitcher
              currentKey={tierMarker?.key ?? null}
              canChange={canChangeInteractionTier && Boolean(tierMarker)}
              onSelectTier={(toTier) => onSelectInteractionTier(scenario, toTier)}
            />
          ) : null}
        </span>
      </td>
      <td className={MENU_TABLE_CELL_CLASS}>
        <ClampedCell value={display.metadata} />
      </td>
      <td
        className={cn(
          MENU_TABLE_CELL_CLASS,
          "font-medium break-words",
          issueTypeTextClass(scenario.issue_type)
        )}
      >
        <div className="flex flex-col items-center gap-0.5">
          <span>{fallbackText(String(scenario.issue_type ?? ""), "—")}</span>
          {scenario.status && String(scenario.status).toUpperCase() !== "INFO" ? (
            <span className="text-[11px] font-medium opacity-80">
              {toTitleCaseStatus(scenario.status)}
            </span>
          ) : null}
        </div>
      </td>
      <td className={MENU_TABLE_CELL_CLASS}>
        <ClampedCell value={display.detail} />
      </td>
      <td className={MENU_TABLE_CELL_CLASS}>
        {shouldShowScenarioTechnicalFix(scenario) &&
        display.technicalFixAvailable &&
        display.technicalFix ? (
          <ClampedCell value={display.technicalFix} />
        ) : (
          <span className="text-[#9AA0A6]">—</span>
        )}
      </td>
      <td className="min-w-0 px-2.5 py-1.5 text-center">
        <MenuScenarioAutoHealCell
          showHeal={showHeal}
          showRollback={showRollback}
          isSelected={isSelected}
          storageKey={storageKey}
          scenario={scenario}
          index={index}
          rowKey={rowKey}
          rowHealBusy={rowHealBusy}
          deploySnapshot={deploySnapshot}
          isRowRollbackInProgress={isRowRollbackInProgress}
          rollbackSnapshot={rollbackSnapshot}
          deployConfigured={deployConfigured}
          isEditorUser={isEditorUser}
          hasProject={hasProject}
          healRunning={healRunning}
          rollbackRunning={rollbackRunning}
          rollingBackRowKey={rollingBackRowKey}
          connectTitle={connectTitle}
          onOpenDeployProgress={onOpenDeployProgress}
          onOpenRollbackProgress={onOpenRollbackProgress}
          onRequestRollback={onRequestRollback}
          onRequestHeal={onRequestHeal}
        />
      </td>
      <td className="min-w-0 overflow-hidden px-2.5 py-1.5 text-center">
        <div className="min-w-0 max-w-full overflow-hidden">
          <AuditHealStatusCell
            events={healRecord?.history ?? []}
            displayEvent={buildHealStatusDisplayEvent(healRecord)}
          />
        </div>
      </td>
    </tr>
  )
}

function MenuPageScenarioTable({
  page,
  heal,
  auditType = "",
  audit = null,
  tierFilters,
  onTierFiltersChange,
  showPlatformColumn = false,
}: Readonly<{
  page: WebsiteMenuPageResult
  heal?: WebsiteMenuHealActions | null
  auditType?: string
  audit?: AnalyticsPresenceAudit | null
  tierFilters: AuditTierMarkerKey[]
  onTierFiltersChange: (next: AuditTierMarkerKey[]) => void
  showPlatformColumn?: boolean
}>) {
  const [selectedKeys, setSelectedKeys] = useState<Set<string>>(() => new Set())
  const [sortColumn, setSortColumn] = useState<ScenarioSortColumn | null>(null)
  const [sortDirection, setSortDirection] = useState<SortDirection>("asc")
  const [scenarioSearch, setScenarioSearch] = useState("")
  const [scenarioFiltersOpen, setScenarioFiltersOpen] = useState(false)
  const [issueTypeFilters, setIssueTypeFilters] = useState<string[]>([])
  const [statusFilters, setStatusFilters] = useState<string[]>([])
  const [interactionTypeFilters, setInteractionTypeFilters] = useState<string[]>([])
  const liveByTier = useLiveInteractionScopeByTier(audit)
  const [tierScopeOverride, setTierScopeOverride] = useState<Record<string, string[]> | null>(
    null
  )
  const [pendingTierMove, setPendingTierMove] = useState<PendingInteractionTierMove | null>(
    null
  )
  const [tierMoveBusy, setTierMoveBusy] = useState(false)
  const canChangeInteractionTier = isAdminRole(getStoredUserRole())
  const [filterLabelsReady, setFilterLabelsReady] = useState(false)

  useEffect(() => {
    void ensureAuditInteractionFiltersLoaded()
      .then(() => setFilterLabelsReady(true))
      .catch(() => {})
  }, [])

  useEffect(() => {
    setTierScopeOverride(null)
    setPendingTierMove(null)
  }, [audit?.id, audit?.audit_session_id])

  const mergedAudit = useMemo(() => {
    const base = withDisplayTierScope(audit, liveByTier)
    if (!tierScopeOverride) return base
    return {
      technical_details: {
        interaction_scope_mode: "tier" as const,
        interaction_scope_by_tier: tierScopeOverride,
        interaction_scope_tier_keys: Object.keys(tierScopeOverride),
      },
    }
  }, [audit, liveByTier, tierScopeOverride])
  const showTierMarkers =
    isTierBasedAudit(mergedAudit) || getInteractionScopeMode(audit) === "tier"

  const requestInteractionTierMove = (
    scenario: WebsiteMenuUrlScenario,
    toTier: IssueTierDisplayKey
  ) => {
    const interactionKey = interactionKeyForTierLookup(scenario)
    const current = resolveInteractionTierMarker(mergedAudit, interactionKey)
    if (!current || current.key === toTier) return
    setPendingTierMove({
      interactionKey,
      interactionLabel: scenarioTypeLabel(scenario) || interactionKey,
      fromTierKey: current.key,
      toTierKey: toTier,
    })
  }

  const confirmInteractionTierMove = async () => {
    if (!pendingTierMove) return
    setTierMoveBusy(true)
    try {
      const entry = await findDomainTierCatalogEntry(
        pendingTierMove.interactionKey,
        pendingTierMove.fromTierKey
      )
      if (!entry) {
        throw new Error("This interaction is not in the Tier-based catalog.")
      }
      await moveInteractionToTier(entry.id, pendingTierMove.toTierKey)
      const currentByTier = readInteractionScopeByTier(mergedAudit)
      setTierScopeOverride(
        moveInteractionKeyBetweenTiers(
          currentByTier,
          pendingTierMove.interactionKey,
          pendingTierMove.toTierKey
        )
      )
      const fromLabel =
        markerForTierKey(pendingTierMove.fromTierKey)?.label || pendingTierMove.fromTierKey
      const toLabel =
        markerForTierKey(pendingTierMove.toTierKey)?.label || pendingTierMove.toTierKey
      toast({
        title: "Tier updated",
        description: `${pendingTierMove.interactionLabel} moved from ${fromLabel} to ${toLabel}. Default catalog is unchanged.`,
      })
      setPendingTierMove(null)
    } catch (error) {
      toast({
        title: "Failed to switch tier",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setTierMoveBusy(false)
    }
  }

  const tierPriorityPhrase = (tierKey: string | null | undefined): string => {
    const key = String(tierKey || "").trim().toLowerCase()
    if (key === "tier_1") return "Tier 1 · Critical"
    if (key === "tier_2") return "Tier 2 · Important"
    if (key === "tier_3") return "Tier 3 · Low"
    return markerForTierKey(key)?.label || key || "—"
  }
  const tierShortName = (tierKey: string | null | undefined): string => {
    const key = String(tierKey || "").trim().toLowerCase()
    if (key === "tier_1") return "Tier 1"
    if (key === "tier_2") return "Tier 2"
    if (key === "tier_3") return "Tier 3"
    return markerForTierKey(key)?.label || key || "tier"
  }
  const fromTierPhrase = pendingTierMove
    ? tierPriorityPhrase(pendingTierMove.fromTierKey)
    : ""
  const toTierPhrase = pendingTierMove ? tierPriorityPhrase(pendingTierMove.toTierKey) : ""
  const toTierShort = pendingTierMove ? tierShortName(pendingTierMove.toTierKey) : ""
  const healRecords = heal?.healRecords ?? {}
  const deployConfigured = Boolean(heal?.deployConfigured)
  const isEditorUser = Boolean(heal?.isEditorUser)
  const isViewerUser = Boolean(heal?.isViewerUser)
  const hasProject = Boolean(heal?.hasProject)
  const healRunning = Boolean(heal?.healRunning)
  const deployPlatform = heal?.deployPlatform
  const activeHealRowKeySet = useMemo(
    () => new Set(heal?.activeHealRowKeys ?? []),
    [heal?.activeHealRowKeys]
  )
  const activeRollbackRowKeySet = useMemo(
    () => new Set(heal?.activeRollbackRowKeys ?? []),
    [heal?.activeRollbackRowKeys]
  )
  const deploySnapshot = heal?.deploySnapshot ?? null
  const rollbackSnapshot = heal?.rollbackSnapshot ?? null
  const rollingBackRowKey = heal?.rollingBackRowKey ?? null
  const rollbackRunning = activeRollbackRowKeySet.size > 0 || Boolean(rollingBackRowKey)
  const connectTitle =
    heal?.connectDisabledTitle ??
    "Connect your analytics platform in Configuration → App Integrations to use Auto Heal."

  const presentScenarios = useMemo(
    () => (page.scenarios ?? []).filter((scenario) => !isNotPresentScenario(scenario)),
    [page.scenarios]
  )

  const filterOptions = useMemo(() => {
    const issueTypes = new Set<string>()
    const statuses = new Set<string>()
    const interactionTypes = new Set<string>()
    for (const scenario of presentScenarios) {
      const issueType = String(scenario.issue_type ?? "").trim()
      const status = String(scenario.status ?? "").trim()
      const interactionType = scenarioTypeLabel(scenario)
      if (issueType) issueTypes.add(issueType)
      if (status) statuses.add(status)
      if (interactionType) interactionTypes.add(interactionType)
    }
    return {
      issueTypes: [...issueTypes].sort((a, b) => compareText(a, b)),
      statuses: [...statuses].sort((a, b) => compareText(a, b)),
      interactionTypes: [...interactionTypes].sort((a, b) => compareText(a, b)),
    }
  }, [presentScenarios, filterLabelsReady])

  const hasActiveScenarioFilters =
    scenarioSearch.trim().length > 0 ||
    issueTypeFilters.length > 0 ||
    statusFilters.length > 0 ||
    interactionTypeFilters.length > 0 ||
    tierFilters.length > 0

  const clearScenarioFilters = () => {
    setScenarioSearch("")
    setIssueTypeFilters([])
    setStatusFilters([])
    setInteractionTypeFilters([])
    onTierFiltersChange([])
  }

  const toggleFilterValue = (
    value: string,
    selected: string[],
    setSelected: (next: string[]) => void
  ) => {
    setSelected(
      selected.includes(value)
        ? selected.filter((item) => item !== value)
        : [...selected, value]
    )
  }

  const scenarioEntries = useMemo(() => {
    const query = scenarioSearch.trim().toLowerCase()
    const entries = presentScenarios
      .map((scenario, index) => ({
        scenario,
        index,
        rowKey: scenarioRowKey(scenario, page.url),
        displayType: resolveScenarioDisplayType(
          scenario,
          auditType,
          heal?.deployPlatform,
          showPlatformColumn
        ),
        platformLabel: showPlatformColumn ? scenarioPlatformLabel(scenario) : "",
        platformKey: showPlatformColumn ? scenarioPlatformKey(scenario) : "",
      }))
      .filter(({ scenario, displayType }) =>
        scenarioMatchesTableFilters(scenario, {
          query,
          issueTypeFilters,
          statusFilters,
          interactionTypeFilters,
          tierFilters,
          showTierMarkers,
          mergedAudit,
          pageUrl: page.url,
          displayType,
        })
      )
    if (!sortColumn) return entries
    return [...entries].sort((a, b) =>
      compareSortValues(
        scenarioSortValue(
          a.scenario,
          sortColumn,
          scenarioDisplayFields(a.scenario, page.url, a.displayType)
        ),
        scenarioSortValue(
          b.scenario,
          sortColumn,
          scenarioDisplayFields(b.scenario, page.url, b.displayType)
        ),
        sortDirection
      )
    )
  }, [
    auditType,
    heal?.deployPlatform,
    interactionTypeFilters,
    issueTypeFilters,
    presentScenarios,
    page.url,
    scenarioSearch,
    showPlatformColumn,
    sortColumn,
    sortDirection,
    statusFilters,
    showTierMarkers,
    tierFilters,
    mergedAudit,
    filterLabelsReady,
  ])

  const scenarioPaginationResetKey = [
    page.url,
    scenarioSearch,
    issueTypeFilters.join("|"),
    statusFilters.join("|"),
    interactionTypeFilters.join("|"),
    tierFilters.join("|"),
    sortColumn ?? "",
    sortDirection,
  ].join("::")
  const scenarioPagination = useTablePagination(scenarioEntries, scenarioPaginationResetKey)

  const isStorageKeyHealBusy = useCallback(
    (storageKey: string) => {
      if (!activeHealRowKeySet.has(storageKey)) return false
      return !(
        deploySnapshot?.done ||
        deploySnapshot?.failed ||
        deploySnapshot?.cancelled
      )
    },
    [activeHealRowKeySet, deploySnapshot]
  )

  const selectableKeys = useMemo(() => {
    return scenarioEntries
      .filter(({ scenario, rowKey, displayType }) => {
        const storageKey = healRecordStorageKey(page.url, rowKey)
        if (isStorageKeyHealBusy(storageKey)) return false
        if (
          activeRollbackRowKeySet.has(storageKey) ||
          rollingBackRowKey === storageKey
        ) {
          return false
        }
        if (isHealRecordReadyForRollback(healRecords[storageKey], deployPlatform)) {
          return true
        }
        const status = String(scenario.status ?? "").toUpperCase()
        return (
          isHealableScenarioStatus(status) &&
          scenarioHasHealableTechnicalFix(scenario, page.url, displayType)
        )
      })
      .map(({ rowKey }) => rowKey)
  }, [
    activeRollbackRowKeySet,
    deployPlatform,
    healRecords,
    isStorageKeyHealBusy,
    page.url,
    rollingBackRowKey,
    scenarioEntries,
  ])

  const healableEntries = useMemo(
    () =>
      scenarioEntries.filter(({ scenario, rowKey, displayType }) => {
        const storageKey = healRecordStorageKey(page.url, rowKey)
        if (isStorageKeyHealBusy(storageKey)) return false
        if (isHealRecordReadyForRollback(healRecords[storageKey], deployPlatform)) {
          return false
        }
        const status = String(scenario.status ?? "").toUpperCase()
        return (
          isHealableScenarioStatus(status) &&
          scenarioHasHealableTechnicalFix(scenario, page.url, displayType)
        )
      }),
    [deployPlatform, healRecords, isStorageKeyHealBusy, page.url, scenarioEntries]
  )

  const rollbackReadyEntries = useMemo(
    () =>
      scenarioEntries.filter(({ rowKey }) => {
        const storageKey = healRecordStorageKey(page.url, rowKey)
        if (
          activeRollbackRowKeySet.has(storageKey) ||
          rollingBackRowKey === storageKey
        ) {
          return false
        }
        return isHealRecordReadyForRollback(healRecords[storageKey], deployPlatform)
      }),
    [
      activeRollbackRowKeySet,
      deployPlatform,
      healRecords,
      page.url,
      rollingBackRowKey,
      scenarioEntries,
    ]
  )

  const selectedHealEntries = useMemo(
    () => healableEntries.filter(({ rowKey }) => selectedKeys.has(rowKey)),
    [healableEntries, selectedKeys]
  )
  const selectedRollbackEntries = useMemo(
    () => rollbackReadyEntries.filter(({ rowKey }) => selectedKeys.has(rowKey)),
    [rollbackReadyEntries, selectedKeys]
  )

  const canMutateTags = deployConfigured || isEditorUser
  const healActionBlockedTitle = healBlockedTitle(
    healRunning,
    hasProject,
    deployConfigured,
    isEditorUser,
    connectTitle
  )
  const rollbackActionBlockedTitle = rollbackBlockedTitle(
    rollbackRunning,
    hasProject,
    deployConfigured,
    isEditorUser,
    connectTitle
  )

  const requestHealForEntries = (
    entries: Array<{
      scenario: WebsiteMenuUrlScenario
      index: number
      rowKey: string
    }>
  ) => {
    if (!heal?.onRequestHeal || entries.length === 0) return
    if (healRunning || !canMutateTags) return
    if (deployConfigured && !hasProject) return
    heal.onRequestHeal({
      url: page.url,
      categories: Array.from(
        new Set(entries.map(({ scenario }) => scenarioCategory(scenario)))
      ),
      rowKeys: entries.map(({ rowKey }) => healRecordStorageKey(page.url, rowKey)),
      rows: entries.map(({ scenario }) => healRowFromScenario(scenario, page.url)),
    })
  }

  const requestRollbackForEntries = (
    entries: Array<{ rowKey: string; scenario: WebsiteMenuUrlScenario }>
  ) => {
    if (entries.length === 0 || rollbackRunning || !canMutateTags) return
    if (deployConfigured && !hasProject) return
    const storageKeys = entries.map(({ rowKey }) =>
      healRecordStorageKey(page.url, rowKey)
    )
    if (storageKeys.length > 1 && heal?.onRequestBulkRollback) {
      heal.onRequestBulkRollback(storageKeys)
      return
    }
    const first = entries[0]
    heal?.onRequestRollback?.(storageKeys[0], {
      scenario_title: first.scenario.scenario_title
        ? first.scenario.scenario_title
        : first.scenario.tracking_event,
      details: first.scenario.detail
        ? first.scenario.detail
        : first.scenario.details
          ? first.scenario.details
          : first.scenario.issue_type
            ? first.scenario.issue_type
            : undefined,
    })
  }

  const showBulkHealSelected = selectedHealEntries.length >= 1
  const showBulkHealAll = healableEntries.length >= 1
  const showBulkRollbackSelected = selectedRollbackEntries.length >= 1
  const showBulkRollbackAll = rollbackReadyEntries.length >= 1
  const showBulkActions =
    !isViewerUser && (showBulkHealSelected || showBulkRollbackSelected)

  const toggleScenarioSort = (column: string) => {
    const next = column as ScenarioSortColumn
    if (sortColumn === next) {
      setSortDirection((prev) => (prev === "asc" ? "desc" : "asc"))
      return
    }
    setSortColumn(next)
    setSortDirection("asc")
  }

  const activeFilterCount =
    issueTypeFilters.length +
    statusFilters.length +
    interactionTypeFilters.length +
    tierFilters.length

  return (
    <AuditHealHistoryProvider>
      <div className="min-w-0 space-y-2">
        <div className="relative z-20">
          <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
            <p className="text-sm text-[#5F6368]">
              {scenarioEntries.length === 0
                ? `0${presentScenarios.length !== scenarioEntries.length ? ` of ${presentScenarios.length}` : ""} results`
                : `Showing ${
                    (scenarioPagination.currentPage - 1) * scenarioPagination.pageSize + 1
                  }–${Math.min(
                    scenarioPagination.currentPage * scenarioPagination.pageSize,
                    scenarioEntries.length
                  )} of ${scenarioEntries.length}${
                    presentScenarios.length !== scenarioEntries.length
                      ? ` (filtered from ${presentScenarios.length})`
                      : ""
                  } result${scenarioEntries.length === 1 ? "" : "s"}`}
            </p>
            <div className={PAGE_TOOLBAR_ROW_CLASS}>
              <div className="relative h-full min-w-[200px] flex-1 sm:w-[240px] sm:flex-none">
                <Search
                  className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#9AA0A6]"
                  strokeWidth={1.5}
                />
                <Input
                  type="search"
                  placeholder="Search scenarios..."
                  className={cn(
                    PAGE_TOOLBAR_CONTROL_CLASS,
                    "w-full border-[#E5E7EB] bg-white pl-9 pr-3 font-normal text-[#202124] shadow-none placeholder:text-[#9AA0A6] focus-visible:ring-1 focus-visible:ring-primary/20"
                  )}
                  value={scenarioSearch}
                  onChange={(event) => setScenarioSearch(event.target.value)}
                />
              </div>

              <div className="relative h-full shrink-0">
                <button
                  type="button"
                  onClick={() => setScenarioFiltersOpen((open) => !open)}
                  className={cn(
                    PAGE_TOOLBAR_CONTROL_CLASS,
                    "inline-flex shrink-0 items-center justify-center gap-1.5 border border-[#E5E7EB] bg-white px-3 font-medium text-[#374151] hover:bg-[#F9FAFB]",
                    scenarioFiltersOpen && "border-[#198754]/40 bg-[#F7FBF9] text-[#198754]"
                  )}
                >
                  <Filter className="h-3.5 w-3.5" strokeWidth={1.5} />
                  Filter
                  {activeFilterCount > 0 ? (
                    <span className="inline-flex h-4 min-w-4 items-center justify-center rounded bg-[#198754] px-1 text-[10px] font-semibold leading-none text-white">
                      {activeFilterCount}
                    </span>
                  ) : null}
                  {scenarioFiltersOpen ? (
                    <ChevronUp className="h-3.5 w-3.5" strokeWidth={1.75} />
                  ) : (
                    <ChevronDown className="h-3.5 w-3.5" strokeWidth={1.75} />
                  )}
                </button>

                {scenarioFiltersOpen ? (
                  <div className={cn(
                    "absolute right-0 top-[calc(100%+8px)] z-30 rounded-md border border-[#E5E7EB] bg-white p-4 shadow-lg",
                    showTierMarkers
                      ? "w-[min(100vw-2rem,720px)]"
                      : "w-[min(100vw-2rem,560px)]"
                  )}>
                    <div className="mb-4 flex items-center justify-between gap-3">
                      <button
                        type="button"
                        onClick={clearScenarioFilters}
                        disabled={!hasActiveScenarioFilters}
                        className="inline-flex items-center gap-1.5 text-sm font-medium text-[#9AA0A6] transition-colors hover:text-[#5F6368] disabled:opacity-40"
                      >
                        <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.75} />
                        Clear Filters
                      </button>
                      <button
                        type="button"
                        onClick={() => setScenarioFiltersOpen(false)}
                        className="rounded-md p-1 text-[#9AA0A6] hover:bg-[#F3F4F6] hover:text-[#5F6368]"
                        aria-label="Collapse filters"
                      >
                        <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
                      </button>
                    </div>

                    <div
                      className={cn(
                        "grid grid-cols-1 gap-4 sm:gap-0",
                        showTierMarkers ? "sm:grid-cols-2 lg:grid-cols-4" : "sm:grid-cols-3"
                      )}
                    >
                      <div className="space-y-3 sm:border-r sm:border-[#E5E7EB] sm:pr-4">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                          Interaction Type
                        </p>
                        <div className="max-h-40 space-y-3 overflow-y-auto pr-1">
                          {filterOptions.interactionTypes.length === 0 ? (
                            <p className="text-xs text-[#9AA0A6]">No values</p>
                          ) : (
                            filterOptions.interactionTypes.map((value) => (
                              <label
                                key={value}
                                className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                              >
                                <Checkbox
                                  checked={interactionTypeFilters.includes(value)}
                                  onCheckedChange={() =>
                                    toggleFilterValue(
                                      value,
                                      interactionTypeFilters,
                                      setInteractionTypeFilters
                                    )
                                  }
                                  className="rounded-md"
                                />
                                {value}
                              </label>
                            ))
                          )}
                        </div>
                      </div>

                      <div className="space-y-3 sm:border-r sm:border-[#E5E7EB] sm:px-4">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                          Issue Type
                        </p>
                        <div className="max-h-40 space-y-3 overflow-y-auto pr-1">
                          {filterOptions.issueTypes.length === 0 ? (
                            <p className="text-xs text-[#9AA0A6]">No values</p>
                          ) : (
                            filterOptions.issueTypes.map((value) => (
                              <label
                                key={value}
                                className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                              >
                                <Checkbox
                                  checked={issueTypeFilters.includes(value)}
                                  onCheckedChange={() =>
                                    toggleFilterValue(
                                      value,
                                      issueTypeFilters,
                                      setIssueTypeFilters
                                    )
                                  }
                                  className="rounded-md"
                                />
                                {value}
                              </label>
                            ))
                          )}
                        </div>
                      </div>

                      <div
                        className={cn(
                          "space-y-3 sm:pl-4",
                          showTierMarkers && "sm:border-r sm:border-[#E5E7EB] sm:pr-4"
                        )}
                      >
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                          Status
                        </p>
                        <div className="max-h-40 space-y-3 overflow-y-auto pr-1">
                          {filterOptions.statuses.length === 0 ? (
                            <p className="text-xs text-[#9AA0A6]">No values</p>
                          ) : (
                            filterOptions.statuses.map((value) => (
                              <label
                                key={value}
                                className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                              >
                                <Checkbox
                                  checked={statusFilters.includes(value)}
                                  onCheckedChange={() =>
                                    toggleFilterValue(value, statusFilters, setStatusFilters)
                                  }
                                  className="rounded-md"
                                />
                                {toTitleCaseStatus(value)}
                              </label>
                            ))
                          )}
                        </div>
                      </div>

                      {showTierMarkers ? (
                        <div className="space-y-3 sm:pl-4">
                          <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                            Tier
                          </p>
                          <div className="max-h-40 space-y-3 overflow-y-auto pr-1">
                            {AUDIT_TIER_MARKERS.map((marker) => (
                              <label
                                key={marker.key}
                                className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                              >
                                <Checkbox
                                  checked={tierFilters.includes(marker.key)}
                                  onCheckedChange={() =>
                                    onTierFiltersChange(
                                      tierFilters.includes(marker.key)
                                        ? tierFilters.filter((item) => item !== marker.key)
                                        : [...tierFilters, marker.key]
                                    )
                                  }
                                  className="rounded-md"
                                />
                                <InteractionTierMarker marker={marker} />
                                <span>
                                  {marker.key === "not_applicable"
                                    ? "Non relevant"
                                    : marker.label}
                                </span>
                              </label>
                            ))}
                          </div>
                        </div>
                      ) : null}
                    </div>
                  </div>
                ) : null}
              </div>

              {!isViewerUser && (showBulkHealAll || showBulkRollbackAll) ? (
                <>
                  {showBulkHealAll ? (
                    <button
                      type="button"
                      className={cn(
                        PAGE_TOOLBAR_CONTROL_CLASS,
                        "inline-flex shrink-0 items-center justify-center bg-[#198754] px-3 font-medium text-white hover:bg-[#157347] disabled:cursor-not-allowed disabled:opacity-50"
                      )}
                      disabled={Boolean(healActionBlockedTitle)}
                      title={
                        healActionBlockedTitle ??
                        (isEditorUser
                          ? "Request a heal for every healable issue on this page"
                          : "Heal every healable issue on this page")
                      }
                      onClick={() => requestHealForEntries(healableEntries)}
                    >
                      {isEditorUser ? "Request Heal All" : "Heal All"}
                    </button>
                  ) : null}
                  {showBulkRollbackAll ? (
                    <button
                      type="button"
                      className={cn(
                        PAGE_TOOLBAR_CONTROL_CLASS,
                        "inline-flex shrink-0 items-center justify-center bg-amber-600 px-3 font-medium text-white hover:bg-amber-700 disabled:cursor-not-allowed disabled:opacity-50"
                      )}
                      disabled={Boolean(rollbackActionBlockedTitle)}
                      title={
                        rollbackActionBlockedTitle ??
                        (isEditorUser
                          ? "Request rollback for every auto-healed issue on this page"
                          : "Roll back every auto-healed issue on this page")
                      }
                      onClick={() => requestRollbackForEntries(rollbackReadyEntries)}
                    >
                      {isEditorUser ? "Request Rollback All" : "Roll Back All"}
                    </button>
                  ) : null}
                </>
              ) : null}
            </div>
          </div>
        </div>

        {showBulkActions ? (
          <div className="flex flex-wrap items-center gap-2">
            {showBulkHealSelected ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className={BULK_HEAL_BUTTON_CLASS}
                disabled={Boolean(healActionBlockedTitle)}
                title={
                  healActionBlockedTitle ??
                  (isEditorUser
                    ? `Request auto heal for ${selectedHealEntries.length} selected issue${
                        selectedHealEntries.length === 1 ? "" : "s"
                      }`
                    : `Heal ${selectedHealEntries.length} selected issue${
                        selectedHealEntries.length === 1 ? "" : "s"
                      }`)
                }
                onClick={() => requestHealForEntries(selectedHealEntries)}
              >
                {isEditorUser ? "Request Heal Selected" : "Heal Selected"} (
                {selectedHealEntries.length})
              </Button>
            ) : null}
            {showBulkRollbackSelected ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                className={BULK_ROLLBACK_BUTTON_CLASS}
                disabled={Boolean(rollbackActionBlockedTitle)}
                title={
                  rollbackActionBlockedTitle ??
                  (isEditorUser
                    ? `Request rollback for ${selectedRollbackEntries.length} selected issue${
                        selectedRollbackEntries.length === 1 ? "" : "s"
                      }`
                    : `Roll back ${selectedRollbackEntries.length} selected issue${
                        selectedRollbackEntries.length === 1 ? "" : "s"
                      }`)
                }
                onClick={() => requestRollbackForEntries(selectedRollbackEntries)}
              >
                {isEditorUser ? "Request Rollback Selected" : "Roll Back Selected"} (
                {selectedRollbackEntries.length})
              </Button>
            ) : null}
          </div>
        ) : null}

        <div className="relative z-0 min-w-0 overflow-hidden rounded-lg border border-[#E5E7EB] bg-white">
        <table className="w-full table-fixed border-collapse">
          <colgroup>
            {showPlatformColumn ? (
              <>
                <col className="w-[5%]" />
                <col className="w-[8%]" />
                <col className="w-[11%]" />
                <col className="w-[12%]" />
                <col className="w-[10%]" />
                <col className="w-[15%]" />
                <col className="w-[15%]" />
                <col className="w-[12%]" />
                <col className="w-[12%]" />
              </>
            ) : (
              <>
                <col className="w-[6%]" />
                <col className="w-[16%]" />
                <col className="w-[12%]" />
                <col className="w-[10%]" />
                <col className="w-[14%]" />
                <col className="w-[18%]" />
                <col className="w-[12%]" />
                <col className="w-[12%]" />
              </>
            )}
          </colgroup>
          <thead>
            <tr className="border-b border-[#E5E7EB] bg-[#F9FAFB]">
              <th className={cn(MENU_TABLE_HEAD_CLASS, "whitespace-nowrap text-center")}>
                Select
              </th>
              {showPlatformColumn ? (
                <th className={cn(MENU_TABLE_HEAD_CLASS, "text-center")}>Platform</th>
              ) : null}
              <SortableTh
                label="Interaction Type"
                column="interaction_type"
                activeColumn={sortColumn}
                direction={sortDirection}
                onSort={toggleScenarioSort}
                align="center"
              />
              <SortableTh
                label="Metadata"
                column="metadata"
                activeColumn={sortColumn}
                direction={sortDirection}
                onSort={toggleScenarioSort}
                align="center"
              />
              <SortableTh
                label="Issue Type"
                column="issue_type"
                activeColumn={sortColumn}
                direction={sortDirection}
                onSort={toggleScenarioSort}
                align="center"
              />
              <SortableTh
                label="Detail"
                column="detail"
                activeColumn={sortColumn}
                direction={sortDirection}
                onSort={toggleScenarioSort}
                align="center"
              />
              <SortableTh
                label="Technical Fix"
                column="technical_fix"
                activeColumn={sortColumn}
                direction={sortDirection}
                onSort={toggleScenarioSort}
                align="center"
              />
              <th className={cn(MENU_TABLE_HEAD_CLASS, "text-center")}>Auto Heal</th>
              <th className={cn(MENU_TABLE_HEAD_CLASS, "text-center")}>Heal Status</th>
            </tr>
          </thead>
          <tbody>
            {scenarioEntries.length === 0 ? (
              <tr>
                <td
                  colSpan={showPlatformColumn ? 9 : 8}
                  className="px-2.5 py-6 text-center text-[13px] text-[#5F6368]"
                >
                  {hasActiveScenarioFilters
                    ? "No scenarios match your filters."
                    : "No scenario results for this page."}
                </td>
              </tr>
            ) : (
              scenarioPagination.pageItems.map(({ scenario, index, rowKey, displayType, platformKey, platformLabel }) => {
                const storageKey = healRecordStorageKey(page.url, rowKey)
                const healRecord = healRecords[storageKey]
                const showRollback = isHealRecordReadyForRollback(
                  healRecord,
                  deployPlatform
                )
                const showHeal =
                  !showRollback &&
                  isHealableScenarioStatus(String(scenario.status ?? "").toUpperCase()) &&
                  scenarioHasHealableTechnicalFix(scenario, page.url, displayType)
                const rowHealBusy = isStorageKeyHealBusy(storageKey)
                const isRowRollbackInProgress =
                  activeRollbackRowKeySet.has(storageKey) ||
                  rollingBackRowKey === storageKey
                const rowRollbackBusy =
                  isRowRollbackInProgress &&
                  !(rollbackSnapshot?.done || rollbackSnapshot?.failed)
                return (
                  <MenuScenarioTableRow
                    key={scenario.id ?? scenario.scenario_id ?? `${page.url}-${index}`}
                    scenario={scenario}
                    index={index}
                    rowKey={rowKey}
                    pageUrl={page.url}
                    isSelected={selectedKeys.has(rowKey)}
                    displayType={displayType}
                    showPlatformColumn={showPlatformColumn}
                    platformKey={platformKey}
                    platformLabel={platformLabel}
                    mergedAudit={mergedAudit}
                    showTierMarkers={showTierMarkers}
                    healRecord={healRecord}
                    storageKey={storageKey}
                    showHeal={showHeal}
                    showRollback={showRollback}
                    rowHealBusy={rowHealBusy}
                    isRowRollbackInProgress={isRowRollbackInProgress}
                    rowRollbackBusy={rowRollbackBusy}
                    rollbackSnapshot={rollbackSnapshot}
                    deploySnapshot={deploySnapshot}
                    deployConfigured={deployConfigured}
                    isEditorUser={isEditorUser}
                    hasProject={hasProject}
                    healRunning={healRunning}
                    rollbackRunning={rollbackRunning}
                    rollingBackRowKey={rollingBackRowKey}
                    connectTitle={connectTitle}
                    onToggleSelected={(key, checked) => {
                      setSelectedKeys((prev) => {
                        const next = new Set(prev)
                        if (checked) next.add(key)
                        else next.delete(key)
                        return next
                      })
                    }}
                    onOpenDeployProgress={heal?.onOpenDeployProgress}
                    onOpenRollbackProgress={heal?.onOpenRollbackProgress}
                    onRequestRollback={heal?.onRequestRollback}
                    onRequestHeal={(entry) => requestHealForEntries([entry])}
                    canChangeInteractionTier={canChangeInteractionTier}
                    onSelectInteractionTier={requestInteractionTierMove}
                  />
                )
              })
            )}
          </tbody>
        </table>
        </div>
        <ResultTablePagination
          currentPage={scenarioPagination.currentPage}
          totalPages={scenarioPagination.totalPages}
          totalCount={scenarioPagination.totalCount}
          pageSize={scenarioPagination.pageSize}
          onPageChange={scenarioPagination.onPageChange}
          onPageSizeChange={scenarioPagination.onPageSizeChange}
        />
        <AlertDialog
          open={pendingTierMove != null}
          onOpenChange={(open) => {
            if (!open && !tierMoveBusy) setPendingTierMove(null)
          }}
        >
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Change interaction priority?</AlertDialogTitle>
              <AlertDialogDescription asChild>
                <div className="space-y-3 text-sm text-muted-foreground">
                  {pendingTierMove ? (
                    <>
                      <p>
                        You&apos;re changing {pendingTierMove.interactionLabel} from{" "}
                        {fromTierPhrase} to {toTierPhrase}.
                      </p>
                      <p>
                        This change will also update {pendingTierMove.interactionLabel} in
                        Interaction Management Settings and will apply to future scans that use
                        tier-based priorities.
                      </p>
                    </>
                  ) : null}
                </div>
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel disabled={tierMoveBusy}>Cancel</AlertDialogCancel>
              <Button
                type="button"
                className="bg-[#198754] hover:bg-[#157347]"
                disabled={tierMoveBusy}
                onClick={() => void confirmInteractionTierMove()}
              >
                {tierMoveBusy ? "Updating…" : `Change to ${toTierShort}`}
              </Button>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>
    </AuditHealHistoryProvider>
  )
}

function MenuPageResultsPanel({
  state,
  onSelectPage,
}: Readonly<{
  state: PagesPanelState
  onSelectPage: (page: WebsiteMenuPageResult) => void
}>) {
  const pages =
    state.status === "ready"
      ? mergeWebsiteMenuPageResults(state.data.page_results ?? [])
      : []
  const pagesResetKey =
    state.status === "ready"
      ? pages.map((page) => normalizeAuditUrl(page.url) || page.url).join("|")
      : state.status
  const pagination = useTablePagination(pages, pagesResetKey)

  if (state.status === "loading") {
    return (
      <div className="flex items-center gap-2 px-2.5 py-4 text-[13px] text-[#5F6368]">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading pages…
      </div>
    )
  }

  if (state.status === "error") {
    return (
      <div className="px-2.5 py-4 text-[13px] text-[#C62828]">{state.message}</div>
    )
  }

  if (pages.length === 0) {
    return (
      <div className="px-2.5 py-4 text-[13px] text-[#5F6368]">No pages found for this menu item.</div>
    )
  }

  return (
    <div>
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] border-collapse">
        <thead>
          <tr className="border-b border-[#E5E7EB] bg-[#F9FAFB]">
            <th className="overflow-hidden px-2.5 py-2 text-left text-[13px] font-bold text-black text-ellipsis whitespace-nowrap">
              Page
            </th>
            <th className="overflow-hidden px-2.5 py-2 text-left text-[13px] font-bold text-black text-ellipsis whitespace-nowrap">
              Interactions
            </th>
            <th className="overflow-hidden px-2.5 py-2 text-left text-[13px] font-bold text-black text-ellipsis whitespace-nowrap">
              Accurate
            </th>
            <th className="overflow-hidden px-2.5 py-2 text-left text-[13px] font-bold text-black text-ellipsis whitespace-nowrap">
              Mistracked
            </th>
            <th className="overflow-hidden px-2.5 py-2 text-left text-[13px] font-bold text-black text-ellipsis whitespace-nowrap">
              Dark Data
            </th>
            <th className="overflow-hidden px-2.5 py-2 text-left text-[13px] font-bold text-black text-ellipsis whitespace-nowrap">
              Unutilized
            </th>
          </tr>
        </thead>
        <tbody>
          {pagination.pageItems.map((page) => {
            const title = pageTitleFromUrl(page.url)
            const path = pagePathFromUrl(page.url)
            return (
              <tr
                key={normalizeAuditUrl(page.url) || page.url}
                className="cursor-pointer border-b border-[#E5E7EB] bg-white last:border-b-0 hover:bg-[#F3F4F6]"
                onClick={() => onSelectPage(page)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault()
                    onSelectPage(page)
                  }
                }}
                tabIndex={0}
                role="button"
                aria-label={`View results for ${title}`}
              >
                <td className="px-2.5 py-1.5 text-left">
                  <div className="min-w-0 leading-tight">
                    <div className="truncate text-[13px] font-medium text-[#202124]">{title}</div>
                    <div className="truncate text-[11px] text-[#198754]" title={page.url}>
                      {path}
                    </div>
                  </div>
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.interactions)}
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.accurate)}
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.mistracked)}
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.dark_data)}
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.unutilized)}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
    <ResultTablePagination
      currentPage={pagination.currentPage}
      totalPages={pagination.totalPages}
      totalCount={pagination.totalCount}
      pageSize={pagination.pageSize}
      onPageChange={pagination.onPageChange}
      onPageSizeChange={pagination.onPageSizeChange}
      className="border-t border-[#E5E7EB] px-3"
    />
    </div>
  )
}

function InlinePageLinksPanel({
  state,
  onOpenPage,
}: Readonly<{
  state: PagesPanelState
  onOpenPage: (page: WebsiteMenuPageResult) => void
}>) {
  const pages =
    state.status === "ready"
      ? mergeWebsiteMenuPageResults(state.data.page_results ?? [])
      : []

  if (state.status === "loading") {
    return (
      <div className="flex items-center gap-2 py-2 text-[13px] text-[#5F6368]">
        <Loader2 className="h-4 w-4 animate-spin" />
        Loading pages…
      </div>
    )
  }
  if (state.status === "error") {
    return <div className="py-2 text-[13px] text-[#C62828]">{state.message}</div>
  }

  if (pages.length === 0) {
    return <div className="py-2 text-[13px] text-[#5F6368]">No pages found for this menu item.</div>
  }

  return (
    <div className="overflow-x-auto rounded-md border border-[#E5E7EB] bg-white">
      <table className="w-full min-w-[640px] border-collapse">
        <thead>
          <tr className="border-b border-[#E5E7EB] bg-[#F9FAFB]">
            <th className="px-2.5 py-1.5 text-left text-[12px] font-bold text-black">Page</th>
            <th className="px-2.5 py-1.5 text-left text-[12px] font-bold text-black">Interactions</th>
            <th className="px-2.5 py-1.5 text-left text-[12px] font-bold text-black">Accurate</th>
            <th className="px-2.5 py-1.5 text-left text-[12px] font-bold text-black">Mistracked</th>
            <th className="px-2.5 py-1.5 text-left text-[12px] font-bold text-black">Dark Data</th>
            <th className="px-2.5 py-1.5 text-left text-[12px] font-bold text-black">Unutilized</th>
          </tr>
        </thead>
        <tbody>
          {pages.map((page) => {
            const path = pagePathFromUrl(page.url)
            const title = pageTitleFromUrl(page.url)
            return (
              <tr
                key={normalizeAuditUrl(page.url) || page.url}
                className="cursor-pointer border-b border-[#E5E7EB] last:border-b-0 hover:bg-[#F3F4F6]"
                onClick={() => onOpenPage(page)}
              >
                <td className="px-2.5 py-1.5 text-left">
                  <div className="min-w-0 leading-tight">
                    <div className="truncate text-[13px] font-medium text-[#202124]">{title}</div>
                    <div className="truncate text-[11px] text-[#198754]">{path}</div>
                  </div>
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.interactions)}
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.accurate)}
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.mistracked)}
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.dark_data)}
                </td>
                <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
                  {formatCount(page.unutilized)}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function isAllMenuSummaryRow(row: WebsiteMenuLabelNode): boolean {
  const key = String(row.key ?? "").trim().toLowerCase()
  const label = String(row.label ?? "").trim().toLowerCase()
  return key === "all" || label === "all"
}

function MenuMetricsRow({
  row,
  depth,
  expandedKeys,
  onToggle,
  isLast = true,
  continueFlags = [],
  onViewPages,
  inlinePagesPanels,
  onOpenInlinePage,
}: Readonly<{
  row: WebsiteMenuLabelNode
  depth: number
  expandedKeys: Set<string>
  onToggle: (key: string) => void
  isLast?: boolean
  continueFlags?: boolean[]
  onViewPages: (row: WebsiteMenuLabelNode, depth: number) => void
  inlinePagesPanels: Record<string, PagesPanelState>
  onOpenInlinePage: (page: WebsiteMenuPageResult) => void
}>) {
  const isAllSummary = depth === 0 && isAllMenuSummaryRow(row)
  // "All" is a totals summary only — never an accordion/page drill-down.
  const hasChildren = !isAllSummary && (row.children?.length ?? 0) > 0
  const isExpanded = expandedKeys.has(row.key)
  const children = isAllSummary ? [] : row.children ?? []
  const chevronCenterX = depth * TREE_COL_PX + TREE_COL_PX / 2 - 0.5
  const inlinePanel = isAllSummary ? undefined : inlinePagesPanels[row.key]
  const inlineOpen = inlinePanel != null

  const handleRowActivate = () => {
    if (isAllSummary) return
    if (hasChildren) {
      onToggle(row.key)
      return
    }
    // Leaf rows: click shows page links + metrics below this row.
    onViewPages(row, depth)
  }

  return (
    <>
      <tr
        className={cn(
          "border-b border-[#E5E7EB] bg-white last:border-b-0",
          isAllSummary ? "bg-[#F9FAFB]" : "cursor-pointer hover:bg-[#F3F4F6]"
        )}
        onClick={isAllSummary ? undefined : handleRowActivate}
        onKeyDown={
          isAllSummary
            ? undefined
            : (event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault()
                  handleRowActivate()
                }
              }
        }
        tabIndex={isAllSummary ? undefined : 0}
        role={isAllSummary ? undefined : "button"}
        aria-expanded={isAllSummary ? undefined : hasChildren ? isExpanded : inlineOpen}
        aria-label={
          isAllSummary
            ? undefined
            : hasChildren
              ? `${isExpanded ? "Collapse" : "Expand"} ${row.label}`
              : `${inlineOpen ? "Hide" : "Show"} pages for ${row.label}`
        }
      >
        <td className="px-2.5 py-0 align-middle">
          <div
            className="relative flex min-h-[40px] min-w-0 items-center"
            style={{ paddingLeft: depth * TREE_COL_PX }}
          >
            {!isAllSummary ? (
              <MenuTreeLines depth={depth} isLast={isLast} continueFlags={continueFlags} />
            ) : null}

            {hasChildren && isExpanded ? (
              <div
                className="pointer-events-none absolute w-px"
                style={{
                  left: chevronCenterX,
                  top: "50%",
                  bottom: 0,
                  backgroundImage: TREE_DOTTED_VERTICAL,
                }}
                aria-hidden
              />
            ) : null}

            <div className="relative z-[1] flex min-w-0 flex-1 items-center gap-1 py-1.5">
              {!isAllSummary ? (
                <div className="flex h-5 w-5 shrink-0 items-center justify-center">
                  <span className="inline-flex h-5 w-5 items-center justify-center text-[#94A3B8]" aria-hidden>
                    {(hasChildren ? isExpanded : inlineOpen) ? (
                      <ChevronDown className="h-3.5 w-3.5" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5" />
                    )}
                  </span>
                </div>
              ) : (
                <div className="h-5 w-5 shrink-0" aria-hidden />
              )}
              <div className="min-w-0 leading-tight">
                <div className="truncate text-[13px] font-medium text-[#202124]">{row.label}</div>
                {row.subtitle ? (
                  <div className="truncate text-[11px] text-[#5F6368]">{row.subtitle}</div>
                ) : null}
              </div>
            </div>
          </div>
        </td>
        <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
          {formatCount(row.urls)}
        </td>
        <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
          {formatCount(row.interactions)}
        </td>
        <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
          {formatCount(row.accurate)}
        </td>
        <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
          {formatCount(row.mistracked)}
        </td>
        <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
          {formatCount(row.dark_data)}
        </td>
        <td className="px-2.5 py-1.5 text-left text-[13px] tabular-nums text-[#202124]">
          {formatCount(row.unutilized)}
        </td>
      </tr>
      {inlinePanel ? (
        <tr className="border-b border-[#E5E7EB] bg-[#FAFBFC]">
          <td colSpan={7} className="px-2.5 py-2">
            <div style={{ paddingLeft: Math.max(depth, 0) * TREE_COL_PX + (depth > 0 ? 20 : 0) }}>
              <InlinePageLinksPanel
                state={inlinePanel}
                onOpenPage={onOpenInlinePage}
              />
            </div>
          </td>
        </tr>
      ) : null}
      {hasChildren && isExpanded
        ? children.map((child, index) => (
            <MenuMetricsRow
              key={child.key}
              row={child}
              depth={depth + 1}
              expandedKeys={expandedKeys}
              onToggle={onToggle}
              isLast={index === children.length - 1}
              continueFlags={depth === 0 ? [] : [...continueFlags, !isLast]}
              onViewPages={onViewPages}
              inlinePagesPanels={inlinePagesPanels}
              onOpenInlinePage={onOpenInlinePage}
            />
          ))
        : null}
    </>
  )
}

type AuditWebsiteMenuFirstProps = {
  readonly results: WebsiteMenuResults
  readonly onBack: () => void
  readonly heal?: WebsiteMenuHealActions | null
  readonly auditType?: string
  readonly audit?: AnalyticsPresenceAudit | null
  readonly platformAuditSources?: PlatformAuditSource[]
  readonly showPlatformColumn?: boolean
  readonly headerActions?: ReactNode
  readonly projectId?: number | null
  readonly onSaveTagScanDraft?: () => void | Promise<void>
  readonly savingTagScanDraft?: boolean
  readonly tagScanDraftMessage?: string | null
}

export function AuditWebsiteMenuFirst({
  results,
  onBack,
  heal = null,
  auditType = "",
  audit = null,
  platformAuditSources,
  showPlatformColumn = false,
  headerActions,
}: AuditWebsiteMenuFirstProps) {
  const { formatDate, formatTime } = useRegionalTime()
  const boxes = results.boxes
  const score = boxes.diagnostic_score
  const chip = scoreChipClass(score, boxes.overall_status)
  const scoreAngle =
    score != null && Number.isFinite(score)
      ? Math.max(0, Math.min(180, (Number(score) / 100) * 180))
      : 0

  const diagnosisRaw = boxes.diagnosis_on
  let diagnosisDateLabel = "—"
  let diagnosisTimeLabel = ""
  if (diagnosisRaw) {
    try {
      diagnosisDateLabel = formatDate(diagnosisRaw)
      diagnosisTimeLabel = formatTime(diagnosisRaw)
    } catch {
      diagnosisDateLabel = String(diagnosisRaw)
    }
  }

  const diagnosisDurationLabel = useMemo(() => {
    const fromBoxes = boxes.diagnosis_duration_seconds
    const seconds =
      fromBoxes != null && Number.isFinite(Number(fromBoxes)) && Number(fromBoxes) > 0
        ? Number(fromBoxes)
        : resolveAuditElapsedSeconds(audit)
    return seconds == null || seconds <= 0 ? null : formatAuditElapsedLabel(seconds)
  }, [audit, boxes.diagnosis_duration_seconds])

  const auditForTiers = useMemo(() => {
    const existing =
      audit?.technical_details && typeof audit.technical_details === "object"
        ? audit.technical_details
        : {}
    const storedByTier = existing.interaction_scope_by_tier
    const hasStoredByTier =
      Boolean(storedByTier) &&
      typeof storedByTier === "object" &&
      Object.keys(storedByTier).length > 0
    return {
      ...(audit ?? {}),
      technical_details: {
        ...existing,
        interaction_scope_mode: absentIfBlank(
          firstString(
            existing.interaction_scope_mode,
            results.interaction_scope_mode
          )
        ),
        interaction_scope_tier_keys:
          Array.isArray(existing.interaction_scope_tier_keys) &&
          existing.interaction_scope_tier_keys.length > 0
            ? existing.interaction_scope_tier_keys
            : results.interaction_scope_tier_keys ?? undefined,
        interaction_scope_by_tier: hasStoredByTier
          ? storedByTier
          : results.interaction_scope_by_tier ?? undefined,
      },
    } as AnalyticsPresenceAudit
  }, [audit, results])

  const tableRows = useMemo(() => {
    const rows: WebsiteMenuLabelNode[] = []
    // "All" is a flat summary row (no accordion children). Menu sections follow below.
    if (results.totals) {
      rows.push({ ...results.totals, children: [] })
    }
    for (const label of results.labels ?? []) {
      rows.push(label)
    }
    return rows
  }, [results.labels, results.totals])

  const [menuSortColumn, setMenuSortColumn] = useState<MenuSortColumn | null>(null)
  const [menuSortDirection, setMenuSortDirection] = useState<SortDirection>("asc")
  const [menuSearch, setMenuSearch] = useState("")
  const [menuFiltersOpen, setMenuFiltersOpen] = useState(false)
  const [menuIssueStates, setMenuIssueStates] = useState<MenuIssueStateFilter[]>([])
  const [tierFilters, setTierFilters] = useState<AuditTierMarkerKey[]>([])

  const showTierMarkers =
    isTierBasedAudit(auditForTiers) || getInteractionScopeMode(auditForTiers) === "tier"

  const issuesByTier = useMemo<IssueTierCounts>(() => {
    const raw = boxes.issues_by_tier
    return {
      ...emptyIssueTierCounts(),
      tier_1: Number(raw?.tier_1) || 0,
      tier_2: Number(raw?.tier_2) || 0,
      tier_3: Number(raw?.tier_3) || 0,
    }
  }, [boxes.issues_by_tier])

  const displayedIssuesByTier = useMemo<IssueTierCounts>(() => {
    if (tierFilters.length === 0) return issuesByTier
    return {
      tier_1: tierFilters.includes("tier_1") ? issuesByTier.tier_1 : 0,
      tier_2: tierFilters.includes("tier_2") ? issuesByTier.tier_2 : 0,
      tier_3: tierFilters.includes("tier_3") ? issuesByTier.tier_3 : 0,
    }
  }, [issuesByTier, tierFilters])

  const displayedTotalIssues = useMemo(() => {
    if (tierFilters.length === 0) return boxes.total_issues_found
    const assigned =
      issuesByTier.tier_1 + issuesByTier.tier_2 + issuesByTier.tier_3
    const unassigned = Math.max(0, Number(boxes.total_issues_found) - assigned)
    let total = 0
    if (tierFilters.includes("tier_1")) total += issuesByTier.tier_1
    if (tierFilters.includes("tier_2")) total += issuesByTier.tier_2
    if (tierFilters.includes("tier_3")) total += issuesByTier.tier_3
    if (tierFilters.includes("not_applicable")) total += unassigned
    return total
  }, [boxes.total_issues_found, issuesByTier, tierFilters])

  const hasActiveMenuFilters =
    menuSearch.trim().length > 0 || menuIssueStates.length > 0 || tierFilters.length > 0

  const clearMenuFilters = () => {
    setMenuSearch("")
    setMenuIssueStates([])
    setTierFilters([])
  }

  const toggleMenuIssueState = (state: MenuIssueStateFilter) => {
    setMenuIssueStates((prev) =>
      prev.includes(state) ? prev.filter((item) => item !== state) : [...prev, state]
    )
  }

  const filteredTableRows = useMemo(
    () =>
      pinTotalsRow(tableRows, results.totals?.key, (rest) =>
        filterMenuNodes(rest, menuSearch, menuIssueStates)
      ),
    [menuIssueStates, menuSearch, results.totals?.key, tableRows]
  )

  const sortedTableRows = useMemo(
    () =>
      pinTotalsRow(filteredTableRows, results.totals?.key, (rest) =>
        menuSortColumn
          ? sortMenuNodes(rest, menuSortColumn, menuSortDirection)
          : rest
      ),
    [filteredTableRows, menuSortColumn, menuSortDirection, results.totals?.key]
  )

  const totalsRow = useMemo(() => {
    const totalsKey = results.totals?.key
    if (!totalsKey) return null
    return sortedTableRows.find((row) => row.key === totalsKey) ?? null
  }, [results.totals?.key, sortedTableRows])

  const menuBodyRows = useMemo(() => {
    const totalsKey = results.totals?.key
    if (!totalsKey) return sortedTableRows
    return sortedTableRows.filter((row) => row.key !== totalsKey)
  }, [results.totals?.key, sortedTableRows])

  const visibleMenuRows = totalsRow
    ? [totalsRow, ...menuBodyRows]
    : menuBodyRows

  const toggleMenuSort = (column: string) => {
    const next = column as MenuSortColumn
    if (menuSortColumn === next) {
      setMenuSortDirection((prev) => (prev === "asc" ? "desc" : "asc"))
      return
    }
    setMenuSortColumn(next)
    setMenuSortDirection(next === "menu_item" ? "asc" : "desc")
  }

  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(() => new Set())

  // Expand matching branches while search/issue filters are active.
  useEffect(() => {
    if (!hasActiveMenuFilters) return
    const keys = collectExpandableKeys(sortedTableRows)
    if (keys.length === 0) return
    setExpandedKeys((prev) => {
      const next = new Set(prev)
      for (const key of keys) next.add(key)
      return next
    })
  }, [hasActiveMenuFilters, sortedTableRows])
  const [pagesView, setPagesView] = useState<{
    label: string
    menuLabel: string
    panel: PagesPanelState
  } | null>(null)
  const [selectedPage, setSelectedPage] = useState<WebsiteMenuPageResult | null>(null)
  const [inlinePagesPanels, setInlinePagesPanels] = useState<
    Record<string, PagesPanelState>
  >({})

  const toggleExpanded = (key: string) => {
    setExpandedKeys((prev) => {
      const next = new Set(prev)
      if (next.has(key)) next.delete(key)
      else next.add(key)
      return next
    })
  }

  const handleViewPages = useCallback(
    (row: WebsiteMenuLabelNode, _depth: number) => {
      const key = row.key
      const label = firstString(row.label, row.key)
      if (!key || !label) return
      const auditId = results.audit_id
      const sources =
        platformAuditSources && platformAuditSources.length > 1
          ? platformAuditSources
          : null

      // Toggle page links + metrics inline under this row.
      setInlinePagesPanels((prev) => {
        if (prev[key]) {
          const { [key]: _removed, ...rest } = prev
          return rest
        }
        void (async () => {
          try {
            const data = sources
              ? await fetchMergedWebsiteMenuLabelUrls(
                  sources,
                  label,
                  (id, menuLabel) =>
                    AuditApiService.getResultsByWebsiteMenuUrls(id, menuLabel)
                )
              : await AuditApiService.getResultsByWebsiteMenuUrls(auditId, label)
            setInlinePagesPanels(markInlinePagesPanelReady(key, data))
          } catch (error: unknown) {
            const message =
              error instanceof Error
                ? error.message
                : "Failed to load pages for this menu item."
            setInlinePagesPanels(markInlinePagesPanelError(key, message))
          }
        })()
        return { ...prev, [key]: { status: "loading" } }
      })
    },
    [platformAuditSources, results.audit_id]
  )

  const handleBackFromPages = useCallback(() => {
    setSelectedPage(null)
    setPagesView(null)
  }, [])

  const handleBackFromPageDetail = useCallback(() => {
    setSelectedPage(null)
  }, [])

  const normalizeSelectedPage = useCallback((page: WebsiteMenuPageResult) => {
    const merged = mergeWebsiteMenuPageResults([page])[0] ?? page
    return {
      ...merged,
      scenarios: dedupeWebsiteMenuScenarios(merged.scenarios ?? [], merged.url),
    }
  }, [])

  const handleOpenInlinePage = useCallback(
    (page: WebsiteMenuPageResult) => {
      setSelectedPage(normalizeSelectedPage(page))
    },
    [normalizeSelectedPage]
  )

  const johariCards = [
    {
      title: "Overview",
      count: boxes.overview,
      icon: LayoutGrid,
      iconBorder: "border-purple-400",
      iconColor: "text-purple-600",
      lines: ["All results in one view—see what's working and what needs fixing."],
    },
    {
      title: "Accurate",
      count: boxes.accurate,
      icon: ThumbsUp,
      iconBorder: "border-green-500",
      iconColor: "text-green-600",
      lines: ["Tagged accurate? → yes", "In digital analytics? → yes"],
    },
    {
      title: "Mistracked",
      count: boxes.mistracked,
      icon: AlertTriangle,
      iconBorder: "border-amber-400",
      iconColor: "text-amber-600",
      lines: ["Tagged accurate? → no", "In digital analytics? → yes"],
    },
    {
      title: "Dark Data",
      count: boxes.dark_data,
      icon: EyeOff,
      iconBorder: "border-slate-400",
      iconColor: "text-slate-600",
      lines: ["Tagged accurate? → no", "In digital analytics? → no"],
    },
    {
      title: "Unutilized",
      count: boxes.unutilized,
      icon: AlertCircle,
      iconBorder: "border-violet-400",
      iconColor: "text-violet-600",
      lines: ["Tagged accurate? → yes", "In digital analytics? → no"],
    },
  ] as const

  if (selectedPage) {
    const title = pageTitleFromUrl(selectedPage.url)
    const path = pagePathFromUrl(selectedPage.url)
    return (
      <div className="min-h-full max-w-full flex-1 space-y-4 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
        <Button
          variant="ghost"
          onClick={handleBackFromPageDetail}
          className="mb-0 h-auto px-0 text-[#5F6368] hover:bg-transparent hover:text-[#202124]"
        >
          <ArrowLeft className="mr-2 h-4 w-4" />
          {pagesView ? "Back to pages" : "Back to website menu"}
        </Button>

        <div className="space-y-1">
          <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
            {title}
          </h2>
          <a
            href={selectedPage.url}
            target="_blank"
            rel="noreferrer"
            className="text-sm text-[#198754] hover:underline"
          >
            {path}
          </a>
          <p className="text-sm text-[#5F6368]">
            {formatCount(selectedPage.interactions)} interactions ·{" "}
            {formatCount(selectedPage.accurate)} accurate ·{" "}
            {formatCount(selectedPage.dark_data)} dark data
          </p>
        </div>

        <MenuPageScenarioTable
          page={selectedPage}
          heal={heal}
          auditType={auditType}
          audit={auditForTiers}
          tierFilters={tierFilters}
          onTierFiltersChange={setTierFilters}
          showPlatformColumn={showPlatformColumn}
        />
      </div>
    )
  }

  if (pagesView) {
    const readyData =
      pagesView.panel.status === "ready" ? pagesView.panel.data : null
    return (
      <div className="min-h-full max-w-full flex-1 space-y-4 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
        <Button
          variant="ghost"
          onClick={handleBackFromPages}
          className="mb-0 h-auto px-0 text-[#5F6368] hover:bg-transparent hover:text-[#202124]"
        >
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to website menu
        </Button>

        <div className="space-y-1">
          <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
            Pages — {pagesView.menuLabel}
          </h2>
          <p className="text-sm text-[#5F6368]">
            {readyData
              ? `${formatCount(readyData.urls)} URL${Number(readyData.urls) === 1 ? "" : "s"} · ${formatCount(readyData.interactions)} interactions`
              : results.home_host || results.audit_url}
          </p>
        </div>

        <div className="rounded-lg border border-[#E5E7EB] bg-white">
          <MenuPageResultsPanel
            state={pagesView.panel}
            onSelectPage={(page) => setSelectedPage(normalizeSelectedPage(page))}
          />
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-full max-w-full flex-1 space-y-6 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <Button
            variant="ghost"
            onClick={onBack}
            aria-label="Back to Dashboard"
            className="mb-0 h-auto shrink-0 px-0 text-[#5F6368] hover:bg-transparent hover:text-[#202124]"
          >
            <ArrowLeft className="h-4 w-4" />
          </Button>
          <div className="min-w-0">
            <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
              Diagnostic
            </h2>
            <p className="text-sm text-[#5F6368]">
              {results.home_host || results.audit_url}
            </p>
          </div>
          {headerActions ? (
            <div className="ml-auto flex flex-wrap items-center gap-2">{headerActions}</div>
          ) : null}
        </div>

        {/* Tag Scan summary banner hidden: Diagnostic uses the website-menu table like Page Scan. */}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="mb-3 flex items-start justify-between gap-2">
              <p className="text-sm font-bold leading-5 text-[#202124]">Diagnostic Score</p>
              <Badge
                className={cn(
                  "shrink-0 rounded-full border-0 px-2.5 py-0.5 text-xs font-medium hover:!bg-inherit",
                  chip.bg,
                  chip.text
                )}
              >
                {chip.label}
              </Badge>
            </div>
            <div className="flex flex-1 items-center justify-center pt-1">
              <svg width="160" height="80" viewBox="0 0 240 120" className="overflow-visible">
                <path
                  d={getArcPath(0, 180)}
                  fill="none"
                  stroke="#E5E7EB"
                  strokeWidth="20"
                  strokeLinecap="round"
                />
                {score != null && Number.isFinite(score) ? (
                  <path
                    d={getArcPath(0, scoreAngle)}
                    fill="none"
                    stroke={healthScoreStrokeColor(Number(score))}
                    strokeWidth="20"
                    strokeLinecap="round"
                  />
                ) : null}
                <text x="120" y="82" textAnchor="middle" className="text-5xl font-bold" fill="#202124">
                  {score != null && Number.isFinite(score) ? score : "--"}
                </text>
                <text x="120" y="102" textAnchor="middle" className="text-base" fill="#5F6368">
                  {score != null && Number.isFinite(score) ? "out of 100" : ""}
                </text>
              </svg>
            </div>
          </div>

          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold leading-5 text-[#202124]">Total Pages Discovered</span>
              <FileText className="h-6 w-6 text-[#198754]" strokeWidth={1.5} aria-hidden />
            </div>
            <p className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]">
              {boxes.total_pages_scanned}
            </p>
            <p className="mt-1 text-xs font-medium text-[#5F6368]">pages discovered</p>
          </div>

          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold leading-5 text-[#202124]">Total Issues Found</span>
              <AlertCircle className="h-6 w-6 text-[#C62828]" strokeWidth={1.5} aria-hidden />
            </div>
            <p className="mt-3 text-3xl font-extrabold leading-tight text-[#C62828]">
              {displayedTotalIssues}
            </p>
            <p className="mt-1 text-xs font-medium text-[#5F6368]">across discovered pages</p>
            <IssueTierCountLines
              show={showTierMarkers && boxes.issues_by_tier != null}
              counts={displayedIssuesByTier}
              selectedKeys={tierFilters}
            />
          </div>

          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold leading-5 text-[#202124]">Diagnosis On</span>
              <Calendar className="h-6 w-6 text-[#198754]" strokeWidth={1.5} aria-hidden />
            </div>
            <div className="mt-3 min-w-0 space-y-0.5">
              <p className="text-xl font-extrabold leading-tight text-[#202124]">{diagnosisDateLabel}</p>
              {diagnosisTimeLabel ? (
                <p className="text-base font-semibold leading-tight text-[#202124]">
                  {diagnosisTimeLabel}
                </p>
              ) : null}
              {diagnosisDurationLabel ? (
                <p className="text-xs font-medium leading-tight text-[#5F6368]">
                  Duration: {diagnosisDurationLabel}
                </p>
              ) : null}
            </div>
          </div>
        </div>
      </div>

      <div className="space-y-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
            Issue Summary
          </h2>
          <p className="mt-1 text-sm text-[#5F6368]">
            Overview of Issues by accuracy and impact.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {johariCards.map((card) => {
            const Icon = card.icon
            return (
              <div
                key={card.title}
                className="rounded-lg border border-[#E5E7EB] bg-white p-4 text-left"
              >
                <div className="flex items-start justify-between gap-2">
                  <div
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 bg-white ${card.iconBorder}`}
                    aria-hidden
                  >
                    <Icon className={`h-4 w-4 ${card.iconColor}`} strokeWidth={2.25} />
                  </div>
                  <div className="text-2xl font-extrabold tabular-nums text-[#202124]">
                    {card.count}
                  </div>
                </div>
                <div className="mt-3 text-sm font-bold text-[#202124]">{card.title}</div>
                <div className="mt-1.5 space-y-0.5 text-xs leading-snug text-[#5F6368]">
                  {card.lines.map((line) => (
                    <div key={line}>{line}</div>
                  ))}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      <div className="space-y-2">
        <div className="relative z-20">
          <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
            <h2 className="text-base font-semibold text-[#202124]">Results by website menu</h2>
            <div className="relative flex w-full items-center gap-2 sm:w-auto">
              <div className="relative min-w-[200px] flex-1 sm:w-[240px] sm:flex-none">
                <Search
                  className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                  strokeWidth={1.5}
                />
                <Input
                  type="search"
                  placeholder="Search menu items..."
                  className="h-10 w-full rounded-md border-[#E5E7EB] bg-white pl-9 text-[13px] shadow-none placeholder:text-[#9AA0A6] focus-visible:ring-1 focus-visible:ring-primary/20"
                  value={menuSearch}
                  onChange={(event) => setMenuSearch(event.target.value)}
                />
              </div>

              <Button
                type="button"
                variant="outline"
                onClick={() => setMenuFiltersOpen((open) => !open)}
                className={cn(
                  "h-10 shrink-0 gap-2 rounded-md border-[#E5E7EB] bg-white px-3 text-sm font-medium text-[#374151] shadow-none hover:bg-[#F9FAFB]",
                  menuFiltersOpen && "border-[#198754]/40 bg-[#F7FBF9] text-[#198754]"
                )}
              >
                <Filter className="h-4 w-4" strokeWidth={1.5} />
                Filter
                {menuIssueStates.length + tierFilters.length > 0 ? (
                  <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-[#198754] px-1.5 text-[10px] font-semibold text-white">
                    {menuIssueStates.length + tierFilters.length}
                  </span>
                ) : null}
                {menuFiltersOpen ? (
                  <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
                ) : (
                  <ChevronDown className="h-4 w-4" strokeWidth={1.75} />
                )}
              </Button>

              {menuFiltersOpen ? (
                <div className={cn(
                  "absolute right-0 top-[calc(100%+8px)] z-30 rounded-md border border-[#E5E7EB] bg-white p-4 shadow-lg",
                  showTierMarkers ? "w-[min(100vw-2rem,480px)]" : "w-[min(100vw-2rem,280px)]"
                )}>
                  <div className="mb-4 flex items-center justify-between gap-3">
                    <button
                      type="button"
                      onClick={clearMenuFilters}
                      disabled={!hasActiveMenuFilters}
                      className="inline-flex items-center gap-1.5 text-sm font-medium text-[#9AA0A6] transition-colors hover:text-[#5F6368] disabled:opacity-40"
                    >
                      <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.75} />
                      Clear Filters
                    </button>
                    <button
                      type="button"
                      onClick={() => setMenuFiltersOpen(false)}
                      className="rounded-md p-1 text-[#9AA0A6] hover:bg-[#F3F4F6] hover:text-[#5F6368]"
                      aria-label="Collapse filters"
                    >
                      <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
                    </button>
                  </div>

                  <div className={cn("grid grid-cols-1 gap-4", showTierMarkers && "sm:grid-cols-2")}>
                    <div className="space-y-3">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                        Issue state
                      </p>
                      {MENU_ISSUE_STATE_FILTERS.map((option) => (
                        <label
                          key={option.value}
                          className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                        >
                          <Checkbox
                            checked={menuIssueStates.includes(option.value)}
                            onCheckedChange={() => toggleMenuIssueState(option.value)}
                            className="rounded-md"
                          />
                          {option.label}
                        </label>
                      ))}
                    </div>
                    {showTierMarkers ? (
                      <div className="space-y-3 sm:border-l sm:border-[#E5E7EB] sm:pl-4">
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                          Tier
                        </p>
                        {AUDIT_TIER_MARKERS.map((marker) => (
                          <label
                            key={marker.key}
                            className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                          >
                            <Checkbox
                              checked={tierFilters.includes(marker.key)}
                              onCheckedChange={() =>
                                setTierFilters((prev) =>
                                  prev.includes(marker.key)
                                    ? prev.filter((item) => item !== marker.key)
                                    : [...prev, marker.key]
                                )
                              }
                              className="rounded-md"
                            />
                            <InteractionTierMarker marker={marker} />
                            <span>
                              {marker.key === "not_applicable"
                                ? "Non relevant"
                                : marker.label}
                            </span>
                          </label>
                        ))}
                      </div>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </div>

        <div className="relative z-0 overflow-x-auto rounded-lg border border-[#E5E7EB] bg-white">
          <table className="w-full min-w-[780px] border-collapse">
            <thead>
              <tr className="border-b border-[#E5E7EB] bg-[#F9FAFB]">
                <SortableTh
                  label="Menu item"
                  column="menu_item"
                  activeColumn={menuSortColumn}
                  direction={menuSortDirection}
                  onSort={toggleMenuSort}
                />
                <SortableTh
                  label="URLs"
                  column="urls"
                  activeColumn={menuSortColumn}
                  direction={menuSortDirection}
                  onSort={toggleMenuSort}
                />
                <SortableTh
                  label="Interactions"
                  column="interactions"
                  activeColumn={menuSortColumn}
                  direction={menuSortDirection}
                  onSort={toggleMenuSort}
                />
                <SortableTh
                  label="Accurate"
                  column="accurate"
                  activeColumn={menuSortColumn}
                  direction={menuSortDirection}
                  onSort={toggleMenuSort}
                />
                <SortableTh
                  label="Mistracked"
                  column="mistracked"
                  activeColumn={menuSortColumn}
                  direction={menuSortDirection}
                  onSort={toggleMenuSort}
                />
                <SortableTh
                  label="Dark Data"
                  column="dark_data"
                  activeColumn={menuSortColumn}
                  direction={menuSortDirection}
                  onSort={toggleMenuSort}
                />
                <SortableTh
                  label="Unutilized"
                  column="unutilized"
                  activeColumn={menuSortColumn}
                  direction={menuSortDirection}
                  onSort={toggleMenuSort}
                />
              </tr>
            </thead>
            <tbody>
              {sortedTableRows.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-2.5 py-6 text-center text-[13px] text-[#5F6368]">
                    {hasActiveMenuFilters
                      ? "No menu items match your filters."
                      : "No website menu sections available."}
                  </td>
                </tr>
              ) : (
                visibleMenuRows.map((row, index) => (
                  <MenuMetricsRow
                    key={row.key}
                    row={row}
                    depth={0}
                    expandedKeys={expandedKeys}
                    onToggle={toggleExpanded}
                    isLast={index === visibleMenuRows.length - 1}
                    continueFlags={[]}
                    onViewPages={handleViewPages}
                    inlinePagesPanels={inlinePagesPanels}
                    onOpenInlinePage={handleOpenInlinePage}
                  />
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
