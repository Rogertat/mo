import { ApiClient, API_CONFIG } from './api-config'
import { normalizeAuditRequestPlatforms } from './audit-platform-ids'
import { formatRegionalDateTime } from './regional-time'
import {
  logUiScanAccepted,
  logUiScheduleCrud,
} from './ui-scan-trace'

/** Large audit payloads (e.g. GTM with many scenarios) need a longer read timeout than default API calls. */
const AUDIT_READ_TIMEOUT_MS = 120_000
/** Dashboard aggregates all projects; allow more time than the default 10s API timeout. */
const AUDIT_DASHBOARD_TIMEOUT_MS = 60_000
/** Schedule list hits remote DB + optional reconcile; use dashboard-class timeout. */
const AUDIT_SCHEDULES_TIMEOUT_MS = 60_000

// Types for audit data
export type AuditType = 'adobe_launch' | 'aep_websdk' | 'gtm'

export type DiscoveryMode = 'off' | 'inventory_only' | 'prescriptive'

/** Default interaction discovery mode for all audits (UI no longer exposes this choice). */
export const DEFAULT_DISCOVERY_MODE: DiscoveryMode = 'prescriptive'

export function resolveDiscoveryModeForApi(mode?: DiscoveryMode): DiscoveryMode {
  return mode ?? DEFAULT_DISCOVERY_MODE
}

export interface AuditRequest {
  project_id: number
  url: string
  urls?: string[]
  enable_proxy_rotation?: boolean
  max_concurrent?: number
  audit_depth?: string
  /** Backend ids only: "launch" | "gtm" | "aep_websdk" (normalized before POST). */
  audit_type?: string
  audit_types?: string[]
  interaction_scope?: string[]
  interaction_scope_mode?: string
  interaction_scope_tier_keys?: string[]
  interaction_scope_by_tier?: Record<string, string[]>
  show_infrastructure_issues?: boolean
  discovery_mode?: DiscoveryMode
  /** Explicit scan type: page_scan | tag_scan | deep_scan */
  scan_type?: string
  entry_url?: string
}

export interface AuditResponse {
  audit_session_id: string
  status: string
  message: string
  audit_id?: number
  task_id?: string | null
  supported_interaction_keys?: string[]
}

export interface PlatformAuditSlot {
  audit_type: string
  audit_session_id: string
  audit_id?: number
  status: string
  supported_interaction_keys?: string[]
}

export interface MultiPlatformAuditResponse {
  audit_group_id: string
  platforms: PlatformAuditSlot[]
  message: string
}

export interface AuditGroupLookupResponse {
  audit_group_id: string
  project_id?: number
  url?: string
  platforms: PlatformAuditSlot[]
}

export function isMultiPlatformAuditResponse(
  value: AuditResponse | MultiPlatformAuditResponse
): value is MultiPlatformAuditResponse {
  return (
    typeof value === "object" &&
    value !== null &&
    "audit_group_id" in value &&
    Array.isArray(value.platforms)
  )
}

/** Primary session slot for single- or multi-platform run responses. */
export function primaryAuditRunSlot(
  response: AuditResponse | MultiPlatformAuditResponse
): { audit_session_id: string; audit_id?: number } {
  if (isMultiPlatformAuditResponse(response)) {
    const slot = response.platforms[0]
    return {
      audit_session_id: slot?.audit_session_id ?? "",
      audit_id: slot?.audit_id,
    }
  }
  return {
    audit_session_id: response.audit_session_id,
    audit_id: response.audit_id,
  }
}

export type AuditCategoryBreakdownEntry = {
  total?: number
  passed?: number
  weight?: number
  score?: number
  score_percentage?: number
  warned?: number
  failed?: number
  orphaned?: number
  info?: number
}

export type AuditHealImpact = {
  before_health_score: number
  after_health_score: number
  score_delta: number
  after_category_scores?: Record<string, number>
  before_category_scores?: Record<string, number>
  scenario_count?: number
}

