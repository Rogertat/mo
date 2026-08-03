/**
 * Audit Report Export Utilities
 * Supports CSV, XLSX, and PDF formats with the same content structure
 */

import * as XLSX from 'xlsx';
import { saveAs } from 'file-saver';
import jsPDF from 'jspdf';
import 'jspdf-autotable';
import type { AnalyticsPresenceAudit, AnalyticsPresenceScenario } from '@/lib/audit-api';
import { getDarkSeverityForCategory } from '@/lib/audit-severity-utils';
import { mapScenarioToCategory } from '@/lib/audit-scenario-category-utils';
import {
  getGtmAuditImpact,
  getGtmAuditRecommendation,
  isGtmAuditType,
} from '@/lib/gtm-audit-playbook';
import { normalizeAuditUrl } from '@/lib/audit-url-normalize';
import { buildTagScanExportSummary } from '@/lib/tag-scan-results';
import { buildDeepScanExportSummary } from '@/lib/deep-scan-results';
import { buildPageScanExportSummary } from '@/lib/page-scan-results';

/** Scenario ID to business impact (non-technical). Explains consequences if issue not fixed. */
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
  gtm_form_load: 'Without form-load tracking, you cannot see how many forms were available when users landed on the page.',
  gtm_form_validation_error: 'Without validation-error tracking, you cannot measure where users struggle with required fields.',
  gtm_form_complete: 'Without form-completion tracking, you cannot reliably count successful submissions or conversions.',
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

const DEFAULT_IMPACT = 'Incomplete analytics leads to unreliable reporting and weaker business decisions.';
const PASS_IMPACT = 'No business impact; tracking is in place.';
const AEP_CTA_DUPLICATE_WARN_IMPACT =
  'Multiple AEP link-click events fired for one interaction; click counts may inflate. Review Launch/rules so only one sendEvent fires per click.';
const EXPORT_STATUS_LABELS: Record<string, string> = {
  PASS: 'Accurate',
  WARN: 'Mistracked',
  FAIL: 'Dark Data',
};

/** Summary sheet row labels (aligned with scenario status display names). */
const summaryScenarioCountLabel = (key: 'PASS' | 'WARN' | 'FAIL') =>
  `${EXPORT_STATUS_LABELS[key]} Scenarios`;

// Extend jsPDF type to include autoTable
// NOSONAR: Interface name must match the external library's class name (jsPDF)
declare module 'jspdf' {
  interface jsPDF {
    autoTable: (options: any) => jsPDF;
    lastAutoTable?: {
      finalY: number;
    };
  }
}

/**
 * Unified data structure for all export formats
 */
export interface AuditExportData {
  header: {
    title: string;
    generated: string;
    url: string;
    healthScore: number;
    status: string;
    statusDescription: string;
    aepOrgId?: string;
    alloyVersions?: string;
  };
  summary: {
    totalPagesScanned: number;
    totalIssuesFound: number;
    totalScenarios?: number;
    passedScenarios?: number;
    failedScenarios?: number;
    warningScenarios?: number;
  };
  categories: Array<{ category: string; score: number }>;
  pages: Array<{
    url: string;
    scenarioId: string;
    scenarioTitle: string;
    status: string;
    severity: string;
    details: string;
    recommendation: string;
    impact: string;
    evidenceCount: number;
  }>;
  issues: Array<{
    category: string;
    description: string;
    status: string;
    page: string;
    evidence: string;
    recommendation: string;
    scenarioId: string;
  }>;
  evidence: Array<{
    scenarioId: string;
    scenarioTitle: string;
    status: string;
    type: string;
    code: string;
  }>;
  recommendations: Array<{
    priority: string;
    text: string;
  }>;
  technical: {
    issuesByCategory?: Record<string, number>;
  };
  tagScan?: {
    completenessStatus: string;
    completenessLabel: string;
    validationStatus: string;
    validationLabel: string;
    exactValidationRun: boolean;
    exactValidationPass: boolean | null;
    disclaimer: string;
    containerFilesChecked: number | null;
    containerFilesFetched: number | null;
    containerFilesFailed: number | null;
    xdrItemsMapped: number | null;
    xdrItemsMissing: number | null;
    xdrItemsAmbiguous: number | null;
    xdrItemsUnsupported: number | null;
    xdrItemsObserved: number | null;
    parseStatus: string | null;
    skippedItems: Array<{
      type?: string;
      url?: string;
      reason?: string;
      message?: string;
    }>;
  };
  deepScan?: {
    completenessStatus: string;
    completenessLabel: string;
    validationStatus: string;
    validationLabel: string;
    exactValidationRun: boolean;
    exactValidationPass: boolean | null;
    disclaimer: string;
    urlsDeclared: number | null;
    urlsChecked: number | null;
    urlsFailed: number | null;
    urlsSkipped: number | null;
    interactionsDiscovered: number | null;
    interactionsTerminal: number | null;
    interactionsSkipped: number | null;
    interactionFailures: number | null;
    journeysTotal: number | null;
    journeysCompleted: number | null;
    inventoryCacheHit: boolean | null;
    inventoryCacheSeeded: number | null;
    skippedItems: Array<{
      type?: string;
      url?: string;
      reason?: string;
      message?: string;
    }>;
    partialWarning: string | null;
  };
  pageScan?: {
    completenessStatus: string;
    completenessLabel: string;
    validationStatus: string;
    validationLabel: string;
    disclaimer: string;
    urlsDeclared: number | null;
    urlsChecked: number | null;
    urlsFailed: number | null;
    pageRows: Array<{
      url: string;
      status: string;
      scenarioCount?: number | null;
    }>;
    partialWarning: string | null;
  };
}

/**
 * Transform audit data to unified export format
 */
