"use client";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { GtmConfigureWizard } from "@/components/gtm-configure-wizard";

type GtmIntegrationConnectDialogProps = Readonly<{
  open: boolean;
  onOpenChange: (open: boolean) => void;
  isConnected: boolean;
  isSubmitting: boolean;
  initialValues: Record<string, string | boolean>;
  onConnect: (credentials: Record<string, string | boolean>) => Promise<void>;
  onDisconnect: () => Promise<void>;
}>;

export function GtmIntegrationConnectDialog({
  open,
  onOpenChange,
  isConnected,
  isSubmitting: _isSubmitting,
  initialValues,
  onConnect,
  onDisconnect,
}: GtmIntegrationConnectDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Google Tag Manager</DialogTitle>
          <DialogDescription>
            Guided setup: connect with Google OAuth, then choose account, container, workspace,
            and deploy settings. Configuration verifies access — Auto Heal deploys later using
            the saved config.
          </DialogDescription>
        </DialogHeader>

        <GtmConfigureWizard
          saveMode="integration"
          initialSchema={initialValues}
          isConnected={isConnected}
          onIntegrationConnect={async (credentials) => {
            await onConnect(credentials);
            onOpenChange(false);
          }}
          onDisconnect={async () => {
            await onDisconnect();
            onOpenChange(false);
          }}
        />
      </DialogContent>
    </Dialog>
  );
}
