"use client"

import { Checkbox } from "@/components/ui/checkbox"
import { cn } from "@/lib/utils"
import { TierShieldIcon } from "@/components/ui/tier-shield-icon"

export type AuditTierOption = { key: string; name: string }

const TIER_SHIELD: Record<string, { accent: string; chip: string }> = {
  tier_1: { accent: "text-[#EF4444]", chip: "text-[#DC2626]" },
  tier_2: { accent: "text-[#F59E0B]", chip: "text-[#D97706]" },
  tier_3: { accent: "text-[#3B82F6]", chip: "text-[#2563EB]" },
}

type AuditMultiTierControlsProps = {
  readonly tiers: AuditTierOption[]
  readonly selectedTier: string[]
  readonly activeTier: string
  readonly onSelectedTiersChange: (next: string[]) => void
  readonly onActiveTierChange: (tierKey: string) => void
  readonly tierScopeCounts?: Record<string, number>
  readonly catalogCounts?: Record<string, number>
  readonly disabled?: boolean
  readonly className?: string
  readonly variant?: "compact" | "priority"
  readonly showActiveTabs?: boolean
  readonly instruction?: string
}

function sortTiers(
  next: string[],
  tiers: AuditTierOption[]
): string[] {
  const order = new Map(tiers.map((tier, index) => [tier.key, index]))
  return [...next].sort((a, b) => (order.get(a) ?? 99) - (order.get(b) ?? 99))
}

/**
 * Multi-select tiers (T1/T2/T3/…) plus an optional tab to edit each tier's interactions.
 */
export function AuditMultiTierControls({
  tiers,
  selectedTier,
  activeTier,
  onSelectedTiersChange,
  onActiveTierChange,
  tierScopeCounts,
  catalogCounts,
  disabled = false,
  className,
  variant = "compact",
  showActiveTabs,
  instruction,
}: AuditMultiTierControlsProps) {
  const selected = new Set(selectedTier)
  const tabsVisible = showActiveTabs ?? variant === "compact"

  const toggleTier = (tierKey: string, checked: boolean) => {
    if (disabled) return
    let next: string[]
    if (checked) {
      next = selected.has(tierKey) ? [...selectedTier] : [...selectedTier, tierKey]
    } else {
      next = selectedTier.filter((key) => key !== tierKey)
      if (next.length === 0) next = [tierKey]
    }
    next = sortTiers(next, tiers)
    onSelectedTiersChange(next)
    if (checked || activeTier === tierKey) {
      onActiveTierChange(checked ? tierKey : next[0])
    }
  }

  if (variant === "priority") {
    return (
      <div className={cn("space-y-3 pt-1", className)}>
        <p className="text-xs font-medium text-[#374151]">
          {instruction ?? "Select tiers to include (choose any two)"}
        </p>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          {tiers.map((tier) => {
            const isOn = selected.has(tier.key)
            const count = catalogCounts?.[tier.key] ?? tierScopeCounts?.[tier.key]
            const shield = TIER_SHIELD[tier.key] ?? {
              accent: "text-[#6B7280]",
              chip: "text-[#4B5563]",
            }
            return (
              <label
                key={tier.key}
                className={cn(
                  "flex cursor-pointer items-center gap-2 rounded-md border bg-white px-3 py-2.5 text-sm",
                  isOn ? "border-[#198754] bg-[#F7FBF9]" : "border-[#E5E7EB]",
                  disabled && "cursor-not-allowed opacity-60"
                )}
              >
                <TierShieldIcon tierKey={tier.key} className={cn("h-4 w-4", shield.accent)} />
                <Checkbox
                  checked={isOn}
                  disabled={disabled}
                  onCheckedChange={(value) => toggleTier(tier.key, value === true)}
                  className="h-4 w-4 border-gray-300 data-[state=checked]:border-[#198754] data-[state=checked]:bg-[#198754]"
                />
                <span className="font-semibold text-[#202124]">{tier.name}</span>
                {typeof count === "number" ? (
                  <span className={cn("ml-auto text-xs font-semibold tabular-nums", shield.chip)}>
                    {count}
                  </span>
                ) : null}
              </label>
            )
          })}
        </div>
        {tabsVisible && selectedTier.length > 1 ? (
          <div className="flex flex-wrap gap-1 pt-1">
            {selectedTier.map((tierKey) => {
              const label = tiers.find((tier) => tier.key === tierKey)?.name ?? tierKey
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

  return (
    <div className={cn("space-y-2 pt-1", className)}>
      <p className="text-[11px] font-medium text-gray-700">
        {instruction ?? (
          <>
            Tiers <span className="font-normal text-gray-500">(select one or more)</span>
          </>
        )}
      </p>
      <div className="grid gap-1.5 sm:grid-cols-2">
        {tiers.map((tier) => {
          const isOn = selected.has(tier.key)
          const count = catalogCounts?.[tier.key] ?? tierScopeCounts?.[tier.key]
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
      {tabsVisible && selectedTier.length > 1 ? (
        <div className="flex flex-wrap gap-1 pt-1">
          {selectedTier.map((tierKey) => {
            const label = tiers.find((tier) => tier.key === tierKey)?.name ?? tierKey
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