export function transformAuditData(
  auditData: AnalyticsPresenceAudit | null,
  scenarios: AnalyticsPresenceScenario[],
  categoryIssues: any[],
  getSourceUrlForScenario?: (scenario: AnalyticsPresenceScenario, index: number) => string,
  totalPagesScanned?: number,
  totalIssuesFound?: number
): AuditExportData {
  if (!auditData) {
    throw new Error('No audit data available');
  }

  const technicalDetails = (auditData.technical_details as any) ?? {};
  const aepOrgId = typeof technicalDetails?.aep_org_id === 'string' ? technicalDetails.aep_org_id : undefined;
  const alloyVersions = typeof technicalDetails?.alloy_versions === 'string' ? technicalDetails.alloy_versions : undefined;

  // Determine which platform was audited so we only export relevant scenarios/issues
  const rawAuditType = technicalDetails?.audit_type as string | undefined;
  const auditType = (rawAuditType || 'launch').toLowerCase();

  const AEP_EXPORT_EXCLUDED_SCENARIO_IDS = new Set([
    'aep_websdk_ee_detected',
    'aep_websdk_loaded',
    'aep_tracking_stability',
    'aep_ee_event_fields_valid',
    'aep_scroll_tracking_classified',
  ]);

  // Shared, platform-NEUTRAL interaction-probe findings (no aep_ prefix) that the AEP audit appends
  // to its results (backend services/aep_websdk_audit_engine.py -> scenario_results.extend(probe_scenarios)).
  // Source of truth = the probe files under services/interaction_probes/ + services/scroll_probes/.
  // Without this set an AEP export silently drops every dropdown / location / hover / scroll-sub-type /
  // phone / image / search finding. Keep in sync when a new shared interaction probe is added.
  const AEP_SHARED_PROBE_SCENARIO_IDS = new Set([
    // click-family probes
    'click_to_phone_tracking', 'click_to_whatsapp_tracking', 'click_to_top_tracking',
    'dropdown_menu_tracking', 'location_interaction_tracking', 'image_click_tracking',
    // hover probes
    'hover_interaction_tracking', 'hover_tooltip_tracking', 'hover_dropdown_tracking',
    'hover_animation_tracking', 'hover_zoom_tracking',
    // scroll sub-type probes
    'horizontal_scroll_tracking', 'infinite_scroll_tracking', 'sticky_scroll_tracking',
    'scroll_reveal_animation_tracking', 'parallax_scroll_tracking',
    // internal-search probe
    'internal_search_tracking',
  ]);

  const isScenarioForAuditType = (scenarioId: string | undefined, type: string): boolean => {
    const id = (scenarioId || '').toLowerCase();

    if (type === 'gtm') {
      // GTM/GA4 audits: only GA4 / GTM-related scenarios
      if (!id) return false;
      return (
        id.startsWith('ga4_') ||
        id.includes('gtm') ||
        id === 'scroll_depth_tracking' ||
        id.includes('scroll') ||
        id === 'page404_error_tagging'
      );
    }

    if (type === 'aep_websdk') {
      // AEP exports: aep_* scenarios, 404/error-page tagging (page404_tracking_engine — not aep_-
      // prefixed but part of AEP runs), and ALL shared interaction-probe findings the AEP audit
      // appends (dropdown / location / hover / scroll sub-types / phone / image / search). These
      // carry no aep_ prefix, so without the set they'd be silently dropped from the report.
      return (
        id.startsWith('aep_') ||
        id === 'page404_error_tagging' ||
        AEP_SHARED_PROBE_SCENARIO_IDS.has(id)
      );
    }

    // Default (launch / adobe): exclude GA4 and AEP-only scenarios
    if (!id) return true;
    if (id.startsWith('ga4_')) return false;
    if (id.startsWith('aep_')) return false;
    return true;
  };

  const filteredScenarios = scenarios.filter((s) => {
    const sid = (s.scenario_id || '').toLowerCase();
    if (AEP_EXPORT_EXCLUDED_SCENARIO_IDS.has(sid)) return false;
    return isScenarioForAuditType(s.scenario_id, auditType);
  });
  const filteredCategoryIssues = categoryIssues.filter((issue: any) => {
    const sid = (issue.scenarioId || '').toLowerCase();
    if (AEP_EXPORT_EXCLUDED_SCENARIO_IDS.has(sid)) return false;
    return isScenarioForAuditType(issue.scenarioId, auditType);
  });

  // Get URL from audit data
  const getUrl = (scenario: AnalyticsPresenceScenario, index: number): string => {
    if (getSourceUrlForScenario) {
      return getSourceUrlForScenario(scenario, index);
    }
    return auditData.url || '/';
  };

  // Helper: get business impact from scenario_id and status (non-technical)
  const getImpact = (
    scenarioId: string,
    status: string,
    recommendation?: string,
    details?: string,
    scenarioTitle?: string,
  ): string => {
    if (isGtmAuditType(auditType)) {
      const gtmImpact = getGtmAuditImpact(scenarioId, status, scenarioTitle);
      if (gtmImpact) return gtmImpact;
    }
    if (status === 'PASS') return PASS_IMPACT;
    const sid = (scenarioId || '').trim();
    const sidLower = sid.toLowerCase();
    const rec = (recommendation || '').toLowerCase();
    const det = (details || '').toLowerCase();
    const dupHint =
      rec.includes('duplicate') ||
      det.includes('duplicate') ||
      rec.includes('duplicates') ||
      det.includes('duplicates');
    if (
      String(status || '').toUpperCase() === 'WARN' &&
      dupHint &&
      sidLower.startsWith('aep_cta')
    ) {
      return AEP_CTA_DUPLICATE_WARN_IMPACT;
    }
    return SCENARIO_BUSINESS_IMPACT[sid] ?? DEFAULT_IMPACT;
  };

  const getRecommendation = (
    scenarioId: string,
    status: string,
    backendRecommendation?: string,
    scenarioTitle?: string,
  ): string => {
    if (isGtmAuditType(auditType)) {
      const gtmRec = getGtmAuditRecommendation(scenarioId, status, scenarioTitle);
      if (gtmRec) return gtmRec;
    }
    return backendRecommendation || '';
  };

  // Transform pages/scenarios - only for the current audit platform
  const pages = filteredScenarios.map((scenario, index) => ({
    url: getUrl(scenario, index),
    scenarioId: scenario.scenario_id || 'N/A',
    scenarioTitle: scenario.scenario_title || '',
    status: scenario.status || 'UNKNOWN',
    severity: getDarkSeverityForCategory(
      mapScenarioToCategory(scenario.scenario_title || '', scenario.scenario_id || ''),
      scenario.status,
    ),
    details: scenario.details || '',
    recommendation: getRecommendation(
      scenario.scenario_id || '',
      scenario.status || 'UNKNOWN',
      scenario.recommendation || '',
      scenario.scenario_title || '',
    ),
    impact: getImpact(
      scenario.scenario_id || '',
      scenario.status || 'UNKNOWN',
      scenario.recommendation || '',
      scenario.details || '',
      scenario.scenario_title || '',
    ),
    evidenceCount: Array.isArray(scenario.evidence) ? scenario.evidence.length : 0,
  }));

  // Ensure all requested URLs appear in exports, even when audit failed on some URLs.
  const requestedUrlsRaw = ((auditData.technical_details as any)?.requested_urls ?? []) as string[];
  const requestedUrlsNormalized = Array.from(
    new Set(
      requestedUrlsRaw
        .map((u) => normalizeAuditUrl(String(u || '').trim()))
        .filter((u) => !!u && u !== '/')
    )
  );
  const existingPageUrls = new Set(pages.map((p) => normalizeAuditUrl(p.url)));
  requestedUrlsNormalized.forEach((url, idx) => {
    if (!existingPageUrls.has(url)) {
      pages.push({
        url,
        scenarioId: `url_audit_status_${idx + 1}`,
        scenarioTitle: 'URL Audit Status',
        status: 'FAIL',
        severity: getDarkSeverityForCategory(undefined, 'FAIL'),
        details: 'URL was discovered but audit did not complete for this page.',
        recommendation: 'Retry audit for this URL or run at lower concurrency.',
        impact: 'Page-level analytics status unavailable for this URL due to failed scan.',
        evidenceCount: 0,
      });
    }
  });

  // Transform issues - only for the current audit platform
  const issues = filteredCategoryIssues.map((issue: any) => ({
    category: issue.tag || 'Other',
    description: issue.issue || '',
    status: issue.status || 'Issue',
    page: issue.page || '/',
    evidence: Array.isArray(issue.evidence) ? issue.evidence.join('; ') : '',
    recommendation: issue.recommendation || '',
    scenarioId: issue.scenarioId || 'N/A',
  }));

  // Transform evidence
  const evidence: AuditExportData['evidence'] = [];
  filteredScenarios.forEach((scenario) => {
    const scenarioId = scenario.scenario_id || 'N/A';
    const scenarioTitle = scenario.scenario_title || '';
    const status = scenario.status || 'UNKNOWN';
    
    if (Array.isArray(scenario.evidence) && scenario.evidence.length > 0) {
      scenario.evidence.forEach((ev) => {
        let evidenceType: string;
        if (ev.includes('http')) {
          evidenceType = 'URL';
        } else if (ev.includes('script')) {
          evidenceType = 'Script';
        } else if (ev.includes('AppMeasurement')) {
          evidenceType = 'Analytics Code';
        } else if (ev.includes('RSID')) {
          evidenceType = 'RSID';
        } else if (ev.includes('form')) {
          evidenceType = 'Form Element';
        } else {
          evidenceType = 'Other';
        }
        evidence.push({
          scenarioId,
          scenarioTitle,
          status,
          type: evidenceType,
          code: ev,
        });
      });
    } else {
      evidence.push({
        scenarioId,
        scenarioTitle,
        status,
        type: 'No Evidence',
        code: 'N/A',
      });
    }
  });

  // Transform recommendations
  const recommendations: AuditExportData['recommendations'] = [];
  if (auditData.recommendations && Array.isArray(auditData.recommendations)) {
    auditData.recommendations.forEach((rec) => {
      let priority: string;
      if (rec.includes('CRITICAL') || rec.includes('⚠️')) {
        priority = 'CRITICAL';
      } else if (rec.includes('❌')) {
        priority = 'HIGH';
      } else if (rec.includes('🟡')) {
        priority = 'MEDIUM';
      } else if (rec.includes('🟢') || rec.includes('✅')) {
        priority = 'LOW';
      } else {
        priority = 'NORMAL';
      }
      recommendations.push({
        priority,
        text: rec,
      });
    });
  }

  // Transform categories
  const categoryScores = auditData.evidence_summary?.category_scores || {};
  const categories = Object.entries(categoryScores).map(([category, score]) => ({
    category,
    score: typeof score === 'number' ? score : 0,
  }));

  const tagScan = buildTagScanExportSummary(auditData);
  const deepScan = buildDeepScanExportSummary(auditData);
  const pageScan = buildPageScanExportSummary(auditData);

  return {
    header: {
      title: 'ANALYTICS AUDIT REPORT',
      generated: new Date().toLocaleString(),
      url: auditData.url || 'N/A',
      healthScore: auditData.health_score ?? 0,
      status: auditData.status_label ?? auditData.overall_status ?? 'Unknown',
      statusDescription: auditData.status_description ?? auditData.recommendations?.[0] ?? 'N/A',
      aepOrgId,
      alloyVersions,
    },
    summary: {
      totalPagesScanned: totalPagesScanned ?? (auditData.evidence_summary as any)?.requested_pages ?? auditData.evidence_summary?.total_pages_scanned ?? 0,
      totalIssuesFound: totalIssuesFound ?? auditData.evidence_summary?.total_issues_found ?? 0,
      totalScenarios: auditData.total_scenarios,
      passedScenarios: auditData.passed_scenarios,
      failedScenarios: auditData.failed_scenarios,
      warningScenarios: auditData.warning_scenarios,
    },
    categories,
    pages,
    issues,
    evidence,
    recommendations,
    technical: {
      issuesByCategory: auditData.technical_details?.issues_by_category || {},
    },
    tagScan: tagScan ?? undefined,
    deepScan: deepScan ?? undefined,
    pageScan: pageScan ?? undefined,
  };
}

