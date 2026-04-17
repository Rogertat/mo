/**
 * Audit Report Export Utilities
 * Supports CSV, XLSX, and PDF formats with the same content structure
 */

import * as XLSX from 'xlsx';
import { saveAs } from 'file-saver';
import jsPDF from 'jspdf';
import 'jspdf-autotable';
import type { AnalyticsPresenceAudit, AnalyticsPresenceScenario } from '@/lib/audit-api';

/** Scenario ID to business impact (non-technical). Explains consequences if issue not fixed. */
const SCENARIO_BUSINESS_IMPACT: Record<string, string> = {
  adobe_analytics_beacons: 'Unable to measure page visits; undermines web traffic reporting.',
  adobe_analytics_js: 'No analytics data collection; marketing ROI and campaign performance cannot be measured.',
  adobe_launch: 'Tag updates require code changes; slower campaigns and higher maintenance cost.',
  adobe_dtm: 'Legacy implementation; higher risk of tracking gaps and inconsistent data.',
  button_click_tracking: 'Cannot measure CTAs; conversion funnel and campaign effectiveness are invisible.',
  cta_interaction_2: 'Critical conversion actions not tracked; difficult to optimize conversions.',
  form_tracking_analysis: 'Form engagement and drop-off not measured; poor lead quality insights.',
  form_tracking_1_start: 'Form start events missing; incomplete funnel and attribution.',
  form_tracking_2_complete: 'Form completion not tracked; no reliable conversion metrics.',
  page404_error_tagging: 'Error page visits not captured; broken UX and lost opportunities not visible.',
  pagename_detection: 'Page-level reporting unclear; harder to analyze content and user journeys.',
  rsid_detection: 'Data may route to wrong report suite; reporting and segments could be wrong.',
  scroll_depth_tracking: 'Content engagement unknown; cannot optimize layout or prioritize content.',
  multiple_server_calls: 'Duplicate or excessive tracking; potential data inflation and cost.',
  default_analytics_code: 'Core analytics missing; entire digital measurement unreliable.',
  implementation_type: 'Implementation type unknown; may impact data governance.',
  page_name_reporting: 'Inconsistent page names; unreliable content and section reporting.',
  environment_detection: 'Prod vs non-prod mixing risk; invalid production reporting.',
  error_page_tagging: 'Error pages not tagged; error flows and user pain points invisible.',
  hierarchy_language_props: 'Content hierarchy missing; limited segmentation and path analysis.',
  multiple_report_suites: 'Data split across suites; harder to get single view of performance.',
  performance_metrics: 'Cannot measure analytics performance; page speed and reliability unclear.',
  aep_alloy_launch: 'AEP and Launch integration missing; unified data collection incomplete.',
  aep_interact_ee: 'AEP interact/ee requests missing; behavioral data not sent to AEP.',
  aep_config_id: 'AEP config ID missing; datastream routing incorrect.',
  aep_page_view: 'Page view events not in AEP; journey and attribution incomplete.',
  aep_scroll_depth: 'Scroll engagement not in AEP; content optimization data missing.',
  aep_duplicate_events: 'Duplicate events inflate metrics; reporting accuracy compromised.',
  aep_multiple_datastreams: 'Multiple datastreams may cause data duplication and inconsistency.',
  aep_excessive_firing: 'Excessive events increase cost and noise; data quality degraded.',
  aep_button_click_tracking: 'AEP button clicks not tracked; CTA performance invisible in AEP.',
  aep_form_interaction_tracking: 'Form interactions not in AEP; lead and conversion data incomplete.',
  button_tracking_summary: 'Button tracking summary missing; CTA effectiveness not measurable.',
};

const DEFAULT_IMPACT = 'Incomplete analytics leads to unreliable reporting and weaker business decisions.';
const PASS_IMPACT = 'No business impact; tracking is in place.';
const AEP_CTA_DUPLICATE_WARN_IMPACT =
  'Multiple AEP link-click events fired for one interaction; click counts may inflate. Review Launch/rules so only one sendEvent fires per click.';
