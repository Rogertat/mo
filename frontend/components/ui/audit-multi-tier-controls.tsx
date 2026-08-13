"use client"

import { Checkbox } from "@/components/ui/checkbox"
import { cn } from "@/lib/utils"

export type AuditTierOption = { key: string; name: string }

type AuditMultiTierControlsProps = {
  readonly tiers: AuditTierOption[]
  readonly selectedTier: string[]
  readonly activeTier: string
  readonly onSelectedTiersChange: (next: string[]) => void
  readonly onActiveTierChange: (tierKey: string) => void
  readonly tierScopeCounts?: Record<string, number>
  readonly disabled?: boolean
  readonly className?: string
}

/**
 * Multi-select tiers (T1/T2/T3/…) plus a tab to edit each tier's interactions.
 */
export function AuditMultiTierControls({
  tiers,
  selectedTier,
  activeTier,
  onSelectedTiersChange,
  onActiveTierChange,
  tierScopeCounts,
  disabled = false,
  className,
}: AuditMultiTierControlsProps) {
  const selected = new Set(selectedTier)

  const toggleTier = (tierKey: string, checked: boolean) => {
    if (disabled) return
    let next: string[]
    if (checked) {
      next = selected.has(tierKey) ? [...selectedTier] : [...selectedTier, tierKey]
    } else {
      next = selectedTier.filter((key) => key !== tierKey)
      // Keep at least one tier selected for tier-based audits.
      if (next.length === 0) next = [tierKey]
    }
    // Preserve catalog order from `tiers`.
    const order = new Map(tiers.map((tier, index) => [tier.key, index]))
    next = [...next].sort(
      (a, b) => (order.get(a) ?? 99) - (order.get(b) ?? 99)
    )
    onSelectedTiersChange(next)
    if (checked || activeTier === tierKey) {
      onActiveTierChange(checked ? tierKey : next[0])
    }
  }

  return (
    <div className={cn("space-y-2 pt-1", className)}>
      <p className="text-[11px] font-medium text-gray-700">
        Tiers <span className="font-normal text-gray-500">(select one or more)</span>
      </p>
      <div className="grid gap-1.5 sm:grid-cols-2">
        {tiers.map((tier) => {
          const isOn = selected.has(tier.key)
          const count = tierScopeCounts?.[tier.key]
          return (
            <label
              key={tier.key}
              className={cn(
                "flex cursor-pointer items-center gap-2 rounded-md border bg-white px-2.5 py-2 text-xs",
                isOn ? "border-[#249E5E]/40 bg-[#249E5E]/5" : "border-gray-200",
                disabled && "cursor-not-allowed opacity-60"
              )}
            >
              <Checkbox
                checked={isOn}
                disabled={disabled}
                onCheckedChange={(value) => toggleTier(tier.key, value === true)}
                className="h-3.5 w-3.5 border-gray-300 data-[state=checked]:border-[#249E5E] data-[state=checked]:bg-[#249E5E]"
              />
              <span className="font-medium text-gray-900">{tier.name}</span>
              {typeof count === "number" ? (
                <span className="ml-auto text-[10px] text-gray-500">{count}</span>
              ) : null}
            </label>
          )
        })}
      </div>
      {selectedTier.length > 1 ? (
        <div className="flex flex-wrap gap-1 pt-1">
          {selectedTier.map((tierKey) => {
            const label =
              tiers.find((tier) => tier.key === tierKey)?.name || tierKey
            const isActive = activeTier === tierKey
            const count = tierScopeCounts?.[tierKey]
            return (
              <button
                key={tierKey}
                type="button"
                disabled={disabled}
                onClick={() => onActiveTierChange(tierKey)}
                className={cn(
                  "rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors",
                  isActive
                    ? "bg-[#249E5E] text-white"
                    : "bg-white text-gray-700 ring-1 ring-gray-200 hover:bg-gray-50"
                )}
              >
                {label}
                {typeof count === "number" ? ` · ${count}` : ""}
              </button>
            )
          })}
        </div>
      ) : null}
    </div>
  )
}
