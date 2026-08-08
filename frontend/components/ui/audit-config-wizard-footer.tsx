"use client"

import { ArrowLeft, ArrowRight, Clock, Play } from "lucide-react"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

type AuditConfigWizardFooterProps = {
  readonly variant?: "default" | "interaction"
  readonly showSkip?: boolean
  readonly showBack?: boolean
  readonly isLastStep?: boolean
  readonly continueDisabled?: boolean
  readonly confirmDisabled?: boolean
  readonly onSkip?: () => void
  readonly onBack?: () => void
  readonly onContinue?: () => void
  readonly onConfirm?: () => void
  readonly onSchedule?: () => void
  readonly className?: string
}

export function AuditConfigWizardFooter({
  variant = "default",
  showSkip = false,
  showBack = false,
  isLastStep = false,
  continueDisabled = false,
  confirmDisabled = false,
  onSkip,
  onBack,
  onContinue,
  onConfirm,
  onSchedule,
  className,
}: AuditConfigWizardFooterProps) {
  if (variant === "interaction") {
    return (
      <div
        className={cn(
          "flex items-center justify-between border-t border-gray-100 pt-4",
          className
        )}
      >
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={onBack}
          className="h-9 gap-1.5 rounded-lg border-gray-200 px-4 text-sm font-medium"
        >
          <ArrowLeft className="h-4 w-4" />
          Back
        </Button>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onSkip}
            className="px-2 text-sm font-medium text-gray-500 transition-colors hover:text-gray-700"
          >
            Skip
          </button>
          {onSchedule ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onSchedule}
              className="h-9 gap-1.5 rounded-lg border-gray-200 px-4 text-sm font-medium"
            >
              <Clock className="h-4 w-4" />
              Schedule
            </Button>
          ) : null}
          <Button
            type="button"
            size="sm"
            disabled={confirmDisabled}
            onClick={onConfirm}
            className="h-9 gap-1.5 rounded-lg bg-[#249E5E] px-5 text-sm font-medium text-white hover:bg-[#1B7A49]"
          >
            Run audit
            <Play className="h-3.5 w-3.5 fill-current" />
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div
      className={cn(
        "flex items-center justify-between border-t border-gray-100 pt-4",
        className
      )}
    >
      <div>
        {showSkip && (
          <button
            type="button"
            onClick={onSkip}
            className="text-sm font-medium text-gray-500 transition-colors hover:text-gray-700"
          >
            Skip it
          </button>
        )}
        {!showSkip && showBack && (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onBack}
            className="h-9 gap-1.5 rounded-lg border-gray-200 px-4 text-sm font-medium"
          >
            <ArrowLeft className="h-4 w-4" />
            Back
          </Button>
        )}
        {!showSkip && !showBack && <span />}
      </div>

      {isLastStep ? (
        <Button
          type="button"
          size="sm"
          disabled={confirmDisabled}
          onClick={onConfirm}
          className="h-9 gap-1.5 rounded-lg bg-[#249E5E] px-5 text-sm font-medium text-white hover:bg-[#1B7A49]"
        >
          Start audit
          <ArrowRight className="h-4 w-4" />
        </Button>
      ) : (
        <Button
          type="button"
          size="sm"
          disabled={continueDisabled}
          onClick={onContinue}
          className="h-9 gap-1.5 rounded-lg bg-[#249E5E] px-5 text-sm font-medium text-white hover:bg-[#1B7A49]"
        >
          Continue
          <ArrowRight className="h-4 w-4" />
        </Button>
      )}
    </div>
  )
}