/**
 * Resolve the audited page URL for a scenario row (multi-URL audits).
 */
export function resolveScenarioSourceUrl(
  auditData: AnalyticsPresenceAudit,
  scenario: AnalyticsPresenceScenario,
  index: number
): string {
  const technicalDetails = (auditData.technical_details as Record<string, unknown>) ?? {};
  const scenarioUrlMapping = (technicalDetails.scenario_url_mapping as Array<{
    position?: number;
    source_url?: string;
  }>) || [];
  const mappingByPosition = new Map<number, string>();

  scenarioUrlMapping.forEach((mapping) => {
    if (mapping.position !== undefined && mapping.source_url) {
      mappingByPosition.set(mapping.position, mapping.source_url);
    }
  });

  const extractUrlFromEvidenceItem = (item: string): string | null => {
    if (!item.includes('__METADATA_SOURCE_URL__:')) return null;
    const match = item.match(/__METADATA_SOURCE_URL__:(.+?)__/);
    if (match?.[1]) return match[1];
    const altMatch = item.match(/__METADATA_SOURCE_URL__:(.+)/);
    if (altMatch?.[1]) return altMatch[1].replace(/__$/, '');
    return null;
  };

  const extractSourceUrlFromEvidence = (): string | null => {
    if (!scenario.evidence || !Array.isArray(scenario.evidence)) return null;
    for (const item of scenario.evidence) {
      if (typeof item !== 'string') continue;
      const url = extractUrlFromEvidenceItem(item);
      if (url) return url;
    }
    return null;
  };

  return (
    (scenario as AnalyticsPresenceScenario & { source_url?: string }).source_url ||
    extractSourceUrlFromEvidence() ||
    mappingByPosition.get(index) ||
    auditData.url ||
    '/'
  );
}

