"use client"

import { useState, useEffect } from "react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Globe, Tag, AlertTriangle, TrendingUp, RefreshCw, FileDown, ScrollText, Search } from "lucide-react"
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
    return projects.filter(project => {
      // Platform filter
      const platformMatch = platformFilter === "all" || 
        (platformFilter === "web" && (project.project_platform === "Web" || !project.project_platform)) ||
        (platformFilter === "mobile" && project.project_platform === "Mobile")
      
      // Status filter
      const projectStatus = project.latest_status || 'Yet to start'
      const statusMatch = statusFilter === "all-status" ||
        (statusFilter === "completed" && projectStatus === "Completed") ||
        (statusFilter === "in-progress" && (projectStatus === "Running" || projectStatus === "WARN" || projectStatus === "PASS")) ||
        (statusFilter === "yet-to-start" && projectStatus === "Yet to start") ||
        (statusFilter === "action-needed" && (projectStatus === "Failed" || projectStatus === "Cancelled"))
      
      return platformMatch && statusMatch
    })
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

      // Create project report data
      const reportData = {
        project_info: {
          project_id: project.id,
          project_name: project.title || project.project_name,
          project_url: project.project_domain_url || project.project_url,
          created_date: project.created_date,
          analytics_tool: project.analytics_tool,
          platform: project.platform
        },
        audit_summary: {
          total_audits: projectAudits.count,
          latest_audit: {
            audit_id: latestAudit.id,
            audit_session_id: latestAudit.audit_session_id,
            url: latestAudit.url,
            overall_status: latestAudit.overall_status,
            health_score: latestAudit.health_score,
            created_date: latestAudit.created_date
          }
        },
        latest_audit_details: {
          evidence_summary: latestAudit.evidence_summary,
          technical_details: latestAudit.technical_details,
          recommendations: latestAudit.recommendations,
          scenarios: scenarios.map((scenario: AnalyticsPresenceScenario) => ({
            scenario_id: scenario.scenario_id,
            scenario_title: scenario.scenario_title,
            status: scenario.status,
            evidence: scenario.evidence,
            details: scenario.details,
            recommendation: scenario.recommendation
          }))
        },
        generated_at: new Date().toISOString(),
        generated_by: "Quantix Analytics Audit System"
      }

      // Create and download JSON file
      const dataStr = JSON.stringify(reportData, null, 2)
      const dataBlob = new Blob([dataStr], { type: 'application/json' })
      const url = URL.createObjectURL(dataBlob)
      const link = document.createElement('a')
      link.href = url
      link.download = `project-audit-report-${project.id}-${new Date().toISOString().split('T')[0]}.json`
      document.body.appendChild(link)
      link.click()
      document.body.removeChild(link)
      URL.revokeObjectURL(url)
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
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-blue-100 rounded-lg">
                <Globe className="h-6 w-6 text-blue-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Websites Audited</p>
                <p className="text-2xl font-bold text-gray-900">{projects.length}</p>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-green-100 rounded-lg">
                <Tag className="h-6 w-6 text-green-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Tags Detected</p>
                <p className="text-2xl font-bold text-gray-900">
                  {loadingSummary ? "..." : (summary?.total_audits || 0)}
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
                <p className="text-sm text-gray-600">Issues Found</p>
                <p className="text-2xl font-bold text-gray-900">
                  {loadingSummary ? "..." : (summary?.failed_audits || 0)}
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
                  <SelectItem value="in-progress">In Progress</SelectItem>
                  <SelectItem value="yet-to-start">Yet to start</SelectItem>
                  <SelectItem value="action-needed">Action Needed</SelectItem>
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
                <TableHead>Tag Health</TableHead>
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
