"use client"

import { useState } from "react"
import { Link } from "react-router-dom"
import { ArrowRight, Eye, EyeOff } from "lucide-react"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Checkbox } from "@/components/ui/checkbox"
import { InputOTP, InputOTPGroup, InputOTPSlot } from "@/components/ui/input-otp"
import {
  isAllowedOrganizationEmail,
  sendSignupOtp,
  submitSignup,
} from "@/lib/onboarding/signup"
import {
  loadAccountDraft,
  saveAccountDraft,
  type OnboardingAccountDraft,
} from "@/lib/onboarding/state"
import { persistAuthSession } from "@/lib/auth"
import { cn } from "@/lib/utils"

type SignupAccountFormProps = Readonly<{
  productName: string
  onSuccess: () => void
}>

/** Soft mint used in the Media Optimizer–style signup reference. */
const MINT_BTN = "#7EC8A3"
const MINT_BTN_HOVER = "#6FBA94"
const LABEL =
  "mb-1.5 block text-[13px] font-medium leading-none text-[#1A2B3C]"
const FIELD =
  "h-11 w-full rounded-lg border border-[#8FCBB0] bg-white px-3 text-sm text-[#0d0d0d] outline-none transition-colors placeholder:text-[#9CA3AF] focus:border-[#5FB892] focus:ring-2 focus:ring-[#8FCBB0]/25 disabled:cursor-not-allowed disabled:opacity-50"

/**
 * Standalone Sign up form — Media Optimizer reference styling
 * (mint borders, separate OTP cells, soft mint CTAs).
 */
