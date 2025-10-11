"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  CheckCircle,
  AlertTriangle,
  AlertCircle,
  XCircle,
  ArrowLeft,
  FileDown,
  ScrollText,
  Code2,
  FormInput,
  Calculator,
  LogIn,
  Link2,
  MousePointer,
  Wrench,
  Activity,
  TrendingUp,
  Tag,
  ChevronUp,
  ChevronDown,
} from "lucide-react"
import React, { useState, useEffect } from "react"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Progress } from "@/components/ui/progress"
import { 
  AuditApiService, 
  AnalyticsPresenceAudit, 
  AnalyticsPresenceScenario,
  formatAuditDate,
  getHealthScoreColor,
  getHealthScoreBadge,
  getStatusColor
} from "@/lib/audit-api"
import { auditWebSocket } from "@/services/audit-websocket"

interface AuditResultsProps {
  onBack: () => void
  auditId?: number
  auditSessionId?: string
  projectId?: number
}

// Issue categories mapping (matching your design)
const issueCategories = [
  { name: "Analytics Code", count: 5, icon: Code2, color: "bg-blue-100 text-blue-600" },
  { name: "Form Tracking", count: 3, icon: FormInput, color: "bg-purple-100 text-purple-600" },
  { name: "Calculator Tracking", count: 2, icon: Calculator, color: "bg-green-100 text-green-600" },
  { name: "Login Page", count: 1, icon: LogIn, color: "bg-orange-100 text-orange-600" },
  { name: "Internal Banners/Links", count: 4, icon: Link2, color: "bg-pink-100 text-pink-600" },
  { name: "Page Interaction", count: 6, icon: MousePointer, color: "bg-indigo-100 text-indigo-600" },
  { name: "Technical Recommendation", count: 8, icon: Wrench, color: "bg-yellow-100 text-yellow-600" },
]

// Types for page data
interface PageIssue {
  type: "error" | "warning"
  message: string
}

interface PageDetails {
  tags: string[]
  tagPerformance: Array<{
    name: string
    status: string
    loadTime: string
  }>
  issues: PageIssue[]
  recommendations: string[]
}

interface PageData {
  url: string
  tagsFound: number
  issues: number
  score: number
  status: string
  details: PageDetails
}

// Mock page data (will be replaced with real API data)
const pageData: PageData[] = [
  {
    url: "/",
    tagsFound: 3,
    issues: 0,
    score: 95,
    status: "Excellent",
    details: {
      tags: ["Google Analytics", "Facebook Pixel", "Hotjar"],
      tagPerformance: [
        { name: "Google Analytics", status: "Active", loadTime: "0.8s" },
        { name: "Facebook Pixel", status: "Active", loadTime: "1.2s" },
        { name: "Hotjar", status: "Active", loadTime: "0.9s" },
      ],
      issues: [],
      recommendations: ["Consider lazy loading Hotjar for better performance"],
    },
  },
]

// Mock issues data (will be replaced with real API data)
const issuesData = [
  {
    tag: "Analytics Code",
    issue: "Missing Google Analytics on checkout page",
    severity: "High",
    page: "/checkout",
    status: "Open",
  },
  {
    tag: "Form Tracking",
    issue: "Contact form submission not tracked",
    severity: "High",
    page: "/contact",
    status: "Open",
  },
]

