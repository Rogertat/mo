"use client"

import React, { useEffect, useMemo, useState } from "react"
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

export type AepRollbackPhase = "idle" | "running" | "success" | "error"

type RollbackStep = {
  id: string
  name: string
  description: string
}

const ROLLBACK_STEPS: RollbackStep[] = [
  {
    id: "prepare",
    name: "Prepare Rollback",
    description: "Load heal manifest and resolve rules and data elements to remove",
  },
  {
    id: "disable",
    name: "Disable Healed Rules",
    description: "Turn off healed rules and data elements so /interact stops firing on the site",
  },
  {
    id: "library_build",
    name: "Rebuild & Publish Library",
    description: "Strip healed resources from the dev library and publish the rolled-back bundle",
  },
  {
    id: "delete",
    name: "Delete Launch Resources",
    description: "Remove disabled rules and data elements from Adobe Launch",
  },
  {
    id: "restore",
    name: "Restore Prior Rules",
    description: "Revert any Tier-2 firing corrections (when applicable)",
  },
  {
    id: "save_status",
    name: "Save Rollback Status",
    description: "Update heal history in the application",
  },
]

type AepRollbackProgressDialogProps = {
  open: boolean
  phase: AepRollbackPhase
  error?: string | null
  warning?: string | null
  onOpenChange: (open: boolean) => void
}

type StepStatus = "pending" | "running" | "completed" | "error"

export function AepRollbackProgressDialog({
  open,
  phase,
  error,
  warning,
  onOpenChange,
}: AepRollbackProgressDialogProps) {
  const [activeStepIndex, setActiveStepIndex] = useState(0)

  useEffect(() => {
    if (!open) {
      setActiveStepIndex(0)
    }
  }, [open])

  useEffect(() => {
    if (!open || phase !== "running") return

    const interval = window.setInterval(() => {
      setActiveStepIndex((prev) => Math.min(prev + 1, ROLLBACK_STEPS.length - 2))
    }, 2400)

    return () => window.clearInterval(interval)
  }, [open, phase])

  useEffect(() => {
    if (phase === "success") {
      setActiveStepIndex(ROLLBACK_STEPS.length - 1)
    }
  }, [phase])

  const steps = useMemo(() => {
    return ROLLBACK_STEPS.map((step, index) => {
      let status: StepStatus = "pending"
      if (phase === "success") {
        status = "completed"
      } else if (phase === "error") {
        if (index < activeStepIndex) status = "completed"
        else if (index === activeStepIndex) status = "error"
        else status = "pending"
      } else if (phase === "running") {
        if (index < activeStepIndex) status = "completed"
        else if (index === activeStepIndex) status = "running"
        else status = "pending"
      }

      return { ...step, status }
    })
  }, [activeStepIndex, phase])

  const progress =
    phase === "success"
      ? 100
      : phase === "error"
        ? Math.round((activeStepIndex / ROLLBACK_STEPS.length) * 100)
        : Math.round(
            ((activeStepIndex + (phase === "running" ? 0.35 : 0)) / ROLLBACK_STEPS.length) * 100
          )

  const showSuccess = phase === "success"
  const showError = phase === "error"
  const rollbackProgressColor = showError || progress >= 70 ? "bg-red-500" : undefined

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next && phase === "running") return
        onOpenChange(next)
      }}
    >
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>AEP Web SDK Rollback in Progress</DialogTitle>
          <DialogDescription>
            Disabling healed rules, republishing the dev library, then deleting resources so
            /interact calls stop on your site. This may take a minute.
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
              indicatorClassName={rollbackProgressColor}
            />
          </div>

          <div className="max-h-52 space-y-2 overflow-y-auto rounded-md border p-3">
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
                <div key={step.id} className="flex items-start gap-2 text-sm">
                  <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${iconClass}`} />
                  <div>
                    <div className="font-medium text-gray-800">{step.name}</div>
                    <div className="text-xs text-gray-500">{step.description}</div>
                  </div>
                </div>
              )
            })}
          </div>

          {error ? (
            <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {error}
            </div>
          ) : null}

          {warning ? (
            <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
              {warning}
            </div>
          ) : null}

          {showSuccess ? (
            <div className="rounded-md border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-800">
              Rollback completed. Healed Web SDK rules were disabled, removed from the published
              library, and deleted from Launch.
            </div>
          ) : null}

          {(showSuccess || showError) && (
            <div className="flex justify-end">
              <Button
                type="button"
                onClick={() => onOpenChange(false)}
              >
                Close
              </Button>
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
