"use client"

import { useNavigate } from "react-router-dom"
import leftPanelBg from "../../image 1.png"
import trueMeasureLoginPanelLogo from "@/src/assets/xerago-truemeasure-lockup.svg"
import { SignupAccountForm } from "@/components/auth/signup-account-form"
import { useWhiteLabel } from "@/components/white-label/provider"

function imgUrl(mod: string | { default?: string; src?: string }): string {
  if (typeof mod === "string") return mod
  return mod.default || mod.src || ""
}

/**
 * Standalone Sign up screen — same split layout as Login (brand panel + form).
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
      <div
        className="relative hidden items-center justify-center overflow-hidden pb-14 lg:flex lg:w-2/5"
        style={{
          backgroundImage: `url('${loginBackground || imgUrl(leftPanelBg)}')`,
          backgroundSize: "cover",
          backgroundPosition: "center",
          backgroundRepeat: "no-repeat",
        }}
      >
        <div
          className="pointer-events-none absolute right-0 top-0 h-80 w-80"
          style={{
            background:
              "radial-gradient(circle at top right, rgba(34, 197, 94, 0.3) 0%, transparent 65%)",
            filter: "blur(50px)",
            zIndex: 1,
          }}
        />
        <div
          className="pointer-events-none absolute bottom-0 left-0 h-80 w-80"
          style={{
            background:
              "radial-gradient(circle at bottom left, rgba(34, 197, 94, 0.3) 0%, transparent 65%)",
            filter: "blur(50px)",
            zIndex: 1,
          }}
        />
        <div className="relative z-10 text-center">
          <div className="mx-auto mb-4 flex max-w-full justify-center px-2">
            <img
              src={loginLogo}
              alt={`${displayBrand} — Digital measurement assurance`}
              className="h-auto w-full max-w-[min(100%,22rem)] object-contain"
              loading="eager"
              decoding="async"
            />
          </div>
        </div>
      </div>

      <div
        className="flex w-full items-center justify-center px-4 sm:px-6 lg:w-3/5 lg:px-8"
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