export interface AuditWorkflowStageMetrics {
  stage?: string
  label?: string
  started_at?: string
  ended_at?: string | null
  duration_ms?: number | null
  duration_seconds?: number | null
  implementation_id?: string
  success?: boolean
}

export interface AuditWorkflowPerformanceMetrics {
  workflow_started_at?: string
  audit?: AuditWorkflowStageMetrics | null
  diagnosis?: AuditWorkflowStageMetrics | null
  auto_heal?: AuditWorkflowStageMetrics | null
  total?: {
    started_at?: string
    ended_at?: string | null
    duration_ms?: number | null
    duration_seconds?: number | null
    includes_auto_heal?: boolean
  }
}

export interface AnalyticsPresenceAudit {
  id: number
  audit_session_id: string
  audit_group_id?: string
  project_id?: number
  url: string
  overall_status: string
  status?: string  // Technical status (RUNNING, FAILED, etc.)
  health_score: number
  total_scenarios: number
  passed_scenarios: number
  failed_scenarios: number
  warning_scenarios: number
  info_scenarios?: number
  created_date: string
  last_progress_at?: string | null
  recommendations: string[]
  evidence_summary?: {
    total_pages_scanned: number
    scanning_time: string
    duration_seconds?: number | null
    total_issues_found: number
    tags_detected: number
    active_tags: number
    failed_tags: number
    total_urls?: number
    completed_urls?: number
    coverage_rate: number
    data_quality: number
    tag_load_speed: number
    error_rate: number
    category_scores?: Record<string, number>
    heal_impact?: AuditHealImpact
  }
  technical_details?: {
    audit_type?: string  // "launch" | "aep_websdk"
    run_audit_started_at?: string
    run_audit_finished_at?: string
    run_audit_last_progress_at?: string
    audit_group_id?: string
    interaction_scope?: string[]
    interaction_scope_mode?: string
    interaction_scope_tier_keys?: string[]
    interaction_scope_by_tier?: Record<string, string[]>
    ran_engines?: string[]
    skipped_engines?: string[]
    show_infrastructure_issues?: boolean
    requested_urls?: string[]
    scan_type?: string
    audit_depth?: string
    audit_depth_requested?: string
    config_id?: string
    failed_url_details?: Array<{ url: string; error?: string; url_index?: number; error_type?: string }>
    interact_ee_requests?: string[]
    issues_by_category?: Record<string, number>
    tag_performance?: any
    key_issues?: any[]
    category_breakdown?: Record<string, AuditCategoryBreakdownEntry>
    heal_impact?: AuditHealImpact
    score_interpretation?: {
      status: string
      label: string
      description: string
      score: number
    }
    rsids?: string[]
  }
  performance_metrics?: AuditWorkflowPerformanceMetrics
  // Additional fields from comprehensive validator
  all_issues?: Array<{
    category: string
    type: string
    severity: string
    issue: string
    evidence: string[]
    recommendation: string
  }>
  category_validation?: any
  validation_summary?: {
    total_checks: number
    passed_checks: number
    failed_checks: number
    warning_checks: number
  }
  status_label?: string
  status_description?: string
  interaction_scope?: string[]
  show_infrastructure_issues?: boolean
}

export interface AnalyticsPresenceScenario {
  id: number
  scenario_id: string
  scenario_title: string
  status: string
  source_url?: string
  evidence: string[]
  details: string
  recommendation: string
  category?: string
  ui_details?: string
  interaction_filter_key?: string | null
  detected_interaction_filter_key?: string | null
  runtime_interaction_filter_key?: string | null
  final_interaction_filter_key?: string | null
  element_metadata?: Record<string, unknown>
  gap_code?: string | null
  expected_contract?: Record<string, unknown> | null
  observed_contract?: Record<string, unknown> | null
  prescriptive_mode?: boolean
}

