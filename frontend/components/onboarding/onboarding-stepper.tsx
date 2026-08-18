"use client"

import { ONBOARDING_STEPS, type OnboardingStepId } from "@/lib/onboarding/constants"

type OnboardingStepperProps = Readonly<{
  currentStep: OnboardingStepId
}>

const TRACK = { start: 14, end: 1146, y: 20, length: 1132 }

function nodeX(index: number, count: number): number {
  if (count <= 1) return TRACK.start
  return TRACK.start + (TRACK.length * index) / (count - 1)
}

function checkPath(cx: number): string {
  return `M${cx - 5} 20.5l3.8 3.8 8-8.5`
}

function nodeAlign(index: number, count: number): "left" | "center" | "right" {
  if (index === 0) return "left"
  if (index === count - 1) return "right"
  return "center"
}

export function OnboardingStepper({ currentStep }: OnboardingStepperProps) {
  const count = ONBOARDING_STEPS.length
  const progress = (currentStep - 1) / Math.max(count - 1, 1)
  const dashOffset = TRACK.length * (1 - progress)

  return (
    <nav aria-label="Onboarding progress">
      <svg
        viewBox="0 0 1160 40"
        width="100%"
        height="40"
        fill="none"
        aria-hidden
        style={{ display: "block", overflow: "visible" }}
      >
        <path
          d={`M${TRACK.start} ${TRACK.y} H${TRACK.end}`}
          stroke="rgba(255,255,255,.28)"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
        <path
          d={`M${TRACK.start} ${TRACK.y} H${TRACK.end}`}
          stroke="#FFFFFF"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeDasharray={TRACK.length}
          strokeDashoffset={dashOffset}
          style={{ transition: "stroke-dashoffset .85s cubic-bezier(.33,1,.68,1)" }}
        />
        {ONBOARDING_STEPS.map((step, index) => {
          const x = nodeX(index, count)
          const done = step.id < currentStep
          const active = step.id === currentStep
          const fill = done || active ? "#FFFFFF" : "var(--primary)"
          const stroke = done || active ? "#FFFFFF" : "rgba(255,255,255,.45)"
          return (
            <g key={step.id}>
              {active ? (
                <circle
                  cx={x}
                  cy={TRACK.y}
                  r="13"
                  fill="#FFFFFF"
                  className="onboarding-head-glow"
                  style={{ transformOrigin: `${x}px ${TRACK.y}px` }}
                />
              ) : null}
              <circle
                cx={x}
                cy={TRACK.y}
                r="12"
                fill={fill}
                stroke={stroke}
                strokeWidth="2.5"
                style={{ transition: "fill .45s ease, stroke .45s ease" }}
              />
              {done ? (
                <path
                  d={checkPath(x)}
                  stroke="var(--primary)"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              ) : null}
              {active ? <circle cx={x} cy={TRACK.y} r="4" fill="var(--primary)" /> : null}
              {!done && !active ? (
                <text
                  x={x}
                  y="24.5"
                  textAnchor="middle"
                  fill="rgba(255,255,255,.7)"
                  style={{ fontFamily: "var(--font-sans)", fontSize: 11, fontWeight: 600 }}
                >
                  {step.id}
                </text>
              ) : null}
            </g>
          )
        })}
      </svg>

      <div className="mt-3.5 flex justify-between">
        {ONBOARDING_STEPS.map((step, index) => {
          const done = step.id < currentStep
          const active = step.id === currentStep
          const align = nodeAlign(index, count)
          const labelColor = done || active ? "#FFFFFF" : "rgba(255,255,255,.55)"
          const statusColor = done || active ? "var(--primary-50)" : "rgba(255,255,255,.45)"
          const status = (() => {
            if (done) return "Completed"
            if (active) return "In Progress"
            return "Pending"
          })()
          return (
            <div key={step.id} className="min-w-0 flex-1" style={{ textAlign: align }}>
              <div
                className="whitespace-nowrap text-sm font-semibold"
                style={{ color: labelColor }}
              >
                {step.label}
              </div>
              <div
                className="onboarding-mono mt-1.5 whitespace-nowrap text-[11px] uppercase tracking-[0.04em]"
                style={{ color: statusColor }}
              >
                {status}
              </div>
            </div>
          )
        })}
      </div>
    </nav>
  )
}
