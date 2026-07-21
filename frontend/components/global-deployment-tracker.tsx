"use client"

import React from "react"
import { AlertCircle, CheckCircle, RefreshCw } from "lucide-react"
import {
  GtmDeployProgressDialog,
  type DeployProgressSnapshot,
} from "@/components/gtm-deploy-progress-dialog"
import { Progress } from "@/components/ui/progress"
import {
  ACTIVE_DEPLOYMENT_EVENT,
  clearActiveDeployment,
  readActiveDeployment,
  type ActiveDeployment,
} from "@/lib/active-deployment"

export function GlobalDeploymentTracker() {
  const [deployment, setDeployment] = React.useState<ActiveDeployment | null>(
    null
  )
  const [snapshot, setSnapshot] =
    React.useState<DeployProgressSnapshot | null>(null)
  const [open, setOpen] = React.useState(false)

  React.useEffect(() => {
    const refresh = () => setDeployment(readActiveDeployment())
    refresh()
    window.addEventListener(ACTIVE_DEPLOYMENT_EVENT, refresh)
    window.addEventListener("storage", refresh)
    return () => {
      window.removeEventListener(ACTIVE_DEPLOYMENT_EVENT, refresh)
      window.removeEventListener("storage", refresh)
    }
  }, [])

  React.useEffect(() => {
    setSnapshot(null)
    setOpen(false)
  }, [deployment?.implementationId])

  if (!deployment) return null

  const terminal = Boolean(
    snapshot?.done || snapshot?.failed || snapshot?.cancelled
  )
  const progress = Math.round(snapshot?.progress || 0)
  const Icon = snapshot?.done
    ? CheckCircle
    : snapshot?.failed || snapshot?.cancelled
      ? AlertCircle
      : RefreshCw
  const label = snapshot?.done
    ? `${deployment.platformLabel} Auto-Heal complete`
    : snapshot?.failed
      ? `${deployment.platformLabel} Auto-Heal failed`
      : snapshot?.cancelled
        ? `${deployment.platformLabel} Auto-Heal cancelled`
        : `${deployment.platformLabel} Auto-Heal running`

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="fixed bottom-5 right-5 z-[70] w-[min(24rem,calc(100vw-2rem))] rounded-lg border bg-background p-4 text-left shadow-xl"
      >
        <div className="flex items-center gap-2 text-sm font-medium">
          <Icon
            className={`h-4 w-4 shrink-0 ${
              terminal ? "" : "animate-spin"
            }`}
          />
          <span>{label}</span>
          <span className="ml-auto tabular-nums">{progress}%</span>
        </div>
        <Progress value={progress} className="mt-3 h-1.5" />
        <div className="mt-2 text-xs text-muted-foreground">
          Click to view deployment details
        </div>
      </button>

      <GtmDeployProgressDialog
        key={deployment.implementationId}
        open={open}
        implementationId={deployment.implementationId}
        platformLabel={deployment.platformLabel}
        onOpenChange={(nextOpen) => {
          setOpen(nextOpen)
          if (!nextOpen && terminal) {
            clearActiveDeployment(deployment.implementationId)
          }
        }}
        onSnapshotChange={setSnapshot}
      />
    </>
  )
}
