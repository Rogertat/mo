"use client"

import { useCallback, useMemo, useState } from "react"
import { useNavigate, useSearchParams } from "react-router-dom"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { OnboardingStepper } from "@/components/onboarding/onboarding-stepper"
import { OnboardingSetupRail } from "@/components/onboarding/onboarding-rail"
import {
  OnboardingPlatformStep,
  type PlatformSubview,
} from "@/components/onboarding/steps/platform-step"
import { OnboardingReviewStep } from "@/components/onboarding/steps/review-step"
import { OnboardingFinishOverlay } from "@/components/onboarding/onboarding-finish-overlay"
import { Button } from "@/components/ui/button"
import { getAuthToken } from "@/lib/auth"
import type { OnboardingStepId } from "@/lib/onboarding/constants"
import {
  loadAccountDraft,
  loadSelectedIntegrationIds,
  markOnboardingComplete,
  parseStepFromSearch,
} from "@/lib/onboarding/state"
import { useToast } from "@/components/ui/use-toast"
import { useWhiteLabel } from "@/components/white-label/provider"
import "@/components/onboarding/onboarding.css"

const NEXT_LABELS: Record<OnboardingStepId, string> = {
  1: "Configure selected platforms",
  2: "Continue",
  3: "Go to Dashboard",
}

type StepCopy = {
  eyebrow: string
  heading: string
  subheading: string
}

function WorkspaceMark() {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      aria-hidden
    >
      <circle cx="12" cy="12" r="3" />
      <path d="M12 2.6v3.4M12 18v3.4M2.6 12H6M18 12h3.4M5.5 5.5l2.4 2.4M16.1 16.1l2.4 2.4M18.5 5.5l-2.4 2.4M7.9 16.1l-2.4 2.4" />
    </svg>
  )
}

