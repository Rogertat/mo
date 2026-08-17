"use client"

import { useEffect } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  applyHealDateRangeChange,
  defaultAuditResultsRowFilters,
  isRowFiltersActive,
  normalizeHealDateRange,
  type AuditResultsRowFilters,
} from "@/lib/audit-results-filters"
import { ENV_CLASSIFY_LABEL } from "@/lib/audit-heal-channel"
import { AUDIT_TIER_MARKERS, type AuditTierMarkerKey } from "@/lib/audit-tier-marker"
import { InteractionTierMarker } from "@/components/interaction-tier-marker"
import { Calendar, ChevronDown, Filter, Search, X } from "lucide-react"

type AuditResultsFiltersPanelProps = Readonly<{
  filters: AuditResultsRowFilters
  onChange: (next: AuditResultsRowFilters) => void
  issueTypes: string[]
  healChannels: string[]
  interactionTypes: string[]
  healUsers: string[]
  summary: {
    active: number
    rolledBack: number
    healed: number
  }
  collapseAllLabel: string
  onCollapseAll: () => void
  selectAllLabel: string
  onSelectAll: () => void
  selectAllDisabled?: boolean
  selectAllTitle?: string
  allRowsSelected?: boolean
  showRunActions?: boolean
  selectedCount?: number
  onAutoHealAll?: () => void
  onRunActions?: () => void
  autoHealDisabled?: boolean
  autoHealTitle?: string
  runActionsDisabled?: boolean
  runActionsTitle?: string
  showAutoHealShimmer?: boolean
  selectHealedLabel?: string
  onSelectHealed?: () => void
  selectHealedDisabled?: boolean
  selectHealedTitle?: string
  showRollBackActions?: boolean
  rollbackSelectedCount?: number
  onRollBackActions?: () => void
  rollBackActionsDisabled?: boolean
  rollBackActionsTitle?: string
  allRollbackRowsSelected?: boolean
  onRollBackAll?: () => void
  rollBackAllDisabled?: boolean
  rollBackAllTitle?: string
  showRollBackAllShimmer?: boolean
  /** Role-aware verb overrides (approval gate: editors "Request …" instead of running). */
  runActionsLabel?: string
  rollBackActionsLabel?: string
  autoHealAllLabel?: string
  rollBackAllLabel?: string
  showTierFilter?: boolean
}>

const HEAL_STATUS_OPTIONS = [
  { value: "all", label: "All heal statuses" },
  { value: "none", label: "Not healed" },
  { value: "active", label: "Active heal" },
  { value: "rolled_back", label: "Rolled back" },
  { value: "healed", label: "Ever healed" },
]

const toolbarButtonClass =
  "h-8 border-green-600 text-green-600 hover:bg-green-50 hover:text-green-700"

const rollbackToolbarButtonClass =
  "h-8 border-amber-600 text-amber-700 hover:bg-amber-50 hover:text-amber-800"

import { formatRegionalDateLabel } from "@/lib/regional-time"
import { useRegionalTime } from "@/context/regional-time-context"

function formatDateLabel(
  value: string,
  options?: { omitYear?: boolean },
): string {
  return formatRegionalDateLabel(value, options)
}

function getDateRangeLabel(healFrom: string, healTo: string): string {
  const { healFrom: from, healTo: to } = normalizeHealDateRange(healFrom, healTo)
  if (from && to) {
    const fromYear = from.slice(0, 4)
    const toYear = to.slice(0, 4)
    if (fromYear === toYear) {
      return `${formatDateLabel(from, { omitYear: true })} – ${formatDateLabel(to)}`
    }
    return `${formatDateLabel(from)} – ${formatDateLabel(to)}`
  }
  if (from) return `From ${formatDateLabel(from)}`
  if (to) return `Until ${formatDateLabel(to)}`
  return "Select date range"
}

