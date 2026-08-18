"use client"

import { useNavigate } from "react-router-dom"
import trueMeasureLoginPanelLogo from "@/src/assets/xerago-truemeasure-lockup.svg"
import { AuthBrandPanel } from "@/components/auth/auth-brand-panel"
import { SignupAccountForm } from "@/components/auth/signup-account-form"
import { useWhiteLabel } from "@/components/white-label/provider"

/**
 * Standalone Sign up screen — marketing panel + account form.
 * Completing signup continues into onboarding (Platforms → Configure → Review).
 */
export function SignupPage() {
  const navigate = useNavigate()
  const { brandName, productName, assetUrl } = useWhiteLabel()
  const displayBrand = productName ?? brandName ?? "TrueMeasure"
  const loginLogo =
    assetUrl("login_logo") || assetUrl("logo") || trueMeasureLoginPanelLogo
  const loginBackground = assetUrl("login_background")

  return (
    <div
      className="flex min-h-screen"
      style={{ fontFamily: "'Space Grotesk', sans-serif" }}
    >
      <AuthBrandPanel
        loginBackground={loginBackground}
        loginLogo={loginLogo}
        displayBrand={displayBrand}
      />

      <div
        className="flex w-full items-center justify-center overflow-y-auto px-4 sm:px-8 lg:w-[60%] lg:px-16"
        style={{ backgroundColor: "#ffffff" }}
      >
        <SignupAccountForm
          productName={displayBrand}
          onSuccess={() => navigate("/onboarding?step=1", { replace: true })}
        />
      </div>
    </div>
  )
}

export default SignupPage