export function OnboardingWizard() {
  const navigate = useNavigate()
  const { toast } = useToast()
  const { productName, brandName } = useWhiteLabel()
  const [searchParams, setSearchParams] = useSearchParams()
  const [selectedIds, setSelectedIds] = useState<string[]>(() => loadSelectedIntegrationIds())
  const [showFinishOverlay, setShowFinishOverlay] = useState(false)

  const displayProduct = productName || brandName || "TrueMeasure"
  const orgName = loadAccountDraft().organizationName || displayProduct

  const currentStep = useMemo(
    () => parseStepFromSearch(searchParams.toString(), 1),
    [searchParams]
  )

  const platformSubview: PlatformSubview =
    currentStep === 2 ? "configure" : "select"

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
      const selected = loadSelectedIntegrationIds()
      if (selected.length === 0) {
        toast({
          title: "Select at least one platform",
          description: "Choose the integrations you want to configure next.",
          variant: "destructive",
        })
        return
      }
      goToStep(2)
      return
    }
    if (currentStep === 2) {
      goToStep(3)
      return
    }
    if (currentStep === 3) {
      setShowFinishOverlay(true)
    }
  }

  const handleOpenDashboard = () => {
    markOnboardingComplete()
    navigate("/", { replace: true })
  }

  const handleRestartSetup = () => {
    setShowFinishOverlay(false)
    goToStep(1)
  }

  const handleBack = () => {
    if (currentStep > 1) goToStep((currentStep - 1) as OnboardingStepId)
  }

  const handleSelectionChange = useCallback((ids: string[]) => {
    setSelectedIds(ids)
  }, [])

  const copy: StepCopy = (() => {
    if (currentStep === 1) {
      return {
        eyebrow: "Step 01  ·  Platforms",
        heading: "Select integrations to configure",
        subheading:
          "Choose from the same catalog as Configuration → Integrations. You'll enter credentials in the next step.",
      }
    }
    if (currentStep === 2) {
      return {
        eyebrow: "Step 02  ·  Configure",
        heading: "Configure selected platforms",
        subheading:
          "Provide connection details for each platform. Skip any integration and complete it later from Configuration.",
      }
    }
    return {
      eyebrow: "Step 03  ·  Review",
      heading: "Review your setup",
      subheading: "Confirm your account and platform settings before entering TrueMeasure.",
    }
  })()

  const gateHint =
    currentStep === 1 && selectedIds.length === 0
      ? "Select at least one platform"
      : ""

  const hasAuth = Boolean(getAuthToken())

  if (!hasAuth) {
    return (
      <div className="onboarding-mo flex h-full min-h-0 items-center justify-center px-6 py-12">
        <div className="w-full max-w-md rounded-2xl border border-border bg-white p-8 text-center shadow-lg">
          <div className="mb-5 flex items-center justify-center gap-2.5 text-primary">
            <WorkspaceMark />
            <span className="text-[14.5px] font-semibold tracking-tight text-gray-800">
              {displayProduct}
            </span>
          </div>
          <p className="text-sm text-gray-500">
            Create an account first, then we&apos;ll walk you through platforms and
            configuration.
          </p>
          <Button
            className="mt-5 h-auto rounded-[10px] bg-primary px-[22px] py-3 font-semibold hover:bg-primary-600"
            onClick={() => navigate("/signup", { replace: true })}
          >
            Go to Sign up
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="onboarding-mo h-full min-h-0 overflow-y-auto">
      <header className="bg-primary text-white" style={{ padding: "0 0 62px" }}>
        <div className="mx-auto max-w-[1240px] px-6 md:px-10">
          <div className="flex h-[68px] items-center justify-between border-b border-white/15">
            <div className="flex min-w-0 items-center gap-2.5">
              <WorkspaceMark />
              <span className="whitespace-nowrap text-[14.5px] font-semibold tracking-tight">
                {displayProduct}
              </span>
              <span className="mx-1 hidden h-4 w-px bg-white/20 sm:block" />
              <span className="hidden whitespace-nowrap text-[13px] text-white/70 sm:inline">
                Workspace setup
              </span>
            </div>
            <div className="flex items-center gap-5">
              <span className="onboarding-mono hidden whitespace-nowrap text-xs text-white/70 md:inline">
                {orgName}
              </span>
              <button
                type="button"
                className="whitespace-nowrap bg-transparent text-[13px] text-white/80 hover:text-white hover:underline"
                onClick={() => navigate("/", { replace: true })}
              >
                Save and exit
              </button>
            </div>
          </div>

          <div className="pt-[34px]">
            <OnboardingStepper currentStep={currentStep} />
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-[1240px] px-6 pb-[120px] md:px-10" style={{ marginTop: -34 }}>
        <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[minmax(0,1fr)_296px]">
          <div className="rounded-2xl border border-border bg-white shadow-lg">
            <div className="border-b border-border px-6 py-[30px] md:px-8">
              <div className="onboarding-mono mb-2.5 text-[11px] uppercase tracking-[0.08em] text-primary">
                {copy.eyebrow}
              </div>
              <h1 className="text-[27px] font-semibold leading-[1.15] tracking-[-0.025em] text-gray-800">
                {copy.heading}
              </h1>
              <p className="mt-2 max-w-[62ch] text-[15px] text-gray-500">{copy.subheading}</p>
            </div>

            <div key={currentStep} className="onboarding-rise-in px-6 py-8 md:px-8">
              {currentStep === 1 || currentStep === 2 ? (
                <OnboardingPlatformStep
                  subview={platformSubview}
                  onSelectionChange={handleSelectionChange}
                />
              ) : null}
              {currentStep === 3 ? <OnboardingReviewStep /> : null}
            </div>

            <div className="flex items-center justify-between rounded-b-2xl border-t border-border bg-gray-50 px-6 py-[18px] md:px-8">
              <Button
                type="button"
                variant="ghost"
                disabled={currentStep <= 1}
                onClick={handleBack}
                className="h-auto gap-1.5 px-1 py-2 text-sm font-medium text-gray-600 hover:bg-transparent hover:text-primary disabled:text-gray-300"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                Back
              </Button>
              <div className="flex items-center gap-4">
                {gateHint ? (
                  <span className="hidden text-[13px] text-danger sm:inline">{gateHint}</span>
                ) : null}
                <Button
                  type="button"
                  className="h-auto gap-2 rounded-[10px] bg-primary px-[22px] py-3 text-sm font-semibold text-white hover:bg-primary-600"
                  onClick={handleContinue}
                >
                  {NEXT_LABELS[currentStep]}
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </div>

          <div className="hidden lg:block">
            <OnboardingSetupRail currentStep={currentStep} selectedIds={selectedIds} />
          </div>
        </div>
      </div>

      {showFinishOverlay ? (
        <OnboardingFinishOverlay
          onOpenDashboard={handleOpenDashboard}
          onRestart={handleRestartSetup}
        />
      ) : null}
    </div>
  )
}