const EXPORT_STATUS_LABELS: Record<string, string> = {
  PASS: 'Accurate',
  WARN: 'Mistracked',
  FAIL: 'Dark',
};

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
      // AEP: aep_* scenarios plus 404/error-page tagging from page404_tracking_engine
      // (scenario_id page404_error_tagging — not aep_-prefixed but part of AEP audit runs)
      return id.startsWith('aep_') || id === 'page404_error_tagging';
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
  ): string => {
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

  // Transform pages/scenarios - only for the current audit platform
  const pages = filteredScenarios.map((scenario, index) => ({
    url: getUrl(scenario, index),
    scenarioId: scenario.scenario_id || 'N/A',
    scenarioTitle: scenario.scenario_title || '',
    status: scenario.status || 'UNKNOWN',
    details: scenario.details || '',
    recommendation: scenario.recommendation || '',
    impact: getImpact(
      scenario.scenario_id || '',
      scenario.status || 'UNKNOWN',
      scenario.recommendation || '',
      scenario.details || '',
    ),
    evidenceCount: Array.isArray(scenario.evidence) ? scenario.evidence.length : 0,
  }));

  // Ensure all requested URLs appear in exports, even when audit failed on some URLs.
  const requestedUrlsRaw = ((auditData.technical_details as any)?.requested_urls ?? []) as string[];
  const requestedUrlsNormalized = Array.from(
    new Set(
      requestedUrlsRaw
        .map((u) => normalizeUrl(String(u || '').trim()))
        .filter((u) => !!u && u !== '/')
    )
  );
  const existingPageUrls = new Set(pages.map((p) => normalizeUrl(p.url)));
  requestedUrlsNormalized.forEach((url, idx) => {
    if (!existingPageUrls.has(url)) {
      pages.push({
        url,
        scenarioId: `url_audit_status_${idx + 1}`,
        scenarioTitle: 'URL Audit Status',
        status: 'FAIL',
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
  };
}

/**
 * Normalize URL to match component normalization logic
 */
function normalizeUrl(raw?: string): string {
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
    const url = normalizeUrl(page.url);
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
    const url = normalizeUrl(page.url);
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
    // Try to find URL via scenarioId first (more reliable)
    let url: string | undefined;
    if (issue.scenarioId && issue.scenarioId !== 'N/A') {
      url = scenarioIdToUrl[issue.scenarioId];
    }

    // Fall back to page field if scenarioId mapping doesn't exist
    if (!url) {
      const pageUrl = normalizeUrl(issue.page);
      // Only use this URL if it exists in pagesByUrl (was actually analyzed)
      if (pagesByUrl[pageUrl]) {
        url = pageUrl;
      }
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
    csvData.push(`Passed Scenarios,${data.summary.passedScenarios}`);
  }
  if (data.summary.failedScenarios !== undefined) {
    csvData.push(`Failed Scenarios,${data.summary.failedScenarios}`);
  }
  if (data.summary.warningScenarios !== undefined) {
    csvData.push(`Warning Scenarios,${data.summary.warningScenarios}`);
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
      csvData.push('Page URL,Scenario ID,Scenario Title,Status,Details,Recommendation,Impact');
      exportPages.forEach((page) => {
        csvData.push(
          `${q(page.url)},${q(page.scenarioId)},${q(page.scenarioTitle)},${q(getExportStatusLabel(page.status))},${q(page.details)},${q(page.recommendation)},${q(page.impact)}`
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
    summaryData.push(['Passed Scenarios', data.summary.passedScenarios]);
  }
  if (data.summary.failedScenarios !== undefined) {
    summaryData.push(['Failed Scenarios', data.summary.failedScenarios]);
  }
  if (data.summary.warningScenarios !== undefined) {
    summaryData.push(['Warning Scenarios', data.summary.warningScenarios]);
  }

  const summarySheet = XLSX.utils.aoa_to_sheet(summaryData);
  XLSX.utils.book_append_sheet(wb, summarySheet, 'Summary');

  // Group data by URL
  const urlGroups = groupDataByUrl(data);

  // Sheet 2: Page-Based Results - All URLs grouped
  const pageData: any[][] = [['Page URL', 'Scenario ID', 'Scenario Title', 'Status', 'Details', 'Recommendation', 'Impact']];
  urlGroups.forEach((urlGroup, urlIndex) => {
    const excelPages = urlGroup.pages.filter(
      (page) => String(page.status || '').toUpperCase() !== 'INFO'
    );
    if (excelPages.length > 0) {
      pageData.push([`URL ${urlIndex + 1}: ${urlGroup.url}`, '', '', '', '', '', '']);
      excelPages.forEach((page) => {
        pageData.push([
          page.url,
          page.scenarioId,
          page.scenarioTitle,
          getExportStatusLabel(page.status),
          page.details,
          page.recommendation,
          page.impact,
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
    summaryTableData.push(['Passed Scenarios', String(data.summary.passedScenarios)]);
  }
  if (data.summary.failedScenarios !== undefined) {
    summaryTableData.push(['Failed Scenarios', String(data.summary.failedScenarios)]);
  }
  if (data.summary.warningScenarios !== undefined) {
    summaryTableData.push(['Warning Scenarios', String(data.summary.warningScenarios)]);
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
        ['Scenario ID', 'Scenario Title', 'Status', 'Details', 'Recommendation', 'Impact'],
      ];
      exportPages.forEach((page) => {
        const recommendation = page.recommendation || '';
        const impact = page.impact || '';
        pageTableData.push([
          page.scenarioId,
          page.scenarioTitle.substring(0, 25) + (page.scenarioTitle.length > 25 ? '...' : ''),
          getExportStatusLabel(page.status),
          page.details.substring(0, 30) + (page.details.length > 30 ? '...' : ''),
          recommendation.substring(0, 40) + (recommendation.length > 40 ? '...' : ''),
          impact.substring(0, 35) + (impact.length > 35 ? '...' : ''),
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
          0: { cellWidth: 28 },
          1: { cellWidth: 32 },
          2: { cellWidth: 18 },
          3: { cellWidth: 35 },
          4: { cellWidth: 35 },
          5: { cellWidth: 37 },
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

