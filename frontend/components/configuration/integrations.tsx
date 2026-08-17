"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  CheckCircle,
  ChevronDown,
  ChevronUp,
  Filter,
  Link2,
  RotateCcw,
  Search,
  XCircle,
} from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Checkbox } from "@/components/ui/checkbox"
import { Switch } from "@/components/ui/switch"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useToast } from "@/components/ui/use-toast"
import { cn } from "@/lib/utils"
import { IntegrationConnectDialog } from "@/components/configuration/integration-connect-dialog"
import { AepIntegrationConnectDialog } from "@/components/configuration/aep-integration-connect-dialog"
import { GtmIntegrationConnectDialog } from "@/components/configuration/gtm-integration-connect-dialog"
import { LaunchIntegrationConnectDialog } from "@/components/configuration/launch-integration-connect-dialog"
import {
  INTEGRATION_FORMS,
  INTEGRATION_NAME_TO_ID,
  MARKETING_INTEGRATION_DEFS,
} from "@/lib/configuration/integration-forms"
import {
  connectIntegration,
  disconnectIntegration,
  fetchIntegrationCatalog,
  fetchIntegrationConnections,
  fetchIntegrationCredentials,
  setIntegrationEnabled,
  type IntegrationCatalogItem,
} from "@/lib/api/configuration-api"
import { ApiError } from "@/lib/api-config"

type CardItem = IntegrationCatalogItem & {
  groupKey: string
  groupLabel: string
}

type ConnectedRow = {
  key: string
  name: string
  category: string
  auth: string
  lastUpdated?: string | null
  lastSynced: string
  records: string
  health: string
  status: string
}

type ConnectedSortColumn =
  | "integration"
  | "category"
  | "auth"
  | "synced"
  | "records"
  | "health"
type SortDirection = "asc" | "desc"

function connectedSortValue(row: ConnectedRow, column: ConnectedSortColumn): string | number {
  if (column === "synced") {
    const t = row.lastUpdated ? Date.parse(String(row.lastUpdated)) : 0
    return Number.isFinite(t) ? t : 0
  }
  if (column === "integration") return row.name.toLowerCase()
  if (column === "category") return row.category.toLowerCase()
  if (column === "auth") return row.auth.toLowerCase()
  if (column === "records") return row.records.toLowerCase()
  return row.health.toLowerCase()
}

function IntegrationLogo({ item }: Readonly<{ item: { name: string; logoBg: string } }>) {
  return (
    <div
      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-[10px] font-bold text-white"
      style={{ background: item.logoBg }}
    >
      {item.name.slice(0, 2).toUpperCase()}
    </div>
  )
}

function errMessage(e: unknown, fallback: string) {
  if (e instanceof ApiError) return e.message || fallback
  if (e instanceof Error) return e.message || fallback
  return fallback
}

