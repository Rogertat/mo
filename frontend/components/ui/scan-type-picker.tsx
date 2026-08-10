"use client"

import { Clock } from "lucide-react"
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
    <div className="space-y-3">
      {!hideHeading ? (
        <div>
          <h3 className="text-sm font-semibold text-gray-900">
            Which scan do you need?
            {required ? <span className="text-red-500"> *</span> : null}
          </h3>
          <p className="mt-0.5 text-xs text-gray-500">
            Choose by evidence depth — Tag Scan is fastest; Deep Scan is most complete.
          </p>
        </div>
      ) : (
        <p className="text-xs text-gray-500">
          Choose by evidence depth — Tag Scan is fastest; Deep Scan is most complete.
        </p>
      )}

      <RadioGroup
        value={value}
        onValueChange={(next) => onChange(next as ScanType)}
        className="space-y-1.5"
      >
        {SCAN_TYPE_OPTIONS.map((option) => (
          <label
            key={option.value}
            htmlFor={`scan-type-${option.value}`}
            className={cn(
              "flex cursor-pointer items-center gap-2.5 rounded-lg border px-2.5 py-2.5 transition-all",
              value === option.value
                ? "border-[#249E5E] bg-[#F7FBF9] ring-1 ring-[#249E5E]/20"
                : "border-gray-200 bg-white hover:border-gray-300"
            )}
          >
            <RadioGroupItem
              value={option.value}
              id={`scan-type-${option.value}`}
              className="h-3.5 w-3.5 border-gray-300 text-[#249E5E]"
            />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline gap-x-1.5">
                <span className="text-xs font-semibold text-gray-900">{option.title}</span>
              </div>
              <p className="mt-0.5 text-[11px] leading-snug text-gray-500">
                {option.description}
              </p>
              <p className="mt-1 text-[10px] font-medium text-[#1B7A49]">
                {option.evidenceHint}
              </p>
            </div>
            <span className="inline-flex flex-shrink-0 items-center gap-0.5 rounded-full bg-[#E8F5EE] px-2 py-0.5 text-[10px] font-medium text-[#1B7A49]">
              <Clock className="h-2.5 w-2.5" />
              {option.duration}
            </span>
          </label>
        ))}
      </RadioGroup>
    </div>
  )
}
