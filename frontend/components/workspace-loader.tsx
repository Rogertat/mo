"use client"

import "@/components/onboarding/onboarding.css"

type WorkspaceLoaderRingProps = Readonly<{
  pct: number
  workingLabel?: string
  size?: number
}>

export function WorkspaceLoaderRing({
  pct,
  workingLabel = "Working",
  size = 148,
}: WorkspaceLoaderRingProps) {
  const clampedPct = Math.max(0, Math.min(100, Math.round(pct)))

  return (
    <div className="relative mx-auto" style={{ width: size, height: size }}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 148 148"
        fill="none"
        className="onboarding-spin absolute inset-0"
        aria-hidden
      >
        <circle cx="74" cy="74" r="64" stroke="var(--primary-50)" strokeWidth="2" />
        <circle
          cx="74"
          cy="74"
          r="64"
          className="onboarding-dash-loop"
          stroke="var(--primary)"
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray="110 292"
        />
      </svg>
      <svg
        width={size}
        height={size}
        viewBox="0 0 148 148"
        fill="none"
        className="onboarding-spin-rev absolute inset-0"
        aria-hidden
      >
        <circle
          cx="74"
          cy="74"
          r="46"
          stroke="var(--primary-200)"
          strokeWidth="1.5"
          strokeDasharray="5 11"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center gap-0.5">
        <span className="onboarding-mono text-[26px] font-medium text-primary">{clampedPct}%</span>
        <span className="onboarding-mono text-[10px] uppercase tracking-[0.1em] text-gray-400">
          {workingLabel}
        </span>
      </div>
    </div>
  )
}

type WorkspaceLoaderProps = Readonly<{
  title: string
  subtitle?: string
  pct: number
  workingLabel?: string
  ariaLabel?: string
  className?: string
}>

export function WorkspaceLoader({
  title,
  subtitle,
  pct,
  workingLabel,
  ariaLabel,
  className,
}: WorkspaceLoaderProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-label={ariaLabel ?? title}
      className={`flex flex-col items-center justify-center px-6 py-20 text-center ${className ?? ""}`}
    >
      <WorkspaceLoaderRing pct={pct} workingLabel={workingLabel} />
      <h2 className="mt-9 text-[23px] font-semibold tracking-tight text-gray-900">{title}</h2>
      {subtitle ? <p className="mt-2 text-[14.5px] text-gray-500">{subtitle}</p> : null}
    </div>
  )
}
