"use client"

import React, { useEffect, useState } from "react"
import { CheckCircle2, Plug } from "lucide-react"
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
import {
  CMS_PLATFORMS,
  canConnectWithFields,
  cmsPlatformLabel,
  getCmsFieldsForPlatform,
  type CmsConnectionState,
  type CmsPlatformId,
} from "@/lib/audit-cms-connection"

type Step = "choose" | "connect" | "connected"

type AuditCmsConnectDialogProps = Readonly<{
  open: boolean
  onOpenChange: (open: boolean) => void
  existingConnection: CmsConnectionState | null
  onConnected: (connection: CmsConnectionState) => void
  onDisconnect?: () => void
}>

export function AuditCmsConnectDialog({
  open,
  onOpenChange,
  existingConnection,
  onConnected,
  onDisconnect,
}: AuditCmsConnectDialogProps) {
  const [step, setStep] = useState<Step>("choose")
  const [platform, setPlatform] = useState<CmsPlatformId | null>(null)
  const [fields, setFields] = useState<Record<string, string>>({})
  const [connecting, setConnecting] = useState(false)

  useEffect(() => {
    if (!open) return
    if (existingConnection) {
      setStep("connected")
      setPlatform(existingConnection.platform)
      setFields(existingConnection.fields || {})
    } else {
      setStep("choose")
      setPlatform(null)
      setFields({})
    }
    setConnecting(false)
  }, [open, existingConnection])

  const fieldConfigs = platform ? getCmsFieldsForPlatform(platform) : []
  const canConnect = platform ? canConnectWithFields(platform, fields) : false

  const handleConnect = () => {
    if (!platform || !canConnect) return
    setConnecting(true)
    window.setTimeout(() => {
      const connection: CmsConnectionState = {
        platform,
        connectedAt: new Date().toISOString(),
        fields: { ...fields },
      }
      onConnected(connection)
      setStep("connected")
      setConnecting(false)
    }, 600)
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-[520px]">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Plug className="h-5 w-5 text-indigo-600" aria-hidden />
            {(() => {
              if (step === "connected") return "CMS connected"
              if (step === "connect") {
                return `Connect ${platform ? cmsPlatformLabel(platform) : "CMS"}`
              }
              return "Choose a CMS platform"
            })()}
          </DialogTitle>
          <DialogDescription>
            {step === "choose" &&
              "Auto Heal deploys fixes through your CMS. Choose where this site is hosted, then enter connection details."}
            {step === "connect" &&
              "Enter your site credentials. For this preview, any non-empty values will mark the connection as successful."}
            {step === "connected" &&
              "Your CMS is linked. You can use Prepare for Auto Heal and run fixes from the issue list."}
          </DialogDescription>
        </DialogHeader>

        {step === "choose" && (
          <div className="grid gap-3 py-2">
            {CMS_PLATFORMS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => {
                  setPlatform(p.id)
                  setFields({})
                  setStep("connect")
                }}
                className="flex flex-col items-start rounded-lg border border-gray-200 p-4 text-left transition-colors hover:border-indigo-300 hover:bg-indigo-50/50"
              >
                <span className="text-sm font-semibold text-gray-900">{p.label}</span>
                <span className="mt-1 text-xs text-gray-600">{p.description}</span>
              </button>
            ))}
          </div>
        )}

        {step === "connect" && platform && (
          <div className="space-y-4 py-2">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 px-2 text-xs text-gray-600"
              onClick={() => {
                setStep("choose")
                setPlatform(null)
                setFields({})
              }}
            >
              ← Back to platform list
            </Button>
            {fieldConfigs.map((f) => (
              <div key={f.id} className="space-y-1.5">
                <Label htmlFor={`cms-${f.id}`} className="text-xs font-medium">
                  {f.label}
                  {f.required ? <span className="text-red-500"> *</span> : null}
                </Label>
                <Input
                  id={`cms-${f.id}`}
                  type={f.type === "password" ? "password" : "text"}
                  placeholder={f.placeholder}
                  value={fields[f.id] || ""}
                  onChange={(e) =>
                    setFields((prev) => ({ ...prev, [f.id]: e.target.value }))
                  }
                  autoComplete="off"
                />
                {f.help ? (
                  <p className="text-[0.65rem] text-gray-500">{f.help}</p>
                ) : null}
              </div>
            ))}
          </div>
        )}

        {step === "connected" && platform && (
          <div className="rounded-lg border border-green-200 bg-green-50 px-4 py-3">
            <div className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-green-600" aria-hidden />
              <div>
                <p className="text-sm font-semibold text-green-900">
                  Connected to {cmsPlatformLabel(platform)}
                </p>
                <p className="mt-1 text-xs text-green-800">
                  Site:{" "}
                  <span className="font-mono">{fields.siteUrl || "—"}</span>
                </p>
              </div>
            </div>
          </div>
        )}

        <DialogFooter className="gap-2 sm:gap-0">
          {step === "connect" && (
            <>
              <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
                Cancel
              </Button>
              <Button
                type="button"
                disabled={!canConnect || connecting}
                className="bg-indigo-600 hover:bg-indigo-700"
                onClick={handleConnect}
              >
                {connecting ? "Connecting…" : "Connect"}
              </Button>
            </>
          )}
          {step === "choose" && (
            <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
          )}
          {step === "connected" && (
            <>
              {onDisconnect ? (
                <Button
                  type="button"
                  variant="outline"
                  className="text-red-600 hover:text-red-700"
                  onClick={() => {
                    onDisconnect()
                    setStep("choose")
                    setPlatform(null)
                    setFields({})
                  }}
                >
                  Disconnect
                </Button>
              ) : null}
              <Button type="button" onClick={() => onOpenChange(false)}>
                Done
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
