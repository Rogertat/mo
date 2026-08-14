"use client"

import * as React from "react"
import { formatRegionalDateTime } from "@/lib/regional-time"
import { useRegionalTime } from "@/context/regional-time-context"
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

function pushRollbackScopeLines(
  lines: string[],
  summary: NonNullable<DeployRequest["payload_summary"]>
): void {
  if (!summary.implementation_id) return
  lines.push(`Rolls back deploy: ${summary.implementation_id}`)
  if (summary.include_base) {
    lines.push("Also removes the base deployment (include_base)")
  }
}

function scopeLines(request: DeployRequest): string[] {
  const summary = request.payload_summary
  if (!summary) return []
  const lines: string[] = []
  if (summary.heal_url) lines.push(`Site: ${summary.heal_url}`)
  if (request.action === "rollback") {
    pushRollbackScopeLines(lines, summary)
  }
  if (summary.categories?.length) lines.push(`Categories: ${summary.categories.join(", ")}`)
  if (summary.scenario_ids?.length) lines.push(`Scenarios: ${summary.scenario_ids.length}`)
  if (summary.row_count) lines.push(`Audited rows: ${summary.row_count}`)
  if (summary.publish_environment) lines.push(`Publish to: ${summary.publish_environment}`)
  return lines
}

function emptyRequestsMessage(
  isAdmin: boolean,
  totalCount: number
): string {
  if (totalCount === 0) {
    if (isAdmin) {
      return "No deploy requests yet. Editors file them from the audit results page."
    }
    return "You have not requested any heals or rollbacks yet. Use Request Auto Heal on the audit results page."
  }
  return "No requests match this filter."
}

function ConnectProjectHint({ compact }: Readonly<{ compact?: boolean }>) {
  return (
    <span className="max-w-[230px] text-right text-xs text-amber-700">
      {compact
        ? "Connect this project to Adobe first — open its audit page and use Save Configuration."
        : "Connect this project to Adobe first — open its audit page and use Save Configuration. Approve & Run enables automatically."}
    </span>
  )
}

function AdminRequestActions(props: Readonly<{
  request: DeployRequest
  busy: boolean
  showPendingRunnable: boolean
  showPendingLegacy: boolean
  showStranded: boolean
  onApproveAndRun: (request: DeployRequest) => void
  onReject: (request: DeployRequest) => void
  onRunStranded: (request: DeployRequest) => void
}>) {
  const {
    request,
    busy,
    showPendingRunnable,
    showPendingLegacy,
    showStranded,
    onApproveAndRun,
    onReject,
    onRunStranded,
  } = props

  return (
    <>
      {showPendingRunnable ? (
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
                  ? "Approve this request and run it now"
                  : undefined
              }
              onClick={() => onApproveAndRun(request)}
            >
              {busy ? "Running…" : "Approve & Run"}
            </Button>
          </span>
          {!request.project_connected ? <ConnectProjectHint /> : null}
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="border-red-200 text-red-700 hover:bg-red-50"
            disabled={busy}
            onClick={() => onReject(request)}
          >
            Reject
          </Button>
        </>
      ) : null}
      {showPendingLegacy ? (
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="border-red-200 text-red-700 hover:bg-red-50"
          disabled={busy}
          onClick={() => onReject(request)}
        >
          Reject
        </Button>
      ) : null}
      {showStranded ? (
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
              onClick={() => onRunStranded(request)}
            >
              {busy ? "Running…" : "Run"}
            </Button>
          </span>
          {!request.project_connected ? <ConnectProjectHint compact /> : null}
        </>
      ) : null}
    </>
  )
}

type DeployRequestCardProps = Readonly<{
  request: DeployRequest
  allRequests: DeployRequest[]
  isAdmin: boolean
  busy: boolean
  recheckBusyId: number | null
  rechecks: DeployRecheckResponse[]
  onRecheck: (request: DeployRequest) => void
  onApproveAndRun: (request: DeployRequest) => void
  onReject: (request: DeployRequest) => void
  onRunStranded: (request: DeployRequest) => void
  onCancel: (request: DeployRequest) => void
  onRequestRollback: (request: DeployRequest) => void
}>

