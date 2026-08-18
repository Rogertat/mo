"use client"

import { useEffect, useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { ChevronRight } from "lucide-react"
import { fetchIntegrationConnections } from "@/lib/api/configuration-api"
import { loadSelectedIntegrationIds } from "@/lib/onboarding/state"

const SETUP_TASKS = [
  "Saving your connections",
  "Verifying platform access",
  "Building your pixel inventory",
  "Linking your tag manager",
  "Preparing your dashboard",
] as const

const STEP_MS = 700

type OverlayPhase = "setup" | "done"

type OnboardingFinishOverlayProps = Readonly<{
  onOpenDashboard: () => void
  onRestart: () => void
}>

export function OnboardingFinishOverlay({
  onOpenDashboard,
  onRestart,
}: OnboardingFinishOverlayProps) {
  const [phase, setPhase] = useState<OverlayPhase>("setup")
  const [pct, setPct] = useState(0)
  const [doneCount, setDoneCount] = useState(0)

  const selectedIds = useMemo(() => loadSelectedIntegrationIds(), [])

  const { data: connections = [] } = useQuery({
    queryKey: ["integrationConnections"],
    queryFn: fetchIntegrationConnections,
    staleTime: 15_000,
  })

  const connectedCount = useMemo(
    () => connections.filter((row) => String(row.status || "").toLowerCase() === "connected").length,
    [connections]
  )

  useEffect(() => {
    const started = Date.now()
    const total = STEP_MS * SETUP_TASKS.length
    const timer = window.setInterval(() => {
      const elapsed = Date.now() - started
      setPct(Math.min(100, Math.round((elapsed / total) * 100)))
      setDoneCount(Math.min(SETUP_TASKS.length, Math.floor(elapsed / STEP_MS)))
      if (elapsed >= total) {
        window.clearInterval(timer)
        setPct(100)
        setDoneCount(SETUP_TASKS.length)
        window.setTimeout(() => setPhase("done"), 400)
      }
    }, 50)
    return () => window.clearInterval(timer)
  }, [])

  const stats = [
    { value: String(connectedCount), label: "Connections live" },
    { value: String(selectedIds.length), label: "Platforms selected" },
    { value: "1", label: "Workspace ready" },
  ]

  if (phase === "done") {
    return (
      <div
        className="onboarding-overlay fixed inset-0 z-[60] flex items-center justify-center bg-white px-6"
        role="dialog"
        aria-modal="true"
        aria-labelledby="onboarding-ready-title"
      >
        <div className="w-full max-w-[540px] p-10 text-center">
          <div className="onboarding-pop-in relative mx-auto mb-[30px] h-[112px] w-[112px]">
            <div className="absolute inset-0 rounded-full bg-primary-50" />
            <div className="absolute inset-[13px] flex items-center justify-center rounded-full bg-primary">
              <svg
                width="46"
                height="46"
                viewBox="0 0 24 24"
                fill="none"
                stroke="#FFFFFF"
                strokeWidth="2.4"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden
              >
                <path className="onboarding-draw-check" d="M5 12.5l4.5 4.5L19 7" />
              </svg>
            </div>
          </div>
          <h2
            id="onboarding-ready-title"
            className="text-[26px] font-semibold tracking-[-0.025em] text-gray-900"
          >
            Your workspace is ready
          </h2>
          <p className="mt-2.5 text-[14.5px] text-gray-500">
            Everything you connected is governed from here. Finish remaining credentials anytime
            in Configuration.
          </p>
          <div className="mt-7 grid grid-cols-3 gap-2.5">
            {stats.map((stat) => (
              <div
                key={stat.label}
                className="rounded-[11px] border border-border bg-gray-50 px-3 py-3.5"
              >
                <div className="onboarding-mono text-xl font-medium text-gray-900">{stat.value}</div>
                <div className="mt-1 text-xs text-gray-500">{stat.label}</div>
              </div>
            ))}
          </div>
          <div className="mt-[30px] flex justify-center gap-2.5">
            <button
              type="button"
              className="rounded-[10px] border border-gray-300 bg-white px-5 py-3 text-sm font-medium text-gray-800 hover:bg-gray-50"
              onClick={onRestart}
            >
              Run setup again
            </button>
            <button
              type="button"
              className="inline-flex items-center gap-2 rounded-[10px] bg-primary px-[22px] py-3 text-sm font-semibold text-white hover:bg-primary-600"
              onClick={onOpenDashboard}
            >
              Open dashboard
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div
      className="onboarding-overlay fixed inset-0 z-[60] flex items-center justify-center bg-white px-6"
      role="status"
      aria-live="polite"
      aria-labelledby="onboarding-setup-title"
    >
      <div className="w-full max-w-[520px] p-10 text-center">
        <div className="relative mx-auto mb-9 h-[148px] w-[148px]">
          <svg
            width="148"
            height="148"
            viewBox="0 0 148 148"
            fill="none"
            className="onboarding-spin absolute inset-0"
            aria-hidden
          >
            <circle cx="74" cy="74" r="64" stroke="var(--primary-50)" strokeWidth="2" />
            <circle
              cx="74"
              cy="74"
              r="64"
              className="onboarding-dash-loop"
              stroke="var(--primary)"
              strokeWidth="3"
              strokeLinecap="round"
              strokeDasharray="110 292"
            />
          </svg>
          <svg
            width="148"
            height="148"
            viewBox="0 0 148 148"
            fill="none"
            className="onboarding-spin-rev absolute inset-0"
            aria-hidden
          >
            <circle
              cx="74"
              cy="74"
              r="46"
              stroke="var(--primary-200)"
              strokeWidth="1.5"
              strokeDasharray="5 11"
            />
          </svg>
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-0.5">
            <span className="onboarding-mono text-[26px] font-medium text-primary">{pct}%</span>
            <span className="onboarding-mono text-[10px] uppercase tracking-[0.1em] text-gray-400">
              Working
            </span>
          </div>
        </div>

        <h2
          id="onboarding-setup-title"
          className="text-[23px] font-semibold tracking-tight text-gray-900"
        >
          Setting up your workspace
        </h2>
        <p className="mt-2 text-[14.5px] text-gray-500">A few seconds. Keep this tab open.</p>

        <div className="relative mt-[30px] h-[3px] overflow-hidden rounded-full bg-primary-50">
          <div className="onboarding-sweep absolute inset-y-0 left-0 w-[32%] bg-gradient-to-r from-transparent via-primary to-transparent" />
        </div>

        <div className="mt-[26px] flex flex-col gap-0.5 text-left">
          {SETUP_TASKS.map((label, index) => {
            const done = index < doneCount
            const running = index === doneCount && doneCount < SETUP_TASKS.length
            const waiting = !done && !running
            return (
              <div
                key={label}
                className="flex items-center gap-[13px] rounded-[10px] px-3.5 py-3 transition-colors duration-300"
                style={{ background: running ? "var(--primary-50)" : "transparent" }}
              >
                <span className="flex h-[18px] w-[18px] shrink-0 items-center justify-center">
                  {done ? (
                    <svg
                      width="18"
                      height="18"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="var(--primary)"
                      strokeWidth="2.8"
                      strokeLinecap="round"
                      aria-hidden
                    >
                      <path d="M5 12.5l4.5 4.5L19 7" />
                    </svg>
                  ) : null}
                  {running ? (
                    <svg
                      width="16"
                      height="16"
                      viewBox="0 0 24 24"
                      fill="none"
                      className="onboarding-spin-fast"
                      aria-hidden
                    >
                      <circle cx="12" cy="12" r="9" stroke="var(--primary-200)" strokeWidth="3" />
                      <path
                        d="M12 3a9 9 0 019 9"
                        stroke="var(--primary)"
                        strokeWidth="3"
                        strokeLinecap="round"
                      />
                    </svg>
                  ) : null}
                  {waiting ? (
                    <span className="h-[5px] w-[5px] rounded-full bg-gray-300" />
                  ) : null}
                </span>
                <span
                  className="flex-1 text-sm font-medium"
                  style={{ color: waiting ? "#9AA0A6" : "var(--primary-700)" }}
                >
                  {label}
                </span>
                {done ? (
                  <span className="onboarding-mono whitespace-nowrap text-[11px] text-gray-400">
                    done
                  </span>
                ) : null}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