export function computeAuditExportMetrics(
  auditData: AnalyticsPresenceAudit,
  scenarios: AnalyticsPresenceScenario[],
  getSourceUrl: (scenario: AnalyticsPresenceScenario, index: number) => string
): { totalPagesScanned: number; totalIssuesFound: number } {
  const evidenceSummary = (auditData.evidence_summary as Record<string, unknown>) ?? {};
  const technicalDetails = (auditData.technical_details as Record<string, unknown>) ?? {};
  const requestedUrls = Array.isArray(technicalDetails.requested_urls)
    ? (technicalDetails.requested_urls as string[])
    : [];

  const uniqueUrls = new Set<string>();
  requestedUrls.forEach((rawUrl) => {
    const normalized = normalizeAuditUrl(String(rawUrl || '').trim());
    if (normalized && normalized !== '/') uniqueUrls.add(normalized);
  });

  scenarios.forEach((scenario, index) => {
    const url = normalizeAuditUrl(getSourceUrl(scenario, index));
    if (url && url !== '/') uniqueUrls.add(url);
  });

  const coverageSummary =
    (evidenceSummary.coverage_summary as Record<string, unknown> | undefined) ||
    (technicalDetails.coverage_summary as Record<string, unknown> | undefined) ||
    {};

  const totalPagesScanned =
    Number(evidenceSummary.requested_pages) ||
    Number(evidenceSummary.total_pages_scanned) ||
    Number(coverageSummary.urls_declared) ||
    uniqueUrls.size ||
    0;

  const totalIssuesFound = scenarios.filter((scenario) => {
    const status = String(scenario.status || '').toUpperCase();
    return status === 'FAIL' || status === 'WARN' || status === 'ORPHAN';
  }).length;

  return { totalPagesScanned, totalIssuesFound };
}

function getExportStatusLabel(status: string | undefined | null): string {
  const normalized = String(status ?? '').trim().toUpperCase();
  if (!normalized) return 'UNKNOWN';
  return EXPORT_STATUS_LABELS[normalized] ?? normalized;
}

/**
 * Helper function to get pages grouped by URL
 * These are the ONLY URLs that were actually analyzed
 */
function getPagesByUrl(data: AuditExportData): Record<string, typeof data.pages> {
  const pagesByUrl: Record<string, typeof data.pages> = {};
  data.pages.forEach((page) => {
    const url = normalizeAuditUrl(page.url);
    if (!pagesByUrl[url]) pagesByUrl[url] = [];
    pagesByUrl[url].push(page);
  });
  return pagesByUrl;
}

/**
 * Helper function to create scenarioId to URL mapping from pages
 * This is the source of truth for URL associations
 */
function getScenarioIdToUrlMapping(data: AuditExportData): Record<string, string> {
  const scenarioIdToUrl: Record<string, string> = {};
  data.pages.forEach((page) => {
    const url = normalizeAuditUrl(page.url);
    scenarioIdToUrl[page.scenarioId] = url;
  });
  return scenarioIdToUrl;
}

/**
 * Helper function to get issues grouped by URL
 * Uses scenarioId mapping from pages as the source of truth
 * Only includes issues for URLs that were actually analyzed (have pages)
 */
function getIssuesByUrl(
  data: AuditExportData,
  scenarioIdToUrl: Record<string, string>,
  pagesByUrl: Record<string, typeof data.pages>
): Record<string, typeof data.issues> {
  const issuesByUrl: Record<string, typeof data.issues> = {};

  data.issues.forEach((issue) => {
    let url: string | undefined;

    // Prefer explicit page URL (supports duplicate scenario IDs across multiple audited URLs)
    const pageUrl = normalizeAuditUrl(issue.page);
    if (pagesByUrl[pageUrl]) {
      url = pageUrl;
    } else if (issue.scenarioId && issue.scenarioId !== 'N/A') {
      url = scenarioIdToUrl[issue.scenarioId];
    }

    // Only add issue if we found a valid URL that exists in pages
    if (url && pagesByUrl[url]) {
      if (!issuesByUrl[url]) issuesByUrl[url] = [];
      issuesByUrl[url].push(issue);
    }
  });

  return issuesByUrl;
}

/**
 * Helper function to get evidence grouped by URL
 * Uses scenarioId mapping from pages as the source of truth
 * Only includes evidence for URLs that were actually analyzed (have pages)
 */
function getEvidenceByUrl(
  data: AuditExportData,
  scenarioIdToUrl: Record<string, string>,
  pagesByUrl: Record<string, typeof data.pages>
): Record<string, typeof data.evidence> {
  const evidenceByUrl: Record<string, typeof data.evidence> = {};

  data.evidence.forEach((ev) => {
    const url = scenarioIdToUrl[ev.scenarioId];
    // Only add evidence if URL exists in pages (was actually analyzed)
    if (url && pagesByUrl[url]) {
      if (!evidenceByUrl[url]) evidenceByUrl[url] = [];
      evidenceByUrl[url].push(ev);
    }
  });

  return evidenceByUrl;
}

/**
 * Group export data by URL for organized reporting
 * Only includes URLs that were actually analyzed (have pages)
 */
