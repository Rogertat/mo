"use client"

import { useState, useEffect } from "react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Globe, Tag, AlertTriangle, TrendingUp, RefreshCw, FileDown, ScrollText, Search, CheckCircle, Clock, XCircle, ArrowUpDown, ArrowUp, ArrowDown } from "lucide-react"
import { AnalyticsPresenceAudit } from "./analytics-presence-audit"
import { AuditApiService, AnalyticsPresenceScenario, AnalyticsPresenceAuditSummary } from "@/lib/audit-api"

interface AuditDashboardProps {
  onStartAudit: (projectName?: string) => void
  projectId?: number
  projectName?: string
  projects?: any[]
}

// Removed hardcoded auditProjects - now using real data from API

export function AuditDashboard({ onStartAudit, projectId, projectName, projects = [] }: AuditDashboardProps) {
  const [summary, setSummary] = useState<AnalyticsPresenceAuditSummary | null>(null)
  const [loadingSummary, setLoadingSummary] = useState(true)
  const [errorSummary, setErrorSummary] = useState<string | null>(null)
  const [platformFilter, setPlatformFilter] = useState<string>("all")
  const [statusFilter, setStatusFilter] = useState<string>("all-status")
  const [healthSort, setHealthSort] = useState<"none" | "asc" | "desc">("none")

  useEffect(() => {
    loadSummary()
  }, [])

  const loadSummary = async () => {
    try {
      setLoadingSummary(true)
      setErrorSummary(null)
      const summaryData = await AuditApiService.getAuditSummary()
      setSummary(summaryData)
    } catch (err) {
      console.error("Error loading audit summary:", err)
      setErrorSummary("Failed to load audit summary.")
    } finally {
      setLoadingSummary(false)
    }
  }

  const getHealthColor = (score: number) => {
    if (score >= 80) return "text-green-600"
    if (score >= 60) return "text-yellow-600"
    return "text-red-600"
  }

  const getHealthBadge = (score: number) => {
    if (score >= 80) return "Good"
    if (score >= 60) return "Moderate"
    return "Poor"
  }

  const getStatusColor = (status: string) => {
    // Only handle the 4 clean UI status values
    if (status === "Completed") return "bg-green-100 text-green-700"
    if (status === "Cancelled") return "bg-orange-100 text-orange-700"
    if (status === "Failed") return "bg-red-100 text-red-700"
    if (status === "Yet to start") return "bg-gray-100 text-gray-700"
    return "bg-gray-100 text-gray-700" // Default fallback
  }

  // Filter projects based on selected filters
  const getFilteredProjects = () => {
    const filtered = projects.filter(project => {
      // Platform filter
      const platformMatch = platformFilter === "all" || 
        (platformFilter === "web" && (project.project_platform === "Web" || !project.project_platform)) ||
        (platformFilter === "mobile" && project.project_platform === "Mobile")
      
      // Status filter
      const projectStatus = project.latest_status || 'Yet to start'
      const statusMatch = statusFilter === "all-status" ||
        (statusFilter === "completed" && projectStatus === "Completed") ||
        (statusFilter === "yet-to-start" && projectStatus === "Yet to start") ||
        (statusFilter === "cancelled" && projectStatus === "Cancelled")
      
      return platformMatch && statusMatch
    })

    if (healthSort === "none") return filtered

    const getHealthScore = (p: any) => {
      const hasAuditData = p.latest_status && p.latest_status !== 'Yet to start'
      if (!hasAuditData) return -1 // ensure non-audited sink to bottom
      const score = Number(p.latest_health_score ?? p.xdr_status ?? -1)
      return Number.isFinite(score) ? score : -1
    }

    const sorted = [...filtered].sort((a, b) => {
      const sa = getHealthScore(a)
      const sb = getHealthScore(b)
      if (sa === -1 && sb === -1) return 0
      if (sa === -1) return 1 // a to bottom
      if (sb === -1) return -1 // b to bottom
      return healthSort === 'asc' ? sa - sb : sb - sa
    })

    return sorted
  }

  const handleDownloadProjectReport = async (project: any) => {
    try {
      // Get project audits
      const projectAudits = await AuditApiService.getProjectAudits(project.id)
      
      if (projectAudits.audits.length === 0) {
        alert("No audit data available for this project")
        return
      }

      // Get the latest audit
      const latestAudit = projectAudits.audits[0]
      
      // Get scenarios for the latest audit
      const scenarios = await AuditApiService.getAuditScenarios(latestAudit.id)

      // Generate CSV report using the same logic as Result page
      const timestamp = new Date().toISOString().split("T")[0];
      const csvData: string[] = [];
      
      // Helper function for CSV escaping
      const q = (v: any) => `"${String(v ?? '').replace(/"/g, '""')}"`;
      
      // Header Section
      csvData.push("QUANTIX ANALYTICS AUDIT REPORT");
      csvData.push(`Generated:,${q(new Date().toLocaleString())}`);
      csvData.push(`URL:,${q(latestAudit.url || 'N/A')}`);
      csvData.push(`Health Score:,${latestAudit.health_score ?? 0}/100`);
      csvData.push(`Status:,${q(latestAudit.overall_status || 'Unknown')}`);
      csvData.push(`Status Description:,${q(latestAudit.recommendations?.[0] || 'N/A')}`);
      csvData.push("");
      
      // === SUMMARY SECTION ===
      csvData.push("=== AUDIT SUMMARY ===");
      csvData.push("Metric,Value");
      csvData.push(`Total Scenarios,${latestAudit.total_scenarios || 0}`);
      csvData.push(`Passed Scenarios,${latestAudit.passed_scenarios || 0}`);
      csvData.push(`Failed Scenarios,${latestAudit.failed_scenarios || 0}`);
      csvData.push(`Warning Scenarios,${latestAudit.warning_scenarios || 0}`);
      csvData.push(`Total Pages Scanned,1`); // Single page audit
      csvData.push(`Scanning Time,N/A`);
      csvData.push(`Total Issues Found,${scenarios.length}`);
      csvData.push(`Tracking IDs (RSID),${q('N/A')}`);
      csvData.push(`Tags Detected,${q(latestAudit.evidence_summary?.tags_detected || 'N/A')}`);
      csvData.push("");
      
      // === PAGE-BASED REPORT ===
      csvData.push("=== PAGE-BASED AUDIT RESULTS ===");
      csvData.push("Page URL,Scenario ID,Scenario Title,Status,Details,Recommendation,Evidence Count");
      scenarios.forEach(scenario => {
        const srcUrl = latestAudit.url || '/';
        const scenarioId = q(scenario.scenario_id || 'N/A');
        const scenarioTitle = q(scenario.scenario_title || '');
        const status = q(scenario.status || 'UNKNOWN');
        const details = q(scenario.details || '');
        const recommendation = q(scenario.recommendation || '');
        const evidenceCount = Array.isArray(scenario.evidence) ? scenario.evidence.length : 0;
        csvData.push(`${q(srcUrl)},${scenarioId},${scenarioTitle},${status},${details},${recommendation},${evidenceCount}`);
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
      if (latestAudit.recommendations && latestAudit.recommendations.length > 0) {
        latestAudit.recommendations.forEach((rec, index) => {
          csvData.push(`${q(`High`)},"${q(rec)}"`);
        });
      } else {
        csvData.push(`${q('N/A')},${q('No specific recommendations available')}`);
      }
      
      // Create and download CSV file
      const csvContent = csvData.join("\r\n");
      const BOM = "\uFEFF"; // UTF-8 BOM for Excel compatibility
      
      // Prepare filename
      let host = 'site';
      try {
        if (latestAudit.url) {
          const raw = latestAudit.url.startsWith('http') ? latestAudit.url : `https://${latestAudit.url}`;
          host = new URL(raw).hostname;
        }
      } catch (_) { host = 'site'; }
      const safeHost = host.replace(/[^a-z0-9.-]/gi, '-');
      const filename = `quantix-audit-${safeHost}-${timestamp}.csv`;

      // Create and download
      const blob = new Blob([BOM, csvContent], { type: 'text/csv;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = filename;
      link.style.display = 'none';
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      URL.revokeObjectURL(url);
      
      console.log("CSV report downloaded successfully");
    } catch (error) {
      console.error("Error downloading project report:", error)
      alert("Failed to download project report")
    }
  }

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-gray-900 mb-2">Adobe Analytics Audit Dashboard</h1>
        <p className="text-gray-600">
          Comprehensive Adobe Analytics presence detection and validation. Analyze, validate, and optimize your Adobe Analytics implementation across your website.
        </p>
      </div>

          {/* Main dashboard content */}
          <div className="space-y-6">

      {/* Summary Stats */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-green-100 rounded-lg">
                <CheckCircle className="h-6 w-6 text-green-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Completed</p>
                <p className="text-2xl font-bold text-gray-900">
                  {projects.filter(project => project.latest_status === 'Completed').length}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-gray-100 rounded-lg">
                <Clock className="h-6 w-6 text-gray-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Yet to start</p>
                <p className="text-2xl font-bold text-gray-900">
                  {projects.filter(project => project.latest_status === 'Yet to start').length}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-orange-100 rounded-lg">
                <XCircle className="h-6 w-6 text-orange-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Cancelled</p>
                <p className="text-2xl font-bold text-gray-900">
                  {projects.filter(project => project.latest_status === 'Cancelled').length}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-red-100 rounded-lg">
                <AlertTriangle className="h-6 w-6 text-red-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Action needed</p>
                <p className="text-2xl font-bold text-gray-900">
                  {projects.filter(project => 
                    project.latest_status === 'Completed' && 
                    project.latest_health_score < 60
                  ).length}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Audit Score - Commented out for future reuse */}
        {/* <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-purple-100 rounded-lg">
                <TrendingUp className="h-6 w-6 text-purple-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Audit Score</p>
                <p className="text-2xl font-bold text-gray-900">
                  {loadingSummary ? "..." : `${Math.round(summary?.average_health_score || 0)}%`}
                </p>
              </div>
            </div>
          </CardContent>
        </Card> */}
      </div>

      {/* Audit Insights - Commented out for future reuse */}
      {/* <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Top Issues</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {loadingSummary ? (
                <li className="flex items-start gap-2">
                  <span className="text-gray-500 mt-1">•</span>
                  <span className="text-sm text-gray-500">Loading...</span>
                </li>
              ) : summary?.most_common_issues?.slice(0, 3).map((issue: string, index: number) => (
                <li key={index} className="flex items-start gap-2">
                  <span className="text-red-500 mt-1">•</span>
                  <span className="text-sm text-gray-700">{issue}</span>
                </li>
              )) || (
                <li className="flex items-start gap-2">
                  <span className="text-gray-500 mt-1">•</span>
                  <span className="text-sm text-gray-500">No issues found</span>
                </li>
              )}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Quick Fix Recommendations</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {loadingSummary ? (
                <li className="flex items-start gap-2">
                  <span className="text-gray-500 mt-1">•</span>
                  <span className="text-sm text-gray-500">Loading...</span>
                </li>
              ) : summary?.recent_audits?.[0]?.recommendations?.slice(0, 3).map((rec: string, index: number) => (
                <li key={index} className="flex items-start gap-2">
                  <span className="text-green-500 mt-1">✓</span>
                  <span className="text-sm text-gray-700">{rec}</span>
                </li>
              )) || (
                <li className="flex items-start gap-2">
                  <span className="text-gray-500 mt-1">•</span>
                  <span className="text-sm text-gray-500">No recommendations available</span>
                </li>
              )}
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Recent Improvements</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-3">
              <div>
                <div className="flex justify-between text-sm mb-1">
                  <span className="text-gray-600">Last Audit</span>
                  <span className="font-semibold">78%</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-gray-600">Current Audit</span>
                  <span className="font-semibold text-green-600">82%</span>
                </div>
              </div>
              <div className="pt-2 border-t">
                <p className="text-sm text-green-600 font-medium">+4% improvement</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div> */}

      {/* Projects Table */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div>
              <CardTitle>Projects Audit Results</CardTitle>
              <CardDescription>Detailed audit results for all your websites</CardDescription>
            </div>
            <div className="flex gap-2">
              <Select value={platformFilter} onValueChange={setPlatformFilter}>
                <SelectTrigger className="w-[180px]">
                  <SelectValue placeholder="Filter by Platform" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Platforms</SelectItem>
                  <SelectItem value="web">Web</SelectItem>
                  <SelectItem value="mobile">Mobile</SelectItem>
                </SelectContent>
              </Select>
              <Select value={statusFilter} onValueChange={setStatusFilter}>
                <SelectTrigger className="w-[180px]">
                  <SelectValue placeholder="Filter by Status" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all-status">All Status</SelectItem>
                  <SelectItem value="completed">Completed</SelectItem>
                  <SelectItem value="yet-to-start">Yet to start</SelectItem>
                  <SelectItem value="cancelled">Cancelled</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Website / Project Name</TableHead>
                <TableHead>Analytics Tool</TableHead>
                <TableHead>Platform</TableHead>
                <TableHead>Audit Date</TableHead>
              <TableHead>
                <button
                  type="button"
                  className="inline-flex items-center gap-1 text-left"
                  onClick={() => setHealthSort(prev => prev === 'none' ? 'desc' : prev === 'desc' ? 'asc' : 'none')}
                  title="Sort by Tag Health"
                >
                  Tag Health
                  {healthSort === 'none' && (
                    <ArrowUpDown className="ml-1 h-4 w-4 text-gray-400" />
                  )}
                  {healthSort === 'asc' && (
                    <ArrowUp className="ml-1 h-4 w-4 text-gray-600" />
                  )}
                  {healthSort === 'desc' && (
                    <ArrowDown className="ml-1 h-4 w-4 text-gray-600" />
                  )}
                </button>
              </TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(() => {
                const filteredProjects = getFilteredProjects()
                return filteredProjects.length > 0 ? (
                  filteredProjects.map((project) => (
                  <TableRow key={project.id || project.title}>
                    <TableCell className="font-medium">{project.title || project.project_name}</TableCell>
                    <TableCell>{project.project_analytics_tool || 'Not specified'}</TableCell>
                    <TableCell>{project.project_platform || 'Web'}</TableCell>
                    <TableCell>{project.created_date ? new Date(project.created_date).toLocaleDateString() : 'N/A'}</TableCell>
                    <TableCell>
                      {(() => {
                        const score = Number(project.latest_health_score ?? project.xdr_status ?? 0)
                        const hasAuditData = project.latest_status && project.latest_status !== 'Yet to start'
                        
                        if (!hasAuditData) {
                          return (
                            <span className="font-semibold text-gray-500">
                              --
                            </span>
                          )
                        }
                        
                        return (
                          <span className={`font-semibold ${getHealthColor(score)}`}>
                            {getHealthBadge(score)} ({score}%)
                          </span>
                        )
                      })()}
                    </TableCell>
                    <TableCell>
                      <Badge className={getStatusColor((project.latest_status || 'Yet to start').toString())} variant="secondary">
                        {(project.latest_status || 'Yet to start').toString()}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <div className="flex gap-2">
                        <Button 
                          size="sm" 
                          variant="outline" 
                          className="w-[120px] justify-center"
                          onClick={() => onStartAudit(project.title || project.project_name)}
                        >
                          <RefreshCw className="h-4 w-4 mr-1" />
                          {project.latest_status === 'Yet to start' ? 'Audit' : 'Re-Audit'}
                        </Button>
                        <Button 
                          size="sm" 
                          variant="outline"
                          className={`w-[120px] justify-center ${
                            project.latest_status === 'Yet to start' 
                              ? 'opacity-50 cursor-not-allowed' 
                              : 'hover:bg-gray-50'
                          }`}
                          disabled={project.latest_status === 'Yet to start'}
                          onClick={() => handleDownloadProjectReport(project)}
                          title={project.latest_status === 'Yet to start' ? 'No audit data available to download' : 'Download audit report'}
                        >
                          <FileDown className="h-4 w-4 mr-1" />
                          Download
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))
              ) : (
                <TableRow>
                  <TableCell colSpan={7} className="text-center py-8">
                    <div className="flex flex-col items-center gap-2">
                      <Search className="h-8 w-8 text-gray-400" />
                      <p className="text-gray-500">
                        {projects.length === 0 
                          ? "No projects found" 
                          : "No projects match the selected filters"
                        }
                      </p>
                      <p className="text-sm text-gray-400">
                        {projects.length === 0 
                          ? "Projects will appear here once they are loaded" 
                          : "Try adjusting your filter criteria"
                        }
                      </p>
                    </div>
                  </TableCell>
                </TableRow>
                )
              })()}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
          </div>
    </div>
  )
}
