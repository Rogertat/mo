"use client"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import {
  AlertCircle,
  XCircle,
  ArrowLeft,
  ScrollText,
  Code2,
  FormInput,
  MousePointer,
  TrendingUp,
  Tag,
  ChevronUp,
  ChevronDown,
  ChevronRight,
  Settings,
  AlertTriangle,
  Search,
  ThumbsUp,
  LayoutGrid,
  EyeOff,
  Sparkles,
  Calendar,
  FileText,
  FileDown,
  Loader2,
} from "lucide-react"
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import React, { useState, useEffect, useLayoutEffect, useRef } from "react"
import { Link, useNavigate, useSearchParams } from "react-router-dom"
import { 
  AuditApiService, 
  AnalyticsPresenceAudit, 
  AnalyticsPresenceScenario,
  formatAuditDate,
  type WebsiteMenuResults,
} from "@/lib/audit-api"
import { AuditWebsiteMenuFirst } from "@/components/audit-website-menu-first"
import { isAuditLivePartial, isAuditRunFinished } from "@/lib/audit-in-progress-polling"
import { logUiResultsError, logUiResultsLoaded } from "@/lib/ui-scan-trace"
import { auditWebSocket } from "@/services/audit-websocket"
import { API_CONFIG, ApiError } from "@/lib/api-config"
import { ProjectsApi } from "@/lib/api/projects-api"
import { scenarioStatusDisplayLabel } from "@/lib/scenario-status-display"
import {
  formatAuditElapsedLabel,
  resolveAuditElapsedSeconds,
} from "@/lib/format-audit-duration"
import { TagScanSummary } from "@/components/tag-scan-summary"
import { DeepScanSummary } from "@/components/deep-scan-summary"
// import { PageScanSummary } from "@/components/page-scan-summary"
import {
  buildTagScanTableRows,
  buildTagScanUrlGroups,
  isTagScanAuditData,
  readTagScanDraftBlueprint,
  readTagScanDraftMetricCount,
  TAG_SCAN_NOT_IN_SCOPE_LABEL,
  TAG_SCAN_TECHNICAL_FIX_LABEL,
} from "@/lib/tag-scan-results"
import { isDeepScanAuditData } from "@/lib/deep-scan-results"
import { isDurableOrchestrationMarked } from "@/lib/audit-durable-pages"
import { isPageScanAuditData } from "@/lib/page-scan-results"
import {
  enrichAuditRow,
  getMistrackedDetailDisplay,
  readGapDetails,
  type GoalMetricSpec,
} from "@/lib/audit-interaction-utils"
import {
  extractGoalMetricsFromProject,
  readDataLayerEventName,
  readDataLayerPaths,
  resolveGoalsConfiguredFromProjectData,
  resolveProjectGoalsPayload,
} from "@/lib/define-goals-contract"
import {
  ADOBE_LAUNCH_EMBED_ENVIRONMENTS,
  launchPublishEnvironmentLabel,
  type AdobeLaunchEmbedEnvironment,
} from "@/lib/adobe-launch-setup"
import { canAutoSelectGoalsForHeal, goalsAutoSelectableFromMergedMetrics, resolveGoalMetricsForHealValidation } from "@/lib/audit-heal-goals-resolver"
import {
  collectIssueTypesFromHealContext,
  ensureHealInteractionMappingsLoaded,
} from "@/lib/audit-heal-scenario-registry"
import { getDarkSeverityForCategory } from "@/lib/audit-severity-utils"
import { ensureAuditInteractionFiltersLoaded } from "@/lib/audit-interaction-filter-config"
import { mapScenarioToCategory } from "@/lib/audit-scenario-category-utils"
import { normalizeAuditUrl, matchScenarioUrlToRequestedBucket } from "@/lib/audit-url-normalize"
import {
  downloadFile,
  generateCSVReport,
  generateFilename,
  generatePDFReport,
  generateXLSXReport,
  resolveScenarioSourceUrl,
  transformAuditData,
} from "@/lib/audit-export-utils"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { useToast } from "@/components/ui/use-toast"
import { resolveShowInfrastructureIssues } from "@/lib/audit-validation-scope"
import {
  getGtmAuditImpact,
  getGtmAuditRecommendation,
  isGtmAuditType,
} from "@/lib/gtm-audit-playbook"
// CMS Auto Heal gate (replaced by GTM configuration)
// import {
//   clearCmsConnection,
//   cmsPlatformLabel,
//   loadCmsConnection,
//   saveCmsConnection,
//   type CmsConnectionState,
// } from "@/lib/audit-cms-connection"
// import { AuditCmsConnectDialog } from "@/components/audit-cms-connect-dialog"
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { AutoTagConfigureForm } from "@/components/auto-tag-configure-form"
import { getAutotagByProject } from "@/lib/api/autotag-api"
import {
  isDirectDeployAllowed,
  shouldQueueDeployRequests,
  cancelAdobeAutoHealRollback,
  rollbackAdobeAutoHealDeploy,
  rollbackAepAutoHealDeploy,
  rollbackGtmAutoHealDeploy,
  runAuditAutoHealDeploy,
  submitAuditAutoHealRequest,
  submitAuditRollbackRequest,
  persistAdobeHealVerification,
  logAdobeHealValidationToBackend,
} from "@/lib/audit-auto-heal-service"
import { AuditHealHistoryProvider, AuditHealStatusCell } from "@/components/audit-heal-status-cell"
import { AuditResultsFiltersPanel } from "@/components/audit-results-filters-panel"
import {
  applyAuditRowVisibility,
  computeJohariCountsFromUrlGroups,
  buildUrlGroupTableRows,
  collectHealUsers,
  orderHealChannelLabels,
  collectHealableIssueEntries,
  defaultAuditResultsRowFilters,
  filterAuditTableRows,
  summarizeHealStates,
  type AuditResultsRowFilters,
} from "@/lib/audit-results-filters"
import { ENV_CLASSIFY_LABEL } from "@/lib/audit-heal-channel"
import { summarizeInteractionScopeLabels } from "@/lib/audit-cost-estimate"
import { getActiveFilterKeysSync, getFilterKeyLabelSync, areAuditInteractionFiltersReady } from "@/lib/audit-interaction-filter-taxonomy"
import {
  healRecordStorageKey,
  healScoreDeltaSummary,
  healVerificationSummary,
  buildHealStatusDisplayEvent,
  isAlreadyRolledBackMessage,
  isHealRecordAwaitingProof,
  isHealRecordReadyForRollback,
  isImplementationNotFoundMessage,
  mergeAdobeHealRecordsFromBackend,
  mergeAepHealRecordsFromBackend,
  mergeHealRecordsFromBackend,
  readHealRecords,
  writeHealRecords,
  getRecordScenarioId,
  recordHealRollback,
  resolveHealRecordImplementationId,
  saveHealRecordsForBatch,
  markHealRecordsVerifying,
  updateHealRecordVerification,
  type AuditHealRecord,
  type HealVerificationResult,
} from "@/lib/audit-heal-records"
import {
  buildBeforeSnapshotsFromHealRows,
  applyAdobeHealVerificationToAuditView,
  buildHealVerificationResultsFromRecords,
  isHealVerificationSuccessful,
  runAdobePostHealVerification,
  runAdobePostHealRuntimeVerification,
  buildAdobeVerificationBanner,
} from "@/lib/audit-adobe-heal-verify"
import { runAepPostHealVerification, buildAepVerificationBanner } from "@/lib/audit-aep-heal-verify"
import {
  runGtmPostHealVerification,
  buildGtmVerificationBanner,
} from "@/lib/audit-gtm-heal-verify"
import { ADOBE_HEAL_ENABLE_POST_DEPLOY_REAUDIT } from "@/lib/audit-adobe-heal-config"
import {
  clearActiveDeployment,
  readActiveDeployment,
  trackActiveDeployment,
} from "@/lib/active-deployment"
import { isHealVerificationAborted } from "@/lib/heal-verification-abort"
import { formatHealthScoreDeltaLine } from "@/lib/audit-heal-score-delta"
import {
  autoHealConnectDisabledTitle,
  deployConnectBannerText,
  deployConnectButtonLabel,
  deployConnectDialogTitle,
  deployOptionForAuditType,
  deployPlatformLabel,
  isDeployConfigurationSaved,
  normalizeDeployAuditType,
} from "@/lib/audit-deploy-connection"
import { resolveAuditTypeFromTechnicalDetails } from "@/lib/audit-reaudit-dialog-types"
import {
  fetchPlatformIntegrationStatus,
  platformStatusKeyForDeployOption,
} from "@/lib/api/configuration-api"
import {
  canDownloadAuditReport,
  getStoredUserRole,
  isAdminRole,
  isViewerRole,
} from "@/lib/user-roles"
import { parseBackendUtcDate } from "@/lib/regional-time"
import { useRegionalTime } from "@/context/regional-time-context"
import { describeDeployRequest, isTerminalRunState } from "@/lib/approvals-status"
import { listDeployRequests, type DeployRequest } from "@/lib/api/approvals-api"
import { isApprovalEnabled } from "@/lib/approval-mode"
import { useVisibleInterval } from "@/hooks/use-visible-interval"
import {
  GTM_CONNECT_RESUME_PARAM,
  hasGtmOAuthPendingForProject,
  peekGtmOAuthResumeProjectId,
  peekGtmOAuthResumeStep2,
  shouldResumeGtmConnectDialog,
  storeGtmOAuthAuditReturnUrl,
} from "@/lib/audit-gtm-connection"
import {
  GtmDeployProgressDialog,
  type DeployProgressSnapshot,
} from "@/components/gtm-deploy-progress-dialog"
import {
  GtmRollbackProgressDialog,
  type GtmRollbackPhase,
} from "@/components/gtm-rollback-progress-dialog"
import {
  AepRollbackProgressDialog,
  type AepRollbackPhase,
  type RollbackProgressSnapshot,
} from "@/components/aep-rollback-progress-dialog"
import { AuditAdobeHealBlockersDialog } from "@/components/audit-adobe-heal-blockers-dialog"
import { AuditCoverageSummary } from "@/components/audit-coverage-summary"
import {
  validateAdobeHealPrerequisites,
  resolveAdobeDefineGoalsContractConfirmed,
  isAutoHealDeployPlatform,
  type AdobeHealValidationResult,
  type AdobeHealValidationRow,
} from "@/lib/audit-adobe-heal-validation"

// Helper to get default base URL dynamically
const getDefaultBaseUrl = (): string => {
  try {
    return API_CONFIG.PYTHON_API_URL ?? 'http://localhost:8000';
  } catch {
    // Check for explicit API URL first
    if (import.meta.env.VITE_API_URL) {
      const baseUrl = (import.meta.env.VITE_API_URL as string).replace(/\/api$/, '');
      return baseUrl;
    }
    
    // Fallback to port-based URL
    const port = import.meta.env.VITE_API_PORT ?? import.meta.env.VITE_BACKEND_PORT ?? '8000';
    return `http://localhost:${port}`;
  }
};

