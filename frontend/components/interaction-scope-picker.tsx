"use client"

import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"
import { groupFilterKeysByCategory } from "@/lib/audit-interaction-filter-taxonomy"
import {
  applyCapabilitySupport,
  fetchDiagnosisCapabilities,
} from "@/lib/diagnosis-capabilities"

interface InteractionScopePickerProps {
  readonly value: string[]
  readonly onChange: (scope: string[]) => void
  readonly className?: string
  readonly label?: string
  readonly showActions?: boolean
  /** When set, loads platform capabilities and hides unsupported subtype keys. */
  readonly auditType?: string
}

export function InteractionScopePicker({
  value,
  onChange,
  className,
  label = "Interaction types to diagnose",
  showActions = true,
  auditType,
}: InteractionScopePickerProps) {
  const [filterOptions, setFilterOptions] = useState<AuditInteractionFilterKeySpec[]>([])
  const [filtersLoading, setFiltersLoading] = useState(false)

  useEffect(() => {
    let cancelled = false
    setFiltersLoading(true)
    ;(async () => {
      try {
        await ensureAuditInteractionFiltersLoaded()
        const { getActiveFilterKeysSync } = await import("@/lib/audit-interaction-filter-taxonomy")
        let keys = getActiveFilterKeysSync()
        if (auditType?.trim()) {
          try {
            const caps = await fetchDiagnosisCapabilities(auditType.trim())
            keys = applyCapabilitySupport(keys, caps.supported_interaction_keys)
          } catch (error) {
            console.warn("Failed to load diagnosis capabilities", error)
          }
        }
        if (cancelled) return
        setFilterOptions(keys)
      } catch (error) {
        console.warn("Failed to load interaction filter options", error)
      } finally {
        if (!cancelled) setFiltersLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [auditType])

  const toggleInteraction = (key: string) => {
    onChange(value.includes(key) ? value.filter((item) => item !== key) : [...value, key])
  }

  const selectAll = () => {
    onChange(filterOptions.map((item) => item.key))
  }

  const selectGroup = (keys: string[]) => {
    const merged = new Set([...value, ...keys])
    onChange([...merged])
  }

  const taxonomyGroups = groupFilterKeysByCategory(filterOptions)

  return (
    <div className={className}>
      <div className="flex items-center justify-between gap-2 mb-2">
        <Label className="text-sm font-medium">{label}</Label>
        {showActions ? (
          <div className="flex gap-2">
            <Button type="button" variant="ghost" size="sm" className="h-7 text-xs" onClick={selectAll}>
              Select all
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 text-xs"
              onClick={() => onChange([])}
            >
              Clear
            </Button>
          </div>
        ) : null}
      </div>
      {filtersLoading ? (
        <p className="text-sm text-gray-500">Loading interaction types…</p>
      ) : (
        <div className="space-y-3">
          {taxonomyGroups.map((group) => (
            <div key={group.categoryKey}>
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <p className="text-xs font-semibold text-gray-600">{group.categoryLabel}</p>
                {showActions ? (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="h-6 text-xs px-2"
                    onClick={() => selectGroup(group.interactions.map((item) => item.key))}
                  >
                    Select group
                  </Button>
                ) : null}
              </div>
              <div className="flex flex-wrap gap-2">
                {group.interactions.map((option) => {
                  const selected = value.includes(option.key)
                  return (
                    <Button
                      key={option.key}
                      type="button"
                      size="sm"
                      variant={selected ? "default" : "outline"}
                      className={
                        selected
                          ? "h-8 bg-primary text-white"
                          : "h-8 border-gray-300 bg-white text-gray-800"
                      }
                      onClick={() => toggleInteraction(option.key)}
                    >
                      {option.label}
                    </Button>
                  )
                })}
              </div>
            </div>
          ))}
        </div>
      )}
      {value.length === 0 ? (
        <p className="text-xs text-amber-700 mt-2">Select at least one interaction type to continue.</p>
      ) : null}
    </div>
  )
}
