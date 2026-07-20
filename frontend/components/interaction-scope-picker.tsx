"use client"

import { useEffect, useMemo, useState } from "react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"
import { groupFilterKeysByCategory } from "@/lib/audit-interaction-filter-taxonomy"
import {
  fetchDiagnosisCapabilities,
  type DiagnosisCapabilitiesResponse,
} from "@/lib/diagnosis-capabilities"
import {
  groupIncludesInfrastructureInteraction,
  scopeIncludesInfrastructureInteraction,
} from "@/lib/audit-validation-scope"

interface InteractionScopePickerProps {
  readonly value: string[]
  readonly onChange: (scope: string[]) => void
  readonly className?: string
  readonly label?: string
  readonly showActions?: boolean
  /** When set, preloads platform capabilities for the selected audit type. */
  readonly auditType?: string
  /** When Page Load is selected — show infrastructure rows in audit results. */
  readonly showInfrastructureIssues?: boolean
  readonly onShowInfrastructureIssuesChange?: (show: boolean) => void
}

export function InteractionScopePicker({
  value,
  onChange,
  className,
  label = "Interaction types to diagnose",
  showActions = true,
  auditType,
  showInfrastructureIssues = false,
  onShowInfrastructureIssuesChange,
}: InteractionScopePickerProps) {
  const normalizeScopeKeys = (scope: string[]): string[] => {
    const mapped = scope.map((key) => {
      if (key === "category_selection") return "filters"
      if (key === "modal_interaction" || key === "alert_popup") return "popup"
      return key
    })
    return [...new Set(mapped)]
  }

  const [filterOptions, setFilterOptions] = useState<AuditInteractionFilterKeySpec[]>([])
  const [filtersLoading, setFiltersLoading] = useState(false)
  const [capabilities, setCapabilities] = useState<DiagnosisCapabilitiesResponse | null>(null)

  useEffect(() => {
    let cancelled = false
    setFiltersLoading(true)
    ;(async () => {
      try {
        await ensureAuditInteractionFiltersLoaded()
        const { getActiveFilterKeysSync } = await import("@/lib/audit-interaction-filter-taxonomy")
        const keys = getActiveFilterKeysSync()
        let caps: DiagnosisCapabilitiesResponse | null = null
        if (auditType?.trim()) {
          try {
            caps = await fetchDiagnosisCapabilities(auditType.trim())
          } catch (error) {
            console.warn("Failed to load diagnosis capabilities", error)
          }
        }
        if (cancelled) return
        setFilterOptions(keys)
        setCapabilities(caps)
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

  useEffect(() => {
    const normalized = normalizeScopeKeys(value)
    if (normalized.length !== value.length || normalized.some((k, i) => k !== value[i])) {
      onChange(normalized)
    }
  }, [value, onChange])

  const capabilityByKey = useMemo(() => {
    const map = new Map<
      string,
      { supported: boolean; notes?: string }
    >()
    for (const row of capabilities?.filter_keys ?? []) {
      const supported = row.diagnosis_supported ?? row.supported ?? true
      map.set(row.key, { supported, notes: row.notes })
    }
    if (capabilities?.supported_interaction_keys?.length) {
      const allowed = new Set(capabilities.supported_interaction_keys)
      for (const item of filterOptions) {
        if (!map.has(item.key)) {
          map.set(item.key, { supported: allowed.has(item.key) })
        }
      }
    }
    return map
  }, [capabilities, filterOptions])

  const isKeySupported = (key: string) => {
    const entry = capabilityByKey.get(key)
    if (!entry) return true
    return entry.supported
  }

  const syncInfrastructureToggle = (nextScope: string[], prevScope: string[]) => {
    if (!onShowInfrastructureIssuesChange) return
    const hadInfra = scopeIncludesInfrastructureInteraction(prevScope, filterOptions)
    const hasInfra = scopeIncludesInfrastructureInteraction(nextScope, filterOptions)
    if (!hasInfra && hadInfra) {
      onShowInfrastructureIssuesChange(false)
    }
  }

  const applyScope = (nextScope: string[]) => {
    const normalized = normalizeScopeKeys(nextScope)
    syncInfrastructureToggle(normalized, value)
    onChange(normalized)
  }

  const toggleInteraction = (key: string) => {
    applyScope(value.includes(key) ? value.filter((item) => item !== key) : [...value, key])
  }

  const selectAll = () => {
    applyScope(
      filterOptions.filter((item) => isKeySupported(item.key)).map((item) => item.key)
    )
  }

  const selectGroup = (keys: string[]) => {
    const supportedKeys = keys.filter((key) => isKeySupported(key))
    const merged = new Set([...value, ...supportedKeys])
    applyScope([...merged])
  }

  const infrastructureSelected = scopeIncludesInfrastructureInteraction(value, filterOptions)

  const taxonomyGroups = groupFilterKeysByCategory(filterOptions)

  return (
    <div className={className}>
      <p className="text-xs text-gray-600 mb-2">
        Each selected interaction is validated on your chosen <strong>platform</strong> across your
        chosen <strong>depth</strong> (pages). Select only the interaction types you want diagnosed.
      </p>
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
              onClick={() => {
                onShowInfrastructureIssuesChange?.(false)
                onChange([])
              }}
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
                  const supported = isKeySupported(option.key)
                  const notes = capabilityByKey.get(option.key)?.notes
                  const disabledTitle = supported
                    ? undefined
                    : notes ||
                      `Not supported on ${capabilities?.audit_type ?? auditType ?? "this platform"}`
                  return (
                    <Button
                      key={option.key}
                      type="button"
                      size="sm"
                      variant={selected ? "default" : "outline"}
                      disabled={!supported}
                      title={disabledTitle}
                      className={
                        selected
                          ? "h-8 bg-primary text-white"
                          : supported
                            ? "h-8 border-gray-300 bg-white text-gray-800"
                            : "h-8 border-gray-200 bg-gray-50 text-gray-400 cursor-not-allowed"
                      }
                      onClick={() => supported && toggleInteraction(option.key)}
                    >
                      {option.label}
                    </Button>
                  )
                })}
              </div>
              {groupIncludesInfrastructureInteraction(group.interactions) &&
              infrastructureSelected &&
              onShowInfrastructureIssuesChange ? (
                <label className="mt-2 flex items-start gap-2 rounded-md border border-gray-200 bg-gray-50 p-2.5 text-xs text-gray-700">
                  <Checkbox
                    id="show-page-load-infrastructure"
                    className="mt-0.5"
                    checked={showInfrastructureIssues}
                    onCheckedChange={(checked) =>
                      onShowInfrastructureIssuesChange(checked === true)
                    }
                  />
                  <span>
                    <span className="font-medium text-gray-900">
                      Show infrastructure / Page Load issues in results
                    </span>
                    <span className="mt-0.5 block text-gray-600">
                      Runs platform checks (tag presence, library, RSID, page-view beacons, etc.) on
                      each page at the selected depth. Uncheck to run Page Load checks but hide those
                      rows in results.
                    </span>
                  </span>
                </label>
              ) : null}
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
