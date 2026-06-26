"use client"

import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { Filter, Loader2, Plus, Save, Search } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Checkbox } from "@/components/ui/checkbox"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { toast } from "@/components/ui/use-toast"
import { ProjectPagination } from "@/components/project-pagination"
import {
  auditInteractionFiltersStateToApiPayload,
  fetchAuditInteractionFiltersPayload,
  saveAuditInteractionFiltersPayload,
  type AuditInteractionFilterKeySpec,
  type AuditInteractionFiltersApiPayload,
  type AuditInteractionFiltersState,
} from "@/lib/audit-interaction-filter-config"

function emptyState(): AuditInteractionFiltersState {
  return {
    filterKeys: [],
    scenarioFilterKey: {},
    scenarioFilterKeyPrefix: {},
    linkKindFilterKey: {},
    placementFilterKey: {},
    interactionKindFilterKey: {},
    logoHomeRule: {},
    defaultClickFilterKey: null,
    filterKeyToIssueTypes: {},
  }
}

function payloadToState(payload: AuditInteractionFiltersApiPayload): AuditInteractionFiltersState {
  return {
    filterKeys: (payload.filter_keys || []).map((item) => ({
      key: String(item.key || ""),
      label: String(item.label || item.key || ""),
      description: item.description ?? null,
      engine_gate: item.engine_gate ?? null,
      taxonomy_category_key: item.taxonomy_category_key ?? null,
      taxonomy_category_label: item.taxonomy_category_label ?? null,
      taxonomy_category_sort_order: Number(item.taxonomy_category_sort_order || 0),
      execution_profile: item.execution_profile ?? null,
      is_active: item.is_active !== false,
      sort_order: Number(item.sort_order || 0),
      heal_issue_types: item.heal_issue_types || [],
    })),
    scenarioFilterKey: { ...(payload.scenario_filter_key || {}) },
    scenarioFilterKeyPrefix: { ...(payload.scenario_filter_key_prefix || {}) },
    linkKindFilterKey: { ...(payload.link_kind_filter_key || {}) },
    placementFilterKey: { ...(payload.placement_filter_key || {}) },
    interactionKindFilterKey: { ...(payload.interaction_kind_filter_key || {}) },
    logoHomeRule: { ...(payload.logo_home_rule || {}) },
    defaultClickFilterKey: payload.default_click_filter_key ?? null,
    filterKeyToIssueTypes: { ...(payload.filter_key_to_issue_types || {}) },
  }
}

function profileBadgeClass(profile: string | null | undefined): string {
  const value = String(profile || "").toLowerCase()
  if (value === "heavy") return "bg-amber-50 text-amber-800 border-amber-200"
  if (value === "medium") return "bg-blue-50 text-blue-800 border-blue-200"
  if (value === "light") return "bg-green-50 text-green-800 border-green-200"
  return "bg-muted text-muted-foreground border-border"
}

