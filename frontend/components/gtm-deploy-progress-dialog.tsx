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
import { AlertCircle, CheckCircle, Clock, Info, RefreshCw } from "lucide-react"
import {
  cancelImplementation,
  getImplementationStatus,
  type ImplementationStatus,
} from "@/lib/api/autotag-api"
import { isImplementationDeployComplete } from "@/lib/implementation-deploy-status"
import { playCompletionSound } from "@/lib/play-completion-sound"

export type DeployProgressSnapshot = {
  progress: number
  done: boolean
  failed: boolean
  cancelled?: boolean
  error: string | null
}

type GtmDeployProgressDialogProps = {
  open: boolean
  implementationId: string | null
  onOpenChange: (open: boolean) => void
  onComplete?: () => void
  onDeployFailed?: (message: string) => void
  /** Fired on each poll so parents can show a background progress bar while the dialog is closed. */
  onSnapshotChange?: (snapshot: DeployProgressSnapshot | null) => void
  /** Platform label for dialog title (default GTM). */
  platformLabel?: string
  /** Disable when another mounted tracker owns the completion notification. */
  playSound?: boolean
}

function computeDeployProgress(
  status: ImplementationStatus | null,
  done: boolean,
  failed: boolean
): number {
  if (done && status?.status === "completed") {
    return 100
  }
  if (failed) {
    return Math.min(status?.progress ?? 0, 99)
  }
  if (status?.status === "completed" && !done) {
    return Math.min(status?.progress ?? 0, 99)
  }
  return status?.progress ?? 0
}

function isValidCompletedStatus(
  response: ImplementationStatus,
  implementationId: string
): boolean {
  return isImplementationDeployComplete(response, implementationId)
}

function normalizeDeployErrorText(raw: string): string {
  const text = raw.trim()
  const httpPrefix = text.match(/^\d{3}:\s*(.+)$/)
  return httpPrefix?.[1]?.trim() || text
}

function formatDeployErrorForDisplay(raw: string): string {
  const text = normalizeDeployErrorText(raw)
  const launchBuildPrefix = /^Launch build [^\s]+ failed with status '[^']+'\.\s*/i
  const withoutPrefix = text.replace(launchBuildPrefix, "").trim()
  const detailSource = withoutPrefix || text
  const parts = detailSource
    .split(/;\s+/)
    .map((part) => part.trim())
    .filter(Boolean)
  if (parts.length <= 1) {
    return text
  }
  return ["Launch library build failed:", ...parts.map((part) => `• ${part}`)].join("\n")
}

function extractDeployFailureMessage(
  response: ImplementationStatus,
  platformLabel: string
): string {
  if (response.error?.trim()) {
    return formatDeployErrorForDisplay(response.error)
  }

  const stepError = [...(response.steps || [])]
    .reverse()
    .find((step) => step.status === "error" && step.error?.trim())
  if (stepError?.error) {
    return formatDeployErrorForDisplay(stepError.error)
  }

  const logError = [...(response.logs || [])]
    .reverse()
    .find((entry) => entry.level === "ERROR" && entry.message?.trim())
  if (logError?.message) {
    return logError.message.trim()
  }

  return `${platformLabel} deploy failed.`
}

const LIBRARY_BUILD_NO_CHANGES_MESSAGE =
  "Nothing to build — no new changes to publish. Launch already has the latest configuration."

type LibraryBuildStepResult = {
  skipped?: boolean
  reason?: string
  message?: string
  deploy_stats?: {
    rules_extracted?: number
    rules_touched?: number
    data_elements_touched?: number
  }
}

function buildNoChangesExplanation(result: LibraryBuildStepResult): string {
  const stats = result.deploy_stats
  const base = result.message?.trim() || LIBRARY_BUILD_NO_CHANGES_MESSAGE
  const hints: string[] = []

  if (stats && (stats.rules_extracted ?? 0) === 0 && (stats.data_elements_touched ?? 0) > 0) {
    hints.push(
      "Only data elements were in scope — no tracking rules were generated from Define Goals metrics."
    )
  } else if (stats && (stats.rules_extracted ?? 0) === 0) {
    hints.push(
      "No tracking rules were generated. Complete Define Goals with metrics, events, and datalayer_event_name for the selected issues."
    )
  } else if (stats && (stats.rules_touched ?? 0) > 0) {
    hints.push(
      "Launch rules and data elements already matched your configuration — there was nothing new to revise or publish."
    )
  } else {
    hints.push(
      "Launch was already set up for this property, or the heal only re-applied existing configuration."
    )
  }

  return [base, ...hints].join("\n\n")
}

