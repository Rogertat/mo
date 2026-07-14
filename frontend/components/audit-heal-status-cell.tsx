"use client"

import React, { createContext, useCallback, useContext, useEffect, useState } from "react"
import { createPortal } from "react-dom"
import { Button } from "@/components/ui/button"
import { History, X } from "lucide-react"
import {
  formatActorLabel,
  formatHealEventTime,
  healEventResourceSummary,
  healScoreDeltaDetail,
  healStatusLabel,
  type HealStatusEvent,
} from "@/lib/audit-heal-records"

type AuditHealStatusCellProps = {
  events: HealStatusEvent[]
}

type HealHistoryContextValue = {
  openHistory: (events: HealStatusEvent[]) => void
}

const HealHistoryContext = createContext<HealHistoryContextValue | null>(null)

const HISTORY_PANEL_MAX_HEIGHT_PX = 320

function eventActorLabel(event: HealStatusEvent): string {
  return formatActorLabel({
    email: event.userEmail,
    name: event.userName,
    role: event.userRole,
  })
}

function HealHistoryEntry({ event }: { event: HealStatusEvent }) {
  const verified = event.verificationStatus === "verified"
  const failed = event.verificationStatus === "failed"
  const partial = event.verificationStatus === "partial"
  return (
    <li className="border-b border-gray-200 pb-2 last:border-0 last:pb-0">
      <p
        className={
          event.action === "rolled_back"
            ? "text-amber-700"
            : failed
              ? "text-red-700"
              : partial
                ? "text-amber-700"
                : verified
                  ? "text-emerald-700"
                  : "text-emerald-700"
        }
      >
        {healStatusLabel(event)}
      </p>
      {(() => {
        // What the event actually did in Adobe (rule / data element names from the
        // heal manifest) — the implementation id below stays as the muted fallback.
        const resources = healEventResourceSummary(event)
        return resources ? <p className="text-gray-700">{resources}</p> : null
      })()}
      {event.beforeStatus && event.afterStatus ? (
        <p className="text-gray-500">
          {event.beforeStatus} → {event.afterStatus}
        </p>
      ) : null}
      {(() => {
        const detail = healScoreDeltaDetail(event)
        return detail.overall || detail.category ? (
          <p className="text-gray-500">
            {[detail.overall, detail.category].filter(Boolean).join(" · ")}
          </p>
        ) : null
      })()}
      <p className="text-gray-700">{eventActorLabel(event)}</p>
      <p className="text-gray-500">{formatHealEventTime(event.at)}</p>
      {event.implementationId ? (
        <p className="truncate text-gray-400" title={event.implementationId}>
          {event.implementationId}
        </p>
      ) : null}
    </li>
  )
}

function AuditHealHistoryFloatingPanel({
  events,
  onClose,
}: {
  events: HealStatusEvent[]
  onClose: () => void
}) {
  const sorted = [...events].sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()
  )

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose()
    }
    window.addEventListener("keydown", onKeyDown)
    return () => window.removeEventListener("keydown", onKeyDown)
  }, [onClose])

  if (typeof document === "undefined") return null

  return createPortal(
    <div
      className="fixed bottom-6 right-6 z-[100] w-[min(100vw-2rem,24rem)] animate-in slide-in-from-bottom-4 fade-in duration-200"
      role="dialog"
      aria-labelledby="audit-heal-history-title"
      aria-modal="false"
    >
      <div className="overflow-hidden rounded-xl border border-gray-200 bg-white text-gray-900 shadow-2xl">
        <div className="flex items-start justify-between gap-3 border-b border-gray-200 px-4 py-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 shrink-0 text-gray-500" aria-hidden />
              <p id="audit-heal-history-title" className="text-sm font-semibold text-gray-900">
                Auto Heal history
              </p>
            </div>
            <p className="mt-0.5 pl-6 text-[0.65rem] text-gray-500">
              {sorted.length} event{sorted.length === 1 ? "" : "s"} · newest first
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="h-7 w-7 shrink-0 text-gray-500 hover:bg-gray-100 hover:text-gray-900"
            onClick={onClose}
            aria-label="Close Auto Heal history"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <div
          className="overflow-y-auto overscroll-contain px-4 py-3 text-xs"
          style={{ maxHeight: HISTORY_PANEL_MAX_HEIGHT_PX }}
        >
          <ul className="space-y-2">
            {sorted.map((event, index) => (
              <HealHistoryEntry
                key={`${event.action}-${event.implementationId || ""}-${event.at}-${index}`}
                event={event}
              />
            ))}
          </ul>
        </div>

        {sorted.length > 4 ? (
          <div className="border-t border-gray-200 px-4 py-2 text-[0.65rem] text-gray-500">
            Scroll for older events
          </div>
        ) : null}
      </div>
    </div>,
    document.body
  )
}

