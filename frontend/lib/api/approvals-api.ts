import { ApiClient, ApiError, API_TIMEOUT_PROFILES } from '../api-config';

/**
 * Deploy-request queue + session-credential client (roles & approval gate).
 *
 * Editors file requests instead of deploying; admins Approve & Run (see
 * `lib/approvals-run.ts`) — the run replays the request's reviewed inputs with
 * `deploy_request_id` so the backend consumes the approval once. Run outcomes
 * come back on the row itself (`run_status`), persisted when the run finishes.
 */

export type DeployRequestAction = 'heal' | 'rollback';
export type DeployRequestStatus = 'pending' | 'approved' | 'rejected' | 'cancelled';
export type DeployRunStatus = 'running' | 'completed' | 'failed' | 'rolled_back';

/** Platform vocabulary used in DeployRequest.deployment_type. */
export type DeployRequestPlatform = 'adobe' | 'gtm' | 'aep';

export interface DeployRequestPayloadSummary {
  heal_url: string | null;
  publish_environment: string | null;
  categories: string[];
  scenario_ids: string[];
  row_keys: string[];
  row_count: number;
  include_base: boolean;
  /** Rollback target (the heal deploy being undone). */
  implementation_id: string | null;
}

export interface DeployRequest {
  id: number;
  project_id: number;
  config_id: number;
  deployment_type: string;
  status: DeployRequestStatus;
  action: DeployRequestAction | null;
  payload: Record<string, unknown> | null;
  payload_summary: DeployRequestPayloadSummary | null;
  /** false for legacy pre-gate rows — Approve & Run must not offer them. */
  runnable: boolean;
  run_status: DeployRunStatus | null;
  run_completed_at: string | null;
  run_error: string | null;
  requested_by_user_id: number | null;
  requested_by_email: string | null;
  requested_by_role: string | null;
  reviewed_by_user_id: number | null;
  reviewed_by_email: string | null;
  review_comment: string | null;
  implementation_id: string | null;
  available_actions: string[];
  created_at: string | null;
  updated_at: string | null;
  /** Enrichment (list/get responses): reviewer context. */
  project_title?: string | null;
  /** P1: Approve & Run stays disabled until the project has a saved connection. */
  project_connected?: boolean;
}

export interface SubmitDeployRequestInput {
  projectId: number;
  /** Omit on unconnected projects — the backend materializes a placeholder. */
  configId?: number | null;
  deploymentType: DeployRequestPlatform;
  action: DeployRequestAction;
  /** Verbatim trigger body the admin's Approve & Run will replay. */
  payload: Record<string, unknown>;
}

export interface DeployCredentialsSessionStatus {
  present: boolean;
  saved_at: string | null;
}

/** True when a failed call means Adobe credentials are missing/invalid (use Configuration). */
export function isCredentialsRequiredError(error: unknown): boolean {
  return error instanceof ApiError && error.status === 428;
}

export function normalizeDeployRequestPlatform(deploymentType: string): DeployRequestPlatform {
  const value = String(deploymentType ?? '').trim().toLowerCase();
  if (value === 'gtm') return 'gtm';
  if (value === 'aep' || value === 'aep_websdk') return 'aep';
  return 'adobe';
}

export async function submitDeployRequest(input: SubmitDeployRequestInput): Promise<DeployRequest> {
  return ApiClient.post<DeployRequest>(
    '/deploy-requests',
    {
      project_id: input.projectId,
      config_id: input.configId ?? null,
      deployment_type: input.deploymentType,
      action: input.action,
      payload: input.payload,
    },
    { timeoutMs: API_TIMEOUT_PROFILES.projectWrite },
  );
}

export async function listDeployRequests(filters?: {
  projectId?: number;
  status?: DeployRequestStatus;
}): Promise<DeployRequest[]> {
  const params: Record<string, string> = {};
  if (filters?.projectId != null) params.project_id = String(filters.projectId);
  if (filters?.status) params.status = filters.status;
  return ApiClient.get<DeployRequest[]>(
    '/deploy-requests',
    Object.keys(params).length ? params : undefined,
    { timeoutMs: API_TIMEOUT_PROFILES.projectRead },
  );
}

// Decisions run against the remote DB — the 10 s default client timeout can
// abort a request the server has already committed (live 2026-07-12: a
// rejected row + a client-side timeout looked like "dialog won't close").
export async function approveDeployRequest(id: number, comment?: string): Promise<DeployRequest> {
  return ApiClient.post<DeployRequest>(
    `/deploy-requests/${id}/approve`,
    { comment: comment ?? undefined },
    { timeoutMs: API_TIMEOUT_PROFILES.projectWrite },
  );
}

export async function rejectDeployRequest(id: number, reason: string): Promise<DeployRequest> {
  return ApiClient.post<DeployRequest>(
    `/deploy-requests/${id}/reject`,
    { comment: reason },
    { timeoutMs: API_TIMEOUT_PROFILES.projectWrite },
  );
}

export async function cancelDeployRequest(id: number): Promise<DeployRequest> {
  return ApiClient.post<DeployRequest>(
    `/deploy-requests/${id}/cancel`,
    {},
    { timeoutMs: API_TIMEOUT_PROFILES.projectWrite },
  );
}

export type DeployRecheckResponse = {
  id?: number;
  deploy_request_id: number;
  status: string;
  summary?: string | null;
  url?: string | null;
  recheck_method?: 'presence_scan' | 'interaction_proof' | null;
  verification_status?: string | null;
  regression_detected?: boolean;
  last_verified_at?: string | null;
  presence_label?: string | null;
  detected?: Record<string, unknown> | null;
  completed_at?: string | null;
};

export async function recheckDeployRequest(id: number): Promise<DeployRecheckResponse> {
  return ApiClient.post<DeployRecheckResponse>(
    `/deploy-requests/${id}/recheck`,
    {},
    { timeoutMs: API_TIMEOUT_PROFILES.projectWrite },
  );
}

export async function listDeployRequestRechecks(id: number): Promise<DeployRecheckResponse[]> {
  return ApiClient.get<DeployRecheckResponse[]>(
    `/deploy-requests/${id}/rechecks`,
    undefined,
    { timeoutMs: API_TIMEOUT_PROFILES.projectRead },
  );
}

// --- Session credentials (admin, per-login, in-memory server-side) ----------
export async function getDeployCredentialsSession(): Promise<DeployCredentialsSessionStatus> {
  return ApiClient.get<DeployCredentialsSessionStatus>('/autotag/deploy-credentials/session');
}

export async function saveDeployCredentialsSession(
  credentials: Record<string, string>,
): Promise<DeployCredentialsSessionStatus> {
  return ApiClient.post<DeployCredentialsSessionStatus>(
    '/autotag/deploy-credentials/session',
    credentials,
    { timeoutMs: API_TIMEOUT_PROFILES.projectWrite },
  );
}

/** Fire-and-forget logout hook — the store must not outlive the login. */
export async function clearDeployCredentialsSession(): Promise<void> {
  try {
    await ApiClient.delete('/autotag/deploy-credentials/session');
  } catch {
    // Best-effort: the server-side TTL still bounds the entry's lifetime.
  }
}
