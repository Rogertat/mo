"use client"

import { useMemo } from "react"
import { useQuery } from "@tanstack/react-query"
import { fetchIntegrationCatalog, fetchIntegrationConnections } from "@/lib/api/configuration-api"
import type { OnboardingStepId } from "@/lib/onboarding/constants"

const TIPS: Record<OnboardingStepId, { title: string; body: string; link: string }> = {
  1: {
    title: "Pick what you already run",
    body: "Choose the tag managers and data collection platforms you use today. You can add more later from Configuration.",
    link: "Supported platforms",
  },
  2: {
    title: "Connect now or later",
    body: "Enter credentials for each selected platform, or skip and finish them from Configuration after setup.",
    link: "How connections work",
  },
  3: {
    title: "Before you finish",
    body: "Confirm the account and platform status. Nothing goes live until you run an audit or deploy from the dashboard.",
    link: "After onboarding",
  },
}

type OnboardingSetupRailProps = Readonly<{
  currentStep: OnboardingStepId
  selectedIds: string[]
}>

export function OnboardingSetupRail({ currentStep, selectedIds }: OnboardingSetupRailProps) {
  const tip = TIPS[currentStep]

  const { data: catalogGroups = [] } = useQuery({
    queryKey: ["integrationCatalog"],
    queryFn: () => fetchIntegrationCatalog(),
    staleTime: 30_000,
  })

  const { data: connections = [] } = useQuery({
    queryKey: ["integrationConnections"],
    queryFn: fetchIntegrationConnections,
    staleTime: 15_000,
  })

  const connectedByIntegration = useMemo(() => {
    const next = new Map<string, string>()
    for (const row of connections) {
      next.set(String(row.integration || "").toLowerCase(), String(row.status || "").toLowerCase())
    }
    return next
  }, [connections])

  const allItems = useMemo(() => catalogGroups.flatMap((group) => group.items), [catalogGroups])

  const railItems = useMemo(
    () =>
      selectedIds.map((id) => {
        const item = allItems.find((entry) => entry.id === id)
        const connected = connectedByIntegration.get(id) === "connected"
        return {
          id,
          name: item?.name ?? id,
          tile: item?.logoBg ?? "var(--primary)",
          mono: (item?.name ?? id).slice(0, 2).toUpperCase(),
          dot: connected ? "var(--primary)" : "var(--warning)",
        }
      }),
    [allItems, connectedByIntegration, selectedIds]
  )

  const countLabel = `${railItems.length} selected`

  return (
    <aside className="sticky top-6 flex flex-col gap-3.5">
      <div className="rounded-[14px] border border-border bg-white p-5">
        <div className="mb-4 flex items-baseline justify-between">
          <span className="text-[13px] font-semibold">Your setup</span>
          <span className="onboarding-mono text-[11px] text-gray-500">{countLabel}</span>
        </div>
        {railItems.length === 0 ? (
          <p className="text-[13px] leading-relaxed text-gray-500">
            Nothing selected yet. Pick a tag manager and the platforms you run.
          </p>
        ) : (
          <div className="flex flex-col gap-2.5">
            {railItems.map((item) => (
              <div key={item.id} className="flex items-center gap-2.5">
                <span
                  className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-[7px] text-[10px] font-bold text-white"
                  style={{ background: item.tile }}
                >
                  {item.mono}
                </span>
                <span className="min-w-0 flex-1 truncate text-[13px] font-medium">{item.name}</span>
                <span
                  className="h-1.5 w-1.5 shrink-0 rounded-full"
                  style={{ background: item.dot }}
                />
              </div>
            ))}
          </div>
        )}
        <div className="my-4 h-px bg-border" />
        <div className="flex items-center gap-2.5">
          <svg
            width="15"
            height="15"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            className="text-primary"
            strokeWidth="1.8"
            strokeLinecap="round"
            aria-hidden
          >
            <path d="M12 3l7.5 3.6v5.2c0 4.4-3.1 7.6-7.5 9.2-4.4-1.6-7.5-4.8-7.5-9.2V6.6L12 3z" />
            <path d="M8.8 12.2l2.4 2.4 4-4.6" />
          </svg>
          <span className="text-[12.5px] leading-snug text-gray-500">
            Credentials are encrypted. Nothing goes live until a change is approved.
          </span>
        </div>
      </div>

      <div className="rounded-[14px] border border-border bg-white p-5">
        <div className="mb-2.5 text-[13px] font-semibold">{tip.title}</div>
        <p className="text-[13px] leading-[1.55] text-gray-500">{tip.body}</p>
        <span className="mt-3 inline-block text-[13px] font-medium text-primary">{tip.link}</span>
      </div>
    </aside>
  )
}
