"use client"

import React, { useEffect, useRef, useState } from "react"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Progress } from "@/components/ui/progress"
import { Button } from "@/components/ui/button"
import { AlertCircle, CheckCircle, Clock, RefreshCw } from "lucide-react"
import {
  getImplementationStatus,
  type ImplementationStatus,
} from "@/lib/api/autotag-api"

type GtmDeployProgressDialogProps = {
  open: boolean
  implementationId: string | null
  onOpenChange: (open: boolean) => void
  onComplete?: () => void
  /** Platform label for dialog title (default GTM). */
  platformLabel?: string
}

function isValidCompletedStatus(
  response: ImplementationStatus,
  implementationId: string
): boolean {
  if (String(response.implementation_id || "") !== implementationId) return false
  if (response.status !== "completed") return false
  if (response.steps?.some((step) => step.status === "running")) return false
  return true
}

export function GtmDeployProgressDialog({
  open,
  implementationId,
  onOpenChange,
  onComplete,
  platformLabel = "GTM",
}: GtmDeployProgressDialogProps) {
  const [status, setStatus] = useState<ImplementationStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const completedImplRef = useRef<string | null>(null)

  useEffect(() => {
    setStatus(null)
    setError(null)
    setDone(false)
    completedImplRef.current = null
  }, [implementationId])

  useEffect(() => {
    if (!open || !implementationId) {
      return
    }

    let cancelled = false

    const poll = async () => {
      try {
        const response = await getImplementationStatus(implementationId)
        if (cancelled) return

        setStatus(response)

        if (isValidCompletedStatus(response, implementationId)) {
          if (completedImplRef.current !== implementationId) {
            completedImplRef.current = implementationId
            setDone(true)
            onComplete?.()
          }
          return
        }

        if (response.status === "error") {
          const lastErr = response.logs
            ?.filter((l) => l.level === "ERROR")
            .pop()?.message
          setError(lastErr || response.error || `${platformLabel} deploy failed.`)
          setDone(false)
          return
        }

        setDone(false)
        setError(null)
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to monitor deploy status.")
          setDone(false)
        }
      }
    }

    void poll()
    const interval = setInterval(poll, 3000)
    return () => {
      cancelled = true
      clearInterval(interval)
    }
  }, [open, implementationId, onComplete, platformLabel])

  const progress =
    done && status?.status === "completed"
      ? 100
      : status?.status === "completed" && !done
        ? Math.min(status?.progress ?? 0, 99)
        : (status?.progress ?? 0)
  const steps = status?.steps ?? []
  const showSuccess = done && status?.status === "completed"
  const deployProgressColor = error
    ? "bg-red-500"
    : progress >= 75
      ? "bg-success"
      : undefined

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{platformLabel} Deploy in Progress</DialogTitle>
          <DialogDescription>
            Deploying tags for the selected Auto Heal issues. This may take a minute.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          <div className="space-y-2">
            <div className="flex items-center justify-between text-sm text-gray-600">
              <span>Progress</span>
              <span>{Math.round(progress)}%</span>
            </div>
            <Progress
              value={progress}
              className="h-2"
              indicatorClassName={deployProgressColor}
            />
          </div>

          {steps.length > 0 ? (
            <div className="max-h-48 space-y-2 overflow-y-auto rounded-md border p-3">
              {steps.map((step) => {
                const isDone = step.status === "completed"
                const isErr = step.status === "error"
                const isRunning = step.status === "running"
                const Icon = isDone ? CheckCircle : isErr ? AlertCircle : isRunning ? RefreshCw : Clock
                const iconClass = isDone
                  ? "text-green-500"
                  : isErr
                    ? "text-red-500"
                    : isRunning
                      ? "text-blue-500 animate-spin"
                      : "text-gray-400"
                return (
                  <div key={step.id || step.name} className="flex items-start gap-2 text-sm">
                    <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${iconClass}`} />
                    <div>
                      <div className="font-medium text-gray-800">{step.name}</div>
                      {step.description ? (
                        <div className="text-xs text-gray-500">{step.description}</div>
                      ) : null}
                      {isErr && step.error ? (
                        <div className="text-xs text-red-600">{step.error}</div>
                      ) : null}
                    </div>
                  </div>
                )
              })}
            </div>
          ) : (
            <div className="rounded-md border border-dashed px-3 py-4 text-center text-sm text-gray-500">
              Preparing deploy…
            </div>
          )}

          {error ? (
            <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          ) : null}

          {showSuccess ? (
            <div className="rounded-md border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-700">
              GTM deploy completed successfully.
            </div>
          ) : null}

          <div className="flex justify-end">
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={!showSuccess && !error}
            >
              {showSuccess || error ? "Close" : "Deploying…"}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
