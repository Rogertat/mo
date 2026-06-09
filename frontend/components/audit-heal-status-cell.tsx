"use client"

import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import {
  formatActorLabel,
  formatHealEventTime,
  healStatusLabel,
  type HealStatusEvent,
} from "@/lib/audit-heal-records"

type AuditHealStatusCellProps = {
  events: HealStatusEvent[]
}

function eventActorLabel(event: HealStatusEvent): string {
  return formatActorLabel({ email: event.userEmail, name: event.userName })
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

  return (
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger asChild>
          <div className="cursor-help space-y-0.5 max-w-[160px]">
            <div
              className={`text-[0.65rem] font-medium leading-tight ${
                latest.action === "rolled_back" ? "text-amber-700" : "text-emerald-700"
              }`}
            >
              {healStatusLabel(latest)}
            </div>
            <div className="text-[0.6rem] text-gray-600 leading-tight truncate">
              {eventActorLabel(latest)}
            </div>
            <div className="text-[0.6rem] text-gray-500 leading-tight">
              {formatHealEventTime(latest.at)}
            </div>
            {olderCount > 0 ? (
              <div className="text-[0.6rem] text-gray-400">+{olderCount} more</div>
            ) : null}
          </div>
        </TooltipTrigger>
        <TooltipContent side="left" className="max-w-sm p-3 text-xs bg-gray-900 text-white z-50">
          <p className="font-semibold mb-2">Auto Heal history</p>
          <ul className="space-y-2">
            {sorted.map((event, index) => (
              <li key={`${event.action}-${event.at}-${index}`} className="border-b border-gray-700 pb-2 last:border-0 last:pb-0">
                <p
                  className={
                    event.action === "rolled_back" ? "text-amber-300" : "text-emerald-300"
                  }
                >
                  {healStatusLabel(event)}
                </p>
                <p className="text-gray-300">{eventActorLabel(event)}</p>
                <p className="text-gray-400">{formatHealEventTime(event.at)}</p>
                {event.implementationId ? (
                  <p className="text-gray-500 truncate">{event.implementationId}</p>
                ) : null}
              </li>
            ))}
          </ul>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  )
}
