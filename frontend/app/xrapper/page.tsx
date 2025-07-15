"use client"

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
// import { Progress } from "@/components/ui/progress"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { CheckCircle, XCircle, Clock, Play, AlertTriangle, Search, Filter, ArrowDownWideNarrow, RotateCcw, Download } from "lucide-react"
import { useEffect, useState, useMemo } from "react"
import { getProjects, type Project, type ProjectStage, type ProjectStatus } from "@/app/actions"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog" // Added imports for Dialog
import { Input } from "@/components/ui/input" // Added Input import
import { Label } from "@/components/ui/label" // Added Label import
import { useRouter } from "next/navigation" // Added useRouter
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
import { ValidationApi, type ValidationResponse, type ValidationResults, type ValidationLogs } from "@/lib/api/validation-api"
import { useValidationApi } from "@/hooks/use-api-config"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { ScrollArea } from "@/components/ui/scroll-area"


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

const getStatusColor = (status: ProjectStatus) => {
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
      return "bg-blue-100 text-blue-800"
    case "Validate":
      return "bg-purple-100 text-purple-800"
    case "Design":
      return "bg-orange-100 text-orange-800"
    default:
      return "bg-gray-100 text-gray-800"
  }
}

export default function XrapperPage() {
  const [projects, setProjects] = useState<Project[]>([])
  const [isRunXrapperModalOpen, setIsRunXrapperModalOpen] = useState(false) // State for the new dialog
  const [dataLayerFile, setDataLayerFile] = useState<File | null>(null)
  const [domainInput, setDomainInput] = useState("")
  const router = useRouter()

  const [searchTerm, setSearchTerm] = useState("")
  const [filterIndustry, setFilterIndustry] = useState("")
  const [filterPlatform, setFilterPlatform] = useState("")
  const [filterTool, setFilterTool] = useState("")
  const [filterStage, setFilterStage] = useState("")
  const [filterStatus, setFilterStatus] = useState("")
  const [sortOrder, setSortOrder] = useState<"newest" | "oldest" | "">("newest")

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

  // Helper function to normalize URL input
  const normalizeUrl = (input: string): string => {
    if (!input) return input;
    
    const trimmed = input.trim().replace(/\/+$/, ''); // Remove trailing slashes
    
    // Add https:// if no protocol specified
    if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
      return `https://${trimmed}`;
    }
    
    return trimmed;
  };

  // Helper function to display normalized URL preview
  const getUrlPreview = (input: string): string => {
    if (!input) return '';
    return normalizeUrl(input);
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


  useEffect(() => {
    const fetchProjects = async () => {
      console.log('🔄 Fetching projects for Xrapper dashboard...');
      const fetchedProjects = await getProjects()
      console.log('📋 All fetched projects:', fetchedProjects.map(p => ({ id: p.id, name: p.name, stage: p.stage, status: p.status })));
      
      // Filter projects to show the same projects as Auto-Tag dashboard (XDR complete or Auto-Tag/Complete stage)
      const xrapperEligibleProjects = fetchedProjects.filter(project => {
        const isEligible = project.stage === "Deploy" || project.stage === "Complete";
        console.log(`Project ${project.id} (${project.name}): stage=${project.stage}, eligible=${isEligible}`);
        return isEligible;
      });
      
      console.log('✅ Xrapper eligible projects (same as Auto-Tag):', xrapperEligibleProjects.map(p => ({ id: p.id, name: p.name, stage: p.stage })));
      setProjects(xrapperEligibleProjects)
    }
    
    fetchProjects()
    setCurrentMainStep("xrapper")
    setCurrentSubStep("run-xrapper")
  }, [])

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
        console.log('✅ Python service connection test result:', isConnected);
      } catch (error) {
        console.error('❌ Python service connection test failed:', error);
        setPythonServiceConnected(false);
      }
    }
    
    testPythonConnection()
  }, [validationApi.isReady])

  // Listen for project status updates
  useEffect(() => {
    const channel = new BroadcastChannel('project-updates');
    channel.onmessage = (event) => {
      console.log('📡 Xrapper dashboard received broadcast:', event.data);
      if (event.data.type === 'PROJECT_STATUS_UPDATED') {
        console.log('🔄 Refreshing Xrapper dashboard due to status update...');
        // Refresh the projects list when status is updated
        const fetchProjects = async () => {
          const fetchedProjects = await getProjects()
          console.log('📋 Refreshed projects:', fetchedProjects.map(p => ({ id: p.id, name: p.name, stage: p.stage, status: p.status })));
          
          // Filter projects to show the same projects as Auto-Tag dashboard (XDR complete or Auto-Tag/Complete stage)
          const xrapperEligibleProjects = fetchedProjects.filter(project => {
            const isEligible = project.stage === "Deploy" || project.stage === "Complete";
            console.log(`Project ${project.id} (${project.name}): stage=${project.stage}, eligible=${isEligible}`);
            return isEligible;
          });
          
          console.log('✅ Updated Xrapper eligible projects (same as Auto-Tag):', xrapperEligibleProjects.map(p => ({ id: p.id, name: p.name, stage: p.stage })));
          setProjects(xrapperEligibleProjects)
        }
        fetchProjects()
      }
    };

    return () => {
      channel.close();
    };
  }, []);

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
          project.analyticsTool.toLowerCase().includes(searchTerm.toLowerCase()),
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
      currentProjects = currentProjects.filter((project) => project.status === filterStatus)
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
  const uniqueStatuses = useMemo(() => [...new Set(projects.map((p) => p.status))], [projects])

  // Find a project to use for the "Run Xrapper" button, e.g., the first one
  const defaultProjectId = projects.length > 0 ? projects[0].id : null

  const handleProceedXrapper = async () => {
    if (defaultProjectId) {
      try {
        setValidationError(null)
        setShowValidationResults(false)
        setValidationResponse(null)
        setValidationResults(null)
        setValidationLogs(null)
        // Store project info for results page
        sessionStorage.setItem("xrapper_project_id", String(defaultProjectId));
        sessionStorage.setItem("xrapper_project_name", domainInput || `Project ${defaultProjectId}`);
        if (domainInput) {
          sessionStorage.setItem("xrapper_project_domain", domainInput);
        }
        // Call the validation API (fire and forget)
        const normalizedUrl = normalizeUrl(domainInput);
        const validationPayload = {
          project_id: defaultProjectId,
          website_url: normalizedUrl || undefined,
          headless: true
        }
        ValidationApi.validateSync(validationPayload)
        router.push('/xrapper/results')
        setIsRunXrapperModalOpen(false)
      } catch (error) {
        setValidationError(error instanceof Error ? error.message : 'Validation failed')
      }
    }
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
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center justify-between space-y-2">
      <div className="space-y-1">
        <div className="flex items-center space-x-4">
          <div>
            <h2 className="text-3xl font-bold tracking-tight">Validate Dashboard</h2>
          </div>
          {pythonServiceConnected !== null && (
            <div className="flex items-center space-x-2">
              <div className={`w-2 h-2 rounded-full ${pythonServiceConnected ? 'bg-green-500' : 'bg-red-500'}`}></div>
              <span className="text-sm text-muted-foreground">
                Validation: {pythonServiceConnected ? 'Activated' : 'Deactivated'}
              </span>
            </div>
          )}
        </div>
        <p className="text-sm text-muted-foreground">Ensure all tags fire correctly for clean, reliable data</p>
        </div>
        <div className="flex items-center space-x-2">
          {defaultProjectId && (
            <Dialog open={isRunXrapperModalOpen} onOpenChange={setIsRunXrapperModalOpen}>
              <DialogTrigger asChild>
                <Button>
                  <Play className="mr-2 h-4 w-4" />
                  Run Validation
                </Button>
              </DialogTrigger>
              <DialogContent className="sm:max-w-[425px]">
                <DialogHeader>
                  <DialogTitle>Run Validate Process</DialogTitle>
                  <DialogDescription>
                    Upload your data layer and provide the domain to start the validation.
                  </DialogDescription>
                </DialogHeader>
                <div className="grid gap-4 py-4">
                  <div className="space-y-2">
                    <Label htmlFor="dataLayerUpload">Upload Data Layer</Label>
                    <Input
                      id="dataLayerUpload"
                      type="file"
                      onChange={(e) => setDataLayerFile(e.target.files ? e.target.files[0] : null)}
                    />
                    {dataLayerFile && <p className="text-sm text-muted-foreground">Selected: {dataLayerFile.name}</p>}
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="domainInput">Give Domain</Label>
                    <Input
                      id="domainInput"
                      placeholder="xerabank.xerago.com or https://your-website.com"
                      value={domainInput}
                      onChange={(e) => setDomainInput(e.target.value)}
                    />
                    {domainInput && (
                      <p className="text-sm text-muted-foreground">
                        Will validate: <span className="font-mono text-blue-600">{getUrlPreview(domainInput)}</span>
                      </p>
                    )}
                  </div>
                </div>
                <div className="flex justify-end">
                  <Button 
                    onClick={handleProceedXrapper} 
                    disabled={pythonServiceConnected === false}
                  >
                    Validate Xrapper
                  </Button>
                </div>
              </DialogContent>
            </Dialog>
          )}
        </div>
      </div>

      {/* Stats Summary */}
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Projects Validated</CardTitle>
            <CheckCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {validationResponse ? projects.length : 8}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Pages Passed</CardTitle>
            <CheckCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {validationResponse ? validationResponse.validation_summary.passed_pages : 156}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Pages Failed</CardTitle>
            <XCircle className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {validationResponse ? validationResponse.validation_summary.failed_pages : 12}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium">Total Pages Scanned</CardTitle>
            <Clock className="h-7 w-7 text-[rgba(41,44,137,1)]" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {validationResponse ? validationResponse.validation_summary.scanned_pages : 4}
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Validation Results Section */}
      {showValidationResults && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-2xl font-semibold tracking-tight">Validation Results</h3>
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
                        <p className="text-2xl font-bold">{validationResponse.validation_summary.status}</p>
                      </div>
                      <div className="space-y-2">
                        <p className="text-sm font-medium text-muted-foreground">Total Pages</p>
                        <p className="text-2xl font-bold">{validationResponse.validation_summary.total_pages}</p>
                      </div>
                      <div className="space-y-2">
                        <p className="text-sm font-medium text-muted-foreground">Scanned Pages</p>
                        <p className="text-2xl font-bold">{validationResponse.validation_summary.scanned_pages}</p>
                      </div>
                      <div className="space-y-2">
                        <p className="text-sm font-medium text-muted-foreground">Execution Time</p>
                        <p className="text-2xl font-bold">{validationResponse.validation_summary.execution_time}</p>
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
                      {validationResults.results.summary && (
                        <div>
                          <h4 className="font-semibold mb-2">Summary</h4>
                          <pre className="bg-muted p-4 rounded-lg overflow-auto text-sm">
                            {JSON.stringify(validationResults.results.summary, null, 2)}
                          </pre>
                        </div>
                      )}
                      
                      {validationResults.results.errors && (
                        <div>
                          <h4 className="font-semibold mb-2">Errors</h4>
                          <pre className="bg-muted p-4 rounded-lg overflow-auto text-sm">
                            {JSON.stringify(validationResults.results.errors, null, 2)}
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
                            <div key={index} className="text-sm font-mono">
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
              onClick={() => setValidationError(null)}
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
      <div className="space-y-4">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-2">
          <div className="space-y-1">
            <h3 className="text-2xl font-semibold tracking-tight">Projects</h3>
          </div>
          <div className="flex items-center gap-2 w-full sm:w-auto">
            <div className="relative flex-1">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                type="search"
                placeholder="Search projects..."
                className="w-full rounded-lg bg-background pl-8"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
              />
            </div>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" size="icon" className="shrink-0">
                  <Filter className="h-4 w-4" />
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
                          {tool}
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
                <Button variant="outline" size="icon" className="shrink-0">
                  <ArrowDownWideNarrow className="h-4 w-4" />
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
        <div className="rounded-md border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Project Name</TableHead>
                <TableHead>Analytics Tool</TableHead>
                <TableHead>Platform</TableHead>
                <TableHead>Industry</TableHead>
                <TableHead>Status</TableHead>
                {/* <TableHead>Progress</TableHead> */}
                <TableHead>Created Date</TableHead>
                <TableHead>Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {paginatedProjects.map((project) => (
                <TableRow key={project.id}>
                  <TableCell className="font-medium">{project.name}</TableCell>
                  <TableCell>{project.analyticsTool}</TableCell>
                  <TableCell>{project.platform}</TableCell>
                  <TableCell>{project.industry}</TableCell>
                  <TableCell>
                    <Badge className={getStatusColor(project.status)}>{project.status}</Badge>
                  </TableCell>
                  {/* <TableCell>
                    <div className="flex items-center gap-2">
                      <Progress value={project.status === "Validated" ? 100 : project.status === "In Progress" ? 50 : 25} className="w-16" />
                      <span className="text-xs text-muted-foreground">{project.status === "Validated" ? 100 : project.status === "In Progress" ? 50 : 25}%</span>
                    </div>
                  </TableCell> */}
                  <TableCell>{project.createdDate}</TableCell>
                  <TableCell>
                    <div className="flex items-center space-x-2">
                      <Button
                        variant="link"
                        className="p-0 h-auto"
                        onClick={async () => {
                          try {
                            setValidationError(null)
                            setShowValidationResults(false)
                            setValidationResponse(null)
                            setValidationResults(null)
                            setValidationLogs(null)
                            // Store project info for results page
                            sessionStorage.setItem("xrapper_project_id", String(project.id));
                            sessionStorage.setItem("xrapper_project_name", project.name);
                            if (project.domain) {
                              sessionStorage.setItem("xrapper_project_domain", project.domain);
                            }
                            // Call the validation API (fire and forget)
                            const normalizedProjectUrl = normalizeUrl(project.domain || '');
                            const validationPayload = {
                              project_id: project.id,
                              website_url: normalizedProjectUrl || undefined,
                              headless: false
                            }
                            ValidationApi.validateSync(validationPayload)
                            router.push('/xrapper/results')
                          } catch (error) {
                            setValidationError(error instanceof Error ? error.message : 'Validation failed')
                          }
                        }}
                        disabled={pythonServiceConnected === false}
                      >
                        Validate Xrapper
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
        {/* Pagination Controls */}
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
      </div>
    </div>
  )
}
