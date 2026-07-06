"use client"

import { zodResolver } from "@hookform/resolvers/zod"
import { useForm } from "react-hook-form"
import * as z from "zod"
import { Button } from "@/components/ui/button"
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ProjectsApi } from "@/lib/api/projects-api"
import { useEffect, useState, useCallback } from "react"
import { useNavigate } from "react-router-dom"
import { useToast } from "@/components/ui/use-toast"
import { getAnalyticsTools, getIndustries, getPlatforms, getProjects} from "@/app/actions"
import { ProjectSetupSidebar } from "@/components/project-setup-sidebar"
import { SmartScanStep } from "@/components/smart-scan-step"
import { ScanResultStep } from "@/components/scan-result-step"
import { AuditDepthDialog, type AuditDepthConfirmPayload } from "@/components/audit-depth-dialog"
import {
  getDetectedTools,
  persistDetectedAuditTypesForProject,
  resolveDetectedToolsString,
} from "@/lib/quick-scan-detected-tools"
import { AuditApiService, primaryAuditRunSlot, resolveDiscoveryModeForApi } from "@/lib/audit-api"
import { saveActiveAuditSession } from "@/lib/active-audit-session"
import {
  persistProjectSelectedTool,
  resolveProjectAnalyticsToolFromSelection,
} from "@/lib/project-analytics-tool"
import { useDuplicateProjectToolDialog } from "@/hooks/use-duplicate-project-tool-dialog"
import { useDiagnoseProjectRollback } from "@/hooks/use-diagnose-project-rollback"

// Form validation schema based on backend requirements
// const formSchema = z.object({
//   projectName: z.string()
//     .min(3, "Project name must be at least 3 characters")
//     .max(100, "Project name must be less than 100 characters")
//     .regex(/^[a-zA-Z0-9\s]+$/, "Project name can only contain letters, numbers, and spaces")
//     .refine((val) => !/^\s+|\s+$/.test(val), "Project name cannot start or end with spaces"),
//   platform: z.string().min(1, "Please select a platform"),
//   domainUrl: z.string()
//     .min(1, "Domain URL is required")
//     .regex(/^(?:[a-zA-Z0-9-]+\.)+[a-zA-Z]{2,}$/, "Please enter a valid domain URL (eg., www.example.com)")
//     .refine(val => !val.includes('://'), "Do not include http:// or https://"),
//   analyticsTool: z.string().min(1, "Please select an analytics tool"),
//   description: z.string()
//     .max(200, "Description must be less than 200 characters")
//     .optional(),
//   industry: z.string().min(1, "Please select an industry"),
//   industryId: z.number().optional(),
//   environment: z.string().min(1, "Please select an environment"),
// })
const formSchema = z.object({
  projectName: z.string()
    .min(3, "Project name must be at least 3 characters")
    .max(100, "Project name must be less than 100 characters")
    .regex(/^[a-zA-Z0-9\s]+$/, "Project name can only contain letters, numbers, and spaces")
    .refine((val) => !/^(\s+|\s+)$/.test(val), "Project name cannot start or end with spaces"),
  prodUrl: z.string()
    .min(1, "Domain URL is required")
    .refine(async (url) => {
      const key = normalizeProjectUrl(url)
      if (!key) return false
      try {
        const existingProjects = await getProjects()
        const urlExists = existingProjects.some((p: any) => {
          const existing = normalizeProjectUrl(p?.project_domain_url || p?.url || "")
          return existing && existing === key
        })
        return !urlExists
      } catch (error) {
        console.error("Error validating project URL:", error)
        // Don't block project creation if validation fetch fails; backend will still enforce uniqueness.
        return true
      }
    }, {
      message: "A project with this URL already exists. Please use a different URL.",
    }),
  // platform: z.string().min(1, "Please select a platform"),
  industry: z.string().min(1, "Please select an industry"),
  industryId: z.number().optional(),
  // analyticsTool: z.string().min(1, "Please select an analytics tool"),
})