export function AuditInteractionFiltersSettings() {
  const [state, setState] = useState<AuditInteractionFiltersState>(emptyState())
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [search, setSearch] = useState("")
  const [categoryFilter, setCategoryFilter] = useState<string>("all")
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("all")
  const [currentPage, setCurrentPage] = useState(1)
  const [pageSize, setPageSize] = useState(15)
  const [draftKeys, setDraftKeys] = useState<Set<string>>(new Set())
  const draftRowIds = useRef<Map<string, string>>(new Map())

  const loadFilters = useCallback(async () => {
    setIsLoading(true)
    try {
      const payload = await fetchAuditInteractionFiltersPayload()
      setState(payloadToState(payload))
    } catch (error) {
      toast({
        title: "Failed to load interaction filters",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadFilters()
  }, [loadFilters])

  const handleSave = async () => {
    const normalizedKeys = state.filterKeys.map((item) => ({
      ...item,
      key: item.key.trim(),
      label: item.label.trim() || item.key.trim(),
    }))
    const trimmedKeys = normalizedKeys.map((item) => item.key)
    if (trimmedKeys.some((key) => !key)) {
      toast({
        title: "Missing key",
        description: "Every interaction must have a key before saving.",
        variant: "destructive",
      })
      return
    }
    const duplicateKeys = trimmedKeys.filter((key, index) => trimmedKeys.indexOf(key) !== index)
    if (duplicateKeys.length > 0) {
      toast({
        title: "Duplicate keys",
        description: `Resolve duplicate keys: ${[...new Set(duplicateKeys)].join(", ")}`,
        variant: "destructive",
      })
      return
    }

    setIsSaving(true)
    try {
      await saveAuditInteractionFiltersPayload(
        auditInteractionFiltersStateToApiPayload({ ...state, filterKeys: normalizedKeys })
      )
      toast({ title: "Interaction filters saved" })
      setDraftKeys(new Set())
      draftRowIds.current.clear()
      await loadFilters()
    } catch (error) {
      toast({
        title: "Failed to save interaction filters",
        description: error instanceof Error ? error.message : "Unknown error",
        variant: "destructive",
      })
    } finally {
      setIsSaving(false)
    }
  }

  const updateKey = (key: string, patch: Partial<AuditInteractionFilterKeySpec>) => {
    setState((prev) => ({
      ...prev,
      filterKeys: prev.filterKeys.map((item) => (item.key === key ? { ...item, ...patch } : item)),
    }))
  }

  const renameKey = (oldKey: string, newKey: string) => {
    setState((prev) => ({
      ...prev,
      filterKeys: prev.filterKeys.map((item) =>
        item.key === oldKey ? { ...item, key: newKey } : item
      ),
    }))
    setDraftKeys((prev) => {
      if (!prev.has(oldKey)) return prev
      const next = new Set(prev)
      next.delete(oldKey)
      next.add(newKey)
      return next
    })
    const stableId = draftRowIds.current.get(oldKey)
    if (stableId) {
      draftRowIds.current.delete(oldKey)
      draftRowIds.current.set(newKey, stableId)
    }
  }

  const addInteraction = () => {
    const existing = new Set(state.filterKeys.map((item) => item.key))
    let key = "new_interaction"
    let suffix = 1
    while (existing.has(key)) {
      key = `new_interaction_${suffix}`
      suffix += 1
    }

    const maxSort = state.filterKeys.reduce((max, item) => Math.max(max, item.sort_order ?? 0), 0)

    setState((prev) => ({
      ...prev,
      filterKeys: [
        ...prev.filterKeys,
        {
          key,
          label: "New interaction",
          description: null,
          engine_gate: null,
          taxonomy_category_key: null,
          taxonomy_category_label: null,
          taxonomy_category_sort_order: 0,
          execution_profile: "light",
          is_active: true,
          sort_order: maxSort + 1,
          heal_issue_types: [],
        },
      ],
    }))
    setDraftKeys((prev) => new Set(prev).add(key))
    draftRowIds.current.set(key, `draft-${Date.now()}-${suffix}`)
    setSearch("")
    setCategoryFilter("all")
    setStatusFilter("all")

    const nextTotal = state.filterKeys.length + 1
    setCurrentPage(Math.max(1, Math.ceil(nextTotal / pageSize)))
  }

  const isDraftRow = (key: string) => draftKeys.has(key)

  const categoryOptions = useMemo(() => {
    const seen = new Map<string, number>()
    for (const item of state.filterKeys) {
      const label = item.taxonomy_category_label || "Uncategorized"
      const order = item.taxonomy_category_sort_order ?? 0
      if (!seen.has(label) || (seen.get(label) ?? 0) > order) {
        seen.set(label, order)
      }
    }
    return [...seen.entries()]
      .sort((a, b) => a[1] - b[1] || a[0].localeCompare(b[0]))
      .map(([label]) => label)
  }, [state.filterKeys])

  const filteredKeys = useMemo(() => {
    const q = search.trim().toLowerCase()
    return [...state.filterKeys]
      .filter((item) => {
        const matchesSearch =
          !q ||
          item.key.toLowerCase().includes(q) ||
          item.label.toLowerCase().includes(q) ||
          (item.taxonomy_category_label || "").toLowerCase().includes(q) ||
          (item.engine_gate || "").toLowerCase().includes(q)
        const matchesCategory =
          categoryFilter === "all" || (item.taxonomy_category_label || "Uncategorized") === categoryFilter
        const matchesStatus =
          statusFilter === "all" ||
          (statusFilter === "active" ? item.is_active : !item.is_active)
        return matchesSearch && matchesCategory && matchesStatus
      })
      .sort((a, b) => {
        const catOrder = (a.taxonomy_category_sort_order ?? 0) - (b.taxonomy_category_sort_order ?? 0)
        if (catOrder !== 0) return catOrder
        const catLabel = (a.taxonomy_category_label || "").localeCompare(b.taxonomy_category_label || "")
        if (catLabel !== 0) return catLabel
        return (a.sort_order ?? 0) - (b.sort_order ?? 0) || a.label.localeCompare(b.label)
      })
  }, [state.filterKeys, search, categoryFilter, statusFilter])

  const totalPages = Math.max(1, Math.ceil(filteredKeys.length / pageSize))
  const paginatedKeys = useMemo(() => {
    const start = (currentPage - 1) * pageSize
    return filteredKeys.slice(start, start + pageSize)
  }, [filteredKeys, currentPage, pageSize])

  useEffect(() => {
    setCurrentPage(1)
  }, [search, categoryFilter, statusFilter, pageSize])

  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(totalPages)
    }
  }, [currentPage, totalPages])

  if (isLoading) {
    return (
      <div className="flex items-center justify-center gap-2 rounded-xl border bg-card p-12 text-sm text-muted-foreground shadow-sm">
        <Loader2 className="h-5 w-5 animate-spin" />
        Loading interaction filter registry...
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <h3 className="text-2xl font-semibold tracking-tight flex items-center gap-2">
            <Filter className="h-5 w-5" />
            Interaction Filter Registry
          </h3>
          <p className="text-sm text-muted-foreground max-w-3xl">
            Manage interaction filter keys with taxonomy categories for audit scope and heal routing.
            {state.filterKeys.length > 0 ? ` ${state.filterKeys.length} keys configured.` : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="outline" onClick={addInteraction}>
            <Plus className="h-4 w-4 mr-2" />
            Add interaction
          </Button>
          <Button
            type="button"
            className="bg-green-600 hover:bg-green-700"
            disabled={isSaving}
            onClick={() => void handleSave()}
          >
            {isSaving ? (
              <Loader2 className="h-4 w-4 mr-2 animate-spin" />
            ) : (
              <Save className="h-4 w-4 mr-2" />
            )}
            Save filters
          </Button>
        </div>
      </div>

      <div className="flex flex-col gap-3 md:flex-row md:items-center">
        <div className="relative w-full md:flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="Search by key, label, category, or engine gate..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <Select value={categoryFilter} onValueChange={setCategoryFilter}>
          <SelectTrigger className="w-full md:w-[220px]">
            <SelectValue placeholder="All categories" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All categories</SelectItem>
            {categoryOptions.map((category) => (
              <SelectItem key={category} value={category}>
                {category}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Select value={statusFilter} onValueChange={(v: "all" | "active" | "inactive") => setStatusFilter(v)}>
          <SelectTrigger className="w-full md:w-[160px]">
            <SelectValue placeholder="All status" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All status</SelectItem>
            <SelectItem value="active">Active</SelectItem>
            <SelectItem value="inactive">Inactive</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className="overflow-x-auto rounded-lg border border-[#D1D5DB] bg-white">
        <Table>
          <TableHeader>
            <TableRow className="website-list-table-head border-b border-[#D1D5DB] hover:bg-transparent">
              <TableHead className="dashboard-table-head min-w-[140px] px-4 py-3.5 text-left font-semibold">
                Key
              </TableHead>
              <TableHead className="dashboard-table-head min-w-[160px] px-4 py-3.5 text-left font-semibold">
                Label
              </TableHead>
              <TableHead className="dashboard-table-head min-w-[160px] px-4 py-3.5 text-left font-semibold">
                Category
              </TableHead>
              <TableHead className="dashboard-table-head min-w-[130px] px-4 py-3.5 text-left font-semibold">
                Engine gate
              </TableHead>
              <TableHead className="dashboard-table-head w-[110px] px-4 py-3.5 text-left font-semibold">
                Profile
              </TableHead>
              <TableHead className="dashboard-table-head w-[72px] px-4 py-3.5 text-center font-semibold">
                Active
              </TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {paginatedKeys.length === 0 ? (
              <TableRow>
                <TableCell colSpan={6} className="h-24 text-center text-muted-foreground">
                  No interaction filters match your filters.
                </TableCell>
              </TableRow>
            ) : (
              paginatedKeys.map((item, rowIndex) => (
                <TableRow
                  key={draftRowIds.current.get(item.key) ?? item.key}
                  className={[
                    "border-b border-[#E5E7EB] hover:bg-muted/30",
                    rowIndex % 2 === 1 ? "bg-muted/10" : "",
                    !item.is_active ? "opacity-60" : "",
                    isDraftRow(item.key) ? "bg-green-50/50" : "",
                  ].join(" ")}
                >
                  <TableCell className="px-4 py-3 align-top">
                    {isDraftRow(item.key) ? (
                      <Input
                        value={item.key}
                        className="h-8 text-sm font-mono"
                        placeholder="interaction_key"
                        onChange={(e) => renameKey(item.key, e.target.value)}
                      />
                    ) : (
                      <code className="rounded bg-muted px-1.5 py-0.5 text-xs font-mono text-foreground">
                        {item.key}
                      </code>
                    )}
                  </TableCell>
                  <TableCell className="px-4 py-3 align-top">
                    <Input
                      value={item.label}
                      className="h-8 text-sm"
                      onChange={(e) => updateKey(item.key, { label: e.target.value })}
                    />
                  </TableCell>
                  <TableCell className="px-4 py-3 align-top">
                    <div className="space-y-1.5">
                      <Input
                        value={item.taxonomy_category_label || ""}
                        className="h-8 text-sm"
                        placeholder="Category label"
                        onChange={(e) => updateKey(item.key, { taxonomy_category_label: e.target.value })}
                      />
                      {isDraftRow(item.key) ? (
                        <Input
                          value={item.taxonomy_category_key || ""}
                          className="h-8 text-xs font-mono"
                          placeholder="category_key"
                          onChange={(e) => updateKey(item.key, { taxonomy_category_key: e.target.value })}
                        />
                      ) : (
                        <span className="block text-xs text-muted-foreground truncate max-w-[180px]">
                          {item.taxonomy_category_key || "—"}
                        </span>
                      )}
                    </div>
                  </TableCell>
                  <TableCell className="px-4 py-3 align-top">
                    <Input
                      value={item.engine_gate || ""}
                      className="h-8 text-sm font-mono"
                      placeholder="probe name"
                      onChange={(e) => updateKey(item.key, { engine_gate: e.target.value })}
                    />
                  </TableCell>
                  <TableCell className="px-4 py-3 align-top">
                    <div className="space-y-1.5">
                      <Input
                        value={item.execution_profile || ""}
                        className="h-8 text-sm"
                        placeholder="light"
                        onChange={(e) => updateKey(item.key, { execution_profile: e.target.value })}
                      />
                      {item.execution_profile ? (
                        <Badge
                          variant="outline"
                          className={`text-[10px] font-medium ${profileBadgeClass(item.execution_profile)}`}
                        >
                          {item.execution_profile}
                        </Badge>
                      ) : null}
                    </div>
                  </TableCell>
                  <TableCell className="px-4 py-3 align-middle text-center">
                    <Checkbox
                      checked={item.is_active}
                      onCheckedChange={(v) => updateKey(item.key, { is_active: !!v })}
                    />
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      <ProjectPagination
        currentPage={currentPage}
        totalPages={totalPages}
        totalCount={filteredKeys.length}
        pageSize={pageSize}
        onPageChange={setCurrentPage}
        onPageSizeChange={setPageSize}
      />
    </div>
  )
}