function RequestRecheckBanner({ recheck }: Readonly<{ recheck: DeployRecheckResponse }>) {
  const toneClass = recheck.regression_detected
    ? "border-red-200 bg-red-50 text-red-800"
    : "border-gray-200 bg-gray-50 text-gray-700"
  return (
    <div className={`mt-2 rounded border px-2 py-1 text-xs ${toneClass}`}>
      <span className="font-medium">{recheckMethodLabel(recheck.recheck_method)}:</span>{" "}
      {formatRecheckSummary(recheck)}
      {recheck.last_verified_at ? (
        <span className="block text-[0.65rem] text-muted-foreground">
          Last verified {formatRegionalDateTime(recheck.last_verified_at)}
        </span>
      ) : null}
    </div>
  )
}

function EditorRequestActions(props: Readonly<{
  request: DeployRequest
  allRequests: DeployRequest[]
  busy: boolean
  onCancel: (request: DeployRequest) => void
  onRequestRollback: (request: DeployRequest) => void
}>) {
  const { request, allRequests, busy, onCancel, onRequestRollback } = props
  const showCancel = request.status === "pending"
  const showRollback = canRequestRollback(request, allRequests)
  const showReRequestHint = canReRequest(request)
  if (!showCancel && !showRollback && !showReRequestHint) return null

  return (
    <>
      {showCancel ? (
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={busy}
          onClick={() => onCancel(request)}
        >
          {busy ? "Cancelling…" : "Cancel"}
        </Button>
      ) : null}
      {showRollback ? (
        <Button
          type="button"
          size="sm"
          variant="outline"
          className="border-amber-200 text-amber-800 hover:bg-amber-50"
          disabled={busy}
          title="Ask an admin to undo this heal deploy"
          onClick={() => onRequestRollback(request)}
        >
          {busy ? "Requesting…" : "Request rollback"}
        </Button>
      ) : null}
      {showReRequestHint ? (
        <span className="max-w-[220px] text-right text-xs text-muted-foreground">
          Select the rows again on the audit page to send a new request.
        </span>
      ) : null}
    </>
  )
}

function RequestCardSummary(props: Readonly<{
  request: DeployRequest
  description: ReturnType<typeof describeDeployRequest>
  lines: string[]
  latestRecheck: DeployRecheckResponse | null
}>) {
  const { request, description, lines, latestRecheck } = props
  return (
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
        {request.created_at ? ` on ${formatRegionalDateTime(request.created_at)}` : ""}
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
      {latestRecheck ? <RequestRecheckBanner recheck={latestRecheck} /> : null}
    </div>
  )
}

function DeployRequestCard({
  request,
  allRequests,
  isAdmin,
  busy,
  recheckBusyId,
  rechecks,
  onRecheck,
  onApproveAndRun,
  onReject,
  onRunStranded,
  onCancel,
  onRequestRollback,
}: DeployRequestCardProps) {
  const description = describeDeployRequest(request)
  const stranded = isStrandedApproval(request)
  const lines = scopeLines(request)
  const latestRecheck = rechecks.length ? rechecks[rechecks.length - 1] : null
  const canRecheck =
    request.status === "approved" &&
    request.action === "heal" &&
    request.run_status === "completed"
  const showAdminPendingRunnable =
    isAdmin && request.status === "pending" && request.runnable
  const showAdminPendingLegacy =
    isAdmin && request.status === "pending" && !request.runnable
  const showAdminStranded = isAdmin && stranded && request.runnable

  return (
    <li className="rounded-lg border bg-background p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <RequestCardSummary
          request={request}
          description={description}
          lines={lines}
          latestRecheck={latestRecheck}
        />
        <div className="flex shrink-0 flex-col items-end gap-2">
          {canRecheck ? (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={recheckBusyId != null}
              onClick={() => onRecheck(request)}
            >
              {recheckBusyId === request.id ? "Re-checking…" : "Re-check heal"}
            </Button>
          ) : null}
          <AdminRequestActions
            request={request}
            busy={busy}
            showPendingRunnable={showAdminPendingRunnable}
            showPendingLegacy={showAdminPendingLegacy}
            showStranded={showAdminStranded}
            onApproveAndRun={onApproveAndRun}
            onReject={onReject}
            onRunStranded={onRunStranded}
          />
          {!isAdmin ? (
            <EditorRequestActions
              request={request}
              allRequests={allRequests}
              busy={busy}
              onCancel={onCancel}
              onRequestRollback={onRequestRollback}
            />
          ) : null}
        </div>
      </div>
    </li>
  )
}

