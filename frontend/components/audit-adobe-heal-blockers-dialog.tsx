"use client"

import * as React from "react"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Checkbox } from "@/components/ui/checkbox"
import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react"
import type {
  AdobeHealValidationCheck,
  AdobeHealValidationResult,
} from "@/lib/audit-adobe-heal-validation"

type AuditAdobeHealBlockersDialogProps = Readonly<{
  open: boolean
  validation: AdobeHealValidationResult | null
  onOpenChange: (open: boolean) => void
  onProceed: (defineGoalsContractConfirmed: boolean) => void
  /** Used for platform-specific copy (Launch / GTM / AEP). */
  deployPlatform?: string
}>

function platformHealLabel(platform?: string): string {
  const normalized = String(platform ?? "").trim().toLowerCase()
  if (normalized === "gtm") return "GTM"
  if (normalized === "aep_websdk") return "AEP Web SDK"
  return "Adobe Launch"
}

function BlockerSection({
  title,
  description,
  checks,
  emptyMessage,
}: Readonly<{
  title: string
  description: string
  checks: AdobeHealValidationCheck[]
  emptyMessage?: string
}>) {
  if (checks.length === 0) {
    if (!emptyMessage) return null
    return (
      <div className="rounded-md border border-emerald-200 bg-emerald-50/50 p-3 text-sm text-emerald-900">
        {emptyMessage}
      </div>
    )
  }

  return (
    <div className="space-y-2">
      <div>
        <div className="text-sm font-semibold text-foreground">{title}</div>
        <p className="text-xs text-muted-foreground">{description}</p>
      </div>
      <ul className="space-y-3 rounded-md border bg-muted/30 p-3">
        {checks.map((check) => (
          <li key={check.id} className="flex gap-3">
            {check.passed ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
            ) : (
              <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
            )}
            <div className="min-w-0">
              <div className="font-medium text-foreground">{check.label}</div>
              <div>{check.message}</div>
              {check.urls?.length ? (
                <div className="mt-1 text-xs">
                  Affected URL(s): {check.urls.slice(0, 3).join(", ")}
                  {check.urls.length > 3 ? ` (+${check.urls.length - 3} more)` : ""}
                </div>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function AuditAdobeHealBlockersDialog({
  open,
  validation,
  onOpenChange,
  onProceed,
  deployPlatform,
}: AuditAdobeHealBlockersDialogProps) {
  const [contractConfirmed, setContractConfirmed] = React.useState(false)
  const platformLabel = platformHealLabel(deployPlatform)
  const siteBlockers = validation?.siteBlockers ?? []
  const launchBlockers = validation?.launchBlockers ?? []
  const failedSite = siteBlockers.filter((check) => !check.passed)
  const failedLaunch = launchBlockers.filter((check) => !check.passed)
  const healScope = validation?.healScope
  const canConfirmAutoSelectedContract =
    validation?.canConfirmAutoSelectedContract === true
  const canProceedWithLaunch =
    failedLaunch.length === 0 ||
    (canConfirmAutoSelectedContract && contractConfirmed)

  React.useEffect(() => {
    if (!open) {
      setContractConfirmed(false)
    }
  }, [open])

  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent className="w-[92vw] max-w-[640px]">
        <AlertDialogHeader>
          <AlertDialogTitle className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-amber-600" />
            Auto Heal prerequisites
          </AlertDialogTitle>
          <AlertDialogDescription asChild>
            <div className="space-y-4 text-sm text-muted-foreground">
              <p>
                Some selected issues need website or CMS changes; others can be
                addressed with {platformLabel} rules. Review both sections before
                proceeding.
              </p>

              {healScope?.warningMessage ? (
                <div
                  className={`rounded-md border px-3 py-2 text-sm ${
                    healScope.shouldWarnScope
                      ? "border-amber-300 bg-amber-50 text-amber-950"
                      : "border-slate-200 bg-slate-50 text-slate-800"
                  }`}
                >
                  {healScope.warningMessage}
                </div>
              ) : null}

              <BlockerSection
                title="Website / CMS changes"
                description={`The site must expose markup or push data layer values. Auto Heal cannot fix these from ${platformLabel} alone.`}
                checks={failedSite}
                emptyMessage="No CMS or site-code blockers for this selection."
              />

              <BlockerSection
                title={`${platformLabel} / Define Goals`}
                description={`Configure metrics in Define Goals or use observed audit evidence so ${platformLabel} rules can be generated.`}
                checks={failedLaunch}
                emptyMessage={`Define Goals and ${platformLabel} deploy prerequisites are satisfied for this selection.`}
              />

              {canConfirmAutoSelectedContract ? (
                <label className="flex cursor-pointer items-start gap-3 rounded-md border border-amber-200 bg-amber-50/60 px-3 py-3 text-sm text-amber-950">
                  <Checkbox
                    checked={contractConfirmed}
                    onCheckedChange={(checked) =>
                      setContractConfirmed(checked === true)
                    }
                    className="mt-0.5"
                  />
                  <span>
                    I confirm the auto-selected KPI contracts (including{" "}
                    <code className="text-xs">datalayer_event_name</code>) for
                    click interactions with no site data-layer push. Auto Heal may
                    inject tracking via {platformLabel} rules.
                  </span>
                </label>
              ) : null}

              {!canProceedWithLaunch ? (
                <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-950">
                  {canConfirmAutoSelectedContract
                    ? "Confirm the auto-selected KPI contracts above, or save Define Goals with datalayer_event_name before deploying."
                    : `Resolve the ${platformLabel} / Define Goals blockers above before deploying. Auto Heal will not publish incomplete click rules.`}
                </div>
              ) : null}
            </div>
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Close</AlertDialogCancel>
          <AlertDialogAction
            disabled={!canProceedWithLaunch}
            onClick={(e) => {
              e.preventDefault()
              if (!canProceedWithLaunch) return
              onProceed(canConfirmAutoSelectedContract && contractConfirmed)
            }}
          >
            Proceed with {platformLabel} deploy
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