export function SignupAccountForm({ productName, onSuccess }: SignupAccountFormProps) {
  const [draft, setDraft] = useState<OnboardingAccountDraft>(() => loadAccountDraft())
  const [otp, setOtp] = useState("")
  const [password, setPassword] = useState("")
  const [showPassword, setShowPassword] = useState(false)
  const [privacyAccepted, setPrivacyAccepted] = useState(false)
  const [error, setError] = useState("")
  const [privacyError, setPrivacyError] = useState("")
  const [isSendingOtp, setIsSendingOtp] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const updateDraft = (patch: Partial<OnboardingAccountDraft>) => {
    setDraft((prev) => {
      const next = { ...prev, ...patch }
      saveAccountDraft(next)
      return next
    })
  }

  const handleSendOtp = async () => {
    setError("")
    if (!draft.name.trim()) {
      setError("Enter your name before requesting an OTP.")
      return
    }
    if (!draft.email.trim()) {
      setError("Enter your work email before requesting an OTP.")
      return
    }
    if (!isAllowedOrganizationEmail(draft.email)) {
      setError("Please use your organization email. Personal/free email providers are not allowed.")
      return
    }
    setIsSendingOtp(true)
    try {
      await sendSignupOtp({ email: draft.email, name: draft.name })
      updateDraft({ otpSent: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send OTP")
    } finally {
      setIsSendingOtp(false)
    }
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    setError("")
    setPrivacyError("")

    if (!draft.organizationName.trim()) {
      setError("Organization name is required.")
      return
    }
    if (!draft.name.trim()) {
      setError("Your name is required.")
      return
    }
    if (!draft.email.trim()) {
      setError("Work email is required.")
      return
    }
    if (!isAllowedOrganizationEmail(draft.email)) {
      setError("Please use your organization email. Personal/free email providers are not allowed.")
      return
    }
    if (!/^\d{6}$/.test(otp)) {
      setError("Enter the 6-digit verification code.")
      return
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.")
      return
    }
    if (!privacyAccepted) {
      setPrivacyError("You must acknowledge the Privacy Policy to continue.")
      return
    }

    setIsSubmitting(true)
    try {
      const authResponse = await submitSignup({
        organizationName: draft.organizationName,
        name: draft.name,
        email: draft.email,
        otp,
        password,
      })
      persistAuthSession(authResponse)
      onSuccess()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Account creation failed")
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="w-full max-w-[420px] space-y-5"
      style={{ fontFamily: "Inter, sans-serif" }}
    >
      <h1 className="text-[26px] font-bold leading-tight tracking-tight text-[#0B1B2B]">
        Create your {productName} account
      </h1>

      {error ? (
        <Alert variant="error">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="signup-org" className={LABEL}>
            Organization name
          </label>
          <input
            id="signup-org"
            placeholder="Acme Marketing"
            value={draft.organizationName}
            onChange={(e) => updateDraft({ organizationName: e.target.value })}
            disabled={isSubmitting}
            className={FIELD}
          />
        </div>
        <div>
          <label htmlFor="signup-name" className={LABEL}>
            Your name
          </label>
          <input
            id="signup-name"
            placeholder="Jane Smith"
            value={draft.name}
            onChange={(e) => updateDraft({ name: e.target.value })}
            disabled={isSubmitting}
            className={FIELD}
          />
        </div>
      </div>

      <div>
        <label htmlFor="signup-email" className={LABEL}>
          Work email
        </label>
        <div className="flex items-stretch gap-2">
          <input
            id="signup-email"
            type="email"
            placeholder="you@company.com"
            value={draft.email}
            onChange={(e) => updateDraft({ email: e.target.value, otpSent: false })}
            disabled={isSubmitting}
            className={cn(FIELD, "min-w-0 flex-1")}
          />
          <button
            type="button"
            onClick={handleSendOtp}
            disabled={isSendingOtp || isSubmitting}
            className="h-11 shrink-0 rounded-lg px-4 text-sm font-semibold text-white transition-colors disabled:pointer-events-none disabled:opacity-60"
            style={{ backgroundColor: MINT_BTN }}
            onMouseEnter={(e) => {
              e.currentTarget.style.backgroundColor = MINT_BTN_HOVER
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.backgroundColor = MINT_BTN
            }}
          >
            {isSendingOtp ? "Sending…" : "Generate OTP"}
          </button>
        </div>
      </div>

      <div>
        <p className={LABEL}>Verification code (OTP)</p>
        <InputOTP
          maxLength={6}
          value={otp}
          onChange={setOtp}
          disabled={isSubmitting}
          containerClassName="gap-2.5"
        >
          <InputOTPGroup className="flex gap-2.5">
            {Array.from({ length: 6 }).map((_, index) => (
              <InputOTPSlot
                key={index}
                index={index}
                className={cn(
                  "!h-11 !w-11 !rounded-lg !border !border-[#8FCBB0] !border-solid",
                  "!text-base !font-medium !text-[#0d0d0d]",
                  "first:!rounded-lg first:!border last:!rounded-lg last:!border",
                  "shadow-none ring-offset-0",
                  "data-[active=true]:!ring-2 data-[active=true]:!ring-[#8FCBB0]/35"
                )}
              />
            ))}
          </InputOTPGroup>
        </InputOTP>
        {draft.otpSent ? (
          <p className="mt-2 text-xs font-medium" style={{ color: MINT_BTN_HOVER }}>
            Verification code generated and sent to your email.
          </p>
        ) : null}
      </div>

      <div>
        <label htmlFor="signup-password" className={LABEL}>
          Password
        </label>
        <div className="relative">
          <input
            id="signup-password"
            type={showPassword ? "text" : "password"}
            placeholder="Min. 8 characters"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            disabled={isSubmitting}
            autoComplete="new-password"
            className={cn(FIELD, "pr-10")}
          />
          <button
            type="button"
            className="absolute right-3 top-1/2 -translate-y-1/2 text-[#6B7280] hover:text-[#374151]"
            onClick={() => setShowPassword((v) => !v)}
            aria-label={showPassword ? "Hide password" : "Show password"}
          >
            {showPassword ? <Eye className="h-4 w-4" /> : <EyeOff className="h-4 w-4" />}
          </button>
        </div>
      </div>

      <div className="flex items-start gap-2.5 pt-0.5">
        <Checkbox
          id="signup-privacy"
          checked={privacyAccepted}
          onCheckedChange={(value) => {
            setPrivacyAccepted(value === true)
            if (value === true) setPrivacyError("")
          }}
          className={cn(
            "mt-0.5 h-4 w-4 rounded border data-[state=checked]:border-[#7EC8A3] data-[state=checked]:bg-[#7EC8A3]",
            privacyError ? "border-2 border-red-500" : "border-[#D1D5DB]"
          )}
          disabled={isSubmitting}
        />
        <label
          htmlFor="signup-privacy"
          className="text-[13px] leading-snug"
          style={{ color: privacyError ? "rgb(239, 68, 68)" : "#6B7280" }}
        >
          By creating an account, you acknowledge and agree to the{" "}
          <Link
            to="/privacy-policy"
            className="font-medium hover:underline"
            style={{ color: privacyError ? "rgb(239, 68, 68)" : MINT_BTN }}
          >
            Privacy Policy
          </Link>
        </label>
      </div>
      {privacyError ? <p className="text-sm text-red-500">{privacyError}</p> : null}

      <button
        type="submit"
        disabled={isSubmitting}
        className="flex h-12 w-full items-center justify-center gap-2 rounded-xl text-[15px] font-semibold text-white transition-colors disabled:pointer-events-none disabled:opacity-60"
        style={{ backgroundColor: MINT_BTN }}
        onMouseEnter={(e) => {
          if (!isSubmitting) e.currentTarget.style.backgroundColor = MINT_BTN_HOVER
        }}
        onMouseLeave={(e) => {
          e.currentTarget.style.backgroundColor = MINT_BTN
        }}
      >
        {isSubmitting ? (
          <>
            <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
            Creating account…
          </>
        ) : (
          <>
            Sign up
            <ArrowRight className="h-4 w-4" />
          </>
        )}
      </button>

      <p className="text-center text-[13px] text-[#6B7280]">
        Already have an account?{" "}
        <Link to="/login" className="font-medium hover:underline" style={{ color: MINT_BTN }}>
          Sign in
        </Link>
      </p>
    </form>
  )
}