function groupDataByUrl(data: AuditExportData): Array<{
  url: string;
  pages: typeof data.pages;
  issues: typeof data.issues;
  evidence: typeof data.evidence;
  summary: {
    totalPages: number;
    totalIssues: number;
    passedScenarios: number;
    failedScenarios: number;
    warningScenarios: number;
  };
}> {
  // Step 1: Get pages grouped by URL - these are the ONLY URLs we care about (actual analyzed URLs)
  const pagesByUrl = getPagesByUrl(data);

  // Step 2: Create a map of scenarioId to URL from pages (this is the source of truth)
  const scenarioIdToUrl = getScenarioIdToUrlMapping(data);

  // Step 3: Get issues grouped by URL using helper function
  const issuesByUrl = getIssuesByUrl(data, scenarioIdToUrl, pagesByUrl);

  // Step 4: Get evidence grouped by URL using helper function
  const evidenceByUrl = getEvidenceByUrl(data, scenarioIdToUrl, pagesByUrl);

  // Step 5: Only return URLs that have actual page data (were actually analyzed)
  // Sort URLs to maintain consistent order using localeCompare for reliable alphabetical sorting
  const analyzedUrls = Object.keys(pagesByUrl).sort((a, b) => a.localeCompare(b));

  // Build grouped data - ONLY for URLs that have pages
  return analyzedUrls.map((url) => {
    const pages = pagesByUrl[url] || [];
    const issues = issuesByUrl[url] || [];
    const evidence = evidenceByUrl[url] || [];

    // Calculate summary for this URL
    const passedScenarios = pages.filter(p => p.status === 'PASS').length;
    const failedScenarios = pages.filter(p => p.status === 'FAIL').length;
    const warningScenarios = pages.filter(p => p.status === 'WARN').length;

    return {
      url,
      pages,
      issues,
      evidence,
      summary: {
        totalPages: pages.length,
        totalIssues: issues.length,
        passedScenarios,
        failedScenarios,
        warningScenarios,
      },
    };
  });
}

/**
 * Generate CSV report
 */