function extractLibraryBuildSkipMessage(
  response: ImplementationStatus
): string | null {
  const libraryStep = (response.steps || []).find(
    (step) =>
      step.id === "library_build" ||
      step.name?.toLowerCase().includes("library build")
  )
  const result = libraryStep?.result as LibraryBuildStepResult | undefined
  if (!result?.skipped) return null
  return buildNoChangesExplanation(result)
}

function isDeployFailed(response: ImplementationStatus): boolean {
  if (response.status === "error" || response.status === "failed") {
    return true
  }

  const steps = response.steps || []
  const hasStepError = steps.some((step) => step.status === "error")
  const hasRunningStep = steps.some((step) => step.status === "running")
  return hasStepError && !hasRunningStep && response.status !== "completed"
}

export function GtmDeployProgressDialog({
  open,
  implementationId,
  onOpenChange,
  onComplete,
  onDeployFailed,
  onSnapshotChange,
  platformLabel = "GTM",
  playSound = true,
}: GtmDeployProgressDialogProps) {
  const [status, setStatus] = useState<ImplementationStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)
  const [failed, setFailed] = useState(false)
  const [cancelRequested, setCancelRequested] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const [cancelError, setCancelError] = useState<string | null>(null)
  const completedImplRef = useRef<string | null>(null)
  const failedImplRef = useRef<string | null>(null)
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const onSnapshotChangeRef = useRef(onSnapshotChange)

  useEffect(() => {
    onSnapshotChangeRef.current = onSnapshotChange
  }, [onSnapshotChange])

  const publishSnapshot = (
    nextStatus: ImplementationStatus | null,
    nextDone: boolean,
    nextFailed: boolean,
    nextError: string | null
  ) => {
    if (!implementationId) {
      onSnapshotChangeRef.current?.(null)
      return
    }
    onSnapshotChangeRef.current?.({
      progress: computeDeployProgress(nextStatus, nextDone, nextFailed),
      done: nextDone,
      failed: nextFailed,
      cancelled: nextStatus?.status === "cancelled",
      error: nextError,
    })
  }

  useEffect(() => {
    setStatus(null)
    setError(null)
    setDone(false)
    setFailed(false)
    setCancelRequested(false)
    setCancelling(false)
    setCancelError(null)
    completedImplRef.current = null
    failedImplRef.current = null
    if (intervalRef.current) {
      clearInterval(intervalRef.current)
      intervalRef.current = null
    }
    if (!implementationId) {
      onSnapshotChangeRef.current?.(null)
    }
  }, [implementationId])

  useEffect(() => {
    if (!implementationId) {
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
        intervalRef.current = null
      }
      return
    }

    let cancelled = false

    const stopPolling = () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
        intervalRef.current = null
      }
    }

    const poll = async () => {
      try {
        const response = await getImplementationStatus(implementationId)
        if (cancelled) return

        setStatus(response)

        if (response.status === "cancelled") {
          stopPolling()
          setCancelRequested(true)
          setDone(false)
          setFailed(false)
          setError(null)
          publishSnapshot(response, false, false, null)
          return
        }

        if (response.cancel_requested) {
          setCancelRequested(true)
        }

        if (isValidCompletedStatus(response, implementationId)) {
          stopPolling()
          if (completedImplRef.current !== implementationId) {
            completedImplRef.current = implementationId
            setDone(true)
            setFailed(false)
            setError(null)
            publishSnapshot(response, true, false, null)
            if (playSound) {
              playCompletionSound()
            }
            onComplete?.()
          } else {
            publishSnapshot(response, true, false, null)
          }
          return
        }

        if (isDeployFailed(response)) {
          stopPolling()
          const failureMessage = extractDeployFailureMessage(response, platformLabel)
          setError(failureMessage)
          setFailed(true)
          setDone(false)
          publishSnapshot(response, false, true, failureMessage)
          if (failedImplRef.current !== implementationId) {
            failedImplRef.current = implementationId
            onDeployFailed?.(failureMessage)
          }
          return
        }

        setDone(false)
        setFailed(false)
        setError(null)
        publishSnapshot(response, false, false, null)
      } catch (err) {
        if (!cancelled) {
          stopPolling()
          const failureMessage =
            err instanceof Error ? err.message : "Failed to monitor deploy status."
          setError(failureMessage)
          setFailed(true)
          setDone(false)
          publishSnapshot(null, false, true, failureMessage)
          if (failedImplRef.current !== implementationId) {
            failedImplRef.current = implementationId
            onDeployFailed?.(failureMessage)
          }
        }
      }
    }

    void poll()
    intervalRef.current = setInterval(poll, 3000)
    return () => {
      cancelled = true
      stopPolling()
    }
  }, [implementationId, onComplete, onDeployFailed, platformLabel, playSound])

  const progress = computeDeployProgress(status, done, failed)
  const steps = status?.steps ?? []
  const showSuccess = done && status?.status === "completed"
  const showCancelled = status?.status === "cancelled"
  const noChangesMessage = showSuccess && status ? extractLibraryBuildSkipMessage(status) : null
  const canCancel =
    Boolean(implementationId) &&
    !showSuccess &&
    !showCancelled &&
    !failed &&
    status?.cancellable !== false &&
    !status?.publish_started

  const handleCancel = async () => {
    if (!implementationId || cancelling || !canCancel) return
    setCancelling(true)
    setCancelError(null)
    try {
      await cancelImplementation(implementationId)
      setCancelRequested(true)
    } catch (err) {
      setCancelError(err instanceof Error ? err.message : "Failed to cancel Auto Heal.")
    } finally {
      setCancelling(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>
            {failed
              ? `${platformLabel} Deploy Failed`
              : showCancelled
                ? "Auto Heal Cancelled"
              : showSuccess
                ? noChangesMessage
                  ? "No New Changes to Publish"
                  : `${platformLabel} Deploy Complete`
                : `${platformLabel} Deploy in Progress`}
          </DialogTitle>
          <DialogDescription>
            {failed
              ? "The deploy did not complete. Review the error below and fix the issue before retrying."
              : showCancelled
                ? "Auto Heal stopped at a safe checkpoint before publishing."
              : showSuccess
                ? noChangesMessage
                  ? "The heal deploy finished without publishing a new library. See details below for why nothing changed."
                  : "Deploy completed. Tracking has not been runtime-verified yet."
                : "Deploying tags for the selected Auto Heal issues. This may take a minute."}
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
              indicatorClassName={failed ? "bg-red-500" : "bg-success"}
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
            <div className="rounded-md border border-red-300 bg-red-50 px-3 py-3 text-sm text-red-800">
              <div className="mb-1 flex items-center gap-2 font-semibold">
                <AlertCircle className="h-4 w-4 shrink-0" />
                Deploy error
              </div>
              <p className="whitespace-pre-wrap">{error}</p>
            </div>
          ) : null}

          {cancelRequested && !showCancelled ? (
            <div className="rounded-md border border-amber-200 bg-amber-50 px-3 py-3 text-sm text-amber-900">
              Cancellation requested. The current operation will finish, then Auto Heal will stop
              at the next safe checkpoint.
            </div>
          ) : null}

          {cancelError ? (
            <div className="rounded-md border border-red-300 bg-red-50 px-3 py-3 text-sm text-red-800">
              {cancelError}
            </div>
          ) : null}

          {showCancelled ? (
            <div className="rounded-md border border-slate-300 bg-slate-50 px-3 py-3 text-sm text-slate-800">
              No publish was started. Changes created before cancellation may remain as unpublished
              workspace drafts.
            </div>
          ) : null}

          {showSuccess && noChangesMessage ? (
            <div className="rounded-md border border-blue-200 bg-blue-50 px-3 py-3 text-sm text-blue-900">
              <div className="mb-1 flex items-center gap-2 font-semibold">
                <Info className="h-4 w-4 shrink-0" />
                Why this might have happened
              </div>
              <p className="whitespace-pre-wrap">{noChangesMessage}</p>
            </div>
          ) : null}

          {showSuccess && !noChangesMessage ? (
            <div className="space-y-2">
              <div className="rounded-md border border-blue-200 bg-blue-50 px-3 py-2 text-sm text-blue-900">
                {platformLabel} deploy completed. Published — verification pending.
              </div>
              <p className="text-xs text-gray-500">
                Deploy completed is separate from tracking verified. Runtime proof has not confirmed
                the healed interaction yet.
              </p>
            </div>
          ) : null}

          <div className="flex flex-wrap justify-end gap-2">
            {canCancel ? (
              <Button
                type="button"
                variant="destructive"
                disabled={cancelling || cancelRequested}
                onClick={() => void handleCancel()}
              >
                {cancelling
                  ? "Requesting cancellation…"
                  : cancelRequested
                    ? "Cancellation requested"
                    : "Cancel deployment"}
              </Button>
            ) : null}
            <Button
              type="button"
              variant={failed ? "default" : "outline"}
              onClick={() => onOpenChange(false)}
            >
              {showSuccess || showCancelled || failed ? "Close" : "Run in background"}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
