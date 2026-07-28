"use client"

import { Check } from "lucide-react"
import { cn } from "@/lib/utils"

const STEPS = ["Tool", "Scan", "Interactions"] as const

export type AuditConfigWizardPhase = 1 | 2 | 3

type AuditConfigWizardStepperProps = {
  readonly activePhase: AuditConfigWizardPhase
  readonly className?: string
}

export function AuditConfigWizardStepper({
  activePhase,
  className,
}: AuditConfigWizardStepperProps) {
  return (
    <div className={cn("flex items-center justify-center gap-0", className)}>
      {STEPS.map((label, index) => {
        const stepNumber = (index + 1) as AuditConfigWizardPhase
        const isComplete = stepNumber < activePhase
        const isActive = stepNumber === activePhase

        return (
          <div key={label} className="flex items-center">
            <div className="flex items-center gap-2">
              <div
                className={cn(
                  "flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold transition-colors",
                  isComplete && "bg-[#249E5E] text-white",
                  isActive && "bg-[#1B7A49] text-white",
                  !isComplete && !isActive && "bg-gray-200 text-gray-500"
                )}
              >
                {isComplete ? <Check className="h-3.5 w-3.5" strokeWidth={3} /> : stepNumber}
              </div>
              <span
                className={cn(
                  "text-sm font-medium whitespace-nowrap",
                  isActive || isComplete ? "text-gray-900" : "text-gray-400"
                )}
              >
                {label}
              </span>
            </div>
            {index < STEPS.length - 1 ? (
              <div
                className={cn(
                  "mx-3 h-px w-10 sm:w-14",
                  stepNumber < activePhase ? "bg-[#249E5E]" : "bg-gray-200"
                )}
              />
            ) : null}
          </div>
        )
      })}
    </div>
  )
}
