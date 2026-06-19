"use client"

import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Label } from "@/components/ui/label"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"

interface InteractionScopePickerProps {
  readonly value: string[]
  readonly onChange: (scope: string[]) => void
  readonly projectId?: number
  readonly className?: string
  readonly label?: string
  readonly showActions?: boolean
}

function readStoredScope(projectId?: number): string[] {
  if (!projectId) return []
  try {
    const raw = sessionStorage.getItem(`audit_interaction_scope_${projectId}`)
    if (!raw) return []
    const parsed = JSON.parse(raw) as unknown
    return Array.isArray(parsed)
      ? parsed.map((v) => String(v || "").trim()).filter(Boolean)
      : []
  } catch {
    return []
  }
}

export function InteractionScopePicker({
  value,
  onChange,
  projectId,
  className,
  label = "Interaction types to diagnose",
  showActions = true,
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
        const keys = getActiveFilterKeysSync()
        if (cancelled) return
        setFilterOptions(keys)
        if (value.length === 0) {
          const stored = readStoredScope(projectId)
          onChange(stored.length > 0 ? stored : keys.map((item) => item.key))
        }
      } catch (error) {
        console.warn("Failed to load interaction filter options", error)
      } finally {
        if (!cancelled) setFiltersLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
    // Only seed defaults when value is empty on mount / project change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId])

  const toggleInteraction = (key: string) => {
    onChange(value.includes(key) ? value.filter((item) => item !== key) : [...value, key])
  }

  const selectAll = () => {
    onChange(filterOptions.map((item) => item.key))
  }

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
        <div className="flex flex-wrap gap-2">
          {filterOptions.map((option) => {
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
                {option.detection_status !== "ready" ? (
                  <Badge variant="outline" className="ml-1 text-[10px] px-1 py-0">
                    {option.detection_status}
                  </Badge>
                ) : null}
              </Button>
            )
          })}
        </div>
      )}
      {value.length === 0 ? (
        <p className="text-xs text-amber-700 mt-2">Select at least one interaction type to continue.</p>
      ) : null}
    </div>
  )
}