export function AuditResults({ onBack, auditId, auditSessionId, projectId }: AuditResultsProps) {
  const [showLogDialog, setShowLogDialog] = useState(false)
  const [viewMode, setViewMode] = useState<"overall" | "pagewise">("overall")
  const [expandedRows, setExpandedRows] = useState<Set<string>>(new Set())
  const [selectedCategory, setSelectedCategory] = useState<string>("All")
  
  // Real API state
  const [auditData, setAuditData] = useState<AnalyticsPresenceAudit | null>(null)
  const [scenarios, setScenarios] = useState<AnalyticsPresenceScenario[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Fetch audit data on mount
  useEffect(() => {
    if (auditId) {
      fetchAuditData(auditId)
    } else if (auditSessionId) {
      fetchAuditBySessionId(auditSessionId)
    }
  }, [auditId, auditSessionId])

  const fetchAuditData = async (id: number) => {
    try {
      setLoading(true)
      // Fetch audit by ID - need to get it from the list first
      const audits = await AuditApiService.getAudits({ limit: 100 })
      const audit = audits.find((a: AnalyticsPresenceAudit) => a.id === id)
      
      if (audit) {
        setAuditData(audit)
        
        if (audit.id) {
          const scenariosData = await AuditApiService.getAuditScenarios(audit.id)
          setScenarios(scenariosData)
        }
      }
      
      setError(null)
    } catch (err) {
      console.error("Error fetching audit data:", err)
      setError("Failed to load audit results")
    } finally {
      setLoading(false)
    }
  }

  const fetchAuditBySessionId = async (sessionId: string) => {
    try {
      setLoading(true)
      const audit = await AuditApiService.getAuditBySessionId(sessionId)
      if (audit) {
        setAuditData(audit)
        if (audit.id) {
          const scenariosData = await AuditApiService.getAuditScenarios(audit.id)
          setScenarios(scenariosData)
        }
      }
      setError(null)
    } catch (err) {
      console.error("Error fetching audit data:", err)
      setError("Failed to load audit results")
    } finally {
      setLoading(false)
    }
  }

  const handleDownloadReport = () => {
    // Generate comprehensive CSV report with page-based, issues-based, and found code
    const timestamp = new Date().toISOString().split("T")[0];
    const csvData: string[] = [];
    
    // Header Section
    csvData.push("QUANTIX ANALYTICS AUDIT REPORT");
    csvData.push(`Generated: ${new Date().toLocaleString()}`);
    csvData.push(`URL: ${auditData?.url || 'N/A'}`);
    csvData.push(`Health Score: ${auditData?.health_score || 0}/100`);
    csvData.push(`Status: ${auditData?.status_label || 'Unknown'}`);
    csvData.push(`Status Description: ${auditData?.status_description || 'N/A'}`);
    csvData.push("");
    
    // === SUMMARY SECTION ===
    csvData.push("=== AUDIT SUMMARY ===");
    csvData.push("Metric,Value");
    csvData.push(`Total Scenarios,${auditData?.total_scenarios || 0}`);
    csvData.push(`Passed Scenarios,${auditData?.passed_scenarios || 0}`);
    csvData.push(`Failed Scenarios,${auditData?.failed_scenarios || 0}`);
    csvData.push(`Warning Scenarios,${auditData?.warning_scenarios || 0}`);
    csvData.push(`Total Pages Scanned,${auditMetrics.totalPagesScanned}`);
    csvData.push(`Scanning Time,${auditMetrics.scanningTime}`);
    csvData.push(`Total Issues Found,${auditMetrics.totalIssuesFound}`);
    csvData.push(`Tracking IDs (RSID),${auditMetrics.trackingIds}`);
    csvData.push(`Tags Detected,${auditMetrics.tagsDetected}`);
    csvData.push(`Active Tags,${auditMetrics.activeTags}`);
    csvData.push(`Failed Tags,${auditMetrics.failedTags}`);
    csvData.push(`Coverage Rate,${auditMetrics.coverageRate}%`);
    csvData.push(`Data Quality,${auditMetrics.dataQuality}%`);
    csvData.push(`Tag Load Speed,${auditMetrics.tagLoadSpeed}s`);
    csvData.push(`Error Rate,${auditMetrics.errorRate}%`);
    csvData.push("");
    
    // === CATEGORY BREAKDOWN ===
    csvData.push("=== CATEGORY SCORES ===");
    csvData.push("Category,Score (%)");
    const categoryScores = (auditData as any)?.evidence_summary?.category_scores || {};
    Object.entries(categoryScores).forEach(([category, score]) => {
      csvData.push(`${category},${score}`);
    });
    csvData.push("");
    
    // === PAGE-BASED REPORT ===
    csvData.push("=== PAGE-BASED AUDIT RESULTS ===");
    csvData.push("Page URL,Scenario ID,Scenario Title,Status,Details,Recommendation,Evidence Count");
    
    const pageUrl = auditData?.url || '/';
    scenarios.forEach(scenario => {
      const scenarioId = scenario.scenario_id || 'N/A';
      const scenarioTitle = `"${(scenario.scenario_title || '').replace(/"/g, '""')}"`;
      const status = scenario.status || 'UNKNOWN';
      const details = `"${(scenario.details || '').replace(/"/g, '""')}"`;
      const recommendation = `"${(scenario.recommendation || '').replace(/"/g, '""')}"`;
      const evidenceCount = Array.isArray(scenario.evidence) ? scenario.evidence.length : 0;
      
      csvData.push(`${pageUrl},${scenarioId},${scenarioTitle},${status},${details},${recommendation},${evidenceCount}`);
    });
    csvData.push("");
    
    // === ISSUES-BASED REPORT ===
    csvData.push("=== ISSUES-BASED REPORT ===");
    csvData.push("Issue Category,Issue Description,Severity,Status,Page URL,Evidence,Recommendation,Scenario ID");
    
    realIssues.forEach(issue => {
      const category = `"${(issue.tag || 'Other').replace(/"/g, '""')}"`;
      const description = `"${(issue.issue || '').replace(/"/g, '""')}"`;
      const severity = issue.severity || 'Low';
      const status = issue.status || 'Open';
      const page = issue.page || '/';
      const evidence = `"${((issue as any).evidence || []).join('; ').replace(/"/g, '""')}"`;
      const recommendation = `"${((issue as any).recommendation || '').replace(/"/g, '""')}"`;
      const scenarioId = (issue as any).scenarioId || 'N/A';
      
      csvData.push(`${category},${description},${severity},${status},${page},${evidence},${recommendation},${scenarioId}`);
    });
    csvData.push("");
    
    // === FOUND CODE / EVIDENCE DETAILS ===
    csvData.push("=== FOUND CODE AND EVIDENCE DETAILS ===");
    csvData.push("Scenario ID,Scenario Title,Status,Evidence Type,Found Code/Evidence");
    
    scenarios.forEach(scenario => {
      const scenarioId = scenario.scenario_id || 'N/A';
      const scenarioTitle = `"${(scenario.scenario_title || '').replace(/"/g, '""')}"`;
      const status = scenario.status || 'UNKNOWN';
      
      if (Array.isArray(scenario.evidence) && scenario.evidence.length > 0) {
        scenario.evidence.forEach((evidence, idx) => {
          const evidenceType = evidence.includes('http') ? 'URL' : 
                              evidence.includes('script') ? 'Script' :
                              evidence.includes('AppMeasurement') ? 'Analytics Code' :
                              evidence.includes('RSID') ? 'RSID' :
                              evidence.includes('form') ? 'Form Element' :
                              'Other';
          const foundCode = `"${evidence.replace(/"/g, '""')}"`;
          
          csvData.push(`${scenarioId},${scenarioTitle},${status},${evidenceType},${foundCode}`);
        });
      } else {
        csvData.push(`${scenarioId},${scenarioTitle},${status},No Evidence,N/A`);
      }
    });
    csvData.push("");
    
    // === RECOMMENDATIONS ===
    csvData.push("=== RECOMMENDATIONS ===");
    csvData.push("Priority,Recommendation");
    if (auditData?.recommendations && Array.isArray(auditData.recommendations)) {
      auditData.recommendations.forEach((rec, idx) => {
        const priority = rec.includes('CRITICAL') || rec.includes('⚠️') ? 'CRITICAL' :
                        rec.includes('❌') ? 'HIGH' :
                        rec.includes('🟡') ? 'MEDIUM' :
                        rec.includes('🟢') || rec.includes('✅') ? 'LOW' :
                        'NORMAL';
        const recText = `"${rec.replace(/"/g, '""')}"`;
        csvData.push(`${priority},${recText}`);
      });
    }
    csvData.push("");
    
    // === TECHNICAL DETAILS ===
    csvData.push("=== TECHNICAL DETAILS ===");
    const technicalDetails = (auditData as any)?.technical_details || {};
    
    if (technicalDetails.issues_by_category) {
      csvData.push("Issues by Category:");
      Object.entries(technicalDetails.issues_by_category).forEach(([cat, count]) => {
        csvData.push(`${cat},${count}`);
      });
    }
    
    // Create and download CSV
    const csvContent = csvData.join("\n");
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `quantix-audit-report-${timestamp}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }

  // PRD-based scoring function with detailed interpretation
  const getScoreStatus = (score: number) => {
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

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case "Critical":
        return "bg-red-100 text-red-700 border-red-200"
      case "High":
        return "bg-orange-100 text-orange-700 border-orange-200"
      case "Medium":
        return "bg-yellow-100 text-yellow-700 border-yellow-200"
      case "Low":
        return "bg-blue-100 text-blue-700 border-blue-200"
      default:
        return "bg-gray-100 text-gray-700 border-gray-200"
    }
  }

  const toggleRow = (url: string) => {
    const newExpanded = new Set(expandedRows)
    if (newExpanded.has(url)) {
      newExpanded.delete(url)
    } else {
      newExpanded.add(url)
    }
    setExpandedRows(newExpanded)
  }

  const overallScore = auditData?.health_score || 87
  const scoreStatus = getScoreStatus(overallScore)

  const getArcPath = (startAngle: number, endAngle: number) => {
    const startRad = (startAngle * Math.PI) / 180
    const endRad = (endAngle * Math.PI) / 180
    const radius = 100
    const centerX = 140
    const centerY = 140

    const startX = centerX + radius * Math.cos(startRad - Math.PI)
    const startY = centerY + radius * Math.sin(startRad - Math.PI)
    const endX = centerX + radius * Math.cos(endRad - Math.PI)
    const endY = centerY + radius * Math.sin(endRad - Math.PI)

    const largeArc = endAngle - startAngle > 180 ? 1 : 0

    return `M ${startX} ${startY} A ${radius} ${radius} 0 ${largeArc} 1 ${endX} ${endY}`
  }

  const scoreAngle = (overallScore / 100) * 180

  // Comprehensive category mapping function
  const mapScenarioToCategory = (scenarioTitle: string, scenarioId: string): string => {
    const title = scenarioTitle.toLowerCase();
    const id = (scenarioId || '').toLowerCase();
    
    // Analytics Code category
    if (title.includes('analytics code') || title.includes('appmeasurement') || 
        title.includes('launch') || title.includes('dtm') || title.includes('tag manager') ||
        title.includes('report suite') || title.includes('rsid') || title.includes('server call') ||
        title.includes('page name') || title.includes('pagename') || title.includes('duplicate analytics') ||
        id.includes('analytics') || id.includes('appmeasurement') || id.includes('launch') ||
        id.includes('rsid') || id.includes('server_call') || id.includes('page_name')) {
      return 'Analytics Code';
    }
    
    // Form Tracking category
    if (title.includes('form') || id.includes('form')) {
      return 'Form Tracking';
    }
    
    // Calculator Tracking category
    if (title.includes('calculator') || id.includes('calculator')) {
      return 'Calculator Tracking';
    }
    
    // Page Interaction category
    if (title.includes('scroll') || title.includes('click') || title.includes('button') ||
        title.includes('interaction') || title.includes('link') || title.includes('mouse') ||
        id.includes('scroll') || id.includes('click') || id.includes('button') || id.includes('link')) {
      return 'Page Interaction';
    }
    
    // Technical Recommendation category
    if (title.includes('404') || title.includes('error page') || title.includes('technical') ||
        title.includes('implementation') || title.includes('spa') || title.includes('server-side') ||
        id.includes('error') || id.includes('404') || id.includes('technical')) {
      return 'Technical Recommendation';
    }
    
    // Login Page category
    if (title.includes('login') || id.includes('login')) {
      return 'Login Page';
    }
    
    // Internal Banners/Links category
    if (title.includes('banner') || title.includes('exit link') || title.includes('internal link') ||
        id.includes('banner') || id.includes('exit_link')) {
      return 'Internal Banners/Links';
    }
    
    // Default to Other
    return 'Other';
  };

  // Extract real issues from audit data
  const realIssues = React.useMemo(() => {
    if (!auditData) {
      console.log('📊 [Audit Results] No audit data available, using mock data');
      return issuesData; // Fallback to mock data
    }
    
    console.log('📊 [Audit Results] Processing audit data:', {
      hasAllIssues: !!(auditData as any).all_issues,
      allIssuesCount: ((auditData as any).all_issues || []).length,
      hasScenarios: !!scenarios,
      scenariosCount: scenarios?.length || 0,
      auditDataKeys: Object.keys(auditData)
    });
    
    const issues: Array<{
      tag: string;
      issue: string;
      severity: string;
      page: string;
      status: string;
      evidence?: string[];
      recommendation?: string;
      scenarioId?: string;
    }> = [];
    
    // Extract issues from all_issues array (from comprehensive validator)
    const allIssues = (auditData as any).all_issues || [];
    if (allIssues && allIssues.length > 0) {
      console.log('📊 [Audit Results] Processing all_issues:', allIssues);
      allIssues.forEach((issueData: any) => {
        const category = issueData.category || 'Other';
        const issue = issueData.issue || issueData.type || 'No description';
        console.log('📊 [Audit Results] Adding issue from all_issues:', { category, issue, severity: issueData.severity });
        
        issues.push({
          tag: category,
          issue: issue,
          severity: issueData.severity === 'FAIL' ? 'High' : issueData.severity === 'WARN' ? 'Medium' : 'Low',
          page: auditData.url || '/',
          status: 'Open',
          evidence: issueData.evidence || [],
          recommendation: issueData.recommendation || '',
          scenarioId: issueData.type || ''
        });
      });
    }
    
    // ALWAYS extract from scenarios (not just as fallback)
    if (scenarios && scenarios.length > 0) {
      console.log('📊 [Audit Results] Processing scenarios:', scenarios);
      scenarios.forEach((scenario) => {
        if (scenario.status !== 'PASS') {
          const category = mapScenarioToCategory(
            scenario.scenario_title || '', 
            scenario.scenario_id || ''
          );
          
          const issue = scenario.details || scenario.scenario_title || 'Issue detected';
          console.log('📊 [Audit Results] Adding issue from scenario:', { 
            category, 
            issue, 
            severity: scenario.status,
            scenarioTitle: scenario.scenario_title,
            scenarioId: scenario.scenario_id
          });
          
          issues.push({
            tag: category,
            issue: issue,
            severity: scenario.status === 'FAIL' ? 'High' : scenario.status === 'WARN' ? 'Medium' : 'Low',
            page: auditData.url || '/',
            status: 'Open',
            evidence: Array.isArray(scenario.evidence) ? scenario.evidence : [],
            recommendation: scenario.recommendation || '',
            scenarioId: scenario.scenario_id || ''
          });
        }
      });
    }
    
    // Remove duplicates based on issue text and category
    const uniqueIssues = issues.filter((issue, index, self) => 
      index === self.findIndex((t) => (
        t.issue === issue.issue && t.tag === issue.tag
      ))
    );
    
    console.log('📊 [Audit Results] Final unique issues:', uniqueIssues);
    console.log('📊 [Audit Results] Issues by category:', uniqueIssues.reduce((acc: any, issue) => {
      acc[issue.tag] = (acc[issue.tag] || 0) + 1;
      return acc;
    }, {}));
    
    // Return unique issues or mock data if none found
    return uniqueIssues.length > 0 ? uniqueIssues : issuesData;
  }, [auditData, scenarios]);

  // Update issue categories dynamically based on real issues
  const dynamicIssueCategories = React.useMemo(() => {
    const categoryCounts: Record<string, number> = {};
    
    realIssues.forEach(issue => {
      categoryCounts[issue.tag] = (categoryCounts[issue.tag] || 0) + 1;
    });
    
    return issueCategories.map(cat => ({
      ...cat,
      count: categoryCounts[cat.name] || 0
    }));
  }, [realIssues]);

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
    allIssues.forEach((issue: any) => {
      if (Array.isArray(issue.evidence)) {
        issue.evidence.forEach((evidence: string) => {
          const rsidMatch = evidence.match(/rsid[:\s]+([a-zA-Z0-9-_,]+)/i);
          if (rsidMatch) {
            const rsidList = rsidMatch[1].split(',');
            rsidList.forEach(rsid => rsids.add(rsid.trim()));
          }
        });
      }
    });
    
    return Array.from(rsids);
  }, [auditData, scenarios]);

  // Calculate actual metrics from audit data
  const auditMetrics = React.useMemo(() => {
    const evidenceSummary = (auditData as any)?.evidence_summary || {};
    const technicalDetails = (auditData as any)?.technical_details || {};
    
    return {
      totalPagesScanned: evidenceSummary.total_pages_scanned || auditData?.total_scenarios || 0,
      scanningTime: evidenceSummary.scanning_time || 'N/A',
      totalIssuesFound: realIssues.length || auditData?.failed_scenarios || 0,
      tagsDetected: evidenceSummary.tags_detected || technicalDetails.tags_detected || trackingIds.length,
      activeTags: evidenceSummary.active_tags || auditData?.passed_scenarios || 0,
      failedTags: evidenceSummary.failed_tags || auditData?.failed_scenarios || 0,
      coverageRate: evidenceSummary.coverage_rate || auditData?.health_score || 0,
      dataQuality: evidenceSummary.data_quality || auditData?.health_score || 0,
      tagLoadSpeed: evidenceSummary.tag_load_speed || 2.0,
      errorRate: evidenceSummary.error_rate || 0,
      trackingIds: trackingIds.length > 0 ? trackingIds.join(', ') : 'N/A'
    };
  }, [auditData, realIssues, trackingIds]);

  const filteredIssues =
    selectedCategory === "All" ? realIssues : realIssues.filter((issue) => issue.tag === selectedCategory)

  if (loading) {
    return (
      <div className="p-8">
        <div className="flex items-center justify-center py-12">
          <div className="text-center">
            <div className="mx-auto h-12 w-12 animate-spin rounded-full border-4 border-green-600 border-t-transparent"></div>
            <p className="mt-4 text-gray-600">Loading audit results...</p>
          </div>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="p-8">
        <div className="flex items-center justify-center py-12">
          <div className="text-center">
            <XCircle className="mx-auto h-12 w-12 text-red-600" />
            <p className="mt-4 text-gray-900 font-semibold">Error Loading Results</p>
            <p className="mt-2 text-gray-600">{error}</p>
            <Button onClick={onBack} className="mt-4">Back to Dashboard</Button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8">
        <Button variant="ghost" onClick={onBack} className="mb-4">
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Dashboard
        </Button>
        <div className="flex items-center justify-between">
          <div>
            <h1 className="mb-2 text-3xl font-bold text-gray-900">Audit Results</h1>
            <p className="text-gray-600">Complete analysis of your website's analytics implementation</p>
          </div>
          <div className="flex gap-3">
            <Button variant="outline" onClick={() => setShowLogDialog(true)}>
              <ScrollText className="mr-2 h-4 w-4" />
              View Log
            </Button>
            <Button onClick={handleDownloadReport} className="bg-green-600 hover:bg-green-700">
              <FileDown className="mr-2 h-4 w-4" />
              Download Report
            </Button>
          </div>
        </div>
      </div>

      <div className="grid gap-8 lg:grid-cols-[350px_1fr]">
        {/* Left Column - Summary Metrics */}
        <div className="space-y-6">
          {/* Overall Health Score Card */}
          <Card>
            <CardContent className="p-6">
              <div className="flex flex-col items-center">
                <h2 className="mb-6 text-xl font-bold text-gray-900">Overall Health Score</h2>

                <div className="relative mb-6">
                  <svg width="280" height="160" viewBox="0 0 280 160" className="overflow-visible">
                    {/* Background arc */}
                    <path d={getArcPath(0, 180)} fill="none" stroke="#e5e7eb" strokeWidth="24" strokeLinecap="round" />

                    {/* Active score arc with PRD-based color coding */}
                    <path
                      d={getArcPath(0, scoreAngle)}
                      fill="none"
                      stroke={
                        overallScore >= 90 ? "#22c55e" :  // Excellent - Green
                        overallScore >= 75 ? "#84cc16" :  // Good - Light Green
                        overallScore >= 60 ? "#eab308" :  // Fair - Yellow
                        overallScore >= 40 ? "#f97316" :  // Poor - Orange
                        "#ef4444"                         // Critical - Red
                      }
                      strokeWidth="24"
                      strokeLinecap="round"
                    />

                    {/* Score text */}
                    <text x="140" y="120" textAnchor="middle" className="text-5xl font-bold" fill="#1f2937">
                      {overallScore}
                    </text>
                    <text x="140" y="145" textAnchor="middle" className="text-sm" fill="#6b7280">
                      out of 100
                    </text>
                  </svg>
                </div>

                <Badge className={`mb-3 ${scoreStatus.bgColor} ${scoreStatus.textColor}`}>{scoreStatus.label}</Badge>
                
                {/* PRD-based status description */}
                {scoreStatus.description && (
                  <p className="mb-6 text-center text-sm text-gray-600 px-4">
                    {scoreStatus.description}
                  </p>
                )}

                <div className="flex items-center gap-2 rounded-lg border border-gray-200 bg-gray-50 p-1">
                  <button
                    onClick={() => setViewMode("overall")}
                    className={`rounded-md px-6 py-2 text-sm font-medium transition-colors ${
                      viewMode === "overall" ? "bg-white text-gray-900 shadow-sm" : "text-gray-600 hover:text-gray-900"
                    }`}
                  >
                    Overall
                  </button>
                  <button
                    onClick={() => setViewMode("pagewise")}
                    className={`rounded-md px-6 py-2 text-sm font-medium transition-colors ${
                      viewMode === "pagewise" ? "bg-white text-gray-900 shadow-sm" : "text-gray-600 hover:text-gray-900"
                    }`}
                  >
                    Pagewise
                  </button>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Audit Summary</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Total Pages Scanned</span>
                <span className="text-lg font-bold text-gray-900">{auditMetrics.totalPagesScanned}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Scanning Time</span>
                <span className="text-lg font-bold text-gray-900">{auditMetrics.scanningTime}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Total Issues Found</span>
                <span className="text-lg font-bold text-red-600">{auditMetrics.totalIssuesFound}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Tags Detected</span>
                <span className="text-lg font-bold text-gray-900">{auditMetrics.tagsDetected}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Active Tags</span>
                <span className="text-lg font-bold text-green-600">{auditMetrics.activeTags}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Failed Tags</span>
                <span className="text-lg font-bold text-red-600">{auditMetrics.failedTags}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Coverage Rate</span>
                <span className="text-lg font-bold text-green-600">{auditMetrics.coverageRate}%</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Tracking ID (RSID)</span>
                <span className="text-sm font-mono text-gray-900" title={auditMetrics.trackingIds}>
                  {auditMetrics.trackingIds.length > 30 ? `${auditMetrics.trackingIds.substring(0, 30)}...` : auditMetrics.trackingIds}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">Last Audit</span>
                <span className="text-sm font-medium text-gray-900">{formatAuditDate(auditData?.created_date || new Date().toISOString())}</span>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-lg">Performance Metrics</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm text-gray-600">Data Quality</span>
                  <span className={`text-sm font-semibold ${
                    auditMetrics.dataQuality >= 80 ? 'text-green-600' : 
                    auditMetrics.dataQuality >= 40 ? 'text-yellow-600' : 'text-red-600'
                  }`}>{Math.round(auditMetrics.dataQuality)}%</span>
                </div>
                <Progress value={auditMetrics.dataQuality} className="h-2" />
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm text-gray-600">Tag Load Speed</span>
                  <span className={`text-sm font-semibold ${
                    auditMetrics.tagLoadSpeed <= 2 ? 'text-green-600' : 
                    auditMetrics.tagLoadSpeed <= 4 ? 'text-yellow-600' : 'text-red-600'
                  }`}>{auditMetrics.tagLoadSpeed.toFixed(1)}s</span>
                </div>
                <Progress value={Math.min(100, (5 - auditMetrics.tagLoadSpeed) * 20)} className="h-2" />
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm text-gray-600">Error Rate</span>
                  <span className={`text-sm font-semibold ${
                    auditMetrics.errorRate <= 5 ? 'text-green-600' : 
                    auditMetrics.errorRate <= 15 ? 'text-yellow-600' : 'text-red-600'
                  }`}>{Math.round(auditMetrics.errorRate)}%</span>
                </div>
                <Progress value={auditMetrics.errorRate} className="h-2" />
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Right Column - Main Content */}
        <div className="space-y-8">
          {/* Issues by Category */}
          <div>
            <h2 className="mb-4 text-xl font-bold text-gray-900">Issues by Category</h2>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {dynamicIssueCategories.map((category) => {
                const Icon = category.icon
                return (
                  <Card key={category.name} className="cursor-pointer transition-shadow hover:shadow-md">
                    <CardContent className="p-6">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <div className={`flex h-10 w-10 items-center justify-center rounded-lg ${category.color}`}>
                            <Icon className="h-5 w-5" />
                          </div>
                          <div>
                            <p className="text-sm text-gray-600">{category.name}</p>
                            <p className="text-2xl font-bold text-gray-900">{category.count}</p>
                          </div>
                        </div>
                      </div>
                    </CardContent>
                  </Card>
                )
              })}
            </div>
          </div>

          {/* Detailed Issues List */}
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle>Detailed Issues List</CardTitle>
                <div className="flex items-center gap-2">
                  <span className="text-sm text-gray-600">Filter by:</span>
                  <select
                    value={selectedCategory}
                    onChange={(e) => setSelectedCategory(e.target.value)}
                    className="rounded-md border border-gray-300 px-3 py-1.5 text-sm focus:border-green-500 focus:outline-none focus:ring-1 focus:ring-green-500"
                  >
                    <option value="All">All Categories ({realIssues.length})</option>
                    {dynamicIssueCategories
                      .filter(cat => cat.count > 0)
                      .map((cat) => (
                        <option key={cat.name} value={cat.name}>
                          {cat.name} ({cat.count})
                        </option>
                      ))}
                  </select>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-gray-200">
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Tag</th>
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Issue</th>
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Severity</th>
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Page</th>
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {filteredIssues.map((issue, idx) => (
                      <tr key={idx} className="hover:bg-gray-50">
                        <td className="py-3">
                          <Badge variant="outline" className="font-normal">
                            {issue.tag}
                          </Badge>
                        </td>
                        <td className="py-3 text-sm text-gray-900">{issue.issue}</td>
                        <td className="py-3">
                          <Badge className={getSeverityColor(issue.severity)}>{issue.severity}</Badge>
                        </td>
                        <td className="py-3 font-mono text-sm text-gray-600">{issue.page}</td>
                        <td className="py-3">
                          <Badge
                            className={
                              issue.status === "Open"
                                ? "bg-yellow-100 text-yellow-700 border-yellow-200"
                                : "bg-green-100 text-green-700 border-green-200"
                            }
                          >
                            {issue.status}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {filteredIssues.length === 0 && (
                  <div className="py-8 text-center text-gray-500">No issues found for the selected category.</div>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Conditional Content Based on View Mode */}
          {viewMode === "overall" ? (
            // Two Column Layout - Overall View
            <div className="grid gap-8 lg:grid-cols-2">
              {/* Left Column */}
              <div className="space-y-6">
                {/* Log Data Analysis */}
                <Card>
                  <CardHeader>
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-100">
                        <Activity className="h-5 w-5 text-blue-600" />
                      </div>
                      <CardTitle>Log Data Analysis</CardTitle>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Total Events Tracked</span>
                      <span className="font-semibold text-gray-900">24,567</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Data Quality Score</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">92%</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Missing Parameters</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">3</span>
                        <AlertTriangle className="h-4 w-4 text-yellow-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Error Rate</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">0.8%</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
                    </div>
                  </CardContent>
                </Card>

                {/* Analytics Configuration */}
                <Card>
                  <CardHeader>
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-purple-100">
                        <TrendingUp className="h-5 w-5 text-purple-600" />
                      </div>
                      <CardTitle>Analytics Configuration</CardTitle>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Analytics Tool</span>
                      <Badge variant="outline">Adobe Analytics</Badge>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Tracking ID (RSID)</span>
                      <span className="font-mono text-sm text-gray-900" title={auditMetrics.trackingIds}>
                        {auditMetrics.trackingIds !== 'N/A' ? auditMetrics.trackingIds : 'Not Detected'}
                      </span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Tag Manager</span>
                      <div className="flex items-center gap-2">
                        <span className="text-sm text-gray-900">
                          {auditMetrics.tagsDetected > 0 ? 'Detected' : 'Not Found'}
                        </span>
                        {auditMetrics.tagsDetected > 0 ? (
                          <CheckCircle className="h-4 w-4 text-green-600" />
                        ) : (
                          <XCircle className="h-4 w-4 text-red-600" />
                        )}
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Data Layer</span>
                      <div className="flex items-center gap-2">
                        <span className="text-sm text-gray-900">
                          {auditMetrics.dataQuality >= 70 ? 'Configured' : 'Issues Found'}
                        </span>
                        {auditMetrics.dataQuality >= 70 ? (
                          <CheckCircle className="h-4 w-4 text-green-600" />
                        ) : (
                          <AlertCircle className="h-4 w-4 text-yellow-600" />
                        )}
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Custom Events</span>
                      <span className="font-semibold text-gray-900">12 Active</span>
                    </div>
                  </CardContent>
                </Card>

                {/* Issues Found */}
                <Card>
                  <CardHeader>
                    <CardTitle>Issues Found</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="flex gap-3 rounded-lg border border-yellow-200 bg-yellow-50 p-3">
                      <AlertTriangle className="h-5 w-5 flex-shrink-0 text-yellow-600" />
                      <div>
                        <div className="font-medium text-yellow-900">Missing UTM Parameters</div>
                        <div className="text-sm text-yellow-700">3 pages missing campaign tracking</div>
                      </div>
                    </div>
                    <div className="flex gap-3 rounded-lg border border-yellow-200 bg-yellow-50 p-3">
                      <AlertTriangle className="h-5 w-5 flex-shrink-0 text-yellow-600" />
                      <div>
                        <div className="font-medium text-yellow-900">Slow Tag Load Time</div>
                        <div className="text-sm text-yellow-700">Average load time: 2.3s (recommended: &lt;1s)</div>
                      </div>
                    </div>
                    <div className="flex gap-3 rounded-lg border border-red-200 bg-red-50 p-3">
                      <XCircle className="h-5 w-5 flex-shrink-0 text-red-600" />
                      <div>
                        <div className="font-medium text-red-900">Duplicate Tags Detected</div>
                        <div className="text-sm text-red-700">2 tags firing multiple times on checkout page</div>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </div>

              {/* Right Column */}
              <div className="space-y-6">
                {/* Tag Integration Status */}
                <Card>
                  <CardHeader>
                    <div className="flex items-center gap-3">
                      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-green-100">
                        <Tag className="h-5 w-5 text-green-600" />
                      </div>
                      <CardTitle>Tag Integration Status</CardTitle>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Total Tags</span>
                      <span className="font-semibold text-gray-900">18</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Active Tags</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">16</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Failed Tags</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">2</span>
                        <XCircle className="h-4 w-4 text-red-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Tag Manager</span>
                      <Badge variant="outline">Google Tag Manager</Badge>
                    </div>
                  </CardContent>
                </Card>

                {/* Tag Performance */}
                <Card>
                  <CardHeader>
                    <CardTitle>Tag Performance</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div>
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-sm text-gray-600">Google Analytics</span>
                        <span className="text-sm font-medium text-green-600">Excellent</span>
                      </div>
                      <Progress value={95} className="h-2" />
                    </div>
                    <div>
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-sm text-gray-600">Facebook Pixel</span>
                        <span className="text-sm font-medium text-green-600">Good</span>
                      </div>
                      <Progress value={88} className="h-2" />
                    </div>
                    <div>
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-sm text-gray-600">LinkedIn Insight</span>
                        <span className="text-sm font-medium text-yellow-600">Fair</span>
                      </div>
                      <Progress value={72} className="h-2" />
                    </div>
                    <div>
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-sm text-gray-600">Hotjar</span>
                        <span className="text-sm font-medium text-red-600">Poor</span>
                      </div>
                      <Progress value={45} className="h-2" />
                    </div>
                  </CardContent>
                </Card>

                {/* Recommendations */}
                <Card>
                  <CardHeader>
                    <CardTitle>Recommendations</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <div className="flex gap-3 rounded-lg border border-blue-200 bg-blue-50 p-3">
                      <CheckCircle className="h-5 w-5 flex-shrink-0 text-blue-600" />
                      <div>
                        <div className="font-medium text-blue-900">Optimize Tag Loading</div>
                        <div className="text-sm text-blue-700">Use async loading for non-critical tags</div>
                      </div>
                    </div>
                    <div className="flex gap-3 rounded-lg border border-blue-200 bg-blue-50 p-3">
                      <CheckCircle className="h-5 w-5 flex-shrink-0 text-blue-600" />
                      <div>
                        <div className="font-medium text-blue-900">Add UTM Parameters</div>
                        <div className="text-sm text-blue-700">Implement campaign tracking on all landing pages</div>
                      </div>
                    </div>
                    <div className="flex gap-3 rounded-lg border border-blue-200 bg-blue-50 p-3">
                      <CheckCircle className="h-5 w-5 flex-shrink-0 text-blue-600" />
                      <div>
                        <div className="font-medium text-blue-900">Remove Duplicate Tags</div>
                        <div className="text-sm text-blue-700">Consolidate duplicate tracking on checkout flow</div>
                      </div>
                    </div>
                  </CardContent>
                </Card>

                {/* Page Coverage */}
                <Card>
                  <CardHeader>
                    <CardTitle>Page Coverage</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Total Pages Scanned</span>
                      <span className="font-semibold text-gray-900">47</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Pages with Tags</span>
                      <span className="font-semibold text-gray-900">44</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Coverage Rate</span>
                      <span className="font-semibold text-green-600">93.6%</span>
                    </div>
                    <Progress value={93.6} className="mt-2" />
                  </CardContent>
                </Card>
              </div>
            </div>
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Page-by-Page Analysis</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="w-full">
                    <thead>
                      <tr className="border-b border-gray-200">
                        <th className="w-8 pb-3"></th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Page URL</th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Tags Found</th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Issues</th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Score</th>
                        <th className="pb-3 text-left text-sm font-medium text-gray-600">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100">
                      {pageData.map((page) => {
                        const isExpanded = expandedRows.has(page.url)
                        const status = getScoreStatus(page.score)
                        return (
                          <>
                            <tr key={page.url} className="hover:bg-gray-50">
                              <td className="py-3">
                                <button
                                  onClick={() => toggleRow(page.url)}
                                  className="rounded p-1 hover:bg-gray-200"
                                  aria-label={isExpanded ? "Collapse details" : "Expand details"}
                                >
                                  {isExpanded ? (
                                    <ChevronUp className="h-4 w-4 text-gray-600" />
                                  ) : (
                                    <ChevronDown className="h-4 w-4 text-gray-600" />
                                  )}
                                </button>
                              </td>
                              <td className="py-3 text-sm font-medium text-gray-900">{page.url}</td>
                              <td className="py-3 text-sm text-gray-900">{page.tagsFound}</td>
                              <td className="py-3 text-sm text-gray-900">{page.issues}</td>
                              <td
                                className="py-3 text-sm font-semibold"
                                style={{ color: status.color.replace("text-", "") }}
                              >
                                {page.score}
                              </td>
                              <td className="py-3">
                                <Badge className={`${status.bgColor} ${status.textColor}`}>{page.status}</Badge>
                              </td>
                            </tr>
                            {isExpanded && (
                              <tr>
                                <td colSpan={6} className="bg-gray-50 p-6">
                                  <div className="grid gap-6 lg:grid-cols-2">
                                    {/* Tags Detected */}
                                    <div>
                                      <h4 className="mb-3 font-semibold text-gray-900">Tags Detected</h4>
                                      <div className="space-y-2">
                                        {page.details.tagPerformance.map((tag, idx) => (
                                          <div
                                            key={idx}
                                            className="flex items-center justify-between rounded-lg border border-gray-200 bg-white p-3"
                                          >
                                            <div className="flex items-center gap-2">
                                              <Tag className="h-4 w-4 text-gray-500" />
                                              <span className="text-sm font-medium text-gray-900">{tag.name}</span>
                                            </div>
                                            <div className="flex items-center gap-3">
                                              <span className="text-xs text-gray-500">{tag.loadTime}</span>
                                              <Badge
                                                variant="outline"
                                                className={
                                                  tag.status === "Active"
                                                    ? "border-green-200 bg-green-50 text-green-700"
                                                    : "border-red-200 bg-red-50 text-red-700"
                                                }
                                              >
                                                {tag.status}
                                              </Badge>
                                            </div>
                                          </div>
                                        ))}
                                      </div>
                                    </div>

                                    {/* Issues & Recommendations */}
                                    <div className="space-y-4">
                                      {/* Issues */}
                                      {page.details.issues.length > 0 && (
                                        <div>
                                          <h4 className="mb-3 font-semibold text-gray-900">Issues</h4>
                                          <div className="space-y-2">
                                            {page.details.issues.map((issue, idx) => (
                                              <div
                                                key={idx}
                                                className={`flex gap-2 rounded-lg border p-3 ${
                                                  issue.type === "error"
                                                    ? "border-red-200 bg-red-50"
                                                    : "border-yellow-200 bg-yellow-50"
                                                }`}
                                              >
                                                {issue.type === "error" ? (
                                                  <XCircle className="h-4 w-4 flex-shrink-0 text-red-600" />
                                                ) : (
                                                  <AlertTriangle className="h-4 w-4 flex-shrink-0 text-yellow-600" />
                                                )}
                                                <span
                                                  className={`text-sm ${
                                                    issue.type === "error" ? "text-red-700" : "text-yellow-700"
                                                  }`}
                                                >
                                                  {issue.message}
                                                </span>
                                              </div>
                                            ))}
                                          </div>
                                        </div>
                                      )}

                                      {/* Recommendations */}
                                      <div>
                                        <h4 className="mb-3 font-semibold text-gray-900">Recommendations</h4>
                                        <div className="space-y-2">
                                          {page.details.recommendations.map((rec, idx) => (
                                            <div
                                              key={idx}
                                              className="flex gap-2 rounded-lg border border-blue-200 bg-blue-50 p-3"
                                            >
                                              <CheckCircle className="h-4 w-4 flex-shrink-0 text-blue-600" />
                                              <span className="text-sm text-blue-700">{rec}</span>
                                            </div>
                                          ))}
                                        </div>
                                      </div>
                                    </div>
                                  </div>
                                </td>
                              </tr>
                            )}
                          </>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      <Dialog open={showLogDialog} onOpenChange={setShowLogDialog}>
        <DialogContent className="max-h-[80vh] max-w-3xl overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Audit Log</DialogTitle>
          </DialogHeader>
          <div className="space-y-2 font-mono text-sm">
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:23]</span> <span className="text-blue-600">INFO</span> Starting
              website audit...
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:24]</span> <span className="text-blue-600">INFO</span> Scanning
              homepage (1/47)
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:25]</span> <span className="text-green-600">SUCCESS</span> Found 3
              tags on homepage
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:26]</span> <span className="text-blue-600">INFO</span> Scanning
              /products (2/47)
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:27]</span> <span className="text-green-600">SUCCESS</span> Found 4
              tags on /products
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:28]</span> <span className="text-blue-600">INFO</span> Scanning
              /checkout (3/47)
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:29]</span> <span className="text-yellow-600">WARNING</span>{" "}
              Duplicate tag detected on /checkout
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:30]</span> <span className="text-blue-600">INFO</span> Analyzing
              data layer configuration...
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:32]</span> <span className="text-green-600">SUCCESS</span> Data
              layer properly configured
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:33]</span> <span className="text-blue-600">INFO</span> Validating
              tag integrations...
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:35]</span> <span className="text-green-600">SUCCESS</span> Google
              Analytics: Active
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:36]</span> <span className="text-green-600">SUCCESS</span> Facebook
              Pixel: Active
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:37]</span> <span className="text-red-600">ERROR</span> Hotjar:
              Failed to load
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:38]</span> <span className="text-blue-600">INFO</span> Calculating
              performance metrics...
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:40]</span> <span className="text-green-600">SUCCESS</span> Audit
              completed successfully
            </div>
            <div className="rounded bg-gray-50 p-3">
              <span className="text-gray-500">[13:45:40]</span> <span className="text-blue-600">INFO</span> Overall
              Score: 87/100
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}
