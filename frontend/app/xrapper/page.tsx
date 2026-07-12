"use client"

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { CheckCircle, XCircle, Clock, Play, AlertTriangle, Search, Filter, ArrowDownWideNarrow, RotateCcw, Download, Eye } from "lucide-react"
import { useEffect, useState, useMemo, useCallback } from "react"
import { getProjects, type Project, type ProjectStage, type ProjectStatus, getXrapperValidatedProjectsCount } from "@/app/actions"
import { Input } from "@/components/ui/input" // Added Input import
import { useNavigate } from "react-router-dom"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  DropdownMenuSub,
  DropdownMenuSubTrigger,
  DropdownMenuSubContent,
} from "@/components/ui/dropdown-menu"

import { useProgress } from "@/context/progress-context"
import { ProjectPagination } from "@/components/project-pagination"
import {
  beginValidateSyncRequest,
  ValidationApi,
  type ValidationRequest,
  type ValidationResponse,
  type ValidationResults,
  type ValidationLogs,
} from "@/lib/api/validation-api"
import { useValidationApi } from "@/hooks/use-api-config"
import { analyticsToolToValidationType } from "@/lib/validation-analytics-type"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ScrollArea } from "@/components/ui/scroll-area"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { StatCardValue } from "@/components/stat-card-value"
import { cn } from "@/lib/utils"
import { getStoredUserRole, isViewerRole } from "@/lib/user-roles"


const getStatusIcon = (status: string) => {
  switch (status) {
    case "Validated":
      return <CheckCircle className="h-4 w-4 text-green-500" />
    case "Completed":
      return <CheckCircle className="h-4 w-4 text-green-500" />
    case "In Progress":
      return <Clock className="h-4 w-4 text-blue-500" />
    case "Warning":
      return <AlertTriangle className="h-4 w-4 text-yellow-500" />
    case "Issue":
      return <XCircle className="h-4 w-4 text-red-500" />
    default:
      return <AlertTriangle className="h-4 w-4 text-gray-500" />
  }
}

// Helper function to get validate-specific status based on validate_status only
const getValidateStatus = (validateStatus: number): "Validated" | "In Progress" => {
  return validateStatus === 100 ? "Validated" : "In Progress";
};

const getStatusColor = (status: string) => {
  switch (status) {
    case "Validated":
      return "bg-green-100 text-green-800"
    case "Completed":
      return "bg-green-100 text-green-800"
    case "In Progress":
      return "bg-blue-100 text-blue-800"
    case "Warning":
      return "bg-yellow-100 text-yellow-800"
    case "Issue":
      return "bg-red-100 text-red-800"
    default:
      return "bg-gray-100 text-gray-800"
  }
}

const getStageColor = (stage: ProjectStage) => {
  switch (stage) {
    case "Complete":
      return "bg-green-100 text-green-800"
    case "Deploy":
      return "bg-teal-100 text-teal-800"
    case "Validate":
      return "bg-purple-100 text-purple-800"
    case "Design":
      return "bg-orange-100 text-orange-800"
    default:
      return "bg-gray-100 text-gray-800"
  }
}

const displayAnalyticsToolLabel = (toolRaw: unknown): string => {
  const tool = String(toolRaw ?? "").trim()
  const lower = tool.toLowerCase()
  if (
    lower === "adobe experience platform web sdk" ||
    lower.includes("experience platform web sdk") ||
    lower.includes("aep web sdk") ||
    lower === "adobe web sdk"
  ) {
    return "AEP"
  }
  return tool
}

const analyticsToolSearchText = (toolRaw: unknown): string => {
  const tool = String(toolRaw ?? "").trim()
  const lower = tool.toLowerCase()
  if (
    lower === "adobe experience platform web sdk" ||
    lower.includes("experience platform web sdk") ||
    lower.includes("aep web sdk") ||
    lower === "adobe web sdk"
  ) {
    return `${lower} aep`
  }
  return lower
}

