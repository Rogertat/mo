"use client"

import { useState, useEffect } from "react"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Loader2, Tag } from "lucide-react"
import type { AuditType } from "@/lib/audit-api"

export interface LauncherDetection {
  adobe: boolean
  gtm: boolean
  error?: string
}

interface LauncherChoiceDialogProps {
  readonly open: boolean
  readonly onClose: () => void
  readonly detected: LauncherDetection | null
  readonly detecting: boolean
  readonly onConfirm: (auditType: AuditType) => void
}

const AUDIT_TYPE_LABELS: Record<AuditType, string> = {
  adobe_launch: "Adobe Launch",
  aep_websdk: "AEP",
  gtm: "Google Tag Manager (GTM)",
}

function resolveDefaultLauncherType(options: {
  adobe: boolean
  both: boolean
  oneOnly: boolean
  none: boolean
}): AuditType {
  if (options.oneOnly) return options.adobe ? "adobe_launch" : "gtm"
  if (options.none || options.both) return "adobe_launch"
  return "adobe_launch"
}

function launcherChoiceSubtitle(options: {
  adobe: boolean
  both: boolean
  oneOnly: boolean
  none: boolean
}): string {
  if (options.both) {
    return "Both Adobe Launch and Google Tag Manager were detected. Choose which launcher to audit."
  }
  if (options.oneOnly) {
    const label = options.adobe ? "Adobe Launch" : "Google Tag Manager"
    return `Only ${label} was detected. Audit will run for that launcher.`
  }
  if (options.none) {
    return "No Adobe Launch or GTM was detected. You can still run an audit for one of them."
  }
  return ""
}

export function LauncherChoiceDialog({
  open,
  onClose,
  detected,
  detecting,
  onConfirm,
}: LauncherChoiceDialogProps) {
  const [selectedType, setSelectedType] = useState<AuditType>("adobe_launch")

  const adobe = detected?.adobe ?? false
  const gtm = detected?.gtm ?? false
  const both = adobe && gtm
  const oneOnly = adobe !== gtm
  const none = !adobe && !gtm
  const detection = { adobe, both, oneOnly, none }

  useEffect(() => {
    if (!detected) return
    setSelectedType(resolveDefaultLauncherType(detection))
  }, [detected, adobe, gtm, both, oneOnly, none])

  const handleConfirm = () => {
    onConfirm(selectedType)
    onClose()
  }

  const subtitle = launcherChoiceSubtitle(detection)

  return (
    <Dialog open={open} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader className="flex-shrink-0 pb-2">
          <div className="flex items-center gap-2">
            <div className="p-1 bg-blue-100 rounded-lg">
              <Tag className="h-4 w-4 text-blue-600" />
            </div>
            <DialogTitle className="text-base">Choose audit type</DialogTitle>
          </div>
          <DialogDescription className="text-xs mt-1">
            {detecting ? "Detecting launchers on the page..." : subtitle}
          </DialogDescription>
        </DialogHeader>

        {detecting ? (
          <div className="flex items-center justify-center py-8">
            <Loader2 className="h-8 w-8 animate-spin text-blue-600" />
          </div>
        ) : detected && (
          <div className="py-2 space-y-4">
            <div className="rounded-lg border bg-muted/50 p-3 text-sm">
              <span className="font-medium">Auditing with: </span>
              <span className="text-blue-600 font-medium">
                {AUDIT_TYPE_LABELS[selectedType]}
              </span>
            </div>
            {(both || none) && (
              <div className="space-y-2">
                <Label>Audit type</Label>
                <Select
                  value={selectedType}
                  onValueChange={(v) => setSelectedType(v as AuditType)}
                >
                  <SelectTrigger>
                    <SelectValue placeholder="Select launcher" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="adobe_launch">
                      {AUDIT_TYPE_LABELS.adobe_launch}
                    </SelectItem>
                    <SelectItem value="gtm">
                      {AUDIT_TYPE_LABELS.gtm}
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>
            )}
            {detected.error && (
              <p className="text-sm text-amber-600">{detected.error}</p>
            )}
          </div>
        )}

        <DialogFooter className="flex-shrink-0 pt-2">
          <Button variant="outline" onClick={onClose} size="sm">
            Cancel
          </Button>
          <Button
            onClick={handleConfirm}
            disabled={detecting}
            className="bg-green-600 hover:bg-green-700"
            size="sm"
          >
            {detecting ? "Detecting..." : "Start audit"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
