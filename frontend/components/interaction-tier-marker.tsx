import { cn } from "@/lib/utils"
import {
  markerForTierKey,
  visibleIssueTierDisplayKeys,
  type AuditTierMarker,
  type AuditTierMarkerKey,
  type IssueTierCounts,
} from "@/lib/audit-tier-marker"

export function InteractionTierMarker({
  marker,
  className,
}: {
  readonly marker: AuditTierMarker
  readonly className?: string
}) {
  return (
    <span
      title={marker.title}
      className={cn(
        "inline-flex h-4 min-w-4 shrink-0 items-center justify-center rounded px-1 text-[9px] font-bold leading-none tracking-wide",
        marker.className,
        className
      )}
    >
      {marker.label}
    </span>
  )
}

export function IssueTierCountLines({
  counts,
  selectedKeys,
  show,
}: {
  readonly counts: IssueTierCounts
  readonly selectedKeys?: readonly AuditTierMarkerKey[]
  readonly show: boolean
}) {
  if (!show) return null
  const keys = visibleIssueTierDisplayKeys(selectedKeys)
  if (keys.length === 0) return null
  return (
    <div className="mt-1.5 space-y-0.5">
      {keys.map((key) => {
        const marker = markerForTierKey(key)
        if (!marker) return null
        return (
          <p key={key} className="text-xs font-medium tabular-nums text-[#5F6368]">
            {marker.label}: {counts[key]}
          </p>
        )
      })}
    </div>
  )
}