export function generateCSVReport(data: AuditExportData): Blob {
  const csvData: string[] = [];
  const q = (v: any) => `"${String(v ?? '').replace(/"/g, '""')}"`;

  // Header Section
  csvData.push(data.header.title);
  csvData.push(`Generated:,${q(data.header.generated)}`);
  csvData.push(`URL:,${q(data.header.url)}`);
  csvData.push(`Health Score:,${data.header.healthScore}/100`);
  csvData.push(`Status:,${q(data.header.status)}`);
  csvData.push(`Status Description:,${q(data.header.statusDescription)}`);
  csvData.push('');

  // Summary Section
  csvData.push('=== AUDIT SUMMARY ===');
  csvData.push('Metric,Value');
  csvData.push(`Total Pages Scanned,${data.summary.totalPagesScanned}`);
  csvData.push(`Total Issues Found,${data.summary.totalIssuesFound}`);
  if (data.summary.totalScenarios !== undefined) {
    csvData.push(`Total Scenarios,${data.summary.totalScenarios}`);
  }
  if (data.summary.passedScenarios !== undefined) {
    csvData.push(`${summaryScenarioCountLabel('PASS')},${data.summary.passedScenarios}`);
  }
  if (data.summary.failedScenarios !== undefined) {
    csvData.push(`${summaryScenarioCountLabel('FAIL')},${data.summary.failedScenarios}`);
  }
  if (data.summary.warningScenarios !== undefined) {
    csvData.push(`${summaryScenarioCountLabel('WARN')},${data.summary.warningScenarios}`);
  }
  if (data.tagScan) {
    csvData.push('');
    csvData.push('=== TAG SCAN VERIFICATION ===');
    csvData.push('Metric,Value');
    csvData.push(`Completeness,${q(data.tagScan.completenessLabel)}`);
    csvData.push(`Validation,${q(data.tagScan.validationLabel)}`);
    csvData.push(`Exact validation run,${data.tagScan.exactValidationRun ? 'Yes' : 'No'}`);
    if (data.tagScan.exactValidationPass != null) {
      csvData.push(`Exact validation pass,${data.tagScan.exactValidationPass ? 'Yes' : 'No'}`);
    }
    if (data.tagScan.containerFilesChecked != null) {
      csvData.push(`Container files checked,${data.tagScan.containerFilesChecked}`);
    }
    if (data.tagScan.containerFilesFetched != null) {
      csvData.push(`Container files fetched,${data.tagScan.containerFilesFetched}`);
    }
    if (data.tagScan.containerFilesFailed != null) {
      csvData.push(`Container files failed,${data.tagScan.containerFilesFailed}`);
    }
    if (data.tagScan.xdrItemsMapped != null) {
      csvData.push(`XDR items mapped,${data.tagScan.xdrItemsMapped}`);
    }
    if (data.tagScan.xdrItemsMissing != null) {
      csvData.push(`XDR items missing,${data.tagScan.xdrItemsMissing}`);
    }
    if (data.tagScan.xdrItemsAmbiguous != null) {
      csvData.push(`XDR items needing review,${data.tagScan.xdrItemsAmbiguous}`);
    }
    if (data.tagScan.parseStatus) {
      csvData.push(`Parse status,${q(data.tagScan.parseStatus)}`);
    }
    csvData.push(`Disclaimer,${q(data.tagScan.disclaimer)}`);
    if (data.tagScan.skippedItems.length > 0) {
      csvData.push('');
      csvData.push('Skipped item,Reason,URL');
      data.tagScan.skippedItems.forEach((item) => {
        csvData.push(
          `${q(item.type || '')},${q(item.reason || item.message || '')},${q(item.url || '')}`
        );
      });
    }
  }
  if (data.deepScan) {
    csvData.push('');
    csvData.push('=== DEEP SCAN COVERAGE ===');
    csvData.push('Metric,Value');
    if (data.deepScan.partialWarning) {
      csvData.push(`Warning,${q(data.deepScan.partialWarning)}`);
    }
    csvData.push(`Completeness,${q(data.deepScan.completenessLabel)}`);
    csvData.push(`Validation,${q(data.deepScan.validationLabel)}`);
    csvData.push(`Exact validation run,${data.deepScan.exactValidationRun ? 'Yes' : 'No'}`);
    if (data.deepScan.exactValidationPass != null) {
      csvData.push(`Exact validation pass,${data.deepScan.exactValidationPass ? 'Yes' : 'No'}`);
    }
    if (data.deepScan.urlsDeclared != null) {
      csvData.push(`Pages found,${data.deepScan.urlsDeclared}`);
    }
    if (data.deepScan.urlsChecked != null) {
      csvData.push(`Pages checked,${data.deepScan.urlsChecked}`);
    }
    if (data.deepScan.urlsFailed != null) {
      csvData.push(`Pages could not check,${data.deepScan.urlsFailed}`);
    }
    if (data.deepScan.interactionsDiscovered != null) {
      csvData.push(`Interactions found,${data.deepScan.interactionsDiscovered}`);
    }
    if (data.deepScan.interactionsTerminal != null) {
      csvData.push(`Interactions checked,${data.deepScan.interactionsTerminal}`);
    }
    if (data.deepScan.interactionsSkipped != null) {
      csvData.push(`Not checked for safety,${data.deepScan.interactionsSkipped}`);
    }
    if (data.deepScan.journeysCompleted != null) {
      csvData.push(`Journeys completed,${data.deepScan.journeysCompleted}`);
    }
    if (data.deepScan.inventoryCacheHit != null) {
      csvData.push(
        `Inventory cache,${
          data.deepScan.inventoryCacheHit ? 'hit' : 'miss'
        }${
          data.deepScan.inventoryCacheSeeded != null
            ? ` (${data.deepScan.inventoryCacheSeeded} seeded)`
            : ''
        }`
      );
    }
    csvData.push(`Disclaimer,${q(data.deepScan.disclaimer)}`);
  }
  if (data.pageScan) {
    csvData.push('');
    csvData.push('=== PAGE SCAN COVERAGE (SELECTED PAGES ONLY) ===');
    if (data.pageScan.partialWarning) {
      csvData.push(`Warning,${q(data.pageScan.partialWarning)}`);
    }
    csvData.push(`Completeness,${q(data.pageScan.completenessLabel)}`);
    csvData.push(`Validation,${q(data.pageScan.validationLabel)}`);
    if (data.pageScan.urlsDeclared != null) {
      csvData.push(`Pages selected,${data.pageScan.urlsDeclared}`);
    }
    if (data.pageScan.urlsChecked != null) {
      csvData.push(`Pages checked,${data.pageScan.urlsChecked}`);
    }
    if (data.pageScan.urlsFailed != null) {
      csvData.push(`Pages could not check,${data.pageScan.urlsFailed}`);
    }
    csvData.push(`Disclaimer,${q(data.pageScan.disclaimer)}`);
    if (data.pageScan.pageRows?.length) {
      csvData.push('Page URL,Status,Checks');
      data.pageScan.pageRows.forEach((row) => {
        csvData.push(
          `${q(row.url)},${q(row.status)},${row.scenarioCount != null ? row.scenarioCount : ''}`
        );
      });
    }
  }
  csvData.push('');

  // Group data by URL
  const urlGroups = groupDataByUrl(data);

  // Page-Based Results Section - All URLs grouped
  csvData.push('=== PAGE-BASED AUDIT RESULTS ===');
  urlGroups.forEach((urlGroup, urlIndex) => {
    const exportPages = urlGroup.pages.filter(
      (page) => String(page.status || '').toUpperCase() !== 'INFO'
    );
    if (exportPages.length > 0) {
      csvData.push(`--- URL ${urlIndex + 1}: ${q(urlGroup.url)} ---`);
      csvData.push('Page URL,Scenario ID,Scenario Title,Status,Severity,Details,Impact,Recommendation');
      exportPages.forEach((page) => {
        csvData.push(
          `${q(page.url)},${q(page.scenarioId)},${q(page.scenarioTitle)},${q(getExportStatusLabel(page.status))},${q(page.severity)},${q(page.details)},${q(page.impact)},${q(page.recommendation)}`
        );
      });
      csvData.push('');
    }
  });

  const csvContent = csvData.join('\r\n');
  const BOM = '\uFEFF'; // UTF-8 BOM for Excel compatibility
  return new Blob([BOM, csvContent], { type: 'text/csv;charset=utf-8' });
}

/**
 * Generate XLSX report with multiple sheets
 */
