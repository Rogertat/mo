"use client"

import { useCallback, useEffect, useState } from "react"
import { Eye, EyeOff } from "lucide-react"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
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

export type OnboardingAccountActions = {
  submit: () => Promise<boolean>
}

type OnboardingAccountStepProps = Readonly<{
  onAccountCreated: () => void
  onBindActions?: (actions: OnboardingAccountActions) => void
}>

export function OnboardingAccountStep({ onAccountCreated, onBindActions }: OnboardingAccountStepProps) {
  const [draft, setDraft] = useState<OnboardingAccountDraft>(() => loadAccountDraft())
  const [otp, setOtp] = useState("")
  const [password, setPassword] = useState("")
  const [confirmPassword, setConfirmPassword] = useState("")
  const [showPassword, setShowPassword] = useState(false)
  const [showConfirmPassword, setShowConfirmPassword] = useState(false)
  const [message, setMessage] = useState("")
  const [error, setError] = useState("")
  const [isSendingOtp, setIsSendingOtp] = useState(false)
  const [isSubmitting, setIsSubmitting] = useState(false)

  useEffect(() => {
    saveAccountDraft(draft)
  }, [draft])

  const updateDraft = (patch: Partial<OnboardingAccountDraft>) => {
    setDraft((prev) => ({ ...prev, ...patch }))
  }

  const handleSendOtp = async () => {
    setError("")
    setMessage("")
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
      setMessage("Verification code generated and sent to your email.")
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to send OTP")
    } finally {
      setIsSendingOtp(false)
    }
  }

  const handleSubmit = useCallback(async (): Promise<boolean> => {
    setError("")
    setMessage("")

    if (!draft.organizationName.trim()) {
      setError("Organization name is required.")
      return false
    }
    if (!draft.name.trim()) {
      setError("Your name is required.")
      return false
    }
    if (!draft.email.trim()) {
      setError("Work email is required.")
      return false
    }
    if (!isAllowedOrganizationEmail(draft.email)) {
      setError("Please use your organization email. Personal/free email providers are not allowed.")
      return false
    }
    if (!/^\d{6}$/.test(otp)) {
      setError("Enter the 6-digit verification code.")
      return false
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.")
      return false
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.")
      return false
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
      onAccountCreated()
      return true
    } catch (err) {
      setError(err instanceof Error ? err.message : "Account creation failed")
      return false
    } finally {
      setIsSubmitting(false)
    }
  }, [
    confirmPassword,
    draft.email,
    draft.name,
    draft.organizationName,
    onAccountCreated,
    otp,
    password,
  ])

  useEffect(() => {
    onBindActions?.({ submit: handleSubmit })
  }, [handleSubmit, onBindActions])

  return (
    <div className="space-y-6">
      <div className="space-y-2">
        <h2 className="font-['Space_Grotesk',sans-serif] text-xl font-bold text-foreground">
          Create your account
        </h2>
        <p className="text-sm text-muted-foreground">
          Set up your admin credentials for first-time access. Use your work email and choose a secure password to continue.
        </p>
      </div>

      {message ? (
        <Alert className="border-emerald-200 bg-emerald-50 text-emerald-800">
          <AlertDescription>{message}</AlertDescription>
        </Alert>
      ) : null}
      {error ? (
        <Alert variant="error">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="organizationName">
            Organization name <span className="text-destructive">*</span>
          </Label>
          <Input
            id="organizationName"
            placeholder="Acme Marketing"
            value={draft.organizationName}
            onChange={(e) => updateDraft({ organizationName: e.target.value })}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="name">
            Your name <span className="text-destructive">*</span>
          </Label>
          <Input
            id="name"
            placeholder="Jane Smith"
            value={draft.name}
            onChange={(e) => updateDraft({ name: e.target.value })}
          />
        </div>
        <div className="space-y-2 md:col-span-2">
          <Label htmlFor="email">
            Work email <span className="text-destructive">*</span>
          </Label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Input
              id="email"
              type="email"
              placeholder="jane@company.com"
              className="flex-1"
              value={draft.email}
              onChange={(e) => updateDraft({ email: e.target.value, otpSent: false })}
            />
            <Button
              type="button"
              className="shrink-0 bg-emerald-600 hover:bg-emerald-700"
              onClick={handleSendOtp}
              disabled={isSendingOtp || isSubmitting}
            >
              {isSendingOtp ? "Sending…" : "Generate OTP"}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">
            Business email required. Personal accounts are not allowed.
          </p>
        </div>
        <div className="space-y-2 md:col-span-2">
          <Label>
            Verification code (OTP) <span className="text-destructive">*</span>
          </Label>
          <InputOTP maxLength={6} value={otp} onChange={setOtp} disabled={isSubmitting}>
            <InputOTPGroup>
              {Array.from({ length: 6 }).map((_, index) => (
                <InputOTPSlot key={index} index={index} />
              ))}
            </InputOTPGroup>
          </InputOTP>
          {draft.otpSent ? (
            <p className="text-xs font-medium text-emerald-600">
              Verification code generated and sent to your email.
            </p>
          ) : null}
        </div>
        <div className="space-y-2 md:col-span-2">
          <Label htmlFor="password">
            Password <span className="text-destructive">*</span>
          </Label>
          <div className="relative">
            <Input
              id="password"
              type={showPassword ? "text" : "password"}
              placeholder="Min. 8 characters"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="pr-10"
              disabled={isSubmitting}
            />
            <button
              type="button"
              className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground"
              onClick={() => setShowPassword((v) => !v)}
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </div>
        <div className="space-y-2 md:col-span-2">
          <Label htmlFor="confirmPassword">
            Confirm password <span className="text-destructive">*</span>
          </Label>
          <div className="relative">
            <Input
              id="confirmPassword"
              type={showConfirmPassword ? "text" : "password"}
              placeholder="Re-enter password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="pr-10"
              disabled={isSubmitting}
            />
            <button
              type="button"
              className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground"
              onClick={() => setShowConfirmPassword((v) => !v)}
              aria-label={showConfirmPassword ? "Hide password" : "Show password"}
            >
              {showConfirmPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </div>
      </div>

      <Alert className="border-blue-200 bg-blue-50 text-blue-900">
        <AlertDescription className="text-sm">
          By creating an account, you agree to the TrueMeasure terms of use and privacy policy.
        </AlertDescription>
      </Alert>
    </div>
  )
}
