"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Search } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { useToast } from "@/components/ui/use-toast"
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
  type IntegrationCatalogItem,
} from "@/lib/api/configuration-api"
import { ApiError } from "@/lib/api-config"

type CardItem = IntegrationCatalogItem & {
  groupKey: string
  groupLabel: string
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
  hideHeader = false,
}: Readonly<{
  embedded?: boolean
  hideHeader?: boolean
}> = {}) {
  const { toast } = useToast()
  const queryClient = useQueryClient()
  const [view, setView] = useState<"all" | "connected">("all")
  const [query, setQuery] = useState("")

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
      if (!q) return true
      return (
        c.name.toLowerCase().includes(q) ||
        c.category.toLowerCase().includes(q) ||
        c.desc.toLowerCase().includes(q) ||
        c.id.toLowerCase().includes(q)
      )
    })
  }, [allCards, query, view])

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
    const rows = []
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

  const connectedCount = connectedIntegrations.filter((r) => r.status === "connected").length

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

  return (
    <div className={embedded ? "" : "p-7"}>
      {!hideHeader && (
        <>
          <div className="mb-1 text-2xl font-semibold tracking-tight">Integrations</div>
          <div className="mb-6 text-sm text-muted-foreground">
            Connect third-party tools and APIs
          </div>
        </>
      )}

      <Tabs
        value={view === "connected" ? "connected" : "all"}
        onValueChange={(v) => setView(v === "connected" ? "connected" : "all")}
      >
        <div className="mb-5 flex items-center justify-between gap-3 border-b border-border">
          <TabsList className="gap-0.5 border-0">
            <TabsTrigger value="all">All</TabsTrigger>
            <TabsTrigger value="connected">Connected</TabsTrigger>
          </TabsList>
        </div>
      </Tabs>

      {view === "all" ? (
        <>
          <div className="mb-4 flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="mb-1 text-2xl font-semibold tracking-tight text-foreground">
                App Integrations
              </div>
              <div className="text-sm text-muted-foreground">
                Connect your product to third-party apps. Browse by category or search.
              </div>
            </div>
            <div className="relative flex items-center">
              <Search className="pointer-events-none absolute left-3 h-4 w-4 text-muted-foreground" />
              <Input
                className="h-10 w-60 border-slate-200 bg-white pl-8 text-xs"
                placeholder="Search integrations…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>
          </div>

          {groupsWithVisibleItems.map((g) => (
            <div key={g.key} className="mt-5">
              <div className="mb-3 flex items-center gap-2.5 border-b border-border pb-2.5">
                <span className="text-xs font-medium uppercase tracking-wider text-foreground">
                  {g.label}
                </span>
                <span className="text-[11px] text-muted-foreground">
                  {g.items.length} integrations
                </span>
              </div>
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                {g.items.map((c) => (
                  <div
                    className="flex flex-col gap-2.5 rounded-lg border border-border bg-white px-5 py-4 transition-all hover:border-primary/25 hover:shadow-sm"
                    key={c.id || c.name}
                  >
                    <div className="flex w-full items-start gap-2.5">
                      <IntegrationLogo item={c} />
                      <div className="min-w-0 flex-1">
                        <div className="text-sm font-medium text-foreground">{c.name}</div>
                        <div className="text-[11px] text-muted-foreground">{c.category}</div>
                      </div>
                      <Badge
                        variant="secondary"
                        className={`px-2 py-1 text-sm leading-none ${
                          c.status === "connected"
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {c.badgeText || (c.status === "connected" ? "Connected" : "Available")}
                      </Badge>
                    </div>
                    <div className="flex-1 text-xs leading-relaxed text-muted-foreground">
                      {c.desc}
                    </div>
                    <div className="flex items-center justify-between border-t border-border pt-2">
                      <span className="text-[11px] text-muted-foreground">{c.auth}</span>
                      <Button
                        size="sm"
                        variant="outline"
                        className={
                          c.status === "connected"
                            ? "text-sm font-semibold"
                            : "text-sm font-semibold text-emerald-600 hover:text-emerald-700"
                        }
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
            <div className="py-7 text-center text-muted-foreground">
              <div className="mb-1 text-sm font-medium">No integrations found</div>
              <div className="text-xs">Try a different search term or filter</div>
            </div>
          )}
        </>
      ) : (
        <>
          <div className="mb-4 flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="mb-1 text-2xl font-semibold tracking-tight text-foreground">
                Connected Integrations
              </div>
              <div className="text-sm text-muted-foreground">
                All active connections — status, last sync, and quick actions in one place.
              </div>
            </div>
          </div>

          <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              {
                label: "Active connections",
                value: connectedCount,
                delta: "↑ all healthy",
                border: "border-l-emerald-500",
              },
              {
                label: "Configured integrations",
                value: connectedIntegrations.length,
                delta: "including disabled",
                border: "border-l-blue-500",
              },
              {
                label: "Pending",
                value: connectedIntegrations.filter((r) => r.status === "pending").length,
                delta: "awaiting setup",
                border: "border-l-amber-500",
              },
              {
                label: "Disabled",
                value: connectedIntegrations.filter((r) => r.status === "disabled").length,
                delta: "credentials retained",
                border: "border-l-slate-400",
              },
            ].map((k) => (
              <div
                key={k.label}
                className={`rounded-lg border border-border border-l-[3px] bg-white p-4 ${k.border}`}
              >
                <div className="mb-2 text-[11px] uppercase text-muted-foreground">{k.label}</div>
                <div className="mb-1 text-2xl font-medium tracking-tight">{k.value}</div>
                <div className="text-[11px] text-muted-foreground">{k.delta}</div>
              </div>
            ))}
          </div>

          <Card className="p-5">
            <CardHeader className="mb-4 flex flex-row items-center justify-between p-0">
              <CardTitle className="text-lg font-semibold">All active connections</CardTitle>
              <span className="text-[11px] text-muted-foreground">
                {connectedCount} connected · sorted by last updated
              </span>
            </CardHeader>
            <CardContent className="p-0">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Integration</TableHead>
                    <TableHead>Category</TableHead>
                    <TableHead>Auth type</TableHead>
                    <TableHead>Last synced</TableHead>
                    <TableHead>Records</TableHead>
                    <TableHead>Health</TableHead>
                    <TableHead>Actions</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {connectedIntegrations.length ? (
                    connectedIntegrations.map((r) => (
                      <TableRow key={r.key}>
                        <TableCell className="font-medium">{r.name}</TableCell>
                        <TableCell>
                          <Badge
                            variant="secondary"
                            className="rounded-full border-none bg-blue-50 px-3 py-1 text-[11px] font-semibold text-blue-700"
                          >
                            {r.category}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-xs text-muted-foreground">{r.auth}</TableCell>
                        <TableCell className="text-xs text-muted-foreground">
                          {r.lastSynced}
                        </TableCell>
                        <TableCell className="text-xs">{r.records}</TableCell>
                        <TableCell>
                          <Badge
                            variant="secondary"
                            className="rounded-full border-none bg-emerald-50 px-3 py-1 text-[11px] font-semibold text-emerald-700"
                          >
                            {r.health}
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <div className="flex gap-1.5">
                            <Button
                              variant="outline"
                              size="sm"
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
                        </TableCell>
                      </TableRow>
                    ))
                  ) : (
                    <TableRow>
                      <TableCell colSpan={7} className="py-5 text-xs text-muted-foreground">
                        No integrations connected yet.
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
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
