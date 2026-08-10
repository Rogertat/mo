"use client";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { LaunchConfigureWizard } from "@/components/launch-configure-wizard";

type LaunchIntegrationConnectDialogProps = Readonly<{
  open: boolean;
  onOpenChange: (open: boolean) => void;
  isConnected: boolean;
  isSubmitting: boolean;
  initialValues: Record<string, string | boolean>;
  onConnect: (credentials: Record<string, string | boolean>) => Promise<void>;
  onDisconnect: () => Promise<void>;
}>;

export function LaunchIntegrationConnectDialog({
  open,
  onOpenChange,
  isConnected,
  isSubmitting: _isSubmitting,
  initialValues,
  onConnect,
  onDisconnect,
}: LaunchIntegrationConnectDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] max-w-3xl overflow-y-auto">
        <DialogHeader>
          <DialogTitle>Adobe Launch</DialogTitle>
          <DialogDescription>
            Guided setup: connect with Adobe IMS credentials, select a Launch property, configure
            Analytics report suites, and save. Configuration validates Reactor access — Auto Heal
            deploys and publishes later using the saved config.
          </DialogDescription>
        </DialogHeader>

        <LaunchConfigureWizard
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