export function AuditHealHistoryProvider({ children }: { children: React.ReactNode }) {
  const [activeEvents, setActiveEvents] = useState<HealStatusEvent[] | null>(null)

  const openHistory = useCallback((events: HealStatusEvent[]) => {
    if (!events.length) return
    setActiveEvents(events)
  }, [])

  const closeHistory = useCallback(() => {
    setActiveEvents(null)
  }, [])

  return (
    <HealHistoryContext.Provider value={{ openHistory }}>
      {children}
      {activeEvents?.length ? (
        <AuditHealHistoryFloatingPanel events={activeEvents} onClose={closeHistory} />
      ) : null}
    </HealHistoryContext.Provider>
  )
}

function useHealHistoryPanel() {
  const context = useContext(HealHistoryContext)
  if (!context) {
    throw new Error("AuditHealStatusCell must be used within AuditHealHistoryProvider")
  }
  return context
}

export function AuditHealStatusCell({ events }: AuditHealStatusCellProps) {
  const { openHistory } = useHealHistoryPanel()

  if (!events.length) {
    return <span className="text-xs text-gray-400">—</span>
  }

  const sorted = [...events].sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()
  )
  const latest = sorted[0]
  const olderCount = sorted.length - 1
  const latestVerified = latest.verificationStatus === "verified"
  const latestFailed = latest.verificationStatus === "failed"
  const latestPartial = latest.verificationStatus === "partial"
  const latestScoreDetail = healScoreDeltaDetail(latest)

  return (
    <button
      type="button"
      className="-mx-1 max-w-[160px] cursor-pointer space-y-0.5 rounded-sm px-1 py-0.5 text-left hover:bg-gray-100/80 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400/50"
      aria-label={`View Auto Heal history (${sorted.length} event${sorted.length === 1 ? "" : "s"})`}
      onClick={() => openHistory(events)}
    >
      <div
        className={`text-[0.65rem] font-medium leading-tight ${
          latest.action === "rolled_back"
            ? "text-amber-700"
            : latestFailed
              ? "text-red-700"
              : latestPartial
                ? "text-amber-700"
                : latestVerified
                  ? "text-emerald-700"
                  : "text-emerald-700"
        }`}
      >
        {healStatusLabel(latest)}
      </div>
      {latest.beforeStatus && latest.afterStatus ? (
        <div className="text-[0.6rem] leading-tight text-gray-500">
          {latest.beforeStatus} → {latest.afterStatus}
        </div>
      ) : null}
      {latestScoreDetail.overall ? (
        <div className="text-[0.6rem] font-medium leading-tight text-emerald-700">
          {latestScoreDetail.overall}
        </div>
      ) : null}
      {latestScoreDetail.category ? (
        <div className="text-[0.6rem] leading-tight text-gray-500">
          {latestScoreDetail.category}
        </div>
      ) : null}
      <div className="truncate text-[0.6rem] leading-tight text-gray-600">
        {eventActorLabel(latest)}
      </div>
      <div className="text-[0.6rem] leading-tight text-gray-500">
        {formatHealEventTime(latest.at)}
      </div>
      {olderCount > 0 ? (
        <div className="text-[0.6rem] text-indigo-600 underline-offset-2 hover:underline">
          +{olderCount} more
        </div>
      ) : (
        <div className="text-[0.6rem] text-gray-400">View history</div>
      )}
    </button>
  )
}
