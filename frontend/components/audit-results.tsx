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
  Wrench,
  Activity,
  TrendingUp,
  Tag,
  Copy,
  ExternalLink,
  ChevronUp,
  ChevronDown
} from "lucide-react"
import React, { useState, useEffect, useMemo, useCallback } from "react"
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog"
import { Progress } from "@/components/ui/progress"
import { 
  AuditApiService, 
  AnalyticsPresenceAudit, 
  AnalyticsPresenceScenario,
  formatAuditDate
} from "@/lib/audit-api"
import { auditWebSocket } from "@/services/audit-websocket"
import { scenarioStatusDisplayLabel } from "@/lib/scenario-status-display"
import { formatRegionalDate, regionalGeneratedLabel } from "@/lib/regional-time"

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
  evidence?: string[];
  details?: string;
  recommendation?: string;
  scenario_id?: string;
  category?: string;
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

// Enhanced rendering component with advanced type handling
function DetailsRenderer({
  title,
  renderContent,
}: Readonly<{
  readonly title: string;
  renderContent: () => RenderableContent;
}>): React.ReactElement | null {
  const content = useMemo(() => {
    const rawContent = renderContent();
    return transformToRenderableContent(rawContent);
  }, [renderContent]);

  if (!content) return null;

  return (
    <div className="mb-4">
      <h4 className="mb-3 font-semibold text-gray-900">{title}</h4>
      <div className="space-y-2">
        {typeof content === 'string' ? (
          <pre className="text-sm text-gray-600 bg-gray-50 p-2 rounded">{content}</pre>
        ) : (
          content
        )}
      </div>
    </div>
  );
}

// Rendering functions (not hooks) with advanced type safety
const createTagPerformanceRenderer = (page: PageData): (() => RenderableContent) => {
  return (): RenderableContent => {
    const tagPerformance = page.details?.tagPerformance || [];
    if (tagPerformance.length === 0) return null;

    return tagPerformance.map((tag: TagPerformance, idx: number) => (
      <div 
        key={`tag-${idx}-${tag.tool}-${tag.score}`} 
        className="flex justify-between items-center rounded-lg border p-2"
      >
        <span className="text-sm font-medium">{tag.tool}</span>
        <Badge 
          variant={(() => {
            if (tag.score >= 80) return 'default'
            if (tag.score >= 60) return 'secondary'
            return 'destructive'
          })()}
        >
          {tag.status} ({tag.score}%)
        </Badge>
      </div>
    ));
  };
};

const createIssuesRenderer = (page: PageData): (() => RenderableContent) => {
  return (): RenderableContent => {
    const issues = page.details?.issues || [];
    if (issues.length === 0) return null;

    return issues.map((issue: Issue, idx: number) => (
      <div 
        key={`issue-${idx}-${issue.id ?? issue.scenario_id ?? issue.message.substring(0, 20)}`} 
        className="flex items-center justify-between rounded-lg border p-2"
      >
        <div className="flex items-center space-x-2">
          <Badge 
            variant={(() => {
              if (issue.severity === 'high') return 'destructive'
              if (issue.severity === 'medium') return 'default'
              return 'secondary'
            })()}
          >
            {issue.severity.toUpperCase()}
          </Badge>
          <span className="text-sm">{issue.message}</span>
        </div>
      </div>
    ));
  };
};

const createRecommendationsRenderer = (page: PageData): (() => RenderableContent) => {
  return (): RenderableContent => {
    const recommendations = page.details?.recommendations || [];
    if (recommendations.length === 0) return null;

    return recommendations.map((rec: string, idx: number) => (
      <div 
        key={`recommendation-${idx}-${rec.substring(0, 30)}`} 
        className="text-sm text-gray-600 rounded-lg border p-2"
      >
        {rec}
      </div>
    ));
  };
};

interface IssueCategory {
  name: string;
  count: number;
  issues: Issue[];
}

