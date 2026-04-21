"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  CheckCircle,
  AlertCircle,
  XCircle,
  ArrowLeft,
  FileDown,
  ScrollText,
  Code2,
  FormInput,
  MousePointer,
  TrendingUp,
  Tag,
  FileBarChart,
  ChevronUp,
  ChevronDown,
  Settings,
  AlertTriangle,
  Search,
  ThumbsUp,
  LayoutGrid,
  EyeOff,
} from "lucide-react"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import React, { useState, useEffect } from "react"
import { useNavigate, useSearchParams } from "react-router-dom"
import { Progress } from "@/components/ui/progress"
import { 
  AuditApiService, 
  AnalyticsPresenceAudit, 
  AnalyticsPresenceScenario,
  formatAuditDate
} from "@/lib/audit-api"
import {
  transformAuditData,
  generateCSVReport,
  generateXLSXReport,
  generatePDFReport,
  downloadFile,
  generateFilename,
} from "@/lib/audit-export-utils"
import { auditWebSocket } from "@/services/audit-websocket"
import { API_CONFIG, ApiError } from "@/lib/api-config"
import { ProjectsApi } from "@/lib/api/projects-api"
import { scenarioStatusDisplayLabel } from "@/lib/scenario-status-display"

// Helper to get default base URL dynamically
const getDefaultBaseUrl = (): string => {
  try {
    return API_CONFIG.PYTHON_API_URL || 'http://localhost:8000';
  } catch {
    // Check for explicit API URL first
    if (import.meta.env.VITE_API_URL) {
      const baseUrl = (import.meta.env.VITE_API_URL as string).replace(/\/api$/, '');
      return baseUrl;
    }
    
    // Fallback to port-based URL
    const port = import.meta.env.VITE_API_PORT || import.meta.env.VITE_BACKEND_PORT || '8000';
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
}

// Issue categories mapping (7 categories)
const issueCategories = [
  { name: "Tag Presence Audit", count: 0, icon: Code2, color: "bg-blue-100 text-blue-600" },
  { name: "Library Validation", count: 0, icon: Settings, color: "bg-cyan-100 text-cyan-600" },
  { name: "Interaction Tracking Audit", count: 0, icon: MousePointer, color: "bg-indigo-100 text-indigo-600" },
  { name: "Form & Engagement Tracking Audit", count: 0, icon: FormInput, color: "bg-pink-100 text-pink-700" },
  { name: "Internal Search Audit", count: 0, icon: Search, color: "bg-violet-100 text-violet-700" },
  { name: "Error Detection", count: 0, icon: AlertCircle, color: "bg-red-100 text-red-600" },
  { name: "Tracking Stability Audit", count: 0, icon: AlertTriangle, color: "bg-orange-100 text-orange-600" },
  { name: "Tag Firing Behavior", count: 0, icon: Tag, color: "bg-green-100 text-green-600" },
]

// Removed mock datasets; pagewise view is disabled until per-page data is available

// Scenario ID to business impact mapping (same as in audit-export-utils.ts)
const SCENARIO_BUSINESS_IMPACT: Record<string, string> = {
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
  scroll_depth_tracking: 'Completion Rate Blindness: missing depth milestones hides whether users consume key content sections.',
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
  gtm_tag_presence: 'Total Governance Failure: without GTM script, no marketing or analytics tags can load, causing complete page-level data blackout.',
  gtm_library_validation: 'Initialization Failure: broken dataLayer or GTM runtime causes business events to be missed or delayed.',
  ga4_page_view_coverage: 'Traffic Blindness: baseline visit measurement breaks, so traffic and source reporting cannot be trusted.',
  gtm_error_detection: 'Data Quality Risk: console errors can silently break tracking and corrupt decision-making data.',
  gtm_form_start: 'Lead Attrition Mystery: without form_start tracking, you cannot measure starts versus drop-offs.',
  gtm_cta_tracking: 'Conversion Blindness: critical CTA actions happen off the books, so true ROI cannot be calculated.',
  gtm_cta_tracking_missing: 'Funnel Invisibility: missing CTA trigger setup hides which specific buttons drive business value.',
  gtm_cta_tracking_unknown_event: 'Reporting Devaluation: CTA event fired with weak naming, reducing actionability in reporting.',
  gtm_cta_tracking_delayed_collect: 'Conversion Blindness: click intent is detected but delayed/blocked collection breaks attribution.',
  gtm_cta_scroll_event_name_mismatch: 'Metric Pollution: CTA intent is mislabeled as scroll, distorting interaction metrics.',
  ga4_business_events_presence: 'Bottom-Line Mystery: missing business events prevent reliable measurement of revenue outcomes.',
  ga4_duplicate_events: 'Metric Inflation: duplicate event firing overstates performance and leads to over-investment.',
  ga4_events_without_parameters: 'Reporting Devaluation: events fire without context parameters, limiting insight quality.',
  ga4_multiple_properties: 'Data Fragmentation: multiple GA4 properties split journey data and weaken source-of-truth reporting.',
};

// Category to impact mapping (fallback when scenario IDs don't match)
const CATEGORY_IMPACT: Record<string, string> = {
  'Tag Presence Audit': 'Total Governance Failure: core container gaps can blackout measurement on critical pages.',
  'Library Validation': 'Initialization Failure: weak dataLayer or runtime setup causes event loss and delayed reporting.',
  'Interaction Tracking Audit': 'Conversion Blindness: key interaction intent cannot be tied to real business outcomes.',
  'Form & Engagement Tracking Audit': 'Funnel Blindness: form and engagement steps are incomplete, obscuring drop-offs.',
  'Internal Search Audit': 'Intent Ignorance: direct user demand signals are missing from optimization decisions.',
  'Error Detection': 'Data Quality Risk: unhandled tracking errors silently corrupt analytics reliability.',
  'Tracking Stability Audit': 'Reporting Devaluation: missing parameters and unstable firing reduce data actionability.',
  'Tag Firing Behavior': 'Metric Inflation: duplicate firing distorts KPI trends and investment priorities.',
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

type JohariFilter = "all" | "open" | "blind" | "hiddenUnknown"

export function AuditResults({ onBack, auditId, auditSessionId, projectId }: AuditResultsProps) {
  const [expandedRows, setExpandedRows] = useState<Set<string>>(new Set())
  const [selectedCategory, setSelectedCategory] = useState<string>("All")
  const [johariFilter, setJohariFilter] = useState<JohariFilter>("all")
  const [definedSignals, setDefinedSignals] = useState<{
    loaded: boolean
    expectedContexts: Set<string>
    expectedEventNames: Set<string>
  }>({ loaded: false, expectedContexts: new Set(), expectedEventNames: new Set() })
  
  // Real API state
  const [auditData, setAuditData] = useState<AnalyticsPresenceAudit | null>(null)
  const [scenarios, setScenarios] = useState<AnalyticsPresenceScenario[]>([])
  const [scenariosLoading, setScenariosLoading] = useState(false)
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
  const downloadButtonRef = React.useRef<HTMLButtonElement>(null)
  const [dropdownWidth, setDropdownWidth] = useState<number | undefined>(undefined)
  const [hasMultipleAudits, setHasMultipleAudits] = useState<boolean>(false)

  // Load Define Goals contract (if projectId present) for Johari classification
  useEffect(() => {
    let cancelled = false
    const load = async () => {
      if (!projectId) {
        setDefinedSignals({ loaded: true, expectedContexts: new Set(), expectedEventNames: new Set() })
        return
      }
      try {
        const res = await ProjectsApi.getProjectCompleteDetails(projectId)
        const projectData = (res as any)?.details || (res as any)?.project_data || (res as any)?.projectData || (res as any) || {}
        const expectedContexts = new Set<string>()
        const expectedEventNames = new Set<string>()

        const goals = Array.isArray(projectData?.goals) ? projectData.goals : []
        goals.forEach((g: any) => {
          const cats = Array.isArray(g?.kpi_categories) ? g.kpi_categories : []
          cats.forEach((c: any) => {
            const kpis = Array.isArray(c?.kpis) ? c.kpis : []
            kpis.forEach((k: any) => {
              const metrics = Array.isArray(k?.metrics) ? k.metrics : []
              metrics.forEach((m: any) => {
                const events = Array.isArray(m?.events) ? m.events : []
                events.forEach((ev: any) => {
                  const name =
                    ev?.datalayer_event_name ||
                    ev?.event_datalayer_event_name ||
                    ev?.eventName ||
                    ev?.event_name
                  if (typeof name === "string" && name.trim()) {
                    expectedEventNames.add(name.trim())
                  }
                })
              })

              const dims = Array.isArray(k?.dimensions) ? k.dimensions : []
              dims.forEach((d: any) => {
                const evars = Array.isArray(d?.evars) ? d.evars : []
                evars.forEach((e: any) => {
                  const paths = e?.data_layer_path || e?.datalayer_path
                  const first = Array.isArray(paths) ? paths.find((p: any) => typeof p === "string" && p.includes(".")) : null
                  const ctx = typeof first === "string" ? first.split(".")[0] : null
                  if (ctx) expectedContexts.add(ctx)
                })
              })
            })
          })
        })

        if (!cancelled) {
          setDefinedSignals({ loaded: true, expectedContexts, expectedEventNames })
        }
      } catch {
        if (!cancelled) {
          setDefinedSignals({ loaded: true, expectedContexts: new Set(), expectedEventNames: new Set() })
        }
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [projectId])

  const isExpectedScenario = React.useCallback(
    (row: { scenario_id?: string; scenario_title?: string; details?: string }) => {
      const id = String(row.scenario_id || "").toLowerCase()
      const title = String(row.scenario_title || "").toLowerCase()
      const details = String(row.details || "").toLowerCase()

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
      const status = String(row.status || "").toUpperCase()
      const observedPass = status === "PASS"
      const observedNonPass = status === "FAIL" || status === "WARN" || status === "INFO" || status === "UNKNOWN"

      // Johari mapping (first-pass heuristic)
      if (expected && observedPass) return "open"
      if (expected && observedNonPass) return "hidden"
      if (!expected && observedNonPass) return "blind"
      return "unknown"
    },
    [isExpectedScenario]
  )

  // Helper: Find matching benefit for a recommendation
  const findMatchingBenefit = (recLower: string, benefitMap: Record<string, string>, seenBenefits: Set<string>): string | null => {
    for (const [key, benefit] of Object.entries(benefitMap)) {
      if (recLower.includes(key) && !seenBenefits.has(benefit)) {
        return benefit;
      }
    }
    return null;
  };

  const getScenarioImpact = (
    category: string,
    scenarioId: string | undefined,
    status: string,
    recommendation?: string,
    details?: string,
  ): string => {
    const id = String(scenarioId || '').trim()
    const s = String(status || '').toUpperCase()
    if (s === 'PASS') return PASS_IMPACT
    const sidLower = id.toLowerCase()
    const recLower = String(recommendation || '').toLowerCase()
    const detLower = String(details || '').toLowerCase()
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

  const getDarkSeverityForCategory = (
    category: string | undefined,
    status: string | undefined
  ): "High" | "Medium" | "Low" | "—" => {
    const normalizedStatus = String(status || "").toUpperCase()
    if (normalizedStatus !== "FAIL") return "—"

    const normalizedCategory = String(category || "").trim().toLowerCase()
    if (
      normalizedCategory === "tag presence audit" ||
      normalizedCategory === "library validation" ||
      normalizedCategory === "error detection"
    ) {
      return "High"
    }

    if (
      normalizedCategory === "interaction tracking audit" ||
      normalizedCategory === "form & engagement tracking audit" ||
      normalizedCategory === "internal search audit"
    ) {
      return "Medium"
    }

    return "Low"
  }

  // Helper: Get default benefits when no matches found
  const getDefaultBenefits = (recommendations: string[]): string[] => {
    const benefits: string[] = [];
    benefits.push('Implementing these recommendations will improve your analytics data quality');
    benefits.push('Better analytics implementation leads to more accurate business insights');
    if (recommendations.length > 3) {
      benefits.push('Comprehensive improvements will enhance overall tracking reliability');
    }
    return benefits;
  };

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

  // Recommendation to Benefit mapping
  const getBenefitsFromRecommendations = (recommendations: string[]): string[] => {
    const benefitMap: Record<string, string> = {
      // Analytics code presence
      'analytics code': 'Improved data accuracy and comprehensive tracking across all pages',
      'appmeasurement': 'Enhanced analytics coverage ensuring all user interactions are captured',
      'launch': 'Better tag management with centralized control and easier updates',
      'dtm': 'Streamlined tag deployment and reduced implementation errors',
      
      // 404 Error Tagging
      '404': 'Better error tracking helps identify broken links and improve user experience',
      'error page': 'Enhanced error monitoring enables faster issue resolution and reduced bounce rates',
      'error tagging': 'Improved understanding of user pain points leading to better site navigation',
      
      // Multiple Report Suite
      'report suite': 'Optimized data collection reduces redundancy and improves reporting efficiency',
      'rsid': 'Better data organization enables more accurate cross-property analysis',
      'multiple report': 'Consolidated reporting provides clearer insights and reduces data fragmentation',
      
      // Button Click Tracking
      'button click': 'Enhanced conversion tracking helps optimize user journey and improve ROI',
      'click tracking': 'Better understanding of user interactions enables data-driven design decisions',
      'cta': 'Improved call-to-action performance measurement leads to higher conversion rates',
      
      // Scroll Depth
      'scroll': 'Better content engagement metrics help optimize page layout and content placement',
      'scroll depth': 'Enhanced user behavior insights enable content optimization and improved engagement',
      
      // Form Tracking
      'form': 'Improved form analytics helps identify drop-off points and optimize conversion funnels',
      'form tracking': 'Better form performance insights enable optimization of user experience',
      'form complete': 'Enhanced conversion tracking helps measure and improve form completion rates',
      'form error': 'Better error tracking enables faster issue resolution and improved user experience',
      
      // General recommendations
      'health score': 'Improved analytics implementation leads to more reliable data and better business decisions',
      'health needs improvement': 'Enhanced analytics setup provides better insights for strategic planning',
      'optimize': 'Performance optimization reduces page load time and improves user experience',
      'performance': 'Better performance leads to improved user satisfaction and higher conversion rates',
      'error handling': 'Robust error handling ensures data reliability and prevents tracking gaps',
      'gdpr': 'Compliance with data privacy regulations builds user trust and avoids legal issues',
      'consent': 'Proper consent management ensures legal compliance and maintains user trust',
      'monitoring': 'Regular monitoring helps catch issues early and maintain analytics accuracy',
      'maintenance': 'Ongoing maintenance ensures analytics setup remains optimal and data quality stays high',
    }

    const benefits: string[] = []
    const seenBenefits = new Set<string>()

    recommendations.forEach((rec) => {
      const recLower = rec.toLowerCase()
      const benefit = findMatchingBenefit(recLower, benefitMap, seenBenefits)
      if (benefit) {
        benefits.push(benefit)
        seenBenefits.add(benefit)
      }
    })

    // If no specific matches found, add general benefits
    if (benefits.length === 0 && recommendations.length > 0) {
      return getDefaultBenefits(recommendations)
    }

    return benefits
  }

  // Fetch audit data on mount
  useEffect(() => {
    if (auditId) {
      fetchAuditData(auditId)
    } else if (auditSessionId) {
      fetchAuditBySessionId(auditSessionId)
    } else {
      // Neither auditId nor auditSessionId available
      setError("No audit data available. Please start a new audit.")
      setLoading(false)
    }
  }, [auditId, auditSessionId])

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

  // Only show Periodic Analysis if the project has 2+ audits
  useEffect(() => {
    let cancelled = false
    const load = async () => {
      if (!projectId) {
        setHasMultipleAudits(false)
        return
      }
      try {
        const res = await AuditApiService.getProjectAudits(projectId)
        if (cancelled) return
        const count = Number((res as any)?.count ?? (res as any)?.audits?.length ?? 0)
        setHasMultipleAudits(Number.isFinite(count) && count > 1)
      } catch {
        if (!cancelled) setHasMultipleAudits(false)
      }
    }
    load()
    return () => {
      cancelled = true
    }
  }, [projectId])

  // WebSocket connection for real-time updates
  useEffect(() => {
    if (!auditSessionId) return

    // Check if audit is already completed - if so, don't connect WebSocket
    const isAuditCompleted = (status: string | null | undefined): boolean => {
      if (!status) return false
      const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL", "CANCELLED"]
      return completedStatuses.includes(status.toUpperCase())
    }

    // If audit data is already loaded and completed, skip WebSocket connection
    if (auditData && isAuditCompleted(auditData.overall_status)) {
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
      
      // Only refetch if we don't already have the audit data
      // This prevents unnecessary refetches that cause page refreshes
      if (!auditData || !auditData.id) {
        const webSocketAuditId = finalResults?.audit_id
        if (webSocketAuditId) {
          fetchAuditData(webSocketAuditId)
        } else if (auditId) {
          fetchAuditData(auditId)
        } else if (auditSessionId) {
          fetchAuditBySessionId(auditSessionId)
        }
      } else {
        console.log('Audit data already loaded, skipping refetch to prevent refresh')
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
          errorType: error?.type || 'unknown',
          message: error?.message || 'Unknown WebSocket error',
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

    // Cleanup on unmount
    return () => {
      auditWebSocket.disconnect()
      // Remove debug function
      delete (window as any).debugWebSocket;
    }
  }, [auditSessionId, auditId, auditData])

  const loadScenariosForAuditId = async (id: number) => {
    setScenariosLoading(true)
    try {
      const scenariosData = await AuditApiService.getAuditScenarios(id)
      setScenarios(scenariosData)
    } catch (scenarioErr) {
      console.error("Error fetching audit scenarios:", scenarioErr)
      setScenarios([])
    } finally {
      setScenariosLoading(false)
    }
  }

  const fetchAuditData = async (id: number) => {
    try {
      setLoading(true)
      setSessionWaitHint(null)
      // Fetch core audit record first so the page can render quickly.
      const audit = await AuditApiService.getAuditById(id)
      
      if (audit) {
        // Normalize recommendations to ensure it's always an array
        setAuditData({
          ...audit,
          recommendations: Array.isArray(audit.recommendations) ? audit.recommendations : []
        })
      }
      
      setError(null)
      // Unblock UI immediately after core audit payload is available.
      setLoading(false)

      // Load scenarios in background to avoid blocking initial results render.
      if (audit?.id) {
        await loadScenariosForAuditId(audit.id)
      }
    } catch (err) {
      console.error("Error fetching audit data:", err)
      setError("Failed to load audit results")
      setLoading(false)
    }
  }

  const fetchAuditBySessionId = async (sessionId: string, retryCount: number = 0) => {
    const maxRetries = 30 // ~60s while the audit row is committed after long runs (e.g. GTM)
    
    // Check if audit is already completed - if so, don't retry
    const isAuditCompleted = (status: string | null | undefined): boolean => {
      if (!status) return false
      const completedStatuses = ["COMPLETED", "PASS", "WARN", "FAIL", "POOR", "EXCELLENT", "GOOD", "FAIR", "CRITICAL", "CANCELLED"]
      return completedStatuses.includes(status.toUpperCase())
    }
    
    // If we already have completed audit data, don't refetch
    if (auditData && auditData.id && isAuditCompleted(auditData.overall_status)) {
      console.log('Audit already completed and loaded, skipping refetch')
      return
    }
    
    try {
      // Keep loading state only for the first attempt; retries should not hard-reset UI repeatedly.
      if (retryCount === 0) {
        setLoading(true)
        setSessionWaitHint(null)
      }
      const audit = await AuditApiService.getAuditBySessionId(sessionId)
      if (audit && audit.id) {
        setSessionWaitHint(null)
        // Normalize recommendations to ensure it's always an array
        setAuditData({
          ...audit,
          recommendations: Array.isArray(audit.recommendations) ? audit.recommendations : []
        })
        setLoading(false)

        await loadScenariosForAuditId(audit.id)
        
        // If audit is completed, stop any further retries
        if (isAuditCompleted(audit.overall_status)) {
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
          fetchAuditBySessionId(sessionId, retryCount + 1)
        }, 2000)
      } else {
        // Max retries reached
        setSessionWaitHint(null)
        setError("Audit is taking longer than expected. Please refresh the page.")
        setLoading(false)
      }
      setError(null)
    } catch (err) {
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
          fetchAuditBySessionId(sessionId, retryCount + 1)
        }, 2000)
        return
      }
      console.error("Error fetching audit data:", err)
      setSessionWaitHint(null)
      setError(
        err instanceof ApiError && err.status === 404
          ? "Audit not found. If it just finished, wait a moment and refresh the page."
          : "Failed to load audit results"
      )
      setLoading(false)
    }
  }

  // Helper function to extract source_url from a scenario
  const getSourceUrlForScenario = (scenario: AnalyticsPresenceScenario, index: number): string => {
    // Get scenario URL mapping from technical_details
    const technicalDetails = (auditData as any)?.technical_details || {};
    const scenarioUrlMapping = technicalDetails.scenario_url_mapping || [];

    // Build lookup maps from technical_details mapping
    const mappingByPosition = new Map<number, string>();
    const mappingByScenarioId = new Map<string, string>();

    scenarioUrlMapping.forEach((mapping: any) => {
      if (mapping.position !== undefined && mapping.source_url) {
        mappingByPosition.set(mapping.position, mapping.source_url);
      }
      if (mapping.scenario_id && mapping.source_url) {
        if (!mappingByScenarioId.has(mapping.scenario_id)) {
          mappingByScenarioId.set(mapping.scenario_id, mapping.source_url);
        }
      }
    });

    // Helper: Extract URL from evidence item
    const extractUrlFromEvidenceItem = (item: string): string | null => {
      if (!item.includes('__METADATA_SOURCE_URL__:')) {
        return null;
      }
      
      const match = item.match(/__METADATA_SOURCE_URL__:(.+?)__/);
      if (match?.[1]) {
        return match[1];
      }
      
      const altMatch = item.match(/__METADATA_SOURCE_URL__:(.+)/);
      if (altMatch?.[1]) {
        return altMatch[1].replace(/__$/, '');
      }
      
      return null;
    };

    // Extract source_url from evidence array
    const extractSourceUrlFromEvidence = (): string | null => {
      if (!scenario.evidence || !Array.isArray(scenario.evidence)) {
        return null;
      }

      for (const item of scenario.evidence) {
        if (typeof item !== 'string') {
          continue;
        }
        
        const url = extractUrlFromEvidenceItem(item);
        if (url) {
          return url;
        }
      }
      
      return null;
    };

    // Priority: explicit scenario.source_url -> evidence marker -> mapping by position -> mapping by scenario_id -> audit root URL
    return (
      (scenario as any).source_url ||
      extractSourceUrlFromEvidence() ||
      mappingByPosition.get(index) ||
      mappingByScenarioId.get(scenario.scenario_id || '') ||
      auditData?.url ||
      '/'
    );
  };

  // Normalize URL to match backend normalization: https, strip www, remove default trailing slash
  const normalizeUrl = (raw?: string): string => {
    try {
      let u = String(raw ?? '').trim();
      if (!u) return '/';
      if (!u.startsWith('http')) u = 'https://' + u;
      const parsed = new URL(u);
      const host = parsed.hostname.replace(/^www\./, '').toLowerCase();
      let path = parsed.pathname || '/';
      if (path !== '/' && path.endsWith('/')) path = path.slice(0, -1);
      return `https://${host}${path}`;
    } catch {
      return raw ?? '/';
    }
  };

  const handleDownloadReport = async (format: 'csv' | 'xlsx' | 'pdf' = 'csv') => {
    if (!auditData) {
      alert('No audit data available to download');
      return;
    }

    try {
      // Transform audit data to unified format
      const exportData = transformAuditData(
        auditData,
        scenariosForDisplay,
        categoryIssues,
        getSourceUrlForScenario,
        auditMetrics.totalPagesScanned,
        auditMetrics.totalIssuesFound
      );

      // Generate report based on format
      let blob: Blob;
      if (format === 'csv') {
        blob = generateCSVReport(exportData);
      } else if (format === 'xlsx') {
        blob = generateXLSXReport(exportData);
      } else {
        // PDF
        blob = await generatePDFReport(exportData);
      }

      // Generate filename
      const filename = generateFilename(auditData.url || '', format);

      // Download file
      downloadFile(blob, filename);
      
      console.log(`${format.toUpperCase()} report downloaded successfully`);
    } catch (error) {
      console.error(`Error generating ${format.toUpperCase()} report:`, error);
      alert(`Failed to download ${format.toUpperCase()} report`);
    }
  }

  // PRD-based scoring function with detailed interpretation
  const getScoreStatus = (score: number) => {
    // Check for cancelled status first
    if (auditData?.overall_status === "CANCELLED") {
      return {
        label: "Cancelled",
        color: "text-orange-600",
        bgColor: "bg-orange-100",
        textColor: "text-orange-800",
        description: "Audit was cancelled by user before completion"
      }
    }
    
    // Check for completed status - use same logic as audit page
    const status = auditData?.overall_status?.toUpperCase()
    if (status === 'COMPLETED' || 
        status === 'PASS' || status === 'WARN' || status === 'FAIL' || 
        status === 'POOR' || status === 'EXCELLENT' || status === 'GOOD' || 
        status === 'FAIR' || status === 'CRITICAL' || status === 'FAILED') {
      return {
        label: "Completed",
        color: "text-green-600",
        bgColor: "bg-green-100",
        textColor: "text-green-800",
        description: "Audit completed successfully"
      }
    }
    
    // Check for technical failure (only if status is explicitly "TECHNICAL_FAILURE" or similar)
    if (auditData?.overall_status === "TECHNICAL_FAILURE" || auditData?.overall_status === "ERROR") {
      return {
        label: "Failed",
        color: "text-red-600",
        bgColor: "bg-red-100",
        textColor: "text-red-800",
        description: "Audit failed to complete successfully"
      }
    }
    
    // Use PRD scoring ranges from requirements
    if (score >= 90) {
      return {
        label: auditData?.status_label || "Excellent",
        color: "text-green-600",
        bgColor: "bg-green-100",
        textColor: "text-green-800",
        description: auditData?.status_description || "All core analytics components implemented successfully"
      }
    }
    if (score >= 75) {
      return {
        label: auditData?.status_label || "Good",
        color: "text-green-500",
        bgColor: "bg-green-50",
        textColor: "text-green-700",
        description: auditData?.status_description || "Minor gaps or isolated missing elements"
      }
    }
    if (score >= 60) {
      return {
        label: auditData?.status_label || "Fair",
        color: "text-yellow-600",
        bgColor: "bg-yellow-100",
        textColor: "text-yellow-800",
        description: auditData?.status_description || "Key areas incomplete or partially configured"
      }
    }
    if (score >= 40) {
      return {
        label: auditData?.status_label || "Poor",
        color: "text-orange-600",
        bgColor: "bg-orange-100",
        textColor: "text-orange-800",
        description: auditData?.status_description || "Several components missing or misfiring"
      }
    }
    return {
      label: auditData?.status_label || "Critical",
      color: "text-red-600",
      bgColor: "bg-red-100",
      textColor: "text-red-800",
      description: auditData?.status_description || "Major tracking failure; analytics unreliable"
    }
  }


  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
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

  // Comprehensive category mapping function
  const mapScenarioToCategory = (scenarioTitle: string, scenarioId: string): string => {
    const title = scenarioTitle.toLowerCase();
    const id = (scenarioId || '').toLowerCase();
    
    // Interaction Tracking Audit - Check FIRST to catch CTA tracking scenarios
    if (
      title.includes('search keyword') ||
      title.includes('search result') ||
      title.includes('searches with result') ||
      title.includes('searches without result') ||
      title.includes('internal search') ||
      (title.includes('search') && title.includes('tracking')) ||
      id.includes('search')
    ) {
      return 'Internal Search Audit';
    }

    if (
      title.includes('button click') || 
      title.includes('click tracking') ||
      title.includes('link tracking parameters') ||
      title.includes('interaction') ||
      id.includes('cta_') ||
      id.includes('aep_cta') ||
      id.includes('button_') ||
      id.includes('click_') ||
      (title.includes('button') && (title.includes('success') || title.includes('failure') || title.includes('tracking'))) ||
      (title.includes('link') && title.includes('tracking'))
    ) {
      return 'Interaction Tracking Audit';
    }

    // Error Detection
    if (title.includes('404') || title.includes('error page') || id.includes('404') || title.includes('error page tagging')) {
      return 'Error Detection';
    }

    // Form & Engagement Tracking Audit
    if (
      title.includes('form') || id.includes('form') ||
      title.includes('form load') || id.includes('form_load') ||
      title.includes('form error') || id.includes('form_error') ||
      title.includes('form drop') || title.includes('abandon') || id.includes('form_drop') ||
      title.includes('form complete') || id.includes('form_complete') ||
      title.includes('form interaction') || id.includes('form_interaction') ||
      title.includes('scroll') || id.includes('scroll') || title.includes('scroll depth')
    ) {
      return 'Form & Engagement Tracking Audit';
    }

    // Tag Firing Behavior
    if (
      title.includes('multiple server') || id.includes('multiple_server') ||
      title.includes('multiple report suite') || id.includes('multiple_report_suite') ||
      (title.includes('report suite') && title.includes('multiple')) ||
      id.includes('duplicate_events') || title.includes('duplicate event') ||
      id.includes('multiple_datastream') || title.includes('multiple datastream') ||
      id.includes('excessive_firing') || title.includes('excessive firing')
    ) {
      return 'Tag Firing Behavior';
    }

    // Library Validation
    if (
      title.includes('dtm') || id.includes('dtm') ||
      title.includes('rsid') || id.includes('rsid') ||
      title.includes('pagename') || title.includes('page name') || id.includes('pagename')
    ) {
      return 'Library Validation';
    }

    // Tag Presence Audit
    if (
      title.includes('analytics code') ||
      title.includes('appmeasurement') ||
      title.includes('launch') ||
      title.includes('beacon') ||
      title.includes('javascript') ||
      id.includes('analytics')
    ) {
      return 'Tag Presence Audit';
    }

    // Tracking Stability Audit
    if (
      id.includes('tracking_stability') || title.includes('tracking stability') ||
      id.includes('stability') || title.includes('stability')
    ) {
      return 'Tracking Stability Audit';
    }

    // Default bucket
    return 'Tag Presence Audit';
  };

  const AEP_UI_EXCLUDED_SCENARIO_IDS = new Set([
    'aep_websdk_ee_detected',
    'aep_websdk_loaded',
    'aep_tracking_stability',
    'aep_ee_event_fields_valid',
    'aep_scroll_tracking_classified',
  ]);
  const scenariosForDisplay = React.useMemo(() => {
    const t = String(
      (auditData?.technical_details as { audit_type?: string } | undefined)?.audit_type || ''
    ).toLowerCase();
    if (t !== 'aep_websdk') return scenarios;
    return scenarios.filter(
      (s) => !AEP_UI_EXCLUDED_SCENARIO_IDS.has(String(s.scenario_id || '').toLowerCase())
    );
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

    (scenariosForDisplay || []).forEach((s) => {
      const cat = mapScenarioToCategory(s.scenario_title || '', s.scenario_id || '');
      if (!byCategory[cat]) byCategory[cat] = { iterations: [] };
      byCategory[cat].iterations.push({
        scenario_id: s.scenario_id,
        scenario_title: s.scenario_title,
        status: s.status,
        source_url: (s as any).source_url,
        details: s.details,
        ui_details: (s as any).ui_details,
        evidence: Array.isArray(s.evidence) ? s.evidence : [],
        recommendation: s.recommendation,
      });
    });

    const statusPriority: Record<string, number> = { FAIL: 3, WARN: 2, PASS: 1 };

    const groups = Object.entries(byCategory).map(([category, data]) => {
      const statuses = data.iterations.map(i => i.status || 'UNKNOWN');
      const worst = statuses.reduce((acc, s) => {
        return (statusPriority[s] ?? 0) > (statusPriority[acc] ?? 0) ? s : acc;
      }, 'PASS');

      const displayTitle =
        category === 'Interaction Tracking Audit'
          ? 'Interaction tracking not configured properly'
          : category === 'Form & Engagement Tracking Audit'
            ? 'Form and engagement tracking not configured properly'
            : category === 'Internal Search Audit'
              ? 'Internal search tracking not configured properly'
            : category === 'Error Detection'
              ? 'Error page tagging not configured properly'
              : category === 'Tag Firing Behavior'
                ? 'Tag firing behavior issues detected'
                : category === 'Library Validation'
                  ? 'Library validation issues detected'
                  : category === 'Tag Presence Audit'
                    ? 'Tag presence issues detected'
                    : category === 'Tracking Stability Audit'
                      ? 'Tracking stability issues detected'
                      : 'Analytics issues detected';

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
          if (g.groupStatus === 'FAIL') return 'High'
          if (g.groupStatus === 'WARN') return 'Medium'
          return 'Low'
        })(),
        page: '',
        status: 'Issue',
        evidence: Array.from(new Set(g.iterations.flatMap(i => i.evidence || []))).slice(0, 10),
        recommendation: '',
        scenarioId: g.category,
        iterations: g.iterations,
      }));
  }, [categoryGroups]);

  // Group by URL first, then category
  const urlGroups = React.useMemo(() => {
    const byUrl: Record<string, AnalyticsPresenceScenario[]> = {};
    const technicalDetails = (auditData as any)?.technical_details || {};
    const requestedUrls = Array.isArray(technicalDetails.requested_urls)
      ? technicalDetails.requested_urls
      : [];

    // Seed all requested/discovered URLs so UI shows all attempted pages,
    // including URLs that failed and produced no scenario rows.
    requestedUrls.forEach((rawUrl: string) => {
      const normalized = normalizeUrl(rawUrl);
      if (!byUrl[normalized]) {
        byUrl[normalized] = [];
      }
    });
    
    (scenariosForDisplay || []).forEach((s, index) => {
      const url = normalizeUrl(getSourceUrlForScenario(s, index));
      if (!byUrl[url]) byUrl[url] = [];
      byUrl[url].push(s);
    });

    const statusPriority: Record<string, number> = { FAIL: 3, WARN: 2, PASS: 1 };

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
      const detailsText = (s.details || '').toString();
      const lines = extractInteractionLines(detailsText);

      if (lines.length === 0) {
        return false;
      }

      lines.forEach((line, idx) => {
        const text = line.replace(/^•\s*Interaction:\s*/i, '').trim();
        byCat[cat].iterations.push({
          scenario_id: `${s.scenario_id || cat}_iter_${idx + 1}`,
          scenario_title: s.scenario_title,
          status: s.status,
          source_url: urlForScenario,
          details: text,
          ui_details: text,
          evidence: Array.isArray(s.evidence) ? s.evidence : [],
          recommendation: s.recommendation,
        });
      });

      return true;
    };

    // Helper: Calculate worst status from iterations
    const calculateWorstStatus = (iterations: Array<{ status?: string }>): string => {
      const statuses = iterations.map(i => i.status || 'UNKNOWN');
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
        const cat = mapScenarioToCategory(s.scenario_title || '', s.scenario_id || '');
        if (!byCat[cat]) byCat[cat] = { iterations: [] };

        const urlForScenario = normalizeUrl(((s as any).source_url || url));
        const isTargetCategory = cat === 'Interaction Tracking Audit' || cat === 'Form & Engagement Tracking Audit';
        const detailsText = (s.details || '').toString();
        const looksAggregated = detailsText.includes('Aggregated ') && detailsText.includes('• Interaction:');

        if (isTargetCategory && looksAggregated) {
          // Expand aggregated block: each "• Interaction:" becomes one iteration row
          const processed = processAggregatedScenario(s, cat, urlForScenario, byCat);
          if (processed) {
            return; // done handling this aggregated scenario
          }
        }

        // Default: push scenario as-is
        byCat[cat].iterations.push({
          scenario_id: s.scenario_id,
          scenario_title: s.scenario_title,
          status: s.status,
          source_url: urlForScenario,
          details: s.details,
          ui_details: (s as any).ui_details,
          evidence: Array.isArray(s.evidence) ? s.evidence : [],
          recommendation: s.recommendation,
        });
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
                    details: failed.error || 'Page could not be analyzed',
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

    return groups;
  }, [scenariosForDisplay, auditData, mapScenarioToCategory]);

  // Expand URL boxes
  const [expandedUrls, setExpandedUrls] = useState<Set<string>>(new Set());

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

  // Reset pagination when urlGroups changes (new audit data loaded)
  useEffect(() => {
    setIssueListPage(1)
  }, [urlGroups.length]);

  // Match dropdown width to button width
  useEffect(() => {
    if (downloadButtonRef.current) {
      const width = downloadButtonRef.current.offsetWidth;
      setDropdownWidth(width);
    }
  }, []);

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

  // Helper: Count categories per URL group
  const countCategoriesPerUrl = (urlGroups: Array<{ url: string; categories: Array<{ category: string }> }>): Record<string, number> => {
    const categoryCounts: Record<string, number> = {};

    urlGroups.forEach((ug) => {
      const categoriesInUrl = new Set<string>();
      ug.categories.forEach((cat) => {
        categoriesInUrl.add(normalizeCategoryName(cat.category));
      });
      categoriesInUrl.forEach((catName) => {
        categoryCounts[catName] = (categoryCounts[catName] || 0) + 1;
      });
    });

    return categoryCounts;
  };

  // Update issue categories dynamically based on urlGroups (count 1 per URL per category)
  const dynamicIssueCategories = React.useMemo(() => {
    const categoryCounts = countCategoriesPerUrl(urlGroups);

    return issueCategories.map(cat => ({
      ...cat,
      count: categoryCounts[normalizeCategoryName(cat.name)] || 0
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
    const allIssues = (auditData as any)?.all_issues || [];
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
    const evidenceSummary = (auditData as any)?.evidence_summary || {};
    const technicalDetails = (auditData as any)?.technical_details || {};
    
    // Count total issues across all URLs (count failing categories per URL)
    // This ensures we count unique (URL, category) pairs, not just unique category types
    // For single URL: counts categories correctly
    // For multiple URLs: counts total failing categories across all URLs
    const countTotalIssues = () => {
      return urlGroups.reduce((total, urlGroup) => {
        // Count failing categories for this URL
        return total + urlGroup.categories.length;
      }, 0);
    };
    
    const totalIssuesCount = countTotalIssues();
    const persistedIssues = evidenceSummary.total_issues_found;
    const usePersistedIssueCount =
      typeof persistedIssues === "number" && !Number.isNaN(persistedIssues);

    return {
      totalPagesScanned: evidenceSummary.requested_pages || evidenceSummary.total_pages_scanned || auditData?.total_scenarios || 0,
      scanningTime: evidenceSummary.scanning_time || 'N/A',
      totalIssuesFound: usePersistedIssueCount
        ? persistedIssues
        : totalIssuesCount || categoryIssues.length || auditData?.failed_scenarios || 0,
      tagsDetected: evidenceSummary.tags_detected || technicalDetails.tags_detected || trackingIds.length,
      activeTags: evidenceSummary.active_tags || auditData?.passed_scenarios || 0,
      failedTags: evidenceSummary.failed_tags || auditData?.failed_scenarios || 0,
      coverageRate: evidenceSummary.coverage_rate || auditData?.health_score || 0,
      dataQuality: evidenceSummary.data_quality || auditData?.health_score || 0,
      tagLoadSpeed: evidenceSummary.tag_load_speed || 2.0,
      errorRate: evidenceSummary.error_rate || 0,
      trackingIds: trackingIds.length > 0 ? trackingIds.join(', ') : 'N/A'
    };
  }, [auditData, categoryIssues, trackingIds, urlGroups]);

  // Compute benefits from recommendations
  const computedBenefits = React.useMemo(() => {
    if (!auditData?.recommendations || auditData.recommendations.length === 0) {
      return []
    }
    return getBenefitsFromRecommendations(auditData.recommendations)
  }, [auditData?.recommendations])

  const johariCounts = React.useMemo(() => {
    const allRows = urlGroups.flatMap((ug: any) =>
      (ug.allCategories || []).flatMap((cat: any) =>
        (cat.iterations || []).map((it: any) => ({
          scenario_id: it.scenario_id,
          scenario_title: it.scenario_title,
          status: it.status,
          details: (it.ui_details || it.details || "").toString(),
        }))
      )
    )

    const counts = { total: 0, open: 0, blind: 0, hiddenUnknown: 0 }
    allRows.forEach((r: any) => {
      const status = String(r.status || "").toUpperCase()
      if (status === "PASS") counts.open += 1
      else if (status === "WARN") counts.blind += 1
      else if (status === "FAIL") counts.hiddenUnknown += 1
    })
    counts.total = counts.open + counts.blind + counts.hiddenUnknown
    return counts
  }, [urlGroups])

  if (loading) {
    return (
      <div className="p-8">
        <div className="flex items-center justify-center py-12">
        <div className="text-center max-w-md">
            <div className="mx-auto h-12 w-12 animate-spin rounded-full border-4 border-green-600 border-t-transparent"></div>
            <p className="mt-4 text-sm text-gray-600">Loading audit results...</p>
            {sessionWaitHint ? (
              <p className="mt-3 text-xs text-gray-500 leading-relaxed">{sessionWaitHint}</p>
            ) : null}
          </div>
        </div>
      </div>
    )
  }

  if (displayError) {
    return (
      <div className="p-8">
        <div className="flex items-center justify-center py-12">
          <div className="text-center">
            <XCircle className="mx-auto h-12 w-12 text-red-600" />
            <p className="mt-4 text-sm font-semibold text-gray-900">Error Loading Results</p>
            <p className="mt-2 text-sm text-gray-600">{displayError}</p>
            <Button onClick={onBack} className="mt-4">Back to Dashboard</Button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="px-8 pt-4 pb-8">
      {/* Header */}
        <div className="mb-6">
          <Button variant="ghost" onClick={onBack} className="mb-3">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to Dashboard
          </Button>
          <div>
            <div className="flex flex-wrap items-center gap-2 mb-2">
              <h1 className="text-3xl font-bold text-gray-900 flex items-center gap-2">
                Audit Results
                {auditData?.technical_details?.audit_type === "aep_websdk" && (
                  <Badge variant="secondary" className="text-xs">AEP</Badge>
                )}
              </h1>
              {hasMultipleAudits && projectId ? (
                <Button
                  size="sm"
                  variant="outline"
                  className="h-8"
                  onClick={() => {
                    navigate(`/audit-trends/${projectId}`)
                  }}
                  title="Open periodic analysis for this project"
                >
                  <FileBarChart className="mr-2 h-4 w-4" />
                  Periodic Analysis
                </Button>
              ) : null}
            </div>
            <p className="text-sm text-gray-600 mb-0">
              Complete analysis of your website's analytics implementation
            </p>
          </div>
        </div>

      {scenariosLoading ? (
        <div className="mb-4 flex items-center gap-3 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950">
          <div className="h-4 w-4 shrink-0 animate-spin rounded-full border-2 border-amber-800 border-t-transparent" />
          <span>
            Loading detailed scenario results. Large GTM or multi-page audits can return many rows; this may take up to two minutes.
          </span>
        </div>
      ) : null}

      {/* Row 1: Analytic score, Audit Summary, Benefits (single row) + Fix Now */}
      <div className="mb-4">
        <div className="mb-3 flex items-center justify-end">
          {overallScore !== null && overallScore <= 90 && (
            <div className="relative overflow-hidden rounded-md animate-button-bounce">
              {overallScore > 50 && overallScore <= 90 ? (
                <Button
                  size="sm"
                  className="relative h-8 px-6 text-xs bg-gradient-to-r from-emerald-500 to-indigo-600 hover:from-emerald-600 hover:to-indigo-700 text-white z-10 transition-transform"
                  onClick={() => {
                    const categoriesWithIssues = categoryGroups
                      .filter(group => group.groupStatus === 'FAIL' || group.groupStatus === 'WARN')
                      .map(group => group.category)

                    if (categoriesWithIssues.length === 0) {
                      console.warn('No categories with issues found')
                      return
                    }

                    const params = new URLSearchParams({
                      autoSelect: 'true',
                      auditCategories: categoriesWithIssues.join(','),
                    })

                    if (auditSessionId) {
                      params.append('auditSessionId', auditSessionId)
                    }
                    if (auditId) {
                      params.append('auditId', auditId.toString())
                    }

                    const queryString = params.toString()
                    if (projectId) {
                      navigate(`/define-goal/goals/${projectId}${queryString ? `?${queryString}` : ''}`)
                    } else {
                      navigate(`/define-goal${queryString ? `?${queryString}` : ''}`)
                    }
                  }}
                >
                  Fix Now
                </Button>
              ) : overallScore <= 50 ? (
                <Button
                  size="sm"
                  className="relative h-8 px-6 text-xs bg-gradient-to-r from-emerald-500 to-indigo-600 hover:from-emerald-600 hover:to-indigo-700 text-white z-10 transition-transform"
                  onClick={() => {
                    const params = new URLSearchParams()
                    const sessionId = auditSessionId || searchParams.get('auditSessionId')
                    const id = auditId?.toString() || searchParams.get('auditId')

                    if (sessionId) params.append('auditSessionId', sessionId)
                    if (id) params.append('auditId', id)

                    const queryString = params.toString()
                    navigate(`/define-goal${queryString ? `?${queryString}` : ''}`)
                  }}
                >
                  Design Now
                </Button>
              ) : null}
              <div className="absolute inset-0 rounded-md bg-gradient-to-r from-transparent via-white/40 to-transparent animate-shimmer pointer-events-none" />
            </div>
          )}
        </div>

        <div className="grid gap-3 xl:grid-cols-[220px_minmax(260px,1fr)_minmax(260px,1fr)] items-stretch">
        {/* Analytic score */}
        <Card className="h-[200px] min-w-0">
          <CardContent className="px-4 pb-3 pt-2 h-full flex flex-col">
            <div className="mb-0.5">
              <h2 className="text-lg font-bold leading-none text-gray-900 text-center">Analytic score</h2>
            </div>

            <div className="flex-1 flex items-center justify-center">
              <div className="flex flex-col items-center w-full">
                <div className="relative mb-1 w-full flex justify-center">
                  <svg width="160" height="80" viewBox="0 0 240 120" className="overflow-visible">
                    <path d={getArcPath(0, 180)} fill="none" stroke="#e5e7eb" strokeWidth="20" strokeLinecap="round" />

                    {overallScore !== null && (
                      <path
                        d={getArcPath(0, scoreAngle)}
                        fill="none"
                        stroke={
                          overallScore >= 90 ? "#22c55e" :
                          overallScore >= 75 ? "#84cc16" :
                          overallScore >= 60 ? "#eab308" :
                          overallScore >= 40 ? "#f97316" :
                          "#ef4444"
                        }
                        strokeWidth="20"
                        strokeLinecap="round"
                      />
                    )}

                    <text x="120" y="82" textAnchor="middle" className="text-4xl font-bold" fill="#1f2937">
                      {overallScore !== null ? overallScore : '--'}
                    </text>
                    <text x="120" y="100" textAnchor="middle" className="text-sm" fill="#6b7280">
                      {overallScore !== null ? 'out of 100' : ''}
                    </text>
                  </svg>
                </div>

                <Badge className={`mb-1 ${scoreStatus.bgColor} ${scoreStatus.textColor} text-xs px-2 py-0.5`}>
                  {scoreStatus.label}
                </Badge>

                {scoreStatus.description && (
                  <p className="mb-0 px-2 text-center text-[10px] leading-tight text-gray-600 break-words">
                    {scoreStatus.description}
                  </p>
                )}
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Audit Summary */}
        <Card className="h-[200px] min-w-0">
          <CardHeader className="pb-3">
            <CardTitle className="text-base font-bold">Audit Summary</CardTitle>
          </CardHeader>
          <CardContent className="p-4 pt-0 space-y-3">
            <div className="flex items-center justify-between border-b border-gray-100 pb-2">
              <span className="text-sm text-gray-600">Total Pages Scanned</span>
              <span className="text-sm font-semibold text-gray-900">{auditMetrics.totalPagesScanned}</span>
            </div>
            <div className="flex items-center justify-between border-b border-gray-100 pb-2">
              <span className="text-sm text-gray-600">Total Issues Found</span>
              <span className="text-sm font-semibold text-red-600">{auditMetrics.totalIssuesFound}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-sm text-gray-600">Last Audit</span>
              <span className="text-xs font-semibold text-gray-900">{formatAuditDate(auditData?.created_date || new Date().toISOString())}</span>
            </div>
          </CardContent>
        </Card>

        {/* Benefits */}
        <Card className="h-[200px] flex flex-col min-w-0">
          <CardHeader className="pb-3 pt-3">
            <CardTitle className="text-base font-bold">Benefits</CardTitle>
          </CardHeader>
          <CardContent className="flex-1 overflow-hidden pt-0">
            <div className="h-full overflow-y-auto space-y-2 pr-2 [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
              {computedBenefits.length > 0 ? (
                computedBenefits.map((benefit: string, idx: number) => (
                  <div key={`benefit-${idx}-${benefit.substring(0, 20)}`} className="flex gap-2 rounded-lg border border-green-200 bg-green-50 p-2">
                    <TrendingUp className="h-3.5 w-3.5 flex-shrink-0 text-green-600 mt-0.5" />
                    <div className="text-xs text-green-700 leading-snug break-words min-w-0 flex-1">{benefit}</div>
                  </div>
                ))
              ) : (
                <div className="text-xs text-gray-500">No benefits available.</div>
              )}
            </div>
          </CardContent>
        </Card>
        </div>
      </div>

      {/* Row 2: Analytical Issues by Category (full width) */}
      <Card className="mb-4">
        <CardContent className="p-2.5">
          <div className="flex items-center justify-between mb-1">
            <h2 className="text-sm font-bold text-gray-900">Analytical Issues by Category</h2>
          </div>
          <p className="mb-2 text-xs text-gray-600">Each card shows the number of issues found in that category.</p>
          <div className="grid gap-2 md:grid-cols-3 auto-rows-auto items-stretch">
            {dynamicIssueCategories.map((category) => {
              const Icon = category.icon
              return (
                <Card
                  key={category.name}
                  className="cursor-pointer transition-shadow hover:shadow-md h-full min-h-[48px] max-h-[48px]"
                >
                  <CardContent className="px-2.5 py-1.5 h-full flex items-center">
                    <div className="flex flex-row items-center gap-2 w-full">
                      <div className={`flex h-6 w-6 items-center justify-center rounded-lg flex-shrink-0 ${category.color}`}>
                        <Icon className="h-3.5 w-3.5" />
                      </div>
                      <div className="flex flex-col justify-center min-w-0 flex-1">
                        <p className="text-[11px] font-medium text-gray-700 line-clamp-2 leading-tight">
                          {category.name}
                        </p>
                        <div
                          className="mt-0.5 flex items-baseline gap-1"
                          title={`${category.count} ${category.count === 1 ? 'issue' : 'issues'} in ${category.name}`}
                        >
                          <span className="text-xs font-semibold text-gray-900">{category.count}</span>
                          <span className="text-[9px] text-gray-600">
                            {category.count === 1 ? 'issue' : 'issues'}
                          </span>
                        </div>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              )
            })}
          </div>
        </CardContent>
      </Card>

      {/* Row 3: Issue List - Full Width with Lazy Loading */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle className="text-lg">Issue List</CardTitle>
            <div className="flex items-center gap-2">
              <Button variant="outline" size="sm" onClick={toggleAllUrls}>
                {areAllExpanded ? "Collapse All" : "Expand All"}
              </Button>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button ref={downloadButtonRef} size="sm" className="bg-green-600 hover:bg-green-700">
                    <FileDown className="mr-2 h-4 w-4" />
                    Download Report
                    <ChevronDown className="ml-2 h-4 w-4" />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent 
                  align="end" 
                  style={dropdownWidth ? { width: `${dropdownWidth}px` } : undefined}
                  className="min-w-[var(--radix-dropdown-menu-trigger-width)]"
                >
                  <DropdownMenuItem onClick={() => handleDownloadReport('csv')}>
                    <FileDown className="mr-2 h-4 w-4" />
                    Download as CSV
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => handleDownloadReport('xlsx')}>
                    <FileDown className="mr-2 h-4 w-4" />
                    Download as Excel
                  </DropdownMenuItem>
                  <DropdownMenuItem onClick={() => handleDownloadReport('pdf')}>
                    <FileDown className="mr-2 h-4 w-4" />
                    Download as PDF
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="rounded-lg border border-gray-200 bg-white p-3">
            <div className="grid gap-3 md:grid-cols-4">
              {([
                { key: "all", title: "Overview", icon: LayoutGrid, desc: "All results in one view—see what’s working and what needs fixing.", color: "bg-white border-gray-200", count: johariCounts.total },
                { key: "open", title: "Accurate", icon: ThumbsUp, desc: "Planned + implemented correctly—working as expected.", color: "bg-green-50 border-green-200", count: johariCounts.open },
                { key: "blind", title: "Mistracked", icon: AlertTriangle, desc: "Planned, but only partially implemented—results are inconsistent.", color: "bg-amber-50 border-amber-200", count: johariCounts.blind },
                { key: "hiddenUnknown", title: "Dark", icon: EyeOff, desc: "Unplanned + not implemented—not working as expected.", color: "bg-slate-50 border-slate-200", count: johariCounts.hiddenUnknown },
              ] as const satisfies ReadonlyArray<{
                key: JohariFilter
                title: string
                icon: any
                desc: string
                color: string
                count: number
              }>).map((q) => {
                const Icon = q.icon
                return (
                <button
                  key={q.key}
                  type="button"
                  onClick={() => setJohariFilter(q.key)}
                  className={`text-left rounded-lg border p-4 transition-shadow hover:shadow-sm ${q.color} ${
                    johariFilter === q.key ? "ring-2 ring-indigo-500/40" : ""
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex min-w-0 items-center gap-1.5 text-sm font-semibold leading-tight text-gray-900">
                      <span>{q.title}</span>
                      <Icon className="h-[1.15em] w-[1.15em] shrink-0 text-gray-700" aria-hidden />
                    </div>
                    <div className="text-lg font-bold text-gray-900">{q.count}</div>
                  </div>
                  <div className="mt-1 text-xs text-gray-600">{q.desc}</div>
                </button>
                )
              })}
            </div>
          </div>

          {urlGroups.length === 0 && (
            <div className="text-sm text-gray-500">No issues found across URLs.</div>
          )}

          {visibleUrlGroups.map((ug, uIdx) => (
            <div key={ug.url + '-' + uIdx} className="rounded-lg border border-gray-200">
              {/* URL header */}
              <div className="flex items-center justify-between bg-gray-50 px-4 py-2">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => toggleUrl(ug.url)}
                    aria-expanded={expandedUrls.has(ug.url)}
                    aria-controls={`url-box-${uIdx}`}
                    className="rounded p-1 hover:bg-gray-100"
                    title={expandedUrls.has(ug.url) ? "Collapse" : "Expand"}
                  >
                    {expandedUrls.has(ug.url) ? (
                      <ChevronUp className="h-4 w-4 text-gray-600" />
                    ) : (
                      <ChevronDown className="h-4 w-4 text-gray-600" />
                    )}
                  </button>
              <a
                    href={(() => {
                      try {
                    const raw = String(ug.url || '');
                        if (!raw) return '#';
                        return raw.startsWith('http') ? raw : `https://${raw}`;
                      } catch {
                        return '#';
                      }
                    })()}
                    target="_blank" 
                    rel="noopener noreferrer"
                    className="font-mono text-sm text-blue-600 hover:text-blue-800 hover:underline"
                    title={ug.url}
                  >
                    {(() => {
                      const MAX_LEN = 45;
                      const urlStr = String(ug.url || '');
                      if (urlStr.length <= MAX_LEN) return urlStr;
                      return urlStr.slice(0, MAX_LEN) + '...';
                    })()}
                  </a>
                </div>
              <div className="text-sm text-gray-500">
                {(() => {
                  const allCats = ug.allCategories || []
                  // Match table row count: omit INFO iterations; apply same Johari filter as the scenario list.
                  const allRowsUnfiltered = allCats.flatMap((c: any) =>
                    (c.iterations || []).map((it: any) => ({ status: it.status }))
                  )
                  const allRowsNoInfo = allRowsUnfiltered.filter(
                    (r: any) => String(r?.status || "").toUpperCase() !== "INFO"
                  )
                  const allRows =
                    johariFilter === "all"
                      ? allRowsNoInfo
                      : allRowsNoInfo.filter((r: any) => {
                          const status = String(r.status || "").toUpperCase()
                          if (johariFilter === "open") return status === "PASS"
                          if (johariFilter === "blind") return status === "WARN"
                          if (johariFilter === "hiddenUnknown") return status === "FAIL"
                          return true
                        })
                  const totalScenarios = allRows.length
                  const failCats = allCats.filter((c: any) => String(c?.groupStatus || '').toUpperCase() === 'FAIL').length
                  const warnCats = allCats.filter((c: any) => String(c?.groupStatus || '').toUpperCase() === 'WARN').length
                  const suffix = warnCats > 0 ? ` · ${warnCats} warn` : ''
                  return `${totalScenarios} scenario(s) · ${failCats} fail${suffix}`
                })()}
              </div>
              </div>

              {/* URL content */}
              {expandedUrls.has(ug.url) && (
                <div id={`url-box-${uIdx}`} className="divide-y divide-gray-100">
                  {(!ug.allCategories || ug.allCategories.length === 0) && (
                    <div className="px-4 py-3 text-sm text-gray-500">
                      No scenario rows found for this URL.
                    </div>
                  )}

                  {/* Table structure for scenarios (Page Results sheet) */}
                  {ug.allCategories && ug.allCategories.length > 0 && (
                    <div className="overflow-x-auto">
                      <table className="w-full border-collapse">
                        <thead>
                          <tr className="border-b border-gray-200 bg-gray-50">
                            <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 w-[180px]">Category</th>
                            <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 w-[140px]">Scenario ID</th>
                            <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 w-[260px]">Scenario Title</th>
                            <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 w-[80px]">Status</th>
                            <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 w-[90px]">Severity</th>
                            <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 min-w-[260px]">Details</th>
                            <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 min-w-[240px]">Recommendation</th>
                            <th className="px-4 py-2 text-left text-xs font-semibold text-gray-600 min-w-[260px]">Impact</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(() => {
                            const allRowsUnfiltered = (ug.allCategories || []).flatMap((cat: any) =>
                              (cat.iterations || []).map((it: any) => ({
                                category: cat.category,
                                scenario_id: it.scenario_id,
                                scenario_title: it.scenario_title,
                                status: it.status,
                                details: (it.ui_details || it.details || '').toString(),
                                recommendation: (it.recommendation || '').toString(),
                              }))
                            )
                            const allRowsNoInfo = allRowsUnfiltered.filter(
                              (r: any) => String(r?.status || "").toUpperCase() !== "INFO"
                            )

                            const allRows =
                              johariFilter === "all"
                                ? allRowsNoInfo
                                : allRowsNoInfo.filter((r: any) => {
                                    const status = String(r.status || "").toUpperCase()
                                    if (johariFilter === "open") return status === "PASS"
                                    if (johariFilter === "blind") return status === "WARN"
                                    if (johariFilter === "hiddenUnknown") return status === "FAIL"
                                    return true
                                  })

                            const currentPage = Math.max(1, scenarioPageByUrl[ug.url] || 1)
                            const totalPages = Math.max(1, Math.ceil(allRows.length / ISSUE_LIST_SCENARIO_PAGE_SIZE))
                            const pageSafe = Math.min(currentPage, totalPages)
                            const start = (pageSafe - 1) * ISSUE_LIST_SCENARIO_PAGE_SIZE
                            const end = start + ISSUE_LIST_SCENARIO_PAGE_SIZE
                            const pageRows = allRows.slice(start, end)

                            return (
                              <>
                                {pageRows.map((row: any, rIdx: number) => {
                              const impact = getScenarioImpact(
                                row.category,
                                row.scenario_id,
                                row.status,
                                row.recommendation,
                                row.details,
                              )
                              const status = String(row.status || '').toUpperCase()
                              const statusClass =
                                status === 'FAIL'
                                  ? 'text-red-600'
                                  : status === 'WARN'
                                    ? 'text-yellow-600'
                                    : status === 'PASS'
                                      ? 'text-green-600'
                                      : 'text-gray-600'
                              const severity = getDarkSeverityForCategory(row.category, row.status)
                              const severityClass =
                                severity === "High"
                                  ? "text-red-600"
                                  : severity === "Medium"
                                    ? "text-yellow-600"
                                    : severity === "Low"
                                      ? "text-blue-600"
                                      : "text-gray-400"
                              return (
                                <tr
                                  key={`${row.category}-${row.scenario_id || rIdx}-${rIdx}`}
                                  className="border-b border-gray-100 hover:bg-gray-50"
                                >
                                  <td className="px-4 py-3 align-top">
                                    <Badge variant="outline" className="font-normal whitespace-nowrap">
                                      {row.category}
                                    </Badge>
                                  </td>
                                  <td className="px-4 py-3 align-top font-mono text-xs text-gray-700 whitespace-nowrap">
                                    {row.scenario_id || '—'}
                                  </td>
                                  <td className="px-4 py-3 align-top">
                                    <div className="text-sm font-semibold text-gray-900">
                                      {row.scenario_title || '—'}
                                    </div>
                                  </td>
                                  <td className="px-4 py-3 align-top">
                                    <span className={`${statusClass} text-sm font-semibold whitespace-nowrap`}>
                                      {scenarioStatusDisplayLabel(row.status)}
                                    </span>
                                  </td>
                                  <td className="px-4 py-3 align-top">
                                    <span className={`${severityClass} text-sm font-semibold whitespace-nowrap`}>
                                      {severity}
                                    </span>
                                  </td>
                                  <td className="px-4 py-3 align-top">
                                    <TooltipProvider>
                                      <Tooltip>
                                        <TooltipTrigger asChild>
                                          <div className="text-sm text-gray-700 line-clamp-3 cursor-help whitespace-pre-line">
                                            {row.details || '—'}
                                          </div>
                                        </TooltipTrigger>
                                        <TooltipContent side="top" className="max-w-xl p-3 text-sm bg-gray-900 text-white z-50">
                                          <p className="whitespace-pre-line">{row.details || '—'}</p>
                                        </TooltipContent>
                                      </Tooltip>
                                    </TooltipProvider>
                                  </td>
                                  <td className="px-4 py-3 align-top">
                                    <TooltipProvider>
                                      <Tooltip>
                                        <TooltipTrigger asChild>
                                          <div className="text-sm text-gray-700 line-clamp-3 cursor-help whitespace-pre-line">
                                            {row.recommendation || '—'}
                                          </div>
                                        </TooltipTrigger>
                                        <TooltipContent side="top" className="max-w-xl p-3 text-sm bg-gray-900 text-white z-50">
                                          <p className="whitespace-pre-line">{row.recommendation || '—'}</p>
                                        </TooltipContent>
                                      </Tooltip>
                                    </TooltipProvider>
                                  </td>
                                  <td className="px-4 py-3 align-top">
                                    <TooltipProvider>
                                      <Tooltip>
                                        <TooltipTrigger asChild>
                                          <div className="text-sm text-gray-700 line-clamp-3 cursor-help">
                                            {impact}
                                          </div>
                                        </TooltipTrigger>
                                        <TooltipContent side="top" className="max-w-xl p-3 text-sm bg-gray-900 text-white z-50">
                                          <p className="whitespace-normal">{impact}</p>
                                        </TooltipContent>
                                      </Tooltip>
                                    </TooltipProvider>
                                  </td>
                                </tr>
                              )
                                })}
                                {allRows.length > ISSUE_LIST_SCENARIO_PAGE_SIZE && (
                                  <tr>
                                    <td colSpan={8} className="px-4 py-3">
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
          ))}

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
        </CardContent>
      </Card>

    </div>
  )
}
