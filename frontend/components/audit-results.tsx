"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  CheckCircle,
  AlertTriangle,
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
import { useState, useEffect } from "react"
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
import React, { useMemo, useCallback } from 'react';

// Advanced type definitions with strict typing
export interface TagPerformance {
  tool: string;
  status: 'Active' | 'Inactive';
  score: number;
  loadTime?: string;
}

export interface Issue {
  id?: string;
  type: 'error' | 'warning' | 'info';
  message: string;
  severity: 'high' | 'medium' | 'low';
  page?: string;
}

export interface PageDetailsContent {
  tagPerformance?: TagPerformance[];
  issues?: Issue[];
  recommendations?: string[];
}

export interface PageData {
  url: string;
  score: number;
  tags_found: number;
  issues: number;
  status: string;
  details?: PageDetailsContent;
}

// Advanced type transformer and renderer
type RenderableContent = React.ReactNode;

// Utility to safely transform complex objects to renderable content
function transformToRenderableContent(content: any): RenderableContent {
  if (content === null || content === undefined) return null;
  
  if (Array.isArray(content)) {
    return content as React.ReactNode;
  }

  if (typeof content === 'object') {
    try {
      // Intelligent object to string conversion
      return JSON.stringify(content, (_, value) => 
        value && typeof value === 'object' && !Array.isArray(value)
          ? Object.keys(value).reduce((acc, key) => {
              acc[key] = String(value[key]);
              return acc;
            }, {} as any)
          : value
      );
    } catch {
      return '[Unrenderable Object]';
    }
  }
  
  return content as RenderableContent;
}

// Enhanced rendering utility with advanced type handling
function useDetailsRenderer(
  title: string, 
  renderContent: () => RenderableContent
): React.ReactNode | null {
  const content = useMemo(() => {
    const rawContent = renderContent();
    return transformToRenderableContent(rawContent);
  }, [renderContent]);
  
  if (!content) return null;

  return (
    <div key={title} className="mb-4">
      <h4 className="mb-3 font-semibold text-gray-900">{title}</h4>
      <div className="space-y-2">
        {typeof content === 'string' ? (
          <pre className="text-sm text-gray-600 bg-gray-50 p-2 rounded">
            {content}
          </pre>
        ) : (
          content
        )}
      </div>
    </div>
  );
}

// Rendering hooks with advanced type safety
const useTagPerformanceRenderer = (page: PageData) => 
  useCallback((): RenderableContent => {
    const tagPerformance = page.details?.tagPerformance || [];
    if (tagPerformance.length === 0) return null;

    return tagPerformance.map((tag: TagPerformance, idx: number) => (
      <div 
        key={idx} 
        className="flex justify-between items-center rounded-lg border p-2"
      >
        <span className="text-sm font-medium">{tag.tool}</span>
        <Badge 
          variant={
            tag.score >= 80 ? 'default' : 
            tag.score >= 60 ? 'secondary' : 'destructive'
          }
        >
          {tag.status} ({tag.score}%)
        </Badge>
      </div>
    ));
  }, [page.details?.tagPerformance]);

const useIssuesRenderer = (page: PageData) => 
  useCallback((): RenderableContent => {
    const issues = page.details?.issues || [];
    if (issues.length === 0) return null;

    return issues.map((issue: Issue, idx: number) => (
      <div 
        key={idx} 
        className="flex items-center justify-between rounded-lg border p-2"
      >
        <div className="flex items-center space-x-2">
          <Badge 
            variant={
              issue.severity === 'high' ? 'destructive' : 
              issue.severity === 'medium' ? 'default' : 'secondary'
            }
          >
            {issue.severity.toUpperCase()}
          </Badge>
          <span className="text-sm">{issue.message}</span>
        </div>
      </div>
    ));
  }, [page.details?.issues]);

const useRecommendationsRenderer = (page: PageData) => 
  useCallback((): RenderableContent => {
    const recommendations = page.details?.recommendations || [];
    if (recommendations.length === 0) return null;

    return recommendations.map((rec: string, idx: number) => (
      <div 
        key={idx} 
        className="text-sm text-gray-600 rounded-lg border p-2"
      >
        {rec}
      </div>
    ));
  }, [page.details?.recommendations]);

interface IssueCategory {
  name: string;
  count: number;
  issues: Issue[];
}

