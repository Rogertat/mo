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

export type GtmRollbackPhase = "idle" | "running" | "success" | "error"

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

function getRollbackSteps(platformLabel: string): RollbackStep[] {
  const isAdobeLaunch = /adobe\s*launch/i.test(platformLabel)

  if (isAdobeLaunch) {
    return [
      {
        id: "validate_auth",
        name: "Validate Authentication",
        description: "Validate OAuth refresh-token flow",
      },
      {
        id: "load_manifest",
        name: "Load Deploy Manifest",
        description: "Load entities created by Auto Heal deploy",
      },
      {
        id: "verify_workspace",
        name: "Verify Property",
        description: "Resolve Adobe Launch property for rollback edits",
      },
      {
        id: "remove_tags",
        name: "Remove Rules",
        description: "Delete Auto Heal rules from the property",
      },
      {
        id: "remove_triggers",
        name: "Restore Updated Rules",
        description: "Revert rules updated by Auto Heal to their prior revisions",
      },
      {
        id: "remove_variables",
        name: "Remove Data Elements",
        description: "Delete Auto Heal data elements from the property",
      },
      {
        id: "publish_version",
        name: "Publish Library",
        description: "Build and publish the rolled-back Adobe Launch library",
      },
      {
        id: "save_status",
        name: "Save Rollback Status",
        description: "Update heal history in the application",
      },
    ]
  }

  return [
    {
      id: "validate_auth",
      name: "Validate Authentication",
      description: "Validate OAuth refresh-token flow",
    },
    {
      id: "load_manifest",
      name: "Load Deploy Manifest",
      description: "Load entities created by Auto Heal deploy",
    },
    {
      id: "verify_workspace",
      name: "Verify Workspace",
      description: "Resolve GTM workspace for rollback edits",
    },
    {
      id: "remove_tags",
      name: "Remove GTM Tags",
      description: "Delete Auto Heal tags from the workspace",
    },
    {
      id: "remove_triggers",
      name: "Remove Triggers",
      description: "Delete Auto Heal triggers from the workspace",
    },
    {
      id: "remove_variables",
      name: "Remove Variables",
      description: "Delete Auto Heal variables from the workspace",
    },
    {
      id: "publish_version",
      name: "Publish Container",
      description: "Publish rolled-back GTM container version",
    },
    {
      id: "save_status",
      name: "Save Rollback Status",
      description: "Update heal history in the application",
    },
  ]
}

type GtmRollbackProgressDialogProps = Readonly<{
  open: boolean
  phase: GtmRollbackPhase
  error?: string | null
  warning?: string | null
  onOpenChange: (open: boolean) => void
  platformLabel?: string
  onSnapshotChange?: (snapshot: RollbackProgressSnapshot | null) => void
}>

type StepStatus = "pending" | "running" | "completed" | "error"

export function GtmRollbackProgressDialog({
  open,
  phase,
  error,
  warning,
  onOpenChange,
  platformLabel = "GTM",
  onSnapshotChange,
}: GtmRollbackProgressDialogProps) {
  const [activeStepIndex, setActiveStepIndex] = useState(0)
  const onSnapshotChangeRef = React.useRef(onSnapshotChange)
  const rollbackSteps = useMemo(() => getRollbackSteps(platformLabel), [platformLabel])
  const isAdobeLaunch = /adobe\s*launch/i.test(platformLabel)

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
    if (phase !== "running") return

    const interval = window.setInterval(() => {
      setActiveStepIndex((prev) => Math.min(prev + 1, rollbackSteps.length - 2))
    }, 2200)

    return () => window.clearInterval(interval)
  }, [phase, rollbackSteps.length])

  useEffect(() => {
    if (phase === "success") {
      setActiveStepIndex(rollbackSteps.length - 1)
    }
  }, [phase, rollbackSteps.length])

  const steps = useMemo(() => {
    return rollbackSteps.map((step, index) => {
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
  }, [activeStepIndex, phase, rollbackSteps])

  let progress: number
  if (phase === "success") {
    progress = 100
  } else if (phase === "error") {
    progress = Math.round((activeStepIndex / rollbackSteps.length) * 100)
  } else {
    const partial = phase === "running" ? 0.35 : 0
    progress = Math.round(
      ((activeStepIndex + partial) / rollbackSteps.length) * 100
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
          <DialogTitle>{platformLabel} Rollback in Progress</DialogTitle>
          <DialogDescription>
            {isAdobeLaunch
              ? "Removing Auto Heal rules and data elements from Adobe Launch. This may take a minute."
              : "Removing Auto Heal tags, triggers, and variables from GTM. This may take a minute."}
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
            <div className="rounded-md border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-700">
              {platformLabel} rollback completed successfully.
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
