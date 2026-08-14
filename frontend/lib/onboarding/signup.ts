import { joinApiPath, resolveApiBaseUrl } from "@/lib/api-config"
import type { AuthSessionResponse } from "@/lib/auth"

const getApiUrl = (): string => {
  if (typeof window === "undefined") return "/api"
  return resolveApiBaseUrl()
}

export function normalizeSignupDomain(raw: string): string {
  let s = String(raw || "").trim().toLowerCase()
  if (!s) return ""
  if (s.startsWith("http://")) s = s.slice(7)
  else if (s.startsWith("https://")) s = s.slice(8)
  if (s.startsWith("www.")) s = s.slice(4)
  s = s.split("#")[0].split("?")[0].split("/")[0].trim()
  return s
}

const DISALLOWED_FREE_EMAIL_DOMAINS = new Set([
  "gmail.com",
  "yahoomail.com",
  "yahoo.com",
  "ymail.com",
  "outlook.com",
  "hotmail.com",
  "live.com",
  "protonmail.com",
  "gmx.com",
  "zohomail.com",
])

export function getEmailDomain(email: string): string {
  const value = String(email || "").trim().toLowerCase()
  const atIndex = value.lastIndexOf("@")
  if (atIndex < 0 || atIndex === value.length - 1) return ""
  return value.slice(atIndex + 1)
}

export function isAllowedOrganizationEmail(email: string): boolean {
  const domain = getEmailDomain(email)
  if (!domain) return false

  for (const blockedDomain of DISALLOWED_FREE_EMAIL_DOMAINS) {
    if (domain === blockedDomain || domain.endsWith(`.${blockedDomain}`)) {
      return false
    }
  }

  return true
}

export type SendSignupOtpPayload = {
  email: string
  name: string
}

export async function sendSignupOtp(payload: SendSignupOtpPayload): Promise<void> {
  const response = await fetch(joinApiPath(getApiUrl(), "/signup/send-otp"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  })
  const result = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(result.detail || "Failed to send OTP")
  }
}

export type SubmitSignupPayload = {
  organizationName: string
  name: string
  email: string
  otp: string
  password: string
}

export async function submitSignup(payload: SubmitSignupPayload): Promise<AuthSessionResponse> {
  const domain = getEmailDomain(payload.email)
  if (!domain) {
    throw new Error("Enter a valid work email address.")
  }

  const response = await fetch(joinApiPath(getApiUrl(), "/signup/submit"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: payload.name.trim(),
      organization_name: payload.organizationName.trim(),
      domain_name: domain,
      email: payload.email.trim().toLowerCase(),
      otp: payload.otp.trim(),
      password: payload.password,
    }),
  })
  const result = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(result.detail || "Account creation failed")
  }
  return result as AuthSessionResponse
}