interface AuditResultsProps {
  onBack: () => void
  auditId?: number
  projectId?: number
}

// Comprehensive Audit Data Transformation Utility
const transformAuditData = (
  auditData: AnalyticsPresenceAudit | null, 
  scenarios: AnalyticsPresenceScenario[]
): {
  issuesData: Issue[];
  issueCategories: IssueCategory[];
  pageData: PageData[];
  summaryMetrics: {
    overallHealthScore: number;
    totalPagesScanned: number;
    scanningTime: string;
    totalIssuesFound: number;
    tagsDetected: number;
    activeTags: number;
    failedTags: number;
    coverageRate: number;
    lastAudit: string;
    dataQuality: number;
    tagLoadSpeed: number;
    errorRate: number;
    totalEventsTracked: number;
    missingParameters: number;
    analyticsTool: string;
    tagManager: string;
  };
} => {
  // Default empty/zero state
  if (!auditData) {
    return {
      issuesData: [],
      issueCategories: [],
      pageData: [],
      summaryMetrics: {
        overallHealthScore: 0,
        totalPagesScanned: 0,
        scanningTime: "0s",
        totalIssuesFound: 0,
        tagsDetected: 0,
        activeTags: 0,
        failedTags: 0,
        coverageRate: 0,
        lastAudit: new Date().toLocaleDateString(),
        dataQuality: 0,
        tagLoadSpeed: 0,
        errorRate: 0,
        totalEventsTracked: 0,
        missingParameters: 0,
        analyticsTool: "Not Detected",
        tagManager: "Not Configured"
      }
    };
  }

  const evidence = auditData.evidence_summary as any || {};

  // Transform scenarios to issues
  const issuesData: Issue[] = scenarios.map(scenario => ({
    id: scenario.scenario_id,
    type: scenario.status === 'FAIL' ? 'error' : 
           scenario.status === 'WARN' ? 'warning' : 'info',
    message: scenario.scenario_title,
    severity: scenario.status === 'FAIL' ? 'high' : 
              scenario.status === 'WARN' ? 'medium' : 'low',
    page: auditData.url
  }));

  // Group issues by category
  const issueCategories: IssueCategory[] = [
    {
      name: "Analytics Implementation",
      count: issuesData.length,
      issues: issuesData
    }
  ];

  // Create page data
  const pageData: PageData[] = [{
    url: auditData.url,
    score: auditData.health_score,
    tags_found: (evidence as any).tags_detected || 0,
    issues: auditData.failed_scenarios + auditData.warning_scenarios,
    status: auditData.overall_status,
    details: {
      tagPerformance: (evidence as any).tags_detected ? 
        [{ 
          tool: (evidence as any).analytics_tool || 'Unknown', 
          status: 'Active', 
          score: auditData.health_score,
          loadTime: (evidence as any).tag_load_speed?.toString() 
        }] : 
        [],
      issues: issuesData,
      recommendations: auditData.recommendations || []
    }
  }];

  // Comprehensive summary metrics
  const summaryMetrics = {
    overallHealthScore: auditData.health_score || 0,
    totalPagesScanned: (evidence as any).total_pages_scanned || 0,
    scanningTime: (evidence as any).scanning_time || "0s",
    totalIssuesFound: (evidence as any).total_issues_found || 0,
    tagsDetected: (evidence as any).tags_detected || 0,
    activeTags: (evidence as any).active_tags || 0,
    failedTags: (evidence as any).failed_tags || 0,
    coverageRate: (evidence as any).coverage_rate || 0,
    lastAudit: formatAuditDate(auditData.created_date),
    dataQuality: (evidence as any).data_quality || 0,
    tagLoadSpeed: (evidence as any).tag_load_speed || 0,
    errorRate: (evidence as any).error_rate || 0,
    totalEventsTracked: (evidence as any).total_events_tracked || 0,
    missingParameters: (evidence as any).missing_parameters || 0,
    analyticsTool: (evidence as any).analytics_tool || "Unknown",
    tagManager: (evidence as any).tag_manager || "Unknown"
  };

  return { 
    issuesData, 
    issueCategories, 
    pageData, 
    summaryMetrics 
  };
};

