"use client"

import { AuditConfigWizardStepper, type AuditConfigWizardPhase } from "@/components/ui/audit-config-wizard-stepper"

type AuditConfigWizardHeaderProps = {
  readonly diagnosingDomain?: string
  readonly activePhase: AuditConfigWizardPhase
}

export function AuditConfigWizardHeader({
  diagnosingDomain,
  activePhase,
}: AuditConfigWizardHeaderProps) {
  return (
    <div className="space-y-5 border-b border-gray-100 pb-5 pr-12">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
        <div className="min-w-0">
          {diagnosingDomain ? (
            <h2 className="text-xl font-bold tracking-tight text-[#202124] sm:text-2xl">
              Diagnosing {diagnosingDomain}
            </h2>
          ) : null}
        </div>
        <AuditConfigWizardStepper activePhase={activePhase} className="shrink-0" />
      </div>
    </div>
  )
}