/** Diagnostic 9-box summary from results-by-website-menu (no page URLs). */
export interface WebsiteMenuBoxes {
  diagnostic_score: number | null
  diagnostic_score_out_of: number
  overall_status?: string | null
  total_pages_scanned: number
  total_issues_found: number
  issues_by_tier?: {
    tier_1?: number
    tier_2?: number
    tier_3?: number
  }
  diagnosis_on?: string | null
  diagnosis_started_at?: string | null
  diagnosis_finished_at?: string | null
  diagnosis_duration_seconds?: number | null
  overview: number
  accurate: number
  mistracked: number
  dark_data: number
  unutilized: number
}

export interface WebsiteMenuStateDistribution {
  accurate: number
  mistracked: number
  dark_data: number
  unutilized: number
}

/** Website-menu row metrics (table) — no page URL lists. */
export interface WebsiteMenuLabelNode {
  key: string
  label: string
  subtitle?: string
  urls: number
  interactions: number
  accurate: number
  mistracked: number
  dark_data: number
  unutilized: number
  not_present?: number
  unknown?: number
  state_distribution?: WebsiteMenuStateDistribution
  children?: WebsiteMenuLabelNode[]
}

/** GET /analytics-presence-audit/{id}/results-by-website-menu */
export interface WebsiteMenuResults {
  audit_id: number
  audit_url: string
  home_host: string
  boxes: WebsiteMenuBoxes
  totals?: WebsiteMenuLabelNode
  labels: WebsiteMenuLabelNode[]
  interaction_scope_mode?: string | null
  interaction_scope_tier_keys?: string[] | null
  interaction_scope_by_tier?: Record<string, string[]> | null
}

/** Scenario row nested under a page in results-by-website-menu/urls */
export interface WebsiteMenuUrlScenario {
  id?: number
  scenario_id?: string
  scenario_title?: string
  tracking_event?: string
  status?: string
  issue_type?: string
  interaction_type?: string
  interaction_filter_key?: string
  metadata?: string | null
  detail?: string | null
  details?: string | null
  technical_fix?: string | null
  recommendation?: string | null
  evidence?: string[]
  source_url?: string | null
  created_date?: string | null
  gap_code?: string | null
  expected_contract?: Record<string, unknown> | null
  observed_contract?: Record<string, unknown> | null
  element_metadata?: Record<string, unknown> | null
  ui_details?: string | null
  category?: string | null
  gap_details?: unknown[] | null
  prescriptive_mode?: boolean | null
}

export interface WebsiteMenuPageResult {
  url: string
  scenario_count?: number
  interactions?: number
  accurate?: number
  mistracked?: number
  dark_data?: number
  unutilized?: number
  not_present?: number
  unknown?: number
  scenarios?: WebsiteMenuUrlScenario[]
}

/** GET /analytics-presence-audit/{id}/results-by-website-menu/urls?label=... */
export interface WebsiteMenuLabelUrls {
  audit_id: number
  audit_url: string
  home_host: string
  key: string
  label: string
  parent_key?: string | null
  subtitle?: string
  urls: number
  interactions: number
  accurate: number
  mistracked: number
  dark_data: number
  unutilized: number
  not_present?: number
  unknown?: number
  state_distribution?: WebsiteMenuStateDistribution
  pages: string[]
  pages_truncated?: number
  page_results: WebsiteMenuPageResult[]
  children?: WebsiteMenuLabelUrls[]
}

export interface AuditPageLedgerEntry {
  page_id: string
  url: string
  status: string
  attempt: number
  lease_token?: string
  leased_at?: number
  reason?: string
  updated_at?: number
  celery_task_id?: string
  last_dispatch_at?: number
}

export interface AuditPageLedgerResponse {
  audit_session_id: string
  status: string
  overall_status?: string
  page_count: number
  queued: number
  leased: number
  completed: number
  failed: number
  pages: AuditPageLedgerEntry[]
}

export interface AuditSummary {
  total_audits: number
  successful_audits: number
  failed_audits: number
  average_health_score: number
  most_common_issues: string[]
  recent_audits: AnalyticsPresenceAudit[]
}