export function AuditResults({ onBack, auditId, projectId }: AuditResultsProps) {
  const [showLogDialog, setShowLogDialog] = useState(false)
  const [viewMode, setViewMode] = useState<"overall" | "pagewise">("overall")
  const [expandedRows, setExpandedRows] = useState<Set<string>>(new Set())
  const [selectedCategory, setSelectedCategory] = useState<string>("All")
  const [auditData, setAuditData] = useState<AnalyticsPresenceAudit | null>(null)
  const [scenarios, setScenarios] = useState<AnalyticsPresenceScenario[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Initialize state with proper types
  const [issuesData, setIssuesData] = useState<Issue[]>([])
  const [issueCategories, setIssueCategories] = useState<IssueCategory[]>([])
  const [pageData, setPageData] = useState<PageData[]>([])
  const [summaryMetrics, setSummaryMetrics] = useState({
    overallHealthScore: 0,
    totalPagesScanned: 0,
    scanningTime: "0s",
    totalIssuesFound: 0,
    tagsDetected: 0,
    activeTags: 0,
    failedTags: 0,
    coverageRate: 0,
    lastAudit: new Date().toLocaleDateString(),
    dataQuality: 0,
    tagLoadSpeed: 0,
    errorRate: 0,
    totalEventsTracked: 0,
    missingParameters: 0,
    analyticsTool: "Not Detected",
    tagManager: "Not Configured"
  })

  // Load audit data when component mounts
  useEffect(() => {
    if (auditId) {
      loadAuditData()
    } else if (projectId) {
      loadLatestAudit()
    }
  }, [auditId, projectId])

  const loadAuditData = async () => {
    if (!auditId) return;
    
    try {
      setLoading(true);
      setError(null);
      
      // Load audit details
      const audit = await AuditApiService.getAuditBySessionId(auditId.toString());
      setAuditData(audit);
      
      // Load scenarios
      const scenarioData = await AuditApiService.getAuditScenarios(audit.id);
      setScenarios(scenarioData);

      // Transform audit data with comprehensive metrics
      const { 
        issuesData, 
        issueCategories, 
        pageData, 
        summaryMetrics 
      } = transformAuditData(audit, scenarioData);

      setIssuesData(issuesData);
      setIssueCategories(issueCategories);
      setPageData(pageData);
      setSummaryMetrics(summaryMetrics);

    } catch (err) {
      console.error("Error loading audit data:", err);
      setError("Failed to load audit data");
    } finally {
      setLoading(false);
    }
  };

  const loadLatestAudit = async () => {
    if (!projectId) return;
    
    try {
      setLoading(true);
      setError(null);
      
      const projectAudits = await AuditApiService.getProjectAudits(projectId);
      if (projectAudits.audits.length > 0) {
        const latestAudit = projectAudits.audits[0];
        setAuditData(latestAudit);
        
        // Load scenarios
        const scenarioData = await AuditApiService.getAuditScenarios(latestAudit.id);
        setScenarios(scenarioData);

        // Transform audit data with comprehensive metrics
        const { 
          issuesData, 
          issueCategories, 
          pageData, 
          summaryMetrics 
        } = transformAuditData(latestAudit, scenarioData);

        setIssuesData(issuesData);
        setIssueCategories(issueCategories);
        setPageData(pageData);
        setSummaryMetrics(summaryMetrics);
      }
    } catch (err) {
      console.error("Error loading latest audit:", err);
      setError("Failed to load latest audit data");
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadReport = () => {
    if (!auditData) return
    
    // Generate comprehensive CSV report
    const timestamp = new Date().toISOString().split("T")[0];
    const csvData: string[] = [];
    const evidence = auditData.evidence_summary as any || {};
    
    // Header Section
    csvData.push("QUANTIX ANALYTICS AUDIT REPORT");
    csvData.push(`Generated: ${new Date().toLocaleString()}`);
    csvData.push(`URL: ${auditData.url || 'N/A'}`);
    csvData.push(`Health Score: ${auditData.health_score || 0}/100`);
    csvData.push(`Status: ${auditData.overall_status || 'Unknown'}`);
    csvData.push("");
    
    // === SUMMARY SECTION ===
    csvData.push("=== AUDIT SUMMARY ===");
    csvData.push("Metric,Value");
    csvData.push(`Total Scenarios,${auditData.total_scenarios || 0}`);
    csvData.push(`Passed Scenarios,${auditData.passed_scenarios || 0}`);
    csvData.push(`Failed Scenarios,${auditData.failed_scenarios || 0}`);
    csvData.push(`Warning Scenarios,${auditData.warning_scenarios || 0}`);
    csvData.push(`Total Pages Scanned,${evidence.total_pages_scanned || 0}`);
    csvData.push(`Scanning Time,${evidence.scanning_time || 'N/A'}`);
    csvData.push(`Total Issues Found,${evidence.total_issues_found || 0}`);
    csvData.push(`Tags Detected,${evidence.tags_detected || 0}`);
    csvData.push(`Active Tags,${evidence.active_tags || 0}`);
    csvData.push(`Failed Tags,${evidence.failed_tags || 0}`);
    csvData.push(`Coverage Rate,${evidence.coverage_rate || 0}%`);
    csvData.push(`Data Quality,${evidence.data_quality || 0}%`);
    csvData.push(`Tag Load Speed,${evidence.tag_load_speed || 0}s`);
    csvData.push(`Error Rate,${evidence.error_rate || 0}%`);
    csvData.push("");
    
    // === PAGE-BASED REPORT ===
    csvData.push("=== PAGE-BASED AUDIT RESULTS ===");
    csvData.push("Page URL,Scenario ID,Scenario Title,Status,Details,Recommendation,Evidence Count");
    
    const pageUrl = auditData.url || '/';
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
    csvData.push("Issue Category,Issue Description,Severity,Status,Page URL");
    
    issuesData.forEach(issue => {
      const category = `"${(issue.type || 'Other').replace(/"/g, '""')}"`;
      const description = `"${(issue.message || '').replace(/"/g, '""')}"`;
      const severity = issue.severity || 'Low';
      const status = 'Open';
      const page = issue.page || '/';
      
      csvData.push(`${category},${description},${severity},${status},${page}`);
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
        scenario.evidence.forEach((evidence) => {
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
    if (auditData.recommendations && Array.isArray(auditData.recommendations)) {
      auditData.recommendations.forEach((rec) => {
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
    
    // Create and download CSV with proper headers and encoding
    const csvContent = csvData.join("\n");
    const BOM = "\uFEFF"; // UTF-8 BOM for Excel compatibility
    const blob = new Blob([BOM + csvContent], { 
      type: "text/csv;charset=utf-8;",
      endings: "native"
    });
    
    // Create download link with proper attributes
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `quantix-audit-report-${timestamp}.csv`;
    a.style.display = "none";
    a.setAttribute("type", "text/csv");
    
    // Force download
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    
    // Show success message
    console.log("CSV report downloaded successfully");
  }

  const getScoreStatus = (score: number) => {
    if (score >= 80)
      return { label: "Excellent", color: "text-green-600", bgColor: "bg-green-100", textColor: "text-green-700" }
    if (score >= 40)
      return { label: "Good", color: "text-yellow-600", bgColor: "bg-yellow-100", textColor: "text-yellow-700" }
    return { label: "Low", color: "text-red-600", bgColor: "bg-red-100", textColor: "text-red-700" }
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

  const overallScore = auditData?.health_score || 0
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

  const filteredIssues =
    selectedCategory === "All" ? issuesData : issuesData.filter((issue) => issue.type === selectedCategory)

  // Update existing methods with type annotations
  const renderIssueCategories = () => {
    return issueCategories.map((category: IssueCategory, index: number) => (
      <div key={index} className="mb-4">
        <h3 className="text-lg font-semibold">{category.name}</h3>
        {category.issues.map((issue: Issue, idx: number) => (
          <div key={idx} className="flex items-center space-x-2 mb-2">
            <Badge 
              variant={
                issue.severity === 'high' ? 'destructive' : 
                issue.severity === 'medium' ? 'default' : 
                'secondary'
              }
            >
              {issue.severity.toUpperCase()}
            </Badge>
            <span>{issue.message}</span>
          </div>
        ))}
      </div>
    ))
  }

  const renderPageDetails = (page: PageData): React.ReactNode => {
    return page.details ? (
      <div className="text-sm text-gray-600">
        {JSON.stringify(page.details, null, 2)}
      </div>
    ) : null;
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

                    {/* Active score arc with color based on score */}
                    <path
                      d={getArcPath(0, scoreAngle)}
                      fill="none"
                      stroke={overallScore >= 80 ? "#22c55e" : overallScore >= 40 ? "#eab308" : "#ef4444"}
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

                <Badge className={`mb-6 ${scoreStatus.bgColor} ${scoreStatus.textColor}`}>{scoreStatus.label}</Badge>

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
                <span className="text-lg font-bold text-gray-900">{summaryMetrics.totalPagesScanned}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Scanning Time</span>
                <span className="text-lg font-bold text-gray-900">{summaryMetrics.scanningTime}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Total Issues Found</span>
                <span className="text-lg font-bold text-red-600">{summaryMetrics.totalIssuesFound}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Tags Detected</span>
                <span className="text-lg font-bold text-gray-900">{summaryMetrics.tagsDetected}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Active Tags</span>
                <span className="text-lg font-bold text-green-600">{summaryMetrics.activeTags}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Failed Tags</span>
                <span className="text-lg font-bold text-red-600">{summaryMetrics.failedTags}</span>
              </div>
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Coverage Rate</span>
                <span className="text-lg font-bold text-green-600">{summaryMetrics.coverageRate}%</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">Last Audit</span>
                <span className="text-sm font-medium text-gray-900">Oct 9, 2025</span>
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
                  <span className="text-sm font-semibold text-green-600">92%</span>
                </div>
                <Progress value={92} className="h-2" />
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm text-gray-600">Tag Load Speed</span>
                  <span className="text-sm font-semibold text-yellow-600">2.3s avg</span>
                </div>
                <Progress value={65} className="h-2" />
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-sm text-gray-600">Error Rate</span>
                  <span className="text-sm font-semibold text-green-600">0.8%</span>
                </div>
                <Progress value={8} className="h-2" />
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
              {issueCategories.map((category) => {
                const Icon = category.name === "Missing UTM Parameters" ? AlertTriangle : category.name === "Slow Tag Load Time" ? AlertTriangle : AlertTriangle; // Placeholder for icons
                return (
                  <Card key={category.name} className="cursor-pointer transition-shadow hover:shadow-md">
                    <CardContent className="p-6">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <div className={`flex h-10 w-10 items-center justify-center rounded-lg ${category.name === "Missing UTM Parameters" ? "bg-yellow-100" : category.name === "Slow Tag Load Time" ? "bg-yellow-100" : "bg-gray-100"}`}>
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
                    <option value="All">All Categories</option>
                    {issueCategories.map((cat) => (
                      <option key={cat.name} value={cat.name}>
                        {cat.name}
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
                            {issue.type}
                          </Badge>
                        </td>
                        <td className="py-3 text-sm text-gray-900">{issue.message}</td>
                        <td className="py-3">
                          <Badge className={getSeverityColor(issue.severity)}>{issue.severity}</Badge>
                        </td>
                        <td className="py-3 font-mono text-sm text-gray-600">{issue.page}</td>
                        <td className="py-3">
                          <Badge
                            className={
                              issue.type === "error"
                                ? "bg-yellow-100 text-yellow-700 border-yellow-200"
                                : "bg-green-100 text-green-700 border-green-200"
                            }
                          >
                            {issue.type}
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
                      <span className="text-sm text-gray-600">Tracking ID</span>
                      <span className="font-mono text-sm text-gray-900">N/A</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Data Layer</span>
                      <div className="flex items-center gap-2">
                        <span className="text-sm text-gray-900">Configured</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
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
                      {pageData.map((page, index) => {
                        // Use custom hooks for rendering
                        const tagPerformanceRenderer = useTagPerformanceRenderer(page);
                        const issuesRenderer = useIssuesRenderer(page);
                        const recommendationsRenderer = useRecommendationsRenderer(page);

                        return (
                          <React.Fragment key={index}>
                            {useDetailsRenderer(
                              "Tags Detected", 
                              tagPerformanceRenderer
                            )}

                            {useDetailsRenderer(
                              "Issues", 
                              issuesRenderer
                            )}

                            {useDetailsRenderer(
                              "Recommendations", 
                              recommendationsRenderer
                            )}
                          </React.Fragment>
                        );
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
              Score: {auditData?.health_score || 0}/100
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}

// Debugging utility for development
if (process.env.NODE_ENV === 'development') {
  console.log('Advanced type-safe rendering initialized');
}
