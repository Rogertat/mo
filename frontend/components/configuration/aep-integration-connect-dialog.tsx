"use client"

import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { AepConfigureWizard } from "@/components/aep-configure-wizard"

type AepIntegrationConnectDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  isConnected: boolean
  isSubmitting: boolean
  initialValues: Record<string, string | boolean>
  onConnect: (credentials: Record<string, string | boolean>) => Promise<void>
  onDisconnect: () => Promise<void>
}>

export function AepIntegrationConnectDialog({
  open,
  onOpenChange,
  isConnected,
  isSubmitting: _isSubmitting,
  initialValues,
  onConnect,
  onDisconnect,
}: AepIntegrationConnectDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90vh] max-w-[820px] overflow-y-auto p-0">
        <DialogHeader className="flex flex-row items-center justify-between border-b border-border px-5 py-4">
          <DialogTitle className="text-sm font-medium">Adobe Experience Platform</DialogTitle>
        </DialogHeader>

        <div className="p-5">
          <div className="mb-4 text-xs leading-relaxed text-muted-foreground">
            Connect AEP / Web SDK once. Uses IMS credentials plus sandbox and datastream for all
            projects. Connect &amp; Save also provisions the Web Events schema, dataset, and
            datastream binding.
          </div>
          <div className="mb-5 text-xs text-muted-foreground">
            <b>Flow:</b> Connect credentials → Configure Launch &amp; AEP settings → Cloud setup &amp;
            Save
          </div>

          <AepConfigureWizard
            saveMode="integration"
            initialSchema={initialValues}
            isConnected={isConnected}
            onIntegrationConnect={async (credentials) => {
              await onConnect(credentials)
              onOpenChange(false)
            }}
            onDisconnect={async () => {
              await onDisconnect()
              onOpenChange(false)
            }}
          />
        </div>
      </DialogContent>
    </Dialog>
  )
}
