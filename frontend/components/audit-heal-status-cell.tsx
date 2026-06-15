"use client"

import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover"
import {
  formatActorLabel,
  formatHealEventTime,
  healScoreDeltaDetail,
  healStatusLabel,
  type HealStatusEvent,
} from "@/lib/audit-heal-records"

type AuditHealStatusCellProps = {
  events: HealStatusEvent[]
}

const HISTORY_PANEL_MAX_HEIGHT_PX = 280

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
    <li className="border-b border-gray-700 pb-2 last:border-0 last:pb-0">
      <p
        className={
          event.action === "rolled_back"
            ? "text-amber-300"
            : failed
              ? "text-red-300"
              : partial
                ? "text-amber-200"
                : verified
                  ? "text-emerald-300"
                  : "text-emerald-300"
        }
      >
        {healStatusLabel(event)}
      </p>
      {event.beforeStatus && event.afterStatus ? (
        <p className="text-gray-400">
          {event.beforeStatus} → {event.afterStatus}
        </p>
      ) : null}
      {(() => {
        const detail = healScoreDeltaDetail(event)
        return detail.overall || detail.category ? (
          <p className="text-gray-400">
            {[detail.overall, detail.category].filter(Boolean).join(" · ")}
          </p>
        ) : null
      })()}
      <p className="text-gray-300">{eventActorLabel(event)}</p>
      <p className="text-gray-400">{formatHealEventTime(event.at)}</p>
      {event.implementationId ? (
        <p className="text-gray-500 truncate" title={event.implementationId}>
          {event.implementationId}
        </p>
      ) : null}
    </li>
  )
}

export function AuditHealStatusCell({ events }: AuditHealStatusCellProps) {
  if (!events.length) {
    return <span className="text-[0.65rem] text-gray-400">—</span>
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
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="cursor-pointer space-y-0.5 max-w-[160px] text-left rounded-sm hover:bg-gray-100/80 px-1 py-0.5 -mx-1 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400/50"
          aria-label={`View Auto Heal history (${sorted.length} event${sorted.length === 1 ? "" : "s"})`}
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
            <div className="text-[0.6rem] text-gray-500 leading-tight">
              {latest.beforeStatus} → {latest.afterStatus}
            </div>
          ) : null}
          {latestScoreDetail.overall ? (
            <div className="text-[0.6rem] font-medium text-emerald-700 leading-tight">
              {latestScoreDetail.overall}
            </div>
          ) : null}
          {latestScoreDetail.category ? (
            <div className="text-[0.6rem] text-gray-500 leading-tight">
              {latestScoreDetail.category}
            </div>
          ) : null}
          <div className="text-[0.6rem] text-gray-600 leading-tight truncate">
            {eventActorLabel(latest)}
          </div>
          <div className="text-[0.6rem] text-gray-500 leading-tight">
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
      </PopoverTrigger>
      <PopoverContent
        side="left"
        align="start"
        className="w-80 p-0 text-xs bg-gray-900 text-white border-gray-700"
      >
        <div className="border-b border-gray-700 px-3 py-2">
          <p className="font-semibold text-sm">Auto Heal history</p>
          <p className="text-[0.65rem] text-gray-400 mt-0.5">
            {sorted.length} event{sorted.length === 1 ? "" : "s"} · newest first
          </p>
        </div>
        <div
          className="overflow-y-auto overscroll-contain px-3 py-2"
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
          <div className="border-t border-gray-700 px-3 py-1.5 text-[0.65rem] text-gray-500">
            Scroll for older events
          </div>
        ) : null}
      </PopoverContent>
    </Popover>
  )
}