type AuditResultsProps = Readonly<{
  onBack: () => void
  auditId?: number
  projectId?: number
}>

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
    ctaTotalInteractions: number;
    ctaSuccessfulInteractions: number;
    ctaFailedInteractions: number;
    ctaTrackingCallsWithLinkParams: number;
    ctaNavigationEvents: number;
    ctaPopupEvents: number;
    ctaTimeoutEvents: number;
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
        lastAudit: formatRegionalDate(new Date()),
        dataQuality: 0,
        tagLoadSpeed: 0,
        errorRate: 0,
        totalEventsTracked: 0,
        missingParameters: 0,
        analyticsTool: "Not Detected",
        tagManager: "Not Configured",
        // CTA Tracking metrics
        ctaTotalInteractions: 0,
        ctaSuccessfulInteractions: 0,
        ctaFailedInteractions: 0,
        ctaTrackingCallsWithLinkParams: 0,
        ctaNavigationEvents: 0,
        ctaPopupEvents: 0,
        ctaTimeoutEvents: 0
      }
    };
  }

  const evidence = auditData.evidence_summary as any || {};

  // Transform scenarios to issues
  const issuesData: Issue[] = scenarios.map(scenario => {
    let type: 'error' | 'warning' | 'info';
    if (scenario.status === 'FAIL') {
      type = 'error';
    } else if (scenario.status === 'WARN') {
      type = 'warning';
    } else {
      type = 'info';
    }

    let severity: 'high' | 'medium' | 'low';
    if (scenario.status === 'FAIL') {
      severity = 'high';
    } else if (scenario.status === 'WARN') {
      severity = 'medium';
    } else {
      severity = 'low';
    }

    return {
      id: scenario.scenario_id,
      type,
      message: scenario.scenario_title,
      severity,
      page: auditData.url,
      evidence: scenario.evidence || [],
      details: scenario.details || '',
      recommendation: scenario.recommendation || '',
      scenario_id: scenario.scenario_id,
      category: scenario.category
    };
  });

  // Group issues by Adobe Analytics categories
  const requestedCategories = [
    "Adobe Analytics Beacons Detection",
    "Adobe Analytics JavaScript Objects", 
    "Adobe Launch Container",
    "Adobe DTM (Legacy)",
    "Multiple Server Call Analysis",
    "RSID Detection and Validation",
    "PageName Detection and Validation",
    "Button Click Tracking"
  ] as const

  // Simple mapper from issue type/message to Adobe Analytics categories
        const categorize = (issue: Issue): string => {
            // First check if the issue has an explicit category field
            if (issue.category) {
                return issue.category
            }
            
            // Fallback to keyword detection for legacy issues
            const t = (issue.message || '').toLowerCase()
            if (t.includes('beacons') || t.includes('/b/ss/')) return requestedCategories[0]
            if (t.includes('javascript') || t.includes('window.s') || t.includes('appmeasurement')) return requestedCategories[1]
            if (t.includes('launch') && !t.includes('dtm')) return requestedCategories[2]
            if (t.includes('dtm') || t.includes('satellite')) return requestedCategories[3]
            if (t.includes('multiple server') || t.includes('duplicate')) return requestedCategories[4]
            if (t.includes('rsid') || t.includes('report suite')) return requestedCategories[5]
            if (t.includes('pagename') || t.includes('page name')) return requestedCategories[6]
            
            // All CTA-related scenarios fall under Button Click Tracking
            if (t.includes('button') || t.includes('click') || t.includes('cta') || 
                t.includes('interaction') || t.includes('tracking') || t.includes('link') ||
                t.includes('navigation') || t.includes('popup') || t.includes('timeout')) {
                return requestedCategories[7] // Button Click Tracking
            }
            
            return requestedCategories[0] // Default to beacons detection
        }

  const issuesByCategory = new Map<string, Issue[]>()
  requestedCategories.forEach(c => issuesByCategory.set(c, []))
  issuesData.forEach(issue => {
    const c = categorize(issue)
    issuesByCategory.get(c)!.push(issue)
  })

  const issueCategories: IssueCategory[] = requestedCategories.map(name => ({
    name,
    count: issuesByCategory.get(name)!.length,
    issues: issuesByCategory.get(name)!
  }))

  // Create page data
  const pageData: PageData[] = [{
    url: auditData.url,
    score: auditData.health_score,
    tags_found: evidence.tags_detected || 0,
    issues: auditData.failed_scenarios + auditData.warning_scenarios,
    status: auditData.overall_status,
    details: {
      tagPerformance: evidence.tags_detected ? 
        [{ 
          tool: evidence.analytics_tool || 'Unknown', 
          status: 'Active', 
          score: auditData.health_score,
          loadTime: evidence.tag_load_speed?.toString() 
        }] : 
        [],
      issues: issuesData,
      recommendations: auditData.recommendations || []
    }
  }];

  // Comprehensive summary metrics
  const summaryMetrics = {
    overallHealthScore: auditData.health_score || 0,
    totalPagesScanned: evidence.total_pages_scanned || 0,
    scanningTime: evidence.scanning_time || "0s",
    totalIssuesFound: evidence.total_issues_found || 0,
    tagsDetected: evidence.tags_detected || 0,
    activeTags: evidence.active_tags || 0,
    failedTags: evidence.failed_tags || 0,
    coverageRate: evidence.coverage_rate || 0,
    lastAudit: formatAuditDate(auditData.created_date),
    dataQuality: evidence.data_quality || 0,
    tagLoadSpeed: evidence.tag_load_speed || 0,
    errorRate: evidence.error_rate || 0,
    totalEventsTracked: evidence.total_events_tracked || 0,
    missingParameters: evidence.missing_parameters || 0,
    analyticsTool: evidence.analytics_tool || "Unknown",
    tagManager: evidence.tag_manager || "Unknown",
    // CTA Tracking metrics
    ctaTotalInteractions: evidence.cta_total_interactions || 0,
    ctaSuccessfulInteractions: evidence.cta_successful_interactions || 0,
    ctaFailedInteractions: evidence.cta_failed_interactions || 0,
    ctaTrackingCallsWithLinkParams: evidence.cta_tracking_calls_with_link_params || 0,
    ctaNavigationEvents: evidence.cta_navigation_events || 0,
    ctaPopupEvents: evidence.cta_popup_events || 0,
    ctaTimeoutEvents: evidence.cta_timeout_events || 0
  };

  return { 
    issuesData, 
    issueCategories, 
    pageData, 
    summaryMetrics 
  };
};

