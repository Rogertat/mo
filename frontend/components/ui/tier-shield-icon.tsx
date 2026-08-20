import { cn } from "@/lib/utils"

function chevronCount(tierKey: string): 1 | 2 | 3 {
  if (tierKey === "tier_3") return 3
  if (tierKey === "tier_2") return 2
  return 1
}

type TierShieldIconProps = {
  readonly tierKey: string
  readonly className?: string
}

/** Shield with 1/2/3 chevrons for Tier 1 / 2 / 3. */
export function TierShieldIcon({ tierKey, className }: TierShieldIconProps) {
  const rank = chevronCount(tierKey)
  const startY = rank === 1 ? 12.2 : rank === 2 ? 10.4 : 8.8
  const gap = 2.7

  return (
    <svg
      viewBox="0 0 24 24"
      className={cn("h-4 w-4 shrink-0", className)}
      fill="none"
      aria-hidden
    >
      <path
        d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"
        stroke="currentColor"
        strokeWidth={1.75}
        strokeLinejoin="round"
        fill="currentColor"
        fillOpacity={0.12}
      />
      {Array.from({ length: rank }, (_, index) => {
        const y = startY + index * gap
        return (
          <path
            key={index}
            d={`M8.2 ${y} L12 ${y - 2.15} L15.8 ${y}`}
            stroke="currentColor"
            strokeWidth={1.55}
            strokeLinecap="round"
            strokeLinejoin="round"
            opacity={0.9}
          />
        )
      })}
    </svg>
  )
}
