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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { GtmDeployProgressDialog } from "@/components/gtm-deploy-progress-dialog"
import {
  approveDeployRequest,
  cancelDeployRequest,
  listDeployRequestRechecks,
  listDeployRequests,
  normalizeDeployRequestPlatform,
  recheckDeployRequest,
  rejectDeployRequest,
  type DeployRecheckResponse,
  type DeployRequest,
} from "@/lib/api/approvals-api"
import { runApprovedDeployRequest } from "@/lib/approvals-run"
import {
  canReRequest,
  canRequestRollback,
  describeDeployRequest,
  isStrandedApproval,
  matchesDeployRequestFilter,
  type DeployRequestFilter,
} from "@/lib/approvals-status"
import { submitAuditRollbackRequest } from "@/lib/audit-auto-heal-service"
import { getStoredUserRole, isAdminRole, isViewerRole } from "@/lib/user-roles"
import { isApprovalEnabled, loadApprovalMode } from "@/lib/approval-mode"
import { useVisibleInterval } from "@/hooks/use-visible-interval"
import { ApiError } from "@/lib/api-config"
import { formatRecheckSummary, recheckMethodLabel } from "@/lib/heal-recheck"
import { trackActiveDeployment } from "@/lib/active-deployment"

const TONE_CLASSES: Record<string, string> = {
  pending: "border-amber-200 bg-amber-50 text-amber-800",
  running: "border-indigo-200 bg-indigo-50 text-indigo-700",
  success: "border-emerald-200 bg-emerald-50 text-emerald-800",
  failure: "border-red-200 bg-red-50 text-red-700",
  muted: "border-gray-200 bg-gray-50 text-gray-600",
}

const FILTER_OPTIONS: Array<{ value: DeployRequestFilter; label: string }> = [
  { value: "all", label: "All statuses" },
  { value: "pending", label: "Pending" },
  { value: "awaiting_run", label: "Approved — awaiting run" },
  { value: "completed", label: "Healed / rolled back" },
  { value: "failed", label: "Failed" },
  { value: "rejected", label: "Rejected" },
  { value: "cancelled", label: "Cancelled" },
]

function actionLabel(request: DeployRequest): string {
  if (request.action === "rollback") return "Rollback"
  if (request.action === "heal") return "Auto Heal"
  return "Legacy request"
}

function platformLabel(request: DeployRequest): string {
  const platform = normalizeDeployRequestPlatform(request.deployment_type)
  if (platform === "gtm") return "GTM"
  if (platform === "aep") return "AEP Web SDK"
  return "Adobe Launch"
}

function scopeLines(request: DeployRequest): string[] {
  const summary = request.payload_summary
  if (!summary) return []
  const lines: string[] = []
  if (summary.heal_url) lines.push(`Site: ${summary.heal_url}`)
  if (request.action === "rollback" && summary.implementation_id) {
    lines.push(`Rolls back deploy: ${summary.implementation_id}`)
    if (summary.include_base) {
      lines.push("Also removes the base deployment (include_base)")
    }
  }
  if (summary.categories?.length) lines.push(`Categories: ${summary.categories.join(", ")}`)
  if (summary.scenario_ids?.length) lines.push(`Scenarios: ${summary.scenario_ids.length}`)
  if (summary.row_count) lines.push(`Audited rows: ${summary.row_count}`)
  if (summary.publish_environment) lines.push(`Publish to: ${summary.publish_environment}`)
  return lines
}

