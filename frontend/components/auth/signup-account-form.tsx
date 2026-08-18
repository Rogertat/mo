"use client"

import { useEffect, useState } from "react"
import { Link } from "react-router-dom"
import {
  ArrowRight,
  Building2,
  Eye,
  EyeOff,
  Info,
  Lock,
  Mail,
  User,
} from "lucide-react"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Checkbox } from "@/components/ui/checkbox"
import { InputOTP, InputOTPGroup, InputOTPSlot } from "@/components/ui/input-otp"
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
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

const BRAND = "#1B8A4A"
const BRAND_HOVER = "#166F3C"
const LABEL = "mb-1.5 block text-[13px] font-medium leading-none text-[#3D4F5F]"
const FIELD =
  "h-11 w-full rounded-md border border-[#D5DDE3] bg-white py-2.5 pl-10 pr-3 text-sm text-[#0d0d0d] outline-none transition-colors placeholder:text-[#9CA3AF] focus:border-[#1B8A4A] focus:ring-2 focus:ring-[#1B8A4A]/15 disabled:cursor-not-allowed disabled:opacity-50"
const ORG_NAME_MAX = 50
const RESEND_SECONDS = 45

function formatResendClock(seconds: number): string {
  const mm = String(Math.floor(seconds / 60)).padStart(2, "0")
  const ss = String(seconds % 60).padStart(2, "0")
  return `${mm}:${ss}`
}

function FieldHint({
  htmlFor,
  label,
  tooltip,
}: Readonly<{ htmlFor: string; label: string; tooltip: string }>) {
  return (
    <div className="mb-1.5 flex items-center gap-1.5">
      <label htmlFor={htmlFor} className="text-[13px] font-medium leading-none text-[#3D4F5F]">
        {label}
      </label>
      <Tooltip>
        <TooltipTrigger asChild>
          <button
            type="button"
            className="inline-flex text-[#9CA3AF] hover:text-[#6B7280]"
            aria-label={`${label} help`}
          >
            <Info className="h-3.5 w-3.5" />
          </button>
        </TooltipTrigger>
        <TooltipContent side="top" className="max-w-xs text-xs">
          {tooltip}
        </TooltipContent>
      </Tooltip>
    </div>
  )
}

