"use client"

import { cn } from "@/lib/utils"
import type { AuditType } from "@/lib/audit-api"
import { AUDIT_PLATFORM_LABELS } from "@/lib/audit-multi-platform"
import {
  AUDIT_WIZARD_TOOL_CATALOG,
  GTM_GA4_WIZARD_TOOL_ID,
  type AuditWizardToolDefinition,
} from "@/lib/audit-wizard-tools"

const ICON_SIZES = {
  sm: {
    box: "h-6 w-6",
    text: "h-6 w-6 text-[9px]",
    dualGap: "gap-1",
  },
  md: {
    box: "h-8 w-8",
    text: "h-8 w-8 text-[10px]",
    dualGap: "gap-1.5",
  },
} as const

const PLATFORM_ICON_SRC: Partial<Record<AuditType, string>> = {
  aep_websdk: "/icons/platforms/aep.png",
  adobe_launch: "/icons/platforms/adobe.png",
  gtm: "/icons/platforms/gtm.png",
}

function normalizePlatformKey(platform: string): AuditType | null {
  const value = String(platform ?? "").trim().toLowerCase()
  if (!value) return null
  if (value === "gtm" || value === "ga4" || value.includes("google tag")) return "gtm"
  if (value === "adobe_launch" || value === "launch" || value === "adobe" || value.includes("adobe launch")) {
    return "adobe_launch"
  }
  if (
    value === "aep_websdk" ||
    value === "aep" ||
    value.includes("aep web sdk") ||
    value.includes("adobe experience platform") ||
    value.includes("experience platform web sdk") ||
    value.includes("adobe web sdk")
  ) {
    return "aep_websdk"
  }
  return null
}

export function wizardToolForAuditType(platform: string): AuditWizardToolDefinition | null {
  const normalized = normalizePlatformKey(platform)
  if (!normalized) return null
  if (normalized === "gtm") {
    return AUDIT_WIZARD_TOOL_CATALOG.find((tool) => tool.id === GTM_GA4_WIZARD_TOOL_ID) ?? null
  }
  if (normalized === "adobe_launch") {
    return AUDIT_WIZARD_TOOL_CATALOG.find((tool) => tool.id === "adobe_analytics") ?? null
  }
  if (normalized === "aep_websdk") {
    return AUDIT_WIZARD_TOOL_CATALOG.find((tool) => tool.id === "aep_websdk") ?? null
  }
  return AUDIT_WIZARD_TOOL_CATALOG.find((tool) => tool.auditType === normalized) ?? null
}

type AuditPlatformIconProps = {
  readonly platform: string
  readonly size?: keyof typeof ICON_SIZES
  readonly className?: string
  readonly title?: string
  /** When false, GTM renders without the paired GA4 badge. Default true. */
  readonly showGa4Pair?: boolean
}

function PlatformBrandImage({
  src,
  label,
  sizeClass,
  className,
}: Readonly<{
  src: string
  label: string
  sizeClass: string
  className?: string
}>) {
  return (
    <img
      src={src}
      alt={label}
      title={label}
      className={cn(
        "inline-block shrink-0 rounded-[4px] object-contain",
        sizeClass,
        className
      )}
      draggable={false}
    />
  )
}

export function AuditPlatformIcon({
  platform,
  size = "md",
  className,
  title,
  showGa4Pair = true,
}: AuditPlatformIconProps) {
  const normalized = normalizePlatformKey(platform)
  const label =
    title ??
    ((normalized ? AUDIT_PLATFORM_LABELS[normalized] : String(platform || "").trim()) || "Platform")
  const sizing = ICON_SIZES[size]
  const brandSrc = normalized ? PLATFORM_ICON_SRC[normalized] : undefined

  if (normalized === "gtm" && brandSrc) {
    return (
      <div
        className={cn("inline-flex items-center justify-center", sizing.dualGap, className)}
        title={label}
        aria-label={label}
      >
        <PlatformBrandImage src={brandSrc} label="GTM" sizeClass={sizing.box} />
        {showGa4Pair ? (
          <div
            className={cn(
              "flex items-center justify-center rounded-md bg-[#E37400] font-bold text-white",
              sizing.text
            )}
          >
            GA4
          </div>
        ) : null}
      </div>
    )
  }

  if (brandSrc) {
    return (
      <PlatformBrandImage
        src={brandSrc}
        label={label}
        sizeClass={sizing.box}
        className={className}
      />
    )
  }

  const tool = wizardToolForAuditType(platform)
  if (!tool) {
    return <span className="text-[#9AA0A6]">—</span>
  }

  return (
    <div
      className={cn(
        "inline-flex items-center justify-center rounded-md font-bold",
        tool.iconClassName,
        sizing.text,
        className
      )}
      title={label}
      aria-label={label}
    >
      {tool.iconLabel}
    </div>
  )
}
