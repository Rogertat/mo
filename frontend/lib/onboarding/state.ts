import type { OnboardingStepId } from "@/lib/onboarding/constants"

const COMPLETE_KEY = "truemeasure_onboarding_complete"
const DRAFT_KEY = "truemeasure_onboarding_draft"
const SELECTED_INTEGRATIONS_KEY = "truemeasure_onboarding_integrations"

export type OnboardingAccountDraft = {
  organizationName: string
  name: string
  email: string
  otpSent: boolean
}

const DEFAULT_DRAFT: OnboardingAccountDraft = {
  organizationName: "",
  name: "",
  email: "",
  otpSent: false,
}

export function isOnboardingComplete(): boolean {
  if (typeof window === "undefined") return false
  try {
    return localStorage.getItem(COMPLETE_KEY) === "1"
  } catch {
    return false
  }
}

export function markOnboardingComplete(): void {
  if (typeof window === "undefined") return
  try {
    localStorage.setItem(COMPLETE_KEY, "1")
  } catch {
    // ignore
  }
}

export function clearOnboardingComplete(): void {
  if (typeof window === "undefined") return
  try {
    localStorage.removeItem(COMPLETE_KEY)
  } catch {
    // ignore
  }
}

export function loadAccountDraft(): OnboardingAccountDraft {
  if (typeof window === "undefined") return { ...DEFAULT_DRAFT }
  try {
    const raw = sessionStorage.getItem(DRAFT_KEY)
    if (!raw) return { ...DEFAULT_DRAFT }
    return { ...DEFAULT_DRAFT, ...JSON.parse(raw) }
  } catch {
    return { ...DEFAULT_DRAFT }
  }
}

export function saveAccountDraft(draft: OnboardingAccountDraft): void {
  if (typeof window === "undefined") return
  try {
    sessionStorage.setItem(DRAFT_KEY, JSON.stringify(draft))
  } catch {
    // ignore
  }
}

export function loadSelectedIntegrationIds(): string[] {
  if (typeof window === "undefined") return []
  try {
    const raw = sessionStorage.getItem(SELECTED_INTEGRATIONS_KEY)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.map(String) : []
  } catch {
    return []
  }
}

export function saveSelectedIntegrationIds(ids: string[]): void {
  if (typeof window === "undefined") return
  try {
    sessionStorage.setItem(SELECTED_INTEGRATIONS_KEY, JSON.stringify(ids))
  } catch {
    // ignore
  }
}

export function parseStepFromSearch(search: string, fallback: OnboardingStepId = 1): OnboardingStepId {
  const value = Number(new URLSearchParams(search).get("step"))
  if (value >= 1 && value <= 4) return value as OnboardingStepId
  return fallback
}
