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
    <div className={cn("flex items-start justify-end", className)}>
      {STEPS.map((label, index) => {
        const stepNumber = (index + 1) as AuditConfigWizardPhase
        const isComplete = stepNumber < activePhase
        const isActive = stepNumber === activePhase
        const isLast = index === STEPS.length - 1

        return (
          <div key={label} className="flex items-start">
            <div className="flex min-w-[4.5rem] flex-col items-center gap-1.5 sm:min-w-[5.75rem]">
              <div
                className={cn(
                  "flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold transition-colors",
                  isComplete && "bg-[#249E5E] text-white",
                  isActive && "bg-[#1B7A49] text-white",
                  !isComplete && !isActive && "bg-gray-200 text-gray-500"
                )}
              >
                {isComplete ? <Check className="h-3.5 w-3.5" strokeWidth={3} /> : stepNumber}
              </div>
              <span
                className={cn(
                  "whitespace-nowrap px-0.5 text-center text-xs font-medium leading-tight sm:text-sm",
                  isActive || isComplete ? "text-gray-900" : "text-gray-400"
                )}
              >
                {label}
              </span>
            </div>
            {!isLast ? (
              <div
                className={cn(
                  "mt-3.5 h-px w-5 shrink-0 sm:w-8",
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
