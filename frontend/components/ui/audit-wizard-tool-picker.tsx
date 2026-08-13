"use client"

import { Check } from "lucide-react"
import { cn } from "@/lib/utils"
import {
  AUDITABLE_WIZARD_TOOLS,
  GTM_GA4_WIZARD_TOOL_ID,
  normalizeWizardToolIds,
  type AuditWizardToolDefinition,
  type AuditWizardToolId,
} from "@/lib/audit-wizard-tools"

const MAX_TOOL_SELECTIONS = 3

type AuditWizardToolPickerProps = {
  readonly selectedToolIds: AuditWizardToolId[]
  readonly detectedToolIds: Set<AuditWizardToolId>
  readonly onChange: (toolIds: AuditWizardToolId[]) => void
  readonly maxSelections?: number
  readonly tools?: AuditWizardToolDefinition[]
}

export function AuditWizardToolPicker({
  selectedToolIds,
  detectedToolIds,
  onChange,
  maxSelections = MAX_TOOL_SELECTIONS,
  tools = AUDITABLE_WIZARD_TOOLS,
}: AuditWizardToolPickerProps) {
  const visibleTools = tools.filter((tool) => detectedToolIds.has(tool.id))
  const selectionLimit = Math.min(maxSelections, Math.max(visibleTools.length, 1))

  const normalizedSelectedToolIds = normalizeWizardToolIds(selectedToolIds)
  const selectedCount = normalizedSelectedToolIds.length
  const allSelected = selectedCount > 0 && selectedCount >= selectionLimit

  const toggleTool = (toolId: AuditWizardToolId) => {
    const tool = visibleTools.find((t) => t.id === toolId)
    if (!tool) return

    if (normalizedSelectedToolIds.includes(toolId)) {
      onChange(normalizedSelectedToolIds.filter((id) => id !== toolId))
      return
    }
    if (normalizedSelectedToolIds.length >= selectionLimit) return
    onChange(normalizeWizardToolIds([...normalizedSelectedToolIds, toolId]))
  }

  return (
    <div className="space-y-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 text-left">
          <h3 className="text-lg font-bold tracking-tight text-[#202124] sm:text-xl">
            Choose what to audit
          </h3>
          <p className="mt-1 text-sm text-[#6B7280]">
            Select the analytics platforms you want to audit.
          </p>
        </div>
        <span
          className={cn(
            "inline-flex shrink-0 items-center gap-1.5 rounded-md px-3 py-1 text-xs font-semibold",
            allSelected
              ? "bg-[#E9F8EF] text-[#198754]"
              : "bg-[#F3F4F6] text-[#6B7280]"
          )}
        >
          {selectedCount}/{selectionLimit} selected
          {allSelected ? (
            <span className="inline-flex h-4 w-4 items-center justify-center rounded-md bg-[#198754] text-white">
              <Check className="h-2.5 w-2.5" strokeWidth={3} />
            </span>
          ) : null}
        </span>
      </div>

      {visibleTools.length === 0 ? (
        <p className="rounded-md border border-dashed border-gray-200 bg-gray-50 px-4 py-6 text-center text-sm text-gray-500">
          No auditable tools were detected for this site.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {visibleTools.map((tool) => {
            const isSelected = normalizedSelectedToolIds.includes(tool.id)
            const atMax =
              normalizedSelectedToolIds.length >= selectionLimit && !isSelected

            return (
              <button
                key={tool.id}
                type="button"
                disabled={atMax}
                onClick={() => toggleTool(tool.id)}
                aria-pressed={isSelected}
                className={cn(
                  "flex w-full flex-col overflow-hidden rounded-md border bg-white text-left transition-all",
                  !atMax && "cursor-pointer hover:border-[#198754]/50 hover:shadow-sm",
                  isSelected && "border-[#198754]/45 shadow-sm",
                  !isSelected && "border-[#E5E7EB]",
                  atMax && "cursor-not-allowed opacity-60"
                )}
              >
                <div className="flex flex-1 flex-col gap-3 px-4 pb-4 pt-4">
                  {tool.id === GTM_GA4_WIZARD_TOOL_ID ? (
                    <div className="flex items-center gap-1.5">
                      <div className="flex h-8 w-8 items-center justify-center rounded-md bg-[#4285F4] text-[10px] font-bold text-white">
                        GTM
                      </div>
                      <div className="flex h-8 w-8 items-center justify-center rounded-md bg-[#E37400] text-[10px] font-bold text-white">
                        GA4
                      </div>
                    </div>
                  ) : (
                    <div
                      className={cn(
                        "flex h-8 w-8 items-center justify-center rounded-md text-[10px] font-bold",
                        tool.iconClassName
                      )}
                    >
                      {tool.iconLabel}
                    </div>
                  )}

                  <div className="min-w-0 space-y-1">
                    <p className="text-sm font-semibold text-[#202124]">{tool.name}</p>
                    <p className="text-xs leading-relaxed text-[#6B7280]">
                      {tool.description}
                    </p>
                  </div>
                </div>

                <div
                  className={cn(
                    "flex items-center justify-end border-t px-3 py-2.5",
                    isSelected
                      ? "border-[#D1F0DF] bg-[#E9F8EF]"
                      : "border-[#F3F4F6] bg-[#FAFAFA]"
                  )}
                >
                  <span
                    className={cn(
                      "inline-flex h-5 w-5 items-center justify-center rounded-md border transition-colors",
                      isSelected
                        ? "border-[#198754] bg-[#198754] text-white"
                        : "border-[#D1D5DB] bg-white text-transparent"
                    )}
                  >
                    <Check className="h-3 w-3" strokeWidth={3} />
                  </span>
                </div>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
