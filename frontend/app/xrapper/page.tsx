"use client"

import { useEffect, useState, useRef } from "react"
import { useParams, useRouter } from "next/navigation"
import { getProjectById, type Project } from "@/app/actions"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { ArrowLeft, Download, Info, RotateCcw, Play, CheckCircle, XCircle, Loader2, Bug, AlertTriangle } from "lucide-react"
import Link from "next/link"
import { Badge } from "@/components/ui/badge"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"

// API Configuration
const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000"

// Debug logging function
const debugLog = (message: string, data?: any) => {
  const timestamp = new Date().toLocaleTimeString()
  console.log(`[${timestamp}] DEBUG:`, message, data || '')
}

// Types for API responses
interface AnalyticsTestRequest {
  base_url: string
  entry_url: string
  headless?: boolean
}

interface ApiStartResponse {
  job_id: string
  status: string
  headless_mode: boolean
  environment: string
  message: string
  check_status_url: string
  get_results_url: string
}

interface LogData {
  job_id: string
  logs: string[]
  total_logs: number
  last_updated: string
}

interface JobStatus {
  status: string // "running", "completed", "failed"
  message: string
  started_at: string
  completed_at?: string
}

interface AnalyticsResults {
  job_id: string
  raw_data: any
  validation_errors: any
  summary: {
    total_pages_tested: number
    pages_with_errors: number
    total_errors: number
    pages_tested: string[]
  }
}

