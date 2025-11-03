"use client"

import { useState, useEffect } from "react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Globe, Tag, AlertTriangle, TrendingUp, RefreshCw, FileDown, ScrollText, Search, CheckCircle, Clock, XCircle, ArrowUpDown, ArrowUp, ArrowDown, ChevronDown } from "lucide-react"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { AnalyticsPresenceAudit } from "./analytics-presence-audit"
import { AuditApiService, AnalyticsPresenceScenario, AnalyticsPresenceAuditSummary } from "@/lib/audit-api"
import {
  transformAuditData,
  generateCSVReport,
  generateXLSXReport,
  generatePDFReport,
  downloadFile,
  generateFilename,
} from "@/lib/audit-export-utils"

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
    // Handle all status values including In Progress
    if (status === "Completed") return "bg-green-100 text-green-700 hover:!bg-green-100"
    if (status === "In Progress") return "bg-blue-100 text-blue-700 hover:!bg-blue-100"
    if (status === "Cancelled") return "bg-orange-100 text-orange-700 hover:!bg-orange-100"
    if (status === "Failed") return "bg-red-100 text-red-700 hover:!bg-red-100"
    if (status === "Yet to start") return "bg-gray-100 text-gray-700 hover:!bg-gray-100"
    return "bg-gray-100 text-gray-700 hover:!bg-gray-100" // Default fallback
  }

  // Filter projects based on selected filters
  const getFilteredProjects = () => {
    const filtered = projects.filter(project => {
      // Only show projects with production URLs
      if (!project.project_domain_url) {
        return false
      }
      
      // Platform filter
      const platformMatch = platformFilter === "all" || 
        (platformFilter === "web" && (project.project_platform === "Web" || !project.project_platform)) ||
        (platformFilter === "mobile" && project.project_platform === "Mobile")
      
      // Status filter
      const projectStatus = project.latest_status || 'Yet to start'
      const statusMatch = statusFilter === "all-status" ||
        (statusFilter === "completed" && projectStatus === "Completed") ||
        (statusFilter === "yet-to-start" && projectStatus === "Yet to start") ||
        (statusFilter === "in-progress" && projectStatus === "In Progress") ||
        (statusFilter === "cancelled" && projectStatus === "Cancelled") ||
        (statusFilter === "failed" && projectStatus === "Failed")
      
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

  const handleDownloadProjectReport = async (project: any, format: 'csv' | 'xlsx' | 'pdf' = 'csv') => {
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

      // Transform audit data to unified format
      // Dashboard doesn't have categoryIssues like the results page, so we'll use empty array
      // and getSourceUrlForScenario is simple (just uses audit URL)
      const getSourceUrlForScenario = (scenario: any, index: number) => latestAudit.url || '/';
      const categoryIssues: any[] = []; // Dashboard doesn't have category-level issues

      const exportData = transformAuditData(
        latestAudit,
        scenarios,
        categoryIssues,
        getSourceUrlForScenario,
        1, // Single page audit for dashboard
        scenarios.length // Total issues found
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
      const filename = generateFilename(latestAudit.url || '', format);

      // Download file
      downloadFile(blob, filename);
      
      console.log(`${format.toUpperCase()} report downloaded successfully`);
    } catch (error) {
      console.error(`Error generating ${format.toUpperCase()} report:`, error);
      alert(`Failed to download ${format.toUpperCase()} report`);
    }
  }

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-gray-900 mb-2">Analytics Audit Dashboard</h1>
        <p className="text-gray-600">
          Comprehensive Analytics presence detection and validation. Analyze, validate, and optimize your Analytics implementation across your website.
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
                  <TableRow 
                    key={project.id || project.title}
                    className="cursor-pointer hover:bg-gray-50"
                    onClick={() => {
                      // Navigate to environment details page with project ID
                      window.location.href = `/audit/environments?projectId=${project.id}`
                    }}
                  >
                    <TableCell className="font-medium">{project.title || project.project_name}</TableCell>
                    <TableCell>{project.project_analytics_tool || 'Not specified'}</TableCell>
                    <TableCell>{project.project_platform || 'Web'}</TableCell>
                    <TableCell>{project.created_date ? new Date(project.created_date).toLocaleDateString() : 'N/A'}</TableCell>
                    <TableCell>
                      {(() => {
                        const status = project.latest_status || 'Yet to start'
                        
                        // Show "--" if no health score available (either no audit or new project with in-progress audit)
                        if (project.latest_health_score === undefined || project.latest_health_score === null) {
                          return (
                            <span className="font-semibold text-gray-500">
                              --
                            </span>
                          )
                        }
                        
                        // Show health score for completed audits or re-audits (with previous completed audit)
                        const score = Number(project.latest_health_score ?? 0)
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
                      <div className="flex gap-2" onClick={(e) => e.stopPropagation()}>
                        <Button 
                          size="sm" 
                          variant="outline" 
                          className="w-[120px] justify-center"
                          onClick={(e) => {
                            e.stopPropagation()
                            onStartAudit(project.title || project.project_name)
                          }}
                        >
                          <RefreshCw className="h-4 w-4 mr-1" />
                          {project.latest_status === 'Yet to start' ? 'Audit' : 'Re-Audit'}
                        </Button>
                        <DropdownMenu>
                          <DropdownMenuTrigger asChild>
                            <Button 
                              size="sm" 
                              variant="outline"
                              className={`w-[120px] justify-center gap-1 ${
                                project.latest_status === 'Yet to start' 
                                  ? 'opacity-50 cursor-not-allowed' 
                                  : 'hover:bg-gray-50'
                              }`}
                              disabled={project.latest_status === 'Yet to start'}
                              title={project.latest_status === 'Yet to start' ? 'No audit data available to download' : 'Download audit report'}
                            >
                              <FileDown className="h-4 w-4" />
                              Download
                              <ChevronDown className="h-3 w-3" />
                            </Button>
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            <DropdownMenuItem onClick={() => handleDownloadProjectReport(project, 'csv')}>
                              <FileDown className="mr-2 h-4 w-4" />
                              Download as CSV
                            </DropdownMenuItem>
                            <DropdownMenuItem onClick={() => handleDownloadProjectReport(project, 'xlsx')}>
                              <FileDown className="mr-2 h-4 w-4" />
                              Download as Excel (XLSX)
                            </DropdownMenuItem>
                            <DropdownMenuItem onClick={() => handleDownloadProjectReport(project, 'pdf')}>
                              <FileDown className="mr-2 h-4 w-4" />
                              Download as PDF
                            </DropdownMenuItem>
                          </DropdownMenuContent>
                        </DropdownMenu>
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
