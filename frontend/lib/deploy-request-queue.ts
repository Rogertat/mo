/**
 * Pure view-model for the deploy request queue (WBS 3.1).
 *
 * Mirrors the backend state machine (services/deploy_request_queue.py) so the
 * queue UI — status badge + which action buttons to show — is unit-testable
 * without React. Field names match the backend /api/deploy-requests response
 * (deployment_type / requested_by_* / reviewed_by_* / review_comment).
 */

export type DeployRequestStatus = "pending" | "approved" | "rejected" | "cancelled"

export type DeployDecisionAction = "approve" | "reject" | "cancel"

export interface DeployRequest {
  id: number
  project_id: number
  config_id: number | null
  deployment_type: string
  status: string
  requested_by_user_id: number | null
  requested_by_email: string | null
  requested_by_role: string | null
  reviewed_by_user_id: number | null
  reviewed_by_email: string | null
  review_comment: string | null
  implementation_id: string | null
  available_actions?: string[]
  created_at: string | null
  updated_at: string | null
}

/** Decision actions valid from each status (matches backend ALLOWED_TRANSITIONS). */
const ACTIONS_BY_STATUS: Record<DeployRequestStatus, DeployDecisionAction[]> = {
  pending: ["approve", "reject", "cancel"],
  approved: [],
  rejected: [],
  cancelled: [],
}

export const TERMINAL_STATUSES: ReadonlySet<string> = new Set(["approved", "rejected", "cancelled"])

export function normalizeStatus(status?: string | null): string {
  return String(status || "").trim().toLowerCase()
}

export function isTerminalStatus(status?: string | null): boolean {
  return TERMINAL_STATUSES.has(normalizeStatus(status))
}

export function availableActions(status?: string | null): DeployDecisionAction[] {
  const key = normalizeStatus(status) as DeployRequestStatus
  return ACTIONS_BY_STATUS[key] ?? []
}

const STATUS_LABELS: Record<string, string> = {
  pending: "Pending",
  approved: "Approved",
  rejected: "Rejected",
  cancelled: "Cancelled",
}

export function deployRequestStatusLabel(status?: string | null): string {
  return STATUS_LABELS[normalizeStatus(status)] ?? "Pending"
}

/** Maps a queue status to an existing shadcn Badge variant (components/ui/badge.tsx). */
const STATUS_VARIANTS: Record<string, string> = {
  pending: "pending",
  approved: "completed",
  rejected: "failed",
  cancelled: "inactive",
}

export function deployRequestStatusVariant(status?: string | null): string {
  return STATUS_VARIANTS[normalizeStatus(status)] ?? "pending"
}

export interface DeployRequestViewerContext {
  /** May the viewer approve/reject? (backend can_approve_deploy — admin today, reviewer/approver in 3.2) */
  canApprove?: boolean
  /** Is the viewer the submitter of this request? */
  isOwner?: boolean
}

/**
 * Which action buttons to show for a request, given the viewer's permissions.
 * approve/reject require canApprove; cancel requires owner-or-approver — the same
 * rules the backend enforces.
 */
export function visibleActions(
  request: Pick<DeployRequest, "status">,
  ctx: DeployRequestViewerContext = {}
): DeployDecisionAction[] {
  const actions = availableActions(request.status)
  return actions.filter((action) => {
    if (action === "cancel") return Boolean(ctx.isOwner || ctx.canApprove)
    return Boolean(ctx.canApprove)
  })
}

export interface DeployRequestView {
  id: number
  projectId: number
  configId: number | null
  deploymentType: string
  status: string
  statusLabel: string
  statusVariant: string
  isTerminal: boolean
  requestedByEmail: string | null
  requestedByRole: string | null
  reviewedByEmail: string | null
  reviewComment: string | null
  implementationId: string | null
  actions: DeployDecisionAction[]
}

export function toDeployRequestView(
  request: DeployRequest,
  ctx: DeployRequestViewerContext = {}
): DeployRequestView {
  const status = normalizeStatus(request.status)
  return {
    id: request.id,
    projectId: request.project_id,
    configId: request.config_id,
    deploymentType: request.deployment_type,
    status,
    statusLabel: deployRequestStatusLabel(status),
    statusVariant: deployRequestStatusVariant(status),
    isTerminal: isTerminalStatus(status),
    requestedByEmail: request.requested_by_email,
    requestedByRole: request.requested_by_role,
    reviewedByEmail: request.reviewed_by_email,
    reviewComment: request.review_comment,
    implementationId: request.implementation_id,
    actions: visibleActions(request, ctx),
  }
}

export function toDeployRequestViews(
  requests: DeployRequest[] | null | undefined,
  ctx: DeployRequestViewerContext = {}
): DeployRequestView[] {
  return (requests ?? []).map((r) => toDeployRequestView(r, ctx))
}