// WebSocket test utility (inline for now)
const testWebSocketConnection = async (baseUrl: string = getDefaultBaseUrl()) => {
  return new Promise((resolve) => {
    try {
      const wsUrl = baseUrl.replace(/^https:\/\//, 'wss://').replace(/^http:\/\//, 'ws://') + '/ws/test';
      console.log('Testing WebSocket connection to:', wsUrl);
      
      const socket = new WebSocket(wsUrl);
      
      const timeout = setTimeout(() => {
        socket.close();
        resolve({
          success: false,
          error: 'Connection timeout after 5 seconds',
          details: { wsUrl, readyState: socket.readyState }
        });
      }, 5000);

      socket.onopen = () => {
        clearTimeout(timeout);
        console.log('WebSocket test connection successful');
        resolve({
          success: true,
          details: { wsUrl, readyState: socket.readyState }
        });
        socket.close();
      };

      socket.onerror = (error) => {
        clearTimeout(timeout);
        console.error('WebSocket test connection failed:', error);
        resolve({
          success: false,
          error: 'WebSocket connection failed',
          details: {
            wsUrl,
            error: {
              type: error.type,
              target: error.target,
              currentTarget: error.currentTarget
            },
            readyState: socket.readyState
          }
        });
      };

    } catch (error) {
      resolve({
        success: false,
        error: 'Failed to create WebSocket connection',
        details: { error: error instanceof Error ? error.message : String(error) }
      });
    }
  });
};

interface AuditResultsProps {
  readonly onBack: () => void
  readonly auditId?: number
  readonly auditSessionId?: string
  readonly projectId?: number
  /** Preferred platform from URL / parent when technical_details.audit_type is missing. */
  readonly preferredAuditType?: string
  /** Opened via "Live Result" while the audit is still running (partial data, auto-refreshing). */
  readonly isLive?: boolean
  /** Called once when a live audit transitions to a finished state (so the parent can finalize). */
  readonly onRunFinished?: (finalAuditId?: number | null) => void
}

// Issue categories mapping (7 categories)
const issueCategories = [
  { name: "Tag Presence Audit", count: 0, icon: Code2, color: "bg-blue-100 text-blue-600" },
  { name: "Library Validation", count: 0, icon: Settings, color: "bg-blue-100 text-blue-600" },
  { name: "Interaction Tracking Audit", count: 0, icon: MousePointer, color: "bg-purple-100 text-purple-600" },
  { name: "Form & Engagement Tracking Audit", count: 0, icon: FormInput, color: "bg-pink-100 text-pink-600" },
  { name: "Internal Search Audit", count: 0, icon: Search, color: "bg-blue-100 text-blue-600" },
  { name: "Error Detection", count: 0, icon: AlertCircle, color: "bg-red-100 text-red-600" },
  { name: "Tracking Stability Audit", count: 0, icon: AlertTriangle, color: "bg-orange-100 text-orange-600" },
  { name: "Tag Firing Behavior", count: 0, icon: Tag, color: "bg-green-100 text-green-600" },
]

// Removed mock datasets; pagewise view is disabled until per-page data is available

// Scenario ID to business impact mapping (same as in audit-export-utils.ts)
const SCENARIO_BUSINESS_IMPACT: Record<string, string> = {
  adobe_page_view: 'Total Insight Blackout: page views are not measured, so traffic and marketing spend cannot be justified.',
  adobe_analytics_beacons: 'Total Insight Blackout: high-value pages are invisible, so marketing spend cannot be justified.',
  adobe_analytics_js: 'Total Insight Blackout: core tracking script is missing, so campaign performance cannot be trusted.',
  adobe_launch: 'Operational Paralysis: teams cannot deploy tracking fixes or experiments without IT dependency.',
  adobe_dtm: 'Operational Risk: deprecated DTM increases likelihood of sudden tracking failure and long outages.',
  button_click_tracking: 'Conversion Blindness: you cannot prove which CTAs drive revenue or where intent is lost.',
  cta_interaction_2: 'Missing Attribution: key user actions occur without credit to the right campaign or channel.',
  form_tracking_analysis: 'Lead Gen Mystery: form engagement and abandonment are not measurable across the funnel.',
  form_tracking_1_start: 'Lead Gen Mystery: form starts are not tracked, so top-of-funnel friction stays hidden.',
  form_tracking_2_complete: 'Success Blindness: final form submissions happen off the books, hiding true conversion.',
  page404_error_tagging: 'Revenue Leakage: broken journeys remain undetected, causing avoidable abandonment.',
  pagename_detection: 'Reporting Chaos: data collapses into generic buckets, hiding page-level performance.',
  rsid_detection: 'Decision-Making Risk: data can land in wrong suites, leading to false strategic conclusions.',
  scroll_depth_tracking: 'You cannot see how far users scroll, so you do not know whether they reached important content on the page.',
  multiple_server_calls: 'Metric Inflation: duplicate calls overstate traffic and conversion, corrupting KPIs.',
  default_analytics_code: 'Total Insight Blackout: core measurement is missing, leaving business performance unobservable.',
  implementation_type: 'Operational Fragility: unknown implementation increases maintenance risk and governance gaps.',
  page_name_reporting: 'Reporting Chaos: inconsistent page naming breaks trustworthy content performance analysis.',
  environment_detection: 'Decision-Making Risk: test and production traffic may mix, polluting executive dashboards.',
  error_page_tagging: 'Revenue Leakage: user dead-ends are not tracked, so high-impact fixes are delayed.',
  hierarchy_language_props: 'Attribute Misalignment: content context is incomplete, weakening segmentation and path analysis.',
  multiple_report_suites: 'Data Fragmentation: performance is split across suites, preventing a single source of truth.',
  performance_metrics: 'Reporting Inconsistency: unstable measurement quality weakens week-over-week comparability.',
  aep_alloy_launch: 'Data Fragmentation: mixed Launch and AEP patterns can split profiles and double-count behavior.',
  aep_interact_ee: 'Partial Blindness: AEP behavioral signals are missing, leaving major journey steps untracked.',
  aep_config_id: 'Decision-Making Risk: wrong datastream routing can send valid traffic to the wrong destination.',
  aep_page_view: 'Performance Underreporting: real user journeys are active but missing from reporting.',
  aep_scroll_depth: 'False Engagement: content consumption cannot be validated in AEP, weakening engagement strategy.',
  aep_duplicate_events: 'Metric Inflation: duplicate AEP events exaggerate success metrics and erode trust.',
  aep_multiple_datastreams: 'Data Fragmentation: multiple datastreams introduce duplication and inconsistent audience state.',
  aep_excessive_firing: 'Reporting Inconsistency: excessive events add noise, cost, and unreliable trend lines.',
  aep_button_click_tracking: 'Conversion Blindness: CTA intent is not captured in AEP, obscuring what drives revenue.',
  aep_form_interaction_tracking: 'Lead Gen Mystery: form interaction signals are incomplete, reducing funnel clarity.',
  aep_ee_interact_active: 'Interaction Blackout: /ee is visible but active interact traffic is missing, so live behavior cannot be trusted.',
  aep_ee_events_present: 'Payload Blindness: /ee requests without events[].xdm break reliable event-level analytics.',
  aep_click_tracking_classified: 'Conversion Blindness: click intent is not consistently classified in AEP, weakening attribution.',
  aep_internal_search_classified: 'Intent Ignorance: missing internal search classification hides direct customer demand signals.',
  aep_form_submit_classified: 'Lead Outcome Blindness: form submissions are not reliably classified, obscuring funnel completion.',
  aep_commerce_events_classified: 'Revenue Attribution Risk: missing commerce classifications weaken product and purchase insight.',
  aep_form_start_tracking: 'Funnel Blindness: form-start visibility is incomplete, so early-stage drop-off cannot be quantified.',
  aep_websdk_ee_detected: 'Tracking Availability Risk: if /ee is not detected, AEP collection may be effectively offline.',
  aep_websdk_loaded: 'SDK Initialization Risk: if Launch and Alloy are not both active, AEP tracking is structurally unstable.',
  aep_tracking_stability: 'Stability Risk: failed requests or SDK errors can silently corrupt downstream reporting.',
  aep_ee_event_fields_valid: 'Schema Integrity Risk: missing eventType or incomplete XDM fields reduce trust in event analytics.',
  aep_scroll_tracking_classified: 'Engagement Blindness: unclassified scroll behavior hides depth-of-content consumption signals.',
  button_tracking_summary: 'Attribute Misalignment: click totals exist without enough detail to optimize offers or products.',
  gtm_tag_presence: 'Without the Google Tag Manager script on the page, your marketing and analytics tags will not run, so you will not get data from this page.',
  gtm_library_validation: 'If tracking does not start correctly, important user actions may be missed or recorded late.',
  ga4_page_view_coverage: 'Without page view tracking, you cannot reliably see how many people visited or where they came from.',
  gtm_error_detection: 'Errors in the browser can break tracking without you noticing, so your reports may be incomplete or wrong.',
  gtm_form_start: 'Without form-start tracking, you cannot see how many people began a form versus how many gave up.',
  gtm_cta_tracking: 'Important button clicks may not be counted, so you cannot measure real conversions or return on investment.',
  gtm_cta_tracking_missing: 'Some buttons are not set up to be tracked, so you will not know which ones users actually click.',
  gtm_cta_tracking_unknown_event: 'Button clicks are tracked with unclear names, which makes reports harder to read and act on.',
  gtm_cta_tracking_delayed_collect: 'Clicks are noticed but sent late or blocked, which makes it harder to tie actions back to the right visit.',
  gtm_cta_scroll_event_name_mismatch: 'Button clicks are being counted as scroll activity, which mixes up your interaction numbers.',
  ga4_business_events_presence: 'Key actions like purchases or sign-ups may not be measured, so you cannot clearly see business results.',
  ga4_duplicate_events: 'The same action may be counted more than once, which inflates your numbers and can lead to wrong decisions.',
  ga4_events_without_parameters: 'Events are recorded without enough detail, so you cannot tell what the user actually did.',
  ga4_multiple_properties: 'Data is sent to more than one analytics account, which splits the full picture of the user journey.',
};

// Category to impact mapping (fallback when scenario IDs don't match)
const CATEGORY_IMPACT: Record<string, string> = {
  'Tag Presence Audit': 'Total Governance Failure: core container gaps can blackout measurement on critical pages.',
  'Library Validation': 'Initialization Failure: weak dataLayer or runtime setup causes event loss and delayed reporting.',
  'Interaction Tracking Audit': 'Conversion Blindness: key interaction intent cannot be tied to real business outcomes.',
  'Form & Engagement Tracking Audit': 'Funnel Blindness: form and engagement steps are incomplete, obscuring drop-offs.',
  'Internal Search Audit': 'Intent Ignorance: direct user demand signals are missing from optimization decisions.',
  'Error Detection': 'Data Quality Risk: unhandled tracking errors silently corrupt analytics reliability.',
  'Tracking Stability Audit': 'Events may lack useful details or fire inconsistently, which makes reports harder to trust.',
  'Tag Firing Behavior': 'Tags may fire more than once, which can inflate your numbers and skew trends.',
};

const DEFAULT_IMPACT = 'Incomplete analytics leads to unreliable reporting and weaker business decisions.';
const PASS_IMPACT = 'No business impact; tracking is in place.';
/** WARN: duplicate AEP CTA beacons — tracking exists but counts may inflate */
const INTERACTION_AEP_CTA_DUPLICATE_IMPACT =
  'Multiple AEP link-click events fired for one interaction; click counts may inflate. Review Launch/rules so only one sendEvent fires per click.';

// Helper function to get impact for a category based on its scenarios
const getCategoryImpact = (
  category: string,
  iterations: Array<{ scenario_id?: string; status: string }>
): string => {
  // If all iterations are PASS, return PASS_IMPACT
  if (iterations.every(iter => iter.status === 'PASS')) {
    return PASS_IMPACT;
  }

  // Try to find impact from scenario IDs (prioritize FAIL scenarios)
  const failIterations = iterations.filter(iter => iter.status === 'FAIL');
  const iterationsToCheck = failIterations.length > 0 ? failIterations : iterations;

  for (const iter of iterationsToCheck) {
    if (iter.scenario_id && SCENARIO_BUSINESS_IMPACT[iter.scenario_id]) {
      return SCENARIO_BUSINESS_IMPACT[iter.scenario_id];
    }
  }

  // Fallback to category-based impact
  return CATEGORY_IMPACT[category] || DEFAULT_IMPACT;
};

type ScenarioIterationRow = {
  scenario_id?: string
  scenario_title?: string
  status: string
  source_url?: string
  details?: string
  ui_details?: string
  evidence?: string[]
  recommendation?: string
  interaction_filter_key?: string | null
  category?: string
  element_metadata?: Record<string, unknown>
  gap_code?: string | null
  expected_contract?: Record<string, unknown> | null
  observed_contract?: Record<string, unknown> | null
  prescriptive_mode?: boolean
}

function scenarioToIterationRow(
  scenario: AnalyticsPresenceScenario,
  overrides: Partial<ScenarioIterationRow> = {}
): ScenarioIterationRow {
  const meta =
    scenario.element_metadata && typeof scenario.element_metadata === "object"
      ? scenario.element_metadata
      : {}
  return {
    scenario_id: scenario.scenario_id,
    scenario_title: scenario.scenario_title,
    status: scenario.status,
    source_url: scenario.source_url,
    details: scenario.details,
    ui_details: scenario.ui_details,
    evidence: Array.isArray(scenario.evidence) ? scenario.evidence : [],
    recommendation: scenario.recommendation,
    interaction_filter_key: scenario.interaction_filter_key ?? null,
    category: scenario.category,
    element_metadata: meta,
    gap_code: scenario.gap_code ?? (meta.gap_code as string | undefined) ?? null,
    expected_contract:
      scenario.expected_contract ??
      (meta.expected_contract as Record<string, unknown> | undefined) ??
      null,
    observed_contract:
      scenario.observed_contract ??
      (meta.observed_contract as Record<string, unknown> | undefined) ??
      null,
    prescriptive_mode: Boolean(scenario.prescriptive_mode ?? meta.prescriptive_mode ?? false),
    ...overrides,
  }
}

type JohariFilter = "all" | "open" | "blind" | "hiddenUnknown" | "orphan"

const AUDIT_TABLE_HEADER_CLASS =
  "overflow-hidden px-4 py-3.5 text-left text-[14px] font-bold text-black text-ellipsis whitespace-nowrap"
const AUDIT_TABLE_CELL_CLASS = "px-4 py-3.5 align-top text-[14px] text-[#202124]"

const JOHARI_MISTRACKED_TEXT_CLASS = "text-orange-800"
const JOHARI_DARK_DATA_TEXT_CLASS = "text-red-800"

function issueTypeTextClass(rawStatus: string): string {
  const status = String(rawStatus ?? "").toUpperCase()
  if (status === "PASS") return "rounded-full border-0 bg-[#E8F5E9] px-2.5 py-0.5 text-[#2E7D32]"
  if (status === "WARN") return "rounded-full border-0 bg-[#FFF3E0] px-2.5 py-0.5 text-[#EF6C00]"
  if (status === "FAIL") return "rounded-full border-0 bg-[#FFEBEE] px-2.5 py-0.5 text-[#C62828]"
  if (status === "ORPHAN") return "rounded-full border-0 bg-[#F3E5F5] px-2.5 py-0.5 text-[#7B1FA2]"
  return "rounded-full border-0 bg-[#F3F4F6] px-2.5 py-0.5 text-[#4B5563]"
}

// function healPossibilityTextClass(label: string): string {
//   const normalized = String(label || "").trim()
//   if (/mistracked/i.test(normalized)) return JOHARI_MISTRACKED_TEXT_CLASS
//   if (/dark/i.test(normalized)) return JOHARI_DARK_DATA_TEXT_CLASS
//   return "text-gray-700"
// }

function healChannelTextClass(label: string): string {
  const normalized = String(label ?? "").trim().toLowerCase()
  if (normalized.includes("cms")) return "text-orange-700"
  if (normalized.includes("embed")) return "text-rose-700"
  if (normalized.includes("launch")) return "text-indigo-700"
  return "text-amber-800"
}

const CATEGORY_DISPLAY_TITLES: Record<string, string> = {
  "Interaction Tracking Audit": "Interaction tracking not configured properly",
  "Form & Engagement Tracking Audit":
    "Form and engagement tracking not configured properly",
  "Internal Search Audit": "Internal search tracking not configured properly",
  "Error Detection": "Error page tagging not configured properly",
  "Tag Firing Behavior": "Tag firing behavior issues detected",
  "Library Validation": "Library validation issues detected",
  "Tag Presence Audit": "Tag presence issues detected",
  "Tracking Stability Audit": "Tracking stability issues detected",
}

function categoryDisplayTitle(category: string): string {
  return CATEGORY_DISPLAY_TITLES[category] ?? "Analytics issues detected"
}

function healthScoreStrokeColor(score: number): string {
  if (score >= 90) return "#22c55e"
  if (score >= 75) return "#84cc16"
  if (score >= 60) return "#eab308"
  if (score >= 40) return "#f97316"
  return "#ef4444"
}

type ScoreStatusDisplay = {
  label: string
  color: string
  bgColor: string
  textColor: string
  description: string
}

const COMPLETED_AUDIT_STATUSES = new Set([
  "COMPLETED",
  "PASS",
  "WARN",
  "FAIL",
  "ORPHAN",
  "POOR",
  "EXCELLENT",
  "GOOD",
  "FAIR",
  "CRITICAL",
])

function scoreBandStatus(
  score: number,
  auditData?: { status_label?: string | null; status_description?: string | null } | null
): ScoreStatusDisplay {
  if (score >= 90) {
    return {
      label: auditData?.status_label ?? "Excellent",
      color: "text-[#198754]",
      bgColor: "bg-[#198754]",
      textColor: "text-white",
      description:
        auditData?.status_description ??
        "All core analytics components implemented successfully",
    }
  }
  if (score >= 75) {
    return {
      label: auditData?.status_label ?? "Good",
      color: "text-[#2E7D32]",
      bgColor: "bg-[#2E7D32]",
      textColor: "text-white",
      description:
        auditData?.status_description ?? "Minor gaps or isolated missing elements",
    }
  }
  if (score >= 60) {
    return {
      label: auditData?.status_label ?? "Fair",
      color: "text-[#EF6C00]",
      bgColor: "bg-[#EF6C00]",
      textColor: "text-white",
      description:
        auditData?.status_description ?? "Key areas incomplete or partially configured",
    }
  }
  if (score >= 40) {
    return {
      label: auditData?.status_label ?? "Poor",
      color: "text-[#E65100]",
      bgColor: "bg-[#E65100]",
      textColor: "text-white",
      description:
        auditData?.status_description ?? "Several components missing or misfiring",
    }
  }
  return {
    label: auditData?.status_label ?? "Critical",
    color: "text-[#C62828]",
    bgColor: "bg-[#C62828]",
    textColor: "text-white",
    description:
      auditData?.status_description ?? "Major tracking failure; analytics unreliable",
  }
}

function resolveAuditScoreStatus(
  score: number,
  auditData?: {
    overall_status?: string | null
    status_label?: string | null
    status_description?: string | null
  } | null
): ScoreStatusDisplay {
  if (auditData?.overall_status === "CANCELLED" || auditData?.overall_status === "CANCELED") {
    return {
      label: "Cancelled",
      color: "text-[#EF6C00]",
      bgColor: "bg-[#EF6C00]",
      textColor: "text-white",
      description: "Audit was cancelled by user before completion",
    }
  }

  if (auditData?.overall_status === "FAILED") {
    return {
      label: "Failed",
      color: "text-[#C62828]",
      bgColor: "bg-[#C62828]",
      textColor: "text-white",
      description: "Audit failed to complete successfully",
    }
  }

  if (isAuditLivePartial(auditData)) {
    return {
      label: "In Progress",
      color: "text-[#1565C0]",
      bgColor: "bg-[#1565C0]",
      textColor: "text-white",
      description: "Audit is still running; scores update as each page completes",
    }
  }

  const status = auditData?.overall_status?.toUpperCase()
  if (status && COMPLETED_AUDIT_STATUSES.has(status)) {
    return {
      label: "Completed",
      color: "text-[#198754]",
      bgColor: "bg-[#198754]",
      textColor: "text-white",
      description: "Audit completed successfully",
    }
  }

  if (
    auditData?.overall_status === "TECHNICAL_FAILURE" ||
    auditData?.overall_status === "ERROR"
  ) {
    return {
      label: "Failed",
      color: "text-[#C62828]",
      bgColor: "bg-[#C62828]",
      textColor: "text-white",
      description: "Audit failed to complete successfully",
    }
  }

  return scoreBandStatus(score, auditData)
}

function busyIdleEditorLabel(
  busy: boolean,
  isEditor: boolean,
  labels: {
    busyEditor: string
    busyOther: string
    idleEditor: string
    idleOther: string
  }
): string {
  if (busy) return isEditor ? labels.busyEditor : labels.busyOther
  return isEditor ? labels.idleEditor : labels.idleOther
}

function projectOrEditorTitle(
  hasProject: boolean,
  isEditor: boolean,
  editorTitle: string,
  otherTitle: string
): string {
  if (!hasProject) return "Project is required"
  return isEditor ? editorTitle : otherTitle
}

function connectOrEmptyTitle(
  deployConfigured: boolean,
  connectTitle: string,
  isEmpty: boolean,
  emptyTitle: string
): string | undefined {
  if (!deployConfigured) return connectTitle
  if (isEmpty) return emptyTitle
  return undefined
}

function isSessionExpiredErrorMessage(message: string): boolean {
  const normalized = message.trim().toLowerCase()
  return (
    normalized === "token expired" ||
    normalized === "invalid token" ||
    normalized === "missing bearer token" ||
    normalized === "your session expired or is invalid. please sign in again."
  )
}

function isIntegrationTokenExpiredErrorMessage(message: string): boolean {
  const normalized = message.trim().toLowerCase()
  return (
    normalized.includes("access token") ||
    normalized.includes("refresh token") ||
    normalized.includes("token expired") ||
    normalized.includes("invalid_grant") ||
    normalized.includes("invalid grant") ||
    normalized.includes("oauth") ||
    normalized.includes("reauthorize") ||
    normalized.includes("re-authorize") ||
    normalized.includes("reconnect")
  )
}

function normalizeHealDeployErrorMessage(message: string, platform: string): string {
  if (isSessionExpiredErrorMessage(message)) {
    return "Your session expired. Please sign in again, then retry Auto Heal."
  }
  if (isIntegrationTokenExpiredErrorMessage(message)) {
    const label = deployPlatformLabel(platform)
    return `${label} access token expired or is no longer valid. Open Configuration → App Integrations, reconnect ${label}, then retry Auto Heal.`
  }
  return message
}

function healPublishEnvironmentHint(
  environment: string
): string {
  if (environment === "production") {
    return "Production publishes through Adobe’s full approval flow (dev → staging → production). Use only when the live site embed loads the production library."
  }
  if (environment === "development") {
    return "Development builds the library in the dev environment only — fastest for testing with a dev embed script."
  }
  return "Staging is the default for heal deploys. Use when the site loads the staging Launch embed."
}

function healVerifyBannerClass(
  hasError: boolean,
  hasScoreDelta: boolean
): string {
  if (hasError) return "border-amber-200 bg-amber-50 text-amber-950"
  if (hasScoreDelta) return "border-emerald-200 bg-emerald-50 text-emerald-950"
  return "border-indigo-200 bg-indigo-50 text-indigo-950"
}

function healVerifyRunningMessage(platform: string): string {
  if (platform === "aep_websdk") {
    return "Verifying healed interactions — checking Edge /interact beacons…"
  }
  if (platform === "gtm") {
    return "Verifying healed interactions — checking GTM / GA4 / dataLayer…"
  }
  return "Verifying healed interactions — checking Adobe Analytics /b/ss/ beacons…"
}

function healVerificationStatusClass(status: string | undefined): string {
  if (status === "verified") return "text-emerald-800"
  if (status === "failed") return "text-red-700"
  if (status === "inconclusive" || status === "partial") return "text-amber-700"
  return "text-blue-800"
}

function rowActionTitle(opts: {
  isRowSelected: boolean
  selectFirstMessage: string
  isEditor: boolean
  editorMessage: string
  deployConfigured: boolean
  connectTitle: string
  hasProject: boolean
  actionMessage: string
}): string {
  if (!opts.isRowSelected) return opts.selectFirstMessage
  if (opts.isEditor) return opts.editorMessage
  if (!opts.deployConfigured) return opts.connectTitle
  if (!opts.hasProject) return "Project is required"
  return opts.actionMessage
}

function deployProgressUi(opts: {
  failed: boolean
  cancelled: boolean
  done: boolean
  progress: number
}): { label: string; borderClass: string; fillClass: string } {
  if (opts.failed) {
    return {
      label: "Failed",
      borderClass: "border-red-500 text-red-700",
      fillClass: "bg-red-100",
    }
  }
  if (opts.cancelled) {
    return {
      label: "Cancelled",
      borderClass: "border-slate-400 text-slate-700",
      fillClass: "bg-slate-100",
    }
  }
  if (opts.done) {
    return {
      label: "Done",
      borderClass: "border-emerald-600 text-emerald-700",
      fillClass: "bg-emerald-100",
    }
  }
  return {
    label: `${opts.progress}%`,
    borderClass: "border-green-600 text-green-700",
    fillClass: "bg-green-100",
  }
}

function rollbackProgressUi(opts: {
  failed: boolean
  done: boolean
  progress: number
  hasSnapshot: boolean
}): { label: string; borderClass: string; fillClass: string } {
  if (opts.failed) {
    return {
      label: "Failed",
      borderClass: "border-red-500 text-red-700",
      fillClass: "bg-red-100",
    }
  }
  if (opts.done) {
    return {
      label: "Done",
      borderClass: "border-emerald-600 text-emerald-700",
      fillClass: "bg-emerald-100",
    }
  }
  return {
    label: opts.hasSnapshot ? `${opts.progress}%` : "Rolling back…",
    borderClass: "border-amber-600 text-amber-800",
    fillClass: "bg-amber-100",
  }
}

const AUTO_HEAL_BUTTON_CLASS =
  "h-7 max-w-full border-green-600 px-2 text-[11px] font-medium text-green-600 hover:bg-green-50 hover:text-green-700 disabled:opacity-50"

function iterationMatchesJohariFilter(rawStatus: string, johariFilter: JohariFilter): boolean {
  const status = String(rawStatus ?? "").toUpperCase()
  if (status === "INFO") return false
  if (johariFilter === "all") return true
  if (johariFilter === "open") return status === "PASS"
  if (johariFilter === "blind") return status === "WARN"
  if (johariFilter === "hiddenUnknown") return status === "FAIL"
  if (johariFilter === "orphan") return status === "ORPHAN"
  return true
}

/** Per-row selection key. scenario_id alone is shared across many CTA/form instances. */
function buildIssueRowKey(
  category: string,
  scenarioId: string | undefined,
  scenarioTitle: string | undefined,
  iterationIndex: number,
): string {
  const cat = String(category ?? "").trim() || "category"
  const scenarioPart =
    String(scenarioId ?? "").trim() ||
    String(scenarioTitle ?? "").trim() ||
    "row"
  return `${cat}::${scenarioPart}::${iterationIndex}`
}

type HealConfirmRow = {
  category?: string
  scenario_id?: string
  scenario_title?: string
  interaction_type?: string
  details?: string
}

function collectHealInteractionLabels(rows: HealConfirmRow[] | undefined): string[] {
  const seen = new Set<string>()
  const labels: string[] = []
  for (const row of rows ?? []) {
    const label = String(
      row.interaction_type ||
        row.scenario_title ||
        row.details ||
        row.category ||
        ""
    ).trim()
    if (!label) continue
    const key = label.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    labels.push(label)
  }
  return labels
}

function HealSelectedInteractionsSummary({
  rows,
  issueTypes,
}: {
  readonly rows?: HealConfirmRow[]
  readonly issueTypes?: string[]
}) {
  const interactions = collectHealInteractionLabels(rows)
  const count = rows?.length ?? 0
  return (
    <>
      <div className="mb-2">
        {count > 0
          ? `You selected ${count} issue${count === 1 ? "" : "s"} to auto heal.`
          : "You selected issues to auto heal."}
      </div>
      {interactions.length > 0 ? (
        <div className="mb-3">
          <p className="mb-1.5 font-medium text-foreground">
            {interactions.length === 1
              ? "Interaction to heal"
              : `Interactions to heal (${interactions.length})`}
          </p>
          <ul className="max-h-40 list-disc overflow-y-auto rounded-md border border-[#E5E7EB] bg-[#F9FAFB] px-5 py-2 text-foreground">
            {interactions.map((name) => (
              <li key={name} className="py-0.5">
                {name}
              </li>
            ))}
          </ul>
        </div>
      ) : issueTypes?.length ? (
        <div className="mb-2">
          You selected:{" "}
          <span className="font-medium text-foreground">{issueTypes.join(", ")}</span>.
        </div>
      ) : null}
    </>
  )
}

function isRowReadyForRollback(
  healRecords: Record<string, AuditHealRecord>,
  url: string,
  rowKey: string,
  deployPlatform: string
): boolean {
  return isHealRecordReadyForRollback(
    healRecords[healRecordStorageKey(url, rowKey)],
    deployPlatform
  )
}

export function AuditResults({
  onBack,
  auditId,
  auditSessionId,
  projectId,
  preferredAuditType,
  isLive = false,
  onRunFinished,
}: AuditResultsProps) {
  const { toast } = useToast()
  const { formatDate, formatTime } = useRegionalTime()
  const runFinishedNotifiedRef = useRef(false)
  const healVerifyAbortRef = useRef<AbortController | null>(null)
  /** Stable snapshot for WebSocket callbacks — avoids reconnecting on every poll setAuditData. */
  const auditDataRef = useRef<AnalyticsPresenceAudit | null>(null)
  /** Ignores stale fetch failures when a newer load (or another API) already succeeded. */
  const resultsLoadGenRef = useRef(0)
  const [retryingDeepScanPages, setRetryingDeepScanPages] = useState(false)
  const [expandedRows, setExpandedRows] = useState<Set<string>>(new Set())
  const [selectedCategory, setSelectedCategory] = useState<string>("All")
  const [johariFilter, setJohariFilter] = useState<JohariFilter>("all")
  const [rowFilters, setRowFilters] = useState<AuditResultsRowFilters>(
    defaultAuditResultsRowFilters()
  )
  type SelectedIssueRow = {
    key: string
    category: string
    scenario_id?: string
    scenario_title?: string
    source_url?: string
    details?: string
    raw_details?: string
    status?: string
    evidence?: string[]
    recommendation?: string
    expected_contract?: Record<string, unknown> | null
    observed_contract?: Record<string, unknown> | null
    interaction_filter_key?: string | null
    gap_code?: string | null
    prescriptive_mode?: boolean
    element_metadata?: Record<string, unknown>
  }
  const [selectedIssuesByUrl, setSelectedIssuesByUrl] = useState<Record<string, Record<string, SelectedIssueRow>>>({})
  const [healConfirmOpen, setHealConfirmOpen] = useState(false)
  const [healGoalsSource, setHealGoalsSource] = useState<{
    fromBlueprint?: boolean
    fromIndustry?: boolean
  } | null>(null)
  const [pendingHeal, setPendingHeal] = useState<null | {
    categories: string[]
    issueTypes: string[]
    url: string
    rowKeys: string[]
    scenarioIds: string[]
    beforeSnapshots?: Record<
      string,
      { scenarioId: string; status: string; url: string }
    >
    deployAllGoals?: boolean
    defineGoalsContractConfirmed?: boolean
    validationInputs?: {
      goalMetrics: GoalMetricSpec[]
      goalsLoaded: boolean
      goalsConfigured: boolean
      goalsAutoSelectable: boolean
      healScopeSelectedCount?: number
      healScopeEligibleTotal?: number
    }
    rows?: Array<{
      category?: string
      scenario_id?: string
      scenario_title?: string
      interaction_type?: string
      details?: string
      status?: string
      evidence?: string[]
      recommendation?: string
    }>
  }>(null)
  const [healRecords, setHealRecords] = useState<Record<string, AuditHealRecord>>({})
  const [rollingBackRowKey, setRollingBackRowKey] = useState<string | null>(null)
  const [activeRollbackStorageKeys, setActiveRollbackStorageKeys] = useState<string[]>([])
  const [rollbackConfirmOpen, setRollbackConfirmOpen] = useState(false)
  const [pendingRollbackKey, setPendingRollbackKey] = useState<string | null>(null)
  const [pendingBulkRollbackKeys, setPendingBulkRollbackKeys] = useState<string[] | null>(null)
  const [pendingRollback, setPendingRollback] = useState<null | {
    storageKey: string
    issueTypes: string[]
    categories: string[]
    url: string
    scenarioTitle?: string
    issueDetail?: string
  }>(null)
  const [rollbackError, setRollbackError] = useState<string | null>(null)
  const [activeAdobeRollbackId, setActiveAdobeRollbackId] = useState<string | null>(null)
  const [rollbackCancelling, setRollbackCancelling] = useState(false)
  const [rollbackDialogOpen, setRollbackDialogOpen] = useState(false)
  const [rollbackPhase, setRollbackPhase] = useState<GtmRollbackPhase>("idle")
  const [aepRollbackDialogOpen, setAepRollbackDialogOpen] = useState(false)
  const [aepRollbackPhase, setAepRollbackPhase] = useState<AepRollbackPhase>("idle")
  const [rollbackProgressError, setRollbackProgressError] = useState<string | null>(null)
  const [rollbackProgressWarning, setRollbackProgressWarning] = useState<string | null>(null)
  const [rollbackSnapshot, setRollbackSnapshot] = useState<RollbackProgressSnapshot | null>(null)
  const [activeRollbackRowKeys, setActiveRollbackRowKeys] = useState<string[]>([])
  const activeRollbackRowKeySet = React.useMemo(
    () => new Set(activeRollbackRowKeys),
    [activeRollbackRowKeys]
  )
  const [healVerifyRunning, setHealVerifyRunning] = useState(false)
  const [healVerifyError, setHealVerifyError] = useState<string | null>(null)
  const [healScoreDeltaBanner, setHealScoreDeltaBanner] = useState<string | null>(null)
  const [healPublishEnvironment, setHealPublishEnvironment] =
    useState<AdobeLaunchEmbedEnvironment>("development")
  const lastHealDeployRef = useRef<{
    batch: {
      rowKeys: string[]
      url: string
      issueTypes: string[]
      categories: string[]
      scenarioIds: string[]
      beforeSnapshots?: Record<
        string,
        { scenarioId: string; status: string; url: string; category?: string }
      >
      deployAllGoals?: boolean
      rows?: Array<{
        category?: string
        scenario_id?: string
        scenario_title?: string
        interaction_type?: string
        details?: string
        status?: string
        evidence?: string[]
        recommendation?: string
        source_url?: string
        interaction_filter_key?: string | null
        gap_code?: string | null
        expected_contract?: Record<string, unknown> | null
        observed_contract?: Record<string, unknown> | null
        element_context?: Record<string, unknown> | null
        element_metadata?: Record<string, unknown> | null
        prescriptive_mode?: boolean
        row_key?: string
        storage_key?: string
      }>
    }
    result: { implementationId: string; configId: number }
  } | null>(null)
  const [healTechnicalFixSnippets, setHealTechnicalFixSnippets] = useState<string[]>([])
  const [showHealTechnicalFix, setShowHealTechnicalFix] = useState(false)
  const [adobeHealBlockersOpen, setAdobeHealBlockersOpen] = useState(false)
  const [adobeHealValidation, setAdobeHealValidation] =
    useState<AdobeHealValidationResult | null>(null)
  const [deployConfigured, setDeployConfigured] = useState(false)
  const [searchParams, setSearchParams] = useSearchParams()

  const resolveEffectiveProjectId = React.useCallback(
    (propId?: number) => {
      if (propId) return propId
      const fromUrl = searchParams.get("projectId")
      const parsed = fromUrl ? Number.parseInt(fromUrl, 10) : NaN
      if (Number.isFinite(parsed)) return parsed
      return peekGtmOAuthResumeProjectId() ?? undefined
    },
    [searchParams]
  )

  const effectiveProjectId = resolveEffectiveProjectId(projectId)

  useEffect(() => {
    return () => {
      healVerifyAbortRef.current?.abort()
      healVerifyAbortRef.current = null
    }
  }, [])

  const [gtmDialogOpen, setGtmDialogOpen] = useState(() => {
    const pid = resolveEffectiveProjectId(projectId)
    if (!pid || typeof window === "undefined") return false
    return shouldResumeGtmConnectDialog(pid)
  })
  const [gtmSetupPhase, setGtmSetupPhase] = useState<"credentials" | "configuration" | "saved">(() => {
    const pid = resolveEffectiveProjectId(projectId)
    if (!pid || typeof window === "undefined") return "credentials"
    if (!shouldResumeGtmConnectDialog(pid)) return "credentials"
    const onStep2 =
      Boolean(peekGtmOAuthResumeStep2(pid)) || hasGtmOAuthPendingForProject(pid)
    return onStep2 ? "configuration" : "credentials"
  })
  const [healDeploying, setHealDeploying] = useState(false)
  const [healDeployError, setHealDeployError] = useState<string | null>(null)
  const [healFlowPreparing, setHealFlowPreparing] = useState(false)
  const [healFlowError, setHealFlowError] = useState<string | null>(null)
  const adobeHealBlockersProceedingRef = useRef(false)
  const [deployDialogOpen, setDeployDialogOpen] = useState(false)
  const [deployFailureMessage, setDeployFailureMessage] = useState<string | null>(null)
  const [activeImplementationId, setActiveImplementationId] = useState<string | null>(null)
  const [deploySnapshot, setDeploySnapshot] = useState<DeployProgressSnapshot | null>(null)
  const [activeHealRowKeys, setActiveHealRowKeys] = useState<string[]>([])
  const activeHealRowKeySet = React.useMemo(
    () => new Set(activeHealRowKeys),
    [activeHealRowKeys]
  )
  const [definedSignals, setDefinedSignals] = useState<{
    loaded: boolean
    goalsConfigured: boolean
    goalsAutoSelectable: boolean
    expectedContexts: Set<string>
    expectedEventNames: Set<string>
  }>({
    loaded: false,
    goalsConfigured: false,
    goalsAutoSelectable: false,
    expectedContexts: new Set(),
    expectedEventNames: new Set(),
  })
  const [goalMetrics, setGoalMetrics] = useState<GoalMetricSpec[]>([])
  const [healMappingsReady, setHealMappingsReady] = useState(true)
  const [healMappingsError, setHealMappingsError] = useState<string | null>(null)

  // Real API state
  const [auditData, setAuditData] = useState<AnalyticsPresenceAudit | null>(null)
  auditDataRef.current = auditData
  const [scenarios, setScenarios] = useState<AnalyticsPresenceScenario[]>([])
  /** Menu-first payload from results-by-website-menu (boxes + labels, no URLs). */
  const [websiteMenu, setWebsiteMenu] = useState<WebsiteMenuResults | null>(null)
  const [sessionWaitHint, setSessionWaitHint] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  // Debounced error used only for UI, to avoid brief flickers during transitions
  const [displayError, setDisplayError] = useState<string | null>(null)
  
  // Lazy loading state for Issue List
  const [issueListPage, setIssueListPage] = useState(1)
  const ISSUE_LIST_PAGE_SIZE = 10
  const ISSUE_LIST_SCENARIO_PAGE_SIZE = 10
  const [scenarioPageByUrl, setScenarioPageByUrl] = useState<Record<string, number>>({})
  const [isDownloadingReport, setIsDownloadingReport] = useState(false)
  const [interactionFiltersReady, setInteractionFiltersReady] = useState(false)
  const [savingTagScanDraft, setSavingTagScanDraft] = useState(false)
  const [tagScanDraftMessage, setTagScanDraftMessage] = useState<string | null>(null)

  useEffect(() => {
    ensureAuditInteractionFiltersLoaded()
      .then(() => setInteractionFiltersReady(true))
      .catch((error) => {
        console.warn("Failed to load interaction filter labels for results", error)
      }).catch(() => {})
  }, [])

  const resolvedAuditType = React.useMemo(() => {
    const fromTech = resolveAuditTypeFromTechnicalDetails(
      auditData?.technical_details as {
        audit_type?: unknown
        platforms?: unknown
        tag_scan_status?: unknown
        tag_scan?: {
          tag_scan_status?: unknown
          mapping?: { platform?: unknown }
          parse?: Record<string, unknown>
        }
      } | null,
      preferredAuditType ?? searchParams.get("auditType") ?? searchParams.get("activePlatform")
    )
    return String(fromTech ?? "").toLowerCase()
  }, [auditData?.technical_details, preferredAuditType, searchParams])

  const showInfrastructureIssues = React.useMemo(() => {
    const scope = auditData?.interaction_scope
    const scopeList = Array.isArray(scope) ? scope : undefined
    const filterOptions = interactionFiltersReady ? getActiveFilterKeysSync() : []
    return resolveShowInfrastructureIssues(
      scopeList,
      auditData?.show_infrastructure_issues === true,
      filterOptions
    )
  }, [
    auditData?.show_infrastructure_issues,
    auditData?.interaction_scope,
    interactionFiltersReady,
  ])

  const activeInteractionScope = React.useMemo(() => {
    const scopeFromAudit =
      auditData?.interaction_scope ||
      (auditData?.technical_details?.interaction_scope as string[] | undefined)
    const keys = (Array.isArray(scopeFromAudit) ? scopeFromAudit : [])
      .map((key) => String(key ?? "").trim())
      .filter(Boolean)
    return keys.length > 0 ? keys : undefined
  }, [auditData?.interaction_scope, auditData?.technical_details])

  const deployPlatform = React.useMemo(
    () => normalizeDeployAuditType(resolvedAuditType),
    [resolvedAuditType]
  )
  const deployDefaultOption = React.useMemo(
    () => deployOptionForAuditType(deployPlatform),
    [deployPlatform]
  )
  const healConnectDisabledTitle = React.useMemo(
    () => autoHealConnectDisabledTitle(deployPlatform),
    [deployPlatform]
  )

  useEffect(() => {
    setHealMappingsReady(true)
    let cancelled = false
    ensureHealInteractionMappingsLoaded()
      .then(() => {
        if (!cancelled) {
          setHealMappingsReady(true)
          setHealMappingsError(null)
        }
      })
      .catch((error) => {
        if (!cancelled) {
          // Built-in defaults remain active when the API refresh fails.
          setHealMappingsReady(true)
          setHealMappingsError(
            error instanceof Error
              ? error.message
              : "Failed to refresh heal interaction mappings from the server."
          )
        }
      }).catch(() => {})

    return () => {
      cancelled = true
    }
  }, [])

  // Single fetch for deploy-config + heal records.
  // Menu-first may not load auditData; websiteMenu.audit_id is enough to proceed.
  useEffect(() => {
    if (!effectiveProjectId) {
      setDeployConfigured(false)
      setHealRecords({})
      return
    }
    if (!auditData?.id && !websiteMenu?.audit_id) {
      return
    }

    let cancelled = false
    const statusKey = platformStatusKeyForDeployOption(
      deployOptionForAuditType(deployPlatform)
    )

    const applyHealRecords = (res: unknown) => {
      if (deployPlatform === "gtm") {
        setHealRecords(mergeHealRecordsFromBackend(effectiveProjectId, res))
        return
      }
      if (deployPlatform === "adobe_launch") {
        setHealRecords(mergeAdobeHealRecordsFromBackend(effectiveProjectId, res))
        return
      }
      if (deployPlatform === "aep_websdk") {
        // AEP heals live in completion_details.aep_heal_manifest — merging them
        // is what lets editor/viewer browsers show heals an admin ran elsewhere.
        setHealRecords(mergeAepHealRecordsFromBackend(effectiveProjectId, res))
        return
      }
      setHealRecords(readHealRecords(effectiveProjectId))
    }

    Promise.all([
      getAutotagByProject(effectiveProjectId).catch(() => null),
      fetchPlatformIntegrationStatus().catch(() => null),
    ]).then(([res, platformStatus]) => {
      if (cancelled) return
      const integrationConnected = Boolean(
        statusKey && platformStatus?.platforms?.[statusKey]?.connected
      )
      if (integrationConnected) {
        setDeployConfigured(true)
      } else {
        setDeployConfigured(
          res ? isDeployConfigurationSaved(res, deployPlatform, false) : false
        )
      }
      if (res) {
        applyHealRecords(res)
      } else {
        setHealRecords(readHealRecords(effectiveProjectId))
      }
    })

    return () => {
      cancelled = true
    }
  }, [effectiveProjectId, deployPlatform, auditData?.id, websiteMenu?.audit_id])

  // Restore in-progress Auto Heal onto this page only (no global floating tracker).
  useEffect(() => {
    const active = readActiveDeployment()
    if (!active?.implementationId) return
    if (
      active.projectId != null &&
      effectiveProjectId != null &&
      active.projectId !== effectiveProjectId
    ) {
      return
    }
    setActiveImplementationId(active.implementationId)
    if (active.rowKeys?.length) {
      setActiveHealRowKeys(active.rowKeys)
    }
  }, [effectiveProjectId])

  const clearHealDeployUi = React.useCallback((implementationId?: string | null) => {
    setActiveImplementationId(null)
    setDeploySnapshot(null)
    setActiveHealRowKeys([])
    setDeployDialogOpen(false)
    clearActiveDeployment(implementationId ?? undefined)
  }, [])

  const clearRollbackProgressUi = React.useCallback(() => {
    setActiveRollbackRowKeys([])
    setRollbackSnapshot(null)
    setRollbackPhase("idle")
    setAepRollbackPhase("idle")
    setRollbackProgressError(null)
    setRollbackProgressWarning(null)
  }, [])

  const hasVerifyingHealRecords = React.useMemo(
    () =>
      Object.values(healRecords).some((record) => {
        if (
          deployPlatform === "adobe_launch" ||
          deployPlatform === "aep_websdk" ||
          deployPlatform === "gtm"
        ) {
          return isHealRecordAwaitingProof(record)
        }
        const status = String(record?.verificationStatus ?? "").toLowerCase()
        return status === "verifying" || status === "pending"
      }),
    [healRecords, deployPlatform]
  )

  useEffect(() => {
    if (
      !effectiveProjectId ||
      (deployPlatform !== "adobe_launch" &&
        deployPlatform !== "aep_websdk" &&
        deployPlatform !== "gtm") ||
      !hasVerifyingHealRecords
    ) {
      return
    }
    const interval = setInterval(() => {
      getAutotagByProject(effectiveProjectId)
        .then((res) => {
          if (deployPlatform === "aep_websdk") {
            setHealRecords(mergeAepHealRecordsFromBackend(effectiveProjectId, res))
          } else if (deployPlatform === "gtm") {
            setHealRecords(mergeHealRecordsFromBackend(effectiveProjectId, res))
          } else {
            setHealRecords(mergeAdobeHealRecordsFromBackend(effectiveProjectId, res))
          }
        })
        .catch(() => {
          // Keep the last known heal state if refresh fails.
        })
    }, 5000)
    return () => clearInterval(interval)
  }, [effectiveProjectId, deployPlatform, hasVerifyingHealRecords])

  const gtmResumeOpenedRef = useRef(gtmDialogOpen)
  const gtmUrlParamCleanedRef = useRef(false)

  useLayoutEffect(() => {
    if (!effectiveProjectId || typeof window === "undefined") return
    if (deployPlatform !== "gtm") return
    if (!shouldResumeGtmConnectDialog(effectiveProjectId)) return

    if (!gtmResumeOpenedRef.current) {
      gtmResumeOpenedRef.current = true
      const onStep2 =
        Boolean(peekGtmOAuthResumeStep2(effectiveProjectId)) ||
        hasGtmOAuthPendingForProject(effectiveProjectId)
      setGtmSetupPhase(onStep2 ? "configuration" : "credentials")
    }
    setGtmDialogOpen(true)

    if (!gtmUrlParamCleanedRef.current && searchParams.get(GTM_CONNECT_RESUME_PARAM) === "1") {
      gtmUrlParamCleanedRef.current = true
      const next = new URLSearchParams(searchParams)
      next.delete(GTM_CONNECT_RESUME_PARAM)
      setSearchParams(next, { replace: true })
    }
  }, [deployPlatform, effectiveProjectId, searchParams, setSearchParams])

  const getIssueTypesFromRows = React.useCallback((rows: Array<{ category?: string; scenario_title?: string; details?: string }>) => {
    const types = new Set<string>()
    rows.forEach((r) => {
      const cat = String(r.category ?? "")
      const title = String(r.scenario_title ?? "").toLowerCase()
      const details = String(r.details ?? "").toLowerCase()
      const text = `${title} ${details}`

      if (cat === "Interaction Tracking Audit" || text.includes("button") || text.includes("cta") || text.includes("click")) {
        types.add("Button / CTA")
      }
      if (cat === "Form & Engagement Tracking Audit" || text.includes("form")) {
        types.add("Form")
      }
      if (cat === "Form & Engagement Tracking Audit" || text.includes("scroll")) {
        types.add("Scroll depth")
      }
      if (cat === "Internal Search Audit" || text.includes("search")) {
        types.add("Internal search")
      }
      if (cat === "Error Detection" || text.includes("404") || text.includes("error")) {
        types.add("Error page")
      }
      if (cat === "Tag Presence Audit") {
        types.add("Tag presence")
      }
      if (cat === "Library Validation") {
        types.add("Library validation")
      }
      if (cat === "Tracking Stability Audit") {
        types.add("Tracking stability")
      }
      if (cat === "Tag Firing Behavior") {
        types.add("Tag firing behavior")
      }
    })
    return Array.from(types)
  }, [])

  const getHealExplanationBullets = React.useCallback((issueTypes: string[]) => {
    const bullets: string[] = []
    const types = Array.isArray(issueTypes) ? issueTypes : []

    if (types.includes("Button / CTA")) {
      bullets.push(
        "Ensure every important CTA click is captured as a consistent event (not random event names).",
        "Add the missing context parameters so clicks become actionable (which CTA, where, and what it means)."
      )
    }
    if (types.includes("Form")) {
      bullets.push(
        "Track the full form journey (start → error → submit) so you can measure drop-offs and true conversions.",
        "Capture form context (form name/step/error reason) to make the funnel diagnostics actionable."
      )
    }
    if (types.includes("Scroll depth")) {
      bullets.push(
        "Track scroll milestones consistently (25/50/75/100%) to measure real content consumption.",
        "Attach page/section context so scroll engagement can be tied to specific content performance."
      )
    }
    if (types.includes("Internal search")) {
      bullets.push(
        "Capture internal search usage with the search term and results count to understand user intent.",
        "Track search-result clicks so you can see whether search helps users complete journeys."
      )
    }
    if (types.includes("Error page")) {
      bullets.push(
        "Detect and track 404/error pages reliably to uncover broken journeys and abandonment drivers.",
        "Capture context like requested URL and referrer so teams can prioritize the right fixes."
      )
    }
    if (types.includes("Tag presence")) {
      bullets.push(
        "Validate the base tag/container presence so measurement doesn’t silently drop on critical pages.",
        "Standardize where/when the core library loads to prevent total tracking blackout scenarios."
      )
    }
    if (types.includes("Library validation")) {
      bullets.push(
        "Stabilize tag runtime and dataLayer initialization so events fire reliably (no missing signals).",
        "Reduce tracking failures caused by timing/race conditions and inconsistent bootstrapping."
      )
    }
    if (types.includes("Tracking stability")) {
      bullets.push(
        "Reduce unstable firing and missing parameters that degrade reporting quality over time.",
        "Make event delivery consistent so trends and KPIs remain trustworthy."
      )
    }
    if (types.includes("Tag firing behavior")) {
      bullets.push(
        "Eliminate duplicate / excessive firing so metrics don’t inflate and mislead performance decisions.",
        "Enforce once-per-interaction rules and consistent trigger conditions."
      )
    }

    return bullets
  }, [])

  const getRollbackExplanationBullets = React.useCallback((issueTypes: string[]) => {
    // AEP rollbacks remove Web SDK resources — the GTM-worded bullets below don't apply
    // (they showed verbatim on the AEP dialog; found live 2026-07-05).
    if (deployPlatform === "aep_websdk") {
      return [
        "Remove the Web SDK send-event rule(s) and XDM data element created by this Auto Heal deploy.",
        "Rebuild and republish the library — everything else in it stays untouched.",
      ]
    }
    if (deployPlatform === "adobe_launch") {
      return [
        "Disable only the selected Auto Heal event rule(s) and keep the rules and data elements saved in Adobe Launch.",
        "Build and publish a rollback library so the selected events stop firing while other healed events stay active.",
      ]
    }
    const bullets: string[] = []
    const types = Array.isArray(issueTypes) ? issueTypes : []

    if (types.includes("Button / CTA")) {
      bullets.push(
        "Remove GA4 event tags and triggers added for CTA click tracking on this issue."
      )
    }
    if (types.includes("Form")) {
      bullets.push(
        "Remove form journey tags and triggers (start, error, submit) created for this heal.",
        "Remove form context variables (form name, step, error reason) from GTM."
      )
    }
    if (types.includes("Scroll depth")) {
      bullets.push(
        "Remove scroll milestone tags and triggers (25/50/75/100%) added by Auto Heal.",
        "Remove scroll-related data layer variables tied to this issue."
      )
    }
    if (types.includes("Internal search")) {
      bullets.push(
        "Remove internal search event tags and triggers created for this heal.",
        "Remove search term and results-count variables from GTM."
      )
    }
    if (types.includes("Error page")) {
      bullets.push(
        "Remove error-page tracking tags and triggers added for this issue.",
        "Remove URL and referrer context variables from GTM."
      )
    }
    if (types.includes("Tag presence")) {
      bullets.push(
        "Remove base tag or container validation entities added by this heal.",
        "Revert GTM changes that enforced tag presence on affected pages."
      )
    }
    if (types.includes("Library validation")) {
      bullets.push(
        "Remove library validation tags and variables added for stable dataLayer bootstrapping.",
        "Revert timing and initialization fixes applied in GTM for this issue."
      )
    }
    if (types.includes("Tracking stability")) {
      bullets.push(
        "Remove stability-related tags and triggers added to reduce missing parameters.",
        "Revert GTM entities that standardized event delivery for this heal."
      )
    }
    if (types.includes("Tag firing behavior")) {
      bullets.push(
        "Remove duplicate-firing prevention tags and triggers added by Auto Heal.",
        "Revert once-per-interaction rules created in GTM for this issue."
      )
    }

    if (!bullets.length) {
      bullets.push(
        "Remove GTM tags, triggers, and variables created by this Auto Heal deploy.",
        "Publish an updated GTM container version after the entities are deleted."
      )
    }

    return bullets
  }, [deployPlatform])

  // Load Define Goals contract for the effective linked project (prop or URL).
  useEffect(() => {
    let cancelled = false
    const load = async () => {
      if (!effectiveProjectId) {
        setDefinedSignals({
          loaded: true,
          goalsConfigured: false,
          goalsAutoSelectable: false,
          expectedContexts: new Set(),
          expectedEventNames: new Set(),
        })
        setGoalMetrics([])
        return
      }
      try {
        const res = await ProjectsApi.getProjectCompleteDetails(effectiveProjectId)
        const { goals } = resolveProjectGoalsPayload(res)
        const expectedContexts = new Set<string>()
        const expectedEventNames = new Set<string>()

        goals.forEach((goal) => {
          const goalRecord = goal as Record<string, unknown>
          const categories = Array.isArray(goalRecord?.kpi_categories) ? goalRecord.kpi_categories : []
          categories.forEach((category) => {
            const categoryRecord = category as Record<string, unknown>
            const kpis = Array.isArray(categoryRecord?.kpis) ? categoryRecord.kpis : []
            kpis.forEach((kpi) => {
              const kpiRecord = kpi as Record<string, unknown>
              const metrics = Array.isArray(kpiRecord?.metrics) ? kpiRecord.metrics : []
              metrics.forEach((metric) => {
                const metricRecord = metric as Record<string, unknown>
                const events = Array.isArray(metricRecord?.events) ? metricRecord.events : []
                const eventName = readDataLayerEventName(metricRecord, ...events)
                if (eventName) expectedEventNames.add(eventName)

                events.forEach((event) => {
                  readDataLayerPaths(event).forEach((path) => {
                    const context = path.includes(".") ? path.split(".")[0]?.trim() : ""
                    if (context) expectedContexts.add(context)
                  })
                })
              })

              const dimensions = Array.isArray(kpiRecord?.dimensions) ? kpiRecord.dimensions : []
              dimensions.forEach((dimension) => {
                const dimensionRecord = dimension as Record<string, unknown>
                const evars = Array.isArray(dimensionRecord?.evars) ? dimensionRecord.evars : []
                evars.forEach((evar) => {
                  readDataLayerPaths(evar).forEach((path) => {
                    const context = path.includes(".") ? path.split(".")[0]?.trim() : ""
                    if (context) expectedContexts.add(context)
                  })
                })
              })
            })
          })
        })

        if (!cancelled) {
          setDefinedSignals({
            loaded: true,
            goalsConfigured: resolveGoalsConfiguredFromProjectData(res),
            goalsAutoSelectable: false,
            expectedContexts,
            expectedEventNames,
          })
          setGoalMetrics(extractGoalMetricsFromProject(res))
        }
      } catch {
        if (!cancelled) {
          setDefinedSignals({
            loaded: true,
            goalsConfigured: false,
            goalsAutoSelectable: false,
            expectedContexts: new Set(),
            expectedEventNames: new Set(),
          })
          setGoalMetrics([])
        }
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [effectiveProjectId])

  const isExpectedScenario = React.useCallback(
    (row: { scenario_id?: string; scenario_title?: string; details?: string }) => {
      const id = String(row.scenario_id ?? "").toLowerCase()
      const title = String(row.scenario_title ?? "").toLowerCase()
      const details = String(row.details ?? "").toLowerCase()

      // If we have explicit event names from Define Goals, match those first.
      for (const ev of definedSignals.expectedEventNames) {
        const needle = ev.toLowerCase()
        if (needle && (title.includes(needle) || details.includes(needle))) return true
      }

      // Otherwise match by expected context (form/search/internalCampaign/etc.)
      for (const ctx of definedSignals.expectedContexts) {
        const needle = ctx.toLowerCase()
        if (!needle) continue
        if (title.includes(needle) || details.includes(needle)) return true
      }

      // Conservative fallback: if nothing loaded, treat as "unknown to you"
      if (!definedSignals.loaded) return false

      // If nothing defined, treat as not expected.
      return false
    },
    [definedSignals]
  )

  const johariQuadrantForRow = React.useCallback(
    (row: { scenario_id?: string; scenario_title?: string; status?: string; details?: string }) => {
      const expected = isExpectedScenario(row)
      const status = String(row.status ?? "").toUpperCase()
      const observedPass = status === "PASS"
      const observedNonPass =
        status === "FAIL" || status === "WARN" || status === "ORPHAN" || status === "INFO" || status === "UNKNOWN"

      // Johari mapping (first-pass heuristic)
      if (expected && observedPass) return "open"
      if (expected && observedNonPass) return "hidden"
      if (!expected && observedNonPass) return "blind"
      return "unknown"
    },
    [isExpectedScenario]
  )

  const getScenarioImpact = (
    category: string,
    scenarioId: string | undefined,
    status: string,
    recommendation?: string,
    details?: string,
    scenarioTitle?: string,
  ): string => {
    const id = String(scenarioId ?? '').trim()
    const s = String(status ?? '').toUpperCase()
    if (isGtmAuditType(resolvedAuditType)) {
      const gtmImpact = getGtmAuditImpact(id, s, scenarioTitle)
      if (gtmImpact) return gtmImpact
    }
    if (s === 'PASS') return PASS_IMPACT
    const sidLower = id.toLowerCase()
    const recLower = String(recommendation ?? '').toLowerCase()
    const detLower = String(details ?? '').toLowerCase()
    const dupHint =
      recLower.includes('duplicate') ||
      detLower.includes('duplicate') ||
      recLower.includes('duplicates') ||
      detLower.includes('duplicates')
    if (
      s === 'WARN' &&
      dupHint &&
      category === 'Interaction Tracking Audit' &&
      sidLower.startsWith('aep_cta')
    ) {
      return INTERACTION_AEP_CTA_DUPLICATE_IMPACT
    }
    if (id && SCENARIO_BUSINESS_IMPACT[id]) return SCENARIO_BUSINESS_IMPACT[id]
    const fallback = CATEGORY_IMPACT[category]
    return fallback || DEFAULT_IMPACT
  }

  // Transform recommendation text based on audit type
  const transformRecommendationForAuditType = (rec: string, auditType?: string): string => {
    if (auditType !== "aep_websdk") {
      // For Adobe Analytics audits, return as-is
      return rec;
    }
    
    // Transform for AEP audits
    let transformed = rec;
    
    // Replace "Adobe Analytics" with "AEP"
    transformed = transformed.replace(/Adobe Analytics/gi, "AEP");
    transformed = transformed.replace(/adobe analytics/gi, "AEP");
    
    // Replace pageType='errorPage' instructions with AEP instructions
    if (transformed.includes("pageType='errorPage'") || transformed.includes('pageType="errorPage"')) {
      transformed = transformed.replace(
        /pageType=['"]errorPage['"]/g,
        "error page context in XDM data"
      );
      transformed = transformed.replace(
        /with pageType=['"]errorPage['"]/g,
        "with error page context in XDM data"
      );
      transformed = transformed.replace(
        /pageType parameter/g,
        "error page context"
      );
      transformed = transformed.replace(
        /Add pageType=['"]errorPage['"] to Adobe Analytics tracking/g,
        "Add error page context to XDM data in AEP sendEvent"
      );
      transformed = transformed.replace(
        /implement proper Adobe Analytics tracking with pageType=['"]errorPage['"]/g,
        "implement AEP tracking with error page context in XDM data"
      );
      transformed = transformed.replace(
        /implement Adobe Analytics tracking with pageType=['"]errorPage['"]/g,
        "implement AEP tracking with error page context in XDM data"
      );
    }
    
    // Replace other Adobe Analytics specific terms
    transformed = transformed.replace(/Adobe Analytics tracking/gi, "AEP tracking");
    transformed = transformed.replace(/Adobe Analytics beacons/gi, "AEP events");
    
    return transformed;
  };

  const getScenarioRecommendation = (
    scenarioId: string | undefined,
    status: string,
    backendRecommendation?: string,
    scenarioTitle?: string,
  ): string => {
    if (isGtmAuditType(resolvedAuditType)) {
      const gtmRec = getGtmAuditRecommendation(
        String(scenarioId ?? ''),
        String(status ?? ''),
        scenarioTitle,
      )
      if (gtmRec) return gtmRec
    }
    return transformRecommendationForAuditType(backendRecommendation ?? '', resolvedAuditType)
  }

  // Menu-first: on open, only call results-by-website-menu (boxes + labels).
  // Do not load by-id / scenarios / URL lists on this first paint.
  useEffect(() => {
    const loadGen = ++resultsLoadGenRef.current
    setError(null)
    setDisplayError(null)
    setSessionWaitHint(null)
    setWebsiteMenu(null)
    setAuditData(null)
    setScenarios([])
    setLoading(true)
    runFinishedNotifiedRef.current = false

    const loadMenuFirst = async (id: number) => {
      try {
        const menu = await AuditApiService.getResultsByWebsiteMenu(id)
        if (loadGen !== resultsLoadGenRef.current) return
        setWebsiteMenu(menu)
        setError(null)
        setDisplayError(null)
        setLoading(false)
        logUiResultsLoaded({
          project_id: projectId ?? null,
          count: 1,
          status_summary: menu.boxes?.overall_status ?? null,
          scan_id: null,
          result_id: menu.audit_id ?? id,
        })
      } catch (err) {
        if (loadGen !== resultsLoadGenRef.current) return
        console.error("Error fetching website-menu results:", err)
        logUiResultsError({
          error: err instanceof Error ? err.message : "Failed to load audit results",
          scan_id: null,
        })
        setError("Failed to load audit results")
        setLoading(false)
      }
    }

    if (auditId != null && Number.isFinite(Number(auditId))) {
      void loadMenuFirst(Number(auditId))
      return
    }

    if (auditSessionId) {
      // Website-menu endpoint needs a numeric audit id; resolve id once, then menu only.
      void (async () => {
        try {
          const audit = await AuditApiService.getAuditBySessionId(auditSessionId)
          if (loadGen !== resultsLoadGenRef.current) return
          if (audit?.id) {
            await loadMenuFirst(audit.id)
            return
          }
          setError("Failed to load audit results")
          setLoading(false)
        } catch (err) {
          if (loadGen !== resultsLoadGenRef.current) return
          console.error("Error resolving audit id for website-menu:", err)
          setError("Failed to load audit results")
          setLoading(false)
        }
      })()
      return
    }

    setError("No audit data available. Please start a new audit.")
    setLoading(false)
  }, [auditId, auditSessionId, projectId])

  // If menu (or later audit data) loads, clear residual error.
  useEffect(() => {
    if (!websiteMenu && !auditData) return
    setError(null)
    setDisplayError(null)
  }, [websiteMenu?.audit_id, auditData?.id])

  // Live mode: while the audit is still RUNNING, poll for fresh partial results so the page
  // fills in page-by-page as each URL finishes. Auto-stops once the run is finished.
  useEffect(() => {
    if (!auditData || isAuditRunFinished(auditData.overall_status, auditData)) return
    if (!auditData.id && !auditSessionId) return

    const pollAuditId = auditData.id
    let cancelled = false
    const pollMs = isLive ? 2000 : 4000

    const runPoll = async () => {
      try {
        let fresh: AnalyticsPresenceAudit | null = null
        if (pollAuditId) {
          fresh = await AuditApiService.getAuditById(pollAuditId)
        } else if (auditSessionId) {
          fresh = await AuditApiService.getAuditBySessionId(auditSessionId)
        }
        if (cancelled || !fresh) return
        setAuditData({
          ...fresh,
          recommendations: Array.isArray(fresh.recommendations) ? fresh.recommendations : [],
        })
        if (fresh.id) {
          try {
            const freshScenarios = await AuditApiService.getAuditScenarios(fresh.id)
            if (!cancelled) setScenarios(freshScenarios)
          } catch {
            // Keep previously loaded scenarios on a transient fetch error.
          }
        }
      } catch {
        // Transient error while polling; keep the interval running.
      }
    }

    // Fetch immediately so Live Results shows any pages already finished without waiting
    // for the first interval tick.
    runPoll().catch(() => {})
    const interval = setInterval(() => {
      runPoll().catch(() => {})
    }, pollMs)

    return () => {
      cancelled = true
      clearInterval(interval)
    }
  }, [auditData?.id, auditData?.overall_status, auditSessionId, isLive])

  // Live mode: notify the parent exactly once when the running audit transitions to a
  // finished state, so it can clear the active session and treat this as a normal (final)
  // results view (e.g. "Back" returns to the dashboard, not the progress page).
  useEffect(() => {
    if (!isLive || !auditData) return
    if (runFinishedNotifiedRef.current) return
    if (isAuditRunFinished(auditData.overall_status, auditData)) {
      runFinishedNotifiedRef.current = true
      onRunFinished?.(auditData.id ?? null)
    }
  }, [isLive, auditData?.overall_status, auditData?.id, onRunFinished])

  // When a finished status is observed, the backend's final save briefly deletes-then-reinserts
  // scenarios; a poll can catch that empty window. Re-fetch scenarios shortly after to land on
  // the canonical, complete set. Also retry when the audit record reports scenarios but the
  // client state is still empty (URL drift or race on first load).
  useEffect(() => {
    const id = auditData?.id
    if (!id || !isAuditRunFinished(auditData?.overall_status, auditData)) return
    const expectedCount = Number(auditData?.total_scenarios ?? 0)
    let cancelled = false

    const fetchFinalScenarios = async (attempt: number) => {
      try {
        const finalScenarios = await AuditApiService.getAuditScenarios(id)
        if (cancelled) return
        if (finalScenarios.length > 0) {
          setScenarios(finalScenarios)
          return
        }
        const shouldRetry =
          attempt < 4 &&
          (expectedCount > 0 || attempt < 2)
        if (shouldRetry) {
          window.setTimeout(() => fetchFinalScenarios(attempt + 1), 1500)
        }
      } catch {
        if (!cancelled && attempt < 4) {
          window.setTimeout(() => fetchFinalScenarios(attempt + 1), 1500)
        }
      }
    }

    const t = window.setTimeout(() => fetchFinalScenarios(0), 800)
    return () => {
      cancelled = true
      window.clearTimeout(t)
    }
  }, [auditData?.overall_status, auditData?.id, auditData?.total_scenarios])

  // Only surface errors to the user if they persist for a short time.
  // This prevents brief, non-terminal states from flashing an error card.
  useEffect(() => {
    if (!error) {
      setDisplayError(null)
      return
    }
    const timer = setTimeout(() => {
      setDisplayError(error)
    }, 1500) // 1.5s debounce window
    return () => clearTimeout(timer)
  }, [error])

  // WebSocket connection for real-time updates.
  // Depend only on session + live flag — status/id updates must not reconnect
  // (that closes a CONNECTING socket and triggers browser WS errors).
  useEffect(() => {
    if (!auditSessionId || !isLive) return

    const currentAudit = auditDataRef.current
    if (currentAudit && isAuditRunFinished(currentAudit.overall_status, currentAudit)) {
      console.log('Audit already completed, skipping WebSocket connection')
      return
    }

    // Add debug function to window for testing
    (window as any).debugWebSocket = async () => {
      console.log('🔧 Testing WebSocket connectivity...');
      
      // Test basic WebSocket connection
      const basicTest = await testWebSocketConnection();
      console.log('Basic WebSocket test:', basicTest);
      
      return { basicTest };
    };

    // Set up WebSocket event listeners
    auditWebSocket.onStatusUpdate((status) => {
      console.log('WebSocket status update:', status)
    })

    auditWebSocket.onScenarioUpdate((scenario) => {
      console.log('WebSocket scenario update:', scenario)
    })

    auditWebSocket.onComplete((finalResults) => {
      console.log('WebSocket audit completed:', finalResults)
      
      // Disconnect WebSocket immediately when audit completes to prevent further updates
      auditWebSocket.disconnect()
      
      const webSocketAuditId = finalResults?.audit_id
      const latest = auditDataRef.current
      const loadedSessionId = String(latest?.audit_session_id ?? "")
      const sameSession =
        !auditSessionId || !loadedSessionId || loadedSessionId === auditSessionId

      if (!latest?.id || !sameSession) {
        if (webSocketAuditId) {
          fetchAuditData(webSocketAuditId)
        } else if (auditId) {
          fetchAuditData(auditId)
        } else if (auditSessionId) {
          fetchAuditBySessionId(auditSessionId)
        }
      } else if (latest.id) {
        loadScenariosForAuditId(latest.id).catch(() => {})
      }
    })

    auditWebSocket.onError((error) => {
      // Filter out expected errors when polling fallback is active
      const isExpectedError = error?.message?.includes('polling fallback') || 
                             error?.message?.includes('using polling fallback');
      
      if (isExpectedError) {
        // Expected error (polling fallback is handling it) - log as info
        console.info('WebSocket using polling fallback:', error?.message);
      } else {
        // Real error that needs attention
        console.error('WebSocket error:', {
          errorType: error?.type ?? 'unknown',
          message: error?.message ?? 'Unknown WebSocket error',
          code: error?.code,
          reason: error?.reason,
          details: error?.details,
          timestamp: new Date().toISOString()
        });
      }
      // Don't show WebSocket errors to user as polling fallback handles updates
      // Only log for debugging purposes
    })

    // Connect to WebSocket using auditSessionId
    auditWebSocket.connect(auditSessionId)

    // Cleanup on unmount or when session / live mode changes
    return () => {
      auditWebSocket.disconnect()
      // Remove debug function
      delete (window as any).debugWebSocket;
    }
  }, [auditSessionId, isLive])

  const loadScenariosForAuditId = async (id: number) => {
    try {
      const scenariosData = await AuditApiService.getAuditScenarios(id)
      setScenarios(scenariosData)
    } catch (scenarioErr) {
      console.error("Error fetching audit scenarios:", scenarioErr)
      setScenarios([])
    }
  }

  const healPatchesAppliedRef = React.useRef<string>("")

  React.useEffect(() => {
    if (deployPlatform !== "adobe_launch" || !auditData?.id || scenarios.length === 0) {
      return
    }
    if (!Object.keys(healRecords).length) return

    const rowResults = buildHealVerificationResultsFromRecords(healRecords)
    const successfulEntries = Object.entries(rowResults).filter(([, result]) =>
      isHealVerificationSuccessful(result)
    )
    if (!successfulEntries.length) return

    const patchKey = `${auditData.id}:${successfulEntries
      .map(([key, result]) => `${key}:${result.afterStatus}`)
      .join("|")}`
    if (healPatchesAppliedRef.current === patchKey) return
    healPatchesAppliedRef.current = patchKey

    const healImpact = (auditData.evidence_summary as { heal_impact?: Record<string, unknown> } | undefined)
      ?.heal_impact
    const patched = applyAdobeHealVerificationToAuditView({
      audit: auditData,
      scenarios,
      rowResults: Object.fromEntries(successfulEntries),
      beforeHealthScore:
        typeof healImpact?.before_health_score === "number"
          ? healImpact.before_health_score
          : undefined,
      afterHealthScore: (() => {
        if (typeof healImpact?.after_health_score === "number") {
          return healImpact.after_health_score
        }
        if (typeof auditData.health_score === "number") {
          return auditData.health_score
        }
        return undefined
      })(),
      afterCategoryScores:
        (healImpact?.after_category_scores as Record<string, number> | undefined) ||
        (auditData.evidence_summary?.category_scores as Record<string, number> | undefined),
      scoreDelta:
        typeof healImpact?.score_delta === "number" ? healImpact.score_delta : undefined,
    })

    setAuditData(patched.audit)
    setScenarios(patched.scenarios)
  }, [auditData, deployPlatform, healRecords, scenarios])

  const fetchAuditData = async (
    id: number,
    options?: { loadGen?: number; allowSessionFallback?: boolean }
  ) => {
    const loadGen = options?.loadGen ?? resultsLoadGenRef.current
    const allowSessionFallback = options?.allowSessionFallback !== false
    const alreadyHasThisAudit = auditDataRef.current?.id === id

    try {
      // Avoid blanking results when refreshing an already-visible audit (e.g. websocket complete).
      if (!alreadyHasThisAudit) {
        setLoading(true)
      }
      setSessionWaitHint(null)
      // Fetch core audit record first so the page can render quickly.
      const audit = await AuditApiService.getAuditById(id)
      if (loadGen !== resultsLoadGenRef.current) return

      if (audit) {
        // Normalize recommendations to ensure it's always an array
        setAuditData({
          ...audit,
          recommendations: Array.isArray(audit.recommendations) ? audit.recommendations : []
        })
        logUiResultsLoaded({
          project_id: audit.project_id ?? null,
          count: 1,
          status_summary: audit.overall_status ?? null,
          scan_id: audit.audit_session_id ?? null,
          result_id: audit.id ?? null,
        })
      }

      setError(null)
      setDisplayError(null)
      // Unblock UI immediately after core audit payload is available.
      setLoading(false)

      // Load scenarios in background to avoid blocking initial results render.
      if (audit?.id) {
        await loadScenariosForAuditId(audit.id)
      }
    } catch (err) {
      if (loadGen !== resultsLoadGenRef.current) return
      console.error("Error fetching audit data:", err)

      // Another API / earlier load already painted results — keep them.
      if (auditDataRef.current) {
        setLoading(false)
        setError(null)
        setDisplayError(null)
        return
      }

      // by-id failed on open — try session endpoint before showing an error.
      if (allowSessionFallback && auditSessionId) {
        console.info("getAuditById failed; falling back to getAuditBySessionId")
        await fetchAuditBySessionId(auditSessionId, 0, loadGen)
        return
      }

      logUiResultsError({
        error: err instanceof Error ? err.message : "Failed to load audit results",
        scan_id: null,
      })
      setError("Failed to load audit results")
      setLoading(false)
    }
  }

  const fetchAuditBySessionId = async (
    sessionId: string,
    retryCount: number = 0,
    loadGen: number = resultsLoadGenRef.current
  ) => {
    const maxRetries = 30 // ~60s while the audit row is committed after long runs (e.g. GTM)

    // If we already have a terminal audit for this session, don't refetch
    if (
      auditDataRef.current &&
      auditDataRef.current.id &&
      isAuditRunFinished(auditDataRef.current.overall_status, auditDataRef.current) &&
      String(auditDataRef.current.audit_session_id ?? "") === sessionId
    ) {
      console.log('Audit already completed and loaded for this session, skipping refetch')
      setLoading(false)
      setError(null)
      setDisplayError(null)
      return
    }

    try {
      // Keep loading state only for the first attempt; retries should not hard-reset UI repeatedly.
      if (retryCount === 0 && !auditDataRef.current) {
        setLoading(true)
        setSessionWaitHint(null)
      }
      const audit = await AuditApiService.getAuditBySessionId(sessionId)
      if (loadGen !== resultsLoadGenRef.current) return

      if (audit && audit.id) {
        setSessionWaitHint(null)
        // Normalize recommendations to ensure it's always an array
        setAuditData({
          ...audit,
          recommendations: Array.isArray(audit.recommendations) ? audit.recommendations : []
        })
        setError(null)
        setDisplayError(null)
        setLoading(false)

        await loadScenariosForAuditId(audit.id)

        // Stop retries for any terminal status (PASS/FAIL/FAILED/CANCELLED/…).
        if (isAuditRunFinished(audit.overall_status, audit)) {
          logUiResultsLoaded({
            project_id: audit.project_id ?? null,
            count: 1,
            status_summary: audit.overall_status ?? null,
            scan_id: audit.audit_session_id ?? sessionId,
            result_id: audit.id ?? null,
          })
          console.log('Audit completed, stopping retries')
          return
        }
      } else if (retryCount < maxRetries) {
        // Audit not ready yet, retry after a short delay
        console.log(`Audit not ready yet, retrying in 2 seconds... (attempt ${retryCount + 1}/${maxRetries})`)
        setSessionWaitHint(
          `Waiting for the audit record… attempt ${retryCount + 1} of ${maxRetries}. This is normal right after a long audit.`
        )
        setTimeout(() => {
          void fetchAuditBySessionId(sessionId, retryCount + 1, loadGen)
        }, 2000)
      } else {
        // Max retries reached
        if (loadGen !== resultsLoadGenRef.current) return
        setSessionWaitHint(null)
        if (!auditDataRef.current) {
          setError("Audit is taking longer than expected. Please refresh the page.")
        }
        setLoading(false)
      }
    } catch (err) {
      if (loadGen !== resultsLoadGenRef.current) return
      const retriable =
        err instanceof ApiError &&
        (err.status === 404 || err.status === 408 || err.status === 0)
      if (retriable && retryCount < maxRetries) {
        console.info(
          `Audit session fetch retriable (${err instanceof ApiError ? err.status : "?"}), retry ${retryCount + 1}/${maxRetries}`
        )
        setSessionWaitHint(
          `Waiting for the audit record… attempt ${retryCount + 1} of ${maxRetries}. This is normal right after a long GTM or multi-page audit.`
        )
        setTimeout(() => {
          void fetchAuditBySessionId(sessionId, retryCount + 1, loadGen)
        }, 2000)
        return
      }
      console.error("Error fetching audit data:", err)

      // Keep existing results if another path already loaded them.
      if (auditDataRef.current) {
        setLoading(false)
        setError(null)
        setDisplayError(null)
        setSessionWaitHint(null)
        return
      }

      setSessionWaitHint(null)
      setError(
        err instanceof ApiError && err.status === 404
          ? "Audit not found. If it just finished, wait a moment and refresh the page."
          : "Failed to load audit results"
      )
      logUiResultsError({
        error:
          err instanceof Error ? err.message : "Failed to load audit results",
        scan_id: sessionId,
      })
      setLoading(false)
    }
  }

  const scenarioIndexById = React.useMemo(() => {
    const map = new Map<number, number>()
    scenarios.forEach((s, i) => {
      if (s.id != null) map.set(s.id, i)
    })
    return map
  }, [scenarios])

  // Helper function to extract source_url from a scenario
  const getSourceUrlForScenario = React.useCallback(
    (scenario: AnalyticsPresenceScenario, displayIndex: number): string => {
      if (!auditData) return "/"
      const sourceIndex =
        scenario.id != null && scenarioIndexById.has(scenario.id)
          ? scenarioIndexById.get(scenario.id)!
          : displayIndex
      return resolveScenarioSourceUrl(auditData, scenario, sourceIndex)
    },
    [auditData, scenarioIndexById]
  )

  const normalizeUrl = normalizeAuditUrl

  // PRD-based scoring function with detailed interpretation
  const getScoreStatus = (score: number) => resolveAuditScoreStatus(score, auditData)


  const navigate = useNavigate()
  const userRole = getStoredUserRole()
  const isAdminUser = isAdminRole(userRole)
  const isViewerUser = isViewerRole(userRole)
  const canDownloadReport = canDownloadAuditReport(userRole)
  // Request-queue UX only when APPROVAL_ENABLED and the user is an editor.
  const isEditorUser = shouldQueueDeployRequests(userRole)

  // Deploy-request state for this project (editor chips + viewer visibility).
  // Admins act directly. When APPROVAL_ENABLED is off, nobody uses the queue.
  const [deployRequests, setDeployRequests] = React.useState<DeployRequest[]>([])
  const [requestNotice, setRequestNotice] = React.useState<"heal" | "rollback" | null>(null)
  const refreshDeployRequests = React.useCallback(async () => {
    const pid = effectiveProjectId ?? projectId
    if (!pid || isAdminUser || !isApprovalEnabled()) return
    if (!isEditorUser && !isViewerUser) return
    try {
      setDeployRequests(await listDeployRequests({ projectId: pid }))
    } catch {
      // Chips are best-effort; the next tick retries.
    }
  }, [effectiveProjectId, projectId, isAdminUser, isEditorUser, isViewerUser])
  useVisibleInterval(refreshDeployRequests, 30_000)

  const requestChipToneClasses: Record<string, string> = {
    pending: "border-amber-200 bg-amber-50 text-amber-800",
    running: "border-indigo-200 bg-indigo-50 text-indigo-700",
    success: "border-emerald-200 bg-emerald-50 text-emerald-800",
    failure: "border-red-200 bg-red-50 text-red-700",
    muted: "border-gray-200 bg-gray-50 text-gray-600",
  }

  // Newest request per audited row (requests carry payload.row_keys).
  const deployRequestByStorageKey = React.useMemo(() => {
    const map: Record<string, DeployRequest> = {}
    for (const request of deployRequests) {
      const payload = (request.payload ?? {}) as { row_keys?: unknown }
      const keys = Array.isArray(payload.row_keys) ? payload.row_keys : []
      for (const rawKey of keys) {
        const key = String(rawKey)
        const existing = map[key]
        if (!existing || (request.created_at ?? "") > (existing.created_at ?? "")) {
          map[key] = request
        }
      }
    }
    return map
  }, [deployRequests])
  // Preserve null/undefined for cancelled audits - don't default to 0
  // If health_score is null/undefined, it means there was no previous score (should show "--" equivalent)
  const overallScore = auditData?.health_score ?? null
  const scoreStatus = getScoreStatus(overallScore ?? 0) // Pass 0 for status calculation if null

  const getArcPath = (startAngle: number, endAngle: number) => {
    const startRad = (startAngle * Math.PI) / 180
    const endRad = (endAngle * Math.PI) / 180
    const radius = 70
    const centerX = 120
    const centerY = 85

    const startX = centerX + radius * Math.cos(startRad - Math.PI)
    const startY = centerY + radius * Math.sin(startRad - Math.PI)
    const endX = centerX + radius * Math.cos(endRad - Math.PI)
    const endY = centerY + radius * Math.sin(endRad - Math.PI)

    const largeArc = endAngle - startAngle > 180 ? 1 : 0

    return `M ${startX} ${startY} A ${radius} ${radius} 0 ${largeArc} 1 ${endX} ${endY}`
  }

  const scoreAngle = overallScore !== null ? (overallScore / 100) * 180 : 0

  const diagnosisTimestamp = React.useMemo(() => {
    const raw = auditData?.created_date || new Date().toISOString()
    return parseBackendUtcDate(raw) ?? new Date()
  }, [auditData?.created_date])

  const diagnosisDateLabel = formatDate(diagnosisTimestamp)
  const diagnosisTimeLabel = formatTime(diagnosisTimestamp)
  const diagnosisDurationLabel = React.useMemo(() => {
    const seconds = resolveAuditElapsedSeconds(auditData)
    return seconds == null ? null : formatAuditElapsedLabel(seconds)
  }, [auditData])

  const AEP_UI_EXCLUDED_SCENARIO_IDS = new Set([
    'aep_websdk_ee_detected',
    'aep_websdk_loaded',
    'aep_tracking_stability',
    'aep_ee_event_fields_valid',
    'aep_scroll_tracking_classified',
  ]);
  const scenariosForDisplay = React.useMemo(() => {
    const t = String(
      (auditData?.technical_details as { audit_type?: string } | undefined)?.audit_type ?? ''
    ).toLowerCase();
    const base =
      t !== 'aep_websdk'
        ? scenarios
        : scenarios.filter(
            (s) => !AEP_UI_EXCLUDED_SCENARIO_IDS.has(String(s.scenario_id ?? '').toLowerCase())
          );

    // De-dupe redundant GA4 GTM warnings so we keep one row per URL.
    // If both are present, keep `ga4_duplicate_events` (more actionable) and hide `ga4_multiple_properties`.
    const dupId = 'ga4_duplicate_events';
    const multiId = 'ga4_multiple_properties';
    const urlsWithDup = new Set<string>();
    base.forEach((s, index) => {
      if (String(s?.scenario_id ?? '').toLowerCase() !== dupId) return;
      const url = normalizeUrl(getSourceUrlForScenario(s, index));
      if (url) urlsWithDup.add(url);
    });

    return base.filter((s, index) => {
      if (String(s?.scenario_id ?? '').toLowerCase() !== multiId) return true;
      const url = normalizeUrl(getSourceUrlForScenario(s, index));
      return !url || !urlsWithDup.has(url);
    });
  }, [scenarios, auditData?.technical_details]);

  // NEW: Build category groups with iterations and groupStatus
  const categoryGroups = React.useMemo(() => {
    const byCategory: Record<string, { iterations: Array<{
      scenario_id?: string;
      scenario_title?: string;
      status: string;
      source_url?: string;
      details?: string;
      ui_details?: string;
      evidence?: string[];
      recommendation?: string;
    }> }> = {};

    (scenariosForDisplay ?? []).forEach((s) => {
      const cat = mapScenarioToCategory(s.scenario_title ?? '', s.scenario_id ?? '');
      if (!byCategory[cat]) byCategory[cat] = { iterations: [] };
      byCategory[cat].iterations.push(scenarioToIterationRow(s, {
        source_url: (s as AnalyticsPresenceScenario).source_url,
      }));
    });

    const statusPriority: Record<string, number> = { ORPHAN: 4, FAIL: 3, WARN: 2, PASS: 1 };

    const groups = Object.entries(byCategory).map(([category, data]) => {
      const statuses = data.iterations.map(i => i.status ?? 'UNKNOWN');
      const worst = statuses.reduce((acc, s) => {
        return (statusPriority[s] ?? 0) > (statusPriority[acc] ?? 0) ? s : acc;
      }, 'PASS');

      const displayTitle = categoryDisplayTitle(category)

      return {
        category,
        iterations: data.iterations,
        groupStatus: worst,
        displayTitle,
      };
    });

    return groups;
  }, [scenariosForDisplay, mapScenarioToCategory]);

  // NEW: Category-level issues for UI, include only categories that are not fully PASS
  const categoryIssues = React.useMemo(() => {
    return categoryGroups
      .filter(g => g.groupStatus !== 'PASS')
      .map(g => ({
        tag: g.category,
        issue: g.displayTitle,
        severity: (() => {
          if (g.groupStatus === 'ORPHAN') return 'High'
          if (g.groupStatus === 'FAIL') return 'High'
          if (g.groupStatus === 'WARN') return 'Medium'
          return 'Low'
        })(),
        page: '',
        status: 'Issue',
        evidence: Array.from(new Set(g.iterations.flatMap(i => i.evidence ?? []))).slice(0, 10),
        recommendation: '',
        scenarioId: g.category,
        iterations: g.iterations,
      }));
  }, [categoryGroups]);

  // Group by URL first, then category
  const isTagScanAudit = React.useMemo(
    () => isTagScanAuditData(auditData),
    [auditData]
  )
  const isDeepScanAudit = React.useMemo(
    () => isDeepScanAuditData(auditData),
    [auditData]
  )
  const canRetryDurableDeepScanPages = React.useMemo(
    () => isDurableOrchestrationMarked(auditData),
    [auditData]
  )
  const isPageScanAudit = React.useMemo(
    () => isPageScanAuditData(auditData),
    [auditData]
  )

  const handleDownloadDeepScanPartial = React.useCallback(() => {
    if (!auditData) return
    try {
      const requestedUrls = Array.isArray(
        (auditData as { technical_details?: { requested_urls?: unknown } })
          ?.technical_details?.requested_urls
      )
        ? (
            (auditData as { technical_details?: { requested_urls?: unknown[] } })
              .technical_details?.requested_urls ?? []
          ).length
        : 0
      const exportData = transformAuditData(
        auditData,
        scenariosForDisplay ?? [],
        categoryIssues,
        getSourceUrlForScenario,
        Math.max(1, requestedUrls),
        (scenariosForDisplay ?? []).length
      )
      const blob = generateCSVReport(exportData)
      const filename = generateFilename(
        String(auditData.url ?? "deep-scan"),
        "csv"
      ).replace(/\.csv$/i, "-partial.csv")
      downloadFile(blob, filename)
    } catch (error) {
      console.error("Deep Scan partial export failed:", error)
      toast({
        title: "Failed to download partial results",
        description: "Please try again.",
        variant: "destructive",
      })
    }
  }, [
    auditData,
    scenariosForDisplay,
    categoryIssues,
    getSourceUrlForScenario,
    toast,
  ])

  const handleRetryDeepScanFailedPages = React.useCallback(async () => {
    const sessionId = String(auditSessionId ?? auditData?.audit_session_id ?? "").trim()
    if (!sessionId || retryingDeepScanPages) return
    setRetryingDeepScanPages(true)
    try {
      const response = await AuditApiService.retryFailedPages(sessionId)
      const count = Number(response.count ?? response.requeued?.length ?? 0)
      if (response.status === "unavailable") {
        toast({
          title: "Retry unavailable",
          description:
            response.message ||
            "Durable Deep Scan orchestration must be enabled to retry failed pages.",
          variant: "destructive",
        })
        return
      }
      toast({
        title: count > 0 ? "Failed pages requeued" : "Nothing to retry",
        description: response.message || (count > 0
          ? `Requeued ${count} page(s).`
          : "No failed pages were available."),
      })
    } catch (error) {
      toast({
        title: "Retry failed",
        description: error instanceof Error ? error.message : "Please try again.",
        variant: "destructive",
      })
    } finally {
      setRetryingDeepScanPages(false)
    }
  }, [auditSessionId, auditData, retryingDeepScanPages, toast])

  const handleDownloadPageScanPartial = React.useCallback(() => {
    if (!auditData) return
    try {
      const requestedUrls = Array.isArray(
        (auditData as { technical_details?: { requested_urls?: unknown[] } })
          ?.technical_details?.requested_urls
      )
        ? (
            (auditData as { technical_details?: { requested_urls?: unknown[] } })
              .technical_details?.requested_urls ?? []
          ).length
        : 0
      const exportData = transformAuditData(
        auditData,
        scenariosForDisplay ?? [],
        categoryIssues,
        getSourceUrlForScenario,
        Math.max(1, requestedUrls),
        (scenariosForDisplay ?? []).length
      )
      const blob = generateCSVReport(exportData)
      const filename = generateFilename(
        String(auditData.url ?? "page-scan"),
        "csv"
      ).replace(/\.csv$/i, "-partial.csv")
      downloadFile(blob, filename)
    } catch (error) {
      console.error("Page Scan partial export failed:", error)
      toast({
        title: "Failed to download partial results",
        description: "Please try again.",
        variant: "destructive",
      })
    }
  }, [
    auditData,
    scenariosForDisplay,
    categoryIssues,
    getSourceUrlForScenario,
    toast,
  ])

  const urlGroups = React.useMemo(() => {
    if (isTagScanAudit && auditData) {
      return buildTagScanUrlGroups(auditData)
    }

    const byUrl: Record<string, AnalyticsPresenceScenario[]> = {};
    const technicalDetails = (auditData as any)?.technical_details ?? {};
    const requestedUrls = Array.isArray(technicalDetails.requested_urls)
      ? technicalDetails.requested_urls
      : [];
    const auditRootUrl = String(auditData?.url ?? "").trim();
    let urlsToSeed: string[]
    if (requestedUrls.length > 0) {
      urlsToSeed = [...requestedUrls]
    } else if (auditRootUrl) {
      urlsToSeed = [auditRootUrl]
    } else {
      urlsToSeed = []
    }
    const normalizedRequestedUrls = urlsToSeed
      .map((rawUrl: string) => normalizeUrl(rawUrl))
      .filter(Boolean);
    const requestedUrlSet = new Set(normalizedRequestedUrls);
    const hasRequestedUrlScope = requestedUrlSet.size > 0;

    // Seed all requested/discovered URLs so UI shows all attempted pages,
    // including URLs that failed and produced no scenario rows.
    urlsToSeed.forEach((rawUrl: string) => {
      const normalized = normalizeUrl(rawUrl);
      if (!byUrl[normalized]) {
        byUrl[normalized] = [];
      }
    });
    
    (scenariosForDisplay ?? []).forEach((s, index) => {
      const rawUrl = getSourceUrlForScenario(s, index)
      let url = normalizeUrl(rawUrl)
      if (hasRequestedUrlScope) {
        const bucket = matchScenarioUrlToRequestedBucket(rawUrl, normalizedRequestedUrls)
        if (bucket) {
          url = bucket
        } else if (!requestedUrlSet.has(url)) {
          return
        }
      }
      if (!byUrl[url]) byUrl[url] = []
      byUrl[url].push(s)
    })

    // Last resort: scenarios loaded but none matched requested URL buckets (normalization drift).
    if (hasRequestedUrlScope && (scenariosForDisplay?.length ?? 0) > 0) {
      const totalAssigned = Object.values(byUrl).reduce((n, list) => n + list.length, 0)
      if (totalAssigned === 0 && normalizedRequestedUrls.length > 0) {
        const fallback = normalizedRequestedUrls[0]
        byUrl[fallback] = [...(scenariosForDisplay ?? [])]
      }
    }

    const statusPriority: Record<string, number> = { ORPHAN: 4, FAIL: 3, WARN: 2, PASS: 1 };

    // Helper: Extract interaction lines from aggregated details text
    const extractInteractionLines = (detailsText: string): string[] => {
      return detailsText
        .split('\n')
        .map(l => l.trim())
        .filter(l => l.startsWith('• Interaction:'));
    };

    // Helper: Process aggregated scenario and add iterations
    const processAggregatedScenario = (
      s: AnalyticsPresenceScenario,
      cat: string,
      urlForScenario: string,
      byCat: Record<string, { iterations: Array<{
        scenario_id?: string;
        scenario_title?: string;
        status: string;
        source_url?: string;
        details?: string;
        ui_details?: string;
        evidence?: string[];
        recommendation?: string;
      }> }>
    ): boolean => {
      const detailsText = (s.details ?? '').toString();
      const lines = extractInteractionLines(detailsText);

      if (lines.length === 0) {
        return false;
      }

      lines.forEach((line, idx) => {
        const text = line.replace(/^•\s*Interaction:\s*/i, '').trim();
        byCat[cat].iterations.push(
          scenarioToIterationRow(s, {
            scenario_id: `${s.scenario_id || cat}_iter_${idx + 1}`,
            source_url: urlForScenario,
            details: text,
            ui_details: text,
          })
        );
      });

      return true;
    };

    // Helper: Calculate worst status from iterations
    const calculateWorstStatus = (iterations: Array<{ status?: string }>): string => {
      const statuses = iterations.map(i => i.status ?? 'UNKNOWN');
      return statuses.reduce((acc, s) =>
        (statusPriority[s] ?? 0) > (statusPriority[acc] ?? 0) ? s : acc
      , 'PASS');
    };

    // Helper: Get display title for category
    const getDisplayTitle = (category: string): string => {
      if (category === 'Interaction Tracking Audit') {
        return 'Interaction tracking not configured properly';
      } else if (category === 'Form & Engagement Tracking Audit') {
        return 'Form and engagement tracking not configured properly';
      } else if (category === 'Internal Search Audit') {
        return 'Internal search tracking not configured properly';
      } else if (category === 'Error Detection') {
        return 'Error page tagging not configured properly';
      } else if (category === 'Tag Firing Behavior') {
        return 'Tag firing behavior issues detected';
      } else if (category === 'Library Validation') {
        return 'Library validation issues detected';
      } else if (category === 'Tag Presence Audit') {
        return 'Tag presence issues detected';
      } else if (category === 'Tracking Stability Audit') {
        return 'Tracking stability issues detected';
      } else {
        return 'Analytics issues detected';
      }
    };

    const groups = Object.entries(byUrl).map(([url, list]) => {
      // Build category groups for a single URL
      const byCat: Record<string, { iterations: Array<{
        scenario_id?: string;
        scenario_title?: string;
      status: string;
        source_url?: string;
        details?: string;
        ui_details?: string;
      evidence?: string[];
      recommendation?: string;
      }> }> = {};

      list.forEach((s) => {
        const cat = mapScenarioToCategory(s.scenario_title ?? '', s.scenario_id ?? '');
        if (!byCat[cat]) byCat[cat] = { iterations: [] };

        const urlForScenario = normalizeUrl(((s as any).source_url || url));
        const isTargetCategory = cat === 'Interaction Tracking Audit' || cat === 'Form & Engagement Tracking Audit';
        const detailsText = (s.details ?? '').toString();
        const looksAggregated = detailsText.includes('Aggregated ') && detailsText.includes('• Interaction:');

        if (isTargetCategory && looksAggregated) {
          // Expand aggregated block: each "• Interaction:" becomes one iteration row
          const processed = processAggregatedScenario(s, cat, urlForScenario, byCat);
          if (processed) {
            return; // done handling this aggregated scenario
          }
        }

        // Default: push scenario as-is
        byCat[cat].iterations.push(
          scenarioToIterationRow(s, {
            source_url: urlForScenario,
          })
        );
      });

      const categories = Object.entries(byCat).map(([category, data]) => {
        const worst = calculateWorstStatus(data.iterations);
        const displayTitle = getDisplayTitle(category);

        return {
          category, 
          displayTitle,
          groupStatus: worst,
          iterations: data.iterations,
        };
      });

      // Only show categories that are not fully PASS for the URL box
      const failingCategories = categories.filter(c => c.groupStatus !== 'PASS');

      return {
        url,
        categories: failingCategories,
        allCategories: categories,
      };
    });

    // Append failed URLs so all attempted URLs appear in Issue List
    const failedUrlDetails = (auditData as any)?.technical_details?.failed_url_details as Array<{ url: string; error?: string }> | undefined;
    if (failedUrlDetails && Array.isArray(failedUrlDetails)) {
      failedUrlDetails.forEach((failed: { url: string; error?: string }) => {
        const failedUrl = normalizeUrl(failed?.url?.trim() || '');
        if (hasRequestedUrlScope && !requestedUrlSet.has(failedUrl)) return;
        if (failedUrl && !groups.some((g) => normalizeUrl(g.url) === failedUrl)) {
          groups.push({
            url: failedUrl,
            categories: [
              {
                category: 'Analysis',
                displayTitle: 'Analysis failed',
                groupStatus: 'FAIL',
                iterations: [
                  {
                    scenario_id: 'analysis_failed',
                    scenario_title: 'Analysis failed',
                    status: 'FAIL',
                    source_url: failedUrl,
                    details: failed.error ?? 'Page could not be analyzed',
                    recommendation: 'Check network connectivity and URL accessibility',
                  },
                ],
              },
            ],
            allCategories: [],
          });
        }
      });
    }

    if (!hasRequestedUrlScope) return groups;

    const explicitlyRequested = new Set(
      requestedUrls.map((rawUrl: string) => normalizeUrl(rawUrl)).filter(Boolean)
    );

    const scoped = groups.filter((group) => {
      const normalizedGroupUrl = normalizeUrl(group.url);
      if (explicitlyRequested.has(normalizedGroupUrl)) return true;
      const iterationCount = (group.allCategories ?? []).reduce(
        (count, cat) => count + (cat.iterations?.length ?? 0),
        0
      );
      return iterationCount > 0;
    });

    // During a live run, surface completed pages first so partial results are obvious.
    const auditStillRunning = !isAuditRunFinished(auditData?.overall_status, auditData)
    if (!auditStillRunning) return scoped

    return [...scoped].sort((a, b) => {
      const aDone = (a.allCategories ?? []).reduce(
        (count, cat) => count + (cat.iterations?.length ?? 0),
        0
      )
      const bDone = (b.allCategories ?? []).reduce(
        (count, cat) => count + (cat.iterations?.length ?? 0),
        0
      )
      if (aDone > 0 && bDone === 0) return -1
      if (aDone === 0 && bDone > 0) return 1
      return 0
    })
  }, [scenariosForDisplay, auditData, mapScenarioToCategory, isTagScanAudit]);

  const buildRowsForUrlGroup = React.useCallback(
    (ug: { url?: string; allCategories?: unknown[] }, filter: JohariFilter) => {
      if (isTagScanAudit) {
        return buildTagScanTableRows(ug, filter)
      }
      return buildUrlGroupTableRows(ug, filter, goalMetrics, resolvedAuditType)
    },
    [isTagScanAudit, goalMetrics, resolvedAuditType]
  )

  const applyRowsForAudit = React.useCallback(
    (rows: ReturnType<typeof buildUrlGroupTableRows>) => {
      if (isTagScanAudit) {
        return rows
      }
      return applyAuditRowVisibility(rows, {
        showInfrastructureIssues,
        interactionScope: activeInteractionScope,
      })
    },
    [isTagScanAudit, showInfrastructureIssues, activeInteractionScope]
  )

  const tagScanDraftBlueprint = React.useMemo(
    () => (isTagScanAudit ? readTagScanDraftBlueprint(auditData) : null),
    [auditData, isTagScanAudit]
  )

  const tagScanDraftMetricCount = React.useMemo(
    () => (isTagScanAudit ? readTagScanDraftMetricCount(auditData) : 0),
    [auditData, isTagScanAudit]
  )

  const handleSaveTagScanDraftBlueprint = React.useCallback(async () => {
    if (!effectiveProjectId || !tagScanDraftBlueprint) return
    setSavingTagScanDraft(true)
    setTagScanDraftMessage(null)
    try {
      const result = await ProjectsApi.saveTagScanDraftBlueprint(effectiveProjectId, {
        auditId: auditData?.id ?? auditId ?? null,
        draftBlueprint: tagScanDraftBlueprint as Record<string, unknown>,
        replaceExisting: true,
      })
      const metrics = Number(result?.metrics_count ?? tagScanDraftMetricCount ?? 0)
      setTagScanDraftMessage(
        `Draft blueprint saved (${metrics} metric${metrics === 1 ? "" : "s"}). Re-run Tag Scan to classify mapped vs missing.`
      )
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Failed to save Tag Scan draft blueprint"
      setTagScanDraftMessage(message)
    } finally {
      setSavingTagScanDraft(false)
    }
  }, [
    effectiveProjectId,
    tagScanDraftBlueprint,
    auditData?.id,
    auditId,
    tagScanDraftMetricCount,
  ])

  /** Stable fingerprint so we expand all rows when audit/issue URLs change, not on unrelated re-renders */
  const urlGroupsExpandKey = React.useMemo(
    () => urlGroups.map((g) => String(g.url ?? "").trim()).filter(Boolean).join("|"),
    [urlGroups],
  );

  const setCategorySelectionAcrossAudit = React.useCallback(
    (categoryToToggle: string, checked: boolean) => {
      setSelectedIssuesByUrl((prev) => {
        const next: Record<string, Record<string, SelectedIssueRow>> = { ...prev }

        urlGroups.forEach((ug: any) => {
          const url = String(ug?.url ?? "")
          if (!url) return

          const perUrl = { ...(next[url] ?? {}) }
          ;(ug.allCategories ?? []).forEach((cat: any) => {
            if (String(cat?.category ?? "") !== categoryToToggle) return
            ;(cat.iterations ?? []).forEach((it: any, idx: number) => {
              const status = String(it?.status ?? "").toUpperCase()
              if (status !== "FAIL" && status !== "WARN") return
              const key = buildIssueRowKey(
                categoryToToggle,
                it.scenario_id,
                it.scenario_title,
                idx
              )
              if (!checked) {
                delete perUrl[key]
              } else {
                const elementMetadata =
                  it.element_metadata && typeof it.element_metadata === "object"
                    ? (it.element_metadata as Record<string, unknown>)
                    : undefined
                const gapDetails = readGapDetails({
                  gap_details: it.gap_details as unknown[] | undefined,
                  element_metadata: elementMetadata,
                })
                const observedContract =
                  it.observed_contract && typeof it.observed_contract === "object"
                    ? (it.observed_contract as Record<string, unknown>)
                    : (elementMetadata?.observed_contract as Record<string, unknown> | undefined)
                perUrl[key] = {
                  key,
                  category: categoryToToggle,
                  scenario_id: it.scenario_id,
                  scenario_title: it.scenario_title,
                  source_url: url,
                  details: getMistrackedDetailDisplay(
                    it.scenario_id,
                    it.ui_details,
                    it.details,
                    it.recommendation,
                    it.status,
                    undefined,
                    undefined,
                    undefined,
                    undefined,
                    undefined,
                    resolvedAuditType || deployPlatform
                  ),
                  raw_details: String(it.details ?? ""),
                  status: it.status,
                  evidence: Array.isArray(it.evidence) ? it.evidence : [],
                  recommendation: String(it.recommendation ?? ""),
                  expected_contract:
                    (it.expected_contract as Record<string, unknown> | undefined) ??
                    (elementMetadata?.expected_contract as Record<string, unknown> | undefined) ??
                    null,
                  observed_contract: observedContract ?? null,
                  interaction_filter_key:
                    (it.interaction_filter_key as string | undefined) ??
                    (it.interactionFilterKey as string | undefined) ??
                    null,
                  gap_code: (it.gap_code as string | undefined) ?? null,
                  prescriptive_mode: Boolean(it.prescriptive_mode),
                  // Phase 3: keep the element's address on the selected row (it was computed
                  // above but never stored — heals arrived address-less).
                  element_metadata: elementMetadata,
                }
              }
            })
          })

          next[url] = perUrl
        })

        return next
      })
    },
    [urlGroups]
  )

  // Expand URL boxes
  const [expandedUrls, setExpandedUrls] = useState<Set<string>>(new Set());

  // Default: expand every URL section when the issue list loads or the URL set changes
  useEffect(() => {
    if (urlGroups.length === 0) {
      setExpandedUrls(new Set());
      return;
    }
    setExpandedUrls(new Set(urlGroups.map((g) => String(g.url ?? "").trim()).filter(Boolean)));
  }, [urlGroupsExpandKey, urlGroups]);

  const toggleUrl = (url: string) => {
    setExpandedUrls(prev => {
      const next = new Set(prev);
      if (next.has(url)) {
        next.delete(url);
      } else {
        next.add(url);
      }
      return next;
    });
    // Reset scenario pagination for this URL when toggling open
    setScenarioPageByUrl((prev) => ({ ...prev, [url]: 1 }))
  };

  // Toggle all URL groups (expand/collapse)
  const toggleAllUrls = () => {
    // Check if all URLs are expanded
    const allUrls = urlGroups.map((g) => g.url);
    const allExpanded = allUrls.length > 0 && allUrls.every((url) => expandedUrls.has(url));
    
    if (allExpanded) {
      // Collapse all
      setExpandedUrls(new Set());
    } else {
      // Expand all URLs
      const allUrlsSet = new Set<string>(allUrls);
      setExpandedUrls(allUrlsSet);
    }
  };

  // Check if all URLs are expanded
  const areAllExpanded = React.useMemo(() => {
    const allUrls = urlGroups.map((g) => g.url);
    return allUrls.length > 0 && allUrls.every((url) => expandedUrls.has(url));
  }, [urlGroups, expandedUrls]);

  const healableIssueEntries = React.useMemo(
    () =>
      isTagScanAudit
        ? []
        : collectHealableIssueEntries(
        urlGroups,
        johariFilter,
        rowFilters,
        healRecords,
        goalMetrics,
        resolvedAuditType,
        showInfrastructureIssues,
        activeInteractionScope,
        deployPlatform
      ),
    [urlGroups, johariFilter, rowFilters, healRecords, goalMetrics, resolvedAuditType, showInfrastructureIssues, activeInteractionScope, isTagScanAudit, deployPlatform]
  )

  const selectableForAutoHealEntries = React.useMemo(
    () =>
      healableIssueEntries.filter(
        (entry) =>
          !isRowReadyForRollback(
            healRecords,
            entry.url,
            entry.key,
            deployPlatform
          )
      ),
    [healableIssueEntries, healRecords, deployPlatform]
  )

  const rollbackReadyEntries = React.useMemo(
    () =>
      healableIssueEntries.filter((entry) =>
        isRowReadyForRollback(
          healRecords,
          entry.url,
          entry.key,
          deployPlatform
        )
      ),
    [healableIssueEntries, healRecords, deployPlatform]
  )

  const allHealableIssueEntries = React.useMemo(
    () =>
      isTagScanAudit
        ? []
        : collectHealableIssueEntries(
        urlGroups,
        "all",
        defaultAuditResultsRowFilters(),
        healRecords,
        goalMetrics,
        resolvedAuditType,
        showInfrastructureIssues,
        activeInteractionScope,
        deployPlatform
      ),
    [urlGroups, healRecords, goalMetrics, resolvedAuditType, showInfrastructureIssues, activeInteractionScope, isTagScanAudit, deployPlatform]
  )

  const allHealableRowsSelected = React.useMemo(() => {
    if (selectableForAutoHealEntries.length === 0) return false
    for (const e of selectableForAutoHealEntries) {
      if (!selectedIssuesByUrl[e.url]?.[e.key]) return false
    }
    return true
  }, [selectableForAutoHealEntries, selectedIssuesByUrl])

  const allRollbackRowsSelected = React.useMemo(() => {
    if (rollbackReadyEntries.length === 0) return false
    for (const e of rollbackReadyEntries) {
      if (!selectedIssuesByUrl[e.url]?.[e.key]) return false
    }
    return true
  }, [rollbackReadyEntries, selectedIssuesByUrl])

  const selectedHealCount = React.useMemo(() => {
    let count = 0
    Object.entries(selectedIssuesByUrl).forEach(([url, rows]) => {
      Object.keys(rows ?? {}).forEach((key) => {
        if (
          !isRowReadyForRollback(healRecords, url, key, deployPlatform)
        ) {
          count += 1
        }
      })
    })
    return count
  }, [selectedIssuesByUrl, healRecords, deployPlatform])

  const selectedRollbackCount = React.useMemo(() => {
    let count = 0
    Object.entries(selectedIssuesByUrl).forEach(([url, rows]) => {
      Object.keys(rows ?? {}).forEach((key) => {
        if (isRowReadyForRollback(healRecords, url, key, deployPlatform)) {
          count += 1
        }
      })
    })
    return count
  }, [selectedIssuesByUrl, healRecords, deployPlatform])

  const showRunActionsButton =
    selectedHealCount >= 1 && !allHealableRowsSelected

  const showRollBackActionsButton =
    selectedRollbackCount > 1 && !allRollbackRowsSelected

  const selectAllHealableIssues = React.useCallback(() => {
    setSelectedIssuesByUrl((prev) => {
      const next: Record<string, Record<string, SelectedIssueRow>> = { ...prev }
      healableIssueEntries.forEach(({ url, key }) => {
        const perUrl = { ...(next[url] ?? {}) }
        delete perUrl[key]
        next[url] = perUrl
      })
      selectableForAutoHealEntries.forEach(({ url, key, row }) => {
        const perUrl = { ...(next[url] ?? {}) }
        perUrl[key] = row
        next[url] = perUrl
      })
      return next
    })
  }, [healableIssueEntries, selectableForAutoHealEntries])

  const clearAllHealableSelections = React.useCallback(() => {
    setSelectedIssuesByUrl((prev) => {
      const next: Record<string, Record<string, SelectedIssueRow>> = { ...prev }
      healableIssueEntries.forEach(({ url, key }) => {
        const perUrl = { ...(next[url] ?? {}) }
        delete perUrl[key]
        next[url] = perUrl
      })
      return next
    })
  }, [healableIssueEntries])

  const selectAllRollbackReadyIssues = React.useCallback(() => {
    setSelectedIssuesByUrl((prev) => {
      const next: Record<string, Record<string, SelectedIssueRow>> = { ...prev }
      healableIssueEntries.forEach(({ url, key }) => {
        const perUrl = { ...(next[url] ?? {}) }
        delete perUrl[key]
        next[url] = perUrl
      })
      rollbackReadyEntries.forEach(({ url, key, row }) => {
        const perUrl = { ...(next[url] ?? {}) }
        perUrl[key] = row
        next[url] = perUrl
      })
      return next
    })
  }, [healableIssueEntries, rollbackReadyEntries])

  const clearAllRollbackSelections = React.useCallback(() => {
    setSelectedIssuesByUrl((prev) => {
      const next: Record<string, Record<string, SelectedIssueRow>> = { ...prev }
      rollbackReadyEntries.forEach(({ url, key }) => {
        const perUrl = { ...(next[url] ?? {}) }
        delete perUrl[key]
        next[url] = perUrl
      })
      return next
    })
  }, [rollbackReadyEntries])

  const getSelectedRollbackStorageKeys = React.useCallback(() => {
    const keys: string[] = []
    Object.entries(selectedIssuesByUrl).forEach(([url, rows]) => {
      Object.keys(rows ?? {}).forEach((key) => {
        if (isRowReadyForRollback(healRecords, url, key, deployPlatform)) {
          keys.push(healRecordStorageKey(url, key))
        }
      })
    })
    return keys
  }, [selectedIssuesByUrl, healRecords, deployPlatform])

  const buildAuditReturnUrl = React.useCallback(() => {
    if (typeof window === "undefined") return "/audit"
    const url = new URL(window.location.href)
    if (effectiveProjectId && !url.searchParams.get("projectId")) {
      url.searchParams.set("projectId", String(effectiveProjectId))
    }
    return `${url.pathname}${url.search}${url.hash}`
  }, [effectiveProjectId])

  const handleConnectDeploy = React.useCallback(() => {
    // Platform credentials live in Configuration → App Integrations (single source of truth).
    navigate("/configuration/integrations")
  }, [navigate])

  const openConnectForHeal = React.useCallback(() => {
    if (!effectiveProjectId) {
      setHealFlowError(
        "Link this audit to a project before using Auto Heal. Open the audit from a project or add ?projectId= to the URL."
      )
      return
    }
    // Already connected via App Integrations — no project-level login needed.
    if (deployConfigured) {
      setHealFlowError(null)
      return
    }
    setHealFlowError(
      `${deployPlatformLabel(deployPlatform)} is not connected. Open Configuration → App Integrations to connect it, then retry Auto Heal.`
    )
    handleConnectDeploy()
  }, [deployConfigured, deployPlatform, effectiveProjectId, handleConnectDeploy])

  const openHealConfirmInternal = React.useCallback(
    (
      url: string,
      categories: string[],
      rowsForTypes: Array<{
        category?: string
        scenario_id?: string
        scenario_title?: string
        interaction_type?: string
        details?: string
        status?: string
        evidence?: string[]
        recommendation?: string
        interaction_filter_key?: string | null
        interactionFilterKey?: string | null
        element_metadata?: Record<string, unknown> | null
        expected_contract?: Record<string, unknown> | null
        observed_contract?: Record<string, unknown> | null
        prescriptive_mode?: boolean
        gap_code?: string | null
        source_url?: string
      }>,
      options?: {
        deployAllGoals?: boolean
        rowKeys?: string[]
        defineGoalsContractConfirmed?: boolean
        validationInputs?: {
          goalMetrics: GoalMetricSpec[]
          goalsLoaded: boolean
          goalsConfigured: boolean
          goalsAutoSelectable: boolean
          healScopeSelectedCount?: number
          healScopeEligibleTotal?: number
        }
      },
      validation?: AdobeHealValidationResult | null
    ) => {
      const scenarioIds = Array.from(
        new Set(
          rowsForTypes
            .map((r) => String(r.scenario_id ?? "").trim())
            .filter(Boolean)
        )
      )
      const issueTypes = collectIssueTypesFromHealContext([], scenarioIds)
      const rowKeys =
        options?.rowKeys && options.rowKeys.length > 0
          ? options.rowKeys
          : rowsForTypes.map((r, idx) =>
              healRecordStorageKey(
                url,
                buildIssueRowKey(
                  String(r.category ?? ""),
                  r.scenario_id,
                  r.scenario_title,
                  idx
                )
              )
            )
      const beforeSnapshots = buildBeforeSnapshotsFromHealRows({
        healUrl: url,
        rowKeys,
        rows: rowsForTypes,
      })
      const snippets = rowsForTypes
        .map((r) =>
          enrichAuditRow(
            {
              scenario_id: r.scenario_id,
              scenario_title: r.scenario_title,
              category: r.category,
              status: r.status,
              details: r.details,
              evidence: r.evidence,
              recommendation: r.recommendation,
              source_url: url,
              interaction_filter_key:
                r.interaction_filter_key ?? r.interactionFilterKey ?? undefined,
              element_metadata: r.element_metadata ?? undefined,
              expected_contract: r.expected_contract ?? undefined,
              observed_contract: r.observed_contract ?? undefined,
              prescriptive_mode: r.prescriptive_mode,
              gap_code: r.gap_code,
            },
            url,
            goalMetrics,
            resolvedAuditType,
            ""
          ).technicalFix
        )
        .filter((s, i, arr) => s && arr.indexOf(s) === i)
      setHealTechnicalFixSnippets(snippets)
      setShowHealTechnicalFix(false)
      setAdobeHealValidation(validation ?? null)
      setPendingHeal({
        url,
        categories,
        issueTypes,
        rows: rowsForTypes.map((row) => ({
          ...row,
          source_url:
            row.source_url ?? (url !== "__all__" ? url : undefined),
        })),
        rowKeys,
        scenarioIds,
        beforeSnapshots,
        deployAllGoals: options?.deployAllGoals === true,
        defineGoalsContractConfirmed: options?.defineGoalsContractConfirmed === true,
        validationInputs: options?.validationInputs,
      })
      setHealConfirmOpen(true)
      setHealFlowError(null)
    },
    [goalMetrics, resolvedAuditType]
  )

  const openHealConfirm = React.useCallback(
    async (
      url: string,
      categories: string[],
      rowsForTypes: Array<{
        category?: string
        scenario_id?: string
        scenario_title?: string
        interaction_type?: string
        details?: string
        status?: string
        evidence?: string[]
        recommendation?: string
        interaction_filter_key?: string | null
        interactionFilterKey?: string | null
        element_metadata?: Record<string, unknown> | null
        expected_contract?: Record<string, unknown> | null
        observed_contract?: Record<string, unknown> | null
        prescriptive_mode?: boolean
        gap_code?: string | null
        source_url?: string
      }>,
      options?: {
        deployAllGoals?: boolean
        rowKeys?: string[]
        defineGoalsContractConfirmed?: boolean
      }
    ) => {
      if (rowsForTypes.length === 0) {
        setHealFlowError("Select at least one issue to auto heal.")
        return
      }
      const validationRows = rowsForTypes.map((row) => ({
        ...row,
        details: String((row as { raw_details?: string }).raw_details ?? row.details ?? ""),
      }))
      if (!effectiveProjectId) {
        setHealFlowError(
          "Link this audit to a project before using Auto Heal. Open the audit from a project or add ?projectId= to the URL."
        )
        return
      }

      setHealFlowPreparing(true)
      setHealFlowError(null)
      try {
        await ensureHealInteractionMappingsLoaded()
        const scenarioIds = Array.from(
          new Set(
            rowsForTypes
              .map((r) => String(r.scenario_id ?? "").trim())
              .filter(Boolean)
          )
        )
        const issueTypes = collectIssueTypesFromHealContext([], scenarioIds)
        let goalsAutoSelectable = definedSignals.goalsAutoSelectable
        let validationGoalMetrics = goalMetrics
        const goalsConfigured = goalMetrics.length > 0
        const healGoalsPlatform: "adobe_launch" | "gtm" =
          deployPlatform === "gtm" ? "gtm" : "adobe_launch"
        if (effectiveProjectId) {
          const resolvedGoals = await resolveGoalMetricsForHealValidation({
            projectId: effectiveProjectId,
            savedMetrics: goalMetrics,
            rows: validationRows,
            scenarioIds,
            deployAllGoals: options?.deployAllGoals === true,
            platform: healGoalsPlatform,
          })
          validationGoalMetrics = resolvedGoals.metrics
          setHealGoalsSource({
            fromBlueprint: resolvedGoals.supplementedFromBlueprint,
            fromIndustry: resolvedGoals.supplementedFromIndustry,
          })
          goalsAutoSelectable =
            resolvedGoals.mergedAutoSelectable ||
            goalsAutoSelectableFromMergedMetrics(
              validationGoalMetrics,
              validationRows,
              scenarioIds
            )
        }
        if (
          definedSignals.loaded &&
          !goalsConfigured &&
          effectiveProjectId &&
          !goalsAutoSelectable
        ) {
          goalsAutoSelectable = await canAutoSelectGoalsForHeal({
            projectId: effectiveProjectId,
            auditCategories: categories,
            scenarioIds,
            rows: validationRows,
            deployAllGoals: options?.deployAllGoals === true,
            platform: healGoalsPlatform,
          })
        }
        const validation = validateAdobeHealPrerequisites({
          healUrl: url,
          rows: validationRows,
          scenarioIds,
          urlGroups,
          goalMetrics: validationGoalMetrics,
          goalsLoaded: definedSignals.loaded,
          goalsConfigured,
          goalsAutoSelectable,
          healScopeSelectedCount: rowsForTypes.length,
          healScopeEligibleTotal: selectableForAutoHealEntries.length,
          deployPlatform,
        })
        setAdobeHealValidation(validation)
        logAdobeHealValidationToBackend({
          projectId: effectiveProjectId,
          originalAuditId: auditData?.id,
          auditSessionId: auditSessionId ?? auditData?.audit_session_id,
          healUrl: url,
          scenarioIds,
          goalsLoaded: definedSignals.loaded,
          goalsConfigured,
          goalsAutoSelectable,
          validation,
        }).catch(() => {})
        if (validation.hasBlockers && !isAutoHealDeployPlatform(deployPlatform)) {
          const rowKeys =
            options?.rowKeys && options.rowKeys.length > 0
              ? options.rowKeys
              : rowsForTypes.map((r, idx) =>
                  healRecordStorageKey(
                    url,
                    buildIssueRowKey(
                      String(r.category ?? ""),
                      r.scenario_id,
                      r.scenario_title,
                      idx
                    )
                  )
                )
          const isBulkHeal = options?.deployAllGoals === true
          if (isBulkHeal) {
            logAdobeHealValidationToBackend({
              projectId: effectiveProjectId,
              originalAuditId: auditData?.id,
              auditSessionId: auditSessionId ?? auditData?.audit_session_id,
              healUrl: url,
              scenarioIds,
              goalsLoaded: definedSignals.loaded,
              goalsConfigured,
              goalsAutoSelectable,
              validation,
            }).catch(() => {})
            openHealConfirmInternal(url, categories, rowsForTypes, options, validation)
            return
          }
          setPendingHeal({
            url,
            categories,
            issueTypes,
            rows: rowsForTypes,
            rowKeys,
            scenarioIds,
            beforeSnapshots: buildBeforeSnapshotsFromHealRows({
              healUrl: url,
              rowKeys,
              rows: rowsForTypes,
            }),
            deployAllGoals: options?.deployAllGoals === true,
            validationInputs: {
              goalMetrics: validationGoalMetrics,
              goalsLoaded: definedSignals.loaded,
              goalsConfigured,
              goalsAutoSelectable,
              healScopeSelectedCount: rowsForTypes.length,
              healScopeEligibleTotal: selectableForAutoHealEntries.length,
            },
          })
          setAdobeHealBlockersOpen(true)
          return
        }

        openHealConfirmInternal(
          url,
          categories,
          rowsForTypes,
          {
            ...options,
            defineGoalsContractConfirmed: isAutoHealDeployPlatform(deployPlatform)
              ? true
              : options?.defineGoalsContractConfirmed,
            validationInputs: {
              goalMetrics: validationGoalMetrics,
              goalsLoaded: definedSignals.loaded,
              goalsConfigured,
              goalsAutoSelectable,
              healScopeSelectedCount: rowsForTypes.length,
              healScopeEligibleTotal: selectableForAutoHealEntries.length,
            },
          },
          validation
        )
      } catch (err) {
        setHealFlowError(
          err instanceof Error ? err.message : "Could not prepare Auto Heal. Try again."
        )
      } finally {
        setHealFlowPreparing(false)
      }
    },
    [
      auditData?.audit_session_id,
      auditData?.id,
      auditSessionId,
      deployPlatform,
      definedSignals.loaded,
      definedSignals.goalsConfigured,
      definedSignals.goalsAutoSelectable,
      effectiveProjectId,
      goalMetrics,
      openHealConfirmInternal,
      selectableForAutoHealEntries.length,
      urlGroups,
    ]
  )

  const handleAdobeHealBlockersProceed = React.useCallback(
    (defineGoalsContractConfirmed: boolean) => {
      if (!pendingHeal) return
      adobeHealBlockersProceedingRef.current = true
      setAdobeHealBlockersOpen(false)

      let validation = adobeHealValidation
      if (defineGoalsContractConfirmed && pendingHeal.validationInputs) {
        validation = validateAdobeHealPrerequisites({
          healUrl: pendingHeal.url,
          rows: (pendingHeal.rows ?? []) as AdobeHealValidationRow[],
          scenarioIds: pendingHeal.scenarioIds,
          urlGroups,
          goalMetrics: pendingHeal.validationInputs.goalMetrics,
          goalsLoaded: pendingHeal.validationInputs.goalsLoaded,
          goalsConfigured: pendingHeal.validationInputs.goalsConfigured,
          goalsAutoSelectable: pendingHeal.validationInputs.goalsAutoSelectable,
          defineGoalsContractConfirmed: true,
          healScopeSelectedCount:
            pendingHeal.validationInputs.healScopeSelectedCount,
          healScopeEligibleTotal:
            pendingHeal.validationInputs.healScopeEligibleTotal,
          deployPlatform,
        })
        setAdobeHealValidation(validation)
      }

      openHealConfirmInternal(
        pendingHeal.url,
        pendingHeal.categories,
        pendingHeal.rows ?? [],
        {
          deployAllGoals: pendingHeal.deployAllGoals,
          rowKeys: pendingHeal.rowKeys,
          defineGoalsContractConfirmed,
          validationInputs: pendingHeal.validationInputs,
        },
        validation
      )
      adobeHealBlockersProceedingRef.current = false
    },
    [adobeHealValidation, deployPlatform, openHealConfirmInternal, pendingHeal, urlGroups]
  )

  const handleToolbarHealNow = React.useCallback(() => {
    const rows = Object.values(selectedIssuesByUrl).flatMap((m) => Object.values(m ?? {}))
    if (rows.length === 0) {
      setHealFlowError("Select at least one issue to auto heal.")
      return
    }
    if (!effectiveProjectId) {
      setHealFlowError(
        "Link this audit to a project before using Auto Heal. Open the audit from a project or add ?projectId= to the URL."
      )
      return
    }
    const categoriesToHeal = Array.from(new Set(rows.map((r) => r.category).filter(Boolean)))
    const urlsWithSelection = Object.entries(selectedIssuesByUrl)
      .filter(([, m]) => Object.keys(m ?? {}).length > 0)
      .map(([u]) => u)
    const healUrl = urlsWithSelection.length > 1 ? "__all__" : urlsWithSelection[0] ?? "__all__"
    const rowKeys = Object.entries(selectedIssuesByUrl).flatMap(([u, m]) =>
      Object.keys(m ?? {}).map((key) => `${u}::${key}`)
    )
    openHealConfirm(healUrl, categoriesToHeal, rows, {
      deployAllGoals: true,
      rowKeys,
    }).catch(() => {})
  }, [selectedIssuesByUrl, effectiveProjectId, openHealConfirm])

  const handleRunActions = React.useCallback(() => {
    const rows = Object.values(selectedIssuesByUrl).flatMap((m) => Object.values(m ?? {}))
    if (rows.length === 0) {
      setHealFlowError("Select at least one issue to auto heal.")
      return
    }
    if (!effectiveProjectId) {
      setHealFlowError(
        "Link this audit to a project before using Auto Heal. Open the audit from a project or add ?projectId= to the URL."
      )
      return
    }
    const categoriesToHeal = Array.from(new Set(rows.map((r) => r.category).filter(Boolean)))
    const urlsWithSelection = Object.entries(selectedIssuesByUrl)
      .filter(([, m]) => Object.keys(m ?? {}).length > 0)
      .map(([u]) => u)
    const healUrl = urlsWithSelection.length > 1 ? "__all__" : urlsWithSelection[0] ?? "__all__"
    const rowKeys = Object.entries(selectedIssuesByUrl).flatMap(([u, m]) =>
      Object.keys(m ?? {}).map((key) => `${u}::${key}`)
    )
    openHealConfirm(healUrl, categoriesToHeal, rows, {
      deployAllGoals: false,
      rowKeys,
    }).catch(() => {})
  }, [selectedIssuesByUrl, effectiveProjectId, openHealConfirm])

  const handleAutoHealProceed = React.useCallback(async () => {
    const healProjectId = effectiveProjectId ?? projectId
    if (!healProjectId || healDeploying) return
    if (!pendingHeal?.categories?.length) {
      setHealDeployError(
        "This heal selection has no audit categories. Refresh the audit results and try again."
      )
      return
    }
    setHealDeploying(true)
    setHealDeployError(null)
    try {
      if (!isDirectDeployAllowed()) {
        // Editor: file a request — nothing deploys (and no goals are saved)
        // until an admin approves and runs it.
        await submitAuditAutoHealRequest(
          healProjectId,
          pendingHeal.categories,
          pendingHeal.deployAllGoals ? [] : pendingHeal.issueTypes ?? [],
          deployPlatform,
          {
            deployAllGoals: pendingHeal.deployAllGoals === true,
            rowKeys: pendingHeal.rowKeys,
            scenarioIds: pendingHeal.scenarioIds ?? [],
            rows: pendingHeal.rows ?? [],
            healUrl: pendingHeal.url !== "__all__" ? pendingHeal.url : undefined,
            publishEnvironment: healPublishEnvironment,
            originalAuditId: auditData?.id,
            auditSessionId: auditSessionId ?? auditData?.audit_session_id,
            defineGoalsContractConfirmed: resolveAdobeDefineGoalsContractConfirmed({
              deployPlatform,
              goalsConfigured: definedSignals.goalsConfigured,
              pendingHealConfirmed: pendingHeal.defineGoalsContractConfirmed,
              validation: adobeHealValidation,
            }),
          }
        )
        setHealConfirmOpen(false)
        setPendingHeal(null)
        setHealTechnicalFixSnippets([])
        setShowHealTechnicalFix(false)
        setRequestNotice("heal")
        refreshDeployRequests().catch(() => {})
        return
      }
      // Credentials come from the project's saved Configuration connection
      // (hydrated server-side). GTM uses its stored refresh token.
      const healSnapshot = {
        ...pendingHeal,
        beforeSnapshots:
          pendingHeal.beforeSnapshots ||
          buildBeforeSnapshotsFromHealRows({
            healUrl: pendingHeal.url,
            rowKeys: pendingHeal.rowKeys,
            rows:
              pendingHeal.rows ||
              pendingHeal.rowKeys.map(() => ({
                scenario_id: pendingHeal.scenarioIds?.[0],
                status: "FAIL",
              })),
          }),
      }
      const result = await runAuditAutoHealDeploy(
        healProjectId,
        pendingHeal.categories,
        pendingHeal.deployAllGoals ? [] : pendingHeal.issueTypes ?? [],
        deployPlatform,
        {
          deployAllGoals: pendingHeal.deployAllGoals === true,
          rowKeys: pendingHeal.rowKeys,
          scenarioIds: pendingHeal.scenarioIds ?? [],
          rows: pendingHeal.rows ?? [],
          healUrl: pendingHeal.url !== "__all__" ? pendingHeal.url : undefined,
          publishEnvironment: healPublishEnvironment,
          originalAuditId: auditData?.id,
          auditSessionId: auditSessionId ?? auditData?.audit_session_id,
          defineGoalsContractConfirmed: resolveAdobeDefineGoalsContractConfirmed({
            deployPlatform,
            goalsConfigured: definedSignals.goalsConfigured,
            pendingHealConfirmed: pendingHeal.defineGoalsContractConfirmed,
            validation: adobeHealValidation,
          }),
        }
      )
      lastHealDeployRef.current = { batch: healSnapshot, result }
      try {
        const detailsRes = await ProjectsApi.getProjectCompleteDetails(healProjectId)
        setGoalMetrics(extractGoalMetricsFromProject(detailsRes))
        setDefinedSignals((prev) => ({
          ...prev,
          loaded: true,
          goalsConfigured: resolveGoalsConfiguredFromProjectData(detailsRes),
          goalsAutoSelectable: false,
        }))
      } catch {
        // Deploy already started; goal refresh is for UI consistency only.
      }
      setHealConfirmOpen(false)
      setPendingHeal(null)
      setHealTechnicalFixSnippets([])
      setShowHealTechnicalFix(false)
      setActiveHealRowKeys(healSnapshot.rowKeys ?? [])
      setActiveImplementationId(result.implementationId)
      // Keep the progress dialog open so background deploy status is visible.
      setDeployDialogOpen(true)
      trackActiveDeployment({
        implementationId: result.implementationId,
        platformLabel: deployPlatformLabel(deployPlatform),
        projectId: healProjectId,
        originPath: window.location.pathname + window.location.search,
        rowKeys: healSnapshot.rowKeys ?? [],
      })
    } catch (err) {
      const rawMessage =
        err instanceof Error ? err.message : "Failed to start Auto Heal deploy."
      setHealDeployError(normalizeHealDeployErrorMessage(rawMessage, deployPlatform))
    } finally {
      setHealDeploying(false)
    }
  }, [
    deployPlatform,
    effectiveProjectId,
    projectId,
    pendingHeal,
    healDeploying,
    refreshDeployRequests,
    definedSignals.goalsConfigured,
    adobeHealValidation,
    auditData?.id,
    auditSessionId,
    healPublishEnvironment,
  ])

  const handleDeployConfigurationSaved = React.useCallback(() => {
    setDeployConfigured(true)
    setGtmSetupPhase("saved")
    gtmResumeOpenedRef.current = false
    setGtmDialogOpen(false)
  }, [])

  const handleDeployComplete = React.useCallback(() => {
    const payload = lastHealDeployRef.current
    const pid = effectiveProjectId ?? projectId
    if (!payload || !pid) return

    if (deployPlatform === "gtm") {
      saveHealRecordsForBatch(pid, {
        rowKeys: payload.batch.rowKeys,
        url: payload.batch.url,
        implementationId: payload.result.implementationId,
        configId: payload.result.configId,
        issueTypes: payload.batch.issueTypes,
        categories: payload.batch.categories,
        scenarioIds: payload.batch.scenarioIds,
        platform: "gtm",
        beforeSnapshots: payload.batch.beforeSnapshots,
      })
      // Show Rollback immediately from localStorage; do not wait on by-project merge.
      setHealRecords(readHealRecords(pid))
      getAutotagByProject(pid)
        .then((res) => {
          mergeHealRecordsFromBackend(pid, res)
          markHealRecordsVerifying(pid, payload.batch.rowKeys)
          setHealRecords(readHealRecords(pid))
        })
        .catch(() => setHealRecords(readHealRecords(pid)))
      setSelectedIssuesByUrl({})
      lastHealDeployRef.current = null

      // Prove GTM / GA4 / dataLayer like AEP /interact post-heal verify.
      setHealVerifyError(null)
      setHealScoreDeltaBanner(null)
      setHealVerifyRunning(true)
      healVerifyAbortRef.current?.abort()
      const healVerifyController = new AbortController()
      healVerifyAbortRef.current = healVerifyController
      const healVerifySignal = healVerifyController.signal
      markHealRecordsVerifying(pid, payload.batch.rowKeys)
      setHealRecords(readHealRecords(pid))

      runGtmPostHealVerification({
        projectId: pid,
        configId: payload.result.configId,
        rowKeys: payload.batch.rowKeys,
        beforeSnapshots: payload.batch.beforeSnapshots ?? {},
        signal: healVerifySignal,
      })
        .then(async (summary) => {
          if (healVerifySignal.aborted) return
          setHealRecords(readHealRecords(pid))
          const values = Object.values(summary.rowResults)
          const localVerified = values.filter((r) => r.verificationStatus === "verified").length
          const localFailed = values.filter((r) =>
            r.verificationStatus === "failed" ||
            r.verificationStatus === "partial" ||
            r.verificationStatus === "inconclusive"
          ).length

          const applyBanner = (statuses: Array<string | null | undefined>) => {
            const banner = buildGtmVerificationBanner({
              verificationStatuses: statuses,
              fallbackVerified: localVerified,
              fallbackFailed: localFailed,
              fallbackError: summary.error,
            })
            if (!banner) {
              if (summary.error) setHealVerifyError(summary.error)
              return
            }
            if (banner.kind === "passed") {
              setHealVerifyError(null)
              setHealScoreDeltaBanner(banner.message)
            } else {
              setHealScoreDeltaBanner(null)
              setHealVerifyError(banner.message)
            }
          }

          applyBanner(payload.batch.rowKeys.map((key) => readHealRecords(pid)[key]?.verificationStatus))

          try {
            const res = await getAutotagByProject(pid)
            if (healVerifySignal.aborted) return
            const merged = mergeHealRecordsFromBackend(pid, res)
            setHealRecords(merged)
            applyBanner(payload.batch.rowKeys.map((key) => merged[key]?.verificationStatus))
          } catch {
            // Local heal records already hold verification; backend sync is best-effort.
          }
        })
        .catch((err) => {
          if (isHealVerificationAborted(err)) return
          if (err instanceof DOMException && err.name === "AbortError") return
          const message =
            err instanceof Error ? err.message : "GTM post-heal verification failed."
          setHealScoreDeltaBanner(null)
          setHealVerifyError(message)
          const failedResults: Record<string, HealVerificationResult> = {}
          for (const key of payload.batch.rowKeys) {
            const snap = payload.batch.beforeSnapshots?.[key]
            failedResults[key] = {
              scenarioId: String(snap?.scenarioId ?? ""),
              url: String(snap?.url ?? key.split("::")[0] ?? ""),
              beforeStatus: String(snap?.status ?? "FAIL"),
              afterStatus: "FAIL",
              verificationStatus: "failed",
              proofErrors: [message],
            }
          }
          if (Object.keys(failedResults).length) {
            updateHealRecordVerification(pid, failedResults)
          }
          setHealRecords(readHealRecords(pid))
        })
        .finally(() => {
          setHealVerifyRunning(false)
        })
        .catch(() => {})
      return
    }

    if (deployPlatform === "aep_websdk") {
      saveHealRecordsForBatch(pid, {
        rowKeys: payload.batch.rowKeys,
        url: payload.batch.url,
        implementationId: payload.result.implementationId,
        configId: payload.result.configId,
        issueTypes: payload.batch.issueTypes,
        categories: payload.batch.categories,
        scenarioIds: payload.batch.scenarioIds,
        platform: "aep_websdk",
        beforeSnapshots: payload.batch.beforeSnapshots,
      })
      // Show Rollback immediately from localStorage; do not wait on by-project merge.
      setHealRecords(readHealRecords(pid))
      getAutotagByProject(pid)
        .then((res) => setHealRecords(mergeAepHealRecordsFromBackend(pid, res)))
        .catch(() => setHealRecords(readHealRecords(pid)))
      setSelectedIssuesByUrl({})
      lastHealDeployRef.current = null

      // Prove each healed interaction via Edge /interact (healCorrelationId), like Adobe b/ss proof.
      setHealVerifyError(null)
      setHealScoreDeltaBanner(null)
      setHealVerifyRunning(true)
      healVerifyAbortRef.current?.abort()
      const healVerifyController = new AbortController()
      healVerifyAbortRef.current = healVerifyController
      const healVerifySignal = healVerifyController.signal

      runAepPostHealVerification({
        projectId: pid,
        configId: payload.result.configId,
        rowKeys: payload.batch.rowKeys,
        beforeSnapshots: payload.batch.beforeSnapshots ?? {},
        signal: healVerifySignal,
      })
        .then(async (summary) => {
          if (healVerifySignal.aborted) return
          setHealRecords(readHealRecords(pid))
          const values = Object.values(summary.rowResults)
          const localVerified = values.filter((r) => r.verificationStatus === "verified").length
          const localFailed = values.filter((r) => r.verificationStatus === "failed").length

          const applyBanner = (statuses: Array<string | null | undefined>) => {
            const banner = buildAepVerificationBanner({
              verificationStatuses: statuses,
              fallbackVerified: localVerified,
              fallbackFailed: localFailed,
              fallbackError: summary.error,
            })
            if (!banner) {
              if (summary.error) setHealVerifyError(summary.error)
              return
            }
            if (banner.kind === "passed") {
              setHealVerifyError(null)
              setHealScoreDeltaBanner(banner.message)
            } else {
              setHealScoreDeltaBanner(null)
              setHealVerifyError(banner.message)
            }
          }

          applyBanner(payload.batch.rowKeys.map((key) => readHealRecords(pid)[key]?.verificationStatus))

          // Refresh from backend, then re-align the banner with History-cell statuses.
          // Without this, merge can promote a row to "Verification passed" while the
          // top banner still shows the pre-merge local failure count.
          try {
            const res = await getAutotagByProject(pid)
            if (healVerifySignal.aborted) return
            const merged = mergeAepHealRecordsFromBackend(pid, res)
            setHealRecords(merged)
            applyBanner(payload.batch.rowKeys.map((key) => merged[key]?.verificationStatus))
          } catch {
            // Local heal records already hold verification; backend sync is best-effort.
          }
        })
        .catch((err) => {
          if (isHealVerificationAborted(err)) return
          if (err instanceof DOMException && err.name === "AbortError") return
          const message =
            err instanceof Error ? err.message : "AEP post-heal /interact verification failed."
          setHealScoreDeltaBanner(null)
          setHealVerifyError(message)
          // Don't leave rows stuck on Verifying when the proof call itself failed.
          const failedResults: Record<string, HealVerificationResult> = {}
          for (const key of payload.batch.rowKeys) {
            const snap = payload.batch.beforeSnapshots?.[key]
            failedResults[key] = {
              scenarioId: String(snap?.scenarioId ?? ""),
              url: String(snap?.url ?? key.split("::")[0] ?? ""),
              beforeStatus: String(snap?.status ?? "FAIL"),
              afterStatus: "FAIL",
              verificationStatus: "failed",
              proofErrors: [message],
            }
          }
          if (Object.keys(failedResults).length) {
            updateHealRecordVerification(pid, failedResults)
          }
          setHealRecords(readHealRecords(pid))
        })
        .finally(() => {
          setHealVerifyRunning(false)
        })
        .catch(() => {})
      return
    }

    if (deployPlatform === "adobe_launch") {
      saveHealRecordsForBatch(pid, {
        rowKeys: payload.batch.rowKeys,
        url: payload.batch.url,
        implementationId: payload.result.implementationId,
        configId: payload.result.configId,
        issueTypes: payload.batch.issueTypes,
        categories: payload.batch.categories,
        scenarioIds: payload.batch.scenarioIds,
        platform: "adobe_launch",
        beforeSnapshots: payload.batch.beforeSnapshots,
      })
      // Show Rollback immediately from localStorage; do not wait on by-project merge.
      setHealRecords(readHealRecords(pid))
      getAutotagByProject(pid)
        .then((res) => {
          mergeAdobeHealRecordsFromBackend(pid, res)
          // Backend returns PUBLISHED_UNVERIFIED (proof_ran=false) which outranks
          // optimistic verifying — re-stamp so the row stays "Verifying…" while
          // client /b/ss/ proof runs.
          markHealRecordsVerifying(pid, payload.batch.rowKeys)
          setHealRecords(readHealRecords(pid))
        })
        .catch(() => setHealRecords(readHealRecords(pid)))
      setSelectedIssuesByUrl({})
      lastHealDeployRef.current = null

      // AEP-style runtime proof (/b/ss/) after publish. Full re-audit remains opt-in.
      if (!ADOBE_HEAL_ENABLE_POST_DEPLOY_REAUDIT) {
        setHealVerifyError(null)
        setHealScoreDeltaBanner(null)
        setHealVerifyRunning(true)
        healVerifyAbortRef.current?.abort()
        const healVerifyController = new AbortController()
        healVerifyAbortRef.current = healVerifyController
        const healVerifySignal = healVerifyController.signal
        markHealRecordsVerifying(pid, payload.batch.rowKeys)
        setHealRecords(readHealRecords(pid))

        runAdobePostHealRuntimeVerification({
          projectId: pid,
          configId: payload.result.configId,
          implementationId: payload.result.implementationId,
          rowKeys: payload.batch.rowKeys,
          beforeSnapshots: payload.batch.beforeSnapshots ?? {},
          auditCategories: payload.batch.categories,
          scenarioIds: payload.batch.scenarioIds,
          healRows: (payload.batch.rows ?? []).map((row) => ({
            scenario_id: row.scenario_id,
            category: row.category,
            scenario_title: row.scenario_title,
            source_url:
              row.source_url ??
              (payload.batch.url !== "__all__" ? payload.batch.url : undefined),
            interaction_filter_key: row.interaction_filter_key,
            gap_code: row.gap_code,
            expected_contract: row.expected_contract,
            observed_contract: row.observed_contract,
            element_context: row.element_context,
            element_metadata: row.element_metadata,
            prescriptive_mode: row.prescriptive_mode,
            status: row.status,
            row_key: row.row_key,
            storage_key: row.storage_key,
          })),
          deployAllGoals: payload.batch.deployAllGoals,
          healUrl: payload.batch.url !== "__all__" ? payload.batch.url : undefined,
          originalAuditId: auditData?.id,
          signal: healVerifySignal,
        })
          .then(async (summary) => {
            if (healVerifySignal.aborted) return
            setHealRecords(readHealRecords(pid))
            const values = Object.values(summary.rowResults)
            const localVerified = values.filter((r) => r.verificationStatus === "verified").length
            const localFailed = values.filter((r) =>
              r.verificationStatus === "failed" ||
              r.verificationStatus === "partial" ||
              r.verificationStatus === "inconclusive"
            ).length

            const applyBanner = (statuses: Array<string | null | undefined>) => {
              const banner = buildAdobeVerificationBanner({
                verificationStatuses: statuses,
                fallbackVerified: localVerified,
                fallbackFailed: localFailed,
                fallbackError: summary.error,
              })
              if (!banner) {
                if (summary.error) setHealVerifyError(summary.error)
                return
              }
              if (banner.kind === "passed") {
                setHealVerifyError(null)
                setHealScoreDeltaBanner(banner.message)
              } else {
                setHealScoreDeltaBanner(null)
                setHealVerifyError(banner.message)
              }
            }

            applyBanner(
              payload.batch.rowKeys.map((key) => readHealRecords(pid)[key]?.verificationStatus)
            )

            try {
              const res = await getAutotagByProject(pid)
              if (healVerifySignal.aborted) return
              const merged = mergeAdobeHealRecordsFromBackend(pid, res)
              setHealRecords(merged)
              applyBanner(payload.batch.rowKeys.map((key) => merged[key]?.verificationStatus))
            } catch {
              // Local heal records already hold verification; backend sync is best-effort.
            }
          })
          .catch((err) => {
            if (isHealVerificationAborted(err)) return
            if (err instanceof DOMException && err.name === "AbortError") return
            const message =
              err instanceof Error ? err.message : "Adobe Launch post-heal verification failed."
            setHealScoreDeltaBanner(null)
            setHealVerifyError(message)
            const failedResults: Record<string, HealVerificationResult> = {}
            for (const key of payload.batch.rowKeys) {
              const snap = payload.batch.beforeSnapshots?.[key]
              failedResults[key] = {
                scenarioId: String(snap?.scenarioId ?? ""),
                url: String(snap?.url ?? key.split("::")[0] ?? ""),
                beforeStatus: String(snap?.status ?? "FAIL"),
                afterStatus: "FAIL",
                verificationStatus: "failed",
                proofErrors: [message],
              }
            }
            if (Object.keys(failedResults).length) {
              updateHealRecordVerification(pid, failedResults)
            }
            setHealRecords(readHealRecords(pid))
          })
          .finally(() => {
            setHealVerifyRunning(false)
          })
          .catch(() => {})
        return
      }

      setHealVerifyError(null)
      setHealScoreDeltaBanner(null)
      if (!auditData?.id) {
        setHealVerifyError(
          "Original audit id is required to calculate heal score impact."
        )
        return
      }
      setHealVerifyRunning(true)
      healVerifyAbortRef.current?.abort()
      const healVerifyController = new AbortController()
      healVerifyAbortRef.current = healVerifyController
      const healVerifySignal = healVerifyController.signal

      runAdobePostHealVerification({
        projectId: pid,
        originalAuditId: auditData.id,
        rowKeys: payload.batch.rowKeys,
        beforeSnapshots: payload.batch.beforeSnapshots ?? {},
        auditDepth:
          (auditData?.technical_details as { audit_depth?: string } | undefined)
            ?.audit_depth ?? "single",
        primaryUrl: payload.batch.url !== "__all__" ? payload.batch.url : undefined,
        auditCategories: payload.batch.categories,
        scenarioIds: payload.batch.scenarioIds,
        healRows: (payload.batch.rows ?? []).map((row) => ({
          scenario_id: row.scenario_id,
          category: row.category,
          scenario_title: row.scenario_title,
        })),
        deployAllGoals: payload.batch.deployAllGoals,
        signal: healVerifySignal,
      })
        .then(async (summary) => {
          if (healVerifySignal.aborted) return
          setHealRecords(readHealRecords(pid))
          const deltaLine = formatHealthScoreDeltaLine(
            summary.beforeHealthScore,
            summary.afterHealthScore
          )
          if (deltaLine) {
            setHealScoreDeltaBanner(deltaLine)
          }
          if (auditData && summary.afterHealthScore != null) {
            const patched = applyAdobeHealVerificationToAuditView({
              audit: auditData,
              scenarios,
              rowResults: summary.rowResults,
              beforeHealthScore: summary.beforeHealthScore,
              afterHealthScore: summary.afterHealthScore,
              afterCategoryScores: summary.afterCategoryScores,
              scoreDelta: summary.scoreDelta,
            })
            setAuditData(patched.audit)
            setScenarios(patched.scenarios)
          }
          try {
            const persisted = await persistAdobeHealVerification({
              projectId: pid,
              configId: payload.result.configId,
              implementationId: payload.result.implementationId,
              originalAuditId: auditData.id,
              verificationAuditId: summary.verificationAuditId,
              beforeHealthScore: summary.beforeHealthScore,
              afterHealthScore: summary.afterHealthScore,
              scoreDelta: summary.scoreDelta,
              beforeCategoryScores: summary.beforeCategoryScores,
              afterCategoryScores: summary.afterCategoryScores,
              scenarioCount: summary.scenarioCount,
              rowResults: Object.entries(summary.rowResults).map(([storageKey, result]) => ({
                storage_key: storageKey,
                scenario_id: result.scenarioId,
                source_url: result.url,
                url: result.url,
                category: result.category,
                before_status: result.beforeStatus,
                after_status: result.afterStatus,
                verification_status: result.verificationStatus,
                after_details: result.afterDetails,
                after_evidence: result.afterEvidence,
                after_recommendation: result.afterRecommendation,
                before_health_score: result.beforeHealthScore,
                after_health_score: result.afterHealthScore,
                score_delta: result.scoreDelta,
                before_category_score: result.beforeCategoryScore,
                after_category_score: result.afterCategoryScore,
                category_score_delta: result.categoryScoreDelta,
              })),
            })
            // Re-merge heal history so Rollback stays available after verification
            // flips the audit row to Accurate (same pattern as GTM / AEP).
            try {
              const res = await getAutotagByProject(pid)
              if (healVerifySignal.aborted) return
              setHealRecords(mergeAdobeHealRecordsFromBackend(pid, res))
            } catch {
              setHealRecords(readHealRecords(pid))
            }
            if (persisted.originalAuditUpdated && auditData.id) {
              const refreshed = await AuditApiService.getAuditById(auditData.id)
              const refreshedScenarios = await AuditApiService.getAuditScenarios(
                auditData.id
              )
              setAuditData(refreshed)
              setScenarios(refreshedScenarios)
            }
          } catch {
            // Local heal records already hold verification; backend sync is best-effort.
            setHealRecords(readHealRecords(pid))
          }
        })
        .catch((err) => {
          if (isHealVerificationAborted(err)) return
          setHealVerifyError(
            err instanceof Error ? err.message : "Post-heal verification failed."
          )
        })
        .finally(() => {
          setHealVerifyRunning(false)
        }).catch(() => {})
    }
  }, [
    auditData,
    auditData?.health_score,
    auditData?.technical_details,
    deployPlatform,
    effectiveProjectId,
    projectId,
    scenarios,
  ])

  const openRollbackConfirm = React.useCallback(
    (
      storageKey: string,
      rowContext?: { scenario_title?: string; details?: string }
    ) => {
      const record = healRecords[storageKey]
      if (
        !record ||
        !isHealRecordReadyForRollback(record, deployPlatform)
      ) {
        return
      }
      const selectedRow = selectedIssuesByUrl[record.url]?.[record.rowKey]
      setRollbackError(null)
      setPendingBulkRollbackKeys(null)
      setPendingRollbackKey(storageKey)
      setPendingRollback({
        storageKey,
        issueTypes: record.issueTypes ?? [],
        categories: record.categories ?? [],
        url: record.url,
        scenarioTitle:
          rowContext?.scenario_title ?? selectedRow?.scenario_title ?? undefined,
        issueDetail: rowContext?.details ?? selectedRow?.details ?? undefined,
      })
      setRollbackConfirmOpen(true)
    },
    [deployPlatform, healRecords, selectedIssuesByUrl]
  )

  const openBulkRollbackConfirm = React.useCallback(
    (storageKeys: string[]) => {
      const uniqueKeys = [...new Set(storageKeys.filter(Boolean))]
      if (
        uniqueKeys.length === 0 ||
        (deployPlatform !== "gtm" &&
          deployPlatform !== "adobe_launch" &&
          deployPlatform !== "aep_websdk")
      ) {
        return
      }
      setRollbackError(null)
      setPendingRollbackKey(null)
      setPendingRollback(null)
      setPendingBulkRollbackKeys(uniqueKeys)
      setRollbackConfirmOpen(true)
    },
    [deployPlatform]
  )

  // Phase 4: clear ONLY the rolled-back rows (per-bulb rollback keeps the rest active).
  const finalizePartialRollbackUi = React.useCallback(
    (pid: number, storageKeys: string[]) => {
      const latest = readHealRecords(pid)
      storageKeys.forEach((storageKey) => {
        const record = latest[storageKey]
        const implId = resolveHealRecordImplementationId(record)
        if (implId && !record.rolledBack) {
          recordHealRollback(pid, storageKey, implId)
        }
      })
      setHealRecords(readHealRecords(pid))
      setSelectedIssuesByUrl((prev) => {
        const next: Record<string, Record<string, SelectedIssueRow>> = { ...prev }
        storageKeys.forEach((storageKey) => {
          const record = latest[storageKey]
          if (!record) return
          const perUrl = { ...(next[record.url] ?? {}) }
          delete perUrl[record.rowKey]
          next[record.url] = perUrl
        })
        return next
      })
    },
    []
  )

  const finalizeRollbackBatchUi = React.useCallback(
    (pid: number, implementationId: string) => {
      const latest = readHealRecords(pid)
      Object.entries(latest).forEach(([storageKey, record]) => {
        if (resolveHealRecordImplementationId(record) === implementationId && !record.rolledBack) {
          recordHealRollback(pid, storageKey, implementationId)
        }
      })
      setHealRecords(readHealRecords(pid))
      setSelectedIssuesByUrl((prev) => {
        const next: Record<string, Record<string, SelectedIssueRow>> = { ...prev }
        Object.entries(latest).forEach(([storageKey, record]) => {
          if (resolveHealRecordImplementationId(record) !== implementationId) return
          const perUrl = { ...(next[record.url] ?? {}) }
          delete perUrl[record.rowKey]
          next[record.url] = perUrl
        })
        return next
      })
    },
    []
  )

  const collectLocallyRolledBackStorageKeys = React.useCallback((pid: number) => {
    return Object.entries(readHealRecords(pid))
      .filter(([, record]) => record.rolledBack)
      .map(([key]) => key)
  }, [])

  /** Sync Auto Heal status from backend after rollback (same path as post-heal). */
  const refreshHealRecordsFromBackend = React.useCallback(
    async (pid: number, rolledBackStorageKeys?: string[]) => {
      try {
        const res = await getAutotagByProject(pid)
        let merged: Record<string, AuditHealRecord>
        if (deployPlatform === "aep_websdk") {
          merged = mergeAepHealRecordsFromBackend(pid, res)
        } else if (deployPlatform === "gtm") {
          merged = mergeHealRecordsFromBackend(pid, res)
        } else if (deployPlatform === "adobe_launch") {
          merged = mergeAdobeHealRecordsFromBackend(pid, res)
        } else {
          merged = readHealRecords(pid)
        }

        if (rolledBackStorageKeys?.length) {
          const local = readHealRecords(pid)
          const next = { ...merged }
          let changed = false
          rolledBackStorageKeys.forEach((storageKey) => {
            const localRecord = local[storageKey]
            if (!localRecord?.rolledBack || next[storageKey]?.rolledBack) return
            next[storageKey] = {
              ...next[storageKey],
              ...localRecord,
              rolledBack: true,
              implementationId: undefined,
            }
            changed = true
          })
          if (changed) {
            merged = next
            writeHealRecords(pid, merged)
          }
        }

        setHealRecords(merged)
      } catch {
        setHealRecords(readHealRecords(pid))
      }
    },
    [deployPlatform]
  )

  const handleToolbarRollBack = React.useCallback(() => {
    openBulkRollbackConfirm(getSelectedRollbackStorageKeys())
  }, [getSelectedRollbackStorageKeys, openBulkRollbackConfirm])

  const handleCancelAdobeRollback = React.useCallback(async () => {
    if (!activeAdobeRollbackId || rollbackCancelling) return
    setRollbackCancelling(true)
    try {
      await cancelAdobeAutoHealRollback(activeAdobeRollbackId)
      setRollbackError("Cancelling rollback at the next safe checkpoint…")
    } catch (error) {
      setRollbackError(
        error instanceof Error ? error.message : "Failed to cancel Adobe rollback."
      )
    } finally {
      setRollbackCancelling(false)
    }
  }, [activeAdobeRollbackId, rollbackCancelling])

  const handleRollbackProceed = React.useCallback(async () => {
    const pid = effectiveProjectId ?? projectId
    if (!pid || rollingBackRowKey || activeRollbackRowKeys.length > 0) return

    let storageKeys: string[]
    if (pendingBulkRollbackKeys && pendingBulkRollbackKeys.length > 0) {
      storageKeys = pendingBulkRollbackKeys
    } else if (pendingRollbackKey) {
      storageKeys = [pendingRollbackKey]
    } else {
      storageKeys = []
    }
    if (storageKeys.length === 0) return

    const implGroups = new Map<
      string,
      { configId: number; includeBase: boolean; storageKeys: string[] }
    >()
    for (const storageKey of storageKeys) {
      const record = healRecords[storageKey]
      const implementationId = resolveHealRecordImplementationId(record)
      if (!record || record.rolledBack || !implementationId || !record.configId) {
        continue
      }
      const implId = implementationId
      const existing = implGroups.get(implId)
      if (existing) {
        existing.storageKeys.push(storageKey)
        existing.includeBase =
          existing.includeBase || record.issueTypes.length === 0
      } else {
        implGroups.set(implId, {
          configId: record.configId,
          includeBase: record.issueTypes.length === 0,
          storageKeys: [storageKey],
        })
      }
    }

    if (implGroups.size === 0) return

    setActiveRollbackStorageKeys(storageKeys)
    setRollingBackRowKey(storageKeys[0])
    setRollbackError(null)

    if (!isDirectDeployAllowed()) {
      // Editor: file a rollback request per heal deploy — nothing is removed
      // until an admin approves and runs it. row_keys ride along so the audit
      // rows show the "Request sent" chip; heal_url gives the reviewer the
      // target site.
      try {
        for (const [implementationId, group] of implGroups) {
          await submitAuditRollbackRequest(
            deployPlatform,
            pid,
            group.configId,
            implementationId,
            {
              includeBase: group.includeBase,
              scenarioIds: group.storageKeys
                .map((key) => getRecordScenarioId(healRecords[key]))
                .filter((scenarioId): scenarioId is string => Boolean(scenarioId)),
              rowKeys: group.storageKeys,
              healUrl: String(group.storageKeys[0] ?? "").split("::")[0] ?? undefined,
            }
          )
        }
        setRollbackConfirmOpen(false)
        setPendingBulkRollbackKeys(null)
        setPendingRollbackKey(null)
        setPendingRollback(null)
        setRequestNotice("rollback")
        refreshDeployRequests().catch(() => {})
      } catch (err) {
        setRollbackError(
          err instanceof Error ? err.message : "Failed to send the rollback request."
        )
      } finally {
        setRollingBackRowKey(null)
        setActiveRollbackStorageKeys([])
      }
      return
    }

    if (deployPlatform === "adobe_launch") {
      setRollbackProgressError(null)
      setRollbackProgressWarning(null)
      setRollbackConfirmOpen(false)
      setRollbackDialogOpen(true)
      setRollbackPhase("running")

      const warnings: string[] = []
      let hadError = false

      try {
        for (const [implementationId, group] of implGroups) {
          const activeKeysForImpl = Object.entries(healRecords)
            .filter(
              ([, record]) =>
                resolveHealRecordImplementationId(record) === implementationId &&
                !record.rolledBack
            )
            .map(([key]) => key)
          const selectedSet = new Set(group.storageKeys)
          const coversAll = activeKeysForImpl.every((key) => selectedSet.has(key))
          const scenarioIds = group.storageKeys
            .map((key) => getRecordScenarioId(healRecords[key]))
            .filter((scenarioId): scenarioId is string => Boolean(scenarioId))
          const requestPartial =
            !coversAll && scenarioIds.length === group.storageKeys.length
          let stopLoop = false
          let skipToNext = false
          try {
            setActiveAdobeRollbackId(implementationId)
            const result = await rollbackAdobeAutoHealDeploy(
              pid,
              group.configId,
              implementationId,
              {
                includeBase: group.includeBase,
                scenarioIds: requestPartial ? scenarioIds : undefined,
              }
            )
            const rollbackOk =
              result.adobe_rollback_status === "completed" ||
              result.status === "completed"
            if (
              result.adobe_rollback_status === "cancelled" ||
              result.status === "cancelled"
            ) {
              hadError = true
              setRollbackProgressError("Adobe Launch rollback was cancelled.")
              stopLoop = true
            } else if (rollbackOk) {
              if (result.partial) {
                finalizePartialRollbackUi(pid, group.storageKeys)
              } else {
                finalizeRollbackBatchUi(pid, implementationId)
              }
              if (result.db_save_status === "failed") {
                warnings.push(
                  result.warning ??
                    "Adobe Launch rollback completed, but saving status to the app failed for one or more issues."
                )
              }
              skipToNext = true
            } else {
              hadError = true
              setRollbackProgressError(result.message ?? "Failed to roll back Auto Heal.")
              stopLoop = true
            }
          } catch (err) {
            const message =
              err instanceof Error ? err.message : "Failed to roll back Auto Heal."
            if (isAlreadyRolledBackMessage(message)) {
              finalizeRollbackBatchUi(pid, implementationId)
              skipToNext = true
            } else if (isImplementationNotFoundMessage(message)) {
              try {
                const res = await getAutotagByProject(pid)
                setHealRecords(mergeAdobeHealRecordsFromBackend(pid, res))
              } catch {
                // keep existing local records if refresh fails
              }
              hadError = true
              setRollbackProgressError(
                "This heal deploy could not be found on the server. The audit view was refreshed from backend heal history. If Roll Back is still shown, run Auto Heal again, then roll back using the new deploy."
              )
              stopLoop = true
            } else {
              hadError = true
              setRollbackProgressError(message)
              stopLoop = true
            }
          } finally {
            setActiveAdobeRollbackId(null)
          }
          if (stopLoop) break
          if (skipToNext) continue
        }

        if (!hadError) {
          setRollbackPhase("success")
          setPendingBulkRollbackKeys(null)
          setPendingRollbackKey(null)
          setPendingRollback(null)
          if (warnings.length > 0) {
            setRollbackProgressWarning(warnings[0])
          }
          await refreshHealRecordsFromBackend(pid, collectLocallyRolledBackStorageKeys(pid))
        } else {
          setRollbackPhase("error")
          // Still sync — some impl groups may have finalized successfully.
          await refreshHealRecordsFromBackend(pid, collectLocallyRolledBackStorageKeys(pid))
        }
      } finally {
        setRollingBackRowKey(null)
        setActiveRollbackStorageKeys([])
        setActiveRollbackRowKeys([])
      }
      return
    }

    if (deployPlatform === "aep_websdk") {
      setRollbackProgressError(null)
      setRollbackProgressWarning(null)
      setRollbackConfirmOpen(false)
      setActiveRollbackRowKeys(storageKeys)
      setRollbackSnapshot({ progress: 0, done: false, failed: false, error: null })
      setAepRollbackDialogOpen(true)
      setAepRollbackPhase("running")

      let hadError = false
      try {
        for (const [implementationId, group] of implGroups) {
          // Phase 4 (per-bulb rollback): when the selection does NOT cover every active
          // row of this deploy, send the selected rows' scenario ids — the backend then
          // removes only those rules and the other healed issues stay live.
          const activeKeysForImpl = Object.entries(healRecords)
            .filter(([, r]) => r.implementationId === implementationId && !r.rolledBack)
            .map(([k]) => k)
          const selectedSet = new Set(group.storageKeys)
          const coversAll = activeKeysForImpl.every((k) => selectedSet.has(k))
          const scenarioIds = group.storageKeys
            .map((k) => getRecordScenarioId(healRecords[k]))
            .filter((s): s is string => Boolean(s))
          const requestPartial =
            !coversAll && scenarioIds.length === group.storageKeys.length
          try {
            const result = await rollbackAepAutoHealDeploy(
              pid,
              group.configId,
              implementationId,
              {
                includeBase: group.includeBase,
                scenarioIds: requestPartial ? scenarioIds : undefined,
              }
            )
            const rollbackOk =
              result.aep_rollback_status === "completed" ||
              result.status === "completed"
            if (rollbackOk) {
              // Trust the server's verdict: a requested partial can legally degrade to a
              // full rollback (older grouped deploys) — clear accordingly.
              if (result.partial) {
                finalizePartialRollbackUi(pid, group.storageKeys)
              } else {
                finalizeRollbackBatchUi(pid, implementationId)
              }
              continue
            }
            hadError = true
            setRollbackProgressError(result.message ?? "Failed to roll back AEP Web SDK Auto Heal.")
            break
          } catch (err) {
            const message =
              err instanceof Error ? err.message : "Failed to roll back AEP Web SDK Auto Heal."
            if (isAlreadyRolledBackMessage(message)) {
              finalizeRollbackBatchUi(pid, implementationId)
              continue
            }
            hadError = true
            setRollbackProgressError(message)
            break
          }
        }

        if (!hadError) {
          setAepRollbackPhase("success")
          setPendingBulkRollbackKeys(null)
          setPendingRollbackKey(null)
          setPendingRollback(null)
          await refreshHealRecordsFromBackend(pid, collectLocallyRolledBackStorageKeys(pid))
        } else {
          setAepRollbackPhase("error")
          await refreshHealRecordsFromBackend(pid, collectLocallyRolledBackStorageKeys(pid))
        }
      } finally {
        setRollingBackRowKey(null)
        setActiveRollbackStorageKeys([])
        setActiveRollbackRowKeys([])
      }
      return
    }

    setRollbackProgressError(null)
    setRollbackProgressWarning(null)
    setRollbackConfirmOpen(false)
    setActiveRollbackRowKeys(storageKeys)
    setRollbackSnapshot({ progress: 0, done: false, failed: false, error: null })
    setRollbackDialogOpen(true)
    setRollbackPhase("running")

    const warnings: string[] = []
    let hadError = false

    try {
      for (const [implementationId, group] of implGroups) {
        const activeKeysForImpl = Object.entries(healRecords)
          .filter(([, r]) => r.implementationId === implementationId && !r.rolledBack)
          .map(([k]) => k)
        const selectedSet = new Set(group.storageKeys)
        const coversAll = activeKeysForImpl.every((k) => selectedSet.has(k))
        const scenarioIds = group.storageKeys
          .map((k) => getRecordScenarioId(healRecords[k]))
          .filter((s): s is string => Boolean(s))
        const requestPartial =
          !coversAll && scenarioIds.length === group.storageKeys.length
        try {
          const result = await rollbackGtmAutoHealDeploy(
            pid,
            group.configId,
            implementationId,
            {
              includeBase: group.includeBase,
              scenarioIds: requestPartial ? scenarioIds : undefined,
              rowKeys: requestPartial ? group.storageKeys : undefined,
            }
          )
          const gtmOk =
            result.gtm_rollback_status === "completed" || result.status === "completed"
          if (gtmOk) {
            if (result.partial) {
              finalizePartialRollbackUi(pid, group.storageKeys)
            } else {
              finalizeRollbackBatchUi(pid, implementationId)
            }
            if (result.db_save_status === "failed") {
              warnings.push(
                result.warning ??
                  "GTM rollback completed, but saving status to the app failed for one or more issues."
              )
            }
            continue
          }
          hadError = true
          setRollbackProgressError(result.message ?? "Failed to roll back Auto Heal.")
          break
        } catch (err) {
          const message =
            err instanceof Error ? err.message : "Failed to roll back Auto Heal."
          if (isAlreadyRolledBackMessage(message)) {
            finalizeRollbackBatchUi(pid, implementationId)
            continue
          }
          hadError = true
          setRollbackProgressError(message)
          break
        }
      }

      if (!hadError) {
        setRollbackPhase("success")
        if (warnings.length > 0) {
          setRollbackProgressWarning(warnings[0])
        }
        setPendingBulkRollbackKeys(null)
        setPendingRollbackKey(null)
        setPendingRollback(null)
        await refreshHealRecordsFromBackend(pid, collectLocallyRolledBackStorageKeys(pid))
      } else {
        setRollbackPhase("error")
        await refreshHealRecordsFromBackend(pid, collectLocallyRolledBackStorageKeys(pid))
      }
    } finally {
      setRollingBackRowKey(null)
      setActiveRollbackStorageKeys([])
      setActiveRollbackRowKeys([])
    }
  }, [
    activeRollbackRowKeys.length,
    deployPlatform,
    effectiveProjectId,
    collectLocallyRolledBackStorageKeys,
    finalizePartialRollbackUi,
    finalizeRollbackBatchUi,
    healRecords,
    pendingBulkRollbackKeys,
    pendingRollbackKey,
    projectId,
    refreshDeployRequests,
    refreshHealRecordsFromBackend,
    rollingBackRowKey,
  ])

  const rowFilterMeta = React.useMemo(() => {
    const issueTypes = new Set<string>()
    const healChannelTypes = new Set<string>()
    const interactionTypeLabels = new Set<string>()
    let total = 0
    let showing = 0
    let active = 0
    let rolledBack = 0
    let healed = 0

    urlGroups.forEach((ug) => {
      const url = String(ug.url ?? "")
      const allRows = applyRowsForAudit(
        buildRowsForUrlGroup(ug, johariFilter)
      )
      allRows.forEach((row) => {
        issueTypes.add(row.issueTypeLabel)
        if (row.healChannelLabel) healChannelTypes.add(row.healChannelLabel)
        if (row.interactionType) interactionTypeLabels.add(row.interactionType)
      })
      const filteredRows = filterAuditTableRows(allRows, rowFilters, healRecords, url)
      const summary = summarizeHealStates(filteredRows, healRecords, url)
      total += allRows.length
      showing += filteredRows.length
      active += summary.active
      rolledBack += summary.rolledBack
      healed += summary.healed
    })

    return {
      issueTypes: [...issueTypes].sort((a, b) => a.localeCompare(b)),
      healChannels: orderHealChannelLabels(healChannelTypes),
      interactionTypes: [...interactionTypeLabels].sort((a, b) => a.localeCompare(b)),
      healUsers: collectHealUsers(healRecords),
      summary: { total, showing, active, rolledBack, healed },
    }
  }, [urlGroups, johariFilter, rowFilters, healRecords, buildRowsForUrlGroup, applyRowsForAudit])

  const diagnosisScopeBanner = React.useMemo(() => {
    const keys = activeInteractionScope ?? []
    if (keys.length === 0) return null
    if (areAuditInteractionFiltersReady()) {
      return summarizeInteractionScopeLabels(keys, getActiveFilterKeysSync())
    }
    return keys.map((key) => getFilterKeyLabelSync(key)).join(", ")
  }, [activeInteractionScope])

  // Reset pagination when urlGroups changes (new audit data loaded)
  useEffect(() => {
    setIssueListPage(1)
  }, [urlGroups.length]);

  useEffect(() => {
    setScenarioPageByUrl({})
  }, [rowFilters, johariFilter])

  const issueListTotalPages = React.useMemo(() => {
    return Math.max(1, Math.ceil(urlGroups.length / ISSUE_LIST_PAGE_SIZE))
  }, [urlGroups.length])

  const issueListPageSafe = Math.min(Math.max(1, issueListPage), issueListTotalPages)

  const visibleUrlGroups = React.useMemo(() => {
    const start = (issueListPageSafe - 1) * ISSUE_LIST_PAGE_SIZE
    const end = start + ISSUE_LIST_PAGE_SIZE
    return urlGroups.slice(start, end)
  }, [urlGroups, issueListPageSafe])

  // Category normalization to group synonymous names
  const CATEGORY_ALIASES: Record<string, string> = {
    // New category names
    'tag presence audit': 'Tag Presence Audit',
    'library validation': 'Library Validation',
    'interaction tracking audit': 'Interaction Tracking Audit',
    'form & engagement tracking audit': 'Form & Engagement Tracking Audit',
    'internal search audit': 'Internal Search Audit',
    'internal search tracking': 'Internal Search Audit',
    'error detection': 'Error Detection',
    'tracking stability audit': 'Tracking Stability Audit',
    'tag firing behavior': 'Tag Firing Behavior',
    // Legacy category names (for backward compatibility)
    'scroll depth': 'Form & Engagement Tracking Audit',
    'scroll tracking': 'Form & Engagement Tracking Audit',
    'button tracking': 'Interaction Tracking Audit',
    'button click tracking': 'Interaction Tracking Audit',
    'analytical code presence': 'Tag Presence Audit',
    'analytics code presence': 'Tag Presence Audit',
    '404 error tagging': 'Error Detection',
    'multiple report suite': 'Tag Firing Behavior',
    'form tracking': 'Form & Engagement Tracking Audit',
  };

  const normalizeCategoryName = (name?: string): string => {
    const key = String(name ?? '').trim().toLowerCase();
    return CATEGORY_ALIASES[key] ?? (name ? name.trim() : 'Other');
  };

  // Count issue rows by category using the same iteration data as the Issue List.
  // "Issue" means scenario status FAIL/WARN (PASS/INFO are excluded).
  const countScenarioIssuesByCategory = (
    groups: Array<{ allCategories?: Array<{ category?: string; iterations?: Array<{ status?: string }> }> }>
  ): Record<string, number> => {
    const categoryCounts: Record<string, number> = {};

    groups.forEach((ug) => {
      (ug.allCategories ?? []).forEach((cat) => {
        const normalizedCategory = normalizeCategoryName(cat.category);
        const issueCount = (cat.iterations ?? []).filter((it) => {
          const status = String(it?.status ?? "").toUpperCase();
          return status === "FAIL" || status === "WARN" || status === "ORPHAN";
        }).length;

        if (issueCount > 0) {
          categoryCounts[normalizedCategory] = (categoryCounts[normalizedCategory] ?? 0) + issueCount;
        }
      });
    });

    return categoryCounts;
  };

  // Update issue categories dynamically based on scenario issue rows (FAIL/WARN)
  const dynamicIssueCategories = React.useMemo(() => {
    const categoryCounts = countScenarioIssuesByCategory(urlGroups);

    return issueCategories.map(cat => ({
      ...cat,
      count: categoryCounts[normalizeCategoryName(cat.name)] ?? 0
    }));
  }, [urlGroups]);

  // Extract tracking IDs (RSIDs) from scenarios
  const trackingIds = React.useMemo(() => {
    const rsids = new Set<string>();
    
    // Check technical_details for RSID information
    const technicalDetails = (auditData as any)?.technical_details;
    if (technicalDetails && technicalDetails.rsids) {
      technicalDetails.rsids.forEach((rsid: string) => rsids.add(rsid));
    }
    
    // Check scenarios for RSID mentions in evidence
    scenarios.forEach(scenario => {
      if (Array.isArray(scenario.evidence)) {
        scenario.evidence.forEach((evidence: string) => {
          // Extract RSIDs from evidence text
          const rsidMatch = evidence.match(/rsid[:\s]+([a-zA-Z0-9-_,]+)/i);
          if (rsidMatch) {
            const rsidList = rsidMatch[1].split(',');
            rsidList.forEach(rsid => rsids.add(rsid.trim()));
          }
        });
      }
    });
    
    // Check all_issues for RSID mentions
    const allIssues = (auditData as any)?.all_issues ?? [];
    const extractRsids = (evidence: string) => {
      const rsidRegex = /rsid[:\s]+([a-zA-Z0-9_,-]+)/i;
      const rsidMatch = rsidRegex.exec(evidence);
      if (rsidMatch) {
        const rsidList = rsidMatch[1].split(',');
        rsidList.forEach(rsid => rsids.add(rsid.trim()));
      }
    };

    allIssues.forEach((issue: any) => {
      if (Array.isArray(issue.evidence)) {
        issue.evidence.forEach((evidence: string) => {
          extractRsids(evidence);
        });
      }
    });
    
    return Array.from(rsids);
  }, [auditData, scenarios]);

  // Calculate actual metrics from audit data
  const auditMetrics = React.useMemo(() => {
    const evidenceSummary = (auditData as any)?.evidence_summary ?? {};
    const technicalDetails = (auditData as any)?.technical_details ?? {};
    const coverageSummary =
      (evidenceSummary.coverage_summary as Record<string, unknown> | undefined) ||
      (technicalDetails.coverage_summary as Record<string, unknown> | undefined) ||
      {};
    const requestedUrls = Array.isArray(technicalDetails.requested_urls)
      ? (technicalDetails.requested_urls as unknown[])
      : [];

    // Keep "Total Issues Found" aligned with visible issue rows (same scope /
    // infrastructure filters as the Issue Summary cards and URL tables).
    const totalIssuesCount = urlGroups.reduce((total, urlGroup) => {
      const visibleRows = applyRowsForAudit(buildRowsForUrlGroup(urlGroup, "all"))
      const issuesInGroup = visibleRows.filter((row) => {
        const status = String(row?.status ?? "").toUpperCase()
        return status === "FAIL" || status === "WARN" || status === "ORPHAN"
      }).length
      return total + issuesInGroup
    }, 0);

    // Page count = URLs scanned — never fall back to total_scenarios (diagnostic checks).
    const totalPagesScanned =
      Number(evidenceSummary.requested_pages) ||
      Number(evidenceSummary.total_pages_scanned) ||
      Number(coverageSummary.urls_declared) ||
      requestedUrls.length ||
      urlGroups.length ||
      0;

    return {
      totalPagesScanned,
      scanningTime: evidenceSummary.scanning_time ?? 'N/A',
      totalIssuesFound: totalIssuesCount,
      tagsDetected: evidenceSummary.tags_detected || technicalDetails.tags_detected || trackingIds.length,
      activeTags: evidenceSummary.active_tags ?? auditData?.passed_scenarios ?? 0,
      failedTags: evidenceSummary.failed_tags ?? auditData?.failed_scenarios ?? 0,
      coverageRate: evidenceSummary.coverage_rate ?? auditData?.health_score ?? 0,
      dataQuality: evidenceSummary.data_quality ?? auditData?.health_score ?? 0,
      tagLoadSpeed: evidenceSummary.tag_load_speed || 2.0,
      errorRate: evidenceSummary.error_rate ?? 0,
      trackingIds: trackingIds.length > 0 ? trackingIds.join(', ') : 'N/A'
    };
  }, [auditData, trackingIds, urlGroups, applyRowsForAudit, buildRowsForUrlGroup]);

  const johariCounts = React.useMemo(
    () =>
      computeJohariCountsFromUrlGroups(urlGroups, {
        goalMetrics,
        auditType: resolvedAuditType,
        showInfrastructureIssues,
        interactionScope: activeInteractionScope,
      }),
    [
      urlGroups,
      goalMetrics,
      resolvedAuditType,
      showInfrastructureIssues,
      activeInteractionScope,
    ]
  )

  const handleDownloadReport = async (format: "csv" | "xlsx" | "pdf" = "csv") => {
    if (!auditData || !canDownloadReport) return
    setIsDownloadingReport(true)
    try {
      const scenarioDisplayIndex = new Map<AnalyticsPresenceScenario, number>()
      scenariosForDisplay.forEach((scenario, index) => {
        scenarioDisplayIndex.set(scenario, index)
      })

      const getExportSourceUrl = (scenario: AnalyticsPresenceScenario, index: number) =>
        getSourceUrlForScenario(scenario, scenarioDisplayIndex.get(scenario) ?? index)

      const categoryIssues = urlGroups.flatMap((ug) =>
        (ug.allCategories ?? []).flatMap((cat: any) =>
          (cat.iterations ?? [])
            .filter((it: any) => {
              const status = String(it?.status ?? "").toUpperCase()
              return status === "FAIL" || status === "WARN" || status === "ORPHAN"
            })
            .map((it: any) => ({
              tag: cat.category,
              issue: it.scenario_title ?? it.details ?? "",
              status: it.status,
              page: ug.url ?? "/",
              evidence: it.evidence,
              recommendation: it.recommendation,
              scenarioId: it.scenario_id,
            }))
        )
      )

      const exportData = transformAuditData(
        auditData,
        scenariosForDisplay,
        categoryIssues,
        getExportSourceUrl,
        auditMetrics.totalPagesScanned,
        auditMetrics.totalIssuesFound
      )

      let blob: Blob
      if (format === "csv") {
        blob = generateCSVReport(exportData)
      } else if (format === "xlsx") {
        blob = generateXLSXReport(exportData)
      } else {
        blob = await generatePDFReport(exportData)
      }
      const filename = generateFilename(auditData.url ?? "audit", format)
      downloadFile(blob, filename)
    } catch (error) {
      console.error(`Error generating ${format.toUpperCase()} report:`, error)
    } finally {
      setIsDownloadingReport(false)
    }
  }

  // Full-page spinner only when we have nothing to show yet.
  if (loading && !websiteMenu && !auditData) {
    return (
      <div className="min-h-full max-w-full flex-1 space-y-6 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
        <div className="flex items-center justify-center py-12">
        <div className="text-center max-w-md">
            <div className="mx-auto h-12 w-12 animate-spin rounded-full border-4 border-[#198754] border-t-transparent"></div>
            <p className="mt-4 text-sm text-[#5F6368]">Loading audit results...</p>
            {sessionWaitHint ? (
              <p className="mt-3 text-xs leading-relaxed text-[#5F6368]">{sessionWaitHint}</p>
            ) : null}
          </div>
        </div>
      </div>
    )
  }

  // Never replace already-loaded results with a full-page error (stale/failed secondary API).
  if (displayError && !websiteMenu && !auditData) {
    return (
      <div className="min-h-full max-w-full flex-1 space-y-6 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
        <div className="flex items-center justify-center py-12">
          <div className="text-center">
            <XCircle className="mx-auto h-12 w-12 text-[#C62828]" />
            <p className="mt-4 text-sm font-semibold text-[#202124]">Error Loading Results</p>
            <p className="mt-2 text-sm text-[#5F6368]">{displayError}</p>
            <Button onClick={onBack} className="mt-4">Back to Dashboard</Button>
          </div>
        </div>
      </div>
    )
  }

  // First paint: website-menu boxes + labels only (no page URL / scenario APIs).
  // Mount heal confirm/deploy dialogs here so Auto Heal from page results still works.
  if (websiteMenu) {
    return (
      <AuditHealHistoryProvider>
        <AuditWebsiteMenuFirst
          results={websiteMenu}
          onBack={onBack}
          auditType={resolvedAuditType}
          audit={auditData}
          heal={{
            healRecords,
            deployConfigured,
            isEditorUser,
            isViewerUser,
            hasProject: Boolean(effectiveProjectId),
            connectDisabledTitle: healConnectDisabledTitle,
            deployPlatform,
            healRunning:
              healDeploying ||
              healFlowPreparing ||
              (Boolean(activeImplementationId) &&
                !(
                  deploySnapshot?.done ||
                  deploySnapshot?.failed ||
                  deploySnapshot?.cancelled
                )),
            activeHealRowKeys,
            deploySnapshot,
            onOpenDeployProgress: () => setDeployDialogOpen(true),
            rollingBackRowKey,
            activeRollbackRowKeys,
            rollbackSnapshot,
            onOpenRollbackProgress: () => {
              if (deployPlatform === "aep_websdk") {
                setAepRollbackDialogOpen(true)
              } else {
                setRollbackDialogOpen(true)
              }
            },
            onRequestHeal: ({ url, categories, rows, rowKeys }) => {
              void openHealConfirm(url, categories, rows, { rowKeys })
            },
            onRequestRollback: (storageKey, rowContext) => {
              openRollbackConfirm(storageKey, rowContext)
            },
            onRequestBulkRollback: (storageKeys) => {
              openBulkRollbackConfirm(storageKeys)
            },
          }}
        />

        <AlertDialog open={healFlowPreparing} onOpenChange={() => undefined}>
          <AlertDialogContent className="max-w-md">
            <AlertDialogHeader>
              <AlertDialogTitle>Preparing Auto Heal</AlertDialogTitle>
              <AlertDialogDescription asChild>
                <div className="flex items-center gap-3 text-sm text-muted-foreground">
                  <Loader2 className="h-4 w-4 shrink-0 animate-spin text-indigo-700" />
                  <span>Checking prerequisites and goal mappings…</span>
                </div>
              </AlertDialogDescription>
            </AlertDialogHeader>
          </AlertDialogContent>
        </AlertDialog>

        <AlertDialog
          open={healConfirmOpen}
          onOpenChange={(open) => {
            if (healDeploying) return
            setHealConfirmOpen(open)
            if (!open) {
              setPendingHeal(null)
              setHealTechnicalFixSnippets([])
              setShowHealTechnicalFix(false)
              setHealDeployError(null)
              setAdobeHealValidation(null)
              setHealGoalsSource(null)
            }
          }}
        >
          <AlertDialogContent className="w-[92vw] max-w-[900px] max-h-[85vh] overflow-hidden">
            <AlertDialogHeader>
              <AlertDialogTitle>
                {isEditorUser ? "Request Auto Heal" : "Auto Heal selected issues"}
              </AlertDialogTitle>
              <AlertDialogDescription asChild>
                <div className="text-sm text-muted-foreground">
                  {isEditorUser ? (
                    <div className="mb-2 rounded-md border border-indigo-200 bg-indigo-50 px-3 py-2 text-indigo-900">
                      This files an Auto Heal request — an admin reviews, approves and runs the
                      deploy. Nothing changes on the site until then.
                    </div>
                  ) : null}
                  <HealSelectedInteractionsSummary
                    rows={pendingHeal?.rows}
                    issueTypes={pendingHeal?.issueTypes}
                  />
                  {healDeploying ? (
                    <div className="mt-3 flex items-center gap-3 rounded-md border border-indigo-200 bg-indigo-50 px-3 py-3 text-indigo-900">
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
                      <span>
                        {isEditorUser
                          ? "Sending Auto Heal request…"
                          : "Starting Auto Heal deploy… This may take a moment."}
                      </span>
                    </div>
                  ) : null}
                  {healDeployError ? (
                    <div className="mt-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-red-800">
                      {healDeployError}
                    </div>
                  ) : null}
                  {healFlowError ? (
                    <div className="mt-2 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-red-800">
                      {healFlowError}
                    </div>
                  ) : null}
                </div>
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel disabled={healDeploying || healFlowPreparing}>
                Cancel
              </AlertDialogCancel>
              <AlertDialogAction
                disabled={healDeploying || healFlowPreparing}
                onClick={(e) => {
                  e.preventDefault()
                  handleAutoHealProceed().catch(() => {})
                }}
              >
                <span className="inline-flex items-center gap-2">
                  {healDeploying || healFlowPreparing ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : null}
                  {(() => {
                    if (healFlowPreparing) return "Preparing…"
                    if (healDeploying) {
                      return isEditorUser ? "Sending…" : "Starting deploy…"
                    }
                    if (isEditorUser) return "Send request"
                    if (deployPlatform === "aep_websdk") return "Confirm & Apply"
                    return "Proceed"
                  })()}
                </span>
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>

        <GtmDeployProgressDialog
          key={activeImplementationId ?? "gtm-deploy-idle-menu"}
          open={deployDialogOpen}
          implementationId={activeImplementationId}
          onOpenChange={(open) => {
            setDeployDialogOpen(open)
            if (
              !open &&
              deploySnapshot &&
              (deploySnapshot.done || deploySnapshot.failed || deploySnapshot.cancelled)
            ) {
              clearHealDeployUi(activeImplementationId)
            }
          }}
          platformLabel={deployPlatformLabel(deployPlatform)}
          playSound={false}
          onSnapshotChange={setDeploySnapshot}
          onComplete={() => {
            const implId =
              lastHealDeployRef.current?.result.implementationId ||
              activeImplementationId
            handleDeployComplete()
            window.setTimeout(() => {
              clearHealDeployUi(implId)
            }, 1200)
          }}
          onDeployFailed={(message) => {
            setDeployFailureMessage(message)
          }}
        />

        <AlertDialog
          open={rollbackConfirmOpen}
          onOpenChange={(open) => {
            if (!open && rollingBackRowKey) return
            setRollbackConfirmOpen(open)
            if (!open) {
              setPendingRollbackKey(null)
              setPendingBulkRollbackKeys(null)
              setPendingRollback(null)
              setRollbackError(null)
            }
          }}
        >
          <AlertDialogContent className="w-[92vw] max-w-[900px] max-h-[85vh] overflow-hidden">
            <AlertDialogHeader>
              <AlertDialogTitle>
                {isEditorUser ? "Request Rollback" : "Roll back Auto Heal"}
              </AlertDialogTitle>
              <AlertDialogDescription asChild>
                <div className="text-sm text-muted-foreground">
                  {isEditorUser ? (
                    <div className="mb-2 rounded-md border border-indigo-200 bg-indigo-50 px-3 py-2 text-indigo-900">
                      This files a rollback request — an admin reviews, approves and runs it.
                      Nothing is removed until then.
                    </div>
                  ) : null}
                  <div className="mb-2">
                    {pendingBulkRollbackKeys && pendingBulkRollbackKeys.length > 1 ? (
                      <>
                        You selected{" "}
                        <span className="font-medium text-foreground">
                          {pendingBulkRollbackKeys.length} issues
                        </span>{" "}
                        to roll back. Issues healed in the same deploy batch are rolled back together.
                      </>
                    ) : pendingRollback?.issueTypes?.length ||
                      pendingRollback?.categories?.length ? (
                      <>
                        You selected:{" "}
                        <span className="font-medium text-foreground">
                          {(pendingRollback.issueTypes?.length
                            ? pendingRollback.issueTypes
                            : pendingRollback.categories ?? []
                          ).join(", ")}
                        </span>
                        .
                      </>
                    ) : (
                      <>You selected an issue to roll back.</>
                    )}
                  </div>
                  {pendingRollback?.scenarioTitle &&
                  !(pendingBulkRollbackKeys && pendingBulkRollbackKeys.length > 1) ? (
                    <div className="mt-2 text-foreground">
                      <span className="font-medium">Issue:</span> “{pendingRollback.scenarioTitle}”
                    </div>
                  ) : null}
                  {rollbackError ? (
                    <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                      {rollbackError}
                    </div>
                  ) : null}
                  {rollingBackRowKey ? (
                    <div className="mt-3 flex items-center gap-3 rounded-md border border-amber-200 bg-amber-50 px-3 py-3 text-amber-900">
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
                      <span>
                        {isEditorUser
                          ? "Sending rollback request…"
                          : "Starting rollback… This may take a moment."}
                      </span>
                    </div>
                  ) : null}
                </div>
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel disabled={Boolean(rollingBackRowKey)}>Cancel</AlertDialogCancel>
              <AlertDialogAction
                className={isEditorUser ? undefined : "bg-red-600 hover:bg-red-700"}
                disabled={Boolean(rollingBackRowKey)}
                onClick={(e) => {
                  e.preventDefault()
                  handleRollbackProceed().catch(() => {})
                }}
              >
                <span className="inline-flex items-center gap-2">
                  {rollingBackRowKey ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  {busyIdleEditorLabel(Boolean(rollingBackRowKey), isEditorUser, {
                    busyEditor: "Sending…",
                    busyOther: "Rolling back…",
                    idleEditor: "Send request",
                    idleOther: "Rollback",
                  })}
                </span>
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>

        <GtmRollbackProgressDialog
          open={rollbackDialogOpen}
          phase={rollbackPhase}
          error={rollbackProgressError}
          warning={rollbackProgressWarning}
          onOpenChange={(open) => {
            setRollbackDialogOpen(open)
            if (!open && rollbackPhase !== "running") {
              clearRollbackProgressUi()
            }
          }}
          platformLabel={deployPlatformLabel(deployPlatform)}
          onSnapshotChange={setRollbackSnapshot}
        />

        <AepRollbackProgressDialog
          open={aepRollbackDialogOpen}
          phase={aepRollbackPhase}
          error={rollbackProgressError}
          warning={rollbackProgressWarning}
          onOpenChange={(open) => {
            setAepRollbackDialogOpen(open)
            if (!open && aepRollbackPhase !== "running") {
              clearRollbackProgressUi()
            }
          }}
          onSnapshotChange={setRollbackSnapshot}
        />
      </AuditHealHistoryProvider>
    )
  }

  if (!auditData) {
    return (
      <div className="min-h-full max-w-full flex-1 space-y-6 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
        <div className="flex items-center justify-center py-12">
          <div className="text-center">
            <XCircle className="mx-auto h-12 w-12 text-[#C62828]" />
            <p className="mt-4 text-sm font-semibold text-[#202124]">Error Loading Results</p>
            <p className="mt-2 text-sm text-[#5F6368]">Failed to load audit results</p>
            <Button onClick={onBack} className="mt-4">Back to Dashboard</Button>
          </div>
        </div>
      </div>
    )
  }

  const auditRunning =
    isLive && !!auditData && !isAuditRunFinished(auditData.overall_status, auditData)
  const liveEvidence = (auditData?.evidence_summary ?? {}) as Record<string, unknown>
  const liveCompletedPages = Number(liveEvidence.completed_urls)
  const liveTotalPages = Number(liveEvidence.total_urls)
  const liveProgressLabel =
    Number.isFinite(liveCompletedPages) && Number.isFinite(liveTotalPages) && liveTotalPages > 0
      ? `${liveCompletedPages} of ${liveTotalPages} pages completed`
      : "completed pages so far"

  return (
    <AuditHealHistoryProvider>
    <div className="min-h-full max-w-full flex-1 space-y-6 overflow-x-hidden bg-white p-4 pt-6 md:p-8">
      <Button
        variant="ghost"
        onClick={onBack}
        className="mb-0 h-auto px-0 text-[#5F6368] hover:bg-transparent hover:text-[#202124]"
      >
        <ArrowLeft className="mr-2 h-4 w-4" />
        {auditRunning ? "Back to Progress" : "Back to Dashboard"}
      </Button>

      {auditRunning && (
        <div className="mb-4 flex items-center gap-3 rounded-lg border border-blue-200 bg-blue-50 px-4 py-3">
          <div className="h-2.5 w-2.5 shrink-0 animate-pulse rounded-full bg-blue-500" aria-hidden />
          <div className="text-sm text-blue-800">
            <span className="font-semibold">Live results — audit still running.</span>{" "}
            Showing {liveProgressLabel}. This page updates automatically as each page finishes.
          </div>
        </div>
      )}

      {isTagScanAudit && auditData ? (
        <TagScanSummary
          audit={auditData}
          projectId={effectiveProjectId}
          onSaveDraftBlueprint={tagScanDraftBlueprint ? handleSaveTagScanDraftBlueprint : undefined}
          savingDraftBlueprint={savingTagScanDraft}
          draftBlueprintMessage={tagScanDraftMessage}
        />
      ) : null}

      {isDeepScanAudit && auditData ? (
        <DeepScanSummary
          audit={auditData}
          onDownloadPartial={handleDownloadDeepScanPartial}
          onRetryFailed={
            canRetryDurableDeepScanPages
              ? handleRetryDeepScanFailedPages
              : undefined
          }
          retryingFailed={retryingDeepScanPages}
        />
      ) : null}

      {/* Page Scan summary banner (selected pages / completeness / per-page coverage)
      {isPageScanAudit && auditData ? (
        <PageScanSummary
          audit={auditData}
          onDownloadPartial={handleDownloadPageScanPartial}
        />
      ) : null}
      */}

      {/* CMS connect dialog — replaced by GTM deploy configuration */}
      {/* <AuditCmsConnectDialog ... /> */}

      <Dialog
        open={gtmDialogOpen}
        onOpenChange={(open) => {
          if (open) {
            if (deployPlatform === "gtm") {
              storeGtmOAuthAuditReturnUrl(buildAuditReturnUrl())
              const resumingOAuth =
                Boolean(effectiveProjectId && peekGtmOAuthResumeStep2(effectiveProjectId)) ||
                Boolean(effectiveProjectId && hasGtmOAuthPendingForProject(effectiveProjectId))
              if (!resumingOAuth && gtmSetupPhase !== "configuration") {
                setGtmSetupPhase("credentials")
              }
            }
            setGtmDialogOpen(true)
            return
          }
          gtmResumeOpenedRef.current = false
          setGtmDialogOpen(false)
        }}
      >
        <DialogContent className="sm:max-w-[900px] max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{deployConnectDialogTitle(deployPlatform)}</DialogTitle>
          </DialogHeader>
          {effectiveProjectId && gtmDialogOpen ? (
            <AutoTagConfigureForm
              key={`deploy-connect-${deployPlatform}-${effectiveProjectId}`}
              projectId={effectiveProjectId}
              defaultDeployOption={deployDefaultOption}
              connectOnly
              oauthAuditReturnUrl={buildAuditReturnUrl()}
              onSetupPhaseChange={setGtmSetupPhase}
              onConfigurationSaved={handleDeployConfigurationSaved}
              onClose={() => {
                gtmResumeOpenedRef.current = false
                setGtmDialogOpen(false)
              }}
            />
          ) : (
            <p className="text-sm text-muted-foreground">
              Link this audit to a project before connecting {deployPlatformLabel(deployPlatform)} for
              Auto Heal.
            </p>
          )}
        </DialogContent>
      </Dialog>

      <AlertDialog
        open={rollbackConfirmOpen}
        onOpenChange={(open) => {
          if (!open && rollingBackRowKey) return
          setRollbackConfirmOpen(open)
          if (!open) {
            setPendingRollbackKey(null)
            setPendingBulkRollbackKeys(null)
            setPendingRollback(null)
            setRollbackError(null)
          }
        }}
      >
        <AlertDialogContent className="w-[92vw] max-w-[900px] max-h-[85vh] overflow-hidden">
          <AlertDialogHeader>
            <AlertDialogTitle>
              {isEditorUser ? "Request Rollback" : "Roll back Auto Heal"}
            </AlertDialogTitle>
            <AlertDialogDescription asChild>
              <div className="text-sm text-muted-foreground">
                <div className="max-h-[58vh] overflow-y-auto pr-2">
                  {isEditorUser ? (
                    <div className="mb-2 rounded-md border border-indigo-200 bg-indigo-50 px-3 py-2 text-indigo-900">
                      This files a rollback request — an admin reviews, approves and
                      runs it. Nothing is removed until then.
                    </div>
                  ) : null}
                  {pendingBulkRollbackKeys && pendingBulkRollbackKeys.length > 1 ? (
                    <div className="mb-2">
                      You selected{" "}
                      <span className="font-medium text-foreground">
                        {pendingBulkRollbackKeys.length} issues
                      </span>{" "}
                      to roll back. Issues healed in the same deploy batch are rolled back together.
                    </div>
                  ) : (
                  <div className="mb-2">
                    {pendingRollback?.issueTypes?.length ||
                    pendingRollback?.categories?.length ? (
                      <>
                        You selected:{" "}
                        <span className="font-medium text-foreground">
                          {(pendingRollback.issueTypes?.length
                            ? pendingRollback.issueTypes
                            : pendingRollback.categories ?? []
                          ).join(", ")}
                        </span>
                        .
                      </>
                    ) : (
                      <>You selected an issue to roll back.</>
                    )}
                  </div>
                  )}
                  <div>
                    {(() => {
                      const lead = isEditorUser
                        ? "Once an admin approves and runs this request, we will"
                        : "We will"
                      if (deployPlatform === "adobe_launch") {
                        return `${lead} remove the Adobe Launch rules and data elements created by Auto Heal for this issue, then build and publish an updated ${launchPublishEnvironmentLabel(healPublishEnvironment).toLowerCase()} library.`
                      }
                      if (deployPlatform === "aep_websdk") {
                        return `${lead} remove the Web SDK send-event rule(s) created for the selected issue(s) and republish the library — other healed issues stay active. The shared XDM data element is removed only when the last healed issue is rolled back.`
                      }
                      return `${lead} remove the GTM tags, triggers, and variables created by Auto Heal for this issue and publish an updated container version.`
                    })()}
                  </div>
                  {pendingRollback?.scenarioTitle ? (
                    <div className="mt-2 text-foreground">
                      <span className="font-medium">Issue:</span>{" "}
                      {/* Quoted: element labels inside titles (e.g. Read More →) otherwise
                          read like dialog controls. */}
                      “{pendingRollback.scenarioTitle}”
                    </div>
                  ) : null}
                  {pendingRollback?.issueDetail ? (
                    <div className="mt-1 text-xs text-muted-foreground">
                      {pendingRollback.issueDetail}
                    </div>
                  ) : null}
                  {rollbackError ? (
                    <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                      {rollbackError}
                    </div>
                  ) : null}
                  {(() => {
                    const bullets = getRollbackExplanationBullets(
                      pendingRollback?.issueTypes ?? []
                    )
                    if (!bullets.length) return null
                    return (
                      <div className="mt-4 rounded-md border bg-background px-4 py-3">
                        <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-foreground">
                          What we will roll back
                        </div>
                        <ul className="list-disc pl-5 text-sm text-muted-foreground space-y-1">
                          {bullets.map((b, idx) => (
                            <li key={`rollback-${idx}-${b.slice(0, 24)}`}>{b}</li>
                          ))}
                        </ul>
                      </div>
                    )
                  })()}
                </div>
              </div>
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            {deployPlatform === "adobe_launch" && rollingBackRowKey ? (
              <Button
                type="button"
                variant="outline"
                disabled={!activeAdobeRollbackId || rollbackCancelling}
                onClick={() => handleCancelAdobeRollback().catch(() => {})}
              >
                {rollbackCancelling ? "Cancelling…" : "Cancel Rollback"}
              </Button>
            ) : (
              <AlertDialogCancel disabled={Boolean(rollingBackRowKey)}>
                Cancel
              </AlertDialogCancel>
            )}
            <AlertDialogAction
              className={isEditorUser ? undefined : "bg-red-600 hover:bg-red-700"}
              disabled={Boolean(rollingBackRowKey)}
              onClick={(e) => {
                e.preventDefault()
                handleRollbackProceed().catch(() => {})
              }}
            >
              {busyIdleEditorLabel(Boolean(rollingBackRowKey), isEditorUser, {
                busyEditor: "Sending…",
                busyOther: "Rolling back…",
                idleEditor: "Send request",
                idleOther: "Rollback",
              })}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <AlertDialog open={healFlowPreparing} onOpenChange={() => undefined}>
        <AlertDialogContent className="max-w-md">
          <AlertDialogHeader>
            <AlertDialogTitle>Preparing Auto Heal</AlertDialogTitle>
            <AlertDialogDescription asChild>
              <div className="flex items-center gap-3 text-sm text-muted-foreground">
                <div className="h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-indigo-700 border-t-transparent" />
                <span>Checking prerequisites and goal mappings…</span>
              </div>
            </AlertDialogDescription>
          </AlertDialogHeader>
        </AlertDialogContent>
      </AlertDialog>

      <AuditAdobeHealBlockersDialog
        open={adobeHealBlockersOpen}
        validation={adobeHealValidation}
        deployPlatform={deployPlatform}
        onOpenChange={(open) => {
          setAdobeHealBlockersOpen(open)
          if (!open && !adobeHealBlockersProceedingRef.current) {
            setAdobeHealValidation(null)
          }
        }}
        onProceed={handleAdobeHealBlockersProceed}
      />

      <AlertDialog
        open={healConfirmOpen}
        onOpenChange={(open) => {
          if (healDeploying) return
          setHealConfirmOpen(open)
          if (!open) {
            setPendingHeal(null)
            setHealTechnicalFixSnippets([])
            setShowHealTechnicalFix(false)
            setHealDeployError(null)
            setAdobeHealValidation(null)
            setHealGoalsSource(null)
          }
        }}
      >
        <AlertDialogContent className="w-[92vw] max-w-[900px] max-h-[85vh] overflow-hidden">
          <AlertDialogHeader>
            <AlertDialogTitle>
              {isEditorUser ? "Request Auto Heal" : "Auto Heal selected issues"}
            </AlertDialogTitle>
            <AlertDialogDescription asChild>
              <div className="text-sm text-muted-foreground">
                <div className="max-h-[58vh] overflow-y-auto pr-2">
                  {isEditorUser ? (
                    <div className="mb-2 rounded-md border border-indigo-200 bg-indigo-50 px-3 py-2 text-indigo-900">
                      This files an Auto Heal request — an admin reviews, approves and
                      runs the deploy. Nothing changes on the site until then.
                    </div>
                  ) : null}
                  <HealSelectedInteractionsSummary
                    rows={pendingHeal?.rows}
                    issueTypes={pendingHeal?.issueTypes}
                  />
                  {healDeploying ? (
                    <div className="mb-3 flex items-center gap-3 rounded-md border border-indigo-200 bg-indigo-50 px-3 py-3 text-indigo-900">
                      <Loader2 className="h-4 w-4 shrink-0 animate-spin" />
                      <span>
                        {isEditorUser
                          ? "Sending Auto Heal request…"
                          : "Starting Auto Heal deploy… This may take a moment."}
                      </span>
                    </div>
                  ) : null}
                  <div>
                    {(() => {
                      const lead = isEditorUser
                        ? "Once an admin approves and runs this request, we will"
                        : "We will"
                      if (deployPlatform === "gtm") {
                        return pendingHeal?.deployAllGoals
                          ? `${lead} deploy all goals and KPIs mapped to your selected issues, then start the full GTM deploy.`
                          : `${lead} auto-select the related goals and start GTM deploy for the selected issue.`
                      }
                      if (deployPlatform === "aep_websdk") {
                        return isEditorUser
                          ? `${lead} deploy Web SDK send-event rule(s) and the shared XDM data element for the selected issue(s), then republish the library.`
                          : "Nothing is written to Adobe until you press Confirm & Apply — Cancel leaves everything untouched."
                      }
                      return (() => {
                        if (pendingHeal?.deployAllGoals) {
                          return `${lead} deploy Adobe Launch rules and data elements mapped to your selected issues.`
                        }
                        if (healGoalsSource?.fromBlueprint) {
                          return "Define Goals are not saved yet. Auto Heal will create metrics from the audit tracking contracts (blueprint-generated), save them to the project, then deploy Adobe Launch rules."
                        }
                        if (healGoalsSource?.fromIndustry) {
                          return `${lead} auto-select industry KPI metrics for the selected issues, then deploy Adobe Launch configuration.`
                        }
                        return `${lead} auto-select related goals and deploy Adobe Launch configuration for the selected issue.`
                      })()
                    })()}
                  </div>
                  {adobeHealValidation?.healScope?.warningMessage ? (
                    <div
                      className={`mt-3 rounded-md border px-3 py-2 text-sm ${
                        adobeHealValidation.healScope.shouldWarnScope
                          ? "border-amber-300 bg-amber-50 text-amber-950"
                          : "border-slate-200 bg-slate-50 text-slate-800"
                      }`}
                    >
                      {adobeHealValidation.healScope.warningMessage}
                    </div>
                  ) : null}
                  {adobeHealValidation?.selectorWarnings?.length ? (
                    <div className="mt-3 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-950">
                      <div className="font-medium">CSS selector warnings</div>
                      <ul className="mt-1 list-disc space-y-1 pl-4">
                        {adobeHealValidation.selectorWarnings.slice(0, 5).map((message) => (
                          <li key={message}>{message}</li>
                        ))}
                      </ul>
                      {adobeHealValidation.selectorWarnings.length > 5 ? (
                        <div className="mt-1 text-xs">
                          +{adobeHealValidation.selectorWarnings.length - 5} more
                        </div>
                      ) : null}
                    </div>
                  ) : null}
                  {adobeHealValidation?.checks?.length ? (
                    <div className="mt-4 rounded-md border bg-background px-4 py-3">
                      <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-foreground">
                        Site prerequisite checks
                      </div>
                      <ul className="space-y-2 text-sm text-muted-foreground">
                        {adobeHealValidation.checks.map((check) => (
                          <li key={check.id} className="flex items-start gap-2">
                            <span
                              className={
                                check.passed ? "text-emerald-600" : "text-red-600"
                              }
                            >
                              {check.passed ? "✓" : "✗"}
                            </span>
                            <span>
                              <span className="font-medium text-foreground">
                                {check.label}:{" "}
                              </span>
                              {check.passed ? "OK" : check.message}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                  {(deployPlatform === "adobe_launch" || deployPlatform === "aep_websdk") && (
                    <div className="mt-4 rounded-md border bg-background px-4 py-3">
                      <label
                        htmlFor="heal-publish-environment"
                        className="mb-2 block text-xs font-semibold uppercase tracking-wide text-foreground"
                      >
                        Publish library to
                      </label>
                      <select
                        id="heal-publish-environment"
                        value={healPublishEnvironment}
                        onChange={(event) =>
                          setHealPublishEnvironment(
                            event.target.value as AdobeLaunchEmbedEnvironment
                          )
                        }
                        className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground"
                      >
                        {ADOBE_LAUNCH_EMBED_ENVIRONMENTS.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </select>
                      <p className="mt-2 text-xs text-muted-foreground">
                        {healPublishEnvironmentHint(healPublishEnvironment)}
                      </p>
                    </div>
                  )}
                  {deployPlatform === "gtm" && (
                    <div className="mt-4 rounded-md border bg-background px-4 py-3">
                      <div className="mb-1 text-xs font-semibold uppercase tracking-wide text-foreground">
                        Publish container
                      </div>
                      <p className="text-xs text-muted-foreground">
                        GTM Auto Heal publishes a new container version to your connected
                        account, container, and workspace from Configuration → App Integrations.
                      </p>
                    </div>
                  )}
                  {healDeployError ? (
                    <div className="mt-3 rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                        <span>{healDeployError}</span>
                        {isIntegrationTokenExpiredErrorMessage(healDeployError) ? (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            className="border-red-300 bg-white text-red-700 hover:bg-red-100"
                            onClick={handleConnectDeploy}
                          >
                            Open App Integrations
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  ) : null}
                  {(() => {
                    const bullets = getHealExplanationBullets(pendingHeal?.issueTypes ?? [])
                    if (!bullets.length) return null
                    return (
                      <div className="mt-4 rounded-md border bg-background px-4 py-3">
                        <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-foreground">
                          What we will fix
                        </div>
                        <ul className="list-disc pl-5 text-sm text-muted-foreground space-y-1">
                          {bullets.map((b, idx) => (
                            <li key={`${idx}-${b.slice(0, 24)}`}>{b}</li>
                          ))}
                        </ul>
                      </div>
                    )
                  })()}
                  {showHealTechnicalFix && healTechnicalFixSnippets.length > 0 && (
                    <div className="mt-4 rounded-md border border-slate-700 bg-slate-950 px-4 py-3">
                      <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-300">
                        Technical fix (from Define Goals)
                      </div>
                      {healTechnicalFixSnippets.map((snippet, idx) => (
                        <pre
                          key={`heal-fix-${idx}`}
                          className="mt-2 overflow-x-auto whitespace-pre-wrap font-mono text-[0.65rem] leading-relaxed text-emerald-200"
                        >
                          {snippet}
                        </pre>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between sm:space-x-0">
            <Button
              type="button"
              variant="outline"
              disabled={healTechnicalFixSnippets.length === 0}
              className="mt-0 w-full self-start sm:w-auto"
              title={
                healTechnicalFixSnippets.length === 0
                  ? "Link a project with Define Goals to generate Technical Fix snippets"
                  : "View data layer snippet from Define Goals"
              }
              onClick={() => setShowHealTechnicalFix((v) => !v)}
            >
              {showHealTechnicalFix ? "Hide technical fix" : "Show technical fix"}
            </Button>
            <div className="flex w-full flex-row flex-wrap justify-end gap-2 sm:mt-0 sm:w-auto">
              <AlertDialogCancel className="mt-0" disabled={healDeploying}>
                Cancel
              </AlertDialogCancel>
              <AlertDialogAction
                disabled={healDeploying}
                onClick={(e) => {
                  e.preventDefault()
                  handleAutoHealProceed().catch(() => {})
                }}
              >
                <span className="inline-flex items-center gap-2">
                  {healDeploying ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  {(() => {
                    if (healDeploying) {
                      return isEditorUser ? "Sending…" : "Starting deploy…"
                    }
                    if (isEditorUser) return "Send request"
                    if (deployPlatform === "aep_websdk") return "Confirm & Apply"
                    return "Proceed"
                  })()}
                </span>
              </AlertDialogAction>
            </div>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <GtmDeployProgressDialog
        key={activeImplementationId ?? "gtm-deploy-idle"}
        open={deployDialogOpen}
        implementationId={activeImplementationId}
        onOpenChange={(open) => {
          setDeployDialogOpen(open)
          if (
            !open &&
            deploySnapshot &&
            (deploySnapshot.done || deploySnapshot.failed || deploySnapshot.cancelled)
          ) {
            clearHealDeployUi(activeImplementationId)
          }
        }}
        platformLabel={deployPlatformLabel(deployPlatform)}
        playSound={false}
        onSnapshotChange={setDeploySnapshot}
        onComplete={() => {
          const implId =
            lastHealDeployRef.current?.result.implementationId ||
            activeImplementationId
          handleDeployComplete()
          window.setTimeout(() => {
            clearHealDeployUi(implId)
          }, 1200)
        }}
        onDeployFailed={(message) => {
          setDeployFailureMessage(message)
        }}
      />

      <GtmRollbackProgressDialog
        open={rollbackDialogOpen}
        phase={rollbackPhase}
        error={rollbackProgressError}
        warning={rollbackProgressWarning}
        onOpenChange={(open) => {
          setRollbackDialogOpen(open)
          // Keep running rollback alive when the user chooses "Run in background" / X.
          if (!open && rollbackPhase !== "running") {
            clearRollbackProgressUi()
          }
        }}
        platformLabel={deployPlatformLabel(deployPlatform)}
        onSnapshotChange={setRollbackSnapshot}
      />

      <AepRollbackProgressDialog
        open={aepRollbackDialogOpen}
        phase={aepRollbackPhase}
        error={rollbackProgressError}
        warning={rollbackProgressWarning}
        onOpenChange={(open) => {
          setAepRollbackDialogOpen(open)
          // Keep running rollback alive when the user chooses "Run in background" / X.
          if (!open && aepRollbackPhase !== "running") {
            clearRollbackProgressUi()
          }
        }}
        onSnapshotChange={setRollbackSnapshot}
      />

      <AlertDialog
        open={Boolean(deployFailureMessage)}
        onOpenChange={(open) => {
          if (!open) {
            setDeployFailureMessage(null)
            if (
              deploySnapshot?.failed ||
              deploySnapshot?.cancelled ||
              deploySnapshot?.done
            ) {
              clearHealDeployUi(activeImplementationId)
            }
          }
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {deployPlatformLabel(deployPlatform)} deploy failed
            </AlertDialogTitle>
            <AlertDialogDescription className="whitespace-pre-wrap text-left text-sm text-red-800">
              {deployFailureMessage}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogAction onClick={() => setDeployFailureMessage(null)}>
              OK
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {((deployPlatform === "adobe_launch" ||
        deployPlatform === "aep_websdk" ||
        deployPlatform === "gtm") &&
        (healVerifyRunning || healVerifyError || healScoreDeltaBanner)) ? (
        <div
          className={`mb-4 rounded-lg border px-4 py-3 text-sm ${healVerifyBannerClass(
            Boolean(healVerifyError),
            Boolean(healScoreDeltaBanner)
          )}`}
        >
          {healVerifyRunning ? (
            <div className="flex items-center gap-2">
              <div className="h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-indigo-700 border-t-transparent" />
              <span>
                {healVerifyRunningMessage(deployPlatform)}
              </span>
            </div>
          ) : null}
          {!healVerifyRunning && healScoreDeltaBanner ? (
            <span>
              {deployPlatform === "aep_websdk" || deployPlatform === "gtm"
                ? healScoreDeltaBanner
                : `Auto Heal verified. ${healScoreDeltaBanner}`}
            </span>
          ) : null}
          {healVerifyError ? <span>{healVerifyError}</span> : null}
        </div>
      ) : null}

      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="flex flex-wrap items-center gap-2 text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
            Diagnostic
            {auditData?.technical_details?.audit_type === "aep_websdk" && (
              <Badge
                variant="secondary"
                className="rounded-full border-0 bg-[#E0F2F1] px-2.5 py-0.5 text-xs font-medium text-[#00695C] hover:!bg-[#E0F2F1]"
              >
                AEP
              </Badge>
            )}
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            {canDownloadReport &&
            auditData &&
            isAuditRunFinished(auditData.overall_status, auditData) ? (
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-9 rounded-md border-[#E5E7EB] bg-white shadow-none hover:bg-[#F9FAFB]"
                    disabled={isDownloadingReport || loading}
                    title="Download audit report"
                  >
                    <FileDown className="mr-2 h-4 w-4" />
                    Download Report
                    <ChevronDown className="ml-2 h-4 w-4" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem onClick={() => handleDownloadReport("csv").catch(() => {})}>
                    <FileDown className="mr-2 h-4 w-4" />
                    Download as CSV
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => handleDownloadReport("xlsx").catch(() => {})}>
                    <FileDown className="mr-2 h-4 w-4" />
                    Download as Excel
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => handleDownloadReport("pdf").catch(() => {})}>
                    <FileDown className="mr-2 h-4 w-4" />
                    Download as PDF
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            ) : null}
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="mb-3 flex items-start justify-between gap-2">
              <p className="text-sm font-bold leading-5 text-[#202124]">Diagnostic Score</p>
              {overallScore !== null ? (
                <Badge
                  className={`shrink-0 rounded-full border-0 px-2.5 py-0.5 text-xs font-medium hover:!bg-inherit ${scoreStatus.bgColor} ${scoreStatus.textColor}`}
                >
                  {scoreStatus.label}
                </Badge>
              ) : null}
            </div>
            <div className="flex flex-1 items-center justify-center pt-1">
              <svg width="160" height="80" viewBox="0 0 240 120" className="overflow-visible">
                <path d={getArcPath(0, 180)} fill="none" stroke="#E5E7EB" strokeWidth="20" strokeLinecap="round" />
                {overallScore !== null && (
                  <path
                    d={getArcPath(0, scoreAngle)}
                    fill="none"
                    stroke={healthScoreStrokeColor(overallScore)}
                    strokeWidth="20"
                    strokeLinecap="round"
                  />
                )}
                <text x="120" y="82" textAnchor="middle" className="text-5xl font-bold" fill="#202124">
                  {overallScore !== null ? overallScore : "--"}
                </text>
                <text x="120" y="102" textAnchor="middle" className="text-base" fill="#5F6368">
                  {overallScore !== null ? "out of 100" : ""}
                </text>
              </svg>
            </div>
          </div>

          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold leading-5 text-[#202124]">Total Pages Scanned</span>
              <FileText className="h-6 w-6 text-[#198754]" strokeWidth={1.5} aria-hidden />
            </div>
            <p className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]">
              {auditMetrics.totalPagesScanned}
            </p>
            <p className="mt-1 text-xs font-medium text-[#5F6368]">pages included</p>
          </div>

          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold leading-5 text-[#202124]">Total Issues Found</span>
              <AlertCircle className="h-6 w-6 text-[#C62828]" strokeWidth={1.5} aria-hidden />
            </div>
            <p className="mt-3 text-3xl font-extrabold leading-tight text-[#C62828]">
              {auditMetrics.totalIssuesFound}
            </p>
            <p className="mt-1 text-xs font-medium text-[#5F6368]">across scanned pages</p>
          </div>

          <div className="flex min-h-[130px] min-w-0 flex-col rounded-lg border border-[#E5E7EB] bg-white p-5">
            <div className="flex items-center justify-between">
              <span className="text-sm font-bold leading-5 text-[#202124]">Diagnosis On</span>
              <Calendar className="h-6 w-6 text-[#198754]" strokeWidth={1.5} aria-hidden />
            </div>
            <div className="mt-3 min-w-0 space-y-0.5">
              <p className="text-xl font-extrabold leading-tight text-[#202124]">{diagnosisDateLabel}</p>
              <p className="text-base font-semibold leading-tight text-[#202124]">{diagnosisTimeLabel}</p>
              {diagnosisDurationLabel ? (
                <p className="text-xs font-medium leading-tight text-[#5F6368]">
                  Duration: {diagnosisDurationLabel}
                </p>
              ) : null}
            </div>
          </div>
        </div>
      </div>

      {/* Deep Scan summary already shows rich coverage; keep chip grid for other scan types. */}
      {!isDeepScanAudit && !isPageScanAudit ? <AuditCoverageSummary audit={auditData} /> : null}

      {/* Row 2: Issue Summary */}
      <div className="space-y-4">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">Issue Summary</h2>
          <p className="mt-1 text-sm text-[#5F6368]">
            Overview of Issues by accuracy and impact.
          </p>
        </div>

        {healFlowError ? (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
            <div className="flex items-start justify-between gap-3">
              <span>{healFlowError}</span>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="h-7 shrink-0 px-2 text-amber-900 hover:bg-amber-100"
                onClick={() => setHealFlowError(null)}
              >
                Dismiss
              </Button>
            </div>
          </div>
        ) : null}

        {requestNotice ? (
          <div className="flex items-start justify-between gap-3 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2">
            <p className="text-xs text-emerald-900">
              {requestNotice === "rollback"
                ? "Rollback request sent for approval. An admin will review and run it — track the status on your "
                : "Auto Heal request sent for approval. An admin will review and run it — track the status on your "}
              <Link
                to="/approvals"
                className="font-semibold underline underline-offset-2 hover:text-emerald-950"
              >
                My Requests
              </Link>{" "}
              page.
            </p>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="h-7 shrink-0 px-2 text-emerald-900 hover:bg-emerald-100"
              onClick={() => setRequestNotice(null)}
            >
              Dismiss
            </Button>
          </div>
        ) : null}

        {isAdminUser ? (
          // P2: platform connections (and their credentials) are admin work —
          // editors file requests without ever seeing connect UI, viewers are
          // read-only.
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-gray-200 pb-3">
            <div className="max-w-xl space-y-1">
              <p className="text-xs text-gray-600">
                {deployConnectBannerText(deployConfigured, deployPlatform)}
              </p>
            </div>
            <Button
              type="button"
              size="sm"
              variant="outline"
              className={
                deployConfigured
                  ? "shrink-0 gap-1.5 border-gray-200 text-gray-700 hover:bg-gray-50"
                  : "shrink-0 gap-1.5 border-indigo-200 text-indigo-700 hover:bg-indigo-50"
              }
              title={
                deployConfigured
                  ? `Update ${deployPlatformLabel(deployPlatform)} connection`
                  : healConnectDisabledTitle
              }
              onClick={() => {
                handleConnectDeploy()
              }}
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden />
              {deployConnectButtonLabel(deployConfigured, deployPlatform)}
            </Button>
          </div>
        ) : null}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
              {([
                {
                  key: "all",
                  title: "Overview",
                  icon: LayoutGrid,
                  iconBorder: "border-purple-400",
                  iconColor: "text-purple-600",
                  lines: ["All results in one view—see what's working and what needs fixing."],
                  count: johariCounts.total,
                },
                {
                  key: "open",
                  title: "Accurate",
                  icon: ThumbsUp,
                  iconBorder: "border-green-500",
                  iconColor: "text-green-600",
                  lines: ["Tagged accurate? → yes", "In digital analytics? → yes"],
                  count: johariCounts.open,
                },
                {
                  key: "blind",
                  title: "Mistracked",
                  icon: AlertTriangle,
                  iconBorder: "border-amber-400",
                  iconColor: "text-amber-600",
                  lines: ["Tagged accurate? → no", "In digital analytics? → yes"],
                  count: johariCounts.blind,
                },
                {
                  key: "hiddenUnknown",
                  title: "Dark Data",
                  icon: EyeOff,
                  iconBorder: "border-slate-400",
                  iconColor: "text-slate-600",
                  lines: ["Tagged accurate? → no", "In digital analytics? → no"],
                  count: johariCounts.hiddenUnknown,
                },
                {
                  key: "orphan",
                  title: "Unutilized",
                  icon: AlertCircle,
                  iconBorder: "border-violet-400",
                  iconColor: "text-violet-600",
                  lines: ["Tagged accurate? → yes", "In digital analytics? → no"],
                  count: johariCounts.orphan,
                },
              ] as const satisfies ReadonlyArray<{
                key: JohariFilter
                title: string
                icon: typeof LayoutGrid
                iconBorder: string
                iconColor: string
                lines: readonly string[]
                count: number
              }>).map((q) => {
                const Icon = q.icon
                return (
                  <button
                    key={q.key}
                    type="button"
                    onClick={() => setJohariFilter(q.key)}
                    className={`rounded-lg border border-[#E5E7EB] bg-white p-4 text-left transition-all hover:shadow-sm ${
                      johariFilter === q.key ? "ring-2 ring-[#198754]" : ""
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div
                        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full border-2 bg-white ${q.iconBorder}`}
                        aria-hidden
                      >
                        <Icon className={`h-4 w-4 ${q.iconColor}`} strokeWidth={2.25} />
                      </div>
                      <div className="text-2xl font-extrabold tabular-nums text-[#202124]">{q.count}</div>
                    </div>
                    <div className="mt-3 text-sm font-bold text-[#202124]">{q.title}</div>
                    <div className="mt-1.5 space-y-0.5 text-xs leading-snug text-[#5F6368]">
                      {q.lines.map((line) => (
                        <div key={line}>{line}</div>
                      ))}
                    </div>
                  </button>
                )
              })}
        </div>

        {diagnosisScopeBanner ? (
          <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2 text-sm text-blue-900">
            Diagnosis scope: <span className="font-semibold text-blue-800">{diagnosisScopeBanner}</span>
          </div>
        ) : null}

          {urlGroups.length > 0 ? (
            <AuditResultsFiltersPanel
              filters={rowFilters}
              onChange={setRowFilters}
              issueTypes={rowFilterMeta.issueTypes}
              healChannels={rowFilterMeta.healChannels}
              interactionTypes={rowFilterMeta.interactionTypes}
              healUsers={rowFilterMeta.healUsers}
              summary={{
                active: rowFilterMeta.summary.active,
                rolledBack: rowFilterMeta.summary.rolledBack,
                healed: rowFilterMeta.summary.healed,
              }}
              collapseAllLabel={areAllExpanded ? "Collapse All" : "Expand All"}
              onCollapseAll={toggleAllUrls}
              selectAllLabel={allHealableRowsSelected ? "Deselect All" : "Select All"}
              selectAllDisabled={selectableForAutoHealEntries.length === 0}
              selectAllTitle={connectOrEmptyTitle(
                deployConfigured,
                healConnectDisabledTitle,
                selectableForAutoHealEntries.length === 0,
                "No issues available for Auto Heal (already healed rows are excluded)"
              )}
              onSelectAll={() => {
                if (!deployConfigured) {
                  openConnectForHeal()
                  return
                }
                if (allHealableRowsSelected) {
                  clearAllHealableSelections()
                } else {
                  selectAllHealableIssues()
                }
              }}
              selectHealedLabel={
                allRollbackRowsSelected ? "Deselect Healed" : "Select Healed"
              }
              onSelectHealed={
                rollbackReadyEntries.length > 0
                  ? () => {
                      if (!deployConfigured) {
                        openConnectForHeal()
                        return
                      }
                      if (allRollbackRowsSelected) {
                        clearAllRollbackSelections()
                      } else {
                        selectAllRollbackReadyIssues()
                      }
                    }
                  : undefined
              }
              selectHealedDisabled={rollbackReadyEntries.length === 0}
              selectHealedTitle={connectOrEmptyTitle(
                deployConfigured,
                healConnectDisabledTitle,
                rollbackReadyEntries.length === 0,
                "No auto-healed issues available to roll back"
              )}
              allRowsSelected={allHealableRowsSelected}
              showRunActions={showRunActionsButton && !isViewerUser}
              selectedCount={selectedHealCount}
              onAutoHealAll={
                isViewerUser
                  ? undefined
                  : () => {
                      if (!deployConfigured && !isEditorUser) {
                        openConnectForHeal()
                        return
                      }
                      handleToolbarHealNow()
                    }
              }
              onRunActions={() => {
                if (!deployConfigured && !isEditorUser) {
                  openConnectForHeal()
                  return
                }
                handleRunActions()
              }}
              autoHealDisabled={!effectiveProjectId}
              autoHealTitle={projectOrEditorTitle(
                Boolean(effectiveProjectId),
                isEditorUser,
                "Request a heal for all goals mapped to every selected issue",
                "Deploy all goals mapped to every selected issue"
              )}
              runActionsDisabled={!effectiveProjectId}
              runActionsTitle={projectOrEditorTitle(
                Boolean(effectiveProjectId),
                isEditorUser,
                `Request auto heal for ${selectedHealCount} selected issues`,
                `Run auto heal for ${selectedHealCount} selected issues`
              )}
              showAutoHealShimmer={deployConfigured && allHealableRowsSelected}
              showRollBackActions={showRollBackActionsButton && !isViewerUser}
              rollbackSelectedCount={selectedRollbackCount}
              onRollBackActions={() => {
                if (!deployConfigured && !isEditorUser) {
                  openConnectForHeal()
                  return
                }
                handleToolbarRollBack()
              }}
              rollBackActionsDisabled={!effectiveProjectId}
              rollBackActionsTitle={projectOrEditorTitle(
                Boolean(effectiveProjectId),
                isEditorUser,
                `Request rollback for ${selectedRollbackCount} selected issues`,
                `Roll back ${selectedRollbackCount} selected issues`
              )}
              allRollbackRowsSelected={allRollbackRowsSelected}
              onRollBackAll={
                isViewerUser
                  ? undefined
                  : () => {
                      if (!deployConfigured && !isEditorUser) {
                        openConnectForHeal()
                        return
                      }
                      handleToolbarRollBack()
                    }
              }
              rollBackAllDisabled={!effectiveProjectId}
              rollBackAllTitle={projectOrEditorTitle(
                Boolean(effectiveProjectId),
                isEditorUser,
                "Request rollback for all selected auto-healed issues",
                "Roll back all selected auto-healed issues"
              )}
              showRollBackAllShimmer={deployConfigured && allRollbackRowsSelected}
              runActionsLabel={isEditorUser ? "Request Auto Heal" : undefined}
              rollBackActionsLabel={isEditorUser ? "Request Rollback" : undefined}
              autoHealAllLabel={isEditorUser ? "Request Heal for All" : undefined}
              rollBackAllLabel={isEditorUser ? "Request Rollback for All" : undefined}
            />
          ) : null}

          {urlGroups.length === 0 && (
            <div className="text-sm text-gray-500">
              {auditRunning
                ? "Waiting for the first page to finish… results will appear here automatically."
                : "No issues found across URLs."}
            </div>
          )}

          {visibleUrlGroups.map((ug, uIdx) => {
              const urlGroupScenarioCount = (ug.allCategories ?? []).reduce(
                (count, cat) => count + (cat.iterations?.length ?? 0),
                0
              )
              const urlStillScanning = auditRunning && urlGroupScenarioCount === 0
              return (
            <div
              key={ug.url + '-' + uIdx}
              className="overflow-hidden rounded-lg border border-[#E5E7EB] bg-white"
            >
              {/* URL header */}
              <div className="flex min-w-0 items-center justify-between gap-3 px-4 py-3">
                <div className="flex min-w-0 items-center gap-2">
                  <button
                    type="button"
                    onClick={() => toggleUrl(ug.url)}
                    aria-expanded={expandedUrls.has(ug.url)}
                    aria-controls={`url-box-${uIdx}`}
                    className="shrink-0 rounded p-1 hover:bg-gray-100"
                    title={expandedUrls.has(ug.url) ? "Collapse" : "Expand"}
                  >
                    {expandedUrls.has(ug.url) ? (
                      <ChevronDown className="h-4 w-4 text-gray-600" />
                    ) : (
                      <ChevronRight className="h-4 w-4 text-gray-600" />
                    )}
                  </button>
              <a
                    href={(() => {
                      try {
                    const raw = String(ug.url ?? '');
                        if (!raw) return '#';
                        return raw.startsWith('http') ? raw : `https://${raw}`;
                      } catch {
                        return '#';
                      }
                    })()}
                    target="_blank" 
                    rel="noopener noreferrer"
                    className="min-w-0 truncate text-sm font-medium text-emerald-700 hover:text-emerald-800 hover:underline"
                    title={ug.url}
                  >
                    {String(ug.url ?? "")}
                  </a>
                </div>
              <div className="shrink-0 whitespace-nowrap text-sm text-gray-500">
                {urlStillScanning
                  ? "Scanning…"
                  : (() => {
                  const url = String(ug.url ?? "")
                  const allRows = filterAuditTableRows(
                    applyRowsForAudit(buildRowsForUrlGroup(ug, johariFilter)),
                    rowFilters,
                    healRecords,
                    url
                  )
                  const totalScenarios = allRows.length
                  const failScenarios = allRows.filter(
                    (r) => String(r?.status ?? "").toUpperCase() === "FAIL"
                  ).length
                  const warnScenarios = allRows.filter(
                    (r) => String(r?.status ?? "").toUpperCase() === "WARN"
                  ).length
                  const orphanScenarios = allRows.filter(
                    (r) => String(r?.status ?? "").toUpperCase() === "ORPHAN"
                  ).length
                  const parts = [`${totalScenarios} scenario(s)`]
                  if (johariFilter === "blind") {
                    parts.push(`${warnScenarios} mistracked`)
                  } else if (johariFilter === "hiddenUnknown") {
                    parts.push(`${failScenarios} dark data`)
                  } else if (johariFilter === "orphan") {
                    parts.push(`${orphanScenarios} unutilized`)
                  } else {
                    if (failScenarios > 0) parts.push(`${failScenarios} dark data`)
                    if (warnScenarios > 0) parts.push(`${warnScenarios} mistracked`)
                    if (orphanScenarios > 0) parts.push(`${orphanScenarios} unutilized`)
                  }
                  return parts.join(" • ")
                })()}
              </div>
              </div>

              {/* URL content */}
              {expandedUrls.has(ug.url) && (
                <div id={`url-box-${uIdx}`} className="overflow-hidden rounded-b-xl border-t border-gray-100">
                  {(!ug.allCategories || ug.allCategories.length === 0) && (
                    <div className="px-4 py-3 text-sm text-gray-500">
                      {urlStillScanning
                        ? "This page is still being audited. Results will appear here when it finishes."
                        : "No scenario rows found for this URL."}
                    </div>
                  )}

                  {/* Table structure for scenarios (Page Results sheet) */}
                  {ug.allCategories && ug.allCategories.length > 0 && (
                    <div className="w-full max-w-full overflow-x-auto">
                      <table className="w-full min-w-[1100px] table-fixed border-collapse bg-white">
                        <colgroup>
                          <col className="w-[11%]" />
                          <col className="w-[12%]" />
                          <col className="w-[9%]" />
                          <col className="w-[9%]" />
                          <col className="w-[14%]" />
                          <col className="w-[12%]" />
                          <col className="w-[5%]" />
                          <col className="w-[16%]" />
                          <col className="w-[12%]" />
                        </colgroup>
                        <thead>
                          <tr className="border-b border-[#E5E7EB] bg-[#F3F4F6]">
                            <th className={AUDIT_TABLE_HEADER_CLASS}>Interaction Type</th>
                            <th className={AUDIT_TABLE_HEADER_CLASS}>Tracking Event</th>
                            <th className={AUDIT_TABLE_HEADER_CLASS}>Metadata</th>
                            <th className={AUDIT_TABLE_HEADER_CLASS}>Issue Type</th>
                            <th className={AUDIT_TABLE_HEADER_CLASS}>Detail</th>
                            <th className={AUDIT_TABLE_HEADER_CLASS}>Technical Fix</th>
                            <th className={`${AUDIT_TABLE_HEADER_CLASS} text-center`}>Select</th>
                            <th
                              className={`${AUDIT_TABLE_HEADER_CLASS} ${
                                deployConfigured ? "" : "text-gray-400"
                              }`}
                              title={!deployConfigured ? healConnectDisabledTitle : undefined}
                            >
                              Auto Heal
                            </th>
                            <th className={AUDIT_TABLE_HEADER_CLASS}>
                              Heal Status
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          {(() => {
                            const url = String(ug.url ?? "")
                            const allRowsUnfiltered = applyRowsForAudit(
                              buildRowsForUrlGroup(ug, johariFilter)
                            )
                            const allRows = filterAuditTableRows(
                              allRowsUnfiltered,
                              rowFilters,
                              healRecords,
                              url
                            )

                            const currentPage = Math.max(1, scenarioPageByUrl[ug.url] || 1)
                            const totalPages = Math.max(1, Math.ceil(allRows.length / ISSUE_LIST_SCENARIO_PAGE_SIZE))
                            const pageSafe = Math.min(currentPage, totalPages)
                            const start = (pageSafe - 1) * ISSUE_LIST_SCENARIO_PAGE_SIZE
                            const end = start + ISSUE_LIST_SCENARIO_PAGE_SIZE
                            const pageRows = allRows.slice(start, end)

                            return (
                              <>
                                {allRows.length === 0 ? (
                                  <tr>
                                    <td colSpan={9} className="px-4 py-6 text-center text-sm text-gray-500">
                                      {(() => {
                                        if (allRowsUnfiltered.length === 0) {
                                          if (urlStillScanning) {
                                            return "This page is still being audited. Results will appear here when it finishes."
                                          }
                                          return "No scenario rows found for this URL."
                                        }
                                        return "No rows match the current filters."
                                      })()}
                                    </td>
                                  </tr>
                                ) : null}
                                {pageRows.map((row: any, rIdx: number) => {
                              {/* const impact = getScenarioImpact(
                                row.category,
                                row.scenario_id,
                                row.status,
                                row.recommendation,
                                row.details,
                                row.scenario_title,
                              )
                              const displayRecommendation = getScenarioRecommendation(
                                row.scenario_id,
                                row.status,
                                row.recommendation,
                                row.scenario_title,
                              ) */}
                              const status = String(row.status ?? '').toUpperCase()
                              const rowKey = String(
                                row.key ||
                                  buildIssueRowKey(
                                    row.category,
                                    row.scenario_id,
                                    row.scenario_title,
                                    row.iterationIndex ?? rIdx
                                  )
                              )
                              const severity = getDarkSeverityForCategory(row.category, row.status)
                              // heal_supported === false is stamped by the AEP audit engine on
                              // rows with no fix recipe (infrastructure findings like 404 page
                              // tagging) — offering the button there only produced an error.
                              const healStorageKeyForGate = healRecordStorageKey(
                                ug.url,
                                rowKey
                              )
                              const healRecordForGate =
                                healRecords[healStorageKeyForGate]
                              // After rollback, Adobe verification may have left the row as
                              // PASS/Accurate — still offer Auto Heal so the cycle can restart.
                              const rolledBackNeedsReheal =
                                Boolean(healRecordForGate?.rolledBack) &&
                                (healRecordForGate?.history ?? []).some(
                                  (event) => event.action === "healed"
                                )
                              const showHealNow =
                                !isTagScanAudit &&
                                (status === "FAIL" ||
                                  status === "WARN" ||
                                  rolledBackNeedsReheal) &&
                                row.heal_supported !== false
                              const showRollbackAction = isHealRecordReadyForRollback(
                                healRecordForGate,
                                deployPlatform
                              )
                              // Keep Select + Rollback visible after Adobe verification flips
                              // the row to Accurate (PASS); otherwise Rollback only appears on refresh.
                              const showHealActions =
                                !isViewerUser && (showHealNow || showRollbackAction)
                              const showSelectCheckbox = showHealActions
                              const issueTypeLabel = isTagScanAudit
                                ? row.issueTypeLabel
                                : scenarioStatusDisplayLabel(row.status)
                              const enriched = isTagScanAudit
                                ? {
                                    interactionType: row.interactionType,
                                    interaction: row.interaction,
                                    metadata: row.metadata,
                                    issueType: row.issueTypeLabel,
                                    technicalFix: TAG_SCAN_TECHNICAL_FIX_LABEL,
                                    technicalFixAvailable: false,
                                  }
                                : enrichAuditRow(
                                    {
                                      scenario_id: row.scenario_id,
                                      scenario_title: row.scenario_title,
                                      category: row.category,
                                      status: row.status,
                                      details: row.raw_details || row.details,
                                      ui_details: row.details,
                                      evidence: row.evidence,
                                      recommendation: row.recommendation,
                                      source_url: ug.url,
                                      interaction_filter_key:
                                        row.interactionFilterKey ?? undefined,
                                      expected_contract: row.expected_contract ?? undefined,
                                      observed_contract: row.observed_contract ?? undefined,
                                      prescriptive_mode: row.prescriptive_mode,
                                      element_metadata: row.element_metadata ?? undefined,
                                      gap_details: row.gap_details,
                                      gap_code: row.gap_code,
                                    },
                                    ug.url,
                                    goalMetrics,
                                    resolvedAuditType,
                                    issueTypeLabel
                                  )
                              return (
                                <tr
                                  key={`${row.category}-${row.scenario_id || rIdx}-${rIdx}`}
                                  className={`border-b border-[#E5E7EB] transition-colors hover:bg-[#F3F4F6] ${
                                    rIdx % 2 === 1 ? "bg-[#F9FAFB]" : "bg-white"
                                  }`}
                                >
                                  <td className={AUDIT_TABLE_CELL_CLASS}>
                                    <div className="truncate font-medium text-gray-800" title={row.interactionType}>
                                      {row.interactionType}
                                    </div>
                                  </td>
                                  <td className={AUDIT_TABLE_CELL_CLASS}>
                                    <TooltipProvider>
                                      <Tooltip>
                                        <TooltipTrigger asChild>
                                          <div className="line-clamp-3 cursor-help break-words font-medium text-gray-900">
                                            {row.interaction}
                                          </div>
                                        </TooltipTrigger>
                                        <TooltipContent side="top" className="max-w-xs p-2 text-xs bg-gray-900 text-white z-50">
                                          <p className="font-medium">{row.scenario_title ?? "—"}</p>
                                          <p className="mt-1 text-gray-300">Category: {row.category ?? "N/A"}</p>
                                          <p className="text-gray-400">Severity: {severity}</p>
                                        </TooltipContent>
                                      </Tooltip>
                                    </TooltipProvider>
                                  </td>
                                  <td className={AUDIT_TABLE_CELL_CLASS}>
                                    <TooltipProvider>
                                      <Tooltip>
                                        <TooltipTrigger asChild>
                                          <div
                                            className={`line-clamp-3 cursor-help break-words ${
                                              /^(not applicable|-)$/i.test(
                                                String(row.metadata ?? "").trim()
                                              )
                                                ? "text-center text-gray-500"
                                                : "text-gray-700"
                                            }`}
                                          >
                                            {row.metadata}
                                          </div>
                                        </TooltipTrigger>
                                        <TooltipContent side="top" className="max-w-xl p-3 text-sm bg-gray-900 text-white z-50">
                                          <p className="whitespace-normal">{enriched.metadata}</p>
                                        </TooltipContent>
                                      </Tooltip>
                                    </TooltipProvider>
                                  </td>
                                  <td className={AUDIT_TABLE_CELL_CLASS}>
                                    <div className="flex flex-col gap-0.5">
                                      <span
                                        className={`inline-flex w-fit text-xs font-medium whitespace-nowrap ${issueTypeTextClass(status)}`}
                                      >
                                        {row.issueTypeLabel}
                                      </span>
                                      {/* {row.healPossibilityLabel ? (
                                        <span
                                          className={`text-[0.65rem] font-medium whitespace-nowrap ${healPossibilityTextClass(
                                            row.healPossibilityLabel
                                          )}`}
                                          title={`Heal confidence: ${row.healConfidence ?? "partial"}`}
                                        >
                                          {row.healPossibilityLabel}
                                        </span>
                                      ) : null} */}
                                      {ENV_CLASSIFY_LABEL && row.healChannelLabel ? (
                                        <span
                                          className={`text-[0.65rem] font-medium whitespace-nowrap ${healChannelTextClass(
                                            row.healChannelLabel
                                          )}`}
                                          title="Whether this row is fixed via Adobe Launch deploy, CMS, or embed script"
                                        >
                                          {row.healChannelLabel}
                                        </span>
                                      ) : null}
                                    </div>
                                  </td>
                                  <td className={AUDIT_TABLE_CELL_CLASS}>
                                    <TooltipProvider>
                                      <Tooltip>
                                        <TooltipTrigger asChild>
                                          <div className="line-clamp-4 cursor-help whitespace-pre-line break-words text-gray-700">
                                            {row.details ?? '—'}
                                          </div>
                                        </TooltipTrigger>
                                        <TooltipContent side="top" className="max-w-xl p-3 text-sm bg-gray-900 text-white z-50">
                                          <p className="whitespace-pre-line">{row.details ?? '—'}</p>
                                        </TooltipContent>
                                      </Tooltip>
                                    </TooltipProvider>
                                  </td>
                                  {/* <td className="px-4 py-3 align-top">
                                    <TooltipProvider>
                                      <Tooltip>
                                        <TooltipTrigger asChild>
                                          <div className="text-[0.7rem] text-gray-700 line-clamp-3 cursor-help break-words">
                                            {impact}
                                          </div>
                                        </TooltipTrigger>
                                        <TooltipContent side="top" className="max-w-xl p-3 text-sm bg-gray-900 text-white z-50">
                                          <p className="whitespace-normal">{impact}</p>
                                        </TooltipContent>
                                      </Tooltip>
                                    </TooltipProvider>
                                  </td>
                                  <td className="px-4 py-3 align-top">
                                    <TooltipProvider>
                                      <Tooltip>
                                        <TooltipTrigger asChild>
                                          <div className="text-[0.7rem] text-gray-700 line-clamp-3 cursor-help whitespace-pre-line break-words">
                                            {displayRecommendation ?? '—'}
                                          </div>
                                        </TooltipTrigger>
                                        <TooltipContent side="top" className="max-w-xl p-3 text-sm bg-gray-900 text-white z-50">
                                          <p className="whitespace-pre-line">{displayRecommendation ?? '—'}</p>
                                        </TooltipContent>
                                      </Tooltip>
                                    </TooltipProvider>
                                  </td> */}
                                  <td className={AUDIT_TABLE_CELL_CLASS}>
                                    {isTagScanAudit ? (
                                      <span className="block text-center text-gray-400">
                                        {TAG_SCAN_TECHNICAL_FIX_LABEL}
                                      </span>
                                    ) : (
                                    <TooltipProvider>
                                      <Tooltip>
                                        <TooltipTrigger asChild>
                                          <div
                                            className={`line-clamp-4 cursor-help whitespace-pre-wrap break-words ${
                                              enriched.technicalFixAvailable
                                                ? "text-gray-700"
                                                : "text-gray-400"
                                            }`}
                                          >
                                            {enriched.technicalFixAvailable ? enriched.technicalFix : "—"}
                                          </div>
                                        </TooltipTrigger>
                                        <TooltipContent
                                          side="top"
                                          className="max-w-2xl p-3 text-xs bg-gray-900 text-white z-50"
                                        >
                                          <p className="whitespace-pre-wrap">
                                            {enriched.technicalFixAvailable ? enriched.technicalFix : "—"}
                                          </p>
                                        </TooltipContent>
                                      </Tooltip>
                                    </TooltipProvider>
                                    )}
                                  </td>
                                  <td className={AUDIT_TABLE_CELL_CLASS}>
                                    {showSelectCheckbox ? (
                                      <input
                                        type="checkbox"
                                        className="h-4 w-4 rounded border-gray-300 text-green-600 focus:ring-green-500 disabled:cursor-not-allowed disabled:opacity-50"
                                        aria-label="Select issue"
                                        disabled={!deployConfigured && !isEditorUser}
                                        title={!deployConfigured ? healConnectDisabledTitle : undefined}
                                        checked={!!selectedIssuesByUrl[ug.url]?.[rowKey]}
                                        onChange={(e) => {
                                          if (!deployConfigured) return
                                          const checked = e.target.checked
                                          const url = String(ug?.url ?? "")
                                          if (!url) return
                                          setSelectedIssuesByUrl((prev) => {
                                            const perUrl = { ...(prev[url] ?? {}) }
                                            if (!checked) {
                                              delete perUrl[rowKey]
                                            } else {
                                              perUrl[rowKey] = {
                                                key: rowKey,
                                                category: String(row.category ?? ""),
                                                scenario_id: row.scenario_id,
                                                scenario_title: row.scenario_title,
                                                source_url: url,
                                                details: row.details,
                                                raw_details: row.raw_details,
                                                status: row.status,
                                                evidence: row.evidence,
                                                recommendation: row.recommendation,
                                                expected_contract: row.expected_contract ?? null,
                                                observed_contract: row.observed_contract ?? null,
                                                interaction_filter_key:
                                                  row.interactionFilterKey ?? null,
                                                gap_code: row.gap_code ?? null,
                                                prescriptive_mode: row.prescriptive_mode,
                                                // Phase 3: element address rides with the row.
                                                element_metadata:
                                                  row.element_metadata ?? undefined,
                                              }
                                            }
                                            return { ...prev, [url]: perUrl }
                                          })
                                        }}
                                      />
                                    ) : (
                                      <span className="block text-center text-gray-400">
                                        {isTagScanAudit ? TAG_SCAN_NOT_IN_SCOPE_LABEL : "—"}
                                      </span>
                                    )}
                                  </td>
                                  <td className={AUDIT_TABLE_CELL_CLASS}>
                                    {showHealActions ? (
                                      (() => {
                                        const healStorageKey = healStorageKeyForGate
                                        const healRecord = healRecords[healStorageKey]
                                        // Live request state replaces the action button only
                                        // while the request is in flight; terminal outcomes
                                        // (healed/failed/rejected/…) fall through so the row
                                        // always keeps a re-request path.
                                        const rowRequest = deployRequestByStorageKey[healStorageKey]
                                        if (rowRequest && !isTerminalRunState(rowRequest)) {
                                          const description = describeDeployRequest(rowRequest)
                                          return (
                                            <span
                                              className={`inline-flex max-w-[160px] items-center rounded border px-2 py-0.5 text-[0.6rem] leading-tight ${
                                                requestChipToneClasses[description.tone] ??
                                                requestChipToneClasses.muted
                                              }`}
                                              title={description.comment || description.label}
                                            >
                                              {description.label}
                                            </span>
                                          )
                                        }
                                        const isRowSelected = Boolean(
                                          selectedIssuesByUrl[ug.url]?.[rowKey]
                                        )
                                        const showRollback = isHealRecordReadyForRollback(
                                          healRecord,
                                          deployPlatform
                                        )
                                        const showAdobeHealed =
                                          deployPlatform === "adobe_launch" && showRollback
                                        const isRowHealInProgress =
                                          Boolean(activeImplementationId) &&
                                          activeHealRowKeySet.has(healStorageKey)
                                        const isRowRollbackInProgress =
                                          (activeRollbackRowKeySet.has(healStorageKey) ||
                                            activeRollbackStorageKeys.includes(healStorageKey)) &&
                                          (rollbackPhase === "running" ||
                                            aepRollbackPhase === "running")

                                        if (isRowHealInProgress) {
                                          const progress = Math.round(
                                            deploySnapshot?.progress ?? 0
                                          )
                                          const failed = Boolean(deploySnapshot?.failed)
                                          const cancelled = Boolean(
                                            deploySnapshot?.cancelled
                                          )
                                          const done = Boolean(deploySnapshot?.done)
                                          const { label, borderClass, fillClass } =
                                            deployProgressUi({
                                              failed,
                                              cancelled,
                                              done,
                                              progress,
                                            })
                                          return (
                                            <button
                                              type="button"
                                              onClick={() => setDeployDialogOpen(true)}
                                              title="Click to view deployment details"
                                              className={`relative h-7 w-full max-w-[7.75rem] overflow-hidden rounded-md border text-xs font-medium tabular-nums transition-colors ${borderClass}`}
                                            >
                                              <span
                                                aria-hidden
                                                className={`absolute inset-y-0 left-0 transition-[width] duration-300 ${fillClass}`}
                                                style={{
                                                  width: `${Math.min(
                                                    100,
                                                    Math.max(progress, failed || cancelled || done ? 100 : 8)
                                                  )}%`,
                                                }}
                                              />
                                              <span className="relative z-10 inline-flex items-center gap-1.5">
                                                {!failed && !cancelled && !done ? (
                                                  <span className="h-3 w-3 animate-spin rounded-full border-2 border-green-600 border-t-transparent" />
                                                ) : null}
                                                {label}
                                              </span>
                                            </button>
                                          )
                                        }

                                        if (isRowRollbackInProgress) {
                                          const progress = Math.round(
                                            rollbackSnapshot?.progress ?? 0
                                          )
                                          const failed = Boolean(rollbackSnapshot?.failed)
                                          const done = Boolean(rollbackSnapshot?.done)
                                          const { label, borderClass, fillClass } =
                                            rollbackProgressUi({
                                              failed,
                                              done,
                                              progress,
                                              hasSnapshot: Boolean(rollbackSnapshot),
                                            })
                                          return (
                                            <button
                                              type="button"
                                              onClick={() => {
                                                if (deployPlatform === "aep_websdk") {
                                                  setAepRollbackDialogOpen(true)
                                                } else {
                                                  setRollbackDialogOpen(true)
                                                }
                                              }}
                                              title="Click to view rollback details"
                                              className={`relative h-7 w-full max-w-[7.75rem] overflow-hidden rounded-md border text-xs font-medium tabular-nums transition-colors ${borderClass}`}
                                            >
                                              <span
                                                aria-hidden
                                                className={`absolute inset-y-0 left-0 transition-[width] duration-300 ${fillClass}`}
                                                style={{
                                                  width: `${Math.min(
                                                    100,
                                                    Math.max(progress, failed || done ? 100 : 8)
                                                  )}%`,
                                                }}
                                              />
                                              <span className="relative z-10 inline-flex items-center gap-1.5">
                                                {!failed && !done ? (
                                                  <span className="h-3 w-3 animate-spin rounded-full border-2 border-amber-700 border-t-transparent" />
                                                ) : null}
                                                {label}
                                              </span>
                                            </button>
                                          )
                                        }

                                        if (showRollback && showAdobeHealed) {
                                          const scoreLine = healScoreDeltaSummary(healRecord)
                                          return (
                                            <div className="inline-flex max-w-[160px] flex-col gap-1">
                                              <span
                                                className="text-[0.6rem] leading-tight text-blue-800"
                                                title={
                                                  [healVerificationSummary(healRecord), scoreLine]
                                                    .filter(Boolean)
                                                    .join(" · ") ||
                                                  "Deploy completed — tracking verification pending"
                                                }
                                              >
                                                {healRecord.verificationStatus === "verifying" ||
                                                healRecord.verificationStatus === "pending" ||
                                                isHealRecordAwaitingProof(healRecord) ? (
                                                  <span className="text-blue-700">Verifying…</span>
                                                ) : (
                                                  <span
                                                    className={healVerificationStatusClass(
                                                      healRecord.verificationStatus
                                                    )}
                                                  >
                                                    {healVerificationSummary(healRecord) ??
                                                      "Published — verification pending"}
                                                  </span>
                                                )}
                                                {scoreLine ? (
                                                  <span className="block text-gray-600">{scoreLine}</span>
                                                ) : null}
                                              </span>
                                              <Button
                                                type="button"
                                                size="sm"
                                                variant="outline"
                                                className={`h-6 text-[0.6rem] px-2 py-0 leading-none whitespace-nowrap border-amber-200 text-amber-800 hover:bg-amber-50 disabled:opacity-50 ${
                                                  !deployConfigured || !isRowSelected
                                                    ? "opacity-50 cursor-not-allowed"
                                                    : ""
                                                }`}
                                                disabled={
                                                  !isRowSelected ||
                                                  rollingBackRowKey === healStorageKey ||
                                                  activeRollbackRowKeys.length > 0 ||
                                                  (deployConfigured && !effectiveProjectId)
                                                }
                                                title={rowActionTitle({
                                                  isRowSelected,
                                                  selectFirstMessage:
                                                    "Select this issue first to enable Rollback",
                                                  isEditor: isEditorUser,
                                                  editorMessage:
                                                    "Ask an admin to remove the Adobe Launch rules created by Auto Heal for this issue",
                                                  deployConfigured,
                                                  connectTitle: healConnectDisabledTitle,
                                                  hasProject: Boolean(effectiveProjectId),
                                                  actionMessage:
                                                    "Remove Adobe Launch rules and data elements created by Auto Heal for this issue",
                                                })}
                                                onClick={() => {
                                                  if (!isRowSelected) return
                                                  if (
                                                    (!deployConfigured && !isEditorUser) ||
                                                    !effectiveProjectId
                                                  ) {
                                                    return
                                                  }
                                                  openRollbackConfirm(healStorageKey)
                                                }}
                                              >
                                                {busyIdleEditorLabel(
                                                  rollingBackRowKey === healStorageKey,
                                                  isEditorUser,
                                                  {
                                                    busyEditor: "Requesting…",
                                                    busyOther: "Rolling back…",
                                                    idleEditor: "Request Rollback",
                                                    idleOther: "Rollback",
                                                  }
                                                )}
                                              </Button>
                                            </div>
                                          )
                                        }

                                        if (showRollback) {
                                          return (
                                            <Button
                                              type="button"
                                              size="sm"
                                              variant="outline"
                                              className={`h-6 text-[0.6rem] px-2 py-0 leading-none whitespace-nowrap border-amber-200 text-amber-800 hover:bg-amber-50 disabled:opacity-50 ${
                                                !deployConfigured || !isRowSelected
                                                  ? "opacity-50 cursor-not-allowed"
                                                  : ""
                                              }`}
                                              disabled={
                                                !isRowSelected ||
                                                rollingBackRowKey === healStorageKey ||
                                                activeRollbackRowKeys.length > 0 ||
                                                (deployConfigured && !effectiveProjectId)
                                              }
                                              title={rowActionTitle({
                                                isRowSelected,
                                                selectFirstMessage:
                                                  "Select this issue first to enable Rollback",
                                                isEditor: isEditorUser,
                                                editorMessage:
                                                  "Ask an admin to remove what Auto Heal created for this issue",
                                                deployConfigured,
                                                connectTitle: healConnectDisabledTitle,
                                                hasProject: Boolean(effectiveProjectId),
                                                actionMessage:
                                                  deployPlatform === "aep_websdk"
                                                    ? "Remove the Web SDK send-event rule and XDM data element created by Auto Heal for this issue"
                                                    : "Remove GTM tags, triggers, and variables created by Auto Heal for this issue",
                                              })}
                                              onClick={() => {
                                                if (!isRowSelected) return
                                                if (
                                                  (!deployConfigured && !isEditorUser) ||
                                                  !effectiveProjectId
                                                ) {
                                                  return
                                                }
                                                openRollbackConfirm(healStorageKey)
                                              }}
                                            >
                                              {busyIdleEditorLabel(
                                                rollingBackRowKey === healStorageKey,
                                                isEditorUser,
                                                {
                                                  busyEditor: "Requesting…",
                                                  busyOther: "Rolling back…",
                                                  idleEditor: "Request Rollback",
                                                  idleOther: "Rollback",
                                                }
                                              )}
                                            </Button>
                                          )
                                        }

                                        if (!showHealNow) {
                                          return (
                                            <span className="block text-center text-gray-400">—</span>
                                          )
                                        }

                                        return (
                                          <Button
                                            type="button"
                                            size="sm"
                                            variant="outline"
                                            className={`${AUTO_HEAL_BUTTON_CLASS} whitespace-nowrap ${
                                              (!deployConfigured && !isEditorUser) || !isRowSelected
                                                ? "cursor-not-allowed opacity-50"
                                                : ""
                                            }`}
                                            disabled={
                                              !isRowSelected ||
                                              (deployConfigured && !effectiveProjectId)
                                            }
                                            title={rowActionTitle({
                                              isRowSelected,
                                              selectFirstMessage:
                                                "Select this issue first to enable Auto Heal",
                                              isEditor: isEditorUser,
                                              editorMessage:
                                                "File an Auto Heal request — an admin reviews, approves and runs it",
                                              deployConfigured,
                                              connectTitle: healConnectDisabledTitle,
                                              hasProject: Boolean(effectiveProjectId),
                                              actionMessage: `Open goals for this issue category: ${row.category ?? "—"}`,
                                            })}
                                            onClick={() => {
                                              if (!isRowSelected) return
                                              if (!deployConfigured && !isEditorUser) {
                                                // P2/P3: editors never see connect UI — their
                                                // request files even on an unconnected project.
                                                openConnectForHeal()
                                                return
                                              }
                                              if (!effectiveProjectId) {
                                                setHealFlowError(
                                                  "Link this audit to a project before using Auto Heal. Open the audit from a project or add ?projectId= to the URL."
                                                )
                                                return
                                              }
                                              const rowForHeal = {
                                                category: row.category,
                                                scenario_id: row.scenario_id,
                                                scenario_title: row.scenario_title,
                                                details: row.raw_details || row.details,
                                                status: row.status,
                                                evidence: row.evidence,
                                                recommendation: row.recommendation,
                                                interaction_filter_key: row.interactionFilterKey,
                                                element_metadata: row.element_metadata,
                                                expected_contract: row.expected_contract,
                                                observed_contract: row.observed_contract,
                                                prescriptive_mode: row.prescriptive_mode,
                                                gap_code: row.gap_code,
                                              }
                                              openHealConfirm(
                                                ug.url,
                                                [row.category].filter(Boolean),
                                                [rowForHeal],
                                                {
                                                  rowKeys: [healStorageKey],
                                                }
                                              ).catch(() => {})
                                            }}
                                          >
                                            {isEditorUser ? "Request Heal" : "Heal Now"}
                                          </Button>
                                        )
                                      })()
                                    ) : (
                                      <span className="block text-center text-gray-400">
                                        {isTagScanAudit ? TAG_SCAN_NOT_IN_SCOPE_LABEL : "—"}
                                      </span>
                                    )}
                                  </td>
                                  <td className={AUDIT_TABLE_CELL_CLASS}>
                                    {isTagScanAudit ? (
                                      <span className="block text-center text-gray-400">
                                        {TAG_SCAN_NOT_IN_SCOPE_LABEL}
                                      </span>
                                    ) : (
                                    <AuditHealStatusCell
                                      events={
                                        healRecords[healStorageKeyForGate]?.history ?? []
                                      }
                                      displayEvent={buildHealStatusDisplayEvent(
                                        healRecords[healStorageKeyForGate]
                                      )}
                                    />
                                    )}
                                  </td>
                                </tr>
                              )
                                })}
                                {allRows.length > ISSUE_LIST_SCENARIO_PAGE_SIZE && (
                                  <tr>
                                    <td colSpan={9} className="px-4 py-3">
                                      <div className="flex items-center justify-between text-xs text-gray-500">
                                        <span>
                                          Showing {Math.min(start + 1, allRows.length)}–{Math.min(end, allRows.length)} of {allRows.length} scenarios
                                        </span>
                                        <div className="flex items-center gap-2">
                                          <Button
                                            variant="outline"
                                            size="sm"
                                            onClick={() =>
                                              setScenarioPageByUrl((prev) => ({
                                                ...prev,
                                                [ug.url]: Math.max(1, pageSafe - 1),
                                              }))
                                            }
                                            disabled={pageSafe <= 1}
                                          >
                                            Prev
                                          </Button>
                                          <span>
                                            Page {pageSafe} of {totalPages}
                                          </span>
                                          <Button
                                            variant="outline"
                                            size="sm"
                                            onClick={() =>
                                              setScenarioPageByUrl((prev) => ({
                                                ...prev,
                                                [ug.url]: Math.min(totalPages, pageSafe + 1),
                                              }))
                                            }
                                            disabled={pageSafe >= totalPages}
                                          >
                                            Next
                                          </Button>
                                        </div>
                                      </div>
                                    </td>
                                  </tr>
                                )}
                              </>
                            )
                          })()}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}
            </div>
              )
          })}

          {/* Pagination */}
          {urlGroups.length > ISSUE_LIST_PAGE_SIZE && (
            <div className="flex flex-col gap-2 pt-2">
              <div className="flex items-center justify-between text-xs text-gray-500">
                <span>
                  Showing {Math.min((issueListPageSafe - 1) * ISSUE_LIST_PAGE_SIZE + 1, urlGroups.length)}–
                  {Math.min(issueListPageSafe * ISSUE_LIST_PAGE_SIZE, urlGroups.length)} of {urlGroups.length} URLs
                </span>
                <span>
                  Page {issueListPageSafe} of {issueListTotalPages}
                </span>
              </div>
              <div className="flex items-center justify-end gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setIssueListPage((p) => Math.max(1, p - 1))}
                  disabled={issueListPageSafe <= 1}
                >
                  Prev
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setIssueListPage((p) => Math.min(issueListTotalPages, p + 1))}
                  disabled={issueListPageSafe >= issueListTotalPages}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
      </div>

      {/* Row 3: Analytical Issues by Category (full width) */}
      <div className="rounded-lg border border-[#E5E7EB] bg-white p-5">
        <h2 className="text-xl font-bold tracking-tight text-[#202124]">Analytical Issues by Category</h2>
        <p className="mb-4 mt-1 text-sm text-[#5F6368]">
          Each card shows the number of issues found in that category.
        </p>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {dynamicIssueCategories.map((category) => {
            const Icon = category.icon
            return (
              <div
                key={category.name}
                className="rounded-lg border border-[#E5E7EB] bg-white p-4 transition-all hover:shadow-sm"
              >
                <div className="flex items-center gap-3">
                  <div
                    className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-lg ${category.color}`}
                    aria-hidden
                  >
                    <Icon className="h-5 w-5" strokeWidth={2} />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-bold leading-snug text-[#202124]">
                      {category.name}
                    </p>
                    <p
                      className="mt-1 text-xs text-[#5F6368]"
                      title={`${category.count} ${category.count === 1 ? "issue" : "issues"} in ${category.name}`}
                    >
                      {category.count} {category.count === 1 ? "issue" : "issues"}
                    </p>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      </div>

    </div>
    </AuditHealHistoryProvider>
  )
}