function getHealChannelFilterLabel(selected: string[]): string {
  if (selected.length === 0) return "All fix types"
  if (selected.length === 1) return selected[0]
  return `${selected.length} fix types`
}

function getInteractionTypeFilterLabel(selected: string[]): string {
  if (selected.length === 0) return "All interaction types"
  if (selected.length === 1) return selected[0]
  return `${selected.length} interaction types`
}

function getTierFilterLabel(selected: AuditTierMarkerKey[]): string {
  if (selected.length === 0) return "All tiers"
  if (selected.length === 1) {
    const marker = AUDIT_TIER_MARKERS.find((item) => item.key === selected[0])
    return marker?.label ?? selected[0]
  }
  return `${selected.length} tiers`
}

export function AuditResultsFiltersPanel({
  filters,
  onChange,
  issueTypes,
  healChannels,
  interactionTypes,
  healUsers,
  summary,
  collapseAllLabel,
  onCollapseAll,
  selectAllLabel,
  onSelectAll,
  selectAllDisabled = false,
  selectAllTitle,
  allRowsSelected = false,
  showRunActions = false,
  selectedCount = 0,
  onAutoHealAll,
  onRunActions,
  autoHealDisabled = false,
  autoHealTitle,
  runActionsDisabled = false,
  runActionsTitle,
  showAutoHealShimmer = false,
  selectHealedLabel,
  onSelectHealed,
  selectHealedDisabled = false,
  selectHealedTitle,
  showRollBackActions = false,
  rollbackSelectedCount = 0,
  onRollBackActions,
  rollBackActionsDisabled = false,
  rollBackActionsTitle,
  allRollbackRowsSelected = false,
  onRollBackAll,
  rollBackAllDisabled = false,
  rollBackAllTitle,
  showRollBackAllShimmer = false,
  runActionsLabel = "Run Actions",
  rollBackActionsLabel = "Roll Back",
  autoHealAllLabel = "Auto Heal All",
  rollBackAllLabel = "Roll Back All",
  showTierFilter = false,
}: AuditResultsFiltersPanelProps) {
  useRegionalTime()
  const active = isRowFiltersActive(filters)
  const { healFrom, healTo } = normalizeHealDateRange(
    filters.healFrom,
    filters.healTo
  )
  const dateRangeLabel = getDateRangeLabel(healFrom, healTo)

  const update = (patch: Partial<AuditResultsRowFilters>) => {
    onChange({ ...filters, ...patch })
  }

  const updateHealDateRange = (
    field: "healFrom" | "healTo",
    value: string
  ) => {
    const base = normalizeHealDateRange(filters.healFrom, filters.healTo)
    onChange({
      ...filters,
      ...applyHealDateRangeChange(base, field, value),
    })
  }

  useEffect(() => {
    if (
      filters.healFrom &&
      filters.healTo &&
      filters.healFrom > filters.healTo
    ) {
      onChange({
        ...filters,
        ...normalizeHealDateRange(filters.healFrom, filters.healTo),
      })
    }
  }, [filters.healFrom, filters.healTo])

  return (
    <div className="min-w-0 space-y-3 rounded-lg border border-[#E5E7EB] bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2 text-sm font-bold text-[#202124]">
          <Filter className="h-4 w-4 shrink-0 text-[#5F6368]" aria-hidden />
          Filter Results
        </div>
        <div className="flex flex-wrap items-center justify-end gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            className={toolbarButtonClass}
            onClick={onCollapseAll}
          >
            {collapseAllLabel}
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            className={toolbarButtonClass}
            disabled={selectAllDisabled}
            title={selectAllTitle}
            onClick={onSelectAll}
          >
            {selectAllLabel}
          </Button>
          {showRunActions && onRunActions ? (
            <Button
              type="button"
              size="sm"
              className="h-8 bg-primary px-4 text-sm font-semibold text-white hover:bg-primary/90 disabled:opacity-50"
              disabled={runActionsDisabled}
              title={runActionsTitle}
              onClick={onRunActions}
            >
              {runActionsLabel} ({selectedCount})
            </Button>
          ) : null}
          {onSelectHealed ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              className={rollbackToolbarButtonClass}
              disabled={selectHealedDisabled}
              title={selectHealedTitle}
              onClick={onSelectHealed}
            >
              {selectHealedLabel}
            </Button>
          ) : null}
          {showRollBackActions && onRollBackActions ? (
            <Button
              type="button"
              size="sm"
              className="h-8 bg-amber-600 px-4 text-sm font-semibold text-white hover:bg-amber-700 disabled:opacity-50"
              disabled={rollBackActionsDisabled}
              title={rollBackActionsTitle}
              onClick={onRollBackActions}
            >
              {rollBackActionsLabel} ({rollbackSelectedCount})
            </Button>
          ) : null}
          {allRowsSelected && onAutoHealAll ? (
            <div
              className={`relative overflow-hidden rounded-md ${
                showAutoHealShimmer ? "animate-button-bounce" : ""
              }`}
            >
              <Button
                type="button"
                size="sm"
                className="relative z-10 h-8 bg-gradient-to-r from-emerald-500 to-indigo-600 px-6 text-xs text-white hover:from-emerald-600 hover:to-indigo-700 disabled:opacity-50"
                disabled={autoHealDisabled}
                title={autoHealTitle}
                onClick={onAutoHealAll}
              >
                {autoHealAllLabel}
              </Button>
              {showAutoHealShimmer ? (
                <div className="pointer-events-none absolute inset-0 rounded-md bg-gradient-to-r from-transparent via-white/40 to-transparent animate-shimmer" />
              ) : null}
            </div>
          ) : null}
          {allRollbackRowsSelected && onRollBackAll ? (
            <div
              className={`relative overflow-hidden rounded-md ${
                showRollBackAllShimmer ? "animate-button-bounce" : ""
              }`}
            >
              <Button
                type="button"
                size="sm"
                className="relative z-10 h-8 bg-gradient-to-r from-amber-500 to-orange-600 px-6 text-xs text-white hover:from-amber-600 hover:to-orange-700 disabled:opacity-50"
                disabled={rollBackAllDisabled}
                title={rollBackAllTitle}
                onClick={onRollBackAll}
              >
                {rollBackAllLabel}
              </Button>
              {showRollBackAllShimmer ? (
                <div className="pointer-events-none absolute inset-0 rounded-md bg-gradient-to-r from-transparent via-white/40 to-transparent animate-shimmer" />
              ) : null}
            </div>
          ) : null}
        </div>
      </div>

      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="relative min-w-0 flex-1 lg:max-w-xl">
          <Search
            className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400"
            aria-hidden
          />
          <Input
            type="search"
            className="h-9 bg-white pl-9 text-sm"
            placeholder="Search by detail, metadata, scenario..."
            value={filters.searchText}
            onChange={(e) => update({ searchText: e.target.value })}
          />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge
            variant="outline"
            className="rounded-full border-0 bg-[#E8F5E9] px-2.5 py-0.5 text-xs font-medium text-[#2E7D32]"
          >
            Active heal: {summary.active}
          </Badge>
          <Badge
            variant="outline"
            className="rounded-full border-0 bg-[#FFF3E0] px-2.5 py-0.5 text-xs font-medium text-[#EF6C00]"
          >
            Rolled back: {summary.rolledBack}
          </Badge>
          <Badge
            variant="outline"
            className="rounded-full border-0 bg-[#F3F4F6] px-2.5 py-0.5 text-xs font-medium text-[#4B5563]"
          >
            Ever healed: {summary.healed}
          </Badge>
          {active ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 px-2 text-xs"
              onClick={() => onChange(defaultAuditResultsRowFilters())}
            >
              <X className="mr-1 h-3.5 w-3.5" />
              Clear filters
            </Button>
          ) : null}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-6">
        <div className="space-y-1">
          <label className="text-xs font-medium text-gray-900">Heal status</label>
          <Select
            value={filters.healStatus}
            onValueChange={(value) => update({ healStatus: value })}
          >
            <SelectTrigger className="h-9 bg-white text-sm">
              <SelectValue placeholder="All heal statuses" />
            </SelectTrigger>
            <SelectContent>
              {HEAL_STATUS_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="space-y-1">
          <label className="text-xs font-medium text-gray-900">Healed / rolled back by</label>
          <Select
            value={filters.healUser}
            onValueChange={(value) => update({ healUser: value })}
          >
            <SelectTrigger className="h-9 bg-white text-sm">
              <SelectValue placeholder="All users" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All users</SelectItem>
              {healUsers.map((user) => (
                <SelectItem key={user} value={user}>
                  {user}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="space-y-1">
          <label className="text-xs font-medium text-gray-900">Issue type</label>
          <Select
            value={filters.issueType}
            onValueChange={(value) => update({ issueType: value })}
          >
            <SelectTrigger className="h-9 bg-white text-sm">
              <SelectValue placeholder="All issue types" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All issue types</SelectItem>
              {issueTypes.map((type) => (
                <SelectItem key={type} value={type}>
                  {type}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        {ENV_CLASSIFY_LABEL ? (
        <div className="space-y-1">
          <label className="text-xs font-medium text-gray-900">Fix type</label>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                type="button"
                variant="outline"
                className="h-9 w-full justify-between bg-white px-3 text-sm font-normal text-gray-700"
                title={
                  filters.healChannels.length > 0
                    ? filters.healChannels.join(", ")
                    : "All fix types"
                }
              >
                <span
                  className={`min-w-0 flex-1 truncate text-left ${
                    filters.healChannels.length > 0 ? "text-gray-900" : "text-gray-500"
                  }`}
                >
                  {getHealChannelFilterLabel(filters.healChannels)}
                </span>
                <ChevronDown className="h-4 w-4 shrink-0 opacity-50" aria-hidden />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent
              align="start"
              className="w-[var(--radix-dropdown-menu-trigger-width)]"
            >
              {healChannels.length === 0 ? (
                <div className="px-2 py-1.5 text-xs text-gray-500">No fix types in results</div>
              ) : (
                healChannels.map((channel) => (
                  <DropdownMenuCheckboxItem
                    key={channel}
                    checked={filters.healChannels.includes(channel)}
                    onCheckedChange={(checked) => {
                      const next = checked
                        ? [...filters.healChannels, channel]
                        : filters.healChannels.filter((value) => value !== channel)
                      update({ healChannels: next })
                    }}
                    onSelect={(event) => event.preventDefault()}
                  >
                    {channel}
                  </DropdownMenuCheckboxItem>
                ))
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
        ) : null}

        <div className="space-y-1">
          <label className="text-xs font-medium text-gray-900">Interaction type</label>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                type="button"
                variant="outline"
                className="h-9 w-full justify-between bg-white px-3 text-sm font-normal text-gray-700"
                title={
                  filters.interactionTypes.length > 0
                    ? filters.interactionTypes.join(", ")
                    : "All interaction types"
                }
              >
                <span
                  className={`min-w-0 flex-1 truncate text-left ${
                    filters.interactionTypes.length > 0 ? "text-gray-900" : "text-gray-500"
                  }`}
                >
                  {getInteractionTypeFilterLabel(filters.interactionTypes)}
                </span>
                <ChevronDown className="h-4 w-4 shrink-0 opacity-50" aria-hidden />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent
              align="start"
              className="max-h-64 w-[var(--radix-dropdown-menu-trigger-width)] overflow-y-auto"
            >
              {interactionTypes.length === 0 ? (
                <div className="px-2 py-1.5 text-xs text-gray-500">No interaction types in results</div>
              ) : (
                interactionTypes.map((type) => (
                  <DropdownMenuCheckboxItem
                    key={type}
                    checked={filters.interactionTypes.includes(type)}
                    onCheckedChange={(checked) => {
                      const next = checked
                        ? [...filters.interactionTypes, type]
                        : filters.interactionTypes.filter((value) => value !== type)
                      update({ interactionTypes: next })
                    }}
                    onSelect={(event) => event.preventDefault()}
                  >
                    {type}
                  </DropdownMenuCheckboxItem>
                ))
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>

        {showTierFilter ? (
          <div className="space-y-1">
            <label className="text-xs font-medium text-gray-900">Tier</label>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  type="button"
                  variant="outline"
                  className="h-9 w-full justify-between bg-white px-3 text-sm font-normal text-gray-700"
                  title={
                    (filters.tiers ?? []).length > 0
                      ? (filters.tiers ?? [])
                          .map(
                            (key) =>
                              AUDIT_TIER_MARKERS.find((marker) => marker.key === key)?.label ??
                              key
                          )
                          .join(", ")
                      : "All tiers"
                  }
                >
                  <span
                    className={`min-w-0 flex-1 truncate text-left ${
                      (filters.tiers ?? []).length > 0 ? "text-gray-900" : "text-gray-500"
                    }`}
                  >
                    {getTierFilterLabel(filters.tiers ?? [])}
                  </span>
                  <ChevronDown className="h-4 w-4 shrink-0 opacity-50" aria-hidden />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent
                align="start"
                className="max-h-64 w-[var(--radix-dropdown-menu-trigger-width)] overflow-y-auto"
              >
                {AUDIT_TIER_MARKERS.map((marker) => (
                  <DropdownMenuCheckboxItem
                    key={marker.key}
                    checked={(filters.tiers ?? []).includes(marker.key)}
                    onCheckedChange={(checked) => {
                      const current = filters.tiers ?? []
                      const next = checked
                        ? [...current, marker.key]
                        : current.filter((value) => value !== marker.key)
                      update({ tiers: next })
                    }}
                    onSelect={(event) => event.preventDefault()}
                  >
                    <span className="flex items-center gap-2">
                      <InteractionTierMarker marker={marker} />
                      <span>
                        {marker.key === "not_applicable" ? "Non relevant" : marker.label}
                      </span>
                    </span>
                  </DropdownMenuCheckboxItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        ) : null}

        <div className="min-w-0 space-y-1">
          <label className="text-xs font-medium text-gray-900">Date range</label>
          <Popover>
            <PopoverTrigger asChild>
              <Button
                type="button"
                variant="outline"
                className="h-9 w-full min-w-0 justify-start overflow-hidden bg-white px-3 text-sm font-normal text-gray-700"
                title={dateRangeLabel}
              >
                <Calendar className="mr-2 h-4 w-4 shrink-0 text-gray-500" aria-hidden />
                <span
                  className={`min-w-0 flex-1 truncate text-left ${
                    healFrom || healTo ? "text-gray-900" : "text-gray-500"
                  }`}
                >
                  {dateRangeLabel}
                </span>
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-auto p-3" align="start">
              <div className="space-y-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-gray-600">From</label>
                  <Input
                    type="date"
                    className="h-8 bg-white text-xs"
                    value={healFrom}
                    max={healTo || undefined}
                    onChange={(e) => updateHealDateRange("healFrom", e.target.value)}
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs font-medium text-gray-600">To</label>
                  <Input
                    type="date"
                    className="h-8 bg-white text-xs"
                    value={healTo}
                    min={healFrom || undefined}
                    onChange={(e) => updateHealDateRange("healTo", e.target.value)}
                  />
                </div>
                {healFrom || healTo ? (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="h-7 w-full text-xs"
                    onClick={() => update({ healFrom: "", healTo: "" })}
                  >
                    Clear date range
                  </Button>
                ) : null}
              </div>
            </PopoverContent>
          </Popover>
        </div>
      </div>
    </div>
  )
}
