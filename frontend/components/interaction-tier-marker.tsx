import { cn } from "@/lib/utils"
import type { AuditTierMarker } from "@/lib/audit-tier-marker"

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