function normalizeProjectUrl(input: string): string {
  let s = String(input || "").trim().toLowerCase()
  if (!s) return ""
  s = s.replace(/^https?:\/\//, "")
  s = s.replace(/^www\./, "")
  // drop query/hash
  s = s.split("#")[0]
  s = s.split("?")[0]
  // keep only host (strip any path)
  s = s.split("/")[0]
  return s.trim()
}

type ProjectFormValues = z.infer<typeof formSchema>

interface CreateProjectFormProps {
  readonly onSuccess: () => void
  readonly onProjectCreated?: () => void
}

interface SelectOption {
  id: number
  name: string
}

export function CreateProjectForm({ onSuccess, onProjectCreated }: CreateProjectFormProps) {
  const navigate = useNavigate()
  const { toast } = useToast()
  const {
    beginFlow: beginDiagnoseFlow,
    clearFlow: clearDiagnoseFlow,
    markFlowCommitted: markDiagnoseFlowCommitted,
    setDepthDialogOpen,
    handleDuplicateAcknowledge,
    handleDepthDialogClose,
  } = useDiagnoseProjectRollback({
    onRolledBack: () => {
      setCreatedProject(null)
      setScanResults(null)
      setCurrentStep(1)
      onProjectCreated?.()
    },
  })
  const { handleConflict: baseHandleConflict, dialog: duplicateProjectDialog } =
    useDuplicateProjectToolDialog({
      onAcknowledge: handleDuplicateAcknowledge,
    })
  const handleDiagnoseConflict = useCallback(
    (error: unknown) => baseHandleConflict(error),
    [baseHandleConflict]
  )
  const [currentStep, setCurrentStep] = useState(1)
  const [isLoading, setIsLoading] = useState(false)
  const [createdProject, setCreatedProject] = useState<{
    id: number
    name: string
    url: string
    analyticsTool?: string
    detectedTools?: string
  } | null>(null)
  const [scanResults, setScanResults] = useState<any>(null)
  const [industries, setIndustries] = useState<SelectOption[]>([])
  const [platforms, setPlatforms] = useState<SelectOption[]>([])
  const [analyticsTools, setAnalyticsTools] = useState<SelectOption[]>([])
  const [isAdminUser, setIsAdminUser] = useState(false)
  const [showAuditDepthDialog, setShowAuditDepthDialog] = useState(false)

  useEffect(() => {
    setDepthDialogOpen(showAuditDepthDialog)
  }, [showAuditDepthDialog, setDepthDialogOpen])

  useEffect(() => {
    try {
      const rawUser = sessionStorage.getItem("user") || localStorage.getItem("user")
      const parsed = rawUser ? (JSON.parse(rawUser) as { role?: string }) : null
      setIsAdminUser(String(parsed?.role || "").toLowerCase() === "admin")
    } catch {
      setIsAdminUser(false)
    }
  }, [])

  useEffect(() => {
    const fetchDropdownData = async () => {
      try {
        const [
            fetchedIndustries,
            fetchedPlatforms,
            fetchedAnalyticsTools
        ] = await Promise.all([
            getIndustries(),
            getPlatforms(),
            getAnalyticsTools()
        ]);
        setIndustries(fetchedIndustries || []);
        setPlatforms(fetchedPlatforms || []);
        setAnalyticsTools(fetchedAnalyticsTools || []);
      } catch (error) {
        console.error("Failed to fetch form data:", error)
        toast({
          title: "Error",
          description: "Failed to load necessary form data.",
          variant: "destructive",
        })
      }
    }
    fetchDropdownData()
  }, [])

  const form = useForm<ProjectFormValues>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    defaultValues: {
      projectName: "",
      prodUrl: "",
      // platform: "",
      industry: "",
      industryId: undefined,
      // analyticsTool: "",
    },
  })

  async function onSubmit(values: ProjectFormValues) {
    setIsLoading(true)
    try {
      const project = await ProjectsApi.createProject({
        projectName: values.projectName,
        platform: "Web", // Default value since field is commented out
        prodUrl: values.prodUrl,
        industry: values.industry,
        industryId: values.industryId,
        // Do not default analytics tool while detection is pending.
      })
      setCreatedProject({
        id: project.id,
        name: project.name ?? project.project_name ?? values.projectName,
        url: project.project_domain_url || values.prodUrl,
      })
      beginDiagnoseFlow(project.id)
      toast({
        title: "Success!",
        description: "Project created successfully.",
      })
      // Refresh projects list in background
      if (onProjectCreated) {
        onProjectCreated()
      }
      // Move to step 2 (Smart Scan)
      setCurrentStep(2)
    } catch (error) {
      console.error("Failed to create project:", error)
      toast({
        title: "Error",
        description: "Failed to create project. Please try again.",
        variant: "destructive",
      })
    } finally {
      setIsLoading(false)
    }
  }

  const handleSmartScanComplete = useCallback((results: any) => {
    // Store scan results
    setScanResults(results)
    // Persist what the scan detected so the dashboard tables reflect it (the home-page
    // diagnose flow does the same; without this the wizard path never stores detected tools).
    const projectId = createdProject?.id
    if (projectId) {
      persistDetectedAuditTypesForProject(projectId, results)
      const detectedToolsString = resolveDetectedToolsString(results)
      setCreatedProject((prev) => (prev ? { ...prev, detectedTools: detectedToolsString } : prev))
      ProjectsApi.updateProject(projectId, { detectedTools: detectedToolsString }).catch(
        (error) => {
          console.warn("Failed to persist detected analytics tools:", error)
        }
      )
    }
    // Move to step 3 (Scan Result)
    setCurrentStep(3)
  }, [createdProject?.id])

  const handleToolSelected = useCallback(
    async (tool: string) => {
      if (!createdProject?.id) return
      try {
        await persistProjectSelectedTool(createdProject.id, tool)
        setCreatedProject((prev) => (prev ? { ...prev, analyticsTool: tool } : prev))
        onProjectCreated?.()
      } catch (error) {
        if (handleDiagnoseConflict(error)) {
          throw error
        }
        throw error
      }
    },
    [createdProject?.id, onProjectCreated, handleDiagnoseConflict]
  )

  const handleRunAudit = () => {
    if (!createdProject) {
      toast({
        title: "Error",
        description: "Project information is missing. Please try again.",
        variant: "destructive",
      })
      return
    }

    if (!isAdminUser) {
      void handleAuditDepthConfirm({
        depth: "25",
        auditType: "adobe_launch",
        interactionScope: [],
        showInfrastructureIssues: true,
      })
      return
    }

    setShowAuditDepthDialog(true)
  }

  const handleAuditDepthConfirm = async (payload: AuditDepthConfirmPayload) => {
    markDiagnoseFlowCommitted()
    // Validate inputs
    if (!createdProject) {
      toast({
        title: "Error",
        description: "Project information is missing. Please try again.",
        variant: "destructive",
      })
      return
    }

    // Validate depth
    const cleanDepth =
      payload.depth === "manual_entry" ? "single" : String(payload.depth).trim()
    if (!cleanDepth) {
      toast({
        title: "Error",
        description: "Please select an audit depth.",
        variant: "destructive",
      })
      return
    }

    // Prevent multiple submissions
    if (isLoading) {
      return
    }

    setIsLoading(true)
    try {
      const analyticsTool = resolveProjectAnalyticsToolFromSelection({
        selectedToolIds: payload.selectedToolIds,
        auditType: payload.auditType,
      })
      if (analyticsTool) {
        try {
          await persistProjectSelectedTool(createdProject.id, analyticsTool)
          setCreatedProject((prev) => (prev ? { ...prev, analyticsTool } : prev))
          onProjectCreated?.()
        } catch (toolError) {
          if (handleDiagnoseConflict(toolError)) {
            setIsLoading(false)
            return
          }
          console.warn("Failed to persist selected analytics tool:", toolError)
        }
      }

      const cleanAuditType =
        payload.auditType === "aep_websdk"
          ? "aep_websdk"
          : payload.auditType === "gtm"
            ? "gtm"
            : "launch"
      const discoveryMode = resolveDiscoveryModeForApi(payload.discoveryMode)

      // Prepare the audit URL - add https:// if not present
      let auditUrl = createdProject.url
      if (!auditUrl.startsWith('http://') && !auditUrl.startsWith('https://')) {
        auditUrl = `https://${auditUrl}`
      }

      // Start the audit
      const result = await AuditApiService.runAnalyticsPresenceAudit({
        project_id: createdProject.id,
        url: auditUrl,
        ...(payload.urls && payload.urls.length > 0 ? { urls: payload.urls } : {}),
        enable_proxy_rotation: true,
        max_concurrent: 3,
        audit_depth: cleanDepth,
        audit_type: cleanAuditType,
        ...(payload.interactionScope.length > 0
          ? {
              interaction_scope: payload.interactionScope,
              show_infrastructure_issues: payload.showInfrastructureIssues,
            }
          : {}),
        discovery_mode: discoveryMode,
      })
      const primary = primaryAuditRunSlot(result)

      // Show success message
      toast({
        title: "Audit Started!",
        description: "Your audit has been started successfully. Redirecting...",
      })

      if (primary.audit_session_id) {
        saveActiveAuditSession({
          auditSessionId: primary.audit_session_id,
          auditId: primary.audit_id ?? null,
          projectId: createdProject.id,
          auditDepth: cleanDepth,
          auditType: cleanAuditType,
          interactionScope: payload.interactionScope.length > 0 ? payload.interactionScope : undefined,
          showInfrastructureIssues: payload.showInfrastructureIssues,
        })
      }

      setShowAuditDepthDialog(false)
      clearDiagnoseFlow()

      // Small delay to show toast, then close modal and redirect
      setTimeout(() => {
        // Close modal first
        onSuccess()
        
        // Redirect to audit page with all necessary parameters
        const auditPageUrl = `/audit?fromNewTab=true&projectId=${createdProject.id}&auditId=${primary.audit_id ?? ''}&auditSessionId=${primary.audit_session_id ?? ''}&auditDepth=${encodeURIComponent(cleanDepth)}&auditType=${encodeURIComponent(cleanAuditType)}`
        navigate(auditPageUrl)
      }, 500)
    } catch (error: any) {
      console.error("Failed to start audit:", error)
      const errorMessage = error?.message || error?.response?.data?.detail || "Unknown error occurred"
      toast({
        title: "Error",
        description: `Failed to start audit: ${errorMessage}. Please try again.`,
        variant: "destructive",
      })
      setIsLoading(false)
    }
  }

  const handleUrlListAudit = () => {
    // URL-list audit is not supported in this modal flow yet.
    // Keep API compatibility with ScanResultStep and use standard audit flow.
    handleRunAudit()
  }

  const handleStartWithKpi = useCallback(() => {
    if (!createdProject?.id) {
      toast({
        title: "Error",
        description: "Project information is missing. Please try again.",
        variant: "destructive",
      })
      return
    }
    onSuccess()
    navigate(`/audit?projectId=${createdProject.id}`)
  }, [createdProject, navigate, onSuccess, toast])

  return (
    <div className="flex h-full overflow-hidden">
      <div className="w-80 flex-shrink-0 border-r border-border">
        <ProjectSetupSidebar currentStep={currentStep} />
      </div>
      {currentStep === 1 && (
        <div className="flex-1 bg-white p-8 overflow-hidden">
          <div className="mb-8">
            <h2 className="text-2xl font-semibold mb-2">Create New Project</h2>
            <p className="text-sm text-muted-foreground">
              Enter your website details to begin.
            </p>
          </div>
          <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6">
            <FormField
              control={form.control}
              name="projectName"
              render={({ field }) => (
                <FormItem className="relative">
                  <FormLabel className="text-gray-900 font-medium">Enter Project Name</FormLabel>
                  <FormControl>
                    <Input placeholder="Enter project name" {...field} />
                  </FormControl>
                  <div className="flex justify-between items-center">
                    <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
                    <span className="text-xs text-muted-foreground">
                      {field.value?.length || 0}/100
                    </span>
                  </div>
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="prodUrl"
              render={({ field }) => (
                <FormItem className="relative">
                  <FormLabel className="text-gray-900 font-medium">Enter Domain URL</FormLabel>
                  <FormControl>
                    <Input placeholder="Enter Domain URL" {...field} />
                  </FormControl>
                  <FormMessage className="mt-1 text-xs" />
                </FormItem>
              )}
            />

            {/* <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <FormField
                control={form.control}
                name="platform"
                render={({ field }) => (
                  <FormItem className="relative">
                    <FormLabel className="text-gray-900 font-medium">Choose Platform</FormLabel>
                    <FormControl>
                      <Select onValueChange={field.onChange} defaultValue={field.value}>
                        <FormControl>
                          <SelectTrigger>
                            <SelectValue placeholder="Enter Platform" />
                          </SelectTrigger>
                        </FormControl>
                        <SelectContent>
                          {platforms.map((platform) => (
                            <SelectItem key={platform.id} value={platform.name}>
                              {platform.name}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </FormControl>
                    <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
                  </FormItem>
                )}
              />
            </div> */}

            <FormField
                control={form.control}
                name="industry"
                render={({ field }) => (
                  <FormItem className="relative">
                    <FormLabel className="text-gray-900 font-medium">Choose Industry</FormLabel>
                    <Select
                      onValueChange={(value) => {
                        const selectedIndustry = industries.find(ind => ind.name === value);
                        field.onChange(value);
                        form.setValue('industryId', selectedIndustry?.id);
                      }}
                      defaultValue={field.value}
                    >
                      <FormControl>
                        <SelectTrigger>
                          <SelectValue placeholder="Enter Industry" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        {industries.map((industry) => (
                          <SelectItem 
                            key={industry.id} 
                            value={industry.name}
                          >
                            {industry.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                    <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
                  </FormItem>
                )}
            />

            {/* <FormField
              control={form.control}
              name="analyticsTool"
              render={({ field }) => (
                <FormItem className="relative">
                  <FormLabel className="text-gray-900 font-medium">Choose Analytics Tool</FormLabel>
                  <Select onValueChange={field.onChange} defaultValue={field.value}>
                    <FormControl>
                      <SelectTrigger>
                        <SelectValue placeholder="Select analytics tool" />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      {analyticsTools.map((tool) => (
                        <SelectItem key={tool.id} value={tool.name}>
                          {tool.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <FormMessage className="absolute left-0 top-full mt-1 text-xs" />
                </FormItem>
              )}
            /> */}

            <div className="flex justify-end">
              <Button 
                type="submit" 
                disabled={isLoading} 
                className="bg-[#22c55e] hover:bg-[#16a34a] text-white font-medium px-8 py-2 h-10 rounded-md shadow-sm transition-colors"
              >
                {isLoading ? "Creating..." : "Proceed"}
              </Button>
            </div>
          </form>
        </Form>
      </div>
      )}
      {currentStep === 2 && createdProject && (
        <SmartScanStep 
          projectId={createdProject.id}
          url={createdProject.url}
          onComplete={handleSmartScanComplete}
        />
      )}
      {currentStep === 3 && createdProject && (
        <ScanResultStep 
          scanResults={scanResults}
          onRunAudit={handleRunAudit}
          onUrlListAudit={handleUrlListAudit}
          hideUrlListAudit={true}
          isAdminUser={isAdminUser}
          onStartWithKpi={handleStartWithKpi}
          projectId={createdProject.id}
          onToolSelected={handleToolSelected}
        />
      )}
      {createdProject && (
        <AuditDepthDialog
          open={showAuditDepthDialog}
          onClose={() => {
            setShowAuditDepthDialog(false)
            handleDepthDialogClose()
          }}
          onConfirm={handleAuditDepthConfirm}
          projectName={createdProject.name}
          projectId={createdProject.id}
          defaultAuditType="adobe_launch"
          detectedToolsRaw={
            scanResults
              ? getDetectedTools(scanResults).tools.map((tool) => tool.label).join(", ")
              : undefined
          }
          startStep={1}
          skipReviewStep
          baseUrl={createdProject.url}
          allowAnyDomain={isAdminUser}
          maxManualUrls={100}
        />
      )}
      {duplicateProjectDialog}
    </div>
  )
}
