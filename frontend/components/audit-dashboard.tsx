"use client"

import { useState, useEffect } from "react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Globe, Tag, AlertTriangle, TrendingUp, RefreshCw, FileDown, ScrollText, Search, CheckCircle, Clock, XCircle, ArrowUpDown, ArrowUp, ArrowDown, ChevronDown, X, Plus, ChevronRight, ChevronDown as ChevronDownIcon, Eye } from "lucide-react"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { AddDevTestUrlsDialog } from "./add-dev-test-urls-dialog"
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
import { ProjectPagination } from "@/components/project-pagination"

interface AuditDashboardProps {
  onStartAudit: (projectName?: string, url?: string) => void
  projectId?: number
  projectName?: string
  projects?: any[]
  onProjectRefresh?: () => void
}

// Removed hardcoded auditProjects - now using real data from API

export function AuditDashboard({ onStartAudit, projectId, projectName, projects = [], onProjectRefresh }: AuditDashboardProps) {
  const [summary, setSummary] = useState<AnalyticsPresenceAuditSummary | null>(null)
  const [loadingSummary, setLoadingSummary] = useState(true)
  const [errorSummary, setErrorSummary] = useState<string | null>(null)
  const [platformFilter, setPlatformFilter] = useState<string>("all")
  const [statusFilter, setStatusFilter] = useState<string>("all-status")
  const [actionNeededFilter, setActionNeededFilter] = useState<boolean>(false)
  const [healthSort, setHealthSort] = useState<"none" | "asc" | "desc">("none")
  const [cancellingAudit, setCancellingAudit] = useState<string | null>(null)
  const [showCancelDialog, setShowCancelDialog] = useState<boolean>(false)
  const [projectToCancel, setProjectToCancel] = useState<any | null>(null)
  const [showDevTestUrlsDialog, setShowDevTestUrlsDialog] = useState<boolean>(false)
  const [projectForUrls, setProjectForUrls] = useState<any | null>(null)
  const [expandedProjects, setExpandedProjects] = useState<Set<number>>(new Set())
  const [currentPage, setCurrentPage] = useState<number>(1)
  const [pageSize, setPageSize] = useState<number>(10)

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
      
      // Handle "Action needed" filter (Completed projects with health_score < 60)
      if (actionNeededFilter) {
        const actionNeededMatch = projectStatus === 'Completed' && 
          project.latest_health_score !== undefined && 
          project.latest_health_score !== null && 
          project.latest_health_score < 60
        return platformMatch && actionNeededMatch
      }
      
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

  // Get paginated projects
  const getPaginatedProjects = () => {
    const filtered = getFilteredProjects()
    const startIndex = (currentPage - 1) * pageSize
    const endIndex = startIndex + pageSize
    return filtered.slice(startIndex, endIndex)
  }

  // Reset to first page when filters change
  useEffect(() => {
    setCurrentPage(1)
  }, [platformFilter, statusFilter, actionNeededFilter, healthSort])

  // Check if any audit is currently in progress
  const hasInProgressAudit = () => {
    return projects.some((p: any) => p.latest_status === 'In Progress')
  }

  // Handle cancel audit click - show dialog
  const handleCancelAuditClick = (project: any, e: React.MouseEvent) => {
    e.stopPropagation()
    setProjectToCancel(project)
    setShowCancelDialog(true)
  }

  // Handle add/edit dev/test URLs click
  const handleAddDevTestUrlsClick = (project: any, e: React.MouseEvent) => {
    e.stopPropagation()
    setProjectForUrls(project)
    setShowDevTestUrlsDialog(true)
  }

  // Handle dev/test URLs dialog success
  const handleDevTestUrlsSuccess = () => {
    if (onProjectRefresh) {
      onProjectRefresh()
    }
  }

  // Toggle project expansion
  const toggleProjectExpansion = (projectId: number, e: React.MouseEvent) => {
    e.stopPropagation()
    setExpandedProjects(prev => {
      const newSet = new Set(prev)
      if (newSet.has(projectId)) {
        newSet.delete(projectId)
      } else {
        newSet.add(projectId)
      }
      return newSet
    })
  }

  // Handle cancel dialog close
  const handleCancelDialogClose = () => {
    setShowCancelDialog(false)
    setProjectToCancel(null)
  }

  // Handle cancel audit confirmation
  const handleCancelAuditConfirm = async () => {
    if (!projectToCancel) {
      setShowCancelDialog(false)
      return
    }

    const project = projectToCancel
    setShowCancelDialog(false)
    
    // Try to get audit_session_id from project, or fetch it if missing
    let auditSessionId = project.latest_audit_session_id
    
    // If session ID is missing, try to fetch it from the project's audits
    if (!auditSessionId && project.id) {
      try {
        console.log('⚠️ Session ID not found, fetching project audits for project:', project.id)
        const projectAudits = await AuditApiService.getProjectAudits(project.id)
        const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : []
        
        // Find the latest audit with RUNNING status
        const runningAudit = audits.find((audit: any) => {
          const status = audit.overall_status?.toUpperCase()
          return (status === 'RUNNING' || status === 'IN PROGRESS') && audit.audit_session_id
        })
        
        if (runningAudit?.audit_session_id) {
          auditSessionId = runningAudit.audit_session_id
          console.log('✅ Found audit session ID:', auditSessionId)
        } else {
          console.error('❌ No running audit found with session ID for project:', project.id, audits)
        }
      } catch (error) {
        console.error('❌ Error fetching project audits:', error)
      }
    }
    
    if (!auditSessionId) {
      console.error('❌ No audit session ID found for project:', {
        projectId: project.id,
        projectName: project.title || project.project_name,
        latestStatus: project.latest_status,
        latestAuditSessionId: project.latest_audit_session_id
      })
      alert('Cannot cancel audit: session ID not found. The audit may have already completed or been cancelled.')
      setProjectToCancel(null)
      return
    }

    try {
      setCancellingAudit(auditSessionId)
      console.log('🛑 Cancelling audit with session ID:', auditSessionId)
      
      const cancelResponse = await AuditApiService.cancelAudit(auditSessionId)
      console.log('✅ Cancel audit response:', cancelResponse)
      
      // Refresh projects to show updated status
      if (onProjectRefresh) {
        onProjectRefresh()
      }
    } catch (error: any) {
      console.error('❌ Error cancelling audit:', error)
      const errorMessage = error?.message || 'Failed to cancel audit'
      alert(`Failed to cancel audit: ${errorMessage}`)
    } finally {
      setCancellingAudit(null)
      setProjectToCancel(null)
    }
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
        <Card 
          className={`cursor-pointer transition-all hover:shadow-md ${
            statusFilter === 'completed' && !actionNeededFilter ? 'ring-2 ring-green-500' : ''
          }`}
          onClick={() => {
            // Toggle: if already active, clear filter; otherwise set it
            if (statusFilter === 'completed' && !actionNeededFilter) {
              setStatusFilter('all-status')
            } else {
              setStatusFilter('completed')
              setActionNeededFilter(false)
            }
          }}
        >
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

        <Card 
          className={`cursor-pointer transition-all hover:shadow-md ${
            statusFilter === 'yet-to-start' && !actionNeededFilter ? 'ring-2 ring-gray-500' : ''
          }`}
          onClick={() => {
            // Toggle: if already active, clear filter; otherwise set it
            if (statusFilter === 'yet-to-start' && !actionNeededFilter) {
              setStatusFilter('all-status')
            } else {
              setStatusFilter('yet-to-start')
              setActionNeededFilter(false)
            }
          }}
        >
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

        <Card 
          className={`cursor-pointer transition-all hover:shadow-md ${
            statusFilter === 'cancelled' && !actionNeededFilter ? 'ring-2 ring-orange-500' : ''
          }`}
          onClick={() => {
            // Toggle: if already active, clear filter; otherwise set it
            if (statusFilter === 'cancelled' && !actionNeededFilter) {
              setStatusFilter('all-status')
            } else {
              setStatusFilter('cancelled')
              setActionNeededFilter(false)
            }
          }}
        >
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

        <Card 
          className={`cursor-pointer transition-all hover:shadow-md ${
            actionNeededFilter ? 'ring-2 ring-red-500' : ''
          }`}
          onClick={() => {
            // Toggle: if already active, clear filter; otherwise set it
            setActionNeededFilter(!actionNeededFilter)
            setStatusFilter('all-status')
          }}
        >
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
            <div className="space-y-1">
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
              <Select 
                value={actionNeededFilter ? 'action-needed' : statusFilter} 
                onValueChange={(value) => {
                  if (value === 'action-needed') {
                    setActionNeededFilter(true)
                    setStatusFilter('all-status')
                  } else {
                    setActionNeededFilter(false)
                    setStatusFilter(value)
                  }
                }}
              >
                <SelectTrigger className="w-[180px]">
                  <SelectValue placeholder="Filter by Status" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all-status">All Status</SelectItem>
                  <SelectItem value="completed">Completed</SelectItem>
                  <SelectItem value="yet-to-start">Yet to start</SelectItem>
                  <SelectItem value="cancelled">Cancelled</SelectItem>
                  <SelectItem value="action-needed">Action needed</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <div className="border border-gray-200 rounded-md overflow-hidden">
            <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-[200px] text-center">Website / Project Name</TableHead>
                <TableHead className="whitespace-nowrap text-center">Analytics Tool</TableHead>
                <TableHead className="whitespace-nowrap text-center">Platform</TableHead>
                <TableHead className="whitespace-nowrap text-center">Last Audit</TableHead>
              <TableHead className="text-center">
                <button
                  type="button"
                  className="inline-flex items-center gap-1 mx-auto"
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
                <TableHead className="text-center">Status</TableHead>
                <TableHead className="text-center">Result</TableHead>
                <TableHead className="text-center">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(() => {
                const filteredProjects = getFilteredProjects()
                const paginatedProjects = getPaginatedProjects()
                if (filteredProjects.length === 0) {
                  return (
                    <TableRow>
                      <TableCell colSpan={8} className="text-center py-8">
                        <div className="flex flex-col items-center gap-2">
                          <Search className="h-8 w-8 text-gray-400" />
                          <p className="text-gray-500">No projects found</p>
                        </div>
                      </TableCell>
                    </TableRow>
                  )
                }
                return paginatedProjects.flatMap((project) => {
                    const rows = [
                      <TableRow 
                        key={project.id || project.title}
                        className="hover:bg-gray-50"
                      >
                        <TableCell className="font-medium max-w-[200px]">
                          <div className="flex items-center gap-1.5">
                            <button
                              onClick={(e) => toggleProjectExpansion(project.id, e)}
                              className="p-0.5 hover:bg-gray-100 rounded flex-shrink-0"
                              title={expandedProjects.has(project.id) ? "Collapse URLs" : "Expand URLs"}
                            >
                              {expandedProjects.has(project.id) ? (
                                <ChevronDownIcon className="h-3.5 w-3.5 text-gray-500" />
                              ) : (
                                <ChevronRight className="h-3.5 w-3.5 text-gray-500" />
                              )}
                            </button>
                            <span className="truncate flex-1">{project.title || project.project_name}</span>
                            <button
                              onClick={(e) => handleAddDevTestUrlsClick(project, e)}
                              className="p-0.5 hover:bg-gray-200 rounded flex-shrink-0 ml-auto"
                              title="Add/Edit Dev & Test URLs"
                            >
                              <Plus className="h-3.5 w-3.5 text-gray-600" />
                            </button>
                          </div>
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-center">{project.project_analytics_tool || 'Not specified'}</TableCell>
                        <TableCell className="whitespace-nowrap text-center">{project.project_platform || 'Web'}</TableCell>
                        <TableCell className="whitespace-nowrap text-center">
                          {(() => {
                            const status = project.latest_status || 'Yet to start'
                            
                            // Show "--" if no audit date or status is "Yet to start" or "In Progress"
                            if (!project.latest_audit_date || status === 'Yet to start' || status === 'In Progress') {
                              return '--'
                            }
                            
                            // Show formatted date for "Completed" or "Cancelled" audits
                            if (status === 'Completed' || status === 'Cancelled') {
                              return new Date(project.latest_audit_date).toLocaleDateString()
                            }
                            
                            // Fallback to "--"
                            return '--'
                          })()}
                        </TableCell>
                        <TableCell className="text-center">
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
                        <TableCell className="text-center">
                          <Badge className={getStatusColor((project.latest_status || 'Yet to start').toString())} variant="secondary">
                            {(project.latest_status || 'Yet to start').toString()}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-center">
                          {(() => {
                            // Show eye icon if there's an audit session ID OR if status is Completed/In Progress (we can fetch it)
                            const hasAudit = project.latest_audit_session_id || 
                                            (project.latest_status && 
                                             (project.latest_status === 'Completed' || project.latest_status === 'In Progress') &&
                                             project.id);
                            
                            if (hasAudit) {
                              // If we have session ID, use it directly
                              if (project.latest_audit_session_id) {
                                return (
                                  <div className="flex justify-center">
                                    <Button 
                                      variant="ghost" 
                                      size="sm" 
                                      className="text-primary h-8 w-8 p-0" 
                                      title="View Latest Audit Result"
                                      onClick={async (e) => {
                                        e.stopPropagation();
                                        try {
                                          // Try to get audit ID for better navigation
                                          let auditId = '';
                                          try {
                                            const audit = await AuditApiService.getAuditBySessionId(project.latest_audit_session_id);
                                            if (audit?.id) {
                                              auditId = `&auditId=${audit.id}`;
                                            }
                                          } catch (err) {
                                            // If we can't get audit ID, continue with just session ID
                                            console.log('Could not fetch audit ID, using session ID only');
                                          }
                                          
                                          const url = `/audit?fromNewTab=true${auditId}&auditSessionId=${project.latest_audit_session_id}${project.id ? `&projectId=${project.id}` : ''}`;
                                          window.open(url, '_blank', 'noopener,noreferrer');
                                        } catch (error) {
                                          console.error('Error opening audit results:', error);
                                          // Fallback: open with just session ID
                                          const url = `/audit?fromNewTab=true&auditSessionId=${project.latest_audit_session_id}${project.id ? `&projectId=${project.id}` : ''}`;
                                          window.open(url, '_blank', 'noopener,noreferrer');
                                        }
                                      }}
                                    >
                                      <Eye className="h-4 w-4" />
                                    </Button>
                                  </div>
                                );
                              }
                              // If no session ID but we have project ID and status indicates audit exists, fetch it on click
                              if (project.id) {
                                return (
                                  <div className="flex justify-center">
                                    <Button 
                                      variant="ghost" 
                                      size="sm" 
                                      className="text-primary h-8 w-8 p-0" 
                                      title="View Latest Audit Result"
                                      onClick={async (e) => {
                                        e.stopPropagation();
                                        try {
                                          // Fetch the latest audit for this project
                                          const projectAudits = await AuditApiService.getProjectAudits(project.id);
                                          const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : [];
                                          if (audits.length > 0 && audits[0].audit_session_id) {
                                            const latestAudit = audits[0];
                                            const auditIdParam = latestAudit.id ? `&auditId=${latestAudit.id}` : '';
                                            const url = `/audit?fromNewTab=true${auditIdParam}&auditSessionId=${latestAudit.audit_session_id}&projectId=${project.id}`;
                                            window.open(url, '_blank', 'noopener,noreferrer');
                                          } else {
                                            alert('No audit results available for this project');
                                          }
                                        } catch (error) {
                                          console.error('Error fetching audit:', error);
                                          alert('Failed to load audit results');
                                        }
                                      }}
                                    >
                                      <Eye className="h-4 w-4" />
                                    </Button>
                                  </div>
                                );
                              }
                            }
                            return (
                              <div className="flex justify-center">
                                <span className="text-sm text-muted-foreground">--</span>
                              </div>
                            );
                          })()}
                        </TableCell>
                        <TableCell className="text-center">
                          <div className="flex gap-2 justify-center" onClick={(e) => e.stopPropagation()}>
                            {/* Audit/Re-Audit button - disabled when any audit is in progress */}
                            <Button 
                              size="sm" 
                              variant="outline" 
                              className="w-[120px] justify-center"
                              onClick={(e) => {
                                e.stopPropagation()
                                onStartAudit(project.title || project.project_name, project.project_domain_url)
                              }}
                              disabled={hasInProgressAudit()}
                              title={hasInProgressAudit() ? 'Another audit is in progress. Please wait or cancel it first.' : ''}
                            >
                              <RefreshCw className="h-4 w-4 mr-1" />
                              {project.latest_status === 'Yet to start' ? 'Audit' : 'Re-Audit'}
                            </Button>
                            
                            {/* Download button - only disabled for "Yet to start", not for in-progress */}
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
                            
                            {/* Cancel button (red X) for in-progress audits - placed after Download */}
                            {project.latest_status === 'In Progress' && (
                              <Button
                                size="sm"
                                variant="destructive"
                                className="w-[40px] h-[32px] p-0 justify-center"
                                onClick={(e) => handleCancelAuditClick(project, e)}
                                disabled={cancellingAudit === project.latest_audit_session_id}
                                title="Cancel audit"
                              >
                                {cancellingAudit === project.latest_audit_session_id ? (
                                  <RefreshCw className="h-4 w-4 animate-spin" />
                                ) : (
                                  <X className="h-4 w-4" />
                                )}
                              </Button>
                            )}
                          </div>
                        </TableCell>
                      </TableRow>
                    ]

                    // Add Dev and Test rows when expanded
                    if (expandedProjects.has(project.id)) {
                      // Dev URL row
                      if (project.project_dev_url) {
                        rows.push(
                          <TableRow 
                            key={`${project.id}-dev`}
                            className="hover:bg-gray-50 bg-blue-50/30"
                          >
                            <TableCell className="font-medium max-w-[200px] pl-8">
                              <div className="flex items-center gap-1.5">
                                <span className="text-xs text-blue-600 font-semibold">Dev:</span>
                                <span className="truncate text-sm">{project.project_dev_url}</span>
                              </div>
                            </TableCell>
                            <TableCell className="whitespace-nowrap text-center">{project.project_analytics_tool || 'Not specified'}</TableCell>
                            <TableCell className="whitespace-nowrap text-center">{project.project_platform || 'Web'}</TableCell>
                            <TableCell className="whitespace-nowrap text-center">--</TableCell>
                            <TableCell className="text-center">--</TableCell>
                            <TableCell className="text-center">
                              <Badge variant="secondary" className="bg-gray-100 text-gray-700">Yet to start</Badge>
                            </TableCell>
                            <TableCell className="text-center">
                              <span className="text-sm text-muted-foreground">--</span>
                            </TableCell>
                            <TableCell className="text-center">
                              <div className="flex gap-2 justify-center" onClick={(e) => e.stopPropagation()}>
                                {/* Audit button for Dev URL */}
                                <Button 
                                  size="sm" 
                                  variant="outline" 
                                  className="w-[120px] justify-center"
                                  onClick={(e) => {
                                    e.stopPropagation()
                                    onStartAudit(project.title || project.project_name, project.project_dev_url)
                                  }}
                                  disabled={hasInProgressAudit()}
                                  title={hasInProgressAudit() ? 'Another audit is in progress. Please wait or cancel it first.' : 'Start audit for Dev URL'}
                                >
                                  <RefreshCw className="h-4 w-4 mr-1" />
                                  Audit
                                </Button>
                                
                                {/* Download button - disabled for Dev URL (yet to start) */}
                                <DropdownMenu>
                                  <DropdownMenuTrigger asChild>
                                    <Button 
                                      size="sm" 
                                      variant="outline"
                                      className="w-[120px] justify-center gap-1 opacity-50 cursor-not-allowed"
                                      disabled={true}
                                      title="No audit data available to download"
                                    >
                                      <FileDown className="h-4 w-4" />
                                      Download
                                      <ChevronDown className="h-3 w-3" />
                                    </Button>
                                  </DropdownMenuTrigger>
                                  <DropdownMenuContent align="end">
                                    <DropdownMenuItem disabled>
                                      <FileDown className="mr-2 h-4 w-4" />
                                      Download as CSV
                                    </DropdownMenuItem>
                                    <DropdownMenuItem disabled>
                                      <FileDown className="mr-2 h-4 w-4" />
                                      Download as Excel (XLSX)
                                    </DropdownMenuItem>
                                    <DropdownMenuItem disabled>
                                      <FileDown className="mr-2 h-4 w-4" />
                                      Download as PDF
                                    </DropdownMenuItem>
                                  </DropdownMenuContent>
                                </DropdownMenu>
                              </div>
                            </TableCell>
                          </TableRow>
                        )
                      }

                      // Test URL row
                      if (project.project_qa_url) {
                        rows.push(
                          <TableRow 
                            key={`${project.id}-test`}
                            className="hover:bg-gray-50 bg-green-50/30"
                          >
                            <TableCell className="font-medium max-w-[200px] pl-8">
                              <div className="flex items-center gap-1.5">
                                <span className="text-xs text-green-600 font-semibold">Test:</span>
                                <span className="truncate text-sm">{project.project_qa_url}</span>
                              </div>
                            </TableCell>
                            <TableCell className="whitespace-nowrap text-center">{project.project_analytics_tool || 'Not specified'}</TableCell>
                            <TableCell className="whitespace-nowrap text-center">{project.project_platform || 'Web'}</TableCell>
                            <TableCell className="whitespace-nowrap text-center">--</TableCell>
                            <TableCell className="text-center">--</TableCell>
                            <TableCell className="text-center">
                              <Badge variant="secondary" className="bg-gray-100 text-gray-700">Yet to start</Badge>
                            </TableCell>
                            <TableCell className="text-center">
                              <span className="text-sm text-muted-foreground">--</span>
                            </TableCell>
                            <TableCell className="text-center">
                              <div className="flex gap-2 justify-center" onClick={(e) => e.stopPropagation()}>
                                {/* Audit button for Test URL */}
                                <Button 
                                  size="sm" 
                                  variant="outline" 
                                  className="w-[120px] justify-center"
                                  onClick={(e) => {
                                    e.stopPropagation()
                                    onStartAudit(project.title || project.project_name, project.project_qa_url)
                                  }}
                                  disabled={hasInProgressAudit()}
                                  title={hasInProgressAudit() ? 'Another audit is in progress. Please wait or cancel it first.' : 'Start audit for Test URL'}
                                >
                                  <RefreshCw className="h-4 w-4 mr-1" />
                                  Audit
                                </Button>
                                
                                {/* Download button - disabled for Test URL (yet to start) */}
                                <DropdownMenu>
                                  <DropdownMenuTrigger asChild>
                                    <Button 
                                      size="sm" 
                                      variant="outline"
                                      className="w-[120px] justify-center gap-1 opacity-50 cursor-not-allowed"
                                      disabled={true}
                                      title="No audit data available to download"
                                    >
                                      <FileDown className="h-4 w-4" />
                                      Download
                                      <ChevronDown className="h-3 w-3" />
                                    </Button>
                                  </DropdownMenuTrigger>
                                  <DropdownMenuContent align="end">
                                    <DropdownMenuItem disabled>
                                      <FileDown className="mr-2 h-4 w-4" />
                                      Download as CSV
                                    </DropdownMenuItem>
                                    <DropdownMenuItem disabled>
                                      <FileDown className="mr-2 h-4 w-4" />
                                      Download as Excel (XLSX)
                                    </DropdownMenuItem>
                                    <DropdownMenuItem disabled>
                                      <FileDown className="mr-2 h-4 w-4" />
                                      Download as PDF
                                    </DropdownMenuItem>
                                  </DropdownMenuContent>
                                </DropdownMenu>
                              </div>
                            </TableCell>
                          </TableRow>
                        )
                      }
                    }

                    return rows
                  })
              })()}
            </TableBody>
          </Table>
          </div>
        </CardContent>
        {(() => {
          const filteredProjects = getFilteredProjects()
          const totalPages = Math.ceil(filteredProjects.length / pageSize) || 1
          
          if (filteredProjects.length === 0) return null
          
          return (
            <div className="px-6 py-4 border-t">
              <ProjectPagination
                currentPage={currentPage}
                totalPages={totalPages}
                totalCount={filteredProjects.length}
                pageSize={pageSize}
                onPageChange={setCurrentPage}
                onPageSizeChange={(newSize) => {
                  setPageSize(newSize)
                  setCurrentPage(1)
                }}
              />
            </div>
          )
        })()}
      </Card>
          </div>
      
      {/* Cancel Confirmation Dialog */}
      <AlertDialog open={showCancelDialog} onOpenChange={setShowCancelDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Stop Audit</AlertDialogTitle>
            <AlertDialogDescription>
              Are you sure you want to stop the audit for {projectToCancel ? (projectToCancel.title || projectToCancel.project_name) : 'this project'}? This action cannot be undone and any progress will be lost.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={handleCancelDialogClose}>
              Cancel
            </AlertDialogCancel>
            <AlertDialogAction 
              onClick={handleCancelAuditConfirm}
              className="bg-red-600 hover:bg-red-700"
            >
              Stop Audit
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      {/* Add/Edit Dev & Test URLs Dialog */}
      {projectForUrls && (
        <AddDevTestUrlsDialog
          open={showDevTestUrlsDialog}
          onClose={() => {
            setShowDevTestUrlsDialog(false)
            setProjectForUrls(null)
          }}
          onSuccess={handleDevTestUrlsSuccess}
          projectId={projectForUrls.id}
          projectName={projectForUrls.title || projectForUrls.project_name}
          currentDevUrl={projectForUrls.project_dev_url}
          currentTestUrl={projectForUrls.project_qa_url}
        />
      )}
    </div>
  )
}
