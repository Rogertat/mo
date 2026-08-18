import {
  getEmailDomain,
  isAllowedOrganizationEmail,
  normalizeSignupDomain,
} from "@/lib/onboarding/signup"
import {
  loadAccountDraft,
  parseStepFromSearch,
  saveAccountDraft,
  markOnboardingComplete,
  isOnboardingComplete,
  clearOnboardingComplete,
  loadSelectedIntegrationIds,
  saveSelectedIntegrationIds,
} from "@/lib/onboarding/state"
import { DEFAULT_ONBOARDING_INTEGRATION_IDS } from "@/lib/onboarding/constants"

describe("isAllowedOrganizationEmail", () => {
  it.each([
    "user@gmail.com",
    "user@yahoo.com",
    "user@outlook.com",
    "user@hotmail.com",
    "user@live.com",
    "user@protonmail.com",
    "user@mail.gmail.com",
  ])("rejects free/personal domain %s", (email) => {
    expect(isAllowedOrganizationEmail(email)).toBe(false)
  })

  it("allows organization work email", () => {
    expect(isAllowedOrganizationEmail("jane@company.com")).toBe(true)
    expect(isAllowedOrganizationEmail("ops@xerago.ai")).toBe(true)
  })

  it("rejects empty or malformed email", () => {
    expect(isAllowedOrganizationEmail("")).toBe(false)
    expect(isAllowedOrganizationEmail("not-an-email")).toBe(false)
  })
})

describe("getEmailDomain / normalizeSignupDomain", () => {
  it("extracts domain from email", () => {
    expect(getEmailDomain("Jane@Acme.COM")).toBe("acme.com")
  })

  it("normalizes domain-like input", () => {
    expect(normalizeSignupDomain("https://www.acme.com/path")).toBe("acme.com")
  })
})

describe("parseStepFromSearch", () => {
  it("defaults to step 1 when step missing", () => {
    expect(parseStepFromSearch("")).toBe(1)
    expect(parseStepFromSearch("foo=bar")).toBe(1)
  })

  it("accepts steps 1–3", () => {
    expect(parseStepFromSearch("step=1")).toBe(1)
    expect(parseStepFromSearch("step=2")).toBe(2)
    expect(parseStepFromSearch("step=3")).toBe(3)
  })

  it("falls back to step 1 for invalid values", () => {
    expect(parseStepFromSearch("step=0")).toBe(1)
    expect(parseStepFromSearch("step=4")).toBe(1)
    expect(parseStepFromSearch("step=5")).toBe(1)
    expect(parseStepFromSearch("step=abc")).toBe(1)
  })
})

describe("onboarding session draft / completion", () => {
  beforeEach(() => {
    sessionStorage.clear()
    localStorage.clear()
  })

  it("persists account draft without password/OTP fields", () => {
    saveAccountDraft({
      organizationName: "Acme",
      name: "Jane",
      email: "jane@acme.com",
      otpSent: true,
    })
    const loaded = loadAccountDraft()
    expect(loaded).toEqual({
      organizationName: "Acme",
      name: "Jane",
      email: "jane@acme.com",
      otpSent: true,
    })
    expect(JSON.stringify(loaded)).not.toMatch(/password|otp[^S]/i)
  })

  it("persists selected integration ids (defaults used by UI when empty)", () => {
    expect(loadSelectedIntegrationIds()).toEqual([])
    saveSelectedIntegrationIds([...DEFAULT_ONBOARDING_INTEGRATION_IDS])
    expect(loadSelectedIntegrationIds()).toEqual([
      "adobe_launch",
      "gtm",
      "adobe_experience_platform",
    ])
  })

  it("marks onboarding complete in localStorage", () => {
    expect(isOnboardingComplete()).toBe(false)
    markOnboardingComplete()
    expect(isOnboardingComplete()).toBe(true)
    clearOnboardingComplete()
    expect(isOnboardingComplete()).toBe(false)
  })
})