export interface AuditSchedule {
  id: number
  project_id: number
  project_name?: string
  target_url: string
  target_urls?: string[]
  audit_type: string
  audit_depth: string
  scan_type?: string | null
  interaction_scope?: string[] | null
  schedule_type: 'once' | 'interval_days'
  run_at?: string | null
  interval_days?: number | null
  next_run_at?: string | null
  last_run_at?: string | null
  last_status?: string | null
  /** Human-readable explanation for failure-like statuses. */
  last_status_detail?: string | null
  last_total_scenarios?: number | null
  last_failed_scenarios?: number | null
  last_audit_session_id?: string | null
  is_active: boolean
  created_date: string
  updated_date?: string | null
}

export interface CreateAuditScheduleRequest {
  project_id: number
  target_url: string
  target_urls?: string[]
  audit_type?: string
  audit_depth?: string
  /** Required: tag_scan | page_scan | deep_scan */
  scan_type: string
  interaction_scope?: string[]
  schedule_type: 'once' | 'interval_days'
  run_at?: string
  interval_days?: number
}

export interface UpdateAuditScheduleRequest {
  target_url?: string
  target_urls?: string[]
  audit_type?: string
  audit_depth?: string
  scan_type?: string
  interaction_scope?: string[]
  schedule_type?: 'once' | 'interval_days'
  run_at?: string
  interval_days?: number
  is_active?: boolean
}

// Quick Analytics Scan Types
export interface QuickScanRequest {
  project_id: number
  url: string
}

export interface QuickScanStartResponse {
  scan_session_id: string
  status: string
  message: string
}

export interface QuickScanStatus {
  scan_session_id: string
  status: "RUNNING" | "COMPLETED" | "FAILED" | "CANCELLED"
  progress_percentage: number
  current_phase: string
  current_activity: string
  error?: string
  results?: QuickScanResponse
}

export interface QuickScanResponse {
  success: boolean
  url: string
  adobe_beacons_detected: boolean
  launch_container_detected: boolean
  rsids_found: string[]
  beacon_count: number
  websdk_detected?: boolean
  websdk_edge_requests?: string[]
  tealium_detected?: boolean
  tealium_requests?: string[]
  gtm_detected?: boolean
  gtm_requests?: string[]
  ga_detected?: boolean
  ga_requests?: string[]
  scan_duration_seconds: number
  scan_duration_formatted: string
  js_objects: {
    hasS: boolean
    hasSatellite: boolean
    hasAppMeasurement: boolean
    hasAlloy?: boolean
    hasUtag?: boolean
    hasDataLayer?: boolean
    hasGoogleTagManager?: boolean
    hasGtag?: boolean
  }
  page_blocked?: boolean
  block_reason?: string | null
  block_vendor?: string | null
  block_status?: number | null
  error?: string
  scan_start_time?: string
  scan_end_time?: string
}

// Alias for backward compatibility
export type AnalyticsPresenceAuditSummary = AuditSummary

export interface ProjectAudits {
  project_id: number
  project_name: string
  count: number
  audits: AnalyticsPresenceAudit[]
}

export interface AuditDashboardProject extends Record<string, unknown> {
  id: number
  audits?: AnalyticsPresenceAudit[]
  audit_count?: number
  active_schedule_ids?: number[]
  has_active_schedule?: boolean
}

export interface AuditDashboardResponse {
  count: number
  projects: AuditDashboardProject[]
  page?: number
  page_size?: number
  total_pages?: number
  total_records?: number
  has_next?: boolean
  has_previous?: boolean
  summary?: {
    completed?: number
    completed_this_month?: number
    yet_to_start?: number
    cancelled?: number
    cancelled_this_quarter?: number
    action_needed?: number
  }
}

export interface AuditDashboardParams {
  per_project_limit?: number
  page?: number
  page_size?: number
  q?: string
  platform?: string
  analytics_tool?: string
  status?: string
  action_needed?: boolean
  sort?: string
}

export interface DetectLaunchersResponse {
  adobe?: boolean
  gtm?: boolean
  aep?: boolean
  error?: string
}

// Audit API service
export class AuditApiService {
  // Detect Adobe and/or GTM on a URL (used to show launcher dropdown when both present)
  static async detectLaunchers(url: string): Promise<DetectLaunchersResponse> {
    return ApiClient.post<DetectLaunchersResponse>('/audit/detect-launchers', { url })
  }

