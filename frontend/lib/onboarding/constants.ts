export const ONBOARDING_STEPS = [
  { id: 1, key: "platforms", label: "Platforms" },
  { id: 2, key: "configure", label: "Configure" },
  { id: 3, key: "review", label: "Review" },
] as const

export type OnboardingStepId = (typeof ONBOARDING_STEPS)[number]["id"]

export const DEFAULT_ONBOARDING_INTEGRATION_IDS = [
  "adobe_launch",
  "gtm",
  "adobe_experience_platform",
] as const
