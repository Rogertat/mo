"use client";

import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

export const GTM_WIZARD_STEPS = [
  "Credentials",
  "Account",
  "Container",
  "Workspace",
  "Configuration",
  "Save",
] as const;

export type GtmWizardStep = 1 | 2 | 3 | 4 | 5 | 6;

type GtmConfigureWizardStepperProps = {
  readonly activeStep: GtmWizardStep;
  readonly className?: string;
};

export function GtmConfigureWizardStepper({
  activeStep,
  className,
}: GtmConfigureWizardStepperProps) {
  return (
    <div className={cn("w-full overflow-x-auto pb-1", className)}>
      <div className="flex min-w-max items-center justify-center gap-0 px-2">
        {GTM_WIZARD_STEPS.map((label, index) => {
          const stepNumber = (index + 1) as GtmWizardStep;
          const isComplete = stepNumber < activeStep;
          const isActive = stepNumber === activeStep;

          return (
            <div key={label} className="flex items-center">
              <div className="flex flex-col items-center gap-1 px-1">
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
                    "text-[10px] sm:text-xs font-medium whitespace-nowrap",
                    isActive || isComplete ? "text-gray-900" : "text-gray-400"
                  )}
                >
                  {label}
                </span>
              </div>
              {index < GTM_WIZARD_STEPS.length - 1 ? (
                <div
                  className={cn(
                    "mx-1 sm:mx-2 mb-4 h-px w-4 sm:w-8",
                    stepNumber < activeStep ? "bg-[#249E5E]" : "bg-gray-200"
                  )}
                />
              ) : null}
            </div>
          );
        })}
      </div>
    </div>
  );
}