export default function XrapperPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [isProjectsLoading, setIsProjectsLoading] = useState(true)
  const navigate = useNavigate()

  const [searchTerm, setSearchTerm] = useState("")
  const [filterIndustry, setFilterIndustry] = useState("")
  const [filterPlatform, setFilterPlatform] = useState("")
  const [filterTool, setFilterTool] = useState("")
  const [filterStage, setFilterStage] = useState("")
  const [filterStatus, setFilterStatus] = useState("")
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest" | "">("newest")

  // State for validated projects count
  const [validatedProjectsCount, setValidatedProjectsCount] = useState<number>(0)
  const [validationInitiatedCount, setValidationInitiatedCount] = useState<number>(0)
  const [isCountsLoading, setIsCountsLoading] = useState(true)

  const { setCurrentMainStep, setCurrentSubStep } = useProgress()

  // Pagination state
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);

  // Validation API state
  const [validationResponse, setValidationResponse] = useState<ValidationResponse | null>(null)
  const [validationResults, setValidationResults] = useState<ValidationResults | null>(null)
  const [validationLogs, setValidationLogs] = useState<ValidationLogs | null>(null)
  const [validationError, setValidationError] = useState<string | null>(null)
  const [showValidationResults, setShowValidationResults] = useState(false)
  const [refreshInterval, setRefreshInterval] = useState<NodeJS.Timeout | null>(null)
  const [pythonServiceConnected, setPythonServiceConnected] = useState<boolean | null>(null)
  const validationApi = useValidationApi()

  const isValidationConflictError = (err: unknown) => {
    const msg = err instanceof Error ? err.message : String(err)
    return msg.includes("409") || msg.toLowerCase().includes("already in progress")
  }

  const startValidationRequest = (payload: ValidationRequest) => {
    const pending = beginValidateSyncRequest(payload)
    if (pending === null) {
      setValidationError("A validation is already running. Please wait until it finishes.")
      return false
    }
    setValidationError(null)
    pending.catch((err: unknown) => {
      if (isValidationConflictError(err)) {
        setValidationError(
          "A validation run is already in progress. Wait for it to finish before starting another.",
        )
      } else {
        setValidationError(err instanceof Error ? err.message : "Validation failed")
      }
    })
    return true
  }

  // Helper function to normalize URL input
  const normalizeUrl = (input: string): string => {
    if (!input) return input;
    if (input.length > 2048) return "";
    
    let trimmed = input.trim();
    
    // Remove trailing slashes safely
    while (trimmed.endsWith('/')) {
      trimmed = trimmed.slice(0, -1);
    }
    
    // Add https:// if no protocol specified
    if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
      trimmed = `https://${trimmed}`;
    }

    try {
      const u = new URL(trimmed);
      const host = u.hostname.toLowerCase();
      if (!host.startsWith('www.')) {
        const labels = host.split('.');
        const compoundSuffixes = new Set([
          'co.uk','com.au','co.in','com.sg','com.hk','com.vn','com.kh','com.my','co.nz','com.ph','com.id'
        ]);
        if (labels.length === 2 || (labels.length === 3 && compoundSuffixes.has(`${labels[1]}.${labels[2]}`))) {
          u.hostname = `www.${host}`;
        }
      }
      return u.toString();
    } catch {
      return trimmed;
    }
  };

  const refreshValidationData = async () => {
    try {
      if (validationResponse) {
        const results = await ValidationApi.getResults()
        setValidationResults(results)
        
        const logs = await ValidationApi.getLogs()
        setValidationLogs(logs)
      }
    } catch (error) {
      console.error('Error refreshing validation data:', error)
    }
  }

  // Helper function to filter eligible projects for Xrapper
  const filterEligibleProjects = (fetchedProjects: Project[]) => {
    return fetchedProjects.filter(project => {
      const isEligible = project.stage === "Validate" || project.stage === "Complete";
      console.log(`Project ${project.id} (${project.name}): stage=${project.stage}, eligible=${isEligible}`);
      return isEligible;
    });
  };

  // Helper function to log projects data
  const logProjectsData = (projects: Project[], label: string) => {
    console.log(label, projects.map(p => ({ id: p.id, name: p.name, stage: p.stage, status: p.status })));
  };

  // Helper function to log eligible projects
  const logEligibleProjects = (projects: Project[]) => {
    console.log(' Xrapper eligible projects (same as Auto-Tag):', projects.map(p => ({ id: p.id, name: p.name, stage: p.stage })));
  };

  // Helper function to fetch and process projects
  const fetchAndProcessProjects = async () => {
    console.log('🔄 Fetching projects for Xrapper dashboard...');
    try {
      const fetchedProjects = await getProjects();
      logProjectsData(fetchedProjects, '📋 All fetched projects:');
      
      const xrapperEligibleProjects = filterEligibleProjects(fetchedProjects);
      logEligibleProjects(xrapperEligibleProjects);
      setProjects(xrapperEligibleProjects);
    } finally {
      setIsProjectsLoading(false)
    }
  };

  // Helper function to refresh projects (used in broadcast listener)
  const refreshProjectsData = async () => {
    const fetchedProjects = await getProjects();
    logProjectsData(fetchedProjects, '📋 Refreshed projects:');
    
    const xrapperEligibleProjects = filterEligibleProjects(fetchedProjects);
    console.log(' Updated Xrapper eligible projects (same as Auto-Tag):', xrapperEligibleProjects.map(p => ({ id: p.id, name: p.name, stage: p.stage })));
    setProjects(xrapperEligibleProjects);
  };

  const fetchValidationCounts = useCallback(async () => {
    try {
      const counts = await getXrapperValidatedProjectsCount();
      setValidationInitiatedCount(counts.validation_initiated_count ?? 0);
      setValidatedProjectsCount(counts.validated_projects_count ?? 0);
    } finally {
      setIsCountsLoading(false)
    }
  }, []);

  // Helper function to handle broadcast messages
  const handleBroadcastMessage = useCallback((event: MessageEvent) => {
    console.log('📡 Xrapper dashboard received broadcast:', event.data);
    if (event.data.type === 'PROJECT_STATUS_UPDATED') {
      console.log('🔄 Refreshing Xrapper dashboard due to status update...');
      refreshProjectsData();
      // Also refresh validation metrics
      fetchValidationCounts();
    }
  }, [fetchValidationCounts]);

  useEffect(() => {
    fetchAndProcessProjects();
    setCurrentMainStep("xrapper");
    setCurrentSubStep("run-xrapper");
    fetchValidationCounts();
  }, [fetchValidationCounts, setCurrentMainStep, setCurrentSubStep]);

  // Separate effect for testing Python connection when validationApi is ready
  useEffect(() => {
    const testPythonConnection = async () => {
      if (!validationApi.isReady) {
        console.log('⏳ Waiting for validation API to be ready...');
        return;
      }
      
      console.log('🔗 Testing Python validation service connection...');
      try {
        const isConnected = await validationApi.testConnection();
        setPythonServiceConnected(isConnected);
        console.log(' Python service connection test result:', isConnected);
      } catch (error) {
        console.error('❌ Python service connection test failed:', error);
        setPythonServiceConnected(false);
      }
    };
    
    testPythonConnection();
  }, [validationApi.isReady]);

  // Listen for project status updates
  useEffect(() => {
    const channel = new BroadcastChannel('project-updates');
    channel.onmessage = handleBroadcastMessage;

    return () => {
      channel.close();
    };
  }, [handleBroadcastMessage]);

  // Cleanup refresh interval on unmount
  useEffect(() => {
    return () => {
      if (refreshInterval) {
        clearInterval(refreshInterval);
      }
    };
  }, [refreshInterval]);

  const filteredAndSortedProjects = useMemo(() => {
    let currentProjects = [...projects]

    // Apply search term
    if (searchTerm) {
      currentProjects = currentProjects.filter(
        (project) =>
          project.name.toLowerCase().includes(searchTerm.toLowerCase()) ||
          project.domain.toLowerCase().includes(searchTerm.toLowerCase()) ||
          analyticsToolSearchText(project.analyticsTool).includes(searchTerm.toLowerCase()),
      )
    }

    // Apply filters
    if (filterIndustry) {
      currentProjects = currentProjects.filter((project) => project.industry === filterIndustry)
    }
    if (filterPlatform) {
      currentProjects = currentProjects.filter((project) => project.platform === filterPlatform)
    }
    if (filterTool) {
      currentProjects = currentProjects.filter((project) => project.analyticsTool === filterTool)
    }
    if (filterStage) {
      currentProjects = currentProjects.filter((project) => project.stage === filterStage)
    }
    if (filterStatus) {
      currentProjects = currentProjects.filter(
        (project) => getValidateStatus(project.validateStatus) === filterStatus
      )
    }

    // Apply sort
    if (sortOrder === "newest") {
      currentProjects.sort((a, b) => new Date(b.createdDate).getTime() - new Date(a.createdDate).getTime())
    } else if (sortOrder === "oldest") {
      currentProjects.sort((a, b) => new Date(a.createdDate).getTime() - new Date(b.createdDate).getTime())
    }

    return currentProjects
  }, [projects, searchTerm, filterIndustry, filterPlatform, filterTool, filterStage, filterStatus, sortOrder])

  // Extract unique values for filter options
  const uniqueIndustries = useMemo(() => [...new Set(projects.map((p) => p.industry).filter((industry): industry is string => Boolean(industry)))], [projects])
  const uniquePlatforms = useMemo(() => [...new Set(projects.map((p) => p.platform))], [projects])
  const uniqueTools = useMemo(() => [...new Set(projects.map((p) => p.analyticsTool))], [projects])
  const uniqueStages = useMemo(() => [...new Set(projects.map((p) => p.stage))], [projects])
  const uniqueStatuses = useMemo(
    () => [...new Set(projects.map((p) => getValidateStatus(p.validateStatus)))],
    [projects]
  )

  const dashboardStats = useMemo(() => {
    const now = new Date()
    const monthStart = new Date(now.getFullYear(), now.getMonth(), 1)

    const validated = projects.filter((p) => getValidateStatus(p.validateStatus) === "Validated")
    const inProgress = projects.filter((p) => getValidateStatus(p.validateStatus) === "In Progress")
    const actionNeeded = projects.filter(
      (p) => p.stage === "Validate" && getValidateStatus(p.validateStatus) === "In Progress"
    )

    const validatedThisMonth = validated.filter((p) => {
      if (!p.createdDate) return false
      return new Date(p.createdDate) >= monthStart
    }).length

    return {
      validated: validated.length,
      validatedThisMonth,
      inProgress: inProgress.length,
      actionNeeded: actionNeeded.length,
    }
  }, [projects])

  const validateActionButtonClass =
    "border-primary/30 text-primary hover:bg-primary/5 hover:text-primary disabled:opacity-50"

  const toggleStatusFilter = (status: string) => {
    setFilterStatus((prev) => (prev === status ? "" : status))
    setCurrentPage(1)
  }

  // Calculate paginated projects
  const paginatedProjects = useMemo(() => {
    const startIdx = (currentPage - 1) * pageSize;
    return filteredAndSortedProjects.slice(startIdx, startIdx + pageSize);
  }, [filteredAndSortedProjects, currentPage, pageSize]);

  // Calculate total pages
  const totalPages = Math.ceil(filteredAndSortedProjects.length / pageSize) || 1;

  // Reset to first page if filters/search change and current page is out of range
  useEffect(() => {
    if (currentPage > totalPages) {
      setCurrentPage(1);
    }
  }, [filteredAndSortedProjects, totalPages]);

  return (
    <div className="flex-1 space-y-6 overflow-x-hidden p-4 pt-6 md:p-8 max-w-full">
      <h2 className="text-xl font-bold tracking-tight text-[#202124] md:text-2xl">
        Validate Dashboard
      </h2>

      {/* Stats Summary */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
        <button
          type="button"
          className={cn(
            "flex h-[130px] flex-col rounded-xl border border-transparent p-5 text-left transition-all hover:shadow-md",
            "bg-[#E9F8EF]",
            filterStatus === "Validated" && "ring-2 ring-[#198754]"
          )}
          onClick={() => toggleStatusFilter("Validated")}
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold leading-5 text-[#202124]">Projects Validated</span>
            <CheckCircle className="h-6 w-6 text-[#198754]" strokeWidth={1.5} />
          </div>
          <StatCardValue
            isLoading={isCountsLoading}
            value={validatedProjectsCount}
            className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]"
          />
          <p className="mt-1 text-xs font-medium text-[#198754]">
            {dashboardStats.validatedThisMonth > 0
              ? `+${dashboardStats.validatedThisMonth} this month`
              : "this month"}
          </p>
        </button>

        <div
          className={cn(
            "flex h-[130px] flex-col rounded-xl border border-transparent p-5 text-left",
            "bg-[#EEF3FF]"
          )}
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold leading-5 text-[#202124]">Validation Initiated</span>
            <Play className="h-6 w-6 text-[#4F7FFF]" strokeWidth={1.5} />
          </div>
          <StatCardValue
            isLoading={isCountsLoading}
            value={validationInitiatedCount}
            className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]"
          />
          <p className="mt-1 text-xs font-medium text-[#5F6368]">total runs</p>
        </div>

        <button
          type="button"
          className={cn(
            "flex h-[130px] flex-col rounded-xl border border-transparent p-5 text-left transition-all hover:shadow-md",
            "bg-[#F3F4F4]",
            filterStatus === "In Progress" && "ring-2 ring-[#4F7FFF]"
          )}
          onClick={() => toggleStatusFilter("In Progress")}
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold leading-5 text-[#202124]">Yet to Validate</span>
            <Clock className="h-6 w-6 text-[#6B7280]" strokeWidth={1.5} />
          </div>
          <StatCardValue
            isLoading={isProjectsLoading}
            value={dashboardStats.inProgress}
            className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]"
          />
          <p className="mt-1 text-xs font-medium text-[#5F6368]">in queue</p>
        </button>

        <button
          type="button"
          className={cn(
            "flex h-[130px] flex-col rounded-xl border border-[#D1D5DB] bg-white p-5 text-left transition-all hover:shadow-md",
            filterStage === "Validate" && filterStatus === "In Progress" && "ring-2 ring-[#DC3545]"
          )}
          onClick={() => {
            const isActive = filterStage === "Validate" && filterStatus === "In Progress"
            if (isActive) {
              setFilterStage("")
              setFilterStatus("")
            } else {
              setFilterStage("Validate")
              setFilterStatus("In Progress")
            }
            setCurrentPage(1)
          }}
        >
          <div className="flex items-center justify-between">
            <span className="text-sm font-bold leading-5 text-[#202124]">Action Needed</span>
            <AlertTriangle className="h-6 w-6 text-[#F59E0B]" strokeWidth={1.5} />
          </div>
          <StatCardValue
            isLoading={isProjectsLoading}
            value={dashboardStats.actionNeeded}
            className="mt-3 text-3xl font-extrabold leading-tight text-[#202124]"
          />
          <p className="mt-1 text-xs font-medium text-[#DC3545]">needs review</p>
        </button>
      </div>

      {/* Validation Results Section */}
      {showValidationResults && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-semibold tracking-tight">Validation Results</h3>
            <div className="flex items-center gap-2">
              <Button 
                variant="outline" 
                size="sm"
                onClick={refreshValidationData}
              >
                <RotateCcw className="h-4 w-4 mr-2" />
                Refresh
              </Button>
              <Button 
                variant="outline" 
                onClick={() => {
                  setShowValidationResults(false)
                  // Stop auto-refresh
                  if (refreshInterval) {
                    clearInterval(refreshInterval)
                    setRefreshInterval(null)
                  }
                }}
              >
                Hide Results
              </Button>
            </div>
          </div>
          
          <Tabs defaultValue="summary" className="w-full">
            <TabsList className="grid w-full grid-cols-3">
              <TabsTrigger value="summary">Summary</TabsTrigger>
              <TabsTrigger value="results">Results</TabsTrigger>
              <TabsTrigger value="logs">Logs</TabsTrigger>
            </TabsList>
            
            <TabsContent value="summary" className="space-y-4">
              <Card>
                <CardHeader>
                  <CardTitle>Validation Summary</CardTitle>
                </CardHeader>
                <CardContent>
                  {validationResponse && (
                    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
                      <div className="space-y-2">
                        <p className="text-sm font-medium text-muted-foreground">Status</p>
                        <p className="text-xl font-bold">{validationResponse.validation_summary.status}</p>
                      </div>
                      <div className="space-y-2">
                        <p className="text-sm font-medium text-muted-foreground">Total Pages</p>
                        <p className="text-xl font-bold">{validationResponse.validation_summary.total_pages}</p>
                      </div>
                      <div className="space-y-2">
                        <p className="text-sm font-medium text-muted-foreground">Scanned Pages</p>
                        <p className="text-xl font-bold">{validationResponse.validation_summary.scanned_pages}</p>
                      </div>
                      <div className="space-y-2">
                        <p className="text-sm font-medium text-muted-foreground">Execution Time</p>
                        <p className="text-xl font-bold">{validationResponse.validation_summary.execution_time}</p>
                      </div>
                    </div>
                  )}
                  
                  {validationResponse && (
                    <div className="mt-6 grid gap-4 md:grid-cols-2">
                      <div className="space-y-2">
                        <p className="text-sm font-medium text-muted-foreground">Passed Pages</p>
                        <div className="flex items-center gap-2">
                          <CheckCircle className="h-5 w-5 text-green-500" />
                          <p className="text-xl font-bold text-green-600">{validationResponse.validation_summary.passed_pages}</p>
                        </div>
                      </div>
                      <div className="space-y-2">
                        <p className="text-sm font-medium text-muted-foreground">Failed Pages</p>
                        <div className="flex items-center gap-2">
                          <XCircle className="h-5 w-5 text-red-500" />
                          <p className="text-xl font-bold text-red-600">{validationResponse.validation_summary.failed_pages}</p>
                        </div>
                      </div>
                    </div>
                  )}
                  
                  {validationResponse?.validation_summary.message && (
                    <div className="mt-4 p-4 bg-muted rounded-lg">
                      <p className="text-sm text-muted-foreground">{validationResponse.validation_summary.message}</p>
                    </div>
                  )}
                  
                  {validationResponse?.validation_summary.results_files && (
                    <div className="mt-4 flex gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={async () => {
                          try {
                            const blob = await ValidationApi.downloadFile('summary_report.json')
                            const url = window.URL.createObjectURL(blob)
                            const a = document.createElement('a')
                            a.href = url
                            a.download = 'summary_report.json'
                            document.body.appendChild(a)
                            a.click()
                            window.URL.revokeObjectURL(url)
                            document.body.removeChild(a)
                          } catch (error) {
                            console.error('Error downloading summary report:', error)
                          }
                        }}
                      >
                        <Download className="h-4 w-4 mr-2" />
                        Download Summary
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={async () => {
                          try {
                            const blob = await ValidationApi.downloadFile('final_Error_log1.json')
                            const url = window.URL.createObjectURL(blob)
                            const a = document.createElement('a')
                            a.href = url
                            a.download = 'error_log.json'
                            document.body.appendChild(a)
                            a.click()
                            window.URL.revokeObjectURL(url)
                            document.body.removeChild(a)
                          } catch (error) {
                            console.error('Error downloading error log:', error)
                          }
                        }}
                      >
                        <Download className="h-4 w-4 mr-2" />
                        Download Error Log
                      </Button>
                    </div>
                  )}
                </CardContent>
              </Card>
            </TabsContent>
            
            <TabsContent value="results" className="space-y-4">
              <Card>
                <CardHeader>
                  <CardTitle>Detailed Results</CardTitle>
                </CardHeader>
                <CardContent>
                  {validationResults ? (
                    <div className="space-y-4">
                      {validationResults.summary && (
                        <div>
                          <h4 className="font-semibold mb-2">Summary</h4>
                          <pre className="bg-muted p-4 rounded-lg overflow-auto text-sm">
                            {JSON.stringify(validationResults.summary, null, 2)}
                          </pre>
                        </div>
                      )}
                      
                      {validationResults.errors && (
                        <div>
                          <h4 className="font-semibold mb-2">Errors</h4>
                          <pre className="bg-muted p-4 rounded-lg overflow-auto text-sm">
                            {JSON.stringify(validationResults.errors, null, 2)}
                          </pre>
                        </div>
                      )}
                    </div>
                  ) : (
                    <p className="text-muted-foreground">No detailed results available</p>
                  )}
                </CardContent>
              </Card>
            </TabsContent>
            
            <TabsContent value="logs" className="space-y-4">
              <Card>
                <CardHeader>
                  <CardTitle>Validation Logs</CardTitle>
                  <CardDescription>
                    Real-time logs from the validation process
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {validationLogs ? (
                    <div className="space-y-4">
                      <div className="flex items-center justify-between">
                        <p className="text-sm text-muted-foreground">
                          Total Logs: {validationLogs.total_logs}
                        </p>
                        <Button 
                          variant="outline" 
                          size="sm"
                          onClick={async () => {
                            try {
                              await ValidationApi.clearLogs()
                              setValidationLogs(null)
                            } catch (error) {
                              console.error('Error clearing logs:', error)
                            }
                          }}
                        >
                          Clear Logs
                        </Button>
                      </div>
                      
                      <ScrollArea className="h-96 w-full rounded-md border p-4">
                        <div className="space-y-2">
                          {validationLogs.logs.map((log, index) => (
                            <div key={`log-${index}-${log.slice(0, 20)}`} className="text-sm font-mono">
                              {log}
                            </div>
                          ))}
                        </div>
                      </ScrollArea>
                    </div>
                  ) : (
                    <p className="text-muted-foreground">No logs available</p>
                  )}
                </CardContent>
              </Card>
            </TabsContent>
          </Tabs>
        </div>
      )}

      {/* Validation Error Display */}
      {validationError && (
        <Card className="border-red-200 bg-red-50">
          <CardHeader>
            <CardTitle className="text-red-800">Validation Error</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-red-700">{validationError}</p>
            <Button 
              className="mt-4" 
              variant="outline"
              onClick={() => {
                console.info("Validation error dismiss: redirecting to validate log page")
                setValidationError(null)
                navigate("/validate/results")
              }}
            >
              Dismiss
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Python Service Connection Warning */}
      {pythonServiceConnected === false && (
        <Card className="border-yellow-200 bg-yellow-50">
          <CardHeader>
            <CardTitle className="text-yellow-800">Python Validation Service Unavailable</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-yellow-700 mb-4">
              The Python validation service is not reachable. Please ensure the backend server is running on port 8000.
            </p>
            <div className="flex gap-2">
              <Button 
                variant="outline"
                onClick={async () => {
                  try {
                    const isConnected = await validationApi.testConnection();
                    setPythonServiceConnected(isConnected);
                  } catch (error) {
                    console.error('Connection test failed:', error);
                  }
                }}
              >
                <RotateCcw className="h-4 w-4 mr-2" />
                Retry Connection
              </Button>
              <Button 
                variant="outline"
                onClick={() => window.open(`${validationApi.pythonApiUrl}/docs`, '_blank')}
              >
                Open API Docs
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Projects List */}
      <div className="website-list-panel space-y-4">
        <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
          <h3 className="text-base font-semibold text-[#202124]">Website Validation Results</h3>
          <div className="flex w-full items-center gap-2 sm:w-auto">
            <div className="relative min-w-[200px] flex-1 sm:w-[240px] sm:flex-none">
              <Search
                className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#9AA0A6]"
                strokeWidth={1.5}
              />
              <Input
                type="search"
                placeholder="Search projects..."
                className="h-10 w-full rounded-lg border-[#E8ECEF] bg-white pl-9 text-[13px] shadow-none placeholder:text-[#9AA0A6] focus-visible:ring-1 focus-visible:ring-primary/20"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="outline"
                  size="icon"
                  className="h-10 w-10 shrink-0 rounded-lg border-[#E8ECEF] bg-white shadow-none"
                >
                  <Filter className="h-4 w-4 text-[#5F6368]" strokeWidth={1.5} />
                  <span className="sr-only">Filter projects</span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-[200px]">
                <DropdownMenuLabel>Filter by</DropdownMenuLabel>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Industry</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup value={filterIndustry} onValueChange={setFilterIndustry}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
                      {uniqueIndustries.map((industry) => (
                        <DropdownMenuRadioItem key={industry} value={industry}>
                          {industry}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Platform</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup value={filterPlatform} onValueChange={setFilterPlatform}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
                      {uniquePlatforms.map((platform) => (
                        <DropdownMenuRadioItem key={platform} value={platform}>
                          {platform}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Analytics Tool</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup value={filterTool} onValueChange={setFilterTool}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
                      {uniqueTools.map((tool) => (
                        <DropdownMenuRadioItem key={tool} value={tool}>
                          {displayAnalyticsToolLabel(tool)}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Stage</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup value={filterStage} onValueChange={setFilterStage}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
                      {uniqueStages.map((stage) => (
                        <DropdownMenuRadioItem key={stage} value={stage}>
                          {stage}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
                <DropdownMenuSeparator />

                <DropdownMenuSub>
                  <DropdownMenuSubTrigger>Status</DropdownMenuSubTrigger>
                  <DropdownMenuSubContent>
                    <DropdownMenuRadioGroup value={filterStatus} onValueChange={setFilterStatus}>
                      <DropdownMenuRadioItem value="">All</DropdownMenuRadioItem>
                      {uniqueStatuses.map((status) => (
                        <DropdownMenuRadioItem key={status} value={status}>
                          {status}
                        </DropdownMenuRadioItem>
                      ))}
                    </DropdownMenuRadioGroup>
                  </DropdownMenuSubContent>
                </DropdownMenuSub>
              </DropdownMenuContent>
            </DropdownMenu>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="outline"
                  size="icon"
                  className="h-10 w-10 shrink-0 rounded-lg border-[#E8ECEF] bg-white shadow-none"
                >
                  <ArrowDownWideNarrow className="h-4 w-4 text-[#5F6368]" strokeWidth={1.5} />
                  <span className="sr-only">Sort projects</span>
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-[180px]">
                <DropdownMenuLabel>Sort by</DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuRadioGroup value={sortOrder} onValueChange={(value) => setSortOrder(value as "newest" | "oldest" | "")}>
                  <DropdownMenuRadioItem value="newest">Newest First</DropdownMenuRadioItem>
                  <DropdownMenuRadioItem value="oldest">Oldest First</DropdownMenuRadioItem>
                </DropdownMenuRadioGroup>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </div>
        <div className="overflow-x-auto rounded-lg border border-[#D1D5DB] bg-white">
          <Table>
            <TableHeader>
              <TableRow className="border-b border-[#D1D5DB] hover:bg-transparent">
                <TableHead className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Project Name</TableHead>
                <TableHead className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Analytics Tool</TableHead>
                <TableHead className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Platform</TableHead>
                <TableHead className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Industry</TableHead>
                <TableHead className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Status</TableHead>
                <TableHead className="dashboard-table-head px-5 py-3.5 text-left font-semibold">Created Date</TableHead>
                <TableHead className="dashboard-table-head px-5 py-3.5 text-center font-semibold">Result</TableHead>
                <TableHead className="dashboard-table-head px-5 py-3.5 text-center font-semibold">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {isProjectsLoading ? (
                <TableRow>
                  <TableCell colSpan={8} className="text-center py-8 text-muted-foreground">
                    Loading projects...
                  </TableCell>
                </TableRow>
              ) : paginatedProjects.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={8} className="text-center py-8 text-muted-foreground">
                    No projects found
                  </TableCell>
                </TableRow>
              ) : (
                paginatedProjects.map((project) => (
                  <TableRow key={project.id} className="border-b border-[#E8ECEF] hover:bg-[#F8F9FA]">
                    <TableCell className="px-5 py-3.5 font-medium text-[#202124]">{project.name}</TableCell>
                    <TableCell className="px-5 py-3.5 text-left text-[13px] text-[#5F6368]">
                      {displayAnalyticsToolLabel(project.analyticsTool)}
                    </TableCell>
                    <TableCell className="px-5 py-3.5 text-left text-[13px] text-[#5F6368]">{project.platform}</TableCell>
                    <TableCell className="px-5 py-3.5 text-left text-[13px] text-[#5F6368]">{project.industry}</TableCell>
                    <TableCell className="px-5 py-3.5 text-left">
                      <Badge className={getStatusColor(getValidateStatus(project.validateStatus))}>
                        {getValidateStatus(project.validateStatus)}
                      </Badge>
                    </TableCell>
                    <TableCell className="px-5 py-3.5 text-left text-[13px] text-[#5F6368]">{project.createdDate}</TableCell>
                    <TableCell className="px-5 py-3.5 text-center">
                      {project.validateStatus === 100 ? (
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-8 w-8 p-0 text-primary"
                          title="View validation result"
                          onClick={() => {
                            setValidationError(null)
                            sessionStorage.setItem("xrapper_project_id", String(project.id))
                            sessionStorage.setItem("xrapper_project_name", project.name)
                            if (project.domain) {
                              sessionStorage.setItem("xrapper_project_domain", project.domain)
                            }
                            sessionStorage.setItem("xrapper_view_only", "1")
                            navigate("/validate/results")
                          }}
                        >
                          <Eye className="h-4 w-4" />
                          <span className="sr-only">View</span>
                        </Button>
                      ) : (
                        <span className="text-sm text-muted-foreground">--</span>
                      )}
                    </TableCell>
                    <TableCell className="px-5 py-3.5 text-center">
                      {isViewerRole(getStoredUserRole()) ? (
                        <span className="text-sm text-muted-foreground">--</span>
                      ) : (
                      <Button
                        size="sm"
                        variant="outline"
                        className={cn("w-[95px] justify-center", validateActionButtonClass)}
                        onClick={async () => {
                          try {
                            setValidationError(null)
                            setShowValidationResults(false)
                            setValidationResponse(null)
                            setValidationResults(null)
                            setValidationLogs(null)
                            sessionStorage.setItem("xrapper_project_id", String(project.id));
                            sessionStorage.setItem("xrapper_project_name", project.name);
                            if (project.domain) {
                              sessionStorage.setItem("xrapper_project_domain", project.domain);
                            }
                            sessionStorage.removeItem("xrapper_view_only")
                            const normalizedProjectUrl = normalizeUrl(project.domain || '');
                            const validationPayload = {
                              project_id: project.id,
                              website_url: normalizedProjectUrl || undefined,
                              headless: false,
                              validation_type: analyticsToolToValidationType(project.analyticsTool),
                            }
                            if (!startValidationRequest(validationPayload)) return
                            navigate('/validate/results')
                          } catch (error) {
                            setValidationError(error instanceof Error ? error.message : 'Validation failed')
                          }
                        }}
                        disabled={pythonServiceConnected === false}
                      >
                        <Play className="mr-1 h-4 w-4" aria-hidden />
                        Validate
                      </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </div>
        {/* Pagination Controls */}
        {!isProjectsLoading && filteredAndSortedProjects.length > 0 && (
          <ProjectPagination
            currentPage={currentPage}
            totalPages={totalPages}
            totalCount={filteredAndSortedProjects.length}
            pageSize={pageSize}
            onPageChange={setCurrentPage}
            onPageSizeChange={(size) => {
              setPageSize(size);
              setCurrentPage(1); // Reset to first page on page size change
            }}
          />
        )}
      </div>
    </div>
  )
}
