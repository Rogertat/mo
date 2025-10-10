"use client"

import { useState, useEffect, useCallback } from "react"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Progress } from "@/components/ui/progress"
import { useApiConfig } from "@/hooks/use-api-config"
import { AuditApi, AuditSummary, AuditStatus, StartAuditRequest } from "@/lib/api/audit-api"
import { 
  Globe, 
  Tag, 
  AlertTriangle, 
  TrendingUp, 
  RefreshCw, 
  FileDown, 
  ScrollText, 
  Play, 
  Square, 
  Activity, 
  Clock, 
  CheckCircle, 
  XCircle, 
  Loader2 
} from "lucide-react"

interface AuditDashboardProps {
  onStartAudit: (projectName?: string) => void
}

interface Project {
  id: number
  title: string
  project_domain_url?: string
  project_analytics_tool?: string
  project_platform?: string
}

// AuditSummary interface is imported from audit-api.ts

// AuditStatus interface is imported from audit-api.ts

export function AuditDashboard({ onStartAudit }: AuditDashboardProps) {
  const apiConfig = useApiConfig()
  const [projects, setProjects] = useState<Project[]>([])
  const [auditSummaries, setAuditSummaries] = useState<AuditSummary[]>([])
  const [runningAudits, setRunningAudits] = useState<AuditStatus[]>([])
  const [loading, setLoading] = useState(true)
  const [selectedProject, setSelectedProject] = useState<number | null>(null)
  const [showStartDialog, setShowStartDialog] = useState(false)
  const [auditOptions, setAuditOptions] = useState({
    audit_type: "single_url",
    crawl_depth: 2,
    max_pages: 20,
    proxy_enabled: true,
    max_concurrent: 3
  })

  // Fetch projects
  const fetchProjects = useCallback(async () => {
    if (!apiConfig.isReady) return
    
    try {
      const response = await fetch(`${apiConfig.baseUrl}/projects`)
      if (response.ok) {
        const data = await response.json()
        setProjects(data.projects || [])
      }
    } catch (error) {
      console.error('Error fetching projects:', error)
    }
  }, [apiConfig.isReady, apiConfig.baseUrl])

  // Fetch audit summaries for all projects
  const fetchAuditSummaries = useCallback(async () => {
    if (!apiConfig.isReady || projects.length === 0) return
    
    try {
      const summaries = await Promise.all(
        projects.map(async (project) => {
          try {
            return await AuditApi.getProjectAuditSummary(project.id)
          } catch (error) {
            console.error(`Error fetching audit summary for project ${project.id}:`, error)
            return null
          }
        })
      )
      setAuditSummaries(summaries.filter((summary): summary is AuditSummary => summary !== null))
    } catch (error) {
      console.error('Error fetching audit summaries:', error)
    }
  }, [projects, apiConfig.isReady])

  // Fetch running audits
  const fetchRunningAudits = useCallback(async () => {
    if (!apiConfig.isReady || auditSummaries.length === 0) return
    
    try {
      const runningAuditsList: AuditStatus[] = []
      
      for (const summary of auditSummaries) {
        if (summary.latest_audit && 
            ['running', 'crawling', 'starting'].includes(summary.latest_audit.status)) {
          try {
            const status = await AuditApi.getAuditStatus(summary.latest_audit.id)
            runningAuditsList.push(status)
          } catch (error) {
            console.error(`Error fetching audit status for ${summary.latest_audit.id}:`, error)
          }
        }
      }
      
      setRunningAudits(runningAuditsList)
    } catch (error) {
      console.error('Error fetching running audits:', error)
    }
  }, [auditSummaries, apiConfig.isReady])

  // Start audit
  const startAudit = async () => {
    if (!selectedProject || !apiConfig.isReady) return

    try {
      const auditRequest: StartAuditRequest = {
        audit_type: auditOptions.audit_type,
        crawl_depth: auditOptions.crawl_depth,
        max_pages: auditOptions.max_pages,
        proxy_enabled: auditOptions.proxy_enabled,
        max_concurrent: auditOptions.max_concurrent
      }

      const result = await AuditApi.startProjectAudit(selectedProject, auditRequest)
      console.log('Audit started:', result)
      setShowStartDialog(false)
      // Refresh data
      await fetchAuditSummaries()
      await fetchRunningAudits()
    } catch (error) {
      console.error('Error starting audit:', error)
    }
  }

  // Cancel audit
  const cancelAudit = async (auditId: number) => {
    if (!apiConfig.isReady) return
    
    try {
      const result = await AuditApi.cancelAudit(auditId)
      console.log('Audit cancelled:', result)
      // Refresh data
      await fetchAuditSummaries()
      await fetchRunningAudits()
    } catch (error) {
      console.error('Error cancelling audit:', error)
    }
  }

  // Initial data fetch
  useEffect(() => {
    const loadData = async () => {
      if (apiConfig.isReady) {
        setLoading(true)
        await fetchProjects()
        setLoading(false)
      }
    }
    loadData()
  }, [fetchProjects, apiConfig.isReady])

  // Fetch audit summaries when projects change
  useEffect(() => {
    if (projects.length > 0) {
      fetchAuditSummaries()
    }
  }, [projects, fetchAuditSummaries])

  // Fetch running audits when summaries change
  useEffect(() => {
    if (auditSummaries.length > 0) {
      fetchRunningAudits()
    }
  }, [auditSummaries, fetchRunningAudits])

  // Auto-refresh running audits every 5 seconds
  useEffect(() => {
    if (runningAudits.length > 0) {
      const interval = setInterval(() => {
        fetchRunningAudits()
      }, 5000)
      return () => clearInterval(interval)
    }
  }, [runningAudits.length, fetchRunningAudits])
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
    if (status === "Completed") return "bg-green-100 text-green-700"
    if (status === "In Progress") return "bg-blue-100 text-blue-700"
    return "bg-red-100 text-red-700"
  }

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-gray-900 mb-2">Audit Dashboard</h1>
        <p className="text-gray-600">
          Tag your digital experience with confidence. Analyze, validate, and optimize tracking across your website.
        </p>
      </div>

      {/* Summary Stats */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-blue-100 rounded-lg">
                <Globe className="h-6 w-6 text-blue-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Websites Audited</p>
                <p className="text-2xl font-bold text-gray-900">
                  {auditSummaries.reduce((sum, s) => sum + s.summary.total_audits, 0)}
                </p>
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
                <p className="text-sm text-gray-600">Pages Analyzed</p>
                <p className="text-2xl font-bold text-gray-900">
                  {auditSummaries.reduce((sum, s) => sum + s.summary.total_pages_analyzed, 0)}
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
                <p className="text-sm text-gray-600">Failed Audits</p>
                <p className="text-2xl font-bold text-gray-900">
                  {auditSummaries.reduce((sum, s) => sum + s.summary.failed_audits, 0)}
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-purple-100 rounded-lg">
                <TrendingUp className="h-6 w-6 text-purple-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Average Score</p>
                <p className="text-2xl font-bold text-gray-900">
                  {auditSummaries.length > 0 
                    ? Math.round(auditSummaries.reduce((sum, s) => sum + s.summary.average_score, 0) / auditSummaries.length)
                    : 0}%
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Enhanced Dashboard Metrics - Only show if we have dashboard metrics */}
      {auditSummaries.some(s => s.dashboard_metrics) && (
        <div className="mb-8">
          <h2 className="text-2xl font-bold text-gray-900 mb-6">Audit Results Overview</h2>
          
          {/* Overall Health Score */}
          {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
              <Card className="lg:col-span-1">
                <CardHeader>
                  <CardTitle>Overall Health Score</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="text-center">
                    <div className="text-4xl font-bold text-green-600 mb-2">
                      {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.overall_health_score || 0}
                    </div>
                    <div className="text-sm text-gray-600">out of 100</div>
                    <Badge variant="secondary" className="mt-2">
                      {(auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.overall_health_score || 0) >= 80 ? 'Excellent' : 
                       (auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.overall_health_score || 0) >= 60 ? 'Good' : 'Needs Improvement'}
                    </Badge>
                  </div>
                </CardContent>
              </Card>

              {/* Issues by Category */}
              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle>Issues by Category</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
                    {Object.entries(auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.issues_by_category || {}).map(([category, count]) => (
                      <div key={category} className="text-center p-3 border rounded-lg">
                        <div className="text-2xl font-bold text-red-600">{count}</div>
                        <div className="text-sm text-gray-600">{category}</div>
                      </div>
                    ))}
                  </div>
                </CardContent>
              </Card>
            </div>
          )}

          {/* Performance Metrics */}
          {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
              <Card>
                <CardHeader>
                  <CardTitle>Data Quality</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="text-3xl font-bold text-blue-600">
                    {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.performance_metrics?.data_quality || 0}%
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Tag Load Speed</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="text-3xl font-bold text-orange-600">
                    {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.performance_metrics?.tag_load_speed || 0}s
                  </div>
                  <div className="text-sm text-gray-600">average</div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Error Rate</CardTitle>
                </CardHeader>
                <CardContent>
                  <div className="text-3xl font-bold text-red-600">
                    {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.performance_metrics?.error_rate || 0}%
                  </div>
                </CardContent>
              </Card>
            </div>
          )}

          {/* Tag Integration Status */}
          {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics && (
            <Card className="mb-8">
              <CardHeader>
                <CardTitle>Tag Integration Status</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                  <div className="text-center p-4 border rounded-lg">
                    <div className="text-2xl font-bold text-gray-900">
                      {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.tag_integration_status?.total || 0}
                    </div>
                    <div className="text-sm text-gray-600">Total Tags</div>
                  </div>
                  <div className="text-center p-4 border rounded-lg">
                    <div className="text-2xl font-bold text-green-600">
                      {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.tag_integration_status?.active || 0}
                    </div>
                    <div className="text-sm text-gray-600">Active Tags</div>
                  </div>
                  <div className="text-center p-4 border rounded-lg">
                    <div className="text-2xl font-bold text-red-600">
                      {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.tag_integration_status?.failed || 0}
                    </div>
                    <div className="text-sm text-gray-600">Failed Tags</div>
                  </div>
                  <div className="text-center p-4 border rounded-lg">
                    <div className="text-2xl font-bold text-blue-600">
                      {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.page_coverage?.coverage_rate || 0}%
                    </div>
                    <div className="text-sm text-gray-600">Coverage Rate</div>
                  </div>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Detailed Issues List */}
          {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.issues_found_summary && 
           (auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.issues_found_summary?.length || 0) > 0 && (
            <Card className="mb-8">
              <CardHeader>
                <CardTitle>Detailed Issues Found</CardTitle>
                <CardDescription>Issues identified during the audit process</CardDescription>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Tag</TableHead>
                      <TableHead>Issue</TableHead>
                      <TableHead>Severity</TableHead>
                      <TableHead>Page</TableHead>
                      <TableHead>Status</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.issues_found_summary.map((issue, index) => (
                      <TableRow key={index}>
                        <TableCell className="font-medium">{issue.tag}</TableCell>
                        <TableCell>{issue.issue}</TableCell>
                        <TableCell>
                          <Badge variant={issue.severity === 'High' ? 'destructive' : 'secondary'}>
                            {issue.severity}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-sm text-gray-600">{issue.page}</TableCell>
                        <TableCell>
                          <Badge variant={issue.status === 'Open' ? 'destructive' : 'default'}>
                            {issue.status}
                          </Badge>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          )}

          {/* Recommendations */}
          {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.recommendations && 
           (auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.recommendations?.length || 0) > 0 && (
            <Card className="mb-8">
              <CardHeader>
                <CardTitle>Recommendations</CardTitle>
                <CardDescription>Suggested improvements based on audit findings</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2">
                  {auditSummaries.find(s => s.dashboard_metrics)?.dashboard_metrics?.recommendations.map((recommendation, index) => (
                    <li key={index} className="flex items-start gap-2">
                      <CheckCircle className="h-4 w-4 text-green-600 mt-0.5 flex-shrink-0" />
                      <span className="text-sm">{recommendation}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {/* Running Audits */}
      {runningAudits.length > 0 && (
        <Card className="mb-8">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Activity className="h-5 w-5" />
              Running Audits
            </CardTitle>
            <CardDescription>Currently running audit processes</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="space-y-4">
              {runningAudits.map((audit) => (
                <div key={audit.id} className="flex items-center justify-between p-4 border rounded-lg">
                  <div className="flex items-center gap-4">
                    <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
                    <div>
                      <h4 className="font-medium">{audit.project_name}</h4>
                      <p className="text-sm text-gray-600">
                        {audit.audit_type} • {audit.pages_crawled} pages crawled
                      </p>
                      {audit.progress && (
                        <p className="text-sm text-blue-600">{audit.progress}</p>
                      )}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge className="bg-blue-100 text-blue-800">
                      {audit.status}
                    </Badge>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => cancelAudit(audit.id)}
                    >
                      <Square className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Audit Insights */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Top Issues</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              <li className="flex items-start gap-2">
                <span className="text-red-500 mt-1">•</span>
                <span className="text-sm text-gray-700">Missing tags on checkout pages</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-red-500 mt-1">•</span>
                <span className="text-sm text-gray-700">Duplicate triggers detected</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-red-500 mt-1">•</span>
                <span className="text-sm text-gray-700">Invalid data layer variables</span>
              </li>
            </ul>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Quick Fix Recommendations</CardTitle>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              <li className="flex items-start gap-2">
                <span className="text-green-500 mt-1">✓</span>
                <span className="text-sm text-gray-700">Add missing conversion tags</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-green-500 mt-1">✓</span>
                <span className="text-sm text-gray-700">Remove duplicate event listeners</span>
              </li>
              <li className="flex items-start gap-2">
                <span className="text-green-500 mt-1">✓</span>
                <span className="text-sm text-gray-700">Update data layer schema</span>
              </li>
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
      </div>

      {/* Projects Table */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div>
              <CardTitle>Projects Audit Results</CardTitle>
              <CardDescription>Detailed audit results for all your websites</CardDescription>
            </div>
            <div className="flex gap-2">
              <Select defaultValue="all">
                <SelectTrigger className="w-[180px]">
                  <SelectValue placeholder="Filter by Platform" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Platforms</SelectItem>
                  <SelectItem value="web">Web</SelectItem>
                  <SelectItem value="mobile">Mobile</SelectItem>
                </SelectContent>
              </Select>
              <Select defaultValue="all-status">
                <SelectTrigger className="w-[180px]">
                  <SelectValue placeholder="Filter by Status" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all-status">All Status</SelectItem>
                  <SelectItem value="completed">Completed</SelectItem>
                  <SelectItem value="in-progress">In Progress</SelectItem>
                  <SelectItem value="action-needed">Action Needed</SelectItem>
                </SelectContent>
              </Select>
              <Button onClick={() => setShowStartDialog(true)}>
                <Play className="h-4 w-4 mr-2" />
                New Audit
              </Button>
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
              {auditSummaries.map((summary) => (
                <TableRow key={summary.project_id}>
                  <TableCell className="font-medium">{summary.project_name}</TableCell>
                  <TableCell>
                    <Badge variant="outline">
                      <Tag className="h-3 w-3 mr-1" />
                      {summary.latest_audit?.audit_type || 'N/A'}
                    </Badge>
                  </TableCell>
                  <TableCell>Web</TableCell>
                  <TableCell>
                    {summary.latest_audit 
                      ? new Date(summary.latest_audit.created_date).toLocaleDateString()
                      : 'Never'
                    }
                  </TableCell>
                  <TableCell>
                    {summary.summary.average_score > 0 ? (
                      <span className={`font-semibold ${getHealthColor(summary.summary.average_score)}`}>
                        {getHealthBadge(summary.summary.average_score)} ({Math.round(summary.summary.average_score)}%)
                      </span>
                    ) : (
                      <span className="text-gray-400">No data</span>
                    )}
                  </TableCell>
                  <TableCell>
                    {summary.latest_audit ? (
                      <Badge className={getStatusColor(summary.latest_audit.status)} variant="secondary">
                        {summary.latest_audit.status}
                      </Badge>
                    ) : (
                      <Badge variant="outline">Not Started</Badge>
                    )}
                  </TableCell>
                  <TableCell>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setSelectedProject(summary.project_id)
                          setShowStartDialog(true)
                        }}
                      >
                        <Play className="h-4 w-4 mr-1" />
                        Start
                      </Button>
                      {summary.latest_audit && (
                        <>
                          <Button size="sm" variant="outline">
                            <ScrollText className="h-4 w-4 mr-1" />
                            View Log
                          </Button>
                          <Button size="sm" variant="outline">
                            <FileDown className="h-4 w-4 mr-1" />
                            Download
                          </Button>
                        </>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Start Audit Dialog */}
      <Dialog open={showStartDialog} onOpenChange={setShowStartDialog}>
        <DialogContent className="sm:max-w-[425px]">
          <DialogHeader>
            <DialogTitle>Start New Audit</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <div>
              <Label htmlFor="project">Project</Label>
              <Select value={selectedProject?.toString() || ""} onValueChange={(value) => setSelectedProject(parseInt(value))}>
                <SelectTrigger>
                  <SelectValue placeholder="Select a project" />
                </SelectTrigger>
                <SelectContent>
                  {projects.map((project) => (
                    <SelectItem key={project.id} value={project.id.toString()}>
                      {project.title}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label htmlFor="audit_type">Audit Type</Label>
              <Select value={auditOptions.audit_type} onValueChange={(value) => setAuditOptions({...auditOptions, audit_type: value})}>
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="single_url">Single URL</SelectItem>
                  <SelectItem value="full_site">Full Site Crawl</SelectItem>
                  <SelectItem value="comparison">Comparison</SelectItem>
                </SelectContent>
              </Select>
            </div>
            {auditOptions.audit_type === "full_site" && (
              <>
                <div>
                  <Label htmlFor="crawl_depth">Crawl Depth</Label>
                  <Input
                    id="crawl_depth"
                    type="number"
                    value={auditOptions.crawl_depth}
                    onChange={(e) => setAuditOptions({...auditOptions, crawl_depth: parseInt(e.target.value)})}
                    min="1"
                    max="5"
                  />
                </div>
                <div>
                  <Label htmlFor="max_pages">Max Pages</Label>
                  <Input
                    id="max_pages"
                    type="number"
                    value={auditOptions.max_pages}
                    onChange={(e) => setAuditOptions({...auditOptions, max_pages: parseInt(e.target.value)})}
                    min="1"
                    max="100"
                  />
                </div>
              </>
            )}
            <div className="flex items-center space-x-2">
              <input
                type="checkbox"
                id="proxy_enabled"
                checked={auditOptions.proxy_enabled}
                onChange={(e) => setAuditOptions({...auditOptions, proxy_enabled: e.target.checked})}
              />
              <Label htmlFor="proxy_enabled">Enable Proxy Rotation</Label>
            </div>
            <Button onClick={startAudit} disabled={!selectedProject} className="w-full">
              Start Audit
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}
