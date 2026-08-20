import { cn } from "@/lib/utils"
import {
  ISSUE_TIER_DISPLAY_KEYS,
  markerForTierKey,
  visibleIssueTierDisplayKeys,
  type AuditTierMarker,
  type AuditTierMarkerKey,
  type IssueTierCounts,
  type IssueTierDisplayKey,
} from "@/lib/audit-tier-marker"

const INACTIVE_TIER_CLASS = "bg-[#E5E7EB] text-[#9CA3AF]"

const TIER_BADGE_CLASS =
  "inline-flex h-4 min-w-4 shrink-0 items-center justify-center rounded px-1 text-[9px] font-bold leading-none tracking-wide"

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
      className={cn(TIER_BADGE_CLASS, marker.className, className)}
    >
      {marker.label}
    </span>
  )
}

export function InteractionTierSwitcher({
  currentKey,
  canChange = false,
  disabled = false,
  onSelectTier,
}: {
  readonly currentKey: AuditTierMarkerKey | null
  readonly canChange?: boolean
  readonly disabled?: boolean
  readonly onSelectTier: (tierKey: IssueTierDisplayKey) => void
}) {
  return (
    <span className="inline-flex items-center gap-0.5" role="group" aria-label="Interaction tier">
      {ISSUE_TIER_DISPLAY_KEYS.map((key) => {
        const marker = markerForTierKey(key)
        if (!marker) return null
        const active = currentKey === key
        const className = cn(TIER_BADGE_CLASS, active ? marker.className : INACTIVE_TIER_CLASS)
        if (!canChange || active || disabled) {
          return (
            <span
              key={key}
              title={
                active
                  ? marker.title
                  : canChange
                    ? `${marker.title} (current: ${currentKey ?? "none"})`
                    : marker.title
              }
              className={className}
            >
              {marker.label}
            </span>
          )
        }
        return (
          <button
            key={key}
            type="button"
            title={`Move this interaction to ${marker.title}`}
            className={cn(className, "cursor-pointer hover:opacity-90")}
            onClick={(event) => {
              event.stopPropagation()
              onSelectTier(key)
            }}
          >
            {marker.label}
          </button>
        )
      })}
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
