"use client"

import { Lock, ShieldCheck, TrendingUp } from "lucide-react"
import leftPanelBg from "../../image 1.png"
import asset1Logo from "../../Asset 1 1.png"
import asset2Logo from "../../Asset 2 1.png"
import frame8028Logo from "../../Frame 8028.png"
import gdprLogo from "../../gdpr-compliant 1.png"
import group27Logo from "../../Group 27.png"
import image121Logo from "../../image 121.png"
import image124Logo from "../../image 124.png"
import owaspLogo from "../../OWASP_black_logo 1.png"

function imgUrl(mod: string | { default?: string; src?: string }): string {
  if (typeof mod === "string") return mod
  return mod.default ?? mod.src ?? ""
}

const COMPLIANCE_LOGOS = [
  { src: imgUrl(asset1Logo), alt: "SOC 2" },
  { src: imgUrl(asset2Logo), alt: "ISO" },
  { src: imgUrl(frame8028Logo), alt: "HIPAA" },
  { src: imgUrl(gdprLogo), alt: "GDPR compliant" },
  { src: imgUrl(group27Logo), alt: "Compliance badge" },
  { src: imgUrl(image121Logo), alt: "Security badge" },
  { src: imgUrl(image124Logo), alt: "Trust badge" },
  { src: imgUrl(owaspLogo), alt: "OWASP" },
] as const

const FEATURES = [
  {
    title: "Trust & Compliance",
    description: "Ensure data governance and stay audit-ready with automated controls.",
    Icon: ShieldCheck,
  },
  {
    title: "Data Accuracy",
    description: "Detect issues early and maintain high-quality data.",
    Icon: TrendingUp,
  },
  {
    title: "Enterprise Security",
    description: "Built with enterprise-grade security and role-based access.",
    Icon: Lock,
  },
] as const

type AuthBrandPanelProps = Readonly<{
  loginBackground?: string | null
  loginLogo: string
  displayBrand: string
  hideFeatures?: boolean
}>

/**
 * Shared marketing column for login and signup — headline, features, compliance.
 */
export function AuthBrandPanel({
  loginBackground,
  loginLogo,
  displayBrand,
  hideFeatures = false,
}: AuthBrandPanelProps) {
  return (
    <div
      className="relative hidden flex-col items-center overflow-hidden px-12 py-12 text-center lg:flex lg:w-[40%]"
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
            "radial-gradient(circle at top right, rgba(34, 197, 94, 0.28) 0%, transparent 65%)",
          filter: "blur(50px)",
        }}
      />
      <div
        className="pointer-events-none absolute bottom-0 left-0 h-80 w-80"
        style={{
          background:
            "radial-gradient(circle at bottom left, rgba(34, 197, 94, 0.28) 0%, transparent 65%)",
          filter: "blur(50px)",
        }}
      />

      <div className={`relative z-10 flex w-full justify-center${hideFeatures ? ' flex-1 items-center' : ''}`}>
        <img
          src={loginLogo}
          alt={`${displayBrand} — Digital measurement assurance`}
          className="h-auto w-full max-w-[22rem] object-contain"
          loading="eager"
          decoding="async"
        />
      </div>

      {!hideFeatures && (
        <div className="relative z-10 mx-auto flex w-full max-w-[26rem] flex-1 flex-col items-center justify-center text-center">
          <h2
            className="text-[34px] font-bold leading-[1.18] tracking-tight"
            style={{ fontFamily: "Inter, sans-serif" }}
          >
            <span style={{ color: "#1B8A4A" }}>Measure with confidence.</span>
            <br />
            <span style={{ color: "#12263A" }}>Grow with clarity.</span>
          </h2>
          <p
            className="mt-4 text-[14.5px] leading-relaxed"
            style={{ color: "#3D4F5F", fontFamily: "Inter, sans-serif" }}
          >
            {displayBrand} automates tag lifecycle governance so your measurement
            stays accurate, compliant, and ready to scale.
          </p>

          <ul className="mx-auto mt-10 w-fit space-y-5 text-left">
            {FEATURES.map(({ title, description, Icon }) => (
              <li key={title} className="flex items-start gap-3.5">
                <span
                  className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl"
                  style={{ backgroundColor: "rgba(27, 138, 74, 0.14)" }}
                >
                  <Icon className="h-[18px] w-[18px]" style={{ color: "#1B8A4A" }} />
                </span>
                <span className="min-w-0 max-w-[16.5rem]">
                  <span
                    className="block text-[15px] font-semibold"
                    style={{ color: "#12263A", fontFamily: "Inter, sans-serif" }}
                  >
                    {title}
                  </span>
                  <span
                    className="mt-0.5 block text-[13px] leading-snug"
                    style={{ color: "#6B7C8A", fontFamily: "Inter, sans-serif" }}
                  >
                    {description}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {!hideFeatures && (
        <div className="relative z-10 mt-auto w-full pt-12 text-center">
          <p
            className="mb-3 text-[11px] font-semibold uppercase tracking-[0.12em]"
            style={{ color: "rgba(26, 107, 67, 0.7)", fontFamily: "Inter, sans-serif" }}
          >
            Built on trust, backed by compliance
          </p>
          <div
            className="flex flex-wrap items-center justify-center gap-x-5 gap-y-3"
            aria-label="Compliance and security badges"
          >
            {COMPLIANCE_LOGOS.map((logo) => (
              <img
                key={logo.alt + logo.src}
                src={logo.src}
                alt={logo.alt}
                className="h-7 w-auto object-contain opacity-90"
                loading="lazy"
                decoding="async"
              />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
