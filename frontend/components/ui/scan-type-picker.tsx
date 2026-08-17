"use client"

import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { cn } from "@/lib/utils"
import {
  SCAN_TYPE_OPTIONS,
  type ScanType,
} from "@/lib/scan-types"

type ScanTypePickerProps = {
  readonly value: ScanType
  readonly onChange: (value: ScanType) => void
  readonly required?: boolean
  readonly hideHeading?: boolean
}

export function ScanTypePicker({
  value,
  onChange,
  required = false,
  hideHeading = false,
}: ScanTypePickerProps) {
  return (
    <div className="space-y-4">
      {!hideHeading ? (
        <div className="text-left">
          <h3 className="text-lg font-bold tracking-tight text-[#202124] sm:text-xl">
            Which scan do you need?
            {required ? <span className="text-red-500"> *</span> : null}
          </h3>
          <p className="mt-1 text-sm text-[#6B7280]">
            Choose by evidence depth — Tag Scan is fastest; Deep Scan is most complete.
          </p>
        </div>
      ) : (
        <p className="text-left text-sm text-[#6B7280]">
          Choose by evidence depth — Tag Scan is fastest; Deep Scan is most complete.
        </p>
      )}

      <RadioGroup
        value={value}
        onValueChange={(next) => onChange(next as ScanType)}
        className="grid grid-cols-1 gap-3 sm:grid-cols-3"
      >
        {SCAN_TYPE_OPTIONS.map((option) => {
          const isSelected = value === option.value
          return (
            <label
              key={option.value}
              htmlFor={`scan-type-${option.value}`}
              className={cn(
                "relative flex h-full cursor-pointer flex-col rounded-md border bg-white p-4 transition-all",
                isSelected
                  ? "border-[#198754] shadow-sm ring-1 ring-[#198754]/20"
                  : "border-[#E5E7EB] hover:border-[#198754]/40"
              )}
            >
              <div className="mb-3 flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <RadioGroupItem
                    value={option.value}
                    id={`scan-type-${option.value}`}
                    className="mt-0.5 h-4 w-4 border-gray-300 text-[#198754]"
                  />
                  <span className="pt-0.5 text-sm font-semibold text-[#202124]">{option.title}</span>
                </div>
                <span className="inline-flex shrink-0 rounded-md bg-[#E9F8EF] px-2.5 py-0.5 text-[11px] font-semibold text-[#198754]">
                  {option.duration}
                </span>
              </div>

              <div className="flex min-h-0 flex-1 flex-col gap-2 text-left">
                <p className="text-xs leading-relaxed text-[#6B7280]">{option.description}</p>
                <p className="text-xs leading-relaxed text-[#4B5563]">{option.learnHint}</p>
                <p className="mt-auto pt-2 text-xs font-medium leading-snug text-[#198754]">
                  {option.nextHint}
                </p>
              </div>
            </label>
          )
        })}
      </RadioGroup>
    </div>
  )
}