export function AuditResults({ onBack, auditId, projectId }: AuditResultsProps) {
  const [viewMode, setViewMode] = useState<"overall" | "pagewise">("overall")
  const [expandedRows, setExpandedRows] = useState<Set<string>>(new Set())
  const [selectedCategory, setSelectedCategory] = useState<string>("All")
  const [selectedIssue, setSelectedIssue] = useState<Issue | null>(null)
  const [isModalOpen, setIsModalOpen] = useState(false)
  const [auditData, setAuditData] = useState<AnalyticsPresenceAudit | null>(null)
  const [scenarios, setScenarios] = useState<AnalyticsPresenceScenario[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [showLogDialog, setShowLogDialog] = useState(false)
  
  // WebSocket realtime updates state
  const [realtimeProgress, setRealtimeProgress] = useState<{
    progress_percentage: number;
    current_activity: string;
    status: string;
  } | null>(null)
  const [websocketConnected, setWebsocketConnected] = useState(false)
  const [realtimeScenarios, setRealtimeScenarios] = useState<Map<string, any>>(new Map())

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
    lastAudit: formatRegionalDate(new Date()),
    dataQuality: 0,
    tagLoadSpeed: 0,
    errorRate: 0,
    totalEventsTracked: 0,
    missingParameters: 0,
    analyticsTool: "Not Detected",
    tagManager: "Not Configured",
    // CTA Tracking metrics
    ctaTotalInteractions: 0,
    ctaSuccessfulInteractions: 0,
    ctaFailedInteractions: 0,
    ctaTrackingCallsWithLinkParams: 0,
    ctaNavigationEvents: 0,
    ctaPopupEvents: 0,
    ctaTimeoutEvents: 0
  })

  // Load audit data when component mounts
  useEffect(() => {
    if (auditId) {
      loadAuditData()
    } else if (projectId) {
      loadLatestAudit()
    }
  }, [auditId, projectId])

  // WebSocket connection for realtime updates
  useEffect(() => {
    if (!auditId) return;

    // Set up WebSocket event listeners
    auditWebSocket.onStatusUpdate((status) => {
      console.log('WebSocket status update:', status);
      setRealtimeProgress({
        progress_percentage: status.progress_percentage || 0,
        current_activity: status.current_activity || status.message || 'Processing...',
        status: status.status || 'running'
      });
    });

    auditWebSocket.onScenarioUpdate((scenario) => {
      console.log('WebSocket scenario update:', scenario);
      setRealtimeScenarios(prev => {
        const newMap = new Map(prev);
        newMap.set(scenario.scenario_id, scenario);
        return newMap;
      });
    });

    auditWebSocket.onComplete((finalResults) => {
      console.log('WebSocket audit completed:', finalResults);
      setRealtimeProgress(prev => ({
        ...prev,
        progress_percentage: 100,
        current_activity: 'Audit completed',
        status: 'completed'
      }));
      
      // Reload audit data to get final results
      if (auditId) {
        loadAuditData();
      }
    });

    auditWebSocket.onError((error) => {
      console.error('WebSocket error:', error);
      setWebsocketConnected(false);
    });

    // Connect to WebSocket
    auditWebSocket.connect(auditId.toString());
    setWebsocketConnected(true);

    // Cleanup on unmount
    return () => {
      auditWebSocket.disconnect();
      setWebsocketConnected(false);
    };
  }, [auditId]);

  // Debug useEffect to monitor modal state changes
  useEffect(() => {
    console.log('Modal state changed:', isModalOpen);
    console.log('Selected issue changed:', selectedIssue);
  }, [isModalOpen, selectedIssue])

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
    csvData.push("ANALYTICS AUDIT REPORT");
    csvData.push(regionalGeneratedLabel());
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
          let evidenceType: string;
          if (evidence.includes('http')) {
            evidenceType = 'URL';
          } else if (evidence.includes('script')) {
            evidenceType = 'Script';
          } else if (evidence.includes('AppMeasurement')) {
            evidenceType = 'Analytics Code';
          } else if (evidence.includes('RSID')) {
            evidenceType = 'RSID';
          } else if (evidence.includes('form')) {
            evidenceType = 'Form Element';
          } else {
            evidenceType = 'Other';
          }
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
    a.download = `audit-report-${timestamp}.csv`;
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
            <h1 className="mb-2 text-3xl font-bold text-gray-900">Diagnostic</h1>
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

      {/* Realtime Progress Indicator */}
      {realtimeProgress && (
        <Card className="mb-6 border-blue-200 bg-blue-50">
          <CardContent className="p-4">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <Activity className="h-5 w-5 text-blue-600" />
                <h3 className="font-semibold text-blue-900">Live Audit Progress</h3>
                <Badge variant={websocketConnected ? "default" : "secondary"} className="ml-2">
                  {websocketConnected ? "Connected" : "Disconnected"}
                </Badge>
              </div>
              <div className="text-sm text-blue-700">
                {realtimeProgress.progress_percentage}% Complete
              </div>
            </div>
            
            <div className="space-y-2">
              <Progress 
                value={realtimeProgress.progress_percentage} 
                className="h-2"
              />
              <div className="text-sm text-blue-700">
                {realtimeProgress.current_activity}
              </div>
            </div>
            
            {/* Real-time scenario updates — Not Present (INFO) stays out of the live UI. */}
            {(() => {
              const recentVisible = Array.from(realtimeScenarios.values())
                .filter((scenario) => String(scenario.status ?? "").toUpperCase() !== "INFO")
                .slice(-3)
              if (recentVisible.length === 0) return null
              return (
              <div className="mt-3 pt-3 border-t border-blue-200">
                <div className="text-xs text-blue-600 mb-2">Recent Updates:</div>
                <div className="space-y-1 max-h-20 overflow-y-auto">
                  {recentVisible.map((scenario) => {
                    let statusColor: string;
                    if (scenario.status === 'PASS') {
                      statusColor = 'bg-green-500';
                    } else if (scenario.status === 'FAIL') {
                      statusColor = 'bg-red-500';
                    } else {
                      statusColor = 'bg-yellow-500';
                    }
                    return (
                      <div key={`scenario-${scenario.scenario_id}-${scenario.status}`} className="text-xs text-blue-700 flex items-center gap-2">
                        <div className={`w-2 h-2 rounded-full ${statusColor}`} />
                        <span className="truncate">{scenario.scenario_id}: {scenarioStatusDisplayLabel(scenario.status)}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
              )
            })()}
          </CardContent>
        </Card>
      )}

      <div className="grid gap-8 lg:grid-cols-[280px_1fr]">
        {/* Left Column - Summary Metrics */}
        <div className="space-y-6">
          {/* Analytic score Card */}
          <Card>
            <CardContent className="p-4">
              <div className="flex flex-col items-center">
                <h2 className="mb-4 text-lg font-bold text-gray-900">Analytic score</h2>

                <div className="relative mb-4">
                  <svg width="220" height="130" viewBox="0 0 280 160" className="overflow-visible">
                    {/* Background arc */}
                    <path d={getArcPath(0, 180)} fill="none" stroke="#e5e7eb" strokeWidth="24" strokeLinecap="round" />

                    {/* Active score arc with color based on score */}
                    <path
                      d={getArcPath(0, scoreAngle)}
                      fill="none"
                      stroke={(() => {
                        if (overallScore >= 80) return "#22c55e"
                        if (overallScore >= 40) return "#eab308"
                        return "#ef4444"
                      })()}
                      strokeWidth="24"
                      strokeLinecap="round"
                    />

                    {/* Score text */}
                    <text x="140" y="120" textAnchor="middle" className="text-4xl font-bold" fill="#1f2937">
                      {overallScore}
                    </text>
                    <text x="140" y="145" textAnchor="middle" className="text-xs" fill="#6b7280">
                      out of 100
                    </text>
                  </svg>
                </div>

                <Badge className={`mb-4 ${scoreStatus.bgColor} ${scoreStatus.textColor}`}>{scoreStatus.label}</Badge>

                <div className="flex items-center gap-1.5 rounded-lg border border-gray-200 bg-gray-50 p-1">
                  <button
                    onClick={() => setViewMode("overall")}
                    className={`rounded-md px-4 py-1.5 text-xs font-medium transition-colors ${
                      viewMode === "overall" ? "bg-white text-gray-900 shadow-sm" : "text-gray-600 hover:text-gray-900"
                    }`}
                  >
                    Overall
                  </button>
                  <button
                    onClick={() => setViewMode("pagewise")}
                    className={`rounded-md px-4 py-1.5 text-xs font-medium transition-colors ${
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
              {/* Tags Detected - Commented out for future reuse */}
              {/* <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Tags Detected</span>
                <span className="text-lg font-bold text-gray-900">{summaryMetrics.tagsDetected}</span>
              </div> */}
              {/* Active Tags - Commented out for future reuse */}
              {/* <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Active Tags</span>
                <span className="text-lg font-bold text-green-600">{summaryMetrics.activeTags}</span>
              </div> */}
              {/* Failed Tags - Commented out for future reuse */}
              {/* <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Failed Tags</span>
                <span className="text-lg font-bold text-red-600">{summaryMetrics.failedTags}</span>
              </div> */}
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Coverage Rate</span>
                <span className="text-lg font-bold text-green-600">{summaryMetrics.coverageRate}%</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">Last Audit</span>
                <span className="text-sm font-medium text-gray-900">{formatAuditDate((auditData as any)?.created_date || new Date().toISOString())}</span>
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

          {/* CTA Tracking Metrics */}
          {summaryMetrics.ctaTotalInteractions > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="text-lg">CTA Tracking Metrics</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                  <span className="text-sm text-gray-600">Total Interactions</span>
                  <span className="text-lg font-bold text-gray-900">{summaryMetrics.ctaTotalInteractions}</span>
                </div>
                <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                  <span className="text-sm text-gray-600">Successful Interactions</span>
                  <span className="text-lg font-bold text-green-600">{summaryMetrics.ctaSuccessfulInteractions}</span>
                </div>
                <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                  <span className="text-sm text-gray-600">Failed Interactions</span>
                  <span className="text-lg font-bold text-red-600">{summaryMetrics.ctaFailedInteractions}</span>
                </div>
                <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                  <span className="text-sm text-gray-600">Link Tracking Calls</span>
                  <span className="text-lg font-bold text-blue-600">{summaryMetrics.ctaTrackingCallsWithLinkParams}</span>
                </div>
                <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                  <span className="text-sm text-gray-600">Navigation Events</span>
                  <span className="text-lg font-bold text-orange-600">{summaryMetrics.ctaNavigationEvents}</span>
                </div>
                <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                  <span className="text-sm text-gray-600">Popup Events</span>
                  <span className="text-lg font-bold text-purple-600">{summaryMetrics.ctaPopupEvents}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-sm text-gray-600">Timeout Events</span>
                  <span className="text-lg font-bold text-red-600">{summaryMetrics.ctaTimeoutEvents}</span>
                </div>
              </CardContent>
            </Card>
          )}
        </div>

        {/* Right Column - Main Content */}
        <div className="space-y-8">
          {/* Issues by Category */}
          <div>
            <h2 className="mb-4 text-xl font-bold text-gray-900">Issues by Category</h2>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {issueCategories.map((category) => {
                const Icon = AlertTriangle
                return (
                  <Card key={category.name} className="cursor-pointer transition-shadow hover:shadow-md">
                    <CardContent className="p-6">
                      <div className="flex items-center justify-between">
                        <div className="flex items-center gap-3">
                          <div className={`flex h-10 w-10 items-center justify-center rounded-lg bg-gray-100`}>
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
                <div className="flex items-center gap-4">
                  {/* Debug Info */}
                  <div className="text-xs text-gray-500 bg-gray-100 px-2 py-1 rounded">
                    Modal: {isModalOpen ? 'Open' : 'Closed'} | Issues: {filteredIssues.length} | Selected: {selectedIssue ? 'Yes' : 'No'}
                  </div>
                  {/* Test Button */}
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      console.log('Test button clicked');
                      setSelectedIssue({
                        id: 'test',
                        type: 'error',
                        message: 'Test Issue',
                        severity: 'high',
                        page: 'https://example.com',
                        evidence: ['Test evidence'],
                        details: 'This is a test issue for debugging',
                        recommendation: 'This is a test recommendation'
                      });
                      setIsModalOpen(true);
                    }}
                  >
                    Test Modal
                  </Button>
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
                      <th className="pb-3 text-left text-sm font-medium text-gray-600">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {filteredIssues.map((issue) => (
                      <tr 
                        key={`issue-${issue.id ?? issue.scenario_id ?? issue.page}-${issue.scenario_id}`} 
                        className="hover:bg-gray-50 cursor-pointer transition-colors group"
                        onClick={() => {
                          console.log('Row clicked, issue:', issue);
                          console.log('Current modal state:', isModalOpen);
                          setSelectedIssue(issue);
                          setIsModalOpen(true);
                          console.log('Modal should be open now, selectedIssue:', issue);
                        }}
                      >
                        <td className="py-3">
                          <Badge variant="outline" className="font-normal">
                            {issue.type}
                          </Badge>
                        </td>
                        <td className="py-3 text-sm text-gray-900">
                          <div className="max-w-xs truncate" title={issue.message}>
                            {issue.message}
                          </div>
                        </td>
                        <td className="py-3">
                          <Badge className={getSeverityColor(issue.severity)}>{issue.severity}</Badge>
                        </td>
                        <td className="py-3 font-mono text-sm text-gray-600">
                          <div className="max-w-xs truncate" title={issue.page}>
                            {issue.page ? (
                              <a 
                                href={issue.page} 
                                target="_blank" 
                                rel="noopener noreferrer"
                                className="text-blue-600 hover:text-blue-800 hover:underline cursor-pointer"
                                onClick={(e) => e.stopPropagation()}
                              >
                                {issue.page}
                              </a>
                            ) : (
                              <span className="text-gray-400">N/A</span>
                            )}
                          </div>
                        </td>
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
                        <td className="py-3">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={(e) => {
                              e.stopPropagation();
                              console.log('Button clicked, issue:', issue);
                              console.log('Current modal state:', isModalOpen);
                              setSelectedIssue(issue);
                              setIsModalOpen(true);
                              console.log('Modal should be open now, selectedIssue:', issue);
                            }}
                            className="opacity-100 transition-opacity"
                          >
                            <ScrollText className="h-4 w-4" />
                          </Button>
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
                      <Badge variant="outline">
                        {summaryMetrics.analyticsTool && summaryMetrics.analyticsTool !== "Unknown"
                          ? summaryMetrics.analyticsTool
                          : "Not Detected"}
                      </Badge>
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
                    {/* Total Tags - Commented out for future reuse */}
                    {/* <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Total Tags</span>
                      <span className="font-semibold text-gray-900">18</span>
                    </div> */}
                    {/* Active Tags - Commented out for future reuse */}
                    {/* <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Active Tags</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">16</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
                    </div> */}
                    {/* Failed Tags - Commented out for future reuse */}
                    {/* <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Failed Tags</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">2</span>
                        <XCircle className="h-4 w-4 text-red-600" />
                      </div>
                    </div> */}
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Tag Manager</span>
                      <Badge variant="outline">
                        {summaryMetrics.tagManager && summaryMetrics.tagManager !== "Unknown"
                          ? summaryMetrics.tagManager
                          : "Not Detected"}
                      </Badge>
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
                        const isExpanded = expandedRows.has(page.url);
                        // Create renderer functions (not hooks)
                        const tagPerformanceRenderer = createTagPerformanceRenderer(page);
                        const issuesRenderer = createIssuesRenderer(page);
                        const recommendationsRenderer = createRecommendationsRenderer(page);

                        return (
                          <React.Fragment key={`page-${page.url}-${page.score}`}>
                            <tr 
                              className="hover:bg-gray-50 cursor-pointer transition-colors"
                              onClick={() => toggleRow(page.url)}
                            >
                              <td className="py-3">
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    toggleRow(page.url);
                                  }}
                                >
                                  {isExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                                </Button>
                              </td>
                              <td className="py-3 font-mono text-sm text-gray-600">
                                <div className="max-w-xs truncate" title={page.url}>
                                  {page.url}
                                </div>
                              </td>
                              <td className="py-3">
                                <span className="text-lg font-bold text-gray-900">{page.tags_found}</span>
                              </td>
                              <td className="py-3">
                                <span className="text-lg font-bold text-red-600">{page.issues}</span>
                              </td>
                              <td className="py-3">
                                <Badge 
                                  variant={(() => {
                                    if (page.score >= 80) return 'default'
                                    if (page.score >= 40) return 'secondary'
                                    return 'destructive'
                                  })()}
                                >
                                  {page.score}/100
                                </Badge>
                              </td>
                              <td className="py-3">
                                <Badge 
                                  variant={(() => {
                                    if (page.status === 'PASS') return 'default'
                                    if (page.status === 'FAIL') return 'destructive'
                                    return 'secondary'
                                  })()}
                                >
                                  {page.status}
                                </Badge>
                              </td>
                            </tr>
                            {isExpanded && (
                              <tr>
                                <td colSpan={6} className="py-4 bg-gray-50">
                                  <div className="space-y-4">
                                    <DetailsRenderer title="Tags Detected" renderContent={tagPerformanceRenderer} />
                                    <DetailsRenderer title="Issues" renderContent={issuesRenderer} />
                                    <DetailsRenderer title="Recommendations" renderContent={recommendationsRenderer} />
                                  </div>
                                </td>
                              </tr>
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

        <Dialog open={isModalOpen} onOpenChange={setIsModalOpen}>
          <DialogContent>
            <DialogTitle className="sr-only">Issue details</DialogTitle>
            {selectedIssue ? (
              <div>
                {selectedIssue?.details && (
                  <div>
                    <h4 className="font-semibold text-gray-900 mb-3 flex items-center gap-2">
                      <ScrollText className="h-4 w-4" />
                      Technical Details
                    </h4>
                    <div className="bg-white border rounded-lg p-4">
                      <p className="text-sm text-gray-700 leading-relaxed">{selectedIssue.details}</p>
                    </div>
                  </div>
                )}

                {selectedIssue?.recommendation && (
                  <div>
                    <h4 className="font-semibold text-gray-900 mb-3 flex items-center gap-2">
                      <Wrench className="h-4 w-4" />
                      Recommendation
                    </h4>
                    <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                      <p className="text-sm text-blue-800 leading-relaxed">{selectedIssue.recommendation}</p>
                    </div>
                  </div>
                )}

                {selectedIssue?.page && (
                  <div>
                    <h4 className="font-semibold text-gray-900 mb-3 flex items-center gap-2">
                      <ExternalLink className="h-4 w-4" />
                      Affected Page
                    </h4>
                    <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
                      <div className="flex items-center justify-between">
                        <div className="flex-1 min-w-0">
                          <p className="text-sm text-gray-600 font-mono break-all">{selectedIssue.page}</p>
                        </div>
                        <Button 
                          size="sm" 
                          variant="outline" 
                          onClick={() => window.open(selectedIssue.page, '_blank')}
                          className="ml-3 flex-shrink-0"
                        >
                          <ExternalLink className="h-4 w-4 mr-1" />
                          Open
                        </Button>
                      </div>
                    </div>
                  </div>
                )}

                {selectedIssue?.scenario_id && selectedIssue?.page && (
                  <div>
                    <h4 className="font-semibold text-gray-900 mb-3 flex items-center gap-2">
                      <ExternalLink className="h-4 w-4" />
                      Debug Commands
                    </h4>
                    <div className="space-y-3">
                      <div className="bg-gray-900 rounded-lg p-4">
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-sm text-gray-300 font-medium">Basic Request</span>
                          <Button size="sm" variant="ghost" className="text-gray-300 hover:text-white" onClick={() => navigator.clipboard.writeText(`curl -X GET "${selectedIssue.page}" -H "User-Agent: Mozilla/5.0" -v`)}>
                            <Copy className="h-4 w-4" />
                          </Button>
                        </div>
                        <code className="text-sm text-white block">curl -X GET "{selectedIssue.page}" -H "User-Agent: Mozilla/5.0" -v</code>
                      </div>
                      <div className="bg-gray-900 rounded-lg p-4">
                        <div className="flex items-center justify-between mb-2">
                          <span className="text-sm text-gray-300 font-medium">Analytics Debug</span>
                          <Button size="sm" variant="ghost" className="text-gray-300 hover:text-white" onClick={() => navigator.clipboard.writeText(`curl -X GET "${selectedIssue.page}" -H "User-Agent: Mozilla/5.0" -H "Accept: text/html" -v | grep -E "(b/ss/|AppMeasurement|launch)"`)}>
                            <Copy className="h-4 w-4" />
                          </Button>
                        </div>
                        <code className="text-sm text-white block">curl -X GET "{selectedIssue.page}" -H "User-Agent: Mozilla/5.0" -H "Accept: text/html" -v | grep -E "(b/ss/|AppMeasurement|launch)"</code>
                      </div>
                    </div>
                  </div>
                )}

                <div className="flex justify-end gap-3 pt-4 border-t">
                  <Button variant="outline" onClick={() => setIsModalOpen(false)}>Close</Button>
                  {selectedIssue?.page && (
                    <Button onClick={() => window.open(selectedIssue.page, '_blank')} className="flex items-center gap-2">
                      <ExternalLink className="h-4 w-4" />
                      Open Page
                    </Button>
                  )}
                </div>
              </div>
            ) : (
              <div className="text-center py-8 text-gray-500">No issue selected</div>
            )}
          </DialogContent>
        </Dialog>
      </div>
    )
  }

// Debugging utility for development
if (process.env.NODE_ENV === 'development') {
  console.log('Advanced type-safe rendering initialized');
}