export default function XrapperProcessPage() {
  const params = useParams()
  const router = useRouter()
  const projectId = Number.parseInt(params.id as string)

  const [project, setProject] = useState<Project | null>(null)
  const [loadingProject, setLoadingProject] = useState(true)
  const [projectError, setProjectError] = useState<string | null>(null)

  const [logs, setLogs] = useState<string[]>([])
  const [isProcessRunning, setIsProcessRunning] = useState(false)
  const [showCTAs, setShowCTAs] = useState(false)
  const [liveViewCountdown, setLiveViewCountdown] = useState(0)
  const [debugInfo, setDebugInfo] = useState<string[]>([])

  // API Integration State
  const [currentJobId, setCurrentJobId] = useState<string | null>(null)
  const [apiError, setApiError] = useState<string | null>(null)
  const [jobStatus, setJobStatus] = useState<JobStatus | null>(null)
  const [results, setResults] = useState<AnalyticsResults | null>(null)

  const logIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const processTimeoutRef = useRef<NodeJS.Timeout | null>(null)
  const countdownIntervalRef = useRef<NodeJS.Timeout | null>(null)
  const logPollingRef = useRef<NodeJS.Timeout | null>(null)

  const LIVE_VIEW_DURATION_SECONDS = 30

  // Add debug log helper
  const addDebugInfo = (message: string) => {
    const timestamp = new Date().toLocaleTimeString()
    const logEntry = `[${timestamp}] ${message}`
    setDebugInfo(prev => [...prev, logEntry])
    debugLog(message)
  }

  useEffect(() => {
    const fetchProject = async () => {
      try {
        setLoadingProject(true)
        const fetchedProject = await getProjectById(projectId)
        if (fetchedProject) {
          setProject(fetchedProject)
          addDebugInfo(`Project loaded: ${fetchedProject.name} - ${fetchedProject.domain}`)
          
          // Check for existing job in session storage with project-specific key
          const projectJobKey = `xrapper_job_id_${projectId}`
          const storedJobId = sessionStorage.getItem(projectJobKey)
          
          if (storedJobId) {
            addDebugInfo(`Found existing job ID: ${storedJobId}`)
            setCurrentJobId(storedJobId)
            await checkExistingJob(storedJobId)
          } else {
            addDebugInfo('No existing job found')
          }
        } else {
          setProjectError("Project not found.")
        }
      } catch (err) {
        setProjectError("Failed to load project details.")
        console.error(err)
      } finally {
        setLoadingProject(false)
      }
    }

    if (projectId) {
      fetchProject()
    }

    return () => {
      // Cleanup on unmount
      if (logIntervalRef.current) clearInterval(logIntervalRef.current)
      if (processTimeoutRef.current) clearTimeout(processTimeoutRef.current)
      if (countdownIntervalRef.current) clearInterval(countdownIntervalRef.current)
      if (logPollingRef.current) clearInterval(logPollingRef.current)
    }
  }, [projectId])

  // Test API connectivity
  const testAPIEndpoints = async () => {
    addDebugInfo('Testing API endpoints...')
    
    try {
      // Test base API
      const healthResponse = await fetch(`${API_BASE_URL}/health`)
      addDebugInfo(`Health endpoint: ${healthResponse.status} ${healthResponse.ok ? 'OK' : 'FAILED'}`)
      
      // Test analytics info endpoint
      const analyticsResponse = await fetch(`${API_BASE_URL}/api/v1/analytics/`)
      addDebugInfo(`Analytics info endpoint: ${analyticsResponse.status} ${analyticsResponse.ok ? 'OK' : 'FAILED'}`)
      
      if (analyticsResponse.ok) {
        const analyticsData = await analyticsResponse.json()
        addDebugInfo(`Analytics service available: ${analyticsData.service}`)
      }
      
      return healthResponse.ok && analyticsResponse.ok
    } catch (error) {
      addDebugInfo(`API test failed: ${error instanceof Error ? error.message : 'Unknown error'}`)
      return false
    }
  }

  // API Functions with enhanced error handling
  const startAnalyticsTest = async (baseUrl: string, entryUrl: string): Promise<ApiStartResponse> => {
    try {
      addDebugInfo(`Starting analytics test: ${baseUrl} -> ${entryUrl}`)
      
      // Test API first
      const apiOk = await testAPIEndpoints()
      if (!apiOk) {
        throw new Error('API endpoints are not accessible')
      }
      
      const response = await fetch(`${API_BASE_URL}/api/v1/analytics/logdata`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          base_url: baseUrl,
          entry_url: entryUrl,
          headless: true
        } as AnalyticsTestRequest),
      })

      addDebugInfo(`Analytics test response: ${response.status} ${response.statusText}`)

      if (!response.ok) {
        const errorText = await response.text()
        addDebugInfo(`API Error: ${errorText}`)
        
        let errorMessage = `HTTP ${response.status}`
        try {
          const errorJson = JSON.parse(errorText)
          errorMessage = errorJson.detail || errorJson.message || errorText
        } catch {
          errorMessage = errorText || `HTTP ${response.status} - ${response.statusText}`
        }
        
        throw new Error(`Failed to start analytics test: ${errorMessage}`)
      }

      const responseData = await response.json()
      addDebugInfo(`Job started successfully: ${responseData.job_id}`)
      return responseData
      
    } catch (error) {
      addDebugInfo(`Error in startAnalyticsTest: ${error instanceof Error ? error.message : 'Unknown'}`)
      throw error
    }
  }

  const fetchLogs = async (jobId: string): Promise<LogData | null> => {
    try {
      addDebugInfo(`Fetching logs for job: ${jobId}`)
      
      const response = await fetch(`${API_BASE_URL}/api/v1/analytics/logs/${jobId}`)
      
      addDebugInfo(`Logs response: ${response.status} ${response.statusText}`)
      
      if (!response.ok) {
        if (response.status === 404) {
          addDebugInfo('Job not found (404)')
          return null
        }
        throw new Error(`Failed to fetch logs: ${response.status}`)
      }

      const logData = await response.json()
      addDebugInfo(`Logs received: ${logData.logs?.length || 0} entries`)
      return logData
    } catch (error) {
      addDebugInfo(`Error fetching logs: ${error instanceof Error ? error.message : 'Unknown'}`)
      return null
    }
  }

  const fetchJobStatus = async (jobId: string): Promise<JobStatus | null> => {
    try {
      addDebugInfo(`Fetching status for job: ${jobId}`)
      
      const response = await fetch(`${API_BASE_URL}/api/v1/analytics/status/${jobId}`)
      
      addDebugInfo(`Status response: ${response.status} ${response.statusText}`)
      
      if (!response.ok) {
        if (response.status === 404) {
          addDebugInfo('Job status not found (404)')
          return null
        }
        throw new Error(`Failed to fetch job status: ${response.status}`)
      }

      const statusData = await response.json()
      addDebugInfo(`Job status: ${statusData.status} - ${statusData.message}`)
      return statusData
    } catch (error) {
      addDebugInfo(`Error fetching job status: ${error instanceof Error ? error.message : 'Unknown'}`)
      return null
    }
  }

  const fetchResults = async (jobId: string): Promise<AnalyticsResults | null> => {
    try {
      addDebugInfo(`Fetching results for job: ${jobId}`)
      
      const response = await fetch(`${API_BASE_URL}/api/v1/analytics/results/${jobId}`)
      
      if (!response.ok) {
        if (response.status === 404) {
          addDebugInfo('Results not found (404)')
          return null
        }
        if (response.status === 400) {
          const errorData = await response.json()
          addDebugInfo(`Results not ready: ${errorData.detail}`)
          return null
        }
        throw new Error(`Failed to fetch results: ${response.status}`)
      }

      const resultsData = await response.json()
      addDebugInfo(`Results received for ${resultsData.summary?.total_pages_tested || 0} pages`)
      return resultsData
    } catch (error) {
      addDebugInfo(`Error fetching results: ${error instanceof Error ? error.message : 'Unknown'}`)
      return null
    }
  }

  const checkExistingJob = async (jobId: string) => {
    try {
      addDebugInfo(`Checking existing job: ${jobId}`)
      
      const status = await fetchJobStatus(jobId)
      if (!status) {
        // Job doesn't exist, clear it
        const projectJobKey = `xrapper_job_id_${projectId}`
        sessionStorage.removeItem(projectJobKey)
        setCurrentJobId(null)
        addDebugInfo('Cleared invalid job ID from session')
        return
      }
      
      setJobStatus(status)
      
      if (status.status === 'running') {
        addDebugInfo('Job is running, starting polling')
        setIsProcessRunning(true)
        startLogPolling(jobId)
        startCountdown()
      } else if (status.status === 'completed') {
        addDebugInfo('Job completed, fetching results')
        const [logData, results] = await Promise.all([
          fetchLogs(jobId),
          fetchResults(jobId)
        ])
        
        if (logData) setLogs(logData.logs)
        if (results) {
          setResults(results)
          updateProjectWithResults(results)
        }
        setShowCTAs(true)
      } else if (status.status === 'failed') {
        addDebugInfo('Job failed, fetching available logs')
        const logData = await fetchLogs(jobId)
        if (logData) setLogs(logData.logs)
        setShowCTAs(true)
        setApiError(`Job failed: ${status.message}`)
      }
    } catch (error) {
      addDebugInfo(`Error checking existing job: ${error instanceof Error ? error.message : 'Unknown'}`)
    }
  }

  const startLogPolling = (jobId: string) => {
    addDebugInfo(`Starting log polling for job: ${jobId}`)
    
    if (logPollingRef.current) {
      clearInterval(logPollingRef.current)
    }

    const interval = setInterval(async () => {
      try {
        const [logData, status] = await Promise.all([
          fetchLogs(jobId),
          fetchJobStatus(jobId)
        ])
        
        if (logData && logData.logs) {
          setLogs(logData.logs)
        }
        
        if (status) {
          setJobStatus(status)

          if (status.status === 'completed' || status.status === 'failed') {
            addDebugInfo(`Job ${status.status}, stopping polling`)
            clearInterval(interval)
            logPollingRef.current = null
            setIsProcessRunning(false)
            setShowCTAs(true)
            
            if (countdownIntervalRef.current) {
              clearInterval(countdownIntervalRef.current)
              setLiveViewCountdown(0)
            }
            
            if (status.status === 'completed') {
              const results = await fetchResults(jobId)
              if (results) {
                setResults(results)
                updateProjectWithResults(results)
              }
            } else {
              setApiError(`Job failed: ${status.message}`)
            }
          }
        }
      } catch (error) {
        addDebugInfo(`Error during polling: ${error instanceof Error ? error.message : 'Unknown'}`)
        setApiError('Lost connection to server')
        clearInterval(interval)
        logPollingRef.current = null
        setIsProcessRunning(false)
      }
    }, 3000) // Poll every 3 seconds (slightly slower to reduce load)

    logPollingRef.current = interval
  }

  const startCountdown = () => {
    setLiveViewCountdown(LIVE_VIEW_DURATION_SECONDS)
    
    if (countdownIntervalRef.current) {
      clearInterval(countdownIntervalRef.current)
    }
    
    countdownIntervalRef.current = setInterval(() => {
      setLiveViewCountdown((prev) => {
        if (prev <= 1) {
          if (countdownIntervalRef.current) {
            clearInterval(countdownIntervalRef.current)
            countdownIntervalRef.current = null
          }
          return 0
        }
        return prev - 1
      })
    }, 1000)
  }

  const updateProjectWithResults = (results: AnalyticsResults) => {
    setProject((prevProject) => {
      if (!prevProject) return null
      
      const overallStatus = results.summary.pages_with_errors > 0 ? "Issue" : "Validated"
      const errorLogs = results.summary.pages_with_errors > 0 ? 
        [`${results.summary.total_errors} validation errors found across ${results.summary.pages_with_errors} pages`] : []
      
      return {
        ...prevProject,
        status: overallStatus,
        validationResults: {
          overallStatus,
          logCount: logs.length,
          errorLogs,
          breakdown: results.summary.pages_tested.map((url, index) => ({
            tag: `Page ${index + 1}`,
            expected: 1,
            actual: results.validation_errors[url] ? 0 : 1
          }))
        },
      }
    })
  }

  const startProcess = async () => {
    if (!project) return

    try {
      addDebugInfo(`Starting process for project: ${project.name}`)
      
      // Clear any existing state
      setLogs([])
      setIsProcessRunning(true)
      setShowCTAs(false)
      setApiError(null)
      setResults(null)
      setJobStatus(null)

      // Validate project domain
      if (!project.domain) {
        throw new Error('Project domain is not configured')
      }

      // Prepare URLs
      let baseUrl = project.domain.trim()
      if (!baseUrl.startsWith('http://') && !baseUrl.startsWith('https://')) {
        baseUrl = 'https://' + baseUrl
      }
      if (!baseUrl.endsWith('/')) {
        baseUrl += '/'
      }
      
      const entryUrl = baseUrl

      // Add initial log entry
      const initialLog = `[${new Date().toLocaleTimeString()}] INFO: Starting analytics test for ${project.name}...`
      setLogs([initialLog])

      // Start the analytics test
      const response = await startAnalyticsTest(baseUrl, entryUrl)

      // Store job ID in session storage with project-specific key
      const projectJobKey = `xrapper_job_id_${projectId}`
      sessionStorage.setItem(projectJobKey, response.job_id)
      setCurrentJobId(response.job_id)

      // Update initial status
      setJobStatus({
        status: response.status,
        message: response.message,
        started_at: new Date().toISOString()
      })

      // Start polling for logs and status
      startLogPolling(response.job_id)
      startCountdown()

    } catch (error) {
      addDebugInfo(`Error starting process: ${error instanceof Error ? error.message : 'Unknown'}`)
      
      setIsProcessRunning(false)
      const errorMessage = error instanceof Error ? error.message : 'Unknown error occurred'
      setApiError(errorMessage)
      setLogs(prev => [...prev, `[${new Date().toLocaleTimeString()}] ERROR: Failed to start process - ${errorMessage}`])
      setShowCTAs(true)
    }
  }

  const handleRerun = () => {
    addDebugInfo('Rerunning process - clearing previous state')
    
    // Clear session storage and start fresh
    const projectJobKey = `xrapper_job_id_${projectId}`
    sessionStorage.removeItem(projectJobKey)
    setCurrentJobId(null)
    
    // Clear all intervals
    if (logPollingRef.current) {
      clearInterval(logPollingRef.current)
      logPollingRef.current = null
    }
    if (countdownIntervalRef.current) {
      clearInterval(countdownIntervalRef.current)
      countdownIntervalRef.current = null
    }
    
    // Clear previous state
    setApiError(null)
    setResults(null)
    setJobStatus(null)
    setLiveViewCountdown(0)
    
    startProcess()
  }

  const handleDownloadData = () => {
    if (currentJobId && results) {
      // downloadResults(currentJobId)
      // For now, just download the debug info
      const debugData = {
        projectId,
        jobId: currentJobId,
        results,
        debugInfo,
        timestamp: new Date().toISOString()
      }
      
      const blob = new Blob([JSON.stringify(debugData, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `xrapper-debug-${projectId}-${Date.now()}.json`
      a.click()
      URL.revokeObjectURL(url)
    } else {
      setApiError("No data available to download. Please wait for the process to complete.")
    }
  }

  const handleShowDebugInfo = () => {
    const info = [
      `Project: ${project?.name || 'Unknown'} (ID: ${projectId})`,
      `Domain: ${project?.domain || 'Not set'}`,
      `Job ID: ${currentJobId || 'Not started'}`,
      `Status: ${jobStatus?.status || 'Unknown'}`,
      `API Base: ${API_BASE_URL}`,
      `Session Key: xrapper_job_id_${projectId}`,
      `Stored Job: ${sessionStorage.getItem(`xrapper_job_id_${projectId}`) || 'None'}`,
      `Log Count: ${logs.length}`,
      `Debug Entries: ${debugInfo.length}`,
      `Last Error: ${apiError || 'None'}`
    ].join('\n')

    alert(`Debug Information:\n\n${info}`)
  }

  // Loading state
  if (loadingProject) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <div className="flex items-center space-x-2">
          <Loader2 className="h-6 w-6 animate-spin" />
          <p>Loading project details...</p>
        </div>
      </div>
    )
  }

  // Error state
  if (projectError) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <div className="text-center space-y-2">
          <XCircle className="h-8 w-8 text-red-500 mx-auto" />
          <p className="text-red-500">{projectError}</p>
          <Button onClick={() => router.push('/xrapper')} variant="outline">
            Back to Dashboard
          </Button>
        </div>
      </div>
    )
  }

  // No project state
  if (!project) {
    return (
      <div className="flex-1 p-4 md:p-8 pt-6 flex items-center justify-center">
        <div className="text-center space-y-2">
          <Info className="h-8 w-8 text-gray-500 mx-auto" />
          <p>Project data is unavailable.</p>
          <Button onClick={() => router.push('/xrapper')} variant="outline">
            Back to Dashboard
          </Button>
        </div>
      </div>
    )
  }

  return (
    <div className="flex-1 space-y-4 p-4 md:p-8 pt-6">
      <div className="flex items-center space-x-2">
        <Link href="/xrapper">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="mr-2 h-4 w-4" />
            Back to Xrapper Dashboard
          </Button>
        </Link>
        <h2 className="text-3xl font-bold tracking-tight">Xrapper Process: {project.name}</h2>
      </div>

      {/* Job Status Info */}
      {currentJobId && (
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-blue-800 font-medium">
                {isProcessRunning ? 'Running Analytics Test' : 'Analytics Test Job'}
                {isProcessRunning && <Loader2 className="inline ml-2 h-4 w-4 animate-spin" />}
              </p>
              <p className="text-blue-600 text-sm">Job ID: {currentJobId}</p>
              {jobStatus && (
                <p className="text-blue-600 text-sm">Status: {jobStatus.status} - {jobStatus.message}</p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* API Error Alert */}
      {apiError && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4">
          <div className="flex items-center justify-between">
            <div className="text-red-800">
              <strong>API Error:</strong> {apiError}
            </div>
            <Button 
              variant="outline" 
              size="sm" 
              onClick={() => setApiError(null)}
              className="text-red-600 border-red-300 hover:bg-red-100"
            >
              Dismiss
            </Button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 h-[calc(100vh-200px)]">
        {/* Left Side: Log Data */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle>Xrapper Log Data</CardTitle>
            <CardDescription>
              Real-time output from the Xrapper validation process via API
              {logPollingRef.current && <span className="text-blue-600 ml-2">(Live Updates)</span>}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex-1 overflow-y-auto text-sm font-mono bg-gray-50 p-4 rounded-md">
            {logs.length === 0 && isProcessRunning && (
              <div className="flex items-center space-x-2 text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin" />
                <p>Starting analytics test via API...</p>
              </div>
            )}
            
            {/* Show debug info if no logs */}
            {logs.length === 0 && !isProcessRunning && debugInfo.length > 0 && (
              <div className="space-y-1">
                <p className="text-muted-foreground text-xs mb-2">Debug Information:</p>
                {debugInfo.slice(-10).map((info, index) => (
                  <p key={index} className="text-xs text-gray-600">{info}</p>
                ))}
              </div>
            )}
            
            {logs.map((log, index) => (
              <p key={index} className="whitespace-pre-wrap mb-1">
                {log}
              </p>
            ))}
            {!isProcessRunning && logs.length === 0 && debugInfo.length === 0 && (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground">
                <Play className="h-8 w-8 mb-2" />
                <p>Click "Run Analytics Test" to start the Xrapper process.</p>
                <p className="text-xs mt-2">API URL: {API_BASE_URL}</p>
                <p className="text-xs mt-1">Project: {project.name}</p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Right Side: Results or Live Website View */}
        <Card className="flex flex-col">
          <CardHeader>
            <CardTitle>
              {results ? 'Analytics Results' : 'Live Website View'}
            </CardTitle>
            <CardDescription>
              {isProcessRunning
                ? `Analytics testing in progress on ${project.domain} (${liveViewCountdown}s remaining)`
                : results 
                  ? 'Validation results and error details'
                  : `Live view of ${project.domain}`}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex-1 p-0 overflow-hidden relative">
            {isProcessRunning ? (
              <iframe
                src={project.domain || "https://example.com"}
                title="Live Website View"
                className="w-full h-full border-0"
                sandbox="allow-scripts allow-same-origin allow-popups allow-forms"
              />
            ) : results ? (
              // Show results when completed
              <div className="p-4 overflow-y-auto h-full">
                <Card className="w-full">
                  <CardHeader>
                    <CardTitle className="flex items-center gap-2">
                      {results.summary.pages_with_errors === 0 ? (
                        <CheckCircle className="h-6 w-6 text-green-500" />
                      ) : (
                        <XCircle className="h-6 w-6 text-red-500" />
                      )}
                      Analytics Validation Report
                    </CardTitle>
                    <CardDescription>
                      Overall Status:{" "}
                      <Badge
                        className={
                          results.summary.pages_with_errors === 0
                            ? "bg-green-100 text-green-800"
                            : "bg-red-100 text-red-800"
                        }
                      >
                        {results.summary.pages_with_errors === 0 ? "Validated" : "Issues Found"}
                      </Badge>
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                      <div className="text-center">
                        <p className="text-2xl font-bold text-blue-600">{results.summary.total_pages_tested}</p>
                        <p className="text-sm text-muted-foreground">Pages Tested</p>
                      </div>
                      <div className="text-center">
                        <p className="text-2xl font-bold text-red-600">{results.summary.pages_with_errors}</p>
                        <p className="text-sm text-muted-foreground">Pages with Errors</p>
                      </div>
                      <div className="text-center">
                        <p className="text-2xl font-bold text-orange-600">{results.summary.total_errors}</p>
                        <p className="text-sm text-muted-foreground">Total Errors</p>
                      </div>
                      <div className="text-center">
                        <p className="text-2xl font-bold text-green-600">
                          {results.summary.total_pages_tested - results.summary.pages_with_errors}
                        </p>
                        <p className="text-sm text-muted-foreground">Pages Passed</p>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center h-full text-muted-foreground p-4">
                <Play className="h-8 w-8 mb-2" />
                <p>Process not started. Click "Run Analytics Test" to begin.</p>
                <p className="text-xs mt-2 text-center">
                  Target: {project.domain}<br/>
                  API: {API_BASE_URL}<br/>
                  Project: {project.name}
                </p>
                {jobStatus?.status === 'failed' && (
                  <div className="mt-4 p-3 bg-red-50 border border-red-200 rounded text-center">
                    <AlertTriangle className="h-5 w-5 text-red-500 mx-auto mb-2" />
                    <p className="text-red-700 text-sm">Last job failed</p>
                    <p className="text-red-600 text-xs">{jobStatus.message}</p>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Action CTAs */}
      <div className="flex justify-end space-x-2 mt-4">
        {showCTAs && (
          <>
            <Button variant="outline" onClick={handleDownloadData}>
              <Download className="mr-2 h-4 w-4" />
              Download Debug Data
            </Button>
            <Button variant="outline" onClick={handleShowDebugInfo}>
              <Info className="mr-2 h-4 w-4" />
              Show Debug Info
            </Button>
          </>
        )}
        <Button onClick={handleRerun} disabled={isProcessRunning}>
          {isProcessRunning ? (
            <>
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              Running...
            </>
          ) : (
            <>
              <RotateCcw className="mr-2 h-4 w-4" />
              {results ? 'Rerun' : 'Run Analytics Test'}
            </>
          )}
        </Button>
      </div>
    </div>
  )
}