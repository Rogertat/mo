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

export type RollbackProgressSnapshot = {
  progress: number
  done: boolean
  failed: boolean
  error: string | null
}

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

type AepRollbackProgressDialogProps = Readonly<{
  open: boolean
  phase: AepRollbackPhase
  error?: string | null
  warning?: string | null
  onOpenChange: (open: boolean) => void
  /** Fired when progress changes so parents can show a background % chip. */
  onSnapshotChange?: (snapshot: RollbackProgressSnapshot | null) => void
}>

type StepStatus = "pending" | "running" | "completed" | "error"

export function AepRollbackProgressDialog({
  open,
  phase,
  error,
  warning,
  onOpenChange,
  onSnapshotChange,
}: AepRollbackProgressDialogProps) {
  const [activeStepIndex, setActiveStepIndex] = useState(0)
  const onSnapshotChangeRef = React.useRef(onSnapshotChange)

  useEffect(() => {
    onSnapshotChangeRef.current = onSnapshotChange
  }, [onSnapshotChange])

  useEffect(() => {
    if (!open && phase !== "running") {
      setActiveStepIndex(0)
    }
  }, [open, phase])

  useEffect(() => {
    if (phase === "idle") {
      onSnapshotChangeRef.current?.(null)
      return
    }
    // Keep stepping while running even if the dialog is closed ("Run in background").
    if (phase !== "running") return

    const interval = window.setInterval(() => {
      setActiveStepIndex((prev) => Math.min(prev + 1, ROLLBACK_STEPS.length - 2))
    }, 2400)

    return () => window.clearInterval(interval)
  }, [phase])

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

  let progress: number
  if (phase === "success") {
    progress = 100
  } else if (phase === "error") {
    progress = Math.round((activeStepIndex / ROLLBACK_STEPS.length) * 100)
  } else {
    const partial = phase === "running" ? 0.35 : 0
    progress = Math.round(
      ((activeStepIndex + partial) / ROLLBACK_STEPS.length) * 100
    )
  }

  useEffect(() => {
    if (phase === "idle") return
    onSnapshotChangeRef.current?.({
      progress,
      done: phase === "success",
      failed: phase === "error",
      error: error ?? null,
    })
  }, [phase, progress, error])

  const showSuccess = phase === "success"
  const showError = phase === "error"
  const rollbackProgressColor = showError || progress >= 70 ? "bg-red-500" : undefined

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-xl overflow-visible">
        <DialogHeader className="space-y-1">
          <DialogTitle>AEP Web SDK Rollback in Progress</DialogTitle>
          <DialogDescription>
            Disabling healed rules, republishing the dev library, then deleting resources so
            /interact calls stop on your site. This may take a minute.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3">
          <div className="space-y-1.5">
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

          <div className="space-y-1.5 rounded-md border px-3 py-2">
            {steps.map((step) => {
              const isDone = step.status === "completed"
              const isErr = step.status === "error"
              const isRunning = step.status === "running"
              const Icon = (() => {
                if (isDone) return CheckCircle
                if (isErr) return AlertCircle
                if (isRunning) return RefreshCw
                return Clock
              })()
              const iconClass = (() => {
                if (isDone) return "text-green-500"
                if (isErr) return "text-red-500"
                if (isRunning) return "text-blue-500 animate-spin"
                return "text-gray-400"
              })()
              return (
                <div key={step.id} className="flex items-start gap-2 text-sm">
                  <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${iconClass}`} />
                  <div>
                    <div className="font-medium leading-tight text-gray-800">{step.name}</div>
                    <div className="text-[11px] leading-snug text-gray-500">{step.description}</div>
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

          <div className="flex justify-end">
            <Button
              type="button"
              variant={showError ? "default" : "outline"}
              onClick={() => onOpenChange(false)}
            >
              {showSuccess || showError ? "Close" : "Run in background"}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
