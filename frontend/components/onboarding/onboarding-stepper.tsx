"use client"

import { cn } from "@/lib/utils"
import { ONBOARDING_STEPS, type OnboardingStepId } from "@/lib/onboarding/constants"

type OnboardingStepperProps = Readonly<{
  currentStep: OnboardingStepId
}>

export function OnboardingStepper({ currentStep }: OnboardingStepperProps) {
  return (
    <nav aria-label="Onboarding progress">
      <div className="flex items-start">
        {ONBOARDING_STEPS.map((step, index) => {
          const done = step.id < currentStep
          const active = step.id === currentStep
          const isLast = index === ONBOARDING_STEPS.length - 1

          return (
            <div
              key={step.id}
              className={cn("flex items-start", !isLast && "flex-1")}
            >
              {/* Circle + label column */}
              <div className="flex flex-col items-center" style={{ minWidth: 80 }}>
                <div
                  className={cn(
                    "flex h-9 w-9 items-center justify-center rounded-full text-sm font-bold shrink-0",
                    done && "bg-emerald-600 text-white",
                    active && "bg-blue-600 text-white ring-4 ring-blue-100",
                    !done && !active && "border border-gray-300 bg-gray-50 text-gray-400",
                  )}
                >
                  {done ? "✓" : null}
                  {active ? (
                    <span className="h-2.5 w-2.5 rounded-full bg-white" aria-hidden />
                  ) : null}
                  {!done && !active ? step.id : null}
                </div>
                <div className="mt-2 text-center">
                  <div
                    className={cn(
                      "text-xs font-semibold leading-snug",
                      done && "text-emerald-700",
                      active && "text-blue-600",
                      !done && !active && "text-gray-400",
                    )}
                  >
                    {step.label}
                  </div>
                  <div
                    className={cn(
                      "text-[10px] mt-0.5",
                      done && "text-emerald-500",
                      active && "text-blue-500",
                      !done && !active && "text-gray-400",
                    )}
                  >
                    {(() => {
                      if (done) return "Completed"
                      if (active) return "In Progress"
                      return "Pending"
                    })()}
                  </div>
                </div>
              </div>

              {/* Connector line — grows to fill remaining space, vertically centered on circle */}
              {!isLast && (
                <div className="mt-[18px] h-[2px] flex-1 mx-2" style={{
                  background: (() => {
                    if (done) return "#059669"
                    if (active) return "#3b82f6"
                    return "#e5e7eb"
                  })(),
                }} />
              )}
            </div>
          )
        })}
      </div>
    </nav>
  )
}
