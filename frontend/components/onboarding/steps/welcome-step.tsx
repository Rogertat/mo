"use client"

import {
  Activity,
  CalendarClock,
  CheckCircle2,
  Gauge,
  GitBranch,
  Layers,
  Link2,
  ShieldCheck,
  Wrench,
  type LucideIcon,
} from "lucide-react"
import { ONBOARDING_FEATURE_CARDS } from "@/lib/onboarding/constants"
import { getStoredUser } from "@/lib/auth"
import { loadAccountDraft } from "@/lib/onboarding/state"
import { useWhiteLabel } from "@/components/white-label/provider"
import { cn } from "@/lib/utils"

const FEATURE_ICONS: LucideIcon[] = [
  Gauge,
  Wrench,
  Layers,
  Link2,
  ShieldCheck,
  Activity,
  CalendarClock,
  CheckCircle2,
  GitBranch,
]

function resolveWelcomeName(): string {
  const stored = getStoredUser()
  const fromUser = String(stored?.name || "").trim()
  if (fromUser) {
    const first = fromUser.split(/\s+/)[0]
    return first || fromUser
  }
  const draft = loadAccountDraft()
  const fromDraft = String(draft.name || "").trim()
  if (fromDraft) {
    const first = fromDraft.split(/\s+/)[0]
    return first || fromDraft
  }
  return "there"
}

/**
 * Post-signup Welcome — personalized greeting + TrueMeasure capability grid.
 */
export function OnboardingWelcomeStep() {
  const { productName, brandName } = useWhiteLabel()
  const displayProduct = productName || brandName || "TrueMeasure"
  const firstName = resolveWelcomeName()

  return (
    <div className="mx-auto max-w-5xl space-y-8">
      <div className="space-y-2 text-center">
        <h1 className="text-2xl font-bold tracking-tight text-[#0B1B2B] sm:text-3xl">
          Welcome{" "}
          <span className="text-[#249E5E]">{firstName}</span> to {displayProduct}
        </h1>
        <p className="text-sm text-muted-foreground sm:text-base">
          Digital Measurement Assurance
        </p>
      </div>

      <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {ONBOARDING_FEATURE_CARDS.map((card, index) => {
          const Icon = FEATURE_ICONS[index] ?? Layers
          return (
            <li
              key={card.title}
              className="flex flex-col rounded-xl border border-border bg-white p-4 shadow-sm"
            >
              <div className="mb-2 flex items-center gap-2.5">
                <span
                  className={cn(
                    "flex h-8 w-8 items-center justify-center rounded-lg",
                    card.tone.iconBg,
                    card.tone.iconText
                  )}
                >
                  <Icon className="h-4 w-4" aria-hidden />
                </span>
                <h2 className="text-sm font-semibold text-[#0B1B2B]">{card.title}</h2>
              </div>
              <p className="mb-3 flex-1 text-xs leading-relaxed text-muted-foreground">
                {card.description}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {card.tags.map((tag) => (
                  <span
                    key={tag}
                    className={cn(
                      "rounded-full px-2 py-0.5 text-[10px] font-medium",
                      card.tone.pillBg,
                      card.tone.pillText
                    )}
                  >
                    {tag}
                  </span>
                ))}
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