export function Integrations({
  embedded = false,
}: Readonly<{
  embedded?: boolean
}> = {}) {
  const { toast } = useToast()
  const queryClient = useQueryClient()
  const [view, setView] = useState<"all" | "connected">("all")
  const [query, setQuery] = useState("")
  const [filtersOpen, setFiltersOpen] = useState(false)
  const [groupFilter, setGroupFilter] = useState("all")
  const [statusFilter, setStatusFilter] = useState("all-status")
  const [healthFilter, setHealthFilter] = useState("all")
  const [sortColumn, setSortColumn] = useState<ConnectedSortColumn | null>("synced")
  const [sortDirection, setSortDirection] = useState<SortDirection>("desc")
  const [togglingKey, setTogglingKey] = useState<string | null>(null)

  const { data: catalogGroups = [] } = useQuery({
    queryKey: ["integrationCatalog"],
    queryFn: () => fetchIntegrationCatalog(),
    staleTime: 30_000,
  })

  const { data: connections = [], refetch: refetchConnections } = useQuery({
    queryKey: ["integrationConnections"],
    queryFn: fetchIntegrationConnections,
    staleTime: 15_000,
  })

  const connectedByIntegration = useMemo(() => {
    const next = new Map<string, string>()
    for (const r of connections) {
      next.set(String(r.integration || "").toLowerCase(), String(r.status || "").toLowerCase())
    }
    return next
  }, [connections])

  const connectionsMetaByIntegration = useMemo(() => {
    const meta = new Map<string, { lastUpdated?: string | null; meta?: unknown }>()
    for (const r of connections) {
      meta.set(String(r.integration || "").toLowerCase(), {
        lastUpdated: r.lastUpdated ?? null,
        meta: r.meta ?? null,
      })
    }
    return meta
  }, [connections])

  const [marketingDialog, setMarketingDialog] = useState({
    open: false,
    integrationId: "",
    name: "",
  })
  const [marketingValues, setMarketingValues] = useState<Record<string, string | boolean>>({})
  const [marketingIsSubmitting, setMarketingIsSubmitting] = useState(false)

  const allCards: CardItem[] = useMemo(() => {
    const statusOverlay = connectedByIntegration
    return catalogGroups.flatMap((g) =>
      g.items.map((i) => {
        const live = statusOverlay.get(i.id)
        let status = i.status
        let badgeText = i.badgeText || "Available"
        if (live === "connected") {
          status = "connected"
          badgeText = "Connected"
        } else if (live === "pending") {
          status = "pending"
          badgeText = "Pending"
        } else if (live === "disabled") {
          status = "disabled"
          badgeText = "Disabled"
        }
        return {
          ...i,
          status,
          badgeText,
          groupKey: g.key,
          groupLabel: g.label,
        }
      }),
    )
  }, [catalogGroups, connectedByIntegration])

  const cardsForDisplay = useMemo(() => {
    const q = query.trim().toLowerCase()
    return allCards.filter((c) => {
      if (
        view === "connected" &&
        c.status !== "connected" &&
        c.status !== "disabled" &&
        c.status !== "pending"
      ) {
        return false
      }
      if (groupFilter !== "all" && c.groupKey !== groupFilter) return false
      if (statusFilter === "connected" && c.status !== "connected") return false
      if (statusFilter === "available" && c.status === "connected") return false
      if (statusFilter === "pending" && c.status !== "pending") return false
      if (statusFilter === "disabled" && c.status !== "disabled") return false
      if (!q) return true
      return (
        c.name.toLowerCase().includes(q) ||
        c.category.toLowerCase().includes(q) ||
        c.desc.toLowerCase().includes(q) ||
        c.id.toLowerCase().includes(q)
      )
    })
  }, [allCards, query, view, groupFilter, statusFilter])

  const groupsWithVisibleItems = useMemo(() => {
    const allowed = new Set(["tag", "analytics"])
    const byKey = new Map<string, { key: string; label: string; items: CardItem[] }>()
    for (const c of cardsForDisplay) {
      if (!allowed.has(c.groupKey)) continue
      if (!byKey.has(c.groupKey)) {
        byKey.set(c.groupKey, { key: c.groupKey, label: c.groupLabel, items: [] })
      }
      byKey.get(c.groupKey)!.items.push(c)
    }
    return (["tag", "analytics"] as const)
      .map((key) => byKey.get(key))
      .filter(Boolean) as {
      key: string
      label: string
      items: CardItem[]
    }[]
  }, [cardsForDisplay])

  const connectedIntegrations = useMemo(() => {
    const keys = new Set(
      Array.from(connectedByIntegration.entries())
        .filter(([, st]) => st === "connected" || st === "disabled" || st === "pending")
        .map(([k]) => k),
    )
    const rows: ConnectedRow[] = []
    for (const k of keys) {
      const d = MARKETING_INTEGRATION_DEFS[k]
      if (!d) continue
      const status = connectedByIntegration.get(k) ?? "connected"
      const lastUpdated = connectionsMetaByIntegration.get(k)?.lastUpdated ?? null
      rows.push({
        key: k,
        ...d,
        lastUpdated,
        lastSynced: lastUpdated
          ? String(lastUpdated).replace("T", " ").slice(0, 19)
          : "—",
        records: "—",
        health: (() => {
          if (status === "connected") return "Healthy"
          if (status === "disabled") return "Disabled"
          return "Pending"
        })(),
        status,
      })
    }
    rows.sort((a, b) => {
      const aTime = a.lastUpdated ? Date.parse(String(a.lastUpdated)) : 0
      const bTime = b.lastUpdated ? Date.parse(String(b.lastUpdated)) : 0
      const aValid = Number.isFinite(aTime) ? aTime : 0
      const bValid = Number.isFinite(bTime) ? bTime : 0
      if (bValid !== aValid) return bValid - aValid
      return a.name.localeCompare(b.name)
    })
    return rows
  }, [connectedByIntegration, connectionsMetaByIntegration])

  const filteredConnectedIntegrations = useMemo(() => {
    const q = query.trim().toLowerCase()
    let rows = connectedIntegrations.filter((r) => {
      if (healthFilter !== "all" && r.health.toLowerCase() !== healthFilter) return false
      if (statusFilter === "connected" && r.status !== "connected") return false
      if (statusFilter === "pending" && r.status !== "pending") return false
      if (statusFilter === "disabled" && r.status !== "disabled") return false
      if (!q) return true
      return (
        r.name.toLowerCase().includes(q) ||
        r.category.toLowerCase().includes(q) ||
        r.auth.toLowerCase().includes(q) ||
        r.health.toLowerCase().includes(q)
      )
    })

    if (sortColumn) {
      rows = [...rows].sort((a, b) => {
        const av = connectedSortValue(a, sortColumn)
        const bv = connectedSortValue(b, sortColumn)
        if (typeof av === "number" && typeof bv === "number") {
          return sortDirection === "asc" ? av - bv : bv - av
        }
        const cmp = String(av).localeCompare(String(bv), undefined, { sensitivity: "base" })
        return sortDirection === "asc" ? cmp : -cmp
      })
    }
    return rows
  }, [connectedIntegrations, query, healthFilter, statusFilter, sortColumn, sortDirection])

  const connectedCount = connectedIntegrations.filter((r) => r.status === "connected").length
  const disabledCount = connectedIntegrations.filter((r) => r.status === "disabled").length
  const configuredCount = connectedIntegrations.length

  const clearFilters = () => {
    setGroupFilter("all")
    setStatusFilter("all-status")
    setHealthFilter("all")
  }

  const hasActiveFilters =
    groupFilter !== "all" || statusFilter !== "all-status" || healthFilter !== "all"

  const toggleColumnSort = (column: ConnectedSortColumn) => {
    if (sortColumn === column) {
      setSortDirection((prev) => (prev === "asc" ? "desc" : "asc"))
      return
    }
    setSortColumn(column)
    setSortDirection(column === "synced" ? "desc" : "asc")
  }

  const tableHeadClass =
    "min-w-0 overflow-hidden text-ellipsis whitespace-nowrap border-b border-[#E5E7EB] px-3 py-3.5 text-left align-middle text-[14px] font-bold text-black"
  const tableCellClass =
    "min-w-0 overflow-hidden break-words border-b border-[#E5E7EB] px-3 py-3.5 align-middle text-[14px]"

  const renderSortableHead = (label: string, column: ConnectedSortColumn, className?: string) => {
    const active = sortColumn === column
    return (
      <th className={cn(tableHeadClass, className)}>
        <button
          type="button"
          className="inline-flex max-w-full items-center gap-1 overflow-hidden text-ellipsis"
          onClick={() => toggleColumnSort(column)}
          title={`Sort by ${label}`}
        >
          {label}
          {!active && <ArrowUpDown className="ml-1 h-3.5 w-3.5 shrink-0 text-gray-400" />}
          {active && sortDirection === "asc" && (
            <ArrowUp className="ml-1 h-3.5 w-3.5 shrink-0 text-gray-600" />
          )}
          {active && sortDirection === "desc" && (
            <ArrowDown className="ml-1 h-3.5 w-3.5 shrink-0 text-gray-600" />
          )}
        </button>
      </th>
    )
  }

  const refreshConnectionState = useCallback(async () => {
    await refetchConnections()
    await queryClient.invalidateQueries({ queryKey: ["integrationCatalog"] })
  }, [queryClient, refetchConnections])

  useEffect(() => {
    if (view === "connected") {
      refreshConnectionState().catch(() => {})
    }
  }, [view, refreshConnectionState])

  useEffect(() => {
    if (typeof window === "undefined") return
    try {
      const params = new URLSearchParams(window.location.search)
      if (params.get("openGtmConnect") !== "1") return
      params.delete("openGtmConnect")
      const nextSearch = params.toString()
      const nextUrl = `${window.location.pathname}${nextSearch ? `?${nextSearch}` : ""}${window.location.hash}`
      window.history.replaceState({}, document.title, nextUrl)
      void openMarketingDialog("Google Tag Manager")
    } catch {
      // ignore URL parse errors
    }
  }, [])

  async function onDisconnect(integration: string): Promise<boolean> {
    try {
      setMarketingIsSubmitting(true)
      const out = await disconnectIntegration(integration)
      if (!out?.ok) {
        toast({ title: out?.message || "Disconnect failed", variant: "destructive" })
        return false
      }
      toast({ title: out?.message || "Disconnected" })
      await refreshConnectionState()
      return true
    } catch (e) {
      toast({ title: errMessage(e, "Disconnect failed"), variant: "destructive" })
      return false
    } finally {
      setMarketingIsSubmitting(false)
    }
  }

  async function onToggleEnabled(integration: string, enabled: boolean) {
    if (togglingKey) return
    try {
      setTogglingKey(integration)
      const out = await setIntegrationEnabled(integration, enabled)
      if (!out?.ok) {
        toast({ title: out?.message || "Update failed", variant: "destructive" })
        return
      }
      toast({ title: out?.message || (enabled ? "Enabled" : "Disabled") })
      await refreshConnectionState()
    } catch (e) {
      toast({ title: errMessage(e, "Update failed"), variant: "destructive" })
    } finally {
      setTogglingKey(null)
    }
  }

  async function openMarketingDialog(name: string) {
    const integrationId = INTEGRATION_NAME_TO_ID[name]
    if (!integrationId) {
      toast({ title: `Connect flow for ${name} is not available yet.` })
      return
    }
    setMarketingDialog({ open: true, integrationId, name })
    await refreshConnectionState()
    try {
      setMarketingValues(
        (await fetchIntegrationCredentials(integrationId)) as Record<string, string | boolean>,
      )
    } catch {
      setMarketingValues({})
    }
  }

  async function onConnectMarketing(credentials: Record<string, string | boolean>) {
    const { integrationId, name } = marketingDialog
    if (!integrationId) throw new Error("No integration selected")
    if (marketingIsSubmitting) throw new Error("Connection already in progress")
    setMarketingIsSubmitting(true)
    try {
      toast({ title: `Connecting ${name}…` })
      const out = await connectIntegration(integrationId, credentials)
      if (!out?.ok) {
        throw new Error(out?.message || "Connection failed")
      }
      const provisioned = Boolean(out?.aep_provisioning?.schema_id)
      toast({
        title: out?.message || `${name} connected`,
        description: provisioned
          ? "Web Events schema, dataset, and datastream binding completed."
          : undefined,
      })
      await refreshConnectionState()
      setMarketingValues(
        (await fetchIntegrationCredentials(integrationId)) as Record<string, string | boolean>,
      )
    } catch (e) {
      toast({ title: errMessage(e, "Connection failed"), variant: "destructive" })
      throw e
    } finally {
      setMarketingIsSubmitting(false)
    }
  }

  async function onDisconnectMarketing() {
    const { integrationId } = marketingDialog
    if (!integrationId) throw new Error("No integration selected")
    const ok = await onDisconnect(integrationId)
    if (!ok) throw new Error("Disconnect failed")
    setMarketingValues({})
  }

  function onCardConnect(name: string) {
    void openMarketingDialog(name)
  }

  const searchAndFilterControls = (
    <div className="relative flex w-full items-center gap-2 sm:w-auto">
      <div className="relative min-w-[200px] flex-1 sm:w-[280px] sm:flex-none">
        <Search
          className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
          strokeWidth={1.5}
        />
        <Input
          type="search"
          placeholder="Search integrations…"
          className="h-10 w-full rounded-md border-[#E5E7EB] bg-white pl-9 text-[13px] shadow-none placeholder:text-[#9AA0A6] focus-visible:ring-1 focus-visible:ring-primary/20"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>

      <Button
        type="button"
        variant="outline"
        onClick={() => setFiltersOpen((open) => !open)}
        className={cn(
          "h-10 shrink-0 gap-2 rounded-md border-[#E5E7EB] bg-white px-3 text-sm font-medium text-[#374151] shadow-none hover:bg-[#F9FAFB]",
          filtersOpen && "border-[#198754]/40 bg-[#F7FBF9] text-[#198754]"
        )}
      >
        <Filter className="h-4 w-4" strokeWidth={1.5} />
        Filter
        {hasActiveFilters ? (
          <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-[#198754] px-1.5 text-[10px] font-semibold text-white">
            !
          </span>
        ) : null}
        {filtersOpen ? (
          <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
        ) : (
          <ChevronDown className="h-4 w-4" strokeWidth={1.75} />
        )}
      </Button>

      {filtersOpen ? (
        <div className="absolute right-0 top-[calc(100%+8px)] z-30 w-[min(100vw-2rem,560px)] rounded-md border border-[#E5E7EB] bg-white p-4 shadow-lg">
          <div className="mb-4 flex items-center justify-between gap-3">
            <button
              type="button"
              onClick={clearFilters}
              disabled={!hasActiveFilters}
              className="inline-flex items-center gap-1.5 text-sm font-medium text-[#9AA0A6] transition-colors hover:text-[#5F6368] disabled:opacity-40"
            >
              <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.75} />
              Clear Filters
            </button>
            <button
              type="button"
              onClick={() => setFiltersOpen(false)}
              className="rounded-md p-1 text-[#9AA0A6] hover:bg-[#F3F4F6] hover:text-[#5F6368]"
              aria-label="Collapse filters"
            >
              <ChevronUp className="h-4 w-4" strokeWidth={1.75} />
            </button>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 sm:gap-0">
            {view === "all" ? (
              <div className="space-y-3 sm:border-r sm:border-[#E5E7EB] sm:pr-4">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                  Category
                </p>
                {[
                  { value: "all", label: "All" },
                  { value: "tag", label: "Tag Management" },
                  { value: "analytics", label: "Analytics" },
                ].map((option) => (
                  <label
                    key={option.value}
                    className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                  >
                    <Checkbox
                      checked={groupFilter === option.value}
                      onCheckedChange={() => setGroupFilter(option.value)}
                      className="rounded-md"
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            ) : (
              <div className="space-y-3 sm:border-r sm:border-[#E5E7EB] sm:pr-4">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                  Health
                </p>
                {[
                  { value: "all", label: "All" },
                  { value: "healthy", label: "Healthy" },
                  { value: "pending", label: "Pending" },
                  { value: "disabled", label: "Disabled" },
                ].map((option) => (
                  <label
                    key={option.value}
                    className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                  >
                    <Checkbox
                      checked={healthFilter === option.value}
                      onCheckedChange={() => setHealthFilter(option.value)}
                      className="rounded-md"
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            )}

            <div className="space-y-3 sm:col-span-2 sm:pl-4">
              <p className="text-[11px] font-semibold uppercase tracking-wide text-[#6B7280]">
                Status
              </p>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {(view === "all"
                  ? [
                      { value: "all-status", label: "All" },
                      { value: "connected", label: "Connected" },
                      { value: "available", label: "Available" },
                      { value: "pending", label: "Pending" },
                      { value: "disabled", label: "Disabled" },
                    ]
                  : [
                      { value: "all-status", label: "All" },
                      { value: "connected", label: "Connected" },
                      { value: "pending", label: "Pending" },
                      { value: "disabled", label: "Disabled" },
                    ]
                ).map((option) => (
                  <label
                    key={option.value}
                    className="flex cursor-pointer items-center gap-2.5 text-sm text-[#374151]"
                  >
                    <Checkbox
                      checked={statusFilter === option.value}
                      onCheckedChange={() => setStatusFilter(option.value)}
                      className="rounded-md"
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  )

  return (
    <div
      className={cn(
        "min-h-full max-w-full flex-1 space-y-6 overflow-x-hidden bg-white",
        embedded ? "p-4 pt-6 md:p-8" : "p-7"
      )}
    >
      <div>
        <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
          Configuration
        </h2>
        <p className="text-sm text-[#5F6368]">
          Connect third-party tools and APIs to your product.
        </p>
      </div>

      <Tabs
        value={view === "connected" ? "connected" : "all"}
        onValueChange={(v) => {
          setView(v === "connected" ? "connected" : "all")
          setFiltersOpen(false)
          clearFilters()
          setQuery("")
        }}
      >
        <div className="relative z-20 flex flex-col gap-3 border-b border-[#E5E7EB] pb-3 sm:flex-row sm:items-center sm:justify-between">
          <TabsList className="w-fit gap-0.5 border-0 bg-transparent">
            <TabsTrigger value="all">All</TabsTrigger>
            <TabsTrigger value="connected">Connected</TabsTrigger>
          </TabsList>
          {searchAndFilterControls}
        </div>
      </Tabs>

      {view === "all" ? (
        <>
          {groupsWithVisibleItems.map((g) => (
            <div key={g.key} className="mt-5">
              <div className="mb-3 flex items-center gap-2.5 border-b border-[#E5E7EB] pb-2.5">
                <span className="text-xs font-medium uppercase tracking-wider text-[#202124]">
                  {g.label}
                </span>
                <span className="text-[11px] text-[#5F6368]">
                  {g.items.length} integrations
                </span>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                {g.items.map((c) => (
                  <div
                    className="flex flex-col gap-2.5 rounded-lg border border-[#E5E7EB] bg-white px-5 py-4 transition-all hover:border-[#198754]/30 hover:shadow-sm"
                    key={c.id || c.name}
                  >
                    <div className="flex w-full items-start gap-2.5">
                      <IntegrationLogo item={c} />
                      <div className="min-w-0 flex-1">
                        <div className="text-sm font-medium text-[#202124]">{c.name}</div>
                        <div className="text-[11px] text-[#5F6368]">{c.category}</div>
                      </div>
                      <Badge
                        variant="secondary"
                        className={`rounded-md px-2 py-1 text-sm leading-none ${
                          c.status === "connected"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {c.badgeText || (c.status === "connected" ? "Connected" : "Available")}
                      </Badge>
                    </div>
                    <div className="flex-1 text-xs leading-relaxed text-[#5F6368]">{c.desc}</div>
                    <div className="flex items-center justify-between border-t border-[#E5E7EB] pt-2">
                      <span className="text-[11px] text-[#5F6368]">{c.auth}</span>
                      <Button
                        size="sm"
                        variant="outline"
                        className={cn(
                          "rounded-md border-[#E5E7EB] shadow-none",
                          c.status === "connected"
                            ? "text-sm font-semibold"
                            : "text-sm font-semibold text-emerald-600 hover:text-emerald-700"
                        )}
                        onClick={() => onCardConnect(c.name)}
                        type="button"
                      >
                        {c.status === "connected" ? "Manage" : "Connect"}
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}

          {cardsForDisplay.length === 0 && (
            <div className="py-7 text-center text-[#5F6368]">
              <div className="mb-1 text-sm font-medium">No integrations found</div>
              <div className="text-xs">Try a different search term or filter</div>
            </div>
          )}
        </>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {[
              {
                label: "Active",
                value: connectedCount,
                delta: "currently enabled",
                deltaClass: "text-[#198754]",
                icon: CheckCircle,
                iconClass: "text-[#198754]",
                filterKey: "connected" as const,
              },
              {
                label: "Disabled",
                value: disabledCount,
                delta: "credentials retained",
                deltaClass: "text-[#5F6368]",
                icon: XCircle,
                iconClass: "text-[#6B7280]",
                filterKey: "disabled" as const,
              },
              {
                label: "Overall total configured",
                value: configuredCount,
                delta: "active and disabled",
                deltaClass: "text-[#5F6368]",
                icon: Link2,
                iconClass: "text-[#4F7FFF]",
                filterKey: "all-status" as const,
              },
            ].map((k) => {
              const Icon = k.icon
              const isActive =
                k.filterKey === "all-status"
                  ? statusFilter === "all-status"
                  : statusFilter === k.filterKey
              return (
                <button
                  key={k.label}
                  type="button"
                  className={cn(
                    "flex h-[130px] flex-col rounded-lg border border-[#E5E7EB] bg-white p-5 text-left transition-all hover:shadow-sm",
                    isActive && k.filterKey !== "all-status" && "ring-2 ring-[#198754]"
                  )}
                  onClick={() => {
                    if (k.filterKey === "all-status") {
                      setStatusFilter("all-status")
                      return
                    }
                    setStatusFilter((prev) =>
                      prev === k.filterKey ? "all-status" : k.filterKey
                    )
                  }}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-bold leading-5 text-[#202124]">{k.label}</span>
                    <Icon className={cn("h-6 w-6", k.iconClass)} strokeWidth={1.5} />
                  </div>
                  <div className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]">
                    {k.value}
                  </div>
                  <p className={cn("mt-1 text-xs font-medium", k.deltaClass)}>{k.delta}</p>
                </button>
              )
            })}
          </div>

          <div className="min-w-0 space-y-4">
            <div className="flex flex-row items-center justify-between gap-3">
              <h3 className="text-base font-semibold text-[#202124]">All configured connections</h3>
              <Badge variant="outline" className="rounded-md border-[#E5E7EB] text-[#5F6368]">
                {filteredConnectedIntegrations.length}
                {filteredConnectedIntegrations.length !== connectedIntegrations.length
                  ? ` of ${connectedIntegrations.length}`
                  : ""}{" "}
                total
              </Badge>
            </div>

            <div className="relative z-0 min-w-0 overflow-hidden rounded-lg border border-[#E5E7EB] bg-white">
              <table className="w-full table-fixed border-collapse">
                <colgroup>
                  <col className="w-[16%]" />
                  <col className="w-[12%]" />
                  <col className="w-[12%]" />
                  <col className="w-[14%]" />
                  <col className="w-[7%]" />
                  <col className="w-[10%]" />
                  <col className="w-[12%]" />
                  <col className="w-[17%]" />
                </colgroup>
                <thead>
                  <tr className="bg-[#F3F4F6]">
                    {renderSortableHead("Integration", "integration")}
                    {renderSortableHead("Category", "category")}
                    {renderSortableHead("Auth type", "auth")}
                    {renderSortableHead("Last synced", "synced")}
                    {renderSortableHead("Records", "records")}
                    {renderSortableHead("Health", "health")}
                    <th className={cn(tableHeadClass, "text-center")}>Enabled</th>
                    <th className={cn(tableHeadClass, "text-right")}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredConnectedIntegrations.length ? (
                    filteredConnectedIntegrations.map((r, rowIndex) => {
                      const zebraBg = rowIndex % 2 === 1 ? "bg-[#F9FAFB]" : "bg-white"
                      const isEnabled = r.status === "connected"
                      const isPending = r.status === "pending"
                      const isBusy = togglingKey === r.key
                      return (
                        <tr
                          key={r.key}
                          className={cn(
                            "group h-12 transition-colors hover:bg-[#F3F4F6]",
                            zebraBg
                          )}
                        >
                          <td className={cn(tableCellClass, "font-medium text-[#202124]")}>
                            {r.name}
                          </td>
                          <td className={tableCellClass}>
                            <Badge
                              variant="secondary"
                              className="rounded-md border-none bg-blue-50 px-3 py-1 text-[14px] font-semibold text-blue-700"
                            >
                              {r.category}
                            </Badge>
                          </td>
                          <td className={cn(tableCellClass, "text-[#5F6368]")}>{r.auth}</td>
                          <td className={cn(tableCellClass, "text-[#5F6368]")}>
                            {r.lastSynced}
                          </td>
                          <td className={cn(tableCellClass, "text-[#202124]")}>
                            {r.records}
                          </td>
                          <td className={tableCellClass}>
                            <Badge
                              variant="secondary"
                              className={cn(
                                "rounded-md border-none px-3 py-1 text-[14px] font-semibold",
                                r.health === "Healthy" && "bg-emerald-50 text-emerald-700",
                                r.health === "Pending" && "bg-amber-50 text-amber-700",
                                r.health === "Disabled" && "bg-slate-100 text-slate-700"
                              )}
                            >
                              {r.health}
                            </Badge>
                          </td>
                          <td className={tableCellClass}>
                            <div className="flex items-center justify-center gap-2">
                              <span className="text-xs font-medium text-[#5F6368]">
                                {isPending ? "Pending" : isEnabled ? "On" : "Off"}
                              </span>
                              <Switch
                                checked={isEnabled}
                                disabled={isPending || isBusy}
                                onCheckedChange={(checked) => onToggleEnabled(r.key, checked)}
                                aria-label={`${isEnabled ? "Disable" : "Enable"} ${r.name}`}
                                className="data-[state=checked]:bg-green-600"
                              />
                            </div>
                          </td>
                          <td className={cn(tableCellClass, "text-right")}>
                            <div className="flex flex-wrap justify-end gap-1.5">
                              <Button
                                variant="outline"
                                size="sm"
                                className="rounded-md border-[#E5E7EB] shadow-none"
                                onClick={() => onCardConnect(r.name)}
                                type="button"
                              >
                                Manage
                              </Button>
                              <Button
                                variant="destructive"
                                size="sm"
                                onClick={() => onDisconnect(r.key)}
                                type="button"
                              >
                                Disconnect
                              </Button>
                            </div>
                          </td>
                        </tr>
                      )
                    })
                  ) : (
                    <tr>
                      <td
                        colSpan={8}
                        className="border-b border-[#E5E7EB] px-4 py-8 text-center text-sm text-[#5F6368]"
                      >
                        {connectedIntegrations.length === 0
                          ? "No integrations connected yet."
                          : "No connections match your search or filters."}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {marketingDialog.integrationId === "adobe_experience_platform" && (
        <AepIntegrationConnectDialog
          open={marketingDialog.open}
          onOpenChange={(open) => setMarketingDialog((prev) => ({ ...prev, open }))}
          isConnected={
            connectedByIntegration.get(marketingDialog.integrationId) === "connected"
          }
          isSubmitting={marketingIsSubmitting}
          initialValues={marketingValues}
          onConnect={onConnectMarketing}
          onDisconnect={onDisconnectMarketing}
        />
      )}
      {marketingDialog.integrationId === "gtm" && (
        <GtmIntegrationConnectDialog
          open={marketingDialog.open}
          onOpenChange={(open) => setMarketingDialog((prev) => ({ ...prev, open }))}
          isConnected={
            connectedByIntegration.get(marketingDialog.integrationId) === "connected"
          }
          isSubmitting={marketingIsSubmitting}
          initialValues={marketingValues}
          onConnect={onConnectMarketing}
          onDisconnect={onDisconnectMarketing}
        />
      )}
      {marketingDialog.integrationId === "adobe_launch" && (
        <LaunchIntegrationConnectDialog
          open={marketingDialog.open}
          onOpenChange={(open) => setMarketingDialog((prev) => ({ ...prev, open }))}
          isConnected={
            connectedByIntegration.get(marketingDialog.integrationId) === "connected"
          }
          isSubmitting={marketingIsSubmitting}
          initialValues={marketingValues}
          onConnect={onConnectMarketing}
          onDisconnect={onDisconnectMarketing}
        />
      )}
      {marketingDialog.integrationId !== "adobe_experience_platform" &&
        marketingDialog.integrationId !== "gtm" &&
        marketingDialog.integrationId !== "adobe_launch" && (
          <IntegrationConnectDialog
            open={marketingDialog.open}
            onOpenChange={(open) => setMarketingDialog((prev) => ({ ...prev, open }))}
            formConfig={INTEGRATION_FORMS[marketingDialog.integrationId]}
            isConnected={
              connectedByIntegration.get(marketingDialog.integrationId) === "connected"
            }
            isSubmitting={marketingIsSubmitting}
            initialValues={marketingValues}
            onConnect={onConnectMarketing}
            onDisconnect={onDisconnectMarketing}
            onValidationError={(msg) => toast({ title: msg, variant: "destructive" })}
          />
        )}
    </div>
  )
}

export default Integrations