export default function ApprovalsPage() {
  const role = getStoredUserRole()
  const isAdmin = isAdminRole(role)
  const isViewer = isViewerRole(role)
  const [approvalGateOn, setApprovalGateOn] = React.useState(isApprovalEnabled)

  React.useEffect(() => {
    void loadApprovalMode().then(setApprovalGateOn)
  }, [])

  const [requests, setRequests] = React.useState<DeployRequest[]>([])
  const [loaded, setLoaded] = React.useState(false)
  const [filter, setFilter] = React.useState<DeployRequestFilter>("all")
  const [notice, setNotice] = React.useState<string | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [busyId, setBusyId] = React.useState<number | null>(null)

  const [rejectTarget, setRejectTarget] = React.useState<DeployRequest | null>(null)
  const [rejectReason, setRejectReason] = React.useState("")
  const [rejecting, setRejecting] = React.useState(false)
  const [rejectError, setRejectError] = React.useState<string | null>(null)

  const [progressImplementationId, setProgressImplementationId] = React.useState<string | null>(null)
  const [progressPlatform, setProgressPlatform] = React.useState("GTM")
  const [progressOpen, setProgressOpen] = React.useState(false)
  const [recheckBusyId, setRecheckBusyId] = React.useState<number | null>(null)
  const [recheckByRequest, setRecheckByRequest] = React.useState<
    Record<number, DeployRecheckResponse[]>
  >({})

  const refresh = React.useCallback(async () => {
    if (isViewer || !approvalGateOn) return
    try {
      setRequests(await listDeployRequests())
      setError(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load deploy requests.")
    } finally {
      setLoaded(true)
    }
  }, [isViewer, approvalGateOn])
  useVisibleInterval(refresh, 30_000)

  React.useEffect(() => {
    if (isViewer) return
    const approvedHealIds = requests
      .filter(
        (request) =>
          request.status === "approved" &&
          request.action === "heal" &&
          request.run_status === "completed"
      )
      .map((request) => request.id)
    if (!approvedHealIds.length) return
    void Promise.all(
      approvedHealIds.map(async (id) => {
        try {
          const rows = await listDeployRequestRechecks(id)
          return [id, rows] as const
        } catch {
          return [id, []] as const
        }
      })
    ).then((entries) => {
      setRecheckByRequest(Object.fromEntries(entries))
    })
  }, [isViewer, requests])

  const handleRecheck = React.useCallback(
    async (request: DeployRequest) => {
      if (recheckBusyId != null) return
      setRecheckBusyId(request.id)
      setError(null)
      try {
        const result = await recheckDeployRequest(request.id)
        const listed = await listDeployRequestRechecks(request.id)
        setRecheckByRequest((prev) => ({ ...prev, [request.id]: listed }))
        setNotice(
          `Re-check for request #${request.id}: ${formatRecheckSummary(result)}`
        )
      } catch (err) {
        setError(err instanceof Error ? err.message : "Re-check failed.")
      } finally {
        setRecheckBusyId(null)
      }
    },
    [recheckBusyId]
  )

  const executeRun = React.useCallback(
    async (request: DeployRequest) => {
      try {
        const result = await runApprovedDeployRequest(request)
        if (request.action === "heal") {
          const label = platformLabel(request)
          setProgressImplementationId(result.implementationId)
          setProgressPlatform(label)
          trackActiveDeployment({
            implementationId: result.implementationId,
            platformLabel: label,
            projectId: request.project_id,
            originPath: window.location.pathname + window.location.search,
          })
          setProgressOpen(true)
          setNotice(`Run started for request #${request.id}.`)
        } else {
          const warningSuffix = result.warnings?.length
            ? ` (with warnings: ${result.warnings.join("; ")})`
            : ""
          setNotice(`Rollback for request #${request.id} completed.${warningSuffix}`)
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "The run failed to start.")
      } finally {
        refresh().catch(() => {})
      }
    },
    [refresh]
  )

  const handleApproveAndRun = React.useCallback(
    async (request: DeployRequest) => {
      if (busyId != null) return
      setBusyId(request.id)
      setError(null)
      setNotice(null)
      try {
        // Credentials come from the project's saved Configuration connection
        // (hydrated server-side). GTM uses its stored refresh token.
        let approved = request
        if (request.status === "pending") {
          approved = { ...request, ...(await approveDeployRequest(request.id)) }
        }
        await executeRun(approved)
      } catch (err) {
        setError(err instanceof Error ? err.message : "Approve & Run failed.")
        refresh().catch(() => {})
      } finally {
        setBusyId(null)
      }
    },
    [busyId, executeRun, refresh]
  )

  const handleReject = React.useCallback(async () => {
    if (!rejectTarget || !rejectReason.trim() || rejecting) return
    setRejecting(true)
    setRejectError(null)
    try {
      await rejectDeployRequest(rejectTarget.id, rejectReason.trim())
      setRejectTarget(null)
      setRejectReason("")
      setNotice("Request rejected — the requester sees your reason next to the status.")
      refresh().catch(() => {})
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        // Decided already (a concurrent decision, or our own earlier call that
        // outlived a client timeout) — nothing left to do in this dialog.
        setRejectTarget(null)
        setRejectReason("")
        setNotice("This request was already decided — the list has been refreshed.")
        refresh().catch(() => {})
        return
      }
      // Keep the dialog open and show the reason INSIDE it (a page banner
      // hides behind the overlay).
      setRejectError(err instanceof Error ? err.message : "Failed to reject the request.")
    } finally {
      setRejecting(false)
    }
  }, [refresh, rejectReason, rejectTarget, rejecting])

  const handleCancel = React.useCallback(
    async (request: DeployRequest) => {
      if (busyId != null) return
      setBusyId(request.id)
      try {
        await cancelDeployRequest(request.id)
        setNotice(`Request #${request.id} cancelled.`)
        refresh().catch(() => {})
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to cancel the request.")
      } finally {
        setBusyId(null)
      }
    },
    [busyId, refresh]
  )

  const handleRequestRollback = React.useCallback(
    async (request: DeployRequest) => {
      if (busyId != null || !request.implementation_id) return
      setBusyId(request.id)
      try {
        const payload = request.payload ?? {}
        // Keep the audited rows attached so the audit-table chips still map.
        await submitAuditRollbackRequest(
          request.deployment_type,
          request.project_id,
          request.config_id,
          request.implementation_id,
          {
            rowKeys: Array.isArray(payload.row_keys) ? (payload.row_keys as string[]) : [],
            scenarioIds: Array.isArray(payload.scenario_ids)
              ? (payload.scenario_ids as string[])
              : [],
            healUrl: typeof payload.heal_url === "string" ? payload.heal_url : undefined,
          }
        )
        setNotice("Rollback request sent for approval.")
        refresh().catch(() => {})
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to send the rollback request.")
      } finally {
        setBusyId(null)
      }
    },
    [busyId, refresh]
  )

  if (!approvalGateOn) {
    return (
      <div className="mx-auto max-w-3xl px-6 py-10">
        <h1 className="text-xl font-semibold">Approvals disabled</h1>
        <p className="mt-3 text-sm text-muted-foreground">
          The manager-approval gate is turned off (
          <code className="rounded bg-muted px-1">APPROVAL_ENABLED=false</code>
          ). Heal and rollback run immediately for editors and admins — no queue is
          used. Set <code className="rounded bg-muted px-1">APPROVAL_ENABLED=true</code>{" "}
          in <code className="rounded bg-muted px-1">backend/.env</code> (and{" "}
          <code className="rounded bg-muted px-1">VITE_APPROVAL_ENABLED=true</code> in{" "}
          <code className="rounded bg-muted px-1">frontend/.env</code>), then restart
          to re-enable this page.
        </p>
      </div>
    )
  }

  if (isViewer) {
    return (
      <div className="mx-auto max-w-3xl px-6 py-10">
        <h1 className="text-xl font-semibold">Approvals</h1>
        <p className="mt-3 text-sm text-muted-foreground">
          Viewers have read-only access to all projects and audit results. Heal and
          rollback requests are filed by editors and approved by admins — their state
          shows on the audit rows you are viewing.
        </p>
      </div>
    )
  }

  const visible = requests.filter((request) => matchesDeployRequestFilter(request, filter))

  return (
    <div className="mx-auto max-w-5xl space-y-4 px-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{isAdmin ? "Approvals" : "My Requests"}</h1>
          <p className="text-sm text-muted-foreground">
            {isAdmin
              ? "Review what each request will change, then Approve & Run it — or reject it with a reason."
              : "Every Auto Heal / Rollback you request is listed here with its live outcome. An admin reviews, approves and runs each one."}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Select value={filter} onValueChange={(value) => setFilter(value as DeployRequestFilter)}>
            <SelectTrigger className="w-[210px]">
              <SelectValue placeholder="Filter status" />
            </SelectTrigger>
            <SelectContent>
              {FILTER_OPTIONS.map((option) => (
                <SelectItem key={option.value} value={option.value}>
                  {option.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <Button type="button" variant="outline" size="sm" onClick={() => refresh().catch(() => {})}>
            Refresh
          </Button>
        </div>
      </div>

      {notice ? (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-900">
          {notice}
        </div>
      ) : null}
      {error ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      {!loaded ? (
        <div className="py-10 text-center text-sm text-muted-foreground">Loading requests…</div>
      ) : visible.length === 0 ? (
        <div className="rounded-md border border-dashed px-6 py-10 text-center text-sm text-muted-foreground">
          {requests.length === 0
            ? isAdmin
              ? "No deploy requests yet. Editors file them from the audit results page."
              : "You have not requested any heals or rollbacks yet. Use Request Auto Heal on the audit results page."
            : "No requests match this filter."}
        </div>
      ) : (
        <ul className="space-y-3">
          {visible.map((request) => {
            const description = describeDeployRequest(request)
            const busy = busyId === request.id
            const stranded = isStrandedApproval(request)
            const lines = scopeLines(request)
            const rechecks = recheckByRequest[request.id] ?? []
            const latestRecheck = rechecks.length ? rechecks[rechecks.length - 1] : null
            const canRecheck =
              request.status === "approved" &&
              request.action === "heal" &&
              request.run_status === "completed"
            return (
              <li key={request.id} className="rounded-lg border bg-background p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold">
                        {actionLabel(request)} · {platformLabel(request)}
                      </span>
                      <span
                        className={`inline-flex items-center rounded border px-2 py-0.5 text-xs ${
                          TONE_CLASSES[description.tone] || TONE_CLASSES.muted
                        }`}
                        title={description.comment ?? undefined}
                      >
                        {description.label}
                      </span>
                      {!request.runnable ? (
                        <span className="inline-flex items-center rounded border border-gray-200 bg-gray-50 px-2 py-0.5 text-xs text-gray-600">
                          legacy — cannot run
                        </span>
                      ) : null}
                    </div>
                    <div className="text-sm text-foreground">
                      {request.project_title ?? `Project ${request.project_id}`}
                      <span className="text-muted-foreground"> · request #{request.id}</span>
                    </div>
                    <div className="text-xs text-muted-foreground">
                      Requested by {request.requested_by_email ?? "unknown"}
                      {request.created_at
                        ? ` on ${new Date(request.created_at).toLocaleString()}`
                        : ""}
                    </div>
                    {lines.length ? (
                      <ul className="mt-1 space-y-0.5 text-xs text-muted-foreground">
                        {lines.map((line) => (
                          <li key={line}>{line}</li>
                        ))}
                      </ul>
                    ) : null}
                    {description.comment && description.tone === "failure" ? (
                      <div className="mt-1 text-xs text-red-700">{description.comment}</div>
                    ) : null}
                    {latestRecheck ? (
                      <div
                        className={`mt-2 rounded border px-2 py-1 text-xs ${
                          latestRecheck.regression_detected
                            ? "border-red-200 bg-red-50 text-red-800"
                            : "border-gray-200 bg-gray-50 text-gray-700"
                        }`}
                      >
                        <span className="font-medium">
                          {recheckMethodLabel(latestRecheck.recheck_method)}:
                        </span>{" "}
                        {formatRecheckSummary(latestRecheck)}
                        {latestRecheck.last_verified_at ? (
                          <span className="block text-[0.65rem] text-muted-foreground">
                            Last verified {new Date(latestRecheck.last_verified_at).toLocaleString()}
                          </span>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-2">
                    {canRecheck ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={recheckBusyId != null}
                        onClick={() => handleRecheck(request).catch(() => {})}
                      >
                        {recheckBusyId === request.id ? "Re-checking…" : "Re-check heal"}
                      </Button>
                    ) : null}
                    {isAdmin && request.status === "pending" && request.runnable ? (
                      <>
                        {/* Disabled buttons get pointer-events-none, so the
                            reason must live on a hover-capable wrapper AND as
                            a visible note below. */}
                        <span
                          title={
                            request.project_connected
                              ? undefined
                              : "Connect this project to Adobe first — Save Configuration on its audit page"
                          }
                        >
                          <Button
                            type="button"
                            size="sm"
                            disabled={busy || !request.project_connected}
                            title={
                              request.project_connected
                                ? "Approve this request and run it now"
                                : undefined
                            }
                            onClick={() => handleApproveAndRun(request).catch(() => {})}
                          >
                            {busy ? "Running…" : "Approve & Run"}
                          </Button>
                        </span>
                        {!request.project_connected ? (
                          <span className="max-w-[230px] text-right text-xs text-amber-700">
                            Connect this project to Adobe first — open its audit page
                            and use Save Configuration. Approve &amp; Run enables
                            automatically.
                          </span>
                        ) : null}
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="border-red-200 text-red-700 hover:bg-red-50"
                          disabled={busy}
                          onClick={() => {
                            setRejectTarget(request)
                            setRejectReason("")
                          }}
                        >
                          Reject
                        </Button>
                      </>
                    ) : null}
                    {isAdmin && request.status === "pending" && !request.runnable ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="border-red-200 text-red-700 hover:bg-red-50"
                        disabled={busy}
                        onClick={() => {
                          setRejectTarget(request)
                          setRejectReason("")
                        }}
                      >
                        Reject
                      </Button>
                    ) : null}
                    {isAdmin && stranded && request.runnable ? (
                      <>
                        <span
                          title={
                            request.project_connected
                              ? undefined
                              : "Connect this project to Adobe first — Save Configuration on its audit page"
                          }
                        >
                          <Button
                            type="button"
                            size="sm"
                            disabled={busy || !request.project_connected}
                            title={
                              request.project_connected
                                ? "This approval was never executed — run it now"
                                : undefined
                            }
                            onClick={() => {
                              setBusyId(request.id)
                              executeRun(request).finally(() => setBusyId(null)).catch(() => {})
                            }}
                          >
                            {busy ? "Running…" : "Run"}
                          </Button>
                        </span>
                        {!request.project_connected ? (
                          <span className="max-w-[230px] text-right text-xs text-amber-700">
                            Connect this project to Adobe first — open its audit page
                            and use Save Configuration.
                          </span>
                        ) : null}
                      </>
                    ) : null}
                    {!isAdmin && request.status === "pending" ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={busy}
                        onClick={() => handleCancel(request).catch(() => {})}
                      >
                        {busy ? "Cancelling…" : "Cancel"}
                      </Button>
                    ) : null}
                    {!isAdmin && canRequestRollback(request, requests) ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="border-amber-200 text-amber-800 hover:bg-amber-50"
                        disabled={busy}
                        title="Ask an admin to undo this heal deploy"
                        onClick={() => handleRequestRollback(request).catch(() => {})}
                      >
                        {busy ? "Requesting…" : "Request rollback"}
                      </Button>
                    ) : null}
                    {!isAdmin && canReRequest(request) ? (
                      <span className="max-w-[220px] text-right text-xs text-muted-foreground">
                        Select the rows again on the audit page to send a new request.
                      </span>
                    ) : null}
                  </div>
                </div>
              </li>
            )
          })}
        </ul>
      )}

      <Dialog
        open={rejectTarget != null}
        onOpenChange={(open) => {
          if (!open) {
            setRejectTarget(null)
            setRejectReason("")
            setRejectError(null)
          }
        }}
      >
        <DialogContent className="sm:max-w-[440px]">
          <DialogHeader>
            <DialogTitle>Reject request #{rejectTarget?.id}</DialogTitle>
            <DialogDescription>
              The requester sees your reason next to the rejected status.
            </DialogDescription>
          </DialogHeader>
          <Textarea
            value={rejectReason}
            onChange={(e) => setRejectReason(e.target.value)}
            placeholder="Why is this request being rejected?"
            rows={3}
          />
          {rejectError ? (
            <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
              {rejectError}
            </div>
          ) : null}
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              disabled={rejecting}
              onClick={() => setRejectTarget(null)}
            >
              Back
            </Button>
            <Button
              type="button"
              className="bg-red-600 hover:bg-red-700"
              disabled={!rejectReason.trim() || rejecting}
              onClick={() => handleReject().catch(() => {})}
            >
              {rejecting ? "Rejecting…" : "Reject request"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <GtmDeployProgressDialog
        open={progressOpen}
        implementationId={progressImplementationId}
        onOpenChange={setProgressOpen}
        onComplete={() => refresh().catch(() => {})}
        onDeployFailed={() => refresh().catch(() => {})}
        platformLabel={progressPlatform}
        playSound={false}
      />
    </div>
  )
}
