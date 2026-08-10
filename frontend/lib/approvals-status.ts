import { asString } from "@/lib/as-string"
import type { DeployRequest, DeployRunStatus } from '@/lib/api/approvals-api';

/**
 * Status presentation for deploy requests (chips, My Requests, admin queue).
 *
 * Reads the PERSISTED run outcome on the row (`run_status`, written by the
 * backend when a run finishes) — never inferred from live config state, so a
 * newer deploy on the same config can't flip "Healed" back to "Run started",
 * and a failed rollback shows as failed, not success (P4).
 */

export type DeployStatusTone = 'pending' | 'running' | 'success' | 'failure' | 'muted';

export interface DeployRequestDescription {
  label: string;
  tone: DeployStatusTone;
  /** The reviewer's rejection reason, when present. */
  comment?: string | null;
}

const TERMINAL_RUN_STATUSES: ReadonlySet<DeployRunStatus> = new Set([
  'completed',
  'failed',
  'rolled_back',
]);

function formatTimestamp(value: string | null | undefined): string {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function withTime(label: string, value: string | null | undefined): string {
  const formatted = formatTimestamp(value);
  return formatted ? `${label} at ${formatted}` : label;
}

/** True once the request reached an outcome that frees the audit row again. */
export function isTerminalRunState(request: DeployRequest): boolean {
  if (request.status === 'rejected' || request.status === 'cancelled') return true;
  return (
    request.status === 'approved' &&
    !!request.run_status &&
    TERMINAL_RUN_STATUSES.has(request.run_status)
  );
}

/** Approved but never executed (e.g. the trigger call failed after approve). */
export function isStrandedApproval(request: DeployRequest): boolean {
  return (
    request.status === 'approved' &&
    !asString(request.implementation_id) &&
    !request.run_status
  );
}

/** True when this rollback request blocks a new rollback of the same heal:
 * pending, awaiting run, running, or already rolled back. A failed, rejected
 * or cancelled rollback frees the heal for a fresh request. */
function isBlockingRollback(request: DeployRequest, healImplementationId: string): boolean {
  if (request.action !== 'rollback') return false;
  const target = asString(
    (request.payload as { implementation_id?: unknown } | null)?.implementation_id,
  );
  if (!target || target !== healImplementationId) return false;
  if (request.status === 'pending') return true;
  return request.status === 'approved' && request.run_status !== 'failed';
}

/** An editor may ask to undo a heal only once its run really completed — and
 * only while no completed or in-flight rollback already covers that deploy
 * (a second request would be a pointless duplicate). */
export function canRequestRollback(
  request: DeployRequest,
  allRequests?: DeployRequest[],
): boolean {
  if (
    !(
      request.action === 'heal' &&
      request.status === 'approved' &&
      request.run_status === 'completed'
    )
  ) {
    return false;
  }
  const healImplementationId = asString(request.implementation_id);
  if (!healImplementationId || !allRequests?.length) return true;
  return !allRequests.some((other) => isBlockingRollback(other, healImplementationId));
}

/** A failed or rolled-back outcome invites a fresh request on the same rows. */
export function canReRequest(request: DeployRequest): boolean {
  if (request.status === 'rejected' || request.status === 'cancelled') return true;
  return request.status === 'approved' && request.run_status === 'failed';
}

export function describeDeployRequest(request: DeployRequest): DeployRequestDescription {
  switch (request.status) {
    case 'pending':
      return { label: withTime('Requested', request.created_at), tone: 'pending' };
    case 'rejected':
      return {
        label: withTime('Rejected', request.updated_at),
        tone: 'failure',
        comment: request.review_comment,
      };
    case 'cancelled':
      return { label: withTime('Cancelled', request.updated_at), tone: 'muted' };
    case 'approved':
      break;
    default:
      return { label: request.status ?? 'Unknown', tone: 'muted' };
  }

  const isRollback = request.action === 'rollback';
  switch (request.run_status) {
    case 'completed':
      return { label: withTime('Healed', request.run_completed_at), tone: 'success' };
    case 'rolled_back':
      return { label: withTime('Rolled back', request.run_completed_at), tone: 'success' };
    case 'failed':
      return {
        label: 'Failed — re-request needed',
        tone: 'failure',
        comment: request.run_error,
      };
    case 'running':
      return { label: isRollback ? 'Rolling back…' : 'Healing…', tone: 'running' };
    default:
      // Approved, never consumed: awaiting the admin's Run.
      return { label: 'Approved — awaiting run', tone: 'pending' };
  }
}

/** Derived filter options — failed/healed runs keep DB status 'approved'. */
export type DeployRequestFilter =
  | 'all'
  | 'pending'
  | 'approved'
  | 'rejected'
  | 'cancelled'
  | 'failed'
  | 'completed'
  | 'awaiting_run';

export function matchesDeployRequestFilter(
  request: DeployRequest,
  filter: DeployRequestFilter,
): boolean {
  switch (filter) {
    case 'all':
      return true;
    case 'failed':
      return request.status === 'approved' && request.run_status === 'failed';
    case 'completed':
      return (
        request.status === 'approved' &&
        (request.run_status === 'completed' || request.run_status === 'rolled_back')
      );
    case 'awaiting_run':
      return request.status === 'approved' && !request.run_status;
    default:
      return request.status === filter;
  }
}
