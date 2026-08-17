"use client"

import { ArrowLeft, ArrowRight, Clock, Loader2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"

type AuditConfigWizardFooterProps = {
  readonly variant?: "default" | "interaction"
  readonly showSkip?: boolean
  readonly showBack?: boolean
  readonly isLastStep?: boolean
  readonly continueDisabled?: boolean
  readonly confirmDisabled?: boolean
  readonly isLoading?: boolean
  readonly loadingLabel?: string
  readonly continueLabel?: string
  readonly confirmLabel?: string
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
  isLoading = false,
  loadingLabel = "Working…",
  continueLabel = "Continue",
  confirmLabel = "Start audit",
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
          disabled={isLoading}
          className="h-10 gap-1.5 rounded-md border-[#E5E7EB] px-4 text-sm font-semibold text-[#198754] hover:bg-[#E9F8EF] hover:text-[#16784A]"
        >
          <ArrowLeft className="h-4 w-4 text-[#198754]" />
          Back
        </Button>

        <div className="flex items-center gap-2">
          {onSchedule ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onSchedule}
              disabled={isLoading}
              className="h-10 gap-1.5 rounded-md border-[#E5E7EB] px-4 text-sm font-medium"
            >
              <Clock className="h-4 w-4" />
              Schedule
            </Button>
          ) : null}
          <Button
            type="button"
            size="sm"
            disabled={confirmDisabled || isLoading}
            onClick={onConfirm}
            className="h-10 gap-1.5 rounded-md bg-[#198754] px-6 text-sm font-semibold text-white hover:bg-[#16784A]"
          >
            {isLoading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                {loadingLabel}
              </>
            ) : (
              <>
                {continueLabel}
                <ArrowRight className="h-4 w-4" />
              </>
            )}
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
            disabled={isLoading}
            className="text-sm font-medium text-[#198754] transition-colors hover:text-[#16784A] disabled:opacity-50"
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
            disabled={isLoading}
            className="h-10 gap-1.5 rounded-md border-[#E5E7EB] px-4 text-sm font-semibold text-[#198754] hover:bg-[#E9F8EF] hover:text-[#16784A]"
          >
            <ArrowLeft className="h-4 w-4 text-[#198754]" />
            Back
          </Button>
        )}
        {!showSkip && !showBack && <span />}
      </div>

      {isLastStep ? (
        <Button
          type="button"
          size="sm"
          disabled={confirmDisabled || isLoading}
          onClick={onConfirm}
          className="h-9 gap-1.5 rounded-md bg-[#249E5E] px-5 text-sm font-medium text-white hover:bg-[#1B7A49]"
        >
          {isLoading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              {loadingLabel}
            </>
          ) : (
            <>
              {confirmLabel}
              <ArrowRight className="h-4 w-4" />
            </>
          )}
        </Button>
      ) : (
        <Button
          type="button"
          size="sm"
          disabled={continueDisabled || isLoading}
          onClick={onContinue}
          className="h-10 gap-1.5 rounded-md bg-[#198754] px-6 text-sm font-semibold text-white hover:bg-[#16784A]"
        >
          {isLoading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              {loadingLabel}
            </>
          ) : (
            <>
              {continueLabel}
              <ArrowRight className="h-4 w-4" />
            </>
          )}
        </Button>
      )}
    </div>
  )
}
