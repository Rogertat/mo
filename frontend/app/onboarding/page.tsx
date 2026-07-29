"use client"

import { QueryProvider } from "@/components/query-provider"
import { OnboardingWizard } from "@/components/onboarding/onboarding-wizard"
import { Toaster } from "@/components/ui/toaster"

export default function OnboardingPage() {
  return (
    <QueryProvider>
      <OnboardingWizard />
      <Toaster />
    </QueryProvider>
  )
}
