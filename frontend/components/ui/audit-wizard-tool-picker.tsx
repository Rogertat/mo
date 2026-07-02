"use client"

import { Checkbox } from "@/components/ui/checkbox"
import { cn } from "@/lib/utils"
import {
  AUDIT_WIZARD_TOOL_CATALOG,
  GTM_GA4_WIZARD_TOOL_ID,
  normalizeWizardToolIds,
  type AuditWizardToolDefinition,
  type AuditWizardToolId,
} from "@/lib/audit-wizard-tools"

const MAX_TOOL_SELECTIONS = 2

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
  // AEP Web SDK is included so a site running both Adobe Analytics and AEP shows BOTH cards.
  // The card still only renders when detectedToolIds includes it AND it has an auditType, so
  // tools without an auditType (tealium/segment/meta_pixel) stay hidden.
  tools = AUDIT_WIZARD_TOOL_CATALOG,
}: AuditWizardToolPickerProps) {
  const visibleTools = tools.filter(
    (tool) => detectedToolIds.has(tool.id) && tool.auditType
  )

  const normalizedSelectedToolIds = normalizeWizardToolIds(selectedToolIds)

  const toggleTool = (toolId: AuditWizardToolId) => {
    const tool = visibleTools.find((t) => t.id === toolId)
    if (!tool) return

    if (normalizedSelectedToolIds.includes(toolId)) {
      onChange(normalizedSelectedToolIds.filter((id) => id !== toolId))
      return
    }
    if (normalizedSelectedToolIds.length >= maxSelections) return
    onChange(normalizeWizardToolIds([...normalizedSelectedToolIds, toolId]))
  }

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-gray-900">Choose what to audit</h3>
          <p className="mt-0.5 text-xs text-gray-500">
            Pick one or two of the tools TM detected.
          </p>
        </div>
        <span className="flex-shrink-0 rounded-full bg-[#F5E6D8] px-2 py-0.5 text-[11px] font-semibold text-[#9A6B3A]">
          {normalizedSelectedToolIds.length}/{maxSelections} selected
        </span>
      </div>

      {visibleTools.length === 0 ? (
        <p className="rounded-lg border border-dashed border-gray-200 bg-gray-50 px-3 py-4 text-center text-xs text-gray-500">
          No auditable tools were detected for this site.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          {visibleTools.map((tool) => {
            const isSelected = normalizedSelectedToolIds.includes(tool.id)
            const atMax = normalizedSelectedToolIds.length >= maxSelections && !isSelected

            return (
              <button
                key={tool.id}
                type="button"
                disabled={atMax}
                onClick={() => toggleTool(tool.id)}
                className={cn(
                  "relative flex w-full items-center gap-2.5 rounded-lg border px-2.5 py-2 text-left transition-all",
                  !atMax && "cursor-pointer hover:border-[#249E5E]/40 hover:shadow-sm",
                  isSelected && "border-[#249E5E] bg-[#F7FBF9] ring-1 ring-[#249E5E]/20",
                  !isSelected && "border-gray-200 bg-white",
                  atMax && "cursor-not-allowed opacity-60"
                )}
              >
                {tool.id === GTM_GA4_WIZARD_TOOL_ID ? (
                  <div className="flex h-7 flex-shrink-0 items-center gap-0.5">
                    <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#4285F4] text-[10px] font-bold text-white">
                      GTM
                    </div>
                    <div className="flex h-7 w-7 items-center justify-center rounded-md bg-[#E37400] text-[10px] font-bold text-white">
                      GA4
                    </div>
                  </div>
                ) : (
                  <div
                    className={cn(
                      "flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-md text-[10px] font-bold",
                      tool.iconClassName
                    )}
                  >
                    {tool.iconLabel}
                  </div>
                )}

                <div className="min-w-0 flex-1 pr-5">
                  <p className="truncate text-xs font-semibold text-gray-900">{tool.name}</p>
                  <p className="truncate text-[11px] text-gray-500">{tool.description}</p>
                </div>

                <Checkbox
                  checked={isSelected}
                  disabled={atMax && !isSelected}
                  className={cn(
                    "absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 rounded border-gray-300",
                    isSelected && "border-[#249E5E] bg-[#249E5E] text-white"
                  )}
                  onCheckedChange={() => toggleTool(tool.id)}
                  onClick={(e) => e.stopPropagation()}
                />
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
