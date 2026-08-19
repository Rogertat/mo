import { ApiClient, API_TIMEOUT_PROFILES } from '../api-config'

export type HealRollbackHistoryAction =
  | 'heal'
  | 'rollback'
  | 'recheck'
  | 'heal_started'
  | 'heal_failed'

export type HealRollbackHistoryStatus =
  | 'running'
  | 'completed'
  | 'failed'
  | 'rolled_back'
  | 'verified'
  | 'partial'

export type HealRollbackHistoryPlatform = 'gtm' | 'adobe_launch' | 'aep_websdk'

export interface ProjectHealRollbackHistoryItem {
  id: number
  project_id: number
  config_id: number | null
  platform: string
  action: string
  status: string
  implementation_id: string | null
  actor_user_id: number | null
  actor_email: string | null
  row_keys: unknown[]
  scenario_ids: unknown[]
  execution_details: Record<string, unknown>
  page_url: string | null
  created_at: string | null
}

export interface ProjectHealRollbackHistoryResponse {
  project_id: number
  total: number
  items: ProjectHealRollbackHistoryItem[]
}

export async function getProjectHealRollbackHistory(
  projectId: number,
  options?: { platform?: string; action?: string; limit?: number; offset?: number }
): Promise<ProjectHealRollbackHistoryResponse> {
  const params: Record<string, string> = {}
  if (options?.platform) params.platform = options.platform
  if (options?.action) params.action = options.action
  if (options?.limit != null) params.limit = String(options.limit)
  if (options?.offset != null) params.offset = String(options.offset)
  return ApiClient.get<ProjectHealRollbackHistoryResponse>(
    `/projects/${projectId}/heal-rollback-history`,
    Object.keys(params).length ? params : undefined,
    { timeoutMs: API_TIMEOUT_PROFILES.projectRead }
  )
}