function ApprovalsDisabledNotice() {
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

function ApprovalsViewerNotice() {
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

function RejectRequestDialog(props: Readonly<{
  rejectTarget: DeployRequest | null
  rejectReason: string
  rejectError: string | null
  rejecting: boolean
  onReasonChange: (value: string) => void
  onClose: () => void
  onConfirm: () => void
}>) {
  const {
    rejectTarget,
    rejectReason,
    rejectError,
    rejecting,
    onReasonChange,
    onClose,
    onConfirm,
  } = props
  return (
    <Dialog
      open={rejectTarget != null}
      onOpenChange={(open) => {
        if (!open) onClose()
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
          onChange={(e) => onReasonChange(e.target.value)}
          placeholder="Why is this request being rejected?"
          rows={3}
        />
        {rejectError ? (
          <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {rejectError}
          </div>
        ) : null}
        <DialogFooter>
          <Button type="button" variant="outline" disabled={rejecting} onClick={onClose}>
            Back
          </Button>
          <Button
            type="button"
            className="bg-red-600 hover:bg-red-700"
            disabled={!rejectReason.trim() || rejecting}
            onClick={onConfirm}
          >
            {rejecting ? "Rejecting…" : "Reject request"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function ApprovalsQueueBody(props: Readonly<{
  isAdmin: boolean
  loaded: boolean
  notice: string | null
  error: string | null
  filter: DeployRequestFilter
  requests: DeployRequest[]
  visible: DeployRequest[]
  busyId: number | null
  recheckBusyId: number | null
  recheckByRequest: Record<number, DeployRecheckResponse[]>
  onFilterChange: (filter: DeployRequestFilter) => void
  onRefresh: () => void
  onRecheck: (request: DeployRequest) => void
  onApproveAndRun: (request: DeployRequest) => void
  onReject: (request: DeployRequest) => void
  onRunStranded: (request: DeployRequest) => void
  onCancel: (request: DeployRequest) => void
  onRequestRollback: (request: DeployRequest) => void
}>) {
  const {
    isAdmin,
    loaded,
    notice,
    error,
    filter,
    requests,
    visible,
    busyId,
    recheckBusyId,
    recheckByRequest,
    onFilterChange,
    onRefresh,
    onRecheck,
    onApproveAndRun,
    onReject,
    onRunStranded,
    onCancel,
    onRequestRollback,
  } = props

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
          <Select
            value={filter}
            onValueChange={(value) => onFilterChange(value as DeployRequestFilter)}
          >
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
          <Button type="button" variant="outline" size="sm" onClick={onRefresh}>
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
      ) : null}
      {loaded && visible.length === 0 ? (
        <div className="rounded-md border border-dashed px-6 py-10 text-center text-sm text-muted-foreground">
          {emptyRequestsMessage(isAdmin, requests.length)}
        </div>
      ) : null}
      {loaded && visible.length > 0 ? (
        <ul className="space-y-3">
          {visible.map((request) => (
            <DeployRequestCard
              key={request.id}
              request={request}
              allRequests={requests}
              isAdmin={isAdmin}
              busy={busyId === request.id}
              recheckBusyId={recheckBusyId}
              rechecks={recheckByRequest[request.id] ?? []}
              onRecheck={onRecheck}
              onApproveAndRun={onApproveAndRun}
              onReject={onReject}
              onRunStranded={onRunStranded}
              onCancel={onCancel}
              onRequestRollback={onRequestRollback}
            />
          ))}
        </ul>
      ) : null}
    </div>
  )
}

async function loadRechecksForApprovedHeals(
  requests: DeployRequest[]
): Promise<Record<number, DeployRecheckResponse[]>> {
  const approvedHealIds = requests
    .filter(
      (request) =>
        request.status === "approved" &&
        request.action === "heal" &&
        request.run_status === "completed"
    )
    .map((request) => request.id)
  if (!approvedHealIds.length) return {}
  const entries = await Promise.all(
    approvedHealIds.map(async (id) => {
      try {
        const rows = await listDeployRequestRechecks(id)
        return [id, rows] as const
      } catch {
        return [id, []] as const
      }
    })
  )
  return Object.fromEntries(entries)
}

async function runApproveAndExecute(options: {
  request: DeployRequest
  executeRun: (request: DeployRequest) => Promise<void>
}): Promise<void> {
  const { request, executeRun } = options
  let approved = request
  if (request.status === "pending") {
    approved = { ...request, ...(await approveDeployRequest(request.id)) }
  }
  await executeRun(approved)
}

async function executeApprovedRun(options: {
  request: DeployRequest
  setProgressImplementationId: (id: string | null) => void
  setProgressPlatform: (label: string) => void
  setProgressOpen: (open: boolean) => void
  setNotice: (msg: string | null) => void
}): Promise<void> {
  const {
    request,
    setProgressImplementationId,
    setProgressPlatform,
    setProgressOpen,
    setNotice,
  } = options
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
    return
  }
  const warningSuffix = result.warnings?.length
    ? ` (with warnings: ${result.warnings.join("; ")})`
    : ""
  setNotice(`Rollback for request #${request.id} completed.${warningSuffix}`)
}

async function rejectDeployWithConflictHandling(options: {
  rejectTarget: DeployRequest
  rejectReason: string
  setRejectTarget: (v: DeployRequest | null) => void
  setRejectReason: (v: string) => void
  setNotice: (v: string | null) => void
  setRejectError: (v: string | null) => void
  refresh: () => Promise<void>
}): Promise<void> {
  const {
    rejectTarget,
    rejectReason,
    setRejectTarget,
    setRejectReason,
    setNotice,
    setRejectError,
    refresh,
  } = options
  try {
    await rejectDeployRequest(rejectTarget.id, rejectReason.trim())
    setRejectTarget(null)
    setRejectReason("")
    setNotice("Request rejected — the requester sees your reason next to the status.")
    refresh().catch(() => {})
  } catch (err) {
    if (err instanceof ApiError && err.status === 409) {
      setRejectTarget(null)
      setRejectReason("")
      setNotice("This request was already decided — the list has been refreshed.")
      refresh().catch(() => {})
      return
    }
    setRejectError(err instanceof Error ? err.message : "Failed to reject the request.")
  }
}

async function submitRollbackForRequest(options: {
  request: DeployRequest
  setNotice: (v: string | null) => void
  setError: (v: string | null) => void
  refresh: () => Promise<void>
}): Promise<void> {
  const { request, setNotice, setError, refresh } = options
  if (!request.implementation_id) return
  try {
    const payload = request.payload ?? {}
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
  }
}

export default function ApprovalsPage() {
  useRegionalTime()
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
    void loadRechecksForApprovedHeals(requests).then(setRecheckByRequest)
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
        await executeApprovedRun({
          request,
          setProgressImplementationId,
          setProgressPlatform,
          setProgressOpen,
          setNotice,
        })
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
        await runApproveAndExecute({ request, executeRun })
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
      await rejectDeployWithConflictHandling({
        rejectTarget,
        rejectReason,
        setRejectTarget,
        setRejectReason,
        setNotice,
        setRejectError,
        refresh,
      })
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
        await submitRollbackForRequest({
          request,
          setNotice,
          setError,
          refresh,
        })
      } finally {
        setBusyId(null)
      }
    },
    [busyId, refresh]
  )

  if (!approvalGateOn) {
    return <ApprovalsDisabledNotice />
  }

  if (isViewer) {
    return <ApprovalsViewerNotice />
  }

  const visible = requests.filter((request) => matchesDeployRequestFilter(request, filter))

  return (
    <>
      <ApprovalsQueueBody
        isAdmin={isAdmin}
        loaded={loaded}
        notice={notice}
        error={error}
        filter={filter}
        requests={requests}
        visible={visible}
        busyId={busyId}
        recheckBusyId={recheckBusyId}
        recheckByRequest={recheckByRequest}
        onFilterChange={setFilter}
        onRefresh={() => refresh().catch(() => {})}
        onRecheck={(r) => handleRecheck(r).catch(() => {})}
        onApproveAndRun={(r) => handleApproveAndRun(r).catch(() => {})}
        onReject={(r) => {
          setRejectTarget(r)
          setRejectReason("")
        }}
        onRunStranded={(r) => {
          setBusyId(r.id)
          executeRun(r).finally(() => setBusyId(null)).catch(() => {})
        }}
        onCancel={(r) => handleCancel(r).catch(() => {})}
        onRequestRollback={(r) => handleRequestRollback(r).catch(() => {})}
      />
      <RejectRequestDialog
        rejectTarget={rejectTarget}
        rejectReason={rejectReason}
        rejectError={rejectError}
        rejecting={rejecting}
        onReasonChange={setRejectReason}
        onClose={() => {
          setRejectTarget(null)
          setRejectReason("")
          setRejectError(null)
        }}
        onConfirm={() => handleReject().catch(() => {})}
      />
      <GtmDeployProgressDialog
        open={progressOpen}
        implementationId={progressImplementationId}
        onOpenChange={setProgressOpen}
        onComplete={() => refresh().catch(() => {})}
        onDeployFailed={() => refresh().catch(() => {})}
        platformLabel={progressPlatform}
        playSound={false}
      />
    </>
  )
}