export function generateXLSXReport(data: AuditExportData): Blob {
  const wb = XLSX.utils.book_new();

  // Sheet 1: Summary
  const summaryData = [
    [data.header.title],
    ['Generated:', data.header.generated],
    ['URL:', data.header.url],
    ...(data.header.aepOrgId ? [['AEP Org ID:', data.header.aepOrgId]] : []),
    ...(data.header.alloyVersions ? [['Alloy Version(s):', data.header.alloyVersions]] : []),
    ['Health Score:', `${data.header.healthScore}/100`],
    ['Status:', data.header.status],
    ['Status Description:', data.header.statusDescription],
    [],
    ['=== AUDIT SUMMARY ==='],
    ['Metric', 'Value'],
    ['Total Pages Scanned', data.summary.totalPagesScanned],
    ['Total Issues Found', data.summary.totalIssuesFound],
  ];

  if (data.summary.totalScenarios !== undefined) {
    summaryData.push(['Total Scenarios', data.summary.totalScenarios]);
  }
  if (data.summary.passedScenarios !== undefined) {
    summaryData.push([summaryScenarioCountLabel('PASS'), data.summary.passedScenarios]);
  }
  if (data.summary.failedScenarios !== undefined) {
    summaryData.push([summaryScenarioCountLabel('FAIL'), data.summary.failedScenarios]);
  }
  if (data.summary.warningScenarios !== undefined) {
    summaryData.push([summaryScenarioCountLabel('WARN'), data.summary.warningScenarios]);
  }
  if (data.tagScan) {
    summaryData.push([]);
    summaryData.push(['=== TAG SCAN VERIFICATION ===']);
    summaryData.push(['Metric', 'Value']);
    summaryData.push(['Completeness', data.tagScan.completenessLabel]);
    summaryData.push(['Validation', data.tagScan.validationLabel]);
    summaryData.push(['Exact validation run', data.tagScan.exactValidationRun ? 'Yes' : 'No']);
    if (data.tagScan.exactValidationPass != null) {
      summaryData.push([
        'Exact validation pass',
        data.tagScan.exactValidationPass ? 'Yes' : 'No',
      ]);
    }
    if (data.tagScan.containerFilesChecked != null) {
      summaryData.push(['Container files checked', data.tagScan.containerFilesChecked]);
    }
    if (data.tagScan.containerFilesFetched != null) {
      summaryData.push(['Container files fetched', data.tagScan.containerFilesFetched]);
    }
    if (data.tagScan.containerFilesFailed != null) {
      summaryData.push(['Container files failed', data.tagScan.containerFilesFailed]);
    }
    if (data.tagScan.xdrItemsMapped != null) {
      summaryData.push(['XDR items mapped', data.tagScan.xdrItemsMapped]);
    }
    if (data.tagScan.xdrItemsMissing != null) {
      summaryData.push(['XDR items missing', data.tagScan.xdrItemsMissing]);
    }
    if (data.tagScan.xdrItemsAmbiguous != null) {
      summaryData.push(['XDR items needing review', data.tagScan.xdrItemsAmbiguous]);
    }
    if (data.tagScan.parseStatus) {
      summaryData.push(['Parse status', data.tagScan.parseStatus]);
    }
    summaryData.push(['Disclaimer', data.tagScan.disclaimer]);
  }
  if (data.deepScan) {
    summaryData.push([]);
    summaryData.push(['=== DEEP SCAN COVERAGE ===']);
    summaryData.push(['Metric', 'Value']);
    if (data.deepScan.partialWarning) {
      summaryData.push(['Warning', data.deepScan.partialWarning]);
    }
    summaryData.push(['Completeness', data.deepScan.completenessLabel]);
    summaryData.push(['Validation', data.deepScan.validationLabel]);
    summaryData.push([
      'Exact validation run',
      data.deepScan.exactValidationRun ? 'Yes' : 'No',
    ]);
    if (data.deepScan.exactValidationPass != null) {
      summaryData.push([
        'Exact validation pass',
        data.deepScan.exactValidationPass ? 'Yes' : 'No',
      ]);
    }
    if (data.deepScan.urlsDeclared != null) {
      summaryData.push(['Pages found', data.deepScan.urlsDeclared]);
    }
    if (data.deepScan.urlsChecked != null) {
      summaryData.push(['Pages checked', data.deepScan.urlsChecked]);
    }
    if (data.deepScan.urlsFailed != null) {
      summaryData.push(['Pages could not check', data.deepScan.urlsFailed]);
    }
    if (data.deepScan.interactionsDiscovered != null) {
      summaryData.push(['Interactions found', data.deepScan.interactionsDiscovered]);
    }
    if (data.deepScan.interactionsTerminal != null) {
      summaryData.push(['Interactions checked', data.deepScan.interactionsTerminal]);
    }
    if (data.deepScan.interactionsSkipped != null) {
      summaryData.push(['Not checked for safety', data.deepScan.interactionsSkipped]);
    }
    if (data.deepScan.journeysCompleted != null) {
      summaryData.push(['Journeys completed', data.deepScan.journeysCompleted]);
    }
    if (data.deepScan.inventoryCacheHit != null) {
      summaryData.push([
        'Inventory cache',
        data.deepScan.inventoryCacheHit ? 'hit' : 'miss',
      ]);
    }
    summaryData.push(['Disclaimer', data.deepScan.disclaimer]);
  }
  if (data.pageScan) {
    summaryData.push([]);
    summaryData.push(['=== PAGE SCAN COVERAGE (SELECTED PAGES ONLY) ===']);
    if (data.pageScan.partialWarning) {
      summaryData.push(['Warning', data.pageScan.partialWarning]);
    }
    summaryData.push(['Completeness', data.pageScan.completenessLabel]);
    summaryData.push(['Validation', data.pageScan.validationLabel]);
    if (data.pageScan.urlsDeclared != null) {
      summaryData.push(['Pages selected', data.pageScan.urlsDeclared]);
    }
    if (data.pageScan.urlsChecked != null) {
      summaryData.push(['Pages checked', data.pageScan.urlsChecked]);
    }
    if (data.pageScan.urlsFailed != null) {
      summaryData.push(['Pages could not check', data.pageScan.urlsFailed]);
    }
    summaryData.push(['Disclaimer', data.pageScan.disclaimer]);
    if (data.pageScan.pageRows?.length) {
      summaryData.push(['Page URL', 'Status', 'Checks']);
      data.pageScan.pageRows.forEach((row) => {
        summaryData.push([
          row.url,
          row.status,
          row.scenarioCount != null ? row.scenarioCount : '',
        ]);
      });
    }
  }

  const summarySheet = XLSX.utils.aoa_to_sheet(summaryData);
  XLSX.utils.book_append_sheet(wb, summarySheet, 'Summary');

  // Group data by URL
  const urlGroups = groupDataByUrl(data);

  // Sheet 2: Page-Based Results - All URLs grouped
  const pageData: any[][] = [['Page URL', 'Scenario ID', 'Scenario Title', 'Status', 'Severity', 'Details', 'Impact', 'Recommendation']];
  urlGroups.forEach((urlGroup, urlIndex) => {
    const excelPages = urlGroup.pages.filter(
      (page) => String(page.status || '').toUpperCase() !== 'INFO'
    );
    if (excelPages.length > 0) {
      pageData.push([`URL ${urlIndex + 1}: ${urlGroup.url}`, '', '', '', '', '', '', '']);
      excelPages.forEach((page) => {
        pageData.push([
          page.url,
          page.scenarioId,
          page.scenarioTitle,
          getExportStatusLabel(page.status),
          page.severity,
          page.details,
          page.impact,
          page.recommendation,
        ]);
      });
      pageData.push([]); // Empty row separator
    }
  });
  const pageSheet = XLSX.utils.aoa_to_sheet(pageData);
  XLSX.utils.book_append_sheet(wb, pageSheet, 'Page Results');

  // Generate blob
  const wbout = XLSX.write(wb, { bookType: 'xlsx', type: 'array' });
  return new Blob([wbout], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
}

/**
 * Generate PDF report with multi-page basic table format
 */
export async function generatePDFReport(data: AuditExportData): Promise<Blob> {
  const pdf = new jsPDF();
  const pageHeight = pdf.internal.pageSize.getHeight();
  const margin = 20;
  let yPosition = margin;

  // Helper to add new page if needed
  const checkNewPage = (requiredHeight: number) => {
    if (yPosition + requiredHeight > pageHeight - margin) {
      pdf.addPage();
      yPosition = margin;
      return true;
    }
    return false;
  };

  // Helper to add section header
  const addSectionHeader = (text: string) => {
    checkNewPage(15);
    yPosition += 5;
    pdf.setFontSize(12);
    pdf.setFont('helvetica', 'bold');
    pdf.text(String(text ?? ''), margin, yPosition);
    yPosition += 10;
  };

  // Page 1: Header and Summary
  pdf.setFontSize(18);
  pdf.setFont('helvetica', 'bold');
  pdf.text(data.header.title || 'ANALYTICS AUDIT REPORT', margin, yPosition);
  yPosition += 10;

  pdf.setFontSize(10);
  pdf.setFont('helvetica', 'normal');
  pdf.text(`Generated: ${data.header.generated || ''}`, margin, yPosition);
  yPosition += 7;
  pdf.text(`URL: ${data.header.url || ''}`, margin, yPosition);
  yPosition += 7;
  pdf.text(`Health Score: ${data.header.healthScore}/100`, margin, yPosition);
  yPosition += 7;
  pdf.text(`Status: ${data.header.status || ''}`, margin, yPosition);
  yPosition += 7;
  pdf.text(`Status Description: ${data.header.statusDescription || ''}`, margin, yPosition);
  yPosition += 15;

  // Summary Table
  addSectionHeader('AUDIT SUMMARY');
  const summaryTableData = [
    ['Metric', 'Value'],
    ['Total Pages Scanned', String(data.summary.totalPagesScanned)],
    ['Total Issues Found', String(data.summary.totalIssuesFound)],
  ];

  if (data.summary.totalScenarios !== undefined) {
    summaryTableData.push(['Total Scenarios', String(data.summary.totalScenarios)]);
  }
  if (data.summary.passedScenarios !== undefined) {
    summaryTableData.push([summaryScenarioCountLabel('PASS'), String(data.summary.passedScenarios)]);
  }
  if (data.summary.failedScenarios !== undefined) {
    summaryTableData.push([summaryScenarioCountLabel('FAIL'), String(data.summary.failedScenarios)]);
  }
  if (data.summary.warningScenarios !== undefined) {
    summaryTableData.push([summaryScenarioCountLabel('WARN'), String(data.summary.warningScenarios)]);
  }

  pdf.autoTable({
    startY: yPosition,
    head: [summaryTableData[0]],
    body: summaryTableData.slice(1),
    margin: { left: margin, right: margin },
    styles: { fontSize: 9 },
    headStyles: { fillColor: [54, 96, 146], textColor: 255, fontStyle: 'bold' },
  });
  yPosition = pdf.lastAutoTable?.finalY || yPosition + 10;

  // Helper to add subsection header
  const addSubsectionHeader = (text: string) => {
    checkNewPage(12);
    yPosition += 5;
    pdf.setFontSize(10);
    pdf.setFont('helvetica', 'bold');
    pdf.text(String(text ?? ''), margin, yPosition);
    yPosition += 8;
  };

  // Group data by URL
  const urlGroups = groupDataByUrl(data);

  // Page-Based Results Section - All URLs grouped
  checkNewPage(40);
  addSectionHeader('PAGE-BASED AUDIT RESULTS');
  urlGroups.forEach((urlGroup, urlIndex) => {
    const exportPages = urlGroup.pages.filter(
      (page) => String(page.status || '').toUpperCase() !== 'INFO'
    );
    if (exportPages.length > 0) {
      checkNewPage(20);
      addSubsectionHeader(`URL ${urlIndex + 1}: ${urlGroup.url}`);
      const pageTableData = [
        ['Scenario ID', 'Scenario Title', 'Status', 'Severity', 'Details', 'Impact', 'Recommendation'],
      ];
      exportPages.forEach((page) => {
        const recommendation = page.recommendation || '';
        const impact = page.impact || '';
        const sev = page.severity || '';
        pageTableData.push([
          page.scenarioId,
          page.scenarioTitle.substring(0, 25) + (page.scenarioTitle.length > 25 ? '...' : ''),
          getExportStatusLabel(page.status),
          sev,
          page.details.substring(0, 30) + (page.details.length > 30 ? '...' : ''),
          impact.substring(0, 35) + (impact.length > 35 ? '...' : ''),
          recommendation.substring(0, 40) + (recommendation.length > 40 ? '...' : ''),
        ]);
      });

      pdf.autoTable({
        startY: yPosition,
        head: [pageTableData[0]],
        body: pageTableData.slice(1),
        margin: { left: margin, right: margin },
        styles: { fontSize: 8 },
        headStyles: { fillColor: [54, 96, 146], textColor: 255, fontStyle: 'bold' },
        columnStyles: {
          0: { cellWidth: 26 },
          1: { cellWidth: 28 },
          2: { cellWidth: 16 },
          3: { cellWidth: 14 },
          4: { cellWidth: 30 },
          5: { cellWidth: 30 },
          6: { cellWidth: 32 },
        },
      });
      yPosition = pdf.lastAutoTable?.finalY || yPosition + 10;
    }
  });

  // Generate blob
  const pdfBlob = pdf.output('blob');
  return pdfBlob;
}

/**
 * Download file helper
 */
export function downloadFile(blob: Blob, filename: string): void {
  saveAs(blob, filename);
}

/**
 * Generate filename from URL and format
 */
export function generateFilename(url: string, format: 'csv' | 'xlsx' | 'pdf'): string {
  const timestamp = new Date().toISOString().split('T')[0];
  let host = 'site';
  try {
    if (url) {
      const raw = url.startsWith('http') ? url : `https://${url}`;
      host = new URL(raw).hostname;
    }
  } catch (_) {
    host = 'site';
  }
  const safeHost = host.replace(/[^a-z0-9.-]/gi, '-');
  return `audit-${safeHost}-${timestamp}.${format}`;
}