  // Run analytics presence audit via Celery (`/api/run_audit`).
  static async runAnalyticsPresenceAudit(
    request: AuditRequest
  ): Promise<AuditResponse> {
    // Always send canonical backend ids (gtm | launch | aep_websdk).
    let payload = normalizeAuditRequestPlatforms(request)
    const primaryType =
      payload.audit_types?.length === 1 ? payload.audit_types[0] : undefined
    if (payload.interaction_scope?.length && primaryType) {
      try {
        const { fetchDiagnosisCapabilities, filterSupportedInteractionScope } = await import(
          "@/lib/diagnosis-capabilities"
        )
        const caps = await fetchDiagnosisCapabilities(primaryType)
        const filtered = filterSupportedInteractionScope(
          payload.interaction_scope,
          caps.supported_interaction_keys
        )
        if (filtered.length === 0) {
          const { interaction_scope: _removed, ...rest } = payload
          payload = rest
        } else if (filtered.length !== payload.interaction_scope.length) {
          payload = { ...payload, interaction_scope: filtered }
        }
      } catch (error) {
        console.warn("Could not filter interaction_scope by capabilities", error)
      }
    }
    return ApiClient.post<AuditResponse>('/run_audit', payload)
  }

  /** Start a single-platform audit via Celery (`/api/run_audit`). */
  static async runAuditPage(request: AuditRequest): Promise<AuditResponse> {
    return AuditApiService.runAnalyticsPresenceAudit(request)
  }

  // Get audit by session ID
  static async getAuditBySessionId(sessionId: string): Promise<AnalyticsPresenceAudit> {
    return ApiClient.get<AnalyticsPresenceAudit>(
      `/analytics-presence-audit/${sessionId}`,
      undefined,
      { timeoutMs: AUDIT_READ_TIMEOUT_MS }
    )
  }

  static async getAuditsByGroup(auditGroupId: string): Promise<AuditGroupLookupResponse> {
    return ApiClient.get<AuditGroupLookupResponse>(
      `/analytics-presence-audit/by-group/${encodeURIComponent(auditGroupId)}`,
      undefined,
      { timeoutMs: AUDIT_READ_TIMEOUT_MS }
    )
  }

  // Get audit by ID
  static async getAuditById(auditId: number): Promise<AnalyticsPresenceAudit> {
    return ApiClient.get<AnalyticsPresenceAudit>(
      `/analytics-presence-audit/by-id/${auditId}`,
      undefined,
      { timeoutMs: AUDIT_READ_TIMEOUT_MS }
    )
  }

  // Get all audits with filtering
  static async getAudits(params?: {
    project_id?: number
    limit?: number
    offset?: number
  }): Promise<AnalyticsPresenceAudit[]> {
    return ApiClient.get<AnalyticsPresenceAudit[]>('/analytics-presence-audit', params)
  }

  // Get audits for a specific project
  static async getProjectAudits(
    projectId: number,
    params?: { limit?: number; offset?: number }
  ): Promise<ProjectAudits> {
    return ApiClient.get<ProjectAudits>(`/projects/${projectId}/analytics-presence-audits`, params)
  }

  /** Paginated audit dashboard rows (projects + recent audits). */
  static async getAuditDashboard(params?: AuditDashboardParams): Promise<AuditDashboardResponse> {
    return ApiClient.get<AuditDashboardResponse>(
      "/analytics-presence-audit/dashboard",
      params,
      { timeoutMs: AUDIT_DASHBOARD_TIMEOUT_MS },
    )
  }

  // Get scenarios for a specific audit
  static async getAuditScenarios(auditId: number): Promise<AnalyticsPresenceScenario[]> {
    return ApiClient.get<AnalyticsPresenceScenario[]>(
      `/analytics-presence-audit/${auditId}/scenarios`,
      undefined,
      { timeoutMs: AUDIT_READ_TIMEOUT_MS }
    )
  }

