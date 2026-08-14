"use client"

import { Clock, Upload } from "lucide-react"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { cn } from "@/lib/utils"

export type AuditDepthOption = {
  value: string
  title: string
  pageLabel: string
  description: string
  duration: string
  isManual?: boolean
}

const DEFAULT_DEPTH_OPTIONS: AuditDepthOption[] = [
  {
    value: "single",
    title: "Single Page Audit",
    pageLabel: "1 page",
    description: "Analyze only the current page",
    duration: "30 sec – 1 min",
  },
  {
    value: "10",
    title: "Quick Audit",
    pageLabel: "10 pages",
    description: "Fast scan of main pages",
    duration: "5 – 10 mins",
  },
  {
    value: "25",
    title: "Focused Audit",
    pageLabel: "25 pages",
    description: "Balanced scan across important sections",
    duration: "15 – 20 mins",
  },
  {
    value: "50",
    title: "Standard Audit",
    pageLabel: "50 pages",
    description: "Comprehensive analysis of key sections",
    duration: "30 – 40 mins",
  },
  {
    value: "100",
    title: "Deep Audit",
    pageLabel: "100 pages",
    description: "Complete site-wide analysis",
    duration: "~60 mins",
  },
  {
    value: "all",
    title: "Full Audit",
    pageLabel: "All pages",
    description: "Exhaustive audit of the entire website",
    duration: "1 hr+ (depends on site)",
  },
  {
    value: "manual_entry",
    title: "Manual URL entry",
    pageLabel: "Custom list",
    description: "Upload Excel/CSV or paste URLs",
    duration: "Varies",
    isManual: true,
  },
]

type AuditWizardDepthPickerProps = {
  readonly value: string
  readonly onChange: (value: string) => void
  readonly canChooseExtendedDepth?: boolean
  readonly options?: AuditDepthOption[]
}

export function AuditWizardDepthPicker({
  value,
  onChange,
  canChooseExtendedDepth = false,
  options = DEFAULT_DEPTH_OPTIONS,
}: AuditWizardDepthPickerProps) {
  const visibleOptions = options.filter((opt) => {
    if (["50", "100", "all"].includes(opt.value)) return canChooseExtendedDepth
    return true
  })

  return (
    <div className="space-y-3">
      <div>
        <h3 className="text-sm font-semibold text-gray-900">How deep should the audit go?</h3>
        <p className="mt-0.5 text-xs text-gray-500">
          More pages means a more complete picture — and a longer run.
        </p>
      </div>

      <RadioGroup value={value} onValueChange={onChange} className="space-y-1.5">
        {visibleOptions.map((option) => (
          <label
            key={option.value}
            htmlFor={`audit-depth-${option.value}`}
            className={cn(
              "flex cursor-pointer items-center gap-2.5 rounded-lg border px-2.5 py-2 transition-all",
              value === option.value
                ? "border-[#249E5E] bg-[#F7FBF9] ring-1 ring-[#249E5E]/20"
                : "border-gray-200 bg-white hover:border-gray-300"
            )}
          >
            <RadioGroupItem
              value={option.value}
              id={`audit-depth-${option.value}`}
              className="h-3.5 w-3.5 border-gray-300 text-[#249E5E]"
            />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline gap-x-1">
                <span className="text-xs font-semibold text-gray-900">{option.title}</span>
                <span className="text-[11px] text-gray-400">· {option.pageLabel}</span>
              </div>
              <p className="text-[11px] leading-snug text-gray-500">{option.description}</p>
            </div>
            <span className="inline-flex flex-shrink-0 items-center gap-0.5 rounded-full bg-[#E8F5EE] px-2 py-0.5 text-[10px] font-medium text-[#1B7A49]">
              {option.isManual ? (
                <Upload className="h-2.5 w-2.5" />
              ) : (
                <Clock className="h-2.5 w-2.5" />
              )}
              {option.duration}
            </span>
          </label>
        ))}
      </RadioGroup>
    </div>
  )
}
