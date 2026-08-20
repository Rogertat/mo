"use client"

import { useEffect, useMemo, useState } from "react"
import { AlertCircle, ChevronLeft, ChevronRight, Minus, Search, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { cn } from "@/lib/utils"
import { interactionCategoryIcon } from "@/lib/interaction-category-icon"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import type { AuditInteractionFilterKeySpec } from "@/lib/audit-interaction-filter-config"
import {
  groupFilterKeysByCategory,
  getFilterKeyLabelSync,
  type InteractionTaxonomyGroup,
} from "@/lib/audit-interaction-filter-taxonomy"
import {
  fetchDiagnosisCapabilities,
  type DiagnosisCapabilitiesResponse,
} from "@/lib/diagnosis-capabilities"

type AuditWizardInteractionPickerProps = {
  readonly value: string[]
  readonly onChange: (scope: string[]) => void
  readonly auditType?: string
  readonly className?: string
  /**
   * When set, only these interaction keys are offered (tier / default catalog).
   */
  readonly allowedKeys?: readonly string[]
  /**
   * `default` — scrollable category list + detail pane.
   * `split` — one category at a time with left/right navigation (no nested scroll box).
   */
  readonly layout?: "default" | "split"
  readonly hideHeading?: boolean
}

function getCategorySelectionState(
  group: InteractionTaxonomyGroup,
  selected: Set<string>
): "none" | "partial" | "all" {
  const keys = group.interactions.map((item) => item.key)
  const selectedCount = keys.filter((key) => selected.has(key)).length
  if (selectedCount === 0) return "none"
  if (selectedCount === keys.length) return "all"
  return "partial"
}

function formatCategoryCount(state: "none" | "partial" | "all", selected: number, total: number) {
  if (state === "all") return `${total}`
  if (state === "partial") return `${selected}/${total}`
  return `${total}`
}

export function AuditWizardInteractionPicker({
  value,
  onChange,
  auditType,
  className,
  allowedKeys,
  layout = "default",
  hideHeading = false,
}: AuditWizardInteractionPickerProps) {
  const normalizeScopeKeys = (scope: string[]): string[] => {
    const mapped = scope.map((key) => {
      if (key === "category_selection") return "filters"
      if (key === "modal_interaction" || key === "alert_popup") return "popup"
      return key
    })
    return [...new Set(mapped)]
  }

  const [filterOptions, setFilterOptions] = useState<AuditInteractionFilterKeySpec[]>([])
  const [capabilities, setCapabilities] = useState<DiagnosisCapabilitiesResponse | null>(null)
  const [filtersLoading, setFiltersLoading] = useState(false)
  const [searchQuery, setSearchQuery] = useState("")
  const [activeCategoryKey, setActiveCategoryKey] = useState<string | null>(null)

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
    const map = new Map<string, { supported: boolean; notes?: string }>()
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

  const supportedFilterOptions = useMemo(() => {
    // undefined/null = no catalog restriction (legacy callers).
    // [] = explicitly empty catalog (e.g. tier with no Settings entries).
    const restrictToCatalog = allowedKeys != null
    const allowed = restrictToCatalog
      ? new Set(allowedKeys.map((key) => key.trim().toLowerCase()).filter(Boolean))
      : null
    return filterOptions.filter((item) => {
      if (!isKeySupported(item.key)) return false
      if (!restrictToCatalog) return true
      return allowed!.has(item.key.trim().toLowerCase())
    })
  }, [filterOptions, capabilityByKey, allowedKeys])

  useEffect(() => {
    if (allowedKeys == null && !capabilities) return
    const restrictToCatalog = allowedKeys != null
    const allowed = restrictToCatalog
      ? new Set(allowedKeys.map((key) => key.trim().toLowerCase()).filter(Boolean))
      : null
    const filtered = value.filter((key) => {
      if (!isKeySupported(key)) return false
      if (!restrictToCatalog) return true
      return allowed!.has(key.trim().toLowerCase())
    })
    if (filtered.length !== value.length) {
      onChange(filtered)
    }
  }, [capabilities, capabilityByKey, allowedKeys])

  const taxonomyGroups = useMemo(
    () => groupFilterKeysByCategory(supportedFilterOptions),
    [supportedFilterOptions]
  )

  const normalizedSearch = searchQuery.trim().toLowerCase()

  const filteredGroups = useMemo(() => {
    if (!normalizedSearch) return taxonomyGroups
    return taxonomyGroups
      .map((group) => ({
        ...group,
        interactions: group.interactions.filter((item) =>
          item.label.toLowerCase().includes(normalizedSearch)
        ),
      }))
      .filter((group) => group.interactions.length > 0)
  }, [taxonomyGroups, normalizedSearch])

  useEffect(() => {
    if (filteredGroups.length === 0) {
      setActiveCategoryKey(null)
      return
    }
    if (!activeCategoryKey || !filteredGroups.some((g) => g.categoryKey === activeCategoryKey)) {
      setActiveCategoryKey(filteredGroups[0].categoryKey)
    }
  }, [filteredGroups, activeCategoryKey])

  const selectedSet = useMemo(() => new Set(value), [value])
  const activeGroup =
    filteredGroups.find((group) => group.categoryKey === activeCategoryKey) ?? filteredGroups[0]

  const applyScope = (nextScope: string[]) => {
    onChange(normalizeScopeKeys(nextScope))
  }

  const toggleInteraction = (key: string) => {
    if (!isKeySupported(key)) return
    applyScope(value.includes(key) ? value.filter((item) => item !== key) : [...value, key])
  }

  const toggleCategory = (group: InteractionTaxonomyGroup) => {
    const keys = group.interactions
      .map((item) => item.key)
      .filter((key) => isKeySupported(key))
    if (keys.length === 0) return
    const state = getCategorySelectionState(
      { ...group, interactions: group.interactions.filter((item) => isKeySupported(item.key)) },
      selectedSet
    )
    if (state === "all") {
      applyScope(value.filter((key) => !keys.includes(key)))
      return
    }
    applyScope([...new Set([...value, ...keys])])
  }

  const toggleSelectAll = () => {
    const allKeys = supportedFilterOptions.map((item) => item.key)
    const allSupportedSelected =
      allKeys.length > 0 && allKeys.every((key) => selectedSet.has(key))
    if (allSupportedSelected) {
      onChange([])
      return
    }
    applyScope(allKeys)
  }

  const allSelected =
    supportedFilterOptions.length > 0 &&
    supportedFilterOptions.every((item) => selectedSet.has(item.key))
  const someSelected = value.length > 0 && !allSelected

  const activeCategoryIndex = Math.max(
    0,
    filteredGroups.findIndex((g) => g.categoryKey === activeGroup?.categoryKey)
  )
  const canGoPrevCategory = activeCategoryIndex > 0
  const canGoNextCategory = activeCategoryIndex < filteredGroups.length - 1

  const goPrevCategory = () => {
    if (!canGoPrevCategory) return
    const prev = filteredGroups[activeCategoryIndex - 1]
    if (prev) setActiveCategoryKey(prev.categoryKey)
  }

  const goNextCategory = () => {
    if (!canGoNextCategory) return
    const next = filteredGroups[activeCategoryIndex + 1]
    if (next) setActiveCategoryKey(next.categoryKey)
  }

  if (filtersLoading) {
    return <p className="text-sm text-[#6B7280]">Loading interaction types…</p>
  }

  if (
    allowedKeys != null &&
    allowedKeys.length === 0 &&
    supportedFilterOptions.length === 0 &&
    !normalizedSearch
  ) {
    return (
      <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
        No interactions are configured for this tier in Settings → Interaction Management.
      </p>
    )
  }

  if (
    allowedKeys != null &&
    allowedKeys.length > 0 &&
    supportedFilterOptions.length === 0 &&
    !normalizedSearch
  ) {
    return (
      <p className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
        This tier has {allowedKeys.length} interaction(s) in Settings, but none are available
        for the selected platform.
      </p>
    )
  }

  const renderInteractionGrid = (group: InteractionTaxonomyGroup | null | undefined) => {
    if (!group) {
      return <p className="text-sm text-[#6B7280]">No interactions match your search.</p>
    }
    return (
      <>
        <div className="mb-3 flex items-center gap-2">
          <h4 className="text-sm font-semibold text-[#202124]">{group.categoryLabel}</h4>
          <span className="rounded-md bg-[#E9F8EF] px-1.5 py-0.5 text-xs font-semibold text-[#198754]">
            {group.interactions.filter((item) => isKeySupported(item.key)).length}
          </span>
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {group.interactions.map((option) => {
            const selected = selectedSet.has(option.key)
            const supported = isKeySupported(option.key)
            const notes = capabilityByKey.get(option.key)?.notes
            const disabledTitle = supported
              ? undefined
              : notes ||
                `Not supported on ${capabilities?.audit_type ?? auditType ?? "this platform"}`
            return (
              <label
                key={option.key}
                title={disabledTitle}
                className={cn(
                  "flex items-center gap-2.5 rounded-md border px-3 py-2.5 transition-all",
                  supported ? "cursor-pointer" : "cursor-not-allowed opacity-60",
                  (() => {
                    if (selected) {
                      return "border-[#198754] bg-[#F7FBF9]"
                    }
                    if (supported) {
                      return "border-[#E5E7EB] bg-white hover:border-[#198754]/40"
                    }
                    return "border-[#E5E7EB] bg-[#F9FAFB]"
                  })()
                )}
              >
                <Checkbox
                  checked={selected}
                  disabled={!supported}
                  onCheckedChange={() => toggleInteraction(option.key)}
                  className="border-gray-300 data-[state=checked]:border-[#198754] data-[state=checked]:bg-[#198754]"
                />
                <span className="text-sm font-medium text-[#202124]">{option.label}</span>
              </label>
            )
          })}
        </div>
      </>
    )
  }

  return (
    <div className={cn("space-y-4 text-left", className)}>
      {!hideHeading ? (
        <div>
          <h3 className="text-lg font-bold tracking-tight text-[#202124] sm:text-xl">
            Choose interactions to validate
          </h3>
          <p className="mt-1 text-sm text-[#6B7280]">
            Select the user interactions you want included in this audit.
          </p>
        </div>
      ) : (
        <p className="text-sm text-[#6B7280]">
          Select the user interactions you want included in this audit.
        </p>
      )}

      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9CA3AF]" />
        <Input
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Search interaction"
          className="h-10 rounded-md border-[#E5E7EB] pl-9 text-sm"
        />
      </div>

      <div className="flex items-center justify-between rounded-md border border-[#E5E7EB] bg-[#F9FAFB] px-4 py-2.5">
        <label className="flex cursor-pointer items-center gap-2.5">
          <Checkbox
            checked={(() => {
              if (allSelected) return true
              if (someSelected) return "indeterminate"
              return false
            })()}
            onCheckedChange={toggleSelectAll}
            className="border-gray-300 data-[state=checked]:border-[#198754] data-[state=checked]:bg-[#198754]"
          />
          <span className="text-sm font-medium text-[#202124]">Select all interactions</span>
        </label>
        <span className="text-sm font-semibold text-[#9A6B3A]">
          {value.length} / {supportedFilterOptions.length}
        </span>
      </div>

      {layout === "split" ? (
        <div className="space-y-4 rounded-md border border-[#E5E7EB] bg-white p-4">
          <div className="flex items-center justify-between gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={goPrevCategory}
              disabled={!canGoPrevCategory}
              className="rounded-md"
            >
              <ChevronLeft className="mr-1 h-4 w-4" />
              Previous
            </Button>
            <p className="text-center text-xs text-[#6B7280]">
              Category {filteredGroups.length ? activeCategoryIndex + 1 : 0} of{" "}
              {filteredGroups.length}
            </p>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={goNextCategory}
              disabled={!canGoNextCategory}
              className="rounded-md"
            >
              Next
              <ChevronRight className="ml-1 h-4 w-4" />
            </Button>
          </div>
          {activeGroup ? (
            <div className="flex items-center justify-between gap-2 rounded-md border border-[#E5E7EB] bg-[#F9FAFB] px-3 py-2">
              <span className="text-sm font-medium text-[#202124]">{activeGroup.categoryLabel}</span>
              <label className="flex cursor-pointer items-center gap-2">
                <Checkbox
                  checked={(() => {
                    const supported = activeGroup.interactions.filter((item) =>
                      isKeySupported(item.key)
                    )
                    const state = getCategorySelectionState(
                      { ...activeGroup, interactions: supported },
                      selectedSet
                    )
                    if (state === "all") return true
                    if (state === "partial") return "indeterminate"
                    return false
                  })()}
                  onCheckedChange={() => toggleCategory(activeGroup)}
                  className="border-gray-300 data-[state=checked]:border-[#198754] data-[state=checked]:bg-[#198754]"
                />
                <span className="text-xs text-[#6B7280]">Select category</span>
              </label>
            </div>
          ) : null}
          {renderInteractionGrid(activeGroup)}
        </div>
      ) : (
        <div className="overflow-hidden rounded-md border border-[#E5E7EB]">
          <div className="flex min-h-[320px] max-h-[360px]">
            <div className="w-[240px] flex-shrink-0 overflow-y-auto border-r border-[#E5E7EB] bg-white">
              {filteredGroups.map((group) => {
                const supportedInteractions = group.interactions.filter((item) =>
                  isKeySupported(item.key)
                )
                const state = getCategorySelectionState(
                  { ...group, interactions: supportedInteractions },
                  selectedSet
                )
                const selectedInGroup = supportedInteractions.filter((item) =>
                  selectedSet.has(item.key)
                ).length
                const isActive = activeGroup?.categoryKey === group.categoryKey
                const CategoryIcon = interactionCategoryIcon(
                  group.categoryKey,
                  group.categoryLabel
                )

                return (
                  <button
                    key={group.categoryKey}
                    type="button"
                    onClick={() => setActiveCategoryKey(group.categoryKey)}
                    className={cn(
                      "flex w-full items-center gap-2.5 border-b border-[#F3F4F6] px-3 py-3 text-left transition-colors",
                      isActive ? "bg-[#E9F8EF]" : "hover:bg-[#F9FAFB]"
                    )}
                  >
                    <span
                      className="flex-shrink-0"
                      onClick={(e) => {
                        e.stopPropagation()
                        toggleCategory(group)
                      }}
                      onKeyDown={(e) => e.stopPropagation()}
                      role="presentation"
                    >
                      {state === "partial" ? (
                        <span className="flex h-4 w-4 items-center justify-center rounded-md border-2 border-[#198754] bg-[#198754] text-white">
                          <Minus className="h-3 w-3" strokeWidth={3} />
                        </span>
                      ) : (
                        <Checkbox
                          checked={state === "all"}
                          onCheckedChange={() => toggleCategory(group)}
                          className="border-gray-300 data-[state=checked]:border-[#198754] data-[state=checked]:bg-[#198754]"
                          onClick={(e) => e.stopPropagation()}
                        />
                      )}
                    </span>
                    <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[#ECFDF5] text-[#198754]">
                      <CategoryIcon className="h-3.5 w-3.5" strokeWidth={1.75} />
                    </span>
                    <span
                      className={cn(
                        "min-w-0 flex-1 text-sm font-medium leading-tight",
                        isActive ? "text-[#202124]" : "text-[#374151]"
                      )}
                    >
                      {group.categoryLabel}
                    </span>
                    <span
                      className={cn(
                        "flex-shrink-0 text-xs font-semibold",
                        state === "all" ? "text-[#198754]" : "text-[#9CA3AF]"
                      )}
                    >
                      {formatCategoryCount(
                        state,
                        selectedInGroup,
                        supportedInteractions.length
                      )}
                    </span>
                  </button>
                )
              })}
            </div>

            <div className="min-w-0 flex-1 overflow-y-auto bg-white p-4">
              {renderInteractionGrid(activeGroup)}
            </div>
          </div>
        </div>
      )}

      {value.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {value.map((key) => (
            <span
              key={key}
              className="inline-flex items-center gap-1.5 rounded-md bg-[#E9F8EF] px-2.5 py-1 text-xs font-medium text-[#198754]"
            >
              {getFilterKeyLabelSync(key)}
              <button
                type="button"
                onClick={() => toggleInteraction(key)}
                className="rounded-md text-[#198754]/70 transition-colors hover:text-[#198754]"
                aria-label={`Remove ${getFilterKeyLabelSync(key)}`}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      ) : (
        <div className="flex items-center gap-2 rounded-md border border-[#FDE68A] bg-[#FFFBEB] px-3.5 py-2.5 text-sm text-[#92400E]">
          <AlertCircle className="h-4 w-4 shrink-0 text-[#D97706]" />
          Select at least one interaction type to continue.
        </div>
      )}
    </div>
  )
}
