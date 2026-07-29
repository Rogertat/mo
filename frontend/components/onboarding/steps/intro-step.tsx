"use client"

import { ONBOARDING_FEATURE_CARDS } from "@/lib/onboarding/constants"
import { Badge } from "@/components/ui/badge"
import { Card, CardContent } from "@/components/ui/card"

export function OnboardingIntroStep() {
  return (
    <div className="space-y-6">
      <div className="space-y-2 text-center">
        <h2 className="font-['Space_Grotesk',sans-serif] text-2xl font-bold tracking-tight text-foreground">
          Welcome to TrueMeasure
        </h2>
        <p className="mx-auto max-w-xl text-sm text-muted-foreground">
          Digital measurement assurance — audit, heal, and govern your analytics implementations from one place.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
        {ONBOARDING_FEATURE_CARDS.map((card) => (
          <Card key={card.title} className="border-border shadow-sm hover:shadow-md transition-shadow">
            <CardContent className="space-y-3 p-6">
              <h3 className="text-[15px] font-semibold text-foreground">{card.title}</h3>
              <p className="text-[13px] leading-relaxed text-muted-foreground">{card.description}</p>
              <div className="flex flex-wrap gap-1.5">
                {card.tags.map((tag) => (
                  <Badge key={tag} variant="secondary" className="text-[11px] font-normal">
                    {tag}
                  </Badge>
                ))}
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  )
}
