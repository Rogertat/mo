"use client"

import { useMemo } from "react"
import { useQuery } from "@tanstack/react-query"
import { fetchIntegrationCatalog, fetchIntegrationConnections } from "@/lib/api/configuration-api"
import { getStoredUser } from "@/lib/auth"
import { loadAccountDraft, loadSelectedIntegrationIds } from "@/lib/onboarding/state"

function statusLabel(status: string | undefined): { label: string; tone: "ok" | "pending" | "skip" } {
  if (status === "connected") return { label: "Connected", tone: "ok" }
  if (status === "pending") return { label: "Pending — complete in Configuration", tone: "pending" }
  return { label: "Skipped", tone: "skip" }
}

const NEXT_STEPS = [
  "Your account stays signed in so you can open projects immediately.",
  "Selected platforms appear in Configuration — finish any skipped credentials there.",
  "Run a measurement audit whenever you are ready; nothing deploys until you approve it.",
]

function CheckIcon() {
  return (
    <svg
      width="15"
      height="15"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2.4"
      strokeLinecap="round"
      aria-hidden
      className="mt-0.5 shrink-0 text-primary"
    >
      <path d="M5 12.5l4.5 4.5L19 7" />
    </svg>
  )
}

export function OnboardingReviewStep() {
  const user = getStoredUser()
  const account = loadAccountDraft()
  const selectedIds = loadSelectedIntegrationIds()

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
    for (const r of connections) {
      next.set(String(r.integration ?? "").toLowerCase(), String(r.status ?? "").toLowerCase())
    }
    return next
  }, [connections])

  const selectedPlatforms = useMemo(() => {
    const all = catalogGroups.flatMap((g) => g.items)
    return selectedIds
      .map((id) => all.find((item) => item.id === id))
      .filter(Boolean)
  }, [catalogGroups, selectedIds])

  const accountRows: Array<{ name: string; detail: string; capitalize?: boolean }> = [
    { name: "Organization", detail: account.organizationName ?? "—" },
    { name: "Name", detail: user?.name ?? account.name ?? "—" },
    { name: "Work email", detail: user?.email ?? account.email ?? "—" },
    { name: "Email verified", detail: account.otpSent ?? user ? "Yes (OTP)" : "Pending" },
    { name: "Role", detail: String(user?.role ?? "viewer"), capitalize: true },
  ]

  return (
    <div>
      <div className="mb-[22px]">
        <div className="mb-3 flex items-center gap-2.5">
          <span className="text-[13px] font-semibold tracking-[0.01em]">Account</span>
          <span className="h-px flex-1 bg-border" />
        </div>
        <div className="flex flex-col gap-2">
          {accountRows.map((row) => (
            <div
              key={row.name}
              className="flex items-center gap-[13px] rounded-[11px] border border-border bg-gray-50 px-4 py-3.5"
            >
              <span className="flex-1 min-w-0">
                <span className="block text-[14px] font-semibold">{row.name}</span>
                <span
                  className={`onboarding-mono mt-0.5 block text-[11.5px] text-gray-500${
                    row.capitalize ? " capitalize" : ""
                  }`}
                >
                  {row.detail}
                </span>
              </span>
            </div>
          ))}
        </div>
      </div>

      <div className="mb-[22px]">
        <div className="mb-3 flex items-center gap-2.5">
          <span className="text-[13px] font-semibold tracking-[0.01em]">Platform connections</span>
          <span className="h-px flex-1 bg-border" />
        </div>
        <div className="flex flex-col gap-2">
          {selectedPlatforms.length === 0 ? (
            <div className="rounded-[11px] border border-border bg-gray-50 px-4 py-3.5 text-sm text-gray-500">
              No platforms selected.
            </div>
          ) : (
            selectedPlatforms.map((platform) => {
              if (!platform) return null
              const status = statusLabel(connectedByIntegration.get(platform.id))
              const toneClass = (() => {
                if (status.tone === "ok") return "bg-primary-50 text-primary"
                if (status.tone === "pending") return "bg-warning-light text-warning"
                return "bg-gray-100 text-gray-600"
              })()
              return (
                <div
                  key={platform.id}
                  className="flex items-center gap-[13px] rounded-[11px] border border-border bg-gray-50 px-4 py-3.5"
                >
                  <span
                    className="inline-flex h-[30px] w-[30px] shrink-0 items-center justify-center rounded-lg text-xs font-bold text-white"
                    style={{ background: platform.logoBg }}
                  >
                    {platform.name.slice(0, 2).toUpperCase()}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[14px] font-semibold">{platform.name}</span>
                    <span className="onboarding-mono mt-0.5 block text-[11.5px] text-gray-500">
                      {platform.auth}
                    </span>
                  </span>
                  <span
                    className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-semibold ${toneClass}`}
                  >
                    {status.tone === "ok" ? (
                      <svg
                        width="11"
                        height="11"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="3.2"
                        strokeLinecap="round"
                        aria-hidden
                      >
                        <path d="M5 12.5l4.5 4.5L19 7" />
                      </svg>
                    ) : null}
                    {status.label}
                  </span>
                </div>
              )
            })
          )}
        </div>
      </div>

      <div className="rounded-xl border border-primary-200 bg-primary-50 p-5">
        <div className="mb-3 text-[13px] font-semibold">What happens when you finish</div>
        <div className="flex flex-col gap-2.5">
          {NEXT_STEPS.map((step) => (
            <div key={step} className="flex items-start gap-2.5">
              <CheckIcon />
              <span className="text-[13.5px] text-gray-700">{step}</span>
            </div>
          ))}
        </div>
      </div>
      <p className="mt-3.5 text-[12.5px] text-gray-500">
        You can change any of this later in Configuration and Integrations. Your account is
        ready — connect platforms now or finish setup after you reach the dashboard.
      </p>
    </div>
  )
}
