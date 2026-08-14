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
          <h2 className="text-xl font-semibold tracking-tight text-gray-900">Configure audit</h2>
          {diagnosingDomain ? (
            <p className="mt-1 text-sm text-gray-500">Diagnosing {diagnosingDomain}</p>
          ) : null}
        </div>
        <AuditConfigWizardStepper activePhase={activePhase} className="shrink-0" />
      </div>
    </div>
  )
}
