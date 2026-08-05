"use client"

import { useState, useEffect } from "react"
import { useNavigate, useSearchParams } from "react-router-dom"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { RefreshCw, ArrowLeft, FileDown, ChevronDown, ArrowUpDown, ArrowUp, ArrowDown, Edit, X } from "lucide-react"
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
import { ProjectsApi, Project } from "@/lib/api/projects-api"
import { AuditApiService, primaryAuditRunSlot, resolveDiscoveryModeForApi } from "@/lib/audit-api"
import { enrichProjectFromAudits, isRunningDbStatus } from "@/lib/audit-project-status"
import { useToast } from "@/components/ui/use-toast"
import { saveActiveAuditSession } from "@/lib/active-audit-session"
import { AuditDepthDialog, type AuditDepthConfirmPayload } from "@/components/audit-depth-dialog"
import {
  persistProjectSelectedTool,
  resolveProjectAnalyticsToolFromSelection,
} from "@/lib/project-analytics-tool"
import { resolveReAuditDialogTypesFromProject } from "@/lib/audit-reaudit-dialog-types"
import { canAuditAnySite, canDownloadAuditReport, getStoredUserRole, isViewerRole } from "@/lib/user-roles"
import { useDuplicateProjectToolDialog } from "@/hooks/use-duplicate-project-tool-dialog"
import type { AuditType } from "@/lib/audit-api"
import { EditProjectUrlsDialog } from "@/components/edit-project-urls-dialog"
import {
  transformAuditData,
  generateCSVReport,
  generateXLSXReport,
  generatePDFReport,
  downloadFile,
  generateFilename,
  resolveScenarioSourceUrl,
  computeAuditExportMetrics,
} from "@/lib/audit-export-utils"

interface EnvironmentRow {
  id: string
  name: string
  url: string | undefined
  projectId: number
  projectName: string
  projectAnalyticsTool: string
  projectPlatform: string
  projectCreatedDate: string
  latest_status?: string
  latest_health_score?: number
}

const isNoAnalyticsImplemented = (analyticsTool?: string): boolean => {
  const tool = (analyticsTool || "").trim().toLowerCase()
  return (
    tool.includes("no analytics") ||
    tool.includes("not detected") ||
    tool === "none"
  )
}

