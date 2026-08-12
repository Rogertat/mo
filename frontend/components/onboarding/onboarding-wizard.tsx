"use client"

import { useCallback, useMemo, useRef, useState } from "react"
import { useNavigate, useSearchParams } from "react-router-dom"
import { ChevronLeft } from "lucide-react"
import { OnboardingStepper } from "@/components/onboarding/onboarding-stepper"
import { OnboardingIntroStep } from "@/components/onboarding/steps/intro-step"
import {
  OnboardingAccountStep,
  type OnboardingAccountActions,
} from "@/components/onboarding/steps/account-step"
import {
  OnboardingPlatformStep,
  type PlatformSubview,
} from "@/components/onboarding/steps/platform-step"
import { OnboardingReviewStep } from "@/components/onboarding/steps/review-step"
import { Button } from "@/components/ui/button"
import { getAuthToken } from "@/lib/auth"
import type { OnboardingStepId } from "@/lib/onboarding/constants"
import { markOnboardingComplete, parseStepFromSearch } from "@/lib/onboarding/state"

const NEXT_LABELS: Record<OnboardingStepId, string> = {
  1: "Start guided setup",
  2: "Create account & continue",
  3: "Continue",
  4: "Go to Dashboard",
}

export function OnboardingWizard() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [platformSubview, setPlatformSubview] = useState<PlatformSubview>("select")
  const [isAdvancing, setIsAdvancing] = useState(false)
  const accountActionsRef = useRef<OnboardingAccountActions | null>(null)

  const currentStep = useMemo(
    () => parseStepFromSearch(searchParams.toString(), 1),
    [searchParams],
  )

  const goToStep = useCallback(
    (step: OnboardingStepId) => {
      const next = new URLSearchParams(searchParams)
      next.set("step", String(step))
      setSearchParams(next, { replace: true })
    },
    [searchParams, setSearchParams],
  )

  const handleAccountCreated = useCallback(() => {
    goToStep(3)
    setPlatformSubview("select")
  }, [goToStep])

  const bindAccountActions = useCallback((actions: OnboardingAccountActions) => {
    accountActionsRef.current = actions
  }, [])

  const handleContinue = async () => {
    if (currentStep === 1) { goToStep(2); return }

    if (currentStep === 2) {
      setIsAdvancing(true)
      try {
        const ok = await accountActionsRef.current?.submit()
        if (ok) goToStep(3)
      } finally {
        setIsAdvancing(false)
      }
      return
    }

    if (currentStep === 3) {
      if (platformSubview === "select") { setPlatformSubview("configure"); return }
      goToStep(4)
      return
    }

    if (currentStep === 4) {
      markOnboardingComplete()
      navigate("/", { replace: true })
    }
  }

  const handleBack = () => {
    if (currentStep === 3 && platformSubview === "configure") {
      setPlatformSubview("select")
      return
    }
    if (currentStep > 1) goToStep((currentStep - 1) as OnboardingStepId)
  }

  const continueLabel =
    currentStep === 3 && platformSubview === "select"
      ? "Configure selected platforms"
      : NEXT_LABELS[currentStep]

  const requiresAuth = currentStep >= 3
  const hasAuth = Boolean(getAuthToken())

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden bg-[#f3f4f6]">
      {/* Stepper */}
      <div className="shrink-0 bg-white border-b border-border px-6 py-3">
        <div className="mx-auto max-w-2xl">
          <OnboardingStepper currentStep={currentStep} />
        </div>
      </div>

      {/* Main content — only this region scrolls (html/body overflow is locked). */}
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-6 py-8">
        <div className="mx-auto max-w-screen-xl pb-4">
          {currentStep === 1 ? <OnboardingIntroStep /> : null}
          {currentStep === 2 ? (
            <OnboardingAccountStep
              onAccountCreated={handleAccountCreated}
              onBindActions={bindAccountActions}
            />
          ) : null}
          {currentStep === 3 && hasAuth ? (
              <OnboardingPlatformStep
                subview={platformSubview}
                onSubviewChange={setPlatformSubview}
              />
          ) : null}
          {currentStep === 3 && !hasAuth ? (
              <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-6 text-sm text-destructive">
                Create your account in step 2 before configuring platforms.{" "}
                <Button variant="link" className="h-auto p-0 text-sm" onClick={() => goToStep(2)}>
                  Go to account setup →
                </Button>
              </div>
          ) : null}
          {currentStep === 4 && hasAuth ? (
              <OnboardingReviewStep />
          ) : null}
          {currentStep === 4 && !hasAuth ? (
              <div className="rounded-lg border border-destructive/30 bg-destructive/5 p-6 text-sm text-destructive">
                Sign in or complete account setup to review your configuration.{" "}
                <Button variant="link" className="h-auto p-0 text-sm" onClick={() => goToStep(2)}>
                  Go to account setup →
                </Button>
              </div>
          ) : null}
        </div>
      </div>

      {/* Fixed bottom nav (outside the scroll region) */}
      <div className="shrink-0 z-10 border-t border-border bg-white px-6 py-4">
        <div className="mx-auto flex max-w-screen-xl items-center justify-center gap-4">
          {currentStep > 1 && (
            <Button
              type="button"
              variant="outline"
              onClick={handleBack}
            >
              <ChevronLeft className="mr-1 h-4 w-4" />
              Back
            </Button>
          )}
          <Button
            type="button"
            className="bg-emerald-600 hover:bg-emerald-700"
            onClick={handleContinue}
            disabled={isAdvancing || (requiresAuth && !hasAuth)}
          >
            {isAdvancing ? "Please wait…" : continueLabel}
          </Button>
        </div>
      </div>
    </div>
  )
}
