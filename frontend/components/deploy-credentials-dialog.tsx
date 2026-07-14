"use client"

import * as React from "react"

import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { saveDeployCredentialsSession } from "@/lib/api/approvals-api"

/**
 * Admin-only: capture Adobe deploy credentials for THIS login (approval gate,
 * D4). They are held in backend memory — never written to the database by the
 * heal flow — and vanish at logout or backend restart, so heal/rollback runs
 * answer 428 until they are re-entered here.
 */
export interface DeployCredentialsDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** Called after the session store accepted the credentials. */
  onSaved?: () => void
}

export function DeployCredentialsDialog({
  open,
  onOpenChange,
  onSaved,
}: DeployCredentialsDialogProps) {
  const [clientId, setClientId] = React.useState("")
  const [clientSecret, setClientSecret] = React.useState("")
  const [imsOrg, setImsOrg] = React.useState("")
  const [technicalAccountId, setTechnicalAccountId] = React.useState("")
  const [companyId, setCompanyId] = React.useState("")
  const [saving, setSaving] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  const canSave =
    clientId.trim().length > 0 && clientSecret.trim().length > 0 && imsOrg.trim().length > 0

  const handleSave = async () => {
    if (!canSave || saving) return
    setSaving(true)
    setError(null)
    try {
      await saveDeployCredentialsSession({
        client_id: clientId.trim(),
        client_secret: clientSecret.trim(),
        ims_org: imsOrg.trim(),
        technical_account_id: technicalAccountId.trim(),
        company_id: companyId.trim(),
      })
      setClientSecret("")
      onOpenChange(false)
      onSaved?.()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save credentials.")
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[480px]">
        <DialogHeader>
          <DialogTitle>Adobe credentials for this session</DialogTitle>
          <DialogDescription>
            Heals and rollbacks run with credentials you enter once per login. Use the
            OAuth Server-to-Server Client ID and Client Secret from Adobe Developer
            Console. Values are verified with Adobe before saving, kept in server memory
            only, and cleared on logout or backend restart.
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1.5">
            <Label htmlFor="deploy-creds-client-id">Client ID (API key)</Label>
            <Input
              id="deploy-creds-client-id"
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              autoComplete="off"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="deploy-creds-client-secret">Client secret</Label>
            <Input
              id="deploy-creds-client-secret"
              type="password"
              value={clientSecret}
              onChange={(e) => setClientSecret(e.target.value)}
              autoComplete="off"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="deploy-creds-ims-org">Organization ID (IMS org)</Label>
            <Input
              id="deploy-creds-ims-org"
              value={imsOrg}
              onChange={(e) => setImsOrg(e.target.value)}
              placeholder="xxxxxxxx@AdobeOrg"
              autoComplete="off"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="deploy-creds-tech-account">
              Technical account ID <span className="text-muted-foreground">(optional)</span>
            </Label>
            <Input
              id="deploy-creds-tech-account"
              value={technicalAccountId}
              onChange={(e) => setTechnicalAccountId(e.target.value)}
              autoComplete="off"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="deploy-creds-company-id">
              Company ID <span className="text-muted-foreground">(optional — read from the saved connection when omitted)</span>
            </Label>
            <Input
              id="deploy-creds-company-id"
              value={companyId}
              onChange={(e) => setCompanyId(e.target.value)}
              autoComplete="off"
            />
          </div>
          {error ? (
            <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          ) : null}
        </div>
        <DialogFooter>
          <Button type="button" variant="outline" disabled={saving} onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button type="button" disabled={!canSave || saving} onClick={() => void handleSave()}>
            {saving ? "Saving…" : "Save for this session"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