  /**
   * Diagnostic boxes + website-menu labels (no page URLs).
   * Use this first on the results detail page; URLs stay on the /urls endpoint.
   */
  static async getResultsByWebsiteMenu(auditId: number): Promise<WebsiteMenuResults> {
    return ApiClient.get<WebsiteMenuResults>(
      `/analytics-presence-audit/${auditId}/results-by-website-menu`,
      undefined,
      { timeoutMs: AUDIT_READ_TIMEOUT_MS }
    )
  }

  /**
   * Page URLs + per-URL scenario rows for one website-menu label.
   * GET .../results-by-website-menu/urls?label=...
   */
  static async getResultsByWebsiteMenuUrls(
    auditId: number,
    label: string
  ): Promise<WebsiteMenuLabelUrls> {
    const params = new URLSearchParams({ label })
    return ApiClient.get<WebsiteMenuLabelUrls>(
      `/analytics-presence-audit/${auditId}/results-by-website-menu/urls?${params.toString()}`,
      undefined,
      { timeoutMs: AUDIT_READ_TIMEOUT_MS }
    )
  }

  // Quick Analytics Scan - Start scan (returns session ID immediately)
  static async quickAnalyticsScan(request: QuickScanRequest): Promise<QuickScanStartResponse> {
    return ApiClient.post<QuickScanStartResponse>('/quick-analytics-scan', request)
  }

  // Get scan status
  static async getQuickScanStatus(scanSessionId: string): Promise<QuickScanStatus> {
    return ApiClient.get<QuickScanStatus>(`/quick-analytics-scan/${scanSessionId}/status`)
  }

  // Get scan results
  static async getQuickScanResults(scanSessionId: string): Promise<QuickScanResponse> {
    return ApiClient.get<QuickScanResponse>(`/quick-analytics-scan/${scanSessionId}/results`)
  }

  /** Cancel an in-flight quick / smart scan (diagnosis). */
  static async cancelQuickScan(scanSessionId: string): Promise<{
    scan_session_id: string
    status: string
    message: string
  }> {
    return ApiClient.post(`/quick-analytics-scan/${scanSessionId}/cancel`)
  }

  // Get audit summary
  static async getAuditSummary(): Promise<AuditSummary> {
    return ApiClient.get<AuditSummary>('/analytics-presence-audit/summary')
  }

  // Delete audit
  static async deleteAudit(auditId: number): Promise<{ message: string }> {
    return ApiClient.delete<{ message: string }>(`/analytics-presence-audit/${auditId}`)
  }

  // Get projects for audit
  static async getProjects(): Promise<any[]> {
    try {
      console.log('Fetching projects from:', `${API_CONFIG.BASE_URL}/projects`)
      const response = await ApiClient.get<any>('/projects')
      console.log('Projects response:', response)
      
      // Handle the response structure - it returns {count: number, projects: any[]}
      if (response && typeof response === 'object' && 'projects' in response) {
        return response.projects || []
      } else if (Array.isArray(response)) {
        return response
      } else {
        console.error('Unexpected projects response format:', response)
        return []
      }
    } catch (error) {
      console.error('Error fetching projects:', error)
      throw error
    }
  }

  // Get project by ID
  static async getProject(projectId: number): Promise<any> {
    return ApiClient.get<any>(`/projects/${projectId}`)
  }

  // Get audit logs for a specific audit session
  static async getAuditLogs(auditSessionId: string): Promise<{ 
    audit_session_id: string; 
    logs: any[]; 
    count: number 
  }> {
    return ApiClient.get<any>(`/analytics-presence-audit/${auditSessionId}/logs`)
  }