export default function EnvironmentDetailsPage() {
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const projectIdParam = searchParams.get('projectId')
  const { toast } = useToast()
  
  const [project, setProject] = useState<Project | null>(null)
  const [loading, setLoading] = useState(true)
  const [environmentRows, setEnvironmentRows] = useState<EnvironmentRow[]>([])
  const [selectedEnvironment, setSelectedEnvironment] = useState<EnvironmentRow | null>(null)
  const [showDepthDialog, setShowDepthDialog] = useState(false)
  const [showEditUrlsDialog, setShowEditUrlsDialog] = useState(false)
  const [envToCancel, setEnvToCancel] = useState<EnvironmentRow | null>(null)
  const [cancellingDiagnosis, setCancellingDiagnosis] = useState(false)
  const [reAuditType, setReAuditType] = useState<AuditType>("adobe_launch")
  const [reAuditAllowedTypes, setReAuditAllowedTypes] = useState<AuditType[]>(["adobe_launch"])
  const [diagnosisInteractionScope, setDiagnosisInteractionScope] = useState<string[]>([])
  const [wizardInitialManualUrls, setWizardInitialManualUrls] = useState<string[]>([])
  const [wizardInitialDepth, setWizardInitialDepth] = useState<string | undefined>(undefined)
  const [healthSort, setHealthSort] = useState<"none" | "asc" | "desc">("none")
  const canDownloadReport = canDownloadAuditReport(getStoredUserRole())
  const canAuditAnySiteUser = canAuditAnySite(getStoredUserRole())
  // Approval gate: viewers are read-only — no Edit URLs / Audit / Re-Audit.
  const isViewerUser = isViewerRole(getStoredUserRole())
  const { handleConflict, dialog: duplicateProjectDialog } = useDuplicateProjectToolDialog()

  useEffect(() => {
    if (projectIdParam) {
      loadProject(parseInt(projectIdParam))
    } else {
      setLoading(false)
    }
  }, [projectIdParam])

  useEffect(() => {
    if (project) {
      loadEnvironmentsData()
      
      // Set up polling for status updates every 5 seconds when there are audits in progress
      const interval = setInterval(() => {
        // Only poll if there are audits that might be running
        const hasInProgressAudits = environmentRows.some(env => 
          env.latest_status === 'In Progress'
        )
        
        if (hasInProgressAudits) {
          loadEnvironmentsData()
        }
      }, 5000)
      
      return () => {
        clearInterval(interval)
      }
    }
  }, [project, environmentRows])

  const loadProject = async (projectId: number) => {
    try {
      setLoading(true)
      const projectData = await ProjectsApi.getProjectById(projectId)
      console.log("Loaded project data:", projectData)
      console.log("Project dev URL:", projectData.project_dev_url)
      console.log("Project QA URL:", projectData.project_qa_url)
      console.log("Project domain URL:", projectData.project_domain_url)
      setProject(projectData)
    } catch (error) {
      console.error("Error loading project:", error)
    } finally {
      setLoading(false)
    }
  }

  const handleUrlsUpdated = async () => {
    if (projectIdParam) {
      await loadProject(parseInt(projectIdParam))
    }
  }

  const loadEnvironmentsData = async () => {
    if (!project) return

    // Debug logging
    console.log("=== Loading Environments Data ===")
    console.log("Project object:", project)
    console.log("project.project_dev_url (raw):", project.project_dev_url)
    console.log("project.project_qa_url (raw):", project.project_qa_url)
    console.log("project.project_dev_url type:", typeof project.project_dev_url)
    console.log("project.project_qa_url type:", typeof project.project_qa_url)

    const rows: EnvironmentRow[] = []
    
    // Helper function to safely extract URL
    // Handles null, undefined, empty strings, and whitespace
    const getUrl = (urlValue: string | undefined | null): string | undefined => {
      // Handle null, undefined, or falsy values
      if (urlValue === null || urlValue === undefined || urlValue === '') {
        return undefined
      }
      // Handle string values - trim whitespace
      if (typeof urlValue === 'string') {
        const trimmed = urlValue.trim()
        return trimmed.length > 0 ? trimmed : undefined
      }
      return undefined
    }
    
    const envs = [
      {
        id: 'prod',
        name: 'Production',
        url: getUrl(project.project_domain_url),
        projectId: project.id,
        projectName: project.title || project.project_name,
        projectAnalyticsTool: project.project_analytics_tool || 'Not specified',
        projectPlatform: project.project_platform || 'Web',
        projectCreatedDate: project.created_date || ''
      },
      {
        id: 'dev',
        name: 'Development',
        url: getUrl(project.project_dev_url),
        projectId: project.id,
        projectName: project.title || project.project_name,
        projectAnalyticsTool: project.project_analytics_tool || 'Not specified',
        projectPlatform: project.project_platform || 'Web',
        projectCreatedDate: project.created_date || ''
      },
      {
        id: 'qa',
        name: 'QA',
        url: getUrl(project.project_qa_url),
        projectId: project.id,
        projectName: project.title || project.project_name,
        projectAnalyticsTool: project.project_analytics_tool || 'Not specified',
        projectPlatform: project.project_platform || 'Web',
        projectCreatedDate: project.created_date || ''
      }
    ]
    
    console.log("Environment objects created:")
    envs.forEach(env => {
      console.log(`  ${env.id}: url = "${env.url}"`)
    })

    // Enrich with audit data for each environment
    for (const env of envs) {
      // For Dev and QA, if no URL is configured, set status to "Yet to start" and continue
      if (!env.url && (env.id === 'dev' || env.id === 'qa')) {
        rows.push({
          ...env,
          latest_status: 'Yet to start'
        })
        continue
      }

      try {
        const projAudits = await AuditApiService.getProjectAudits(project.id)
        const audits = Array.isArray(projAudits?.audits) ? projAudits.audits : []
        const latest = audits.length > 0 ? audits[0] : null

        const { cleanStatus, healthScore } = enrichProjectFromAudits(
          latest,
          audits,
          project.xdr_status,
          project.id
        )

        rows.push({
          ...env,
          latest_health_score: healthScore ?? undefined,
          latest_status: cleanStatus
        })
      } catch {
        rows.push({
          ...env,
          latest_status: 'Yet to start'
        })
      }
    }

    setEnvironmentRows(rows)
  }

  const getFilteredRows = () => {
    let filtered = [...environmentRows]

    if (healthSort === "none") return filtered

    const getHealthScore = (env: EnvironmentRow) => {
      const hasAuditData = env.latest_status && env.latest_status !== 'Yet to start'
      if (!hasAuditData) return -1
      const score = Number(env.latest_health_score ?? -1)
      return Number.isFinite(score) ? score : -1
    }

    const sorted = [...filtered];
    sorted.sort((a, b) => {
      const sa = getHealthScore(a)
      const sb = getHealthScore(b)
      if (sa === -1 && sb === -1) return 0
      if (sa === -1) return 1
      if (sb === -1) return -1
      return healthSort === 'asc' ? sa - sb : sb - sa
    })

    return sorted
  }

  const handleStartAudit = (environment: EnvironmentRow) => {
    setSelectedEnvironment(environment)
    setWizardInitialManualUrls([])
    setWizardInitialDepth(environment.url ? undefined : "manual_entry")

    if (project) {
      const { alignedReAuditType, resolvedAllowedTypes } = resolveReAuditDialogTypesFromProject({
        id: project.id,
        project_analytics_tool: project.project_analytics_tool,
        project_detected_tools: project.project_detected_tools,
      })
      setReAuditType(alignedReAuditType)
      setReAuditAllowedTypes(resolvedAllowedTypes)
    }

    setShowDepthDialog(true)
  }

  const handleCancelDiagnosisConfirm = async () => {
    if (!envToCancel || !project) {
      setEnvToCancel(null)
      return
    }
    setCancellingDiagnosis(true)
    try {
      const projectAudits = await AuditApiService.getProjectAudits(project.id)
      const audits = Array.isArray(projectAudits?.audits) ? projectAudits.audits : []
      const sessionIds = audits
        .filter(
          (audit: { overall_status?: string; audit_session_id?: string }) =>
            isRunningDbStatus(audit?.overall_status) && audit?.audit_session_id
        )
        .map((audit: { audit_session_id: string }) => String(audit.audit_session_id))

      if (sessionIds.length === 0) {
        toast({
          title: "Cannot cancel diagnosis",
          description: "No running audit session was found.",
          variant: "destructive",
        })
        return
      }

      const results = await Promise.allSettled(
        sessionIds.map((id: string) => AuditApiService.cancelAudit(id))
      )
      const failedCount = results.filter((r) => r.status === "rejected").length

      if (failedCount === results.length) {
        toast({
          title: "Failed to cancel diagnosis",
          description: "Could not stop the running diagnosis. Please try again.",
          variant: "destructive",
        })
        return
      }

      if (failedCount > 0) {
        toast({
          title: "Diagnosis cancel incomplete",
          description: `${failedCount} of ${results.length} session(s) could not be cancelled.`,
          variant: "destructive",
        })
      } else {
        toast({
          title: "Diagnosis cancelled",
          description: "The running diagnosis has been stopped.",
        })
      }
      await loadEnvironmentsData()
    } catch (error) {
      toast({
        title: "Failed to cancel diagnosis",
        description: error instanceof Error ? error.message : "Please try again.",
        variant: "destructive",
      })
    } finally {
      setCancellingDiagnosis(false)
      setEnvToCancel(null)
    }
  }

  const handleDepthDialogClose = () => {
    setShowDepthDialog(false)
    setSelectedEnvironment(null)
    setWizardInitialManualUrls([])
    setWizardInitialDepth(undefined)
  }

  const handleDepthConfirm = async (payload: AuditDepthConfirmPayload) => {
    if (!selectedEnvironment) return

    const auditType = payload.auditType as AuditType
    const cleanAuditType =
      auditType === "aep_websdk" ? "aep_websdk" : auditType === "gtm" ? "gtm" : "launch"
    const cleanDepth =
      payload.depth === "manual_entry" ? "single" : String(payload.depth).trim()
    const auditUrls = payload.urls?.length ? payload.urls : undefined
    const primaryUrl =
      selectedEnvironment.url ||
      auditUrls?.[0] ||
      project?.project_domain_url

    if (!primaryUrl) {
      alert("Please provide at least one URL to audit.")
      return
    }

    setShowDepthDialog(false)
    setWizardInitialManualUrls([])
    setWizardInitialDepth(undefined)

    const analyticsTool = resolveProjectAnalyticsToolFromSelection({
      selectedToolIds: payload.selectedToolIds,
      auditType: payload.auditType,
    })
    if (analyticsTool && selectedEnvironment.projectId) {
      try {
        await persistProjectSelectedTool(selectedEnvironment.projectId, analyticsTool)
      } catch (error) {
        if (handleConflict(error)) {
          setShowDepthDialog(true)
          return
        }
        console.warn("Failed to persist selected analytics tool:", error)
      }
    }

    try {
      const result = await AuditApiService.runAnalyticsPresenceAudit({
        project_id: selectedEnvironment.projectId,
        url: primaryUrl,
        ...(auditUrls && auditUrls.length > 0 ? { urls: auditUrls } : {}),
        enable_proxy_rotation: true,
        max_concurrent: 3,
        audit_depth: cleanDepth,
        audit_type: cleanAuditType,
        interaction_scope:
          payload.interactionScope.length > 0 ? payload.interactionScope : undefined,
        show_infrastructure_issues: payload.showInfrastructureIssues,
        discovery_mode: resolveDiscoveryModeForApi(payload.discoveryMode),
        scan_type: payload.scanType,
      })
      const primary = primaryAuditRunSlot(result)

      if (primary.audit_session_id) {
        saveActiveAuditSession({
          auditSessionId: primary.audit_session_id,
          auditId: primary.audit_id ?? null,
          projectId: selectedEnvironment.projectId,
          auditDepth: cleanDepth,
          auditType: String(auditType),
          interactionScope: payload.interactionScope,
          showInfrastructureIssues: payload.showInfrastructureIssues,
        })
      }

      const scopeParam =
        payload.interactionScope.length > 0
          ? `&interactionScope=${encodeURIComponent(payload.interactionScope.join(","))}`
          : ""
      const auditUrl =
        `/audit?fromNewTab=true&projectId=${selectedEnvironment.projectId}` +
        `&auditId=${primary.audit_id ?? ""}` +
        `&auditSessionId=${primary.audit_session_id ?? ""}` +
        `&auditDepth=${encodeURIComponent(cleanDepth)}` +
        `&auditType=${encodeURIComponent(cleanAuditType)}${scopeParam}`
      navigate(auditUrl)

      setTimeout(() => {
        loadEnvironmentsData()
      }, 2000)
    } catch (error) {
      console.error("Error starting audit:", error)
      alert(`Failed to start audit for ${selectedEnvironment.name}`)
    } finally {
      setSelectedEnvironment(null)
    }
  }

  const resolveWizardBaseUrl = (): string => {
    if (selectedEnvironment?.url) return selectedEnvironment.url
    return project?.project_domain_url || ""
  }

  const handleDownloadReport = async (environment: EnvironmentRow, format: 'csv' | 'xlsx' | 'pdf' = 'csv') => {
    if (!environment.url) {
      alert(`${environment.name} URL is not configured.`)
      return
    }

    try {
      const projectAudits = await AuditApiService.getProjectAudits(environment.projectId)
      
      if (projectAudits.audits.length === 0) {
        alert("No audit data available for this environment")
        return
      }

      const latestAudit = projectAudits.audits[0]
      const scenarios = await AuditApiService.getAuditScenarios(latestAudit.id)

      const scenarioIndex = new Map<typeof scenarios[number], number>()
      scenarios.forEach((scenario, index) => {
        scenarioIndex.set(scenario, index)
      })

      const getSourceUrlForScenario = (scenario: typeof scenarios[number], index: number) =>
        resolveScenarioSourceUrl(latestAudit, scenario, scenarioIndex.get(scenario) ?? index)

      const metrics = computeAuditExportMetrics(latestAudit, scenarios, getSourceUrlForScenario)

      const exportData = transformAuditData(
        latestAudit,
        scenarios,
        [],
        getSourceUrlForScenario,
        metrics.totalPagesScanned,
        metrics.totalIssuesFound
      );

      let blob: Blob;
      if (format === 'csv') {
        blob = generateCSVReport(exportData);
      } else if (format === 'xlsx') {
        blob = generateXLSXReport(exportData);
      } else {
        blob = await generatePDFReport(exportData);
      }

      const filename = generateFilename(environment.url, format);
      downloadFile(blob, filename);
    } catch (error) {
      console.error(`Error generating ${format.toUpperCase()} report:`, error);
      alert(`Failed to download ${format.toUpperCase()} report`);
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

  if (loading) {
    return (
      <div className="p-8">
        <div className="flex items-center justify-center h-64">
          <p className="text-gray-500">Loading environment details...</p>
        </div>
      </div>
    )
  }

  if (!projectIdParam || !project) {
    return (
      <div className="p-8">
        <div className="flex items-center justify-center h-64 flex-col gap-4">
          <p className="text-gray-500">No project selected</p>
          <Button onClick={() => navigate('/audit')} variant="outline">
            <ArrowLeft className="h-4 w-4 mr-2" />
            Back to Audit Dashboard
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="p-8">
      {/* Header */}
      <div className="mb-8">
        <div className="flex items-center gap-4 mb-4">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => navigate('/audit')}
          >
            <ArrowLeft className="h-4 w-4 mr-2" />
            Back
          </Button>
        </div>
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-3xl font-bold text-gray-900 mb-2">
              Environment Audit Details{project ? `: ${project.title || project.project_name}` : ''}
            </h1>
            <p className="text-gray-600">
              Manage and audit analytics implementation across Production, Development, and QA environments.
            </p>
          </div>
          {project && !isViewerUser && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => setShowEditUrlsDialog(true)}
              className="flex items-center gap-2"
            >
              <Edit className="h-4 w-4" />
              Edit URLs
            </Button>
          )}
        </div>
      </div>

      {/* Environments Table */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <div>
              <CardTitle>Environment Audit Results</CardTitle>
              <CardDescription>
                Detailed audit results for each environment URL
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>URL</TableHead>
                <TableHead>Environment</TableHead>
                <TableHead>Analytics Tool</TableHead>
                <TableHead>Platform</TableHead>
                <TableHead>Audit Date</TableHead>
                <TableHead>
                  <button
                    type="button"
                    className="inline-flex items-center gap-1 text-left"
                    onClick={() => {
                      setHealthSort(prev => {
                        if (prev === 'none') return 'desc'
                        if (prev === 'desc') return 'asc'
                        return 'none'
                      })
                    }}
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
                const filteredRows = getFilteredRows()
                return filteredRows.length > 0 ? (
                  filteredRows.map((env) => (
                    <TableRow key={`${env.projectId}-${env.id}`}>
                      <TableCell className="font-medium">
                        {env.url ? (
                          <span className="text-sm text-gray-600">{env.url}</span>
                        ) : (
                          <span className="text-sm text-gray-400 italic">Not configured</span>
                        )}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline" className={(() => {
                          if (env.id === 'prod') return 'bg-blue-50 text-blue-700 border-blue-200'
                          if (env.id === 'dev') return 'bg-green-50 text-green-700 border-green-200'
                          return 'bg-yellow-50 text-yellow-700 border-yellow-200'
                        })()}>
                          {env.name}
                        </Badge>
                      </TableCell>
                      <TableCell>{env.projectAnalyticsTool}</TableCell>
                      <TableCell>{env.projectPlatform}</TableCell>
                      <TableCell>
                        {env.projectCreatedDate ? new Date(env.projectCreatedDate).toLocaleDateString() : 'N/A'}
                      </TableCell>
                      <TableCell>
                        {(() => {
                          const score = Number(env.latest_health_score ?? 0)
                          const hasAuditData = env.latest_status && env.latest_status !== 'Yet to start'
                          
                          if (!hasAuditData || !env.url) {
                            return (
                              <span className="font-semibold text-gray-500">--</span>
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
                        {isNoAnalyticsImplemented(env.projectAnalyticsTool) ? (
                          <Badge
                            className="bg-red-100 text-red-700 border border-red-200"
                            variant="secondary"
                          >
                            No analytics implemented
                          </Badge>
                        ) : (
                          <Badge 
                            className={getStatusColor((env.latest_status || 'Yet to start').toString())} 
                            variant="secondary"
                          >
                            {(env.latest_status || 'Yet to start').toString()}
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell>
                        <div className="flex gap-2">
                          {(() => {
                            const noAnalytics = isNoAnalyticsImplemented(env.projectAnalyticsTool)
                            const isAuditDisabled = noAnalytics || (env.id === 'prod' && !env.url)
                            const isDownloadDisabled = noAnalytics || env.latest_status === 'Yet to start'
                            const downloadTitle = noAnalytics
                              ? 'No analytics implementation detected for this site'
                              : env.latest_status === 'Yet to start'
                                ? 'No audit data available to download'
                                : 'Download audit report'
                            const auditTitle = noAnalytics
                              ? 'No analytics implementation detected for this site'
                              : undefined

                            const showCancel =
                              env.latest_status === "In Progress" ||
                              isRunningDbStatus(env.latest_status)

                            return (
                              <>
                          {!isViewerUser ? (
                          <Button
                            size="sm"
                            variant="outline"
                            className="w-[120px] justify-center"
                            onClick={() => handleStartAudit(env)}
                            // Enable button for Dev/QA even without URL (they can enter custom URLs)
                            // Disable only for Prod if no URL
                            disabled={isAuditDisabled || showCancel}
                            title={
                              showCancel
                                ? "Diagnosis is already in progress"
                                : auditTitle
                            }
                          >
                            <RefreshCw className="h-4 w-4 mr-1" />
                            {env.latest_status === 'Yet to start' ? 'Audit' : 'Re-Audit'}
                          </Button>
                          ) : null}
                          {!isViewerUser && showCancel ? (
                          <Button
                            size="sm"
                            variant="destructive"
                            className="w-[120px] justify-center"
                            onClick={() => setEnvToCancel(env)}
                            disabled={cancellingDiagnosis}
                            title="Cancel diagnosis"
                          >
                            {cancellingDiagnosis && envToCancel?.id === env.id ? (
                              <RefreshCw className="h-4 w-4 mr-1 animate-spin" />
                            ) : (
                              <X className="h-4 w-4 mr-1" />
                            )}
                            Cancel
                          </Button>
                          ) : null}
                          {canDownloadReport ? (
                          <DropdownMenu>
                            <DropdownMenuTrigger asChild>
                              <Button 
                                size="sm" 
                                variant="outline"
                                className={`w-[120px] justify-center gap-1 ${
                                  isDownloadDisabled
                                    ? 'opacity-50 cursor-not-allowed' 
                                    : 'hover:bg-gray-50'
                                }`}
                                disabled={isDownloadDisabled}
                                title={downloadTitle}
                              >
                                <FileDown className="h-4 w-4" />
                                Download
                                <ChevronDown className="h-3 w-3" />
                              </Button>
                            </DropdownMenuTrigger>
                            <DropdownMenuContent align="end">
                              <DropdownMenuItem onClick={() => handleDownloadReport(env, 'csv')}>
                                <FileDown className="mr-2 h-4 w-4" />
                                Download as CSV
                              </DropdownMenuItem>
                              <DropdownMenuItem onClick={() => handleDownloadReport(env, 'xlsx')}>
                                <FileDown className="mr-2 h-4 w-4" />
                                Download as Excel
                              </DropdownMenuItem>
                              <DropdownMenuItem onClick={() => handleDownloadReport(env, 'pdf')}>
                                <FileDown className="mr-2 h-4 w-4" />
                                Download as PDF
                              </DropdownMenuItem>
                            </DropdownMenuContent>
                          </DropdownMenu>
                          ) : null}
                              </>
                            )
                          })()}
                        </div>
                      </TableCell>
                    </TableRow>
                  ))
                ) : (
                  <TableRow>
                    <TableCell colSpan={8} className="text-center py-8">
                      <div className="flex flex-col items-center gap-2">
                        <p className="text-gray-500">No environments configured</p>
                      </div>
                    </TableCell>
                  </TableRow>
                )
              })()}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Dialogs */}
      <AuditDepthDialog
        open={showDepthDialog}
        onClose={handleDepthDialogClose}
        onConfirm={handleDepthConfirm}
        projectName={selectedEnvironment?.projectName}
        projectId={selectedEnvironment?.projectId}
        defaultAuditType={reAuditType}
        allowedAuditTypes={reAuditAllowedTypes}
        detectedToolsRaw={project?.project_detected_tools}
        projectAnalyticsTool={project?.project_analytics_tool}
        initialInteractionScope={diagnosisInteractionScope}
        startStep={1}
        skipReviewStep
        baseUrl={resolveWizardBaseUrl()}
        allowAnyDomain={canAuditAnySiteUser}
        maxManualUrls={100}
        initialManualUrls={wizardInitialManualUrls}
        initialDepth={wizardInitialDepth}
      />

      {project && (
        <EditProjectUrlsDialog
          open={showEditUrlsDialog}
          onClose={() => setShowEditUrlsDialog(false)}
          onSuccess={handleUrlsUpdated}
          projectId={project.id}
          projectName={project.title || project.project_name || ''}
          currentProdUrl={project.project_domain_url}
          currentDevUrl={project.project_dev_url}
          currentQaUrl={project.project_qa_url}
        />
      )}

      {duplicateProjectDialog}

      <AlertDialog
        open={envToCancel != null}
        onOpenChange={(open) => {
          if (!open) setEnvToCancel(null)
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Cancel Diagnosis</AlertDialogTitle>
            <AlertDialogDescription>
              Stop the running diagnosis for{" "}
              {envToCancel?.projectName || "this project"}
              {envToCancel?.name ? ` (${envToCancel.name})` : ""}? Progress will be lost.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={cancellingDiagnosis}>Keep running</AlertDialogCancel>
            <AlertDialogAction
              disabled={cancellingDiagnosis}
              className="bg-red-600 hover:bg-red-700"
              onClick={(e) => {
                e.preventDefault()
                void handleCancelDiagnosisConfirm()
              }}
            >
              Cancel Diagnosis
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

