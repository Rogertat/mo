"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Check, Link2, Settings2 } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion"
import { useToast } from "@/components/ui/use-toast"
import { IntegrationConnectDialog } from "@/components/configuration/integration-connect-dialog"
import { AepIntegrationConnectDialog } from "@/components/configuration/aep-integration-connect-dialog"
import { GtmIntegrationConnectDialog } from "@/components/configuration/gtm-integration-connect-dialog"
import { LaunchIntegrationConnectDialog } from "@/components/configuration/launch-integration-connect-dialog"
import {
  INTEGRATION_FORMS,
  INTEGRATION_NAME_TO_ID,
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
import {
  loadSelectedIntegrationIds,
  saveSelectedIntegrationIds,
} from "@/lib/onboarding/state"
import { cn } from "@/lib/utils"

type CardItem = IntegrationCatalogItem & {
  groupKey: string
  groupLabel: string
}

function IntegrationLogo({ item }: Readonly<{ item: { name: string; logoBg: string } }>) {
  return (
    <div
      className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-[11px] font-bold text-white"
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

export type PlatformSubview = "select" | "configure"

type OnboardingPlatformStepProps = Readonly<{
  subview: PlatformSubview
}>

/**
 * Platforms (select) or Configure (credentials) — separate stepper steps.
 * No inner Select/Configure tabs; the wizard stepper owns that navigation.
 */
export function OnboardingPlatformStep({ subview }: OnboardingPlatformStepProps) {
  const { toast } = useToast()
  const queryClient = useQueryClient()
  // Start empty (like reference) unless the user already picked platforms.
  const [selectedIds, setSelectedIds] = useState<string[]>(() => loadSelectedIntegrationIds())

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

  const allCards: CardItem[] = useMemo(() => {
    return catalogGroups.flatMap((g) =>
      g.items.map((i) => ({
        ...i,
        groupKey: g.key,
        groupLabel: g.label,
      }))
    )
  }, [catalogGroups])

  const tagCards = useMemo(() => {
    const tags = allCards.filter((c) => c.groupKey === "tag")
    // AEP lives under analytics in the catalog — still offer it on Platforms.
    const aep = allCards.find((c) => c.id === "adobe_experience_platform")
    if (aep && !tags.some((c) => c.id === aep.id)) {
      return [...tags, aep]
    }
    return tags
  }, [allCards])

  const selectedCards = useMemo(
    () => allCards.filter((c) => selectedIds.includes(c.id)),
    [allCards, selectedIds]
  )

  useEffect(() => {
    saveSelectedIntegrationIds(selectedIds)
  }, [selectedIds])

  const [marketingDialog, setMarketingDialog] = useState({
    open: false,
    integrationId: "",
    name: "",
  })
  const [marketingValues, setMarketingValues] = useState<Record<string, string | boolean>>({})
  const [marketingIsSubmitting, setMarketingIsSubmitting] = useState(false)

  const refreshConnectionState = useCallback(async () => {
    await refetchConnections()
    await queryClient.invalidateQueries({ queryKey: ["integrationCatalog"] })
  }, [queryClient, refetchConnections])

  const toggleSelection = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    )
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
        (await fetchIntegrationCredentials(integrationId)) as Record<string, string | boolean>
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
      toast({ title: out?.message || `${name} connected` })
      await refreshConnectionState()
      setMarketingValues(
        (await fetchIntegrationCredentials(integrationId)) as Record<string, string | boolean>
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
    try {
      setMarketingIsSubmitting(true)
      const out = await disconnectIntegration(integrationId)
      if (!out?.ok) {
        throw new Error(out?.message || "Disconnect failed")
      }
      toast({ title: out?.message || "Disconnected" })
      await refreshConnectionState()
      setMarketingValues({})
    } catch (e) {
      toast({ title: errMessage(e, "Disconnect failed"), variant: "destructive" })
      throw e
    } finally {
      setMarketingIsSubmitting(false)
    }
  }

  const renderDialogs = () => {
    const { integrationId, name, open } = marketingDialog
    const isConnected = connectedByIntegration.get(integrationId) === "connected"
    const dialogProps = {
      open,
      onOpenChange: (next: boolean) => setMarketingDialog((prev) => ({ ...prev, open: next })),
      isConnected,
      isSubmitting: marketingIsSubmitting,
      initialValues: marketingValues,
      onConnect: onConnectMarketing,
      onDisconnect: onDisconnectMarketing,
    }

    if (integrationId === "adobe_experience_platform") {
      return <AepIntegrationConnectDialog {...dialogProps} />
    }
    if (integrationId === "gtm") {
      return <GtmIntegrationConnectDialog {...dialogProps} />
    }
    if (integrationId === "adobe_launch") {
      return <LaunchIntegrationConnectDialog {...dialogProps} />
    }
    return (
      <IntegrationConnectDialog
        {...dialogProps}
        formConfig={INTEGRATION_FORMS[integrationId]}
        onValidationError={(msg) => toast({ title: msg, variant: "destructive" })}
      />
    )
  }

  if (subview === "configure") {
    return (
      <div className="space-y-4">
        <div>
          <h2 className="text-xl font-bold text-foreground">Configure selected platforms</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Provide connection details for each platform. Skip any integration and complete it
            later from Configuration.
          </p>
        </div>

        {selectedCards.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No platforms selected. Go back to Platforms and choose at least one integration.
          </p>
        ) : (
          <Accordion type="multiple" className="rounded-lg border bg-white px-4">
            {selectedCards.map((card) => {
              const status = connectedByIntegration.get(card.id)
              const connected = status === "connected"
              return (
                <AccordionItem key={card.id} value={card.id}>
                  <AccordionTrigger className="hover:no-underline">
                    <div className="flex items-center gap-3 text-left">
                      <IntegrationLogo item={card} />
                      <div>
                        <div className="text-sm font-medium">{card.name}</div>
                        <div className="text-xs text-muted-foreground">{card.auth}</div>
                      </div>
                      {connected ? (
                        <Badge
                          className="ml-2 bg-emerald-50 text-emerald-700"
                          variant="secondary"
                        >
                          Connected
                        </Badge>
                      ) : null}
                    </div>
                  </AccordionTrigger>
                  <AccordionContent>
                    <p className="mb-3 text-xs text-muted-foreground">{card.desc}</p>
                    <Button
                      type="button"
                      size="sm"
                      className="bg-emerald-600 hover:bg-emerald-700"
                      onClick={() => openMarketingDialog(card.name)}
                    >
                      {connected ? "Manage connection" : "Connect & Save"}
                    </Button>
                  </AccordionContent>
                </AccordionItem>
              )
            })}
          </Accordion>
        )}

        {renderDialogs()}
      </div>
    )
  }

  return (
    <div className="space-y-5">
      <div className="flex items-start gap-2">
        <Settings2 className="mt-0.5 h-5 w-5 shrink-0 text-[#249E5E]" aria-hidden />
        <div>
          <h2 className="text-xl font-bold text-foreground">Select integrations to configure</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Choose from the same catalog as Configuration → Integrations. You&apos;ll enter
            credentials in the next step.
          </p>
        </div>
      </div>

      <section className="rounded-xl border border-border bg-white p-4 shadow-sm sm:p-5">
        <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
          <div className="flex items-start gap-2">
            <Link2 className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-hidden />
            <div>
              <h3 className="text-sm font-semibold text-foreground">
                Tag Management &amp; Data Collection
              </h3>
              <p className="mt-0.5 text-xs text-muted-foreground">
                Choose which platforms to connect for deploying, governing pixels, and AEP
                data collection.
              </p>
            </div>
          </div>
          <span className="text-xs text-muted-foreground">
            {tagCards.length} integration{tagCards.length === 1 ? "" : "s"}
          </span>
        </div>

        {tagCards.length === 0 ? (
          <p className="text-sm text-muted-foreground">Loading integrations…</p>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {tagCards.map((card) => {
              const selected = selectedIds.includes(card.id)
              return (
                <div
                  key={card.id}
                  role="button"
                  tabIndex={0}
                  aria-pressed={selected}
                  onClick={() => toggleSelection(card.id)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault()
                      toggleSelection(card.id)
                    }
                  }}
                  className={cn(
                    "flex cursor-pointer gap-3 rounded-xl border bg-white p-4 text-left transition-colors outline-none",
                    "hover:border-sky-300 focus-visible:ring-2 focus-visible:ring-sky-400/40",
                    selected ? "border-emerald-500 bg-emerald-50/20" : "border-border"
                  )}
                >
                  <IntegrationLogo item={card} />
                  <div className="min-w-0 flex-1">
                    <div className="mb-1 flex items-start justify-between gap-2">
                      <div>
                        <div className="text-sm font-semibold text-foreground">{card.name}</div>
                        <div className="text-[11px] text-muted-foreground">{card.category}</div>
                      </div>
                      <Badge
                        variant="secondary"
                        className={cn(
                          "shrink-0",
                          selected
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-slate-100 text-slate-600"
                        )}
                      >
                        {selected ? "Selected" : "Available"}
                      </Badge>
                    </div>
                    <p className="mb-3 text-xs leading-relaxed text-muted-foreground">
                      {card.desc}
                    </p>
                    <div className="flex items-center justify-between border-t border-border pt-2">
                      <span className="text-[11px] text-muted-foreground">{card.auth}</span>
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className={cn(
                          "h-8 px-2 font-semibold",
                          selected
                            ? "text-emerald-700 hover:bg-emerald-50 hover:text-emerald-800"
                            : "text-sky-600 hover:bg-sky-50 hover:text-sky-700"
                        )}
                        onClick={(event) => {
                          event.stopPropagation()
                          toggleSelection(card.id)
                        }}
                      >
                        {selected ? (
                          <span className="inline-flex items-center gap-1">
                            <Check className="h-3.5 w-3.5" />
                            Selected
                          </span>
                        ) : (
                          "Select"
                        )}
                      </Button>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </section>

      {selectedIds.length > 0 ? (
        <p className="text-xs text-muted-foreground">
          {selectedIds.length} platform{selectedIds.length === 1 ? "" : "s"} selected
        </p>
      ) : (
        <p className="text-xs text-amber-700">
          Select at least one platform to continue to Configure.
        </p>
      )}
    </div>
  )
}
