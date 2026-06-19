"use client"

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
import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react"
import type { AdobeHealValidationResult } from "@/lib/audit-adobe-heal-validation"

type AuditAdobeHealBlockersDialogProps = {
  open: boolean
  validation: AdobeHealValidationResult | null
  onOpenChange: (open: boolean) => void
  onProceed: () => void
}

export function AuditAdobeHealBlockersDialog({
  open,
  validation,
  onOpenChange,
  onProceed,
}: AuditAdobeHealBlockersDialogProps) {
  const checks = validation?.checks || []

  return (
    <AlertDialog open={open} onOpenChange={onOpenChange}>
      <AlertDialogContent className="w-[92vw] max-w-[640px]">
        <AlertDialogHeader>
          <AlertDialogTitle className="flex items-center gap-2">
            <AlertTriangle className="h-5 w-5 text-amber-600" />
            Site prerequisites missing for Auto Heal
          </AlertDialogTitle>
          <AlertDialogDescription asChild>
            <div className="space-y-4 text-sm text-muted-foreground">
              <p>
                Adobe Launch Auto Heal can deploy rules and data elements, but the
                following checks must pass on the website for tracking to work. Review
                missing items before proceeding.
              </p>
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
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Close</AlertDialogCancel>
          <AlertDialogAction
            onClick={(e) => {
              e.preventDefault()
              onProceed()
            }}
          >
            Proceed with Adobe Launch deploy
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
