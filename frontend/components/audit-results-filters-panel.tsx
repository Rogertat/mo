"use client"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  defaultAuditResultsRowFilters,
  isRowFiltersActive,
  type AuditResultsRowFilters,
} from "@/lib/audit-results-filters"
import { Filter, X } from "lucide-react"

type AuditResultsFiltersPanelProps = {
  filters: AuditResultsRowFilters
  onChange: (next: AuditResultsRowFilters) => void
  interactionTypes: string[]
  healUsers: string[]
  summary: {
    showing: number
    total: number
    active: number
    rolledBack: number
    healed: number
  }
}

const HEAL_STATUS_OPTIONS = [
  { value: "all", label: "All heal statuses" },
  { value: "none", label: "Not healed" },
  { value: "active", label: "Active heal" },
  { value: "rolled_back", label: "Rolled back" },
  { value: "healed", label: "Ever healed" },
]

export function AuditResultsFiltersPanel({
  filters,
  onChange,
  interactionTypes,
  healUsers,
  summary,
}: AuditResultsFiltersPanelProps) {
  const active = isRowFiltersActive(filters)

  const update = (patch: Partial<AuditResultsRowFilters>) => {
    onChange({ ...filters, ...patch })
  }

  return (
    <div className="rounded-lg border border-gray-200 bg-gray-50/80 p-3 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold text-gray-800">
          <Filter className="h-4 w-4" />
          Filter results
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="outline" className="text-xs">
            Showing {summary.showing} of {summary.total}
          </Badge>
          <Badge variant="outline" className="text-xs border-emerald-200 text-emerald-700">
            Active heal: {summary.active}
          </Badge>
          <Badge variant="outline" className="text-xs border-amber-200 text-amber-700">
            Rolled back: {summary.rolledBack}
          </Badge>
          <Badge variant="outline" className="text-xs">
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
              <X className="h-3.5 w-3.5 mr-1" />
              Clear filters
            </Button>
          ) : null}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-3">
        <div className="space-y-1">
          <label className="text-xs font-medium text-gray-600">Interaction type</label>
          <Select
            value={filters.interactionType}
            onValueChange={(value) => update({ interactionType: value })}
          >
            <SelectTrigger className="h-8 text-xs bg-white">
              <SelectValue placeholder="All interaction types" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All interaction types</SelectItem>
              {interactionTypes.map((type) => (
                <SelectItem key={type} value={type}>
                  {type}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <div className="space-y-1">
          <label className="text-xs font-medium text-gray-600">Heal status</label>
          <Select
            value={filters.healStatus}
            onValueChange={(value) => update({ healStatus: value })}
          >
            <SelectTrigger className="h-8 text-xs bg-white">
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
          <label className="text-xs font-medium text-gray-600">Healed / rolled back by</label>
          <Select
            value={filters.healUser}
            onValueChange={(value) => update({ healUser: value })}
          >
            <SelectTrigger className="h-8 text-xs bg-white">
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
          <label className="text-xs font-medium text-gray-600">Heal from date</label>
          <Input
            type="date"
            className="h-8 text-xs bg-white"
            value={filters.healFrom}
            onChange={(e) => update({ healFrom: e.target.value })}
          />
        </div>

        <div className="space-y-1">
          <label className="text-xs font-medium text-gray-600">Heal to date</label>
          <Input
            type="date"
            className="h-8 text-xs bg-white"
            value={filters.healTo}
            onChange={(e) => update({ healTo: e.target.value })}
          />
        </div>

        <div className="space-y-1 md:col-span-2">
          <label className="text-xs font-medium text-gray-600">Search issues</label>
          <Input
            type="search"
            className="h-8 text-xs bg-white"
            placeholder="Search detail, metadata, scenario, interaction…"
            value={filters.searchText}
            onChange={(e) => update({ searchText: e.target.value })}
          />
        </div>
      </div>
    </div>
  )
}
