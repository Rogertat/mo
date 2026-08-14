"use client"

import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { cn } from "@/lib/utils"
import type { AuditType } from "@/lib/audit-api"
import { AUDIT_PLATFORM_LABELS } from "@/lib/audit-multi-platform"

const PLATFORM_ORDER: AuditType[] = ["adobe_launch", "gtm", "aep_websdk"]

type AuditPlatformPickerProps = {
  readonly value: AuditType[]
  readonly onChange: (types: AuditType[]) => void
  readonly allowedTypes?: AuditType[]
  readonly label?: string
  readonly description?: string
}

export function AuditPlatformPicker({
  value,
  onChange,
  allowedTypes = PLATFORM_ORDER,
  label = "Platforms to audit",
  description = "Select one or more analytics platforms to run in parallel.",
}: AuditPlatformPickerProps) {
  const visibleTypes = PLATFORM_ORDER.filter((type) => allowedTypes.includes(type))
  const selected = new Set(value)

  const toggle = (type: AuditType) => {
    if (selected.has(type)) {
      const next = value.filter((item) => item !== type)
      onChange(next.length > 0 ? next : [type])
      return
    }
    onChange([...value, type])
  }

  return (
    <div className="space-y-2">
      <div>
        <Label className="text-xs text-muted-foreground">{label}</Label>
        {description ? (
          <p className="mt-0.5 text-[11px] text-muted-foreground">{description}</p>
        ) : null}
      </div>
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        {visibleTypes.map((type) => {
          const isSelected = selected.has(type)
          return (
            <button
              key={type}
              type="button"
              onClick={() => toggle(type)}
              className={cn(
                "flex items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm transition-colors",
                isSelected
                  ? "border-[#249E5E] bg-[#F7FBF9] ring-1 ring-[#249E5E]/20"
                  : "border-gray-200 bg-white hover:border-[#249E5E]/40"
              )}
            >
              <Checkbox
                checked={isSelected}
                onCheckedChange={() => toggle(type)}
                onClick={(event) => event.stopPropagation()}
                className={cn(
                  "h-4 w-4",
                  isSelected && "border-[#249E5E] bg-[#249E5E] text-white"
                )}
              />
              <span className="font-medium text-gray-900">{AUDIT_PLATFORM_LABELS[type]}</span>
            </button>
          )
        })}
      </div>
    </div>
  )
}
