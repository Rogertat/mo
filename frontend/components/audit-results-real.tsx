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
import { useRouter } from "next/navigation"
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
// WebSocket test utility (inline for now)
const testWebSocketConnection = async (baseUrl: string = 'http://localhost:8000') => {
  return new Promise((resolve) => {
    try {
      const wsUrl = baseUrl.replace(/^http/, 'ws') + '/ws/test';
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
  onBack: () => void
  auditId?: number
  auditSessionId?: string
  projectId?: number
}

// Issue categories mapping (reduced to requested six cards)
const issueCategories = [
  { name: "Analytical code presence", count: 0, icon: Code2, color: "bg-blue-100 text-blue-600" },
  { name: "404 Error Tagging", count: 0, icon: AlertCircle, color: "bg-red-100 text-red-600" },
  { name: "Multiple Report Suite", count: 0, icon: Tag, color: "bg-green-100 text-green-600" },
  { name: "Button Click Tracking", count: 0, icon: MousePointer, color: "bg-indigo-100 text-indigo-600" },
  { name: "Scroll Depth", count: 0, icon: ScrollText, color: "bg-purple-100 text-purple-600" },
  { name: "Form Tracking", count: 0, icon: FormInput, color: "bg-pink-100 text-pink-700" },
]

// Removed mock datasets; pagewise view is disabled until per-page data is available

export function AuditResults({ onBack, auditId, auditSessionId, projectId }: AuditResultsProps) {
  const [viewMode, setViewMode] = useState<"overall">("overall")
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
    } else {
      // Neither auditId nor auditSessionId available
      setError("No audit data available. Please start a new audit.")
      setLoading(false)
    }
  }, [auditId, auditSessionId])

  // WebSocket connection for real-time updates
  useEffect(() => {
    if (!auditSessionId) return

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
      // Use audit_id from WebSocket message if available, otherwise use existing auditId
      const webSocketAuditId = finalResults?.audit_id
      if (webSocketAuditId) {
        fetchAuditData(webSocketAuditId)
      } else if (auditId) {
        fetchAuditData(auditId)
      } else if (auditSessionId) {
        fetchAuditBySessionId(auditSessionId)
      }
    })

    auditWebSocket.onError((error) => {
      console.error('WebSocket error:', {
        errorType: error?.type || 'unknown',
        message: error?.message || 'Unknown WebSocket error',
        originalError: error,
        timestamp: new Date().toISOString()
      })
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
  }, [auditSessionId, auditId])


  const fetchAuditData = async (id: number) => {
    try {
      setLoading(true)
      // Fetch audit by ID directly
      const audit = await AuditApiService.getAuditById(id)
      
      if (audit) {
        // Normalize recommendations to ensure it's always an array
        setAuditData({
          ...audit,
          recommendations: Array.isArray(audit.recommendations) ? audit.recommendations : []
        })
        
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

  const fetchAuditBySessionId = async (sessionId: string, retryCount: number = 0) => {
    const maxRetries = 15 // 30 seconds max (15 * 2 seconds)
    
    try {
      setLoading(true)
      const audit = await AuditApiService.getAuditBySessionId(sessionId)
      if (audit && audit.id) {
        // Normalize recommendations to ensure it's always an array
        setAuditData({
          ...audit,
          recommendations: Array.isArray(audit.recommendations) ? audit.recommendations : []
        })
        const scenariosData = await AuditApiService.getAuditScenarios(audit.id)
        setScenarios(scenariosData)
        setLoading(false)
      } else if (retryCount < maxRetries) {
        // Audit not ready yet, retry after a short delay
        console.log(`Audit not ready yet, retrying in 2 seconds... (attempt ${retryCount + 1}/${maxRetries})`)
        setTimeout(() => {
          fetchAuditBySessionId(sessionId, retryCount + 1)
        }, 2000)
      } else {
        // Max retries reached
        setError("Audit is taking longer than expected. Please refresh the page.")
        setLoading(false)
      }
      setError(null)
    } catch (err) {
      console.error("Error fetching audit data:", err)
      setError("Failed to load audit results")
      setLoading(false)
    }
  }

  // Helper function to extract source_url from a scenario
  const getSourceUrlForScenario = (scenario: AnalyticsPresenceScenario, index: number): string => {
    // Get scenario URL mapping from technical_details (preferred method)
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
    
    // Extract source_url from evidence array (fallback method)
    const extractSourceUrlFromEvidence = (): string | null => {
      if (scenario.evidence && Array.isArray(scenario.evidence)) {
        for (const item of scenario.evidence) {
          if (typeof item === 'string' && item.includes('__METADATA_SOURCE_URL__:')) {
            // Match from __METADATA_SOURCE_URL__: until __ (non-greedy)
            const match = item.match(/__METADATA_SOURCE_URL__:(.+?)__/);
            if (match && match[1]) {
              return match[1];
            }
            // Fallback: if format is corrupted, try to extract anything after the marker
            const altMatch = item.match(/__METADATA_SOURCE_URL__:(.+)/);
            if (altMatch && altMatch[1]) {
              // Remove trailing __ if present
              return altMatch[1].replace(/__$/, '');
            }
          }
        }
      }
      return null;
    };
    
    // Try multiple methods to get source_url (in priority order)
    return mappingByPosition.get(index) || 
           mappingByScenarioId.get(scenario.scenario_id || '') ||
           extractSourceUrlFromEvidence() ||
           (scenario as any).source_url || 
           auditData?.url || 
           '/';
  };

  const handleDownloadReport = () => {
  try { console.log('[CSV] Download started'); } catch {}
    // Generate comprehensive CSV report with page-based, issues-based, and found code
    const timestamp = new Date().toISOString().split("T")[0];
    const csvData: string[] = [];
    
    // Header Section
    const q = (v: any) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    csvData.push("QUANTIX ANALYTICS AUDIT REPORT");
    csvData.push(`Generated:,${q(new Date().toLocaleString())}`);
    csvData.push(`URL:,${q(auditData?.url || 'N/A')}`);
    csvData.push(`Health Score:,${auditData?.health_score ?? 0}/100`);
    csvData.push(`Status:,${q(auditData?.status_label || 'Unknown')}`);
    csvData.push(`Status Description:,${q(auditData?.status_description || 'N/A')}`);
    csvData.push("");

    // === SUMMARY SECTION ===
    csvData.push("=== AUDIT SUMMARY ===");
    csvData.push("Metric,Value");
    // csvData.push(`Total Scenarios,${auditData?.total_scenarios || 0}`);
    // csvData.push(`Passed Scenarios,${auditData?.passed_scenarios || 0}`);
    // csvData.push(`Failed Scenarios,${auditData?.failed_scenarios || 0}`);
    // csvData.push(`Warning Scenarios,${auditData?.warning_scenarios || 0}`);
    csvData.push(`Total Pages Scanned,${auditMetrics.totalPagesScanned}`);
    // csvData.push(`Scanning Time,${q(auditMetrics.scanningTime)}`);
    csvData.push(`Total Issues Found,${auditMetrics.totalIssuesFound}`);
    // csvData.push(`Tracking IDs (RSID),${q(auditMetrics.trackingIds)}`);
    // csvData.push(`Tags Detected,${auditMetrics.tagsDetected}`);
    // const es: any = (auditData as any)?.evidence_summary || {};
    // if (typeof es.active_tags_pages === 'number') {
    //   csvData.push(`Pages With Tags,${es.active_tags_pages}`);
    // }
    // csvData.push(`Active Tags,${auditMetrics.activeTags}`);
    // csvData.push(`Failed Tags,${auditMetrics.failedTags}`);
    // csvData.push(`Coverage Rate,${auditMetrics.coverageRate}%`);
    // csvData.push(`Data Quality,${auditMetrics.dataQuality}%`);
    // csvData.push(`Tag Load Speed,${auditMetrics.tagLoadSpeed}s`);
    // csvData.push(`Error Rate,${auditMetrics.errorRate}%`);
    // csvData.push("");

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
    scenarios.forEach((scenario, index) => {
      const srcUrl = getSourceUrlForScenario(scenario, index);
      const scenarioId = q(scenario.scenario_id || 'N/A');
      const scenarioTitle = q(scenario.scenario_title || '');
      const status = q(scenario.status || 'UNKNOWN');
      const details = q(scenario.details || '');
      const recommendation = q(scenario.recommendation || '');
      const evidenceCount = Array.isArray(scenario.evidence) ? scenario.evidence.length : 0;
      csvData.push(`${q(srcUrl)},${scenarioId},${scenarioTitle},${status},${details},${recommendation},${evidenceCount}`);
    });
    csvData.push("");
    
    // === ISSUES-BASED REPORT === (Category-level)
    csvData.push("=== ISSUES-BASED REPORT ===");
     csvData.push("Issue Category,Issue Description,Status,Page URL,Evidence,Recommendation,Scenario ID");
    categoryIssues.forEach((issue: any) => {
       const category = q(issue.tag || 'Other');
       const description = q(issue.issue || '');
       const status = q(issue.status || 'Issue');
       const page = q(issue.page || '/');
       const evidence = q(((issue as any).evidence || []).join('; '));
       const recommendation = q(((issue as any).recommendation || ''));
       const scenarioId = q((issue as any).scenarioId || 'N/A');
       csvData.push(`${category},${description},${status},${page},${evidence},${recommendation},${scenarioId}`);
     });
    csvData.push("");
    
    // === FOUND CODE / EVIDENCE DETAILS ===
    csvData.push("=== FOUND CODE AND EVIDENCE DETAILS ===");
    csvData.push("Scenario ID,Scenario Title,Status,Evidence Type,Found Code/Evidence");
    scenarios.forEach(scenario => {
      const scenarioId = q(scenario.scenario_id || 'N/A');
      const scenarioTitle = q(scenario.scenario_title || '');
      const status = q(scenario.status || 'UNKNOWN');
      if (Array.isArray(scenario.evidence) && scenario.evidence.length > 0) {
        scenario.evidence.forEach((ev) => {
          const evidenceType = ev.includes('http') ? 'URL' : 
                              ev.includes('script') ? 'Script' :
                              ev.includes('AppMeasurement') ? 'Analytics Code' :
                              ev.includes('RSID') ? 'RSID' :
                              ev.includes('form') ? 'Form Element' :
                              'Other';
          const foundCode = q(ev);
          csvData.push(`${scenarioId},${scenarioTitle},${status},${q(evidenceType)},${foundCode}`);
        });
      } else {
        csvData.push(`${scenarioId},${scenarioTitle},${status},${q('No Evidence')},${q('N/A')}`);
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
    
      // Create and download CSV with proper headers and encoding (use CRLF for Excel)
      try {
        const csvContent = csvData.join("\r\n");
        const BOM = "\uFEFF"; // UTF-8 BOM for Excel compatibility
        // Prepare filename and environment checks
        let host = 'site';
        try {
          if (auditData?.url) {
            const raw = auditData.url.startsWith('http') ? auditData.url : `https://${auditData.url}`;
            host = new URL(raw).hostname;
          }
        } catch (_) { host = 'site'; }
        const safeHost = host.replace(/[^a-z0-9.-]/gi, '-');
        const filename = `quantix-audit-${safeHost}-${timestamp}.csv`;

        const ua = navigator.userAgent || '';
        const needsDataUrl = typeof (document.createElement('a') as HTMLAnchorElement).download === 'undefined' || /iPad|iPhone|iPod/.test(ua);

        // IE/Legacy Edge support
        const navAny = navigator as any;
        if (navAny && typeof navAny.msSaveOrOpenBlob === 'function') {
          const blobIE = new Blob([BOM, csvContent], { type: 'text/csv;charset=utf-8' });
          navAny.msSaveOrOpenBlob(blobIE, filename);
          console.log('CSV downloaded via msSaveOrOpenBlob');
          return;
        }

        if (needsDataUrl) {
          // Fallback for Safari/iOS: open data URL (user may need to Save As)
          const dataUrl = 'data:text/csv;charset=utf-8,' + encodeURIComponent(BOM + csvContent);
          const win = window.open(dataUrl);
          if (!win) {
            // Last resort: set location
            window.location.href = dataUrl;
          }
          console.log('CSV opened via data URL fallback');
          return;
        }

        // Default path: Blob + ObjectURL download
        const blob = new Blob([BOM, csvContent], { type: 'text/csv;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        a.style.display = 'none';
        a.setAttribute('type', 'text/csv');
        document.body.appendChild(a);
        a.click();
        setTimeout(() => {
          try { URL.revokeObjectURL(url); } catch {}
          if (a && a.parentNode) a.parentNode.removeChild(a);
        }, 3000);
        console.log('CSV report downloaded successfully');
    } catch (err) {
        console.error('CSV generation/download failed, attempting data URL fallback...', err);
        try {
          const csvContent = csvData.join("\r\n");
          const BOM = "\uFEFF";
          const dataUrl = 'data:text/csv;charset=utf-8,' + encodeURIComponent(BOM + csvContent);
          const win = window.open(dataUrl);
          if (!win) window.location.href = dataUrl;
        } catch (err2) {
          console.error('CSV data URL fallback also failed:', err2);
        }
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

  const router = useRouter()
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
    
    // Button Click Tracking - Check FIRST to catch CTA tracking scenarios
    if (
      title.includes('button click') || 
      title.includes('click tracking') ||
      title.includes('link tracking parameters') ||
      title.includes('interaction') ||
      id.includes('cta_') ||
      id.includes('button_') ||
      id.includes('click_') ||
      (title.includes('button') && (title.includes('success') || title.includes('failure') || title.includes('tracking'))) ||
      (title.includes('link') && title.includes('tracking'))
    ) {
      return 'Button Click Tracking';
    }

    // 404 Error Tagging
    if (title.includes('404') || title.includes('error page') || id.includes('404') || title.includes('error page tagging')) {
      return '404 Error Tagging';
    }

    // Multiple Report Suite (aggregate any RSID/report suite checks)
    if (title.includes('report suite') || title.includes('rsid') || id.includes('rsid') || id.includes('report_suite') || title.includes('multiple report')) {
      return 'Multiple Report Suite';
    }

    // Scroll Depth
    if (title.includes('scroll') || id.includes('scroll') || title.includes('scroll depth')) {
      return 'Scroll Depth';
    }
    
    // Form Tracking (aggregate all form-related)
    if (
      title.includes('form') || id.includes('form') ||
      title.includes('form load') || id.includes('form_load') ||
      title.includes('form error') || id.includes('form_error') ||
      title.includes('form drop') || title.includes('abandon') || id.includes('form_drop') ||
      title.includes('form complete') || id.includes('form_complete') ||
      title.includes('form interaction') || id.includes('form_interaction')
    ) {
      return 'Form Tracking';
    }
    
    // Analytical code presence (formerly: Default analytics code presence in all pages)
    // This should be checked LAST as it's the default fallback
    if (
      title.includes('analytics code') ||
      title.includes('appmeasurement') ||
      title.includes('launch') ||
      title.includes('dtm') ||
      title.includes('tag manager') ||
      id.includes('analytics') ||
      title.includes('default analytics') ||
      title.includes('page name') || title.includes('pagename') || title.includes('page reporting') ||
      title.includes('spa') || title.includes('single page') || title.includes('virtual pageview')
    ) {
      return 'Analytical code presence';
    }

    // Default bucket
    return 'Analytical code presence';
  };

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

    (scenarios || []).forEach((s) => {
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
        category === 'Button Click Tracking'
          ? 'Button Click Analytics not tracked properly'
          : category === 'Form Tracking'
            ? 'Form Analytics not tracked properly'
            : category === 'Scroll Depth'
              ? 'Scroll Depth tracking not configured properly'
              : category === '404 Error Tagging'
                ? '404 Error page tagging not configured properly'
                : category === 'Multiple Report Suite'
                  ? 'Multiple report suite configuration issues'
                  : 'Analytics issues detected';

      return {
        category,
        iterations: data.iterations,
        groupStatus: worst,
        displayTitle,
      };
    });

    return groups;
  }, [scenarios, mapScenarioToCategory]);

  // NEW: Category-level issues for UI, include only categories that are not fully PASS
  const categoryIssues = React.useMemo(() => {
    return categoryGroups
      .filter(g => g.groupStatus !== 'PASS')
      .map(g => ({
        tag: g.category,
        issue: g.displayTitle,
        severity: g.groupStatus === 'FAIL' ? 'High' : g.groupStatus === 'WARN' ? 'Medium' : 'Low',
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
    
    (scenarios || []).forEach((s, index) => {
      const url = getSourceUrlForScenario(s, index);
      if (!byUrl[url]) byUrl[url] = [];
      byUrl[url].push(s);
    });

    const statusPriority: Record<string, number> = { FAIL: 3, WARN: 2, PASS: 1 };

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

        const urlForScenario = (s as any).source_url || url;
        const isTargetCategory = cat === 'Button Click Tracking' || cat === 'Scroll Depth';
        const detailsText = (s.details || '').toString();
        const looksAggregated = detailsText.includes('Aggregated ') && detailsText.includes('• Interaction:');

        if (isTargetCategory && looksAggregated) {
          // Expand aggregated block: each “• Interaction:” becomes one iteration row
          const lines = detailsText
            .split('\n')
            .map(l => l.trim())
            .filter(l => l.startsWith('• Interaction:'));

          if (lines.length > 0) {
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
        const statuses = data.iterations.map(i => i.status || 'UNKNOWN');
        const worst = statuses.reduce((acc, s) =>
          (statusPriority[s] ?? 0) > (statusPriority[acc] ?? 0) ? s : acc
        , 'PASS');

        const displayTitle =
          category === 'Button Click Tracking'
            ? 'Button Click Analytics not tracked properly'
            : category === 'Form Tracking'
              ? 'Form Analytics not tracked properly'
              : category === 'Scroll Depth'
                ? 'Scroll Depth tracking not configured properly'
                : category === '404 Error Tagging'
                  ? '404 Error page tagging not configured properly'
                  : category === 'Multiple Report Suite'
                    ? 'Multiple report suite configuration issues'
                    : 'Analytics issues detected';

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

    return groups;
  }, [scenarios, auditData, mapScenarioToCategory]);

  // Expand URL boxes
  const [expandedUrls, setExpandedUrls] = useState<Set<string>>(new Set());

  const toggleUrl = (url: string) => {
    const next = new Set(expandedUrls);
    if (next.has(url)) next.delete(url);
    else next.add(url);
    setExpandedUrls(next);
  };

  // Category normalization to group synonymous names
  const CATEGORY_ALIASES: Record<string, string> = {
    'scroll depth': 'Scroll Depth',
    'scroll tracking': 'Scroll Depth',
    'page interaction': 'Scroll Depth', // if backend uses this for scroll
    'button tracking': 'Button Click Tracking',
    'button click tracking': 'Button Click Tracking',
    'analytical code presence': 'Analytical code presence',
    'analytics code presence': 'Analytical code presence',
  };

  const normalizeCategoryName = (name?: string): string => {
    const key = String(name || '').trim().toLowerCase();
    return CATEGORY_ALIASES[key] || (name ? name.trim() : 'Other');
  };

  // Update issue categories dynamically based on urlGroups (count 1 per URL per category)
  const dynamicIssueCategories = React.useMemo(() => {
    // Count unique (url, normalized-category) occurrences across urlGroups
    const categoryCounts: Record<string, number> = {};

    urlGroups.forEach(ug => {
      const categoriesInUrl = new Set<string>();
      ug.categories.forEach(cat => {
        categoriesInUrl.add(normalizeCategoryName(cat.category));
      });
      categoriesInUrl.forEach(catName => {
        categoryCounts[catName] = (categoryCounts[catName] || 0) + 1;
      });
    });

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
      totalIssuesFound: categoryIssues.length || auditData?.failed_scenarios || 0,
      tagsDetected: evidenceSummary.tags_detected || technicalDetails.tags_detected || trackingIds.length,
      activeTags: evidenceSummary.active_tags || auditData?.passed_scenarios || 0,
      failedTags: evidenceSummary.failed_tags || auditData?.failed_scenarios || 0,
      coverageRate: evidenceSummary.coverage_rate || auditData?.health_score || 0,
      dataQuality: evidenceSummary.data_quality || auditData?.health_score || 0,
      tagLoadSpeed: evidenceSummary.tag_load_speed || 2.0,
      errorRate: evidenceSummary.error_rate || 0,
      trackingIds: trackingIds.length > 0 ? trackingIds.join(', ') : 'N/A'
    };
  }, [auditData, categoryIssues, trackingIds]);

  const filteredIssues =
    selectedCategory === "All" ? categoryIssues : categoryIssues.filter((issue) => issue.tag === selectedCategory)

  if (loading) {
    return (
      <div className="p-8">
        <div className="flex items-center justify-center py-12">
        <div className="text-center">
            <div className="mx-auto h-12 w-12 animate-spin rounded-full border-4 border-green-600 border-t-transparent"></div>
            <p className="mt-4 text-sm text-gray-600">Loading audit results...</p>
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
            <p className="mt-4 text-sm font-semibold text-gray-900">Error Loading Results</p>
            <p className="mt-2 text-sm text-gray-600">{error}</p>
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
            <p className="text-sm text-gray-600">Complete analysis of your website's analytics implementation</p>
            </div>
          <div className="flex gap-3">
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

                {/* Pagewise toggle disabled until per-page crawl data is surfaced in UI */}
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
              {/* Scanning Time - Commented out for future reuse */}
              {/* <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Scanning Time</span>
                <span className="text-lg font-bold text-gray-900">{auditMetrics.scanningTime}</span>
              </div> */}
              <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Total Issues Found</span>
                <span className="text-lg font-bold text-red-600">{auditMetrics.totalIssuesFound}</span>
            </div>
              {/* Tags Detected - Commented out for future reuse */}
              {/* <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Tags Detected</span>
                <span className="text-lg font-bold text-gray-900">{auditMetrics.tagsDetected}</span>
                </div> */}
              {/* Active Tags - Commented out for future reuse */}
              {/* <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Active Tags</span>
                <span className="text-lg font-bold text-green-600">{auditMetrics.activeTags}</span>
              </div> */}
              {/* Failed Tags - Commented out for future reuse */}
              {/* <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Failed Tags</span>
                <span className="text-lg font-bold text-red-600">{auditMetrics.failedTags}</span>
                </div> */}
              {/* Coverage Rate - Commented out for future reuse */}
              {/* <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Coverage Rate</span>
                <span className="text-lg font-bold text-green-600">{auditMetrics.coverageRate}%</span>
              </div> */}
              {/* Tracking ID (RSID) - Commented out for future reuse */}
              {/* <div className="flex items-center justify-between border-b border-gray-100 pb-3">
                <span className="text-sm text-gray-600">Tracking ID (RSID)</span>
                <span className="text-sm font-mono text-gray-900" title={auditMetrics.trackingIds}>
                  {auditMetrics.trackingIds.length > 30 ? `${auditMetrics.trackingIds.substring(0, 30)}...` : auditMetrics.trackingIds}
                </span>
              </div> */}
              <div className="flex items-center justify-between">
                <span className="text-sm text-gray-600">Last Audit</span>
                <span className="text-sm font-semibold text-gray-900">{formatAuditDate(auditData?.created_date || new Date().toISOString())}</span>
              </div>
            </CardContent>
          </Card>

          {/* Performance Metrics - Commented out for future reuse */}
          {/* <Card>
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
          </Card> */}
              </div>

        {/* Right Column - Main Content */}
        <div className="space-y-8">
          {/* Issues by Category */}
          <div>
            <h2 className="mb-1 text-xl font-bold text-gray-900">Analytical Issues by Category</h2>
            <p className="mb-4 text-sm text-gray-600">Each card shows the number of issues found in that category.</p>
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
                            <div className="flex items-baseline gap-2" title={`${category.count} ${category.count === 1 ? 'issue' : 'issues'} in ${category.name}`}>
                              <span className="text-lg font-bold text-gray-900">{category.count}</span>
                              <span className="text-sm text-gray-600">{category.count === 1 ? 'issue' : 'issues'}</span>
                            </div>
              </div>
              </div>
              </div>
            </CardContent>
          </Card>
                )
              })}
            </div>
        </div>

        {/* Issue List */}
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Issue List</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {urlGroups.length === 0 && (
              <div className="text-sm text-gray-500">Issues found across URLs.</div>
            )}

            {urlGroups.map((ug, uIdx) => (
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
                    {ug.categories.length} failing category(ies)
                  </div>
                </div>

                {/* URL content */}
                {expandedUrls.has(ug.url) && (
                  <div id={`url-box-${uIdx}`} className="divide-y divide-gray-100">
                    {ug.categories.length === 0 && (
                      <div className="px-4 py-3 text-sm text-gray-500">
                        No failing categories for this URL.
                      </div>
                    )}

                    {ug.categories.map((cat, cIdx) => {
                      return (
                        <div key={cat.category + '-' + cIdx} className="px-4 py-3">
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-3">
                              <Badge variant="outline" className="font-normal">
                                {cat.category}
                              </Badge>
                              <div className="text-sm font-semibold text-gray-900">{cat.displayTitle}</div>
                            </div>
                            <span className={cat.groupStatus === 'FAIL' ? 'text-red-600 text-sm font-semibold' : 'text-yellow-600 text-sm font-semibold'}>
                              {cat.groupStatus}
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
            </div>
            ))}
          </CardContent>
        </Card>

        {/* Recommendations Card */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="text-lg">Recommendations</CardTitle>
              <div className="flex items-center gap-3">
                {overallScore <= 50 && (
                  <>
                    <span className="text-sm text-gray-600">For new implementation</span>
                    <Button 
                      className="bg-gradient-to-r from-emerald-500 to-indigo-600 hover:from-emerald-600 hover:to-indigo-700 text-white"
                      onClick={() => {
                        router.push('/xdr');
                      }}
                    >
                      Design Now
                    </Button>
                  </>
                )}
                {overallScore > 50 && overallScore <= 80 && (
                  <Button 
                    className="bg-gradient-to-r from-emerald-500 to-indigo-600 hover:from-emerald-600 hover:to-indigo-700 text-white"
                    onClick={() => {
                      // Handle navigation or action for fix
                      console.log('Fix Now');
                    }}
                  >
                    Fix Now
                  </Button>
                )}
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="max-h-[240px] overflow-y-auto space-y-2 pr-2">
              {Array.isArray(auditData?.recommendations) && auditData!.recommendations.length > 0 ? (
                auditData!.recommendations.map((rec, idx) => (
                  <div key={idx} className="flex gap-3 rounded-lg border border-blue-200 bg-blue-50 p-2.5">
                    <CheckCircle className="h-5 w-5 flex-shrink-0 text-blue-600" />
                    <div className="text-sm text-blue-700">{rec}</div>
                  </div>
                ))
              ) : (
                <div className="text-sm text-gray-500">No recommendations available.</div>
              )}
            </div>
          </CardContent>
        </Card>

          {/* Overall View */}
          <div className="grid gap-8 lg:grid-cols-2">
              {/* Left Column */}
              <div className="space-y-6">
                {/* Log Data Analysis - Commented out for future reuse */}
        {/* <Card>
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
                      <span className="font-semibold text-gray-900">{typeof (auditData as any)?.technical_details?.total_events_tracked === 'number' ? (auditData as any).technical_details.total_events_tracked : 'N/A'}</span>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Data Quality Score</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">{auditMetrics.dataQuality}%</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                  </div>
                </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Missing Parameters</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">{(auditData as any)?.technical_details?.missing_parameters?.length || 0}</span>
                        <AlertTriangle className="h-4 w-4 text-yellow-600" />
                      </div>
                    </div>
                    <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Error Rate</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">{auditMetrics.errorRate}%</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
            </div>
          </CardContent>
        </Card> */}

                {/* Page Coverage - Moved from original position */}
                {/* <Card>
                  <CardHeader>
                    <CardTitle>Page Coverage</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {(() => {
                      const total = Number(auditMetrics.totalPagesScanned || 0);
                      const coveragePct = Number(auditMetrics.coverageRate || 0);
                      const es: any = (auditData as any)?.evidence_summary || {};
                      const pagesWithTags = typeof es.active_tags_pages === 'number'
                        ? Number(es.active_tags_pages)
                        : Math.round((total * coveragePct) / 100);
                      return (
                        <>
                          <div className="flex items-center justify-between">
                            <span className="text-sm text-gray-600">Total Pages Scanned</span>
                            <span className="font-semibold text-gray-900">{total}</span>
            </div>
                          <div className="flex items-center justify-between">
                            <span className="text-sm text-gray-600">Pages with Tags</span>
                            <span className="font-semibold text-gray-900">{pagesWithTags}</span>
              </div>
                          <div className="flex items-center justify-between">
                            <span className="text-sm text-gray-600">Coverage Rate</span>
                            <span className="font-semibold text-green-600">{coveragePct}%</span>
              </div>
                          <Progress value={coveragePct} className="mt-2" />
                        </>
                      );
                    })()}
                  </CardContent>
                </Card> */}


                {/* Analytics Configuration - Commented out for future reuse */}
          {/* <Card>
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
                      <Badge variant="outline">{(auditData as any).technical_details.analytics_tool}</Badge>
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
                        <span className="font-semibold text-gray-900">{(auditData as any).technical_details.custom_events}</span>
                </div>
            </CardContent>
          </Card> */}

                {/* Removed mock Issues Found block (details are shown in the table above) */}
              </div>

               {/* Right Column */}
               <div className="space-y-6">

                {/* Tag Integration Status - Commented out for future reuse */}
                {/* <Card>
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
                      <span className="font-semibold text-gray-900">{auditMetrics.tagsDetected}</span>
                    </div> */}
                    {/* Active Tags - Commented out for future reuse */}
                    {/* <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Active Tags</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">{auditMetrics.activeTags}</span>
                        <CheckCircle className="h-4 w-4 text-green-600" />
                      </div>
                    </div> */}
                    {/* Failed Tags - Commented out for future reuse */}
                    {/* <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Failed Tags</span>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-gray-900">{auditMetrics.failedTags}</span>
                        <XCircle className="h-4 w-4 text-red-600" />
                      </div>
                    </div> */}
                    {/* Tag Manager - Commented out as part of Tag Integration Status Card */}
                    {/* <div className="flex items-center justify-between">
                      <span className="text-sm text-gray-600">Tag Manager</span>
                      <Badge variant="outline">{auditMetrics.tagsDetected > 0 ? 'Detected' : 'Unknown'}</Badge>
                    </div>
                  </CardContent>
                </Card> */}

                {/* Category Scores - Commented out for future reuse */}
                {/* <Card>
                  <CardHeader>
                    <CardTitle>Category Scores</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {(() => {
                      const scores = (auditData as any)?.evidence_summary?.category_scores || {}
                      const entries = Object.entries(scores)
                      if (!entries.length) return <div className="text-sm text-gray-500">No category scores available.</div>
                      return entries.map(([name, score]) => (
                        <div key={name}>
                          <div className="mb-2 flex items-center justify-between">
                            <span className="text-sm text-gray-600">{name}</span>
                            <span className="text-sm font-semibold text-gray-900">{Number(score)}%</span>
              </div>
                          <Progress value={Number(score)} className="h-2" />
            </div>
                      ))
                    })()}
                  </CardContent>
                </Card> */}


                {/* Page Coverage - Old position, commented out for future reuse */}
                {/* <Card>
                  <CardHeader>
                    <CardTitle>Page Coverage</CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    {(() => {
                      const total = Number(auditMetrics.totalPagesScanned || 0);
                      const coveragePct = Number(auditMetrics.coverageRate || 0);
                      const es: any = (auditData as any)?.evidence_summary || {};
                      const pagesWithTags = typeof es.active_tags_pages === 'number'
                        ? Number(es.active_tags_pages)
                        : Math.round((total * coveragePct) / 100);
                      return (
                        <>
                          <div className="flex items-center justify-between">
                            <span className="text-sm text-gray-600">Total Pages Scanned</span>
                            <span className="font-semibold text-gray-900">{total}</span>
            </div>
                          <div className="flex items-center justify-between">
                            <span className="text-sm text-gray-600">Pages with Tags</span>
                            <span className="font-semibold text-gray-900">{pagesWithTags}</span>
              </div>
                          <div className="flex items-center justify-between">
                            <span className="text-sm text-gray-600">Coverage Rate</span>
                            <span className="font-semibold text-green-600">{coveragePct}%</span>
              </div>
                          <Progress value={coveragePct} className="mt-2" />
                        </>
                      );
                    })()}
                  </CardContent>
                </Card> */}
              </div>
            </div>
          </div>
      </div>

    </div>
  )
}
