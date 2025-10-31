/**
 * Audit Report Export Utilities
 * Supports CSV, XLSX, and PDF formats with the same content structure
 */

import * as XLSX from 'xlsx';
import { saveAs } from 'file-saver';
import jsPDF from 'jspdf';
import 'jspdf-autotable';
import type { AnalyticsPresenceAudit, AnalyticsPresenceScenario } from '@/lib/audit-api';

// Extend jsPDF type to include autoTable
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

  // Get URL from audit data
  const getUrl = (scenario: AnalyticsPresenceScenario, index: number): string => {
    if (getSourceUrlForScenario) {
      return getSourceUrlForScenario(scenario, index);
    }
    return auditData.url || '/';
  };

  // Transform pages/scenarios
  const pages = scenarios.map((scenario, index) => ({
    url: getUrl(scenario, index),
    scenarioId: scenario.scenario_id || 'N/A',
    scenarioTitle: scenario.scenario_title || '',
    status: scenario.status || 'UNKNOWN',
    details: scenario.details || '',
    recommendation: scenario.recommendation || '',
    evidenceCount: Array.isArray(scenario.evidence) ? scenario.evidence.length : 0,
  }));

  // Transform issues
  const issues = categoryIssues.map((issue: any) => ({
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
  scenarios.forEach((scenario) => {
    const scenarioId = scenario.scenario_id || 'N/A';
    const scenarioTitle = scenario.scenario_title || '';
    const status = scenario.status || 'UNKNOWN';
    
    if (Array.isArray(scenario.evidence) && scenario.evidence.length > 0) {
      scenario.evidence.forEach((ev) => {
        const evidenceType = ev.includes('http') ? 'URL' :
                          ev.includes('script') ? 'Script' :
                          ev.includes('AppMeasurement') ? 'Analytics Code' :
                          ev.includes('RSID') ? 'RSID' :
                          ev.includes('form') ? 'Form Element' :
                          'Other';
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
      const priority = rec.includes('CRITICAL') || rec.includes('⚠️') ? 'CRITICAL' :
                      rec.includes('❌') ? 'HIGH' :
                      rec.includes('🟡') ? 'MEDIUM' :
                      rec.includes('🟢') || rec.includes('✅') ? 'LOW' :
                      'NORMAL';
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
      title: 'QUANTIX ANALYTICS AUDIT REPORT',
      generated: new Date().toLocaleString(),
      url: auditData.url || 'N/A',
      healthScore: auditData.health_score ?? 0,
      status: auditData.status_label || auditData.overall_status || 'Unknown',
      statusDescription: auditData.status_description || auditData.recommendations?.[0] || 'N/A',
    },
    summary: {
      totalPagesScanned: totalPagesScanned ?? auditData.evidence_summary?.total_pages_scanned ?? 0,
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

  // Category Scores
  if (data.categories.length > 0) {
    csvData.push('=== CATEGORY SCORES ===');
    csvData.push('Category,Score (%)');
    data.categories.forEach(({ category, score }) => {
      csvData.push(`${q(category)},${score}`);
    });
    csvData.push('');
  }

  // Page-Based Results
  csvData.push('=== PAGE-BASED AUDIT RESULTS ===');
  csvData.push('Page URL,Scenario ID,Scenario Title,Status,Details,Recommendation,Evidence Count');
  data.pages.forEach((page) => {
    csvData.push(
      `${q(page.url)},${q(page.scenarioId)},${q(page.scenarioTitle)},${q(page.status)},${q(page.details)},${q(page.recommendation)},${page.evidenceCount}`
    );
  });
  csvData.push('');

  // Issues-Based Report
  if (data.issues.length > 0) {
    csvData.push('=== ISSUES-BASED REPORT ===');
    csvData.push('Issue Category,Issue Description,Status,Page URL,Evidence,Recommendation,Scenario ID');
    data.issues.forEach((issue) => {
      csvData.push(
        `${q(issue.category)},${q(issue.description)},${q(issue.status)},${q(issue.page)},${q(issue.evidence)},${q(issue.recommendation)},${q(issue.scenarioId)}`
      );
    });
    csvData.push('');
  }

  // Evidence Details
  csvData.push('=== FOUND CODE AND EVIDENCE DETAILS ===');
  csvData.push('Scenario ID,Scenario Title,Status,Evidence Type,Found Code/Evidence');
  data.evidence.forEach((ev) => {
    csvData.push(
      `${q(ev.scenarioId)},${q(ev.scenarioTitle)},${q(ev.status)},${q(ev.type)},${q(ev.code)}`
    );
  });
  csvData.push('');

  // Recommendations
  if (data.recommendations.length > 0) {
    csvData.push('=== RECOMMENDATIONS ===');
    csvData.push('Priority,Recommendation');
    data.recommendations.forEach((rec) => {
      csvData.push(`${q(rec.priority)},${q(rec.text)}`);
    });
    csvData.push('');
  }

  // Technical Details
  if (data.technical.issuesByCategory && Object.keys(data.technical.issuesByCategory).length > 0) {
    csvData.push('=== TECHNICAL DETAILS ===');
    csvData.push('Issues by Category:');
    Object.entries(data.technical.issuesByCategory).forEach(([cat, count]) => {
      csvData.push(`${q(cat)},${count}`);
    });
  }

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

  // Sheet 2: Category Scores
  if (data.categories.length > 0) {
    const categoryData = [['Category', 'Score (%)']];
    data.categories.forEach(({ category, score }) => {
      categoryData.push([category, String(score)]);
    });
    const categorySheet = XLSX.utils.aoa_to_sheet(categoryData);
    XLSX.utils.book_append_sheet(wb, categorySheet, 'Category Scores');
  }

  // Sheet 3: Page-Based Results
  const pageData = [['Page URL', 'Scenario ID', 'Scenario Title', 'Status', 'Details', 'Recommendation', 'Evidence Count']];
  data.pages.forEach((page) => {
    pageData.push([
      page.url,
      page.scenarioId,
      page.scenarioTitle,
      page.status,
      page.details,
      page.recommendation,
      String(page.evidenceCount),
    ]);
  });
  const pageSheet = XLSX.utils.aoa_to_sheet(pageData);
  XLSX.utils.book_append_sheet(wb, pageSheet, 'Page Results');

  // Sheet 4: Issues Report
  if (data.issues.length > 0) {
    const issueData = [['Issue Category', 'Issue Description', 'Status', 'Page URL', 'Evidence', 'Recommendation', 'Scenario ID']];
    data.issues.forEach((issue) => {
      issueData.push([
        issue.category,
        issue.description,
        issue.status,
        issue.page,
        issue.evidence,
        issue.recommendation,
        issue.scenarioId,
      ]);
    });
    const issueSheet = XLSX.utils.aoa_to_sheet(issueData);
    XLSX.utils.book_append_sheet(wb, issueSheet, 'Issues');
  }

  // Sheet 5: Evidence Details
  const evidenceData = [['Scenario ID', 'Scenario Title', 'Status', 'Evidence Type', 'Found Code/Evidence']];
  data.evidence.forEach((ev) => {
    evidenceData.push([ev.scenarioId, ev.scenarioTitle, ev.status, ev.type, ev.code]);
  });
  const evidenceSheet = XLSX.utils.aoa_to_sheet(evidenceData);
  XLSX.utils.book_append_sheet(wb, evidenceSheet, 'Evidence');

  // Sheet 6: Recommendations
  if (data.recommendations.length > 0) {
    const recData = [['Priority', 'Recommendation']];
    data.recommendations.forEach((rec) => {
      recData.push([rec.priority, rec.text]);
    });
    const recSheet = XLSX.utils.aoa_to_sheet(recData);
    XLSX.utils.book_append_sheet(wb, recSheet, 'Recommendations');
  }

  // Sheet 7: Technical Details
  if (data.technical.issuesByCategory && Object.keys(data.technical.issuesByCategory).length > 0) {
    const techData = [['Category', 'Count']];
    Object.entries(data.technical.issuesByCategory).forEach(([cat, count]) => {
      techData.push([cat, String(count)]);
    });
    const techSheet = XLSX.utils.aoa_to_sheet(techData);
    XLSX.utils.book_append_sheet(wb, techSheet, 'Technical Details');
  }

  // Generate blob
  const wbout = XLSX.write(wb, { bookType: 'xlsx', type: 'array' });
  return new Blob([wbout], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
}

/**
 * Generate PDF report with multi-page basic table format
 */
export async function generatePDFReport(data: AuditExportData): Promise<Blob> {
  const pdf = new jsPDF();
  const pageWidth = pdf.internal.pageSize.getWidth();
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
  pdf.text(data.header.title || 'QUANTIX ANALYTICS AUDIT REPORT', margin, yPosition);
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

  // Category Scores
  if (data.categories.length > 0) {
    checkNewPage(40);
    addSectionHeader('CATEGORY SCORES');
    const categoryTableData = [['Category', 'Score (%)']];
    data.categories.forEach(({ category, score }) => {
      categoryTableData.push([category, `${score}`]);
    });

    pdf.autoTable({
      startY: yPosition,
      head: [categoryTableData[0]],
      body: categoryTableData.slice(1),
      margin: { left: margin, right: margin },
      styles: { fontSize: 9 },
      headStyles: { fillColor: [54, 96, 146], textColor: 255, fontStyle: 'bold' },
    });
    yPosition = pdf.lastAutoTable?.finalY || yPosition + 10;
  }

  // Page-Based Results
  checkNewPage(40);
  addSectionHeader('PAGE-BASED AUDIT RESULTS');
  const pageTableData = [
    ['Page URL', 'Scenario ID', 'Scenario Title', 'Status', 'Details', 'Evidence Count'],
  ];
  data.pages.forEach((page) => {
    pageTableData.push([
      page.url.substring(0, 30) + (page.url.length > 30 ? '...' : ''),
      page.scenarioId,
      page.scenarioTitle.substring(0, 25) + (page.scenarioTitle.length > 25 ? '...' : ''),
      page.status,
      page.details.substring(0, 30) + (page.details.length > 30 ? '...' : ''),
      String(page.evidenceCount),
    ]);
  });

  (pdf as any).autoTable({
    startY: yPosition,
    head: [pageTableData[0]],
    body: pageTableData.slice(1),
    margin: { left: margin, right: margin },
    styles: { fontSize: 8 },
    headStyles: { fillColor: [54, 96, 146], textColor: 255, fontStyle: 'bold' },
    columnStyles: {
      0: { cellWidth: 40 },
      1: { cellWidth: 30 },
      2: { cellWidth: 35 },
      3: { cellWidth: 20 },
      4: { cellWidth: 40 },
      5: { cellWidth: 25 },
    },
  });
  yPosition = (pdf as any).lastAutoTable.finalY + 10;

  // Issues Report
  if (data.issues.length > 0) {
    checkNewPage(40);
    addSectionHeader('ISSUES-BASED REPORT');
    const issueTableData = [
      ['Issue Category', 'Issue Description', 'Status', 'Page URL', 'Scenario ID'],
    ];
    data.issues.forEach((issue) => {
      issueTableData.push([
        issue.category,
        issue.description.substring(0, 40) + (issue.description.length > 40 ? '...' : ''),
        issue.status,
        issue.page.substring(0, 30) + (issue.page.length > 30 ? '...' : ''),
        issue.scenarioId,
      ]);
    });

    pdf.autoTable({
      startY: yPosition,
      head: [issueTableData[0]],
      body: issueTableData.slice(1),
      margin: { left: margin, right: margin },
      styles: { fontSize: 8 },
      headStyles: { fillColor: [54, 96, 146], textColor: 255, fontStyle: 'bold' },
    });
    yPosition = pdf.lastAutoTable?.finalY || yPosition + 10;
  }

  // Evidence Details
  checkNewPage(40);
  addSectionHeader('FOUND CODE AND EVIDENCE DETAILS');
  const evidenceTableData = [
    ['Scenario ID', 'Scenario Title', 'Status', 'Evidence Type', 'Found Code/Evidence'],
  ];
  data.evidence.forEach((ev) => {
    evidenceTableData.push([
      ev.scenarioId,
      ev.scenarioTitle.substring(0, 25) + (ev.scenarioTitle.length > 25 ? '...' : ''),
      ev.status,
      ev.type,
      ev.code.substring(0, 40) + (ev.code.length > 40 ? '...' : ''),
    ]);
  });

  (pdf as any).autoTable({
    startY: yPosition,
    head: [evidenceTableData[0]],
    body: evidenceTableData.slice(1),
    margin: { left: margin, right: margin },
    styles: { fontSize: 8 },
    headStyles: { fillColor: [54, 96, 146], textColor: 255, fontStyle: 'bold' },
  });
  yPosition = (pdf as any).lastAutoTable.finalY + 10;

  // Recommendations
  if (data.recommendations.length > 0) {
    checkNewPage(40);
    addSectionHeader('RECOMMENDATIONS');
    const recTableData = [['Priority', 'Recommendation']];
    data.recommendations.forEach((rec) => {
      recTableData.push([rec.priority, rec.text.substring(0, 80) + (rec.text.length > 80 ? '...' : '')]);
    });

    pdf.autoTable({
      startY: yPosition,
      head: [recTableData[0]],
      body: recTableData.slice(1),
      margin: { left: margin, right: margin },
      styles: { fontSize: 9 },
      headStyles: { fillColor: [54, 96, 146], textColor: 255, fontStyle: 'bold' },
    });
    yPosition = pdf.lastAutoTable?.finalY || yPosition + 10;
  }

  // Technical Details
  if (data.technical.issuesByCategory && Object.keys(data.technical.issuesByCategory).length > 0) {
    checkNewPage(40);
    addSectionHeader('TECHNICAL DETAILS');
    const techTableData = [['Category', 'Count']];
    Object.entries(data.technical.issuesByCategory).forEach(([cat, count]) => {
      techTableData.push([cat, String(count)]);
    });

    pdf.autoTable({
      startY: yPosition,
      head: [techTableData[0]],
      body: techTableData.slice(1),
      margin: { left: margin, right: margin },
      styles: { fontSize: 9 },
      headStyles: { fillColor: [54, 96, 146], textColor: 255, fontStyle: 'bold' },
    });
  }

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
  return `quantix-audit-${safeHost}-${timestamp}.${format}`;
}