  // Get real-time audit status
  static async getAuditStatus(auditSessionId: string): Promise<{
    status: string;
    progress_percentage: number;
    current_activity: string;
    health_score?: number;
    total_urls?: number;
    completed_urls?: number;
    pages_completed?: number;
    current_url_index?: number;
    current_page_total_interactions?: number;
    current_page_completed_interactions?: number;
    total_scenarios?: number;
    passed_scenarios?: number;
    failed_scenarios?: number;
    warning_scenarios?: number;
  }> {
    try {
      return await ApiClient.get<any>(`/analytics-presence-audit/${auditSessionId}/status`)
    } catch (e: any) {
      // If the backend instance does not expose /status, return a soft stub
      const isApiError = e && typeof e === 'object' && 'status' in e
      const statusCode = isApiError ? e.status : 0
      if (statusCode === 404) {
        return {
          status: 'RUNNING',
          progress_percentage: 0,
          current_activity: 'Waiting for audit status...'
        }
      }
      throw e
    }
  }

  static async getAuditPages(
    auditSessionId: string
  ): Promise<AuditPageLedgerResponse> {
    return ApiClient.get<AuditPageLedgerResponse>(
      `/analytics-presence-audit/${auditSessionId}/pages`
    )
  }

  // Cancel a running audit
  static async cancelAudit(auditSessionId: string): Promise<{
    audit_session_id: string;
    status: string;
    message: string;
  }> {
    console.log('🛑 Calling cancel audit API for session:', auditSessionId)
    const endpoint = `/analytics-presence-audit/${auditSessionId}/cancel`
    console.log('🛑 Cancel audit endpoint:', endpoint)
    return ApiClient.post<any>(endpoint)
  }

  /** Requeue durable Deep Scan failed pages for another attempt. */
  static async retryFailedPages(auditSessionId: string): Promise<{
    audit_session_id: string
    status: string
    message: string
    requeued?: string[]
    count?: number
  }> {
    return ApiClient.post<any>(
      `/analytics-presence-audit/${auditSessionId}/retry-failed-pages`
    )
  }

  static async createAuditSchedule(payload: CreateAuditScheduleRequest): Promise<AuditSchedule> {
    const schedule = await ApiClient.post<AuditSchedule>(
      '/audit-schedules',
      normalizeAuditRequestPlatforms(payload)
    )
    logUiScheduleCrud({
      operation: "create",
      schedule_id: schedule?.id ?? null,
      project_id: schedule?.project_id ?? payload.project_id,
      status: schedule?.is_active === false ? "inactive" : "active",
    })
    return schedule
  }

  static async getProjectAuditSchedules(
    projectId: number,
    includeInactive: boolean = false,
    page: number = 1,
    pageSize: number = 10,
    status: "all" | "active" | "inactive" = "all"
  ): Promise<{
    project_id: number
    count: number
    page: number
    page_size: number
    total_pages: number
    schedules: AuditSchedule[]
  }> {
    return ApiClient.get(`/projects/${projectId}/audit-schedules`, {
      include_inactive: includeInactive,
      page,
      page_size: pageSize,
      status,
    }, { timeoutMs: AUDIT_SCHEDULES_TIMEOUT_MS })
  }

  static async getAllAuditSchedules(
    includeInactive: boolean = true,
    page: number = 1,
    pageSize: number = 50,
    status: "all" | "active" | "inactive" = "all"
  ): Promise<{
    count: number
    page: number
    page_size: number
    total_pages: number
    schedules: AuditSchedule[]
  }> {
    return ApiClient.get(`/audit-schedules`, {
      include_inactive: includeInactive,
      page,
      page_size: pageSize,
      status,
    }, { timeoutMs: AUDIT_SCHEDULES_TIMEOUT_MS })
  }

  static async updateAuditSchedule(scheduleId: number, payload: UpdateAuditScheduleRequest): Promise<AuditSchedule> {
    const schedule = await ApiClient.put<AuditSchedule>(
      `/audit-schedules/${scheduleId}`,
      normalizeAuditRequestPlatforms(payload)
    )
    const operation = payload.is_active === false ? "delete" : "update"
    logUiScheduleCrud({
      operation,
      schedule_id: schedule?.id ?? scheduleId,
      project_id: schedule?.project_id ?? null,
      status:
        schedule?.is_active === false
          ? "inactive"
          : schedule?.last_status ?? "active",
    })
    return schedule
  }

