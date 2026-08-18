"use client"

import { useCallback, useEffect, useMemo, useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Check } from "lucide-react"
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

function IntegrationLogo({
  item,
  size = 34,
}: Readonly<{ item: { name: string; logoBg: string }; size?: number }>) {
  return (
    <div
      className="flex shrink-0 items-center justify-center font-bold text-white"
      style={{
        background: item.logoBg,
        width: size,
        height: size,
        borderRadius: Math.round(size * 0.26),
        fontSize: size < 32 ? 12.5 : 13,
        letterSpacing: "-0.02em",
      }}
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
  onSelectionChange?: (ids: string[]) => void
}>

/**
 * Platforms (select) or Configure (credentials) — separate stepper steps.
 * No inner Select/Configure tabs; the wizard stepper owns that navigation.
 */
export function OnboardingPlatformStep({
  subview,
  onSelectionChange,
}: OnboardingPlatformStepProps) {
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
    onSelectionChange?.(selectedIds)
  }, [onSelectionChange, selectedIds])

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
    const { integrationId, open } = marketingDialog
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
      <div className="space-y-3.5">
        {selectedCards.length === 0 ? (
          <p className="text-sm text-gray-500">
            No platforms selected. Go back to Platforms and choose at least one integration.
          </p>
        ) : (
          <Accordion type="multiple" className="flex flex-col gap-3.5">
            {selectedCards.map((card) => {
              const status = connectedByIntegration.get(card.id)
              const connected = status === "connected"
              return (
                <AccordionItem
                  key={card.id}
                  value={card.id}
                  className="overflow-hidden rounded-[13px] border-b-0 bg-white px-0"
                  style={{
                    border: "1.5px solid",
                    borderColor: connected ? "var(--primary-200)" : "var(--border)",
                    background: connected ? "var(--primary-50)" : "var(--white)",
                  }}
                >
                  <AccordionTrigger className="px-[18px] py-4 hover:no-underline">
                    <div className="flex flex-1 items-center gap-[13px] text-left">
                      <IntegrationLogo item={card} size={32} />
                      <div className="min-w-0 flex-1">
                        <div className="text-[14.5px] font-semibold">{card.name}</div>
                        <div className="onboarding-mono mt-0.5 text-[11.5px] text-gray-500">
                          {card.auth}
                        </div>
                      </div>
                      {connected ? (
                        <Badge
                          className="ml-2 rounded-full bg-primary-50 px-2.5 py-1 text-xs font-semibold text-primary"
                          variant="secondary"
                        >
                          Connected
                        </Badge>
                      ) : (
                        <span className="rounded-full bg-warning-light px-2.5 py-1 text-xs font-medium text-warning">
                          Needs details
                        </span>
                      )}
                    </div>
                  </AccordionTrigger>
                  <AccordionContent className="px-[18px] pb-[18px] pt-1">
                    <p className="mb-3 text-[13px] text-gray-500">{card.desc}</p>
                    <Button
                      type="button"
                      size="sm"
                      className="h-auto rounded-[9px] bg-primary px-4 py-2.5 text-[13.5px] font-semibold hover:bg-primary-600"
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
    <div>
      <div className="flex items-baseline gap-2.5">
        <span className="text-[15px] font-semibold">Tag Management &amp; Data Collection</span>
        <span className="onboarding-mono text-[11.5px] text-primary">
          {tagCards.length} integration{tagCards.length === 1 ? "" : "s"}
        </span>
      </div>
      <p className="mb-4 mt-1 text-[13.5px] text-gray-500">
        Choose which platforms to connect for deploying, governing pixels, and AEP data
        collection.
      </p>

      {tagCards.length === 0 ? (
        <p className="text-sm text-gray-500">Loading integrations…</p>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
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
                  "flex cursor-pointer gap-[13px] rounded-xl border-[1.5px] p-4 text-left outline-none transition-[border-color,background,box-shadow] duration-150",
                  "hover:border-primary hover:shadow-md focus-visible:ring-2 focus-visible:ring-primary/30",
                  selected ? "border-primary bg-primary-50" : "border-border bg-white"
                )}
              >
                <IntegrationLogo item={card} />
                <div className="min-w-0 flex-1">
                  <div className="mb-1 flex items-start justify-between gap-2">
                    <div>
                      <div className="text-[14.5px] font-semibold text-gray-800">{card.name}</div>
                      <div className="mt-[3px] text-[13px] text-gray-500">{card.desc}</div>
                    </div>
                    <span
                      className={cn(
                        "flex h-5 w-5 shrink-0 items-center justify-center rounded-[6px] border-[1.5px]",
                        selected ? "border-primary bg-primary" : "border-gray-300 bg-white"
                      )}
                    >
                      {selected ? <Check className="h-3 w-3 text-white" strokeWidth={3.4} /> : null}
                    </span>
                  </div>
                  <div className="mt-2.5 flex items-center justify-between gap-2">
                    <span
                      className={cn(
                        "onboarding-mono inline-block rounded-[5px] px-1.5 py-[3px] text-[10.5px] tracking-[0.03em]",
                        selected ? "bg-primary-50 text-primary" : "bg-gray-100 text-gray-500"
                      )}
                    >
                      {card.auth}
                    </span>
                    <Badge
                      variant="secondary"
                      className={cn(
                        "shrink-0 rounded-full",
                        selected ? "bg-primary-50 text-primary" : "bg-gray-100 text-gray-600"
                      )}
                    >
                      {selected ? "Selected" : "Available"}
                    </Badge>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