/**
 * Sign up form — split-screen reference with icons and OTP resend.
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
  const [resendIn, setResendIn] = useState(0)

  useEffect(() => {
    if (resendIn <= 0) return
    const timer = window.setTimeout(() => setResendIn((value) => value - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [resendIn])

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
      setResendIn(RESEND_SECONDS)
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
    <TooltipProvider delayDuration={200}>
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-[460px] space-y-5"
        style={{ fontFamily: "Inter, sans-serif" }}
      >
        <div>
          <h1 className="text-[26px] font-bold leading-tight tracking-tight text-[#12263A]">
            Create your {productName} account
          </h1>
          <p className="mt-1.5 text-[14px] text-[#6B7C8A]">
            Let&apos;s get you started. Just a few details to set up your account.
          </p>
        </div>

        {error ? (
          <Alert variant="error">
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        ) : null}

        <div>
          <FieldHint
            htmlFor="signup-org"
            label="Organization name"
            tooltip="This name identifies your workspace across TrueMeasure."
          />
          <div className="relative">
            <Building2 className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9CA3AF]" />
            <input
              id="signup-org"
              placeholder="Acme Marketing"
              maxLength={ORG_NAME_MAX}
              value={draft.organizationName}
              onChange={(e) => updateDraft({ organizationName: e.target.value.slice(0, ORG_NAME_MAX) })}
              disabled={isSubmitting}
              className={FIELD}
            />
          </div>
          <div className="mt-1.5 flex items-center justify-between text-[12px] text-[#8A96A3]">
            <span>This will be your workspace name</span>
            <span>
              {draft.organizationName.length} / {ORG_NAME_MAX}
            </span>
          </div>
        </div>

        <div>
          <FieldHint
            htmlFor="signup-name"
            label="Your name"
            tooltip="Use the name that will appear on your account and in the workspace."
          />
          <div className="relative">
            <User className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9CA3AF]" />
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
          <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2.5">
            <div className="relative min-w-0">
              <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9CA3AF]" />
              <input
                id="signup-email"
                type="email"
                placeholder="you@company.com"
                value={draft.email}
                onChange={(e) => {
                  updateDraft({ email: e.target.value, otpSent: false })
                  setResendIn(0)
                }}
                disabled={isSubmitting}
                className={cn(FIELD, "min-w-0")}
              />
            </div>
            <button
              type="button"
              onClick={handleSendOtp}
              disabled={isSendingOtp || isSubmitting || resendIn > 0}
              className="inline-flex h-11 shrink-0 items-center justify-center self-center rounded-md border bg-white px-4 text-sm font-semibold leading-none transition-colors disabled:pointer-events-none disabled:opacity-60"
              style={{ borderColor: BRAND, color: BRAND }}
            >
              {isSendingOtp ? "Sending…" : "Send OTP"}
            </button>
          </div>
          <p className="mt-1.5 text-[12px] text-[#8A96A3]">
            We&apos;ll send a 6-digit verification code to this email.
          </p>
        </div>

        <div>
          <p className={LABEL}>Verification code (OTP)</p>
          <div className="flex flex-nowrap items-center gap-3">
            <InputOTP
              maxLength={6}
              value={otp}
              onChange={setOtp}
              disabled={isSubmitting}
              containerClassName="w-auto shrink-0 gap-2"
            >
              <InputOTPGroup className="flex gap-2">
                {Array.from({ length: 6 }).map((_, index) => (
                  <InputOTPSlot
                    key={index}
                    index={index}
                    className={cn(
                      "!h-11 !w-11 !rounded-md !border !border-[#D5DDE3] !border-solid",
                      "!text-base !font-medium !text-[#0d0d0d]",
                      "first:!rounded-md first:!border last:!rounded-md last:!border",
                      "shadow-none ring-offset-0",
                      "data-[active=true]:!ring-2 data-[active=true]:!ring-[#1B8A4A]/30 data-[active=true]:!border-[#1B8A4A]"
                    )}
                  />
                ))}
              </InputOTPGroup>
            </InputOTP>
            <div className="ml-auto shrink-0 whitespace-nowrap text-right">
              {resendIn > 0 ? (
                <span className="text-[13px] font-medium" style={{ color: BRAND }}>
                  Resend in {formatResendClock(resendIn)}
                </span>
              ) : (
                <button
                  type="button"
                  onClick={handleSendOtp}
                  disabled={isSendingOtp || isSubmitting}
                  className="text-[13px] font-medium hover:underline disabled:opacity-60"
                  style={{ color: BRAND }}
                >
                  {isSendingOtp ? "Sending…" : "Resend code"}
                </button>
              )}
            </div>
          </div>
        </div>

        <div>
          <label htmlFor="signup-password" className={LABEL}>
            Password
          </label>
          <div className="relative">
            <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9CA3AF]" />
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
              "mt-0.5 h-4 w-4 rounded border data-[state=checked]:border-[#1B8A4A] data-[state=checked]:bg-[#1B8A4A]",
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
              style={{ color: privacyError ? "rgb(239, 68, 68)" : BRAND }}
            >
              Privacy Policy
            </Link>{" "}
            and{" "}
            <Link
              to="/privacy-policy"
              className="font-medium hover:underline"
              style={{ color: privacyError ? "rgb(239, 68, 68)" : BRAND }}
            >
              Terms of Service
            </Link>
            .
          </label>
        </div>
        {privacyError ? <p className="text-sm text-red-500">{privacyError}</p> : null}

        <button
          type="submit"
          disabled={isSubmitting}
          className="flex h-12 w-full items-center justify-center gap-2 rounded-xl text-[15px] font-semibold text-white transition-colors disabled:pointer-events-none disabled:opacity-60"
          style={{ backgroundColor: BRAND }}
          onMouseEnter={(e) => {
            if (!isSubmitting) e.currentTarget.style.backgroundColor = BRAND_HOVER
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.backgroundColor = BRAND
          }}
        >
          {isSubmitting ? (
            <>
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
              Creating account…
            </>
          ) : (
            <>
              Create account
              <ArrowRight className="h-4 w-4" />
            </>
          )}
        </button>

        <div className="flex items-center gap-3">
          <div className="h-px flex-1 bg-[#E5E7EB]" />
          <span className="text-[11px] font-medium uppercase tracking-wide text-[#9CA3AF]">OR</span>
          <div className="h-px flex-1 bg-[#E5E7EB]" />
        </div>

        <p className="text-center text-[13px] text-[#6B7280]">
          Already have an account?{" "}
          <Link to="/login" className="font-medium hover:underline" style={{ color: BRAND }}>
            Sign in
          </Link>
        </p>
      </form>
    </TooltipProvider>
  )
}
