"use client"

import React from "react"
import {
  HoverCard,
  HoverCardContent,
  HoverCardTrigger,
} from "@/components/ui/hover-card"
import {
  formatActorLabel,
  formatHealEventTime,
  healEventResourceSummary,
  healScoreDeltaDetail,
  healStatusLabel,
  healStatusTone,
  healStatusToneClassName,
  resolveLatestHealOrRollbackEvent,
  type HealStatusEvent,
} from "@/lib/audit-heal-records"

type AuditHealStatusCellProps = Readonly<{
  events: HealStatusEvent[]
  /** Prefer this event for the summary chip (latest heal or rollback). */
  displayEvent?: HealStatusEvent | null
}>

function eventActorLabel(event: HealStatusEvent): string {
  return formatActorLabel({
    email: event.userEmail,
    name: event.userName,
    role: event.userRole,
  })
}

function HealHistoryEntry({ event }: Readonly<{ event: HealStatusEvent }>) {
  return (
    <li className="border-b border-gray-200 pb-2 last:border-0 last:pb-0">
      <p className={healStatusToneClassName(healStatusTone(event))}>
        {healStatusLabel(event)}
      </p>
      {(() => {
        const resources = healEventResourceSummary(event)
        return resources ? <p className="text-gray-700">{resources}</p> : null
      })()}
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

function sortHistoryNewestFirst(events: HealStatusEvent[]): HealStatusEvent[] {
  return [...events].sort(
    (a, b) => new Date(b.at).getTime() - new Date(a.at).getTime()
  )
}

export function AuditHealHistoryProvider({ children }: Readonly<{ children: React.ReactNode }>) {
  return <>{children}</>
}

export function AuditHealStatusCell({
  events,
  displayEvent,
}: AuditHealStatusCellProps) {
  if (!events.length) {
    return <span className="text-xs text-gray-400">—</span>
  }

  const sorted = sortHistoryNewestFirst(events)
  const latest =
    displayEvent ||
    resolveLatestHealOrRollbackEvent(undefined, events) ||
    sorted[0]
  const latestTone = healStatusTone(latest)
  const verifying =
    latest.action === "healed" &&
    (latest.verificationStatus === "verifying" || latest.verificationStatus === "pending")

  return (
    <HoverCard openDelay={120} closeDelay={120}>
      <HoverCardTrigger asChild>
        <div
          tabIndex={0}
          className="-mx-1 max-w-[160px] cursor-default space-y-0.5 rounded-sm px-1 py-0.5 text-left outline-none hover:bg-gray-100/80 focus-visible:ring-2 focus-visible:ring-indigo-400/50"
          aria-label={`${healStatusLabel(latest)}. Hover to view ${sorted.length} history event${sorted.length === 1 ? "" : "s"}.`}
        >
          <div
            className={`text-[0.65rem] font-medium leading-tight ${healStatusToneClassName(latestTone)}`}
          >
            {verifying ? (
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 animate-spin rounded-full border-2 border-blue-600 border-t-transparent" />
                {healStatusLabel(latest)}
              </span>
            ) : (
              healStatusLabel(latest)
            )}
          </div>
          <div className="text-[0.6rem] leading-tight text-gray-500">
            {formatHealEventTime(latest.at)}
          </div>
        </div>
      </HoverCardTrigger>
      <HoverCardContent
        side="left"
        align="start"
        className="z-[100] w-[min(100vw-2rem,20rem)] p-3"
      >
        <p className="mb-2 text-xs font-semibold text-gray-900">
          Auto Heal history
        </p>
        <p className="mb-2 text-[0.65rem] text-gray-500">
          {sorted.length} event{sorted.length === 1 ? "" : "s"} · newest first
        </p>
        <ul className="max-h-72 space-y-2 overflow-y-auto overscroll-contain text-xs">
          {sorted.map((event, index) => (
            <HealHistoryEntry
              key={`${event.action}-${event.implementationId ?? ""}-${event.at}-${index}`}
              event={event}
            />
          ))}
        </ul>
      </HoverCardContent>
    </HoverCard>
  )
}