  /** Soft-delete alias: sets is_active=false; historical Website Audit Results are kept. */
  static async deleteAuditSchedule(scheduleId: number): Promise<AuditSchedule> {
    const schedule = await ApiClient.delete<AuditSchedule>(`/audit-schedules/${scheduleId}`)
    logUiScheduleCrud({
      operation: "delete",
      schedule_id: schedule?.id ?? scheduleId,
      project_id: schedule?.project_id ?? null,
      status: "inactive",
    })
    return schedule
  }

  static async bulkDeactivateAuditSchedules(): Promise<{
    deactivated_count: number
    schedule_ids: number[]
  }> {
    const result = await ApiClient.post<{
      deactivated_count: number
      schedule_ids: number[]
    }>("/audit-schedules/bulk-deactivate")
    logUiScheduleCrud({
      operation: "delete",
      schedule_id: null,
      project_id: null,
      status: "inactive",
    })
    return result
  }

  static async runAuditScheduleNow(scheduleId: number): Promise<{
    schedule_id: number
    audit_session_id: string
    audit_id?: number
    status: string
    message: string
  }> {
    const result = await ApiClient.post<{
      schedule_id: number
      audit_session_id: string
      audit_id?: number
      status: string
      message: string
    }>(`/audit-schedules/${scheduleId}/run-now`)
    logUiScheduleCrud({
      operation: "run_now",
      schedule_id: result?.schedule_id ?? scheduleId,
      project_id: null,
      status: result?.status ?? null,
    })
    if (result?.audit_session_id) {
      logUiScanAccepted({
        project_id: null,
        audit_session_id: result.audit_session_id,
        result_id: result.audit_id ?? null,
        execution_source: "UI",
      })
    }
    return result
  }
}

// Legacy audit API (for existing audit system)
export interface LegacyAuditRequest {
  project_id: number
  url: string
  depth?: string
}

export interface LegacyAuditResponse {
  audit_id: string
  status: string
  message: string
}

export interface LegacyAuditResult {
  id: string
  project_id: number
  url: string
  overall_score: number
  total_pages: number
  total_issues: number
  total_tags: number
  created_date: string
  status: string
  details: {
    pages: Array<{
      url: string
      score: number
      tags_found: number
      issues: number
      status: string
    }>
    issues: Array<{
      type: string
      message: string
      severity: string
      page: string
    }>
    recommendations: string[]
  }
}

export class LegacyAuditApiService {
  // Run legacy audit
  static async runLegacyAudit(request: LegacyAuditRequest): Promise<LegacyAuditResponse> {
    return ApiClient.post<LegacyAuditResponse>('/audit/run', request)
  }

  // Get legacy audit results
  static async getLegacyAuditResults(auditId: string): Promise<LegacyAuditResult> {
    return ApiClient.get<LegacyAuditResult>(`/audit/results/${auditId}`)
  }

  // Get legacy audit logs
  static async getLegacyAuditLogs(auditId: string): Promise<any[]> {
    return ApiClient.get<any[]>(`/audit/logs/${auditId}`)
  }
}

// Utility functions
export const formatAuditDate = (dateString: string): string =>
  formatRegionalDateTime(dateString)

export const getHealthScoreColor = (score: number): string => {
  if (score >= 80) return 'text-green-600'
  if (score >= 60) return 'text-yellow-600'
  return 'text-red-600'
}

export const getHealthScoreBadge = (score: number): string => {
  if (score >= 80) return 'Good'
  if (score >= 60) return 'Moderate'
  return 'Poor'
}

export const getStatusColor = (status: string): string => {
  switch (status.toLowerCase()) {
    case 'pass':
    case 'completed':
      return 'bg-green-100 text-green-700'
    case 'warn':
    case 'warning':
      return 'bg-yellow-100 text-yellow-700'
    case 'fail':
    case 'failed':
      return 'bg-red-100 text-red-700'
    case 'cancelled':
      return 'bg-orange-100 text-orange-700'
    case 'in_progress':
    case 'running':
      return 'bg-blue-100 text-blue-700'
    default:
      return 'bg-gray-100 text-gray-700'
  }
}
