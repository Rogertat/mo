"use client"

import { useCallback, useMemo } from "react"
import { useNavigate, useSearchParams } from "react-router-dom"
import { ChevronLeft } from "lucide-react"
import { OnboardingStepper } from "@/components/onboarding/onboarding-stepper"
import { OnboardingWelcomeStep } from "@/components/onboarding/steps/welcome-step"
import {
  OnboardingPlatformStep,
  type PlatformSubview,
} from "@/components/onboarding/steps/platform-step"
import { OnboardingReviewStep } from "@/components/onboarding/steps/review-step"
import { Button } from "@/components/ui/button"
import { getAuthToken } from "@/lib/auth"
import type { OnboardingStepId } from "@/lib/onboarding/constants"
import {
  loadSelectedIntegrationIds,
  markOnboardingComplete,
  parseStepFromSearch,
} from "@/lib/onboarding/state"
import { useToast } from "@/components/ui/use-toast"

const NEXT_LABELS: Record<OnboardingStepId, string> = {
  1: "Start guided setup",
  2: "Configure selected platforms",
  3: "Continue",
  4: "Go to Dashboard",
}

export function OnboardingWizard() {
  const navigate = useNavigate()
  const { toast } = useToast()
  const [searchParams, setSearchParams] = useSearchParams()

  const currentStep = useMemo(
    () => parseStepFromSearch(searchParams.toString(), 1),
    [searchParams]
  )

  const platformSubview: PlatformSubview =
    currentStep === 3 ? "configure" : "select"

  const goToStep = useCallback(
    (step: OnboardingStepId) => {
      const next = new URLSearchParams(searchParams)
      next.set("step", String(step))
      setSearchParams(next, { replace: true })
    },
    [searchParams, setSearchParams]
  )

  const handleContinue = () => {
    if (currentStep === 1) {
      goToStep(2)
      return
    }
    if (currentStep === 2) {
      const selected = loadSelectedIntegrationIds()
      if (selected.length === 0) {
        toast({
          title: "Select at least one platform",
          description: "Choose the integrations you want to configure next.",
          variant: "destructive",
        })
        return
      }
      goToStep(3)
      return
    }
    if (currentStep === 3) {
      goToStep(4)
      return
    }
    if (currentStep === 4) {
      markOnboardingComplete()
      navigate("/", { replace: true })
    }
  }

  const handleBack = () => {
    if (currentStep > 1) goToStep((currentStep - 1) as OnboardingStepId)
  }

  const hasAuth = Boolean(getAuthToken())

  if (!hasAuth) {
    return (
      <div className="flex min-h-full items-center justify-center bg-[#f3f4f6] px-6 py-12">
        <div className="max-w-md rounded-lg border border-border bg-white p-6 text-center shadow-sm">
          <p className="text-sm text-muted-foreground">
            Create an account first, then we&apos;ll walk you through platforms and
            configuration.
          </p>
          <Button
            className="mt-4 bg-emerald-600 hover:bg-emerald-700"
            onClick={() => navigate("/signup", { replace: true })}
          >
            Go to Sign up
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden bg-[#f3f4f6]">
      <div className="shrink-0 border-b border-border bg-white px-6 py-3">
        <div className="mx-auto max-w-2xl">
          <OnboardingStepper currentStep={currentStep} />
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-6 py-8">
        <div className="mx-auto max-w-screen-xl pb-4">
          {currentStep === 1 ? <OnboardingWelcomeStep /> : null}
          {currentStep === 2 || currentStep === 3 ? (
            <OnboardingPlatformStep subview={platformSubview} />
          ) : null}
          {currentStep === 4 ? <OnboardingReviewStep /> : null}
        </div>
      </div>

      <div className="z-10 shrink-0 border-t border-border bg-white px-6 py-4">
        <div className="mx-auto flex max-w-screen-xl items-center justify-center gap-4">
          {currentStep > 1 ? (
            <Button type="button" variant="outline" onClick={handleBack}>
              <ChevronLeft className="mr-1 h-4 w-4" />
              Back
            </Button>
          ) : null}
          <Button
            type="button"
            className="bg-emerald-600 hover:bg-emerald-700"
            onClick={handleContinue}
          >
            {NEXT_LABELS[currentStep]}
          </Button>
        </div>
      </div>
    </div>
  )
}
