"use client";

import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

export const AEP_WIZARD_STEPS = ["Connect", "Configure", "Save"] as const;

export type AepWizardStep = 1 | 2 | 3;

type AepConfigureWizardStepperProps = {
  readonly activeStep: AepWizardStep;
  readonly className?: string;
};

export function AepConfigureWizardStepper({
  activeStep,
  className,
}: AepConfigureWizardStepperProps) {
  return (
    <div className={cn("w-full", className)}>
      <div className="flex items-start">
        {AEP_WIZARD_STEPS.map((label, index) => {
          const stepNumber = (index + 1) as AepWizardStep;
          const isComplete = stepNumber < activeStep;
          const isActive = stepNumber === activeStep;
          const isLast = index === AEP_WIZARD_STEPS.length - 1;

          return (
            <div key={label} className="flex flex-1 items-start">
              <div className="flex min-w-0 flex-1 flex-col items-center gap-2">
                <div className="flex w-full items-center">
                  <div
                    className={cn(
                      "h-px flex-1",
                      (() => {
                        if (index === 0) return "bg-transparent"
                        if (stepNumber <= activeStep) return "bg-[#249E5E]"
                        return "bg-gray-200"
                      })()
                    )}
                  />
                  <div
                    className={cn(
                      "flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-semibold transition-colors",
                      isComplete && "bg-[#249E5E] text-white",
                      isActive && "bg-[#1B7A49] text-white",
                      !isComplete && !isActive && "bg-gray-200 text-gray-500"
                    )}
                  >
                    {isComplete ? <Check className="h-4 w-4" strokeWidth={3} /> : stepNumber}
                  </div>
                  <div
                    className={cn(
                      "h-px flex-1",
                      (() => {
                        if (isLast) return "bg-transparent"
                        if (isComplete) return "bg-[#249E5E]"
                        return "bg-gray-200"
                      })()
                    )}
                  />
                </div>
                <span
                  className={cn(
                    "px-1 text-center text-xs font-medium",
                    isActive || isComplete ? "text-gray-900" : "text-gray-400"
                  )}
                >
                  {label}
                </span>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
